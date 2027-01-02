"""
Báo cáo tháng: 7 mẫu gửi hằng tháng, bảng Hộ kinh doanh và các báo cáo tự thêm, trên một trang. Chỉ Admin dùng.

Tải file để lấy số, nhập tay các ô còn lại, lưu vào Kỳ báo cáo (loai 'bao_cao_thang'), xuất Excel. Chỉ lưu số tổng hợp.
"""
import io
import json
import re
import zipfile
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from .bao_cao_ky_views import _doc_ky, _ten_nguoi, luu_ky
from .bao_cao_thang_doc import CAC_FILE, SO_CUA_FILE, TEN_FILE, doc_cac_file, nhan_dang, ton_quy_atm
from .bao_cao_thang_mau import (BIEU_DO, CAC_MAU, CHU, DOI_CHIEU, GIU, LECH_CANH_BAO, LECH_KY, LECH_KY_TU, MA_DOI_CHIEU, TEN_LE, gia_tri, gia_tri_o, luoi, nguon_cua,
                                 o_cua_mau, so_sanh, tat_ca_ma, tong, truong_them, xuat)
from .models import BaoCaoKy
from .report_quyet_toan_views import _mac_dinh_ky, _tra_excel

LOAI = 'bao_cao_thang'
BAO_CAO_LAI = [('lai_ton_dong', 'Báo cáo Lãi tồn đọng', 'GLST07 kỳ này và kỳ so sánh'),
               ('lai_du_thu_6_thang', 'Lãi dự thu trên 6 tháng', 'GLST80 kỳ này và kỳ trước')]     # lập ở trang riêng, ở đây để mở và theo dõi
COT_KHAC = ('ten', 'nguon', 'noi_nhan', 'ghi_chu')


def chi_admin(view):
    """Chỉ Admin; trang thường thì về trang Báo cáo kèm thông báo."""
    @login_required
    def boc(request, *a, **k):
        if not request.user.is_superuser:
            messages.error(request, 'Chỉ Admin được dùng Báo cáo tháng.')
            return redirect('report_hub')
        return view(request, *a, **k)
    return boc


def _ky_truoc(ky):
    return BaoCaoKy.objects.filter(loai=LOAI, ky__lt=ky, ngay_lap__isnull=False).order_by('-ky').first()


def so_lieu_moi(ky):
    """Số liệu ban đầu của kỳ chưa lưu: lũy kế và các số ít đổi lấy từ kỳ đã lưu gần nhất."""
    d = {'thang': {}, 'truoc': {}, 'truoc_quy': {}, 'nguon': {}, 'khac': []}
    b = _ky_truoc(ky)
    if b:
        cu = b.so_lieu
        d['thang'] = {k: v for k, v in cu['thang'].items() if k in GIU}
        d['nguon'] = cu['nguon']
        d['khac'] = [{**k, 'xong': False, 'ghi_chu': ''} for k in cu['khac']]
        co_luy_ke = {h.split(':', 1)[1] for ma in CAC_MAU for s in o_cua_mau(ma, cu).values() for h in s['hang'] if h.startswith(('lk:', 'q:'))}
        if b.ky.year == ky.year:
            d['truoc'] = {k: v for k in co_luy_ke if (v := gia_tri(cu, 'lk:' + k)) is not None}
            if (b.ky.month - 1) // 3 == (ky.month - 1) // 3:
                d['truoc_quy'] = {k: v for k in co_luy_ke if (v := gia_tri(cu, 'q:' + k)) is not None}
        else:       # sang năm: điểm QR đến cuối năm trước = số cũ + lũy kế năm trước
            d['thang']['qr_nam_truoc'] = (cu['thang'].get('qr_nam_truoc') or 0) + (gia_tri(cu, 'lk:qr_moi') or 0)
    d['thang'].update(ton_quy_atm(ky))
    return d


def _bieu_do(ky):
    """12 tháng đến kỳ đang mở. Kỳ này để trang tự điền (số đang nhập); tháng chưa lưu → None."""
    dau = ky.year * 12 + ky.month - 12
    thang = [ky.replace(year=i // 12, month=i % 12 + 1) for i in range(dau, dau + 12)]
    luu = {b.ky: b.so_lieu for b in BaoCaoKy.objects.filter(loai=LOAI, ky__gte=thang[0], ky__lt=ky, ngay_lap__isnull=False)}
    return {'thang': [f'{t:%m/%Y}' for t in thang],
            'muc': [{'ten': ten, 'hang': hang, 'so': [gia_tri_o(luu[t], tong(*hang)) if t in luu else None for t in thang]} for ten, *hang in BIEU_DO]}


def _du_lieu_trang(request, ky, d):
    """Bảng của các mẫu và dữ liệu cho JS."""
    mac_dinh = _mac_dinh_ky(request)
    them = {k: mac_dinh[k] for k in ('nguoi_lap', 'dien_thoai')}
    cac_mau = [{'ma': ma, 'ten': ten, 'co_file': bool(tep), 'luoi': luoi(ma, ky, d, **them)} for ma, (ten, tep, _) in CAC_MAU.items()]
    ma = tat_ca_ma() | {f'truong:{t}:{c}' for t in truong_them(d) for c in ('mon', 'tien')}
    b = _ky_truoc(ky)
    ss = {m: so_sanh(m, d, b.so_lieu) for m in CAC_MAU} if b else {}
    return cac_mau, {**d, 'so_sanh': ss, 'doi_chieu': DOI_CHIEU, 'lech_canh_bao': LECH_CANH_BAO, 'lech_ky': LECH_KY, 'lech_ky_tu': LECH_KY_TU,
                     'lk_truoc': so_lieu_moi(ky)['truoc'], 'ten_le': TEN_LE, 'bieu_do': _bieu_do(ky),
                     'cac_file': [{'ten': ten, 'ma': SO_CUA_FILE[f]} for f, ten in CAC_FILE], 'nguon_goc': {m: nguon_cua({'nguon': {}}, m) for m in ma}, 'ky_truoc': b.so_lieu['thang'] if b else {}, 'chu': sorted(CHU)}


def _bao_cao_lai(ky):
    da_luu = {b.loai: b for b in BaoCaoKy.objects.filter(loai__in=[x[0] for x in BAO_CAO_LAI], ky=ky, ngay_lap__isnull=False)}
    return [{'loai': loai, 'ten': ten, 'nguon': nguon, 'ban': da_luu.get(loai)} for loai, ten, nguon in BAO_CAO_LAI]


def _ky_mac_dinh():
    return (timezone.localdate().replace(day=1) - timedelta(days=1)).replace(day=1)


@chi_admin
def bao_cao_thang_view(request):
    ky = _doc_ky(request.GET.get('ky')) or _ky_mac_dinh()
    b = BaoCaoKy.objects.filter(loai=LOAI, ky=ky, ngay_lap__isnull=False).first()
    nhac = []
    if not b:
        t = _ky_truoc(ky)
        if not t:
            nhac.append('Chưa có kỳ nào trước kỳ này được lưu: lũy kế bắt đầu từ 0. Có file số liệu đầu kỳ thì bấm Nạp số liệu đầu kỳ.')
        elif (ky.year - t.ky.year) * 12 + ky.month - t.ky.month > 1:
            nhac.append(f'Kỳ liền trước chưa lưu. Lũy kế đang lấy từ kỳ {t.ky:%m/%Y}, thiếu số của các tháng ở giữa.')
    # Kỳ này lỡ lưu trước khi kỳ trước có số liệu → cho lấy lại lũy kế
    ky_truoc_lech, moi = '', so_lieu_moi(ky) if b and not b.da_chot and _ky_truoc(ky) else None
    if moi and any(moi[n] != b.so_lieu[n] for n in ('truoc', 'truoc_quy')):
        ky_truoc_lech = f'{_ky_truoc(ky).ky:%m/%Y}'
    cac_mau, du_lieu = _du_lieu_trang(request, ky, b.so_lieu if b else so_lieu_moi(ky))
    du_lieu['moi'] = moi if ky_truoc_lech else None
    return render(request, 'templates_app/reports/bao_cao_thang.html', {
        'ky': f'{ky:%Y-%m}', 'ten_ky': f'{ky:%m/%Y}', 'ban': b, 'nguoi_luu': b and _ten_nguoi(b.nguoi_lap), 'nhac': nhac, 'cac_mau': cac_mau, 'du_lieu': du_lieu, 'cac_file': CAC_FILE,
        'ten_ky_truoc': f'{t.ky:%m/%Y}' if (t := _ky_truoc(ky)) else '', 'ky_truoc_lech': ky_truoc_lech, 'bao_cao_lai': _bao_cao_lai(ky),
        'ds_ky': [(f'{k:%Y-%m}', f'{k:%m/%Y}') for k in BaoCaoKy.objects.filter(loai=LOAI, ngay_lap__isnull=False).values_list('ky', flat=True)]})


@chi_admin
@require_POST
def bao_cao_thang_doc_file(request):
    """Đọc các file tải lên → JSON {so, loi, nhac, nhan}. Ô 'tep': nhiều file, tự nhận loại. Không lưu gì."""
    ky = _doc_ky(request.POST.get('ky'))
    tep = {ma: request.FILES[ma] for ma, _ in CAC_FILE if ma in request.FILES}
    nhan, loi_nhan = [], []
    for f in request.FILES.getlist('tep'):
        ma = nhan_dang(f)
        if not ma:
            loi_nhan.append(f'{f.name}: không nhận ra đây là file nào. Mở phần Chọn từng file để chọn tay.')
        elif ma in tep:
            loi_nhan.append(f'{f.name}: trùng loại {TEN_FILE[ma]} với file {tep[ma].name}, đã bỏ qua file này.')
        else:
            tep[ma] = f
            nhan.append(f'{f.name} → {TEN_FILE[ma]}')
    if not ky or not (tep or loi_nhan):
        return JsonResponse({'loi': ['Vui lòng chọn ít nhất một file.'], 'nhac': [], 'so': {}}, status=400)
    so, loi, nhac = doc_cac_file(tep, ky)
    return JsonResponse({'so': {**ton_quy_atm(ky), **so} if tep else {}, 'loi': loi_nhan + loi, 'nhac': nhac, 'nhan': nhan})


def _lam_sach(d):
    """Kiểm tra số liệu trình duyệt gửi lên; sai → ValueError."""
    hop_le = tat_ca_ma() | MA_DOI_CHIEU

    def la_ma(k):
        return k in hop_le or re.fullmatch(r'truong:[^:]{1,100}:(mon|tien)', k)

    kq = {}
    for nhom in ('thang', 'truoc', 'truoc_quy'):
        kq[nhom] = {}
        for k, v in d[nhom].items():
            if v is None or v == '':
                continue
            if not la_ma(k) or (not isinstance(v, str) or len(v) > 500 if k in CHU else type(v) is not int):
                raise ValueError(k)
            kq[nhom][k] = v
    kq['nguon'] = {k: str(v).strip()[:500] for k, v in d['nguon'].items() if la_ma(k) and str(v).strip()}
    kq['khac'] = [{**{c: str(k.get(c) or '').strip()[:500] for c in COT_KHAC}, 'xong': k.get('xong') is True} for k in d['khac'][:100]]
    kq['khac'] = [k for k in kq['khac'] if k['ten']]
    return kq


@chi_admin
@require_POST
def bao_cao_thang_luu(request):
    try:
        d = json.loads(request.body)
        ky, so_lieu = _doc_ky(d['ky']), _lam_sach(d)
    except (ValueError, KeyError, TypeError, AttributeError):
        ky = None
    if not ky:
        return JsonResponse({'ok': False, 'message': 'Dữ liệu không hợp lệ.'}, status=400)
    ok, message = luu_ky(request.user, LOAI, ky, so_lieu)
    return JsonResponse({'ok': ok, 'message': message}, status=200 if ok else 409)


@chi_admin
def bao_cao_thang_xuat(request):
    """?ky=YYYY-MM&mau=<mã>|tat_ca[&nguon=1]: xuất từ số liệu đã lưu."""
    ky, mau = _doc_ky(request.GET.get('ky')), request.GET.get('mau')
    b = ky and BaoCaoKy.objects.filter(loai=LOAI, ky=ky, ngay_lap__isnull=False).first()
    co_file = [ma for ma, (_, tep, _) in CAC_MAU.items() if tep]
    if not b or (mau != 'tat_ca' and mau not in co_file):
        messages.error(request, 'Kỳ này chưa lưu, chưa xuất được.')
        return redirect('bao_cao_thang')
    mac_dinh = _mac_dinh_ky(request)
    them = {'nguoi_lap': mac_dinh['nguoi_lap'], 'dien_thoai': mac_dinh['dien_thoai'], 'ghi_nguon': request.GET.get('nguon') == '1'}
    if mau != 'tat_ca':
        return _tra_excel(*xuat(mau, ky, b.so_lieu, **them))
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for ma in co_file:
            noi_dung, ten = xuat(ma, ky, b.so_lieu, **them)
            z.writestr(ten, noi_dung)
    response = HttpResponse(out.getvalue(), content_type='application/zip')
    response['Content-Disposition'] = f'attachment; filename="Bao cao thang {ky:%m.%Y}.zip"'
    return response
