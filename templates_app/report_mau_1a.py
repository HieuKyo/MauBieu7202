"""
Báo cáo Mẫu 1A Thiện Tính: phân loại nợ, trích lập dự phòng hằng tháng (sheet 1A và bảng kê nhóm 2, 3, 4, 5).

Mỗi sheet một file import; không import = sheet đó không phát sinh. Số liệu lưu vào Kỳ báo cáo:
so_lieu = {'1a': [[dư nợ, dư nợ trích DP, số phải trích] x 82 dòng], '2'..'5': {'cot': [tên cột], 'dong': [[...]]}, 'ten_file': {mã: tên}}.
Có tên, mã khách hàng nên chỉ Admin, Trưởng phòng, Phó phòng import, xóa được; Ban Giám đốc xem và xuất Excel; nhật ký không giữ bản sao số liệu.
Excel điền vào export_templates/mau_1a_thien_tinh.xlsx (khung lấy từ báo cáo của chi nhánh, đã bỏ số liệu).
"""
import io
import os
import re
from copy import copy
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from openpyxl import load_workbook
from openpyxl.styles import Alignment
from openpyxl.utils import get_column_letter

from .bao_cao_ky_views import _doc_ky, _ten_nguoi, co_quyen_xem_ky
from .models import BaoCaoKy, BaoCaoKyLichSu
from .report_quyet_toan_views import FileLoi, _tra_excel
from .report_views import _read_excel_nhanh

LOAI = 'mau_1a_thien_tinh'
CHUC_VU = ('TRUONG_PHONG', 'PHO_PHONG')
FILE_MAU = os.path.join(os.path.dirname(__file__), 'export_templates', 'mau_1a_thien_tinh.xlsx')
DONG_DAU = 15       # dòng khách hàng đầu tiên ở các sheet nhóm; dòng 14 là TỔNG CỘNG
CHUA_RO = 'Để trống (cần kiểm tra)'


def _cot_tsbd(dau):
    """8 cột tài sản bảo đảm, trích lập của nhóm 3, 4, 5 nằm liền nhau từ cột `dau`."""
    return {ten: i for i, ten in enumerate(('loai_tsbd', 'chitiet_tsbd', 'tsbd', 'tyle_tsbd', 'khautru',
                                            'sodutrichlap', 'tyletrichlap', 'sotrichlap'), dau)}


# Tên cột trong file import → số cột (từ 1) trên báo cáo. Thứ tự loai_N KHÔNG giống thứ tự cột báo cáo;
# chỉ ghi ở đây cột đã đối chiếu với báo cáo 12/2026 hoặc người dùng đã xác nhận.
COT_KH = {'index': 1, 'khachhang': 2, 'custseq': 3, 'ln_bal': 4}
COT = {
    2: {**COT_KH, 'loai_1': 5, 'loai_2': 6, 'loai_3': 7, 'loai_4': 8, 'loai_5': 9, 'nonangnhom': 10, 'loai_6': 11,
        'loai_tsbd': 12, 'chitiet_tsbd': 13, 'tsbd': 14, 'tylekhautru': 15, 'sodukhautru': 16,
        'sodutrichlap': 17, 'tyletrichlap': 18, 'trichlap': 19},
    3: {**COT_KH, 'loai_1': 5, 'loai_2': 6, 'novipham': 11, 'kiennghi': 12, 'agribankthuhoi': 13, 'loai_9': 16, **_cot_tsbd(17)},
    # loai_1..4, loai_9: suy theo nhóm 2, 3, 5 (xếp hạng, quá hạn, cơ cấu lần đầu, cơ cấu lần hai, ..., CIC)
    4: {**COT_KH, 'loai_1': 5, 'loai_2': 6, 'loai_3': 7, 'loai_4': 8, 'novipham': 12, 'kiennghi': 13, 'agribankthuhoi': 14,
        'loai_9': 16, **_cot_tsbd(17)},
    5: {**COT_KH, 'loai_1': 5, 'loai_2': 6, 'loai_3': 7, 'loai_4': 8, 'loai_5': 9, 'loai_8': 10, 'loai_6': 12,
        'novipham': 13, 'kiennghi': 14, 'agribankthuhoi': 15, 'loai_10': 17, **_cot_tsbd(18)},
}
# Cột import chưa biết thuộc cột nào → các cột báo cáo có thể là nó. Có số thì để trống và nhắc.
COT_CHUA_RO = {
    3: (('loai_3', 'loai_4', 'loai_5', 'loai_6', 'loai_7', 'loai_8'), (7, 8, 9, 10, 14, 15)),
    4: (('loai_5', 'loai_6', 'loai_7', 'loai_8'), (9, 10, 11, 15)),
    5: (('loai_7', 'loai_9'), (11, 16)),
}
DONG_1A = {2: 14, 3: 24, 4: 39, 5: 54}      # dòng "Nhóm N gồm" ở sheet 1A; các dòng ngay dưới ứng với cột 5, 6, 7... của sheet nhóm
SO_COT_CHI_TIET = {2: 7, 3: 12, 4: 12, 5: 13}
TY_LE = {2: 5, 3: 20, 4: 50, 5: 100}
# Dòng trên báo cáo → đầu dòng phải có trong file 1A, để biết file không đổi cấu trúc
MOC_1A = {8: '1/', 14: 'nhóm 2', 24: 'nhóm 3', 39: 'nhóm 4', 54: 'nhóm 5', 70: '2/', 77: '4/', 80: '5/', 83: '6/', 89: '8/'}
CAC_FILE = [('1a', 'Sheet 1A'), *((str(n), f'Nhóm {n}') for n in COT)]


def duoc_dung(user):
    profile = getattr(user, 'profile', None)
    return user.is_superuser or bool(profile and profile.position in CHUC_VU)


def duoc_xem(user):
    return duoc_dung(user) or co_quyen_xem_ky(user)


def _gia_tri(v):
    """Ô Excel → giá trị lưu JSON (trống → None, 5.0 → 5)."""
    if v is None or v != v:
        return None
    if isinstance(v, str):
        return v.strip() or None
    v = float(v)
    return int(v) if v.is_integer() else v


def _so(v):
    return v if isinstance(v, (int, float)) else 0


def _doc_file(f, ten):
    try:
        df = _read_excel_nhanh(f, dtype=object)
        df.columns = [(re.match(r'\s*(\w*)', str(c)).group(1)).lower() for c in df.columns]
        return df.columns.tolist(), [[_gia_tri(v) for v in dong] for dong in df.values.tolist()]
    except Exception:
        raise FileLoi(f'{ten}: không đọc được file.')


def doc_1a(f):
    """File "1A TH" → 82 dòng [dư nợ, dư nợ trích dự phòng, số phải trích], đúng thứ tự dòng 8-89 của sheet 1A."""
    cot, dong = _doc_file(f, 'Sheet 1A')
    if cot[:4] != ['chitieu', 'duno', 'dunotrichduphong', 'sophaitrich']:
        raise FileLoi('Sheet 1A: file không đúng, cần 4 cột chitieu, duno, dunotrichduphong, sophaitrich.')
    for r, dau in MOC_1A.items():
        if len(dong) < 82 or not str(dong[r - 8][0]).lower().startswith(dau):
            raise FileLoi(f'Sheet 1A: các dòng chỉ tiêu trong file khác mẫu (không thấy "{dau}" ở dòng {r - 6}).')
    return [d[1:4] for d in dong[:82]]


def doc_nhom(f, nhom):
    """File "nhom N" → {'cot', 'dong'} chỉ gồm các cột dùng cho báo cáo."""
    cot, dong = _doc_file(f, f'Nhóm {nhom}')
    can = [*COT[nhom], *COT_CHUA_RO.get(nhom, ((), ()))[0]]
    thieu = [c for c in can if c not in cot]
    if thieu:
        raise FileLoi(f'Nhóm {nhom}: file không đúng, thiếu cột {", ".join(thieu)}.')
    thua = [c for c in cot if re.fullmatch(r'loai_\d+', c) and c not in can]
    if thua:        # file nhóm 5 có đủ cột của nhóm 3, 4
        raise FileLoi(f'Nhóm {nhom}: file có cột {", ".join(thua)}, kiểm tra có chọn nhầm file của nhóm khác không.')
    vi_tri = [cot.index(c) for c in can]
    return {'cot': can, 'dong': [[d[i] for i in vi_tri] for d in dong if any(v is not None for v in d)]}


def _tong(so_lieu, nhom):
    """{tên cột: tổng} của một nhóm; nhóm không import → tổng bằng 0."""
    d = so_lieu.get(str(nhom)) or {'cot': [], 'dong': []}
    return {c: sum(_so(x[i]) for x in d['dong']) for i, c in enumerate(d['cot'])}


def _cot_trong(tong, nhom):
    """Các cột báo cáo phải để trống vì có số liệu ở cột import chưa biết thuộc cột nào."""
    ten, ung_vien = COT_CHUA_RO.get(nhom, ((), ()))
    return ung_vien if any(tong.get(t) for t in ten) else ()


def _tien(v):
    return f'{v:,.0f}'


def kiem_tra(so_lieu, ten_chi_tieu):
    """Các điểm cần xem lại (chỉ nhắc, không chặn). ten_chi_tieu: {dòng sheet 1A: tên chỉ tiêu}."""
    nhac = []
    s1a = so_lieu.get('1a')
    if not s1a:
        nhac.append('Chưa import file Sheet 1A nên không đối chiếu được với các nhóm.')
    for nhom, cot in COT.items():
        co_file, tong = str(nhom) in so_lieu, _tong(so_lieu, nhom)
        o_1a = (lambda r, i: _so(s1a[r - 8][i])) if s1a else None
        r0 = DONG_1A[nhom]

        if co_file:
            d = so_lieu[str(nhom)]
            i = d['cot'].index('tyletrichlap')
            if any(_so(x[i]) not in (0, TY_LE[nhom]) for x in d['dong']):
                nhac.append(f'Nhóm {nhom}: có dòng tỷ lệ trích khác {TY_LE[nhom]}%, kiểm tra có chọn nhầm file của nhóm khác không.')
        trong = _cot_trong(tong, nhom)
        for ten in COT_CHUA_RO.get(nhom, ((), ()))[0]:
            if tong.get(ten):
                giong = [ten_chi_tieu[r0 + c - 4] for c in trong if s1a and abs(o_1a(r0 + c - 4, 0) - tong[ten]) <= 10]
                nhac.append(f'Nhóm {nhom}: cột {ten} có {_tien(tong[ten])} nhưng chưa biết thuộc cột nào của báo cáo. {CHUA_RO}.'
                            + (f' Ở sheet 1A, số này bằng chỉ tiêu "{"; ".join(giong)}".' if giong else ''))
        if not s1a:
            continue
        if not co_file:
            if o_1a(r0, 0):
                nhac.append(f'Nhóm {nhom}: không import file nhưng sheet 1A có dư nợ {_tien(o_1a(r0, 0))}.')
            continue
        so_sanh = [('dư nợ', r0, 0, tong['ln_bal']), ('dư nợ trích dự phòng', r0, 1, tong['sodutrichlap']),
                   ('số phải trích', r0, 2, tong['trichlap' if nhom == 2 else 'sotrichlap'])]
        nguoc = {c: ten for ten, c in cot.items()}
        so_sanh += [(f'"{ten_chi_tieu[r0 + c - 4]}"', r0 + c - 4, 0, tong[nguoc[c]] if c in nguoc else 0)
                    for c in range(5, 5 + SO_COT_CHI_TIET[nhom]) if c not in trong]
        nhac += [f'Nhóm {nhom}: {ten} ở bảng kê là {_tien(v)}, ở sheet 1A là {_tien(o_1a(r, i))}.'
                 for ten, r, i, v in so_sanh if abs(v - o_1a(r, i)) > 10]
    return nhac


def _ten_chi_tieu():
    ws = load_workbook(FILE_MAU, read_only=True)['1A']
    return {r: str(v or '').strip(' -.') for r, (v,) in enumerate(ws.iter_rows(max_col=1, values_only=True), 1)}


def _ghi_sheet_nhom(ws, nhom, so_lieu):
    d = so_lieu.get(str(nhom)) or {'cot': [], 'dong': []}
    them = max(len(d['dong']), 1) - 1
    if them:        # đẩy ngày, chữ ký xuống; openpyxl không tự dời ô gộp và chiều cao dòng
        cuoi, cot_cuoi = ws.max_row, get_column_letter(ws.max_column)
        cao = {r: ws.row_dimensions[r].height for r in range(DONG_DAU + 1, cuoi + 1)}
        gop = [m for m in ws.merged_cells.ranges if m.min_row > DONG_DAU]
        vung_gop = [(m.min_row, m.min_col, m.max_row, m.max_col) for m in gop]
        for m in gop:
            ws.unmerge_cells(str(m))
        ws.move_range(f'A{DONG_DAU + 1}:{cot_cuoi}{cuoi}', rows=them)
        for r1, c1, r2, c2 in vung_gop:
            ws.merge_cells(start_row=r1 + them, start_column=c1, end_row=r2 + them, end_column=c2)
        kieu = [copy(c._style) for c in ws[DONG_DAU]]
        cao_dong = ws.row_dimensions[DONG_DAU].height
        for r in range(DONG_DAU, DONG_DAU + them + 1):
            ws.row_dimensions[r].height = cao_dong
            for c, k in enumerate(kieu, 1):
                ws.cell(r, c)._style = copy(k)
        for r, h in cao.items():
            ws.row_dimensions[r + them].height = h
        vung_in = ws.print_area.split('!')[-1].replace('$', '')
        ws.print_area = re.sub(r'\d+$', lambda m: str(int(m.group()) + them), vung_in)

    trong = _cot_trong(_tong(so_lieu, nhom), nhom)
    for r, dong in enumerate(d['dong'], DONG_DAU):
        for ten, v in zip(d['cot'], dong):
            cot = COT[nhom].get(ten)
            if cot and v is not None:
                o = ws.cell(r, cot, str(v) if ten == 'custseq' else v)
                if isinstance(o.value, str):
                    o.data_type = 's'       # tên khách hàng bắt đầu bằng "=" không thành công thức
        for cot in set(range(5, 5 + SO_COT_CHI_TIET[nhom])) - set(COT[nhom].values()) - set(trong):
            ws.cell(r, cot, 0)
    for o in ws[DONG_DAU - 1]:
        if o.column in trong:
            o.value = CHUA_RO
            o.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        elif isinstance(o.value, str) and o.value.startswith('=SUM'):
            o.value = f'=SUM({o.column_letter}{DONG_DAU}:{o.column_letter}{DONG_DAU + them})'


def xuat_excel_1a(so_lieu, ky):
    """Thời điểm = ngày cuối tháng, ngày ký = ngày đầu tháng sau (người dùng sửa tay trên Excel nếu khác)."""
    ngay_ky = (ky + timedelta(days=32)).replace(day=1)
    ngay = ngay_ky - timedelta(days=1)
    wb = load_workbook(FILE_MAU, rich_text=True)
    ws = wb['1A']
    ws['A5'] = f'Thời điểm {ngay:%d/%m/%Y}'
    ws['C91'] = f'Giá Rai, ngày {ngay_ky:%d} tháng {ngay_ky:%m} năm {ngay_ky:%Y}'
    for r, dong in enumerate(so_lieu.get('1a') or [], 8):
        for c, v in enumerate(dong, 2):
            if ws.cell(r, c).value == 0 and v is not None:     # ô số của mẫu đều là 0; ô công thức (mục 5, 6) giữ nguyên
                ws.cell(r, c).value = v
    ws2 = wb['1A Nhóm 2']
    ws2['A4'] = str(ws2['A4'].value).split('thời điểm')[0] + f'thời điểm {ngay:%d} tháng {ngay:%m} năm {ngay:%Y} '
    for nhom in COT:
        _ghi_sheet_nhom(wb[f'1A Nhóm {nhom}'], nhom, so_lieu)
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue(), f'7202_BAO CAO MAU 1A THOI DIEM {ngay:%d%m%Y}_GUI THIEN TINH.xlsx'


def _khong_co_quyen(request):
    messages.error(request, 'Bạn không có quyền dùng chức năng này của Báo cáo Mẫu 1A Thiện Tính.')
    return redirect('report_hub')


def _ban_luu(ky):
    return ky and BaoCaoKy.objects.filter(loai=LOAI, ky=ky, ngay_lap__isnull=False).select_related('nguoi_lap__profile').first()


@login_required
def mau_1a_view(request):
    """GET: trang import, ?ky=YYYY-MM xem kỳ đã lưu. POST: đọc các file, lưu vào Kỳ báo cáo."""
    if not (duoc_dung if request.method == 'POST' else duoc_xem)(request.user):
        return _khong_co_quyen(request)
    if request.method == 'POST':
        return _luu(request)

    ban = _ban_luu(_doc_ky(request.GET.get('ky')))
    if 'ky' in request.GET and not ban:
        messages.error(request, 'Kỳ này chưa có báo cáo đã lưu.')
    thang_truoc = timezone.localdate().replace(day=1) - timedelta(days=1)
    nguoi_dung = {'duoc_import': duoc_dung(request.user), 'cac_file': CAC_FILE, 'ky_mac_dinh': f'{ban.ky if ban else thang_truoc:%Y-%m}',
                  'ds_da_luu': [{'ma': f'{b.ky:%Y-%m}', 'ten': f'{b.ky:%m/%Y}', 'nguoi_lap': _ten_nguoi(b.nguoi_lap), 'luc': b.ngay_lap, 'da_chot': b.da_chot}
                                for b in BaoCaoKy.objects.filter(loai=LOAI, ngay_lap__isnull=False).defer('so_lieu').select_related('nguoi_lap__profile')]}
    if ban:
        s = ban.so_lieu
        hang = []
        for nhom in COT:
            tong, d = _tong(s, nhom), s.get(str(nhom))
            hang.append({'nhom': nhom, 'ten_file': s['ten_file'].get(str(nhom)),
                         'so_kh': sum(1 for x in d['dong'] if x[d['cot'].index('custseq')]) if d else 0,
                         'du_no': tong.get('ln_bal', 0), 'du_no_trich': tong.get('sodutrichlap', 0),
                         'phai_trich': tong.get('trichlap', 0) or tong.get('sotrichlap', 0)})
        nguoi_dung['ban'] = {'ma': f'{ban.ky:%Y-%m}', 'ten': f'{ban.ky:%m/%Y}', 'nguoi_lap': _ten_nguoi(ban.nguoi_lap), 'luc': ban.ngay_lap,
                             'da_chot': ban.da_chot, 'hang': hang, 'file_1a': s['ten_file'].get('1a'),
                             'tong_1a': s['1a'][0] if s.get('1a') else None, 'nhac': kiem_tra(s, _ten_chi_tieu())}
    return render(request, 'templates_app/reports/mau_1a_thien_tinh.html', nguoi_dung)


def _luu(request):
    ky = _doc_ky(request.POST.get('ky'))
    tep = {ma: request.FILES[f'file_{ma}'] for ma, _ in CAC_FILE if f'file_{ma}' in request.FILES}
    if not ky or not tep:
        messages.error(request, 'Vui lòng chọn kỳ báo cáo và ít nhất một file.')
        return redirect('mau_1a_thien_tinh')
    try:
        so_lieu = {ma: doc_1a(f) if ma == '1a' else doc_nhom(f, int(ma)) for ma, f in tep.items()}
    except FileLoi as e:
        messages.error(request, str(e))
        return redirect('mau_1a_thien_tinh')
    so_lieu['ten_file'] = {ma: f.name for ma, f in tep.items()}

    with transaction.atomic():
        ban, _ = BaoCaoKy.objects.get_or_create(loai=LOAI, ky=ky)
        loi = None
        if ban.da_chot:
            loi = f'Kỳ {ky:%m/%Y} đã chốt, không lưu được. Cần mở khóa ở trang Theo dõi kỳ báo cáo trước.'
        elif ban.ngay_lap and request.POST.get('ghi_de') != '1':
            loi = f'Kỳ {ky:%m/%Y} đã có báo cáo lưu trước đó. Import lại và đồng ý ghi đè nếu muốn thay.'
        if loi:
            messages.error(request, loi)
            return redirect('mau_1a_thien_tinh')
        ban.so_lieu, ban.nguoi_lap, ban.ngay_lap = so_lieu, request.user, timezone.now()
        ban.save()
        BaoCaoKyLichSu.objects.create(bao_cao_ky=ban, hanh_dong='luu', nguoi=request.user)
    messages.success(request, f'Đã lưu báo cáo kỳ {ky:%m/%Y} vào Kỳ báo cáo.')
    return redirect(f"{reverse('mau_1a_thien_tinh')}?ky={ky:%Y-%m}")


@login_required
def mau_1a_xuat(request):
    if not duoc_xem(request.user):
        return _khong_co_quyen(request)
    ban = _ban_luu(_doc_ky(request.GET.get('ky')))
    if not ban:
        messages.error(request, 'Kỳ này chưa có báo cáo đã lưu.')
        return redirect('mau_1a_thien_tinh')
    return _tra_excel(*xuat_excel_1a(ban.so_lieu, ban.ky))


@login_required
@require_POST
def mau_1a_xoa(request):
    if not duoc_dung(request.user):
        return _khong_co_quyen(request)
    ban = _ban_luu(_doc_ky(request.POST.get('ky')))
    if not ban:
        messages.error(request, 'Kỳ này chưa có báo cáo đã lưu.')
    elif ban.da_chot:
        messages.error(request, f'Kỳ {ban.ky:%m/%Y} đã chốt, không xóa được.')
    else:
        ban.delete()
        messages.success(request, f'Đã xóa báo cáo kỳ {ban.ky:%m/%Y}.')
    return redirect('mau_1a_thien_tinh')
