import base64
import hashlib
import http.client
import io
import json
import socket
import ssl
import tempfile
import uuid
from datetime import time, timedelta
from pathlib import Path
from unittest import mock

from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.files.storage import FileSystemStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.wsgi import get_wsgi_application
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from messaging import tep
from messaging.models import Message, NhatKyTep
from tasks.models import Task
from tasks.phong import assignable_users, phong_cua
from templates_app.models import UserProfile

from . import https
from .models import BanUngDung, CaiDatChung, DesktopToken, IpBiTuChoi, ThongBao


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

    def test_danh_sach_online(self):
        self.goi(self.nv1, 'sync')
        self.assertEqual(self.goi(self.tp, 'sync').json()['online'], sorted([self.tp.pk, self.nv1.pk]))
        self.goi(self.nv1, 'logout', {})
        self.assertEqual(self.goi(self.tp, 'sync').json()['online'], [self.tp.pk])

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
        self.assertEqual(self.goi(self.nv1, 'sync').json()['latest_notes'], 'x')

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

    def test_giu_nguyen_chung_chi(self):
        self.assertEqual(https.van_tay(), https.van_tay())
