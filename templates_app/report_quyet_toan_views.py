"""
Báo cáo Quyết toán năm. Hiện có Mẫu 30/QT: tổng hợp, đối chiếu số liệu của các mẫu biểu 13, 15a, 15b, 18, 20a, 22, 23, 24a.

Mẫu 30: cột 5 (số dư trên cân đối IPCAS) lấy từ GLCB41 - AFTER Accrual - Base - Evaluation Rate;
cột 6 (số liệu trên báo cáo quyết toán của chi nhánh) người dùng nhập từ từng mẫu con; cột 7 = 5 - 6.
Số liệu chỉ giữ trong phiên làm việc, không lưu vào CSDL.
"""
import io
import math
import re
from datetime import date, timedelta

import pandas as pd
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side

from .report_views import _read_excel_nhanh

MA_CN, TEN_CN = 7202, 'Giá Rai Bạc Liêu'
KHOA_PHIEN = 'quyet_toan_mau_30'

# (mã, tên mẫu biểu, nhóm tài khoản, các TK cấp V lên mẫu).
# Mẫu luôn gồm đúng các TK cấp V (6 số) đã liệt kê, kể cả khi số dư bằng 0; TK phát sinh do người dùng thêm trên trang.
# Nhóm tài khoản chỉ dùng để nhắc: TK khác cùng nhóm có số dư mà không có trong mẫu.
MAU_CON = [
    ('13', 'Sao kê chi tiết tiền gửi khách hàng (tiền gửi thanh toán, tiền gửi có kỳ hạn, tiền gửi tiết kiệm, kỳ phiếu, trái phiếu)',
     ('42', '43'), '421101 421201 421202 421203 423101 423201 423202 423203 423804 423805 425101 427401'),
    ('15a', 'Sao kê chi tiết tài khoản cho vay khách hàng là tổ chức, hộ kinh doanh và cá nhân',
     ('21', '25'), '211101 211104 211108 212101 212201 213101 252102'),
    ('15b', 'Sao kê chi tiết tài khoản cho vay khách hàng là tổ chức, hộ kinh doanh và cá nhân có lãi phải thu hạch toán '
            'ngoại bảng (Tài khoản 941)', ('941',), '941001 941003'),
    ('18', 'Sao kê chi tiết tài khoản 92: Bảo lãnh và thư tín dụng cho khách hàng', ('92',), '922001 926001 928001'),
    ('20a', 'Báo cáo nợ được xử lý bằng nguồn dự phòng', ('9711',), '971101 971103 971105 971109'),
    ('22', 'Sao kê chi tiết số dư tài khoản doanh thu và chi phí chờ phân bổ', ('388', '488'), '388001 488001'),
    # 790, 899 còn nhiều TK thu/chi không thuộc mẫu này nên không nhắc theo nhóm
    ('23', 'Sao kê chi tiết tài khoản thu nhập và chi phí bất thường.', ('790008', '790009', '899001'), '790008 790009 899001'),
    ('24a', 'Sao kê chi tiết tài khoản phải thu, phải trả', ('35', '45', '46'),
     '353901 355001 359209 451001 453101 453901 454001 459901 461001 462001'),
]


class FileLoi(Exception):
    """File tải lên không đúng, thông báo hiện cho người dùng."""


def doc_so_du_glcb41(f):
    """GLCB41 → {TK cấp V: số dư cuối kỳ (đồng)}. TK tài sản/chi phí (2, 3, 8): nợ − có; còn lại: có − nợ.
    Số dư nằm ngược bên sẽ ra số âm để người dùng thấy."""
    try:
        df = _read_excel_nhanh(f)
    except Exception as e:
        raise FileLoi(f'Không đọc được file {f.name}: {e}')
    df.columns = [str(c).strip().lower() for c in df.columns]
    if not {'ccy', 'acctcd', 'afterbal_dr', 'afterbal_cr'} <= set(df.columns):
        raise FileLoi(f'File {f.name} không phải GLCB41 (cần cột ccy, Acctcd, afterbal_dr, afterbal_cr).')
    if (df['ccy'].fillna('').astype(str).str.strip() != '').any():
        raise FileLoi(f'File {f.name} tách theo loại tiền. Vui lòng xuất lại GLCB41 với lựa chọn Base (quy đổi VND).')
    tk = df['acctcd'].fillna('').astype(str).str.strip().str.replace(r'\.0$', '', regex=True)
    du_no = pd.to_numeric(df['afterbal_dr'], errors='coerce').fillna(0) - pd.to_numeric(df['afterbal_cr'], errors='coerce').fillna(0)
    so_du = du_no.groupby(tk).sum()
    return {t: math.floor((v if t[0] in '238' else -v) + 0.5) for t, v in so_du.items() if re.fullmatch(r'\d{6}', t)}


def lap_mau_30(so_du, them=None):
    """{TK: số dư} → {mã mẫu con: [[TK, số dư], ...]} theo danh sách TK của từng mẫu.
    them: {mã: [TK người dùng thêm]}, chỉ nhận TK có trong GLCB41."""
    them = them or {}
    return {ma: [[t, so_du.get(t, 0)] for t in sorted({*tk.split(), *(t for t in them.get(ma, []) if t in so_du)})]
            for ma, _, _, tk in MAU_CON}


def _doc_so(s):
    """'1,234,567' / '1.234.567' / '1234567' → int; trống → None; sai định dạng → ValueError."""
    s = re.sub(r'\s', '', s or '')
    if not s:
        return None
    if not re.fullmatch(r'-?(\d+|\d{1,3}(,\d{3})+|\d{1,3}(\.\d{3})+)', s):
        raise ValueError(s)
    return int(re.sub(r'[.,]', '', s))


def xuat_excel(mau, ngay, ngay_ky, nguoi_lap, dien_thoai, nhap):
    """File Excel Mẫu 30, mỗi mẫu con một sheet. nhap: {(mã, TK): (số liệu cột 6 hoặc None, nguyên nhân)}."""
    wb = Workbook()
    wb.remove(wb.active)
    net = Side(style='thin')
    khung = Border(left=net, right=net, top=net, bottom=net)

    for ma, ten, _, _ in MAU_CON:
        ws = wb.create_sheet(ma)

        def o(vi_tri, gia_tri, ngang=None, co=10, dam=False, nghieng=False, gop=None, xuong_dong=False):
            c = ws[vi_tri]
            c.value = gia_tri
            c.font = Font(name='Times New Roman', size=co, bold=dam, italic=nghieng)
            c.alignment = Alignment(horizontal=ngang, vertical='center', wrap_text=xuong_dong)
            if gop:
                ws.merge_cells(f'{vi_tri}:{gop}')
            return c

        for cot, rong in zip('ABCDEFGH', (5.1, 24.3, 11.6, 11.7, 17.3, 26.9, 17.3, 32)):
            ws.column_dimensions[cot].width = rong
        o('A1', 'NGÂN HÀNG NÔNG NGHIỆP', 'center', dam=True, gop='C1')
        o('A2', 'VÀ PHÁT TRIỂN NÔNG THÔN VIỆT NAM', 'center', dam=True, gop='C2')
        o('A3', f'Mã chi nhánh: {MA_CN}', co=11, dam=True)
        o('A4', f'Tên chi nhánh: {TEN_CN}', co=11, dam=True)
        o('G1', '1. Mẫu số 30/QT', 'left', co=9)
        o('G2', '2. CN loại I gửi kèm trong file mẫu biểu QT về TSC', 'left', co=9)
        o('G3', '3. Lưu tại Chi nhánh', 'left', co=9)
        o('A6', f'TỔNG HỢP SỐ LIỆU TOÀN CHI NHÁNH MẪU BIỂU QUYẾT TOÁN SỐ {ma}', 'center', co=14, dam=True, gop='H6')
        den_ngay = f' đến ngày {ngay:%d/%m/%Y}' if ma == '22' else ''
        o('A7', f'Tên mẫu biểu: {ten}{den_ngay}', 'center', co=12, dam=True, gop='H7', xuong_dong=True)
        o('A8', f'Ngày {ngay:%d} tháng {ngay:%m} năm {ngay:%Y}', 'center', co=12, dam=True, nghieng=True, gop='H8')
        o('H9', 'ĐVT: VNĐ', 'right', nghieng=True)
        for r, cao in ((6, 20.25), (7, 33), (8, 20.25), (11, 51)):
            ws.row_dimensions[r].height = cao

        for vi_tri, chu, gop in (
                ('A10', 'TT', 'A11'), ('B10', 'CHI NHÁNH TRỰC THUỘC', 'B11'), ('C10', 'MÃ CHI NHÁNH TRÊN HỆ THỐNG IPCAS', 'C11'),
                ('D10', 'TÀI KHOẢN\n(Cấp V)', 'D11'), ('E10', 'TÌNH TRẠNG BÁO CÁO', 'G10'), ('H10', 'NGUYÊN NHÂN', 'H11'),
                ('E11', 'SỐ DƯ TÀI KHOẢN TRÊN CÂN ĐỐI IPCAS', None),
                ('F11', 'SỐ LIỆU TỔNG CỘNG CỦA TÀI KHOẢN TRÊN BÁO CÁO QUYẾT TOÁN CỦA CHI NHÁNH', None),
                ('G11', 'CHÊNH LỆCH', None)):
            o(vi_tri, chu, 'center', dam=True, gop=gop, xuong_dong=True)
        for cot, chu in zip('ABCDEFGH', (1, 2, 3, 4, 5, 6, '7 = 5 - 6', 8)):
            o(f'{cot}12', chu, 'center')

        r = 12
        for tt, (tk, so_du) in enumerate(mau[ma], 1):
            r += 1
            so_bc, nguyen_nhan = nhap.get((ma, tk), (None, ''))
            o(f'A{r}', tt, 'center')
            o(f'B{r}', TEN_CN, 'left')
            o(f'C{r}', MA_CN, 'center')
            o(f'D{r}', tk, 'center')
            o(f'E{r}', so_du, 'right')
            o(f'F{r}', so_bc, 'right')
            o(f'G{r}', f'=IF(F{r}="","",E{r}-F{r})', 'right')
            o(f'H{r}', nguyen_nhan or None, 'left', xuong_dong=True).data_type = 's'
            for cot in 'EFG':
                ws[f'{cot}{r}'].number_format = '#,##0'
        for hang in ws[f'A10:H{r}']:
            for c in hang:
                c.border = khung

        r += 1
        o(f'G{r}', f'Giá Rai, ngày {ngay_ky:%d} tháng {ngay_ky:%m} năm {ngay_ky:%Y}', 'center', nghieng=True, gop=f'H{r}')
        for cot, den, chuc_danh, ghi_chu in (('A', 'C', 'LẬP BIỂU', '(Ký, ghi rõ họ tên, số ĐT liên hệ)'),
                                             ('D', 'F', 'TRƯỞNG PHÒNG KẾ TOÁN', '(Ký, ghi rõ họ tên)'),
                                             ('G', 'H', 'GIÁM ĐỐC', '(Ký, đóng dấu, ghi rõ họ tên)')):
            o(f'{cot}{r + 1}', chuc_danh, 'center', dam=True, gop=f'{den}{r + 1}')
            o(f'{cot}{r + 2}', ghi_chu, 'center', nghieng=True, gop=f'{den}{r + 2}')
        r += 6
        o(f'A{r}', nguoi_lap + (f'\n({dien_thoai})' if dien_thoai else ''), 'center', dam=True, gop=f'C{r}', xuong_dong=True)
        ws.row_dimensions[r].height = 27

        ws.page_setup.orientation = 'landscape'
        ws.page_setup.paperSize = ws.PAPERSIZE_A4
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToHeight = 0
        ws.print_area = f'A1:H{r}'

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


@login_required
def quyet_toan_hub(request):
    """Thư mục báo cáo Quyết toán"""
    return render(request, 'templates_app/reports/quyet_toan.html')


@login_required
def mau_30_view(request):
    """Tải GLCB41 → lập Mẫu 30 trên trang để nhập cột 6 và xuất Excel"""
    context = {}
    if request.method == 'POST':
        request.session.pop(KHOA_PHIEN, None)
        f = request.FILES.get('glcb41')
        try:
            if not f:
                raise FileLoi('Vui lòng chọn file GLCB41.')
            so_du = doc_so_du_glcb41(f)
            mau = lap_mau_30(so_du)
            if not any(v for dong in mau.values() for _, v in dong):
                raise FileLoi(f'File {f.name} không có tài khoản nào thuộc Mẫu 30 còn số dư.')
        except FileLoi as e:
            messages.error(request, str(e))
        else:
            request.session[KHOA_PHIEN] = so_du
            # Mặc định: ngày 31/12 gần nhất, ký ngày 02/01 như mẫu 2025
            nay = date.today()
            ngay = date(nay.year if (nay.month, nay.day) == (12, 31) else nay.year - 1, 12, 31)
            profile = getattr(request.user, 'profile', None)
            context = {
                'so_du': so_du, 'ten_file': f.name, 'ngay': ngay.isoformat(), 'ngay_ky': (ngay + timedelta(days=2)).isoformat(),
                'nguoi_lap': (profile and profile.full_name) or request.user.get_full_name(),
                'dien_thoai': (profile and profile.phone) or '',
                'cac_mau': [{
                    'ma': ma, 'ten': ten,
                    'dong': [{'tk': t, 'so_du': v} for t, v in mau[ma]],
                    'ngoai_mau': [t for t in sorted(so_du) if t.startswith(nhom) and so_du[t] and t not in tk.split()],
                } for ma, ten, nhom, tk in MAU_CON],
            }
    return render(request, 'templates_app/reports/quyet_toan_mau_30.html', context)


@login_required
@require_POST
def mau_30_xuat(request):
    """Xuất Excel Mẫu 30: cột 5 lấy từ phiên làm việc, cột 6 và nguyên nhân lấy từ form"""
    so_du = request.session.get(KHOA_PHIEN)
    if not so_du:
        messages.error(request, 'Chưa có số liệu. Vui lòng tải lại file GLCB41.')
        return redirect('quyet_toan_mau_30')
    mau = lap_mau_30(so_du, {m[0]: request.POST.getlist(f'them_{m[0]}') for m in MAU_CON})
    try:
        ngay = date.fromisoformat(request.POST.get('ngay', ''))
        ngay_ky = date.fromisoformat(request.POST.get('ngay_ky', ''))
        nhap = {(ma, tk): (_doc_so(request.POST.get(f'so_{ma}_{tk}')), request.POST.get(f'nn_{ma}_{tk}', '').strip())
                for ma, dong in mau.items() for tk, _ in dong}
    except ValueError as e:
        messages.error(request, f'Ngày hoặc số liệu cột 6 không hợp lệ: {e}')
        return redirect('quyet_toan_mau_30')
    noi_dung = xuat_excel(mau, ngay, ngay_ky, request.POST.get('nguoi_lap', '').strip(),
                          request.POST.get('dien_thoai', '').strip(), nhap)
    response = HttpResponse(noi_dung, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="Mau 30 {ngay.year}.xlsx"'
    return response
