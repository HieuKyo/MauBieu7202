"""Xuất một cách làm ra file Word (.docx): tiêu đề, thông tin, các bước kèm lưu ý và ảnh."""
import io

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

RONG_ANH_CM = 15


def _anh_cho_word(hinh):
    """Trả về luồng ảnh Word đọc được (đổi sang PNG nếu là định dạng Word không hỗ trợ, VD webp)."""
    with hinh.anh.open('rb') as f:
        du_lieu = f.read()
    img = Image.open(io.BytesIO(du_lieu))
    if img.format in ('PNG', 'JPEG', 'GIF', 'BMP'):
        return io.BytesIO(du_lieu), img.width
    out = io.BytesIO()
    img.convert('RGB').save(out, 'PNG')
    out.seek(0)
    return out, img.width


def tao_file_word(cach_lam):
    doc = Document()
    for s in doc.sections:
        s.left_margin, s.right_margin = Cm(3), Cm(2)
        s.top_margin = s.bottom_margin = Cm(2)
    style = doc.styles['Normal']
    style.font.name = 'Times New Roman'
    style.font.size = Pt(13)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(cach_lam.tieu_de.upper())
    r.bold = True
    r.font.size = Pt(14)

    nguoi = cach_lam.nguoi_tao.get_full_name() or cach_lam.nguoi_tao.username
    thong_tin = [
        ('Nghiệp vụ', cach_lam.get_nhom_display()),
        ('Người soạn', nguoi),
        ('Cập nhật', cach_lam.ngay_sua.strftime('%d/%m/%Y')),
    ]
    if cach_lam.ngay_hieu_luc:
        thong_tin.append(('Ngày hiệu lực', cach_lam.ngay_hieu_luc.strftime('%d/%m/%Y')))
    if cach_lam.can_cu:
        thong_tin.append(('Căn cứ', cach_lam.can_cu))
    for nhan, gia_tri in thong_tin:
        p = doc.add_paragraph()
        p.add_run(f'{nhan}: ').bold = True
        p.add_run(gia_tri)
    if cach_lam.mo_ta:
        p = doc.add_paragraph(cach_lam.mo_ta)
        p.runs[0].italic = True

    for i, buoc in enumerate(cach_lam.cac_buoc.prefetch_related('hinh_anh'), start=1):
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(12)
        r = h.add_run(f'Bước {i}')
        r.bold = True
        r.font.color.rgb = RGBColor(0xAE, 0x1C, 0x3F)
        if buoc.noi_dung:
            doc.add_paragraph(buoc.noi_dung)
        if buoc.luu_y:
            p = doc.add_paragraph()
            p.add_run('Lưu ý: ').bold = True
            r = p.add_run(buoc.luu_y)
            r.italic = True
        for hinh in buoc.hinh_anh.all():
            try:
                luong, rong_px = _anh_cho_word(hinh)
            except (OSError, ValueError):
                continue  # file ảnh mất/hỏng → bỏ qua, vẫn xuất phần chữ
            # Ảnh nhỏ giữ cỡ gốc (96 dpi), ảnh lớn thu về vừa khổ giấy
            rong = min(Cm(RONG_ANH_CM), Cm(rong_px / 96 * 2.54))
            doc.add_picture(luong, width=rong)
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER

    out = io.BytesIO()
    doc.save(out)
    out.seek(0)
    return out
