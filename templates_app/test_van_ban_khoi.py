"""Test: font cũ TCVN3/VNI → Unicode, in 2 mặt (lề đối xứng), tên loại + trích yếu, V/v, Nơi nhận."""
import json

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Pt

from . import chinh_ta_service as ct
from . import van_ban_service as vb
from .font_cu import chuyen_unicode, loai_font_cu
from .test_van_ban import DAI, _mo


def _keys(doc):
    return {m['key']: m for m in vb.kiem_tra(doc)}


def _docx_font_cu():
    d = Document()
    for chu, font in (('Céng hßa x· héi chñ nghÜa ViÖt Nam', '.VnTime'),
                      ('ng©n hµng n«ng nghiÖp', '.VnTimeH'),
                      ('Coäng hoøa xaõ hoäi chuû nghóa Vieät Nam', 'VNI-Times')):
        r = d.add_paragraph().add_run(chu)
        r.font.name = font
    return _mo(vb.luu_docx(d))


class FontCuTests(TestCase):
    def test_bang_ma(self):
        self.assertEqual(chuyen_unicode('§éc lËp - Tù do - H¹nh phóc', 'tcvn3'), 'Độc lập - Tự do - Hạnh phúc')
        self.assertEqual(chuyen_unicode('Ñoäc laäp - Töï do - Haïnh phuùc', 'vni'), 'Độc lập - Tự do - Hạnh phúc')
        self.assertEqual(chuyen_unicode('ViÖt', 'tcvn3', hoa=True), 'VIỆT')
        self.assertEqual((loai_font_cu('.VnTimeH'), loai_font_cu('VNI-Helve'), loai_font_cu('Arial')),
                         ('tcvn3', 'vni', None))

    def test_phat_hien_va_chuyen(self):
        doc = _docx_font_cu()
        k = _keys(doc)
        self.assertIn('font_cu', k)
        self.assertFalse(any(x.startswith('font:') for x in k))  # không báo "Font chữ" thường cho font cũ
        self.assertEqual(ct.van_ban_doan(doc), ['', '', ''])     # không soát chính tả chữ chưa phải Unicode
        vb.chuan_hoa(doc, {'font_cu'})
        self.assertEqual([p.text for p in doc.paragraphs], [
            'Cộng hòa xã hội chủ nghĩa Việt Nam', 'NGÂN HÀNG NÔNG NGHIỆP', 'Cộng hòa xã hội chủ nghĩa Việt Nam'])
        self.assertEqual({r.font.name for p in doc.paragraphs for r in p.runs}, {'Times New Roman'})
        self.assertNotIn('font_cu', _keys(_mo(vb.luu_docx(doc))))

    def test_sua_font_thuong_khong_lam_hong_font_cu(self):
        doc = _docx_font_cu()
        vb.chuan_hoa(doc, {'font:0', 'font:1', 'font:2'})
        self.assertEqual(doc.paragraphs[0].runs[0].font.name, '.VnTime')


class HaiMatTests(TestCase):
    def test_le_doi_xung(self):
        d = Document()
        d.add_paragraph('Nội dung' + DAI)
        doc = _mo(vb.luu_docx(d))
        vb.chuan_hoa(doc, set(), hai_mat=True)
        st = doc.settings.element
        mm = st.find(qn('w:mirrorMargins'))
        self.assertIsNotNone(mm)
        truoc = [c.tag.split('}')[1] for c in list(st)[:list(st).index(mm)]]
        self.assertTrue(set(truoc) <= {'writeProtection', 'view', 'zoom', 'removePersonalInformation',
                                       'removeDateAndTime', 'doNotDisplayPageBoundaries', 'displayBackgroundShape'})
        s = _mo(vb.luu_docx(doc)).sections[0]
        self.assertTrue(30 <= round(s.left_margin.mm) <= 35 and 15 <= round(s.right_margin.mm) <= 20)  # lề trong / lề ngoài

    def test_tai_ve_in_2_mat(self):
        self.client.force_login(User.objects.create_user('u1', password='x'))
        d = Document()
        d.add_paragraph('Nội dung' + DAI)
        r = self.client.post(reverse('van_ban_xu_ly'), {
            'docx_file': SimpleUploadedFile('a.docx', vb.luu_docx(d)), 'chinh_ta_ai': '0'}).json()
        tai = self.client.post(reverse('van_ban_tai_ve', args=[r['token']]),
                               {'chon': json.dumps({'sua': []}), 'bo_cuc': '2_mat'})
        doc = _mo(b''.join(tai.streaming_content))
        self.assertIsNotNone(doc.settings.element.find(qn('w:mirrorMargins')))


class TenLoaiTests(TestCase):
    def test_ten_loai_trich_yeu(self):
        d = Document()
        d.add_paragraph('quyết định').alignment = 1
        d.add_paragraph('Về việc ban hành quy chế cho vay').alignment = 1
        d.add_paragraph('Căn cứ Luật Các tổ chức tín dụng' + DAI)
        doc = _mo(vb.luu_docx(d))
        m = _keys(doc)['khoi:ten_loai']
        self.assertEqual(m['nhom'], 'khoi')
        for chu in ('Tên loại văn bản: viết chữ in hoa', 'Tên loại văn bản: chưa in đậm', 'Trích yếu: chưa in đậm',
                    'Thiếu đường kẻ ngang dưới trích yếu'):
            self.assertIn(chu, m['mo_ta'])
        vb.chuan_hoa(doc, {'khoi:ten_loai'})
        moi = _mo(vb.luu_docx(doc))
        self.assertNotIn('khoi:ten_loai', _keys(moi))
        self.assertTrue(moi.paragraphs[0].runs[0].bold and moi.paragraphs[0].runs[0].font.all_caps)

    def test_vv_cong_van(self):
        d = Document()
        t = d.add_table(rows=1, cols=2)
        t.cell(0, 0).paragraphs[0].add_run('Số: 12/NHNo')
        r = t.cell(0, 0).add_paragraph().add_run('V/v triển khai sản phẩm mới')
        r.bold, r.font.size = True, Pt(14)
        t.cell(0, 0).paragraphs[1].alignment = 1
        t.cell(0, 1).paragraphs[0].add_run('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM')
        doc = _mo(vb.luu_docx(d))
        self.assertEqual(set(_keys(doc)['khoi:vv']['mo_ta']),
                         {'Trích yếu công văn (V/v): cỡ chữ 14 pt — cần 12–13', 'Trích yếu công văn (V/v): không in đậm'})
        vb.chuan_hoa(doc, {'khoi:vv'})
        self.assertNotIn('khoi:vv', _keys(_mo(vb.luu_docx(doc))))


class NoiNhanTests(TestCase):
    def _docx(self):
        d = Document()
        t = d.add_table(rows=1, cols=2)
        o = t.cell(0, 0)
        o.paragraphs[0].add_run('Nơi nhận')
        o.add_paragraph('+ Như trên')
        o.add_paragraph('- Ban Giám đốc,')
        o.add_paragraph('- Lưu: VT;')
        t.cell(0, 1).paragraphs[0].add_run('GIÁM ĐỐC').bold = True
        return _mo(vb.luu_docx(d))

    def test_phat_hien_va_sua(self):
        doc = self._docx()
        m = _keys(doc)['khoi:noi_nhan']
        for chu in ('"Nơi nhận": chưa in đậm', '"Nơi nhận": chưa viết nghiêng', '"Nơi nhận:" viết chữ thường, có dấu hai chấm',
                    'Mỗi nơi nhận bắt đầu bằng gạch đầu dòng "-"', 'Mỗi nơi nhận kết thúc bằng dấu chấm phẩy (;)',
                    'Dòng cuối nơi nhận kết thúc bằng dấu chấm (.)', '"Nơi nhận": cỡ chữ 11 pt — cần 12–12'):
            self.assertIn(chu, m['mo_ta'])
        vb.chuan_hoa(doc, {'khoi:noi_nhan'})
        moi = _mo(vb.luu_docx(doc))
        self.assertEqual([p.text for p in moi.tables[0].cell(0, 0).paragraphs],
                         ['Nơi nhận:', '- Như trên;', '- Ban Giám đốc;', '- Lưu: VT.'])
        self.assertNotIn('khoi:noi_nhan', _keys(moi))
        self.assertEqual(moi.tables[0].cell(0, 1).paragraphs[0].text, 'GIÁM ĐỐC')  # ô chữ ký không đụng

    def test_noi_nhan_dung_khong_bao(self):
        d = Document()
        t = d.add_table(rows=1, cols=2)
        o = t.cell(0, 0)
        r = o.paragraphs[0].add_run('Nơi nhận:')
        r.bold, r.italic, r.font.size = True, True, Pt(12)
        for x in ('- Như trên;', '- Lưu: VT.'):
            o.add_paragraph().add_run(x).font.size = Pt(11)
        self.assertNotIn('khoi:noi_nhan', _keys(_mo(vb.luu_docx(d))))
