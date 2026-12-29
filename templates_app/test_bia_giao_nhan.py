"""Test Chứng từ → Giao/Nhận chứng từ: luồng GDV → KSV → GDV (GĐ ký) → Hậu kiểm, quyền, lịch sử."""
from datetime import date, timedelta

from django.test import TestCase
from django.urls import reverse, reverse_lazy
from django.utils import timezone

from .models import BiaChungTu, BiaGiaoNhanLog, BranchConfig
from .test_bia_chung_tu import _user


class BiaGiaoNhanTests(TestCase):
    def setUp(self):
        BranchConfig.objects.create(branch_code='HOI_SO', ten_chi_nhanh='Giá Rai Bạc Liêu',
                                    ten_chi_nhanh_hoa='GIÁ RAI BẠC LIÊU', ma_chi_nhanh='7202')
        self.ksv = _user('ksv', job='KIEM_SOAT_VIEN', position='PHO_PHONG', ipcas='GRAKSV')
        self.gdv = _user('gdv', ipcas='GRAGDV')
        self.gdv2 = _user('gdv2', ipcas='GRAGDV2')
        self.hk = _user('hk', job='HAU_KIEM_VIEN')
        self.client.force_login(self.ksv)
        self.client.post(reverse('bia_chung_tu_cap_so'), {
            'ngay': date(2026, 11, 26).isoformat(), 'so_bat_dau': 1,
            f'chk_{self.gdv.pk}': '1', f'so_tap_{self.gdv.pk}': '2',
            f'chk_{self.gdv2.pk}': '1', f'so_tap_{self.gdv2.pk}': '1',
        })
        self.bias = list(BiaChungTu.objects.filter(gdv=self.gdv).order_by('so_ho_so'))
        self.bia2 = BiaChungTu.objects.get(gdv=self.gdv2)

    def _xu_ly(self, user, hanh_dong, bias, **extra):
        self.client.force_login(user)
        return self.client.post(reverse('bia_chung_tu_giao_nhan_xu_ly'),
                                {'hanh_dong': hanh_dong, 'ids': [b.pk for b in bias], **extra})

    def _tt(self, bia):
        bia.refresh_from_db()
        return bia.trang_thai_gn

    def test_tra_cuu_bang_gdv_theo_ngay(self):
        self._xu_ly(self.gdv, 'giao_ksv', self.bias[:1], nguoi_nhan_ksv=self.ksv.pk)
        BiaChungTu.objects.create(branch='HOI_SO', so_ho_so='7202-2026.0009', ngay_chung_tu=date(2026, 11, 20),
                                  tap_so=1, tong_tap=1, gdv=self.gdv2, user_ipcas='GRAGDV2', trang_thai_gn='hoan_thanh')
        self.client.force_login(self.ksv)
        r = self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=tra_cuu')
        bang = r.context['bang']
        self.assertEqual([c['ten'] for c in bang['cot']], ['GDV', 'GDV2'])
        self.assertEqual([n for n, _ in bang['dong']], [date(2026, 11, 26), date(2026, 11, 20)])  # mới nhất ở trên
        ngay26, ngay20 = (o for _, o in bang['dong'])
        self.assertEqual([[(b.tap_so, b.trang_thai_gn) for b in ds] for ds in ngay26],
                         [[(1, 'cho_ksv_nhan'), (2, 'gdv_giu')], [(3, 'gdv_giu')]])
        self.assertEqual([[b.trang_thai_gn for b in ds] for ds in ngay20], [[], ['hoan_thanh']])
        self.assertContains(r, 'class="gn-o"')
        self.assertContains(r, 'bg-success')  # ô tô màu như nhãn trạng thái
        # Lọc vẫn áp dụng; dạng Danh sách giữ lịch sử từng tập
        r = self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=tra_cuu&trang_thai=gdv_giu')
        self.assertEqual([n for n, _ in r.context['bang']['dong']], [date(2026, 11, 26)])
        r = self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=tra_cuu&xem=ds')
        self.assertNotIn('bang', r.context)
        self.assertEqual(len(r.context['bias']), 4)
        self.assertContains(r, 'Lịch sử (')

    def test_bia_moi_vao_luong_bia_import_khong(self):
        self.assertEqual({self._tt(b) for b in self.bias}, {'gdv_giu'})

    def test_luong_day_du(self):
        b1, b2 = self.bias
        self._xu_ly(self.gdv, 'giao_ksv', [b1, b2], nguoi_nhan_ksv=self.ksv.pk)
        self.assertEqual(self._tt(b1), 'cho_ksv_nhan')
        self.assertEqual(b1.nguoi_xu_ly, self.ksv)
        self._xu_ly(self.ksv, 'ksv_nhan', [b1, b2])
        self.assertEqual(self._tt(b1), 'ksv_dang_ky')
        self._xu_ly(self.ksv, 'ksv_ky', [b1, b2])
        self.assertEqual(self._tt(b1), 'cho_gd_ky')
        self.assertIsNone(b1.nguoi_xu_ly)
        # Trang GDV hiện trạng thái "KSV trả chứng từ chờ GĐ ký"
        self.client.force_login(self.gdv)
        self.assertContains(self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=cua_toi'), 'KSV trả chứng từ chờ GĐ ký')
        self._xu_ly(self.gdv, 'giao_hk', [b1, b2], nguoi_nhan_hk=self.hk.pk)
        self.assertEqual(self._tt(b1), 'cho_hk_nhan')
        self._xu_ly(self.hk, 'hk_nhan', [b1, b2])
        self.assertEqual(self._tt(b1), 'hk_da_nhan')
        self.assertEqual(b1.nguoi_xu_ly, self.hk)
        self._xu_ly(self.hk, 'hk_hoan_thanh', [b1, b2])
        self.assertEqual(self._tt(b1), 'hoan_thanh')
        ls = list(BiaGiaoNhanLog.objects.filter(bia=b1).values_list('den_trang_thai', 'nguoi_thuc_hien__username'))
        self.assertEqual(ls, [('cho_ksv_nhan', 'gdv'), ('ksv_dang_ky', 'ksv'), ('cho_gd_ky', 'ksv'),
                              ('cho_hk_nhan', 'gdv'), ('hk_da_nhan', 'hk'), ('hoan_thanh', 'hk')])
        # Tra cứu hiện lịch sử
        self.client.force_login(self.ksv)
        self.assertContains(self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=tra_cuu'), 'Hoàn thành chứng từ')

    def test_hkv_tra_gdv_sua_roi_hoan_thanh(self):
        b1 = self.bias[0]
        self._xu_ly(self.gdv, 'giao_ksv', [b1], nguoi_nhan_ksv=self.ksv.pk)
        self._xu_ly(self.ksv, 'ksv_nhan', [b1])
        self._xu_ly(self.ksv, 'ksv_ky', [b1])
        self._xu_ly(self.gdv, 'giao_hk', [b1], nguoi_nhan_hk=self.hk.pk)
        self._xu_ly(self.hk, 'hk_nhan', [b1])
        self._xu_ly(self.hk, 'hk_tra', [b1])                       # thiếu lý do → không đổi
        self.assertEqual(self._tt(b1), 'hk_da_nhan')
        self._xu_ly(self.hk, 'hk_tra', [b1], ly_do='Thiếu chữ ký khách hàng')
        self.assertEqual(self._tt(b1), 'hk_tra_sua')
        self.assertIsNone(b1.nguoi_xu_ly)
        self.client.force_login(self.gdv)                           # GDV thấy "HKV trả chứng từ để GDV sửa"
        self.assertContains(self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=cua_toi'), 'HKV trả chứng từ để GDV sửa')
        self._xu_ly(self.gdv, 'giao_hk', [b1], nguoi_nhan_hk=self.hk.pk)   # sửa xong giao lại
        self.assertEqual(self._tt(b1), 'cho_hk_nhan')
        self._xu_ly(self.gdv, 'thu_hoi', [b1])                      # thu hồi → về "HKV trả sửa", không phải "chờ GĐ ký"
        self.assertEqual(self._tt(b1), 'hk_tra_sua')
        self._xu_ly(self.gdv, 'giao_hk', [b1], nguoi_nhan_hk=self.hk.pk)
        self._xu_ly(self.hk, 'hk_hoan_thanh', [b1])                 # hoàn thành luôn (chưa bấm nhận cũng được)
        self.assertEqual(self._tt(b1), 'hoan_thanh')
        self._xu_ly(self.hk, 'hk_tra', [b1], ly_do='x')             # đã hoàn thành → không trả được nữa
        self.assertEqual(self._tt(b1), 'hoan_thanh')

    def test_khong_dung_nguoi_hoac_trang_thai_bi_bo_qua(self):
        b1 = self.bias[0]
        # GDV khác không giao được tập của người khác
        self._xu_ly(self.gdv2, 'giao_ksv', [b1], nguoi_nhan_ksv=self.ksv.pk)
        self.assertEqual(self._tt(b1), 'gdv_giu')
        # Chọn người nhận không phải KSV → từ chối
        self._xu_ly(self.gdv, 'giao_ksv', [b1], nguoi_nhan_ksv=self.gdv2.pk)
        self.assertEqual(self._tt(b1), 'gdv_giu')
        # KSV chưa được giao thì không ký được
        self._xu_ly(self.ksv, 'ksv_ky', [b1])
        self.assertEqual(self._tt(b1), 'gdv_giu')
        # Hậu kiểm không nhận được tập đang ở KSV
        self._xu_ly(self.gdv, 'giao_ksv', [b1], nguoi_nhan_ksv=self.ksv.pk)
        self._xu_ly(self.hk, 'hk_nhan', [b1])
        self.assertEqual(self._tt(b1), 'cho_ksv_nhan')

    def test_tra_lai_can_ly_do_va_thu_hoi(self):
        b1 = self.bias[0]
        self._xu_ly(self.gdv, 'giao_ksv', [b1], nguoi_nhan_ksv=self.ksv.pk)
        self._xu_ly(self.ksv, 'ksv_tra', [b1])
        self.assertEqual(self._tt(b1), 'cho_ksv_nhan')  # thiếu lý do
        self._xu_ly(self.ksv, 'ksv_tra', [b1], ly_do='Thiếu chứng từ')
        self.assertEqual(self._tt(b1), 'gdv_giu')
        self.assertEqual(BiaGiaoNhanLog.objects.filter(bia=b1).last().ghi_chu, 'Thiếu chứng từ')
        self._xu_ly(self.gdv, 'giao_ksv', [b1], nguoi_nhan_ksv=self.ksv.pk)
        self._xu_ly(self.gdv, 'thu_hoi', [b1])
        self.assertEqual(self._tt(b1), 'gdv_giu')

    def test_quyen_xem_tra_cuu(self):
        self.client.force_login(self.gdv2)
        resp = self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=tra_cuu')
        self.assertEqual([b.pk for b in resp.context['bias']], [self.bia2.pk])  # GDV chỉ thấy tập của mình
        self.client.force_login(self.hk)
        resp = self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=tra_cuu')
        self.assertEqual(len(resp.context['bias']), 3)
        # GDV có tab Tạo bìa (chỉ xem & in bìa của mình), Hậu kiểm thì không
        self.client.force_login(self.gdv)
        self.assertContains(self.client.get(reverse('bia_chung_tu_giao_nhan')), 'Tạo bìa chứng từ')
        self.client.force_login(self.hk)
        self.assertNotContains(self.client.get(reverse('bia_chung_tu_giao_nhan')), 'Tạo bìa chứng từ')

    def test_pho_phong_kiem_hau_kiem_cap_so_gdv_thay_tap(self):
        # Phó phòng KT&NQ đồng thời là Hậu kiểm viên (như PGD Phường 1) cấp số → GDV thấy tập để giao KSV
        pp_hk = _user('pphk', job='HAU_KIEM_VIEN', position='PHO_PHONG', ipcas='GRAPPHK')
        self.client.force_login(pp_hk)
        self.client.post(reverse('bia_chung_tu_cap_so'), {
            'ngay': date(2026, 11, 27).isoformat(), 'so_bat_dau': 50,
            f'chk_{self.gdv2.pk}': '1', f'so_tap_{self.gdv2.pk}': '1',
        })
        moi = BiaChungTu.objects.get(so_ho_so='7202-2026.0050')
        self.assertEqual((moi.gdv, moi.trang_thai_gn), (self.gdv2, 'gdv_giu'))
        self.client.force_login(self.gdv2)
        resp = self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=cua_toi')
        self.assertIn(moi.pk, [b.pk for b in resp.context['bias']])

    def test_dua_bia_cu_vao_giao_nhan(self):
        BiaChungTu.objects.filter(pk=self.bia2.pk).update(trang_thai_gn='')  # bìa cũ: không theo dõi
        self.client.force_login(self.gdv2)
        self.assertEqual(list(self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=cua_toi').context['bias']), [])
        self.client.force_login(self.gdv2)  # GDV không tự đưa vào được
        self.client.post(reverse('bia_chung_tu_dua_vao_gn'), {'ids': [self.bia2.pk]})
        self.assertEqual(self._tt(self.bia2), '')
        self.client.force_login(self.ksv)
        self.client.post(reverse('bia_chung_tu_dua_vao_gn'), {'ids': [self.bia2.pk]})
        self.assertEqual(self._tt(self.bia2), 'gdv_giu')
        self.client.force_login(self.gdv2)
        resp = self.client.get(reverse('bia_chung_tu_giao_nhan') + '?tab=cua_toi')
        self.assertEqual([b.pk for b in resp.context['bias']], [self.bia2.pk])


class BanGiamDocXemChungTuTests(TestCase):
    """Ban Giám đốc chỉ xem: BGĐ Hội sở toàn chi nhánh (cả bìa cũ/import), Giám đốc PGD chỉ PGD mình."""
    URL = reverse_lazy('bia_chung_tu_giao_nhan')

    def setUp(self):
        mk = lambda br, so, tt, gdv=None: BiaChungTu.objects.create(
            branch=br, so_ho_so=so, ngay_chung_tu=date(2026, 12, 1), gdv=gdv, user_ipcas='X', trang_thai_gn=tt)
        self.gdv = _user('gdv', ipcas='GRAGDV')
        self.ksv = _user('ksv', job='KIEM_SOAT_VIEN', position='PHO_PHONG')
        self.hs_giu = mk('HOI_SO', 'HS-1', 'gdv_giu', self.gdv)
        self.hs_cu = mk('HOI_SO', 'HS-2', '')                       # bìa import, không theo dõi
        self.hs_ksv = mk('HOI_SO', 'HS-3', 'ksv_dang_ky', self.gdv)
        BiaChungTu.objects.filter(pk=self.hs_ksv.pk).update(nguoi_xu_ly=self.ksv)
        self.p1 = mk('PGD_P1', 'P1-1', 'hoan_thanh')
        self.gd = _user('gd', department='BAN_GIAM_DOC', job='', position='GIAM_DOC')
        self.gd_p1 = _user('gdp1', branch='PGD_P1', department='BAN_GIAM_DOC', job='', position='GIAM_DOC')
        self.tp_kh = _user('tpkh', department='KHACH_HANG', job='', position='TRUONG_PHONG')

    def _xem(self, user, qs=''):
        self.client.force_login(user)
        return self.client.get(f'{self.URL}?tab=tra_cuu{qs}')

    def test_pham_vi_xem(self):
        r = self._xem(self.gd)
        self.assertEqual({b.so_ho_so for b in r.context['bias']}, {'HS-1', 'HS-2', 'HS-3', 'P1-1'})
        self.assertContains(r, 'Tổng hợp tập chứng từ')
        self.assertEqual({b.so_ho_so for b in self._xem(self.gd_p1).context['bias']}, {'P1-1'})
        # Phòng khác không phải BGĐ: vẫn chỉ thấy tập dính tới mình
        r = self._xem(self.tp_kh)
        self.assertEqual(list(r.context['bias']), [])
        self.assertNotContains(r, 'Tổng hợp tập chứng từ')
        # Danh sách bìa (Tạo bìa) vẫn chuyển BGĐ sang Giao/Nhận
        self.client.force_login(self.gd)
        self.assertRedirects(self.client.get(reverse('bia_chung_tu_list')), reverse('bia_chung_tu_giao_nhan'))

    def test_truong_phong_hoi_so_va_hau_kiem_xem_toan_chi_nhanh_ksv_chi_don_vi_minh(self):
        tat_ca = {'HS-1', 'HS-2', 'HS-3', 'P1-1'}
        so = lambda u: {b.so_ho_so for b in self._xem(u).context['bias']}
        tp_hs = _user('tphs', job='', position='TRUONG_PHONG')
        hk = _user('hk', branch='PGD_P1', job='HAU_KIEM_VIEN')
        self.assertEqual(so(tp_hs), tat_ca)
        self.assertEqual(so(hk), tat_ca)
        self.assertContains(self._xem(hk), 'Tổng hợp tập chứng từ')
        # KSV: Phó phòng Hội sở, Trưởng phòng PGD → chỉ đơn vị mình (bỏ bìa không theo dõi như trước)
        self.assertEqual(so(self.ksv), {'HS-1', 'HS-3'})
        tp_p1 = _user('tpp1', branch='PGD_P1', job='', position='TRUONG_PHONG')
        self.assertEqual(so(tp_p1), {'P1-1'})
        self.assertNotContains(self._xem(tp_p1), 'Tổng hợp tập chứng từ')
        # Trưởng phòng Hội sở vẫn tạo bìa được (không bị chuyển sang Giao/Nhận như BGĐ)
        self.client.force_login(tp_hs)
        self.assertEqual(self.client.get(reverse('bia_chung_tu_list')).status_code, 200)

    def test_in_bao_cao_tra_cuu(self):
        r = self._xem(self.gd, '&in=1')
        self.assertTemplateUsed(r, 'templates_app/bia_chung_tu/in_tra_cuu.html')
        self.assertContains(r, 'BÁO CÁO TÌNH TRẠNG GIAO NHẬN CHỨNG TỪ')
        self.assertContains(r, 'Đơn vị: Toàn chi nhánh')
        self.assertEqual([(b.trang_thai_gn, n) for b, n in r.context['tong_tt']],
                         [('', 1), ('gdv_giu', 1), ('ksv_dang_ky', 1), ('hoan_thanh', 1)])
        # Lọc đơn vị → tiêu đề đơn vị đó, chỉ tập của đơn vị đó
        r = self._xem(self.gd, '&in=1&don_vi=PGD_P1')
        self.assertContains(r, 'Đơn vị: Phòng Giao dịch Phường 1')
        self.assertEqual(sum(n for _, n in r.context['tong_tt']), 1)
        # KSV: đơn vị mình; nút In có trên trang Tra cứu
        self.assertContains(self._xem(self.ksv, '&in=1'), 'Đơn vị: Hội sở Giá Rai Bạc Liêu')
        self.assertContains(self._xem(self.ksv), '&in=1')

    def test_bang_nhom_cot_theo_don_vi(self):
        bang = self._xem(self.gd).context['bang']
        self.assertEqual(bang['nhom_dv'], [['Hội sở Giá Rai Bạc Liêu', 2], ['Phòng Giao dịch Phường 1', 1]])
        self.assertContains(self._xem(self.gd), '<th colspan="2">Hội sở Giá Rai Bạc Liêu</th>', html=False)

    def test_loc_va_tong_hop(self):
        so = lambda qs: {b.so_ho_so for b in self._xem(self.gd, qs).context['bias']}
        self.assertEqual(so('&don_vi=PGD_P1'), {'P1-1'})
        self.assertEqual(so('&trang_thai=khong_td'), {'HS-2'})
        self.assertEqual(so('&dang_o=ksv'), {'HS-3'})       # tập đang ở KSV
        self.assertEqual(so('&dang_o=gdv'), {'HS-1'})       # tập GDV đang giữ (HS-3 không còn ở GDV)
        th = {r['ma']: r for r in self._xem(self.gd).context['tong_hop']}
        self.assertEqual((th['HOI_SO']['tong'], th['PGD_P1']['tong'], th['']['tong']), (3, 1, 4))
        self.assertEqual(dict(th['HOI_SO']['o'])['khong_td'], 1)
        # Giám đốc PGD: không chọn được đơn vị khác, lọc đơn vị khác cũng không lộ dữ liệu
        r = self._xem(self.gd_p1, '&don_vi=HOI_SO')
        self.assertEqual(list(r.context['bias']), [])
        self.assertFalse(r.context['nhieu_don_vi'])

    def test_qua_han(self):
        BiaChungTu.objects.filter(pk=self.hs_giu.pk).update(created_at=timezone.now() - timedelta(days=5))
        BiaChungTu.objects.filter(pk=self.hs_cu.pk).update(created_at=timezone.now() - timedelta(days=5))
        # HS-3 cũ nhưng mới có người nhận hôm nay → không quá hạn
        BiaChungTu.objects.filter(pk=self.hs_ksv.pk).update(created_at=timezone.now() - timedelta(days=5))
        BiaGiaoNhanLog.objects.create(bia=self.hs_ksv, tu_trang_thai='cho_ksv_nhan', den_trang_thai='ksv_dang_ky',
                                      hanh_dong='KSV đã nhận', nguoi_thuc_hien=self.ksv)
        r = self._xem(self.gd, '&qua_han=1')
        self.assertEqual([b.so_ho_so for b in r.context['bias']], ['HS-1'])   # bìa import không tính quá hạn
        self.assertTrue(r.context['bias'][0].qua_han)
        self.assertEqual({x['ma']: x['qua_han'] for x in r.context['tong_hop']}['HOI_SO'], 1)

    def test_bgd_khong_thao_tac_duoc(self):
        self.client.force_login(self.gd)
        self.client.post(reverse('bia_chung_tu_giao_nhan_xu_ly'), {'hanh_dong': 'ksv_ky', 'ids': [self.hs_ksv.pk]})
        self.client.post(reverse('bia_chung_tu_delete_many'), {'ids': [self.hs_giu.pk]})
        self.hs_ksv.refresh_from_db()
        self.assertEqual(self.hs_ksv.trang_thai_gn, 'ksv_dang_ky')
        self.assertTrue(BiaChungTu.objects.filter(pk=self.hs_giu.pk).exists())
