"""
Mẫu 31/QT: báo cáo dữ liệu được điều chỉnh trên các mẫu biểu quyết toán.

Các sheet chung một khung, khác nhau ở 3 cột tình trạng (cột 5-7, lặp lại ở 8-10). Tài khoản cấp V và số dư lấy từ Mẫu 30 đang có trong phiên làm việc.
Mỗi tài khoản chọn Khớp đúng (gộp ô) hoặc Không khớp (ghi số liệu cột 5-12, mỗi khách hàng một dòng).
"""
import io
import re
from datetime import date
from functools import partial

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.datastructures import MultiValueDict
from openpyxl import Workbook

from .report_quyet_toan_luu import ky_so_du, mo_ban_luu, ngu_canh
from .report_quyet_toan_views import (KHOA_MAU_THEM, KHOA_PHIEN, KHOA_THEM, MA_CN, MAU_CON, TEN_CN, _dau_trang, _doc_so, _ke_khung, _ky_ten,
                                      _mac_dinh_ky, _mau_them, _o, _ten_theo_ngay, _thu_tu, _tra_excel)

_TU_MAU_30 = {ma: (ma, ten, tk) for ma, ten, _, tk in MAU_CON}
# Mẫu chưa có quy định 3 cột tình trạng (20a, 22, 23 và mẫu người dùng thêm ở Mẫu 30): để "-------" theo yêu cầu, người dùng sửa được trên trang.
COT_TAM = ('-------',) * 3
# (mã, tên mẫu biểu, các TK cấp V, 3 cột tình trạng)
MAU_31 = [
    ('05', 'Báo cáo kiểm kê hồ sơ, tài sản thế chấp, cầm cố của khách hàng.', '994001 994003',
     ('Ngày thế chấp', 'Giá trị thế chấp', 'Hiện trạng TSBĐ')),
    (*_TU_MAU_30['13'], ('Tên khách hàng', 'Ngày gửi', 'Ngày trả lãi cuối cùng')),
    ('14', 'Sao kê chi tiết số dư tiền gửi, tiết kiệm, kỳ phiếu, trái phiếu các khách hàng có số dư từ 10 tỷ đồng VNĐ trở lên',
     '421101 423201 423202', ('Số dư quy đổi tại thời điểm 31/12', 'Lãi suất', 'Ngày trả lãi cuối cùng')),
    (*_TU_MAU_30['15a'], ('Tên khách hàng', 'Số dư', 'Lãi suất')),
    (*_TU_MAU_30['15b'], ('Tên khách hàng', 'Lãi suất', 'Số lãi phải thu đến 31/12')),
    ('16', 'Sao kê chi tiết khách hàng có dư nợ từ 10 tỷ VNĐ trở lên.', '211101 213101', ('Tên khách hàng', 'Số dư', 'Lãi suất')),
    (*_TU_MAU_30['18'], ('Tên khách hàng', 'Loại bảo lãnh', 'Số dư bảo lãnh')),
    (*_TU_MAU_30['20a'], COT_TAM),
    (*_TU_MAU_30['22'], COT_TAM),
    (*_TU_MAU_30['23'], COT_TAM),
    (*_TU_MAU_30['24a'], ('Tên đối tượng phải thu/phải trả', 'Ngày phát sinh', 'Số dư')),
]
TIEU_DE = 'TÌNH TRẠNG BÁO CÁO TRÊN MẪU QUYẾT TOÁN CỦA CHI NHÁNH {} KHI TỔNG HỢP CHÍNH THỨC'
DO_RONG = {'tien': 17.3, 'ten': 22, 'ngay': 13, 'chu': 13}


def _loai(ten_cot):
    """Kiểu nhập của cột: tien (số nguyên đồng), ngay, ten, chu."""
    for dau, loai in (('Số ', 'tien'), ('Giá trị', 'tien'), ('Ngày', 'ngay'), ('Tên', 'ten')):
        if ten_cot.startswith(dau):
            return loai
    return 'chu'


def _cot_nhap(ba_cot):
    """[(số cột 5..12, kiểu)]"""
    return list(enumerate([_loai(c) for c in ba_cot] * 2 + ['chu', 'chu'], 5))


def _gom_mau(mau_them):
    """MAU_31 cộng các mẫu người dùng thêm [(mã, tên)], xếp theo số mẫu."""
    return sorted(MAU_31 + [(ma, ten, '', COT_TAM) for ma, ten in mau_them], key=lambda m: _thu_tu(m[0]))


def _tai_khoan(ds_goc, them):
    return sorted({*ds_goc.split(), *(t for t in them if re.fullmatch(r'[0-9]{6}', t))})


def xuat_excel_31(cac_mau, ngay, ngay_ky, nguoi_lap, dien_thoai):
    """cac_mau: [(mã, tên, 3 cột, tên 3 cột ghi ra file, [(TK, None nếu khớp đúng | [{cột 5..12: giá trị} từng dòng])])]"""
    wb = Workbook()
    wb.remove(wb.active)
    for ma, ten, ba_cot, ten_cot, dong in cac_mau:
        ws = wb.create_sheet(ma)
        o = partial(_o, ws)
        for cot, rong in zip('ABCDEFGHIJKL', (5.1, 21.7, 11.6, 11.7, *[DO_RONG[_loai(c)] for c in ba_cot] * 2, 12, 26)):
            ws.column_dimensions[cot].width = rong
        _dau_trang(ws, 31, 'I')
        o('A6', f'BÁO CÁO DỮ LIỆU ĐƯỢC ĐIỀU CHỈNH TRÊN MẪU BIỂU QUYẾT TOÁN SỐ {ma}', 'center', co=14, dam=True, gop='L6')
        o('A7', f'Tên mẫu biểu: {_ten_theo_ngay(ma, ten, ngay)}', 'center', co=12, dam=True, gop='L7', xuong_dong=True)
        o('A8', f'Ngày {ngay:%d} tháng {ngay:%m} năm {ngay:%Y}', 'center', co=12, dam=True, nghieng=True, gop='L8')
        for r, cao in ((6, 20.25), (7, 33), (8, 20.25), (9, 40.5), (10, 38.25)):
            ws.row_dimensions[r].height = cao
        for vi_tri, chu, gop in (
                ('A9', 'TT', 'A10'), ('B9', 'CHI NHÁNH TRỰC THUỘC', 'B10'), ('C9', 'MÃ CHI NHÁNH TRÊN HỆ THỐNG IPCAS', 'C10'),
                ('D9', 'TÀI KHOẢN\n(Cấp V)', 'D10'), ('E9', TIEU_DE.format('TRƯỚC'), 'G9'), ('H9', TIEU_DE.format('SAU'), 'J9'),
                *((f'{cot}10', chu, None) for cot, chu in zip('EFGHIJ', ten_cot * 2)),
                ('K9', 'ĐÃ ĐỀ NGHỊ TTCNTT CẬP NHẬT', 'K10'), ('L9', 'NGUYÊN NHÂN', 'L10')):
            o(vi_tri, chu, 'center', dam=True, gop=gop, xuong_dong=True)
        for so, cot in enumerate('ABCDEFGHIJKL', 1):
            o(f'{cot}11', so, 'center')

        r = 11
        for tt, (tk, lech) in enumerate([(tk, d) for tk, cac_dong in dong for d in cac_dong or [None]], 1):
            r += 1
            o(f'A{r}', tt, 'center')
            o(f'B{r}', TEN_CN, 'left')
            o(f'C{r}', MA_CN, 'center')
            o(f'D{r}', tk, 'center')
            if lech is None:
                o(f'E{r}', 'Khớp đúng', 'center', gop=f'G{r}')
                o(f'H{r}', 'Khớp đúng', 'center', gop=f'J{r}')
                continue
            for (so, loai), cot in zip(_cot_nhap(ba_cot), 'EFGHIJKL'):
                if loai == 'tien':
                    o(f'{cot}{r}', lech[so], 'right').number_format = '#,##0'
                elif lech[so]:
                    o(f'{cot}{r}', lech[so], 'left' if so == 12 or loai == 'ten' else 'center', xuong_dong=True).data_type = 's'
        _ke_khung(ws, f'A9:L{r}')
        _ky_ten(ws, r + 1, ('AC', 'DH', 'IL'), ngay_ky, nguoi_lap, dien_thoai)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


@login_required
def mau_31_view(request):
    """GET: trang chọn khớp / không khớp từng tài khoản (?ky=YYYY-MM: mở mẫu đã lưu); POST: xuất Excel"""
    if request.method == 'POST':
        p = request.POST

        def dong(ma, tk, ba_cot):
            if p.get(f'tt_{ma}_{tk}') != 'lech':
                return tk, None
            cot = _cot_nhap(ba_cot)
            cac_dong = list(zip(*[p.getlist(f'c{so}_{ma}_{tk}') for so, _ in cot]))
            # Bỏ dòng để trống hết; tài khoản không khớp luôn còn ít nhất một dòng
            cac_dong = [d for d in cac_dong if any(v.strip() for v in d)] or [[''] * len(cot)]
            return tk, [{so: _doc_so(v) if loai == 'tien' else v.strip() for (so, loai), v in zip(cot, d)} for d in cac_dong]

        try:
            ngay, ngay_ky = date.fromisoformat(p.get('ngay', '')), date.fromisoformat(p.get('ngay_ky', ''))
            cac_mau = [(ma, ten, ba_cot,
                        tuple(p.get(f'cot{i}_{ma}', '').strip() or c for i, c in enumerate(ba_cot, 1)) if ba_cot is COT_TAM else ba_cot,
                        [dong(ma, tk, ba_cot) for tk in _tai_khoan(ds, p.getlist(f'them_{ma}'))])
                       for ma, ten, ds, ba_cot in _gom_mau(_mau_them(p, [m[0] for m in MAU_31]))]
        except ValueError as e:
            messages.error(request, f'Ngày hoặc số liệu không hợp lệ: {e}')
            return redirect('quyet_toan_mau_31')
        return _tra_excel(xuat_excel_31(cac_mau, ngay, ngay_ky, p.get('nguoi_lap', '').strip(), p.get('dien_thoai', '').strip()),
                          f'Mau 31 {ngay.year}.xlsx')

    da_co = {m[0] for m in MAU_31}
    ban = mo_ban_luu(request, 'qt_mau_31')
    if ban:
        form = MultiValueDict(ban.so_lieu['form'])
        so_du, mau_them = ban.so_lieu['so_du'], _mau_them(form, da_co)
        them = {ma: form.getlist(f'them_{ma}') for ma in [*da_co, *(m[0] for m in mau_them)]}
    else:
        so_du, them = request.session.get(KHOA_PHIEN) or {}, request.session.get(KHOA_THEM) or {}
        mau_them = [(ma, ten) for ma, ten in request.session.get(KHOA_MAU_THEM) or [] if ma not in da_co and ma.zfill(2) not in da_co]
    return render(request, 'templates_app/reports/quyet_toan_mau_31.html', {
        **_mac_dinh_ky(request), **ngu_canh(request, 'qt_mau_31', ban), 'so_du': so_du, 'so_du_ky': ky_so_du(so_du),
        'cac_mau': [{'ma': ma, 'ten': ten, 'ba_cot': ba_cot, 'cot_nhap': _cot_nhap(ba_cot),
                     'cot_tam': ba_cot is COT_TAM, 'them': ma not in da_co,
                     'dong': [{'tk': t, 'so_du': so_du.get(t, 0) if so_du else None, 'them': t not in ds.split()}
                              for t in _tai_khoan(ds, them.get(ma, []))]} for ma, ten, ds, ba_cot in _gom_mau(mau_them)],
    })
