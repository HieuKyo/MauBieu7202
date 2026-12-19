"""Đọc chữ trong ảnh các bước (Tesseract, chạy nền) để tìm kiếm được cả chữ trong ảnh.

Máy chủ chưa cài Tesseract thì bỏ qua lặng lẽ — chỉ mất phần tìm chữ trong ảnh.
Tắt hẳn bằng settings.SO_TAY_OCR = False.
"""
import logging
import threading

from django.conf import settings
from django.db import close_old_connections, connection

logger = logging.getLogger(__name__)


def doc_chu_anh_nen(ids_anh):
    if not ids_anh or not getattr(settings, 'SO_TAY_OCR', True):
        return
    threading.Thread(target=doc_chu_anh, args=(list(ids_anh),), daemon=True).start()


def doc_chu_anh(ids_anh):
    from templates_app.ocr_service import _ocr_image_file
    from .models import HinhAnhBuoc

    close_old_connections()
    try:
        cach_lam_can_cap_nhat = {}
        for hinh in HinhAnhBuoc.objects.filter(pk__in=ids_anh).select_related('buoc__cach_lam'):
            try:
                chu = _ocr_image_file(hinh.anh.path)
            except Exception as e:  # chưa cài Tesseract, ảnh lỗi...
                logger.info('Sổ tay: không đọc được chữ ảnh %s: %s', hinh.pk, e)
                continue
            if chu:
                HinhAnhBuoc.objects.filter(pk=hinh.pk).update(chu_ocr=chu[:20000])
                cach_lam_can_cap_nhat[hinh.buoc.cach_lam_id] = hinh.buoc.cach_lam
        for cach_lam in cach_lam_can_cap_nhat.values():
            cach_lam.cap_nhat_tim_kiem()
    finally:
        connection.close()
