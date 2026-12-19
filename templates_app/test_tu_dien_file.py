"""Migration 0103 nạp từ đúng từ templates_app/data/tu_dien/tudung.txt (đi theo gói cập nhật LAN)."""
import importlib

from django.apps import apps
from django.test import TestCase

from . import chinh_ta_service as ct
from .models import LoiChinhTa

mig = importlib.import_module('templates_app.migrations.0103_tu_dung_tu_file')


class TuDienFileTests(TestCase):
    def test_doc_file(self):
        tu = mig.doc_file()
        self.assertGreater(len(tu), 300)
        self.assertIn('Bình Chánh', tu)
        self.assertNotIn('“', tu)  # dòng không có chữ bị bỏ
        self.assertNotIn('lậpsổ', tu)  # từ gõ dính không nhận làm từ đúng
        self.assertIn('ủy', tu)

    def test_nap_khong_de_cap_loi_va_chay_lai_duoc(self):
        LoiChinhTa.objects.create(sai='an toàn', dung='an toàn x')  # đã có → không đè
        mig.nap(apps, None)
        n = LoiChinhTa.objects.count()
        mig.nap(apps, None)  # chạy lại không nhân đôi
        self.assertEqual(LoiChinhTa.objects.count(), n)
        self.assertEqual(LoiChinhTa.objects.get(sai='an toàn').dung, 'an toàn x')
        self.assertIn('bình chánh', ct.nap_tu_dien()['bo_qua_hoa'])
        mig.go(apps, None)
        self.assertFalse(LoiChinhTa.objects.filter(ghi_chu=mig.GHI_CHU).exists())


class TuDienVbtmTests(TestCase):
    def test_nap_du_lieu_vbtm(self):
        m = importlib.import_module('templates_app.migrations.0105_tu_dien_vbtm')
        ds = m.doc_du_lieu()
        self.assertGreater(len(ds), 1500)
        cap = {s: (d, c) for s, d, _, c in ds}
        self.assertEqual(cap['tỏ chức'], ('tổ chức', True))   # severity error → tích sẵn
        self.assertNotIn('hoà', cap)                          # bỏ nhóm vị trí dấu thanh
        self.assertFalse(cap['thưc'][1])                      # nhiều gợi ý → không tích sẵn
        m.nap(apps, None)
        td = ct.nap_tu_dien()
        g = ct.goi_y(['Ban tỏ chức hội nghị và ủy nhân dân xã.'], dung_ai=False, tu_dien=td)[0]
        self.assertEqual([x['moi'] for x in g], ['tổ chức', 'ủy ban nhân dân'])
        self.assertIn('an giang', td['bo_qua_hoa'])
        self.assertNotIn('giang', td['bo_qua'])
        m.go(apps, None)
        self.assertFalse(LoiChinhTa.objects.filter(ghi_chu__startswith='VBTM:').exists())


class CumTuDungTests(TestCase):
    def test_so_khop_nguyen_cum(self):
        LoiChinhTa.objects.create(sai='chi ủy', dung='chi ủy')
        LoiChinhTa.objects.create(sai='bạc liêu', dung='Bạc Liêu')
        td = ct.nap_tu_dien()
        self.assertEqual(ct.vung_bo_qua('theo chi tiêu giao', td), [])          # "chi" lẻ vẫn được AI sửa
        self.assertEqual(ct.vung_bo_qua('Họp chi ủy tháng 11', td), [(4, 10)])
        self.assertEqual(ct.vung_bo_qua('ăn bạc liêu', td), [])                 # tên riêng chỉ khi viết hoa
        self.assertEqual(ct.vung_bo_qua('tỉnh BẠC LIÊU', td), [(5, 13)])
        g = ct._goi_y_ai(0, 'Họp chi ủy tháng 11', 'Họp chỉ ủy tháng 11', vung=ct.vung_bo_qua('Họp chi ủy tháng 11', td))
        self.assertEqual(g, [])
