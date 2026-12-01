"""
Gợi ý sửa chính tả tiếng Việt cho Tiện ích → Chuẩn hóa văn bản. Chạy offline trên máy chủ:
- Từ điển lỗi hay gặp (bảng LoiChinhTa, sửa ở trang Quản trị)
- Mô hình AI nrl-ai/vn-spell-correction-base (Apache 2.0), bản ONNX int8, chạy bằng onnxruntime
  (không cần PyTorch). File mô hình đặt ở settings.CHINH_TA_MODEL_DIR (mặc định models/vn_spell/).

Chỉ trả về GỢI Ý — người dùng duyệt từng chỗ rồi mới áp dụng vào file.
"""
import difflib
import re
import threading
from collections import OrderedDict
from pathlib import Path

from django.conf import settings

from .am_tiet import cap_tu, cau_nghi_sai, la_am_tiet, la_tu_ghep
from .van_ban_service import _iter_doan, _khong_dau, _text, thay_doan

FILE_MO_HINH = ('encoder_model_quantized.onnx', 'decoder_model_quantized.onnx',
                'decoder_with_past_model_quantized.onnx', 'spiece.model')
MAX_TOKEN = 256      # giới hạn của mô hình → luôn tách câu trước khi đưa vào
LO = 8               # số câu chạy cùng lúc
MAX_TU_MOT_CHO = 3   # một gợi ý AI sửa tối đa 3 từ liền nhau (tránh viết lại cả câu)

# Tách câu: sau . ; ! ? và trước chữ hoa / số / ngoặc
TACH_CAU = re.compile(r'(?<=[.;!?])\s+(?=[A-ZĐÀ-Ỹ0-9"“(])')
TOKEN = re.compile(r'\S+')
DAU_CAU = '.,;:!?…"“”\'()[]'
CHU = re.compile(r'^[^\W\d_]+$')  # chỉ gồm chữ cái (có dấu tiếng Việt)


def thu_muc_mo_hinh():
    return Path(getattr(settings, 'CHINH_TA_MODEL_DIR', settings.BASE_DIR / 'models' / 'vn_spell'))


def co_mo_hinh():
    d = thu_muc_mo_hinh()
    if not all((d / f).exists() for f in FILE_MO_HINH):
        return False
    try:
        import onnxruntime  # noqa: F401
        import sentencepiece  # noqa: F401
    except ImportError:
        return False
    return True


# ==============================================================================
# MÔ HÌNH AI (nạp một lần, dùng chung; khóa để các yêu cầu chạy lần lượt)
# ==============================================================================

class _MoHinh:
    _lock = threading.Lock()
    _inst = None

    @classmethod
    def lay(cls):
        with cls._lock:
            if cls._inst is None:
                cls._inst = cls()
            return cls._inst

    def __init__(self):
        import onnxruntime as ort
        import sentencepiece as spm
        d = thu_muc_mo_hinh()
        so = ort.SessionOptions()
        so.intra_op_num_threads = getattr(settings, 'CHINH_TA_THREADS', 4)
        self.enc = ort.InferenceSession(str(d / FILE_MO_HINH[0]), so)
        self.dec0 = ort.InferenceSession(str(d / FILE_MO_HINH[1]), so)
        self.decp = ort.InferenceSession(str(d / FILE_MO_HINH[2]), so)
        self.sp = spm.SentencePieceProcessor(model_file=str(d / FILE_MO_HINH[3]))
        self.past_in = [i.name for i in self.decp.get_inputs() if i.name.startswith('past_key_values')]
        self.out0 = [o.name for o in self.dec0.get_outputs()]
        self.outp = [o.name for o in self.decp.get_outputs()]
        self.cache = OrderedDict()  # câu → câu đã sửa (giữ 5000 câu gần nhất)
        self.run_lock = threading.Lock()

    def _sua_lo(self, cau):
        """Giải mã tham lam (greedy) một lô câu. EOS=1, PAD=0 (= decoder_start_token_id)."""
        import numpy as np
        ids = [self.sp.encode(c)[:MAX_TOKEN - 1] + [1] for c in cau]
        dai = max(map(len, ids))
        x = np.zeros((len(ids), dai), np.int64)
        m = np.zeros_like(x)
        for i, r in enumerate(ids):
            x[i, :len(r)] = r
            m[i, :len(r)] = 1
        h = self.enc.run(None, {'input_ids': x, 'attention_mask': m})[0]
        o = self.dec0.run(None, {'encoder_attention_mask': m, 'input_ids': np.zeros((len(ids), 1), np.int64),
                                 'encoder_hidden_states': h})
        past = {n.replace('present', 'past_key_values'): v for n, v in zip(self.out0[1:], o[1:])}
        ra = [[] for _ in ids]
        xong = np.zeros(len(ids), bool)
        logits = o[0]
        for _ in range(MAX_TOKEN):
            tiep = logits[:, -1].argmax(-1)
            tiep[xong] = 0
            for i, t in enumerate(tiep):
                if not xong[i]:
                    if t == 1:
                        xong[i] = True
                    else:
                        ra[i].append(int(t))
            if xong.all():
                break
            o = self.decp.run(None, {'encoder_attention_mask': m, 'input_ids': tiep[:, None].astype(np.int64),
                                     **{k: past[k] for k in self.past_in}})
            logits = o[0]
            for n, v in zip(self.outp[1:], o[1:]):  # chỉ cập nhật cache phía decoder
                past[n.replace('present', 'past_key_values')] = v
        return [self.sp.decode(r) for r in ra]

    def sua(self, cau_list, tien_do=None):
        """tien_do(đã xong, tổng): gọi sau mỗi lô — chỉ tính các câu chưa có trong bộ nhớ đệm."""
        can = sorted({c for c in cau_list if c not in self.cache}, key=len)  # câu gần dài nhau chạy chung lô
        with self.run_lock:
            for i in range(0, len(can), LO):
                lo = can[i:i + LO]
                for c, kq in zip(lo, self._sua_lo(lo)):
                    self.cache[c] = kq
                if tien_do:
                    tien_do(min(i + LO, len(can)), len(can))
            while len(self.cache) > 5000:
                self.cache.popitem(last=False)
        return [self.cache.get(c, c) for c in cau_list]


# ==============================================================================
# GỢI Ý
# ==============================================================================

def _theo_kieu_chu(goc, moi):
    if goc.isupper():
        return moi.upper()
    if goc[:1].isupper():
        return moi[:1].upper() + moi[1:]
    return moi


def _da_du(text, m, khoa, dung):
    """Cặp "thiếu chữ" (việt → việt nam, ủy ban nhân → ủy ban nhân dân): bỏ qua nếu chữ còn thiếu đã có sẵn
    ngay trước / sau chỗ khớp trong văn bản."""
    dung = ' '.join(dung.lower().split())
    vt = f' {dung} '.find(f' {khoa} ')
    if dung == khoa or vt < 0:
        return False
    truoc, sau = dung[:vt].split(), dung[vt + len(khoa):].split()
    tu_truoc = re.findall(r'\w+', text[:m.start()].lower())
    tu_sau = re.findall(r'\w+', text[m.end():].lower())
    return tu_truoc[len(tu_truoc) - len(truoc):] == truoc and tu_sau[:len(sau)] == sau


def _goi_y_tu_dien(text, tu_dien):
    if not tu_dien or not tu_dien['re']:
        return []
    out = []
    for m in tu_dien['re'].finditer(text):
        cu = m.group(0)
        if '\n' in cu or '\t' in cu:
            continue  # không sửa vắt qua ngắt dòng / tab
        khoa = ' '.join(cu.lower().split())
        muc = tu_dien['map'].get(khoa)
        if muc:
            dung, chon = muc
            if _da_du(text, m, khoa, dung):
                continue
            out.append({'start': m.start(), 'end': m.end(), 'cu': cu, 'moi': _theo_kieu_chu(cu, dung),
                        'nguon': 'tu_dien', 'chon': chon})
    return out


def nap_tu_dien():
    """Từ điển đang dùng:
    - map: cặp sai → (đúng, tích sẵn)
    - bo_qua: CỤM từ đúng viết thường (an ninh mạng, backup) — AI không sửa chỗ nằm trong cụm này
    - bo_qua_hoa: cụm có chữ hoa (tên riêng, viết tắt: Bạc Liêu, ANND) — chỉ khi văn bản cũng viết hoa
    - re_bo_qua: tìm các cụm trên trong câu (so khớp nguyên cụm: "chi ủy" không chặn chữ "chi" trong "chi tiêu")
    - bo_qua_tu: từ đơn trong các cụm 1 từ — dùng khi lọc câu nghi sai (email, backup không phải âm tiết)"""
    from .models import LoiChinhTa
    cap, bo_qua, bo_qua_hoa = {}, set(), set()
    for l in LoiChinhTa.objects.filter(kich_hoat=True):
        if l.sai == l.dung.lower():
            (bo_qua if l.dung == l.dung.lower() else bo_qua_hoa).add(l.sai)
        else:
            cap[l.sai] = (l.dung, l.chon_san)
    if not cap and not bo_qua and not bo_qua_hoa:
        return None

    def bieu_thuc(cum):
        if not cum:
            return None
        mau = '|'.join(r'\s+'.join(map(re.escape, c.split())) for c in sorted(cum, key=len, reverse=True))
        return re.compile(rf'(?<!\w)(?:{mau})(?!\w)', re.I)
    return {'re': bieu_thuc(cap), 'map': cap, 'bo_qua': bo_qua, 'bo_qua_hoa': bo_qua_hoa,
            're_bo_qua': bieu_thuc(bo_qua | bo_qua_hoa),
            'bo_qua_tu': {c for c in bo_qua | bo_qua_hoa if ' ' not in c}}


def vung_bo_qua(cau, tu_dien):
    """[(bắt đầu, kết thúc)] các cụm từ đúng xuất hiện trong câu (cụm tên riêng chỉ tính khi viết hoa)."""
    if not tu_dien or not tu_dien.get('re_bo_qua'):
        return []
    out = []
    for m in tu_dien['re_bo_qua'].finditer(cau):
        k = ' '.join(m.group(0).lower().split())
        if k in tu_dien['bo_qua'] or m.group(0)[:1].isupper():
            out.append((m.start(), m.end()))
    return out


def _tach(tok):
    """'(lãi,' → ('(', 'lãi', ',')"""
    core = tok.strip(DAU_CAU)
    if not core:
        return tok, '', ''
    a = tok.index(core)
    return tok[:a], core, tok[a + len(core):]


def _dau_cau(xs):
    """Dấu câu của một cụm từ đã _tach: (đầu cụm, cuối cụm, ở giữa)."""
    giua = ''.join(x[2] for x in xs[:-1]) + ''.join(x[0] for x in xs[1:])
    return xs[0][0], xs[-1][2], giua


def _cac_cau(text):
    """[(vị trí bắt đầu, câu)] — tách theo ngắt dòng (Shift+Enter) rồi theo dấu câu; chỉ câu có chữ."""
    out, goc = [], 0
    for dong in text.split('\n'):
        dau = 0
        for m in TACH_CAU.finditer(dong):
            out.append((goc + dau, dong[dau:m.start()]))
            dau = m.end()
        out.append((goc + dau, dong[dau:]))
        goc += len(dong) + 1
    return [(p, c) for p, c in out if re.search(r'[^\W\d_]{2,}', c)]


def _in_hoa(cau):
    chu = [c for c in cau if c.isalpha()]
    return len(chu) > 3 and all(c.isupper() for c in chu)


def _co_nguyen_am(tu):
    return any(c in 'aeiouy' for c in _khong_dau(tu))


def _goi_y_ai(pos, cau, sua, bo_qua=frozenset(), vung=(), cap_them=frozenset()):
    """So từng từ câu gốc với câu AI sửa; chỉ nhận chỗ thay từ chữ bằng từ chữ, giữ nguyên dấu câu.
    bo_qua: từ đơn (chữ thường) không được sửa; vung: các đoạn [bắt đầu, kết thúc) trong câu là cụm từ đúng;
    cap_them: cặp âm tiết từ các cụm từ đúng người dùng khai báo (bổ sung từ điển từ ghép)."""
    tk = list(TOKEN.finditer(cau))
    src = [t.group(0) for t in tk]
    in_hoa = _in_hoa(cau)
    dst = (sua.upper() if in_hoa else sua).split()  # câu in hoa đã được đưa vào mô hình ở dạng chữ thường
    cum = []  # các cụm (i1, i2, j1, j2) được thay
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, src, dst, autojunk=False).get_opcodes():
        if op != 'replace':
            continue
        if i2 - i1 == j2 - j1:
            cum += [(i, i + 1, j1 + i - i1, j1 + i - i1 + 1) for i in range(i1, i2)]  # thay từng từ (VD câu không dấu)
        elif i2 - i1 <= MAX_TU_MOT_CHO and j2 - j1 <= MAX_TU_MOT_CHO:
            cum.append((i1, i2, j1, j2))  # tách/gộp từ (VD "hàngcó" → "hàng có")
    out = []
    for i1, i2, j1, j2 in cum:
        a, b = [_tach(t) for t in src[i1:i2]], [_tach(t) for t in dst[j1:j2]]
        if src[i1:i2] == dst[j1:j2]:
            continue
        if not all(CHU.match(x[1]) for x in a + b):
            continue  # số, mã, email, URL, ký hiệu → bỏ qua
        if _dau_cau(a) != _dau_cau(b):
            continue  # dấu câu phải giữ nguyên
        if not in_hoa and any(len(x[1]) > 1 and x[1].isupper() for x in a):
            continue  # chữ viết tắt (UBND, CIF…) không sửa
        if not all(_co_nguyen_am(x[1]) for x in a):
            continue  # không có nguyên âm → chữ viết tắt (CN, PGD…), kể cả trong dòng in hoa
        tren_cum = any(va < tk[i2 - 1].end() and tk[i1].start() < vb for va, vb in vung)
        if tren_cum or any(x[1].lower() in bo_qua for x in a):
            continue  # từ đúng người dùng đã khai báo (tên riêng, địa danh…)
        cu = cau[tk[i1].start():tk[i2 - 1].end()]
        moi = ' '.join(dst[j1:j2])
        if cu.lower() == moi.lower():
            continue  # chỉ đổi hoa/thường — không phải lỗi chính tả (viết hoa có nhóm kiểm tra riêng)
        # Từ viết hoa đầu giữa câu thường là tên riêng; dòng in hoa (tên cơ quan, tiêu đề) AI đọc ở dạng chữ
        # thường nên không phân biệt được tên riêng → hai trường hợp này mặc định không chọn
        ten_rieng = in_hoa or (tk[i1].start() > 0 and any(x[1][:1].isupper() for x in a))
        # Đổi TỪ ĐÚNG sang từ đúng khác (tri thức → trí thức): AI đoán theo ngữ cảnh, hay nhầm → chỉ gợi ý
        # để cân nhắc, không tích sẵn. Từ sai thật (không phải âm tiết tiếng Việt, dính chữ) vẫn tích sẵn.
        can_nhac = len(a) == len(b) and all(la_am_tiet(x[1]) for x in a)
        # Kiểm tra bằng từ ghép: từ gốc / từ sửa ghép với từ liền trước hoặc liền sau có thành từ có nghĩa không
        # (từ sửa xét trong câu AI đã sửa: "Tong du no" → "dư nợ")
        goc_ghep = _ghep_duoc(a, src, i1, i2, cap_them)
        moi_ghep = _ghep_duoc(b, dst, j1, j2, cap_them)
        if can_nhac and goc_ghep and not moi_ghep:
            continue  # từ gốc đã có nghĩa với từ bên cạnh, từ AI đề xuất thì không ("bánh chưng", "chi tiêu")
        chac = moi_ghep and not goc_ghep  # "đề nghi" → "đề nghị", "vây vốn" → "vay vốn"
        out.append({'start': pos + tk[i1].start(), 'end': pos + tk[i2 - 1].end(), 'cu': cu, 'moi': moi,
                    'nguon': 'ai', 'chon': chac or (not ten_rieng and not can_nhac),
                    'can_nhac': can_nhac and not chac})
    return out


def _ghep_duoc(xs, toks, i1, i2, them):
    """Cụm từ xs (đã _tach, nằm ở toks[i1:i2]) có cặp âm tiết liền nhau nào là từ có nghĩa không: bên trong cụm,
    với từ liền trước, với từ liền sau (không có dấu câu xen giữa)."""
    w = [x[1] for x in xs]
    cap = [(p, q) for (p, q), x in zip(zip(w, w[1:]), xs) if not x[2]]
    if i1 > 0:
        t = _tach(toks[i1 - 1])
        if t[1] and not t[2] and not xs[0][0]:
            cap.append((t[1], w[0]))
    if i2 < len(toks):
        t = _tach(toks[i2])
        if t[1] and not t[0] and not xs[-1][2]:
            cap.append((w[-1], t[1]))
    return any(la_tu_ghep(p, q, them) for p, q in cap)


def goi_y(texts, dung_ai=True, tu_dien=None, tien_do=None, chi_cau_nghi_sai=False):
    """texts: list văn bản từng đoạn → list (theo đoạn) các gợi ý {start, end, cu, moi, nguon, chon}.
    chi_cau_nghi_sai: chỉ đưa vào AI các câu có từ không phải âm tiết tiếng Việt / gõ mất dấu (nhanh ~4 lần,
    dùng cho lượt đầu; lượt sau chạy toàn bộ — câu đã chạy nằm sẵn trong bộ nhớ đệm nên không tốn thêm)."""
    ket_qua = [_goi_y_tu_dien(t, tu_dien) for t in texts]
    if not (dung_ai and co_mo_hinh()):
        return ket_qua
    bo_qua_tu = tu_dien['bo_qua_tu'] if tu_dien else frozenset()
    viec = []  # (đoạn, vị trí, câu gốc, câu đưa vào mô hình)
    for k, t in enumerate(texts):
        for pos, cau in _cac_cau(t):
            if not chi_cau_nghi_sai or cau_nghi_sai(cau, bo_qua_tu):
                viec.append((k, pos, cau, cau.lower() if _in_hoa(cau) else cau))
    sua = _MoHinh.lay().sua([v[3] for v in viec], tien_do)
    cap_them = frozenset(cap_tu(tu_dien['bo_qua'] | tu_dien['bo_qua_hoa'])) if tu_dien else frozenset()
    for (k, pos, cau, _), s in zip(viec, sua):
        for g in _goi_y_ai(pos, cau, s, vung=vung_bo_qua(cau, tu_dien), cap_them=cap_them):
            if not any(g['start'] < x['end'] and x['start'] < g['end'] for x in ket_qua[k]):
                ket_qua[k].append(g)
    for ds in ket_qua:
        ds.sort(key=lambda g: g['start'])
    return ket_qua


def van_ban_doan(doc):
    """Văn bản từng đoạn, cùng thứ tự với chỉ số đoạn của render_html/kiem_tra."""
    from .the_thuc_khoi import doan_co_font_cu
    font_cu = doan_co_font_cu(doc)  # chữ font cũ chưa phải Unicode → không kiểm tra chính tả (để trống)
    return ['' if i in font_cu else _text(p) for i, (p, _) in enumerate(_iter_doan(doc.element.body))]


# ==============================================================================
# ÁP DỤNG GỢI Ý ĐÃ CHỌN VÀO FILE
# ==============================================================================

def ap_dung(doc, chon):
    """chon: list {idx, start, end, cu, moi}. Sửa trực tiếp trong các w:t, giữ định dạng của run đầu. Trả về số chỗ đã sửa."""
    doan = [p for p, _ in _iter_doan(doc.element.body)]
    theo_doan = {}
    for g in chon:
        theo_doan.setdefault(g['idx'], []).append(g)
    dem = 0
    for idx, ds in theo_doan.items():
        if idx >= len(doan):
            continue
        p = doan[idx]
        text = _text(p)
        khop = [(g['start'], g['end'], g['moi']) for g in ds if text[g['start']:g['end']] == g['cu']]
        dem += thay_doan(p, khop)
    return dem


# ==============================================================================
# NHẬP TỪ ĐIỂN TỪ FILE .txt (Quản trị → Từ điển lỗi chính tả → Nhập từ file)
# ==============================================================================

def nhap_tu_dien(noi_dung, kieu, ghi_chu):
    """Nhập danh sách vào bảng LoiChinhTa.
    kieu='tu_dung': mỗi dòng một từ/cụm từ đúng (AI không gợi ý sửa) — lưu dạng sai = đúng.
    kieu='cap_loi': mỗi dòng "sai|đúng" hoặc "sai<TAB>đúng".
    Bỏ dòng trống, dòng chú thích (#), dòng không có chữ, dòng dài quá 100 ký tự. Không ghi đè cặp lỗi đã có
    bằng từ đúng. → {'them': số dòng thêm mới, 'cap_nhat': ..., 'bo_qua': [dòng bị bỏ qua (tối đa 20)]}."""
    from .models import LoiChinhTa
    kq = {'them': 0, 'cap_nhat': 0, 'bo_qua': []}
    co_san = {l.sai: l for l in LoiChinhTa.objects.all()}
    for dong in noi_dung.lstrip('﻿').splitlines():
        dong = dong.strip()
        if not dong or dong.startswith('#'):
            continue
        if kieu == 'cap_loi':
            phan = re.split(r'\s*[|\t]\s*', dong, maxsplit=1)  # tách trước khi gộp khoảng trắng (giữ Tab)
            sai, dung = (phan + [''])[:2]
        else:
            sai = dung = dong
        sai, dung = ' '.join(sai.split()), ' '.join(dung.split())
        if not re.search(r'[^\W\d_]', sai) or not dung or len(sai) > 100 or len(dung) > 100:
            kq['bo_qua'].append(dong)
            continue
        cu = co_san.get(sai.lower())
        if cu is None:
            co_san[sai.lower()] = LoiChinhTa.objects.create(sai=sai, dung=dung, ghi_chu=ghi_chu)
            kq['them'] += 1
        elif kieu == 'tu_dung' and cu.sai != cu.dung.lower():
            kq['bo_qua'].append(f'{dong} (đã có trong cặp lỗi "{cu.sai} → {cu.dung}")')
        elif cu.dung != dung:
            cu.dung = dung
            cu.save()
            kq['cap_nhat'] += 1
    kq['bo_qua'] = kq['bo_qua'][:20]
    return kq
