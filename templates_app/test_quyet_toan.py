"""Test báo cáo Quyết toán – Mẫu 30 (số liệu giả)."""
import io

import pandas as pd
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from .report_quyet_toan_views import MAU_CON, _doc_so

URL, URL_XUAT = reverse('quyet_toan_mau_30'), reverse('quyet_toan_mau_30_xuat')
TK = [('42    ', 0, 999), ('421101', 0, 1000.08), ('421201', 0, 0), ('423999', 0, 50), ('211101', 700, 0), ('353901', 0, 30),
      ('790001', 0, 88), ('790008', 0, 20), ('899001', 9, 0), ('971101', 0, 5), ('971201', 0, 6), ('454001', 0, 3.97), (None, 1, 1)]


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
