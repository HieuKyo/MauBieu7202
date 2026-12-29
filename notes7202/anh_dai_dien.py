"""Ảnh đại diện: nhận ảnh base64 từ Notes7202, cắt vuông ở giữa, lưu lại 2 cỡ JPEG (lưu mới nên bỏ hết EXIF, vị trí GPS)."""
import base64
import binascii
import io
import uuid

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

TOI_DA = 4 * 1024 * 1024
CO_LON, CO_NHO = 256, 64


def _jpeg(anh, co):
    b = io.BytesIO()
    anh.resize((co, co), Image.LANCZOS).save(b, 'JPEG', quality=88)
    return ContentFile(b.getvalue(), name=f'{uuid.uuid4().hex}_{co}.jpg')


def doc_anh_dai_dien(chuoi):
    """(ảnh 256 px, ảnh 64 px) dạng ContentFile; None nếu không phải ảnh PNG/JPEG hợp lệ."""
    try:
        data = base64.b64decode(chuoi, validate=True)
        if not data or len(data) > TOI_DA:
            return None
        with Image.open(io.BytesIO(data), formats=['PNG', 'JPEG']) as anh:
            anh = ImageOps.exif_transpose(anh)
            if anh.mode in ('RGBA', 'LA', 'P'):
                anh = anh.convert('RGBA')
                nen = Image.new('RGB', anh.size, 'white')
                nen.paste(anh, mask=anh.split()[3])
                anh = nen
            anh = ImageOps.fit(anh.convert('RGB'), (CO_LON, CO_LON), Image.LANCZOS)
    except (binascii.Error, ValueError, TypeError, OSError, SyntaxError, Image.DecompressionBombError):
        return None
    return _jpeg(anh, CO_LON), _jpeg(anh, CO_NHO)
