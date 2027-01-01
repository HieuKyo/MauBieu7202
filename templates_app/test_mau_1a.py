"""Test Báo cáo Mẫu 1A Thiện Tính (số liệu giả)."""
import io
import re
import zipfile

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from .models import BaoCaoKy, BaoCaoKyLichSu, UserProfile
from .report_mau_1a import CHUA_RO, COT, COT_CHUA_RO, MOC_1A, SO_COT_CHI_TIET

URL, URL_XUAT, URL_XOA = reverse('mau_1a_thien_tinh'), reverse('mau_1a_thien_tinh_xuat'), reverse('mau_1a_thien_tinh_xoa')


def _xlsx(ten, cac_dong):
    wb = Workbook()
    for d in cac_dong:
        wb.active.append(d)
    for hang in wb.active.iter_rows():
        for o in hang:
            if o.data_type == 'f':
                o.data_type = 's'
    out = io.BytesIO()
    wb.save(out)
    return SimpleUploadedFile(ten, out.getvalue())


def _file_1a(**gia_tri):
    """gia_tri: r14=(dư nợ, dư nợ trích, phải trích) theo dòng trên báo cáo."""
    return _xlsx('1a.xlsx', [('chitieu', 'duno', 'dunotrichduphong', 'sophaitrich')]
                 + [(MOC_1A.get(r, '- dòng').capitalize(), *gia_tri.get(f'r{r}', (0, 0, 0))) for r in range(8, 90)])


def _file_nhom(nhom, *cac_dong):
    cot = [*COT[nhom], *COT_CHUA_RO.get(nhom, ((),))[0]]
    return _xlsx(f'nhom{nhom}.xlsx', [[f'{c} (Ghi chú\n cột)' if c == 'loai_1' else c for c in cot]] + [[d.get(c, 0) for c in cot] for d in cac_dong])


def _kh(nhom, tt, no, loai, ty_le):
    ten_trich = 'trichlap' if nhom == 2 else 'sotrichlap'
    return {'index': tt, 'custseq': f'0000{tt}', 'khachhang': f'KH {tt}', 'ln_bal': no, loai: no, 'loai_tsbd': '', 'chitiet_tsbd': '',
            'sodutrichlap': no, 'tyletrichlap': ty_le, ten_trich: no * ty_le // 100}


class Mau1ATests(TestCase):
    def setUp(self):
        self.tp = self._nguoi('tp', 'TRUONG_PHONG')
        self.client.force_login(self.tp)

    def _nguoi(self, ten, chuc_vu):
        u = User.objects.create_user(ten, password='x')
        UserProfile.objects.update_or_create(user=u, defaults={'position': chuc_vu, 'employee_code': ten})
        return User.objects.get(pk=u.pk)

    def _gui(self, ky='2026-12', **tep):
        return self.client.post(URL, {'ky': ky, **tep}, follow=True)

    def _excel(self, ky='2026-12'):
        resp = self.client.get(URL_XUAT, {'ky': ky})
        return resp, load_workbook(io.BytesIO(resp.content))

    def test_quyen(self):
        for chuc_vu, duoc in (('PHO_PHONG', True), ('NHAN_VIEN', False)):
            self.client.force_login(self._nguoi(chuc_vu.lower(), chuc_vu))
            self.assertEqual(self.client.get(URL).status_code, 200 if duoc else 302)
            self.assertEqual(f'href="{URL}"' in self.client.get(reverse('report_hub')).content.decode(), duoc)
            if not duoc:
                self.assertEqual(self.client.get(URL_XUAT, {'ky': '2026-12'}).status_code, 302)
                self._gui(file_2=_file_nhom(2, _kh(2, 1, 100, 'loai_2', 5)))
                self.assertFalse(BaoCaoKy.objects.exists())

    def test_ban_giam_doc_chi_xem(self):
        self._gui(file_3=_file_nhom(3, _kh(3, 1, 100, 'loai_2', 20)))
        self.client.force_login(self._nguoi('gd', 'GIAM_DOC'))
        resp = self.client.get(URL, {'ky': '2026-12'})
        self.assertContains(resp, URL_XUAT)
        self.assertNotContains(resp, 'form1A')
        self.assertNotContains(resp, URL_XOA)
        self.assertContains(self.client.get(reverse('report_hub')), f'href="{URL}"')
        self.assertEqual(self._excel()[0].status_code, 200)
        self._gui(file_3=_file_nhom(3, _kh(3, 1, 999, 'loai_2', 20)), ghi_de='1')
        self.client.post(URL_XOA, {'ky': '2026-12'})
        self.assertEqual(BaoCaoKy.objects.get().so_lieu['3']['dong'][0][3], 100)

    def test_import_luu_va_xuat(self):
        resp = self._gui(file_1a=_file_1a(r8=(9000, 300, 15), r14=(300, 300, 15), r16=(100, 100, 5), r20=(200, 200, 10), r78=(None, None, 70), r81=(None, None, 50)),
                         file_2=_file_nhom(2, _kh(2, 1, 100, 'loai_2', 5), {'khachhang': '7202-X', 'loai_tsbd': '[BĐS]', 'tsbd': 50, 'custseq': '', 'index': ''},
                                           {**_kh(2, 2, 200, 'nonangnhom', 5), 'khachhang': '=1+1'}))
        self.assertEqual(resp.context['ban']['nhac'], [])
        self.assertEqual(resp.context['ban']['hang'][0]['so_kh'], 2)
        self.assertNotContains(resp, 'KH 1')       # trang chỉ hiện số tổng, không hiện tên khách hàng
        self.assertEqual(BaoCaoKyLichSu.objects.get().so_lieu, {})

        resp, wb = self._excel()
        with zipfile.ZipFile(io.BytesIO(resp.content)) as z:       # Excel không mở được file có đoạn chữ định dạng chỉ gồm khoảng trắng
            self.assertFalse([n for n in z.namelist() if re.search(rb'<r>(?:(?!</r>).)*<t[^>]*>\s*</t></r>', z.read(n))])
        self.assertIn('7202_BAO CAO MAU 1A THOI DIEM 31122026_GUI THIEN TINH.xlsx', resp['Content-Disposition'])
        self.assertEqual(wb.sheetnames, ['1A', '1A Nhóm 2', '1A Nhóm 3', '1A Nhóm 4', '1A Nhóm 5'])
        s, n2, n3 = wb['1A'], wb['1A Nhóm 2'], wb['1A Nhóm 3']
        self.assertEqual((s['A5'].value, s['C91'].value), ('Thời điểm 31/12/2026', 'Giá Rai, ngày 01 tháng 01 năm 2027'))
        self.assertEqual((s['B8'].value, s['D81'].value, s['D84'].value), (9000, 50, '=D78-D81'))
        self.assertIn('31 tháng 12 năm 2026', n2['A4'].value)
        self.assertEqual([n2[f'{c}15'].value for c in 'ABCDFS'], [1, 'KH 1', '00001', 100, 100, 5])
        self.assertEqual((n2['B17'].value, n2['B17'].data_type, n2['J17'].value), ('=1+1', 's', 200))
        self.assertEqual((n2['D14'].value, n2['N19'].value, n2['B20'].value), ('=SUM(D15:D17)', "='1A'!C91", 'LẬP BIỂU'))
        self.assertIn('N19:S19', [str(m) for m in n2.merged_cells.ranges])
        self.assertTrue(n2.print_area.endswith('$S$21'))
        # Nhóm không import: còn khung, không có dòng khách hàng
        self.assertEqual((n3['B14'].value, n3['D14'].value, n3['B15'].value, n3['B18'].value), ('TỔNG CỘNG', '=SUM(D15:D15)', None, 'LẬP BIỂU'))

    def test_cot_chua_ro_de_trong_va_nhac(self):
        resp = self._gui(file_1a=_file_1a(r54=(100, 100, 100), r61=(100, 100, 100)), file_5=_file_nhom(5, _kh(5, 1, 100, 'loai_7', 100)))
        nhac = resp.context['ban']['nhac']
        self.assertEqual(len(nhac), 1)
        self.assertIn('loai_7', nhac[0])
        self.assertIn('bằng chỉ tiêu "Nợ chưa vượt qua thời gian thử thách"', nhac[0])
        ws = self._excel()[1]['1A Nhóm 5']
        self.assertEqual([ws[o].value for o in ('K14', 'P14', 'K15', 'P15', 'D15')], [CHUA_RO, CHUA_RO, None, None, 100])

    def test_lech_chi_nhac_khong_chan(self):
        resp = self._gui(file_1a=_file_1a(r14=(999, 100, 5), r16=(100, 100, 5), r24=(700, 0, 0)), file_2=_file_nhom(2, _kh(2, 1, 100, 'loai_2', 20)))
        nhac = '\n'.join(resp.context['ban']['nhac'])
        for chu in ('tỷ lệ trích khác 5%', 'dư nợ ở bảng kê là 100, ở sheet 1A là 999', 'Nhóm 3: không import file nhưng sheet 1A có dư nợ 700'):
            self.assertIn(chu, nhac)
        self.assertEqual(self._excel()[0].status_code, 200)

    def test_file_sai_khong_luu(self):
        for tep, chu in (({'file_3': _file_nhom(5)}, 'chọn nhầm file'), ({'file_5': _file_nhom(3)}, 'thiếu cột'), ({'file_2': SimpleUploadedFile('x.xls', b'abc')}, 'không đọc được'),
                         ({'file_1a': _file_nhom(2)}, 'file không đúng'), ({}, 'ít nhất một file')):
            self.assertContains(self._gui(**tep), chu)
        self.assertFalse(BaoCaoKy.objects.exists())

    def test_ghi_de_chot_xoa(self):
        f = lambda no: _file_nhom(3, _kh(3, 1, no, 'loai_2', 20))
        self._gui(file_3=f(100))
        self.assertContains(self._gui(file_3=f(200)), 'đồng ý ghi đè')
        no = lambda: BaoCaoKy.objects.get().so_lieu['3']['dong'][0][3]
        self.assertEqual(no(), 100)
        self._gui(file_3=f(200), ghi_de='1')
        self.assertEqual(no(), 200)
        self.assertContains(self.client.get(reverse('theo_doi_ky'), {'nam': 2026}), f'{URL}?xem=mau_1a_thien_tinh&amp;ky=2026-12')
        self.client.post(reverse('chot_ky'), {'loai': 'mau_1a_thien_tinh', 'ky': '2026-12', 'hanh_dong': 'chot'})
        self.assertContains(self._gui(file_3=f(300), ghi_de='1'), 'đã chốt')
        self.client.post(URL_XOA, {'ky': '2026-12'})
        self.assertEqual(no(), 200)
        self.client.post(reverse('chot_ky'), {'loai': 'mau_1a_thien_tinh', 'ky': '2026-12', 'hanh_dong': 'mo_khoa'})
        self.client.post(URL_XOA, {'ky': '2026-12'})
        self.assertFalse(BaoCaoKy.objects.exists())
