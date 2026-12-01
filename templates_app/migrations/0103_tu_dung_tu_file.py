"""Nạp danh sách TỪ ĐÚNG (AI không gợi ý sửa) từ templates_app/data/tu_dien/tudung.txt — mỗi dòng một
từ/cụm từ. Đi theo gói cập nhật: máy LAN chạy cap_nhat.bat (migrate) là có. Bổ sung sau: sửa file rồi tạo
migration mới gọi lại hàm nap(), hoặc dùng Quản trị → Từ điển lỗi chính tả → "Nhập từ file .txt"."""
import re
import unicodedata
from pathlib import Path

from django.db import migrations

FILE = Path(__file__).resolve().parent.parent / 'data' / 'tu_dien' / 'tudung.txt'
GHI_CHU = 'Từ đúng — từ điển tudung.txt'


DAU_VIET = set('ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ')


def _bo_thanh(w):
    """Bỏ dấu thanh (giữ ă â ê ô ơ ư đ) — so sánh không phụ thuộc kiểu đặt dấu ủy/uỷ."""
    nfd = unicodedata.normalize('NFD', w)
    return unicodedata.normalize('NFC', ''.join(c for c in nfd if c not in '̣̀́̉̃'))


def la_tu_go_dinh(tu, core):
    """Chữ thường có dấu tiếng Việt nhưng không phải âm tiết → từ gõ dính / gõ sai (VD "lậpsổ", "giaođội")
    — không nhận làm từ đúng. core: tập âm tiết đã bỏ dấu thanh."""
    return tu == tu.lower() and any(set(w) & DAU_VIET and _bo_thanh(w) not in core
                                    for w in re.findall(r'[^\W\d_]+', tu))


def doc_file():
    core_file = FILE.parent / 'vbtm' / 'vi_core.dic'
    core = {_bo_thanh(d.strip().lower()) for d in core_file.read_text(encoding='utf-8-sig').splitlines()} \
        if core_file.exists() else set()
    out = []
    for dong in FILE.read_text(encoding='utf-8-sig').splitlines():
        tu = ' '.join(dong.split())
        if tu and not tu.startswith('#') and re.search(r'[^\W\d_]', tu) and len(tu) <= 100 \
                and not (core and la_tu_go_dinh(tu, core)):
            out.append(tu)
    return out


def nap(apps, schema_editor):
    LoiChinhTa = apps.get_model('templates_app', 'LoiChinhTa')
    co_san = set(LoiChinhTa.objects.values_list('sai', flat=True))
    moi = []
    for tu in doc_file():
        if tu.lower() not in co_san:  # không đè cặp lỗi / từ đã có
            co_san.add(tu.lower())
            moi.append(LoiChinhTa(sai=tu.lower(), dung=tu, ghi_chu=GHI_CHU))
    LoiChinhTa.objects.bulk_create(moi)


def go(apps, schema_editor):
    apps.get_model('templates_app', 'LoiChinhTa').objects.filter(ghi_chu=GHI_CHU).delete()


class Migration(migrations.Migration):
    dependencies = [('templates_app', '0102_tu_dung_mac_dinh')]
    operations = [migrations.RunPython(nap, go)]
