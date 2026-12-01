"""
Sổ tay nghiệp vụ: mỗi người ghi lại "cách làm" một nghiệp vụ theo từng bước, có ảnh minh họa.
Ai cũng xem được; chỉ người tạo được sửa/xóa.

Ảnh lưu NGOÀI thư mục media công khai (<BASE_DIR>/private_media/so_tay/) vì ảnh chụp màn hình
nghiệp vụ dễ lộ thông tin khách hàng; chỉ xem qua view yêu cầu đăng nhập.
"""
import unicodedata
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils import timezone

anh_storage = FileSystemStorage(location=Path(settings.BASE_DIR) / 'private_media' / 'so_tay')

SO_NGAY_DA_CU = 365  # quá số ngày này chưa cập nhật → nhãn "Đã cũ"


def bo_dau(text):
    """'Mở Tài khoản' → 'mo tai khoan' (để tìm không dấu)."""
    text = (text or '').replace('đ', 'd').replace('Đ', 'D')
    text = unicodedata.normalize('NFD', text)
    text = ''.join(c for c in text if unicodedata.category(c) != 'Mn')
    return ' '.join(text.lower().split())


class CachLam(models.Model):
    NHOM_CHOICES = [
        ('ke_toan_ngan_quy', 'Kế toán ngân quỹ'),
        ('tin_dung', 'Tín dụng'),
        ('tong_hop', 'Tổng hợp'),
    ]

    tieu_de = models.CharField('Tiêu đề', max_length=255)
    nhom = models.CharField('Nghiệp vụ', max_length=30, choices=NHOM_CHOICES)
    mo_ta = models.TextField('Mô tả ngắn', blank=True)
    can_cu = models.TextField('Căn cứ', blank=True,
                              help_text='Số văn bản, quy trình, công văn hướng dẫn')
    ngay_hieu_luc = models.DateField('Ngày hiệu lực', null=True, blank=True)
    # Liên kết tới chức năng / báo cáo trong hệ thống: [{"ten": ..., "url": "/duong-dan/"}]
    lien_ket = models.JSONField('Liên kết chức năng', default=list, blank=True)
    nguoi_tao = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                  related_name='cach_lam', verbose_name='Người tạo')
    ngay_tao = models.DateTimeField('Ngày tạo', auto_now_add=True)
    ngay_sua = models.DateTimeField('Ngày sửa', auto_now=True)
    luot_xem = models.PositiveIntegerField('Lượt xem', default=0)
    # Chữ không dấu của tiêu đề, mô tả, căn cứ, các bước và chữ đọc được trong ảnh (OCR)
    tim_kiem = models.TextField(blank=True, editable=False)

    class Meta:
        ordering = ['-ngay_sua']
        verbose_name = 'Cách làm'
        verbose_name_plural = 'Cách làm'

    def __str__(self):
        return self.tieu_de

    def get_absolute_url(self):
        return reverse('so_tay:chi_tiet', args=[self.pk])

    def la_cua(self, user):
        return user.is_authenticated and self.nguoi_tao_id == user.pk

    @property
    def da_cu(self):
        return bool(self.ngay_sua) and timezone.now() - self.ngay_sua > timedelta(days=SO_NGAY_DA_CU)

    def cap_nhat_tim_kiem(self):
        """Tính lại chỉ mục tìm kiếm; ghi bằng update() để không đổi ngày sửa."""
        phan = [self.tieu_de, self.mo_ta, self.can_cu]
        for b in self.cac_buoc.prefetch_related('hinh_anh'):
            phan += [b.noi_dung, b.luu_y] + [h.chu_ocr for h in b.hinh_anh.all()]
        self.tim_kiem = bo_dau(' '.join(p for p in phan if p))
        CachLam.objects.filter(pk=self.pk).update(tim_kiem=self.tim_kiem)


class Buoc(models.Model):
    cach_lam = models.ForeignKey(CachLam, on_delete=models.CASCADE, related_name='cac_buoc')
    thu_tu = models.PositiveIntegerField('Thứ tự')
    noi_dung = models.TextField('Nội dung', blank=True)
    luu_y = models.TextField('Lưu ý', blank=True)

    class Meta:
        ordering = ['thu_tu']
        verbose_name = 'Bước'
        verbose_name_plural = 'Các bước'

    def __str__(self):
        return f'Bước {self.thu_tu}'


class HinhAnhBuoc(models.Model):
    buoc = models.ForeignKey(Buoc, on_delete=models.CASCADE, related_name='hinh_anh')
    anh = models.ImageField('Ảnh', upload_to='%Y/%m/', storage=anh_storage)
    thu_tu = models.PositiveIntegerField(default=0)
    chu_ocr = models.TextField('Chữ trong ảnh (OCR)', blank=True, editable=False)

    class Meta:
        ordering = ['thu_tu', 'pk']
        verbose_name = 'Hình ảnh'
        verbose_name_plural = 'Hình ảnh'

    def __str__(self):
        return self.anh.name


@receiver(post_delete, sender=HinhAnhBuoc)
def _xoa_file_anh(sender, instance, **kwargs):
    """Xóa file ảnh trên đĩa khi xóa ảnh (kể cả khi xóa theo bước / cả cách làm)."""
    if instance.anh:
        instance.anh.delete(save=False)


class HuuIch(models.Model):
    cach_lam = models.ForeignKey(CachLam, on_delete=models.CASCADE, related_name='huu_ich')
    nguoi_dung = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    ngay = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['cach_lam', 'nguoi_dung']
        verbose_name = 'Đánh giá hữu ích'
        verbose_name_plural = 'Đánh giá hữu ích'


class GopY(models.Model):
    cach_lam = models.ForeignKey(CachLam, on_delete=models.CASCADE, related_name='gop_y')
    # Bước được góp ý; null = góp ý chung (hoặc bước đã bị xóa)
    buoc = models.ForeignKey(Buoc, on_delete=models.SET_NULL, null=True, blank=True, related_name='gop_y')
    so_buoc = models.PositiveIntegerField('Bước số', null=True, blank=True)
    nguoi_gui = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, verbose_name='Người gửi')
    noi_dung = models.TextField('Nội dung')
    ngay_tao = models.DateTimeField('Ngày gửi', auto_now_add=True)
    da_xu_ly = models.BooleanField('Đã xử lý', default=False)

    class Meta:
        ordering = ['da_xu_ly', '-ngay_tao']
        verbose_name = 'Góp ý'
        verbose_name_plural = 'Góp ý'

    def __str__(self):
        return self.noi_dung[:50]


class PhienBan(models.Model):
    """Bản chụp nội dung sau mỗi lần lưu (ảnh chỉ ghi số lượng, file ảnh cũ không giữ)."""
    cach_lam = models.ForeignKey(CachLam, on_delete=models.CASCADE, related_name='phien_ban')
    so = models.PositiveIntegerField('Phiên bản')
    nguoi_sua = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                  verbose_name='Người sửa')
    ngay = models.DateTimeField('Ngày', auto_now_add=True)
    du_lieu = models.JSONField()

    class Meta:
        ordering = ['-so']
        unique_together = ['cach_lam', 'so']
        verbose_name = 'Phiên bản'
        verbose_name_plural = 'Lịch sử phiên bản'
