from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.files.storage import FileSystemStorage
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver

from tasks.phong import ALL, BAN_GIAM_DOC, phong_cua, ten_phong


def kho_ban_ung_dung():
    return FileSystemStorage(location=Path(settings.BASE_DIR) / 'private_media' / 'notes7202')


class DesktopToken(models.Model):
    """Một máy đã đăng nhập Notes7202. Chỉ lưu băm của mã truy cập, không lưu mã gốc."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='desktop_tokens', verbose_name='Tài khoản')
    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    # Đổi mật khẩu thì giá trị này khác đi và mã truy cập cũ hết hiệu lực
    auth_hash = models.CharField(max_length=128, editable=False)
    machine = models.CharField('Tên máy', max_length=100, blank=True)
    ip = models.GenericIPAddressField('IP lúc đăng nhập', null=True)
    created_at = models.DateTimeField('Đăng nhập lúc', auto_now_add=True)
    last_used = models.DateTimeField('Dùng lần cuối')
    version = models.CharField('Phiên bản', max_length=20, blank=True)

    class Meta:
        verbose_name = 'Máy dùng Notes7202'
        verbose_name_plural = 'Các máy dùng Notes7202'
        ordering = ['-last_used']

    def __str__(self):
        return f'{self.user} - {self.machine}'


class DaNhanTin(models.Model):
    """Máy của user đã tải về mọi tin có id <= tin_cuoi (cho trạng thái "Đã nhận"). Có dòng ở đây = đã từng đăng nhập Notes7202."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='+')
    tin_cuoi = models.PositiveIntegerField()


class IpBiTuChoi(models.Model):
    """Lần gần nhất một người đăng nhập đúng mật khẩu nhưng IP không khớp hồ sơ."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='+')
    ip = models.GenericIPAddressField()
    machine = models.CharField(max_length=100, blank=True)
    luc = models.DateTimeField()


class ThongBao(models.Model):
    """Thông báo quan trọng: hiện giữa màn hình mọi máy trong phạm vi, phải bấm "Đã đọc"."""
    title = models.CharField('Tiêu đề', max_length=200)
    content = models.TextField('Nội dung', max_length=5000)
    room = models.CharField('Gửi tới', max_length=50, default=ALL)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField('Đang hiện', default=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return self.title

    @property
    def ten_phong(self):
        return ten_phong(self.room)

    def danh_cho(self, user):
        # Khách không có phòng, cũng không nhận thông báo toàn chi nhánh
        return user.pk != self.created_by_id and not hasattr(user, 'khach') and self.room in (ALL, phong_cua(user))


class ThongBaoDaDoc(models.Model):
    thong_bao = models.ForeignKey(ThongBao, on_delete=models.CASCADE, related_name='da_doc')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['thong_bao', 'user']


class BanUngDung(models.Model):
    """Gói cập nhật Notes7202 đã ký số (tạo bằng dong_goi.bat trên máy phát triển)."""
    version = models.CharField('Phiên bản', max_length=20, unique=True)
    file = models.FileField(storage=kho_ban_ung_dung, upload_to='ban/')
    notes = models.TextField('Có gì mới', blank=True, max_length=1000)
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='+')
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField('Đang phát hành', default=True)

    @property
    def so(self):
        return tuple(int(x) for x in self.version.split('.'))

    @classmethod
    def moi_nhat(cls):
        return max(cls.objects.filter(is_active=True), key=lambda b: b.so, default=None)


class PhienTuXa(models.Model):
    """Nhật ký hỗ trợ từ xa (man_hinh_xa.py). Không lưu hình hay thao tác."""
    admin = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='+')
    user = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='+')
    may = models.CharField(max_length=100, blank=True)
    ip = models.GenericIPAddressField(null=True)
    ly_do = models.CharField(max_length=200)
    yeu_cau = models.DateTimeField(auto_now_add=True)
    bat_dau = models.DateTimeField(null=True)       # rỗng = chưa kết nối được (từ chối, không trả lời)
    ket_thuc = models.DateTimeField(null=True)
    ket_qua = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ['-pk']

    @property
    def so_phut(self):
        return max(1, round((self.ket_thuc - self.bat_dau).total_seconds() / 60)) if self.bat_dau and self.ket_thuc else None


class CaiDatChung(models.Model):
    """Luôn chỉ có một dòng (pk=1)."""
    mien_kiem_tra_ip = models.CharField(max_length=200, blank=True)     # mã chi nhánh, cách nhau dấu phẩy
    moi_nguoi_gui_toan_chi_nhanh = models.BooleanField(default=True)
    cho_gui_file = models.BooleanField(default=True)
    cho_tu_xa = models.BooleanField(default=True)       # Admin hỗ trợ từ xa

    @classmethod
    def lay(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    @property
    def ds_mien_ip(self):
        return [m for m in self.mien_kiem_tra_ip.split(',') if m]


def duoc_gui_toan_chi_nhanh(user):
    """Khi admin tắt thì chỉ còn superuser và Ban Giám đốc Hội sở gửi được."""
    return user.is_superuser or phong_cua(user) == BAN_GIAM_DOC or CaiDatChung.lay().moi_nguoi_gui_toan_chi_nhanh

def kho_anh_dai_dien():
    return FileSystemStorage(location=Path(settings.BASE_DIR) / 'private_media' / 'anh_dai_dien')


class TaiKhoanKhach(models.Model):
    """
    Nhân viên chi nhánh khác tự đăng ký trên Notes7202, Admin duyệt mới dùng được.
    Không có hồ sơ trong Quản lý Nhân viên, không vào được trang web, không bị kiểm tra IP.
    Chờ duyệt và Đã khóa thì User.is_active = False.
    """
    CHO, DUYET, KHOA = 'cho', 'duyet', 'khoa'
    TRANG_THAI = [(CHO, 'Chờ duyệt'), (DUYET, 'Đang dùng'), (KHOA, 'Đã khóa')]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='khach')
    ho_ten = models.CharField('Họ và tên', max_length=100)
    don_vi = models.CharField('Chi nhánh / đơn vị', max_length=100)
    chuc_vu = models.CharField('Chức vụ', max_length=60, blank=True)
    dien_thoai = models.CharField('Số điện thoại', max_length=15)
    trang_thai = models.CharField(max_length=10, choices=TRANG_THAI, default=CHO)
    dong_y_luc = models.DateTimeField('Đồng ý cho lưu thông tin lúc')
    tao_luc = models.DateTimeField('Đăng ký lúc', auto_now_add=True)
    ip = models.GenericIPAddressField('IP lúc đăng ký', null=True)
    may = models.CharField('Máy đăng ký', max_length=100, blank=True)
    xu_ly_boi = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='+')
    xu_ly_luc = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-tao_luc']

    def __str__(self):
        return f'{self.ho_ten} ({self.don_vi})'


class AnhDaiDien(models.Model):
    """Ảnh vuông người dùng tự đặt trên Notes7202, máy chủ lưu lại 2 cỡ (đã bỏ EXIF)."""
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='anh_dai_dien')
    lon = models.ImageField(storage=kho_anh_dai_dien, upload_to='')
    nho = models.ImageField(storage=kho_anh_dai_dien, upload_to='')
    luc = models.DateTimeField(auto_now=True)

    @property
    def phien_ban(self):
        return int(self.luc.timestamp())

    def xoa_tep(self):
        for f in (self.lon, self.nho):
            if f:
                try:
                    f.delete(save=False)
                except OSError:
                    pass


@receiver(post_delete, sender=AnhDaiDien)
def _xoa_tep_anh(sender, instance, **kwargs):
    instance.xoa_tep()
