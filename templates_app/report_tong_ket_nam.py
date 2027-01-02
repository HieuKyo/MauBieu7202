"""
Báo cáo tổng kết năm: ghép số từ Báo cáo tháng (kỳ đã lưu cuối cùng của năm) và Nộp/rút ATM, phần còn lại nhập tay. Chỉ Admin dùng.

Lưu vào Kỳ báo cáo (loai 'tong_ket_nam', kỳ tháng 12): so_lieu = {'truoc': {mã: số}, 'ke_hoach': {…}, 'nay': {…}}.
"""
import io
import json
import os
import re
import unicodedata
from datetime import date

import pandas as pd
from django.contrib import messages
from django.db.models import Sum
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST
from openpyxl import load_workbook

from .bao_cao_ky_views import _ten_nguoi, luu_ky
from .bao_cao_thang_mau import gia_tri_o, tong
from .bao_cao_thang_views import chi_admin
from .models import ATMTransactionReport, BaoCaoKy
from .hdv_so_sanh import FileLoi
from .report_quyet_toan_views import _tra_excel
from .report_views import _read_excel_nhanh

LOAI = 'tong_ket_nam'
FILE_MAU = os.path.join(os.path.dirname(__file__), 'export_templates', 'tong_ket_nam.xlsx')
THANG = 'Báo cáo tháng'
PS, LK = 'phát sinh trong năm', 'số cuối năm'
PHI_SMS_LOAN = 1650     # đồng một tin nhắn

# (dòng trên file, mã, chỉ tiêu, đơn vị tính, nguồn, số hạng lấy từ Báo cáo tháng). Không có số hạng: tính riêng ở tu_tinh hoặc nhập tay
PHAN_1 = [
    (5, 'the', 'Thẻ', 'Thẻ', f'{THANG}: thẻ nội địa + thẻ quốc tế, {PS}', ('lk:the_nd', 'lk:the_qt')),
    (6, 'loc_viet', 'Trong đó Thẻ Lộc Việt + Tín dụng', '', f'CDIS11, {PS}', ()),
    (7, 'mb', 'Mobile Banking', 'Khách hàng', f'{THANG}: E-Mobile Banking + SMS, {PS}', ('lk:emobile', 'lk:sms')),
    (8, 'plus', 'Agribank Plus', 'Khách hàng', f'{THANG}: E-Mobile Banking, {PS}', ('lk:emobile',)),
    (9, 'ott', 'OTT', 'Khách hàng', 'OTT lũy kế cuối năm nay trừ cuối năm trước (dòng dưới)', ()),
    (10, 'tk_plus', 'Tài khoản Plus', 'Khách hàng', f'{THANG}, file DP01 tháng 12: TK loại OSB có ngày mở trong năm', ('dc_dp_tk_plus',)),
    (11, 'the_qt', 'Thẻ Quốc tế', 'Thẻ', f'{THANG}: thẻ quốc tế, {PS}', ('lk:the_qt',)),
]
PHAN_2 = [
    (15, 'the_hl', 'Tổng số thẻ còn hiệu lực', 'thẻ', f'{THANG}: thẻ nội địa đang hoạt động, {LK}', ('the_nd_hl',)),
    (16, 'so_du_the', 'Số dư tiền gửi bình quân/thẻ', 'triệu đồng', f'{THANG}: tổng số dư thẻ chia số thẻ nội địa đang hoạt động', ()),
    (17, 'tk_hd', 'Số tài khoản thanh toán đang hoạt động', 'tài khoản', f'{THANG}, file MSIT62 - YC2660_01-KHCN, {LK}', ('tk_ca_nhan',)),
    (18, 'tk_khd', 'Số tài khoản không hoạt động', 'tài khoản', f'{THANG}, file MSIT62 - YC2660_01-KHCN, {LK}', ('dc_yc_tk_khd',)),
    (19, 'may', 'Tổng số máy (ATM, CDM)', 'máy', f'{THANG}: số máy ATM', ('may_atm',)),
    (20, 'may_cdm', '+Trong đó: Số máy CDM', 'máy', 'Nhập tay', ()),
    (21, 'cdm_tien', 'Doanh số nộp tiền trên CDM', 'triệu đồng', 'Báo cáo Nộp/rút ATM: giao dịch nộp tiền, đủ 12 tháng', ()),
    (22, 'cdm_mon', 'Số lượt nộp tiền trên CDM', 'lượt', 'Báo cáo Nộp/rút ATM: giao dịch nộp tiền, đủ 12 tháng', ()),
    (23, 'nsnn_mon', 'Số món Thu Ngân sách', 'món', f'{THANG}, Mẫu 20.02: Thu Ngân sách, {PS}', ('lk:kb_thu_mon',)),
    (24, 'nsnn_tien', 'Số tiền Thu Ngân sách', 'triệu đồng', f'{THANG}, Mẫu 20.02: Thu Ngân sách, {PS}', ('lk:kb_thu_tien',)),
    (25, 'nsnn_phi', 'Thu Ngân sách: số phí thu được', 'triệu đồng', 'Nhập tay: chỉ lấy phần phí thu NSNN', ()),
    (26, 'pos_mon', 'Thanh toán qua máy POS: số món', 'món', f'{THANG}: POS, {PS}', ('lk:pos_mon',)),
    (27, 'pos_tien', 'Thanh toán qua máy POS: số tiền', 'triệu đồng', f'{THANG}: POS, {PS}', ('lk:pos_tien',)),
    (28, 'luong', 'Tổng số đơn vị thanh toán lương qua tài khoản', 'đơn vị', f'{THANG}: đơn vị trả lương, {LK}', ('don_vi_luong',)),
    (29, 'luong_nn', '+ Trong đó số đơn vị hưởng lương NSNN', 'đơn vị', f'{THANG}: đơn vị hưởng lương ngân sách, {LK}', ('don_vi_luong_nn',)),
    (31, 'truong_tk', 'Số tài khoản chuyên thu học phí', 'tài khoản', f'{THANG}: Phát triển SPDV, {LK}', ('truong_tk',)),
    (32, 'hp_mon', 'Số món thu học phí', 'món', f'{THANG}: Phát triển SPDV, {PS}', ('lk:hoc_phi_mon',)),
    (33, 'hp_tien', 'Số tiền thu học phí', 'triệu đồng', f'{THANG}: Phát triển SPDV, {PS}', ('lk:hoc_phi_tien',)),
    (34, 'so_dep', 'Mở Tài khoản số đẹp', 'tài khoản', f'{THANG}, file DP01 tháng 12: TK số đẹp có ngày mở trong năm', ('dc_dp_so_dep',)),
    (35, 'so_dep_phi', 'Số tiền thu phí tài khoản số đẹp', 'triệu đồng', 'Nhập tay', ()),
    (36, 'ct_mon', 'Chuyển tiền trong nước', 'món', 'Nhập tay', ()),
    (37, 'ct_tien', 'Chuyển tiền trong nước', 'triệu đồng', 'Nhập tay', ()),
    (38, 'sms_loan', 'SMS Loan', 'Hợp đồng', f'{THANG}: tổng KH nhắc nợ vay, {LK}', ('nhac_no_tong',)),
    (39, 'sms_loan_phi', 'Phí thu được từ SMS Loan', 'triệu đồng', 'SMS Loan x 1.650 đồng', ()),
    (40, 'abic', 'Doanh số thu phí bảo hiểm ABIC', 'triệu đồng', 'Nhập tay', ()),
    (41, 'plus_hd', 'Tổng số Agribank Plus đang hoạt động', 'Khách hàng', f'File MSIT62 - SLKHDV, cột EMB có số dư TK > 0, {LK}', ()),
]
DONG = PHAN_1 + PHAN_2
# Dòng phụ chỉ có trên trang, không xuất Excel: để tính OTT phát sinh
OTT_LK = (None, 'ott_lk', 'OTT lũy kế cuối năm (không xuất Excel)', 'Khách hàng', 'File MSIT62 - SLKHDV, cột OTT có số dư TK > 0', ())
CO_NGUON = {d[1] for d in DONG if d[5]} | {'cdm_tien', 'cdm_mon', 'sms_loan_phi', 'so_du_the', 'ott', 'ott_lk', 'plus_hd'}    # còn lại là nhập tay


def _ky(nam):
    return date(nam, 12, 1)


def _da_luu(nam):
    return BaoCaoKy.objects.filter(loai=LOAI, ky=_ky(nam), ngay_lap__isnull=False).first()


def _phi_sms_loan(so_hop_dong):
    """Triệu đồng."""
    return round(so_hop_dong * PHI_SMS_LOAN / 1e6, 2)


def tu_tinh(nam):
    """→ ({mã: số tính được}, [nhắc])"""
    so, nhac = {}, []
    b = BaoCaoKy.objects.filter(loai='bao_cao_thang', ky__year=nam, ngay_lap__isnull=False).order_by('-ky').first()
    if b:
        so = {ma: v for _, ma, _, _, _, hang in DONG if hang and (v := gia_tri_o(b.so_lieu, tong(*hang))) is not None}
        if b.ky.month < 12:
            nhac.append(f'Báo cáo tháng mới lưu đến kỳ {b.ky:%m/%Y}, số phát sinh chưa đủ cả năm.')
    else:
        nhac.append(f'Chưa có kỳ Báo cáo tháng nào của năm {nam} được lưu.')
    nop = ATMTransactionReport.objects.filter(report_period__year=nam, tx_code='0210')
    thang = {k.month for k in ATMTransactionReport.objects.filter(report_period__year=nam).values_list('report_period', flat=True).distinct()}
    if thang:
        t = nop.aggregate(mon=Sum('tx_count'), tien=Sum('tx_amount'))
        so['cdm_mon'], so['cdm_tien'] = t['mon'] or 0, round((t['tien'] or 0) / 1000000)
    if len(thang) < 12:
        nhac.append('Báo cáo Nộp/rút ATM còn thiếu tháng ' + ', '.join(str(m) for m in range(1, 13) if m not in thang) + '.')
    if 'sms_loan' in so:
        so['sms_loan_phi'] = _phi_sms_loan(so['sms_loan'])
    so_du = b and b.so_lieu['thang'].get('the_so_du')
    if so_du and so.get('the_hl'):
        so['so_du_the'] = round(so_du / so['the_hl'], 2)
    return so, nhac


def _chuan(chu):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', str(chu or ''))).strip().lower()


def doc_file_cu(tep, nam):
    """File tổng kết cùng mẫu: chỉ lấy cột năm trước và kế hoạch. Sai mẫu, sai năm → ValueError."""
    ws = load_workbook(tep, data_only=True).active
    if f'năm {nam}' not in ' '.join(_chuan(c.value) for c in ws[1]):
        raise ValueError(f'File không phải Báo cáo tổng kết năm {nam}.')
    con, kq = list(DONG), {'truoc': {}, 'ke_hoach': {}}
    for r in range(2, ws.max_row + 1):
        d = next((x for x in con if _chuan(x[2]) == _chuan(ws.cell(r, 2).value)), None)
        if not d:
            continue
        con.remove(d)
        for nhom, cot in (('truoc', 4), *([('ke_hoach', 5)] if d in PHAN_1 else [])):
            if type(v := ws.cell(r, cot).value) in (int, float):
                kq[nhom][d[1]] = round(v, 2)
    if not kq['truoc']:
        raise ValueError('File không đúng mẫu Báo cáo tổng kết năm.')
    # File cũ nhân 1,65 nên ra nghìn đồng dù ghi đơn vị triệu đồng
    hop_dong, phi = kq['truoc'].get('sms_loan'), kq['truoc'].get('sms_loan_phi')
    if hop_dong and phi and abs(phi - hop_dong * 1.65) < 1:
        kq['truoc']['sms_loan_phi'] = _phi_sms_loan(hop_dong)
    return kq


def doc_slkhdv(tep):
    """MSIT62 - SLKHDV: số KH dùng EMB (Agribank Plus), OTT có số dư TK > 0. Tìm cột theo tiêu đề vì có ô gộp."""
    sai = FileLoi('File không đúng mẫu SLKHDV (cần nhóm cột SLKH SDDV có số dư TK > 0, cột EMB, OTT và một dòng số liệu).')
    try:
        df = _read_excel_nhanh(tep, dtype=object, header=None)
    except Exception:
        raise sai
    o = {(i, j): _chuan(v) for i, dong in enumerate(df.itertuples(index=False)) for j, v in enumerate(dong)}
    tim = lambda chu: next((k for k in sorted(o) if o[k].startswith(chu)), None)
    dau, sau = tim('slkh sddv có số dư'), tim('số lượng kh sử dụng dv')
    if not dau or not sau:
        raise sai
    kq = {}
    for ma, ten in (('plus_hd', 'emb'), ('ott_lk', 'ott')):
        cot = next((k for k in sorted(o) if o[k] == ten and k[0] > dau[0] and dau[1] <= k[1] < sau[1]), None)
        so = pd.to_numeric(df.iloc[cot[0] + 1:, cot[1]].astype(str).str.replace(',', ''), errors='coerce').dropna() if cot else []
        if len(so) != 1:
            raise sai
        kq[ma] = int(so.iloc[0])
    return kq


def xuat(nam, d):
    wb = load_workbook(FILE_MAU)
    ws = wb.active
    for hang in ws.iter_rows(max_row=14):
        for c in hang:
            if isinstance(c.value, str):
                c.value = c.value.replace('{nam}', str(nam)).replace('{nam_truoc}', str(nam - 1))
    ws['D14'], ws['E14'] = date(nam - 1, 12, 31), date(nam, 12, 31)
    for r, ma, *_ in PHAN_1:
        ws[f'D{r}'], ws[f'E{r}'], ws[f'F{r}'] = (d[n].get(ma) for n in ('truoc', 'ke_hoach', 'nay'))
    for r, ma, *_ in PHAN_2:
        ws[f'D{r}'], ws[f'E{r}'] = d['truoc'].get(ma), d['nay'].get(ma)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


@chi_admin
def tong_ket_nam_view(request):
    try:
        nam = int(request.GET.get('nam') or (request.GET.get('ky') or '')[:4])
        date(nam - 1, 1, 1)
    except ValueError:
        nay = timezone.localdate()
        nam = nay.year if nay.month > 6 else nay.year - 1
    b, truoc = _da_luu(nam), _da_luu(nam - 1)
    tinh, nhac = tu_tinh(nam)
    so = b.so_lieu if b else {'truoc': truoc.so_lieu['nay'] if truoc else {}, 'ke_hoach': {}, 'nay': tinh}
    if not b and not truoc:
        nhac.append(f'Chưa có số năm {nam - 1} và kế hoạch: bấm Lấy số năm trước từ file Excel, hoặc nhập tay.')
    dong = lambda ds: [{'ma': d[1], 'ten': d[2], 'dvt': d[3], 'nguon': d[4], 'co_nguon': d[1] in CO_NGUON, 'phu': d is OTT_LK} for d in ds]
    return render(request, 'templates_app/reports/tong_ket_nam.html', {
        'nam': str(nam), 'nam_truoc': str(nam - 1),     # chữ, để không hiện thành 2.026
        'ban': b, 'nguoi_luu': b and _ten_nguoi(b.nguoi_lap), 'nhac': nhac, 'phan_1': dong([x for d in PHAN_1 for x in ((d, OTT_LK) if d[1] == 'ott' else (d,))]), 'phan_2': dong(PHAN_2),
        'du_lieu': {**so, 'tinh': tinh}})


@chi_admin
@require_POST
def tong_ket_nam_doc_file(request):
    """loai 'slkhdv': đọc file SLKHDV; không có: file tổng kết cùng mẫu (số năm trước, kế hoạch)."""
    try:
        if request.POST.get('loai') == 'slkhdv':
            return JsonResponse(doc_slkhdv(request.FILES['tep']))
        return JsonResponse(doc_file_cu(request.FILES['tep'], int(request.POST['nam'])))
    except (ValueError, FileLoi) as e:
        return JsonResponse({'loi': str(e)}, status=400)
    except Exception:
        return JsonResponse({'loi': 'Không đọc được file, cần file Excel .xlsx đúng mẫu Báo cáo tổng kết năm.'}, status=400)


@chi_admin
@require_POST
def tong_ket_nam_luu(request):
    hop_le = {d[1] for d in DONG} | {'ott_lk'}
    try:
        d = json.loads(request.body)
        ky = _ky(int(d['nam']))
        so = {n: {k: v for k, v in d[n].items() if v is not None} for n in ('truoc', 'ke_hoach', 'nay')}
        dung = all(k in hop_le and type(v) in (int, float) and abs(v) < 1e15 for n in so.values() for k, v in n.items())
    except (ValueError, KeyError, TypeError, AttributeError):
        dung = False
    if not dung:
        return JsonResponse({'ok': False, 'message': 'Dữ liệu không hợp lệ.'}, status=400)
    ok, message = luu_ky(request.user, LOAI, ky, so)
    return JsonResponse({'ok': ok, 'message': message}, status=200 if ok else 409)


@chi_admin
def tong_ket_nam_xuat(request):
    nam = request.GET.get('nam', '')
    b = _da_luu(int(nam)) if re.fullmatch(r'[12]\d{3}', nam) else None
    if not b:
        messages.error(request, 'Năm này chưa lưu, chưa xuất được.')
        return redirect('tong_ket_nam')
    return _tra_excel(xuat(int(nam), b.so_lieu), f'7202_BAO CAO TONG KET NAM {nam}.xlsx')
