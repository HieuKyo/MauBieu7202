import json
import re
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import Count, Max, Q
from django.http import FileResponse, JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from messaging.hinh_anh import CHU_THAY_ANH, doc_anh, tra_anh
from messaging.models import CAM_XUC, GIO_THU_HOI, CamXuc, Message, MessageRead, TinDaAn, thu_hoi, tin_da_an
from messaging.tep import CHU_THAY_TEP, TEP_TOI_DA, con_tep, ghi_nhat_ky, han_tep, loi_tep, ten_luu, ten_sach, tra_tep, xoa_qua_han
from messaging.views import _inbox_qs, tin_xem_duoc
from tasks.forms import TaskForm
from tasks.models import Task
from tasks.phong import ALL, PHONG, assignable_users, phong_cua
from tasks.views import accept, generate_due_recurring_tasks, set_completed
from templates_app.bia_giao_nhan_views import HANH_DONG, thuc_hien as giao_nhan_chung_tu
from templates_app.models import UserProfile

from . import chung_tu, https, man_hinh_xa
from .anh_dai_dien import doc_anh_dai_dien
from .auth import KHOA_GIAY, api, dang_nhap, dang_online, dem_sai, kiem_tra_ip, loi, nguoi_dung_app
from .khach import an_nhau, la_khach, loc_thay_duoc
from .models import AnhDaiDien, BanUngDung, CaiDatChung, DaNhanTin, DesktopToken, TaiKhoanKhach, ThongBao, ThongBaoDaDoc, duoc_gui_toan_chi_nhanh

# Tăng số này khi API đổi không tương thích; ứng dụng cũ hơn sẽ báo người dùng cập nhật
PHIEN_BAN_TOI_THIEU = 1
SO_TIN_MOI_LAN = 200
SO_TIN_CAM_XUC = 2000         # cảm xúc của bấy nhiêu tin gần nhất mà người dùng thấy được
SO_TIN_TRANG_THAI = 100       # số tin đã gửi gần nhất được báo "Đã nhận", "Đã đọc"
SO_TIN_XOA = 3000             # bằng số tin Notes7202 giữ trên máy: báo tin đã xóa phía mình, đã thu hồi trong bấy nhiêu tin
DAI_TOI_DA = 5000
KHACH = '__khach__'           # "phòng" của khách trong _nhan_vien: không thuộc phòng nào, không nhận tin toàn chi nhánh
DANG_KY_MOI_GIO = 3           # mỗi IP
NHO_HO_TRO = 'Nhờ hỗ trợ từ xa: '     # Notes7202 nhận ra tin này để điền sẵn lý do khi Admin kết nối
CHUA_YEU_CAU = (f'Chỉ kết nối được khi người dùng yêu cầu. Người này chưa gửi yêu cầu hỗ trợ tới bạn, đã từ chối hoặc dừng, '
                f'hoặc yêu cầu đã quá {man_hinh_xa.HAN_YEU_CAU} phút. Nhờ họ bấm "Gửi yêu cầu hỗ trợ" cạnh tab Ghi chú.')
NHO_HO_TRO_GIAY = 60          # mỗi người gửi cách nhau ít nhất bấy nhiêu giây
KHACH_CHO_TOI_DA = 30         # quá bấy nhiêu đơn chờ duyệt thì tạm không nhận đơn mới


def _gio(t):
    return timezone.localtime(t).strftime('%Y-%m-%d %H:%M') if t else ''


def _ten(user):
    if user is None:
        return ''
    if la_khach(user):
        return user.khach.ho_ten
    profile = getattr(user, 'profile', None)
    return (profile and profile.full_name) or user.get_full_name() or user.username


def _anh(user):
    """Phiên bản ảnh đại diện, 0 = chưa có. Ứng dụng tải lại ảnh khi số này đổi."""
    a = AnhDaiDien.objects.filter(user=user).first()
    return a.phien_ban if a else 0


def _toi(user):
    people = assignable_users(user)
    khach = la_khach(user)
    return {
        'id': user.pk,
        'name': _ten(user),
        'room': phong_cua(user),
        'admin': user.is_superuser,
        'guest': khach,
        'avatar': _anh(user),
        'can_send_all': not khach and duoc_gui_toan_chi_nhanh(user),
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
    anh = {a.user_id: a.phien_ban for a in AnhDaiDien.objects.all()}
    ds = loc_thay_duoc(request.user, User.objects.filter(is_active=True)).select_related('profile', 'khach')
    for u in sorted(ds.order_by('profile__full_name', 'username'),
                    key=lambda u: thu_tu.get(getattr(getattr(u, 'profile', None), 'position', ''), len(thu_tu))):
        profile = getattr(u, 'profile', None)
        if la_khach(u):     # khách nằm ở nhóm KHÁC, chức vụ ghi rõ là khách của đơn vị nào
            chuc_vu = ' · '.join(x for x in ('Khách', u.khach.don_vi, u.khach.chuc_vu) if x)
        else:
            chuc_vu = profile.get_position_display() if profile and profile.position else ''
        people.append({
            'id': u.pk, 'name': _ten(u), 'room': phong_cua(u), 'position': chuc_vu,
            'guest': la_khach(u), 'avatar': anh.get(u.pk, 0),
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
        'recalled': m.thu_hoi_luc is not None,
    }


def _ghi_da_nhan(user, since):
    """Ứng dụng xin tin sau `since` nghĩa là mọi tin tới `since` đã nằm trên máy đó. Chỉ ghi khi có tin mới."""
    cu = DaNhanTin.objects.filter(user=user).values_list('tin_cuoi', flat=True).first() or 0
    if since > cu and Message.objects.filter(pk=since).exists():
        # Một câu lệnh ghi duy nhất: update_or_create đọc rồi mới ghi, hai máy cùng lúc thì SQLite báo "database is locked"
        DaNhanTin.objects.bulk_create([DaNhanTin(user=user, tin_cuoi=since)], update_conflicts=True, unique_fields=['user'], update_fields=['tin_cuoi'])


def _nhan_phong(phong, p):
    """Người ở phòng p có nhận tin gửi phòng `phong` không (khách thì không nhận cả tin toàn chi nhánh)."""
    return bool(phong) and (phong == p or phong == ALL and p != KHACH)


def _nguoi_nhan(m, nhan_vien):
    """Những người (trừ người gửi) nhận tin riêng hoặc tin phòng m; nhan_vien = [(user, mã phòng)]."""
    return [u for u, p in nhan_vien if u.pk != m.sender_id and (u.pk == m.recipient_id or _nhan_phong(m.recipient_room, p))]


def _nhan_vien():
    return [(u, KHACH if la_khach(u) else phong_cua(u)) for u in User.objects.filter(is_active=True).select_related('profile', 'khach')]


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
        nguoi = [u for u, p in nhan_vien if u != user.pk and (u == rieng or _nhan_phong(phong, p))]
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
    an = tin_da_an(user)
    nhan = _inbox_qs(user).exclude(pk__in=an)
    cua_toi = Message.objects.filter(Q(sender=user) | Q(pk__in=nhan.values('pk'))).exclude(pk__in=an)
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
        'latest_notes': '',     # người dùng chỉ muốn thấy "có bản mới", không cần nội dung (ứng dụng bỏ qua chuỗi rỗng)
        'min_version': PHIEN_BAN_TOI_THIEU,
        'now': _gio(timezone.now()),
        'images': True,         # máy chủ nhận được hình kèm tin nhắn
        'files': CaiDatChung.lay().cho_gui_file,        # được gửi file kèm tin nhắn
        'online': online,
        'used': da_dung,       # đã từng đăng nhập Notes7202
        'messages': [_tin_json(m) for m in tin],
        'more': bool(since) and len(tin) == SO_TIN_MOI_LAN,
        'unread': list(nhan.exclude(reads__user=user).exclude(sender=user).filter(thu_hoi_luc=None)
                       .order_by('-pk').values_list('pk', flat=True)[:500]),
        'sent': _trang_thai_tin(user),
        'tasks_version': phien_ban,
    }
    # Ai đó đổi hoặc gỡ ảnh đại diện: ứng dụng (từ bản 1.18.0) tải lại danh bạ
    a = AnhDaiDien.objects.aggregate(n=Count('pk'), m=Max('luc'))
    data['av'] = f"{a['n']}-{a['m'].timestamp() if a['m'] else 0}"
    # Ứng dụng từ bản 1.14.0 mới gửi cx; chỉ gửi lại danh sách khi có người thả hoặc gỡ
    if 'cx' in request.GET:
        c = CamXuc.objects.aggregate(n=Count('pk'), m=Max('luc'))
        data['cx_version'] = f"{c['n']}-{c['m'].timestamp() if c['m'] else 0}"
        if request.GET['cx'] != data['cx_version']:
            gan = cua_toi.order_by('-pk').values('pk')[:SO_TIN_CAM_XUC]
            data['reactions'] = [{'m': m, 'u': u, 'k': k} for m, u, k in
                                 CamXuc.objects.filter(message__in=gan).values_list('message_id', 'user_id', 'kieu')]
    # Ứng dụng từ bản 1.17.0 mới gửi xv; chỉ gửi lại danh sách khi có tin bị xóa phía mình hoặc bị thu hồi
    if 'xv' in request.GET:
        a = TinDaAn.objects.filter(user=user).aggregate(n=Count('pk'), m=Max('pk'))
        t = Message.objects.aggregate(m=Max('thu_hoi_luc'))['m']
        data['xv'] = f"{a['n']}-{a['m'] or 0}-{t.timestamp() if t else 0}"
        if request.GET['xv'] != data['xv']:
            data['hidden'] = list(TinDaAn.objects.filter(user=user).order_by('-message_id').values_list('message_id', flat=True)[:SO_TIN_XOA])
            data['recalled'] = list(cua_toi.exclude(thu_hoi_luc=None).order_by('-pk').values_list('pk', flat=True)[:SO_TIN_XOA])
    if request.GET.get('tasks') != phien_ban:
        data['tasks'] = [_viec_json(t) for t in viec.select_related('created_by__profile', 'assigned_to__profile')]
    # Giao/nhận chứng từ (ứng dụng từ bản 1.19.0 mới gửi docs): chỉ gửi lại danh sách thẻ khi có tập đổi trạng thái
    if 'docs' in request.GET:
        data['docs_version'] = chung_tu.phien_ban(user)
        if request.GET['docs'] != data['docs_version']:
            data['docs'] = chung_tu.the_cua(user)
    # Hỗ trợ từ xa (ứng dụng từ bản 1.20.0 gửi xa=1 khi đã nối mã hóa)
    if 'xa' in request.GET:
        man_hinh_xa.ghi_nhan_may(request.desktop_token)
        data['remote_on'] = CaiDatChung.lay().cho_tu_xa
        yeu_cau = man_hinh_xa.dang_cho(request.desktop_token, request.META['REMOTE_ADDR'])
        if yeu_cau:
            data['remote'] = yeu_cau
    return JsonResponse(data)


# ---------- Hỗ trợ từ xa ----------

def _loi_tu_xa(user):
    if not user.is_superuser:
        return loi('Chỉ Admin được hỗ trợ từ xa.', 403)
    if not CaiDatChung.lay().cho_tu_xa:
        return loi('Hỗ trợ từ xa đang tắt. Bật ở trang Quản trị Notes7202, thẻ Cài đặt chung.')
    return None


@api('GET')
def remote_machines_api(request, user_id):
    """Các máy của một người vừa gửi yêu cầu hỗ trợ tới Admin này."""
    sai = _loi_tu_xa(request.user)
    if sai:
        return sai
    may = [t for t in DesktopToken.objects.filter(user_id=user_id).exclude(user=request.user)
           .select_related('user__profile', 'user__khach') if not an_nhau(request.user, t.user) and dang_online(t.pk) and man_hinh_xa.nhan_duoc(t.pk)
           and man_hinh_xa.duoc_phep(t.pk, request.user.pk)]
    if not may:
        return loi(CHUA_YEU_CAU)
    return JsonResponse({'machines': [{'id': t.pk, 'name': t.machine or t.ip} for t in may]})


@api('POST')
def remote_start_api(request):
    """Admin nhập lại mật khẩu và lý do → vé mở kênh; máy trạm nhận yêu cầu ở lần đồng bộ kế tiếp."""
    user, d, ip = request.user, request.data, request.META['REMOTE_ADDR']
    sai = _loi_tu_xa(user)
    if sai:
        return sai
    ly_do = ' '.join(str(d.get('reason', '')).split())[:200]
    if len(ly_do) < 3:
        return loi('Nhập lý do kết nối.')
    key, qua_nhieu = dem_sai(ip, user.username)
    if qua_nhieu:
        return loi('Sai mật khẩu quá nhiều lần. Thử lại sau 5 phút.', 429)
    if not user.check_password(str(d.get('password', ''))):
        cache.add(key, 0, KHOA_GIAY)
        cache.incr(key)
        return loi('Sai mật khẩu.')
    try:
        may = DesktopToken.objects.select_related('user__profile', 'user__khach').filter(pk=int(d.get('machine') or 0)).first()
    except (TypeError, ValueError):
        may = None
    if (may is None or may.user_id == user.pk or an_nhau(user, may.user) or not may.user.is_active
            or not dang_online(may.pk) or not man_hinh_xa.nhan_duoc(may.pk)):
        return loi('Máy này không còn mở Notes7202 hoặc chưa cập nhật bản mới.')
    if not man_hinh_xa.duoc_phep(may.pk, user.pk):
        return loi(CHUA_YEU_CAU)
    p, sai = man_hinh_xa.tao(user, _ten(user), may, ly_do, ip)
    if sai:
        return loi(sai)
    return JsonResponse({'id': p.pk, 'ticket': p.ve['admin']})


@api('POST')
def remote_refuse_api(request, phien_id):
    man_hinh_xa.tu_choi(request.desktop_token, phien_id)
    return JsonResponse({'ok': True})


@api('POST')
def remote_ask_api(request):
    """Yêu cầu hỗ trợ: cho phép Admin kết nối vào máy đang gửi, và báo họ bằng cách gửi lý do dưới dạng tin nhắn riêng tới các Admin đang mở Notes7202."""
    user = request.user
    if not CaiDatChung.lay().cho_tu_xa:
        return loi('Hỗ trợ từ xa đang tắt. Liên hệ Admin.')
    ly_do = ' '.join(str(request.data.get('reason', '')).split())[:200]
    if len(ly_do) < 3:
        return loi('Nhập nội dung cần hỗ trợ.')
    admin = [a for a in User.objects.filter(pk__in=nguoi_dung_app()[0], is_superuser=True, is_active=True).exclude(pk=user.pk)
             .select_related('profile', 'khach') if not an_nhau(user, a)]
    if not admin:
        return loi('Chưa có Admin nào đang mở Notes7202. Hãy gọi điện cho Admin.')
    if not cache.add(f'notes7202-nho-ho-tro-{user.pk}', 1, NHO_HO_TRO_GIAY):
        return loi('Bạn vừa gửi yêu cầu. Chờ Admin trả lời, hoặc gửi lại sau 1 phút.', 429)
    with transaction.atomic():
        for a in admin:
            Message.objects.create(sender=user, recipient=a, content=NHO_HO_TRO + ly_do)
    man_hinh_xa.cho_phep(request.desktop_token, [a.pk for a in admin])
    return JsonResponse({'admins': [_ten(a) for a in admin]})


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
    if to_type == 'room' and la_khach(request.user):
        return loi('Tài khoản khách chỉ nhắn riêng từng người.')
    if to_type == 'room' and to == ALL and not duoc_gui_toan_chi_nhanh(request.user):
        return loi('Quản trị đã tắt gửi tin toàn chi nhánh.')
    if to_type == 'room' and (to == ALL or to in PHONG):
        msg.recipient_room = to
    elif to_type == 'user' and to.isdecimal():
        msg.recipient = User.objects.filter(pk=int(to), is_active=True).select_related('profile', 'khach').first()
        if msg.recipient and an_nhau(request.user, msg.recipient):
            msg.recipient = None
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


@api('POST')
def message_recall_api(request, message_id):
    """Thu hồi tin của mình (trong GIO_THU_HOI giờ) với mọi người."""
    m = Message.objects.filter(pk=message_id, sender=request.user).first()
    if m is None:
        return loi('Không tìm thấy tin này.', 404)
    if m.thu_hoi_luc is None:
        if m.created_at < timezone.now() - timedelta(hours=GIO_THU_HOI):
            return loi(f'Chỉ thu hồi được tin gửi trong vòng {GIO_THU_HOI} giờ.')
        thu_hoi(m)
    return JsonResponse({'message': _tin_json(m)})


def _tin_hoi_thoai(user, ma):
    """Các tin của một cuộc hội thoại như Notes7202 xếp (HeThong.HoiThoai): 'U:<id người>' hoặc 'R:<mã phòng>'."""
    kieu, _, x = ma.partition(':')
    xem_duoc = Message.objects.filter(Q(sender=user) | Q(pk__in=_inbox_qs(user).values('pk')))
    phong = [ALL] + ([phong_cua(user)] if phong_cua(user) else [])
    if kieu == 'U' and x.isdecimal():
        x = int(x)
        rieng = Q(sender=user, recipient_id=x) | Q(sender_id=x, recipient=user)
        # Tin nhóm từ web, tin người phòng khác gửi cả phòng: Notes7202 xếp vào hội thoại riêng với người gửi
        khac = Q(sender_id=x) & (Q(recipient_group__isnull=False) | (~Q(recipient_room='') & ~Q(recipient_room__in=phong)))
        return xem_duoc.filter(rieng | khac)
    if kieu == 'R' and (x == ALL or x in PHONG):
        return xem_duoc.filter(recipient_room=x).filter(Q(sender=user) | Q(recipient_room__in=phong))
    return None


@api('POST')
def message_hide_api(request):
    """Xóa phía mình: ids = [id tin], hoặc conversation = 'U:..'/'R:..' và until = id tin cuối đang thấy."""
    d, user = request.data, request.user
    ids, ma = d.get('ids'), d.get('conversation')
    if ma is not None:
        tin = _tin_hoi_thoai(user, str(ma))
        if tin is None or type(d.get('until')) is not int:
            return loi('Dữ liệu không hợp lệ.')
        tin = tin.filter(pk__lte=d['until'])
    elif isinstance(ids, list) and 0 < len(ids) <= 500 and all(type(i) is int for i in ids):
        tin = Message.objects.filter(Q(sender=user) | Q(pk__in=_inbox_qs(user).values('pk')), pk__in=ids)
    else:
        return loi('Dữ liệu không hợp lệ.')
    pks = list(tin.exclude(pk__in=tin_da_an(user)).values_list('pk', flat=True))
    TinDaAn.objects.bulk_create([TinDaAn(user=user, message_id=pk) for pk in pks], ignore_conflicts=True, batch_size=500)
    return JsonResponse({'ok': True, 'hidden': len(pks)})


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


# ---------- Giao/nhận chứng từ ----------

@api('POST')
def docs_act_api(request):
    """Bấm nút trên thẻ chứng từ: cùng quy tắc và lịch sử với trang Giao/Nhận chứng từ."""
    d = request.data
    hd, ids, ly_do = d.get('action'), d.get('ids'), str(d.get('reason', '')).strip()[:300]
    if hd not in chung_tu.LAM_TREN_THE or not isinstance(ids, list) or not ids or len(ids) > 500 or not all(type(i) is int for i in ids):
        return loi('Dữ liệu không hợp lệ.')
    if HANH_DONG[hd][4] and not ly_do:
        return loi('Nhập lý do trả lại.')
    ok, bo_qua = giao_nhan_chung_tu(request.user, hd, ids, ly_do=ly_do, nguon=' (Notes7202)')
    return JsonResponse({'ok': ok, 'skipped': bo_qua})


# ---------- Tài khoản khách ----------

@csrf_exempt
def register_api(request):
    """Nhân viên chi nhánh khác tự đăng ký. Tài khoản chưa dùng được cho tới khi Admin duyệt."""
    if request.method != 'POST':
        return loi('Sai phương thức.', 405)
    try:
        d = json.loads(request.body)
        f = {k: str(d.get(k, '')).strip() for k in ('username', 'ho_ten', 'don_vi', 'chuc_vu', 'dien_thoai', 'machine')}
        password, dong_y = str(d['password']), d.get('dong_y') is True
    except (ValueError, KeyError, TypeError, AttributeError):
        return loi('Dữ liệu không hợp lệ.')
    ip = request.META['REMOTE_ADDR']
    if not dong_y:
        return loi('Cần đồng ý cho lưu thông tin để Admin xét duyệt.')
    if not (2 <= len(f['ho_ten']) <= 100 and 2 <= len(f['don_vi']) <= 100 and len(f['chuc_vu']) <= 60):
        return loi('Nhập họ tên và chi nhánh/đơn vị (tối đa 100 ký tự), chức vụ tối đa 60 ký tự.')
    if not re.fullmatch(r'0\d{9,10}', f['dien_thoai']):
        return loi('Số điện thoại gồm 10 hoặc 11 chữ số, bắt đầu bằng 0.')
    if not re.fullmatch(r'[A-Za-z0-9._]{3,50}', f['username']):
        return loi('Tên đăng nhập 3–50 ký tự, chỉ gồm chữ không dấu, số, dấu chấm và gạch dưới.')
    if User.objects.filter(username__iexact=f['username']).exists():
        return loi('Tên đăng nhập này đã có người dùng. Chọn tên khác.')
    user = User(username=f['username'], first_name=f['ho_ten'][:150])
    try:
        validate_password(password, user)
    except ValidationError as e:
        return loi(' '.join(e.messages))
    key = 'notes7202-dang-ky-' + ip
    if cache.get(key, 0) >= DANG_KY_MOI_GIO:
        return loi('Máy này đã gửi nhiều đơn đăng ký. Thử lại sau 1 giờ.', 429)
    if TaiKhoanKhach.objects.filter(trang_thai=TaiKhoanKhach.CHO).count() >= KHACH_CHO_TOI_DA:
        return loi('Đang có nhiều đơn chờ duyệt. Báo Admin duyệt rồi đăng ký lại.', 429)
    user.is_active = False
    user.set_password(password)
    try:
        with transaction.atomic():
            user.save()
            TaiKhoanKhach.objects.create(
                user=user, ho_ten=f['ho_ten'], don_vi=f['don_vi'], chuc_vu=f['chuc_vu'], dien_thoai=f['dien_thoai'],
                dong_y_luc=timezone.now(), ip=ip, may=f['machine'][:100])
    except IntegrityError:
        return loi('Tên đăng nhập này đã có người dùng. Chọn tên khác.')
    cache.add(key, 0, 3600)
    cache.incr(key)
    return JsonResponse({'ok': True})


# ---------- Ảnh đại diện ----------

@api('POST')
def avatar_set_api(request):
    anh = doc_anh_dai_dien(str(request.data.get('image', '')))
    if anh is None:
        return loi('Ảnh không hợp lệ (chỉ nhận JPG, PNG, tối đa 4 MB).')
    lon, nho = anh
    cu = AnhDaiDien.objects.filter(user=request.user).first()
    if cu:
        cu.xoa_tep()
        cu.lon, cu.nho = lon, nho
        cu.save()
    else:
        cu = AnhDaiDien.objects.create(user=request.user, lon=lon, nho=nho)
    return JsonResponse({'ok': True, 'avatar': cu.phien_ban})


@api('POST')
def avatar_delete_api(request):
    AnhDaiDien.objects.filter(user=request.user).delete()
    return JsonResponse({'ok': True})


@api('GET')
def avatar_api(request, user_id):
    """?s=lon: 256 px, mặc định 64 px. Chỉ trả ảnh của người mình được thấy trong danh bạ."""
    a = AnhDaiDien.objects.select_related('user__profile', 'user__khach').filter(user_id=user_id, user__is_active=True).first()
    if a is None or an_nhau(request.user, a.user):
        return loi('Không có ảnh.', 404)
    f = a.lon if request.GET.get('s') == 'lon' else a.nho
    if not f.storage.exists(f.name):
        return loi('Không có ảnh.', 404)
    return FileResponse(f.open('rb'), content_type='image/jpeg', headers={'Cache-Control': 'private, max-age=86400'})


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
