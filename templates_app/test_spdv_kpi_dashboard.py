"""Test số liệu và số lượt truy vấn của trang Thống kê chỉ tiêu SPDV."""
from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from .models import SPDVKpiRecord, SPDVKpiTarget, UserProfile


class SPDVDashboardTests(TestCase):
    def setUp(self):
        self.client.force_login(User.objects.create_superuser('ad', password='x'))
        self.a, self.b = self._gdv('a'), self._gdv('b')

    def _gdv(self, ten):
        u = User.objects.create_user(ten, password='x')
        UserProfile.objects.create(user=u, employee_code=ten, full_name=ten.upper(), branch='HOI_SO',
                                   department='KE_TOAN', job_function='GIAO_DICH_VIEN')
        return u

    def _so_lieu(self, **loc):
        ctx = self.client.get(reverse('spdv_kpi_dashboard'), loc).context
        phong = next(g for g in ctx['groups'] if g['gdv_rows'])
        lay = lambda m: (m['actual'], m['target'], m['remaining'])
        return ({r['user_id']: lay(r['metrics']['THE']) for r in phong['gdv_rows']}, lay(phong['totals_list'][0]))

    def test_thang_va_quy(self):
        for u, nam, thang, dat, giao in ((self.a, 2026, 1, 3, 10), (self.a, 2026, 2, 4, 10), (self.a, 2026, 4, 50, 50),
                                         (self.a, 2025, 1, 70, 70), (self.b, 2026, 3, 9, 5)):
            SPDVKpiRecord.objects.create(user=u, metric_type='THE', year=nam, month=thang, quantity=dat)
            SPDVKpiTarget.objects.create(user=u, metric_type='THE', year=nam, month=thang, target_quantity=giao)
        SPDVKpiRecord.objects.create(user=self.a, metric_type='OTT', year=2026, month=1, quantity=99)
        self.assertEqual(self._so_lieu(year=2026, month=1), ({self.a.pk: (3, 10, 7), self.b.pk: (0, 0, 0)}, (3, 10, 7)))
        self.assertEqual(self._so_lieu(year=2026, quarter=1), ({self.a.pk: (7, 20, 13), self.b.pk: (9, 5, 0)}, (16, 25, 9)))

    def test_them_nguoi_khong_them_truy_van(self):
        def dem():
            with CaptureQueriesContext(connection) as q:
                self.client.get(reverse('spdv_kpi_dashboard'), {'year': 2026, 'quarter': 1})
            return len(q)
        dem()
        truoc = dem()
        for i in range(10):
            self._gdv(f'x{i}')
        self.assertEqual(dem(), truoc)
        self.assertLess(truoc, 20)
