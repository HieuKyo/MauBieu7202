"""
Báo cáo tháng: khai báo 7 mẫu và bảng Hộ kinh doanh (ô nào lấy số liệu nào, nguồn ở đâu) và điền vào file Excel mẫu.

Số liệu một kỳ: d = {'thang': {mã: số tháng này}, 'truoc': {mã: lũy kế năm đến hết tháng trước}, 'truoc_quy': {mã: như trên, theo quý},
'nguon': {mã: nguồn người dùng sửa}, 'khac': [báo cáo tự thêm]}. Một số hạng của ô: 'ma' (tháng này), 'lk:ma' (lũy kế năm), 'q:ma' (lũy kế quý).
"""
import io
import os
import re
from copy import copy
from datetime import timedelta

from openpyxl import load_workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.comments import Comment
from openpyxl.utils import get_column_letter, range_boundaries

THU_MUC = os.path.join(os.path.dirname(__file__), 'export_templates', 'bao_cao_thang')

# mã: (tên tab, tên file xuất, vùng hiện trên trang). Tên file None: chỉ hiện trên trang, không xuất Excel
CAC_MAU = {
    'm2002': ('Mẫu 20.02', '7202GUIDUC_Mau 20.02-Bao cao thanh toan khong dung tien mat T{t} {nam}.xlsx', 'A1:F48'),
    'm2001': ('Mẫu 20.01', '7202GUIMYLINH_MAU 20.01 T{t} {nam}.xlsx', 'A1:D29'),
    'the': ('Nghiệp vụ thẻ, Mobile Banking', '7202GUIMYLINH_BAO CAO NGHIEP VU THE, MOBILE BANKING T{t} {nam}.xlsx', 'B1:Q38'),
    'bm02': ('BM02 tồn quỹ ATM', '7202GUIMYLINH_BM02_BAO CAO SO DU BINH QUAN ATM THANG {t} {nam}.xlsx', 'A1:E14'),
    'tktl': ('KH tiết kiệm trả lãi', '7202GUIDUONG_BAO CAO KH TIET KIEM TRA LAI QUA TAI KHOAN TGTT {t} {nam}_GUI DUONG.xlsx', 'A1:I13'),
    'dongmo': ('Đóng mở TGTT', '7202GUIDUONG_MAU BC DONG MO TGTT T{t} {nam}_GUI DUONG.xlsx', 'A2:G31'),
    'spdv': ('Phát triển SPDV', '7202GUIVAN_Bao cao phat trien SPDV THANG {cuoi_lien}.xlsx', 'A1:X16'),
    'hkd': ('Hộ Kinh Doanh', None, 'A1:D10'),
}

# Các trường có sẵn trên Mẫu 20.02, từ dòng 19. Trường khác có phát sinh thì thêm dòng ngay dưới.
TRUONG = ['Trường THCS Giá Rai A', 'Trường THCS Phong Phú', 'Trường Mầm Non Phong Thạnh Tây', 'Trường Mẫu Giáo Phong Phú', 'Trường Mẫu Giáo Tân Hiệp',
          'Trường Mầm Non Tuổi Thơ', 'Trường Mầm Non Họa Mi', 'Trường Mầm Non Hương Sen', 'Trường Mầm Non Sơn Ca 1', 'Trường Mầm Non Phong Thạnh A',
          'Trường Mầm Non Phong Thạnh Đông', 'Trường Mầm Non Sơn Ca 2', 'Trường Mẫu Giáo Thạnh Bình', 'Trường Tiểu Học Phong Phú A',
          'Trường Tiểu Học Giá Rai B', 'Trường Tiểu Học Phong Phú B']
DONG_TRUONG = 19

MSMA02 = 'MSMA02 - TT11_053-TT'
MSHR19 = 'mshr19: chọn Month, chọn báo cáo 1030BaocaoSodu, chọn tháng rồi Make Report'
THU_HO = 'File list_transaction (thu hộ), chỉ tính giao dịch thành công'
TKTL = 'File DP01 và DPDA08, tính như Báo cáo KH Tiết kiệm trả lãi'
HKD = 'File DP01: CUST_TYPE_NAME = Hộ kinh doanh, không tính TK đã đóng'
HKD_KHONG_GD = {'hkd_du_0': 0, 'hkd_du_1': 1, 'hkd_du_50k': 50000, 'hkd_du_100k': 100000}     # số dư coi là không phát sinh giao dịch
CHUA_CO = 'Nhập tay (chưa ghi nguồn, bấm vào ô rồi ghi ở thanh Nguồn phía trên)'
# Mẫu cũ không ghi nguồn của ô → để CHUA_CO, không tự đoán
NGUON = {
    'atm': MSMA02, 'qr_gd': MSMA02, 'ib': MSMA02, 'pos': 'GLCB03 - user 7202POS - tài khoản 421101 đến 421101',
    'kb_thu': 'SPKB → Báo cáo → Tổng hợp theo chi nhánh (số tiền: Báo cáo theo chi nhánh, tìm theo tháng)',
    'kb_chi': 'SPKB → Báo cáo → Tổng hợp theo chi nhánh',
    'dien': THU_HO + ', Mã DV 759. Đối chiếu: Báo cáo thống kê theo chi nhánh đầu mối - Billpayment',
    'dvc': 'Agritax → DVC → Tra cứu giao dịch từ Cổng DVC, mã IPCAS 7202',
    'hoc_phi': THU_HO + ', cộng các trường',
    'tong_kh': TKTL, 'kh_tiet_kiem': TKTL, 'kh_dinh_ky': TKTL, 'kh_co_tt': TKTL, 'kh_qua_tk': TKTL, 'kh_dinh_ky_qua_tk': TKTL,
    'kh_15_tuoi': 'File DP01: khách hàng cá nhân có TK thanh toán đang hoạt động (đối chiếu msit62 - YC2660_01-KHCN)',
    'tk_to_chuc': 'File DP01: TK thanh toán của tổ chức đang hoạt động',
    'tk_ca_nhan': 'File msit62 - YC2660_01-KHCN, cột Số tài khoản - Hoạt động', 'kh_tin_dung': 'MSHR19 - 1000_LNDPCUST',
    'mo_ca_nhan': 'File DPDA19 OPEN: TK cá nhân, gồm cả cá nhân nước ngoài', 'mo_to_chuc': 'File DPDA19 OPEN: TK tổ chức, hộ kinh doanh',
    'mo_hssv': 'File DPDA19 OPEN đối chiếu file CSP: thẻ miễn phí, chủ thẻ dưới 18 tuổi',
    'dong_tc_td': 'File DPDA19 CLOSE: TK tổ chức, teller 7202DP', 'dong_tc_tq': 'File DPDA19 CLOSE: TK tổ chức, teller GRA...',
    'dong_cn_td': 'File DPDA19 CLOSE: TK cá nhân, teller 7202DP', 'dong_cn_tq': 'File DPDA19 CLOSE: TK cá nhân, teller GRA...',
    'dong_duoi_3t': 'File DPDA19 CLOSE: so ngày mở với ngày đóng. Có phát sinh thì điền danh sách khách hàng trên file Excel',
    'the_nd': 'File THE CSP: số thẻ có CDATE trong tháng', 'the_qt': 'File visa: số thẻ phát hành trong tháng',
    'the_so_du': MSHR19, 'emobile': 'File E (E-Mobile Banking đăng ký trong tháng)', 'sms': 'File SMS (SMS Banking đăng ký trong tháng)',
    'nhac_no': 'File SMS LOAN (nhắc nợ vay đăng ký trong tháng)',
    'loa_sl': 'File OAB-ThongKeDoanhSoLoa: số TK Agribank có loa (loa trùng TK chỉ tính một)',
    'loa': 'File OAB-ThongKeDoanhSoLoa: cộng Số lượng giao dịch, Doanh số',
    'hkd_tk': HKD, 'hkd_so_du': HKD + ', cộng CURRENT_BALANCE', 'hkd_bq': HKD + '. Tổng số dư chia tổng số tài khoản',
    'hkd_du_0': HKD + ', CURRENT_BALANCE = 0', 'hkd_du_1': HKD + ', CURRENT_BALANCE = 1',
    'hkd_du_50k': HKD + ', CURRENT_BALANCE = 50,000', 'hkd_du_100k': HKD + ', CURRENT_BALANCE = 100,000',
    'bq_7202ATM04': 'Báo cáo Tồn quỹ ATM đã lưu ở Kỳ báo cáo', 'bq_7202ATM05': 'Báo cáo Tồn quỹ ATM đã lưu ở Kỳ báo cáo',
    'bq_7202ATM06': 'Báo cáo Tồn quỹ ATM đã lưu ở Kỳ báo cáo',
    'qr_nam_truoc': 'Lũy kế điểm QR đến hết năm trước, tự chuyển khi sang năm',
}
# Số ít đổi: kỳ mới lấy lại số kỳ trước, sửa khi có thay đổi
GIU = {'qr_nam_truoc', 'don_vi_luong', 'don_vi_luong_nn', 'don_vi_luong_dn', 'may_atm', 'may_pos', 'truong_tiep_can', 'truong_tk', 'truong_ps',
       'the_ke_hoach', 'mb_ke_hoach', 'pos_ghi_chu', 'dvcnt_lk', 'the_97040526_lk', *(f'luong_ns_{i}' for i in (1, 2, 3)),
       *(f'kh_{a}_{b}' for a in ('dn', 'hkd') for b in ('sl', 'sms', 'em', 'ib'))}
CHU = {'pos_ghi_chu', 'ly_do_1', 'ly_do_2', 'dong_duoi_3t'}     # ô chữ, còn lại là số

# Mẫu 20.01: đối chiếu số khách hàng, tài khoản cá nhân giữa các nguồn. Mã dc_... chỉ để đối chiếu, không có trên mẫu
DOI_CHIEU = [{'ten': 'KH từ 15 tuổi có tài khoản (số trên mẫu, từ DP01)', 'hang': ['kh_15_tuoi'], 'moc': ['dc_yc_kh']},
             {'ten': 'TK thanh toán cá nhân (số trên mẫu)', 'hang': ['tk_ca_nhan'], 'moc': ['dc_yc_tk']},
             {'ten': 'TK thanh toán cá nhân (đếm từ DP01)', 'hang': ['dc_dp_tk'], 'moc': ['dc_yc_tk']}]
MA_DOI_CHIEU = {'dc_yc_tk', 'dc_yc_kh', 'dc_dp_tk', 'dc_yc_tk_khd', 'dc_dp_so_dep', 'dc_dp_tk_plus'}     # 3 mã sau dùng cho Báo cáo tổng kết năm
LECH_CANH_BAO = 2   # %. Hai nguồn tính khác nhau một ít (tháng 11/2026 lệch 1,7%), lệch hơn mức này mới cảnh báo

# Cần kiểm tra trước khi xuất: chỉ tiêu tăng giảm so với kỳ trước quá LECH_KY % và ít nhất LECH_KY_TU đơn vị (số nhỏ thì bỏ qua)
LECH_KY, LECH_KY_TU = 50, 10
# Tên các mã có lũy kế nhưng không đứng riêng một dòng trong SO_SANH
TEN_LE = {'sms': 'Đăng ký SMS Banking', 'dong_tc_td': 'TK tổ chức đóng, teller 7202DP', 'dong_tc_tq': 'TK tổ chức đóng tại quầy',
          'dong_cn_td': 'TK cá nhân đóng, teller 7202DP', 'dong_cn_tq': 'TK cá nhân đóng tại quầy'}
BIEU_DO = [('Thẻ nội địa phát hành trong tháng', 'the_nd'), ('Thẻ quốc tế phát hành trong tháng', 'the_qt'), ('Đăng ký Mobile Banking trong tháng', 'emobile', 'sms'),
           ('Tổng điểm chấp nhận QRCode', 'qr_nam_truoc', 'lk:qr_moi'), ('Tài khoản hộ kinh doanh', 'hkd_tk'),
           ('TK hộ kinh doanh không phát sinh giao dịch', *HKD_KHONG_GD)]


def nhap(ma):
    return {'sua': True, 'hang': [ma]}


def tong(*hang):
    return {'sua': False, 'hang': list(hang)}


def truong_them(d):
    """Trường có số liệu nhưng chưa có dòng trên Mẫu 20.02."""
    ten = {k.split(':')[1] for nhom in ('thang', 'truoc') for k, v in d[nhom].items() if k.startswith('truong:') and v}
    return sorted(ten - set(TRUONG))


def o_cua_mau(ma, d):
    """{địa chỉ ô: nhap(...) | tong(...)} của một mẫu."""
    o = {}
    if ma == 'm2002':
        truong = TRUONG + truong_them(d)
        them = len(truong) - len(TRUONG)
        dong = {12: 'atm', 13: 'pos', 14: 'qr_gd', 15: 'ib', **{DONG_TRUONG + i: f'truong:{t}:' for i, t in enumerate(truong)},
                **{r + them: k for r, k in {36: 'kb_thu', 37: 'kb_chi', 38: 'luong_huu', 39: 'an_sinh', 40: 'dien', 41: 'nuoc',
                                            42: 've_sinh', 43: 'dvc', 44: 'nganh_khac'}.items()}}
        for r, k in dong.items():
            k = k if k.endswith(':') else k + '_'
            o.update({f'C{r}': nhap(k + 'mon'), f'D{r}': nhap(k + 'tien'), f'E{r}': nhap(f'lk:{k}mon'), f'F{r}': nhap(f'lk:{k}tien')})
    elif ma == 'm2001':
        o = {'D11': nhap('kh_15_tuoi'), 'D12': tong('kh_tiet_kiem'), 'D13': nhap('kh_tin_dung'), 'D15': nhap('tk_to_chuc'), 'D16': nhap('tk_ca_nhan'),
             'D18': tong('the_nd_hl'), 'D19': tong('the_qt_hl'), 'D20': nhap('may_atm'), 'D21': tong('may_pos'), 'D22': tong('qr_nam_truoc', 'lk:qr_moi'),
             'D23': tong('don_vi_luong'), 'D24': nhap('don_vi_luong_nn'), 'D25': nhap('don_vi_luong_dn')}
    elif ma == 'the':
        o = {'B13': nhap('the_ke_hoach'), 'C13': nhap('the_nd'), 'D13': nhap('q:the_nd'), 'E13': nhap('lk:the_nd'), 'F13': nhap('the_phan_tram'),
             'H13': nhap('the_nd_tong'), 'I13': nhap('the_so_du'), 'J13': nhap('the_lap_nghiep'), 'L13': nhap('the_qt'), 'N13': nhap('q:the_qt'),
             'P13': nhap('lk:the_qt'), 'Q13': nhap('the_qt_tong'), 'H15': nhap('the_nd_hl'), 'Q15': nhap('the_qt_hl'),
             'B21': nhap('luong_moi'), 'C21': nhap('q:luong_moi'), 'D21': nhap('lk:luong_moi'), 'E21': nhap('don_vi_luong'), 'F21': nhap('the_luong'),
             'H21': nhap('mb_ke_hoach'), 'I21': tong('emobile', 'sms'), 'J21': tong('q:emobile', 'q:sms'), 'K21': nhap('q:emobile'),
             'L21': tong('lk:emobile', 'lk:sms'), 'M21': nhap('lk:emobile'), 'N21': nhap('mb_phan_tram'), 'O21': nhap('mb_tong'), 'P21': nhap('emobile_tong'),
             'H23': nhap('luong_ns_1'), 'H24': nhap('luong_ns_2'), 'H25': nhap('luong_ns_3'),
             'K27': nhap('nhac_no'), 'L27': nhap('q:nhac_no'), 'M27': nhap('lk:nhac_no'), 'N27': nhap('nhac_no_tong'),
             **{f'{c}{r}': nhap(f'kh_{a}_{b}') for r, a in ((30, 'dn'), (31, 'hkd')) for c, b in zip('EFHI', ('sl', 'sms', 'em', 'ib'))},
             'B34': nhap('pos_ghi_chu'), 'F35': tong('pos_mon'), 'H35': tong('pos_tien'), 'I35': nhap('posbank_mon'), 'J35': nhap('posbank_tien'),
             'O34': nhap('dvcnt'), 'P34': nhap('dvcnt_lk'), 'O35': nhap('the_97040526'), 'P35': nhap('the_97040526_lk')}
    elif ma == 'bm02':
        may = ('bq_7202ATM04', 'bq_7202ATM06', 'bq_7202ATM05')
        o = {**{f'E{r}': nhap(m) for r, m in enumerate(may, 9)}, 'E12': tong(*may)}
    elif ma == 'tktl':
        o = {f'{c}9': nhap(k) for c, k in zip('DEFGHI', ('tong_kh', 'kh_tiet_kiem', 'kh_dinh_ky', 'kh_co_tt', 'kh_qua_tk', 'kh_dinh_ky_qua_tk'))}
    elif ma == 'dongmo':
        tc, cn = ('dong_tc_td', 'dong_tc_tq'), ('dong_cn_td', 'dong_cn_tq')
        lk = lambda *ks: [f'lk:{k}' for k in ks]
        o = {'D10': nhap('mo_ca_nhan'), 'E10': nhap('lk:mo_ca_nhan'), 'D11': nhap('mo_hssv'), 'E11': nhap('lk:mo_hssv'),
             'D12': nhap('mo_to_chuc'), 'E12': nhap('lk:mo_to_chuc'), 'D13': tong('mo_ca_nhan', 'mo_to_chuc'), 'E13': tong(*lk('mo_ca_nhan', 'mo_to_chuc')),
             'D18': nhap(tc[0]), 'E18': nhap(tc[1]), 'F18': tong(*tc), 'G18': tong(*lk(*tc)),
             'D19': nhap(cn[0]), 'E19': nhap(cn[1]), 'F19': tong(*cn), 'G19': tong(*lk(*cn)),
             'D20': tong(tc[0], cn[0]), 'E20': tong(tc[1], cn[1]), 'F20': tong(*tc, *cn), 'G20': tong(*lk(*tc, *cn)),
             'B23': nhap('ly_do_1'), 'B24': nhap('ly_do_2'), 'B25': nhap('dong_duoi_3t')}
    elif ma == 'spdv':
        cot = {'C': nhap('qr_nam_truoc'), 'D': nhap('qr_moi'), 'E': nhap('lk:qr_moi'), 'F': tong('qr_nam_truoc', 'lk:qr_moi'), 'G': nhap('qr_so_du'),
               'H': nhap('thu_ho_mon'), 'I': nhap('lk:thu_ho_mon'), 'J': nhap('truong_tiep_can'), 'K': nhap('truong_tk'), 'L': nhap('truong_ps'),
               'M': nhap('hoc_phi_mon'), 'N': nhap('hoc_phi_tien'), 'O': nhap('lk:hoc_phi_mon'), 'P': nhap('lk:hoc_phi_tien'),
               'Q': nhap('loa_sl'), 'R': nhap('loa_mon'), 'S': nhap('loa_tien'), 'T': nhap('lk:loa_mon'), 'U': nhap('lk:loa_tien'), 'V': nhap('loa_so_du'),
               'W': tong('don_vi_luong'), 'X': nhap('may_pos')}
        o = {f'{c}{r}': s if r == 12 else tong(*s['hang']) for r in (12, 13) for c, s in cot.items()}
    elif ma == 'hkd':
        o = {'D3': nhap('hkd_tk'), 'D4': nhap('hkd_so_du'), 'D5': nhap('hkd_bq'), 'D6': tong(*HKD_KHONG_GD),
             **{f'D{r}': nhap(k) for r, k in enumerate(HKD_KHONG_GD, 7)}}
    return o


def tat_ca_ma():
    """Mọi mã số liệu hợp lệ (trừ các trường thêm ngoài mẫu)."""
    rong = {'thang': {}, 'truoc': {}}
    return {h.split(':', 1)[1] if h.startswith(('lk:', 'q:')) else h for ma in CAC_MAU for s in o_cua_mau(ma, rong).values() for h in s['hang']}


def gia_tri(d, hang):
    """Giá trị một số hạng; chưa có số nào → None."""
    for dau, nhom in (('lk:', 'truoc'), ('q:', 'truoc_quy')):
        if hang.startswith(dau):
            ma = hang[len(dau):]
            a, b = d[nhom].get(ma), d['thang'].get(ma)
            return None if a is None and b is None else (a or 0) + (b or 0)
    return d['thang'].get(hang)


def gia_tri_o(d, o):
    ds = [v for v in (gia_tri(d, h) for h in o['hang']) if v is not None]
    return (ds[0] if len(ds) == 1 else sum(ds)) if ds else None


def _mon_tien(ten, ma):
    return [(f'{ten} - số món', f'{ma}mon'), (f'{ten} - số tiền (triệu)', f'{ma}tien')]


# Bảng so sánh với kỳ trước trên trang: (tên chỉ tiêu, số hạng...). Mẫu 20.02 xem so_sanh vì có thêm các trường
SO_SANH = {
    'm2001': [('KH từ 15 tuổi có tài khoản', 'kh_15_tuoi'), ('KH gửi tiết kiệm', 'kh_tiet_kiem'), ('KH quan hệ tín dụng', 'kh_tin_dung'),
              ('TK thanh toán của tổ chức', 'tk_to_chuc'), ('TK thanh toán của cá nhân', 'tk_ca_nhan'), ('Thẻ nội địa đang hoạt động', 'the_nd_hl'),
              ('Thẻ quốc tế đang hoạt động', 'the_qt_hl'), ('Điểm chấp nhận QRCode', 'qr_nam_truoc', 'lk:qr_moi')],
    'the': [('Thẻ nội địa phát hành trong tháng', 'the_nd'), ('Thẻ quốc tế phát hành trong tháng', 'the_qt'), ('Tổng thẻ nội địa đã phát hành', 'the_nd_tong'),
            ('Tổng thẻ quốc tế đã phát hành', 'the_qt_tong'), ('Tổng số dư thẻ (triệu)', 'the_so_du'), ('Đơn vị trả lương mới', 'luong_moi'),
            ('Thẻ trả lương đã phát hành', 'the_luong'), ('Đăng ký Mobile Banking', 'emobile', 'sms'), ('Trong đó E-Mobile Banking', 'emobile'),
            ('Tổng KH Mobile Banking', 'mb_tong'), ('Đăng ký nhắc nợ vay', 'nhac_no'), ('Tổng KH nhắc nợ vay', 'nhac_no_tong'),
            *_mon_tien('POS đơn vị chấp nhận thẻ', 'pos_'), *_mon_tien('POS tại quầy', 'posbank_')],
    'bm02': [('Bình quân ATM04', 'bq_7202ATM04'), ('Bình quân ATM05', 'bq_7202ATM05'), ('Bình quân ATM06', 'bq_7202ATM06'),
             ('Tổng cộng', 'bq_7202ATM04', 'bq_7202ATM05', 'bq_7202ATM06')],
    'tktl': [('Tổng số khách hàng', 'tong_kh'), ('KH gửi tiết kiệm', 'kh_tiet_kiem'), ('KH lãnh lãi định kỳ', 'kh_dinh_ky'),
             ('KH tiết kiệm có TK thanh toán', 'kh_co_tt'), ('KH trả lãi qua tài khoản', 'kh_qua_tk'), ('Trong đó định kỳ qua tài khoản', 'kh_dinh_ky_qua_tk')],
    'dongmo': [('TK cá nhân mở mới', 'mo_ca_nhan'), ('Trong đó học sinh sinh viên', 'mo_hssv'), ('TK tổ chức mở mới', 'mo_to_chuc'),
               ('Tổng TK mở mới', 'mo_ca_nhan', 'mo_to_chuc'), ('TK tổ chức đóng', 'dong_tc_td', 'dong_tc_tq'), ('TK cá nhân đóng', 'dong_cn_td', 'dong_cn_tq'),
               ('Tổng TK đóng', 'dong_tc_td', 'dong_tc_tq', 'dong_cn_td', 'dong_cn_tq')],
    'spdv': [('Điểm đặt QR mới', 'qr_moi'), ('QR - số dư bình quân', 'qr_so_du'), ('Thu hộ - số món', 'thu_ho_mon'), *_mon_tien('Thu học phí', 'hoc_phi_'),
             ('Loa - số lượng', 'loa_sl'), *_mon_tien('Loa', 'loa_'), ('Loa - số dư bình quân', 'loa_so_du')],
    'hkd': [('Tổng số TK hộ kinh doanh', 'hkd_tk'), ('Tổng số dư (đồng)', 'hkd_so_du'), ('Số dư bình quân một TK (đồng)', 'hkd_bq'),
            ('TK không phát sinh giao dịch', *HKD_KHONG_GD)],
}


def so_sanh(ma, d, cu):
    """Các dòng so sánh của một mẫu: [{'ten', 'hang', 'truoc': giá trị ở kỳ đã lưu trước đó}]."""
    ds = SO_SANH.get(ma) or [x for ten, k in [
        ('ATM', 'atm_'), ('POS', 'pos_'), ('QRCode', 'qr_gd_'), ('Internet, MobileBanking', 'ib_'), *((t, f'truong:{t}:') for t in TRUONG + truong_them(d)),
        ('Thu Ngân sách', 'kb_thu_'), ('Chi Ngân sách', 'kb_chi_'), ('Lương hưu, BHXH', 'luong_huu_'), ('An sinh xã hội', 'an_sinh_'), ('Tiền điện', 'dien_'),
        ('Tiền nước', 'nuoc_'), ('Vệ sinh', 've_sinh_'), ('Dịch vụ công', 'dvc_'), ('Ngành khác', 'nganh_khac_')] for x in _mon_tien(ten, k)]
    return [{'ten': ten, 'hang': hang, 'truoc': gia_tri_o(cu, tong(*hang))} for ten, *hang in ds]


def nguon_cua(d, ma):
    """Nguồn của một mã: người dùng đã ghi thì lấy, không thì theo NGUON (bỏ đuôi _mon, _tien)."""
    if d['nguon'].get(ma):
        return d['nguon'][ma]
    if ma.startswith('truong:'):
        return THU_HO + ', theo Mã DV của trường'
    return NGUON.get(ma) or NGUON.get(re.sub(r'_(mon|tien)$', '', ma)) or CHUA_CO


def nguon_o(d, o):
    dong = []
    for h in o['hang']:
        ma = h.split(':', 1)[1] if h.startswith(('lk:', 'q:')) else h
        dau = {'lk:': 'Lũy kế năm = lũy kế đến tháng trước + tháng này. ', 'q:': 'Lũy kế quý = lũy kế quý đến tháng trước + tháng này. '}.get(h[:h.find(':') + 1], '')
        dong.append(dau + nguon_cua(d, ma))
    return '\n+ '.join(dict.fromkeys(dong))


def chu_theo_ky(ky, nguoi_lap='', dien_thoai=''):
    """Các chữ {…} trong file mẫu. Ngày lập: ngày 01 tháng sau."""
    lap = (ky + timedelta(days=32)).replace(day=1)
    cuoi = lap - timedelta(days=1)
    return {'dau': f'{ky:%d/%m/%Y}', 'cuoi': f'{cuoi:%d/%m/%Y}', 'cuoi_lien': f'{cuoi:%d%m%Y}', 'd': f'{cuoi:%d}', 't': f'{ky:%m}', 'nam': str(ky.year),
            'nam_truoc': str(ky.year - 1), 'quy': ('I', 'II', 'III', 'IV')[(ky.month - 1) // 3], 't_ky': f'{lap:%m}', 'n_ky': str(lap.year),
            'nguoi_lap': nguoi_lap, 'dien_thoai': dien_thoai}


def _thay(chu, tu):
    return re.sub(r'\{(\w+)\}', lambda m: tu.get(m.group(1), m.group()), chu)


def _them_dong(ws, sau, so):
    """Chèn `so` dòng dưới dòng `sau`, cùng định dạng (openpyxl không tự dời ô gộp, chiều cao)."""
    cuoi = ws.max_row
    cao = {r: ws.row_dimensions[r].height for r in range(sau, cuoi + 1)}
    gop = [m for m in ws.merged_cells.ranges if m.min_row > sau]
    vung = [(m.min_row, m.min_col, m.max_row, m.max_col) for m in gop]
    for m in gop:
        ws.unmerge_cells(str(m))
    ws.move_range(f'A{sau + 1}:{get_column_letter(ws.max_column)}{cuoi}', rows=so)
    for r1, c1, r2, c2 in vung:
        ws.merge_cells(start_row=r1 + so, start_column=c1, end_row=r2 + so, end_column=c2)
    for r in range(sau + 1, sau + so + 1):
        ws.row_dimensions[r].height = cao[sau]
        for c in range(1, ws.max_column + 1):
            ws.cell(r, c)._style = copy(ws.cell(sau, c)._style)
    for r in range(sau + 1, cuoi + 1):
        ws.row_dimensions[r + so].height = cao[r]
    if ws.print_area:
        ws.print_area = re.sub(r'\d+$', lambda m: str(int(m.group()) + so), ws.print_area.split('!')[-1].replace('$', ''))


def dien_mau(ma, ky, d, nguoi_lap='', dien_thoai='', ghi_nguon=False):
    """Mở file mẫu, điền số liệu. Ô công thức của mẫu giữ nguyên để sửa tay trên Excel vẫn tự cộng."""
    wb = load_workbook(os.path.join(THU_MUC, f'{ma}.xlsx'), rich_text=True)
    ws = wb.active
    if ma == 'm2002' and truong_them(d):
        them = truong_them(d)
        cuoi = DONG_TRUONG + len(TRUONG) - 1
        _them_dong(ws, cuoi, len(them))
        for r, ten in enumerate(them, cuoi + 1):
            ws[f'B{r}'] = ten
    tu = chu_theo_ky(ky, nguoi_lap, dien_thoai)
    for hang in ws.iter_rows():
        for c in hang:
            if isinstance(c.value, CellRichText):
                c.value = CellRichText(*[TextBlock(x.font, _thay(x.text, tu)) if isinstance(x, TextBlock) else _thay(x, tu) for x in c.value])
            elif isinstance(c.value, str) and '{' in c.value:
                c.value = _thay(c.value, tu)
    for dia_chi, o in o_cua_mau(ma, d).items():
        c = ws[dia_chi]
        if not (isinstance(c.value, str) and c.value.startswith('=')):
            c.value = gia_tri_o(d, o)
            if isinstance(c.value, str):
                c.data_type = 's'
        if ghi_nguon:
            c.comment = Comment('Nguồn: ' + nguon_o(d, o), 'MauBieu7202', width=320, height=110)
    return wb


def xuat(ma, ky, d, **them):
    """→ (nội dung file, tên file)"""
    out = io.BytesIO()
    dien_mau(ma, ky, d, **them).save(out)
    return out.getvalue(), _thay(CAC_MAU[ma][1], chu_theo_ky(ky))


def luoi(ma, ky, d, **them):
    """Mẫu dưới dạng bảng cho trang web: {'rong': [% bề rộng cột], 'dong': [[ô]]}."""
    ws = dien_mau(ma, ky, d, **them).active
    c1, r1, c2, r2 = range_boundaries(CAC_MAU[ma][2])
    if ma == 'm2002':
        r2 += len(truong_them(d))
    o = o_cua_mau(ma, d)
    cot = [c for c in range(c1, c2 + 1) if not ws.column_dimensions[get_column_letter(c)].hidden]
    dong_hien = [r for r in range(r1, r2 + 1) if not ws.row_dimensions[r].hidden]
    goc, bi_gop = {}, set()
    for m in ws.merged_cells.ranges:
        goc[m.min_row, m.min_col] = m
        bi_gop |= {(r, c) for r in range(m.min_row, m.max_row + 1) for c in range(m.min_col, m.max_col + 1)} - {(m.min_row, m.min_col)}

    rong = {c: 9.0 for c in cot}
    for dim in ws.column_dimensions.values():
        for c in range(dim.min or 0, (dim.max or 0) + 1):
            if c in rong and dim.width:
                rong[c] = dim.width
    dong = []
    for r in dong_hien:
        hang = []
        for c in cot:
            if (r, c) in bi_gop:
                continue
            x, m = ws.cell(r, c), goc.get((r, c))
            spec = o.get(x.coordinate)
            chu = '' if x.value is None or spec else str(x.value)
            v = x.border
            cuoi_gop = ws.cell(r, m.max_col).border if m else v
            hang.append({
                'chu': '' if chu.startswith('=') else chu, 'spec': spec, 'ma': spec and spec['hang'][0],
                'la_chu': bool(spec) and spec['hang'][0] in CHU,
                'cs': sum(1 for k in cot if c <= k <= m.max_col) if m else 1, 'rs': sum(1 for k in dong_hien if r <= k <= m.max_row) if m else 1,
                'dam': bool(x.font.b), 'nghieng': bool(x.font.i), 'ngang': x.alignment.horizontal if x.alignment.horizontal in ('center', 'right') else '',
                'nen': x.fill.fill_type == 'solid' and x.row > 1, 'vien': bool((v.left.style or cuoi_gop.right.style) and (v.top.style or v.bottom.style))})
        dong.append(hang)
    tong_rong = sum(rong.values())
    return {'rong': [round(rong[c] * 100 / tong_rong, 2) for c in cot], 'dong': dong}
