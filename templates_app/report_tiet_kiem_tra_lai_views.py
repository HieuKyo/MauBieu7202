"""
Báo cáo KH Tiết kiệm trả lãi qua TKTGTT.
"""
from django.shortcuts import render, redirect
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse, JsonResponse
from django.contrib import messages
import pandas as pd
import io
import json
from .report_views import _read_excel_safe, _strip_text_marker


# Nhãn hiển thị cho từng chỉ tiêu
_TKTL_LABELS = {
    'tong_kh':              'Tổng KH có tài khoản',
    'tk_tiet_kiem':         'Danh sách TK tiết kiệm',
    'kh_tiet_kiem':         'KH gửi tiết kiệm',
    'kh_lanh_lai_dinh_ky':  'KH tiết kiệm lãnh lãi định kỳ',
    'kh_tietkiem_co_tt':    'KH tiết kiệm có TK thanh toán',
    'kh_tra_lai_qua_tk':    'KH trả lãi qua TKTGTT',
    'kh_dinh_ky_qua_tk':    'KH định kỳ trả lãi qua TKTGTT',
    'kh_15_tuoi_co_tk':     'KH trên 15 tuổi có tài khoản',
    'kh_15_tuoi_hoatdong':  'KH trên 15 tuổi có tài khoản đang hoạt động',
    'tk_tt_ca_nhan':        'TK thanh toán - Khách hàng cá nhân',
    'tk_tt_to_chuc':        'TK thanh toán - Khách hàng tổ chức',
    'tk_tt_ca_nhan_hoatdong': 'TK thanh toán đang hoạt động - Khách hàng cá nhân',
    'tk_tt_to_chuc_hoatdong': 'TK thanh toán đang hoạt động - Khách hàng tổ chức',
}

# DP01 (thay RT13 từ 30/11/2026): RT13 là tập con của DP01 nhưng không có trạng thái TK.
_DP01_COLS = ['MA_KH', 'TEN_KH', 'SO_TAI_KHOAN', 'MONTH_TERM', 'CUST_TYPE_NAME', 'ACCOUNT_STATUS']
_DP01_COT_DON_VI = ['MA_CN', 'TEN_PGD']   # cột "Đơn vị": lấy cột đầu tiên có trong file
# ACCOUNT_STATUS: 'Close' = đã đóng (bỏ khỏi mọi chỉ tiêu); 'Normal' = đang hoạt động.
# Trạng thái khác (VD ngủ đông) vẫn tính là "có tài khoản" nhưng không "đang hoạt động".
_TT_DONG = 'close'
_TT_HOAT_DONG = 'normal'
_DPDA08_COLS = ['idxacno', 'custseq', 'custnm', 'termdptp', 'altacctno']


def _nhom_loai_kh(ten_loai):
    """CUST_TYPE_NAME → 'ca_nhan' / 'ho_gia_dinh' / 'to_chuc'."""
    from .hdv_so_sanh import _khong_dau
    t = _khong_dau(ten_loai)
    if 'HO GIA DINH' in t or 'HOUSEHOLD' in t:
        return 'ho_gia_dinh'
    if 'CA NHAN' in t or 'INDIVIDUAL' in t:
        return 'ca_nhan'
    return 'to_chuc'


_TEN_NHOM_KH = {'ca_nhan': 'Cá nhân', 'ho_gia_dinh': 'Hộ gia đình', 'to_chuc': 'Tổ chức'}


def _store_detail(request, key, df, cols_rename):
    """Lưu DataFrame vào session dưới dạng JSON nén (gzip+base64)."""
    import gzip
    import base64
    df_out = df[list(cols_rename.keys())].rename(columns=cols_rename).copy()
    raw = df_out.to_json(orient='records', force_ascii=False)
    compressed = base64.b64encode(gzip.compress(raw.encode('utf-8'))).decode('ascii')
    request.session[f'tktl_{key}'] = compressed


def _load_detail(request, key):
    """Đọc lại detail từ session, trả về list of dicts hoặc None."""
    import gzip
    import base64
    compressed = request.session.get(f'tktl_{key}')
    if not compressed:
        return None
    raw = gzip.decompress(base64.b64decode(compressed.encode('ascii'))).decode('utf-8')
    return json.loads(raw)


@login_required
def tiet_kiem_tra_lai_view(request):
    """Báo cáo KH tiết kiệm trả lãi qua tài khoản tiền gửi thanh toán"""
    context = {}

    if request.method != 'POST':
        # ?xem=tiet_kiem_tra_lai&ky=YYYY-MM: Admin/TP/BGĐ xem kỳ đã lưu (chỉ số đếm, không có danh sách chi tiết)
        from .bao_cao_ky_views import doc_ky_xem
        ky_xem = doc_ky_xem(request, ('tiet_kiem_tra_lai',))
        if ky_xem:
            context.update(result=ky_xem['so_lieu']['ket_qua'], ky_xem=ky_xem)
        return render(request, 'templates_app/reports/tiet_kiem_tra_lai.html', context)

    request.session.pop('tktl_result', None)  # bỏ kết quả lần trước để "Lưu kỳ" không lưu nhầm
    tg_file = request.FILES.get('dp01_file')
    dp_file = request.FILES.get('dp_file')

    if not tg_file or not dp_file:
        messages.error(request, 'Vui lòng tải lên cả 2 file (DP01 và DPDA08).')
        return render(request, 'templates_app/reports/tiet_kiem_tra_lai.html', context)

    try:
        from .hdv_so_sanh import _doc_file, FileLoi
        # DP01: .csv / .zip / Excel; DPDA08 vẫn là Excel như cũ
        try:
            df_all, _ = _doc_file(tg_file)
        except FileLoi as e:
            messages.error(request, str(e))
            return render(request, 'templates_app/reports/tiet_kiem_tra_lai.html', context)
        thieu = [c for c in _DP01_COLS if c not in df_all.columns]
        if thieu:
            messages.error(request, f'File {tg_file.name} không phải DP01 (thiếu cột: {", ".join(thieu)}).')
            return render(request, 'templates_app/reports/tiet_kiem_tra_lai.html', context)
        df_dp = _read_excel_safe(dp_file, usecols=_DPDA08_COLS)

        df_dp.columns = df_dp.columns.str.strip()

        # Chuẩn hóa cột DP01 — các cột text có dấu ' ở đầu (marker ép kiểu text khi xuất CSV)
        cot_don_vi = next((c for c in _DP01_COT_DON_VI if c in df_all.columns), None)
        df_all = df_all.fillna('')
        df_all['_custno'] = _strip_text_marker(df_all['MA_KH'])
        df_all['Customer_Name'] = df_all['TEN_KH'].astype(str).str.strip()
        df_all['Account_Number'] = _strip_text_marker(df_all['SO_TAI_KHOAN'])
        df_all['_cust_name'] = _strip_text_marker(df_all['CUST_TYPE_NAME'])
        df_all['_nhom_kh'] = df_all['_cust_name'].map(
            {v: _nhom_loai_kh(v) for v in df_all['_cust_name'].unique()})
        df_all['Tr_Office_Name'] = _strip_text_marker(df_all[cot_don_vi]) if cot_don_vi else ''
        df_all['_status'] = _strip_text_marker(df_all['ACCOUNT_STATUS'])
        # MONTH_TERM > 0 là tiết kiệm (có kỳ hạn), = 0 là TK thanh toán
        df_all['_month_term'] = pd.to_numeric(
            _strip_text_marker(df_all['MONTH_TERM']).str.replace(',', '', regex=False), errors='coerce'
        ).fillna(0)

        # Thống kê file để người dùng đối chiếu cách phân loại
        context['thong_ke_trang_thai'] = [
            {'gia_tri': v or '(trống)', 'so_tk': int(n),
             'cach_tinh': ('Đã đóng — loại khỏi báo cáo' if v.lower() == _TT_DONG else
                           'Đang hoạt động' if v.lower() == _TT_HOAT_DONG else
                           'Có TK nhưng không tính "đang hoạt động"')}
            for v, n in df_all['_status'].value_counts().items()
        ]
        context['thong_ke_loai_kh'] = [
            {'gia_tri': v or '(trống)', 'so_tk': int(n), 'nhom': _TEN_NHOM_KH[_nhom_loai_kh(v)]}
            for v, n in df_all['_cust_name'].value_counts().items()
        ]

        # Bỏ TK đã đóng; "đang hoạt động" = ACCOUNT_STATUS Normal
        df_tg = df_all[df_all['_status'].str.lower() != _TT_DONG].copy()
        dang_hoat_dong = df_tg['_status'].str.lower() == _TT_HOAT_DONG

        # Chuẩn hóa cột dp
        df_dp['_termdptp']  = df_dp['termdptp'].astype(str).str.strip()
        df_dp['_custseq']   = df_dp['custseq'].astype(str).str.strip()
        df_dp['_altacctno'] = df_dp['altacctno'].astype(str).str.strip()
        df_dp['_idxacno']   = df_dp['idxacno'].astype(str).str.strip()

        # ── 1. Tổng KH có TK ──────────────────────────────────────────────
        df_tong_kh = df_tg.drop_duplicates('_custno')[['_custno', 'Customer_Name']]
        _store_detail(request, 'tong_kh', df_tong_kh,
                      {'_custno': 'Mã KH', 'Customer_Name': 'Tên KH'})

        # ── 2. TK tiết kiệm: MONTH_TERM > 0 ───
        is_savings = df_tg['_month_term'] > 0
        df_savings = df_tg[is_savings].copy()
        _store_detail(request, 'tk_tiet_kiem', df_savings,
                      {'_custno': 'Mã KH', 'Customer_Name': 'Tên KH',
                       'Account_Number': 'Số TK', 'Tr_Office_Name': 'Đơn vị'})

        # ── 2b. KH tiết kiệm (unique) ─────────────────────────────────────
        df_kh_tietkiem = df_savings.drop_duplicates('_custno')[['_custno', 'Customer_Name']]
        _store_detail(request, 'kh_tiet_kiem', df_kh_tietkiem,
                      {'_custno': 'Mã KH', 'Customer_Name': 'Tên KH'})

        # ── 2c. KH lãnh lãi định kỳ ───────────────────────────────────────
        df_dinh_ky = df_dp[df_dp['_termdptp'] == 'Trả lãi sau định kỳ']
        df_dk_unique = df_dinh_ky.drop_duplicates('_custseq')[
            ['_idxacno', '_custseq', 'custnm', '_termdptp']
        ]
        _store_detail(request, 'kh_lanh_lai_dinh_ky', df_dk_unique,
                      {'_idxacno': 'Số TK TK', '_custseq': 'Mã KH',
                       'custnm': 'Tên KH', '_termdptp': 'Hình thức'})

        # ── 3. KH tiết kiệm có TK thanh toán ─────────────────────────────
        savings_custnos = set(df_savings['_custno'].unique())
        payment_custnos = set(df_tg[~is_savings]['_custno'].unique())
        both_custnos = savings_custnos & payment_custnos
        df_co_tt = df_kh_tietkiem[df_kh_tietkiem['_custno'].isin(both_custnos)]
        _store_detail(request, 'kh_tietkiem_co_tt', df_co_tt,
                      {'_custno': 'Mã KH', 'Customer_Name': 'Tên KH'})

        # ── 4. KH trả lãi qua TK thanh toán ──────────────────────────────
        has_altacct = (
            df_dp['_altacctno'].notna() &
            ~df_dp['_altacctno'].isin(['', 'nan', '0'])
        )
        df_qua_tk = df_dp[has_altacct]
        df_qua_tk_unique = df_qua_tk.drop_duplicates('_custseq')[
            ['_idxacno', '_custseq', 'custnm', '_altacctno', '_termdptp']
        ]
        _store_detail(request, 'kh_tra_lai_qua_tk', df_qua_tk_unique,
                      {'_idxacno': 'Số TK TK', '_custseq': 'Mã KH',
                       'custnm': 'Tên KH', '_altacctno': 'TK nhận lãi',
                       '_termdptp': 'Hình thức'})

        # ── 4a. Trong đó: định kỳ qua TK ─────────────────────────────────
        df_dk_qua_tk = df_qua_tk[
            df_qua_tk['_termdptp'].isin(['Thanh toán hàng tháng', 'Trả lãi sau định kỳ'])
        ]
        df_dk_qua_tk_unique = df_dk_qua_tk.drop_duplicates('_custseq')[
            ['_idxacno', '_custseq', 'custnm', '_altacctno', '_termdptp']
        ]
        _store_detail(request, 'kh_dinh_ky_qua_tk', df_dk_qua_tk_unique,
                      {'_idxacno': 'Số TK TK', '_custseq': 'Mã KH',
                       'custnm': 'Tên KH', '_altacctno': 'TK nhận lãi',
                       '_termdptp': 'Hình thức'})

        # ── 5. Tổng số khách hàng trên 15 tuổi có tài khoản ─────────────────
        # Lọc: MONTH_TERM = 0 (TK thanh toán), loại KH cá nhân
        la_tktt_ca_nhan = (df_tg['_month_term'] == 0) & (df_tg['_nhom_kh'] == 'ca_nhan')
        df_kh_15_tuoi_unique = df_tg[la_tktt_ca_nhan].drop_duplicates('_custno')[['_custno', 'Customer_Name']]
        _store_detail(request, 'kh_15_tuoi_co_tk', df_kh_15_tuoi_unique,
                      {'_custno': 'Mã KH', 'Customer_Name': 'Tên KH'})

        # ── 6. Tổng số khách hàng trên 15 tuổi có tài khoản đang hoạt động ─────
        # Như mục 5, chỉ tính TK có ACCOUNT_STATUS = Normal
        df_kh_15_tuoi_hoatdong_unique = df_tg[la_tktt_ca_nhan & dang_hoat_dong].drop_duplicates(
            '_custno')[['_custno', 'Customer_Name']]
        _store_detail(request, 'kh_15_tuoi_hoatdong', df_kh_15_tuoi_hoatdong_unique,
                      {'_custno': 'Mã KH', 'Customer_Name': 'Tên KH'})

        # ── 7. Tổng số lượng tài khoản thanh toán ─────────────────────────────
        # Khách hàng cá nhân: MONTH_TERM = 0, loại KH cá nhân
        df_tk_tt_ca_nhan = df_tg[la_tktt_ca_nhan].copy()
        _store_detail(request, 'tk_tt_ca_nhan', df_tk_tt_ca_nhan,
                      {'_custno': 'Mã KH', 'Customer_Name': 'Tên KH',
                       'Account_Number': 'Số TK', 'Tr_Office_Name': 'Đơn vị'})

        # Khách hàng tổ chức: MONTH_TERM = 0, không phải cá nhân / hộ gia đình
        la_tktt_to_chuc = (df_tg['_month_term'] == 0) & (df_tg['_nhom_kh'] == 'to_chuc')
        df_tk_tt_to_chuc = df_tg[la_tktt_to_chuc].copy()
        _store_detail(request, 'tk_tt_to_chuc', df_tk_tt_to_chuc,
                      {'_custno': 'Mã KH', 'Customer_Name': 'Tên KH',
                       'Account_Number': 'Số TK', 'Tr_Office_Name': 'Đơn vị',
                       '_cust_name': 'Loại KH'})

        # ── 8. Tổng số lượng tài khoản thanh toán đang hoạt động (ACCOUNT_STATUS = Normal) ──
        df_tk_tt_ca_nhan_hoatdong = df_tg[la_tktt_ca_nhan & dang_hoat_dong].copy()
        _store_detail(request, 'tk_tt_ca_nhan_hoatdong', df_tk_tt_ca_nhan_hoatdong,
                      {'_custno': 'Mã KH', 'Customer_Name': 'Tên KH',
                       'Account_Number': 'Số TK', 'Tr_Office_Name': 'Đơn vị'})

        df_tk_tt_to_chuc_hoatdong = df_tg[la_tktt_to_chuc & dang_hoat_dong].copy()
        _store_detail(request, 'tk_tt_to_chuc_hoatdong', df_tk_tt_to_chuc_hoatdong,
                      {'_custno': 'Mã KH', 'Customer_Name': 'Tên KH',
                       'Account_Number': 'Số TK', 'Tr_Office_Name': 'Đơn vị',
                       '_cust_name': 'Loại KH'})

        context['result'] = {
            'tong_kh':              len(df_tong_kh),
            'tong_tk_tiet_kiem':    len(df_savings),
            'so_kh_tiet_kiem':      len(df_kh_tietkiem),
            'so_kh_lanh_lai_dinh_ky': len(df_dk_unique),
            'so_kh_tietkiem_co_tt': len(df_co_tt),
            'so_kh_tra_lai_qua_tk': len(df_qua_tk_unique),
            'so_kh_dinh_ky_qua_tk': len(df_dk_qua_tk_unique),
            'so_kh_15_tuoi_co_tk': len(df_kh_15_tuoi_unique),
            'so_kh_15_tuoi_hoatdong': len(df_kh_15_tuoi_hoatdong_unique),
            'so_tk_tt_ca_nhan': len(df_tk_tt_ca_nhan),
            'so_tk_tt_to_chuc': len(df_tk_tt_to_chuc),
            'so_tk_tt_ca_nhan_hoatdong': len(df_tk_tt_ca_nhan_hoatdong),
            'so_tk_tt_to_chuc_hoatdong': len(df_tk_tt_to_chuc_hoatdong),
        }
        # Để "Lưu kỳ" lấy lại kết quả (chỉ các số đếm)
        request.session['tktl_result'] = context['result']

    except Exception as e:
        messages.error(request, f'Lỗi xử lý: {str(e)}')
        import traceback
        traceback.print_exc()

    return render(request, 'templates_app/reports/tiet_kiem_tra_lai.html', context)


@login_required
def tiet_kiem_tra_lai_detail(request, metric_key):
    """AJAX: trả về JSON preview (200 dòng đầu) cho một chỉ tiêu."""
    if metric_key not in _TKTL_LABELS:
        return JsonResponse({'error': 'Chỉ tiêu không hợp lệ.'}, status=400)
    data = _load_detail(request, metric_key)
    if data is None:
        return JsonResponse({'error': 'Chưa có dữ liệu. Vui lòng xử lý lại.'}, status=404)
    return JsonResponse({
        'label': _TKTL_LABELS[metric_key],
        'total': len(data),
        'rows': data[:200],
        'headers': list(data[0].keys()) if data else [],
    })


@login_required
def tiet_kiem_tra_lai_download(request, metric_key):
    """Download Excel cho một chỉ tiêu."""
    if metric_key not in _TKTL_LABELS:
        messages.error(request, 'Chỉ tiêu không hợp lệ.')
        return redirect('tiet_kiem_tra_lai')
    data = _load_detail(request, metric_key)
    if not data:
        messages.error(request, 'Chưa có dữ liệu. Vui lòng xử lý lại.')
        return redirect('tiet_kiem_tra_lai')

    df = pd.DataFrame(data)
    output = io.BytesIO()
    with pd.ExcelWriter(output, engine='openpyxl') as writer:
        df.to_excel(writer, sheet_name='Danh sách', index=False)
        ws = writer.sheets['Danh sách']
        for col in ws.columns:
            max_len = max((len(str(c.value or '')) for c in col), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(max_len + 2, 50)
    output.seek(0)

    filename = f'{metric_key}.xlsx'
    response = HttpResponse(
        output.read(),
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    return response
