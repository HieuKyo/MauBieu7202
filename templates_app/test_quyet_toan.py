"""Test báo cáo Quyết toán – Mẫu 30 (số liệu giả)."""
import io

import pandas as pd
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from .models import BaoCaoKy
from .report_quyet_toan_mau_31 import MAU_31
from .report_quyet_toan_views import MAU_CON, _doc_so

URL, URL_XUAT = reverse('quyet_toan_mau_30'), reverse('quyet_toan_mau_30_xuat')
TK = [('42    ', 0, 999), ('421101', 0, 1000.08), ('421201', 0, 0), ('423999', 0, 50), ('211101', 700, 0), ('353901', 0, 30),
      ('790001', 0, 88), ('790008', 0, 20), ('899001', 9, 0), ('971101', 0, 5), ('971201', 0, 6), ('454001', 0, 3.97), ('101101', 77, 0), (None, 1, 1)]


def _glcb41(tk=TK, ccy=None):
    df = pd.DataFrame([{'ccy': ccy, 'Acctcd': t, 'afterbal_dr': n, 'afterbal_cr': c} for t, n, c in tk])
    out = io.BytesIO()
    df.to_excel(out, index=False)
    return SimpleUploadedFile('GLCB41.xlsx', out.getvalue())


class Mau30Tests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_user('nv', password='x'))

    def _mau(self, resp):
        return {m['ma']: m for m in resp.context['cac_mau']}

    def test_thu_muc_quyet_toan(self):
        self.assertContains(self.client.get(reverse('report_hub')), reverse('quyet_toan'))
        self.assertContains(self.client.get(reverse('quyet_toan')), URL)
        self.assertEqual(self.client.get(URL).status_code, 200)

    def test_lay_so_du_tu_glcb41(self):
        mau = self._mau(self.client.post(URL, {'glcb41': _glcb41()}))
        dong = {ma: {d['tk']: d['so_du'] for d in m['dong']} for ma, m in mau.items()}
        # Đúng danh sách TK cấp V của mẫu (kể cả số dư 0); TK khác cùng nhóm chỉ được nhắc
        self.assertEqual(dong['18'], {'922001': 0, '926001': 0, '928001': 0})
        self.assertEqual((len(dong['13']), dong['13']['421101'], dong['13']['421201']), (12, 1000, 0))
        self.assertEqual((mau['13']['ngoai_mau'], mau['18']['ngoai_mau']), (['423999'], []))
        self.assertEqual(dong['15a']['211101'], 700)
        self.assertEqual(dong['20a'], {'971101': 5, '971103': 0, '971105': 0, '971109': 0})
        self.assertEqual(dong['23'], {'790008': 20, '790009': 0, '899001': 9})
        self.assertEqual(self.client.session['quyet_toan_mau_30']['101101'], 77)  # tiền mặt: dư nợ là số dương
        # 353901 dư có (ngược bên) → số âm
        self.assertEqual((dong['24a']['353901'], dong['24a']['454001']), (-30, 4))

    def test_file_sai(self):
        khac = io.BytesIO()
        pd.DataFrame({'a': [1]}).to_excel(khac, index=False)
        for f, loi in ((SimpleUploadedFile('a.xlsx', khac.getvalue()), 'không phải GLCB41'),
                       (_glcb41(ccy='USD'), 'tách theo loại tiền'), (_glcb41([('101101', 5, 0)]), 'không có tài khoản nào')):
            resp = self.client.post(URL, {'glcb41': f})
            self.assertContains(resp, loi)
            self.assertNotIn('cac_mau', resp.context)

    def test_xuat_excel(self):
        self.client.post(URL, {'glcb41': _glcb41()})
        resp = self.client.post(URL_XUAT, {'ngay': '2025-12-31', 'ngay_ky': '2026-01-02', 'nguoi_lap': 'Người Lập', 'dien_thoai': '0900',
                                           'so_13_421101': '1,000', 'so_13_421201': '', 'nn_13_421101': '=1+1'})
        wb = load_workbook(io.BytesIO(resp.content))
        self.assertEqual(wb.sheetnames, [m[0] for m in MAU_CON])
        ws = wb['13']
        self.assertEqual([c.value for c in ws[13]], [1, 'Giá Rai Bạc Liêu', 7202, '421101', 1000, 1000, '=IF(F13="","",E13-F13)', '=1+1'])
        self.assertEqual(ws['H13'].data_type, 's')  # chữ người dùng nhập không thành công thức
        self.assertIsNone(ws['F14'].value)
        self.assertEqual(ws['A8'].value, 'Ngày 31 tháng 12 năm 2025')
        self.assertEqual(ws['G25'].value, 'Giá Rai, ngày 02 tháng 01 năm 2026')
        self.assertIn('đến ngày 31/12/2025', wb['22']['A7'].value)

    def test_them_tai_khoan(self):
        self.client.post(URL, {'glcb41': _glcb41()})
        resp = self.client.post(URL_XUAT, {'ngay': '2025-12-31', 'ngay_ky': '2026-01-02', 'them_13': ['423999', '421101', '777777'],
                                           'so_13_423999': '40'})
        wb = load_workbook(io.BytesIO(resp.content))
        dong = [[c.value for c in r[3:6]] for r in wb['13'].iter_rows(min_row=13, max_row=26)]
        # Thêm đúng thứ tự, số dư lấy từ GLCB41; TK trùng hoặc không có trong GLCB41 thì bỏ qua
        self.assertEqual([d[0] for d in dong if d[0]], ['421101', '421201', '421202', '421203', '423101', '423201', '423202', '423203',
                                                        '423804', '423805', '423999', '425101', '427401'])
        self.assertIn(['423999', 50, 40], dong)
        self.assertEqual([wb['18'][f'D{r}'].value for r in range(13, 17)], ['922001', '926001', '928001', None])

    def test_them_mau(self):
        self.client.post(URL, {'glcb41': _glcb41()})
        resp = self.client.post(URL_XUAT, {'ngay': '2025-12-31', 'ngay_ky': '2026-01-02', 'mau_them': ['20b', '5', '13', '20b', 'x/y'],
                                           'ten_20b': 'Nợ lãi đã xử lý', 'them_20b': ['971201', '777777'], 'so_20b_971201': '6'})
        wb = load_workbook(io.BytesIO(resp.content))
        # Xếp theo số mẫu; mã trùng hoặc sai dạng bị bỏ qua
        self.assertEqual(wb.sheetnames, ['5', '13', '15a', '15b', '18', '20a', '20b', '22', '23', '24a'])
        self.assertEqual(wb['20b']['A7'].value, 'Tên mẫu biểu: Nợ lãi đã xử lý')
        self.assertEqual([c.value for c in wb['20b']['D13:F13'][0]], ['971201', 6, 6])
        self.assertIsNone(wb['20b']['D14'].value)
        self.assertEqual(wb['13']['D24'].value, '427401')

    def test_xuat_khi_chua_co_so_lieu_hoac_so_sai(self):
        self.assertRedirects(self.client.post(URL_XUAT), URL)
        self.client.post(URL, {'glcb41': _glcb41()})
        self.assertRedirects(self.client.post(URL_XUAT, {'ngay': '2025-12-31', 'ngay_ky': '2026-01-02', 'so_13_421101': '12,5'}), URL)

    def test_doc_so(self):
        self.assertEqual([_doc_so(s) for s in ('', '1,234,567', '1.234.567', ' 1234 ', '-5')], [None, 1234567, 1234567, 1234, -5])
        for sai in ('12.50', '1,234.5', 'abc'):
            self.assertRaises(ValueError, _doc_so, sai)

    def test_can_dang_nhap(self):
        self.client.logout()
        for url in (reverse('quyet_toan'), URL):
            self.assertEqual(self.client.get(url).status_code, 302)


class Mau31Tests(TestCase):
    URL = reverse('quyet_toan_mau_31')
    KY = {'ngay': '2025-12-31', 'ngay_ky': '2026-01-02'}

    def setUp(self):
        self.client.force_login(User.objects.create_user('nv', password='x'))

    def _xuat(self, **data):
        # Trình duyệt gửi đủ 8 ô cho mỗi dòng không khớp
        for k in [k for k in data if k.startswith('tt_')]:
            for so in range(5, 13):
                data.setdefault(f'c{so}{k[2:]}', '')
        return load_workbook(io.BytesIO(self.client.post(self.URL, {**self.KY, **data}).content))

    def test_lay_tai_khoan_va_so_du_tu_mau_30(self):
        self.assertContains(self.client.get(reverse('quyet_toan')), self.URL)
        self.assertContains(self.client.get(self.URL), 'Chưa có số dư')
        self.client.post(URL, {'glcb41': _glcb41()})
        self.client.post(URL_XUAT, {**self.KY, 'them_13': ['423999']})
        resp = self.client.get(self.URL)
        self.assertNotContains(resp, 'Chưa có số dư')
        mau = {m['ma']: {d['tk']: d['so_du'] for d in m['dong']} for m in resp.context['cac_mau']}
        self.assertEqual(list(mau['05']), ['994001', '994003'])
        self.assertEqual((len(mau['13']), mau['13']['421101'], mau['13']['423999']), (13, 1000, 50))  # gồm TK thêm ở Mẫu 30
        self.assertEqual(list(mau['18']), ['922001', '926001', '928001'])
        self.assertEqual((list(mau['14']), list(mau['16'])), (['421101', '423201', '423202'], ['211101', '213101']))

    def test_xuat_excel(self):
        wb = self._xuat(tt_05_994003='lech', c5_05_994003='01/02/2025', c6_05_994003='1.000', c9_05_994003='900', c12_05_994003='=1',
                        c6_05_994001='5', them_14=['401001', 'abc'], tt_24a_353901='lech', c5_24a_353901='Đối tượng A', c7_24a_353901='2,000',
                        tt_13_421101='lech', c6_13_421101='05/06/2025')
        self.assertEqual(wb.sheetnames, [m[0] for m in MAU_31])
        ws = wb['05']
        # Khớp đúng: gộp ô, bỏ qua số đã gõ; không khớp: ghi số liệu của riêng tài khoản đó
        self.assertEqual([c.value for c in ws[12]], [1, 'Giá Rai Bạc Liêu', 7202, '994001', 'Khớp đúng', None, None, 'Khớp đúng', None, None, None, None])
        self.assertIn('E12:G12', [str(m) for m in ws.merged_cells.ranges])
        self.assertEqual([c.value for c in ws[13]][3:], ['994003', '01/02/2025', 1000, None, None, 900, None, None, '=1'])
        self.assertEqual(ws['L13'].data_type, 's')
        self.assertEqual(ws['I1'].value, '1. Mẫu số 31/QT')
        self.assertEqual([wb['14'][f'D{r}'].value for r in range(12, 17)], ['401001', '421101', '423201', '423202', None])
        # Mỗi mẫu có 3 cột tình trạng riêng, chỉ cột tiền mới đọc thành số
        for ma, _, _, ba_cot in MAU_31:
            self.assertEqual([c.value for c in wb[ma]['E10:J10'][0]], [*ba_cot, *ba_cot])
        self.assertEqual([c.value for c in wb['24a']['E12:G12'][0]], ['Đối tượng A', None, 2000])
        self.assertEqual(wb['13']['F12'].value, '05/06/2025')

    def test_gom_sheet_cua_mau_30(self):
        self.assertLessEqual({m[0] for m in MAU_CON}, {m[0] for m in MAU_31})
        self.client.post(URL, {'glcb41': _glcb41()})
        self.client.post(URL_XUAT, {**self.KY, 'mau_them': ['20b', '14', '5'], 'ten_20b': 'Nợ lãi', 'them_20b': '971201'})
        mau = {m['ma']: m for m in self.client.get(self.URL).context['cac_mau']}
        # Mẫu thêm ở Mẫu 30 đi theo; mẫu 14, 5 (05) đã có sẵn nên không lặp
        self.assertEqual(list(mau), ['05', '13', '14', '15a', '15b', '16', '18', '20a', '20b', '22', '23', '24a'])
        self.assertEqual([(d['tk'], d['so_du']) for d in mau['20b']['dong']], [('971201', 6)])
        wb = self._xuat(mau_them='20b', ten_20b='Nợ lãi', them_20b='971201', cot1_20b='Cột A', cot1_13='Không đổi được',
                        tt_20b_971201='lech', c7_20b_971201='6')
        self.assertEqual([c.value for c in wb['20b']['E10:G10'][0]], ['Cột A', '-------', '-------'])
        self.assertEqual((wb['20b']['A7'].value, wb['20b']['G12'].value), ('Tên mẫu biểu: Nợ lãi', '6'))
        self.assertEqual([c.value for c in wb['20a']['E10:J10'][0]], ['-------'] * 6)
        self.assertEqual(wb['13']['E10'].value, 'Tên khách hàng')
        self.assertIn('đến ngày 31/12/2025', wb['22']['A7'].value)

    def test_nhieu_dong_mot_tai_khoan(self):
        cot = {f'c{so}_15a_211104': ['', '', ''] for so in range(5, 13)}
        cot.update(c5_15a_211104=['KH A', '', 'KH B'], c6_15a_211104=['1.000', '', '2.000'], c9_15a_211104=['900', '', ''])
        ws = self._xuat(tt_15a_211104='lech', tt_15a_211101='lech', **cot)['15a']
        # Dòng trống bị bỏ; TK không khớp chưa nhập gì vẫn có một dòng; TT đánh liên tục
        self.assertEqual([[ws[f'{c}{r}'].value for c in 'ADEFI'] for r in range(12, 16)],
                         [[1, '211101', None, None, None], [2, '211104', 'KH A', 1000, 900], [3, '211104', 'KH B', 2000, None],
                          [4, '211108', 'Khớp đúng', None, None]])
        self.assertIn('CHI NHÁNH TRƯỚC KHI TỔNG HỢP CHÍNH THỨC', ws['E9'].value)
        self.assertIn('CHI NHÁNH SAU KHI TỔNG HỢP CHÍNH THỨC', ws['H9'].value)

    def test_so_sai(self):
        resp = self.client.post(self.URL, {**self.KY, 'tt_05_994001': 'lech', **{f'c{so}_05_994001': '12,5' for so in range(5, 13)}})
        self.assertRedirects(resp, self.URL)


class LuuTienTrinhTests(TestCase):
    URL_31, URL_LUU, URL_XOA = reverse('quyet_toan_mau_31'), reverse('quyet_toan_luu'), reverse('quyet_toan_xoa')
    FORM = {'ngay': ['2025-12-31'], 'ngay_ky': ['2026-01-02'], 'so_13_421101': ['1.0'], 'them_13': ['423999'],
            'mau_them': ['20b'], 'ten_20b': ['Nợ lãi'], 'them_20b': ['971201']}

    def setUp(self):
        self.nv, self.nv2 = (User.objects.create_user(t, password='x') for t in ('nv', 'nv2'))
        self.admin = User.objects.create_superuser('ad', password='x')
        self.client.force_login(self.nv)
        self.so_du_ky = self.client.post(URL, {'glcb41': _glcb41()}).context['so_du_ky']

    def _luu(self, loai='qt_mau_30', form=None, **them):
        return self.client.post(self.URL_LUU, {'loai': loai, 'form': form or self.FORM, 'so_du_ky': self.so_du_ky,
                                               'ten_file': 'GLCB41.xlsx', **them}, content_type='application/json')

    def test_luu_va_mo_lai_mau_30(self):
        self.assertEqual(self._luu().status_code, 200)
        self.client.logout()
        self.client.force_login(self.nv)    # phiên mới, không còn số liệu cũ
        resp = self.client.get(URL + '?ky=2025-12')
        self.assertEqual(resp.context['ban_luu']['form'], self.FORM)    # giữ nguyên cả số đang gõ dở
        self.assertEqual((resp.context['ten_file'], resp.context['so_du']['421101']), ('GLCB41.xlsx', 1000))
        self.assertEqual([b['ten_ky'] for b in resp.context['ds_da_luu']], ['12/2025'])
        # Mở Mẫu 30 xong thì Mẫu 31 có tài khoản và mẫu thêm
        mau = {m['ma']: [d['tk'] for d in m['dong']] for m in self.client.get(self.URL_31).context['cac_mau']}
        self.assertIn('423999', mau['13'])
        self.assertEqual(mau['20b'], ['971201'])

    def test_luu_va_mo_lai_mau_31(self):
        form = {**self.FORM, 'tt_13_421101': ['lech'], 'c5_13_421101': ['KH A', 'KH B']}
        self.assertEqual(self._luu('qt_mau_31', form).status_code, 200)
        ky = BaoCaoKy.objects.get(loai='qt_mau_31')
        self.assertEqual(ky.lich_su.get().so_lieu, {})  # nhật ký không giữ tên khách hàng
        self.client.logout()
        self.client.force_login(self.nv)
        resp = self.client.get(self.URL_31 + '?ky=2025-12')
        self.assertEqual(resp.context['ban_luu']['form']['c5_13_421101'], ['KH A', 'KH B'])
        self.assertEqual([d['tk'] for m in resp.context['cac_mau'] if m['ma'] == '20b' for d in m['dong']], ['971201'])

    def test_hoi_truoc_khi_ghi_de(self):
        luc = self._luu().json()['luc']
        lan2 = self._luu(luc=luc)
        self.assertEqual(lan2.status_code, 200)
        cu = self._luu(luc=luc)     # đã có bản mới hơn
        self.assertEqual((cu.status_code, cu.json()['hoi_ghi_de']), (409, True))
        self.assertEqual(self._luu(luc=luc, ghi_de=True).status_code, 200)

    def test_quyen_mo_ban_luu(self):
        self._luu()
        self.client.force_login(self.nv2)
        resp = self.client.get(URL + '?ky=2025-12')
        self.assertEqual((resp.context['ban_luu'], resp.context['ds_da_luu']), (None, []))
        self.assertNotIn('cac_mau', resp.context)
        self.assertEqual(self._luu(ghi_de=True).status_code, 403)
        self.client.post(self.URL_XOA, {'loai': 'qt_mau_30', 'ky': '2025-12'})
        self.assertTrue(BaoCaoKy.objects.exists())
        # Admin mở và sửa giúp thì người lập vẫn giữ nguyên
        self.client.force_login(self.admin)
        self.assertIsNotNone(self.client.get(URL + '?ky=2025-12').context['ban_luu'])
        self.assertEqual(self._luu(ghi_de=True).status_code, 200)
        self.assertEqual(BaoCaoKy.objects.get().nguoi_lap, self.nv)

    def test_ky_da_chot_va_xoa(self):
        self._luu()
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('theo_doi_ky') + '?nam=2025'), 'Mẫu 30/QT')
        self.client.post(reverse('chot_ky'), {'loai': 'qt_mau_30', 'ky': '2025-12', 'hanh_dong': 'chot'})
        self.client.force_login(self.nv)
        self.assertEqual(self._luu(ghi_de=True).status_code, 409)
        self.client.post(self.URL_XOA, {'loai': 'qt_mau_30', 'ky': '2025-12'})
        self.assertTrue(BaoCaoKy.objects.exists())
        BaoCaoKy.objects.update(da_chot=False)
        self.client.post(self.URL_XOA, {'loai': 'qt_mau_30', 'ky': '2025-12'})
        self.assertFalse(BaoCaoKy.objects.exists())

    def test_du_lieu_sai(self):
        for sai in ({'loai': 'ton_quy_atm'}, {'so_du_ky': 'gia-mao'}, {'form': {'ngay': ['']}}, {'form': {'ngay': 'x'}}, {'form': [1]}):
            self.assertEqual(self._luu(**sai).status_code, 400, sai)
        self.assertFalse(BaoCaoKy.objects.exists())

    def test_xuat_dung_so_du_cua_trang_dang_mo(self):
        self.client.post(URL, {'glcb41': _glcb41([('421101', 0, 5)])})     # tab khác tải file khác
        resp = self.client.post(URL_XUAT, {'ngay': '2025-12-31', 'ngay_ky': '2026-01-02', 'so_du_ky': self.so_du_ky})
        self.assertEqual(load_workbook(io.BytesIO(resp.content))['13']['E13'].value, 1000)
