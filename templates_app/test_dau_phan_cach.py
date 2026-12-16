"""USE_THOUSAND_SEPARATOR biến số ≥ 1000 thành "1.000" — ID, năm trong form/JS/đường dẫn phải dùng |unlocalize."""
import re
from datetime import date
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.template import engines
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from messaging.models import Message
from payroll_statistics.models import BeneficiaryAccount, PayingUnit, Transaction
from tasks.models import Task

ID_THO = re.compile(r'\{\{ *(?!form\.)(?:\w+\.)+(?:id|pk|user_id) *\}\}')


class QuetTemplateTest(SimpleTestCase):
    def test_moi_id_deu_unlocalize(self):
        loi = []
        for f in Path(settings.BASE_DIR).glob('*/templates/**/*.html'):
            s = f.read_text(encoding='utf-8')
            # _bang_gn.html chỉ được include trong khối localize off của giao_nhan.html
            if 'venv' in f.parts or f.name == '_bang_gn.html' or '{% localize off %}' in s:
                continue
            loi += [f'{f.name}: {m}' for m in ID_THO.findall(s)]
            if 'unlocalize' in s:
                engines['django'].from_string(s)  # thiếu {% load l10n %} thì lỗi cú pháp
        self.assertEqual(loi, [])


class TrangThatTest(TestCase):
    def setUp(self):
        self.u = User.objects.create_superuser('sep', password='x')
        self.client.force_login(self.u)

    def _html(self, name, **params):
        resp = self.client.get(reverse(name), params)
        self.assertEqual(resp.status_code, 200)
        return resp.content.decode()

    def test_tin_nhan(self):
        Message.objects.create(pk=1234, sender=self.u, recipient=self.u, content='x')
        self.assertIn('data-id="1234"', self._html('messaging:inbox'))

    def test_cong_viec(self):
        Task.objects.create(pk=1234, title='x', created_by=self.u)
        html = self._html('tasks:list')
        self.assertIn('openEditModal(1234)', html)
        self.assertIn('confirmDelete(1234,', html)
        self.assertIn('data-task-id="1234"', html)

    def test_loc_nam_bang_luong(self):
        self.assertIn('value="2025"', self._html('salary:dashboard'))
        self.assertIn('value="2025" selected', self._html('salary:dashboard', filter_month='5', filter_year='2025'))

    def test_loc_nam_thong_ke_luong(self):
        dv = PayingUnit.objects.create(account_number='1', name='DV')
        nv = BeneficiaryAccount.objects.create(unit=dv, account_number='2')
        Transaction.objects.create(unit=dv, beneficiary=nv, amount=1, transaction_date=date(2025, 5, 1))
        self.assertIn('value="2025" selected', self._html('payroll_statistics:statistics', year='2025'))
