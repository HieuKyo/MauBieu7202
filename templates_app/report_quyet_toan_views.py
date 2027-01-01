"""
Báo cáo Quyết toán năm (Mẫu 31/QT ở report_quyet_toan_mau_31.py). Mẫu 30/QT: tổng hợp, đối chiếu số liệu của các mẫu biểu 13, 15a, 15b, 18, 20a, 22, 23, 24a.

Mẫu 30: cột 5 (số dư trên cân đối IPCAS) lấy từ GLCB41 - AFTER Accrual - Base - Evaluation Rate;
cột 6 (số liệu trên báo cáo quyết toán của chi nhánh) người dùng nhập từ từng mẫu con; cột 7 = 5 - 6.
Người dùng bấm Lưu thì tiến trình nằm trong Kỳ báo cáo (report_quyet_toan_luu.py).
"""
import io
import math
import re
from datetime import date, timedelta
from functools import partial

import pandas as pd
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils.datastructures import MultiValueDict
from django.views.decorators.http import require_POST
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, Side

from .report_quyet_toan_luu import doc_so_du_ky, ky_so_du, mo_ban_luu, ngu_canh
from .report_views import _read_excel_nhanh

MA_CN, TEN_CN = 7202, 'Giá Rai Bạc Liêu'
KHOA_PHIEN = 'quyet_toan_mau_30'
KHOA_THEM = 'quyet_toan_mau_30_them'  # TK người dùng thêm ở lần xuất Mẫu 30 gần nhất, Mẫu 31 dùng lại
KHOA_MAU_THEM = 'quyet_toan_mau_30_mau_them'  # [[mã, tên]] mẫu người dùng thêm ở lần xuất đó, Mẫu 31 dùng lại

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
    """GLCB41 → {TK cấp V: số dư cuối kỳ (đồng)}. TK tài sản/chi phí (1, 2, 3, 8): nợ − có; còn lại: có − nợ.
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
    return {t: math.floor((v if t[0] in '1238' else -v) + 0.5) for t, v in so_du.items() if re.fullmatch(r'\d{6}', t)}


def lap_mau_30(so_du, them=None):
    """{TK: số dư} → {mã mẫu con: [[TK, số dư], ...]} theo danh sách TK của từng mẫu.
    them: {mã: [TK người dùng thêm]}, chỉ nhận TK có trong GLCB41."""
    them = them or {}
    return {ma: [[t, so_du.get(t, 0)] for t in sorted({*tk.split(), *(t for t in them.get(ma, []) if t in so_du)})]
            for ma, _, _, tk in MAU_CON}


def _thu_tu(ma):
    """Khóa xếp theo số mẫu: 5, 13, 15a, 15b, 20a, 20b..."""
    return int(ma.rstrip('abcdefghijklmnopqrstuvwxyz')), ma


def _ten_theo_ngay(ma, ten, ngay):
    """Tên mẫu 22 ghi kèm ngày số liệu."""
    return f'{ten} đến ngày {ngay:%d/%m/%Y}' if ma == '22' else ten


def _mau_them(post, cac_ma):
    """[(mã, tên)] các mẫu người dùng thêm trên trang; bỏ mã sai dạng (đúng: 21, 20b) hoặc trùng với cac_ma."""
    da_co, ds = set(cac_ma), []
    for ma in post.getlist('mau_them'):
        if re.fullmatch(r'[0-9]{1,2}[a-z]?', ma) and ma not in da_co:
            da_co.add(ma)
            ds.append((ma, post.get(f'ten_{ma}', '').strip()))
    return ds


def _doc_so(s):
    """'1,234,567' / '1.234.567' / '1234567' → int; trống → None; sai định dạng → ValueError."""
    s = re.sub(r'\s', '', s or '')
    if not s:
        return None
    if not re.fullmatch(r'-?(\d+|\d{1,3}(,\d{3})+|\d{1,3}(\.\d{3})+)', s):
        raise ValueError(s)
    return int(re.sub(r'[.,]', '', s))


def _o(ws, vi_tri, gia_tri, ngang=None, co=10, dam=False, nghieng=False, gop=None, xuong_dong=False):
    """Ghi một ô (gop: ô cuối của vùng gộp)."""
    c = ws[vi_tri]
    c.value = gia_tri
    c.font = Font(name='Times New Roman', size=co, bold=dam, italic=nghieng)
    c.alignment = Alignment(horizontal=ngang, vertical='center', wrap_text=xuong_dong)
    if gop:
        ws.merge_cells(f'{vi_tri}:{gop}')
    return c


def _dau_trang(ws, so_mau, cot_phai):
    """Tên ngân hàng, chi nhánh bên trái; số mẫu, nơi nhận bắt đầu từ cột cot_phai."""
    o = partial(_o, ws)
    o('A1', 'NGÂN HÀNG NÔNG NGHIỆP', 'center', dam=True, gop='C1')
    o('A2', 'VÀ PHÁT TRIỂN NÔNG THÔN VIỆT NAM', 'center', dam=True, gop='C2')
    o('A3', f'Mã chi nhánh: {MA_CN}', co=11, dam=True)
    o('A4', f'Tên chi nhánh: {TEN_CN}', co=11, dam=True)
    o(f'{cot_phai}1', f'1. Mẫu số {so_mau}/QT', 'left', co=9)
    o(f'{cot_phai}2', '2. CN loại I gửi kèm trong file mẫu biểu QT về TSC', 'left', co=9)
    o(f'{cot_phai}3', '3. Lưu tại Chi nhánh', 'left', co=9)


def _ke_khung(ws, vung):
    net = Side(style='thin')
    for hang in ws[vung]:
        for c in hang:
            c.border = Border(left=net, right=net, top=net, bottom=net)


def _ky_ten(ws, r, cot, ngay_ky, nguoi_lap, dien_thoai):
    """Ngày ký, 3 chức danh, người lập biểu từ dòng r; đặt trang in A4 ngang. cot: 3 cặp (cột đầu, cột cuối)."""
    o = partial(_o, ws)
    o(f'{cot[2][0]}{r}', f'Giá Rai, ngày {ngay_ky:%d} tháng {ngay_ky:%m} năm {ngay_ky:%Y}', 'center', nghieng=True, gop=f'{cot[2][1]}{r}')
    for (dau, cuoi), chuc_danh, ghi_chu in zip(cot, ('LẬP BIỂU', 'TRƯỞNG PHÒNG KẾ TOÁN', 'GIÁM ĐỐC'),
                                               ('(Ký, ghi rõ họ tên, số ĐT liên hệ)', '(Ký, ghi rõ họ tên)',
                                                '(Ký, đóng dấu, ghi rõ họ tên)')):
        o(f'{dau}{r + 1}', chuc_danh, 'center', dam=True, gop=f'{cuoi}{r + 1}')
        o(f'{dau}{r + 2}', ghi_chu, 'center', nghieng=True, gop=f'{cuoi}{r + 2}')
    r += 6
    o(f'A{r}', nguoi_lap + (f'\n({dien_thoai})' if dien_thoai else ''), 'center', dam=True, gop=f'C{r}', xuong_dong=True)
    ws.row_dimensions[r].height = 27

    ws.page_setup.orientation = 'landscape'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToHeight = 0
    ws.print_area = f'A1:{cot[2][1]}{r}'


def _mac_dinh_ky(request):
    """Giá trị điền sẵn: ngày 31/12 gần nhất, ký ngày 02/01 như mẫu 2025, người lập là người đang đăng nhập."""
    nay = date.today()
    ngay = date(nay.year if (nay.month, nay.day) == (12, 31) else nay.year - 1, 12, 31)
    profile = getattr(request.user, 'profile', None)
    return {'ngay': ngay.isoformat(), 'ngay_ky': (ngay + timedelta(days=2)).isoformat(),
            'nguoi_lap': (profile and profile.full_name) or request.user.get_full_name(),
            'dien_thoai': (profile and profile.phone) or ''}


def _tra_excel(noi_dung, ten_file):
    response = HttpResponse(noi_dung, content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="{ten_file}"'
    return response


def xuat_excel(mau, ngay, ngay_ky, nguoi_lap, dien_thoai, nhap, mau_them=()):
    """File Excel Mẫu 30, mỗi mẫu con một sheet. nhap: {(mã, TK): (số liệu cột 6 hoặc None, nguyên nhân)}.
    mau_them: [(mã, tên)] mẫu người dùng thêm, xếp chung theo thứ tự số mẫu."""
    wb = Workbook()
    wb.remove(wb.active)

    for ma, ten in sorted([m[:2] for m in MAU_CON] + list(mau_them), key=lambda m: _thu_tu(m[0])):
        ws = wb.create_sheet(ma)
        o = partial(_o, ws)
        for cot, rong in zip('ABCDEFGH', (5.1, 24.3, 11.6, 11.7, 17.3, 26.9, 17.3, 32)):
            ws.column_dimensions[cot].width = rong
        _dau_trang(ws, 30, 'G')
        o('A6', f'TỔNG HỢP SỐ LIỆU TOÀN CHI NHÁNH MẪU BIỂU QUYẾT TOÁN SỐ {ma}', 'center', co=14, dam=True, gop='H6')
        o('A7', f'Tên mẫu biểu: {_ten_theo_ngay(ma, ten, ngay)}', 'center', co=12, dam=True, gop='H7', xuong_dong=True)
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
        _ke_khung(ws, f'A10:H{r}')
        _ky_ten(ws, r + 1, ('AC', 'DF', 'GH'), ngay_ky, nguoi_lap, dien_thoai)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


@login_required
def quyet_toan_hub(request):
    """Thư mục báo cáo Quyết toán"""
    return render(request, 'templates_app/reports/quyet_toan.html')


def ghi_phien(request, so_du, post):
    """Ghi số dư, TK và mẫu người dùng thêm vào phiên để Mẫu 31 dùng. Trả về ({mã: [TK thêm]}, [(mã, tên) mẫu thêm])."""
    mau_them = _mau_them(post, [m[0] for m in MAU_CON])
    them = {ma: post.getlist(f'them_{ma}') for ma in [m[0] for m in MAU_CON] + [m[0] for m in mau_them]}
    request.session.update({KHOA_PHIEN: so_du, KHOA_THEM: them, KHOA_MAU_THEM: mau_them})
    return them, mau_them


@login_required
def mau_30_view(request):
    """Tải GLCB41 (POST) hoặc mở mẫu đã lưu (?ky=YYYY-MM) → lập Mẫu 30 trên trang để nhập cột 6 và xuất Excel"""
    so_du, ten_file, ban = None, '', None
    if request.method == 'POST':
        for khoa in (KHOA_PHIEN, KHOA_THEM, KHOA_MAU_THEM):
            request.session.pop(khoa, None)
        f = request.FILES.get('glcb41')
        try:
            if not f:
                raise FileLoi('Vui lòng chọn file GLCB41.')
            so_du, ten_file = doc_so_du_glcb41(f), f.name
            if not any(v for dong in lap_mau_30(so_du).values() for _, v in dong):
                raise FileLoi(f'File {f.name} không có tài khoản nào thuộc Mẫu 30 còn số dư.')
            request.session[KHOA_PHIEN] = so_du
        except FileLoi as e:
            messages.error(request, str(e))
            so_du = None
    else:
        ban = mo_ban_luu(request, 'qt_mau_30')
        if ban:
            so_du, ten_file = ban.so_lieu['so_du'], ban.so_lieu['ten_file']
            ghi_phien(request, so_du, MultiValueDict(ban.so_lieu['form']))

    context = ngu_canh(request, 'qt_mau_30', ban)
    if so_du:
        mau = lap_mau_30(so_du)
        context.update(_mac_dinh_ky(request), so_du=so_du, so_du_ky=ky_so_du(so_du), ten_file=ten_file, cac_mau=[{
            'ma': ma, 'ten': ten,
            'dong': [{'tk': t, 'so_du': v} for t, v in mau[ma]],
            'ngoai_mau': [t for t in sorted(so_du) if t.startswith(nhom) and so_du[t] and t not in tk.split()],
        } for ma, ten, nhom, tk in MAU_CON])
    return render(request, 'templates_app/reports/quyet_toan_mau_30.html', context)


@login_required
@require_POST
def mau_30_xuat(request):
    """Xuất Excel Mẫu 30: cột 5 lấy từ số dư có chữ ký trang gửi kèm (không có thì lấy trong phiên), cột 6 và nguyên nhân lấy từ form"""
    chuoi = request.POST.get('so_du_ky')
    so_du = doc_so_du_ky(chuoi) if chuoi else request.session.get(KHOA_PHIEN)
    if not so_du:
        messages.error(request, 'Chưa có số liệu. Vui lòng tải lại file GLCB41.')
        return redirect('quyet_toan_mau_30')
    them, mau_them = ghi_phien(request, so_du, request.POST)
    mau = lap_mau_30(so_du, them)
    for ma, _ in mau_them:
        mau[ma] = [[t, so_du[t]] for t in sorted(set(them[ma])) if t in so_du]
    try:
        ngay = date.fromisoformat(request.POST.get('ngay', ''))
        ngay_ky = date.fromisoformat(request.POST.get('ngay_ky', ''))
        nhap = {(ma, tk): (_doc_so(request.POST.get(f'so_{ma}_{tk}')), request.POST.get(f'nn_{ma}_{tk}', '').strip())
                for ma, dong in mau.items() for tk, _ in dong}
    except ValueError as e:
        messages.error(request, f'Ngày hoặc số liệu cột 6 không hợp lệ: {e}')
        return redirect('quyet_toan_mau_30')
    noi_dung = xuat_excel(mau, ngay, ngay_ky, request.POST.get('nguoi_lap', '').strip(),
                          request.POST.get('dien_thoai', '').strip(), nhap, mau_them)
    return _tra_excel(noi_dung, f'Mau 30 {ngay.year}.xlsx')
