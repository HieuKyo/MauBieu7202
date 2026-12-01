import io
import shutil
import tempfile
from pathlib import Path

from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from . import models
from .models import CachLam, HinhAnhBuoc, GopY, PhienBan


def anh_png(ten='a.png'):
    buf = io.BytesIO()
    Image.new('RGB', (4, 4), 'red').save(buf, 'PNG')
    return SimpleUploadedFile(ten, buf.getvalue(), content_type='image/png')


@override_settings(SO_TAY_OCR=False)
class SoTayTest(TestCase):
    def setUp(self):
        self.thu_muc = tempfile.mkdtemp()
        self._cu = models.anh_storage.location
        models.anh_storage._location = self.thu_muc
        models.anh_storage.__dict__.pop('base_location', None)
        models.anh_storage.__dict__.pop('location', None)
        self.a = User.objects.create_user('a', password='x')
        self.b = User.objects.create_user('b', password='x')

    def tearDown(self):
        models.anh_storage._location = self._cu
        models.anh_storage.__dict__.pop('base_location', None)
        models.anh_storage.__dict__.pop('location', None)
        shutil.rmtree(self.thu_muc, ignore_errors=True)

    def _tao(self):
        self.client.login(username='a', password='x')
        r = self.client.post(reverse('so_tay:them'), {
            'tieu_de': 'Mở tài khoản', 'nhom': 'ke_toan_ngan_quy', 'mo_ta': '',
            'buoc': ['moi1', 'moi2', 'moi3'],
            'noi_dung_moi1': 'Nhận hồ sơ', 'anh_moi1': [anh_png('1.png'), anh_png('2.png')],
            'noi_dung_moi2': 'Nhập CIF', 'luu_y_moi2': 'Kiểm tra số CCCD',
            'noi_dung_moi3': '',  # bước trống bị bỏ
        })
        self.assertEqual(r.status_code, 302)
        return CachLam.objects.get()

    def test_tao_cach_lam_voi_buoc_va_anh(self):
        c = self._tao()
        self.assertEqual(c.nguoi_tao, self.a)
        buoc = list(c.cac_buoc.all())
        self.assertEqual([b.noi_dung for b in buoc], ['Nhận hồ sơ', 'Nhập CIF'])
        self.assertEqual(buoc[0].hinh_anh.count(), 2)
        self.assertTrue(Path(self.thu_muc, buoc[0].hinh_anh.first().anh.name).exists())

    def test_nguoi_khac_xem_duoc_nhung_khong_sua_xoa(self):
        c = self._tao()
        self.client.login(username='b', password='x')
        self.assertEqual(self.client.get(c.get_absolute_url()).status_code, 200)
        h = HinhAnhBuoc.objects.first()
        self.assertEqual(self.client.get(reverse('so_tay:anh', args=[h.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse('so_tay:sua', args=[c.pk])).status_code, 403)
        self.assertEqual(self.client.post(reverse('so_tay:xoa', args=[c.pk])).status_code, 403)
        self.assertTrue(CachLam.objects.filter(pk=c.pk).exists())

    def test_chua_dang_nhap_khong_xem_duoc_anh(self):
        self._tao()
        self.client.logout()
        h = HinhAnhBuoc.objects.first()
        self.assertEqual(self.client.get(reverse('so_tay:anh', args=[h.pk])).status_code, 302)

    def test_sua_doi_thu_tu_bo_anh_xoa_buoc(self):
        c = self._tao()
        b1, b2 = c.cac_buoc.all()
        h1, h2 = b1.hinh_anh.all()
        file_h2 = Path(self.thu_muc, h2.anh.name)
        r = self.client.post(reverse('so_tay:sua', args=[c.pk]), {
            'tieu_de': 'Mở TK', 'nhom': 'tong_hop',
            'buoc': [f'id{b2.pk}', 'moi9', f'id{b1.pk}'],
            f'noi_dung_id{b2.pk}': 'Nhập CIF (sửa)',
            'noi_dung_moi9': 'Bước mới', 'anh_moi9': [anh_png()],
            f'noi_dung_id{b1.pk}': 'Nhận hồ sơ', f'giu_anh_id{b1.pk}': [str(h1.pk)],
        })
        self.assertEqual(r.status_code, 302)
        buoc = list(c.cac_buoc.all())
        self.assertEqual([b.noi_dung for b in buoc], ['Nhập CIF (sửa)', 'Bước mới', 'Nhận hồ sơ'])
        self.assertEqual(list(buoc[2].hinh_anh.values_list('pk', flat=True)), [h1.pk])
        self.assertEqual(buoc[1].hinh_anh.count(), 1)
        self.assertFalse(file_h2.exists())

        # Bỏ hẳn một bước → xóa bước và ảnh của nó
        file_h1 = Path(self.thu_muc, h1.anh.name)
        self.client.post(reverse('so_tay:sua', args=[c.pk]), {
            'tieu_de': 'Mở TK', 'nhom': 'tong_hop',
            'buoc': [f'id{b2.pk}'], f'noi_dung_id{b2.pk}': 'Chỉ còn một bước',
        })
        self.assertEqual(c.cac_buoc.count(), 1)
        self.assertFalse(file_h1.exists())

    def test_chu_so_huu_xoa_duoc_va_xoa_file(self):
        c = self._tao()
        files = [Path(self.thu_muc, h.anh.name) for h in HinhAnhBuoc.objects.all()]
        r = self.client.post(reverse('so_tay:xoa', args=[c.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertFalse(CachLam.objects.exists())
        self.assertFalse(any(f.exists() for f in files))

    def test_bao_loi_thieu_tieu_de_nghiep_vu_hoac_file_khong_phai_anh(self):
        self.client.login(username='a', password='x')
        r = self.client.post(reverse('so_tay:them'), {
            'tieu_de': '', 'nhom': 'khac', 'buoc': ['moi1'], 'noi_dung_moi1': 'x',
            'anh_moi1': [SimpleUploadedFile('x.png', b'khong phai anh')],
        })
        self.assertEqual(r.status_code, 200)
        self.assertFalse(CachLam.objects.exists())
        loi = [str(m) for m in r.context['messages']]
        self.assertTrue(any('tiêu đề' in m for m in loi))
        self.assertTrue(any('nghiệp vụ' in m for m in loi))
        self.assertTrue(any('không phải ảnh' in m for m in loi))

    def test_danh_sach_loc_theo_nghiep_vu_va_tim_kiem(self):
        self._tao()
        r = self.client.get(reverse('so_tay:danh_sach'), {'nhom': 'tin_dung'})
        self.assertEqual(r.context['page_obj'].paginator.count, 0)
        r = self.client.get(reverse('so_tay:danh_sach'), {'nhom': 'ke_toan_ngan_quy', 'q': 'CIF'})
        self.assertEqual(r.context['page_obj'].paginator.count, 1)
        self.assertContains(r, 'Kế toán ngân quỹ')
        self.assertContains(self.client.get(reverse('so_tay:them')), 'Thêm bước')

    def test_tim_khong_dau_ca_luu_y_va_chu_trong_anh(self):
        c = self._tao()
        url = reverse('so_tay:danh_sach')
        self.assertEqual(self.client.get(url, {'q': 'mo tai khoan'}).context['page_obj'].paginator.count, 1)
        self.assertEqual(self.client.get(url, {'q': 'kiem tra cccd'}).context['page_obj'].paginator.count, 1)
        self.assertEqual(self.client.get(url, {'q': 'mo the'}).context['page_obj'].paginator.count, 0)

        from .ocr import doc_chu_anh
        with mock.patch('templates_app.ocr_service._ocr_image_file', return_value='Màn hình GIAO DỊCH 1001'), \
                mock.patch('so_tay.ocr.connection'), mock.patch('so_tay.ocr.close_old_connections'):
            doc_chu_anh(list(HinhAnhBuoc.objects.values_list('pk', flat=True)))
        self.assertEqual(self.client.get(url, {'q': 'giao dich 1001'}).context['page_obj'].paginator.count, 1)
        c.refresh_from_db()
        self.assertIn('man hinh giao dich', c.tim_kiem)

    def test_ocr_loi_khong_lam_hong(self):
        self._tao()
        from .ocr import doc_chu_anh
        with mock.patch('templates_app.ocr_service._ocr_image_file', side_effect=RuntimeError('chưa cài')), \
                mock.patch('so_tay.ocr.connection'), mock.patch('so_tay.ocr.close_old_connections'):
            doc_chu_anh(list(HinhAnhBuoc.objects.values_list('pk', flat=True)))
        self.assertFalse(HinhAnhBuoc.objects.exclude(chu_ocr='').exists())

    def test_luu_y_can_cu_ngay_hieu_luc(self):
        c = self._tao()
        self.assertEqual(c.cac_buoc.all()[1].luu_y, 'Kiểm tra số CCCD')
        r = self.client.get(c.get_absolute_url())
        self.assertContains(r, 'Kiểm tra số CCCD')
        self.client.post(reverse('so_tay:sua', args=[c.pk]), {
            'tieu_de': 'Mở tài khoản', 'nhom': 'ke_toan_ngan_quy', 'can_cu': 'QĐ 1234/QĐ-NHNo',
            'ngay_hieu_luc': '2026-01-15', 'buoc': ['moi1'], 'noi_dung_moi1': 'x'})
        c.refresh_from_db()
        self.assertEqual(str(c.ngay_hieu_luc), '2026-01-15')
        self.assertContains(self.client.get(c.get_absolute_url()), 'QĐ 1234/QĐ-NHNo')
        r = self.client.post(reverse('so_tay:sua', args=[c.pk]), {
            'tieu_de': 'Mở tài khoản', 'nhom': 'ke_toan_ngan_quy', 'ngay_hieu_luc': '31/02/2026',
            'buoc': ['moi1'], 'noi_dung_moi1': 'x'})
        self.assertEqual(r.status_code, 200)

    def test_nhan_da_cu(self):
        c = self._tao()
        self.assertFalse(c.da_cu)
        from datetime import timedelta
        from django.utils import timezone
        CachLam.objects.filter(pk=c.pk).update(ngay_sua=timezone.now() - timedelta(days=400))
        self.assertContains(self.client.get(reverse('so_tay:danh_sach')), 'Đã cũ')
        self.assertContains(self.client.get(c.get_absolute_url()), 'hơn 12 tháng chưa được cập nhật')

    def test_luot_xem_va_huu_ich(self):
        c = self._tao()
        ngay_sua = CachLam.objects.get().ngay_sua
        self.client.get(c.get_absolute_url())  # chủ xem → không đếm
        self.client.login(username='b', password='x')
        self.client.get(c.get_absolute_url())
        self.client.get(c.get_absolute_url())
        c.refresh_from_db()
        self.assertEqual(c.luot_xem, 2)
        self.assertEqual(c.ngay_sua, ngay_sua)
        self.client.post(reverse('so_tay:huu_ich', args=[c.pk]))
        self.assertEqual(c.huu_ich.count(), 1)
        r = self.client.get(reverse('so_tay:danh_sach'), {'sap_xep': 'huu_ich'})
        self.assertEqual(r.context['page_obj'][0].so_huu_ich, 1)
        self.client.post(reverse('so_tay:huu_ich', args=[c.pk]))
        self.assertEqual(c.huu_ich.count(), 0)

    def test_gop_y_gui_tin_nhan_cho_nguoi_soan(self):
        from messaging.models import Message
        c = self._tao()
        b2 = c.cac_buoc.all()[1]
        self.client.login(username='b', password='x')
        self.client.post(reverse('so_tay:gop_y', args=[c.pk]), {'buoc': b2.pk, 'noi_dung': 'Bước này đã đổi'})
        gy = GopY.objects.get()
        self.assertEqual((gy.buoc, gy.so_buoc), (b2, 2))
        m = Message.objects.get()
        self.assertEqual((m.sender, m.recipient), (self.b, self.a))
        self.assertIn('Bước 2', m.content)
        # Người góp ý không được đánh dấu xử lý; người soạn thì được
        self.assertEqual(self.client.post(reverse('so_tay:gop_y_xu_ly', args=[gy.pk])).status_code, 403)
        self.client.login(username='a', password='x')
        self.client.post(reverse('so_tay:gop_y_xu_ly', args=[gy.pk]))
        gy.refresh_from_db()
        self.assertTrue(gy.da_xu_ly)
        # Chủ tự ghi chú → không gửi tin nhắn
        self.client.post(reverse('so_tay:gop_y', args=[c.pk]), {'noi_dung': 'ghi chú'})
        self.assertEqual(Message.objects.count(), 1)
        self.client.post(reverse('so_tay:gop_y_xoa', args=[gy.pk]))
        self.assertEqual(GopY.objects.count(), 1)

    def test_lich_su_phien_ban(self):
        c = self._tao()
        b1, b2 = c.cac_buoc.all()
        du_lieu = {
            'tieu_de': 'Mở tài khoản', 'nhom': 'ke_toan_ngan_quy',
            'buoc': [f'id{b1.pk}', f'id{b2.pk}', 'moi1'],
            f'noi_dung_id{b1.pk}': 'Nhận hồ sơ (sửa)',
            f'giu_anh_id{b1.pk}': [str(h.pk) for h in b1.hinh_anh.all()],
            f'noi_dung_id{b2.pk}': 'Nhập CIF', f'luu_y_id{b2.pk}': 'Kiểm tra số CCCD',
            'noi_dung_moi1': 'Bước 3 mới'}
        self.client.post(reverse('so_tay:sua', args=[c.pk]), du_lieu)
        # Lưu lại không đổi gì → không thêm phiên bản
        b3 = c.cac_buoc.all()[2]
        du_lieu['buoc'] = [f'id{b1.pk}', f'id{b2.pk}', f'id{b3.pk}']
        du_lieu[f'noi_dung_id{b3.pk}'] = du_lieu.pop('noi_dung_moi1')
        self.client.post(reverse('so_tay:sua', args=[c.pk]), du_lieu)
        self.assertEqual(PhienBan.objects.count(), 2)
        self.client.login(username='b', password='x')
        r = self.client.get(reverse('so_tay:lich_su', args=[c.pk]))
        self.assertEqual(r.context['cac_ban'][0].thay_doi, ['Bước 1: nội dung', 'Thêm bước 3'])
        r = self.client.get(reverse('so_tay:phien_ban', args=[c.pk, 1]))
        self.assertContains(r, 'Nhận hồ sơ')
        self.assertContains(r, '2 ảnh')

    def test_xuat_word(self):
        from docx import Document
        c = self._tao()
        self.client.login(username='b', password='x')
        r = self.client.get(reverse('so_tay:xuat_word', args=[c.pk]))
        self.assertEqual(r.status_code, 200)
        doc = Document(io.BytesIO(b''.join(r.streaming_content)))
        chu = '\n'.join(p.text for p in doc.paragraphs)
        self.assertIn('MỞ TÀI KHOẢN', chu)
        self.assertIn('Bước 2', chu)
        self.assertIn('Kiểm tra số CCCD', chu)
        self.assertEqual(len(doc.inline_shapes), 2)

    def test_lien_ket_chuc_nang(self):
        c = self._tao()
        self.client.post(reverse('so_tay:sua', args=[c.pk]), {
            'tieu_de': 'Mở tài khoản', 'nhom': 'ke_toan_ngan_quy',
            'lien_ket_ten': ['Đối chiếu HĐV', 'Bảng kê', 'Xấu 1', 'Xấu 2', 'Xấu 3'],
            'lien_ket_url': ['http://10.135.7.108:8888/bao-cao/hdv/?ky=1', '/cash/statement/',
                             'javascript:alert(1)', '//evil.com/x', 'https://evil.com'],
            'buoc': ['moi1'], 'noi_dung_moi1': 'x'})
        c.refresh_from_db()
        self.assertEqual(c.lien_ket, [{'ten': 'Đối chiếu HĐV', 'url': '/bao-cao/hdv/?ky=1'},
                                      {'ten': 'Bảng kê', 'url': '/cash/statement/'}])
        r = self.client.get(c.get_absolute_url())
        self.assertContains(r, 'href="/bao-cao/hdv/?ky=1"')
        r = self.client.get(reverse('so_tay:lich_su', args=[c.pk]))
        self.assertIn('Liên kết chức năng', r.context['cac_ban'][0].thay_doi)
        # Form sửa hiện lại liên kết đã lưu
        self.assertContains(self.client.get(reverse('so_tay:sua', args=[c.pk])), 'value="/cash/statement/"')

    def test_trang_chu_hien_so_tay(self):
        c = self._tao()
        r = self.client.get(reverse('dashboard'))
        self.assertContains(r, 'Sổ tay nghiệp vụ — mới cập nhật')
        self.assertContains(r, c.get_absolute_url())
