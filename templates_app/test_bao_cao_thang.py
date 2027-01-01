"""Test Báo cáo tháng (số liệu giả)."""
import io
import json
import zipfile
from datetime import date

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from .bao_cao_thang_mau import CAC_MAU, TRUONG, luoi, nguon_o, o_cua_mau
from .bao_cao_thang_views import so_lieu_moi
from .models import BaoCaoKy
from .report_thu_ho_views import THU_HO_HOC_PHI_MA_DV_TRUONG

URL, URL_DOC, URL_LUU, URL_XUAT = (reverse(n) for n in ('bao_cao_thang', 'bao_cao_thang_doc_file', 'bao_cao_thang_luu', 'bao_cao_thang_xuat'))
RONG = {'thang': {}, 'truoc': {}, 'truoc_quy': {}, 'nguon': {}, 'khac': []}


def _xlsx(cac_dong):
    wb = Workbook()
    for d in cac_dong:
        wb.active.append(d)
    out = io.BytesIO()
    wb.save(out)
    return SimpleUploadedFile('a.xlsx', out.getvalue())


class BaoCaoThangTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser('ad', password='x'))

    def _luu(self, ky, **so):
        return self.client.post(URL_LUU, json.dumps({**RONG, 'ky': ky, **so}), content_type='application/json')

    def _doc(self, **tep):
        return self.client.post(URL_DOC, {'ky': '2026-11', **tep}).json()

    def test_chi_admin(self):
        self._luu('2026-11')
        self.client.force_login(User.objects.create_user('nv', password='x'))
        for r in (self.client.get(URL), self._luu('2026-12'), self.client.get(URL_XUAT, {'ky': '2026-11', 'mau': 'spdv'}), self.client.post(URL_DOC)):
            self.assertRedirects(r, reverse('report_hub'), fetch_redirect_response=False)
        self.assertNotContains(self.client.get(reverse('report_hub')), URL)
        self.assertEqual(BaoCaoKy.objects.count(), 1)

    def test_luy_ke_sang_ky_sau(self):
        self._luu('2026-11', thang={'the_nd': 5, 'qr_nam_truoc': 100, 'qr_moi': 3, 'mo_hssv': 9}, truoc={'the_nd': 50, 'qr_moi': 20}, truoc_quy={'the_nd': 7},
                  nguon={'atm_mon': 'Nguồn A'}, khac=[{'ten': 'Báo cáo A', 'xong': True, 'ghi_chu': 'x'}, {'ten': ' '}])
        d = so_lieu_moi(date(2026, 12, 1))              # cùng năm, cùng quý
        self.assertEqual((d['truoc']['the_nd'], d['truoc_quy']['the_nd'], d['thang']), (55, 12, {'qr_nam_truoc': 100}))
        self.assertEqual((d['nguon'], d['khac']), ({'atm_mon': 'Nguồn A'}, [{'ten': 'Báo cáo A', 'nguon': '', 'noi_nhan': '', 'ghi_chu': '', 'xong': False}]))
        d = so_lieu_moi(date(2027, 1, 1))               # sang năm
        self.assertEqual((d['truoc'], d['truoc_quy'], d['thang']), ({}, {}, {'qr_nam_truoc': 123}))

    def test_sang_quy(self):
        self._luu('2026-09', thang={'the_nd': 5}, truoc={'the_nd': 50}, truoc_quy={'the_nd': 7})
        d = so_lieu_moi(date(2026, 10, 1))
        self.assertEqual((d['truoc']['the_nd'], d['truoc_quy']), (55, {}))
        self.assertNotContains(self.client.get(URL, {'ky': '2026-10'}), 'Kỳ liền trước chưa lưu')
        self.assertContains(self.client.get(URL, {'ky': '2026-11'}), 'Kỳ liền trước chưa lưu')

    def test_luu_sai_va_da_chot(self):
        for so in ({'thang': {'la': 1}}, {'thang': {'the_nd': '5'}}, {'thang': {'the_nd': True}}, {'thang': {'ly_do_1': 5}}, {'thang': []}):
            self.assertEqual(self._luu('2026-11', **so).status_code, 400, so)
        self.assertEqual(self._luu('sai').status_code, 400)
        self._luu('2026-11', thang={'the_nd': 1})
        BaoCaoKy.objects.update(da_chot=True)
        self.assertEqual(self._luu('2026-11', thang={'the_nd': 2}).status_code, 409)
        self.assertEqual(BaoCaoKy.objects.get().so_lieu['thang'], {'the_nd': 1})

    def test_xuat(self):
        self._luu('2026-12', thang={'the_nd': 5, 'pos_mon': 2, 'pos_ghi_chu': '=1+1', 'dong_cn_tq': 4, 'truong:Trường Mới:mon': 8, 'kb_thu_mon': 6},
                  truoc={'the_nd': 50, 'dong_cn_tq': 10})
        r = self.client.get(URL_XUAT, {'ky': '2026-12', 'mau': 'tat_ca'})
        z = zipfile.ZipFile(io.BytesIO(r.content))
        self.assertEqual(len(z.namelist()), 7)
        for ten in z.namelist():
            wb = load_workbook(io.BytesIO(z.read(ten)))
            ws = wb.active
            self.assertEqual((len(wb.worksheets), wb.views[0].firstSheet), (1, 0), ten)     # khác đi là Excel không mở được file
            chu = ' '.join(str(c.value) for h in ws.iter_rows() for c in h if c.value is not None)
            self.assertNotRegex(chu, r'\{\w+\}|#REF|\[1\]')
            self.assertTrue('2026' in chu or '2027' in chu, ten)
            self.assertFalse(any(c.comment for h in ws.iter_rows() for c in h))
        mo = lambda mau, **k: load_workbook(io.BytesIO(self.client.get(URL_XUAT, {'ky': '2026-12', 'mau': mau, **k}).content)).active
        the = mo('the', nguon='1')
        self.assertEqual((the['C13'].value, the['E13'].value, the['B34'].value, the['B34'].data_type), (5, 55, '=1+1', 's'))
        self.assertIn('THE CSP', the['C13'].comment.text)
        m = mo('m2002')
        self.assertEqual((m['B35'].value, m['C35'].value, m['C37'].value, m['C46'].value, m['C47'].value),
                         ('Trường Mới', 8, 6, None, 'Giá Rai, ngày 01 tháng 01 năm 2027'))
        self.assertTrue(str(mo('dongmo')['F19'].value).startswith('='))

    def test_xuat_ky_chua_luu(self):
        self.assertRedirects(self.client.get(URL_XUAT, {'ky': '2026-12', 'mau': 'spdv'}), URL)

    def test_moi_o_co_nguon_va_hien_tren_trang(self):
        for ma in CAC_MAU:
            o = o_cua_mau(ma, RONG)
            self.assertTrue(all(nguon_o(RONG, x) for x in o.values()))
            self.assertEqual(sum(1 for h in luoi(ma, date(2026, 11, 1), RONG)['dong'] for c in h if c['spec']), len(o), ma)
        r = self.client.get(URL, {'ky': '2026-11'})
        self.assertContains(r, 'Nạp số liệu đầu kỳ')
        self.assertContains(r, 'data-hang="lk:atm_mon"')

    def test_lo_luu_ky_sau_truoc_ky_dau(self):
        self._luu('2026-12', thang={'the_nd': 1})
        self.assertNotContains(self.client.get(URL, {'ky': '2026-12'}), 'id="nutLayLai"')
        self._luu('2026-11', thang={'the_nd': 5}, truoc={'the_nd': 50})
        r = self.client.get(URL, {'ky': '2026-12'})
        self.assertContains(r, 'id="nutLayLai"')
        self.assertContains(r, 'id="fileDauKy"')        # kỳ đã lưu vẫn có chỗ nạp
        self._luu('2026-12', thang={'the_nd': 1}, truoc={'the_nd': 55}, truoc_quy=r.context['du_lieu']['moi']['truoc_quy'])
        self.assertNotContains(self.client.get(URL, {'ky': '2026-12'}), 'id="nutLayLai"')

    def test_bao_cao_lai(self):
        r = self.client.get(URL, {'ky': '2026-11'})
        self.assertContains(r, 'Chưa lưu kỳ', count=2)
        self.assertContains(r, '?lap=2026-11')
        BaoCaoKy.objects.create(loai='lai_ton_dong', ky=date(2026, 11, 1), ngay_lap='2026-12-01T00:00Z')
        r = self.client.get(URL, {'ky': '2026-11'})
        self.assertContains(r, 'Chưa lưu kỳ', count=1)
        self.assertContains(r, '?xem=lai_ton_dong&amp;ky=2026-11')
        r = self.client.get(reverse('lai_ton_dong_report'), {'lap': '2026-11'})
        self.assertEqual((r.context['default_report_date'], r.context['default_comparison_date']), ('2026-11-30', '2026-10-31'))

    def test_nguoi_luu_da_bi_xoa(self):
        self._luu('2026-11')
        BaoCaoKy.objects.update(nguoi_lap=None)
        self.assertEqual(self.client.get(URL, {'ky': '2026-11'}).status_code, 200)

    def test_ton_quy_atm(self):
        BaoCaoKy.objects.create(loai='ton_quy_atm', ky=date(2026, 12, 1), ngay_lap='2027-01-01T00:00Z',
                                so_lieu={'so_ngay': 31, 'atm': {'7202ATM04': {'totalBalance': 3100}}})
        self.assertEqual(so_lieu_moi(date(2026, 12, 1))['thang'], {'bq_7202ATM04': 100})

    def test_doc_mo_dong(self):
        cot = ['idxacno', 'locdpnm', 'opndt', 'clsdt', 'tellernm']
        nn = 'TG thanh toán CN nước ngoài'
        from .report_dong_mo_tk_views import _LOAI_CA_NHAN, _LOAI_TO_CHUC
        self.assertIn(nn, _LOAI_CA_NHAN)
        cn, tc = next(x for x in _LOAI_CA_NHAN if x != nn), next(iter(_LOAI_TO_CHUC))
        r = self._doc(mo=_xlsx([cot, ['7202001', cn, '05/11/2026', '', ''], ['7202002', nn, '05/11/2026', '', ''], ['7202003', tc, '05/10/2026', '', '']]),
                      csp=_xlsx([['CDATE', 'ACCOUNT', 'ISSUE_TYPE', 'HASFEE_DES', 'CUSTBIRTHDATE'],
                                 ['05/11/2026', '7202001', 'CSP_NEW', 'Miễn phí PHT', '01/01/2012'], ['05/11/2026', '7202002', 'CSP_NEW', 'Miễn phí PHT', '01/01/1990'],
                                 ['30/10/2026', '7202008', 'CSP_NEW', 'Miễn phí PHT', '01/01/1990']]),
                      dong=_xlsx([cot, ['1', cn, '01/10/2026', '05/11/2026', '7202DP'], ['2', tc, '01/10/2020', '05/11/2026', 'GRA01']]))
        self.assertEqual((r['loi'], {k: r['so'][k] for k in ('mo_ca_nhan', 'mo_to_chuc', 'mo_hssv', 'the_nd')}),
                         ([], {'mo_ca_nhan': 2, 'mo_to_chuc': 1, 'mo_hssv': 1, 'the_nd': 2}))
        self.assertEqual([r['so'][k] for k in ('dong_cn_td', 'dong_cn_tq', 'dong_tc_td', 'dong_tc_tq')], [1, 0, 0, 1])
        self.assertIn('1 tài khoản', r['so']['dong_duoi_3t'])
        self.assertTrue(any('ngoài tháng' in n for n in r['nhac']))
        self.assertTrue(any('THE CSP: đã bỏ 1 dòng' in n for n in r['nhac']))      # thẻ tháng 10 không tính

    def test_doc_thu_ho_va_loa(self):
        ma_truong, ten = next(iter(THU_HO_HOC_PHI_MA_DV_TRUONG.items()))
        gd = [['x']] * 9 + [['Mã DV', 'Số tiền', 'Tình trạng GD', 'Ngày GD'], [ma_truong, 2000000, '8 - Thành công', '05/11/2026'],
                            [ma_truong, 9000000, '3 - Lỗi', '05/11/2026'], ['759', 1000000, '8 - Thành công', '05/11/2026']]
        loa = [['Từ ngày 01/10/2026']] + [['Mã', 'TK Agribank', 'Số lượng giao dịch', 'Doanh số'], ['a', '7202001', 2, 1000000], ['b', '7202001', 3, 4000000], ['c', '7202009', 0, 0]]
        r = self._doc(thu_ho=_xlsx(gd), loa=_xlsx(loa), visa=_xlsx([['la'], [1]]))
        so = r['so']
        self.assertEqual([so[k] for k in ('hoc_phi_mon', 'hoc_phi_tien', f'truong:{ten}:mon', 'dien_mon', 'dien_tien', 'loa_sl', 'loa_mon', 'loa_tien')], [1, 2, 1, 1, 1, 2, 5, 5])
        self.assertTrue(all(f'truong:{t}:mon' in so for t in TRUONG))
        self.assertEqual(len(r['loi']), 1)              # file visa sai không làm hỏng file khác
        self.assertTrue(any('khác kỳ 11/2026' in n for n in r['nhac']) and any('đã bỏ 1 giao dịch' in n for n in r['nhac']))

    def test_dp01_can_hai_file(self):
        self.assertIn('cần chọn cả hai', self._doc(dp01=_xlsx([['a']]))['loi'][0])
        self.assertEqual(self.client.post(URL_DOC, {'ky': '2026-11'}).status_code, 400)
