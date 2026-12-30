"""Đọc số thẻ, tên khách hàng, loại thẻ từ ảnh chụp mặt thẻ ATM.

AI chạy ngay trên máy chủ, không cần Internet: mô hình PP-OCRv5 (Apache 2.0, bản ONNX của RapidOCR) trong
mo_hinh_ocr/ — det.onnx tìm vùng có chữ, rec_en.onnx đọc chữ. Chạy bằng onnxruntime (đã dùng cho AI chính tả).
Ảnh và kết quả không được lưu hay ghi log: thông tin thẻ ngân hàng là dữ liệu cá nhân nhạy cảm.

Máy chủ chạy file này như một tiến trình riêng (python -m templates_app.doc_the_atm, xem report_dong_the_views.py):
onnxruntime có thể sập ở mức hệ thống trên một số máy, khi đó chỉ tiến trình này chết, trang web vẫn chạy.
"""
import io
import json
import re
import sys
import threading
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

MO_HINH = Path(__file__).resolve().parent / 'mo_hinh_ocr'
# Agribank 970405 (16 số), nội địa khác (16 / 19 số), Visa, Mastercard, JCB. Chặt để chữ đọc ngược không thành số thẻ.
DANG_SO_THE = r'970405\d{10}|9704(?!05)(\d{12}|\d{15})|(4\d{3}|5[1-5]\d\d|2[2-7]\d\d|35\d\d)\d{12}'
TIN_CAY = 0.85               # chữ cái có xác suất thấp hơn mức này coi là chưa rõ
CHU_THANH_SO = str.maketrans('OoQDIl|ZSB', '0000111258')     # chữ hay bị nhầm trong dãy số thẻ
# Chữ in sẵn trên thẻ: dòng có một trong các từ này không phải tên khách hàng
CHU_TREN_THE = set('''AGRIBANK BANK NAPAS VISA MASTERCARD JCB DEBIT CREDIT CARD SUCCESS PLUS GOLD CLASSIC PLATINUM PREMIUM
    STANDARD VALID THRU FROM GOOD EXPIRES EXPIRY MONTH YEAR MEMBER SINCE CONTACTLESS DOMESTIC INTERNATIONAL VIETNAM ATM
    NGHIEP SIGNATURE AUTHORIZED ELECTRONIC'''.split())


# Âm tiết tiếng Việt viết hoa không dấu
AM_TIET = ('(NGH|NG|NH|CH|GH|GI|KH|PH|QU|TH|TR|[BCDGHKLMNPRSTVX])?'
           '(A(CH|NG|NH|[IOUYCMNPT])?|E(CH|NG|NH|[OUCMNPT])?|IE(NG|[CMNPTU])|I(CH|NH|[AUCMNPT])?'
           '|O(NG|[ICMNPT])?|OA(CH|NG|NH|[IYCMNPT])?|OE[NOT]?|UA(NG|[NTY])?|UE(CH|NH|N)?|UO(NG|[CIMNPTU])?'
           '|U(NG|[IUCMNPT])?|UY(CH|EN|ET|NH|[ANTU])?|YE(NG|[MNTU])|Y)')


def dung_luhn(so):
    """Số kiểm tra (Luhn) ở cuối số thẻ có khớp không."""
    tong = 0
    for i, c in enumerate(reversed(so)):
        n = int(c) * (1 + i % 2)
        tong += n - 9 if n > 9 else n
    return tong % 10 == 0


_khoa_nap = threading.Lock()


def _nap():
    with _khoa_nap:                     # mở trang và chụp cùng lúc cũng chỉ nạp một lần
        return _nap_mo_hinh()


@lru_cache(maxsize=1)
def _nap_mo_hinh():
    """Nạp mô hình (khoảng 1-2 giây, một lần cho mỗi lần chạy máy chủ)."""
    import onnxruntime as ort
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 2        # nhanh tương đương 4 luồng, tốn 1/4 CPU → chừa cho các trang khác
    det, rec = (ort.InferenceSession(str(MO_HINH / f), opt, providers=['CPUExecutionProvider'])
                for f in ('det.onnx', 'rec_en.onnx'))
    ky_tu = [''] + rec.get_modelmeta().custom_metadata_map['character'].splitlines() + [' ']
    return det, rec, ky_tu


def _vung_chu(img, co):
    """Các khung (trái, trên, phải, dưới) có chữ trên ảnh."""
    det = _nap()[0]
    ty_le = co / max(img.size)
    w, h = (max(32, round(x * ty_le / 32) * 32) for x in img.size)
    x = np.asarray(img.resize((w, h), Image.BILINEAR), np.float32)[:, :, ::-1] / 255
    x = (x - np.array([.485, .456, .406], np.float32)) / np.array([.229, .224, .225], np.float32)
    co_chu = det.run(None, {det.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0, 0] > 0.3

    # Gộp các đoạn điểm liền nhau (theo dòng quét) thành từng khối
    khoi, truoc = [], []                # khối = [trái, trên, phải, dưới]
    for y in range(h):
        bien = np.flatnonzero(np.diff(np.concatenate(([0], co_chu[y].astype(np.int8), [0]))))
        nay = []
        for a, b in zip(bien[::2].tolist(), bien[1::2].tolist()):
            k = [a, y, b, y + 1]
            for a2, b2, k2 in truoc:
                while len(k2) == 5:     # khối đã gộp vào khối khác
                    k2 = k2[4]
                if a < b2 and a2 < b and k2 is not k:
                    k[:4] = [min(k[0], k2[0]), min(k[1], k2[1]), max(k[2], k2[2]), max(k[3], k2[3])]
                    k2.append(k)
            nay.append((a, b, k))
            khoi.append(k)
        truoc = nay
    kq = []
    for k in khoi:
        if len(k) == 5 or k[2] - k[0] < 6 or k[3] - k[1] < 4:
            continue
        rong, cao = k[2] - k[0], k[3] - k[1]
        them = rong * cao * 0.8 / (rong + cao)      # mô hình trả vùng đã co lại → nới ra như bản gốc
        kq.append(((k[0] - them) * img.width / w, (k[1] - them) * img.height / h,
                   (k[2] + them) * img.width / w, (k[3] + them) * img.height / h))
    return kq


def _doc_dong(img):
    """Đọc chữ trong ảnh một dòng. Chữ cái AI không chắc trả về dạng chữ thường → _ten báo là chưa rõ."""
    _, rec, ky_tu = _nap()
    w = max(48, min(1600, round(img.width * 48 / img.height)))
    x = np.asarray(img.resize((w, 48), Image.BILINEAR), np.float32)[:, :, ::-1] / 127.5 - 1
    ma = rec.run(None, {rec.get_inputs()[0].name: x.transpose(2, 0, 1)[None]})[0][0]
    tin, ma = ma.max(1), ma.argmax(1)
    return ''.join(ky_tu[m] if tin[i] >= TIN_CAY else ky_tu[m].lower() for i, m in enumerate(ma) if m and (i == 0 or m != ma[i - 1])).strip()


def _doc_cac_dong(img, co):
    """[(giữa theo chiều dọc, [các cụm chữ từ trái sang phải], khung của dòng)] từ trên xuống.
    Khung cùng độ cao gộp thành một dòng; trong dòng, khung ở cách xa (vd. logo) là cụm riêng."""
    da_doc, cao_so = [], 0
    for x1, y1, x2, y2 in sorted(_vung_chu(img, co), key=lambda k: k[1] - k[3]):       # chữ to trước
        if y2 - y1 < 0.45 * cao_so:
            break                       # đã có số thẻ → khỏi đọc các dòng điều khoản chữ nhỏ (mặt sau thẻ)
        chu = _doc_dong(img.crop((round(x1), round(y1), round(x2), round(y2))))
        da_doc.append((x1, y1, x2, y2, chu))
        if not cao_so and _hop_le(_lay_so([chu])):
            cao_so = y2 - y1
    dong = []
    for x1, y1, x2, y2, chu in sorted(da_doc, key=lambda k: k[1] + k[3]):
        o = (x1, x2, chu)
        giua = (y1 + y2) / 2
        if dong and dong[-1][0] < giua < dong[-1][1]:
            dong[-1][2].append(o)
        else:
            dong.append((y1, y2, [o]))
    kq = []
    for a, b, o in dong:
        cum, het = [], None
        for x1, x2, chu in sorted(o):
            if het is not None and x1 - het < 1.5 * (b - a):
                cum[-1] += ' ' + chu
            else:
                cum.append(chu)
            het = x2
        kq.append(((a + b) / 2, cum, (min(k[0] for k in o), a, max(k[1] for k in o), b)))
    return kq


def _lay_so(cum):
    """Số thẻ trong một dòng (danh sách cụm chữ), hoặc ''. Thử từng cụm trước, rồi mới ghép cả dòng."""
    for chu in [*cum, ' '.join(cum)]:
        # Chỉ đổi chữ thành số ở từ có đa số là chữ số ("97O4"), không đổi chữ in cạnh số thẻ ("SID")
        so = ''.join(re.sub(r'\D', '', t.translate(CHU_THANH_SO)) for t in chu.split()
                     if sum(c.isdigit() for c in t) * 2 > len(t))
        if re.fullmatch(DANG_SO_THE, so) or (len(so) == 16 and _lech_dau_so(so)):
            return so
    return ''


def _lech_dau_so(so):
    """Đầu số lệch đúng 1 chữ số so với 9704 (đầu số mọi thẻ nội địa)."""
    return sum(a != b for a, b in zip(so, '9704')) == 1 and not re.fullmatch(DANG_SO_THE, so)


def _hop_le(so):
    return bool(re.fullmatch(DANG_SO_THE, so)) and dung_luhn(so)


def _so_the(dong, img):
    """(số thẻ, vị trí dòng, rõ). Rõ = đọc thẳng ra một số hợp lệ duy nhất, không phải sửa hay đọc lại."""
    ung_vien = [(so, y, khung) for y, cum, khung in dong if (so := _lay_so(cum))]
    if not ung_vien:
        return '', 0, False
    dung = [(so, y) for so, y, _ in ung_vien if _hop_le(so)]
    if dung:
        so, y = dung[0]
        # Thẻ nội địa của ngân hàng khác có thể dài 19 số: thấy 16 số thì chưa chắc đã đủ
        du_dai = not (so.startswith('9704') and not so.startswith('970405') and len(so) == 16)
        return so, y, du_dai and len({s for s, _ in dung}) == 1
    # Hoa văn, vệt sáng cắt ngang dãy số hay làm sai 1 chữ số → đọc lại riêng dòng số với vài cách cắt trên, dưới
    so, y, (x1, y1, x2, y2) = ung_vien[0]
    cao = y2 - y1
    doc_lai = [so] + [_lay_so([_doc_dong(img.crop((round(x1), round(y1 + a * cao), round(x2), round(y2 - b * cao))))])
                      for a, b in ((0.12, 0.06), (0, 0.12), (0.08, 0), (-0.08, -0.08))]
    dung = {s for d in doc_lai if d for s in ('9704' + d[4:] if _lech_dau_so(d) else d,) if _hop_le(s)}
    return (dung.pop() if len(dung) == 1 else so), y, False


def _tach_am_tiet(tu):
    """Chữ dính liền ("TRUONGTRUNG") → các âm tiết; tên không phải tiếng Việt hoặc đã đúng thì giữ nguyên."""
    if re.fullmatch(AM_TIET, tu) or len(tu) < 4:
        return [tu]
    for i in range(len(tu) - 2, 1, -1):         # âm tiết đầu dài nhất trước
        if re.fullmatch(AM_TIET, tu[:i]):
            sau = _tach_am_tiet(tu[i:])
            if all(re.fullmatch(AM_TIET, t) for t in sau):
                return [tu[:i]] + sau
    return [tu]


def _ten(dong, y_so):
    """(tên, rõ). Tên nằm gần số thẻ (mặt trước: bên dưới, mặt sau thẻ Success: ngay bên trên), cỡ chữ không quá nhỏ
    so với số thẻ như dòng điều khoản. Chữ dập nổi mờ hay bị đọc thành chữ thường, dính nhau hoặc lẫn ký tự rác
    → làm sạch và trả rõ = False để người dùng kiểm tra. Có hơn một cụm giống tên (khẩu hiệu, tên bị tách đôi)
    cũng là chưa rõ."""
    cao_so = next((k[3] - k[1] for y, _, k in dong if y == y_so), 0) or 1
    ung_vien = []
    for y, cum, khung in dong:
        for chu in cum:
            if any(c.isdigit() for c in chu):
                continue
            # Logo in sát tên ("TRAN VAN AN napas") → bỏ logo, giữ tên
            chu = re.sub(r'(?i)\s*\b(napas|visa|mastercard|jcb)\b\s*', ' ', chu).strip()
            tho = re.findall('[A-Z]+', chu.upper())
            tu = [a for t in tho if len(t) > 1 or t in 'AEIOUY'
                  for a in (_tach_am_tiet(t) if len(t) > 5 else [t])]    # từ ngắn như RANE là tên thật
            if not 2 <= len(tu) <= 7 or CHU_TREN_THE & set(tho) or 'BANK' in ''.join(tho) or len(''.join(tu)) < 4:
                continue
            xa = (y - y_so) / cao_so            # khoảng cách tới số thẻ, tính bằng chiều cao dòng số
            giong_ten = khung[3] - khung[1] > 0.45 * cao_so and -2 < xa < 4.5
            hoa = sum(c.isupper() for c in chu) > 0.6 * sum(c.isalpha() for c in chu)
            am_tiet = sum(bool(re.fullmatch(AM_TIET, t)) for t in tu)
            ung_vien.append((giong_ten, hoa, am_tiet >= 2, -abs(xa), ' '.join(tu), ' '.join(tu) == ' '.join(chu.split())))
    if not ung_vien:
        return '', False
    giong_ten, *_, ten, ro = max(ung_vien)
    return ten, ro and giong_ten and sum(u[0] for u in ung_vien) == 1


def _loai(so, chu):
    """Loại thẻ theo đầu số; thẻ nội địa theo chữ PLUS / SUCCESS nếu đọc được trên thẻ."""
    if so.startswith('9704'):
        return 'Nội địa Plus Success' if 'PLUS' in chu else 'Nội địa Success' if 'SUCCESS' in chu else 'Nội địa'
    if so[0] == '4':
        return 'Visa'
    if so[:2] in ('51', '52', '53', '54', '55') or 2221 <= int(so[:4]) <= 2720:
        return 'Mastercard'
    return 'JCB' if 3528 <= int(so[:4]) <= 3589 else 'Khác'


def _doc_mot_luot(img, co):
    dong = _doc_cac_dong(img, co)
    so, y, so_ro = _so_the(dong, img)
    if not so:
        return {'co_chu': any(sum(c.isalnum() for c in chu) > 2 for _, cum, _ in dong for chu in cum), 'so_the': '', 'so_ro': False, 'ho_ten': '', 'ten_ro': False, 'loai_the': '', 'hop_le': False}
    ten, ro = _ten(dong, y)
    return {'co_chu': True, 'so_the': so, 'so_ro': so_ro, 'ho_ten': ten, 'ten_ro': ro, 'hop_le': _hop_le(so),
            'loai_the': _loai(so, ' '.join(c for _, cum, _ in dong for c in cum).upper())}


def doc_the(img):
    """Ảnh mặt thẻ → {'so_the', 'so_ro', 'ho_ten', 'ten_ro', 'loai_the', 'hop_le'}; phần nào không đọc được thì để trống.
    'co_chu': ảnh có chữ hay không (không có = hộp trống, chưa đặt thẻ).

    Lượt đầu tìm chữ trên ảnh cỡ 640 (nhanh hơn 960 khoảng 3 lần). Chưa chắc chắn thì đọc kỹ lại ở cỡ 960,
    rồi thử thẻ đặt ngược; không thấy số thẻ thì thử thẻ dọc."""
    img = img.convert('RGB')
    tot = {}
    for goc, co in ((0, 640), (0, 960), (180, 640), (90, 640), (270, 640)):
        if goc > 180 and tot['so_the']:
            break
        kq = _doc_mot_luot(img.rotate(goc, expand=True) if goc else img, co)
        if kq['so_ro'] and kq['ten_ro'] or not (tot or kq)['co_chu']:      # hộp trống: khỏi thử tiếp
            return kq
        tot = max(tot or kq, kq, key=lambda k: (k['so_ro'], k['hop_le'], bool(k['so_the']), k['ten_ro'], bool(k['ho_ten'])))
    return tot


def _phuc_vu():
    """Nhận ảnh qua stdin (4 byte độ dài + nội dung), trả mỗi ảnh một dòng JSON. Máy chủ web tắt thì stdin đóng, tự thoát."""
    vao, ra = sys.stdin.buffer, sys.stdout.buffer
    _nap()
    while dau := vao.read(4):
        anh = vao.read(int.from_bytes(dau, 'big'))
        try:
            kq = doc_the(Image.open(io.BytesIO(anh)))
        except Exception as e:
            kq = {'loi': type(e).__name__}
        ra.write(json.dumps(kq).encode() + b'\n')
        ra.flush()


if __name__ == '__main__':
    _phuc_vu()
