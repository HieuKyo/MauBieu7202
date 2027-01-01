"""
Báo cáo tháng: đọc các file số liệu → {mã: số}. Chỉ lấy số tổng hợp, không lưu file, không giữ thông tin khách hàng.
"""
import re

import pandas as pd

from .bao_cao_thang_mau import TRUONG
from .hdv_so_sanh import FileLoi, _doc_file as _doc_dp01
from .models import BaoCaoKy
from .report_dong_mo_tk_views import _LOAI_CA_NHAN, _LOAI_TO_CHUC
from .report_thu_ho_views import (THU_HO_DIEN_LUC_MA_DV, THU_HO_HOC_PHI_HEADER_ROW, THU_HO_HOC_PHI_MA_DV_TRUONG, _chi_thanh_cong,
                                  _thu_ho_normalize_ma_dv)
from .report_tiet_kiem_tra_lai_views import _DP01_COLS, _DPDA08_COLS, tinh_chi_tieu
from .report_views import _read_excel_nhanh, _read_excel_safe

CAC_FILE = [('dp01', 'DP01 (csv, zip, Excel)'), ('dpda08', 'DPDA08 601'), ('mo', 'DPDA19 OPEN'), ('dong', 'DPDA19 CLOSE'), ('csp', 'THE CSP'),
            ('visa', 'Visa'), ('emobile', 'E (E-Mobile)'), ('sms', 'SMS'), ('sms_loan', 'SMS LOAN'), ('loa', 'OAB Thống kê doanh số loa'),
            ('thu_ho', 'list_transaction (thu hộ)')]
TEN_FILE = dict(CAC_FILE)


def _trieu(v):
    return int(round(float(v) / 1e6))


def _bang(tep, ma, cot, **kw):
    """Đọc file Excel, kiểm tra đủ cột."""
    try:
        df = _read_excel_nhanh(tep, dtype=object, **kw)
    except Exception:
        raise FileLoi(f'{TEN_FILE[ma]}: không đọc được file.')
    df.columns = [str(c).strip() for c in df.columns]
    thieu = [c for c in cot if c not in df.columns]
    if thieu:
        raise FileLoi(f'{TEN_FILE[ma]}: file không đúng, thiếu cột {", ".join(thieu)}.')
    return df


def _ngay(s):
    return pd.to_datetime(s, dayfirst=True, errors='coerce')


def _ngoai_thang(ngay, ky, ma):
    n = int((ngay.notna() & ((ngay.dt.year != ky.year) | (ngay.dt.month != ky.month))).sum())
    return [f'{TEN_FILE[ma]}: {n} dòng có ngày ngoài tháng {ky:%m/%Y}, kiểm tra có chọn nhầm file không.'] if n else []


def _tk(s):
    """Số tài khoản so được giữa các file: bỏ đuôi .0 và số 0 ở đầu."""
    return s.astype(str).str.replace(r'\.0$', '', regex=True).str.replace(r'\D', '', regex=True).str.lstrip('0')


def doc_tiet_kiem(tep, ky):
    if not ('dp01' in tep and 'dpda08' in tep):
        raise FileLoi('DP01 và DPDA08: cần chọn cả hai file.')
    dp01, _ = _doc_dp01(tep['dp01'])
    if any(c not in dp01.columns for c in _DP01_COLS):
        raise FileLoi('DP01: file không đúng, thiếu cột.')
    try:
        dpda08 = _read_excel_safe(tep['dpda08'], usecols=_DPDA08_COLS)
    except Exception:
        raise FileLoi('DPDA08 601: file không đúng, không đọc được hoặc thiếu cột.')
    r = tinh_chi_tieu(dp01, dpda08, lambda *a: None)['result']
    return {'tong_kh': r['tong_kh'], 'kh_tiet_kiem': r['so_kh_tiet_kiem'], 'kh_dinh_ky': r['so_kh_lanh_lai_dinh_ky'], 'kh_co_tt': r['so_kh_tietkiem_co_tt'],
            'kh_qua_tk': r['so_kh_tra_lai_qua_tk'], 'kh_dinh_ky_qua_tk': r['so_kh_dinh_ky_qua_tk'],
            'kh_15_tuoi': r['so_kh_15_tuoi_hoatdong'], 'tk_to_chuc': r['so_tk_tt_to_chuc_hoatdong']}, []


def doc_mo(tep, ky):
    df = _bang(tep['mo'], 'mo', ['idxacno', 'locdpnm', 'opndt'])
    loai = df.locdpnm.astype(str).str.strip()
    cn, tc = loai.isin(_LOAI_CA_NHAN), loai.isin(_LOAI_TO_CHUC)
    kq, nhac = {'mo_ca_nhan': int(cn.sum()), 'mo_to_chuc': int(tc.sum())}, _ngoai_thang(_ngay(df.opndt), ky, 'mo')
    if (~cn & ~tc).any():
        nhac.append(f'DPDA19 OPEN: {int((~cn & ~tc).sum())} TK chưa xếp được vào cá nhân/tổ chức ({", ".join(sorted(set(loai[~cn & ~tc])))}).')
    if 'csp' in tep:
        tep['csp'].seek(0)
        the = _bang(tep['csp'], 'csp', ['ACCOUNT', 'ISSUE_TYPE', 'HASFEE_DES', 'CUSTBIRTHDATE'])
        chuan = lambda c: the[c].astype(str).str.normalize('NFC').str.strip().str.upper()
        tuoi_18 = pd.Timestamp.today().normalize() - pd.DateOffset(years=18)
        hs = the[(chuan('ISSUE_TYPE') == 'CSP_NEW') & (chuan('HASFEE_DES') == 'MIỄN PHÍ PHT') & (_ngay(the.CUSTBIRTHDATE) > tuoi_18)]
        kq['mo_hssv'] = int(_tk(df.idxacno).isin(set(_tk(hs.ACCOUNT))).sum())
    else:
        nhac.append('Chưa chọn file THE CSP nên không tính được số học sinh sinh viên.')
    return kq, nhac


def doc_dong(tep, ky):
    df = _bang(tep['dong'], 'dong', ['locdpnm', 'tellernm', 'opndt', 'clsdt'])
    loai, teller = df.locdpnm.astype(str).str.strip(), df.tellernm.astype(str).str.strip().str.upper()
    kq = {f'dong_{n}_{c}': int((loai.isin(ds) & dk).sum()) for n, ds in (('cn', _LOAI_CA_NHAN), ('tc', _LOAI_TO_CHUC))
          for c, dk in (('td', teller == '7202DP'), ('tq', teller.str.startswith('GRA')))}
    mo, dong = _ngay(df.opndt), _ngay(df.clsdt)
    duoi_3t = int((dong < mo + pd.DateOffset(months=3)).sum())
    kq['dong_duoi_3t'] = '4. Danh sách tài khoản đóng hoạt động dưới 3 tháng: ' + (f'{duoi_3t} tài khoản' if duoi_3t else 'Không phát sinh')
    nhac = _ngoai_thang(dong, ky, 'dong')
    if sum(v for v in kq.values() if isinstance(v, int)) != len(df):
        nhac.append(f'DPDA19 CLOSE: file có {len(df)} TK nhưng có TK chưa xếp được loại khách hàng hoặc teller.')
    if duoi_3t:
        nhac.append(f'Có {duoi_3t} TK đóng khi hoạt động dưới 3 tháng: điền danh sách ở mục 4 của file Excel Đóng mở TGTT.')
    return kq, nhac


def _dem_dong(ma, khoa, cot_khoa, cot_ngay):
    def doc(tep, ky):
        df = _bang(tep[ma], ma, [cot_khoa, cot_ngay])
        df = df[df[cot_khoa].notna()]
        return {khoa: len(df)}, _ngoai_thang(_ngay(df[cot_ngay]), ky, ma)
    return doc


def doc_csp(tep, ky):
    """Thẻ nội địa: file có lẫn thẻ của tháng trước, chỉ đếm dòng CDATE trong kỳ."""
    df = _bang(tep['csp'], 'csp', ['ACCOUNT', 'CDATE'])
    df = df[df.ACCOUNT.notna()]
    ngay = _ngay(df.CDATE)
    trong_ky = (ngay.dt.year == ky.year) & (ngay.dt.month == ky.month)
    bo = int((~trong_ky).sum())
    return {'the_nd': int(trong_ky.sum())}, [f'THE CSP: đã bỏ {bo} dòng có CDATE không thuộc tháng {ky:%m/%Y} trên {len(df)} dòng.'] if bo else []


def doc_loa(tep, ky):
    df = _bang(tep['loa'], 'loa', [], header=None)
    dau = next((i for i in range(min(len(df), 40)) if 'Số lượng giao dịch' in [str(v).strip() for v in df.iloc[i]]), None)
    if dau is None:
        raise FileLoi('OAB Thống kê doanh số loa: file không đúng, không thấy cột Số lượng giao dịch.')
    ten = [str(v).strip() for v in df.iloc[dau]]
    if 'Doanh số' not in ten or 'TK Agribank' not in ten:
        raise FileLoi('OAB Thống kê doanh số loa: file không đúng, thiếu cột Doanh số hoặc TK Agribank.')
    nhac = []
    for dong in df.iloc[:dau].itertuples(index=False):
        chu = ' '.join(str(v) for v in dong if v == v and v is not None)
        m = re.search(r'Từ ngày\s+(\d{2}/(\d{2})/(\d{4}))', chu)
        if m and (int(m[2]), int(m[3])) != (ky.month, ky.year):
            nhac.append(f'OAB Thống kê doanh số loa: file từ ngày {m[1]}, khác kỳ {ky:%m/%Y}.')
    d = df.iloc[dau + 1:]
    cot = lambda t: d.iloc[:, ten.index(t)]
    so = lambda t: pd.to_numeric(cot(t).astype(str).str.replace(',', ''), errors='coerce')
    tk = _tk(cot('TK Agribank').dropna())
    co = cot('TK Agribank').notna()
    return {'loa_sl': int(tk[tk != ''].nunique()), 'loa_mon': int(so('Số lượng giao dịch')[co].sum()), 'loa_tien': _trieu(so('Doanh số')[co].sum())}, nhac


def doc_thu_ho(tep, ky):
    df = _bang(tep['thu_ho'], 'thu_ho', ['Mã DV', 'Số tiền', 'Tình trạng GD', 'Ngày GD'], header=THU_HO_HOC_PHI_HEADER_ROW)
    df = df.dropna(subset=['Mã DV'])
    tat_ca = len(df)
    df = _chi_thanh_cong(df)
    ma_dv = df['Mã DV'].map(_thu_ho_normalize_ma_dv)
    tien = pd.to_numeric(df['Số tiền'].astype(str).str.replace(',', ''), errors='coerce').fillna(0)
    dien, truong = ma_dv == THU_HO_DIEN_LUC_MA_DV, ma_dv.map(THU_HO_HOC_PHI_MA_DV_TRUONG)
    kq = {'dien_mon': int(dien.sum()), 'dien_tien': _trieu(tien[dien].sum()),
          'hoc_phi_mon': int(truong.notna().sum()), 'hoc_phi_tien': _trieu(tien[truong.notna()].sum())}
    kq.update({f'truong:{t}:{c}': 0 for t in TRUONG for c in ('mon', 'tien')})
    for ten, t in tien.groupby(truong):
        kq.update({f'truong:{ten}:mon': len(t), f'truong:{ten}:tien': _trieu(t.sum())})
    nhac = _ngoai_thang(_ngay(df['Ngày GD']), ky, 'thu_ho')
    if tat_ca != len(df):
        nhac.append(f'Thu hộ: đã bỏ {tat_ca - len(df)} giao dịch chưa thành công trên {tat_ca} dòng.')
    return kq, nhac


BO_DOC = [(('dp01', 'dpda08'), doc_tiet_kiem), (('mo',), doc_mo), (('dong',), doc_dong), (('csp',), doc_csp),
          (('visa',), _dem_dong('visa', 'the_qt', 'acctseq', 'dlvrydt')), (('emobile',), _dem_dong('emobile', 'emobile', 'custseq', 'entydt')),
          (('sms',), _dem_dong('sms', 'sms', 'custseq', 'entydt')), (('sms_loan',), _dem_dong('sms_loan', 'nhac_no', 'apprno', 'entydt')),
          (('loa',), doc_loa), (('thu_ho',), doc_thu_ho)]


def doc_cac_file(tep, ky):
    """tep: {mã: file}. → (số liệu, lỗi, nhắc). File lỗi không ảnh hưởng file khác."""
    so, loi, nhac = {}, [], []
    for ma, doc in BO_DOC:
        if not any(m in tep for m in ma):
            continue
        try:
            for m in ma:
                if m in tep:
                    tep[m].seek(0)
            a, b = doc(tep, ky)
            so.update(a)
            nhac += b
        except FileLoi as e:
            loi.append(str(e))
        except Exception:
            loi.append(f'{" và ".join(TEN_FILE[m] for m in ma)}: nội dung file không đúng mẫu.')
    return so, loi, nhac


def ton_quy_atm(ky):
    """Bình quân từng máy từ báo cáo Tồn quỹ ATM đã lưu của kỳ."""
    b = BaoCaoKy.objects.filter(loai='ton_quy_atm', ky=ky, ngay_lap__isnull=False).first()
    if not b or not b.so_lieu.get('so_ngay'):
        return {}
    return {f'bq_{ma}': round(m['totalBalance'] / b.so_lieu['so_ngay']) for ma, m in b.so_lieu.get('atm', {}).items()}
