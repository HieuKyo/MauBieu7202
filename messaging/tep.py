"""File kèm tin nhắn (gửi từ Notes7202). Lưu ngoài MEDIA_ROOT, tải qua view có kiểm tra quyền, tự xóa sau NGAY_GIU ngày."""
import uuid
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.http import FileResponse
from django.utils import timezone

TEP_TOI_DA = 20 * 1024 * 1024
NGAY_GIU = 14
CHU_THAY_TEP = '[File] '        # nội dung của tin chỉ có file: "[File] tên file"
# Không có file chạy được và file Office có macro (.xlsm, .docm...). Khớp danh sách trong HeThong.cs của Notes7202
DUOI = {'.doc', '.docx', '.xls', '.xlsx', '.ppt', '.pptx', '.pdf', '.txt', '.csv', '.png', '.jpg', '.jpeg', '.bmp', '.zip', '.rar', '.7z'}


def kho_tep():
    return FileSystemStorage(location=Path(settings.BASE_DIR) / 'private_media' / 'tin_nhan_file')


def ten_sach(ten):
    """Bỏ đường dẫn, ký tự điều khiển (kể cả ký tự đảo chiều chữ dùng để giả đuôi file) và ký tự Windows không cho đặt tên."""
    ten = ten.replace('\\', '/').rsplit('/', 1)[-1]
    ten = ''.join(c for c in ten if c.isprintable() and c not in ':*?"<>|').strip(' .')
    p = Path(ten)
    return p.stem[:150] + p.suffix


def loi_tep(f, ten):
    """Câu báo lỗi, '' nếu nhận được file."""
    if Path(ten).suffix.lower() not in DUOI:
        return 'Không gửi được loại file này. Chỉ nhận Word, Excel, PowerPoint, PDF, TXT, CSV, hình và file nén (ZIP, RAR, 7z).'
    if f.size == 0:
        return 'File rỗng.'
    if f.size > TEP_TOI_DA:
        return 'File lớn hơn 20 MB.'
    data = f.read()
    f.seek(0)
    if data[:2] == b'MZ':
        return 'Đây là file chạy được đã đổi đuôi, không gửi được.'
    # Word, Excel, PowerPoint kiểu cũ không phân biệt có macro hay không qua đuôi file
    if data[:4] == b'\xd0\xcf\x11\xe0' and '_VBA_PROJECT'.encode('utf-16-le') in data:
        return 'File Office này có macro, không gửi được. Hãy lưu lại dạng .docx, .xlsx hoặc .pptx rồi gửi.'
    return ''


def ten_luu(ten):
    return uuid.uuid4().hex + Path(ten).suffix.lower()


def han_tep(msg):
    return msg.created_at + timedelta(days=NGAY_GIU)


def con_tep(msg):
    return bool(msg.file) and han_tep(msg) > timezone.now() and msg.file.storage.exists(msg.file.name)


def ghi_nhat_ky(user, msg, la_tai):
    from .models import NhatKyTep
    NhatKyTep.objects.create(user=user, tin_id=msg.pk, la_tai=la_tai, duoi=Path(msg.file_name).suffix.lower(), dung_luong=msg.file_size)


def tra_tep(user, msg):
    ghi_nhat_ky(user, msg, la_tai=True)
    return FileResponse(msg.file.open('rb'), as_attachment=True, filename=msg.file_name, content_type='application/octet-stream')


def xoa_qua_han():
    """Xóa file đã quá hạn, giữ lại tin nhắn và tên file."""
    from .models import Message
    for m in Message.objects.filter(created_at__lt=timezone.now() - timedelta(days=NGAY_GIU)).exclude(file=''):
        try:
            m.file.delete(save=False)
        except OSError:         # đang có người tải: lần sau xóa tiếp
            continue
        Message.objects.filter(pk=m.pk).update(file='')
