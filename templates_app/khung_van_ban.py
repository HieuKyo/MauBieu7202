"""
Tạo khung văn bản hành chính đúng thể thức NĐ 30/2020/NĐ-CP (Phụ lục I, III): phần đầu (tên cơ quan,
Quốc hiệu – Tiêu ngữ, số ký hiệu, địa danh ngày tháng, dấu khẩn/mật), tên loại + trích yếu (hoặc V/v với
công văn), Kính gửi, nội dung, chữ ký, nơi nhận, số trang. Tên cơ quan / người ký lấy từ Cấu hình chi nhánh.
"""
import io
import re
from datetime import date

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Mm, Pt

from .van_ban_service import QUOC_HIEU, TIEU_NGU

CO_QUAN_CHU_QUAN = 'NGÂN HÀNG NÔNG NGHIỆP VÀ PHÁT TRIỂN NÔNG THÔN VIỆT NAM'

# Tên loại văn bản → chữ viết tắt trong số ký hiệu (NĐ 30, Phụ lục III). Công văn: không có tên loại.
LOAI_VAN_BAN = {
    'cong_van': ('Công văn', ''),
    'quyet_dinh': ('Quyết định', 'QĐ'),
    'thong_bao': ('Thông báo', 'TB'),
    'to_trinh': ('Tờ trình', 'TTr'),
    'bao_cao': ('Báo cáo', 'BC'),
    'ke_hoach': ('Kế hoạch', 'KH'),
    'chuong_trinh': ('Chương trình', 'CTr'),
    'huong_dan': ('Hướng dẫn', 'HD'),
    'giay_moi': ('Giấy mời', 'GM'),
    'giay_gioi_thieu': ('Giấy giới thiệu', 'GGT'),
    'bien_ban': ('Biên bản', 'BB'),
}
QUYEN_HAN = ['', 'TM.', 'KT.', 'Q.', 'TL.', 'TUQ.']
KHAN = ['', 'KHẨN', 'THƯỢNG KHẨN', 'HỎA TỐC']
MAT = ['', 'MẬT', 'TỐI MẬT', 'TUYỆT MẬT']

RONG_TRANG = 165  # mm: A4 210 − lề trái 30 − lề phải 15


def _chu(p, text, co, dam=False, nghieng=False, hoa=False, gach=False):
    r = p.add_run(text.upper() if hoa else text)
    r.font.name = 'Times New Roman'
    r._element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), 'Times New Roman')
    r.font.size, r.bold, r.italic, r.underline = Pt(co), dam, nghieng, gach
    return r


def _doan(cha, text='', co=14, can=WD_ALIGN_PARAGRAPH.CENTER, truoc=0, sau=0, **kw):
    """Thêm đoạn vào tài liệu / ô bảng (ô bảng mới tạo có sẵn 1 đoạn trống → dùng lại đoạn đó)."""
    ps = cha.paragraphs
    moi_tao = hasattr(cha, '_tc') and len(ps) == 1 and not ps[0].runs
    p = ps[0] if moi_tao else cha.add_paragraph()
    p.alignment = can
    p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(truoc), Pt(sau)
    p.paragraph_format.line_spacing = 1.0
    if text:
        _chu(p, text, co, **kw)
    return p


def _ke_ngang(cha, dai_mm, rong_mm):
    """Đường kẻ ngang nét liền ở giữa, dài dai_mm (viền dưới của đoạn trống có thụt hai bên)."""
    p = cha.add_paragraph()
    pf = p.paragraph_format
    pf.left_indent = pf.right_indent = Mm(max(0, (rong_mm - dai_mm) / 2))
    pf.space_before = pf.space_after = Pt(0)
    pf.line_spacing = Pt(2)
    bd = OxmlElement('w:pBdr')
    bot = OxmlElement('w:bottom')
    for k, v in (('w:val', 'single'), ('w:sz', '6'), ('w:space', '1'), ('w:color', 'auto')):
        bot.set(qn(k), v)
    bd.append(bot)
    p._p.get_or_add_pPr().append(bd)


def _khung(p):
    bd = OxmlElement('w:pBdr')
    for canh in ('top', 'left', 'bottom', 'right'):
        el = OxmlElement(f'w:{canh}')
        for k, v in (('w:val', 'single'), ('w:sz', '6'), ('w:space', '1'), ('w:color', 'auto')):
            el.set(qn(k), v)
        bd.append(el)
    p._p.get_or_add_pPr().append(bd)


def _bang_khong_vien(doc, rong):
    t = doc.add_table(rows=1, cols=len(rong))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for i, w in enumerate(rong):
        t.columns[i].width = Mm(w)
        t.cell(0, i).width = Mm(w)
    return t


def _ngay_thang(dia_danh, ngay):
    if not ngay:
        return f'{dia_danh}, ngày     tháng     năm {date.today().year}'
    thang = f'{ngay.month:02d}' if ngay.month <= 2 else str(ngay.month)
    return f'{dia_danh}, ngày {ngay.day:02d} tháng {thang} năm {ngay.year}'


def _noi_nhan(dong):
    """Chuẩn hóa danh sách nơi nhận: mỗi dòng bắt đầu "- ", kết thúc ";", dòng cuối kết thúc "."."""
    ds = [re.sub(r'^[-–•+]\s*', '', x.strip()).rstrip(' ;.,') for x in dong if x.strip()]
    return [f'- {x}{"." if i == len(ds) - 1 else ";"}' for i, x in enumerate(ds)]


def tao_khung(d):
    """d: dict các trường của form (xem view). → bytes .docx."""
    co = int(d.get('co_chu') or 14)
    co_nho = 12 if co == 13 else 13  # Quốc hiệu, tên cơ quan, chức vụ ký: 12–13
    ten_loai, viet_tat = LOAI_VAN_BAN.get(d.get('loai'), LOAI_VAN_BAN['cong_van'])
    cong_van = d.get('loai', 'cong_van') == 'cong_van'

    doc = Document()
    doc.core_properties.author = doc.core_properties.last_modified_by = ''
    st = doc.styles['Normal']
    st.font.name, st.font.size = 'Times New Roman', Pt(co)
    st.element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), 'Times New Roman')
    s = doc.sections[0]
    s.page_width, s.page_height = Mm(210), Mm(297)
    s.top_margin, s.bottom_margin, s.left_margin, s.right_margin = Mm(20), Mm(20), Mm(30), Mm(15)
    s.different_first_page_header_footer = True  # NĐ 30: không hiện số trang thứ nhất
    hp = s.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fld = OxmlElement('w:fldSimple')
    fld.set(qn('w:instr'), ' PAGE ')
    fld.append(_chu(hp, '2', co)._element)
    hp._p.append(fld)

    # ---- Phần đầu: bảng 2 cột không viền ----
    t = _bang_khong_vien(doc, [65, 100])
    trai, phai = t.cell(0, 0), t.cell(0, 1)
    chu_quan = (d.get('co_quan_chu_quan') or '').strip()
    if chu_quan:
        _doan(trai, chu_quan, co_nho, hoa=True)
    _doan(trai, (d.get('co_quan_ban_hanh') or '').strip(), co_nho, dam=True, hoa=True, gach=True)
    ky_hieu = (d.get('ky_hieu') or '').strip()
    if viet_tat and not ky_hieu.startswith(viet_tat):
        ky_hieu = f'{viet_tat}-{ky_hieu}' if ky_hieu else viet_tat
    so = (d.get('so') or '').strip() or '      '
    _doan(trai, f'Số: {so}/{ky_hieu}' if ky_hieu else f'Số: {so}', 13, truoc=6)
    if cong_van and d.get('trich_yeu'):
        _doan(trai, f'V/v {d["trich_yeu"].strip()}', 12, truoc=3)
    for dau in (d.get('khan'), d.get('mat')):
        if dau:
            p = _doan(trai, dau, 13, dam=True, truoc=6)
            _khung(p)
    _doan(phai, QUOC_HIEU, co_nho, dam=True)
    _doan(phai, TIEU_NGU, co, dam=True, gach=True)
    _doan(phai, _ngay_thang((d.get('dia_danh') or '').strip() or '……', d.get('ngay')), co, nghieng=True, truoc=6)

    # ---- Tên loại + trích yếu ----
    if not cong_van:
        _doan(doc, ten_loai, co, dam=True, hoa=True, truoc=18)
        if d.get('trich_yeu'):
            _doan(doc, d['trich_yeu'].strip(), co, dam=True)
        _ke_ngang(doc, RONG_TRANG / 3, RONG_TRANG)
    kinh_gui = [x.strip() for x in (d.get('kinh_gui') or '').splitlines() if x.strip()]
    if kinh_gui:
        if len(kinh_gui) == 1:
            p = _doan(doc, '', co, truoc=12)
            _chu(p, f'Kính gửi: {kinh_gui[0]}', co)
        else:
            _doan(doc, 'Kính gửi:', co, truoc=12)
            for x in kinh_gui:
                _doan(doc, f'- {x.lstrip("-– ")}', co, can=WD_ALIGN_PARAGRAPH.LEFT).paragraph_format.left_indent = Cm(4.5)

    # ---- Nội dung ----
    noi_dung = [x.strip() for x in (d.get('noi_dung') or '').splitlines() if x.strip()] or ['……']
    for i, x in enumerate(noi_dung):
        p = _doan(doc, x, co, can=WD_ALIGN_PARAGRAPH.JUSTIFY, truoc=12 if i == 0 else 0, sau=6)
        p.paragraph_format.first_line_indent = Cm(1.27)
        p.paragraph_format.line_spacing = 1.15

    # ---- Nơi nhận + chữ ký ----
    t = _bang_khong_vien(doc, [80, 85])
    trai, phai = t.cell(0, 0), t.cell(0, 1)
    nn = _noi_nhan((d.get('noi_nhan') or '').splitlines())
    p = _doan(trai, 'Nơi nhận:', 12, can=WD_ALIGN_PARAGRAPH.LEFT, dam=True, nghieng=True, truoc=6)
    for x in nn:
        _doan(trai, x, 11, can=WD_ALIGN_PARAGRAPH.LEFT)
    quyen, cv_tren, cv = (d.get('quyen_han') or ''), (d.get('chuc_vu_tren') or '').strip(), (d.get('chuc_vu') or '').strip()
    if quyen and cv_tren:
        _doan(phai, f'{quyen} {cv_tren}', co_nho, dam=True, hoa=True, truoc=6)
        if cv:
            _doan(phai, cv, co_nho, dam=True, hoa=True)
    elif cv:
        _doan(phai, cv, co_nho, dam=True, hoa=True, truoc=6)
    for _ in range(4):
        phai.add_paragraph()
    if d.get('ho_ten'):
        _doan(phai, d['ho_ten'].strip(), co, dam=True)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
