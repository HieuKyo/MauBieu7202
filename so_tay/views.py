from datetime import date
from urllib.parse import urlparse

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, F
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import CachLam, Buoc, HinhAnhBuoc, HuuIch, GopY, PhienBan, bo_dau
from .ocr import doc_chu_anh_nen
from .xuat_word import tao_file_word

ANH_TOI_DA_MB = 10
SAP_XEP = {
    'moi': ('Mới cập nhật', ['-ngay_sua']),
    'huu_ich': ('Hữu ích nhất', ['-so_huu_ich', '-ngay_sua']),
    'xem': ('Xem nhiều nhất', ['-luot_xem', '-ngay_sua']),
}


def _ten(user):
    if user is None:
        return '(đã xóa)'
    return user.get_full_name() or user.username


def _lay_cua_minh(request, pk):
    cach_lam = get_object_or_404(CachLam, pk=pk)
    if not cach_lam.la_cua(request.user):
        raise PermissionDenied('Chỉ người tạo mới được sửa/xóa cách làm này.')
    return cach_lam


# ─── XEM ────────────────────────────────────────────────────────────────────

@login_required
def danh_sach(request):
    q = request.GET.get('q', '').strip()
    nhom = request.GET.get('nhom', '').strip()
    cua_toi = request.GET.get('cua_toi') == '1'
    sap_xep = request.GET.get('sap_xep', 'moi')
    if sap_xep not in SAP_XEP:
        sap_xep = 'moi'

    qs = CachLam.objects.select_related('nguoi_tao').annotate(
        so_buoc=Count('cac_buoc', distinct=True),
        so_huu_ich=Count('huu_ich', distinct=True),
    )
    # Tìm không dấu, mọi từ đều phải có (trong tiêu đề, nội dung, lưu ý, căn cứ, chữ trong ảnh)
    for tu in bo_dau(q).split():
        qs = qs.filter(tim_kiem__icontains=tu)
    if nhom:
        qs = qs.filter(nhom=nhom)
    if cua_toi:
        qs = qs.filter(nguoi_tao=request.user)
    qs = qs.order_by(*SAP_XEP[sap_xep][1])

    page_obj = Paginator(qs, 20).get_page(request.GET.get('page'))
    return render(request, 'so_tay/danh_sach.html', {
        'page_obj': page_obj,
        'q': q,
        'nhom': nhom,
        'cua_toi': cua_toi,
        'sap_xep': sap_xep,
        'cac_sap_xep': [(k, v[0]) for k, v in SAP_XEP.items()],
        'cac_nhom': CachLam.NHOM_CHOICES,
    })


@login_required
def chi_tiet(request, pk):
    cach_lam = get_object_or_404(CachLam.objects.select_related('nguoi_tao'), pk=pk)
    la_cua_toi = cach_lam.la_cua(request.user)
    if not la_cua_toi:
        # update() để không đổi "ngày sửa"
        CachLam.objects.filter(pk=pk).update(luot_xem=F('luot_xem') + 1)
        cach_lam.luot_xem += 1
    cac_buoc = list(cach_lam.cac_buoc.prefetch_related('hinh_anh'))
    return render(request, 'so_tay/chi_tiet.html', {
        'cach_lam': cach_lam,
        'cac_buoc': cac_buoc,
        'la_cua_toi': la_cua_toi,
        'so_huu_ich': cach_lam.huu_ich.count(),
        'da_huu_ich': cach_lam.huu_ich.filter(nguoi_dung=request.user).exists(),
        'gop_y': cach_lam.gop_y.select_related('nguoi_gui', 'buoc'),
        'so_phien_ban': cach_lam.phien_ban.count(),
    })


@login_required
def xem_anh(request, pk):
    hinh = get_object_or_404(HinhAnhBuoc, pk=pk)
    try:
        return FileResponse(hinh.anh.open('rb'))
    except FileNotFoundError:
        raise Http404


@login_required
def xuat_word(request, pk):
    cach_lam = get_object_or_404(CachLam.objects.select_related('nguoi_tao'), pk=pk)
    ten_file = f'Cach lam - {bo_dau(cach_lam.tieu_de)[:80]}.docx'
    return FileResponse(tao_file_word(cach_lam), as_attachment=True, filename=ten_file)


# ─── HỮU ÍCH, GÓP Ý ─────────────────────────────────────────────────────────

@login_required
@require_POST
def huu_ich(request, pk):
    cach_lam = get_object_or_404(CachLam, pk=pk)
    da_co = HuuIch.objects.filter(cach_lam=cach_lam, nguoi_dung=request.user)
    if da_co.exists():
        da_co.delete()
    else:
        HuuIch.objects.create(cach_lam=cach_lam, nguoi_dung=request.user)
    return redirect(cach_lam)


@login_required
@require_POST
def gop_y(request, pk):
    cach_lam = get_object_or_404(CachLam, pk=pk)
    noi_dung = request.POST.get('noi_dung', '').strip()
    if not noi_dung:
        messages.error(request, 'Chưa nhập nội dung góp ý.')
        return redirect(cach_lam.get_absolute_url() + '#gop-y')

    buoc = None
    buoc_id = request.POST.get('buoc', '')
    if buoc_id.isdigit():
        buoc = cach_lam.cac_buoc.filter(pk=buoc_id).first()
    GopY.objects.create(cach_lam=cach_lam, buoc=buoc, so_buoc=buoc.thu_tu if buoc else None,
                        nguoi_gui=request.user, noi_dung=noi_dung)

    if not cach_lam.la_cua(request.user):
        _bao_tin_nhan(request, cach_lam, buoc, noi_dung)
    messages.success(request, 'Đã gửi góp ý.' + ('' if cach_lam.la_cua(request.user)
                                                  else ' Người soạn sẽ nhận được tin nhắn.'))
    return redirect(cach_lam.get_absolute_url() + '#gop-y')


def _bao_tin_nhan(request, cach_lam, buoc, noi_dung):
    """Gửi tin nhắn nội bộ cho người soạn khi có góp ý."""
    from messaging.models import Message
    vi_tri = f' (Bước {buoc.thu_tu})' if buoc else ''
    Message.objects.create(
        sender=request.user,
        recipient=cach_lam.nguoi_tao,
        subject=f'Góp ý Sổ tay: {cach_lam.tieu_de}'[:200],
        content=(f'{_ten(request.user)} góp ý cách làm "{cach_lam.tieu_de}"{vi_tri}:\n\n{noi_dung}\n\n'
                 f'Xem: {request.build_absolute_uri(cach_lam.get_absolute_url())}#gop-y'),
    )


@login_required
@require_POST
def gop_y_xu_ly(request, pk):
    gy = get_object_or_404(GopY.objects.select_related('cach_lam'), pk=pk)
    if not gy.cach_lam.la_cua(request.user):
        raise PermissionDenied('Chỉ người soạn mới đánh dấu đã xử lý.')
    gy.da_xu_ly = not gy.da_xu_ly
    gy.save(update_fields=['da_xu_ly'])
    return redirect(gy.cach_lam.get_absolute_url() + '#gop-y')


@login_required
@require_POST
def gop_y_xoa(request, pk):
    gy = get_object_or_404(GopY.objects.select_related('cach_lam'), pk=pk)
    if gy.nguoi_gui_id != request.user.pk and not gy.cach_lam.la_cua(request.user):
        raise PermissionDenied('Chỉ người gửi hoặc người soạn mới xóa được góp ý.')
    gy.delete()
    return redirect(gy.cach_lam.get_absolute_url() + '#gop-y')


# ─── LỊCH SỬ ────────────────────────────────────────────────────────────────

@login_required
def lich_su(request, pk):
    cach_lam = get_object_or_404(CachLam, pk=pk)
    cac_ban = list(cach_lam.phien_ban.select_related('nguoi_sua').order_by('so'))
    truoc = None
    for ban in cac_ban:
        ban.thay_doi = _thay_doi(truoc, ban.du_lieu)
        ban.nguoi_sua_ten = _ten(ban.nguoi_sua)
        truoc = ban.du_lieu
    cac_ban.reverse()
    return render(request, 'so_tay/lich_su.html', {'cach_lam': cach_lam, 'cac_ban': cac_ban})


@login_required
def phien_ban(request, pk, so):
    cach_lam = get_object_or_404(CachLam, pk=pk)
    ban = get_object_or_404(PhienBan.objects.select_related('nguoi_sua'), cach_lam=cach_lam, so=so)
    ban_truoc = cach_lam.phien_ban.filter(so__lt=so).order_by('-so').first()
    truoc = ban_truoc.du_lieu if ban_truoc else None
    d = ban.du_lieu
    buoc_truoc = (truoc or {}).get('cac_buoc', [])
    cac_buoc = [dict(b, doi=(i >= len(buoc_truoc) or b != buoc_truoc[i]) and truoc is not None)
                for i, b in enumerate(d.get('cac_buoc', []))]
    return render(request, 'so_tay/phien_ban.html', {
        'cach_lam': cach_lam,
        'ban': ban,
        'd': d,
        'nhom_ten': dict(CachLam.NHOM_CHOICES).get(d.get('nhom'), d.get('nhom')),
        'cac_buoc': cac_buoc,
        'thay_doi': _thay_doi(truoc, d),
        'nguoi_sua_ten': _ten(ban.nguoi_sua),
    })


def _chup_phien_ban(cach_lam, user):
    du_lieu = {
        'tieu_de': cach_lam.tieu_de,
        'nhom': cach_lam.nhom,
        'mo_ta': cach_lam.mo_ta,
        'can_cu': cach_lam.can_cu,
        'ngay_hieu_luc': cach_lam.ngay_hieu_luc.isoformat() if cach_lam.ngay_hieu_luc else '',
        'lien_ket': cach_lam.lien_ket,
        'cac_buoc': [{'noi_dung': b.noi_dung, 'luu_y': b.luu_y, 'so_anh': b.hinh_anh.count()}
                     for b in cach_lam.cac_buoc.all()],
    }
    cuoi = cach_lam.phien_ban.order_by('-so').first()
    if cuoi and cuoi.du_lieu == du_lieu:
        return  # lưu lại mà không đổi gì → không thêm phiên bản
    PhienBan.objects.create(cach_lam=cach_lam, so=(cuoi.so + 1) if cuoi else 1,
                            nguoi_sua=user, du_lieu=du_lieu)


def _thay_doi(truoc, sau):
    """Tóm tắt những gì khác giữa hai bản chụp."""
    if truoc is None:
        return ['Tạo mới']
    ten = {'tieu_de': 'Tiêu đề', 'nhom': 'Nghiệp vụ', 'mo_ta': 'Mô tả', 'can_cu': 'Căn cứ',
           'ngay_hieu_luc': 'Ngày hiệu lực', 'lien_ket': 'Liên kết chức năng'}
    ds = [nhan for k, nhan in ten.items() if truoc.get(k) != sau.get(k)]
    bt, bs = truoc.get('cac_buoc', []), sau.get('cac_buoc', [])
    for i in range(max(len(bt), len(bs))):
        if i >= len(bt):
            ds.append(f'Thêm bước {i + 1}')
        elif i >= len(bs):
            ds.append(f'Bỏ bước {i + 1}')
        elif bt[i] != bs[i]:
            phan = [p for k, p in (('noi_dung', 'nội dung'), ('luu_y', 'lưu ý'), ('so_anh', 'ảnh'))
                    if bt[i].get(k) != bs[i].get(k)]
            ds.append(f'Bước {i + 1}: {", ".join(phan)}')
    return ds or ['Không đổi nội dung']


# ─── THÊM / SỬA / XÓA ───────────────────────────────────────────────────────

@login_required
def them(request):
    return _form(request, None)


@login_required
def sua(request, pk):
    return _form(request, _lay_cua_minh(request, pk))


@login_required
def xoa(request, pk):
    cach_lam = _lay_cua_minh(request, pk)
    if request.method == 'POST':
        tieu_de = cach_lam.tieu_de
        cach_lam.delete()
        messages.success(request, f'Đã xóa "{tieu_de}".')
        return redirect('so_tay:danh_sach')
    return render(request, 'so_tay/xac_nhan_xoa.html', {'cach_lam': cach_lam})


LIEN_KET_TOI_DA = 20


def _lien_ket(request):
    """Đọc các cặp (tên, đường dẫn) gửi lên. Chỉ nhận đường dẫn nội bộ (bỏ phần http://máy-chủ),
    tránh liên kết ra ngoài hoặc javascript:."""
    ds = []
    for ten, url in zip(request.POST.getlist('lien_ket_ten'), request.POST.getlist('lien_ket_url')):
        url = url.strip()
        if url.startswith('//'):
            continue
        p = urlparse(url)
        duong_dan = p.path + (f'?{p.query}' if p.query else '') + (f'#{p.fragment}' if p.fragment else '')
        if p.scheme not in ('', 'http', 'https') or not duong_dan.startswith('/') or duong_dan.startswith('//'):
            continue
        ds.append({'ten': (ten.strip() or duong_dan)[:200], 'url': duong_dan[:500]})
    return ds[:LIEN_KET_TOI_DA]


def _form(request, cach_lam):
    """Thêm/sửa. Các bước gửi lên theo thứ tự trên trang, mỗi bước có khóa:
    "id<pk>" = bước đã có, "moi<n>" = bước mới. Bước không còn trong danh sách bị xóa."""
    nhom_hop_le = dict(CachLam.NHOM_CHOICES)
    if request.method == 'POST':
        loi = []
        du_lieu = {
            'tieu_de': request.POST.get('tieu_de', '').strip(),
            'nhom': request.POST.get('nhom', ''),
            'mo_ta': request.POST.get('mo_ta', '').strip(),
            'can_cu': request.POST.get('can_cu', '').strip(),
            'ngay_hieu_luc': request.POST.get('ngay_hieu_luc', '').strip(),
            'lien_ket': _lien_ket(request),
        }
        ngay_hieu_luc = None
        if du_lieu['ngay_hieu_luc']:
            try:
                ngay_hieu_luc = date.fromisoformat(du_lieu['ngay_hieu_luc'])
            except ValueError:
                loi.append('Ngày hiệu lực không hợp lệ.')

        cac_buoc_gui = []
        for khoa in request.POST.getlist('buoc'):
            noi_dung = request.POST.get(f'noi_dung_{khoa}', '').strip()
            luu_y = request.POST.get(f'luu_y_{khoa}', '').strip()
            giu_anh = request.POST.getlist(f'giu_anh_{khoa}')
            anh_moi = request.FILES.getlist(f'anh_{khoa}')
            if not noi_dung and not luu_y and not giu_anh and not anh_moi:
                continue  # bỏ bước trống
            for f in anh_moi:
                if f.size > ANH_TOI_DA_MB * 1024 * 1024:
                    loi.append(f'Ảnh "{f.name}" lớn hơn {ANH_TOI_DA_MB} MB.')
                    continue
                try:
                    forms.ImageField().clean(f)
                except ValidationError:
                    loi.append(f'File "{f.name}" không phải ảnh hợp lệ.')
            cac_buoc_gui.append((khoa, noi_dung, luu_y, giu_anh, anh_moi))

        if not du_lieu['tieu_de']:
            loi.append('Chưa nhập tiêu đề.')
        if du_lieu['nhom'] not in nhom_hop_le:
            loi.append('Chưa chọn nghiệp vụ.')
        if not cac_buoc_gui:
            loi.append('Cần ít nhất một bước.')

        if not loi:
            with transaction.atomic():
                if cach_lam is None:
                    cach_lam = CachLam(nguoi_tao=request.user)
                cach_lam.tieu_de = du_lieu['tieu_de'][:255]
                cach_lam.nhom = du_lieu['nhom']
                cach_lam.mo_ta = du_lieu['mo_ta']
                cach_lam.can_cu = du_lieu['can_cu']
                cach_lam.ngay_hieu_luc = ngay_hieu_luc
                cach_lam.lien_ket = du_lieu['lien_ket']
                cach_lam.save()
                anh_moi_ids = _luu_cac_buoc(cach_lam, cac_buoc_gui)
                cach_lam.cap_nhat_tim_kiem()
                _chup_phien_ban(cach_lam, request.user)
                transaction.on_commit(lambda: doc_chu_anh_nen(anh_moi_ids))
            messages.success(request, f'Đã lưu "{cach_lam.tieu_de}".')
            return redirect(cach_lam)

        for m in loi:
            messages.error(request, m)
        # Hiện lại nội dung đã nhập (ảnh mới phải chọn lại — trình duyệt không giữ file).
        cac_buoc = _buoc_hien_thi(cach_lam, [(k, nd, ly, ga) for k, nd, ly, ga, _ in cac_buoc_gui])
    else:
        du_lieu = {
            'tieu_de': cach_lam.tieu_de if cach_lam else '',
            'nhom': cach_lam.nhom if cach_lam else request.GET.get('nhom', ''),
            'mo_ta': cach_lam.mo_ta if cach_lam else '',
            'can_cu': cach_lam.can_cu if cach_lam else '',
            'ngay_hieu_luc': cach_lam.ngay_hieu_luc.isoformat() if cach_lam and cach_lam.ngay_hieu_luc else '',
            'lien_ket': cach_lam.lien_ket if cach_lam else [],
        }
        if cach_lam:
            cac_buoc = [{'khoa': f'id{b.pk}', 'noi_dung': b.noi_dung, 'luu_y': b.luu_y,
                         'hinh_anh': list(b.hinh_anh.all())}
                        for b in cach_lam.cac_buoc.prefetch_related('hinh_anh')]
        else:
            cac_buoc = [{'khoa': 'moi0', 'noi_dung': '', 'luu_y': '', 'hinh_anh': []}]

    return render(request, 'so_tay/form.html', {
        'cach_lam': cach_lam,
        'du_lieu': du_lieu,
        'cac_buoc': cac_buoc,
        'cac_nhom': CachLam.NHOM_CHOICES,
        'anh_toi_da_mb': ANH_TOI_DA_MB,
    })


def _buoc_hien_thi(cach_lam, cac_buoc_gui):
    """Dựng lại các bước để hiện lại form khi có lỗi."""
    anh_da_co = {}
    if cach_lam:
        anh_da_co = {str(h.pk): h for h in HinhAnhBuoc.objects.filter(buoc__cach_lam=cach_lam)}
    cac_buoc = [{'khoa': khoa, 'noi_dung': nd, 'luu_y': ly,
                 'hinh_anh': [anh_da_co[i] for i in ga if i in anh_da_co]}
                for khoa, nd, ly, ga in cac_buoc_gui]
    return cac_buoc or [{'khoa': 'moi0', 'noi_dung': '', 'luu_y': '', 'hinh_anh': []}]


def _luu_cac_buoc(cach_lam, cac_buoc_gui):
    """Lưu các bước; trả về id các ảnh mới (để đọc chữ trong ảnh)."""
    buoc_cu = {f'id{b.pk}': b for b in cach_lam.cac_buoc.all()}
    con_lai = []
    anh_moi_ids = []
    for thu_tu, (khoa, noi_dung, luu_y, giu_anh, anh_moi) in enumerate(cac_buoc_gui, start=1):
        buoc = buoc_cu.get(khoa) or Buoc(cach_lam=cach_lam)
        buoc.thu_tu = thu_tu
        buoc.noi_dung = noi_dung
        buoc.luu_y = luu_y
        buoc.save()
        con_lai.append(buoc.pk)

        # Ảnh cũ không giữ lại → xóa (file trên đĩa xóa qua signal post_delete)
        for hinh in buoc.hinh_anh.exclude(pk__in=[i for i in giu_anh if i.isdigit()]):
            hinh.delete()
        so_anh = buoc.hinh_anh.count()
        for i, f in enumerate(anh_moi):
            anh_moi_ids.append(HinhAnhBuoc.objects.create(buoc=buoc, anh=f, thu_tu=so_anh + i).pk)

    for buoc in cach_lam.cac_buoc.exclude(pk__in=con_lai):
        buoc.delete()
    return anh_moi_ids
