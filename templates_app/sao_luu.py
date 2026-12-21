"""
Tự sao lưu database mỗi ngày, chạy ngầm trong server (run_waitress.py).

- Mỗi ngày một file sao_luu/db_<năm-tháng-ngày>.zip, giữ GIU_BAN bản mới nhất.
- .env có SAO_LUU_THU_MUC_2 (ổ khác, USB) thì chép thêm một bản sang đó.
- Không dùng thư mục backups/: cap_nhat.bat tự dọn thư mục đó.
- Database chứa dữ liệu khách hàng: thư mục này không vào git và không vào gói cập nhật.
"""
import logging
import os
import shutil
import sqlite3
import threading
import time
import zipfile
from contextlib import closing
from datetime import date
from pathlib import Path

from django.conf import settings

logger = logging.getLogger(__name__)

THU_MUC = settings.BASE_DIR / 'sao_luu'
GIU_BAN = 14
MAU_TEN = 'db_????-??-??.zip'
KIEM_TRA_MOI = 30 * 60  # giây; lần trước lỗi thì lần kiểm tra sau làm lại


def _don_ban_cu(thu_muc):
    for f in sorted(thu_muc.glob(MAU_TEN))[:-GIU_BAN]:
        f.unlink()


def _tao_ban(db, dich):
    """Chép database lúc server vẫn chạy, kiểm tra bản chép rồi mới nén. Xong hẳn mới có file đích."""
    tam_db, tam_zip = dich.with_suffix('.sqlite3.tam'), dich.with_suffix('.zip.tam')
    try:
        with closing(sqlite3.connect(db, timeout=60)) as nguon, closing(sqlite3.connect(tam_db)) as ban:
            nguon.backup(ban)
            ban.execute('PRAGMA journal_mode=DELETE')  # gộp thành một file, không kèm -wal
            ket_qua = ban.execute('PRAGMA quick_check').fetchone()[0]
        if ket_qua != 'ok':
            raise RuntimeError(f'Bản sao lưu không đạt kiểm tra: {ket_qua}')
        with zipfile.ZipFile(tam_zip, 'w', zipfile.ZIP_DEFLATED, compresslevel=1) as z:
            z.write(tam_db, 'db.sqlite3')
        os.replace(tam_zip, dich)
    finally:
        tam_db.unlink(missing_ok=True)
        tam_zip.unlink(missing_ok=True)


def sao_luu_hom_nay():
    """Tạo bản của hôm nay nếu chưa có, rồi chép sang thư mục thứ hai nếu có cấu hình."""
    THU_MUC.mkdir(exist_ok=True)
    dich = THU_MUC / f'db_{date.today():%Y-%m-%d}.zip'
    if not dich.exists():
        _tao_ban(settings.DATABASES['default']['NAME'], dich)
        _don_ban_cu(THU_MUC)
        logger.info('Đã sao lưu database: %s (%.0f MB)', dich, dich.stat().st_size / 1e6)

    if settings.SAO_LUU_THU_MUC_2:
        thu_muc_2 = Path(settings.SAO_LUU_THU_MUC_2)
        dich_2 = thu_muc_2 / dich.name
        if not dich_2.exists():
            thu_muc_2.mkdir(parents=True, exist_ok=True)
            tam = dich_2.with_suffix('.zip.tam')
            shutil.copyfile(dich, tam)
            os.replace(tam, dich_2)
            _don_ban_cu(thu_muc_2)
            logger.info('Đã chép bản sao lưu sang %s', dich_2)


def _vong_lap():
    while True:
        time.sleep(60)  # để server khởi động xong đã
        try:
            sao_luu_hom_nay()
        except Exception:
            logger.exception('Sao lưu database bị lỗi, sẽ thử lại sau %d phút', KIEM_TRA_MOI // 60)
        time.sleep(KIEM_TRA_MOI)


def chay_ngam():
    """Bật luồng sao lưu. Trả về tên bản mới nhất đang có (None nếu chưa có) để in lúc khởi động."""
    threading.Thread(target=_vong_lap, name='sao-luu', daemon=True).start()
    return max((f.name for f in THU_MUC.glob(MAU_TEN)), default=None)
