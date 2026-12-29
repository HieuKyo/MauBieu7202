from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User, Group
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from notes7202.khach import an_nhau, la_khach, loc_thay_duoc
from notes7202.models import duoc_gui_toan_chi_nhanh
from tasks.phong import ALL, PHONG, phong_cua

from .hinh_anh import tra_anh
from .models import GIO_THU_HOI, CamXuc, Message, MessageRead, TinDaAn, thu_hoi, tin_da_an
from .tep import con_tep, tra_tep


def _inbox_qs(user):
    """Trả về QuerySet tất cả tin nhắn mà user được nhận (DM + nhóm + phòng)."""
    # Khách (Notes7202) không thuộc phòng nào và không nhận tin toàn chi nhánh
    rooms = [] if la_khach(user) else [ALL] + ([phong_cua(user)] if phong_cua(user) else [])
    return Message.objects.filter(
        Q(recipient=user) | Q(recipient_group__in=user.groups.all())
        | (Q(recipient_room__in=rooms) & ~Q(sender=user))
    ).distinct().select_related('sender', 'recipient', 'recipient_group')


def tin_xem_duoc(user, message_id):
    """Tin mà user là người gửi hoặc người nhận, None nếu không có quyền."""
    return Message.objects.filter(Q(sender=user) | Q(pk__in=_inbox_qs(user).values('pk')), pk=message_id).first()


def _read_ids(user, qs):
    return set(
        MessageRead.objects.filter(user=user, message__in=qs)
        .values_list('message_id', flat=True)
    )


def _gan_cam_xuc(tin):
    """m.cam_xuc_tom = [(biểu tượng, số người, tên những người thả)]. Trang web chỉ xem, thả ở Notes7202."""
    theo_tin = {m.pk: m for m in tin}
    for m in tin:
        m.cam_xuc_tom = []
    nhom = {}
    for c in CamXuc.objects.filter(message__in=list(theo_tin)).select_related('user__profile').order_by('luc'):
        profile = getattr(c.user, 'profile', None)
        nhom.setdefault(c.message_id, {}).setdefault(c.kieu, []).append((profile and profile.full_name) or c.user.username)
    for pk, ds in nhom.items():
        theo_tin[pk].cam_xuc_tom = [(k, len(t), ', '.join(t)) for k, t in sorted(ds.items(), key=lambda x: -len(x[1]))]


@login_required
def inbox_view(request):
    user = request.user
    received = _inbox_qs(user).exclude(pk__in=tin_da_an(user)).order_by('-created_at')
    sent = Message.objects.filter(sender=user).exclude(pk__in=tin_da_an(user)).select_related(
        'recipient', 'recipient_group'
    ).order_by('-created_at')

    read_ids = _read_ids(user, received)
    unread_count = received.exclude(id__in=read_ids).count()

    inbox_items = [
        {'msg': m, 'is_read': m.id in read_ids}
        for m in received
    ]
    sent = list(sent)
    _gan_cam_xuc([i['msg'] for i in inbox_items] + sent)

    users = loc_thay_duoc(user, User.objects.exclude(pk=user.pk).filter(is_active=True)).order_by('username')
    groups = Group.objects.all().order_by('name')

    return render(request, 'messaging/inbox.html', {
        'inbox_items': inbox_items,
        'sent': sent,
        'unread_count': unread_count,
        'users': users,
        'groups': groups,
        'rooms': ([(ALL, 'Toàn chi nhánh')] if duoc_gui_toan_chi_nhanh(user) else []) + list(PHONG.items()),
    })


@login_required
@require_POST
def send_message(request):
    content = request.POST.get('content', '').strip()
    subject = request.POST.get('subject', '').strip()
    recipient_type = request.POST.get('recipient_type', 'user')

    if not content:
        return JsonResponse({'error': 'Nội dung không được để trống.'}, status=400)

    msg = Message(sender=request.user, subject=subject, content=content)

    if recipient_type == 'user':
        rid = request.POST.get('recipient_id')
        if not rid:
            return JsonResponse({'error': 'Chưa chọn người nhận.'}, status=400)
        msg.recipient = get_object_or_404(User, pk=rid)
        if an_nhau(request.user, msg.recipient):
            return JsonResponse({'error': 'Không gửi được cho người này.'}, status=403)
    else:
        gid = request.POST.get('group_id')
        if not gid:
            return JsonResponse({'error': 'Chưa chọn nhóm.'}, status=400)
        if gid.startswith('room:'):
            room = gid[5:]
            if room != ALL and room not in PHONG:
                return JsonResponse({'error': 'Phòng không hợp lệ.'}, status=400)
            if room == ALL and not duoc_gui_toan_chi_nhanh(request.user):
                return JsonResponse({'error': 'Quản trị đã tắt gửi tin toàn chi nhánh.'}, status=403)
            msg.recipient_room = room
        else:
            msg.recipient_group = get_object_or_404(Group, pk=gid)

    msg.save()
    return JsonResponse({'success': True})


@login_required
@require_POST
def mark_read(request, message_id):
    user = request.user
    msg = get_object_or_404(_inbox_qs(user), pk=message_id)
    MessageRead.objects.get_or_create(message=msg, user=user)
    return JsonResponse({'success': True})


@login_required
@require_POST
def delete_message(request, message_id):
    """Người gửi xóa tin trong GIO_THU_HOI giờ = thu hồi với mọi người; còn lại = xóa phía mình
    (như Notes7202: các máy Notes7202 cũng được báo, không xóa hẳn khỏi máy chủ)."""
    user = request.user
    msg = get_object_or_404(
        Message,
        Q(sender=user) | Q(pk__in=_inbox_qs(user).values('pk')),
        pk=message_id
    )
    if msg.sender == user and msg.thu_hoi_luc is None and msg.created_at > timezone.now() - timedelta(hours=GIO_THU_HOI):
        thu_hoi(msg)
    else:
        TinDaAn.objects.get_or_create(user=user, message=msg)
        if msg.sender != user:
            MessageRead.objects.get_or_create(message=msg, user=user)
    return JsonResponse({'success': True})


@login_required
def image_view(request, message_id):
    msg = tin_xem_duoc(request.user, message_id)
    if msg is None or not msg.image or not msg.image.storage.exists(msg.image.name):
        raise Http404
    return tra_anh(msg)


@login_required
def file_view(request, message_id):
    msg = tin_xem_duoc(request.user, message_id)
    if msg is None or not con_tep(msg):
        raise Http404
    return tra_tep(request.user, msg)


@login_required
def api_check(request):
    """
    Polling endpoint: trả về số tin chưa đọc và danh sách tin mới
    kể từ timestamp 'since' (milliseconds).
    """
    user = request.user
    received = _inbox_qs(user).exclude(pk__in=tin_da_an(user))
    read_ids = _read_ids(user, received)
    unread_count = received.exclude(id__in=read_ids).count()

    new_messages = []
    since_ms = request.GET.get('since')
    if since_ms:
        from datetime import datetime, timezone
        since_dt = datetime.fromtimestamp(float(since_ms) / 1000, tz=timezone.utc)
        fresh = received.filter(created_at__gt=since_dt).exclude(
            id__in=read_ids
        ).exclude(sender=user)[:5]
        new_messages = [
            {
                'id': m.id,
                'sender': m.sender.get_full_name() or m.sender.username,
                'subject': m.subject or '',
                'content': m.content,
            }
            for m in fresh
        ]

    return JsonResponse({'unread_count': unread_count, 'new_messages': new_messages})