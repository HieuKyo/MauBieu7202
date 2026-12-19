"""Test tiện ích Chuẩn hóa văn bản (NĐ 30/2020), kiểm tra chính tả và Tạo mã QR."""
import io
import json
import unittest

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from docx import Document
from docx.oxml import parse_xml
from docx.shared import Mm, Pt

from . import chinh_ta_service as ct
from . import van_ban_service as vb
from .am_tiet import cap_tu
from .models import LoiChinhTa

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
DAI = ' — đoạn này đủ dài để được tính là đoạn nội dung của văn bản.'


def _docx_sai():
    """Văn bản sai thể thức: khổ Letter, lề trái 10mm, Arial 12, Markdown, comment, track changes, tác giả."""
    d = Document()
    s = d.sections[0]
    s.page_width, s.page_height, s.left_margin = Mm(216), Mm(279), Mm(10)
    d.core_properties.author = 'Nguoi Soan'
    p = d.add_paragraph()
    r = p.add_run('**Nội dung**' + DAI)
    r.font.name, r.font.size = 'Arial', Pt(12)
    d.add_paragraph('## Tiêu đề')
    p3 = d.add_paragraph('Đoạn có sửa' + DAI)
    p3._p.append(parse_xml(f'<w:ins {W} w:id="1" w:author="A"><w:r><w:t> CHÈN</w:t></w:r></w:ins>'))
    p3._p.append(parse_xml(f'<w:del {W} w:id="2" w:author="A"><w:r><w:delText> XÓA</w:delText></w:r></w:del>'))
    d.add_comment(p.runs[0], text='góp ý', author='B')
    sym = d.add_paragraph()
    sym.add_run('☐').font.name = 'Wingdings'
    t = d.add_table(rows=1, cols=2)
    t.cell(0, 0).text = 'ô 1'
    return vb.luu_docx(d)


def _mo(data):
    return Document(io.BytesIO(data))


def _keys(muc):
    return {m['key'] for m in muc}


def _mo_ta(muc):
    return ' | '.join(x for m in muc for x in m['mo_ta'])


class VanBanServiceTests(TestCase):
    def test_kiem_tra_phat_hien_loi(self):
        muc = vb.kiem_tra(_mo(_docx_sai()))
        for k in ('kho_giay', 'le', 'ghi_chu', 'track_changes', 'metadata',
                  'font:0', 'markdown:0', 'co_chu:0', 'can_deu:0', 'thut_dong:0'):
            self.assertIn(k, _keys(muc))
        for chu in ('Khổ giấy', 'Lề trái', 'ghi chú', 'track changes', 'Nguoi Soan', 'Arial', 'Cỡ chữ 12'):
            self.assertIn(chu, _mo_ta(muc))
        self.assertTrue(all(m['sua_duoc'] for m in muc))

    def test_chuan_hoa_het_loi(self):
        doc = _mo(_docx_sai())
        vb.chuan_hoa(doc)
        moi = _mo(vb.luu_docx(doc))
        self.assertEqual(vb.kiem_tra(moi), [])
        texts = [p.text for p in moi.paragraphs]
        self.assertTrue(texts[0].startswith('Nội dung —'))
        self.assertEqual(texts[1], 'Tiêu đề')
        self.assertIn('CHÈN', texts[2])
        self.assertNotIn('XÓA', moi.element.xml)
        self.assertEqual(moi.core_properties.author, '')
        self.assertEqual(len(moi.comments), 0)
        s = moi.sections[0]
        self.assertEqual((round(s.page_width.mm), round(s.page_height.mm), round(s.left_margin.mm)), (210, 297, 30))

    def test_chi_sua_loi_duoc_chon(self):
        doc = _mo(_docx_sai())
        vb.chuan_hoa(doc, {'co_chu:0', 'le'})
        con = _keys(vb.kiem_tra(_mo(vb.luu_docx(doc))))
        self.assertNotIn('co_chu:0', con)
        self.assertNotIn('le', con)
        for k in ('font:0', 'markdown:0', 'kho_giay', 'ghi_chu', 'track_changes', 'metadata', 'can_deu:0'):
            self.assertIn(k, con)  # không chọn → giữ nguyên
        self.assertTrue(doc.paragraphs[0].text.startswith('**Nội dung**'))

    def test_khong_chon_gi_thi_khong_doi(self):
        doc = _mo(_docx_sai())
        truoc = vb.kiem_tra(doc)
        vb.chuan_hoa(doc, set())
        self.assertEqual(vb.kiem_tra(_mo(vb.luu_docx(doc))), truoc)

    def test_giu_font_ky_hieu(self):
        doc = _mo(_docx_sai())
        vb.chuan_hoa(doc)
        self.assertIn('Wingdings', [r.font.name for p in doc.paragraphs for r in p.runs])

    def test_dong_ke_khong_phai_markdown(self):
        d = Document()
        d.add_paragraph('_______________________')
        d.add_paragraph('***')
        d.add_paragraph('Chữ **đậm** do AI sinh ra' + DAI)
        doc = _mo(vb.luu_docx(d))
        self.assertEqual({k for k in _keys(vb.kiem_tra(doc)) if k.startswith('markdown')}, {'markdown:2'})
        vb.chuan_hoa(doc)
        self.assertEqual([p.text for p in doc.paragraphs][:2], ['_______________________', '***'])
        self.assertTrue(doc.paragraphs[2].text.startswith('Chữ đậm do AI'))

    def test_render_html(self):
        doc = _mo(_docx_sai())
        h = vb.render_html(doc, vb.loi_theo_doan(vb.kiem_tra(doc)))
        self.assertIn('id="vbp-0"', h)
        self.assertIn('vb-loi', h)
        self.assertIn('vb-ins', h)
        self.assertIn('vb-del', h)
        self.assertIn('<table class="vb-bang">', h)
        self.assertIn('width:216mm', h)

    def test_tu_choi_file_khong_hop_le(self):
        with self.assertRaisesMessage(ValueError, '.doc'):
            vb.mo_docx(SimpleUploadedFile('a.doc', b'x'))
        with self.assertRaisesMessage(ValueError, 'hỏng'):
            vb.mo_docx(SimpleUploadedFile('a.docx', b'not a zip'))


class VanBanViewTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('u1', password='x')
        self.client.force_login(self.user)

    def _xu_ly(self, data=None, ten='Cong van.docx'):
        return self.client.post(reverse('van_ban_xu_ly'), {
            'docx_file': SimpleUploadedFile(ten, data or _docx_sai()), 'chinh_ta_ai': '0'})

    def _chon(self, sua=(), chinh_ta=(), co_chu='14'):
        return {'chon': json.dumps({'sua': list(sua), 'chinh_ta': list(chinh_ta)}), 'co_chu': co_chu}

    def test_trang(self):
        self.assertEqual(self.client.get(reverse('van_ban')).status_code, 200)

    def test_khong_trung_so_van_ban(self):
        from django.urls import resolve
        self.assertEqual(resolve('/van-ban/').view_name, 'document_registry:dashboard')
        for name in ('van_ban', 'van_ban_xu_ly'):
            self.assertEqual(resolve(reverse(name)).view_name, name)

    def test_xu_ly_tra_ve_muc_loi(self):
        d = self._xu_ly().json()
        self.assertIn('le', _keys(d['muc']))
        self.assertIn('chung', d['nhom'])
        self.assertIn('vbp-0', d['html'])
        self.assertIn('vb-loi', d['html'])
        self.assertFalse(d['ai_dang_chay'])

    def test_tai_ve_chi_sua_loi_da_chon(self):
        d = self._xu_ly().json()
        url = reverse('van_ban_tai_ve', args=[d['token']])
        tai = self.client.post(url, self._chon(sua=['co_chu:0', 'le']))
        self.assertEqual(tai.status_code, 200)
        self.assertIn('Cong van_chuan_hoa.docx', tai['Content-Disposition'])
        con = _keys(vb.kiem_tra(_mo(b''.join(tai.streaming_content))))
        self.assertNotIn('co_chu:0', con)
        self.assertIn('font:0', con)
        # Tải lại được (đổi lựa chọn) trong thời gian phiên còn hiệu lực
        tai = self.client.post(url, self._chon(sua=[m['key'] for m in d['muc']]))
        self.assertEqual(vb.kiem_tra(_mo(b''.join(tai.streaming_content))), [])

    def test_xem_sua(self):
        d = self._xu_ly().json()
        r = self.client.post(reverse('van_ban_xem_sua', args=[d['token']]), self._chon(sua=['le'])).json()
        self.assertEqual(r['con_lai'], len(d['muc']) - 1)
        self.assertIn('vb-trang', r['html'])

    def test_key_la_bi_bo_qua(self):
        d = self._xu_ly().json()
        tai = self.client.post(reverse('van_ban_tai_ve', args=[d['token']]), self._chon(sua=['khong_co', 5]))
        self.assertEqual(len(vb.kiem_tra(_mo(b''.join(tai.streaming_content)))), len(d['muc']))
        tai = self.client.post(reverse('van_ban_tai_ve', args=[d['token']]), {'chon': '[{"a": 1}, 5'})
        self.assertEqual(tai.status_code, 200)

    def test_nguoi_khac_khong_tai_duoc(self):
        token = self._xu_ly().json()['token']
        self.client.force_login(User.objects.create_user('u2', password='x'))
        self.assertEqual(self.client.post(reverse('van_ban_tai_ve', args=[token])).status_code, 404)
        self.assertEqual(self.client.post(reverse('van_ban_xem_sua', args=[token])).status_code, 404)

    def test_co_chu_13(self):
        token = self._xu_ly().json()['token']
        tai = self.client.post(reverse('van_ban_tai_ve', args=[token]), self._chon(sua=['co_chu:0'], co_chu='13'))
        self.assertEqual(_mo(b''.join(tai.streaming_content)).paragraphs[0].runs[0].font.size, Pt(13))

    def test_thieu_file(self):
        self.assertEqual(self.client.post(reverse('van_ban_xu_ly')).status_code, 400)

    def test_can_dang_nhap(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('van_ban')).status_code, 302)


class QrCodeViewTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user('u1', password='x'))

    def test_tao_qr(self):
        res = self.client.post(reverse('qr_code'), {'noi_dung': 'https://vi.wikipedia.org', 'kich_thuoc': '8'})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()['png'].startswith('data:image/png;base64,'))

    def test_noi_dung_rong_va_qua_dai(self):
        self.assertEqual(self.client.post(reverse('qr_code'), {'noi_dung': ' '}).status_code, 400)
        self.assertEqual(self.client.post(reverse('qr_code'), {'noi_dung': 'x' * 1501}).status_code, 400)

    def test_trang(self):
        self.assertEqual(self.client.get(reverse('qr_code')).status_code, 200)


# ==============================================================================
# Chính tả: từ điển + AI (bộ lọc chạy không cần mô hình; test AI thật bỏ qua nếu chưa cài mô hình)
# ==============================================================================

class ChinhTaTests(TestCase):
    def setUp(self):
        import importlib
        mac_dinh = importlib.import_module('templates_app.migrations.0101_loi_chinh_ta_mac_dinh').LOI_MAC_DINH
        LoiChinhTa.objects.all().delete()
        for sai, dung in mac_dinh:
            LoiChinhTa.objects.create(sai=sai, dung=dung)

    def test_tu_dien_mac_dinh_du_50_cap(self):
        self.assertGreaterEqual(LoiChinhTa.objects.count(), 50)

    def test_tu_dien_giu_kieu_chu(self):
        td = ct.nap_tu_dien()
        ds = ct.goi_y(['Hạn mức Tính dụng và TÍNH DỤNG, tính  dụng; ngân hàng không sai.'], dung_ai=False, tu_dien=td)[0]
        self.assertEqual([g['moi'] for g in ds], ['Tín dụng', 'TÍN DỤNG', 'tín dụng'])
        self.assertTrue(all(g['nguon'] == 'tu_dien' and g['chon'] for g in ds))

    def test_tu_dien_chi_khop_nguyen_tu(self):
        td = ct.nap_tu_dien()
        self.assertEqual(ct.goi_y(['Ngân hàng nhà nước'], dung_ai=False, tu_dien=td)[0], [])  # "ngân hàn" ≠ "ngân hàng"

    def test_tu_dien_tat(self):
        LoiChinhTa.objects.filter(sai='tính dụng').update(kich_hoat=False)
        self.assertEqual(ct.goi_y(['tính dụng'], dung_ai=False, tu_dien=ct.nap_tu_dien())[0], [])

    def test_tu_dien_khong_vat_qua_ngat_dong(self):
        self.assertEqual(ct.goi_y(['hạn mức tính\ndụng'], dung_ai=False, tu_dien=ct.nap_tu_dien())[0], [])

    def test_loc_goi_y_ai(self):
        def g(cau, sua):
            return [(x['cu'], x['moi'], x['chon']) for x in ct._goi_y_ai(0, cau, sua)]
        # vây/khác là từ có thật nhưng "vây vốn", "khác hàng" không thành từ, "vay vốn", "khách hàng" thì có → tích sẵn
        self.assertEqual(g('Hồ sơ vây vốn, khác hàng.', 'Hồ sơ vay vốn, khách hàng.'),
                         [('vây', 'vay', True), ('khác', 'khách', True)])
        # cả "tri thức" lẫn "trí thức" đều có nghĩa → chỉ gợi ý cân nhắc, không tích sẵn
        self.assertEqual(g('hành trang tri thức', 'hành trang trí thức'), [('tri', 'trí', False)])
        # từ gốc có nghĩa với từ bên cạnh, từ AI đề xuất thì không → bỏ gợi ý
        self.assertEqual(g('gói bánh chưng xanh', 'gói bánh chứng xanh'), [])
        # câu mất dấu: từ sửa xét với từ bên cạnh ĐÃ sửa ("du no" → "dư nợ")
        self.assertEqual(g('Tong du no cho vay', 'Tổng dư nợ cho vay'),
                         [('Tong', 'Tổng', False), ('du', 'dư', True), ('no', 'nợ', True)])  # "tổng dư" không là từ
        # từ người dùng khai báo đúng (cap_them) cũng tính là có nghĩa
        self.assertEqual(ct._goi_y_ai(0, 'tất toán sổ', 'tát toán sổ'), [
            {'start': 0, 'end': 3, 'cu': 'tất', 'moi': 'tát', 'nguon': 'ai', 'chon': False, 'can_nhac': True}])
        self.assertEqual(ct._goi_y_ai(0, 'tất toán sổ', 'tát toán sổ', cap_them=cap_tu(['tất toán'])), [])
        self.assertEqual(g('Ngân hàg mới', 'Ngân hàng mới'), [('hàg', 'hàng', True)])  # từ sai thật: tích sẵn
        self.assertEqual(g('bánh Chưng, áo dài', 'bánh chưng, áo dài'), [])          # chỉ đổi hoa/thường: bỏ
        self.assertEqual(g('Khách hàngcó thể', 'Khách hàng có thể'), [('hàngcó', 'hàng có', True)])
        self.assertEqual(g('Email: a@b.vn; X', 'Email: ab.vn; X'), [])           # ký hiệu bị mất → bỏ
        self.assertEqual(g('Kế hoạch 125/KH-NHNo.BL ngày', 'Kế hoạch 125/KH-NHNo.B1 ngày'), [])  # mã văn bản
        self.assertEqual(g('Tại UBND xã', 'Tại UBNN xã'), [])                     # chữ viết tắt
        self.assertEqual(g('Ông Tạ Quang Bửu', 'Ông Tạ Quang Bữu'), [('Bửu', 'Bữu', False)])  # tên riêng: không tích sẵn
        self.assertEqual(g('kết qua, tốt', 'kết quả tốt'), [])                    # đổi dấu câu → bỏ
        self.assertEqual(g('BẠN CHÊ CHO VAY', 'bạn chế cho vay'), [('CHÊ', 'CHẾ', False)])  # in hoa: không tích sẵn
        self.assertEqual(g('QUY CHÊ CHO VAY', 'quy chế cho vay'), [('CHÊ', 'CHẾ', True)])  # trừ khi thành từ "quy chế"

    def test_tu_dien_cap_thieu_chu(self):
        LoiChinhTa.objects.create(sai='cộng hòa xã hội chủ nghĩa việt', dung='cộng hòa xã hội chủ nghĩa việt nam')
        LoiChinhTa.objects.create(sai='đình chỉ công tác', dung='tạm đình chỉ công tác')
        td = ct.nap_tu_dien()
        g = lambda t: [(x['cu'], x['moi']) for x in ct.goi_y([t], dung_ai=False, tu_dien=td)[0]]
        self.assertEqual(g('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM'), [])          # đã đủ chữ "NAM"
        self.assertEqual(g('Bị tạm đình chỉ công tác.'), [])
        self.assertEqual(g('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT'),                  # thiếu thật → vẫn gợi ý
                         [('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT', 'CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM')])
        self.assertEqual(g('Bị đình chỉ công tác.'), [('đình chỉ công tác', 'tạm đình chỉ công tác')])

    def test_tach_cau(self):
        cau = ct._cac_cau('Câu một. Câu hai; câu ba vẫn chung. 125/KH-NHNo.BL ngày 1. 12345')
        self.assertEqual([c for _, c in cau], ['Câu một.', 'Câu hai; câu ba vẫn chung.', '125/KH-NHNo.BL ngày 1.'])
        cau = ct._cac_cau('Dòng một\nDòng hai. Câu ba')
        self.assertEqual(cau, [(0, 'Dòng một'), (9, 'Dòng hai.'), (19, 'Câu ba')])

    def test_ap_dung_qua_nhieu_run(self):
        d = Document()
        p = d.add_paragraph()
        p.add_run('Hạn mức tính ').bold = True
        p.add_run('dụng và sử lý.')
        doc = _mo(vb.luu_docx(d))
        text = ct.van_ban_doan(doc)[0]
        ds = ct.goi_y([text], dung_ai=False, tu_dien=ct.nap_tu_dien())[0]
        self.assertEqual(ct.ap_dung(doc, [{'idx': 0, **g} for g in ds]), 2)
        self.assertEqual(doc.paragraphs[0].text, 'Hạn mức tín dụng và xử lý.')
        self.assertTrue(doc.paragraphs[0].runs[0].bold)

    def test_ap_dung_bo_qua_khi_lech(self):
        doc = _mo(_docx_sai())
        self.assertEqual(ct.ap_dung(doc, [{'idx': 0, 'start': 0, 'end': 3, 'cu': 'xyz', 'moi': 'abc'}]), 0)

    def test_view_chon_va_bo_goi_y(self):
        self.client.force_login(User.objects.create_user('u1', password='x'))
        d = Document()
        d.add_paragraph('Hội đồng phê duyệt hạn mức tính dụng và giao cho phòng sử lý hồ sơ của khách hàng.')
        r = self.client.post(reverse('van_ban_xu_ly'), {
            'docx_file': SimpleUploadedFile('a.docx', vb.luu_docx(d)), 'chinh_ta_ai': '0'}).json()
        self.assertEqual([g['moi'] for g in r['goi_y']], ['tín dụng', 'xử lý'])
        self.assertIn('data-gy="0"', r['html'])
        url = reverse('van_ban_tai_ve', args=[r['token']])
        g = r['goi_y'][0]
        tai = self.client.post(url, {'chon': json.dumps({'chinh_ta': [[g['idx'], g['start'], g['end'], g['moi']]]})})
        text = _mo(b''.join(tai.streaming_content)).paragraphs[0].text
        self.assertIn('tín dụng', text)
        self.assertIn('sử lý', text)  # không chọn → giữ nguyên
        tai = self.client.post(url, {'chon': json.dumps({'chinh_ta': [[0, 0, 3, 'GIẢ MẠO']]})})  # không khớp → bỏ qua
        self.assertIn('tính dụng', _mo(b''.join(tai.streaming_content)).paragraphs[0].text)

    def test_chinh_ta_va_the_thuc_cung_luc(self):
        """Sửa chính tả (vị trí trên bản gốc) rồi sửa thể thức (xóa Markdown làm đổi vị trí) vẫn đúng."""
        self.client.force_login(User.objects.create_user('u1', password='x'))
        d = Document()
        d.add_paragraph('**Hạn mức** tính dụng của khách hàng được phê duyệt theo quy định hiện hành.')
        r = self.client.post(reverse('van_ban_xu_ly'), {
            'docx_file': SimpleUploadedFile('a.docx', vb.luu_docx(d)), 'chinh_ta_ai': '0'}).json()
        g = r['goi_y'][0]
        tai = self.client.post(reverse('van_ban_tai_ve', args=[r['token']]), {'chon': json.dumps({
            'sua': ['markdown:0'], 'chinh_ta': [[g['idx'], g['start'], g['end'], g['moi']]]})})
        self.assertTrue(_mo(b''.join(tai.streaming_content)).paragraphs[0].text.startswith('Hạn mức tín dụng'))


@unittest.skipUnless(ct.co_mo_hinh(), 'Chưa cài mô hình AI ở models/vn_spell')
class ChinhTaAITests(TestCase):
    def test_ai_sua_loi_va_khong_sua_bay(self):
        texts = [
            'Ngân hàg đã tiếp nhận hồ sơ vây vốn của khác hàng.',
            'Email: agribank7202@agribank.com.vn; Số CIF: 7202-0001-2345 | Số TK: 7202 205 123456',
            'Thực hiện Kế hoạch số 125/KH-NHNo.BL ngày 15/10/2026 của UBND thị xã Giá Rai.',
            'QUYÊT ĐỊNH VỀ VIỆC BAN HÀNH QUY CHÊ CHO VAY',
        ]
        kq = ct.goi_y(texts, dung_ai=True, tu_dien=None)
        self.assertEqual([(g['cu'], g['moi']) for g in kq[0]], [('hàg', 'hàng'), ('vây', 'vay'), ('khác', 'khách')])
        self.assertEqual(kq[1], [])
        self.assertEqual(kq[2], [])
        self.assertEqual([(g['cu'], g['moi']) for g in kq[3]], [('QUYÊT', 'QUYẾT'), ('CHÊ', 'CHẾ')])

    def test_view_ai_chay_nen(self):
        import time
        self.client.force_login(User.objects.create_user('u1', password='x'))
        d = Document()
        d.add_paragraph('Ngân hàg đã tiếp nhận hồ sơ vây vốn của khác hàng và chuyển cho phòng thẩm định.')
        r = self.client.post(reverse('van_ban_xu_ly'), {
            'docx_file': SimpleUploadedFile('a.docx', vb.luu_docx(d)), 'chinh_ta_ai': '1'}).json()
        self.assertTrue(r['ai_dang_chay'])
        url = reverse('van_ban_chinh_ta', args=[r['token']])
        for _ in range(120):
            kq = self.client.get(url).json()
            if kq['xong']:
                break
            time.sleep(0.5)
        self.assertNotIn('loi', kq)
        self.assertEqual([g['moi'] for g in kq['goi_y']], ['hàng', 'vay', 'khách'])
        self.assertIn('data-gy="2"', kq['html'])
        chon = [[g['idx'], g['start'], g['end'], g['moi']] for g in kq['goi_y']]
        tai = self.client.post(reverse('van_ban_tai_ve', args=[r['token']]), {'chon': json.dumps({'chinh_ta': chon})})
        self.assertTrue(_mo(b''.join(tai.streaming_content)).paragraphs[0].text.startswith(
            'Ngân hàng đã tiếp nhận hồ sơ vay vốn của khách hàng'))
