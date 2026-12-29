"""
Thẻ "Chứng từ chờ xử lý" trên Notes7202, lấy thẳng từ trạng thái giao nhận của bìa chứng từ (không lưu bản sao).
Mỗi thẻ gộp các tập cùng người giao/nhận, cùng trạng thái; chỉ ghi ngày chứng từ, số tập và số hồ sơ,
không có tên khách hàng hay số tiền.
"""
import hashlib
from datetime import date

from django.urls import reverse
from django.utils import timezone

from templates_app.bia_giao_nhan_views import DANG_XU_LY, GDV_CAN_LAM, HANH_DONG, _ten
from templates_app.models import BiaChungTu, BiaGiaoNhanLog

# Hành động làm được ngay trên thẻ: không cần chọn người nhận. (mã, nhãn nút, cần lý do, hỏi lại trước khi làm)
NUT = {
    'cho_ksv_nhan': [('ksv_nhan', 'Đã nhận', False, True), ('ksv_tra', 'Trả lại…', True, False)],
    'ksv_dang_ky': [('ksv_ky', 'Ký xong, trả GDV', False, True), ('ksv_tra', 'Trả lại…', True, False)],
    'cho_hk_nhan': [('hk_nhan', 'Đã nhận', False, True), ('hk_hoan_thanh', 'Hoàn thành', False, True), ('hk_tra', 'Trả sửa…', True, False)],
    'hk_da_nhan': [('hk_hoan_thanh', 'Hoàn thành', False, True), ('hk_tra', 'Trả sửa…', True, False)],
}
LAM_TREN_THE = {ma for ds in NUT.values() for ma, *_ in ds}
CHO_NHAN = ('cho_ksv_nhan', 'cho_hk_nhan')      # chưa bấm "Đã nhận": nhắc mỗi tiếng trong giờ làm việc
KSV_TRA = HANH_DONG['ksv_tra'][5]
SO_NGAY_HIEN = 8


def _ngay(bias):
    """"26/12, 27/12 (2 tập), 28/12": ngày chứng từ tăng dần, ngày có nhiều tập ghi số tập."""
    dem = {}
    for b in bias:
        dem[b.ngay_chung_tu] = dem.get(b.ngay_chung_tu, 0) + 1
    nam = date.today().year
    chu = [d.strftime('%d/%m' if d.year == nam else '%d/%m/%Y') + (f' ({n} tập)' if n > 1 else '') for d, n in sorted(dem.items())]
    if len(chu) > SO_NGAY_HIEN:
        chu = chu[:SO_NGAY_HIEN] + [f'… (cả thảy {len(bias)} tập)']
    return ', '.join(chu)


def _gio(t):
    return timezone.localtime(t).strftime('%Y-%m-%d %H:%M') if t else ''


def _lan_cuoi(bias):
    """Lần giao/nhận gần nhất của từng tập."""
    cuoi = {}
    for lg in (BiaGiaoNhanLog.objects.filter(bia__in=bias).select_related('nguoi_thuc_hien__profile')
               .order_by('thoi_diem', 'id')):
        cuoi[lg.bia_id] = lg
    return cuoi


def _cua(user):
    nhan = BiaChungTu.objects.filter(nguoi_xu_ly=user, trang_thai_gn__in=DANG_XU_LY)
    giu = BiaChungTu.objects.filter(gdv=user, trang_thai_gn__in=GDV_CAN_LAM + ('gdv_giu',))
    return nhan, giu


def phien_ban(user):
    """Đổi khi có tập nào của user đổi trạng thái: ứng dụng chỉ nhận lại danh sách thẻ khi đó."""
    nhan, giu = _cua(user)
    h = hashlib.md5()
    for qs in (nhan, giu):
        for pk, tt, luc in qs.order_by('pk').values_list('pk', 'trang_thai_gn', 'updated_at'):
            h.update(f'{pk}:{tt}:{luc.timestamp()};'.encode())
    return h.hexdigest()[:16]


def the_cua(user):
    nhan, giu = _cua(user)
    nhan = list(nhan.select_related('gdv__profile'))
    giu = list(giu)
    cuoi = _lan_cuoi(nhan + giu)
    nhom = {}

    for b in nhan:
        nhom.setdefault(('nhan', b.trang_thai_gn, b.gdv_id), []).append(b)
    for b in giu:
        lg = cuoi.get(b.pk)
        if b.trang_thai_gn == 'gdv_giu' and not (lg and lg.hanh_dong.startswith(KSV_TRA) and lg.den_trang_thai == 'gdv_giu'):
            continue        # đang giữ bình thường (chưa giao), không phải KSV trả lại
        nhom.setdefault(('giu', b.trang_thai_gn, lg.nguoi_thuc_hien_id if lg else 0), []).append(b)

    the = []
    url = reverse('bia_chung_tu_giao_nhan')
    for (phia, tt, ai), ds in nhom.items():
        ds.sort(key=lambda b: (b.ngay_chung_tu, b.so_ho_so))
        lan = [cuoi[b.pk] for b in ds if b.pk in cuoi]
        ten_ai = _ten(lan[-1].nguoi_thuc_hien) if lan else ''
        ngay = _ngay(ds)
        ly_do = []
        if phia == 'nhan':
            gdv = _ten(ds[0].gdv)
            tieu_de = {
                'cho_ksv_nhan': f'{gdv} giao chứng từ ngày {ngay}',
                'ksv_dang_ky': f'Chứng từ ngày {ngay} của {gdv}',
                'cho_hk_nhan': f'{gdv} giao Hậu kiểm chứng từ ngày {ngay}',
                'hk_da_nhan': f'Chứng từ ngày {ngay} của {gdv}',
            }[tt]
            trang_thai = {'cho_ksv_nhan': 'Chờ bạn nhận', 'ksv_dang_ky': 'Bạn đang ký',
                          'cho_hk_nhan': 'Chờ bạn nhận', 'hk_da_nhan': 'Bạn đang kiểm tra'}[tt]
        else:
            tieu_de = {
                'cho_gd_ky': f'{ten_ai or "KSV"} đã ký chứng từ ngày {ngay}',
                'hk_tra_sua': f'{ten_ai or "Hậu kiểm"} trả sửa chứng từ ngày {ngay}',
                'gdv_giu': f'{ten_ai or "KSV"} trả lại chứng từ ngày {ngay}',
            }[tt]
            trang_thai = {'cho_gd_ky': 'Đem Giám đốc ký rồi giao Hậu kiểm', 'hk_tra_sua': 'Sửa xong giao lại',
                          'gdv_giu': 'Sửa xong giao lại KSV'}[tt]
            theo_ly_do = {}     # cùng một lý do thì ghi một lần, kèm các ngày (nếu không phải cả thẻ)
            for b in ds:
                lg = cuoi.get(b.pk)
                if tt != 'cho_gd_ky' and lg and lg.ghi_chu:
                    theo_ly_do.setdefault(lg.ghi_chu, []).append(b)
            for chu, cac in theo_ly_do.items():
                ly_do.append(chu if len(cac) == len(ds) else f'{chu} (ngày {_ngay(cac)})')
        # Lúc tập vào trạng thái này: tập vào sớm nhất để nhắc, muộn nhất để báo "vừa có thêm"
        luc = [lg.thoi_diem for lg in lan if lg.den_trang_thai == tt] or [b.updated_at for b in ds]
        the.append({
            'key': f'{phia}:{tt}:{ai}', 'title': tieu_de, 'status': tt, 'status_text': trang_thai,
            'ids': [b.pk for b in ds], 'so_ho_so': [b.so_ho_so for b in ds], 'reasons': ly_do,
            'since': _gio(min(luc)), 'latest': _gio(max(luc)), 'remind': tt in CHO_NHAN, 'url': url,
            'actions': [{'code': ma, 'label': nhan_nut, 'reason': ly, 'confirm': hoi} for ma, nhan_nut, ly, hoi in NUT.get(tt, [])]
            if phia == 'nhan' else [],
        })
    the.sort(key=lambda t: (t['key'].startswith('giu'), t['since']))
    return the
