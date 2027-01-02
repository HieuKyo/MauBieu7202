"""
Model cho các báo cáo: theo dõi bì thư, cấu hình báo cáo, lịch sử đóng/mở TK, giao dịch nộp/rút ATM.
"""
from django.db import models
from django.contrib.auth.models import User


# ===== REPORT MODELS =====

class MailEnvelopeTracking(models.Model):
    """Model để theo dõi việc nhận bì thư"""
    envelope_code = models.CharField(max_length=50, verbose_name="Mã bì thư", unique=True)
    receive_date = models.DateField(verbose_name="Ngày nhận")
    receiver = models.CharField(max_length=200, verbose_name="Người nhận")
    # Tự điền khi quét QR bì thư (vd. EMBDB05117202200), GDV sửa được nếu bì thư khác cú pháp
    CARD_TYPES = [
        ('DB', 'Thẻ Visa'),
        ('ND', 'Thẻ ghi nợ nội địa'),
        ('PHL', 'Phát hành lại khác chi nhánh'),
        ('SMF', 'Phát hành từ Smartform'),
        ('EMB', 'Phát hành trên Emobile'),
    ]
    card_type = models.CharField(max_length=10, choices=CARD_TYPES, blank=True, verbose_name="Loại thẻ")
    issue_date = models.DateField(null=True, blank=True, verbose_name="Ngày phát hành")
    branch_code = models.CharField(max_length=10, blank=True, verbose_name="Chi nhánh gốc")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Ngày tạo record")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Ngày cập nhật")

    class Meta:
        verbose_name = "Bì thư"
        verbose_name_plural = "Quản lý Bì thư"
        ordering = ['-receive_date', '-created_at']

    def __str__(self):
        return f"{self.envelope_code} - {self.receive_date}"


class ReportConfiguration(models.Model):
    """Cấu hình cho các loại báo cáo"""
    REPORT_TYPES = [
        ('lai_ton_dong', 'Báo cáo Lãi tồn đọng'),
        ('phat_hanh_the', 'Báo cáo Phát hành thẻ'),
        ('luong', 'Chuyển đổi file Lương'),
    ]

    report_type = models.CharField(max_length=50, choices=REPORT_TYPES, unique=True, verbose_name="Loại báo cáo")
    config_data = models.JSONField(default=dict, verbose_name="Dữ liệu cấu hình")
    is_active = models.BooleanField(default=True, verbose_name="Kích hoạt")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Ngày tạo")
    updated_at = models.DateTimeField(auto_now=True, verbose_name="Ngày cập nhật")

    class Meta:
        verbose_name = "Cấu hình báo cáo"
        verbose_name_plural = "Cấu hình báo cáo"

    def __str__(self):
        return self.get_report_type_display()


# ===== DONG/MO TAI KHOAN HISTORY =====

class DongMoTaiKhoanHistory(models.Model):
    """Lưu lịch sử thống kê Đóng/Mở tài khoản theo từng kỳ"""
    report_month = models.DateField(verbose_name="Kỳ báo cáo")  # Ngày đầu tháng
    tong_mo = models.IntegerField(default=0, verbose_name="Tổng mở TK")
    ca_nhan_count = models.IntegerField(default=0, verbose_name="Cá nhân")
    to_chuc_count = models.IntegerField(default=0, verbose_name="Tổ chức")
    the_mien_phi_count = models.IntegerField(default=0, verbose_name="Thẻ miễn phí")
    hssv_count = models.IntegerField(default=0, verbose_name="HSSV")
    dong_tk_count = models.IntegerField(default=0, verbose_name="Đóng TK")
    dong_he_thong_count = models.IntegerField(default=0, verbose_name="Hệ thống tự đóng")
    dong_tai_quay_count = models.IntegerField(default=0, verbose_name="Đóng tại quầy")
    # Phân loại đóng TK theo loại khách hàng
    dong_ca_nhan_count = models.IntegerField(default=0, verbose_name="Đóng TK - Cá nhân")
    dong_ca_nhan_tu_dong = models.IntegerField(default=0, verbose_name="Đóng TK - Cá nhân tự động")
    dong_ca_nhan_tai_quay = models.IntegerField(default=0, verbose_name="Đóng TK - Cá nhân tại quầy")
    dong_to_chuc_count = models.IntegerField(default=0, verbose_name="Đóng TK - Tổ chức")
    dong_to_chuc_tu_dong = models.IntegerField(default=0, verbose_name="Đóng TK - Tổ chức tự động")
    dong_to_chuc_tai_quay = models.IntegerField(default=0, verbose_name="Đóng TK - Tổ chức tại quầy")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Lịch sử Đóng/Mở tài khoản"
        verbose_name_plural = "Lịch sử Đóng/Mở tài khoản"
        ordering = ['-report_month']
        unique_together = ['report_month']

    def __str__(self):
        return f"ĐMTK {self.report_month.strftime('%m/%Y')}"


# ===== ATM TRANSACTION REPORT MODELS =====

class ATMReportUpload(models.Model):
    """Model để theo dõi các file báo cáo ATM đã upload"""
    file_name = models.CharField(max_length=255, verbose_name="Tên file")
    report_period = models.DateField(verbose_name="Kỳ báo cáo")
    upload_date = models.DateTimeField(auto_now_add=True, verbose_name="Ngày upload")
    uploaded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="Người upload")
    record_count = models.IntegerField(default=0, verbose_name="Số lượng bản ghi")

    class Meta:
        verbose_name = "File báo cáo ATM"
        verbose_name_plural = "Lịch sử upload báo cáo ATM"
        ordering = ['-report_period', '-upload_date']
        unique_together = ['report_period']

    def __str__(self):
        return f"{self.file_name} - {self.report_period.strftime('%m/%Y')}"


class ATMTransactionReport(models.Model):
    """Model lưu trữ dữ liệu báo cáo giao dịch ATM"""
    upload = models.ForeignKey(ATMReportUpload, on_delete=models.CASCADE, related_name='transactions', verbose_name="File upload")
    branch_code = models.CharField(max_length=50, verbose_name="Mã chi nhánh", db_index=True)
    atm_no = models.CharField(max_length=50, verbose_name="Số hiệu ATM", db_index=True)
    tx_code = models.CharField(max_length=50, verbose_name="Mã giao dịch")
    tx_count = models.IntegerField(default=0, verbose_name="Số lượng giao dịch")
    tx_amount = models.DecimalField(max_digits=20, decimal_places=2, default=0, verbose_name="Số tiền giao dịch")
    tx_fee = models.DecimalField(max_digits=20, decimal_places=2, default=0, verbose_name="Phí giao dịch")
    vatamt = models.DecimalField(max_digits=20, decimal_places=2, default=0, verbose_name="VAT")
    report_period = models.DateField(verbose_name="Kỳ báo cáo", db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Ngày tạo")

    class Meta:
        verbose_name = "Giao dịch ATM"
        verbose_name_plural = "Báo cáo giao dịch ATM"
        ordering = ['-report_period', 'atm_no']
        indexes = [
            models.Index(fields=['report_period', 'atm_no']),
            models.Index(fields=['report_period', 'branch_code']),
        ]

    def __str__(self):
        return f"ATM {self.atm_no} - {self.report_period.strftime('%m/%Y')}"


class BaoCaoThuTu(models.Model):
    """Thứ tự các thẻ trên trang Báo cáo, Admin kéo thả để sắp. Báo cáo chưa có ở đây thì đứng cuối."""
    ma = models.CharField(max_length=60, unique=True, verbose_name="Mã báo cáo")
    thu_tu = models.PositiveIntegerField(verbose_name="Thứ tự")

    class Meta:
        ordering = ['thu_tu']
        verbose_name = "Thứ tự báo cáo"
        verbose_name_plural = "Thứ tự báo cáo"

    def __str__(self):
        return f'{self.thu_tu}. {self.ma}'


# ===== KỲ BÁO CÁO (lưu số liệu theo tháng, chốt/khóa) =====

class BaoCaoKy(models.Model):
    """Số liệu một báo cáo trong một tháng. Mỗi báo cáo mỗi tháng một bản ghi.

    Tồn quỹ ATM, Tiền mặt BQ: số liệu nằm trong so_lieu (lưu từ trình duyệt).
    Thu hộ, Tiết kiệm trả lãi: so_lieu = {'ket_qua': kết quả trong phiên làm việc, 'ngay_so_lieu': ...} (chỉ số tổng hợp).
    Lãi tồn đọng, Lãi dự thu 6 tháng: so_lieu = {'ngay_bao_cao', 'nhom': [Cộng KHCN, Cộng KHDN, Cộng]} lưu khi tạo Excel.
    Quyết toán Mẫu 30, 31: tiến trình đang nhập, xem report_quyet_toan_luu.
    Mẫu 1A Thiện Tính: số liệu các file import, có tên khách hàng, xem report_mau_1a.
    Báo cáo tháng: số tổng hợp của 7 mẫu gửi hằng tháng và Hộ kinh doanh, xem bao_cao_thang_mau.
    Tổng kết năm: một bản mỗi năm, nằm ở kỳ tháng 12, xem report_tong_ket_nam.
    Mở tài khoản, Nộp/rút ATM: số liệu ở bảng riêng của báo cáo đó, bản ghi ở đây chỉ để chốt/khóa kỳ.
    Đã chốt thì không lưu đè/xóa số liệu kỳ đó cho tới khi mở khóa.
    """
    LOAI_CHOICES = [
        ('ton_quy_atm', 'Tồn quỹ bình quân ATM'),
        ('tien_mat_bq', 'Tiền mặt bình quân tại quỹ'),
        ('mo_tai_khoan', 'Mở tài khoản'),
        ('nop_rut_atm', 'Nộp/rút ATM'),
        ('thu_ho', 'Thu hộ học phí và điện lực'),
        ('tiet_kiem_tra_lai', 'KH Tiết kiệm trả lãi qua TKTGTT'),
        ('lai_ton_dong', 'Lãi tồn đọng (GLST07)'),
        ('lai_du_thu_6_thang', 'Lãi dự thu trên 6 tháng (GLST80)'),
        ('qt_mau_30', 'Quyết toán - Mẫu 30/QT'),
        ('qt_mau_31', 'Quyết toán - Mẫu 31/QT'),
        ('mau_1a_thien_tinh', 'Mẫu 1A Thiện Tính'),
        ('bao_cao_thang', 'Báo cáo tháng'),
        ('tong_ket_nam', 'Báo cáo tổng kết năm'),
    ]
    loai = models.CharField(max_length=30, choices=LOAI_CHOICES, verbose_name="Báo cáo")
    ky = models.DateField(verbose_name="Kỳ (ngày đầu tháng)")
    so_lieu = models.JSONField(default=dict, blank=True, verbose_name="Số liệu")
    da_chot = models.BooleanField(default=False, verbose_name="Đã chốt")
    nguoi_lap = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                  related_name='bao_cao_ky_lap', verbose_name="Người lập")
    ngay_lap = models.DateTimeField(null=True, blank=True, verbose_name="Thời điểm lưu")
    nguoi_chot = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True,
                                   related_name='bao_cao_ky_chot', verbose_name="Người chốt")
    ngay_chot = models.DateTimeField(null=True, blank=True, verbose_name="Thời điểm chốt")

    class Meta:
        verbose_name = "Kỳ báo cáo"
        verbose_name_plural = "Kỳ báo cáo"
        ordering = ['-ky', 'loai']
        unique_together = ['loai', 'ky']

    def __str__(self):
        return f"{self.get_loai_display()} {self.ky.strftime('%m/%Y')}"


class BaoCaoKyLichSu(models.Model):
    """Nhật ký lưu/chốt/mở khóa một kỳ báo cáo; lần lưu giữ lại số liệu lúc đó."""
    HANH_DONG_CHOICES = [('luu', 'Lưu'), ('chot', 'Chốt'), ('mo_khoa', 'Mở khóa')]
    bao_cao_ky = models.ForeignKey(BaoCaoKy, on_delete=models.CASCADE, related_name='lich_su', verbose_name="Kỳ báo cáo")
    hanh_dong = models.CharField(max_length=10, choices=HANH_DONG_CHOICES, verbose_name="Hành động")
    nguoi = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, verbose_name="Người thực hiện")
    thoi_diem = models.DateTimeField(auto_now_add=True, verbose_name="Thời điểm")
    so_lieu = models.JSONField(default=dict, blank=True, verbose_name="Số liệu lúc lưu")

    class Meta:
        verbose_name = "Lịch sử kỳ báo cáo"
        verbose_name_plural = "Lịch sử kỳ báo cáo"
        ordering = ['-thoi_diem']

    def __str__(self):
        return f"{self.bao_cao_ky} - {self.get_hanh_dong_display()}"
