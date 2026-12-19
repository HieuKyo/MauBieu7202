"""Nạp từ điển chính tả từ dữ liệu VBTM (templates_app/data/tu_dien/vbtm/, xem README.md — đã được tác giả
cho phép): lỗi gõ + cụm từ hay nhầm → cặp lỗi; tên riêng, viết tắt, thuật ngữ nước ngoài → từ đúng.
Không đè mục đã có. Đi theo gói cập nhật: máy LAN chạy cap_nhat.bat (migrate) là có."""
import json
import re
from pathlib import Path

from django.db import migrations

THU_MUC = Path(__file__).resolve().parent.parent / 'data' / 'tu_dien' / 'vbtm'
GHI_CHU = 'VBTM'


def _dic(ten):
    out = []
    for dong in (THU_MUC / ten).read_text(encoding='utf-8-sig').splitlines():
        tu = ' '.join(dong.split())
        if tu and not tu.startswith('#') and re.search(r'[^\W\d_]', tu) and len(tu) <= 100:
            out.append(tu)
    return out


def doc_du_lieu():
    """→ list (sai, đúng, ghi chú, tích sẵn)."""
    out = []
    for sai, v in json.loads((THU_MUC / 'typo_map.json').read_text(encoding='utf-8-sig')).items():
        if v.get('category') == 'tone_placement' or not v.get('suggestions'):
            continue  # hoà/hòa đều đúng — đã có kiểm tra "thống nhất cách viết"
        goi_y = v['suggestions']
        out.append((sai, goi_y[0], f'{GHI_CHU}: lỗi gõ' + (f' (hoặc: {", ".join(goi_y[1:])})' if len(goi_y) > 1 else ''),
                    len(goi_y) == 1 and v.get('confidence', 1) >= 1))
    for sai, v in json.loads((THU_MUC / 'confusable_phrases.json').read_text(encoding='utf-8-sig')).items():
        if isinstance(v.get('replacement'), str) and v['replacement'].strip():
            mo_ta = ' '.join((v.get('description') or '').split())
            out.append((sai, v['replacement'].strip(), f'{GHI_CHU}: {mo_ta}'[:255], v.get('severity') == 'error'))
    for ten in ('vi_proper_names.dic', 'vi_abbreviations.dic', 'vi_foreign_terms.dic'):
        out += [(tu, tu, f'{GHI_CHU}: từ đúng ({ten})', True) for tu in _dic(ten)]
    return out


def nap(apps, schema_editor):
    LoiChinhTa = apps.get_model('templates_app', 'LoiChinhTa')
    co_san = set(LoiChinhTa.objects.values_list('sai', flat=True))
    moi = []
    for sai, dung, ghi_chu, chon in doc_du_lieu():
        k = ' '.join(sai.split()).lower()
        if k in co_san or len(k) > 100 or len(dung) > 100:
            continue
        co_san.add(k)
        moi.append(LoiChinhTa(sai=k, dung=' '.join(dung.split()), ghi_chu=ghi_chu, chon_san=chon))
    LoiChinhTa.objects.bulk_create(moi)


def go(apps, schema_editor):
    apps.get_model('templates_app', 'LoiChinhTa').objects.filter(ghi_chu__startswith=f'{GHI_CHU}:').delete()


class Migration(migrations.Migration):
    dependencies = [('templates_app', '0104_loi_chinh_ta_chon_san')]
    operations = [migrations.RunPython(nap, go)]
