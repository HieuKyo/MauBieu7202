"""Test phần đầu văn bản (Quốc hiệu, Tiêu ngữ, tên cơ quan, địa danh – ngày tháng theo NĐ 30/2020)
và danh sách "từ đúng — không sửa" của kiểm tra chính tả."""
from django.contrib.auth.models import Permission, User
from django.test import TestCase
from django.urls import reverse
from docx import Document
from docx.shared import Pt

from . import chinh_ta_service as ct
from . import van_ban_service as vb
from .models import LoiChinhTa
from .test_van_ban import DAI, _docx_sai, _mo


def _docx_dau(qh='Cộng hoà xã hội chủ nghĩa Việt Nam', tn='Độc lập – Tự do – Hạnh phúc',
              ngay='Giá Rai ngày 5 tháng 03 năm 2026', ban_hanh_dam=True, gach=False, vach=None):
    d = Document()
    t = d.add_table(rows=1, cols=2)
    trai, phai = t.cell(0, 0), t.cell(0, 1)
    trai.paragraphs[0].add_run('NGÂN HÀNG NÔNG NGHIỆP VÀ PTNT VIỆT NAM').font.size = Pt(13)
    r = trai.add_paragraph().add_run('CHI NHÁNH GIÁ RAI BẠC LIÊU')
    r.bold, r.font.size, r.font.underline = ban_hanh_dam, Pt(13), gach
    trai.add_paragraph('Số: 12/CV-GR')
    phai.paragraphs[0].add_run(qh)
    phai.add_paragraph(tn)
    if vach:
        phai.add_paragraph(vach)  # dòng kẻ gõ tay dưới Tiêu ngữ
    phai.add_paragraph(ngay)
    d.add_paragraph('Nội dung' + DAI)
    return vb.luu_docx(d)


def _loi(data):
    return {i: ' | '.join(l) for i, l in vb.loi_theo_doan(vb.kiem_tra(_mo(data))).items()}


def _muc_dau(doc):
    return {m['key']: m['mo_ta'] for m in vb.kiem_tra(doc) if m['nhom'] == 'dau'}


class DauVanBanTests(TestCase):
    def test_phat_hien_loi(self):
        l = _loi(_docx_dau())
        self.assertIn('Tên cơ quan chủ quản: chưa căn giữa', l[0])
        self.assertIn('Thiếu đường kẻ ngang (gạch dưới) dưới tên cơ quan ban hành', l[1])
        self.assertNotIn('Tên cơ quan', l.get(2, ''))  # dòng "Số:" không phải tên cơ quan
        for chu in ('Quốc hiệu: chưa viết in hoa', 'Quốc hiệu: chưa in đậm', 'Quốc hiệu: cỡ chữ 11'):
            self.assertIn(chu, l[3])
        for chu in ('Tiêu ngữ: chưa in đậm', 'Thiếu đường kẻ ngang (gạch dưới) dưới Tiêu ngữ'):
            self.assertIn(chu, l[4])
        self.assertNotIn('gạch', l[4].replace('gạch dưới', ''))  # gạch "–" (Word tự đổi) được chấp nhận
        self.assertIn('gạch dài', _loi(_docx_dau(tn='Độc lập — Tự do — Hạnh phúc'))[4])
        for chu in ('thiếu dấu phẩy', 'ngày 05', 'Tháng 3 không ghi số 0', 'chưa viết nghiêng'):
            self.assertIn(chu, l[5])

    def test_ten_co_quan_dam_va_gach_duoi(self):
        self.assertIn('Tên cơ quan ban hành: chưa in đậm', _loi(_docx_dau(ban_hanh_dam=False))[1])
        self.assertNotIn('đường kẻ', _loi(_docx_dau(gach=True))[1])

    def test_viet_sai_chu(self):
        l = _loi(_docx_dau(qh='CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIÊT NAM', tn='Độc lập - tự do - hạnh phúc'))
        self.assertIn('Quốc hiệu viết chưa đúng', l[3])
        self.assertIn('viết hoa chữ cái đầu mỗi cụm từ', l[4])
        self.assertIn('Tiêu ngữ viết chữ in thường', _loi(_docx_dau(tn='ĐỘC LẬP - TỰ DO - HẠNH PHÚC'))[4])

    def test_hoa_kieu_cu_duoc_chap_nhan(self):
        self.assertNotIn('viết chưa đúng', _loi(_docx_dau(qh='CỘNG HOÀ XÃ HỘI CHỦ NGHĨA VIỆT NAM')).get(3, ''))

    def test_chuan_hoa_het_loi(self):
        doc = _mo(_docx_dau())
        vb.chuan_hoa(doc)
        moi = _mo(vb.luu_docx(doc))
        self.assertEqual(vb.kiem_tra(moi), [])
        self.assertEqual([p.text for p in moi.tables[0].cell(0, 1).paragraphs],
                         ['CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', 'Độc lập – Tự do – Hạnh phúc',
                          'Giá Rai, ngày 05 tháng 3 năm 2026'])
        ban_hanh = moi.tables[0].cell(0, 0).paragraphs[1].runs[0]
        self.assertTrue(ban_hanh.bold and ban_hanh.underline)
        self.assertTrue(moi.tables[0].cell(0, 1).paragraphs[2].runs[0].italic)

    def test_vach_gach_noi_khong_phai_net_lien(self):
        # "-------" dưới Tiêu ngữ là nét đứt (NĐ 30: đường kẻ ngang nét liền) → báo lỗi, sửa: gạch chân chữ, bỏ dòng "---"
        self.assertIn('Đường kẻ dưới Tiêu ngữ phải là nét liền', _loi(_docx_dau(vach='-------------------------'))[4])
        self.assertNotIn('kẻ', _loi(_docx_dau(vach='_____________________'))[4].replace('gạch dưới', ''))
        doc = _mo(_docx_dau(vach='-------------------------'))
        vb.chuan_hoa(doc)
        moi = _mo(vb.luu_docx(doc))
        o = moi.tables[0].cell(0, 1).paragraphs
        self.assertTrue(all(r.underline for r in o[1].runs))
        self.assertEqual(o[2].text, '')
        self.assertFalse([m for m in vb.kiem_tra(moi) if m['key'] == 'dau:tn'])

    def test_chi_sua_vai_tro_duoc_chon(self):
        doc = _mo(_docx_dau())
        vb.chuan_hoa(doc, {'dau:ng'})
        self.assertEqual(doc.tables[0].cell(0, 1).paragraphs[0].text, 'Cộng hoà xã hội chủ nghĩa Việt Nam')
        self.assertEqual(set(_muc_dau(_mo(vb.luu_docx(doc)))), {'dau:qh', 'dau:co_quan', 'dau:tn'})

    def test_thang_1_2_them_so_0(self):
        data = _docx_dau(ngay='Bạc Liêu, ngày 15 tháng 2 năm 2026')
        self.assertIn('Tháng 1, 2 phải thêm số 0: tháng 02', _loi(data)[5])
        doc = _mo(data)
        vb.chuan_hoa(doc)
        self.assertEqual(doc.tables[0].cell(0, 1).paragraphs[2].text, 'Bạc Liêu, ngày 15 tháng 02 năm 2026')

    def test_ngay_de_trong(self):
        l = _loi(_docx_dau(ngay='Giá Rai, ngày      tháng      năm 2026'))
        self.assertNotIn('thiếu dấu phẩy', l[5])
        self.assertIn('chưa viết nghiêng', l[5])

    def test_van_ban_dang_dung_dau_sao(self):
        d = Document()
        t = d.add_table(rows=1, cols=2)
        trai = t.cell(0, 0)
        trai.paragraphs[0].add_run('ĐẢNG BỘ AGRIBANK CN BẠC LIÊU')
        trai.add_paragraph().add_run('CHI BỘ AGRIBANK CHI NHÁNH').bold = True
        trai.add_paragraph().add_run('GIÁ RAI BẠC LIÊU').bold = True
        trai.add_paragraph('*')
        t.cell(0, 1).paragraphs[0].add_run('CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM')
        l = _loi(vb.luu_docx(d))
        self.assertNotIn('đường kẻ', l.get(2, ''))  # dấu * dưới tên cơ quan = đường phân cách
        self.assertNotIn('chưa in đậm', l.get(1, ''))  # 2 dòng đậm cuối đều là tên cơ quan ban hành

    def test_khong_co_quoc_hieu(self):
        self.assertEqual(_muc_dau(_mo(_docx_sai())), {})

    def test_loi_can_sua_tay(self):
        muc = {m['key']: m for m in vb.kiem_tra(_mo(_docx_dau(qh='Cộng hòa xã hội chủ nghĩa Việt Nam (bản sao)')))}
        self.assertFalse(muc['dau:qh:tay']['sua_duoc'])
        self.assertTrue(muc['dau:qh']['sua_duoc'])


def _docx_mot_doan(gach_chi_nhanh=False):
    """Bố cục như công văn thật: mỗi ô bảng là MỘT đoạn, các dòng ngắt bằng Shift+Enter."""
    d = Document()
    t = d.add_table(rows=1, cols=2)
    trai, phai = t.cell(0, 0).paragraphs[0], t.cell(0, 1).paragraphs[0]

    def them(p, chu, dam=False, nghieng=False, gach=False, ngat=True):
        r = p.add_run(chu)
        r.bold, r.italic, r.underline, r.font.size = dam, nghieng, gach, Pt(13)
        if ngat:
            r.add_break()
    for dong in ('NGÂN HÀNG NÔNG NGHIỆP', 'VÀ PHÁT TRIỂN NÔNG THÔN', 'VIỆT NAM'):
        them(trai, dong, dam=True)
    them(trai, 'CHI NHÁNH BẠC LIÊU', dam=True, gach=gach_chi_nhanh)
    trai.runs[-1].add_break()
    them(trai, 'Số: 1233/NHNo.BL-TH', dam=True)
    them(trai, 'V/v triển khai thực hiện Thông tư', nghieng=True)
    them(trai, 'số 126/2025/TT-BTC ngày 24/12/2025', nghieng=True, ngat=False)
    for p in (trai, phai):
        p.alignment = 1  # căn giữa
    them(phai, 'CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM', dam=True)
    r = phai.add_run('Độc lập – Tự do – Hạnh phúc')
    r.bold, r.font.size = True, Pt(14)
    r.add_break()
    them(phai, '_______________________', dam=True)
    phai.runs[-1].add_break()
    r = phai.add_run('Bạc Liêu, ngày 29 tháng 4 năm 2026')
    r.italic, r.font.size = True, Pt(14)
    d.add_paragraph('Kính gửi: Giám đốc các Chi nhánh loại II trực thuộc.')
    return vb.luu_docx(d)


class DauVanBanMotDoanTests(TestCase):
    """Lỗi thật đã gặp: ô tiêu đề là một đoạn nhiều dòng → báo sai và chuẩn hóa xóa mất Tiêu ngữ."""

    def test_chi_bao_thieu_gach_duoi_ten_co_quan(self):
        self.assertEqual(_muc_dau(_mo(_docx_mot_doan())),
                         {'dau:co_quan': ['Thiếu đường kẻ ngang (gạch dưới) dưới tên cơ quan ban hành']})

    def test_dung_het_khong_bao_loi(self):
        self.assertEqual(_muc_dau(_mo(_docx_mot_doan(gach_chi_nhanh=True))), {})

    def test_chuan_hoa_giu_nguyen_noi_dung(self):
        doc = _mo(_docx_mot_doan())
        vb.chuan_hoa(doc)
        moi = _mo(vb.luu_docx(doc))
        trai, phai = moi.tables[0].cell(0, 0).paragraphs[0], moi.tables[0].cell(0, 1).paragraphs[0]
        self.assertEqual(phai.text, 'CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM\nĐộc lập – Tự do – Hạnh phúc\n'
                                    '_______________________\n\nBạc Liêu, ngày 29 tháng 4 năm 2026')
        self.assertIn('Số: 1233/NHNo.BL-TH\nV/v triển khai thực hiện Thông tư', trai.text)
        gach = {r.text: bool(r.underline) for r in trai.runs if r.text.strip()}
        self.assertTrue(gach['CHI NHÁNH BẠC LIÊU'])
        self.assertFalse(gach['Số: 1233/NHNo.BL-TH'] or gach['V/v triển khai thực hiện Thông tư'])
        self.assertFalse(any(r.font.all_caps for r in trai.runs))
        self.assertEqual(vb.kiem_tra(moi), [])

    def test_khong_ghi_de_dong_co_noi_dung_khac(self):
        doc = _mo(_docx_dau(qh='Cộng hòa xã hội chủ nghĩa Việt Nam (bản sao)'))
        vb.chuan_hoa(doc)
        self.assertEqual(doc.tables[0].cell(0, 1).paragraphs[0].text, 'Cộng hòa xã hội chủ nghĩa Việt Nam (bản sao)')

    def test_chinh_ta_khong_vat_qua_ngat_dong(self):
        doc = _mo(_docx_mot_doan())
        text = ct.van_ban_doan(doc)[0]
        cau = [c for _, c in ct._cac_cau(text)]
        self.assertIn('V/v triển khai thực hiện Thông tư', cau)
        self.assertIn('số 126/2025/TT-BTC ngày 24/12/2025', cau)
        # gợi ý giả vào dòng cuối → áp dụng đúng chỗ dù đoạn có nhiều dòng
        bd = text.index('ngày 24')
        ct.ap_dung(doc, [{'idx': 0, 'start': bd, 'end': bd + 4, 'cu': 'ngày', 'moi': 'NGÀY'}])
        self.assertIn('số 126/2025/TT-BTC NGÀY 24/12/2025', doc.tables[0].cell(0, 0).paragraphs[0].text)

    def test_xem_truoc_danh_dau_dung_cho(self):
        doc = _mo(_docx_mot_doan())
        text = ct.van_ban_doan(doc)[0]
        bd = text.index('Thông tư')
        h = vb.render_html(doc, None, {0: [{'start': bd, 'end': bd + 8, 'id': 7}]})
        self.assertIn('<mark class="vb-goiy" data-gy="7">Thông tư</mark>', h)


class TuDungTests(TestCase):
    def test_bo_qua_tu_dung_va_viet_tat(self):
        def g(cau, sua, bo_qua=frozenset()):
            return [(x['cu'], x['moi']) for x in ct._goi_y_ai(0, cau, sua, bo_qua)]
        cau, sua = 'ĐẢNG BỘ AGRIBANK CN BẠC LIÊU', 'đảng bộ agribank còn bạc liệu'
        # CN không có nguyên âm → bỏ; "Bạc Liêu" có trong từ điển tên riêng, "bạc liệu" thì không → bỏ
        self.assertEqual(g(cau, sua), [])
        self.assertEqual(g('ĐẢNG BỘ AGRIBANK CN', 'đảng bộ agribank còn'), [])
        self.assertEqual(g(cau, sua, {'bạc', 'liêu'}), [])

    def test_tu_dien_tach_tu_dung(self):
        LoiChinhTa.objects.all().delete()
        LoiChinhTa.objects.create(sai='giá rai', dung='Giá Rai')
        LoiChinhTa.objects.create(sai='tính dụng', dung='tín dụng')
        td = ct.nap_tu_dien()
        self.assertEqual(td['bo_qua_hoa'], {'giá rai'})
        self.assertEqual(td['map'], {'tính dụng': ('tín dụng', True)})
        self.assertEqual(list(td['map']), ['tính dụng'])
        self.assertEqual(ct.goi_y(['Giá Rai'], dung_ai=False, tu_dien=td), [[]])

    def test_nut_tu_dung(self):
        u = User.objects.create_user('u1', password='x')
        self.client.force_login(u)
        url = reverse('van_ban_tu_dung')
        self.assertEqual(self.client.post(url, {'tu': 'RAI'}).status_code, 403)
        u.user_permissions.add(Permission.objects.get(codename='add_loichinhta'))
        self.client.force_login(User.objects.get(pk=u.pk))
        self.assertEqual(self.client.post(url, {'tu': 'GIÁ RAI'}).json()['tu'], 'Giá Rai')
        self.assertEqual(LoiChinhTa.objects.get(sai='giá rai').dung, 'Giá Rai')
        LoiChinhTa.objects.update_or_create(sai='chi ân', defaults={'dung': 'tri ân'})
        self.client.post(url, {'tu': 'chi ân'})  # cặp lỗi được đánh dấu là từ đúng
        self.assertEqual(LoiChinhTa.objects.get(sai='chi ân').dung, 'chi ân')
        self.assertIn('chi ân', ct.nap_tu_dien()['bo_qua'])
