"""Nạp sẵn ~55 lỗi chính tả hay gặp trong văn bản ngân hàng/hành chính (sửa thêm ở Quản trị → Từ điển lỗi chính tả)."""
from django.db import migrations

GHI_CHU = 'Mặc định'
LOI_MAC_DINH = [
    # Tín dụng, ngân hàng
    ('tính dụng', 'tín dụng'), ('vai vốn', 'vay vốn'), ('giải ngâng', 'giải ngân'), ('tất toáng', 'tất toán'),
    ('lải suất', 'lãi suất'), ('lãi xuất', 'lãi suất'), ('ưu đải', 'ưu đãi'), ('tiếc kiệm', 'tiết kiệm'),
    ('chuyển khoảng', 'chuyển khoản'), ('tài khoảng', 'tài khoản'), ('thanh khoảng', 'thanh khoản'),
    ('đáo hạng', 'đáo hạn'), ('quá hạng', 'quá hạn'), ('gia hạng', 'gia hạn'), ('hạng mức', 'hạn mức'),
    ('bảo lảnh', 'bảo lãnh'), ('bảo đãm', 'bảo đảm'), ('tài sảng', 'tài sản'), ('thế chập', 'thế chấp'),
    ('ngân hàn', 'ngân hàng'), ('huy độn vốn', 'huy động vốn'), ('nợ sấu', 'nợ xấu'), ('chi nhán', 'chi nhánh'),
    ('giao dịc', 'giao dịch'), ('cân cước', 'căn cước'), ('đồng chẳn', 'đồng chẵn'), ('tổng cộn', 'tổng cộng'),
    ('tông cộng', 'tổng cộng'),
    # Hành chính, văn bản
    ('thẩm địng', 'thẩm định'), ('quyết địng', 'quyết định'), ('quy địng', 'quy định'), ('nghị địng', 'nghị định'),
    ('kính gữi', 'kính gửi'), ('nơi nhân:', 'nơi nhận:'), ('kế hoặch', 'kế hoạch'), ('triễn khai', 'triển khai'),
    ('tuyễn dụng', 'tuyển dụng'), ('trách nhiêm', 'trách nhiệm'), ('thủ tụt', 'thủ tục'), ('chấn chĩnh', 'chấn chỉnh'),
    # Nhầm s/x, ch/tr, d/r/gi
    ('sử lý', 'xử lý'), ('xử dụng', 'sử dụng'), ('bổ xung', 'bổ sung'), ('sát nhập', 'sáp nhập'),
    ('kiểm xoát', 'kiểm soát'), ('giám xát', 'giám sát'), ('dà soát', 'rà soát'), ('xuất xắc', 'xuất sắc'),
    ('suất trình', 'xuất trình'), ('sơ xuất', 'sơ suất'), ('xem sét', 'xem xét'), ('sắp sếp', 'sắp xếp'),
    ('chia xẻ', 'chia sẻ'), ('súc tiến', 'xúc tiến'), ('chương chình', 'chương trình'), ('chi ân', 'tri ân'),
    ('trân thành', 'chân thành'), ('chân trọng', 'trân trọng'), ('dàng buộc', 'ràng buộc'),
    ('dải quyết', 'giải quyết'), ('giữ liệu', 'dữ liệu'), ('dữ gìn', 'giữ gìn'), ('giành cho', 'dành cho'),
    # Dấu hỏi/ngã, vần
    ('tiếc lộ', 'tiết lộ'), ('vướn mắc', 'vướng mắc'), ('tích cưc', 'tích cực'),
]


def nap(apps, schema_editor):
    LoiChinhTa = apps.get_model('templates_app', 'LoiChinhTa')
    for sai, dung in LOI_MAC_DINH:
        LoiChinhTa.objects.get_or_create(sai=sai, defaults={'dung': dung, 'ghi_chu': GHI_CHU})


def go(apps, schema_editor):
    LoiChinhTa = apps.get_model('templates_app', 'LoiChinhTa')
    LoiChinhTa.objects.filter(sai__in=[s for s, _ in LOI_MAC_DINH], ghi_chu=GHI_CHU).delete()


class Migration(migrations.Migration):
    dependencies = [('templates_app', '0100_loi_chinh_ta')]
    operations = [migrations.RunPython(nap, go)]
