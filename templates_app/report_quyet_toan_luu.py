"""
Lưu tiến trình Mẫu 30, 31/QT vào Kỳ báo cáo (BaoCaoKy) để mở lại làm tiếp.

Mỗi mẫu mỗi kỳ (tháng của ngày số liệu) một bản: so_lieu = {'form': {tên ô: [giá trị]}, 'so_du': {TK: số dư}, 'ten_file'}.
Mẫu 31 có tên khách hàng: chỉ người lập và người có quyền xem kỳ (Admin, TP, BGĐ) mở được; nhật ký không giữ bản sao số liệu.
"""
import json
from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.utils.datastructures import MultiValueDict
from django.views.decorators.http import require_POST

from .bao_cao_ky_views import _doc_ky, _ten_nguoi, co_quyen_xem_ky
from .models import BaoCaoKy, BaoCaoKyLichSu

TRANG = {'qt_mau_30': 'quyet_toan_mau_30', 'qt_mau_31': 'quyet_toan_mau_31'}


def ky_so_du(so_du):
    """Số dư GLCB41 gắn chữ ký để trang gửi kèm khi lưu/xuất: không sửa được, không lẫn khi mở nhiều tab."""
    return signing.dumps(so_du, salt='qt-so-du', compress=True)


def doc_so_du_ky(chuoi):
    """Ngược với ky_so_du; sai chữ ký → None."""
    try:
        return signing.loads(chuoi, salt='qt-so-du')
    except signing.BadSignature:
        return None


def _duoc_mo(user, ban):
    return ban.nguoi_lap_id == user.id or co_quyen_xem_ky(user)


def _luc(ban):
    return ban.ngay_lap.isoformat()


def mo_ban_luu(request, loai):
    """?ky=YYYY-MM → bản đã lưu người này được mở, hoặc None (kèm thông báo nếu có yêu cầu mở)."""
    if 'ky' not in request.GET:
        return None
    ky = _doc_ky(request.GET['ky'])
    ban = ky and BaoCaoKy.objects.filter(loai=loai, ky=ky, ngay_lap__isnull=False).select_related('nguoi_lap__profile').first()
    if not ban or not _duoc_mo(request.user, ban):
        messages.error(request, 'Không có mẫu đã lưu của kỳ này, hoặc bạn không có quyền mở.')
        return None
    return ban


def ngu_canh(request, loai, ban=None):
    """Danh sách mẫu đã lưu và bản đang mở, cho trang Mẫu 30/31."""
    ds = BaoCaoKy.objects.filter(loai=loai, ngay_lap__isnull=False).select_related('nguoi_lap__profile')
    return {
        'loai': loai,
        'ds_da_luu': [{'ky': b.ky.strftime('%Y-%m'), 'ten_ky': b.ky.strftime('%m/%Y'), 'nguoi_lap': _ten_nguoi(b.nguoi_lap),
                       'luc': b.ngay_lap, 'da_chot': b.da_chot} for b in ds if _duoc_mo(request.user, b)],
        'ban_luu': ban and {'luc': _luc(ban), 'ten_ky': ban.ky.strftime('%m/%Y'), 'da_chot': ban.da_chot, 'form': ban.so_lieu['form']},
    }


@login_required
@require_POST
def quyet_toan_luu(request):
    """Lưu tiến trình (JSON: loai, form, so_du_ky, ten_file, luc = lần lưu đang mở, ghi_de)."""
    def loi(message, status=400, **them):
        return JsonResponse({'ok': False, 'message': message, **them}, status=status)

    try:
        d = json.loads(request.body)
        loai, form = d['loai'], d['form']
        ngay = date.fromisoformat(form['ngay'][0])
        hop_le = loai in TRANG and all(isinstance(v, list) and all(isinstance(x, str) for x in v) for v in form.values())
    except (ValueError, KeyError, TypeError, IndexError, AttributeError):
        hop_le = False
    so_du = doc_so_du_ky(str(d.get('so_du_ky'))) if hop_le else None
    if so_du is None:
        return loi('Dữ liệu không hợp lệ. Kiểm tra lại Ngày số liệu.')

    ky, ten_ky = ngay.replace(day=1), ngay.strftime('%m/%Y')
    with transaction.atomic():
        ban, _ = BaoCaoKy.objects.get_or_create(loai=loai, ky=ky)
        if ban.da_chot:
            return loi(f'Kỳ {ten_ky} đã chốt, không lưu được. Cần Trưởng phòng/BGĐ mở khóa trước.', 409)
        if ban.ngay_lap:
            if not _duoc_mo(request.user, ban):
                return loi(f'Kỳ {ten_ky} đã có bản lưu của {_ten_nguoi(ban.nguoi_lap)}, bạn không ghi đè được.', 403)
            if d.get('luc') != _luc(ban) and d.get('ghi_de') is not True:
                return loi(f'Kỳ {ten_ky} đã có bản lưu khác, lưu lúc {timezone.localtime(ban.ngay_lap):%d/%m/%Y %H:%M}. '
                           'Ghi đè bằng số liệu đang mở?', 409, hoi_ghi_de=True)
        else:
            ban.nguoi_lap = request.user    # người lưu đầu tiên; người khác sửa giúp thì không đổi
        ban.so_lieu = {'form': form, 'so_du': so_du, 'ten_file': str(d.get('ten_file') or '')[:255]}
        ban.ngay_lap = timezone.now()
        ban.save()
        BaoCaoKyLichSu.objects.create(bao_cao_ky=ban, hanh_dong='luu', nguoi=request.user)
    if loai == 'qt_mau_30':
        from .report_quyet_toan_views import ghi_phien
        ghi_phien(request, so_du, MultiValueDict(form))     # Mẫu 31 lấy tài khoản, mẫu thêm từ đây
    return JsonResponse({'ok': True, 'luc': _luc(ban), 'message': f'Đã lưu kỳ {ten_ky} lúc {timezone.localtime(ban.ngay_lap):%H:%M}.'})


@login_required
@require_POST
def quyet_toan_xoa(request):
    """Xóa một mẫu đã lưu (form: loai, ky). Kỳ đã chốt thì không xóa."""
    loai, ky = request.POST.get('loai'), _doc_ky(request.POST.get('ky'))
    ban = BaoCaoKy.objects.filter(loai=loai, ky=ky).first() if loai in TRANG and ky else None
    if not ban or not _duoc_mo(request.user, ban):
        messages.error(request, 'Không có mẫu đã lưu này, hoặc bạn không có quyền xóa.')
    elif ban.da_chot:
        messages.error(request, f'Kỳ {ky:%m/%Y} đã chốt, không xóa được.')
    else:
        ban.delete()
        messages.success(request, f'Đã xóa mẫu đã lưu kỳ {ky:%m/%Y}.')
    return redirect(TRANG.get(loai, 'quyet_toan'))
