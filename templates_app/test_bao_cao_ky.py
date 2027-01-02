"""Test Kỳ báo cáo: lưu nháp, chốt/mở khóa, phân quyền, khóa Mở tài khoản và Nộp/rút ATM."""
import io
import json
from datetime import date

import openpyxl

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import ATMReportUpload, BaoCaoKy, BaoCaoKyLichSu, DongMoTaiKhoanHistory, UserProfile

SO_LIEU = {'bq_tien_mat': 20235062161.29, 'bq_ngoai_te': 7180.1, 'ty_gia': 25930, 'bq_atm': 3959846774, 'ket_qua': 16461395297}


def _user(username, position='NHAN_VIEN'):
    u = User.objects.create_user(username, password='x')
    UserProfile.objects.create(user=u, employee_code=username, full_name=username.upper(), branch='HOI_SO',
                               department='KE_TOAN', job_function='GIAO_DICH_VIEN', position=position)
    return u


class BaoCaoKyTests(TestCase):
    def setUp(self):
        self.nv = _user('nv')
        self.tp = _user('tp', 'TRUONG_PHONG')
        self.pp = _user('pp', 'PHO_PHONG')
        self.gd = _user('gd', 'GIAM_DOC')
        self.admin = User.objects.create_superuser('ad', password='x')

    def _luu(self, ky='2026-12', loai='tien_mat_bq', so_lieu=SO_LIEU):
        return self.client.post(reverse('luu_ky_api'), json.dumps({'loai': loai, 'ky': ky, 'so_lieu': so_lieu}),
                                content_type='application/json')

    def _chot(self, hanh_dong='chot', loai='tien_mat_bq', ky='2026-12'):
        return self.client.post(reverse('chot_ky'), {'loai': loai, 'ky': ky, 'hanh_dong': hanh_dong})

    def test_nhan_vien_luu_nhap_va_luu_lai_ghi_de(self):
        self.client.force_login(self.nv)
        self.assertEqual(self._luu().status_code, 200)
        self.assertEqual(self._luu(so_lieu={**SO_LIEU, 'ket_qua': 1}).status_code, 200)
        b = BaoCaoKy.objects.get()
        self.assertEqual((b.loai, b.ky, b.da_chot, b.nguoi_lap), ('tien_mat_bq', date(2026, 12, 1), False, self.nv))
        self.assertEqual(b.so_lieu['ket_qua'], 1)
        self.assertEqual(b.lich_su.filter(hanh_dong='luu').count(), 2)

    def test_du_lieu_sai_bi_tu_choi(self):
        self.client.force_login(self.nv)
        self.assertEqual(self._luu(loai='mo_tai_khoan').status_code, 400)  # báo cáo này không lưu từ trình duyệt
        self.assertEqual(self._luu(ky='12/2026').status_code, 400)
        self.assertEqual(self._luu(so_lieu=[1]).status_code, 400)
        self.assertFalse(BaoCaoKy.objects.exists())

    def test_chot_thi_khong_luu_de_duoc_mo_khoa_thi_luu_duoc(self):
        self.client.force_login(self.nv)
        self._luu()
        self.client.force_login(self.tp)
        self._chot()
        b = BaoCaoKy.objects.get()
        self.assertTrue(b.da_chot)
        self.assertEqual(b.nguoi_chot, self.tp)
        self.client.force_login(self.nv)
        resp = self._luu(so_lieu={**SO_LIEU, 'ket_qua': 1})
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(BaoCaoKy.objects.get().so_lieu['ket_qua'], SO_LIEU['ket_qua'])
        self.client.force_login(self.gd)
        self._chot('mo_khoa')
        self.client.force_login(self.nv)
        self.assertEqual(self._luu(so_lieu={**SO_LIEU, 'ket_qua': 1}).status_code, 200)
        self.assertEqual(list(BaoCaoKyLichSu.objects.order_by('thoi_diem', 'pk').values_list('hanh_dong', flat=True)),
                         ['luu', 'chot', 'mo_khoa', 'luu'])

    def test_chi_admin_tp_bgd_duoc_chot_va_xem(self):
        self.client.force_login(self.nv)
        self._luu()
        for u in (self.nv, self.pp):
            self.client.force_login(u)
            self.assertEqual(self._chot().status_code, 403)
            self.assertEqual(self.client.get(reverse('theo_doi_ky')).status_code, 403)
            self.assertNotContains(self.client.get(reverse('report_hub')), reverse('theo_doi_ky'))
            resp = self.client.get(reverse('atm_fund_balance'), {'xem': 'tien_mat_bq', 'ky': '2026-12'})
            self.assertIsNone(resp.context.get('ky_xem'))
        self.assertFalse(BaoCaoKy.objects.get().da_chot)
        for u in (self.tp, self.gd, self.admin):
            self.client.force_login(u)
            self.assertEqual(self.client.get(reverse('theo_doi_ky')).status_code, 200)
            self.assertContains(self.client.get(reverse('report_hub')), reverse('theo_doi_ky'))
            resp = self.client.get(reverse('atm_fund_balance'), {'xem': 'tien_mat_bq', 'ky': '2026-12'})
            self.assertEqual(resp.context['ky_xem']['so_lieu'], SO_LIEU)
            self.assertEqual(resp.context['ky_xem']['nguoi_lap'], 'NV')

    def test_khong_chot_ky_chua_co_so_lieu(self):
        self.client.force_login(self.tp)
        self._chot(ky='2026-11')
        self._chot(loai='mo_tai_khoan', ky='2026-11')
        self.assertFalse(BaoCaoKy.objects.filter(da_chot=True).exists())

    def test_luoi_theo_doi(self):
        self.client.force_login(self.nv)
        self._luu(ky='2026-01')
        self._luu(ky='2026-02', loai='ton_quy_atm', so_lieu={'atm': {}, 'so_ngay': 28, 'tong_binh_quan': 1})
        DongMoTaiKhoanHistory.objects.create(report_month=date(2026, 3, 1))
        ATMReportUpload.objects.create(file_name='042026.xls', report_period=date(2026, 4, 1))
        self.client.force_login(self.tp)
        self._chot(ky='2026-01')
        self._chot(loai='nop_rut_atm', ky='2026-04')
        hang = {h['loai']: [o['trang_thai'] for o in h['o']] for h in self.client.get(reverse('theo_doi_ky'), {'nam': 2026}).context['hang']}
        self.assertEqual(hang['tien_mat_bq'][:2], ['chot', 'trong'])
        self.assertEqual(hang['ton_quy_atm'][:3], ['trong', 'nhap', 'trong'])
        self.assertEqual(hang['mo_tai_khoan'][2], 'nhap')
        self.assertEqual(hang['nop_rut_atm'][3], 'chot')
        self.assertEqual(set(hang['nop_rut_atm'][4:]), {'trong'})

    def test_ky_chot_khong_xoa_nop_rut_atm(self):
        upload = ATMReportUpload.objects.create(file_name='122026.xls', report_period=date(2026, 12, 1))
        self.client.force_login(self.tp)
        self._chot(loai='nop_rut_atm')
        self.client.force_login(self.nv)
        self.client.post(reverse('atm_transaction_delete', args=[upload.id]))
        self.assertTrue(ATMReportUpload.objects.filter(pk=upload.pk).exists())
        self.client.force_login(self.tp)
        self._chot('mo_khoa', loai='nop_rut_atm')
        self.client.force_login(self.nv)
        self.client.post(reverse('atm_transaction_delete', args=[upload.id]))
        self.assertFalse(ATMReportUpload.objects.filter(pk=upload.pk).exists())


KQ_THU_HO = {'truong_list': [{'nhom': 'Trường A', 'so_mon': 3, 'so_tien': 1500000.0}], 'unknown_list': [],
             'dien_luc': {'so_mon': 2, 'so_tien': 400000.0}, 'tong_so_mon': 5, 'tong_so_tien': 1900000.0,
             'truong_count': 1, 'unknown_count': 0}
KQ_TKTL = {'tong_kh': 120, 'tong_tk_tiet_kiem': 80, 'so_kh_tiet_kiem': 70, 'so_kh_lanh_lai_dinh_ky': 10,
           'so_kh_tietkiem_co_tt': 50, 'so_kh_tra_lai_qua_tk': 20, 'so_kh_dinh_ky_qua_tk': 5,
           'so_kh_15_tuoi_co_tk': 100, 'so_kh_15_tuoi_hoatdong': 90, 'so_tk_tt_ca_nhan': 60,
           'so_tk_tt_to_chuc': 7, 'so_tk_tt_ca_nhan_hoatdong': 55, 'so_tk_tt_to_chuc_hoatdong': 6}


class BaoCaoKyPhienTests(TestCase):
    """Thu hộ, Tiết kiệm trả lãi: lưu kết quả đang có trong phiên làm việc."""

    def setUp(self):
        self.nv = _user('nv')
        self.tp = _user('tp', 'TRUONG_PHONG')

    def _dat_phien(self, key, value):
        s = self.client.session
        s[key] = value
        s.save()

    def _luu(self, loai, ky='2026-11', ngay=''):
        return self.client.post(reverse('luu_ky_phien_api'), json.dumps({'loai': loai, 'ky': ky, 'ngay_so_lieu': ngay}),
                                content_type='application/json')

    def test_thu_ho_luu_tu_phien_va_xem_lai(self):
        self.client.force_login(self.nv)
        self.assertEqual(self._luu('thu_ho').status_code, 400)  # chưa xử lý báo cáo
        self._dat_phien('thu_ho_hoc_phi_data', KQ_THU_HO)
        self.assertEqual(self._luu('thu_ho', ky='').status_code, 400)  # chưa chọn kỳ
        self.assertEqual(self._luu('thu_ho').status_code, 200)
        self.assertEqual(BaoCaoKy.objects.get(loai='thu_ho').so_lieu, {'ket_qua': KQ_THU_HO})
        # nhân viên mở link xem -> trang trống như thường
        self.assertIsNone(self.client.get(reverse('thu_ho_hoc_phi_report'), {'xem': 'thu_ho', 'ky': '2026-11'}).context.get('ky_xem'))
        self.client.force_login(self.tp)
        resp = self.client.get(reverse('thu_ho_hoc_phi_report'), {'xem': 'thu_ho', 'ky': '2026-11'})
        self.assertEqual(resp.context['result'], KQ_THU_HO)
        self.assertContains(resp, 'Đang xem kỳ đã lưu')
        self.assertNotContains(resp, 'luuKyNut')
        tai = self.client.get(reverse('download_thu_ho_hoc_phi'), {'xem': 'thu_ho', 'ky': '2026-11'})
        self.assertEqual(tai['Content-Disposition'], 'attachment; filename="ThuHoHocPhiDienLuc.xlsx"')

    def test_tiet_kiem_can_ngay_so_lieu_va_xem_lai_khong_co_chi_tiet(self):
        self.client.force_login(self.nv)
        self._dat_phien('tktl_result', KQ_TKTL)
        self.assertEqual(self._luu('tiet_kiem_tra_lai').status_code, 400)
        self.assertEqual(self._luu('tiet_kiem_tra_lai', ngay='2026-11-30').status_code, 200)
        self.assertEqual(BaoCaoKy.objects.get(loai='tiet_kiem_tra_lai').so_lieu, {'ket_qua': KQ_TKTL, 'ngay_so_lieu': '30/11/2026'})
        self.client.force_login(self.tp)
        resp = self.client.get(reverse('tiet_kiem_tra_lai'), {'xem': 'tiet_kiem_tra_lai', 'ky': '2026-11'})
        self.assertEqual(resp.context['result'], KQ_TKTL)
        self.assertContains(resp, 'số liệu ngày 30/11/2026')
        self.assertNotContains(resp, "onclick=\"openDetail(")

    def test_ky_chot_khong_luu_de_va_luoi_co_hai_bao_cao_moi(self):
        self.client.force_login(self.nv)
        self._dat_phien('thu_ho_hoc_phi_data', KQ_THU_HO)
        self._luu('thu_ho')
        self.client.force_login(self.tp)
        self.client.post(reverse('chot_ky'), {'loai': 'thu_ho', 'ky': '2026-11', 'hanh_dong': 'chot'})
        self.client.force_login(self.nv)
        self._dat_phien('thu_ho_hoc_phi_data', {**KQ_THU_HO, 'tong_so_mon': 99})
        self.assertEqual(self._luu('thu_ho').status_code, 409)
        self.assertEqual(BaoCaoKy.objects.get(loai='thu_ho').so_lieu['ket_qua']['tong_so_mon'], 5)
        self.client.force_login(self.tp)
        hang = {h['loai']: h['o'] for h in self.client.get(reverse('theo_doi_ky'), {'nam': 2026}).context['hang']}
        self.assertEqual(hang['thu_ho'][10]['trang_thai'], 'chot')
        self.assertIn('/reports/thu-ho-hoc-phi-dien-luc/?xem=thu_ho&ky=2026-11', hang['thu_ho'][10]['link'])
        self.assertEqual(hang['tiet_kiem_tra_lai'][10]['trang_thai'], 'trong')


def _excel_lai(rows):
    """File GLST07/GLST80 giả: custseq, custnm, refno, acrbamt, bceqa, acctcd."""
    import io
    import openpyxl
    from django.core.files.uploadedfile import SimpleUploadedFile
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(['custseq', 'custnm', 'refno', 'acrbamt', 'bceqa', 'acctcd'])
    for r in rows:
        ws.append(list(r) + [701001])
    out = io.BytesIO()
    wb.save(out)
    return SimpleUploadedFile('f.xlsx', out.getvalue())


class BaoCaoKyLaiTests(TestCase):
    """Lãi tồn đọng, Lãi dự thu 6 tháng: tải Excel và lưu dòng tổng vào kỳ (tháng của ngày báo cáo)."""
    KY_NAY = [('1', 'NGUYEN VAN A', 'L1', 1000, 100), ('2', 'CONG TY B', 'L2', 5000, 300)]
    KY_TRUOC = [('1', 'NGUYEN VAN A', 'L1', 1000, 150), ('3', 'TRAN C', 'L3', 200, 20)]

    def setUp(self):
        self.nv = _user('nv')
        self.tp = _user('tp', 'TRUONG_PHONG')

    def _chay_ltd(self, luu=True):
        data = {'current_file': _excel_lai(self.KY_NAY), 'comparison_file': _excel_lai(self.KY_TRUOC),
                'report_date': '2026-11-30', 'comparison_date': '2026-10-31'}
        if luu:
            data['luu_ky'] = '1'
        return self.client.post(reverse('process_lai_ton_dong'), data)

    def test_lai_ton_dong_tai_excel_va_luu_dong_tong(self):
        self.client.force_login(self.nv)
        resp = self._chay_ltd()
        self.assertIn('attachment', resp['Content-Disposition'])
        b = BaoCaoKy.objects.get(loai='lai_ton_dong', ky=date(2026, 11, 1))
        khcn, khdn, cong = b.so_lieu['nhom']
        self.assertEqual((b.so_lieu['ngay_bao_cao'], b.so_lieu['ngay_so_sanh']), ('30/11/2026', '31/10/2026'))
        self.assertEqual((khcn['ten'], khcn['so_lds'], khcn['lai'], khcn['lai_ss'], khcn['tang'], khcn['giam']),
                         ('Cộng KHCN', 2, 100, 170, 0, 70))
        self.assertEqual((khdn['so_lds'], khdn['du_no'], khdn['lai'], khdn['tang']), (1, 5000, 300, 300))
        self.assertEqual((cong['so_lds'], cong['lai'], cong['lai_ss']), (3, 400, 170))
        self.assertNotIn('NGUYEN', json.dumps(b.so_lieu))  # không lưu tên khách hàng

    def test_bo_tich_thi_khong_luu_ky_chot_van_tai_excel(self):
        self.client.force_login(self.nv)
        self._chay_ltd(luu=False)
        self.assertFalse(BaoCaoKy.objects.exists())
        self._chay_ltd()
        self.client.force_login(self.tp)
        self.client.post(reverse('chot_ky'), {'loai': 'lai_ton_dong', 'ky': '2026-11', 'hanh_dong': 'chot'})
        resp = self.client.get(reverse('lai_ton_dong_report'))
        self.assertEqual(resp.context['ky_chot']['lai_ton_dong'], ['2026-11'])
        self.KY_NAY = [('1', 'NGUYEN VAN A', 'L1', 1000, 999)]
        self.client.force_login(self.nv)
        self.assertIn('attachment', self._chay_ltd()['Content-Disposition'])
        self.assertEqual(BaoCaoKy.objects.get().so_lieu['nhom'][2]['lai'], 400)

    def test_lai_du_thu_bo_cot_trong_khdn_truoc_khcn(self):
        self.client.force_login(self.nv)
        kh = [('1', 'NGUYEN VAN A', 'L1', 1000, 10), ('2', 'CONG TY B', 'L2', 5000, 50), ('3', 'LE THI C', 'L3', 2000, 20)]
        resp = self.client.post(reverse('process_lai_du_thu_6_thang'), {
            'ldt_current_file': _excel_lai(kh), 'ldt_previous_file': _excel_lai(kh), 'ldt_report_date': '2026-12-31', 'luu_ky': '1'})
        ws = openpyxl.load_workbook(io.BytesIO(resp.content)).active
        self.assertEqual([c.value for c in ws[7]][:4], ['STT', 'Mã khách hàng', 'Tên Khách hàng', 'Số LDS'])
        self.assertEqual(ws['B6'].value, 'KỲ 31-12-2026')
        self.assertEqual([[c.value for c in ws[r]][:5] for r in (9, 11, 12)], [[1, '2', 'CONG TY B', 'L2', 5000], [1, '1', 'NGUYEN VAN A', 'L1', 1000], [2, '3', 'LE THI C', 'L3', 2000]])
        self.assertEqual([(ws.cell(r, 3).value, ws.cell(r, 5).value, ws.cell(r, 8).value) for r in (13, 14)],
                         [('Cộng KHDN', '=SUM(E9:E9)', '=SUM(H9:H9)'), ('Cộng KHCN', '=SUM(E11:E12)', '=SUM(H11:H12)')])
        self.assertIn(ws['E15'].value, ('=E14+E13', '=E13+E14'))
        self.assertEqual([n['ten'] for n in BaoCaoKy.objects.get().so_lieu['nhom']], ['Cộng KHDN', 'Cộng KHCN', 'Cộng'])

    def test_lai_du_thu_luu_va_xem_lai(self):
        self.client.force_login(self.nv)
        resp = self.client.post(reverse('process_lai_du_thu_6_thang'), {
            'ldt_current_file': _excel_lai(self.KY_NAY), 'ldt_previous_file': _excel_lai(self.KY_TRUOC),
            'ldt_report_date': '2026-11-30', 'luu_ky': '1'})
        self.assertIn('attachment', resp['Content-Disposition'])
        cong = BaoCaoKy.objects.get(loai='lai_du_thu_6_thang').so_lieu['nhom'][2]
        self.assertEqual((cong['so_lds'], cong['du_no'], cong['lai'], cong['lai_ss']), (2, 6000, 400, 150))
        self.client.force_login(self.tp)
        resp = self.client.get(reverse('lai_ton_dong_report'), {'xem': 'lai_du_thu_6_thang', 'ky': '2026-11'})
        self.assertContains(resp, 'Đang xem kỳ đã lưu')
        self.assertContains(resp, '6.000')
