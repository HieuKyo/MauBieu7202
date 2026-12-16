from datetime import date, timedelta
from io import BytesIO

import pandas as pd
from django.contrib.auth.models import User
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from .models import BranchChange, UserProfile


def _xlsx(rows, name):
    buf = BytesIO()
    pd.DataFrame(rows).to_excel(buf, index=False)
    return SimpleUploadedFile(name, buf.getvalue())


def _csp(name, account, user):
    return {'CUSTVIENAME': name, 'ACCOUNT': account, 'CARDTYPE': 'PSuccess', 'CUSER': user,
            'CDATE': '05/12/2026', 'FEEISSUECARD': 0, 'IS_DEBIT': ''}


def _visa(name, account, user):
    return {'custnm': name, 'acctseq': account, 'cdtpcdnm': 'Visa', 'dlvryusrid': user, 'dlvrydt': '06/12/2026'}


class PhatHanhTheTheoHoSoTests(TestCase):
    def setUp(self):
        self._profile('moi', 'HOI_SO', '7202cmoi', 'GRAMOI')
        # Danh sách cũ xếp user này ở Phường 1, hồ sơ đã chuyển sang Láng Tròn
        self._profile('chuyen', 'PGD_LANG_TRON', '7202cthuclt', 'GRALTHUC')
        self.client.force_login(User.objects.create_user('xem'))

    def _profile(self, username, branch, csp, ipcas):
        UserProfile.objects.update_or_create(user=User.objects.create_user(username), defaults={
            'employee_code': username, 'full_name': username, 'branch': branch, 'csp_cuser': csp, 'ipcas_user': ipcas})

    def _report(self):
        response = self.client.post(reverse('process_phat_hanh_the_thang'), {
            'thang': '2026-12',
            'data_file': _xlsx([
                _csp('CSP moi', '1', '7202CMOI'), _csp('CSP chuyen', '2', '7202cthuclt'),
                _csp('CSP cu', '3', '7202CTHAOTLT'), _csp('CSP la', '4', '7202ckhac')], 'csp.xlsx'),
            'visa_file': _xlsx([_visa('Visa moi', '5', 'GRAMOI')], 'visa.xlsx'),
            'dpda19_file': _xlsx([{
                'idxacno': '6', 'custnm': 'TK moi', 'opndt': '07/12/2026', 'locdpnm': 'TKTT',
                'tellernm': 'GRAMOI', 'clsdt': ''}], 'dpda19.xlsx'),
        })
        self.assertIn('spreadsheetml', response['Content-Type'])
        book = load_workbook(BytesIO(response.content))
        return {ws.title: [[c.value for c in row] for row in ws.iter_rows(min_row=5)] for ws in book}

    def test_unit_follows_profile(self):
        sheets = self._report()
        names = {title: {row[0] for row in rows} for title, rows in sheets.items()}
        self.assertEqual(names['Hội Sở'], {'CSP moi', 'Visa moi', 'TK moi'})
        self.assertEqual(names['PGD Láng Tròn'], {'CSP chuyen'})
        self.assertEqual(names['PGD Phường 1'], {'CSP cu'})
        self.assertEqual({row[0]: row[5] for row in sheets['Thẻ miễn phí']}, {
            'CSP moi': 'Hội Sở', 'CSP chuyen': 'PGD Láng Tròn', 'CSP cu': 'PGD Phường 1', 'CSP la': 'Khác'})
        self.assertEqual({row[3] for row in sheets['Hội Sở']}, {'GRAMOI'})

    def _change(self, username, branch, day=None):
        profile = UserProfile.objects.get(user__username=username)
        data = {'branch': branch, 'full_name': username}
        if day:
            data['branch_change_date'] = day
        return self.client.post(reverse('employee_update_manual', args=[profile.pk]), data)

    def test_cards_stay_with_unit_on_issue_date(self):
        """Chuyển sang Phường 1 từ 05/12 rồi về Hội sở từ 06/12: thẻ ngày 05 thuộc Phường 1."""
        self.client.force_login(User.objects.create_superuser('sep'))
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        self.assertEqual(self._change('moi', 'PGD_P1', '2026-12-05').status_code, 200)
        self.assertEqual(self._change('moi', 'HOI_SO', '2026-12-04').status_code, 400)
        self.assertEqual(self._change('moi', 'HOI_SO', tomorrow).status_code, 400)
        self.assertEqual(self._change('moi', 'HOI_SO', '2026-12-06').status_code, 200)
        sheets = self._report()
        self.assertEqual({r[0] for r in sheets['PGD Phường 1']}, {'CSP moi', 'CSP cu'})
        self.assertEqual({r[0] for r in sheets['Hội Sở']}, {'Visa moi', 'TK moi'})
        self.assertEqual(next(r[5] for r in sheets['Thẻ miễn phí'] if r[0] == 'CSP moi'), 'PGD Phường 1')
        page = self.client.get(reverse('employee_list'))
        self.assertContains(page, '{date: "05/12/2026", old: "HOI_SO", new: "PGD_P1"}')

    def test_only_branch_changes_are_logged(self):
        self.client.force_login(User.objects.create_superuser('sep'))
        self._change('moi', 'HOI_SO')
        self.assertEqual(BranchChange.objects.count(), 0)
        self._change('moi', 'PGD_P1')
        self.assertEqual(BranchChange.objects.get().from_date, date.today())
