import json
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Count, Max, Q
from django.http import FileResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from messaging.hinh_anh import CHU_THAY_ANH, doc_anh, tra_anh
from messaging.models import CAM_XUC, CamXuc, Message, MessageRead
from messaging.tep import CHU_THAY_TEP, TEP_TOI_DA, con_tep, ghi_nhat_ky, han_tep, loi_tep, ten_luu, ten_sach, tra_tep, xoa_qua_han
from messaging.views import _inbox_qs, tin_xem_duoc
from tasks.forms import TaskForm
from tasks.models import Task
from tasks.phong import ALL, PHONG, assignable_users, phong_cua
from tasks.views import accept, generate_due_recurring_tasks, set_completed
from templates_app.models import UserProfile

from . import https
from .auth import api, dang_nhap, kiem_tra_ip, loi, nguoi_dung_app
from .models import BanUngDung, CaiDatChung, DaNhanTin, ThongBao, ThongBaoDaDoc, duoc_gui_toan_chi_nhanh

# Tăng số này khi API đổi không tương thích; ứng dụng cũ hơn sẽ báo người dùng cập nhật
PHIEN_BAN_TOI_THIEU = 1
SO_TIN_MOI_LAN = 200
SO_TIN_CAM_XUC = 2000         # cảm xúc của bấy nhiêu tin gần nhất mà người dùng thấy được
SO_TIN_TRANG_THAI = 100       # số tin đã gửi gần nhất được báo "Đã nhận", "Đã đọc"
DAI_TOI_DA = 5000


def _gio(t):
    return timezone.localtime(t).strftime('%Y-%m-%d %H:%M') if t else ''


def _ten(user):
    if user is None:
        return ''
    profile = getattr(user, 'profile', None)
    return (profile and profile.full_name) or user.get_full_name() or user.username


def _toi(user):
    people = assignable_users(user)
    return {
        'id': user.pk,
        'name': _ten(user),
        'room': phong_cua(user),
        'admin': user.is_superuser,
        'can_send_all': duoc_gui_toan_chi_nhanh(user),
        'assignable': [] if people is None else list(people.exclude(pk=user.pk).values_list('pk', flat=True)),
    }


# ---------- Đăng nhập ----------

@csrf_exempt
def login_api(request):
    if request.method != 'POST':
        return loi('Sai phương thức.', 405)
    try:
        data = json.loads(request.body)
        username, password, machine = str(data['username']).strip(), str(data['password']), str(data.get('machine', ''))
    except (ValueError, KeyError, TypeError):
        return loi('Dữ liệu không hợp lệ.')
    ket_qua = dang_nhap(username, password, machine, request.META['REMOTE_ADDR'])
    if isinstance(ket_qua, JsonResponse):
        return ket_qua
    token, user = ket_qua
    return JsonResponse({'token': token, 'me': _toi(user)})


@api('POST')
def logout_api(request):
    request.desktop_token.delete()
    return JsonResponse({'ok': True})


# ---------- Danh bạ ----------

@api('GET')
def directory_api(request):
    """
    Chỉ trả về tên, chức vụ, phòng — không trả về IP, số điện thoại hay thông tin cá nhân khác.
    Xếp theo chức vụ (Giám đốc, Phó Giám đốc, Trưởng phòng, ...) rồi theo tên: ứng dụng giữ nguyên thứ tự này.
    """
    people = []
    thu_tu = {ma: i for i, (ma, _) in enumerate(UserProfile.POSITION_CHOICES)}
    for u in sorted(User.objects.filter(is_active=True).select_related('profile').order_by('profile__full_name', 'username'),
                    key=lambda u: thu_tu.get(getattr(getattr(u, 'profile', None), 'position', ''), len(thu_tu))):
        profile = getattr(u, 'profile', None)
        people.append({
            'id': u.pk, 'name': _ten(u), 'room': phong_cua(u),
            'position': profile.get_position_display() if profile and profile.position else '',
        })
    return JsonResponse({
        'me': _toi(request.user),
        'rooms': [{'code': k, 'name': v} for k, v in PHONG.items()],
        'people': people,
    })


# ---------- Đồng bộ ----------

def _viec_cua(user):
    return Task.objects.filter(Q(created_by=user) | Q(assigned_to=user)).filter(
        Q(is_completed=False) | Q(completed_at__gte=timezone.now() - timedelta(days=30)))


def _viec_json(t):
    return {
        'id': t.pk,
        'title': t.title,
        'description': t.description or '',
        'due_date': t.due_date.isoformat() if t.due_date else '',
        'due_time': t.due_time.strftime('%H:%M') if t.due_time else '',
        'remind_before': t.remind_before,
        'urgent': t.priority == Task.PRIORITY_URGENT,
        'recurring': t.recurring_type,
        'recurring_days': t.recurring_days,
        'status': t.status,
        'accepted_at': _gio(t.accepted_at),
        'completed_at': _gio(t.completed_at),
        'created_by': t.created_by_id,
        'created_by_name': _ten(t.created_by),
        'assigned_to': t.assigned_to_id,
        'assigned_to_name': _ten(t.assigned_to),
    }


def _tin_json(m):
    if m.recipient_room:
        to_type, to, to_name = 'room', m.recipient_room, m.display_recipient
    elif m.recipient_group_id:
        to_type, to, to_name = 'group', str(m.recipient_group_id), m.display_recipient
    else:
        to_type, to, to_name = 'user', str(m.recipient_id or ''), _ten(m.recipient)
    return {
        'id': m.pk, 'client_id': m.client_id or '',
        'from': m.sender_id, 'from_name': _ten(m.sender),
        'to_type': to_type, 'to': to, 'to_name': to_name,
        'subject': m.subject, 'content': m.content, 'image': bool(m.image), 'time': _gio(m.created_at),
        'file': m.file_name, 'file_size': m.file_size, 'file_until': _gio(han_tep(m)) if m.file else '',
    }


def _ghi_da_nhan(user, since):
    """Ứng dụng xin tin sau `since` nghĩa là mọi tin tới `since` đã nằm trên máy đó. Chỉ ghi khi có tin mới."""
    cu = DaNhanTin.objects.filter(user=user).values_list('tin_cuoi', flat=True).first() or 0
    if since > cu and Message.objects.filter(pk=since).exists():
        # Một câu lệnh ghi duy nhất: update_or_create đọc rồi mới ghi, hai máy cùng lúc thì SQLite báo "database is locked"
        DaNhanTin.objects.bulk_create([DaNhanTin(user=user, tin_cuoi=since)], update_conflicts=True, unique_fields=['user'], update_fields=['tin_cuoi'])


def _nguoi_nhan(m, nhan_vien):
    """Những người (trừ người gửi) nhận tin riêng hoặc tin phòng m; nhan_vien = [(user, mã phòng)]."""
    return [u for u, p in nhan_vien if u.pk != m.sender_id and (u.pk == m.recipient_id or m.recipient_room and m.recipient_room in (ALL, p))]


def _nhan_vien():
    return [(u, phong_cua(u)) for u in User.objects.filter(is_active=True).select_related('profile')]


def _phong_nhan_vien():
    """[(id, mã phòng)] của mọi nhân viên. Mỗi lần đồng bộ đều cần nên nhớ 60 giây."""
    return cache.get_or_set('notes7202-phong-nv', lambda: [(u.pk, p) for u, p in _nhan_vien()], 60)


def _trang_thai_tin(user):
    """Số người đã nhận, đã đọc / tổng của các tin user gửi gần đây; tin riêng kèm giờ đọc."""
    tin = list(Message.objects.filter(sender=user, recipient_group=None).order_by('-pk')
               .values_list('pk', 'recipient_id', 'recipient_room')[:SO_TIN_TRANG_THAI])
    if not tin:
        return []
    doc = {}
    for pk, u, luc in MessageRead.objects.filter(message__in=[t[0] for t in tin]).values_list('message_id', 'user_id', 'read_at'):
        doc.setdefault(pk, {})[u] = luc
    da_nhan = dict(DaNhanTin.objects.values_list('user_id', 'tin_cuoi'))
    nhan_vien = _phong_nhan_vien()
    kq = []
    for pk, rieng, phong in tin:
        nguoi = [u for u, p in nhan_vien if u != user.pk and (u == rieng or phong and phong in (ALL, p))]
        da_doc = doc.get(pk, {})
        kq.append({
            'id': pk, 'nhan': sum(u in da_doc or da_nhan.get(u, 0) >= pk for u in nguoi),
            'doc': sum(u in da_doc for u in nguoi), 'tong': len(nguoi), 'luc': _gio(da_doc.get(rieng)),
        })
    return kq


@api('GET')
def sync_api(request):
    """
    Ứng dụng gọi vài giây một lần: ?since=<id tin cuối đã có>&tasks=<phiên bản việc đang có>.
    Danh sách việc chỉ gửi lại khi có thay đổi.
    """
    user = request.user
    try:
        since = int(request.GET.get('since', 0))
    except ValueError:
        return loi('Dữ liệu không hợp lệ.')

    if cache.add('notes7202-lap-viec', 1, 3600):
        generate_due_recurring_tasks()
        xoa_qua_han()

    _ghi_da_nhan(user, since)
    nhan = _inbox_qs(user)
    cua_toi = Message.objects.filter(Q(sender=user) | Q(pk__in=nhan.values('pk')))
    tin = cua_toi.select_related(
        'sender__profile', 'recipient__profile', 'recipient_group')
    if since:
        tin = list(tin.filter(pk__gt=since).order_by('pk')[:SO_TIN_MOI_LAN])
    else:
        tin = list(tin.order_by('-pk')[:SO_TIN_MOI_LAN])[::-1]

    viec = _viec_cua(user)
    v = viec.aggregate(n=Count('pk'), m=Max('updated_at'))
    phien_ban = f"{v['n']}-{v['m'].timestamp() if v['m'] else 0}"
    thong_bao = [t for t in ThongBao.objects.filter(is_active=True).exclude(da_doc__user=user)
                 .select_related('created_by__profile').order_by('pk') if t.danh_cho(user)]
    ban_moi = BanUngDung.moi_nhat()
    online, da_dung = nguoi_dung_app()
    data = {
        'notices': [{'id': t.pk, 'title': t.title, 'content': t.content, 'by': _ten(t.created_by), 'time': _gio(t.created_at)}
                    for t in thong_bao],
        'latest': ban_moi.version if ban_moi else '',
        'latest_notes': ban_moi.notes if ban_moi else '',
        'min_version': PHIEN_BAN_TOI_THIEU,
        'now': _gio(timezone.now()),
        'images': True,         # máy chủ nhận được hình kèm tin nhắn
        'files': CaiDatChung.lay().cho_gui_file,        # được gửi file kèm tin nhắn
        'online': online,
        'used': da_dung,       # đã từng đăng nhập Notes7202
        'messages': [_tin_json(m) for m in tin],
        'more': bool(since) and len(tin) == SO_TIN_MOI_LAN,
        'unread': list(nhan.exclude(reads__user=user).exclude(sender=user).order_by('-pk').values_list('pk', flat=True)[:500]),
        'sent': _trang_thai_tin(user),
        'tasks_version': phien_ban,
    }
    # Ứng dụng từ bản 1.14.0 mới gửi cx; chỉ gửi lại danh sách khi có người thả hoặc gỡ
    if 'cx' in request.GET:
        c = CamXuc.objects.aggregate(n=Count('pk'), m=Max('luc'))
        data['cx_version'] = f"{c['n']}-{c['m'].timestamp() if c['m'] else 0}"
        if request.GET['cx'] != data['cx_version']:
            gan = cua_toi.order_by('-pk').values('pk')[:SO_TIN_CAM_XUC]
            data['reactions'] = [{'m': m, 'u': u, 'k': k} for m, u, k in
                                 CamXuc.objects.filter(message__in=gan).values_list('message_id', 'user_id', 'kieu')]
    if request.GET.get('tasks') != phien_ban:
        data['tasks'] = [_viec_json(t) for t in viec.select_related('created_by__profile', 'assigned_to__profile')]
    return JsonResponse(data)


# ---------- Tin nhắn ----------

@api('POST', toi_da=TEP_TOI_DA + 1024 * 1024)
def message_send_api(request):
    d = request.data
    content, client_id = str(d.get('content', '')).strip(), str(d.get('client_id', ''))
    to_type, to = d.get('to_type'), str(d.get('to', ''))
    anh = None
    if d.get('image'):
        anh = doc_anh(d['image'])
        if anh is None:
            return loi('Hình không hợp lệ hoặc lớn hơn 4 MB.')
        content = content or CHU_THAY_ANH
    tep, ten_tep = request.FILES.get('file'), ''
    if tep:
        if not CaiDatChung.lay().cho_gui_file:
            return loi('Quản trị đã tắt gửi file.')
        ten_tep = ten_sach(str(d.get('file_name', '')))
        loi_file = loi_tep(tep, ten_tep)
        if loi_file:
            return loi(loi_file)
        tep.name = ten_luu(ten_tep)
        content = content or CHU_THAY_TEP + ten_tep
    if not content or len(content) > DAI_TOI_DA:
        return loi(f'Nội dung phải có từ 1 đến {DAI_TOI_DA} ký tự.')
    if not 16 <= len(client_id) <= 36:
        return loi('Dữ liệu không hợp lệ.')
    msg = Message(sender=request.user, content=content, client_id=client_id, image=anh or '',
                  file=tep or '', file_name=ten_tep, file_size=tep.size if tep else 0)
    if to_type == 'room' and to == ALL and not duoc_gui_toan_chi_nhanh(request.user):
        return loi('Quản trị đã tắt gửi tin toàn chi nhánh.')
    if to_type == 'room' and (to == ALL or to in PHONG):
        msg.recipient_room = to
    elif to_type == 'user' and to.isdecimal():
        msg.recipient = User.objects.filter(pk=int(to), is_active=True).first()
    if not msg.recipient_room and msg.recipient is None:
        return loi('Người nhận không hợp lệ.')
    try:
        with transaction.atomic():
            msg.save()
            if tep:
                ghi_nhat_ky(request.user, msg, la_tai=False)
    except IntegrityError:
        if msg.image:
            msg.image.delete(save=False)
        if msg.file:
            msg.file.delete(save=False)
        # Lần trước đã lưu nhưng máy gửi không nhận được phản hồi
        msg = Message.objects.filter(sender=request.user, client_id=client_id).first()
        if msg is None:
            return loi('Dữ liệu không hợp lệ.')
    return JsonResponse({'message': _tin_json(msg)})


@api('GET')
def message_image_api(request, message_id):
    msg = tin_xem_duoc(request.user, message_id)
    if msg is None or not msg.image or not msg.image.storage.exists(msg.image.name):
        return loi('Không còn hình này.', 404)
    return tra_anh(msg)


@api('GET')
def message_file_api(request, message_id):
    msg = tin_xem_duoc(request.user, message_id)
    if msg is None or not con_tep(msg):
        return loi('File không còn trên máy chủ.', 404)
    return tra_tep(request.user, msg)


@api('POST')
def message_react_api(request, message_id):
    """kieu: một biểu tượng trong CAM_XUC để thả hoặc đổi, rỗng để gỡ."""
    kieu = request.data.get('kieu', '')
    if kieu != '' and kieu not in CAM_XUC:
        return loi('Dữ liệu không hợp lệ.')
    m = tin_xem_duoc(request.user, message_id)
    if m is None or m.recipient_group_id:
        return loi('Không tìm thấy tin này.', 404)
    if kieu:
        # Một câu lệnh ghi: hai lần bấm sát nhau không báo "database is locked"
        CamXuc.objects.bulk_create([CamXuc(message=m, user=request.user, kieu=kieu, luc=timezone.now())],
                                   update_conflicts=True, unique_fields=['message', 'user'], update_fields=['kieu', 'luc'])
    else:
        CamXuc.objects.filter(message=m, user=request.user).delete()
    return JsonResponse({'ok': True})


@api('GET')
def message_status_api(request, message_id):
    """Từng người nhận một tin của mình: đã đọc lúc nào, đã nhận hay chưa."""
    m = Message.objects.filter(pk=message_id, sender=request.user, recipient_group=None).first()
    if m is None:
        return loi('Không tìm thấy tin này.', 404)
    doc = dict(m.reads.values_list('user_id', 'read_at'))
    da_nhan = set(DaNhanTin.objects.filter(tin_cuoi__gte=m.pk).values_list('user_id', flat=True))
    return JsonResponse({'people': [
        {'name': _ten(u), 'nhan': u.pk in doc or u.pk in da_nhan, 'luc': _gio(doc.get(u.pk))} for u in _nguoi_nhan(m, _nhan_vien())
    ]})


@api('POST')
def message_read_api(request):
    ids = request.data.get('ids')
    if not isinstance(ids, list) or not all(type(i) is int for i in ids) or len(ids) > 500:
        return loi('Dữ liệu không hợp lệ.')
    for pk in _inbox_qs(request.user).filter(pk__in=ids).values_list('pk', flat=True):
        MessageRead.objects.get_or_create(message_id=pk, user=request.user)
    return JsonResponse({'ok': True})


# ---------- Thông báo quan trọng, bản cập nhật ----------

@api('POST')
def notice_read_api(request, notice_id):
    t = ThongBao.objects.filter(pk=notice_id).first()
    if t and t.danh_cho(request.user):
        ThongBaoDaDoc.objects.get_or_create(thong_bao=t, user=request.user)
    return JsonResponse({'ok': True})


def https_api(request):
    """Cổng mã hóa và vân tay chứng chỉ; gọi trước khi đăng nhập nên không cần mã truy cập. cong = 0: chưa bật."""
    return JsonResponse({'cong': https.CONG, 'van_tay': https.van_tay()} if https.dang_chay else {'cong': 0, 'van_tay': ''})


@api('GET')
def update_download_api(request):
    ban = BanUngDung.moi_nhat()
    if ban is None:
        return loi('Chưa có bản cập nhật.', 404)
    return FileResponse(ban.file.open('rb'), content_type='application/octet-stream')


# ---------- Công việc ----------

def _form_data(d, assigned_to):
    return {
        'title': d.get('title', ''), 'description': d.get('description', ''),
        'due_date': d.get('due_date', ''), 'due_time': d.get('due_time', ''),
        'remind_before': d.get('remind_before'),
        'priority': Task.PRIORITY_URGENT if d.get('urgent') else Task.PRIORITY_NORMAL,
        'recurring_type': d.get('recurring') or Task.RECURRING_NONE,
        'recurring_days': d.get('recurring_days', ''),
        'assigned_to': assigned_to,
    }


def _loi_form(form):
    return loi(' '.join(e for errors in form.errors.values() for e in errors))


def _phan_loai(recurring):
    return {Task.RECURRING_MONTHLY: Task.CATEGORY_MONTHLY,
            Task.RECURRING_QUARTERLY: Task.CATEGORY_QUARTERLY}.get(recurring, Task.CATEGORY_AD_HOC)


@api('POST')
def task_create_api(request):
    """assignees rỗng = việc của mình; nhiều người = mỗi người một bản riêng để theo dõi."""
    d = request.data
    ids = d.get('assignees') or []
    if not isinstance(ids, list) or not all(type(i) is int for i in ids):
        return loi('Dữ liệu không hợp lệ.')
    if ids:
        people = assignable_users(request.user)
        if people is None:
            return loi('Bạn không có quyền giao việc.', 403)
        if people.filter(pk__in=ids).count() != len(set(ids)):
            return loi('Có người ngoài phạm vi giao việc của bạn.', 403)
    with transaction.atomic():
        for uid in (sorted(set(ids)) or ['']):
            data = _form_data(d, uid)
            data['category'] = _phan_loai(data['recurring_type'])
            form = TaskForm(data, user=request.user)
            if not form.is_valid():
                return _loi_form(form)   # dữ liệu giống nhau cho mọi người nên lỗi luôn ở bản đầu tiên
            task = form.save(commit=False)
            task.created_by = request.user
            task.save()
    return JsonResponse({'ok': True})


def _tim_viec(request, task_id, **loc):
    return Task.objects.filter(Q(created_by=request.user) | Q(assigned_to=request.user), pk=task_id, **loc).first()


@api('POST')
def task_update_api(request, task_id):
    task = _tim_viec(request, task_id, created_by=request.user)
    if task is None:
        return loi('Không tìm thấy công việc, hoặc bạn không phải người tạo.', 404)
    data = _form_data(request.data, task.assigned_to_id or '')
    data['category'] = task.category
    form = TaskForm(data, instance=task, user=request.user)
    if not form.is_valid():
        return _loi_form(form)
    form.save()
    return JsonResponse({'ok': True})


@api('POST')
def task_status_api(request, task_id):
    """status: accepted (người được giao bấm Đã nhận) | done | reopen"""
    task = _tim_viec(request, task_id)
    if task is None:
        return loi('Không tìm thấy công việc, có thể đã bị xóa.', 404)
    status = request.data.get('status')
    if status == 'accepted':
        if task.assigned_to_id != request.user.pk:
            return loi('Chỉ người được giao mới bấm Đã nhận.', 403)
        accept(task)
    elif status in ('done', 'reopen'):
        if task.is_completed != (status == 'done'):
            set_completed(task, status == 'done')
    else:
        return loi('Dữ liệu không hợp lệ.')
    return JsonResponse({'ok': True})


@api('POST')
def task_delete_api(request, task_id):
    task = _tim_viec(request, task_id, created_by=request.user)
    if task is None:
        return loi('Không tìm thấy công việc, hoặc bạn không phải người tạo.', 404)
    task.delete()
    return JsonResponse({'ok': True})


# ---------- Trang web kiểm tra IP ----------

@login_required
def check_ip_view(request):
    ip = request.META['REMOTE_ADDR']
    profile = getattr(request.user, 'profile', None)
    return render(request, 'notes7202/kiem_tra_ip.html', {
        'ip': ip, 'ip_ho_so': profile.ip_address if profile else None,
        'bao_loi': kiem_tra_ip(request.user, ip),
    })
