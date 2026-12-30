import base64
import hashlib
import http.client
import io
import json
import socket
import ssl
import tempfile
import threading
import time as time_module
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.wsgi import get_wsgi_application
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from messaging import tep
from messaging.models import Message, NhatKyTep
from tasks.models import Task
from tasks.phong import assignable_users, phong_cua
from tasks.views import generate_due_recurring_tasks
from templates_app.bia_giao_nhan_views import thuc_hien
from templates_app.models import BiaChungTu, BiaGiaoNhanLog, UserProfile

from . import https, man_hinh_xa
from .models import AnhDaiDien, BanUngDung, CaiDatChung, DesktopToken, IpBiTuChoi, PhienTuXa, TaiKhoanKhach, ThongBao


class Nen(TestCase):
    """Mỗi nhân viên một IP 10.0.0.<thứ tự>."""

    def setUp(self):
        cache.clear()
        self.ip, self.token = {}, {}
        self.gd = self._nv('gd', 'HOI_SO', 'BAN_GIAM_DOC', 'GIAM_DOC')
        self.tp = self._nv('tp', 'HOI_SO', 'KE_TOAN', 'TRUONG_PHONG')
        self.nv1 = self._nv('nv1', 'HOI_SO', 'KE_TOAN', 'NHAN_VIEN')
        self.nv2 = self._nv('nv2', 'HOI_SO', 'KE_TOAN', 'NHAN_VIEN')
        self.kh = self._nv('kh', 'HOI_SO', 'KHACH_HANG', 'NHAN_VIEN')
        self.gd_pgd = self._nv('gdpgd', 'PGD_P1', 'BAN_GIAM_DOC', 'GIAM_DOC')
        self.nv_pgd = self._nv('nvpgd', 'PGD_P1', 'KE_TOAN', 'NHAN_VIEN')

    def _nv(self, ten, branch, department, position):
        u = User.objects.create_user(ten, password='mk')
        self.ip[ten] = f'10.0.0.{len(self.ip) + 1}'
        UserProfile.objects.create(user=u, employee_code=ten, full_name=f'Tên {ten}', branch=branch,
                                   department=department, position=position, ip_address=self.ip[ten])
        return User.objects.get(pk=u.pk)

    def login(self, ten, password='mk', ip=None):
        return self.client.post(reverse('notes7202:login'), json.dumps({'username': ten, 'password': password, 'machine': 'PC'}),
                                content_type='application/json', REMOTE_ADDR=ip or self.ip[ten])

    def goi(self, u, name, data=None, pk=None, ip=None, **query):
        if u.username not in self.token:
            self.token[u.username] = self.login(u.username).json()['token']
        kw = {'REMOTE_ADDR': ip or self.ip[u.username], 'HTTP_AUTHORIZATION': 'Bearer ' + self.token[u.username]}
        url = reverse('notes7202:' + name, args=[pk] if pk else [])
        if data is None:
            return self.client.get(url, query, **kw)
        return self.client.post(url, json.dumps(data), content_type='application/json', **kw)

    def gui(self, u, to_type, to, content='chào', client_id=None):
        return self.goi(u, 'message_send', {'to_type': to_type, 'to': str(to), 'content': content,
                                            'client_id': client_id or uuid.uuid4().hex})

    def viec(self, u):
        return self.goi(u, 'sync').json()['tasks']


class DangNhapTest(Nen):
    def test_sai_mat_khau_va_khoa_tam(self):
        for _ in range(5):
            self.assertEqual(self.login('tp', 'sai').status_code, 401)
        self.assertEqual(self.login('tp', 'mk').status_code, 429)

    def test_danh_ba_xep_theo_chuc_vu(self):
        self._nv('anh', 'HOI_SO', 'KE_TOAN', 'NHAN_VIEN')
        self._nv('pp', 'HOI_SO', 'KE_TOAN', 'PHO_PHONG')
        ds = [n['name'] for n in self.goi(self.nv1, 'directory').json()['people'] if n['room'] == 'KE_TOAN']
        self.assertEqual(ds, ['Tên tp', 'Tên pp', 'Tên anh', 'Tên nv1', 'Tên nv2'])
        ds = [n['name'] for n in self.goi(self.nv1, 'directory').json()['people'] if n['room'] == 'PGD_P1']
        self.assertEqual(ds, ['Tên gdpgd', 'Tên nvpgd'])

    def test_ten_dang_nhap_khong_phan_biet_hoa_thuong(self):
        User.objects.filter(pk=self.tp.pk).update(username='TRUONGPHONG')
        self.assertEqual(self.login('truongphong', ip=self.ip['tp']).status_code, 200)
        self.assertEqual(self.login('truongphong', 'MK', ip=self.ip['tp']).status_code, 401)     # mật khẩu vẫn phân biệt
        # Hai tài khoản chỉ khác hoa thường: phải gõ đúng từng chữ
        User.objects.create_user('TruongPhong', password='khac')
        self.assertEqual(self.login('truongphong', ip=self.ip['tp']).status_code, 401)
        self.assertEqual(self.login('TRUONGPHONG', ip=self.ip['tp']).status_code, 200)

    def test_ip_phai_khop_ho_so(self):
        self.assertEqual(self.login('tp', ip='10.0.0.99').json()['code'], 'ip')
        self.assertEqual(self.goi(self.tp, 'sync').status_code, 200)
        # Mang mã truy cập sang máy khác cũng không dùng được
        self.assertEqual(self.goi(self.tp, 'sync', ip='10.0.0.99').status_code, 403)

    def test_ho_so_chua_khai_ip(self):
        UserProfile.objects.filter(user=self.tp).update(ip_address=None)
        self.assertEqual(self.login('tp').status_code, 403)

    @override_settings(NOTES7202_MIEN_KIEM_TRA_IP=['PGD_P1'])
    def test_mien_kiem_tra_ip_theo_chi_nhanh(self):
        self.assertEqual(self.login('nvpgd', ip='10.9.9.9').status_code, 200)
        self.assertEqual(self.login('tp', ip='10.9.9.9').status_code, 403)

    def test_ma_truy_cap_het_hieu_luc(self):
        self.assertEqual(self.client.get(reverse('notes7202:sync')).status_code, 401)
        self.goi(self.tp, 'sync')
        self.assertNotIn(self.token['tp'], DesktopToken.objects.get().token_hash)
        self.tp.set_password('moi')
        self.tp.save()
        self.assertEqual(self.goi(self.tp, 'sync').json()['code'], 'login')

        self.goi(self.nv1, 'sync')
        User.objects.filter(pk=self.nv1.pk).update(is_active=False)
        self.assertEqual(self.goi(self.nv1, 'sync').status_code, 401)

        self.goi(self.nv2, 'logout', {})
        self.assertEqual(self.goi(self.nv2, 'sync').status_code, 401)

        self.goi(self.kh, 'sync')
        DesktopToken.objects.filter(user=self.kh).update(last_used=timezone.now() - timedelta(days=31))
        self.assertEqual(self.goi(self.kh, 'sync').status_code, 401)

    def test_trang_kiem_tra_ip(self):
        self.client.force_login(self.tp)
        r = self.client.get(reverse('notes7202:check_ip'), REMOTE_ADDR='10.0.0.99')
        self.assertContains(r, 'không khớp')

    def test_danh_ba_khong_lo_ip(self):
        r = self.goi(self.nv1, 'directory')
        self.assertEqual(len(r.json()['people']), 7)
        self.assertNotContains(r, '10.0.0.')


class PhamViGiaoViecTest(Nen):
    def test_phong_va_pham_vi(self):
        self.assertEqual(phong_cua(self.gd_pgd), 'PGD_P1')
        self.assertEqual(assignable_users(self.gd).count(), 7)
        self.assertEqual(set(assignable_users(self.tp)), {self.tp, self.nv1, self.nv2})
        # Giám đốc PGD mang chức vụ GIAM_DOC nhưng chỉ giao trong PGD mình
        self.assertEqual(set(assignable_users(self.gd_pgd)), {self.gd_pgd, self.nv_pgd})
        self.assertIsNone(assignable_users(self.nv1))

    def test_api_chan_giao_ngoai_pham_vi(self):
        for u, den in ((self.tp, self.kh), (self.nv1, self.nv2), (self.gd_pgd, self.nv1)):
            self.assertEqual(self.goi(u, 'task_create', {'title': 'Việc', 'assignees': [den.pk]}).status_code, 403)
        self.assertEqual(Task.objects.count(), 0)
        self.assertEqual(self.goi(self.gd, 'task_create', {'title': 'Việc', 'assignees': [self.kh.pk, self.nv_pgd.pk]}).status_code, 200)
        self.assertEqual(Task.objects.count(), 2)

    def test_web_chan_giao_ngoai_pham_vi(self):
        self.client.force_login(self.tp)
        d = {'title': 'Việc web', 'priority': 'normal', 'category': 'ad_hoc', 'recurring_type': 'none'}
        self.assertEqual(self.client.post(reverse('tasks:create_api'), {**d, 'assigned_to': self.kh.pk}).status_code, 400)
        self.assertEqual(self.client.post(reverse('tasks:create_api'), {**d, 'assigned_to': self.nv1.pk}).status_code, 200)


class TrangThaiViecTest(Nen):
    def _giao(self, **kw):
        return Task.objects.create(title='Báo cáo', created_by=self.tp, assigned_to=self.nv1, **kw)

    def _doi(self, u, t, status):
        return self.goi(u, 'task_status', {'status': status}, pk=t.pk).status_code

    def test_cho_nhan_da_nhan_hoan_thanh(self):
        t = self._giao()
        self.assertEqual(self.viec(self.tp)[0]['status'], 'waiting')
        self.assertEqual(self._doi(self.tp, t, 'accepted'), 403)     # người giao không nhận hộ
        self.assertEqual(self._doi(self.kh, t, 'accepted'), 404)     # người ngoài không thấy
        self.assertEqual(self._doi(self.nv1, t, 'accepted'), 200)
        self.assertEqual(self.viec(self.tp)[0]['status'], 'accepted')
        self._doi(self.nv1, t, 'done')
        v = self.viec(self.tp)[0]
        self.assertEqual(v['status'], 'done')
        self.assertTrue(v['accepted_at'] and v['completed_at'])
        self._doi(self.nv1, t, 'reopen')
        self.assertEqual(self.viec(self.tp)[0]['status'], 'accepted')

    def test_bam_thang_hoan_thanh(self):
        t = self._giao()
        self._doi(self.nv1, t, 'done')
        t.refresh_from_db()
        self.assertEqual(t.accepted_at, t.completed_at)

    def test_viec_tu_ghi_khong_co_buoc_nhan(self):
        self.goi(self.nv1, 'task_create', {'title': 'Việc riêng', 'due_date': '2027-01-05', 'due_time': '08:30', 'remind_before': 30})
        v = self.viec(self.nv1)[0]
        self.assertEqual((v['status'], v['due_time'], v['remind_before']), ('open', '08:30', 30))

    def test_co_gio_phai_co_ngay(self):
        self.assertEqual(self.goi(self.nv1, 'task_create', {'title': 'Việc riêng', 'due_time': '08:30'}).status_code, 400)

    def test_nhan_vien_sua_viec_khong_mat_nguoi_duoc_giao(self):
        t = self._giao(accepted_at=timezone.now())
        self.client.force_login(self.nv1)
        r = self.client.post(reverse('tasks:update_api', args=[t.pk]), {
            'title': 'Báo cáo sửa', 'priority': 'normal', 'category': 'ad_hoc', 'recurring_type': 'none'})
        self.assertEqual(r.status_code, 200)
        t.refresh_from_db()
        self.assertEqual((t.title, t.assigned_to, t.status), ('Báo cáo sửa', self.nv1, 'accepted'))

    def test_giao_lai_nguoi_khac_thi_cho_nhan(self):
        t = self._giao(accepted_at=timezone.now())
        self.client.force_login(self.tp)
        self.client.post(reverse('tasks:update_api', args=[t.pk]), {
            'title': 'Báo cáo', 'priority': 'normal', 'category': 'ad_hoc', 'recurring_type': 'none', 'assigned_to': self.nv2.pk})
        t.refresh_from_db()
        self.assertEqual((t.assigned_to, t.status), (self.nv2, 'waiting'))

    def test_web_bam_da_nhan(self):
        t = self._giao()
        self.client.force_login(self.nv1)
        self.assertContains(self.client.get(reverse('tasks:list')), f'acceptTask({t.pk})')
        self.client.post(reverse('tasks:accept_api', args=[t.pk]))
        r = self.client.get(reverse('tasks:list'))
        self.assertContains(r, 'Đã nhận lúc')
        self.assertNotContains(r, f'acceptTask({t.pk})')

    def test_lap_hang_ngay_bo_qua_ky_da_troi_qua(self):
        hom_nay = timezone.localdate()
        t = self._giao(recurring_type='daily', due_date=hom_nay - timedelta(days=5), due_time=time(8), accepted_at=timezone.now())
        self._doi(self.nv1, t, 'done')
        sau = Task.objects.get(recurrence_parent=t)
        self.assertEqual((sau.due_date, sau.due_time, sau.status), (hom_nay, time(8), 'waiting'))

    def test_lap_hang_ngay_chua_hoan_thanh_van_sang_ngay_moi(self):
        nay = timezone.localdate()
        ngay = self._giao(recurring_type='daily', due_date=nay - timedelta(days=1), due_time=time(8), accepted_at=timezone.now())
        tuan = self._giao(recurring_type='weekly', due_date=nay - timedelta(days=8))
        khong_han = self._giao(recurring_type='daily')
        Task.objects.filter(pk=khong_han.pk).update(created_at=timezone.now() - timedelta(days=3))
        hom_nay = self._giao(recurring_type='daily', due_date=nay)          # chưa hết ngày thì chưa sinh
        generate_due_recurring_tasks()
        generate_due_recurring_tasks()                                      # gọi nhiều lần không trùng
        sau = Task.objects.get(recurrence_parent=ngay)
        self.assertEqual((sau.due_date, sau.due_time, sau.status), (nay, time(8), 'waiting'))
        self.assertEqual(Task.objects.get(recurrence_parent=tuan).due_date, nay + timedelta(days=6))
        self.assertEqual(Task.objects.get(recurrence_parent=khong_han).due_date, nay)
        self.assertFalse(Task.objects.filter(recurrence_parent=hom_nay).exists())
        self._doi(self.nv1, ngay, 'done')                                   # làm bù việc hôm qua: không sinh thêm
        self.assertEqual(Task.objects.filter(recurrence_parent=ngay).count(), 1)

    def _hom(self, nam, thang, ngay, gio=9):
        """Giả lập hôm nay."""
        that = timezone.make_aware(datetime(nam, thang, ngay, gio))
        p = mock.patch('django.utils.timezone.now', return_value=that)
        p.start()
        self.addCleanup(p.stop)
        return p

    def test_tu_nhac_theo_thu(self):
        """Nhắc chấm công thứ 2 đến thứ 6: quên tích thì ngày làm việc sau vẫn nhắc, không dồn đống. 18/12/2026 là thứ 6."""
        p = self._hom(2026, 12, 18)
        def tao(**kw):
            return self.goi(self.nv1, 'task_create', {'title': 'Check in sáng', 'due_time': '07:30', 'recurring': 'weekdays', **kw})
        self.assertEqual(tao(recurring_days='').status_code, 400)
        self.assertEqual(tao(recurring_days='43210x').status_code, 200)
        t = Task.objects.get()
        self.assertEqual((t.recurring_days, t.due_date), ('01234', date(2026, 12, 21)))        # 7h30 thứ 6 đã qua thì từ thứ 2
        Task.objects.filter(pk=t.pk).update(due_date=date(2026, 12, 18))
        for ngay, han in ((19, 18), (20, 18), (21, 21), (22, 22)):      # cuối tuần không nhắc
            p.stop()
            p = self._hom(2026, 12, ngay, 0)
            generate_due_recurring_tasks()
            self.assertEqual(Task.objects.get().due_date.day, han)
        v = self.viec(self.nv1)[0]
        self.assertEqual((v['recurring'], v['recurring_days'], v['due_date'], v['status']), ('weekdays', '01234', '2026-12-22', 'open'))
        self._doi(self.nv1, t, 'done')
        self.assertEqual(Task.objects.get(is_completed=False).due_date, date(2026, 12, 23))

        self.assertEqual(tao(title='Họp giao ban', recurring_days='1', due_date='2026-12-23').status_code, 200)     # mỗi thứ 3
        hop = Task.objects.get(title='Họp giao ban')
        self.assertEqual((hop.due_date, hop.recurring_display), (date(2026, 12, 29), 'T3'))

    def test_web_lap_theo_thu(self):
        self.client.force_login(self.tp)
        self.assertContains(self.client.get(reverse('tasks:list')), 'id="thu6"')
        d = {'title': 'Trực', 'priority': 'normal', 'category': 'ad_hoc', 'recurring_type': 'weekdays', 'recurring_days': '56', 'assigned_to': self.nv1.pk}
        self.assertTrue(self.client.post(reverse('tasks:create_api'), d).json()['success'])
        t = Task.objects.get()
        self.assertIn(t.due_date.weekday(), (5, 6))
        self.assertContains(self.client.get(reverse('tasks:list')), 'T7, CN')
        Task.objects.filter(pk=t.pk).update(due_date=timezone.localdate() - timedelta(days=9))
        generate_due_recurring_tasks()          # việc giao cho người khác: kỳ cũ vẫn còn để theo dõi
        sau = Task.objects.get(recurrence_parent=t)
        self.assertTrue(sau.due_date >= timezone.localdate() and sau.due_date.weekday() in (5, 6) and sau.recurring_days == '56')

    def test_xoa_viec_lap(self):
        nay = timezone.localdate()
        a = self._giao(recurring_type='daily', due_date=nay - timedelta(days=2))
        b = self._giao(recurring_type='daily', due_date=nay - timedelta(days=1), recurrence_parent=a)
        generate_due_recurring_tasks()
        c = Task.objects.get(recurrence_parent=b)
        b.delete()                                                          # xóa kỳ ở giữa: không sinh trùng kỳ hôm nay
        generate_due_recurring_tasks()
        self.assertEqual(set(Task.objects.values_list('pk', flat=True)), {a.pk, c.pk})
        Task.objects.get(pk=c.pk).delete()                                  # xóa kỳ mới nhất: ngừng lặp
        generate_due_recurring_tasks()
        self.assertEqual(Task.objects.get().pk, a.pk)
        Task.objects.all().delete()

    def test_tich_nham_viec_lap_cua_minh(self):
        nay = timezone.localdate()
        self.goi(self.nv1, 'task_create', {'title': 'Check in sáng', 'due_date': nay.isoformat(), 'recurring': 'daily'})
        t = Task.objects.get()
        for _ in range(2):
            self._doi(self.nv1, t, 'done')
            self.assertEqual(Task.objects.count(), 2)
            self._doi(self.nv1, t, 'reopen')
            t = Task.objects.get()                      # kỳ sau được gỡ, việc gốc vẫn lặp
            self.assertEqual((t.recurring_type, t.is_completed, t.due_date), ('daily', False, nay))
        self._doi(self.nv1, t, 'done')
        ky_sau = Task.objects.get(recurrence_parent=t)
        ky_sau.title, ky_sau.created_at = 'Đã sửa', timezone.now() - timedelta(minutes=5)
        ky_sau.save()
        self._doi(self.nv1, t, 'reopen')
        self.assertEqual(Task.objects.count(), 2)       # kỳ sau đã sửa thì giữ
        Task.objects.all().delete()
        g = self._giao(recurring_type='daily', due_date=nay)
        self._doi(self.nv1, g, 'done')
        self._doi(self.nv1, g, 'reopen')
        self.assertEqual(Task.objects.count(), 2)       # việc được giao: hai kỳ nằm song song

    def test_chi_nguoi_tao_sua_xoa(self):
        t = self._giao()
        self.assertEqual(self.goi(self.nv1, 'task_delete', {}, pk=t.pk).status_code, 404)
        self.assertEqual(self.goi(self.nv1, 'task_update', {'title': 'Sửa'}, pk=t.pk).status_code, 404)
        self.assertEqual(self.goi(self.tp, 'task_update', {'title': 'Sửa tiêu đề'}, pk=t.pk).status_code, 200)
        self.assertEqual(self.viec(self.nv1)[0]['title'], 'Sửa tiêu đề')
        self.assertEqual(self.goi(self.tp, 'task_delete', {}, pk=t.pk).status_code, 200)

    def test_dong_bo_chi_gui_viec_khi_doi(self):
        t = self._giao()
        ver = self.goi(self.nv1, 'sync').json()['tasks_version']
        self.assertNotIn('tasks', self.goi(self.nv1, 'sync', tasks=ver).json())
        self._doi(self.nv1, t, 'accepted')
        self.assertIn('tasks', self.goi(self.nv1, 'sync', tasks=ver).json())
        ver = self.goi(self.nv1, 'sync').json()['tasks_version']
        t.delete()
        self.assertEqual(self.goi(self.nv1, 'sync', tasks=ver).json()['tasks'], [])


class TinNhanTest(Nen):
    def _noi_dung(self, u, **q):
        return [m['content'] for m in self.goi(u, 'sync', **q).json()['messages']]

    def test_gui_rieng_phong_toan_chi_nhanh(self):
        self.gui(self.tp, 'user', self.nv1.pk, 'riêng')
        self.gui(self.kh, 'room', 'KE_TOAN', 'phòng')
        self.gui(self.gd, 'room', 'ALL', 'tất cả')
        self.assertEqual(self._noi_dung(self.nv1), ['riêng', 'phòng', 'tất cả'])
        self.assertEqual(self._noi_dung(self.nv2), ['phòng', 'tất cả'])
        self.assertEqual(self._noi_dung(self.nv_pgd), ['tất cả'])    # Kế toán PGD không thuộc phòng Kế toán Hội sở
        self.assertEqual(self._noi_dung(self.kh), ['phòng', 'tất cả'])

    def test_tha_cam_xuc(self):
        tin = self.gui(self.nv1, 'user', self.tp.pk).json()['message']['id']
        phong = self.gui(self.tp, 'room', 'KE_TOAN').json()['message']['id']
        tha = lambda u, m, k: self.goi(u, 'message_react', {'kieu': k}, pk=m).status_code
        cx = lambda u, ban='': self.goi(u, 'sync', cx=ban).json()
        self.assertNotIn('reactions', self.goi(self.nv1, 'sync').json())          # ứng dụng cũ không xin thì không gửi
        dau = cx(self.nv1)
        self.assertEqual(dau['reactions'], [])
        self.assertNotIn('reactions', cx(self.nv1, dau['cx_version']))           # chưa ai thả thêm thì không gửi lại
        self.assertEqual(tha(self.tp, tin, '👍'), 200)
        self.assertEqual(tha(self.tp, tin, '❤️'), 200)                            # đổi biểu tượng, không thêm dòng
        self.assertEqual(tha(self.nv1, tin, '😆'), 200)
        self.assertEqual(tha(self.nv2, phong, '🙏'), 200)
        self.assertEqual(tha(self.nv1, phong, '🙏'), 200)
        self.assertEqual(tha(self.tp, tin, '🤡'), 400)
        self.assertEqual(tha(self.nv2, tin, '👍'), 404)                           # tin riêng của người khác
        self.assertEqual(tha(self.kh, phong, '👍'), 404)                          # tin phòng khác
        moi = cx(self.nv1, dau['cx_version'])
        self.assertNotEqual(moi['cx_version'], dau['cx_version'])
        self.assertEqual(sorted((r['m'], r['u'], r['k']) for r in moi['reactions']),
                         sorted([(tin, self.tp.pk, '❤️'), (tin, self.nv1.pk, '😆'), (phong, self.nv2.pk, '🙏'), (phong, self.nv1.pk, '🙏')]))
        self.assertEqual({r['m'] for r in cx(self.kh)['reactions']}, set())       # không thấy cảm xúc ở tin mình không xem được
        self.assertEqual(tha(self.nv1, tin, ''), 200)                             # gỡ
        self.assertEqual(len(cx(self.tp)['reactions']), 3)
        self.client.force_login(self.tp)
        trang = self.client.get(reverse('messaging:inbox'))
        self.assertContains(trang, '🙏 2')
        self.assertContains(trang, 'Tên nv2, Tên nv1')
        self.assertContains(trang, '❤️ 1')

    def test_da_doc_va_khong_bao_tin_cua_minh(self):
        pk = self.gui(self.tp, 'room', 'KE_TOAN').json()['message']['id']
        self.assertEqual(self.goi(self.tp, 'sync').json()['unread'], [])
        self.assertEqual(self.goi(self.nv1, 'sync').json()['unread'], [pk])
        self.goi(self.nv1, 'message_read', {'ids': [pk]})
        self.goi(self.kh, 'message_read', {'ids': [pk]})
        self.assertEqual(self.goi(self.nv1, 'sync').json()['unread'], [])
        self.assertEqual(Message.objects.get().reads.count(), 1)

    def test_trang_thai_da_nhan_da_doc(self):
        def tt(u=self.tp):
            return {s['id']: [s['nhan'], s['doc'], s['tong']] for s in self.goi(u, 'sync').json()['sent']}
        rieng = self.gui(self.tp, 'user', self.nv1.pk).json()['message']['id']
        phong = self.gui(self.tp, 'room', 'KE_TOAN').json()['message']['id']       # nv1, nv2; không tính người gửi
        self.assertEqual(tt(), {rieng: [0, 0, 1], phong: [0, 0, 2]})
        self.goi(self.nv1, 'sync')                          # mới trả tin về, máy chưa xác nhận đã có
        self.assertEqual(tt()[rieng], [0, 0, 1])
        self.goi(self.nv1, 'sync', since=rieng)
        self.assertEqual(tt(), {rieng: [1, 0, 1], phong: [0, 0, 2]})
        self.goi(self.nv1, 'sync', since=10 ** 9)           # số bịa thì bỏ qua
        self.goi(self.kh, 'sync', since=phong)              # người ngoài phòng không được tính
        self.assertEqual(tt()[phong], [0, 0, 2])
        self.goi(self.nv1, 'sync', since=phong)
        self.goi(self.nv1, 'sync', since=rieng)             # cài lại máy thì không lùi trạng thái
        self.goi(self.nv2, 'message_read', {'ids': [phong]})     # đọc trên web cũng là đã nhận
        self.assertEqual(tt(), {rieng: [1, 0, 1], phong: [2, 1, 2]})
        self.goi(self.nv1, 'message_read', {'ids': [rieng]})
        self.assertEqual(tt()[rieng], [1, 1, 1])
        self.assertEqual(tt(self.nv1), {})                  # chỉ người gửi thấy trạng thái tin của mình

        # Giờ đọc
        luc = timezone.localtime(Message.objects.get(pk=rieng).reads.get().read_at).strftime('%Y-%m-%d %H:%M')
        self.assertEqual([s['luc'] for s in self.goi(self.tp, 'sync').json()['sent']], ['', luc])       # tin phòng xem ở chi tiết
        nguoi = {n['name']: (n['nhan'], bool(n['luc'])) for n in self.goi(self.tp, 'message_status', pk=phong).json()['people']}
        self.assertEqual(nguoi, {'Tên nv1': (True, False), 'Tên nv2': (True, True)})
        self.assertEqual(self.goi(self.nv1, 'message_status', pk=phong).status_code, 404)

    def test_gui_lai_khong_trung(self):
        cid = uuid.uuid4().hex
        a = self.gui(self.tp, 'user', self.nv1.pk, client_id=cid).json()
        self.assertEqual(self.gui(self.tp, 'user', self.nv1.pk, client_id=cid).json(), a)
        self.assertEqual(Message.objects.count(), 1)
        self.assertEqual(self.gui(self.kh, 'user', self.nv1.pk, client_id=cid).status_code, 400)

    def test_dong_bo_tiep_tu_tin_cuoi(self):
        pk = self.gui(self.tp, 'user', self.nv1.pk, 'một').json()['message']['id']
        self.gui(self.tp, 'user', self.nv1.pk, 'hai')
        self.assertEqual(self._noi_dung(self.nv1, since=pk), ['hai'])

    def test_du_lieu_sai(self):
        self.assertEqual(self.gui(self.tp, 'room', 'KHONG_CO').status_code, 400)
        self.assertEqual(self.gui(self.tp, 'user', 99999).status_code, 400)
        self.assertEqual(self.gui(self.tp, 'user', self.nv1.pk, '  ').status_code, 400)
        self.assertEqual(self.goi(self.tp, 'message_read', {'ids': 'x'}).status_code, 400)

    def _gui_anh(self, anh, content='', client_id=None):
        return self.goi(self.tp, 'message_send', {'to_type': 'user', 'to': str(self.nv1.pk), 'content': content,
                                                  'client_id': client_id or uuid.uuid4().hex, 'image': anh})

    def test_gui_hinh(self):
        kho = tempfile.TemporaryDirectory()
        self.addCleanup(kho.cleanup)
        p = mock.patch.object(Message._meta.get_field('image'), 'storage', FileSystemStorage(location=kho.name))
        p.start()
        self.addCleanup(p.stop)
        so_file = lambda: sum(f.is_file() for f in Path(kho.name).rglob('*'))
        b = io.BytesIO()
        Image.new('RGB', (4, 3), 'red').save(b, 'PNG')
        anh, ma = base64.b64encode(b.getvalue()).decode(), uuid.uuid4().hex
        tin = self._gui_anh(anh, client_id=ma).json()['message']
        self.assertEqual((tin['image'], tin['content']), (True, '[Hình ảnh]'))
        # Gửi lại do mất mạng: không thêm tin, không để lại file thừa
        self.assertEqual(self._gui_anh(anh, client_id=ma).json()['message']['id'], tin['id'])
        self.assertEqual(so_file(), 1)
        # Chỉ người gửi và người nhận xem được, cả qua ứng dụng lẫn web
        r = self.goi(self.nv1, 'message_image', pk=tin['id'])
        self.assertEqual((b''.join(r.streaming_content), r['Content-Type']), (b.getvalue(), 'image/png'))
        self.assertEqual(self.goi(self.nv2, 'message_image', pk=tin['id']).status_code, 404)
        url = reverse('messaging:image', args=[tin['id']])
        for u, ma_loi in ((self.nv1, 200), (self.tp, 200), (self.kh, 404)):
            self.client.force_login(u)
            r = self.client.get(url)
            self.assertEqual(r.status_code, ma_loi)
            r.close()
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.nv1)
        self.assertContains(self.client.get(reverse('messaging:inbox')), url)
        # File không phải hình thì từ chối
        for xau in ('khong phai base64!', base64.b64encode(b'<script>').decode(), 5, base64.b64encode(b'x' * (4 * 1024 * 1024 + 1)).decode()):
            self.assertEqual(self._gui_anh(xau).status_code, 400)
        self.assertEqual(so_file(), 1)
        Message.objects.get(pk=tin['id']).delete()
        self.assertEqual(so_file(), 0)

    def _gui_tep(self, data=b'noi dung', ten='Báo cáo.docx', to_type='user', to=None, client_id=None, content=''):
        self.goi(self.tp, 'sync')
        return self.client.post(reverse('notes7202:message_send'), {
            'to_type': to_type, 'to': str(to or self.nv1.pk), 'content': content, 'client_id': client_id or uuid.uuid4().hex,
            'file_name': ten, 'file': SimpleUploadedFile('f', data),
        }, REMOTE_ADDR=self.ip['tp'], HTTP_AUTHORIZATION='Bearer ' + self.token['tp'])

    def _kho_tep(self):
        kho = tempfile.TemporaryDirectory()
        self.addCleanup(kho.cleanup)
        truong = Message._meta.get_field('file')
        p = mock.patch.object(truong, 'storage', FileSystemStorage(location=kho.name))
        p.start()
        self.addCleanup(p.stop)
        return lambda: [f for f in Path(kho.name).rglob('*') if f.is_file()]

    def test_gui_file(self):
        co = self._kho_tep()
        cid = uuid.uuid4().hex
        m = self._gui_tep(client_id=cid).json()['message']
        self.assertEqual((m['content'], m['file'], m['file_size']), ('[File] Báo cáo.docx', 'Báo cáo.docx', 8))
        self.assertEqual(self._gui_tep(client_id=cid).json()['message']['id'], m['id'])      # gửi lại không trùng, không để file thừa
        self.assertEqual(len(co()), 1)
        r = self.goi(self.nv1, 'message_file', pk=m['id'])
        self.assertEqual(b''.join(r.streaming_content), b'noi dung')
        self.assertIn('attachment', r['Content-Disposition'])
        self.assertEqual(self.goi(self.kh, 'message_file', pk=m['id']).status_code, 404)
        self.client.force_login(self.kh)
        self.assertEqual(self.client.get(reverse('messaging:file', args=[m['id']])).status_code, 404)
        self.client.force_login(self.nv1)
        self.assertEqual(b''.join(self.client.get(reverse('messaging:file', args=[m['id']])).streaming_content), b'noi dung')
        self.assertContains(self.client.get(reverse('messaging:inbox')), reverse('messaging:file', args=[m['id']]))
        self.assertEqual([(n.user, n.la_tai) for n in NhatKyTep.objects.order_by('pk')], [(self.tp, False), (self.nv1, True), (self.nv1, True)])

        Message.objects.filter(pk=m['id']).update(created_at=timezone.now() - timedelta(days=15))
        self.assertEqual(self.goi(self.nv1, 'message_file', pk=m['id']).status_code, 404)     # hết hạn là không tải được, kể cả khi chưa kịp xóa
        tep.xoa_qua_han()
        self.assertEqual(co(), [])
        self.assertEqual(Message.objects.get().file_name, 'Báo cáo.docx')
        self.assertEqual(self.goi(self.nv1, 'sync').json()['messages'][0]['file_until'], '')

    def test_gui_file_bi_tu_choi(self):
        co = self._kho_tep()
        ole = b'\xd0\xcf\x11\xe0' + b'x' * 50
        for ten, data in (('a.exe', b'x'), ('a.xlsm', b'x'), ('a', b'x'), ('a.docx\u202e', b''), ('a.docx', b'MZ..'),
                          ('a.xls', ole + '_VBA_PROJECT'.encode('utf-16-le')), ('a.zip', b'x' * (tep.TEP_TOI_DA + 1))):
            self.assertEqual(self._gui_tep(data, ten).status_code, 400, ten)
        self.assertEqual(self._gui_tep(ole, 'a.xls').status_code, 200)
        self.assertEqual(self._gui_tep(b'x' * tep.TEP_TOI_DA, '..\\c:\\a/b\u202e.ZIP').json()['message']['file'], 'b.ZIP')
        CaiDatChung.objects.create(pk=1, cho_gui_file=False)
        self.assertEqual(self._gui_tep().status_code, 400)
        self.assertFalse(self.goi(self.tp, 'sync').json()['files'])
        self.assertEqual(len(co()), 2)

    def test_danh_sach_online_va_da_tung_dung(self):
        def ds():
            d = self.goi(self.tp, 'sync').json()
            return d['online'], d['used']
        ca_hai = sorted([self.tp.pk, self.nv1.pk])
        self.assertEqual(ds(), ([self.tp.pk], [self.tp.pk]))        # nv1 chưa đăng nhập lần nào
        self.login('nv1', 'sai')
        self.assertEqual(ds()[1], [self.tp.pk])
        self.goi(self.nv1, 'sync')
        self.assertEqual(ds(), (ca_hai, ca_hai))
        self.goi(self.nv1, 'logout', {})
        self.assertEqual(ds(), ([self.tp.pk], ca_hai))              # đăng xuất vẫn là người đã từng dùng
        DesktopToken.objects.create(user=self.kh, token_hash='x', auth_hash='x', last_used=timezone.now())
        self.assertIn(self.kh.pk, ds()[1])                          # đăng nhập từ trước khi có bản này

    def test_web_gui_phong_va_hop_thu(self):
        self.client.force_login(self.kh)
        d = {'recipient_type': 'group', 'content': 'từ web'}
        self.assertEqual(self.client.post(reverse('messaging:send'), {**d, 'group_id': 'room:KE_TOAN'}).status_code, 200)
        self.assertEqual(self.client.post(reverse('messaging:send'), {**d, 'group_id': 'room:SAI'}).status_code, 400)
        self.assertContains(self.client.get(reverse('messaging:inbox')), 'PHÒNG KẾ TOÁN NGÂN QUỸ')
        self.client.force_login(self.nv1)
        self.assertContains(self.client.get(reverse('messaging:inbox')), 'từ web')
        self.assertEqual(self.client.get(reverse('messaging:api_check')).json()['unread_count'], 1)
        self.assertEqual(self.client.post(reverse('messaging:delete', args=[Message.objects.get().pk])).status_code, 200)
        self.assertEqual(Message.objects.count(), 1)   # người nhận không xóa được tin của cả phòng


def goi_cap_nhat(version='1.2.0'):
    exe = b'MZ' + b'\0' * 50 + 'Notes7202\0'.encode('utf-16-le') + f'FileVersion\0\0{version}.0\0'.encode('utf-16-le')
    return b'N7202CN1' + b'S' * 256 + exe


class XoaTinTest(Nen):
    def _sync(self, u, xv=''):
        return self.goi(u, 'sync', xv=xv).json()

    def test_thu_hoi(self):
        tin = self.gui(self.nv1, 'user', self.tp.pk, 'gửi nhầm').json()['message']['id']
        self.goi(self.tp, 'message_react', {'kieu': '👍'}, pk=tin)
        dau = self._sync(self.tp)
        self.assertEqual(dau['recalled'], [])
        self.assertEqual(self.goi(self.tp, 'message_recall', {}, pk=tin).status_code, 404)    # không phải tin của mình
        r = self.goi(self.nv1, 'message_recall', {}, pk=tin).json()['message']
        self.assertTrue(r['recalled'])
        self.assertEqual(r['content'], 'Tin nhắn đã được thu hồi')
        sau = self._sync(self.tp, dau['xv'])
        self.assertEqual(sau['recalled'], [tin])
        self.assertEqual(sau['unread'], [])                         # tin thu hồi không còn là chưa đọc
        self.assertNotIn('recalled', self._sync(self.tp, sau['xv']))  # không đổi thì không gửi lại
        m = Message.objects.get(pk=tin)
        self.assertEqual(m.cam_xuc.count(), 0)
        self.assertNotIn('nhầm', m.content)

    def test_thu_hoi_qua_24_gio(self):
        tin = self.gui(self.nv1, 'user', self.tp.pk).json()['message']['id']
        Message.objects.filter(pk=tin).update(created_at=timezone.now() - timedelta(hours=25))
        self.assertEqual(self.goi(self.nv1, 'message_recall', {}, pk=tin).status_code, 400)

    def test_xoa_phia_toi(self):
        a = self.gui(self.nv1, 'user', self.tp.pk, 'một').json()['message']['id']
        b = self.gui(self.nv1, 'user', self.tp.pk, 'hai').json()['message']['id']
        dau = self._sync(self.tp)
        self.assertEqual(self.goi(self.tp, 'message_hide', {'ids': [a]}).json()['hidden'], 1)
        sau = self._sync(self.tp, dau['xv'])
        self.assertEqual(sau['hidden'], [a])
        self.assertEqual([m['id'] for m in sau['messages']], [b])     # máy mới tải lại cũng không thấy
        self.assertNotIn(a, sau['unread'])
        self.assertEqual([m['id'] for m in self._sync(self.nv1)['messages']], [a, b])   # người gửi vẫn thấy

    def test_xoa_hoi_thoai(self):
        r1 = self.gui(self.nv1, 'user', self.tp.pk, 'riêng').json()['message']['id']
        r2 = self.gui(self.tp, 'user', self.nv1.pk, 'trả lời').json()['message']['id']
        phong = self.gui(self.nv2, 'room', 'KE_TOAN', 'phòng').json()['message']['id']
        khac = self.gui(self.nv2, 'user', self.tp.pk, 'người khác').json()['message']['id']
        self.assertEqual(self.goi(self.tp, 'message_hide', {'conversation': 'U:%d' % self.nv1.pk, 'until': r1}).json()['hidden'], 1)
        self.assertEqual(self.goi(self.tp, 'message_hide', {'conversation': 'U:%d' % self.nv1.pk, 'until': r2}).json()['hidden'], 1)
        con = [m['id'] for m in self._sync(self.tp)['messages']]
        self.assertEqual(con, [phong, khac])
        self.goi(self.tp, 'message_hide', {'conversation': 'R:KE_TOAN', 'until': phong})
        self.assertEqual([m['id'] for m in self._sync(self.tp)['messages']], [khac])
        self.assertEqual([m['id'] for m in self._sync(self.nv1)['messages']], [r1, r2, phong])     # bên kia vẫn còn
        moi = self.gui(self.nv1, 'user', self.tp.pk, 'tin mới').json()['message']['id']
        self.assertIn(moi, [m['id'] for m in self._sync(self.tp)['messages']])                    # tin sau đó vẫn tới
        self.assertEqual(self.goi(self.tp, 'message_hide', {'conversation': 'X:1', 'until': 1}).status_code, 400)

    def test_web_xoa(self):
        tin = Message.objects.create(sender=self.nv1, recipient=self.tp, content='web')
        cu = Message.objects.create(sender=self.nv1, recipient=self.tp, content='cũ')
        Message.objects.filter(pk=cu.pk).update(created_at=timezone.now() - timedelta(days=2))
        self.client.force_login(self.nv1)
        self.client.post(reverse('messaging:delete', args=[tin.pk]))
        self.client.post(reverse('messaging:delete', args=[cu.pk]))
        self.assertIsNotNone(Message.objects.get(pk=tin.pk).thu_hoi_luc)        # trong 24 giờ: thu hồi
        self.assertIsNone(Message.objects.get(pk=cu.pk).thu_hoi_luc)            # quá 24 giờ: chỉ ẩn phía mình
        self.assertEqual([m['content'] for m in self._sync(self.tp)['messages']], ['Tin nhắn đã được thu hồi', 'cũ'])
        self.assertNotIn(cu.pk, [m['id'] for m in self._sync(self.nv1)['messages']])


class GioCheckOutTest(Nen):
    def test_doi_17h_thanh_17h15(self):
        import importlib
        from django.apps import apps
        doi_gio = importlib.import_module('tasks.migrations.0006_check_out_chieu_1715').doi_gio
        lap = dict(recurring_type='weekdays', recurring_days='01234', due_date=date.today())
        mac_dinh = Task.objects.create(title='Check out chiều', created_by=self.nv1, due_time=time(17, 0), **lap)
        tu_doi = Task.objects.create(title='Check out chiều', created_by=self.nv2, due_time=time(17, 30), **lap)
        sang = Task.objects.create(title='Check out sáng', created_by=self.nv1, due_time=time(11, 15), **lap)
        cu = Task.objects.create(title='Check out chiều', created_by=self.nv1, due_time=time(17, 0), is_completed=True, **lap)
        Task.objects.filter(pk=mac_dinh.pk).update(recurrence_parent=cu)       # kỳ đã xong, đã có kỳ sau
        phien_ban = self.goi(self.nv1, 'sync').json()['tasks_version']
        doi_gio(apps, None)
        gio = lambda t: Task.objects.get(pk=t.pk).due_time
        self.assertEqual(gio(mac_dinh), time(17, 15))
        self.assertEqual(gio(tu_doi), time(17, 30))         # đã tự đổi giờ khác thì giữ
        self.assertEqual(gio(sang), time(11, 15))
        self.assertEqual(gio(cu), time(17, 0))              # lịch sử kỳ đã xong không sửa
        self.assertNotEqual(self.goi(self.nv1, 'sync').json()['tasks_version'], phien_ban)     # máy trạm tải lại việc


class QuanTriTest(Nen):
    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser('admin', password='mk')
        kho = tempfile.TemporaryDirectory()
        self.addCleanup(kho.cleanup)
        field = BanUngDung._meta.get_field('file')
        p = mock.patch.object(field, 'storage', FileSystemStorage(location=kho.name))
        p.start()
        self.addCleanup(p.stop)

    def post(self, name, data=None, pk=None):
        return self.client.post(reverse('notes7202:' + name, args=[pk] if pk else []), data or {}, follow=True)

    def test_chi_superuser(self):
        ten = ['qt_nhan_vien', 'qt_thong_bao', 'qt_thong_ke', 'qt_gui_file', 'qt_cap_nhat', 'qt_cai_dat']
        self.client.force_login(self.gd)        # Ban Giám đốc cũng không vào được
        for t in ten:
            self.assertEqual(self.client.get(reverse('notes7202:' + t)).status_code, 403)
            self.assertEqual(self.post(t).status_code, 403)
        for t in ('qt_duyet_ip', 'qt_dang_xuat', 'qt_ket_thuc_thong_bao', 'qt_doi_phat_hanh'):
            self.assertEqual(self.post(t, pk=1).status_code, 403)
        self.client.force_login(self.admin)
        for t in ten:
            self.assertEqual(self.client.get(reverse('notes7202:' + t)).status_code, 200)

    def test_duyet_ip_bi_tu_choi(self):
        self.login('tp', 'sai', ip='10.0.0.88')
        self.assertFalse(IpBiTuChoi.objects.exists())       # sai mật khẩu thì không đề xuất IP
        self.login('tp', ip='10.0.0.99')
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('notes7202:qt_nhan_vien'), {'loc': 'ip_loi'}), '10.0.0.99')
        self.post('qt_duyet_ip', {'ip': '10.0.0.77'}, pk=self.tp.pk)
        self.assertEqual(self.login('tp', ip='10.0.0.99').status_code, 403)
        self.post('qt_duyet_ip', {'ip': '10.0.0.99'}, pk=self.tp.pk)
        self.assertEqual(self.login('tp', ip='10.0.0.99').status_code, 200)
        self.assertFalse(IpBiTuChoi.objects.exists())

    def test_khong_duyet_ip_cua_nguoi_khac(self):
        self.login('tp', ip=self.ip['nv1'])
        self.client.force_login(self.admin)
        self.assertContains(self.post('qt_duyet_ip', {'ip': self.ip['nv1']}, pk=self.tp.pk), 'đang thuộc hồ sơ')
        self.assertEqual(UserProfile.objects.get(user=self.tp).ip_address, self.ip['tp'])

    def test_online_va_dang_xuat_tu_xa(self):
        self.goi(self.nv1, 'sync')
        self.client.force_login(self.admin)
        r = self.client.get(reverse('notes7202:qt_nhan_vien'), {'loc': 'online'})
        self.assertContains(r, 'Tên nv1')
        self.assertNotContains(r, 'Tên nv2')
        self.post('qt_dang_xuat', pk=DesktopToken.objects.get(user=self.nv1).pk)
        self.assertEqual(self.goi(self.nv1, 'sync').json()['code'], 'login')

    def test_thong_bao_quan_trong(self):
        self.client.force_login(self.admin)
        self.post('qt_thong_bao', {'title': 'Nghỉ', 'content': 'Nội dung', 'room': 'KE_TOAN'})
        t = ThongBao.objects.get()
        self.assertEqual(self.goi(self.nv1, 'sync').json()['notices'][0]['title'], 'Nghỉ')
        self.assertEqual(self.goi(self.kh, 'sync').json()['notices'], [])
        self.goi(self.nv1, 'notice_read', {}, pk=t.pk)
        self.goi(self.nv1, 'notice_read', {}, pk=t.pk)
        self.goi(self.kh, 'notice_read', {}, pk=t.pk)           # ngoài phạm vi: bỏ qua
        self.assertEqual(t.da_doc.count(), 1)
        self.assertEqual(self.goi(self.nv1, 'sync').json()['notices'], [])
        r = self.client.get(reverse('notes7202:qt_thong_bao'))
        self.assertEqual(([u.username for u, _ in r.context['ds'][0].da], len(r.context['ds'][0].chua)), (['nv1'], 2))
        self.post('qt_ket_thuc_thong_bao', pk=t.pk)
        self.assertEqual(self.goi(self.nv2, 'sync').json()['notices'], [])

    def test_thong_ke_khong_tinh_viec_rieng(self):
        Task.objects.create(title='Riêng tư', created_by=self.nv1)
        Task.objects.create(title='Giao', created_by=self.tp, assigned_to=self.nv1, due_date=timezone.localdate() - timedelta(days=1))
        Task.objects.create(title='Giao', created_by=self.tp, assigned_to=self.nv1, accepted_at=timezone.now())
        Task.objects.create(title='Giao', created_by=self.tp, assigned_to=self.nv2, is_completed=True)
        self.client.force_login(self.admin)
        r = self.client.get(reverse('notes7202:qt_thong_ke'))
        self.assertEqual(r.context['tong'], {'cho_nhan': 1, 'dang_lam': 1, 'qua_han': 1, 'xong': 1})
        self.assertNotContains(r, 'Riêng tư')

    def _tai_len(self, noi_dung):
        return self.post('qt_cap_nhat', {'goi': SimpleUploadedFile('a.capnhat', noi_dung), 'notes': 'x'})

    def test_phat_hanh_ban_moi(self):
        self.assertEqual(self.goi(self.nv1, 'sync').json()['latest'], '')
        self.assertEqual(self.goi(self.nv1, 'update_download').status_code, 404)
        self.client.force_login(self.admin)
        self._tai_len(b'MZ khong phai goi')
        self.assertEqual(BanUngDung.objects.count(), 0)
        self._tai_len(goi_cap_nhat('1.9.0'))
        self._tai_len(goi_cap_nhat('1.10.0'))
        self._tai_len(goi_cap_nhat('1.10.0'))
        self.assertEqual(BanUngDung.objects.count(), 2)
        self.assertEqual(self.goi(self.nv1, 'sync').json()['latest'], '1.10.0')      # so theo số, không theo chữ
        self.assertEqual(b''.join(self.goi(self.nv1, 'update_download').streaming_content), goi_cap_nhat('1.10.0'))
        self.post('qt_doi_phat_hanh', pk=BanUngDung.objects.get(version='1.10.0').pk)
        self.assertEqual(self.goi(self.nv1, 'sync').json()['latest'], '1.9.0')
        self.assertEqual(self.goi(self.nv1, 'sync').json()['latest_notes'], '')     # chỉ báo có bản mới, không gửi nội dung

    def test_cai_dat_chung(self):
        self.client.force_login(self.admin)
        self.post('qt_cai_dat', {'mien_ip': ['PGD_P1', 'BAY_BA']})      # không tích "gửi toàn chi nhánh"
        self.assertEqual(self.login('nvpgd', ip='10.9.9.9').status_code, 200)
        self.assertEqual(self.login('tp', ip='10.9.9.9').status_code, 403)
        self.assertEqual(self.gui(self.nv1, 'room', 'ALL').status_code, 400)
        self.assertEqual(self.gui(self.nv1, 'room', 'KE_TOAN').status_code, 200)
        self.assertEqual(self.gui(self.gd, 'room', 'ALL').status_code, 200)
        self.assertEqual(self.gui(self.gd_pgd, 'room', 'ALL').status_code, 400)
        self.client.force_login(self.nv1)
        d = {'recipient_type': 'group', 'content': 'x', 'group_id': 'room:ALL'}
        self.assertEqual(self.client.post(reverse('messaging:send'), d).status_code, 403)


class HttpsTest(TestCase):
    def setUp(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        for p in (mock.patch.object(https, 'thu_muc', lambda: Path(tam.name) / 'https'), mock.patch.object(https, 'dang_chay', False)):
            p.start()
            self.addCleanup(p.stop)

    def test_chua_bat_thi_bao_cong_0(self):
        self.assertEqual(self.client.get(reverse('notes7202:https')).json(), {'cong': 0, 'van_tay': ''})

    def test_chay_va_chi_phuc_vu_api(self):
        may = https.chay(get_wsgi_application(), '127.0.0.1', 0)
        self.addCleanup(may.server_close)
        self.addCleanup(may.shutdown)
        cho = socket.create_connection(may.server_address)      # kết nối treo, không bắt tay: không được chặn máy khác
        self.addCleanup(cho.close)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE

        def goi(duong):
            c = http.client.HTTPSConnection(*may.server_address, context=ctx, timeout=5)
            c.request('GET', duong)
            van_tay = hashlib.sha256(c.sock.getpeercert(True)).hexdigest()
            r = c.getresponse()
            data = r.read()
            c.close()
            return r.status, van_tay, data

        status, van_tay, data = goi('/notes7202/api/https/')
        self.assertEqual((status, json.loads(data)), (200, {'cong': https.CONG, 'van_tay': van_tay}))
        self.assertEqual(goi('/notes7202/api/sync/')[0], 401)
        self.assertEqual(goi('/notes7202/kiem-tra-ip/')[0], 404)
        self.assertEqual(goi('/admin/')[0], 404)

    def test_xep_hang_dong_bo(self):
        """Đông máy cùng đồng bộ thì xếp hàng; yêu cầu khác (gửi file) không phải chờ theo."""
        dang, dinh, xong, khoa = [0], [0], threading.Event(), threading.Lock()

        def app(environ, start_response):
            if environ['PATH_INFO'].endswith('/sync/'):
                with khoa:
                    dang[0] += 1
                    dinh[0] = max(dinh[0], dang[0])
                xong.wait(5)
                with khoa:
                    dang[0] -= 1
            return [b'ok']
        api = https._chi_api(app)
        luong = [threading.Thread(target=api, args=({'PATH_INFO': https.DUONG + 'sync/'}, None)) for _ in range(20)]
        for t in luong:
            t.start()
        time_module.sleep(0.2)
        self.assertEqual(api({'PATH_INFO': https.DUONG + 'messages/send/'}, None), [b'ok'])
        self.assertEqual(dang[0], https.DONG_BO_CUNG_LUC)
        xong.set()
        for t in luong:
            t.join(5)
        self.assertEqual((dang[0], dinh[0]), (0, https.DONG_BO_CUNG_LUC))

    def test_giu_nguyen_chung_chi(self):
        self.assertEqual(https.van_tay(), https.van_tay())


class KhachTest(Nen):
    """Tài khoản khách: nhân viên chi nhánh khác tự đăng ký trên Notes7202, Admin duyệt."""

    def setUp(self):
        super().setUp()
        self.admin = User.objects.create_superuser('admin', password='mk')
        self.ip['khach1'] = '10.9.9.9'

    def dang_ky(self, ten='khach1', ip='10.9.9.9', **khac):
        d = {'username': ten, 'password': 'MatKhau#2027', 'ho_ten': 'Nguyễn Khách', 'don_vi': 'CN Bến Tre',
             'chuc_vu': 'Kế toán viên', 'dien_thoai': '0901234567', 'machine': 'LAPTOP-K', 'dong_y': True, **khac}
        return self.client.post(reverse('notes7202:register'), json.dumps(d), content_type='application/json', REMOTE_ADDR=ip)

    def duyet(self):
        k = TaiKhoanKhach.objects.get(user__username='khach1')
        self.client.force_login(self.admin)
        self.client.post(reverse('notes7202:qt_xu_ly_khach', args=[k.pk, 'duyet']))
        self.client.logout()
        u = User.objects.get(username='khach1')
        self.token['khach1'] = self.login('khach1', 'MatKhau#2027').json()['token']
        return u

    def test_dang_ky_cho_duyet_roi_dang_nhap(self):
        self.assertEqual(self.dang_ky().status_code, 200)
        k = TaiKhoanKhach.objects.get()
        self.assertFalse(k.user.is_active)
        self.assertEqual((k.don_vi, k.dien_thoai, k.ip, k.may), ('CN Bến Tre', '0901234567', '10.9.9.9', 'LAPTOP-K'))
        r = self.login('khach1', 'MatKhau#2027')
        self.assertEqual((r.status_code, r.json()['code']), (403, 'khach'))
        self.assertIn('chờ Admin duyệt', r.json()['error'])
        self.assertEqual(self.login('khach1', 'sai').status_code, 401)        # sai mật khẩu thì không lộ trạng thái
        self.duyet()
        # Không kiểm tra IP: laptop của khách đổi IP mỗi lần tới
        for ip in ('10.9.9.9', '10.1.2.3'):
            r = self.login('khach1', 'MatKhau#2027', ip=ip)
            self.assertEqual(r.status_code, 200)
        me = r.json()['me']
        self.assertTrue(me['guest'])
        self.assertFalse(me['can_send_all'])
        self.assertEqual(me['name'], 'Nguyễn Khách')

    def test_ho_tro_tu_xa(self):
        """Admin hỗ trợ được máy của khách; Admin giữ chức từ Trưởng phòng trở lên thì không (hai bên không thấy nhau)."""
        man_hinh_xa._phien.clear()
        self.addCleanup(man_hinh_xa._phien.clear)
        self.dang_ky()
        u = self.duyet()
        self.goi(u, 'sync', xa=1)
        self.ip['admin'] = '10.0.0.50'
        UserProfile.objects.create(user=self.admin, employee_code='ad', full_name='Quản trị', position='TRUONG_PHONG', ip_address='10.0.0.50')
        may = DesktopToken.objects.get(user=u)
        d = {'machine': may.pk, 'password': 'mk', 'reason': 'Lỗi máy in'}
        self.assertEqual(self.goi(self.admin, 'remote_machines', pk=u.pk).status_code, 400)
        self.assertEqual(self.goi(self.admin, 'remote_start', d).status_code, 400)
        self.assertEqual(self.goi(u, 'remote_ask', {'reason': 'Lỗi máy in'}).status_code, 400)
        UserProfile.objects.filter(user=self.admin).update(position='NHAN_VIEN')
        self.assertEqual(self.goi(u, 'remote_ask', {'reason': 'Lỗi máy in'}).json()['admins'], ['Quản trị'])
        self.assertEqual([m['id'] for m in self.goi(self.admin, 'remote_machines', pk=u.pk).json()['machines']], [may.pk])
        self.assertEqual(self.goi(self.admin, 'remote_start', d).status_code, 200)
        self.assertEqual(self.goi(u, 'sync', xa=1).json()['remote']['by'], 'Quản trị')
        self.assertEqual(self.goi(u, 'remote_machines', pk=self.nv1.pk).status_code, 403)     # khách không kết nối được vào máy ai
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse('notes7202:qt_tu_xa')), 'Khách · CN Bến Tre')

    def test_dang_ky_sai(self):
        self.assertEqual(self.dang_ky(dong_y=False).status_code, 400)
        self.assertEqual(self.dang_ky(dien_thoai='12345').status_code, 400)
        self.assertEqual(self.dang_ky(ten='có dấu').status_code, 400)
        self.assertEqual(self.dang_ky(ten='NV1').status_code, 400)           # trùng tài khoản đã có (khác hoa thường)
        self.assertEqual(self.dang_ky(password='123').status_code, 400)
        self.assertEqual(self.dang_ky(ho_ten='').status_code, 400)
        self.assertFalse(TaiKhoanKhach.objects.exists())
        for i in range(3):
            self.assertEqual(self.dang_ky(ten=f'k{i}x').status_code, 200)
        self.assertEqual(self.dang_ky(ten='k9x').status_code, 429)          # mỗi máy 3 đơn một giờ
        self.assertEqual(self.dang_ky(ten='k9x', ip='10.9.9.8').status_code, 200)

    def test_khoa_thi_dang_xuat_ngay(self):
        self.dang_ky()
        u = self.duyet()
        self.assertEqual(self.goi(u, 'sync').status_code, 200)
        self.client.force_login(self.admin)
        self.client.post(reverse('notes7202:qt_xu_ly_khach', args=[u.khach.pk, 'khoa']))
        self.client.logout()
        self.assertEqual(self.goi(u, 'sync').status_code, 401)
        self.assertIn('khóa', self.login('khach1', 'MatKhau#2027').json()['error'])
        k = TaiKhoanKhach.objects.get()
        self.assertEqual((k.trang_thai, k.xu_ly_boi), (TaiKhoanKhach.KHOA, self.admin))

    def test_tu_choi_xoa_het(self):
        self.dang_ky()
        k = TaiKhoanKhach.objects.get()
        self.client.force_login(self.admin)
        r = self.client.get(reverse('notes7202:qt_khach'))
        self.assertContains(r, 'Nguyễn Khách')
        self.assertContains(r, '<span class="badge bg-danger">1</span>', html=True)
        self.client.post(reverse('notes7202:qt_xu_ly_khach', args=[k.pk, 'xoa']))
        self.assertFalse(User.objects.filter(username='khach1').exists())

    def test_chi_admin_xu_ly(self):
        self.dang_ky()
        k = TaiKhoanKhach.objects.get()
        self.client.force_login(self.gd)
        self.assertEqual(self.client.get(reverse('notes7202:qt_khach')).status_code, 403)
        self.assertEqual(self.client.post(reverse('notes7202:qt_xu_ly_khach', args=[k.pk, 'duyet'])).status_code, 403)
        self.assertFalse(User.objects.get(username='khach1').is_active)

    def test_khong_vao_duoc_trang_web(self):
        self.dang_ky()
        self.duyet()
        r = self.client.post(reverse('login'), {'username': 'khach1', 'password': 'MatKhau#2027'})
        self.assertNotIn('_auth_user_id', self.client.session)
        self.assertContains(r, 'chỉ dùng trên Notes7202')

    def test_an_voi_truong_phong_tro_len(self):
        self.dang_ky()
        k = self.duyet()
        ten = lambda u: {n['name'] for n in self.goi(u, 'directory').json()['people']}
        # Khách không thấy Giám đốc, Trưởng phòng, Giám đốc PGD; vẫn thấy nhân viên
        self.assertEqual(ten(k) & {'Tên gd', 'Tên tp', 'Tên gdpgd'}, set())
        self.assertTrue({'Tên nv1', 'Tên nvpgd'} <= ten(k))
        self.assertNotIn('Nguyễn Khách', ten(self.tp))
        self.assertNotIn('Nguyễn Khách', ten(self.gd))
        n = next(n for n in self.goi(self.nv1, 'directory').json()['people'] if n['name'] == 'Nguyễn Khách')
        self.assertEqual((n['room'], n['position'], n['guest']), ('', 'Khách · CN Bến Tre · Kế toán viên', True))
        # Không nhắn được cho nhau, cả chiều ngược lại và trên web
        self.assertEqual(self.gui(k, 'user', self.tp.pk).status_code, 400)
        self.assertEqual(self.gui(self.gd, 'user', k.pk).status_code, 400)
        self.client.force_login(self.tp)
        r = self.client.post(reverse('messaging:send'), {'recipient_type': 'user', 'recipient_id': k.pk, 'content': 'x'})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.gui(k, 'user', self.nv1.pk).status_code, 200)
        self.assertEqual(self.gui(self.nv1, 'user', k.pk).status_code, 200)
        # Không giao việc cho khách được nếu là Ban Giám đốc
        self.assertNotIn(k, assignable_users(self.gd))
        self.assertIn(k, assignable_users(self.admin))

    def test_khong_nhan_tin_phong_toan_chi_nhanh(self):
        self.dang_ky()
        k = self.duyet()
        self.gui(self.nv1, 'room', 'ALL', 'tin toàn chi nhánh')
        ThongBao.objects.create(title='TB', content='nội dung', room='ALL', created_by=self.admin)
        r = self.goi(k, 'sync').json()
        self.assertEqual((r['messages'], r['notices']), ([], []))
        self.assertEqual(self.gui(k, 'room', 'ALL').status_code, 400)
        self.assertEqual(self.gui(k, 'room', 'KE_TOAN').status_code, 400)
        # Tin toàn chi nhánh không tính khách là người nhận
        tin = Message.objects.get()
        tong = next(x['tong'] for x in self.goi(self.nv1, 'sync').json()['sent'] if x['id'] == tin.pk)
        self.assertEqual(tong, User.objects.filter(is_active=True, khach__isnull=True).count() - 1)

    def test_khach_tu_ghi_viec(self):
        self.dang_ky()
        k = self.duyet()
        self.assertEqual(self.goi(k, 'task_create', {'title': 'Việc của khách'}).status_code, 200)
        self.assertEqual([v['title'] for v in self.viec(k)], ['Việc của khách'])
        self.assertEqual(self.goi(k, 'task_create', {'title': 'x', 'assignees': [self.nv1.pk]}).status_code, 403)


class AnhDaiDienTest(Nen):
    def setUp(self):
        super().setUp()
        kho = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)       # FileResponse còn giữ file trên Windows
        self.addCleanup(kho.cleanup)
        for ten in ('lon', 'nho'):
            p = mock.patch.object(AnhDaiDien._meta.get_field(ten), 'storage', FileSystemStorage(location=kho.name))
            p.start()
            self.addCleanup(p.stop)
        self.kho = Path(kho.name)

    def anh(self, w=400, h=300, exif=False):
        b = io.BytesIO()
        a = Image.new('RGB', (w, h), 'red')
        kw = {}
        if exif:
            e = Image.Exif()
            e[0x010F] = 'MayAnhBiMat'
            kw['exif'] = e
        a.save(b, 'JPEG', **kw)
        return base64.b64encode(b.getvalue()).decode()

    def test_dat_xem_go(self):
        r = self.goi(self.nv1, 'avatar_set', {'image': self.anh(exif=True)})
        self.assertEqual(r.status_code, 200)
        v = r.json()['avatar']
        self.assertGreater(v, 0)
        n = next(n for n in self.goi(self.nv2, 'directory').json()['people'] if n['id'] == self.nv1.pk)
        self.assertEqual(n['avatar'], v)
        self.assertEqual(self.goi(self.nv1, 'directory').json()['me']['avatar'], v)
        for s, co in (('', 64), ('lon', 256)):
            r = self.goi(self.nv2, 'avatar', pk=self.nv1.pk, s=s)
            self.assertEqual(r.status_code, 200)
            data = b''.join(r.streaming_content)
            r.close()
            with Image.open(io.BytesIO(data)) as a:
                self.assertEqual(a.size, (co, co))
                self.assertNotIn(0x010F, a.getexif())        # lưu lại nên bỏ hết EXIF
        cu = set(self.kho.iterdir())
        self.goi(self.nv1, 'avatar_set', {'image': self.anh(100, 500)})
        self.assertEqual(len(set(self.kho.iterdir())), 2)       # ảnh cũ đã xóa
        self.assertFalse(cu & set(self.kho.iterdir()))
        self.goi(self.nv1, 'avatar_delete', {})
        self.assertEqual(list(self.kho.iterdir()), [])
        self.assertEqual(self.goi(self.nv2, 'avatar', pk=self.nv1.pk).status_code, 404)

    def test_anh_khong_hop_le(self):
        self.assertEqual(self.goi(self.nv1, 'avatar_set', {'image': base64.b64encode(b'GIF89a...').decode()}).status_code, 400)
        self.assertEqual(self.goi(self.nv1, 'avatar_set', {'image': 'khong-phai-base64!'}).status_code, 400)

    def test_doi_anh_thi_doi_phien_ban_dong_bo(self):
        av = self.goi(self.nv2, 'sync').json()['av']
        self.goi(self.nv1, 'avatar_set', {'image': self.anh()})
        self.assertNotEqual(self.goi(self.nv2, 'sync').json()['av'], av)

    def test_admin_go_anh(self):
        self.goi(self.nv1, 'avatar_set', {'image': self.anh()})
        admin = User.objects.create_superuser('admin', password='mk')
        self.client.force_login(self.nv2)
        self.assertEqual(self.client.post(reverse('notes7202:qt_xoa_anh', args=[self.nv1.pk])).status_code, 403)
        self.client.force_login(admin)
        r = self.client.get(reverse('notes7202:qt_nhan_vien'))
        self.assertContains(r, reverse('notes7202:qt_xem_anh', args=[self.nv1.pk]))
        self.assertEqual(self.client.get(reverse('notes7202:qt_xem_anh', args=[self.nv1.pk])).status_code, 200)
        self.client.post(reverse('notes7202:qt_xoa_anh', args=[self.nv1.pk]), {'ve': 'https://ngoai.example/'})
        self.assertFalse(AnhDaiDien.objects.exists())

    def test_khach_va_cap_cao_khong_xem_anh_nhau(self):
        u = User.objects.create_user('khach1', password='mk')
        TaiKhoanKhach.objects.create(user=u, ho_ten='K', don_vi='CN', dien_thoai='0900000000',
                                     trang_thai=TaiKhoanKhach.DUYET, dong_y_luc=timezone.now())
        self.ip['khach1'] = '10.9.9.9'
        self.goi(self.tp, 'avatar_set', {'image': self.anh()})
        self.assertEqual(self.goi(u, 'avatar', pk=self.tp.pk).status_code, 404)
        self.assertEqual(self.goi(self.nv1, 'avatar', pk=self.tp.pk).status_code, 200)


class ChungTuTest(Nen):
    """Thẻ giao/nhận chứng từ trên Notes7202: lấy từ trạng thái bìa, nút bấm dùng chung quy tắc với trang web."""

    def setUp(self):
        super().setUp()
        UserProfile.objects.filter(user=self.kh).update(job_function='HAU_KIEM_VIEN')
        self.kh = User.objects.get(pk=self.kh.pk)
        self.bias = [BiaChungTu.objects.create(branch='HOI_SO', so_ho_so=f'7202-{i}', ngay_chung_tu=d, gdv=self.nv1,
                                               user_ipcas='X', trang_thai_gn='gdv_giu')
                     for i, d in enumerate([date(2026, 12, 26), date(2026, 12, 27), date(2026, 12, 27)])]
        self.ids = [b.pk for b in self.bias]

    def the(self, u, docs=''):
        return self.goi(u, 'sync', docs=docs).json()

    def bam(self, u, action, reason='', ids=None):
        return self.goi(u, 'docs_act', {'action': action, 'ids': ids or self.ids, 'reason': reason})

    def test_luong_ksv(self):
        self.assertEqual(self.the(self.tp)['docs'], [])
        thuc_hien(self.nv1, 'giao_ksv', self.ids, nguoi_nhan=self.tp)
        r = self.the(self.tp)
        [t] = r['docs']
        self.assertIn('Tên nv1 giao chứng từ ngày 26/12, 27/12 (2 tập)', t['title'])
        self.assertEqual((t['status_text'], t['remind'], [a['code'] for a in t['actions']]), ('Chờ bạn nhận', True, ['ksv_nhan', 'ksv_tra']))
        self.assertEqual(sorted(t['ids']), sorted(self.ids))
        self.assertNotIn('docs', self.the(self.tp, docs=r['docs_version']))      # không đổi thì không gửi lại
        self.assertNotIn('docs', self.goi(self.tp, 'sync').json())               # ứng dụng bản cũ

        # Người khác bấm thì bỏ qua hết; hành động cần chọn người nhận thì không làm trên Notes7202
        self.assertEqual(len(self.bam(self.nv2, 'ksv_nhan').json()['skipped']), 3)
        self.assertEqual(self.bam(self.nv1, 'giao_hk').status_code, 400)
        self.assertEqual(sorted(self.bam(self.tp, 'ksv_nhan').json()['ok']), ['7202-0', '7202-1', '7202-2'])
        self.assertTrue(BiaGiaoNhanLog.objects.filter(hanh_dong='KSV đã nhận (Notes7202)').count() == 3)
        [t] = self.the(self.tp)['docs']
        self.assertEqual((t['status'], t['remind'], t['actions'][0]['code']), ('ksv_dang_ky', False, 'ksv_ky'))

        # Trả lại phải có lý do; GDV thấy thẻ kèm lý do
        self.assertEqual(self.bam(self.tp, 'ksv_tra', ids=self.ids[:1]).status_code, 400)
        self.bam(self.tp, 'ksv_tra', 'Thiếu chữ ký khách hàng', ids=self.ids[:1])
        the_gdv = {t['status']: t for t in self.the(self.nv1)['docs']}
        self.assertEqual(the_gdv['gdv_giu']['title'], 'Tên tp trả lại chứng từ ngày 26/12')
        self.assertEqual(the_gdv['gdv_giu']['reasons'], ['Thiếu chữ ký khách hàng'])
        self.assertEqual(the_gdv['gdv_giu']['actions'], [])
        # Ký xong: GDV có thẻ đem Giám đốc ký
        self.bam(self.tp, 'ksv_ky', ids=self.ids[1:])
        the_gdv = {t['status']: t for t in self.the(self.nv1)['docs']}
        self.assertEqual(the_gdv['cho_gd_ky']['title'], 'Tên tp đã ký chứng từ ngày 27/12 (2 tập)')
        self.assertEqual(self.the(self.tp)['docs'], [])
        # GDV giao lại KSV thì thẻ "trả lại" mất
        thuc_hien(self.nv1, 'giao_ksv', self.ids[:1], nguoi_nhan=self.tp)
        self.assertNotIn('gdv_giu', {t['status'] for t in self.the(self.nv1)['docs']})

    def test_luong_hau_kiem(self):
        for b in self.bias:
            b.trang_thai_gn = 'cho_gd_ky'
            b.save()
        thuc_hien(self.nv1, 'giao_hk', self.ids, nguoi_nhan=self.kh)
        [t] = self.the(self.kh)['docs']
        self.assertEqual([a['code'] for a in t['actions']], ['hk_nhan', 'hk_hoan_thanh', 'hk_tra'])
        self.assertIn('giao Hậu kiểm', t['title'])
        self.bam(self.kh, 'hk_nhan', ids=self.ids[2:])
        self.bam(self.kh, 'hk_hoan_thanh', ids=self.ids[2:])
        self.assertEqual(BiaChungTu.objects.get(pk=self.ids[2]).trang_thai_gn, 'hoan_thanh')
        self.bam(self.kh, 'hk_tra', 'Sai số tờ', ids=self.ids[:1])
        self.bam(self.kh, 'hk_tra', 'Thiếu bảng kê', ids=self.ids[1:2])
        [t] = self.the(self.nv1)['docs']
        self.assertEqual((t['status'], t['title']), ('hk_tra_sua', 'Tên kh trả sửa chứng từ ngày 26/12, 27/12'))
        # Lý do khác nhau thì ghi kèm ngày; cùng một lý do cho cả thẻ thì chỉ ghi lý do
        self.assertEqual(sorted(t['reasons']), ['Sai số tờ (ngày 26/12)', 'Thiếu bảng kê (ngày 27/12)'])
        self.assertEqual(self.the(self.kh)['docs'], [])


class TuXaTest(Nen, TransactionTestCase):
    """Hỗ trợ từ xa. Kênh chuyển tiếp chạy trên cổng HTTPS thật, luồng riêng nên cần TransactionTestCase."""

    # Nen là TestCase: trả lại cách dọn dữ liệu của TransactionTestCase để luồng khác thấy được dữ liệu
    _fixture_setup = TransactionTestCase._fixture_setup
    _fixture_teardown = TransactionTestCase._fixture_teardown

    @classmethod
    def setUpClass(cls):
        TransactionTestCase.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        TransactionTestCase.tearDownClass.__func__(cls)

    def setUp(self):
        super().setUp()
        man_hinh_xa._phien.clear()
        self.admin = self._nv('admin', 'HOI_SO', 'KE_TOAN', 'NHAN_VIEN')
        User.objects.filter(pk=self.admin.pk).update(is_superuser=True)
        # Mọi máy trong test nối từ 127.0.0.1
        UserProfile.objects.all().update(ip_address='127.0.0.1')
        self.ip = dict.fromkeys(self.ip, '127.0.0.1')
        CaiDatChung.objects.create(pk=1, cho_tu_xa=True)
        self.goi(self.nv1, 'sync', xa=1)
        self.may = DesktopToken.objects.get(user=self.nv1)
        man_hinh_xa.cho_phep(self.may, [self.admin.pk])

    def bat_dau(self, u=None, **sua):
        return self.goi(u or self.admin, 'remote_start', {'machine': self.may.pk, 'password': 'mk', 'reason': 'Lỗi máy in', **sua})

    def cong(self):
        tam = tempfile.TemporaryDirectory()
        self.addCleanup(tam.cleanup)
        for p in (mock.patch.object(https, 'thu_muc', lambda: Path(tam.name) / 'https'), mock.patch.object(https, 'dang_chay', False)):
            p.start()
            self.addCleanup(p.stop)
        may = https.chay(get_wsgi_application(), '127.0.0.1', 0)
        self.addCleanup(may.server_close)
        self.addCleanup(may.shutdown)
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE

        def mo(ve):
            s = ctx.wrap_socket(socket.create_connection(may.server_address, timeout=5))
            self.addCleanup(s.close)
            s.sendall(f'GET {man_hinh_xa.DUONG} HTTP/1.1\r\nX-Ve: {ve}\r\n\r\n'.encode())
            dau = b''
            while not dau.endswith(b'\r\n\r\n'):
                dau += s.recv(1)
            return int(dau.split()[1]), man_hinh_xa._Dau(s)     # đọc và ghi từ hai luồng
        return mo

    def doc(self, s, n):
        b = b''
        while len(b) < n:
            x = s.doc(5)
            if not x:
                break
            b += x
        return b

    def cho(self, dieu_kien):
        for _ in range(100):
            if dieu_kien():
                return
            time_module.sleep(0.05)
        self.fail('chờ quá lâu')

    def test_nho_ho_tro(self):
        cache.clear()
        def nho(u=None, reason='Máy in  không ra giấy'):
            return self.goi(u or self.nv1, 'remote_ask', {'reason': reason})
        self.assertIn('Chưa có Admin', nho().json()['error'])       # Admin chưa mở ứng dụng
        self.goi(self.admin, 'sync')
        self.goi(self.tp, 'sync')
        self.assertIn('Nhập nội dung', nho(reason='  ').json()['error'])
        r = nho()                                                   # lần bị từ chối ở trên không tính vào hạn 1 phút
        self.assertEqual((r.status_code, r.json()['admins']), (200, ['Tên admin']))
        self.assertEqual([(m.sender, m.recipient, m.content) for m in Message.objects.all()],
                         [(self.nv1, self.admin, 'Nhờ hỗ trợ từ xa: Máy in không ra giấy')])
        self.assertEqual(nho().status_code, 429)
        self.assertEqual(nho(self.nv2).status_code, 200)            # người khác không bị chặn theo
        self.assertIn('Chưa có Admin', nho(self.admin).json()['error'])
        CaiDatChung.objects.update(cho_tu_xa=False)
        self.assertIn('đang tắt', nho(self.tp).json()['error'])
        self.assertEqual(Message.objects.count(), 2)

    def test_chi_ket_noi_khi_co_yeu_cau(self):
        cache.clear()
        admin2 = self._nv('admin2', 'HOI_SO', 'KE_TOAN', 'NHAN_VIEN')
        User.objects.filter(pk=admin2.pk).update(is_superuser=True)
        UserProfile.objects.filter(user=admin2).update(ip_address='127.0.0.1')
        self.ip['admin2'] = '127.0.0.1'
        self.goi(self.nv1, 'sync', xa=1)
        self.goi(self.nv2, 'sync', xa=1)
        self.goi(self.admin, 'sync')
        self.assertIn('chưa gửi yêu cầu', self.goi(self.admin, 'remote_machines', pk=self.nv1.pk).json()['error'])
        self.assertIn('chưa gửi yêu cầu', self.bat_dau().json()['error'])
        self.assertFalse(PhienTuXa.objects.exists())
        self.assertNotIn('remote', self.goi(self.nv1, 'sync', xa=1).json())
        self.goi(self.nv1, 'remote_ask', {'reason': 'Lỗi máy in'})
        self.goi(admin2, 'sync')                                    # mở ứng dụng sau khi yêu cầu đã gửi: không nhận được
        self.assertIn('chưa gửi yêu cầu', self.bat_dau(admin2).json()['error'])
        may2 = DesktopToken.objects.get(user=self.nv2)
        self.assertIn('chưa gửi yêu cầu', self.bat_dau(machine=may2.pk).json()['error'])      # máy của người khác
        self.assertEqual([m['id'] for m in self.goi(self.admin, 'remote_machines', pk=self.nv1.pk).json()['machines']], [self.may.pk])
        self.assertEqual(self.bat_dau().status_code, 200)
        man_hinh_xa._phien.clear()
        with mock.patch('django.core.cache.backends.locmem.time.time', return_value=time_module.time() + man_hinh_xa.HAN_YEU_CAU * 60 + 1):
            self.assertFalse(man_hinh_xa.duoc_phep(self.may.pk, self.admin.pk))             # hết hạn

    def test_ai_duoc_ket_noi(self):
        self.assertEqual(self.goi(self.admin, 'remote_machines', pk=self.nv1.pk).json()['machines'], [{'id': self.may.pk, 'name': 'PC'}])
        self.assertEqual(self.goi(self.tp, 'remote_machines', pk=self.nv1.pk).status_code, 403)
        self.assertEqual(self.bat_dau(self.gd).status_code, 403)
        self.assertIn('mật khẩu', self.bat_dau(password='sai').json()['error'])
        self.assertIn('lý do', self.bat_dau(reason=' ').json()['error'])
        self.goi(self.nv2, 'sync')      # bản cũ, chưa biết hỗ trợ từ xa
        self.assertEqual(self.goi(self.admin, 'remote_machines', pk=self.nv2.pk).status_code, 400)
        self.assertEqual(self.bat_dau(machine=DesktopToken.objects.get(user=self.nv2).pk).status_code, 400)
        CaiDatChung.objects.update(cho_tu_xa=False)
        self.assertIn('đang tắt', self.bat_dau().json()['error'])
        self.assertEqual(PhienTuXa.objects.count(), 0)

    def test_sai_mat_khau_nhieu_lan_thi_khoa(self):
        for _ in range(5):
            self.bat_dau(password='sai')
        self.assertEqual(self.bat_dau().status_code, 429)

    def test_chi_dung_may_nhan_yeu_cau(self):
        self.assertNotIn('remote', self.goi(self.nv1, 'sync', xa=1).json())
        self.bat_dau()
        self.assertNotIn('remote', self.goi(self.nv2, 'sync', xa=1).json())
        r = self.goi(self.nv1, 'sync', xa=1).json()['remote']
        self.assertEqual((r['by'], r['reason'], r['seconds']), ('Tên admin', 'Lỗi máy in', 10))
        self.assertIn('phiên hỗ trợ khác', self.bat_dau().json()['error'])

    def test_hai_chieu_va_nhat_ky(self):
        mo = self.cong()
        ve = self.bat_dau().json()['ticket']
        ma, a = mo(ve)
        self.assertEqual(ma, 101)
        self.assertEqual(mo(ve)[0], 403)            # vé chỉ dùng một lần
        self.assertEqual(mo('bay-ba')[0], 403)
        ma, b = mo(self.goi(self.nv1, 'sync', xa=1).json()['remote']['ticket'])
        self.assertEqual(ma, 101)
        self.assertNotIn('remote', self.goi(self.nv1, 'sync', xa=1).json())
        b.ghi(b'S')                             # Admin chỉ gửi sau khi nhận được hình đầu tiên
        self.assertEqual(self.doc(a, 1), b'S')
        # Hai chiều cùng lúc, gói lớn
        hinh, phim = bytes(range(256)) * 12000, b'phim' * 20000
        nhan = {}
        luong = [threading.Thread(target=f) for f in (
            lambda: b.ghi(hinh), lambda: a.ghi(phim),
            lambda: nhan.update(a=self.doc(a, len(hinh))), lambda: nhan.update(b=self.doc(b, len(phim))))]
        for t in luong:
            t.start()
        for t in luong:
            t.join(20)
        self.assertTrue(nhan['a'] == hinh and nhan['b'] == phim)
        self.assertTrue(man_hinh_xa.duoc_phep(self.may.pk, self.admin.pk))
        b.dong()                                    # người dùng bấm Dừng
        goi = self.doc(a, 1000)                     # đọc tới khi máy chủ ngắt
        self.assertEqual((goi[:1], int.from_bytes(goi[1:5], 'big'), goi[5:].decode()), (b'X', len(goi) - 5, 'Người dùng dừng'))
        nk = PhienTuXa.objects.get()
        self.assertEqual((nk.admin, nk.user, nk.may, nk.ly_do, nk.ket_qua), (self.admin, self.nv1, 'PC', 'Lỗi máy in', 'Người dùng dừng'))
        self.assertTrue(nk.bat_dau and nk.ket_thuc)
        self.assertEqual(man_hinh_xa._phien, {})
        self.assertIn('chưa gửi yêu cầu', self.bat_dau().json()['error'])       # đã Dừng: phải có yêu cầu mới
        self.client.force_login(User.objects.get(pk=self.admin.pk))
        self.assertContains(self.client.get(reverse('notes7202:qt_tu_xa')), 'Lỗi máy in')

    def test_tu_choi(self):
        mo = self.cong()
        r = self.bat_dau().json()
        _, a = mo(r['ticket'])
        self.goi(self.nv2, 'remote_refuse', {}, pk=r['id'])     # người khác không từ chối hộ được
        self.assertIn(r['id'], man_hinh_xa._phien)
        self.goi(self.nv1, 'remote_refuse', {}, pk=r['id'])
        self.assertIn('từ chối', self.doc(a, 200)[5:].decode())
        self.assertIsNone(PhienTuXa.objects.get().bat_dau)
        self.assertIn('chưa gửi yêu cầu', self.bat_dau().json()['error'])

    def test_admin_ngat_va_may_khong_tra_loi(self):
        mo = self.cong()
        _, a = mo(self.bat_dau().json()['ticket'])
        a.dong()
        self.cho(lambda: not man_hinh_xa._phien)
        self.assertEqual(PhienTuXa.objects.get().ket_qua, 'Admin hủy trước khi kết nối')
        with mock.patch.object(man_hinh_xa, 'CHO_KET_NOI', 1):
            _, a = mo(self.bat_dau().json()['ticket'])
            self.assertIn('không trả lời', self.doc(a, 200)[5:].decode())

    def test_ve_gan_voi_ip(self):
        mo = self.cong()
        ve = self.bat_dau().json()['ticket']
        next(iter(man_hinh_xa._phien.values())).ip['admin'] = '10.0.0.77'
        self.assertEqual(mo(ve)[0], 403)
