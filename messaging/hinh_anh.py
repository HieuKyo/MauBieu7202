"""Hình ảnh kèm tin nhắn (gửi từ Notes7202). Lưu ngoài MEDIA_ROOT, chỉ xem được qua view có kiểm tra quyền."""
import base64
import binascii
import io
import uuid
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage
from django.http import FileResponse
from PIL import Image

ANH_TOI_DA = 4 * 1024 * 1024        # byte; ứng dụng đã thu nhỏ trước khi gửi
CHU_THAY_ANH = '[Hình ảnh]'         # nội dung của tin chỉ có hình
DUOI = {'PNG': 'png', 'JPEG': 'jpg'}


def kho_anh():
    return FileSystemStorage(location=Path(settings.BASE_DIR) / 'private_media' / 'tin_nhan')


def doc_anh(chuoi):
    """Chuỗi base64 -> ContentFile có tên ngẫu nhiên; None nếu không phải ảnh PNG/JPEG hợp lệ."""
    try:
        data = base64.b64decode(chuoi, validate=True)
        if len(data) > ANH_TOI_DA:
            return None
        with Image.open(io.BytesIO(data), formats=list(DUOI)) as anh:
            duoi = DUOI[anh.format]
            anh.verify()
    except (binascii.Error, ValueError, TypeError, OSError, SyntaxError, Image.DecompressionBombError):
        return None
    return ContentFile(data, name=f'{uuid.uuid4().hex}.{duoi}')


def tra_anh(msg):
    return FileResponse(msg.image.open('rb'), content_type='image/png' if msg.image.name.endswith('.png') else 'image/jpeg',
                        headers={'Cache-Control': 'private, max-age=86400'})
