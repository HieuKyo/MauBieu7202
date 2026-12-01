"""Báo cáo KH Tiết kiệm trả lãi qua TKTGTT — đọc DP01 (thay RT13), dữ liệu giả lập."""
import io

import openpyxl
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

DP01 = (
    "MA_KH,TEN_KH,SO_TAI_KHOAN,MONTH_TERM,CUST_TYPE,CUST_TYPE_NAME,ACCOUNT_STATUS,MA_CN\n"
    "'001,Nguyen A,'1001,0,100,Cá nhân,Normal,7202\n"      # TKTT cá nhân, hoạt động
    "'001,Nguyen A,'1002,6,100,Cá nhân,Normal,7202\n"      # tiết kiệm
    "'002,Tran B,'2001,0,100,Cá nhân,Dormant,7202\n"       # TKTT cá nhân, không hoạt động
    "'003,Le C,'3001,0,100,Cá nhân,Close,7202\n"           # đã đóng → loại
    "'004,Cty D,'4001,0,200,Doanh nghiệp tư nhân,Normal,7202\n"
    "'005,Cty E,'5001,0,200,Doanh nghiệp tư nhân,Dormant,7202\n"
    "'006,Ho F,'6001,0,300,Hộ gia đình,Normal,7202\n"
)


def dpda08():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(['idxacno', 'custseq', 'custnm', 'termdptp', 'altacctno'])
    ws.append(['1002', '001', 'Nguyen A', 'Trả lãi sau định kỳ', '1001'])
    buf = io.BytesIO()
    wb.save(buf)
    return SimpleUploadedFile('dpda08.xlsx', buf.getvalue())


class TietKiemTraLaiDP01Test(TestCase):
    def setUp(self):
        User.objects.create_user('u', password='x')
        self.client.login(username='u', password='x')

    def _gui(self, noi_dung=DP01, ten='7202_dp01_20261130.csv'):
        return self.client.post(reverse('tiet_kiem_tra_lai'), {
            'dp01_file': SimpleUploadedFile(ten, noi_dung.encode('utf-8')),
            'dp_file': dpda08(),
        })

    def test_chi_tieu_theo_account_status(self):
        r = self._gui()
        kq = r.context['result']
        self.assertEqual(kq['tong_kh'], 5)                 # bỏ KH 003 (TK Close)
        self.assertEqual(kq['tong_tk_tiet_kiem'], 1)
        self.assertEqual(kq['so_kh_tietkiem_co_tt'], 1)
        self.assertEqual(kq['so_kh_15_tuoi_co_tk'], 2)     # 001, 002
        self.assertEqual(kq['so_kh_15_tuoi_hoatdong'], 1)  # chỉ 001 (Normal)
        self.assertEqual(kq['so_tk_tt_ca_nhan'], 2)
        self.assertEqual(kq['so_tk_tt_ca_nhan_hoatdong'], 1)
        self.assertEqual(kq['so_tk_tt_to_chuc'], 2)        # hộ gia đình không tính là tổ chức
        self.assertEqual(kq['so_tk_tt_to_chuc_hoatdong'], 1)
        self.assertEqual(kq['so_kh_tra_lai_qua_tk'], 1)
        trang_thai = {t['gia_tri']: t['so_tk'] for t in r.context['thong_ke_trang_thai']}
        self.assertEqual(trang_thai, {'Normal': 4, 'Dormant': 2, 'Close': 1})
        self.assertContains(r, 'Đối chiếu cách phân loại file DP01')

        chi_tiet = self.client.get(reverse('tiet_kiem_tra_lai_detail', args=['tk_tt_ca_nhan_hoatdong'])).json()
        self.assertEqual([d['Số TK'] for d in chi_tiet['rows']], ['1001'])

    def test_bao_loi_khi_khong_phai_dp01(self):
        rt13 = "MA_KH,TEN_KH,SO_TK_TIEN_GUI,LOAI_KY_HAN,TEN_LOAI_KH,MA_CN\n'001,A,'1,0,Cá nhân,7202\n"
        r = self._gui(rt13, 'rt13.csv')
        self.assertNotIn('result', r.context)
        self.assertContains(r, 'không phải DP01')
        self.assertContains(r, 'ACCOUNT_STATUS')
