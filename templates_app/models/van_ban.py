from django.db import models


class LoiChinhTa(models.Model):
    """Từ điển lỗi chính tả hay gặp — dùng ở Tiện ích → Chuẩn hóa văn bản (gợi ý sửa, người dùng duyệt).
    Dòng có Cách viết sai = Cách viết đúng là TỪ ĐÚNG: AI không gợi ý sửa từ đó (tên riêng, địa danh…)."""
    sai = models.CharField(max_length=100, unique=True, verbose_name="Cách viết sai",
                           help_text="Không phân biệt hoa/thường, chỉ khớp nguyên từ. VD: tính dụng. "
                                     "Muốn AI không sửa một từ đúng (VD tên riêng): nhập giống ô Cách viết đúng.")
    dung = models.CharField(max_length=100, verbose_name="Cách viết đúng", help_text="VD: tín dụng")
    ghi_chu = models.CharField(max_length=255, blank=True, verbose_name="Ghi chú")
    chon_san = models.BooleanField(default=True, verbose_name="Tích sẵn",
                                   help_text="Gợi ý sửa được tích chọn sẵn. Bỏ tích với lỗi phụ thuộc ngữ cảnh.")
    kich_hoat = models.BooleanField(default=True, verbose_name="Đang dùng")
    ngay_tao = models.DateTimeField(auto_now_add=True, verbose_name="Ngày tạo")

    class Meta:
        verbose_name = "Lỗi chính tả hay gặp"
        verbose_name_plural = "Từ điển lỗi chính tả"
        ordering = ['sai']

    def save(self, *args, **kwargs):
        self.sai = ' '.join(self.sai.split()).lower()
        self.dung = ' '.join(self.dung.split())
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.sai} → {self.dung}'
