"""
Kiểm tra / sửa thể thức các KHỐI của văn bản (NĐ 30/2020, Phụ lục I):
- font cũ TCVN3 / VNI → Unicode                          (mục lỗi 'font_cu')
- tên loại văn bản + trích yếu (QUYẾT ĐỊNH, TỜ TRÌNH…)  ('khoi:ten_loai')
- trích yếu công văn "V/v …"                           ('khoi:vv')
- "Nơi nhận" và danh sách nơi nhận                     ('khoi:noi_nhan')
- bố cục in 2 mặt: lề đối xứng (mirror margins)        (tùy chọn khi sửa, không phải lỗi)
"""
import re

from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from .font_cu import chuyen_unicode, la_font_hoa, loai_font_cu
from .van_ban_service import (LE, VACH_RE, NguCanh, _cac_dong, _dat_font, _duong_ke, _iter_doan, _khong_dau,
                              _kt_dinh_dang, _la_in_hoa, _muc, _runs, _sua_dinh_dang, _tach_run_theo_dong,
                              _kiem_tra_dau_van_ban, _text, chen_ppr, thay_doan)

# ==============================================================================
# FONT CŨ TCVN3 / VNI
# ==============================================================================


def runs_font_cu(nc, p):
    """[(run, loại 'tcvn3'/'vni', tên font)] các run có chữ dùng font cũ trong đoạn."""
    out = []
    for r in _runs(p):
        if ''.join(r.xpath('./w:t/text()')).strip():
            ten = nc.font(r, p)
            loai = loai_font_cu(ten)
            if loai:
                out.append((r, loai, ten))
    return out


def kiem_tra_font_cu(nc, doan):
    dem, fonts, idxs = 0, set(), []
    for idx, (p, _) in enumerate(doan):
        ds = runs_font_cu(nc, p)
        if ds:
            dem += 1
            idxs.append(idx)
            fonts.update(f'{t} ({"TCVN3" if l == "tcvn3" else "VNI"})' for _, l, t in ds)
    if not dem:
        return []
    return [_muc('font_cu', 'chung', idxs, [
        f'Văn bản dùng font cũ {", ".join(sorted(fonts))} ở {dem} đoạn — chuyển sang Unicode (Times New Roman). '
        'Chính tả của các đoạn này chưa được kiểm tra: tải file đã chuyển rồi kiểm tra lại.'])]


def sua_font_cu(doc):
    nc = NguCanh(doc)
    for p, _ in _iter_doan(doc.element.body):
        for r, loai, ten in runs_font_cu(nc, p):
            hoa = la_font_hoa(ten)
            for t in r.xpath('./w:t'):
                t.text = chuyen_unicode(t.text or '', loai, hoa)
            _dat_font(r.get_or_add_rPr().get_or_add_rFonts())


def doan_co_font_cu(doc):
    """Chỉ số các đoạn có chữ font cũ (bỏ qua khi kiểm tra chính tả — chữ chưa phải Unicode)."""
    nc = NguCanh(doc)
    return {idx for idx, (p, _) in enumerate(_iter_doan(doc.element.body)) if runs_font_cu(nc, p)}


# ==============================================================================
# IN 2 MẶT: LỀ ĐỐI XỨNG
# ==============================================================================

# Các phần tử đứng TRƯỚC w:mirrorMargins trong settings.xml (theo lược đồ OOXML) — chèn đúng thứ tự
TRUOC_MIRROR = ('writeProtection', 'view', 'zoom', 'removePersonalInformation', 'removeDateAndTime',
                'doNotDisplayPageBoundaries', 'displayBackgroundShape', 'printPostScriptOverText',
                'printFractionalCharacterWidth', 'printFormsData', 'embedTrueTypeFonts', 'embedSystemFonts',
                'saveSubsetFonts', 'saveFormsData')


def dat_hai_mat(doc):
    """Bật lề đối xứng (lề trái = lề trong 30mm, lề phải = lề ngoài 15mm khi lề đang sai quy định)."""
    st = doc.settings.element
    if st.find(qn('w:mirrorMargins')) is None:
        vt = 0
        for i, c in enumerate(st):
            if c.tag in {qn(f'w:{t}') for t in TRUOC_MIRROR}:
                vt = i + 1
        st.insert(vt, OxmlElement('w:mirrorMargins'))
    for s in doc.sections:
        for attr in ('left_margin', 'right_margin'):
            _, lo, hi, dat = LE[attr]
            v = getattr(s, attr)
            if v is None or not lo - 0.5 <= v / 36000 <= hi + 0.5:
                setattr(s, attr, Mm(dat))


def co_hai_mat(doc):
    return doc.settings.element.find(qn('w:mirrorMargins')) is not None


# ==============================================================================
# TÊN LOẠI VĂN BẢN + TRÍCH YẾU, "V/v", NƠI NHẬN
# ==============================================================================

TEN_LOAI = {_khong_dau(x) for x in (
    'QUYẾT ĐỊNH', 'NGHỊ QUYẾT', 'CHỈ THỊ', 'QUY CHẾ', 'QUY ĐỊNH', 'THÔNG CÁO', 'THÔNG BÁO', 'HƯỚNG DẪN',
    'CHƯƠNG TRÌNH', 'KẾ HOẠCH', 'PHƯƠNG ÁN', 'ĐỀ ÁN', 'DỰ ÁN', 'BÁO CÁO', 'BIÊN BẢN', 'TỜ TRÌNH', 'HỢP ĐỒNG',
    'CÔNG ĐIỆN', 'BẢN GHI NHỚ', 'BẢN THỎA THUẬN', 'BẢN THOẢ THUẬN', 'GIẤY ỦY QUYỀN', 'GIẤY UỶ QUYỀN',
    'GIẤY MỜI', 'GIẤY GIỚI THIỆU', 'GIẤY NGHỈ PHÉP', 'PHIẾU GỬI', 'PHIẾU CHUYỂN', 'PHIẾU BÁO', 'THƯ CÔNG')}
GIOI_HAN_TEN_LOAI = 60  # tên loại nằm ở phần đầu văn bản


DAU_KHAN_MAT = {_khong_dau(x) for x in ('HỎA TỐC', 'HOẢ TỐC', 'THƯỢNG KHẨN', 'KHẨN', 'MẬT', 'TỐI MẬT', 'TUYỆT MẬT')}


def _tim_ten_loai(doan, dong, dau):
    """Chỉ số dòng tên loại văn bản (ngoài bảng, ngoài phần đầu): tên loại trong danh sách (QUYẾT ĐỊNH, BÁO CÁO…);
    hoặc tiêu đề in hoa ngắn (≤ 8 từ, không kết thúc bằng dấu câu) là dòng chữ đầu tiên sau phần đầu văn bản
    ("VĂN BẢN CHỈ ĐẠO"). → None nếu không có."""
    dau_tien = True
    for i, d in enumerate(dong):
        t = d['text'].strip()
        if not t or d['idx'] in dau or doan[d['idx']][1]:
            continue
        k = _khong_dau(t)
        if k in TEN_LOAI:
            return i
        if k in DAU_KHAN_MAT:
            continue
        if dau_tien and _la_in_hoa(d) and len(t.split()) <= 8 and t[-1] not in '.:;,' and not VACH_RE.fullmatch(t) \
                and not k.startswith(('kinh gui', 'can cu')):
            return i
        dau_tien = False
    return None


def _dong_khac_rong(dong, i):
    for j in range(i + 1, len(dong)):
        if dong[j]['text'].strip():
            return j
    return None


def kiem_tra_khoi(nc, doan, dau):
    """Các mục lỗi: tên loại + trích yếu, V/v, Nơi nhận. dau: đoạn thuộc phần đầu (Quốc hiệu…)."""
    out = []
    dong = _cac_dong(nc, doan, GIOI_HAN_TEN_LOAI)
    # ---- Tên loại + trích yếu (ngoài bảng phần đầu) ----
    i = _tim_ten_loai(doan, dong, dau)
    for i in ([i] if i is not None else []):
        d = dong[i]
        loi = ([] if _la_in_hoa(d) else ['Tên loại văn bản: viết chữ in hoa']) \
            + _kt_dinh_dang(nc, d, 'Tên loại văn bản', 13, 14, True, False)
        j = _dong_khac_rong(dong, i)
        idxs = [d['idx']]
        if j is not None and len(dong[j]['text'].strip()) < 250 and not VACH_RE.fullmatch(dong[j]['text'].strip()) \
                and not _khong_dau(dong[j]['text']).startswith(('can cu', 'kinh gui')):
            tr = dong[j]
            idxs.append(tr['idx'])
            loi += _kt_dinh_dang(nc, tr, 'Trích yếu', 13, 14, True, False)
            if _duong_ke(nc, dong, j) == 'thieu':
                loi.append('Thiếu đường kẻ ngang dưới trích yếu')
        if loi:
            out.append(_muc('khoi:ten_loai', 'khoi', idxs, loi))
        break
    # ---- "V/v" của công văn (trong bảng phần đầu) ----
    for d in dong:
        if doan[d['idx']][1] and _khong_dau(d['text'].strip()).startswith('v/v'):
            loi = _kt_dinh_dang(nc, d, 'Trích yếu công văn (V/v)', 12, 13, False, False)
            if loi:
                out.append(_muc('khoi:vv', 'khoi', [d['idx']], loi))
            break
    # ---- Nơi nhận ----
    nn = _tim_noi_nhan(nc, doan)
    if nn:
        tieu_de, ds = nn
        loi = _kt_dinh_dang(nc, tieu_de, '"Nơi nhận"', 12, 12, True, True, can_giua=False)
        if tieu_de['text'].strip() not in ('Nơi nhận:', 'Nơi nhận :'):
            loi.append('"Nơi nhận:" viết chữ thường, có dấu hai chấm')
        for k, d in enumerate(ds):
            t = d['text'].strip()
            loi += _kt_dinh_dang(nc, d, 'Danh sách nơi nhận', 11, 11, False, False, can_giua=False)
            if not t.startswith('-'):
                loi.append('Mỗi nơi nhận bắt đầu bằng gạch đầu dòng "-"')
            cuoi = k == len(ds) - 1
            if cuoi and not t.endswith('.'):
                loi.append('Dòng cuối nơi nhận kết thúc bằng dấu chấm (.)')
            elif not cuoi and not t.endswith(';'):
                loi.append('Mỗi nơi nhận kết thúc bằng dấu chấm phẩy (;)')
        loi = list(dict.fromkeys(loi))
        if loi:
            out.append(_muc('khoi:noi_nhan', 'khoi', [tieu_de['idx']] + [d['idx'] for d in ds], loi))
    return out


def _tim_noi_nhan(nc, doan):
    """→ (dòng "Nơi nhận:", [các dòng nơi nhận]) — các dòng sau "Nơi nhận" trong cùng ô bảng (hoặc tới dòng
    trống đầu tiên nếu ngoài bảng); None nếu không có."""
    for idx, (p, trong_bang) in enumerate(doan):
        if not _khong_dau(_text(p).strip()).startswith('noi nhan'):
            continue
        o = p.xpath('ancestor::w:tc[1]')
        if o:
            chi_so = [k for k, (q, _) in enumerate(doan) if q.xpath('ancestor::w:tc[1]')[:1] == o]
        else:
            chi_so = list(range(idx, min(idx + 30, len(doan))))
        dong = _cac_dong(nc, doan, chi_so=chi_so)
        dau = next(i for i, d in enumerate(dong) if _khong_dau(d['text'].strip()).startswith('noi nhan'))
        ds = []
        for d in dong[dau + 1:]:
            if not d['text'].strip():
                if ds and not o:
                    break
                continue
            ds.append(d)
        return dong[dau], ds
    return None


def sua_khoi(doc, chon, co_chu):
    nc = NguCanh(doc)
    doan = list(_iter_doan(doc.element.body))
    if 'khoi:ten_loai' in chon:
        for p, _ in doan[:GIOI_HAN_TEN_LOAI]:
            _tach_run_theo_dong(p)
        dong = _cac_dong(nc, doan, GIOI_HAN_TEN_LOAI)
        i = _tim_ten_loai(doan, dong, _kiem_tra_dau_van_ban(nc, doan)[1])
        for i in ([i] if i is not None else []):
            d = dong[i]
            _sua_dinh_dang(nc, d, 13, 14, co_chu, True, False, in_hoa=None if _la_in_hoa(d) else True)
            j = _dong_khac_rong(dong, i)
            if j is not None and len(dong[j]['text'].strip()) < 250 and not VACH_RE.fullmatch(dong[j]['text'].strip()) \
                    and not _khong_dau(dong[j]['text']).startswith(('can cu', 'kinh gui')):
                _sua_dinh_dang(nc, dong[j], 13, 14, co_chu, True, False)
                if _duong_ke(nc, dong, j) == 'thieu':
                    _them_ke_duoi(dong[j]['p'])
            break
    if 'khoi:vv' in chon:
        for p, _ in doan[:GIOI_HAN_TEN_LOAI]:
            _tach_run_theo_dong(p)
        for d in _cac_dong(nc, doan, GIOI_HAN_TEN_LOAI):
            if doan[d['idx']][1] and _khong_dau(d['text'].strip()).startswith('v/v'):
                _sua_dinh_dang(nc, d, 12, 13, 13 if co_chu == 14 else 12, False, False)
                break
    if 'khoi:noi_nhan' in chon:
        _sua_noi_nhan(doc)


def _them_ke_duoi(p):
    """Thêm đường kẻ ngang nét liền (≈1/3 dòng, ở giữa) ngay dưới đoạn trích yếu."""
    moi = OxmlElement('w:p')
    p.addnext(moi)
    para = Paragraph(moi, None)
    pf = para.paragraph_format
    pf.left_indent = pf.right_indent = Mm(55)
    pf.space_before = pf.space_after = Pt(0)
    pf.line_spacing = Pt(2)
    bd = OxmlElement('w:pBdr')
    bot = OxmlElement('w:bottom')
    for k, v in (('w:val', 'single'), ('w:sz', '6'), ('w:space', '1'), ('w:color', 'auto')):
        bot.set(qn(k), v)
    bd.append(bot)
    chen_ppr(moi.get_or_add_pPr(), bd)  # pBdr phải đứng trước spacing/ind — sai thứ tự Word không mở được


def _sua_noi_nhan(doc):
    nc = NguCanh(doc)
    doan = list(_iter_doan(doc.element.body))
    for p, _ in doan:
        _tach_run_theo_dong(p)
    nn = _tim_noi_nhan(nc, doan)
    if not nn:
        return
    tieu_de, ds = nn
    # Sửa chữ: "Nơi nhận:", "- " đầu dòng, ";" / "." cuối dòng (sửa từ dòng cuối lên để vị trí không lệch)
    sua = {}
    for k, d in enumerate(ds):
        t = d['text']
        dau_bd = d['bd'] + len(t) - len(t.lstrip())
        t_gon = t.strip()
        if not t_gon:
            continue
        dau_cuoi = '.' if k == len(ds) - 1 else ';'
        m = re.search(r'[\s;.,]*$', t)
        cuoi_bd, cuoi_kt = d['bd'] + m.start(), d['bd'] + len(t)
        if not t_gon.endswith(dau_cuoi):
            if cuoi_kt > cuoi_bd:
                sua.setdefault(d['idx'], []).append((cuoi_bd, cuoi_kt, dau_cuoi))
            else:
                ky_cuoi = d['bd'] + len(t.rstrip()) - 1  # thay ký tự cuối bằng chính nó + dấu
                sua.setdefault(d['idx'], []).append((ky_cuoi, ky_cuoi + 1, t.rstrip()[-1] + dau_cuoi))
        if not t_gon.startswith('-'):
            m2 = re.match(r'[–•+*]\s*', t_gon)
            if m2:
                sua.setdefault(d['idx'], []).append((dau_bd, dau_bd + m2.end(), '- '))
            else:
                sua.setdefault(d['idx'], []).append((dau_bd, dau_bd + 1, '- ' + t_gon[0]))
    for idx, ds_sua in sua.items():
        thay_doan(doan[idx][0], ds_sua)
    # Định dạng (đọc lại các dòng sau khi sửa chữ)
    nn = _tim_noi_nhan(nc, doan)
    tieu_de, ds = nn
    t = tieu_de['text']
    if t.strip() not in ('Nơi nhận:', 'Nơi nhận :'):
        bd = tieu_de['bd'] + len(t) - len(t.lstrip())
        thay_doan(tieu_de['p'], [(bd, bd + len(t.strip()), 'Nơi nhận:')])
        nn = _tim_noi_nhan(nc, doan)
        tieu_de, ds = nn
    _sua_runs(nc, tieu_de, 12, dam=True, nghieng=True)
    for d in ds:
        _sua_runs(nc, d, 11, dam=False, nghieng=False)


def _sua_runs(nc, d, co, dam, nghieng):
    for r in d['runs']:
        f = Run(r, None).font
        f.size, f.bold, f.italic = Pt(co), dam, nghieng

