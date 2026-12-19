"""
Kiểm tra một từ có phải ÂM TIẾT tiếng Việt hợp lệ không (theo cấu trúc phụ âm đầu + vần + thanh điệu).
Dùng để lọc nhanh câu nghi sai chính tả trước khi gọi AI (chỉ câu có từ lạ / gõ mất dấu mới cần AI).

Tự xây dựng theo quy tắc chính tả tiếng Việt phổ thông; không dùng dữ liệu của phần mềm khác.
"""
import json
import re
import unicodedata
from pathlib import Path

# Dấu thanh (dạng tổ hợp Unicode): huyền, sắc, hỏi, ngã, nặng
THANH = {'̀': 'huyen', '́': 'sac', '̉': 'hoi', '̃': 'nga', '̣': 'nang'}

PHU_AM_DAU = ['ngh', 'ng', 'gh', 'gi', 'kh', 'nh', 'ph', 'th', 'tr', 'ch', 'qu',
              'b', 'c', 'd', 'đ', 'g', 'h', 'k', 'l', 'm', 'n', 'p', 'r', 's', 't', 'v', 'x', '']

# Vần không có âm cuối là phụ âm
VAN_MO = {
    'a', 'e', 'ê', 'i', 'y', 'o', 'ô', 'ơ', 'u', 'ư',
    'ai', 'ay', 'ây', 'ao', 'au', 'âu', 'eo', 'êu', 'ia', 'iu', 'oi', 'ôi', 'ơi', 'ua', 'ui', 'ưa', 'ưi', 'ưu',
    'uơ', 'iêu', 'yêu', 'ươi', 'ươu', 'uôi', 'uya', 'uyu', 'oa', 'oai', 'oay', 'oao', 'oe', 'oeo', 'uê', 'uy',
    'uây', 'ya',
}
# Âm chính → các âm cuối (phụ âm) đi được
AM_CUOI = {
    'a': 'c ch m n ng nh p t', 'ă': 'c m n ng p t', 'â': 'c m n ng p t', 'e': 'c m n ng p t',
    'ê': 'ch m n nh p t', 'i': 'ch m n nh p t', 'o': 'c m n ng p t', 'oo': 'c ng', 'ô': 'c m n ng p t',
    'ơ': 'm n p t', 'u': 'c m n ng p t', 'ư': 'c m n ng t', 'iê': 'c m n ng p t u', 'yê': 'm n t u',
    'uô': 'c m n ng t i', 'ươ': 'c m n ng p t i u', 'oa': 'c ch m n ng nh p t', 'oă': 'c m n ng t',
    'oe': 'n t', 'uâ': 'n ng t y', 'uê': 'ch n nh', 'uy': 'ch n nh p t', 'uyê': 'n t',
}
VAN = set(VAN_MO)
for am, cuoi in AM_CUOI.items():
    VAN.update(am + c for c in cuoi.split())

TAC = ('c', 'ch', 'p', 't')  # vần kết thúc bằng âm tắc chỉ đi với thanh sắc hoặc nặng
TRUOC_E_I = ('e', 'ê', 'i', 'y')


def tach_thanh(tu):
    """'Việt' → ('viêt', 'nang'). Trả về (None, None) nếu có từ 2 dấu thanh trở lên."""
    nfd = unicodedata.normalize('NFD', tu.lower())
    thanh = [THANH[c] for c in nfd if c in THANH]
    if len(thanh) > 1:
        return None, None
    goc = unicodedata.normalize('NFC', ''.join(c for c in nfd if c not in THANH))
    return goc, (thanh[0] if thanh else 'ngang')


_VI_CORE = None
VI_CORE_FILE = Path(__file__).resolve().parent / 'data' / 'tu_dien' / 'vbtm' / 'vi_core.dic'


def _vi_core():
    """Danh sách âm tiết hợp lệ (dữ liệu VBTM, xem data/tu_dien/vbtm/README.md); rỗng nếu thiếu file."""
    global _VI_CORE
    if _VI_CORE is None:
        try:
            _VI_CORE = frozenset(unicodedata.normalize('NFC', d.strip().lower())
                                 for d in VI_CORE_FILE.read_text(encoding='utf-8-sig').splitlines()
                                 if d.strip() and not d.startswith('#'))
        except OSError:
            _VI_CORE = frozenset()
    return _VI_CORE


def la_am_tiet(tu):
    """True nếu `tu` là âm tiết tiếng Việt viết đúng chính tả: có trong danh sách âm tiết chuẩn (vi_core.dic);
    thiếu file thì xét theo quy tắc cấu tạo âm tiết."""
    core = _vi_core()
    if core:
        tu = unicodedata.normalize('NFC', tu.lower())
        return tu in core or bien_the_dau(tu) in core  # danh sách chỉ có 1 kiểu bỏ dấu: uỷ (không có ủy)
    return _hop_quy_tac(tu)


_DAU_OA = re.compile(r'(?<!q)(o[àáảãạ]|o[èéẻẽẹ]|u[ỳýỷỹỵ]|[òóỏõọ]a|[òóỏõọ]e|[ùúủũụ]y)$')


def bien_the_dau(tu):
    """Kiểu bỏ dấu còn lại của vần oa, oe, uy không có âm cuối: ủy ↔ uỷ, khóa ↔ khoá (khác → trả nguyên)."""
    m = _DAU_OA.search(tu)
    if not m:
        return tu
    a, b = unicodedata.normalize('NFD', m.group(1)[0]), unicodedata.normalize('NFD', m.group(1)[1])
    dau_a, dau_b = [c for c in a if c in THANH], [c for c in b if c in THANH]
    a = ''.join(c for c in a if c not in THANH) + ''.join(dau_b)
    b = ''.join(c for c in b if c not in THANH) + ''.join(dau_a)
    return tu[:m.start(1)] + unicodedata.normalize('NFC', a + b)


TU_DIEN_DIR = VI_CORE_FILE.parent.parent
# Từ ghép / cụm từ có nghĩa (dữ liệu VBTM + danh sách từ đúng) → các cặp âm tiết liền nhau
FILE_TU_GHEP = ('vbtm/vi_vbtm.dic', 'vbtm/bigram_frequency.json', 'vbtm/vi_proper_names.dic', 'tudung.txt')
_CAP_TU = None


def _chuan(tu):
    """Dạng so khớp: chữ thường, một kiểu bỏ dấu (ủy/uỷ, hòa/hoà coi là một)."""
    tu = unicodedata.normalize('NFC', tu.lower())
    return min(tu, bien_the_dau(tu))


def cap_tu(cum_list):
    """{(âm tiết, âm tiết kế tiếp)} của các cụm từ: 'tri thức' → {('tri', 'thức')}."""
    out = set()
    for cum in cum_list:
        w = [_chuan(x) for x in cum.replace('-', ' ').split()]
        out.update(zip(w, w[1:]))
    return out


def _cap_tu_ghep():
    global _CAP_TU
    if _CAP_TU is None:
        cap = set()
        for ten in FILE_TU_GHEP:
            try:
                noi_dung = (TU_DIEN_DIR / ten).read_text(encoding='utf-8-sig')
            except OSError:
                continue
            cap |= cap_tu(json.loads(noi_dung) if ten.endswith('.json')
                          else (d for d in noi_dung.splitlines() if not d.startswith('#')))
        _CAP_TU = frozenset(cap)
    return _CAP_TU


def la_tu_ghep(a, b, them=frozenset()):
    """Hai âm tiết liền nhau tạo thành từ/cụm từ có nghĩa (theo từ điển; `them`: cặp của từ đúng người dùng khai báo)."""
    k = (_chuan(a), _chuan(b))
    return k in _cap_tu_ghep() or k in them


def _hop_quy_tac(tu):
    """Kiểm tra theo cấu trúc phụ âm đầu + vần + thanh điệu."""
    goc, thanh = tach_thanh(tu)
    if not goc or not goc.isalpha():
        return False
    for dau in PHU_AM_DAU:
        if not goc.startswith(dau):
            continue
        van = goc[len(dau):]
        if dau == 'gi' and not van:
            van = 'i'  # "gì", "gỉ"
        # "qu" mang âm đệm: quan (oan), quét (oet), quê (uê), quýt (uyt), quỳnh (uynh)
        van_kt = (('o' if van[:1] in 'aăe' else 'u') + van) if dau == 'qu' else van
        if van_kt not in VAN:
            continue
        if dau in ('k', 'gh', 'ngh') and not van.startswith(TRUOC_E_I):
            continue
        if dau in ('c', 'g', 'ng') and van.startswith(TRUOC_E_I) and not (dau == 'g' and van.startswith('i')):
            continue
        if van.endswith(TAC) and thanh not in ('sac', 'nang'):
            continue
        return True
    return False


CHU_VIET = re.compile(r'[^\W\d_]+')
DAU_VIET = set('ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ')


def cau_nghi_sai(cau, bo_qua=frozenset()):
    """Câu có cần AI kiểm tra không:
    - có từ (chữ thường, hoặc viết hoa ở đầu câu / cả câu in hoa) không phải âm tiết tiếng Việt; hoặc
    - câu gõ mất dấu (từ 4 từ trở lên, quá nửa số từ không có dấu tiếng Việt).
    Bỏ qua chữ viết tắt (không có nguyên âm, viết hoa toàn bộ), tên riêng/từ nước ngoài viết hoa giữa câu,
    và các từ đúng người dùng đã khai báo."""
    tu = [(m.group(0), m.start()) for m in CHU_VIET.finditer(cau)]
    if not tu:
        return False
    in_hoa = all(t.isupper() for t, _ in tu if len(t) > 1)
    # Mất dấu: tính trên từ viết thường (bỏ tên riêng, từ nước ngoài, viết tắt viết hoa)
    thuong = [t for t, _ in tu if t.islower()] if not in_hoa else [t for t, _ in tu]
    khong_dau = sum(1 for t in thuong if not set(t.lower()) & DAU_VIET)
    if len(thuong) >= 4 and khong_dau * 2 > len(thuong):
        return True
    for t, vt in tu:
        if t.lower() in bo_qua or la_am_tiet(t):
            continue
        if not in_hoa and len(t) > 1 and t.isupper():
            continue  # chữ viết tắt: UBND, CIF
        if not in_hoa and t[:1].isupper() and vt > 0 and cau[:vt].strip():
            continue  # tên riêng / từ nước ngoài viết hoa giữa câu (Agribank, Internet)
        return True
    return False
