"""
Views tiện ích: tra cứu địa bàn hành chính, máy tính cầm tay, công cụ PDF, công cụ OCR,
chuẩn hóa văn bản Word, tạo mã QR.
"""
# Standard library imports
import base64
import io
import os
import secrets
import tempfile
import threading

# Django imports
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_http_methods


def area_lookup(request):
    """
    Trang tra cứu thông tin địa bàn hành chính.
    Sử dụng AddressSelector component và dữ liệu từ dia_danh.json và chuyen_doi.json
    """
    return render(request, 'templates_app/area_lookup.html')


# ==============================================================================
# CALCULATOR
# ==============================================================================

@login_required
def calculator_view(request):
    return render(request, 'templates_app/calculator.html')


# ==============================================================================
# PDF TOOLS (Tách / Ghép PDF)
# ==============================================================================

@login_required
def pdf_tools_view(request):
    return render(request, 'templates_app/pdf_tools.html')


@login_required
@require_http_methods(['POST'])
def pdf_split_view(request):
    """
    Tách PDF theo lựa chọn:
    - mode=all  → tách từng trang thành file riêng, trả về ZIP
    - mode=pages → trích trang theo phạm vi, trả về PDF
    """
    from .pdf_tools_service import validate_pdf, split_to_zip, extract_pages, parse_page_ranges

    uploaded = request.FILES.get('pdf_file')
    if not uploaded:
        return JsonResponse({'error': 'Vui lòng chọn file PDF.'}, status=400)

    is_valid, err = validate_pdf(uploaded)
    if not is_valid:
        return JsonResponse({'error': err}, status=400)

    pdf_bytes = uploaded.read()
    mode = request.POST.get('mode', 'all')
    stem = uploaded.name.rsplit('.', 1)[0]

    try:
        if mode == 'all':
            zip_bytes, total = split_to_zip(pdf_bytes)
            response = HttpResponse(zip_bytes, content_type='application/zip')
            response['Content-Disposition'] = f'attachment; filename="tach_{stem}_{total}trang.zip"'
            return response
        else:
            ranges_str = request.POST.get('page_ranges', '')
            from pypdf import PdfReader
            import io as _io
            total_pages = len(PdfReader(_io.BytesIO(pdf_bytes)).pages)
            page_numbers = parse_page_ranges(ranges_str, total_pages)
            pdf_out = extract_pages(pdf_bytes, page_numbers)
            response = HttpResponse(
                pdf_out,
                content_type='application/pdf',
            )
            response['Content-Disposition'] = f'attachment; filename="trich_{stem}.pdf"'
            return response
    except ValueError as e:
        return JsonResponse({'error': str(e)}, status=400)
    except Exception as e:
        return JsonResponse({'error': f'Lỗi xử lý: {str(e)}'}, status=500)


@login_required
@require_http_methods(['POST'])
def pdf_merge_view(request):
    """
    Ghép nhiều file PDF thành một.
    """
    from .pdf_tools_service import validate_pdf, merge_pdfs, MAX_MERGE_FILES

    files = request.FILES.getlist('pdf_files')
    if len(files) < 2:
        return JsonResponse({'error': 'Cần ít nhất 2 file PDF để ghép.'}, status=400)
    if len(files) > MAX_MERGE_FILES:
        return JsonResponse({'error': f'Tối đa {MAX_MERGE_FILES} file mỗi lần ghép.'}, status=400)

    pdf_bytes_list = []
    for f in files:
        is_valid, err = validate_pdf(f)
        if not is_valid:
            return JsonResponse({'error': f'{f.name}: {err}'}, status=400)
        pdf_bytes_list.append(f.read())

    try:
        merged = merge_pdfs(pdf_bytes_list)
    except Exception as e:
        return JsonResponse({'error': f'Lỗi ghép PDF: {str(e)}'}, status=500)

    response = HttpResponse(merged, content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="gop_pdf.pdf"'
    return response


# ==============================================================================
# OCR TOOL
# ==============================================================================

@login_required
def ocr_tool_view(request):
    """
    Công cụ OCR: nhận file ảnh hoặc PDF, trích xuất văn bản,
    trả về file Word (.docx) có thể chỉnh sửa.
    POST được gọi bằng fetch (AJAX) — lỗi trả JSON, thành công trả file.
    """
    from .ocr_service import MAX_FILE_SIZE_MB, MAX_PDF_PAGES, validate_file, process_file, build_docx
    ctx = {'max_size': MAX_FILE_SIZE_MB, 'max_pages': MAX_PDF_PAGES}

    if request.method == 'GET':
        return render(request, 'templates_app/ocr_tool.html', ctx)

    def json_error(msg):
        return JsonResponse({'error': msg}, status=400)

    uploaded_file = request.FILES.get('ocr_file')
    if not uploaded_file:
        return json_error('Vui lòng chọn file trước khi gửi.')

    is_valid, error_msg = validate_file(uploaded_file)
    if not is_valid:
        return json_error(error_msg)

    original_name = uploaded_file.name
    ext = os.path.splitext(original_name)[1].lower()

    try:
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp_file_path = os.path.join(tmp_dir, f'input{ext}')
            with open(tmp_file_path, 'wb+') as f:
                for chunk in uploaded_file.chunks():
                    f.write(chunk)
            page_texts = process_file(tmp_file_path, ext)
        docx_bytes = build_docx(page_texts, original_name)
    except Exception as e:
        return json_error(f'Lỗi khi xử lý file: {str(e)}')

    stem = os.path.splitext(original_name)[0]
    output_filename = f'OCR_{stem}.docx'

    response = HttpResponse(
        docx_bytes,
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    )
    response['Content-Disposition'] = f'attachment; filename="{output_filename}"'
    return response


# ==============================================================================
# CHUẨN HÓA VĂN BẢN (NĐ 30/2020) — tải lên → xem lỗi trên bản gốc → tích chọn lỗi muốn sửa → tải file Word
# File gốc giữ tạm trong bộ nhớ (cache) 30 phút, chỉ người tải lên dùng được; không ghi ra đĩa.
# ==============================================================================

VAN_BAN_CACHE_TTL = 30 * 60


def _van_ban_cache_key(request, token):
    return f'van_ban:{request.user.pk}:{token}'


def _goi_y_phang(theo_doan):
    """[[gợi ý của đoạn 0], ...] → (list phẳng có id, {đoạn: [gợi ý]} để tô trên bản xem trước)."""
    ds, marks = [], {}
    for idx, ds_doan in enumerate(theo_doan):
        for g in ds_doan:
            g = {'id': len(ds), 'idx': idx, **g}
            ds.append(g)
            marks.setdefault(idx, []).append(g)
    return ds, marks


def _chinh_ta_ai_nen(key, texts, tu_dien, data, loi_doan, loi_cho):
    """Chạy ở luồng nền: AI kiểm tra chính tả bản gốc, ghi tiến độ và kết quả vào cache (key + ':ai')."""
    from docx import Document
    from . import chinh_ta_service as ct
    from . import van_ban_service as vb

    key_ai = key + ':ai'

    def cong_bo(theo_doan, **trang_thai):
        goi_y, marks = _goi_y_phang(theo_doan)
        html = vb.render_html(Document(io.BytesIO(data)), loi_doan, marks, loi_cho)
        item = cache.get(key)
        if item:  # cập nhật danh sách gợi ý dùng khi xem bản sửa / tải về
            item['goi_y'] = goi_y
            cache.set(key, item, VAN_BAN_CACHE_TTL)
        cache.set(key_ai, {**trang_thai, 'goi_y': goi_y, 'html': html}, VAN_BAN_CACHE_TTL)

    try:
        # Giai đoạn 1: câu nghi sai (từ lạ, gõ mất dấu) — có gợi ý sớm
        def tien_do_1(da, tong):
            cache.set(key_ai, {'xong': False, 'giai_doan': 1, 'da': da, 'tong': tong}, VAN_BAN_CACHE_TTL)
        theo_doan = ct.goi_y(texts, dung_ai=True, tu_dien=tu_dien, tien_do=tien_do_1, chi_cau_nghi_sai=True)
        cong_bo(theo_doan, xong=False, giai_doan=2, da=0, tong=0, phien=1)

        # Giai đoạn 2: rà nốt các câu còn lại (lỗi đúng âm tiết nhưng sai ngữ cảnh: "đề nghi", "quy đỉnh")
        def tien_do_2(da, tong):
            kq = cache.get(key_ai) or {}
            cache.set(key_ai, {**kq, 'xong': False, 'giai_doan': 2, 'da': da, 'tong': tong}, VAN_BAN_CACHE_TTL)
        theo_doan = ct.goi_y(texts, dung_ai=True, tu_dien=tu_dien, tien_do=tien_do_2)
        cong_bo(theo_doan, xong=True, phien=2)
    except Exception as e:
        cache.set(key_ai, {'xong': True, 'loi': f'Lỗi kiểm tra chính tả AI: {e}'}, VAN_BAN_CACHE_TTL)


@login_required
def van_ban_view(request):
    from .chinh_ta_service import co_mo_hinh
    from .van_ban_service import MAX_FILE_SIZE_MB
    return render(request, 'templates_app/van_ban.html', {'max_size': MAX_FILE_SIZE_MB, 'co_ai': co_mo_hinh()})


@login_required
@require_http_methods(['POST'])
def van_ban_xu_ly_view(request):
    """Nhận file .docx → JSON: các mục lỗi thể thức (mỗi mục có key để tích chọn sửa), gợi ý chính tả,
    HTML bản gốc (tô đoạn lỗi), token. AI chính tả chạy nền, trang hỏi tiến độ qua van_ban_chinh_ta."""
    from . import chinh_ta_service as ct
    from . import van_ban_service as vb

    uploaded = request.FILES.get('docx_file')
    if not uploaded:
        return JsonResponse({'error': 'Vui lòng chọn file Word (.docx).'}, status=400)
    try:
        doc, data = vb.mo_docx(uploaded)
    except ValueError as e:
        return JsonResponse({'error': str(e)}, status=400)

    try:
        muc = vb.kiem_tra(doc)
        loi_doan, loi_cho = vb.loi_theo_doan(muc), vb.cho_loi(muc)
        texts = ct.van_ban_doan(doc)
        tu_dien = ct.nap_tu_dien()
        goi_y, marks = _goi_y_phang(ct.goi_y(texts, dung_ai=False, tu_dien=tu_dien))
        html = vb.render_html(doc, loi_doan, marks, loi_cho)
    except Exception as e:
        return JsonResponse({'error': f'Lỗi xử lý văn bản: {e}'}, status=500)

    dung_ai = request.POST.get('chinh_ta_ai', '1') == '1' and ct.co_mo_hinh()
    token = secrets.token_urlsafe(16)
    stem = os.path.splitext(uploaded.name)[0]
    key = _van_ban_cache_key(request, token)
    cache.set(key, {'ten': f'{stem}_chuan_hoa.docx', 'data': data, 'muc': muc, 'goi_y': goi_y},
              VAN_BAN_CACHE_TTL)
    if dung_ai:
        cache.set(key + ':ai', {'xong': False, 'da': 0, 'tong': 0}, VAN_BAN_CACHE_TTL)
        threading.Thread(target=_chinh_ta_ai_nen, args=(key, texts, tu_dien, data, loi_doan, loi_cho),
                         daemon=True).start()
    return JsonResponse({
        'token': token,
        'ten_file': f'{stem}_chuan_hoa.docx',
        'muc': muc,
        'nhom': vb.NHOM,
        'loai': vb.loai_van_ban(doc),
        'goi_y': goi_y,
        'ai_dang_chay': dung_ai,
        'html': html,
    })


def _ap_dung_lua_chon(request, item):
    """Bản gốc + các lỗi người dùng tích chọn → Document đã sửa.
    POST 'chon' = JSON {"sua": [key mục lỗi], "chinh_ta": [[đoạn, bắt đầu, kết thúc, từ mới], ...]}.
    Gợi ý chính tả nhận diện theo vị trí + nội dung (danh sách có thể vừa được AI cập nhật)."""
    import json
    from docx import Document
    from .chinh_ta_service import ap_dung
    from .van_ban_service import chuan_hoa

    try:
        chon = json.loads(request.POST.get('chon') or '{}')
        sua = {k for k in chon.get('sua', []) if isinstance(k, str)}
        khoa = {tuple(x) for x in chon.get('chinh_ta', []) if isinstance(x, list)}
    except (ValueError, TypeError, AttributeError):
        sua, khoa = set(), set()
    sua &= {m['key'] for m in item['muc'] if m['sua_duoc']}
    co_chu = 13 if request.POST.get('co_chu') == '13' else 14
    doc = Document(io.BytesIO(item['data']))
    # Chính tả trước (vị trí tính trên chữ bản gốc), rồi mới sửa thể thức
    ap_dung(doc, [g for g in item['goi_y'] if (g['idx'], g['start'], g['end'], g['moi']) in khoa])
    chuan_hoa(doc, sua, co_chu, hai_mat=request.POST.get('bo_cuc') == '2_mat',
              qd1989=request.POST.get('chuan_ct') == 'qd1989')
    return doc


@login_required
@require_http_methods(['POST'])
def van_ban_xem_sua_view(request, token):
    """Xem trước bản sau khi sửa các lỗi đã chọn → {html, con_lai: số mục lỗi còn lại}."""
    from docx import Document
    from . import van_ban_service as vb

    item = cache.get(_van_ban_cache_key(request, token))
    if not item:
        return JsonResponse({'error': 'Phiên làm việc đã hết hạn (30 phút). Vui lòng tải file lên lại.'}, status=404)
    try:
        doc = Document(io.BytesIO(vb.luu_docx(_ap_dung_lua_chon(request, item))))
        con_lai = vb.kiem_tra(doc)
        return JsonResponse({'html': vb.render_html(doc, vb.loi_theo_doan(con_lai), None, vb.cho_loi(con_lai)), 'con_lai': len(con_lai)})
    except Exception as e:
        return JsonResponse({'error': f'Lỗi xử lý văn bản: {e}'}, status=500)


@login_required
@require_http_methods(['POST'])
def van_ban_tai_ve_view(request, token):
    """Tải file Word đã sửa các lỗi người dùng tích chọn (tải lại được trong 30 phút)."""
    from .van_ban_service import luu_docx

    item = cache.get(_van_ban_cache_key(request, token))
    if not item:
        return JsonResponse({'error': 'Phiên làm việc đã hết hạn (30 phút). Vui lòng tải file lên lại.'}, status=404)
    try:
        data = luu_docx(_ap_dung_lua_chon(request, item))
    except Exception as e:
        return JsonResponse({'error': f'Lỗi xử lý văn bản: {e}'}, status=500)
    return FileResponse(
        io.BytesIO(data), as_attachment=True, filename=item['ten'],
        content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    )


@login_required
@require_http_methods(['POST'])
def van_ban_tu_dung_view(request):
    """Nút "Từ này đúng": thêm từ vào từ điển dạng sai = đúng → lần sau AI/từ điển không gợi ý sửa từ này."""
    from .models import LoiChinhTa
    if not request.user.has_perm('templates_app.add_loichinhta'):
        return JsonResponse({'error': 'Bạn không có quyền sửa từ điển lỗi chính tả.'}, status=403)
    tu = ' '.join((request.POST.get('tu') or '').split())
    if not tu or len(tu) > 100:
        return JsonResponse({'error': 'Từ không hợp lệ.'}, status=400)
    dung = tu if not tu.isupper() else tu.title()  # "GIÁ RAI" → "Giá Rai"
    LoiChinhTa.objects.update_or_create(sai=tu.lower(), defaults={
        'dung': dung, 'ghi_chu': f'Từ đúng — không sửa (thêm bởi {request.user.username})', 'kich_hoat': True})
    return JsonResponse({'ok': True, 'tu': dung})


@login_required
def van_ban_chinh_ta_view(request, token):
    """Tiến độ / kết quả AI kiểm tra chính tả: {xong, da, tong} hoặc {xong, goi_y, html} hoặc {xong, loi}."""
    kq = cache.get(_van_ban_cache_key(request, token) + ':ai')
    if kq is None:
        return JsonResponse({'xong': True, 'loi': 'Phiên kiểm tra đã hết hạn. Vui lòng xử lý lại.'}, status=404)
    return JsonResponse(kq)


# ==============================================================================
# TẠO MÃ QR
# ==============================================================================

QR_MAX_CHARS = 1500


@login_required
def qr_code_view(request):
    """GET: trang tạo QR. POST: trả JSON ảnh PNG (data URI) — nội dung không ghi vào URL/nhật ký."""
    if request.method == 'GET':
        return render(request, 'templates_app/qr_code.html', {'max_chars': QR_MAX_CHARS})

    import segno

    noi_dung = (request.POST.get('noi_dung') or '').strip()
    if not noi_dung:
        return JsonResponse({'error': 'Vui lòng nhập nội dung.'}, status=400)
    if len(noi_dung) > QR_MAX_CHARS:
        return JsonResponse({'error': f'Nội dung tối đa {QR_MAX_CHARS} ký tự.'}, status=400)
    muc = request.POST.get('muc_sua_loi', 'm').lower()
    if muc not in ('l', 'm', 'q', 'h'):
        muc = 'm'
    try:
        scale = min(max(int(request.POST.get('kich_thuoc', 8)), 2), 20)
    except ValueError:
        scale = 8

    try:
        qr = segno.make(noi_dung, error=muc, micro=False, boost_error=False)
    except segno.DataOverflowError:
        return JsonResponse({'error': 'Nội dung quá dài cho mã QR. Hãy rút gọn hoặc chọn mức sửa lỗi thấp hơn.'},
                            status=400)
    buf = io.BytesIO()
    qr.save(buf, kind='png', scale=scale, border=4)
    png = base64.b64encode(buf.getvalue()).decode()
    return JsonResponse({'png': f'data:image/png;base64,{png}', 'phien_ban': qr.version})


# ==============================================================================
# TẠO KHUNG VĂN BẢN (NĐ 30/2020) — tên cơ quan, người ký lấy từ Cấu hình chi nhánh
# ==============================================================================

def _cau_hinh_chi_nhanh(user):
    from .models import BranchConfig
    profile = getattr(user, 'profile', None)
    cfg = None
    if profile and getattr(profile, 'branch', None):
        cfg = BranchConfig.objects.filter(branch_code=profile.branch).first()
    return cfg or BranchConfig.objects.filter(branch_code='HOI_SO').first() or \
        BranchConfig.objects.filter(is_active=True).first()


@login_required
def khung_van_ban_view(request):
    from datetime import date as _date
    from . import khung_van_ban as kvb

    if request.method == 'POST':
        d = {k: request.POST.get(k, '') for k in (
            'loai', 'co_quan_chu_quan', 'co_quan_ban_hanh', 'so', 'ky_hieu', 'dia_danh', 'trich_yeu', 'khan', 'mat',
            'kinh_gui', 'noi_dung', 'noi_nhan', 'quyen_han', 'chuc_vu_tren', 'chuc_vu', 'ho_ten', 'co_chu')}
        if d['loai'] not in kvb.LOAI_VAN_BAN or d['khan'] not in kvb.KHAN or d['mat'] not in kvb.MAT \
                or d['quyen_han'] not in kvb.QUYEN_HAN or d['co_chu'] not in ('13', '14'):
            return JsonResponse({'error': 'Lựa chọn không hợp lệ.'}, status=400)
        if not d['co_quan_ban_hanh'].strip():
            return JsonResponse({'error': 'Vui lòng nhập tên cơ quan ban hành.'}, status=400)
        try:
            d['ngay'] = _date.fromisoformat(request.POST['ngay']) if request.POST.get('ngay') else None
        except ValueError:
            return JsonResponse({'error': 'Ngày không hợp lệ.'}, status=400)
        data = kvb.tao_khung(d)
        ten = f'{kvb.LOAI_VAN_BAN[d["loai"]][0].replace(" ", "_")}_{(d["ngay"] or _date.today()):%Y%m%d}.docx'
        return FileResponse(io.BytesIO(data), as_attachment=True, filename=ten,
                            content_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')

    cfg = _cau_hinh_chi_nhanh(request.user)
    mac_dinh = {
        'co_quan_chu_quan': kvb.CO_QUAN_CHU_QUAN,
        'co_quan_ban_hanh': ('' if not (cfg and cfg.ten_chi_nhanh_hoa) else cfg.ten_chi_nhanh_hoa
                             if cfg.ten_chi_nhanh_hoa.upper().startswith(('CHI NHÁNH', 'PHÒNG GIAO DỊCH'))
                             else f'CHI NHÁNH {cfg.ten_chi_nhanh_hoa}'),
        'dia_danh': (cfg.dia_danh if cfg else '') or '',
        'ho_ten': (cfg.giam_doc if cfg else '') or '',
        'ngay': _date.today().isoformat(),
    }
    return render(request, 'templates_app/khung_van_ban.html', {
        'md': mac_dinh, 'loai': kvb.LOAI_VAN_BAN, 'quyen_han': kvb.QUYEN_HAN[1:], 'khan': kvb.KHAN[1:],
        'mat': kvb.MAT[1:]})
