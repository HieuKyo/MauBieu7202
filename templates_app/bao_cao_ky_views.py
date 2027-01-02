"""
Kỳ báo cáo: lưu số liệu báo cáo theo tháng, chốt/khóa kỳ, trang theo dõi các kỳ.

- Ai dùng được báo cáo thì lưu được bản nháp (Tồn quỹ ATM, Tiền mặt BQ: lưu từ trình duyệt).
- Admin, Trưởng phòng, Ban Giám đốc: xem các kỳ đã lưu, chốt và mở khóa.
- Kỳ đã chốt: không lưu đè/xóa số liệu kỳ đó (kể cả Mở tài khoản, Nộp/rút ATM) cho tới khi mở khóa.
"""
import json
from datetime import date, datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseForbidden, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .models import ATMReportUpload, BaoCaoKy, BaoCaoKyLichSu, DongMoTaiKhoanHistory

CHUC_VU_XEM_KY = ('GIAM_DOC', 'PHO_GIAM_DOC', 'TRUONG_PHONG')
# Báo cáo lưu số liệu từ trình duyệt qua luu_ky_api
LOAI_LUU_TU_TRINH_DUYET = ('ton_quy_atm', 'tien_mat_bq')
# Báo cáo xử lý trên máy chủ: lưu kết quả đang có trong phiên làm việc (khóa session) qua luu_ky_phien_api
LOAI_LUU_TU_PHIEN = {'thu_ho': 'thu_ho_hoc_phi_data', 'tiet_kiem_tra_lai': 'tktl_result'}


def co_quyen_xem_ky(user):
    """Admin, Trưởng phòng, Ban Giám đốc: xem các kỳ đã lưu, chốt và mở khóa."""
    if user.is_superuser:
        return True
    profile = getattr(user, 'profile', None)
    return bool(profile and profile.position in CHUC_VU_XEM_KY)


def ky_da_chot(loai, ky):
    return BaoCaoKy.objects.filter(loai=loai, ky=ky, da_chot=True).exists()


def _doc_ky(value):
    """'YYYY-MM' -> ngày đầu tháng, sai định dạng -> None."""
    try:
        return datetime.strptime(value or '', '%Y-%m').date()
    except ValueError:
        return None


@login_required
@require_POST
def luu_ky_api(request):
    """Lưu nháp số liệu một kỳ (JSON: loai, ky 'YYYY-MM', so_lieu). Kỳ đã chốt thì từ chối."""
    try:
        data = json.loads(request.body)
    except ValueError:
        return JsonResponse({'ok': False, 'message': 'Dữ liệu không hợp lệ.'}, status=400)
    loai, ky, so_lieu = data.get('loai'), _doc_ky(data.get('ky')), data.get('so_lieu')
    if loai not in LOAI_LUU_TU_TRINH_DUYET or not ky or not isinstance(so_lieu, dict):
        return JsonResponse({'ok': False, 'message': 'Dữ liệu không hợp lệ.'}, status=400)
    return _luu_so_lieu(request, loai, ky, so_lieu)


@login_required
@require_POST
def luu_ky_phien_api(request):
    """Lưu nháp kết quả báo cáo đang có trong phiên làm việc (JSON: loai, ky 'YYYY-MM', ngay_so_lieu 'YYYY-MM-DD')."""
    try:
        data = json.loads(request.body)
    except ValueError:
        return JsonResponse({'ok': False, 'message': 'Dữ liệu không hợp lệ.'}, status=400)
    loai, ky = data.get('loai'), _doc_ky(data.get('ky'))
    if loai not in LOAI_LUU_TU_PHIEN:
        return JsonResponse({'ok': False, 'message': 'Dữ liệu không hợp lệ.'}, status=400)
    if not ky:
        return JsonResponse({'ok': False, 'message': 'Vui lòng chọn kỳ báo cáo (tháng).'}, status=400)
    ket_qua = request.session.get(LOAI_LUU_TU_PHIEN[loai])
    if not ket_qua:
        return JsonResponse({'ok': False, 'message': 'Chưa có kết quả để lưu. Vui lòng xử lý báo cáo trước.'}, status=400)
    so_lieu = {'ket_qua': ket_qua}
    if loai == 'tiet_kiem_tra_lai':
        try:
            ngay = datetime.strptime(data.get('ngay_so_lieu') or '', '%Y-%m-%d').date()
        except ValueError:
            return JsonResponse({'ok': False, 'message': 'Vui lòng chọn ngày số liệu.'}, status=400)
        so_lieu['ngay_so_lieu'] = ngay.strftime('%d/%m/%Y')
    return _luu_so_lieu(request, loai, ky, so_lieu)


def luu_ky(user, loai, ky, so_lieu):
    """Lưu nháp số liệu một kỳ. Trả về (đã lưu?, thông báo); kỳ đã chốt thì không lưu."""
    ten_ky = ky.strftime('%m/%Y')
    bao_cao, _ = BaoCaoKy.objects.get_or_create(loai=loai, ky=ky)
    if bao_cao.da_chot:
        return False, f'Kỳ {ten_ky} đã chốt, không lưu được. Cần Trưởng phòng/BGĐ mở khóa trước.'
    bao_cao.so_lieu = so_lieu
    bao_cao.nguoi_lap = user
    bao_cao.ngay_lap = timezone.now()
    bao_cao.save()
    BaoCaoKyLichSu.objects.create(bao_cao_ky=bao_cao, hanh_dong='luu', nguoi=user, so_lieu=so_lieu)
    return True, f'Đã lưu kỳ {ten_ky} (nháp).'


def ky_da_chot_cua(loai):
    """Các tháng đã chốt của một báo cáo, dạng 'YYYY-MM' (để trang báo cáo cảnh báo trước khi chạy)."""
    return [k.strftime('%Y-%m') for k in BaoCaoKy.objects.filter(loai=loai, da_chot=True).values_list('ky', flat=True)]


def _luu_so_lieu(request, loai, ky, so_lieu):
    ok, message = luu_ky(request.user, loai, ky, so_lieu)
    return JsonResponse({'ok': ok, 'message': message}, status=200 if ok else 409)


def _co_so_lieu(loai, ky):
    """Kỳ có số liệu chưa: Mở tài khoản, Nộp/rút ATM xem ở bảng riêng; còn lại xem bản ghi kỳ."""
    if loai == 'mo_tai_khoan':
        return DongMoTaiKhoanHistory.objects.filter(report_month=ky).exists()
    if loai == 'nop_rut_atm':
        return ATMReportUpload.objects.filter(report_period=ky).exists()
    return BaoCaoKy.objects.filter(loai=loai, ky=ky, ngay_lap__isnull=False).exists()


@login_required
@require_POST
def chot_ky(request):
    """Chốt hoặc mở khóa một kỳ (form: loai, ky 'YYYY-MM', hanh_dong chot/mo_khoa)."""
    if not co_quyen_xem_ky(request.user):
        return HttpResponseForbidden('Chỉ Admin, Trưởng phòng, Ban Giám đốc được chốt/mở khóa kỳ.')
    loai, ky, hanh_dong = request.POST.get('loai'), _doc_ky(request.POST.get('ky')), request.POST.get('hanh_dong')
    if loai not in dict(BaoCaoKy.LOAI_CHOICES) or not ky or hanh_dong not in ('chot', 'mo_khoa'):
        messages.error(request, 'Dữ liệu không hợp lệ.')
        return redirect('theo_doi_ky')

    ten = f"{dict(BaoCaoKy.LOAI_CHOICES)[loai]} kỳ {ky.strftime('%m/%Y')}"
    if hanh_dong == 'chot':
        if not _co_so_lieu(loai, ky):
            messages.error(request, f'{ten} chưa có số liệu, không chốt được.')
            return redirect(f"{reverse('theo_doi_ky')}?nam={ky.year}")
        bao_cao, _ = BaoCaoKy.objects.get_or_create(loai=loai, ky=ky)
        bao_cao.da_chot, bao_cao.nguoi_chot, bao_cao.ngay_chot = True, request.user, timezone.now()
        messages.success(request, f'Đã chốt {ten}.')
    else:
        bao_cao = BaoCaoKy.objects.filter(loai=loai, ky=ky).first()
        if not bao_cao:
            return redirect(f"{reverse('theo_doi_ky')}?nam={ky.year}")
        bao_cao.da_chot, bao_cao.nguoi_chot, bao_cao.ngay_chot = False, None, None
        messages.success(request, f'Đã mở khóa {ten}.')
    bao_cao.save()
    BaoCaoKyLichSu.objects.create(bao_cao_ky=bao_cao, hanh_dong=hanh_dong, nguoi=request.user)
    return redirect(f"{reverse('theo_doi_ky')}?nam={ky.year}")


def doc_ky_xem(request, cac_loai):
    """?xem=<loai>&ky=YYYY-MM: kỳ đã lưu để xem lại (chỉ Admin/TP/BGĐ), hoặc None."""
    loai, ky = request.GET.get('xem'), _doc_ky(request.GET.get('ky'))
    if loai not in cac_loai or not ky or not co_quyen_xem_ky(request.user):
        return None
    bao_cao = BaoCaoKy.objects.filter(loai=loai, ky=ky, ngay_lap__isnull=False).select_related('nguoi_lap').first()
    if not bao_cao:
        return None
    return {
        'loai': loai, 'ten': bao_cao.get_loai_display(), 'ky': ky.strftime('%m/%Y'), 'ma_ky': ky.strftime('%Y-%m'),
        'thang': ky.month, 'nam': ky.year, 'da_chot': bao_cao.da_chot, 'so_lieu': bao_cao.so_lieu,
        'nguoi_lap': _ten_nguoi(bao_cao.nguoi_lap),
        'ngay_lap': timezone.localtime(bao_cao.ngay_lap).strftime('%d/%m/%Y %H:%M'),
    }


_TRANG_XEM = {'ton_quy_atm': 'atm_fund_balance', 'tien_mat_bq': 'atm_fund_balance',
              'thu_ho': 'thu_ho_hoc_phi_report', 'tiet_kiem_tra_lai': 'tiet_kiem_tra_lai',
              'lai_ton_dong': 'lai_ton_dong_report', 'lai_du_thu_6_thang': 'lai_ton_dong_report',
              'qt_mau_30': 'quyet_toan_mau_30', 'qt_mau_31': 'quyet_toan_mau_31',
              'mau_1a_thien_tinh': 'mau_1a_thien_tinh', 'bao_cao_thang': 'bao_cao_thang', 'tong_ket_nam': 'tong_ket_nam'}


def _link_xem(loai, ky):
    ma_ky = ky.strftime('%Y-%m')
    if loai in _TRANG_XEM:
        return f"{reverse(_TRANG_XEM[loai])}?xem={loai}&ky={ma_ky}"
    if loai == 'mo_tai_khoan':
        return reverse('dong_mo_tai_khoan_report')
    return f"{reverse('atm_transaction_report')}?period={ky.strftime('%Y-%m-%d')}&period_type=month"


def _ten_nguoi(user):
    if not user:
        return ''
    profile = getattr(user, 'profile', None)
    return (profile.full_name if profile and profile.full_name else '') or user.username


@login_required
def theo_doi_ky(request):
    """Lưới các báo cáo x 12 tháng của một năm: chưa có / nháp / đã chốt."""
    if not co_quyen_xem_ky(request.user):
        return HttpResponseForbidden('Chỉ Admin, Trưởng phòng, Ban Giám đốc được xem các kỳ báo cáo.')
    try:
        nam = int(request.GET.get('nam', ''))
    except ValueError:
        nam = timezone.localdate().year

    cac_thang = [date(nam, m, 1) for m in range(1, 13)]
    ban_ghi = {(b.loai, b.ky): b for b in BaoCaoKy.objects.filter(ky__year=nam).select_related('nguoi_lap', 'nguoi_chot')}
    co_mo_tk = set(DongMoTaiKhoanHistory.objects.filter(report_month__year=nam).values_list('report_month', flat=True))
    co_nop_rut = set(ATMReportUpload.objects.filter(report_period__year=nam).values_list('report_period', flat=True))

    hang = []
    for loai, ten in BaoCaoKy.LOAI_CHOICES:
        o = []
        for ky in cac_thang:
            b = ban_ghi.get((loai, ky))
            if loai == 'mo_tai_khoan':
                co = ky in co_mo_tk
            elif loai == 'nop_rut_atm':
                co = ky in co_nop_rut
            else:
                co = bool(b and b.ngay_lap)
            if b and b.da_chot:
                trang_thai = 'chot'
                ghi_chu = f"Chốt: {_ten_nguoi(b.nguoi_chot)} {timezone.localtime(b.ngay_chot):%d/%m/%Y %H:%M}"
            elif co:
                trang_thai = 'nhap'
                ghi_chu = f"Lưu: {_ten_nguoi(b.nguoi_lap)} {timezone.localtime(b.ngay_lap):%d/%m/%Y %H:%M}" if b and b.ngay_lap else 'Có số liệu, chưa chốt'
            else:
                trang_thai, ghi_chu = 'trong', 'Chưa có số liệu'
            o.append({'ky': ky.strftime('%Y-%m'), 'trang_thai': trang_thai, 'ghi_chu': ghi_chu,
                      'link': _link_xem(loai, ky) if trang_thai != 'trong' else ''})
        hang.append({'loai': loai, 'ten': ten, 'o': o})

    return render(request, 'templates_app/reports/theo_doi_ky.html', {
        'nam': nam, 'cac_thang': cac_thang, 'hang': hang,
    })
