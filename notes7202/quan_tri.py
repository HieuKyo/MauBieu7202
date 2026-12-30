"""
Trang quản trị Notes7202 — chỉ Superuser.
Cố ý KHÔNG có chức năng đọc tin nhắn riêng hay việc cá nhân của nhân viên.
"""
import re
from datetime import timedelta
from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, F, Max, Sum
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from messaging.models import Message, NhatKyTep
from messaging.tep import NGAY_GIU
from tasks.models import Task
from tasks.phong import ALL, PHONG, PHONG_GIAO_DICH, phong_cua, ten_phong

from .auth import HET_HAN, dang_online
from .models import AnhDaiDien, BanUngDung, CaiDatChung, DesktopToken, IpBiTuChoi, PhienTuXa, TaiKhoanKhach, ThongBao

DAU_GOI = b'N7202CN1'       # đầu file gói cập nhật, sau đó là 256 byte chữ ký rồi tới file .exe
GOI_TOI_DA = 50 * 1024 * 1024


def quan_tri(view):
    @login_required
    @wraps(view)
    def inner(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return inner


def _nhan_vien():
    """User đang hoạt động có hồ sơ, xếp theo phòng rồi tên."""
    ds = list(User.objects.filter(is_active=True, profile__isnull=False).select_related('profile').order_by('profile__full_name'))
    for u in ds:
        u.phong = phong_cua(u)
        u.ten_phong = ten_phong(u.phong) or '(chưa khai phòng)'
    thu_tu = {ma: i for i, ma in enumerate(PHONG)}
    return sorted(ds, key=lambda u: thu_tu.get(u.phong, 99))


# ---------- Nhân viên, IP, đăng xuất từ xa ----------

@quan_tri
def nhan_vien_view(request):
    ds = _nhan_vien()
    may = {}
    for t in DesktopToken.objects.filter(last_used__gte=timezone.now() - HET_HAN):
        t.online = dang_online(t.pk)
        may.setdefault(t.user_id, []).append(t)
    tu_choi = {x.user_id: x for x in IpBiTuChoi.objects.all()}
    nguoi_theo_ip = {}
    for u in ds:
        if u.profile.ip_address:
            nguoi_theo_ip.setdefault(u.profile.ip_address, []).append(u)
    co_anh = set(AnhDaiDien.objects.values_list('user_id', flat=True))
    for u in ds:
        u.co_anh = u.pk in co_anh
        u.may = may.get(u.pk, [])
        u.online = any(t.online for t in u.may)
        u.tu_choi = tu_choi.get(u.pk)
        u.trung_ip = [x.profile.full_name for x in nguoi_theo_ip.get(u.profile.ip_address, []) if x.pk != u.pk]
    loc = request.GET.get('loc', '')
    dem = {
        'online': sum(u.online for u in ds),
        'chua_dung': sum(not u.may for u in ds),
        'thieu_ip': sum(not u.profile.ip_address for u in ds),
        'ip_loi': sum(bool(u.tu_choi or u.trung_ip) for u in ds),
    }
    dieu_kien = {
        'online': lambda u: u.online, 'chua_dung': lambda u: not u.may,
        'thieu_ip': lambda u: not u.profile.ip_address, 'ip_loi': lambda u: u.tu_choi or u.trung_ip,
    }.get(loc)
    ban = BanUngDung.moi_nhat()
    return render(request, 'notes7202/qt_nhan_vien.html', {
        'trang': 'nhan_vien', 'tong': len(ds), 'dem': dem, 'loc': loc,
        'ds': [u for u in ds if dieu_kien(u)] if dieu_kien else ds,
        'moi_nhat': ban.version if ban else '',
    })


@quan_tri
@require_POST
def duyet_ip(request, user_id):
    """Lấy IP của lần đăng nhập bị từ chối vào hồ sơ nhân viên."""
    x = get_object_or_404(IpBiTuChoi.objects.select_related('user__profile'), user_id=user_id)
    # IP trên nút bấm phải đúng IP đang lưu: người đó có thể vừa thử từ máy khác
    if request.POST.get('ip') != x.ip:
        messages.error(request, 'IP vừa thay đổi, xem lại rồi bấm lần nữa.')
        return redirect('notes7202:qt_nhan_vien')
    profile = x.user.profile
    khac = type(profile).objects.filter(ip_address=x.ip, user__is_active=True).exclude(pk=profile.pk).first()
    if khac:
        messages.error(request, f'IP {x.ip} đang thuộc hồ sơ của {khac.full_name}. Sửa hồ sơ đó trước.')
    else:
        profile.ip_address = x.ip
        profile.save(update_fields=['ip_address', 'updated_at'])
        x.delete()
        messages.success(request, f'Đã đặt IP {x.ip} cho {profile.full_name}.')
    return redirect('notes7202:qt_nhan_vien')


@quan_tri
@require_POST
def dang_xuat_may(request, token_id):
    t = get_object_or_404(DesktopToken, pk=token_id)
    t.delete()
    messages.success(request, f'Đã đăng xuất {t.user.username} khỏi máy {t.machine or t.ip}.')
    return redirect('notes7202:qt_nhan_vien')


# ---------- Tài khoản khách, ảnh đại diện ----------

NGAY_KHONG_DUNG = 90        # khách lâu không dùng: Admin xem lại có nên khóa (rà soát tài khoản định kỳ)


def _ve(request, mac_dinh):
    """Quay lại đúng trang (kèm bộ lọc) đã bấm nút; chỉ nhận đường dẫn trong trang này."""
    nxt = request.POST.get('ve', '')
    return redirect(nxt if nxt.startswith('/') and not nxt.startswith('//') and '\\' not in nxt else mac_dinh)


@quan_tri
def khach_view(request):
    loc = request.GET.get('loc', TaiKhoanKhach.CHO)
    dung = dict(DesktopToken.objects.filter(user__khach__isnull=False).values('user_id').annotate(m=Max('last_used')).values_list('user_id', 'm'))
    co_anh = set(AnhDaiDien.objects.values_list('user_id', flat=True))
    ds = list(TaiKhoanKhach.objects.select_related('user', 'xu_ly_boi__profile'))
    han = timezone.now() - timedelta(days=NGAY_KHONG_DUNG)
    for k in ds:
        k.dung_cuoi = dung.get(k.user_id)
        k.co_anh = k.user_id in co_anh
        k.lau_khong_dung = k.trang_thai == TaiKhoanKhach.DUYET and (k.dung_cuoi or k.xu_ly_luc or k.tao_luc) < han
    dem = {ma: sum(k.trang_thai == ma for k in ds) for ma, _ in TaiKhoanKhach.TRANG_THAI}
    dem['lau'] = sum(k.lau_khong_dung for k in ds)
    return render(request, 'notes7202/qt_khach.html', {
        'trang': 'khach', 'loc': loc, 'dem': dem, 'ngay_khong_dung': NGAY_KHONG_DUNG, 'nut': [(ma, ten, dem[ma]) for ma, ten in TaiKhoanKhach.TRANG_THAI],
        'ds': [k for k in ds if (k.lau_khong_dung if loc == 'lau' else k.trang_thai == loc)],
    })


@quan_tri
@require_POST
def xu_ly_khach(request, pk, viec):
    """duyet / khoa / mo: đổi trạng thái; xoa: xóa hẳn tài khoản cùng tin nhắn, việc, ảnh (từ chối đơn cũng là xóa)."""
    k = get_object_or_404(TaiKhoanKhach.objects.select_related('user'), pk=pk)
    u = k.user
    moi = {'duyet': TaiKhoanKhach.DUYET, 'mo': TaiKhoanKhach.DUYET, 'khoa': TaiKhoanKhach.KHOA}.get(viec)
    if viec == 'xoa':
        ten = k.ho_ten
        u.delete()
        messages.success(request, f'Đã xóa tài khoản khách {ten} và toàn bộ thông tin của tài khoản này.')
        return _ve(request, 'notes7202:qt_khach')
    if moi is None:
        raise PermissionDenied
    with transaction.atomic():
        k.trang_thai, k.xu_ly_boi, k.xu_ly_luc = moi, request.user, timezone.now()
        k.save(update_fields=['trang_thai', 'xu_ly_boi', 'xu_ly_luc'])
        u.is_active = moi == TaiKhoanKhach.DUYET
        u.save(update_fields=['is_active'])
        if not u.is_active:
            DesktopToken.objects.filter(user=u).delete()     # đang mở Notes7202 thì bị đăng xuất ngay
    messages.success(request, f'{k.ho_ten}: ' + ('đã duyệt, đăng nhập Notes7202 được rồi.' if viec == 'duyet'
                                                 else 'đã mở khóa.' if viec == 'mo' else 'đã khóa và đăng xuất khỏi mọi máy.'))
    return _ve(request, 'notes7202:qt_khach')


@quan_tri
def xem_anh(request, user_id):
    """Admin xem ảnh đại diện (64 px) để biết có phù hợp không."""
    a = get_object_or_404(AnhDaiDien, user_id=user_id)
    if not a.nho.storage.exists(a.nho.name):
        raise Http404
    return FileResponse(a.nho.open('rb'), content_type='image/jpeg', headers={'Cache-Control': 'private, max-age=300'})


@quan_tri
@require_POST
def xoa_anh(request, user_id):
    """Gỡ ảnh đại diện không phù hợp. Người đó vẫn đặt lại được ảnh khác."""
    AnhDaiDien.objects.filter(user_id=user_id).delete()
    messages.success(request, 'Đã gỡ ảnh đại diện.')
    return _ve(request, 'notes7202:qt_nhan_vien')


# ---------- Thông báo quan trọng ----------

@quan_tri
def thong_bao_view(request):
    if request.method == 'POST':
        title, content, room = (request.POST.get(k, '').strip() for k in ('title', 'content', 'room'))
        if not title or not content or len(title) > 200 or len(content) > 5000 or (room != ALL and room not in PHONG):
            messages.error(request, 'Nhập đủ tiêu đề (tối đa 200 ký tự), nội dung (tối đa 5000 ký tự) và nơi nhận.')
        else:
            ThongBao.objects.create(title=title, content=content, room=room, created_by=request.user)
            messages.success(request, 'Đã gửi. Các máy đang mở Notes7202 sẽ hiện trong vài giây.')
            return redirect('notes7202:qt_thong_bao')
    nhan_vien = _nhan_vien()
    ds = list(ThongBao.objects.prefetch_related('da_doc')[:30])
    for t in ds:
        nguoi = [u for u in nhan_vien if t.danh_cho(u)]
        da = {d.user_id: d.read_at for d in t.da_doc.all()}
        t.da = [(u, da[u.pk]) for u in nguoi if u.pk in da]
        t.chua = [u for u in nguoi if u.pk not in da]
    return render(request, 'notes7202/qt_thong_bao.html', {
        'trang': 'thong_bao', 'ds': ds, 'phong': [(ALL, ten_phong(ALL))] + list(PHONG.items()),
        'cu': request.POST,
    })


@quan_tri
@require_POST
def ket_thuc_thong_bao(request, pk):
    ThongBao.objects.filter(pk=pk).update(is_active=False)
    messages.success(request, 'Đã kết thúc: thông báo không hiện thêm trên máy nào nữa.')
    return redirect('notes7202:qt_thong_bao')


# ---------- Thống kê giao việc ----------

@quan_tri
def thong_ke_view(request):
    """Chỉ tính việc được giao cho người khác; việc tự ghi là chuyện riêng của mỗi người."""
    cot = ('cho_nhan', 'dang_lam', 'qua_han', 'xong')
    dem = {}
    han_xong = timezone.now() - timedelta(days=30)
    for t in Task.objects.filter(assigned_to__isnull=False).exclude(assigned_to=F('created_by')):
        d = dem.setdefault(t.assigned_to_id, dict.fromkeys(cot, 0))
        if t.is_completed:
            d['xong'] += bool(t.completed_at and t.completed_at >= han_xong)
            continue
        d['cho_nhan' if t.status == 'waiting' else 'dang_lam'] += 1
        d['qua_han'] += t.is_overdue
    phong = {}
    for u in _nhan_vien():
        u.so = dem.get(u.pk, dict.fromkeys(cot, 0))
        p = phong.setdefault(u.ten_phong, {'ten': u.ten_phong, 'nguoi': [], 'so': dict.fromkeys(cot, 0)})
        p['nguoi'].append(u)
        for c in cot:
            p['so'][c] += u.so[c]
    tong = {c: sum(p['so'][c] for p in phong.values()) for c in cot}
    return render(request, 'notes7202/qt_thong_ke.html', {'trang': 'thong_ke', 'phong': phong.values(), 'tong': tong})


# ---------- Cập nhật ứng dụng ----------

def doc_phien_ban(goi):
    """Phiên bản "1.2.0" ghi trong file .exe của gói cập nhật, None nếu không phải gói Notes7202."""
    exe = goi[len(DAU_GOI) + 256:]
    if not goi.startswith(DAU_GOI) or exe[:2] != b'MZ' or 'Notes7202'.encode('utf-16-le') not in exe:
        return None
    i = exe.find('FileVersion'.encode('utf-16-le'))
    if i < 0:
        return None
    m = re.search(r'FileVersion\0+(\d{1,5}\.\d{1,5}\.\d{1,5})', exe[i:i + 120].decode('utf-16-le', 'replace'))
    return m and m.group(1)


@quan_tri
def cap_nhat_view(request):
    if request.method == 'POST':
        f = request.FILES.get('goi')
        version = doc_phien_ban(f.read()) if f and f.size <= GOI_TOI_DA else None
        if not version:
            messages.error(request, 'File không phải gói cập nhật Notes7202 (.capnhat).')
        elif BanUngDung.objects.filter(version=version).exists():
            messages.error(request, f'Bản {version} đã có trên máy chủ. Tăng số phiên bản rồi đóng gói lại.')
        else:
            f.seek(0)
            f.name = f'Notes7202-{version}.capnhat'
            BanUngDung.objects.create(version=version, file=f, notes=request.POST.get('notes', '').strip()[:1000], created_by=request.user)
            messages.success(request, f'Đã phát hành bản {version}. Các máy sẽ hỏi người dùng cập nhật.')
        return redirect('notes7202:qt_cap_nhat')
    dung = {}
    for v in DesktopToken.objects.filter(last_used__gte=timezone.now() - HET_HAN).values_list('version', flat=True):
        dung[v or '(không rõ)'] = dung.get(v or '(không rõ)', 0) + 1
    return render(request, 'notes7202/qt_cap_nhat.html', {
        'trang': 'cap_nhat', 'ds': sorted(BanUngDung.objects.select_related('created_by'), key=lambda b: b.so, reverse=True),
        'dung': sorted(dung.items(), reverse=True),
    })


@quan_tri
@require_POST
def doi_phat_hanh(request, pk):
    b = get_object_or_404(BanUngDung, pk=pk)
    b.is_active = not b.is_active
    b.save(update_fields=['is_active'])
    messages.success(request, f'Bản {b.version}: ' + ('phát hành lại.' if b.is_active else 'đã dừng phát hành. Máy nào đã cập nhật thì vẫn giữ bản này.'))
    return redirect('notes7202:qt_cap_nhat')


# ---------- Gửi file ----------

@quan_tri
def gui_file_view(request):
    """Ai gửi, ai tải, lúc nào. Không hiện tên file, nội dung hay người nhận."""
    return render(request, 'notes7202/qt_gui_file.html', {
        'trang': 'gui_file', 'ngay_giu': NGAY_GIU, 'ds': NhatKyTep.objects.select_related('user__profile')[:200],
        'dang_luu': Message.objects.exclude(file='').aggregate(so=Count('pk'), tong=Sum('file_size')),
    })


# ---------- Hỗ trợ từ xa ----------

@quan_tri
def tu_xa_view(request):
    """Nhật ký: ai kết nối vào máy nào, lúc nào, bao lâu, lý do."""
    return render(request, 'notes7202/qt_tu_xa.html', {
        'trang': 'tu_xa', 'bat': CaiDatChung.lay().cho_tu_xa,
        'ds': PhienTuXa.objects.select_related('admin__profile', 'user__profile', 'user__khach')[:200],
    })


# ---------- Cài đặt chung ----------

@quan_tri
def cai_dat_view(request):
    cd = CaiDatChung.lay()
    chi_nhanh = [('HOI_SO', 'Hội sở')] + list(PHONG_GIAO_DICH.items())
    if request.method == 'POST':
        cd.mien_kiem_tra_ip = ','.join(m for m, _ in chi_nhanh if m in request.POST.getlist('mien_ip'))
        cd.moi_nguoi_gui_toan_chi_nhanh = 'gui_toan' in request.POST
        cd.cho_gui_file = 'gui_file' in request.POST
        cd.cho_tu_xa = 'tu_xa' in request.POST
        cd.save()
        messages.success(request, 'Đã lưu cài đặt.')
        return redirect('notes7202:qt_cai_dat')
    return render(request, 'notes7202/qt_cai_dat.html', {
        'trang': 'cai_dat', 'cd': cd, 'chi_nhanh': chi_nhanh, 'mien_env': settings.NOTES7202_MIEN_KIEM_TRA_IP,
    })
