"""Nạp sẵn các từ đúng không cho AI sửa (tên riêng, địa danh). Dòng có Cách viết sai = Cách viết đúng."""
from django.db import migrations

GHI_CHU = 'Từ đúng — không sửa'
TU_DUNG = ['Giá Rai', 'Bạc Liêu', 'Agribank', 'Phong Thạnh']


def nap(apps, schema_editor):
    LoiChinhTa = apps.get_model('templates_app', 'LoiChinhTa')
    for tu in TU_DUNG:
        LoiChinhTa.objects.get_or_create(sai=tu.lower(), defaults={'dung': tu, 'ghi_chu': GHI_CHU})


def go(apps, schema_editor):
    LoiChinhTa = apps.get_model('templates_app', 'LoiChinhTa')
    LoiChinhTa.objects.filter(sai__in=[t.lower() for t in TU_DUNG], ghi_chu=GHI_CHU).delete()


class Migration(migrations.Migration):
    dependencies = [('templates_app', '0101_loi_chinh_ta_mac_dinh')]
    operations = [migrations.RunPython(nap, go)]
