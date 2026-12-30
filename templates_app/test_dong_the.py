"""Test Đóng thẻ ATM: AI đọc thẻ (ảnh thẻ giả), nhận loại thẻ, API."""
import io
import subprocess
import sys

from django.contrib.auth.models import User
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from PIL import Image, ImageDraw, ImageFont

from . import report_dong_the_views
from .doc_the_atm import _loai, _so_the, _ten, doc_the, dung_luhn

SO = '9704050000000005'


def _anh_the(so=SO, ten='NGUYEN VAN AN'):
    img = Image.new('RGB', (1000, 631), (150, 20, 40))
    ve = ImageDraw.Draw(img)
    chu = [((60, 40), 'AGRIBANK', 50), ((80, 330), ' '.join(so[i:i + 4] for i in range(0, 16, 4)), 64),
           ((420, 430), 'VALID THRU 12/30', 26), ((80, 520), ten, 40), ((800, 525), 'napas', 46)]
    for vi_tri, t, co in chu:
        ve.text(vi_tri, t, font=ImageFont.load_default(co), fill=(235, 235, 235))
    return img


def _dong(*cac_dong, cao=20):
    return [(y, cum, (0, y - cao / 2, 300, y + cao / 2)) for y, cum in cac_dong]


class DocTheTests(SimpleTestCase):
    def test_doc_so_the_va_ten(self):
        self.assertTrue(dung_luhn(SO))
        kq = doc_the(_anh_the())
        self.assertEqual((kq['so_the'], kq['ho_ten'], kq['loai_the'], kq['hop_le']), (SO, 'NGUYEN VAN AN', 'Nội địa', True))

    def test_the_dat_nguoc(self):
        kq = doc_the(_anh_the().rotate(180))
        self.assertEqual((kq['so_the'], kq['ho_ten']), (SO, 'NGUYEN VAN AN'))

    def test_khong_co_the(self):
        kq = doc_the(Image.new('RGB', (800, 500), 'gray'))
        self.assertEqual((kq['so_the'], kq['co_chu']), ('', False))

    def test_loai_the(self):
        for so, chu, loai in ((SO, 'AGRIBANK PLUS SUCCESS', 'Nội địa Plus Success'), (SO, 'SUCCESS', 'Nội địa Success'),
                              (SO, '', 'Nội địa'), ('4111111111111111', '', 'Visa'), ('5555555555554444', '', 'Mastercard'),
                              ('2223003122003222', '', 'Mastercard'), ('3530111333300000', '', 'JCB'), ('6200000000000005', '', 'Khác')):
            self.assertEqual(_loai(so, chu), loai)

    def test_ten_bo_qua_chu_in_san(self):
        dong = _dong((10, ['AGRIBANK VISA']), (50, ['4111 1111']), (70, ['VALID THRU']), (90, ['LE THI BE', 'VISA DEBIT']))
        self.assertEqual(_ten(dong, 50), ('LE THI BE', True))

    def test_mat_sau_ten_o_tren_so_the(self):
        dieu_khoan = [(y, [c], (0, y - 6, 300, y + 6)) for y, c in ((170, 'Tam the nay duoc phat hanh'), (190, 'dieu kien do Agnibank quy djnh'))]
        dong = _dong((100, ['LE THI BE']), (130, ['9704']), (150, ['12/26', '12/32']), cao=30) + dieu_khoan
        self.assertEqual(_ten(dong, 130), ('LE THI BE', True))

    def test_dau_so_noi_dia_bi_mo(self):
        # Vệt sáng làm 9704 thành 9104: sửa lại khi khớp số kiểm tra, và báo là chưa rõ
        dong = [(50, ['9104' + SO[4:]], (0, 40, 300, 60))]
        self.assertEqual(_so_the(dong, Image.new('RGB', (400, 200))), (SO, 50, False))

    def test_chu_canh_so_the_va_chu_doc_nguoc(self):
        img = Image.new('RGB', (400, 200))
        so = lambda *cum: _so_the([(50, list(cum), (0, 40, 300, 60))], img)[0]
        self.assertEqual(so(SO, '108'), SO)
        self.assertEqual(so(SO + ' SID'), SO)
        self.assertEqual(so('3306000086906026'), '')      # thẻ đặt ngược: đúng Luhn nhưng không có đầu số này

    def test_ten_khong_chac_thi_bao(self):
        so = (50, ['9704'])
        for dong in (_dong(so, (90, ['LE VAN AN']), (120, ['MANG PHON THINH DEN KHACH HANG'])),   # khẩu hiệu dưới tên
                     _dong(so, (90, ['NGUYEN THI', 'THU HA'])), _dong((5, ['PHAT TRIEN']), so)):
            self.assertFalse(_ten(dong, 50)[1])
        dong = _dong(so, (90, ['LE VAN AN']), (120, ['MANG PHON THINH DEN KHACH HANG']))
        self.assertEqual(_ten(dong, 50)[0], 'LE VAN AN')

    def test_logo_sat_ten(self):
        self.assertEqual(_ten(_dong((50, ['9704']), (90, ['TRAN  VAN  ANH napas'])), 50), ('TRAN VAN ANH', True))

    def test_ten_dap_noi_bi_mo(self):
        for doc_duoc in ('Truong van hIeu', 'TRUONG ; van hieu', 'TRUONGVAN HIEU', 'TRUONG G VAN HIEU'):
            self.assertEqual(_ten(_dong((50, ['4111']), (70, ['U 12/30']), (90, [doc_duoc])), 50), ('TRUONG VAN HIEU', False))
        self.assertEqual(_ten(_dong((50, ['9704']), (90, ['DANH THI SA RANE'])), 50), ('DANH THI SA RANE', True))


class DongTheViewTests(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        report_dong_the_views._ai.kill()

    def setUp(self):
        self.client.force_login(User.objects.create_user('gdv'))

    def _gui(self, noi_dung):
        f = io.BytesIO(noi_dung)
        f.name = 'the.jpg'
        return self.client.post(reverse('doc_the_api'), {'anh': f})

    def test_trang_va_api(self):
        self.assertContains(self.client.get(reverse('dong_the_report')), 'Chụp và đọc thẻ')
        self.assertContains(self.client.get(reverse('report_hub')), reverse('dong_the_report'))
        out = io.BytesIO()
        _anh_the().save(out, 'JPEG', quality=92)
        self.assertEqual(self._gui(out.getvalue()).json()['so_the'], SO)
        self.assertEqual(self._gui(b'khong phai anh').status_code, 400)
        self.assertEqual(self.client.post(reverse('doc_the_api')).status_code, 400)

    def test_dang_doc_the_khac_thi_tra_429_ngay(self):
        out = io.BytesIO()
        _anh_the().save(out, 'JPEG', quality=92)
        with report_dong_the_views._dang_doc:
            self.assertEqual(self._gui(out.getvalue()).status_code, 429)
        self.assertEqual(self._gui(out.getvalue()).status_code, 200)     # đã nhả khóa

    def test_ai_sap_thi_web_van_chay(self):
        out = io.BytesIO()
        _anh_the().save(out, 'JPEG', quality=92)
        report_dong_the_views._ai = subprocess.Popen(      # tiến trình sập kiểu access violation như ở máy LAN
            [sys.executable, '-c', 'import faulthandler, sys; sys.stdin.buffer.read(4); faulthandler._sigsegv()'],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        with self.assertLogs('templates_app.report_dong_the_views', 'ERROR') as log:
            self.assertEqual(self._gui(out.getvalue()).status_code, 500)
        self.assertIn('bị sập', log.output[0])
        self.assertEqual(self._gui(out.getvalue()).json()['so_the'], SO)     # lượt sau tự mở lại AI

    def test_phai_dang_nhap(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('dong_the_report')).status_code, 302)
