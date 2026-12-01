"""Test các kiểm tra bổ sung: âm tiết (lọc câu cho AI), dấu câu, số trang, viết hoa, thống nhất cách viết,
văn bản Đảng (HD 05), dấu khẩn/mật, nhập từ điển từ file."""
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from docx import Document
from docx.shared import Pt

from . import chinh_ta_service as ct
from . import the_thuc_them as tt
from . import van_ban_service as vb
from .am_tiet import cau_nghi_sai, la_am_tiet
from .models import LoiChinhTa
from .test_van_ban import DAI, _mo


def _keys(doc):
    return {m['key']: m for m in vb.kiem_tra(doc)}


def _doc(*doan):
    d = Document()
    for t in doan:
        d.add_paragraph(t)
    return _mo(vb.luu_docx(d))


class AmTietTests(TestCase):
    def test_am_tiet_dung(self):
        for t in ('nghiêng', 'quyết', 'khuya', 'khuỷu', 'giữ', 'gìn', 'gì', 'quý', 'thuở', 'xoong', 'hoạch',
                  'người', 'được', 'Việt', 'NGHĨA', 'uyển', 'oách', 'khuếch'):
            self.assertTrue(la_am_tiet(t), t)

    def test_am_tiet_sai(self):
        for t in ('hàg', 'suaats', 'kys', 'rnục', 'nươc', 'đươc', 'tiêt', 'ngiệp', 'kan', 'gê', 'cát̃', 'hoăch'):
            self.assertFalse(la_am_tiet(t), t)

    def test_cau_nghi_sai(self):
        self.assertTrue(cau_nghi_sai('Ngân hàg đã tiếp nhận hồ sơ.'))
        self.assertTrue(cau_nghi_sai('Tong du no cho vay den ngay hom nay.'))  # mất dấu
        self.assertFalse(cau_nghi_sai('Ngân hàng đã tiếp nhận hồ sơ vay vốn.'))
        self.assertFalse(cau_nghi_sai('Chi nhánh Agribank triển khai E-Mobile Banking tại UBND xã.'))  # tên riêng, viết tắt
        self.assertTrue(cau_nghi_sai('Nguời vay cam kết.'))  # đầu câu viết hoa vẫn kiểm tra
        self.assertFalse(cau_nghi_sai('Chi nhánh xyz', bo_qua={'xyz'}))


class DauCauTests(TestCase):
    def test_phat_hien_va_sua(self):
        doc = _doc('Văn bản , tài liệu,hồ sơ và ( phụ lục ) gửi  kèm theo đúng quy định hiện hành.')
        m = _keys(doc)['dau_cau:0']
        self.assertEqual(len(m['mo_ta']), 4)
        vb.chuan_hoa(doc, {'dau_cau:0'})
        self.assertEqual(doc.paragraphs[0].text,
                         'Văn bản, tài liệu, hồ sơ và (phụ lục) gửi kèm theo đúng quy định hiện hành.')

    def test_khong_bao_nham(self):
        doc = _doc('Lãi suất 8,5%/năm, lúc 10:30 ngày 01/12/2026, xem www.agribank.com.vn hoặc a@b.vn.',
                   'Giá Rai, ngày      tháng      năm 2026')  # ≥3 dấu cách: chỗ chừa trống để điền tay
        self.assertFalse(any(k.startswith('dau_cau') for k in _keys(doc)))

    def test_gach_cheo(self):
        doc = _doc('Tuân thủ trần/ sàn và mức trần /sàn lãi suất ngày 30/ 11 và 01/12/2026.')
        vb.chuan_hoa(doc, {'dau_cau:0'})
        self.assertEqual(doc.paragraphs[0].text, 'Tuân thủ trần/sàn và mức trần/sàn lãi suất ngày 30/ 11 và 01/12/2026.')

    def test_dau_cham_lap_dau_ngoac_kep(self):
        doc = _doc('Hết câu.Câu mới,, xem thêm.. rồi... Gọi là" Tam nông "và “ nông thôn ”mới.')
        vb.chuan_hoa(doc, {'dau_cau:0'})
        self.assertEqual(doc.paragraphs[0].text,
                         'Hết câu. Câu mới, xem thêm. rồi... Gọi là "Tam nông" và “nông thôn” mới.')
        doc = _doc('Giá 1.000.000 đồng, xem www.agribank.com.vn, TP.HCM, NHNo.BL, v.v. Theo "Quy chế" cho vay.')
        self.assertFalse(any(k.startswith(('dau_cau', 'ngoac_kep')) for k in _keys(doc)))

    def test_ngoac_kep_le(self):
        m = _keys(_doc('Trích "Điều 5 của quy chế.'))['ngoac_kep:0']
        self.assertFalse(m['sua_duoc'])

    def test_to_dung_cho_loi(self):
        doc = _doc('Thực hiện kiểm tra,giám sát định kỳ.')
        muc = vb.kiem_tra(doc)
        m = next(x for x in muc if x['key'] == 'dau_cau:0')
        self.assertEqual(m['cho'], [[0, 15, 23, 'Thiếu dấu cách sau dấu câu']])  # "tra,giám"
        h = vb.render_html(doc, vb.loi_theo_doan(muc), None, vb.cho_loi(muc))
        self.assertIn('<mark class="vb-loi-cho" title="Thiếu dấu cách sau dấu câu">tra,giám</mark>', h)
        self.assertNotIn('Thiếu dấu cách', vb.loi_theo_doan(muc).get(0, []))  # không tô cả đoạn vì lỗi dấu câu


class VietHoaTests(TestCase):
    def test_dau_cau_va_dau_doan(self):
        doc = _doc('Ngân hàng đã nhận hồ sơ. khách hàng cần bổ sung giấy tờ theo quy định hiện hành của ngân hàng.',
                   'trong thời hạn 05 ngày làm việc, khách hàng phải nộp đủ hồ sơ cho chi nhánh để xử lý.')
        k = _keys(doc)
        self.assertIn('viet_hoa:0', k)
        self.assertIn('viet_hoa:1', k)
        vb.chuan_hoa(doc, {'viet_hoa:0', 'viet_hoa:1'})
        self.assertIn('. Khách hàng cần', doc.paragraphs[0].text)
        self.assertTrue(doc.paragraphs[1].text.startswith('Trong thời hạn'))

    def test_khong_bao_nham(self):
        doc = _doc('Căn cứ quy định sau:',
                   'a) khách hàng có năng lực pháp luật dân sự;',
                   '- hồ sơ vay vốn đầy đủ theo quy định;',
                   'các đơn vị thực hiện theo TP. hồ sơ, xem mục 1. và v.v. trong phụ lục kèm theo văn bản.')
        self.assertFalse(any(k.startswith('viet_hoa') for k in _keys(doc)))

    def test_vien_dan_ten_van_ban_danh_tu_dac_biet(self):
        # NĐ 30/2020 Phụ lục II, mục V
        doc = _doc('Căn cứ điểm a Khoản 2 điều 103 mục 5 chương XII phần I của bộ luật Hình sự, quyết định số 12/QĐ-NHNo, '
                   'Nghị Định số 30/2020/NĐ-CP, luật Đất đai và Bộ Luật Dân sự; phục vụ nhân dân, lợi ích của nhà nước.')
        vb.chuan_hoa(doc, {'viet_hoa:0'})
        self.assertEqual(doc.paragraphs[0].text,
                         'Căn cứ điểm a khoản 2 Điều 103 Mục 5 Chương XII Phần I của Bộ luật Hình sự, Quyết định số 12/QĐ-NHNo, '
                         'Nghị định số 30/2020/NĐ-CP, Luật Đất đai và Bộ luật Dân sự; phục vụ Nhân dân, lợi ích của Nhà nước.')

    def test_vien_dan_khong_bao_nham(self):
        doc = _doc('Danh mục 2, cổ phần 3, các điều 5, 6, chương trình 2, điều kiện 3, phần 50% vốn, pháp luật Việt Nam, '
                   'đạo luật FATCA, Ủy ban nhân dân xã, cơ quan nhà nước, ngân sách nhà nước, Điểm giao dịch số 2.')
        self.assertFalse(any(k.startswith('viet_hoa') for k in _keys(doc)))


class ThuTuXmlTests(TestCase):
    """Word không mở được file nếu phần tử con của pPr/rPr sai thứ tự schema ("found a problem with its contents")."""
    def test_sap_thu_tu_xml(self):
        from docx.oxml import OxmlElement
        from docx.shared import Cm
        d = Document()
        p = d.add_paragraph('Nội dung' + DAI)
        p.paragraph_format.first_line_indent = Cm(1.27)
        p.alignment = 3
        ppr = p._p.pPr
        ppr.append(OxmlElement('w:pBdr'))   # cố tình chèn sai: pBdr sau ind, jc
        r = p.runs[0]._r.get_or_add_rPr()
        r.insert(0, OxmlElement('w:sz'))    # sz trước rFonts
        r.append(OxmlElement('w:rFonts'))
        self.assertEqual(vb.sap_thu_tu_xml(d), 2)
        self.assertEqual([c.tag.split('}')[1] for c in ppr], ['pBdr', 'ind', 'jc'])
        self.assertEqual([c.tag.split('}')[1] for c in r], ['rFonts', 'sz'])
        self.assertEqual(vb.sap_thu_tu_xml(d), 0)

    def test_chen_ppr(self):
        from docx.oxml import OxmlElement
        from docx.shared import Cm, Pt
        p = Document().add_paragraph('x')
        pf = p.paragraph_format
        pf.left_indent, pf.space_after = Cm(1), Pt(6)
        vb.chen_ppr(p._p.pPr, OxmlElement('w:pBdr'))
        self.assertEqual([c.tag.split('}')[1] for c in p._p.pPr], ['pBdr', 'spacing', 'ind'])


class DauNhieuHangTests(TestCase):
    """Bảng phần đầu mỗi dòng một hàng; tiêu đề tự do ("VĂN BẢN CHỈ ĐẠO"); gạch đầu dòng tự động."""
    def _doc(self):
        from docx.shared import Cm
        d = Document()
        t = d.add_table(rows=4, cols=2)
        for i, (a, b) in enumerate([('NGÂN HÀNG NÔNG NGHIỆP', 'CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM'),
                                    ('VÀ PHÁT TRIỂN NÔNG THÔN VIỆT NAM', 'Độc lập - Tự do - Hạnh phúc'),
                                    ('CHI NHÁNH GIÁ RAI BẠC LIÊU', ''),
                                    ('Số: 1061/NHNo.BL-KH&QLRR', 'Giá Rai, ngày 15 tháng 4 năm 2026')]):
            r = t.cell(i, 0).paragraphs[0].add_run(a)
            r.bold, r.underline, r.font.size = True, i == 0, Pt(13)
            t.cell(i, 1).paragraphs[0].add_run(b)
        d.add_paragraph('VĂN BẢN CHỈ ĐẠO')
        d.add_paragraph('V/v: Tăng cường công tác huy động vốn')
        p = d.add_paragraph('Phân công nhiệm vụ cụ thể trong Ban lãnh đạo' + DAI, style='List Bullet')
        p.paragraph_format.left_indent, p.paragraph_format.first_line_indent = Cm(2), Cm(-1)
        return _mo(vb.luu_docx(d))

    def test_ten_co_quan_nhieu_hang(self):
        doc = self._doc()
        m = _keys(doc)['dau:co_quan']
        self.assertEqual(len(m['idxs']), 3)  # đủ 3 dòng tên cơ quan ở 3 hàng bảng
        self.assertIn('Tên cơ quan ban hành: chưa căn giữa', m['mo_ta'])
        self.assertIn('Tên cơ quan: chỉ gạch dưới dòng cuối (tên cơ quan ban hành), các dòng trên không gạch chân',
                      m['mo_ta'])
        self.assertNotIn('dau:tn:tay', _keys(doc))  # Tiêu ngữ ngay dưới Quốc hiệu (cùng cột)
        vb.chuan_hoa(doc, {'dau:co_quan'})
        o = [doc.tables[0].cell(i, 0).paragraphs[0] for i in range(3)]
        self.assertTrue(all(p.alignment == 1 for p in o))
        self.assertFalse(o[0].runs[0].underline)
        self.assertTrue(o[2].runs[0].underline)

    def test_tieu_de_tu_do(self):
        doc = self._doc()
        m = _keys(doc)['khoi:ten_loai']
        self.assertIn('Tên loại văn bản: chưa in đậm', m['mo_ta'])
        vb.chuan_hoa(doc, {'khoi:ten_loai'})
        self.assertEqual(doc.paragraphs[0].alignment, 1)
        self.assertTrue(doc.paragraphs[0].runs[0].bold)

    def test_gach_dau_dong_tu_dong(self):
        doc = self._doc()
        self.assertIn('<span class="vb-so"', vb.render_html(doc))  # bản xem trước hiện "•"
        k = next(k for k, m in _keys(doc).items() if 'Đoạn đánh số' in m['mo_ta'][0])
        vb.chuan_hoa(doc, {k})
        nc, p = vb.NguCanh(doc), doc.paragraphs[2]._p
        self.assertEqual(vb._le_doan_cm(nc, p), (0.0, 0.0))
        self.assertAlmostEqual(nc.thut_dong_cm(p), 1.27, places=2)
        self.assertTrue(nc.co_danh_so(p))  # vẫn giữ gạch đầu dòng tự động


class ThutLeTests(TestCase):
    def _doc_thut(self, *ds):
        """ds: [(lề trái cm, thụt dòng đầu cm — âm = thụt treo)]"""
        from docx.shared import Cm
        d = Document()
        for trai, td in ds:
            pf = d.add_paragraph('- Nội dung đoạn văn bản' + DAI).paragraph_format
            pf.left_indent, pf.first_line_indent = Cm(trai), Cm(td)
        return _mo(vb.luu_docx(d))

    def test_thut_le_trai_va_thut_treo(self):
        doc = self._doc_thut((1.27, 0), (2, -1), (0, 1.27))
        k = _keys(doc)
        self.assertIn('Cả đoạn bị thụt lề trái 1,27 cm', k['thut_dong:0']['mo_ta'][0])
        self.assertIn('Thụt treo (hanging) 1,00 cm', k['thut_dong:1']['mo_ta'][0])
        self.assertNotIn('thut_dong:2', k)
        vb.chuan_hoa(doc, {'thut_dong:0', 'thut_dong:1'})
        nc = vb.NguCanh(doc)
        for p in doc.paragraphs:
            self.assertEqual(vb._le_doan_cm(nc, p._p), (0.0, 0.0))
            self.assertAlmostEqual(nc.thut_dong_cm(p._p), 1.27, places=2)

    def test_thut_dau_dong_khong_deu(self):
        doc = self._doc_thut((0, 1.27), (0, 1), (0, 1.27))
        k = _keys(doc)
        self.assertEqual(k['thut_dong_deu:1.27']['idxs'], [1])
        vb.chuan_hoa(doc, {'thut_dong_deu:1.27'})
        nc = vb.NguCanh(doc)
        self.assertTrue(all(abs(nc.thut_dong_cm(p._p) - 1.27) < 0.01 for p in doc.paragraphs))
        self.assertNotIn('thut_dong_deu:1.27', _keys(_mo(vb.luu_docx(doc))))


class CoQuanDiaDanhTests(TestCase):
    # NĐ 30 Phụ lục II, mục III, IV
    def test_sua(self):
        doc = _doc('Gửi Ủy Ban Nhân Dân Xã Phong Thạnh, Uỷ ban Nhân dân Huyện Giá Rai, Tỉnh Bạc Liêu và Ngân Hàng Nhà Nước; '
                   'địa chỉ: Ấp 1, quận 5, phường 3 và Thành phố Hồ Chí Minh, Thành phố Bạc Liêu.')
        vb.chuan_hoa(doc, {'viet_hoa:0'})
        self.assertEqual(doc.paragraphs[0].text,
                         'Gửi Ủy ban nhân dân xã Phong Thạnh, Uỷ ban nhân dân huyện Giá Rai, tỉnh Bạc Liêu và Ngân hàng Nhà nước; '
                         'địa chỉ: Ấp 1, Quận 5, Phường 3 và Thành phố Hồ Chí Minh, thành phố Bạc Liêu.')

    def test_khong_bao_nham(self):
        doc = _doc('Các ủy ban nhân dân các cấp; Tỉnh ủy Bạc Liêu, Huyện Đoàn Giá Rai, Bảo hiểm Xã hội, kèm Bản Cam kết, '
                   'trong 3 xã 2 phường đã thực hiện.', 'Tỉnh Bạc Liêu có 7 đơn vị hành chính cấp huyện trực thuộc.')
        self.assertFalse(any(k.startswith('viet_hoa') for k in _keys(doc)))


class Qd1989Tests(TestCase):
    def test_che_do_qd1989(self):
        doc = _doc('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM',
                   'Tỷ lệ nợ xấu, kỳ hạn, lý do, kỹ thuật, hy vọng hòa giải, thủy lợi, khỏe; quý khách, ông Nguyễn Vỹ, bà Thủy.',
                   'Mỹ và Hy Lạp; Lý Văn A ký tên.')
        vb.chuan_hoa(doc, set(), qd1989=True)
        self.assertEqual([p.text for p in doc.paragraphs], [
            'CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM',
            'Tỉ lệ nợ xấu, kì hạn, lí do, kĩ thuật, hi vọng hoà giải, thuỷ lợi, khoẻ; quý khách, ông Nguyễn Vỹ, bà Thủy.',
            'Mỹ và Hy Lạp; Lý Văn A kí tên.'])
        doc = _doc('Tỷ lệ hòa giải.')
        vb.chuan_hoa(doc, set())  # mặc định: không đổi
        self.assertEqual(doc.paragraphs[0].text, 'Tỷ lệ hòa giải.')


class NgaySoTests(TestCase):
    # QĐ 1989/QĐ-BGDĐT Điều 10, 11
    def test_ngay_so_thap_phan(self):
        doc = _doc('Ngày 20 / 11 / 2017, từ 15/10/2017 - 20/11/2017, lãi suất 6.5%/năm, mục 1.2. nội dung, '
                   'số tiền 1.000.000 đồng, văn bản 12/2020/NĐ-CP.')
        vb.chuan_hoa(doc, {'dau_cau:0'})
        self.assertEqual(doc.paragraphs[0].text,
                         'Ngày 20/11/2017, từ 15/10/2017 - 20/11/2017, lãi suất 6,5%/năm, mục 1.2. nội dung, '
                         'số tiền 1.000.000 đồng, văn bản 12/2020/NĐ-CP.')

    def test_thong_nhat_ngay_va_so(self):
        doc = _doc('Ngày 20-11-2017, ngày 01/12/2026 và ngày 02/12/2026 thực hiện xong các thủ tục cần thiết.',
                   'Số tiền 1.000.000 đồng và 2.500.000 đồng, còn lại 1 000 000 đồng, năm 2026 100 người tham gia.')
        k = _keys(doc)
        self.assertIn('thong_nhat:ngay', k)
        self.assertIn('thong_nhat:so', k)
        vb.chuan_hoa(doc, {'thong_nhat:ngay', 'thong_nhat:so'})
        self.assertIn('Ngày 20/11/2017', doc.paragraphs[0].text)
        self.assertIn('còn lại 1.000.000 đồng, năm 2026 100 người', doc.paragraphs[1].text)


class ThongNhatTests(TestCase):
    def test_i_y(self):
        doc = _doc('Tỷ lệ nợ xấu giảm, tỷ lệ huy động tăng.', 'Tỉ lệ cho vay ổn định.', 'Ông Lý Văn A ký.')
        m = _keys(doc)['thong_nhat:i_y']
        self.assertIn('"tỷ" (2 chỗ) và "tỉ" (1 chỗ)', m['mo_ta'][0])
        vb.chuan_hoa(doc, {'thong_nhat:i_y'})
        self.assertEqual(doc.paragraphs[1].text, 'Tỷ lệ cho vay ổn định.')
        self.assertEqual(doc.paragraphs[2].text, 'Ông Lý Văn A ký.')  # tên riêng không đụng

    def test_vi_tri_dau_thanh(self):
        doc = _doc('Cộng hòa, hòa giải, thủy lợi.', 'Khoẻ mạnh và quý khách.')
        self.assertIn('thong_nhat:dau_thanh', _keys(doc))
        vb.chuan_hoa(doc, {'thong_nhat:dau_thanh'})
        self.assertEqual(doc.paragraphs[1].text, 'Khỏe mạnh và quý khách.')
        self.assertNotIn('thong_nhat:dau_thanh', _keys(_mo(vb.luu_docx(doc))))

    def test_mot_kieu_thi_khong_bao(self):
        self.assertFalse(any(k.startswith('thong_nhat') for k in _keys(_doc('Hoà giải, thuỷ lợi, tỉ lệ.'))))


class SoTrangTests(TestCase):
    def _dai(self):
        return _doc(*(['Nội dung' + DAI * 3] * 20))

    def test_chua_danh_so_va_sua(self):
        doc = self._dai()
        self.assertIn('Chưa đánh số trang', _keys(doc)['so_trang']['mo_ta'][0])
        vb.chuan_hoa(doc, {'so_trang'})
        moi = _mo(vb.luu_docx(doc))
        self.assertNotIn('so_trang', _keys(moi))
        s = moi.sections[0]
        self.assertTrue(s.different_first_page_header_footer)
        self.assertIn('PAGE', s.header._element.xml)
        self.assertNotIn('PAGE', s.first_page_header._element.xml)

    def test_so_trang_o_cuoi_trang(self):
        doc = self._dai()
        vb.chuan_hoa(doc, {'so_trang'})
        # chuyển số trang xuống footer → báo lỗi, sửa lại về header
        s = doc.sections[0]
        p = s.header.paragraphs[0]._p
        s.footer.paragraphs[0]._p.addnext(p)
        doc = _mo(vb.luu_docx(doc))
        self.assertIn('cuối trang', ' '.join(_keys(doc)['so_trang']['mo_ta']))
        vb.chuan_hoa(doc, {'so_trang'})
        moi = _mo(vb.luu_docx(doc))
        self.assertNotIn('so_trang', _keys(moi))
        self.assertNotIn('PAGE', moi.sections[0].footer._element.xml)

    def test_van_ban_ngan_khong_bat_buoc(self):
        self.assertNotIn('so_trang', _keys(_doc('Ngắn' + DAI)))


class KhanMatTests(TestCase):
    def test_khan(self):
        d = Document()
        r = d.add_paragraph().add_run('Hỏa tốc')
        r.font.size = Pt(11)
        d.add_paragraph('MẬT').runs[0].bold = True
        doc = _mo(vb.luu_docx(d))
        k = _keys(doc)
        self.assertEqual(set(k['dau:khan:0']['mo_ta']), {
            'Dấu mức độ khẩn: viết chữ in hoa', 'Dấu mức độ khẩn: chưa in đậm',
            'Dấu mức độ khẩn: cỡ chữ 11 pt — cần 13–14', 'Dấu mức độ khẩn: chưa có khung viền đơn (NĐ 30)'})
        self.assertNotIn('dau:mat:1', k)
        vb.chuan_hoa(doc, {'dau:khan:0'})
        self.assertNotIn('dau:khan:0', _keys(_mo(vb.luu_docx(doc))))


class VanBanDangTests(TestCase):
    def _docx(self, dam_tieu_de=True, sao=True):
        d = Document()
        t = d.add_table(rows=1, cols=2)
        trai, phai = t.cell(0, 0), t.cell(0, 1)
        trai.paragraphs[0].add_run('ĐẢNG BỘ AGRIBANK CN BẠC LIÊU')
        trai.add_paragraph().add_run('CHI BỘ AGRIBANK CHI NHÁNH GIÁ RAI').bold = True
        if sao:
            trai.add_paragraph('*')
        r = phai.paragraphs[0].add_run('ĐẢNG CỘNG SẢN VIỆT NAM')
        r.bold = dam_tieu_de
        phai.paragraphs[0].alignment = 1
        r = phai.add_paragraph().add_run('Giá Rai, ngày 15 tháng 11 năm 2026')
        r.italic = True
        for p in trai.paragraphs + phai.paragraphs:
            p.alignment = 1
        return _mo(vb.luu_docx(d))

    def test_nhan_dien_va_dung(self):
        doc = self._docx()
        self.assertEqual(vb.loai_van_ban(doc), 'dang')
        dau = {k: m for k, m in _keys(doc).items() if m['nhom'] == 'dau'}
        self.assertEqual(dau, {})  # không đòi Quốc hiệu / Tiêu ngữ, không đòi gạch chân khi đã có dấu *

    def test_loi_va_thieu_dau_sao(self):
        k = _keys(self._docx(dam_tieu_de=False, sao=False))
        self.assertIn('chưa in đậm', ' '.join(k['dau:dang']['mo_ta']))
        self.assertFalse(k['dau:co_quan:tay']['sua_duoc'])
        doc = self._docx(dam_tieu_de=False)
        vb.chuan_hoa(doc, {'dau:dang'})
        self.assertNotIn('dau:dang', _keys(_mo(vb.luu_docx(doc))))


class NhapTuDienTests(TestCase):
    def test_tu_dung_va_cap_loi(self):
        LoiChinhTa.objects.create(sai='chi ân', dung='tri ân')
        kq = ct.nhap_tu_dien('﻿“\nGiá Rai\n# chú thích\n\nBến Giằng\nchi ân\n', 'tu_dung', 'test')
        self.assertEqual((kq['them'], len(kq['bo_qua'])), (2, 2))  # bỏ "“" và "chi ân" (đang là cặp lỗi)
        self.assertEqual(LoiChinhTa.objects.get(sai='chi ân').dung, 'tri ân')
        kq = ct.nhap_tu_dien('tính dụng|tín dụng\nsử lý\txử lý\nkhông có dấu tách\n', 'cap_loi', 'test')
        self.assertEqual(kq['them'], 2)
        self.assertEqual(LoiChinhTa.objects.get(sai='sử lý').dung, 'xử lý')
        self.assertIn('giá rai', ct.nap_tu_dien()['bo_qua_hoa'])  # tên riêng: chỉ bỏ qua khi viết hoa

    def test_trang_quan_tri(self):
        self.client.force_login(User.objects.create_superuser('ad', password='x'))
        url = reverse('admin:templates_app_loichinhta_nhap_file')
        self.assertEqual(self.client.get(url).status_code, 200)
        r = self.client.post(url, {'kieu': 'tu_dung', 'file_txt': SimpleUploadedFile(
            'tudung.txt', 'Giá Rai\nBạc Liêu\n'.encode('utf-8'))})
        self.assertEqual(r.status_code, 302)
        self.assertTrue(LoiChinhTa.objects.filter(sai='bạc liêu').exists())
        self.assertEqual(self.client.get(reverse('admin:templates_app_loichinhta_changelist')).status_code, 200)


class KhungVanBanTests(TestCase):
    def setUp(self):
        from .models import BranchConfig
        BranchConfig.objects.create(branch_code='HOI_SO', ten_chi_nhanh='Giá Rai Bạc Liêu',
                                    ten_chi_nhanh_hoa='GIÁ RAI BẠC LIÊU', dia_danh='Giá Rai', giam_doc='Nguyễn Văn A')
        self.client.force_login(User.objects.create_user('u1', password='x'))

    def _post(self, **kw):
        d = {'loai': 'quyet_dinh', 'co_quan_chu_quan': 'NGÂN HÀNG NÔNG NGHIỆP VÀ PHÁT TRIỂN NÔNG THÔN VIỆT NAM',
             'co_quan_ban_hanh': 'Chi nhánh Giá Rai Bạc Liêu', 'so': '', 'ky_hieu': 'NHNo.GR', 'dia_danh': 'Giá Rai',
             'ngay': '2026-02-05', 'trich_yeu': 'Về việc ban hành quy chế', 'khan': 'HỎA TỐC', 'mat': '',
             'kinh_gui': '', 'noi_dung': 'Nội dung' + DAI, 'noi_nhan': 'Như trên\nLưu: VT',
             'quyen_han': 'KT.', 'chuc_vu_tren': 'Giám đốc', 'chuc_vu': 'Phó Giám đốc', 'ho_ten': 'Trần B',
             'co_chu': '14', **kw}
        return self.client.post(reverse('khung_van_ban'), d)

    def test_trang_dien_san_cau_hinh(self):
        r = self.client.get(reverse('khung_van_ban'))
        self.assertContains(r, 'CHI NHÁNH GIÁ RAI BẠC LIÊU')
        self.assertContains(r, 'Nguyễn Văn A')

    def test_tao_file_dung_the_thuc(self):
        for loai in ('quyet_dinh', 'cong_van'):
            r = self._post(loai=loai)
            self.assertEqual(r.status_code, 200)
            doc = _mo(b''.join(r.streaming_content))
            self.assertEqual(vb.kiem_tra(doc), [], loai)
            trai = [p.text for p in doc.tables[0].cell(0, 0).paragraphs]
            self.assertIn('HỎA TỐC', trai)
            self.assertEqual(doc.tables[0].cell(0, 1).paragraphs[2].text, 'Giá Rai, ngày 05 tháng 02 năm 2026')
        self.assertIn('Số:       /QĐ-NHNo.GR', [p.text for p in _mo(b''.join(
            self._post().streaming_content)).tables[0].cell(0, 0).paragraphs])
        ky = [p.text for p in _mo(b''.join(self._post().streaming_content)).tables[1].cell(0, 1).paragraphs if p.text]
        self.assertEqual(ky, ['KT. GIÁM ĐỐC', 'PHÓ GIÁM ĐỐC', 'Trần B'])
        nn = [p.text for p in _mo(b''.join(self._post().streaming_content)).tables[1].cell(0, 0).paragraphs]
        self.assertEqual(nn, ['Nơi nhận:', '- Như trên;', '- Lưu: VT.'])

    def test_du_lieu_khong_hop_le(self):
        self.assertEqual(self._post(loai='xyz').status_code, 400)
        self.assertEqual(self._post(co_quan_ban_hanh=' ').status_code, 400)
        self.assertEqual(self._post(ngay='31/02').status_code, 400)
