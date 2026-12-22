"""Test sắp xếp thứ tự thẻ trên trang Báo cáo (Admin kéo thả, mọi người thấy chung)."""
import json

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from .models import BaoCaoThuTu

URL = reverse('report_hub_sap_xep')


class SapXepBaoCaoTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser('ad', password='x')
        self.nv = User.objects.create_user('nv', password='x')

    def _gui(self, data):
        return self.client.post(URL, json.dumps(data), content_type='application/json')

    def test_admin_luu_va_moi_nguoi_thay_chung(self):
        self.client.force_login(self.admin)
        self.assertEqual(self._gui({'thu_tu': ['dien_luc_report', 'tiet_kiem_tra_lai']}).status_code, 200)
        self.client.force_login(self.nv)
        resp = self.client.get(reverse('report_hub'))
        self.assertEqual(resp.context['thu_tu'], ['dien_luc_report', 'tiet_kiem_tra_lai'])
        self.assertContains(resp, 'data-ma="dien_luc_report"')
        self.assertNotContains(resp, 'btnSapXep')  # nhân viên không có nút sắp xếp

    def test_luu_lai_thay_the_va_ve_mac_dinh(self):
        self.client.force_login(self.admin)
        self._gui({'thu_tu': ['a', 'b', 'c']})
        self._gui({'thu_tu': ['c', 'a']})
        self.assertEqual(list(BaoCaoThuTu.objects.values_list('ma', 'thu_tu')), [('c', 1), ('a', 2)])
        self._gui({'thu_tu': []})
        self.assertFalse(BaoCaoThuTu.objects.exists())
        self.assertContains(self.client.get(reverse('report_hub')), 'btnSapXep')

    def test_nhan_vien_khong_duoc_luu(self):
        self.client.force_login(self.nv)
        self.assertEqual(self._gui({'thu_tu': ['a']}).status_code, 403)
        self.assertFalse(BaoCaoThuTu.objects.exists())

    def test_du_lieu_sai_bi_tu_choi(self):
        self.client.force_login(self.admin)
        for sai in ({'thu_tu': 'a'}, {'thu_tu': ['a', 'a']}, {'thu_tu': [1]}, {'thu_tu': ['x' * 61]}, []):
            self.assertEqual(self._gui(sai).status_code, 400, sai)
        self.assertEqual(self.client.post(URL, 'khong phai json', content_type='application/json').status_code, 400)
