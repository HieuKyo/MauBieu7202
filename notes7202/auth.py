"""Đăng nhập cho ứng dụng desktop: mã truy cập (Bearer) + kiểm tra IP theo hồ sơ nhân viên."""
import hashlib
import json
import secrets
from datetime import timedelta
from functools import wraps
from ipaddress import ip_address

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import User
from django.core.cache import cache
from django.http import JsonResponse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.views.decorators.csrf import csrf_exempt

from .models import CaiDatChung, DaNhanTin, DesktopToken, IpBiTuChoi, TaiKhoanKhach

HET_HAN = timedelta(days=30)        # không dùng 30 ngày thì phải đăng nhập lại
SAI_TOI_DA = 5
KHOA_GIAY = 300
ONLINE_GIAY = 60             # ứng dụng đồng bộ mỗi 7 giây


def loi(message, status=400, code=''):
    return JsonResponse({'error': message, 'code': code}, status=status)


def _bam(token):
    return hashlib.sha256(token.encode()).hexdigest()


def kiem_tra_ip(user, ip):
    """Trả về câu báo lỗi, hoặc '' nếu IP khớp hồ sơ."""
    if hasattr(user, 'khach'):     # khách mang laptop tới, IP đổi theo từng lần: chặn bằng việc Admin duyệt
        return ''
    mien = settings.NOTES7202_MIEN_KIEM_TRA_IP + CaiDatChung.lay().ds_mien_ip
    profile = getattr(user, 'profile', None)
    if '*' in mien or (profile and profile.branch and profile.branch in mien):
        return ''
    if not profile or not profile.ip_address:
        return f'Hồ sơ của bạn chưa khai địa chỉ IP. Báo quản trị nhập IP {ip} trong Quản lý Nhân viên.'
    if ip_address(profile.ip_address) != ip_address(ip):
        return f'Máy này có IP {ip}, không khớp IP trong hồ sơ của bạn. Báo quản trị kiểm tra lại.'
    return ''


def ghi_ip_bi_tu_choi(user, ip, machine):
    """Để quản trị thấy và duyệt IP. Ứng dụng thử lại liên tục nên chỉ ghi 10 phút một lần."""
    if cache.add(f'notes7202-ip-{user.pk}-{ip}', 1, 600):
        IpBiTuChoi.objects.update_or_create(user=user, defaults={'ip': ip, 'machine': machine[:100], 'luc': timezone.now()})


def dang_online(token_pk):
    return cache.get(f'notes7202-online-{token_pk}') is not None


def _ten_dung(username):
    """Tên đăng nhập đúng hoa/thường như đã lưu; nhập khác hoa thường vẫn nhận, trừ khi trùng nhiều tài khoản."""
    ds = list(User.objects.filter(username__iexact=username).values_list('username', flat=True)[:2])
    return ds[0] if len(ds) == 1 else username


def _khach_chua_dung(username, password):
    """Khách đúng mật khẩu nhưng chưa được duyệt hoặc đã bị khóa: báo rõ thay vì "sai mật khẩu"."""
    k = TaiKhoanKhach.objects.select_related('user').filter(user__username=_ten_dung(username), user__is_active=False).first()
    if k is None or not k.user.check_password(password):
        return ''
    if k.trang_thai == TaiKhoanKhach.CHO:
        return 'Tài khoản khách đang chờ Admin duyệt. Duyệt xong bạn đăng nhập lại bằng tên và mật khẩu này.'
    return 'Tài khoản khách đã bị Admin khóa.'


def dem_sai(ip, username):
    """(khóa cache đếm số lần sai mật khẩu, đã sai quá nhiều chưa)."""
    key = 'notes7202-sai:' + hashlib.sha256(f'{ip}|{username.lower()}'.encode()).hexdigest()
    return key, cache.get(key, 0) >= SAI_TOI_DA


def dang_nhap(username, password, machine, ip):
    """Trả về (token, user) hoặc JsonResponse báo lỗi."""
    key, qua_nhieu = dem_sai(ip, username)
    if qua_nhieu:
        return loi('Sai mật khẩu quá nhiều lần. Thử lại sau 5 phút.', 429)
    user = authenticate(username=_ten_dung(username), password=password)
    if user is None:
        bao_khach = _khach_chua_dung(username, password)
        if bao_khach:
            return loi(bao_khach, 403, 'khach')
        cache.add(key, 0, KHOA_GIAY)
        cache.incr(key)
        return loi('Sai tên đăng nhập hoặc mật khẩu.', 401)
    cache.delete(key)
    sai_ip = kiem_tra_ip(user, ip)
    if sai_ip:
        ghi_ip_bi_tu_choi(user, ip, machine)
        return loi(sai_ip, 403, 'ip')
    IpBiTuChoi.objects.filter(user=user).delete()
    token = secrets.token_urlsafe(32)
    DesktopToken.objects.create(
        user=user, token_hash=_bam(token), auth_hash=user.get_session_auth_hash(),
        machine=machine[:100], ip=ip, last_used=timezone.now(),
    )
    DaNhanTin.objects.bulk_create([DaNhanTin(user=user, tin_cuoi=0)], ignore_conflicts=True)
    return token, user


def nguoi_dung_app():
    """(id những người đang mở Notes7202, id những người đã từng đăng nhập)."""
    may = {f'notes7202-online-{pk}': u for pk, u in DesktopToken.objects.values_list('pk', 'user_id')}
    da_dung = {*may.values(), *DaNhanTin.objects.values_list('user_id', flat=True)}
    return sorted({may[k] for k in cache.get_many(may)}), sorted(da_dung)


def api(method, toi_da=0):
    """
    Decorator: kiểm tra mã truy cập và IP, đọc JSON vào request.data, gắn request.user.
    toi_da > 0: nhận cả multipart (có file) tới bấy nhiêu byte.
    """
    def wrap(view):
        @csrf_exempt        # không dùng cookie nên không có nguy cơ CSRF
        @wraps(view)
        def inner(request, *args, **kwargs):
            if request.method != method:
                return loi('Sai phương thức.', 405)
            scheme, _, token = request.headers.get('Authorization', '').partition(' ')
            row = None
            if scheme == 'Bearer' and token:
                row = DesktopToken.objects.select_related('user__profile', 'user__khach').filter(token_hash=_bam(token)).first()
            now = timezone.now()
            if (row is None or not row.user.is_active or now - row.last_used > HET_HAN
                    or not constant_time_compare(row.auth_hash, row.user.get_session_auth_hash())):
                return loi('Phiên đăng nhập đã hết hạn.', 401, 'login')
            sai_ip = kiem_tra_ip(row.user, request.META['REMOTE_ADDR'])
            if sai_ip:
                ghi_ip_bi_tu_choi(row.user, request.META['REMOTE_ADDR'], row.machine)
                return loi(sai_ip, 403, 'ip')
            # Ghi thưa để không tạo thao tác ghi SQLite ở mỗi lần đồng bộ
            version = request.headers.get('X-Phien-Ban', '')[:20]
            if now - row.last_used > timedelta(minutes=10) or version != row.version:
                DesktopToken.objects.filter(pk=row.pk).update(last_used=now, version=version)
            cache.set(f'notes7202-online-{row.pk}', 1, ONLINE_GIAY)
            request.user = row.user
            request.desktop_token = row
            if toi_da and request.content_type == 'multipart/form-data':
                if int(request.META.get('CONTENT_LENGTH') or 0) > toi_da:
                    return loi('File quá lớn.')
                request.data = request.POST.dict()
            elif method == 'POST':
                try:
                    request.data = json.loads(request.body or b'{}')
                except ValueError:
                    return loi('Dữ liệu không hợp lệ.')
                if not isinstance(request.data, dict):
                    return loi('Dữ liệu không hợp lệ.')
            return view(request, *args, **kwargs)
        return inner
    return wrap
