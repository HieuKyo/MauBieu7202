"""Test Báo cáo tổng kết năm (số liệu giả)."""
import io
import json
from datetime import date

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from .bao_cao_thang_doc import mo_trong_nam
from .bao_cao_thang_mau import MA_DOI_CHIEU, tat_ca_ma
from .models import ATMReportUpload, ATMTransactionReport, BaoCaoKy
from .report_tong_ket_nam import DONG, FILE_MAU, PHAN_1, _chuan

URL, URL_DOC, URL_LUU, URL_XUAT = (reverse(n) for n in ('tong_ket_nam', 'tong_ket_nam_doc_file', 'tong_ket_nam_luu', 'tong_ket_nam_xuat'))


class TongKetNamTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser('ad', password='x'))

    def _thang(self, ky, **so):
        BaoCaoKy.objects.create(loai='bao_cao_thang', ky=ky, ngay_lap='2027-01-01T00:00Z', so_lieu={'truoc': {}, 'truoc_quy': {}, 'nguon': {}, 'khac': [], **so})

    def _luu(self, nam=2026, **so):
        return self.client.post(URL_LUU, json.dumps({'nam': nam, 'truoc': {}, 'ke_hoach': {}, 'nay': {}, **so}), content_type='application/json')

    def test_khai_bao_khop_file_mau(self):
        self.assertEqual({h.removeprefix('lk:') for d in DONG for h in d[5]} - tat_ca_ma() - MA_DOI_CHIEU, set())
        ws = load_workbook(FILE_MAU).active
        self.assertEqual([_chuan(ws[f'B{d[0]}'].value) for d in DONG], [_chuan(d[2]) for d in DONG])
        self.assertEqual([ws[f'{c}{d[0]}'].value for d in DONG for c in 'DE'], [None] * 2 * len(DONG))      # file mẫu không có số liệu thật

    def test_tu_tinh(self):
        self._thang(date(2026, 11, 1), thang={'the_nd': 999})
        self._thang(date(2026, 12, 1), thang={'the_nd': 5, 'the_qt': 1, 'emobile': 2, 'sms': 3, 'nhac_no_tong': 1000, 'the_nd_hl': 200, 'the_so_du': 1030, 'tk_ca_nhan': 7, 'dc_dp_so_dep': 9},
                    truoc={'the_nd': 50, 'the_qt': 10, 'emobile': 20, 'sms': 30})
        for m, ma, mon, tien in ((1, '0210', 3, 2000000), (2, '0210', 4, 5400000), (2, '0200', 90, 90000000)):
            up, _ = ATMReportUpload.objects.get_or_create(report_period=date(2026, m, 1), defaults={'file_name': 'a'})
            ATMTransactionReport.objects.create(upload=up, branch_code='7202', atm_no='1', tx_code=ma, tx_count=mon, tx_amount=tien, report_period=up.report_period)
        r = self.client.get(URL, {'nam': 2026})
        nay = r.context['du_lieu']['nay']
        self.assertEqual(nay, {'the': 66, 'mb': 55, 'plus': 22, 'the_qt': 11, 'sms_loan': 1000, 'sms_loan_phi': 1.65, 'the_hl': 200, 'so_du_the': 5.15, 'tk_hd': 7, 'so_dep': 9, 'cdm_mon': 7, 'cdm_tien': 7})
        self.assertTrue(any('thiếu tháng 3, 4' in n for n in r.context['nhac']))
        self.assertFalse(any('chưa đủ cả năm' in n for n in r.context['nhac']))

    def test_chua_du_nam(self):
        self.assertContains(self.client.get(URL, {'nam': 2026}), 'TỔNG KẾT NĂM 2026')
        self._thang(date(2026, 11, 1), thang={'the_nd': 5})
        self.assertContains(self.client.get(URL, {'nam': 2026}), 'mới lưu đến kỳ 11/2026')
        self.assertContains(self.client.get(URL, {'nam': 2025}), 'Chưa có kỳ Báo cáo tháng nào của năm 2025')

    def test_luu_xuat_nap_lai(self):
        so = {'truoc': {'the': 100, 'so_du_the': 7.15, 'ct_mon': 8, 'ct_tien': 9}, 'ke_hoach': {'the': 120}, 'nay': {'the': 90, 'so_du_the': 6.5}}
        self.assertEqual(self._luu(**so).status_code, 200)
        r = self.client.get(URL_XUAT, {'nam': 2026})
        ws = load_workbook(io.BytesIO(r.content)).active
        self.assertEqual([ws[o].value for o in ('B1', 'D3', 'D5', 'E5', 'F5', 'G5', 'D16', 'E16')],
                         ['BÁO CÁO TỔNG KẾT NĂM 2026', 'Thực hiện năm 2025', 100, 120, 90, '=IF(OR(D5="",F5=""),"",F5-D5)', 7.15, 6.5])
        self.assertFalse(any('{' in str(c.value) for h in ws.iter_rows() for c in h))
        nap = lambda nam, nd=r.content: self.client.post(URL_DOC, {'nam': nam, 'tep': SimpleUploadedFile('a.xlsx', nd)})
        self.assertEqual(nap(2026).json(), {'truoc': so['truoc'], 'ke_hoach': so['ke_hoach']})
        self.assertEqual((nap(2025).status_code, nap(2026, b'hong').status_code), (400, 400))
        self.assertEqual(self.client.get(URL, {'nam': 2027}).context['du_lieu']['truoc'], so['nay'])      # năm sau lấy số năm nay làm số năm trước
        self.assertEqual(self.client.get(URL, {'xem': 'tong_ket_nam', 'ky': '2026-12'}).context['nam'], '2026')

    def test_phi_sms_loan_file_cu(self):
        """File cũ nhân 1,65 (nghìn đồng) thì đổi về triệu đồng; số đã đúng đơn vị thì giữ."""
        for phi, dung in ((1650, 1.65), (1.65, 1.65), (2, 2)):
            self._luu(truoc={'sms_loan': 1000, 'sms_loan_phi': phi})
            nd = self.client.get(URL_XUAT, {'nam': 2026}).content
            r = self.client.post(URL_DOC, {'nam': 2026, 'tep': SimpleUploadedFile('a.xlsx', nd)}).json()
            self.assertEqual(r['truoc'], {'sms_loan': 1000, 'sms_loan_phi': dung})

    def test_doc_slkhdv(self):
        def doc(*so_lieu, nhom='SLKH SDDV có số dư  TK > 0 (AD 02/04/2025)'):
            wb = Workbook()
            for d in (['', 'Ngân hàng'], [], ['STT', 'CHỈ TIÊU', 'Số lượng TKTT', nhom, '', '', '', 'Số lượng KH sử dụng DV'], ['', '', '', *['EMB', 'OTT', 'SMS', 'LN'] * 2], *so_lieu):
                wb.active.append(d)
            out = io.BytesIO()
            wb.save(out)
            return self.client.post(URL_DOC, {'loai': 'slkhdv', 'tep': SimpleUploadedFile('a.xlsx', out.getvalue())})
        dong = ['', 'Giá trị', 8001, 4002, 2003, 2504, 1005, 4506, 2207, 2608, 1909]
        for d in (dong, [f'{v:,}' if type(v) is int else v for v in dong]):
            self.assertEqual(doc(d).json(), {'plus_hd': 4002, 'ott_lk': 2003})
        for r in (doc(), doc(dong, dong), doc(dong, nhom='Khác')):
            self.assertEqual(r.status_code, 400)
        self.assertEqual(self._luu(nay={'ott_lk': 2003}).status_code, 200)
        self.assertEqual(self.client.get(URL, {'nam': 2027}).context['du_lieu']['truoc'], {'ott_lk': 2003})     # năm sau tự có số đầu

    def test_sai_va_quyen(self):
        for so in ({'nay': {'la': 1}}, {'nay': {'the': '1'}}, {'nay': {'the': True}}, {'nay': []}, {'nam': 'x'}):
            self.assertEqual(self._luu(**so).status_code, 400, so)
        self.assertRedirects(self.client.get(URL_XUAT, {'nam': 2020}), URL)
        self._luu()
        BaoCaoKy.objects.update(da_chot=True)
        self.assertEqual(self._luu().status_code, 409)
        self.client.force_login(User.objects.create_user('nv', password='x'))
        for r in (self.client.get(URL), self._luu(), self.client.get(URL_XUAT, {'nam': 2026}), self.client.post(URL_DOC)):
            self.assertRedirects(r, reverse('report_hub'), fetch_redirect_response=False)
        self.assertEqual(len(PHAN_1), 7)

    def test_mo_trong_nam(self):
        import pandas as pd
        df = pd.DataFrame({'DP_TYPE_CODE': ["'236 ", "'238", "'OSB", "'236", "'205"], 'OPENING_DATE': ["'20260105", "'20261231", "'20260601", "'20250105", "'20260105"]})
        self.assertEqual(mo_trong_nam(df, date(2026, 12, 1)), {'dc_dp_so_dep': 2, 'dc_dp_tk_plus': 1})
