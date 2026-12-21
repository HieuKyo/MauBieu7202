"""
Chứng từ → "Điều chỉnh số tập": GDV khai sai số tập trong một ngày, thêm hoặc bớt tập sau khi đã cấp số.

- Thêm: tập mới nằm ngay sau tập cuối của GDV đó, các số hồ sơ phía sau đẩy lên (kể cả các ngày sau),
  dừng khi gặp khoảng số trống đủ chỗ.
- Bớt: bỏ đúng tập đã chọn, các số liền sau lùi về, dừng ở khoảng trống có sẵn.
- Chỉ đổi SỐ trên từng bìa, không chuyển bìa cho người khác, nên trạng thái và lịch sử giao/nhận
  luôn đi theo đúng tập. Bìa đã in thì gắn cờ can_in_lai (so_cu = số đang ghi trên bìa giấy) tới khi in lại.
- Lịch sử lưu ở BiaDieuChinhLog, không ghi vào BiaGiaoNhanLog (Thu hồi và cảnh báo "Quá 3 ngày" dựa vào đó).
"""
import hashlib

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import transaction
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from .bia_chung_tu_views import _deny, _gdv_qs, _manager_branch, _parse_date
from .bia_giao_nhan_views import VE_GDV, _ten
from .models import BiaChungTu, BiaDieuChinhLog

BO_DUOC = ('',) + VE_GDV  # chỉ bỏ được tập đang ở GDV
TOI_DA = 50               # số tập tối đa của 1 GDV trong ngày (chặn gõ nhầm)


class LoiDieuChinh(Exception):
    pass


def _tach_so(so):
    """'7202-2026.0021' → ('7202-2026.', 21); không đúng dạng → (None, None)."""
    dau, cham, duoi = so.rpartition('.')
    return (dau + cham, int(duoi)) if cham and duoi.isdigit() else (None, None)


def _tap_trong_ngay(branch, ngay):
    return list(BiaChungTu.objects.filter(branch=branch, ngay_chung_tu=ngay)
                .select_related('gdv__profile').order_by('tap_so', 'so_ho_so'))


def lap_ke_hoach(branch, ngay, gdv_id, so_dung, bo_ids):
    """Tính số mới, chưa ghi gì. Trả về {rows: [...], doi: [bìa], them: [...], bo: [bìa], chu_ky}."""
    trong_ngay = _tap_trong_ngay(branch, ngay)
    if not trong_ngay:
        raise LoiDieuChinh('Ngày này chưa cấp số. Hãy dùng "Cấp số theo ngày".')
    cua_gdv = [b for b in trong_ngay if b.gdv_id == gdv_id]
    lech = so_dung - len(cua_gdv)
    if lech == 0:
        raise LoiDieuChinh(f'GDV này đang có đúng {so_dung} tập, không có gì để điều chỉnh.')
    bo = [b for b in cua_gdv if b.pk in bo_ids] if lech < 0 else []
    if lech < 0:
        if len(bo) != -lech:
            raise LoiDieuChinh(f'Giảm từ {len(cua_gdv)} còn {so_dung} tập: hãy tích đúng {-lech} tập cần bỏ (đang tích {len(bo)}).')
        ket = [b.so_ho_so for b in bo if b.trang_thai_gn not in BO_DUOC]
        if ket:
            raise LoiDieuChinh(f'Chưa bỏ được {", ".join(ket)}: tập đã hoàn thành, hoặc đang ở KSV/Hậu kiểm '
                               '(cần thu hồi hoặc trả lại GDV trước).')

    moc = bo[0] if bo else (cua_gdv or trong_ngay)[-1]  # bìa làm mốc để chèn sau / lùi về
    dau, so_moc = _tach_so(moc.so_ho_so)
    if dau is None:
        raise LoiDieuChinh(f'Số hồ sơ {moc.so_ho_so} không theo dạng "...năm.NNNN", hãy sửa tay từng bìa.')
    bo_pk = {b.pk for b in bo}
    if bo:
        so_moc = min(_tach_so(b.so_ho_so)[1] or 0 for b in bo)
        if any(_tach_so(b.so_ho_so)[0] != dau for b in bo):
            raise LoiDieuChinh('Các tập cần bỏ không cùng một dãy số, hãy bỏ từng tập.')

    sau = sorted(((n, b) for b in BiaChungTu.objects.filter(branch=branch, so_ho_so__startswith=dau).select_related('gdv__profile')
                  for d, n in [_tach_so(b.so_ho_so)] if d == dau and (n >= so_moc if bo else n > so_moc)),
                 key=lambda x: (x[0], x[1].pk))
    so_moi = {}  # {pk: số mới}
    if lech > 0:
        tiep = so_moc + lech + 1
        for n, b in sau:
            if n >= tiep:
                break
            so_moi[b.pk], tiep = f'{dau}{tiep:04d}', tiep + 1
    else:
        tiep, truoc = so_moc, so_moc - 1
        for n, b in sau:
            if n > truoc + 1:
                break
            truoc = n
            if b.pk not in bo_pk:
                so_moi[b.pk], tiep = f'{dau}{tiep:04d}', tiep + 1

    # Đánh lại Tập 1..N của cả ngày, tập mới chèn ngay sau bìa mốc
    thu_tu = []
    for b in trong_ngay:
        if b.pk not in bo_pk:
            thu_tu.append(b)
        if lech > 0 and b.pk == moc.pk:
            thu_tu += [f'{dau}{so_moc + i:04d}' for i in range(1, lech + 1)]
    tong = len(thu_tu)
    doi = {b.pk: b for _, b in sau if so_moi.get(b.pk, b.so_ho_so) != b.so_ho_so}
    for b in doi.values():
        b.tap_moi, b.tong_moi = b.tap_so, b.tong_tap
    them = []
    for i, x in enumerate(thu_tu, 1):
        if isinstance(x, str):
            them.append({'so': x, 'tap': i, 'tong': tong})
        else:
            b = doi.setdefault(x.pk, x)
            b.tap_moi, b.tong_moi = i, tong
    for b in doi.values():
        b.so_moi = so_moi.get(b.pk, b.so_ho_so)
    rows = sorted([{'loai': 'doi', 'bia': b, 'so': b.so_moi} for b in doi.values()]
                  + [{'loai': 'them', 'so': t['so'], **t} for t in them]
                  + [{'loai': 'bo', 'bia': b, 'so': b.so_ho_so} for b in bo], key=lambda r: (r['so'], r['loai']))
    chu_ky = hashlib.sha1(repr([(r['loai'], r['so']) + ((r['bia'].pk, r['bia'].so_ho_so, r['bia'].trang_thai_gn,
                                                          bool(r['bia'].ngay_in)) if 'bia' in r else ())
                                for r in rows]).encode()).hexdigest()
    return {'rows': rows, 'doi': list(doi.values()), 'them': them, 'bo': bo, 'cua_gdv': cua_gdv, 'chu_ky': chu_ky}


def ap_dung(kh, branch, ngay, gdv, so_dung, ly_do, nguoi):
    """Ghi kế hoạch vào CSDL (gọi trong transaction)."""
    chi_tiet = {
        'doi': [[_ten(b.gdv), f'{b.ngay_chung_tu:%d/%m/%Y}', b.so_ho_so, b.so_moi] for b in kh['doi'] if b.so_moi != b.so_ho_so],
        'them': [t['so'] for t in kh['them']],
        'bo': [{'so': b.so_ho_so, 'tap': f'{b.tap_so}/{b.tong_tap}', 'lich_su': [
            f'{timezone.localtime(lg.thoi_diem):%H:%M %d/%m/%Y} — {lg.hanh_dong} · {_ten(lg.nguoi_thuc_hien)}'
            + (f' → {_ten(lg.nguoi_nhan)}' if lg.nguoi_nhan else '') + (f' — {lg.ghi_chu}' if lg.ghi_chu else '')
            for lg in b.lich_su_gn.select_related('nguoi_thuc_hien__profile', 'nguoi_nhan__profile')]} for b in kh['bo']],
    }
    BiaChungTu.objects.filter(pk__in=[b.pk for b in kh['bo']]).delete()
    # Số hồ sơ là duy nhất trong đơn vị → chuyển qua số tạm rồi mới gán số mới
    doi_so = [b for b in kh['doi'] if b.so_moi != b.so_ho_so]
    for b in doi_so:
        if b.ngay_in:  # số trên bìa giấy = số lúc in gần nhất
            tren_giay = b.so_cu or b.so_ho_so
            b.so_cu = '' if tren_giay == b.so_moi else tren_giay
        b.so_ho_so = f'~{b.pk}'
    BiaChungTu.objects.bulk_update(doi_so, ['so_ho_so'], batch_size=200)
    for b in kh['doi']:
        b.so_ho_so, b.tap_so, b.tong_tap = b.so_moi, b.tap_moi, b.tong_moi
        b.can_in_lai = b.can_in_lai or bool(b.ngay_in)
    BiaChungTu.objects.bulk_update(kh['doi'], ['so_ho_so', 'tap_so', 'tong_tap', 'so_cu', 'can_in_lai'], batch_size=200)
    mau = kh['cua_gdv'][-1] if kh['cua_gdv'] else None
    khong_theo_doi = bool(kh['cua_gdv']) and all(b.trang_thai_gn == '' for b in kh['cua_gdv'])
    for t in kh['them']:
        BiaChungTu.objects.create(
            branch=branch, so_ho_so=t['so'], ngay_chung_tu=ngay, tap_so=t['tap'], tong_tap=t['tong'], gdv=gdv,
            user_ipcas=mau.user_ipcas if mau else gdv.profile.ipcas_user.strip(), nguoi_lap=nguoi, can_in_lai=True,
            trang_thai_gn='' if khong_theo_doi else 'gdv_giu',
        )
    BiaDieuChinhLog.objects.create(branch=branch, ngay_chung_tu=ngay, gdv=gdv, tu_so_tap=len(kh['cua_gdv']),
                                   den_so_tap=so_dung, ly_do=ly_do, nguoi_thuc_hien=nguoi, chi_tiet=chi_tiet)


@login_required
@require_http_methods(['GET', 'POST'])
def bia_dieu_chinh(request):
    branch = _manager_branch(request.user)
    if not branch:
        return _deny(request)
    p = request.POST if request.method == 'POST' else request.GET
    ngay = _parse_date(p.get('ngay')) or timezone.localdate()
    trong_ngay = _tap_trong_ngay(branch, ngay)
    dem = {}
    for b in trong_ngay:
        if b.gdv_id:
            dem[b.gdv_id] = dem.get(b.gdv_id, 0) + 1
    ten = {b.gdv_id: _ten(b.gdv) for b in trong_ngay if b.gdv_id}
    ten.update(_gdv_qs(branch).values_list('user_id', 'full_name'))
    gdv_id = int(p['gdv']) if p.get('gdv', '').isdigit() and int(p['gdv']) in ten else None
    ly_do, so_dung = p.get('ly_do', '').strip()[:300], p.get('so_tap', '').strip()
    bo_ids = {int(i) for i in p.getlist('bo') if i.isdigit()}
    kh = None

    if request.method == 'POST':
        gdv = User.objects.filter(pk=gdv_id).select_related('profile').first() if gdv_id else None
        try:
            if not gdv:
                raise LoiDieuChinh('Chưa chọn giao dịch viên.')
            if not so_dung.isdigit() or int(so_dung) > TOI_DA:
                raise LoiDieuChinh(f'Số tập đúng phải là số từ 0 đến {TOI_DA}.')
            if not ly_do:
                raise LoiDieuChinh('Vui lòng nhập lý do điều chỉnh.')
            if gdv_id not in dem and not (gdv.profile.ipcas_user or '').strip():
                raise LoiDieuChinh('GDV chưa khai báo Tài khoản IPCAS (QR cần UserIPCAS).')
            with transaction.atomic():
                kh = lap_ke_hoach(branch, ngay, gdv_id, int(so_dung), bo_ids)
                if request.POST.get('buoc') == 'ap_dung':
                    if request.POST.get('chu_ky') != kh['chu_ky']:
                        messages.warning(request, 'Dữ liệu vừa thay đổi so với lúc xem trước. Hãy kiểm tra lại bảng dưới rồi bấm Áp dụng.')
                    else:
                        ap_dung(kh, branch, ngay, gdv, int(so_dung), ly_do, request.user)
                        messages.success(request, f'Đã điều chỉnh {ten[gdv_id]} ngày {ngay:%d/%m/%Y}: {dem.get(gdv_id, 0)} → {so_dung} tập. '
                                                  'Dưới đây là các bìa cần in; tích chọn rồi bấm In bìa đã chọn.')
                        return redirect(f"{reverse('bia_chung_tu_list')}?trang_thai=can_in_lai")
        except LoiDieuChinh as e:
            messages.error(request, str(e))

    return render(request, 'templates_app/bia_chung_tu/dieu_chinh.html', {
        'ngay': ngay, 'gdv_id': gdv_id, 'so_tap': so_dung or dem.get(gdv_id, 0), 'ly_do': ly_do, 'bo_ids': bo_ids, 'kh': kh,
        'co_bia': bool(trong_ngay),
        'gdv_choices': [(uid, t, dem.get(uid, 0)) for uid, t in sorted(ten.items(), key=lambda x: (x[0] not in dem, x[1]))],
        'cua_gdv': [(b, b.trang_thai_gn in BO_DUOC) for b in trong_ngay if gdv_id and b.gdv_id == gdv_id],
        'so_doi': sum(b.so_moi != b.so_ho_so for b in kh['doi']) if kh else 0,
        'so_in_lai': sum(bool(b.ngay_in) for b in kh['doi']) if kh else 0,
        'so_xong': sum(b.trang_thai_gn == 'hoan_thanh' and bool(b.ngay_in) for b in kh['doi']) if kh else 0,
        'lich_su': BiaDieuChinhLog.objects.filter(branch=branch).select_related('gdv__profile', 'nguoi_thuc_hien__profile')[:20],
    })
