"""Test Chứng từ → Điều chỉnh số tập: chèn/bớt tập, đẩy số, trạng thái giao nhận đi theo đúng tập."""
from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import BiaChungTu, BiaDieuChinhLog, BiaGiaoNhanLog, BranchConfig
from .test_bia_chung_tu import _user

N18, N19 = date(2026, 12, 18), date(2026, 12, 19)


class DieuChinhSoTapTests(TestCase):
    """Ngày 18: A B C D số 20–23; ngày 19: A số 24, B số 25; ngày 21: A số 30 (24–25 rồi trống tới 30)."""

    def setUp(self):
        BranchConfig.objects.create(branch_code='HOI_SO', ten_chi_nhanh='X', ten_chi_nhanh_hoa='X', ma_chi_nhanh='7202')
        self.pp = _user('pp', job='KIEM_SOAT_VIEN', position='PHO_PHONG', ipcas='GRAPP')
        self.hk = _user('hk', job='HAU_KIEM_VIEN')
        self.a, self.b, self.c, self.d = (_user(n, ipcas=f'GRA{n.upper()}') for n in 'abcd')
        in_luc = timezone.now()
        mk = lambda so, ngay, tap, tong, gdv, tt, xl=None: BiaChungTu.objects.create(
            branch='HOI_SO', so_ho_so=f'7202-2026.{so:04d}', ngay_chung_tu=ngay, tap_so=tap, tong_tap=tong, gdv=gdv,
            user_ipcas=gdv.profile.ipcas_user, trang_thai_gn=tt, nguoi_xu_ly=xl, ngay_in=in_luc)
        self.ta = mk(20, N18, 1, 4, self.a, 'hoan_thanh', self.hk)
        self.tb = mk(21, N18, 2, 4, self.b, 'ksv_dang_ky', self.pp)
        self.tc = mk(22, N18, 3, 4, self.c, 'hoan_thanh', self.hk)
        self.td = mk(23, N18, 4, 4, self.d, 'cho_hk_nhan', self.hk)
        self.ta2 = mk(24, N19, 1, 2, self.a, 'gdv_giu')
        self.tb2 = mk(25, N19, 2, 2, self.b, 'cho_gd_ky')
        self.xa = mk(30, date(2026, 12, 21), 1, 1, self.a, 'gdv_giu')
        self.client.force_login(self.pp)

    def _gui(self, gdv, so_tap, bo=(), ngay=N18, ap_dung=True, ly_do='khai sai'):
        data = {'ngay': ngay.isoformat(), 'gdv': gdv.pk, 'so_tap': so_tap, 'ly_do': ly_do, 'bo': [b.pk for b in bo]}
        r = self.client.post(reverse('bia_chung_tu_dieu_chinh'), {**data, 'buoc': 'xem'})
        if ap_dung and r.context['kh']:
            r = self.client.post(reverse('bia_chung_tu_dieu_chinh'),
                                 {**data, 'buoc': 'ap_dung', 'chu_ky': r.context['kh']['chu_ky']})
        return r

    def _bang(self, *ngay):
        return [(int(b.so_ho_so[-4:]), b.gdv.username, f'{b.tap_so}/{b.tong_tap}', b.trang_thai_gn)
                for b in BiaChungTu.objects.filter(ngay_chung_tu__in=ngay).order_by('so_ho_so')]

    def test_them_tap_day_so_giu_trang_thai(self):
        r = self._gui(self.b, 2)
        self.assertRedirects(r, reverse('bia_chung_tu_list') + '?trang_thai=can_in_lai')
        self.assertEqual(self._bang(N18), [
            (20, 'a', '1/5', 'hoan_thanh'), (21, 'b', '2/5', 'ksv_dang_ky'), (22, 'b', '3/5', 'gdv_giu'),
            (23, 'c', '4/5', 'hoan_thanh'), (24, 'd', '5/5', 'cho_hk_nhan')])
        # Ngày sau bị đẩy số nhưng Tập x/N giữ nguyên; gặp khoảng trống 26–29 thì dừng
        self.assertEqual(self._bang(N19), [(25, 'a', '1/2', 'gdv_giu'), (26, 'b', '2/2', 'cho_gd_ky')])
        self.xa.refresh_from_db()
        self.assertEqual((self.xa.so_ho_so, self.xa.can_in_lai), ('7202-2026.0030', False))
        # Người đang giữ đi theo tập, số cũ trên bìa giấy được nhớ
        self.tc.refresh_from_db(); self.td.refresh_from_db(); self.ta.refresh_from_db()
        self.assertEqual((self.tc.so_ho_so, self.tc.so_cu, self.tc.nguoi_xu_ly), ('7202-2026.0023', '7202-2026.0022', self.hk))
        self.assertEqual((self.ta.so_cu, self.ta.can_in_lai), ('', True))  # A chỉ đổi tổng tập

    def test_giao_nhan_van_chay_sau_khi_day_so(self):
        self._gui(self.b, 2)
        xl = reverse('bia_chung_tu_giao_nhan_xu_ly')
        moi = BiaChungTu.objects.get(so_ho_so='7202-2026.0022')
        self.client.force_login(self.hk)
        self.assertContains(self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=cho_toi'), 'cũ 7202-2026.0023, cần thay bìa')
        self.client.post(xl, {'hanh_dong': 'hk_nhan', 'ids': [self.td.pk]})       # Hậu kiểm nhận tập D
        self.client.force_login(self.b)
        self.client.post(xl, {'hanh_dong': 'giao_ksv', 'ids': [moi.pk], 'nguoi_nhan_ksv': self.pp.pk})  # B giao tập mới
        self.assertEqual([x[3] for x in self._bang(N18)], ['hoan_thanh', 'ksv_dang_ky', 'cho_ksv_nhan', 'hoan_thanh', 'hk_da_nhan'])
        self.client.post(xl, {'hanh_dong': 'thu_hoi', 'ids': [moi.pk]})
        moi.refresh_from_db()
        self.assertEqual(moi.trang_thai_gn, 'gdv_giu')
        # Tra cứu số 22: ra tập của B (số mới) và tập của C (số cũ trên bìa giấy)
        self.client.force_login(self.hk)
        r = self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=tra_cuu&q=0022')
        self.assertEqual({b.pk for b in r.context['bias']}, {moi.pk, self.tc.pk})

    def test_doi_so_khong_ghi_vao_lich_su_giao_nhan(self):
        self._gui(self.b, 2)
        self.assertEqual(BiaGiaoNhanLog.objects.count(), 0)
        lg = BiaDieuChinhLog.objects.get()
        self.assertEqual((lg.tu_so_tap, lg.den_so_tap, lg.ly_do, lg.nguoi_thuc_hien), (1, 2, 'khai sai', self.pp))
        self.assertIn(['C', '18/12/2026', '7202-2026.0022', '7202-2026.0023'], lg.chi_tiet['doi'])
        self.assertContains(self.client.get(reverse('bia_chung_tu_dieu_chinh')), '7202-2026.0022 → 7202-2026.0023')

    def test_in_lai_xoa_nhan_va_day_hai_lan(self):
        self._gui(self.b, 2)
        self._gui(self.b, 3)
        self.tc.refresh_from_db()
        self.assertEqual((self.tc.so_ho_so, self.tc.so_cu), ('7202-2026.0024', '7202-2026.0022'))  # số trên giấy vẫn là 22
        r = self.client.get(reverse('bia_chung_tu_list') + '?trang_thai=can_in_lai')
        ids = [b.pk for b in r.context['page_obj']]
        self.assertEqual(len(ids), 8)  # 6 bìa ngày 18 + 2 bìa ngày 19
        self.assertEqual(self.client.post(reverse('bia_chung_tu_print'), {'ids': ids})['Content-Type'], 'application/pdf')
        self.assertFalse(BiaChungTu.objects.exclude(so_cu='', can_in_lai=False).exists())

    def test_bot_tap_lui_so_va_ve_nhu_cu(self):
        self._gui(self.b, 2)
        moi = BiaChungTu.objects.get(so_ho_so='7202-2026.0022')
        BiaGiaoNhanLog.objects.create(bia=moi, den_trang_thai='gdv_giu', hanh_dong='KSV trả lại', nguoi_thuc_hien=self.pp, ghi_chu='thừa')
        self._gui(self.b, 1, bo=[moi])
        self.assertEqual(self._bang(N18), [(20, 'a', '1/4', 'hoan_thanh'), (21, 'b', '2/4', 'ksv_dang_ky'),
                                           (22, 'c', '3/4', 'hoan_thanh'), (23, 'd', '4/4', 'cho_hk_nhan')])
        self.assertEqual([x[0] for x in self._bang(N19)], [24, 25])
        self.xa.refresh_from_db(); self.tc.refresh_from_db()
        self.assertEqual(self.xa.so_ho_so, '7202-2026.0030')
        self.assertEqual(self.tc.so_cu, '')  # số trở lại đúng số trên bìa giấy
        bo = BiaDieuChinhLog.objects.first().chi_tiet['bo'][0]
        self.assertEqual(bo['so'], '7202-2026.0022')
        self.assertIn('thừa', bo['lich_su'][0])

    def test_khong_bo_tap_dang_o_ksv_hoac_hoan_thanh(self):
        for gdv, tap in ((self.b, self.tb), (self.c, self.tc), (self.d, self.td)):
            self.assertContains(self._gui(gdv, 0, bo=[tap]), 'Chưa bỏ được')
        self.assertIsNone(self._gui(self.b, 0).context['kh'])  # chưa tích tập cần bỏ
        self.assertEqual(BiaChungTu.objects.count(), 7)

    def test_gdv_chua_co_tap_trong_ngay(self):
        e = _user('e', ipcas='GRAE')
        self._gui(e, 1)
        self.assertEqual(self._bang(N18)[-1], (24, 'e', '5/5', 'gdv_giu'))
        self.assertEqual([x[0] for x in self._bang(N19)], [25, 26])

    def test_xem_truoc_khong_luu_va_du_lieu_doi_thi_xem_lai(self):
        r = self._gui(self.b, 2, ap_dung=False)
        self.assertContains(r, '7202-2026.0024')
        ky = r.context['kh']['chu_ky']
        self.assertEqual(BiaChungTu.objects.count(), 7)
        BiaChungTu.objects.filter(pk=self.td.pk).update(trang_thai_gn='hk_da_nhan')
        self.client.post(reverse('bia_chung_tu_dieu_chinh'), {'ngay': N18.isoformat(), 'gdv': self.b.pk, 'so_tap': 2,
                                                              'ly_do': 'x', 'buoc': 'ap_dung', 'chu_ky': ky})
        self.assertEqual(BiaChungTu.objects.count(), 7)

    def test_quyen_va_khoa_sua_bia(self):
        self.client.force_login(self.b)
        self.assertRedirects(self.client.get(reverse('bia_chung_tu_dieu_chinh')), reverse('dashboard'), fetch_redirect_response=False)
        self.client.force_login(self.pp)
        self.client.post(reverse('bia_chung_tu_edit', args=[self.tc.pk]), {
            'so_ho_so': '7202-2026.0099', 'gdv': self.b.pk, 'ngay_chung_tu': N18.isoformat(), 'tap_so': 3, 'tong_tap': 4,
            'so_to': 7, 'user_ipcas': 'GRAC'})
        self.tc.refresh_from_db()
        self.assertEqual((self.tc.so_ho_so, self.tc.gdv, self.tc.so_to), ('7202-2026.0022', self.c, 7))

    def test_qua_3_ngay_khong_bi_mat_khi_doi_so(self):
        BiaChungTu.objects.filter(pk=self.td.pk).update(created_at=timezone.now() - timedelta(days=5))
        self._gui(self.b, 2)
        self.client.force_login(_user('gd', department='BAN_GIAM_DOC', job='', position='GIAM_DOC'))
        r = self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=tra_cuu&qua_han=1')
        self.assertEqual([b.pk for b in r.context['bias']], [self.td.pk])

    def test_don_vi_khac_khong_bi_anh_huong(self):
        pgd = _user('p1', branch='PGD_P1', ipcas='P1')
        x = BiaChungTu.objects.create(branch='PGD_P1', so_ho_so='7202-2026.0022', ngay_chung_tu=N18, gdv=pgd, user_ipcas='P1')
        self._gui(self.b, 2)
        x.refresh_from_db()
        self.assertEqual((x.so_ho_so, x.tong_tap), ('7202-2026.0022', 1))
