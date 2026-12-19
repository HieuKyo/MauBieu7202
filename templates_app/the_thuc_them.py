"""
Kiểm tra / sửa thể thức bổ sung cho Chuẩn hóa văn bản (NĐ 30/2020, Phụ lục I và II):
- dấu câu, khoảng trắng; ngày viết tắt, số thập phân (QĐ 1989/QĐ-BGDĐT Điều 10, 11) ('dau_cau:<đoạn>')
- số trang: giữa lề trên, cỡ 13–14, ẩn trang 1   ('so_trang')
- viết hoa chữ đầu câu, đầu đoạn; viện dẫn Điều/khoản, tên văn bản, Nhân dân/Nhà nước (Phụ lục II, mục V)
                                                 ('viet_hoa:<đoạn>')
- thống nhất cách viết trong văn bản (tỷ/tỉ, hòa/hoà, 20-11-2017/20/11/2017, 1.000/1 000) ('thong_nhat:<nhóm>')
- dấu mức độ khẩn (HỎA TỐC, THƯỢNG KHẨN, KHẨN), độ mật (MẬT, TỐI MẬT, TUYỆT MẬT) ('dau:khan', 'dau:mat')
Quy tắc tự xây dựng từ văn bản quy phạm pháp luật công khai và quy tắc chính tả phổ thông.
"""
import re
import unicodedata

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph
from docx.text.run import Run

from .van_ban_service import NguCanh, _dat_font, _iter_doan, _muc, _runs, _text, chen_ppr, thay_doan

# ==============================================================================
# DẤU CÂU, KHOẢNG TRẮNG
# ==============================================================================

CHU = r'[^\W\d_]'
THUONG = 'a-zàáảãạăằắẳẵặâầấẩẫậđèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ'
HOA = 'A-ZÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬĐÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴ'
LOI_DAU_CAU = [
    # (mô tả, regex, hàm tạo chữ thay)
    ('Thừa dấu cách trước dấu câu', re.compile(r'(?<=\S) +(?=[,.;:!?](?:\s|$)|[)\]”»])'), lambda m: ''),
    ('Thiếu dấu cách sau dấu câu', re.compile(rf'(?<={CHU})[,;:](?={CHU})'), lambda m: m.group(0) + ' '),
    ('Thừa dấu cách sau dấu mở ngoặc', re.compile(r'(?<=[(\[“«]) +'), lambda m: ''),
    # trần/ sàn → trần/sàn (chỉ giữa hai chữ; số như 30/ 11 để nguyên)
    ('Thừa dấu cách quanh dấu gạch chéo', re.compile(rf'(?<={CHU})(?: +/ *|/ +)(?={CHU})'), lambda m: '/'),
    # hết câu.Câu mới → hết câu. Câu mới: chỉ khi trước dấu là từ viết thường, sau là chữ hoa + chữ thường
    # (không bắt 1.000, agribank.com.vn, TP.HCM, NHNo.BL, v.v.)
    ('Thiếu dấu cách sau dấu chấm', re.compile(rf'(?:(?<=[{THUONG}]{{2}})|(?<=\s[{THUONG}]))[.!?](?=[{HOA}][{THUONG}])'),
     lambda m: m.group(0) + ' '),
    # chỉ ngay sau chữ: "chú,," "thêm.." — dòng chấm để điền tay (……../…/.....) và dấu lửng "..." để nguyên
    ('Lặp dấu câu', re.compile(rf'(?<={CHU})(?:,{{2,}}|;{{2,}}|\.\.(?![.…]))'), lambda m: m.group(0)[0]),
    # QĐ 1989/QĐ-BGDĐT Điều 10: ngày viết tắt — dấu gạch nối / gạch xiên viết liền với chữ số (20 / 11 / 2017)
    ('Ngày tháng viết tắt: dấu gạch viết liền với chữ số',
     re.compile(r'(?<![\d/\-])(\d{1,2}) *([/\-]) *(\d{1,2}) *\2 *(\d{4})(?![\d/\-])'),
     lambda m: f'{m.group(1)}{m.group(2)}{m.group(3)}{m.group(2)}{m.group(4)}'),
    # QĐ 1989 Điều 11: số thập phân dùng dấu phẩy — chỉ bắt chỗ chắc chắn là số thập phân: trước dấu %
    ('Số thập phân dùng dấu phẩy (6,5%)', re.compile(r'(?<![\d.,])(\d+)\.(\d{1,2})(?= ?%)'),
     lambda m: f'{m.group(1)},{m.group(2)}'),
    ('Hai dấu cách liền nhau', re.compile(r'(?<=\S)  (?=\S)'), lambda m: ' '),  # ≥3 dấu cách: chỗ chừa trống để điền tay
]


def _loi_ngoac_kep(dong):
    """Dấu ngoặc kép trong một dòng → [(bắt đầu, kết thúc, chữ mới, mô tả)]:
    thừa dấu cách bên trong (" abc " → "abc"), thiếu dấu cách bên ngoài (từ"abc"và → từ "abc" và).
    Ngoặc thẳng ghép theo cặp (1-2, 3-4…), chỉ xét khi số dấu chẵn; ngoặc cong “ ” xét theo chiều."""
    out = []
    thang = [m.start() for m in re.finditer('"', dong)]
    mo = thang[0::2] if len(thang) % 2 == 0 else []
    dong_ = thang[1::2] if len(thang) % 2 == 0 else []
    mo += [m.start() for m in re.finditer('“', dong)]
    dong_ += [m.start() for m in re.finditer('”', dong)]
    for a in mo:
        if a > 0 and dong[a - 1].isalnum():
            out.append((a, a + 1, ' ' + dong[a], 'Thiếu dấu cách trước dấu ngoặc kép'))
        if dong[a] == '"':  # “ đã có quy tắc "thừa dấu cách sau dấu mở ngoặc"
            m = re.match(r' +', dong[a + 1:])
            if m:
                out.append((a + 1, a + 1 + m.end(), '', 'Thừa dấu cách trong ngoặc kép'))
    for b in dong_:
        if b + 1 < len(dong) and dong[b + 1].isalnum():
            out.append((b, b + 1, dong[b] + ' ', 'Thiếu dấu cách sau dấu ngoặc kép'))
        if dong[b] == '"':  # ” đã có quy tắc "thừa dấu cách trước dấu câu"
            m = re.search(r'(?<=\S) +$', dong[:b])
            if m:
                out.append((m.start(), b, '', 'Thừa dấu cách trong ngoặc kép'))
    return out


def ngoac_kep_le(text):
    """Dấu ngoặc kép chưa đóng/mở đủ trong đoạn (không tự sửa được — không biết thiếu ở đâu)."""
    return text.count('"') % 2 == 1 or text.count('“') != text.count('”')


def loi_dau_cau(text):
    """→ [(bắt đầu, kết thúc, chữ mới, mô tả)] trên từng dòng (không vắt qua ngắt dòng), không chồng nhau."""
    out = []
    for mo_ta, rx, moi in LOI_DAU_CAU:
        for m in rx.finditer(text):
            if moi(m) == m.group(0):
                continue  # ngày viết đúng (20/11/2017)
            if '\n' not in m.group(0) and not any(m.start() < b and a < m.end() for a, b, _, _ in out):
                out.append((m.start(), m.end(), moi(m), mo_ta))
    goc = 0
    for dong in text.split('\n'):
        for a, b, moi, mo_ta in _loi_ngoac_kep(dong):
            a, b = a + goc, b + goc
            if not any(a < y and x < b for x, y, _, _ in out):
                out.append((a, b, moi, mo_ta))
        goc += len(dong) + 1
    return sorted(out)


def _trich(text, a, b):
    return '…' + text[max(0, a - 12):b + 12].replace('\n', ' ').strip() + '…'


def _cho(idx, text, a, b, mo_ta):
    """Chỗ tô trên bản xem trước: mở rộng ra cả từ dính liền ("tra,giám", "trần/ sàn") cho dễ thấy."""
    while a > 0 and not text[a - 1].isspace():
        a -= 1
    while b < len(text) and not text[b].isspace():
        b += 1
    return [idx, a, b, mo_ta]


# ==============================================================================
# VIẾT HOA ĐẦU CÂU, ĐẦU ĐOẠN (NĐ 30, Phụ lục II)
# ==============================================================================

DAU_DONG_LIET_KE = re.compile(r'^\s*([-+•*–]|[a-zđ]\)|\d+[.)]|[ivx]+[.)])\s', re.I)
DAU_CAU_MOI = re.compile(rf'(?<=[.!?])\s+({CHU})')


def _tu_truoc(text, vt):
    """Từ đứng ngay trước dấu chấm ở vị trí vt (để bỏ qua chữ viết tắt: TP., v.v., số 1.)."""
    m = re.search(r'(\S+)$', text[:vt])
    return m.group(1) if m else ''


def loi_viet_hoa(text, dau_doan_bat_buoc):
    """→ [(bắt đầu, kết thúc, chữ hoa, mô tả)]. dau_doan_bat_buoc: đoạn trước kết thúc bằng . ! ?"""
    out = []
    if dau_doan_bat_buoc and not DAU_DONG_LIET_KE.match(text):
        m = re.search(CHU, text)
        if m and m.group(0).islower() and not text[:m.start()].strip(' "“(\t'):
            out.append((m.start(), m.end(), m.group(0).upper(), 'Chữ đầu đoạn chưa viết hoa'))
    for m in DAU_CAU_MOI.finditer(text):
        c = m.group(1)
        if not c.islower() or '\n' in text[m.start():m.start(1)]:
            continue
        truoc = _tu_truoc(text, m.start() - 1).rstrip('.!?')
        if not truoc or not re.fullmatch(rf'{CHU}{{2,}}', truoc) or truoc.isupper() or truoc.lower() == 'v.v':
            continue  # số thứ tự, chữ viết tắt (TP., Q., v.v.)
        out.append((m.start(1), m.end(1), c.upper(), 'Chữ đầu câu chưa viết hoa'))
    for loi in _loi_viet_hoa_rieng(text):
        if not any(loi[0] < b and a < loi[1] for a, b, _, _ in out):
            out.append(loi)
    return sorted(out)


# Viết hoa theo NĐ 30, Phụ lục II, mục V (viện dẫn, tên văn bản, danh từ đặc biệt)
VIEN_DAN = re.compile(r'(?<!\w)(điều|chương|mục|phần)(?= (?:\d+[a-z]?|[IVXLC]+)(?![\w%]))')
KHONG_VIEN_DAN = {'danh', 'hạng', 'tiết', 'khoản', 'chuyên', 'đề', 'tiểu', 'cổ', 'thành', 'các', 'những',
                  'mỗi', 'từng', 'một'}  # danh mục 2, cổ phần 3, các điều 5, 6…
# Chuỗi viện dẫn ≥ 2 thành phần: "khoản 2 Điều 103 Mục 5 Chương XII Phần I"
CHUOI_VIEN_DAN = re.compile(r'(?:(?<!\w)(?:điểm|khoản|điều|tiểu mục|mục|chương|phần) (?:\d+[a-z]?|[IVXLC]+|[a-zđ])'
                            r'(?![\w%])[ ,]*){2,}', re.I)
KHOAN_DIEM = re.compile(r'(?<=[\w,] )(Khoản|Điểm)(?= (?:\d+|[a-zđ])(?!\w))')
LOAI_VB = ('bộ luật|luật|nghị định|quyết định|thông tư liên tịch|thông tư|nghị quyết|chỉ thị|pháp lệnh|'
           'công văn|kế hoạch|quy chế|thông báo|hướng dẫn|tờ trình|báo cáo')
TEN_VB_SO = re.compile(rf'(?<!\w)({LOAI_VB})(?= số \d)', re.I)
TEN_LUAT = re.compile(rf'(?<!\w)(bộ luật|luật)(?= [{HOA}][{THUONG}])')  # không bắt: luật FATCA
BO_LUAT_HOA = re.compile(r'(?<!\w)Bộ Luật(?!\w)')
KHONG_TEN_LUAT = {'pháp', 'kỷ', 'kỉ', 'dự', 'theo', 'đạo'}  # pháp luật Việt Nam, kỷ luật, đạo luật…
DAC_BIET = re.compile(r'(?<!\w)(nhân dân|nhà nước|Nhà Nước)(?!\w)')
# "Nhân dân", "Nhà nước" là danh từ (viết hoa) khi đứng sau các từ này; sau danh từ khác thì là tính từ hoặc
# thuộc tên cơ quan, viết thường: ủy ban nhân dân, công an nhân dân, cơ quan nhà nước, ngân sách nhà nước
TRUOC_DANH_TU = {'của', 'và', 'cho', 'với', 'vì', 'do', 'từ', 'hoặc', 'vụ', 'thể'}  # phục vụ, toàn thể


# Tên cơ quan, tổ chức (NĐ 30 Phụ lục II mục IV): chỉ viết hoa chữ đầu và từ chỉ loại hình/chức năng.
# Chỉ xét khi chữ đầu viết hoa (dùng làm tên riêng); viết thường cả cụm là danh từ chung ("ủy ban nhân dân các cấp").
TEN_CO_QUAN = ['Ủy ban nhân dân', 'Hội đồng nhân dân', 'Tòa án nhân dân', 'Viện kiểm sát nhân dân',
               'Mặt trận Tổ quốc Việt Nam', 'Ngân hàng Nhà nước Việt Nam', 'Ngân hàng Nhà nước', 'Kho bạc Nhà nước',
               'Ban Giám đốc', 'Ban Chấp hành', 'Ban Thường vụ', 'Hội đồng quản trị', 'Hội đồng thành viên',
               'Ban Kiểm soát', 'Công an nhân dân', 'Quân đội nhân dân', 'Văn phòng Chính phủ']
TEN_CO_QUAN += [x.replace('Ủy', 'Uỷ').replace('Tòa', 'Toà') for x in TEN_CO_QUAN if 'Ủy' in x or 'Tòa' in x]
CO_QUAN_RE = re.compile(r'(?<!\w)(?:' + '|'.join(r'\s+'.join(map(re.escape, x.split()))
                                                 for x in sorted(TEN_CO_QUAN, key=len, reverse=True)) + r')(?!\w)', re.I)
CO_QUAN_CHUAN = {' '.join(x.lower().split()): x for x in TEN_CO_QUAN}
# Địa danh (mục III): danh từ chung chỉ đơn vị hành chính viết thường (tỉnh Bạc Liêu); đặt theo số thì viết hoa (Quận 1)
DON_VI_HC = 'thành phố|thị xã|thị trấn|tỉnh|huyện|quận|xã|phường|ấp|khóm|khu phố|thôn'
DIA_DANH_HOA = re.compile(rf'(?<!\w)({DON_VI_HC})(?= [{HOA}][{THUONG}])(?! (?:Ủy|Uỷ|Đoàn|Hội|Đội)(?!\w))', re.I)  # Tỉnh ủy, Huyện đoàn, Xã hội: tên tổ chức
DIA_DANH_SO = re.compile(rf'(?<!\w)({DON_VI_HC})(?= \d+(?:[,.;:)]|$| và | thuộc ))')
DIA_DANH_DAC_BIET = re.compile(r'Thành phố Hồ Chí Minh|Thủ đô Hà Nội')


def _giua_cau(text, vt):
    """Vị trí vt không ở đầu câu / đầu dòng (trước đó trên cùng dòng có chữ, không phải . ! ? :)."""
    truoc = text[:vt].split('\n')[-1].rstrip()
    return bool(truoc) and truoc[-1] not in '.!?:'


def _loi_co_quan_dia_danh(text):
    out = []
    for m in CO_QUAN_RE.finditer(text):
        w = m.group(0)
        chuan = CO_QUAN_CHUAN.get(' '.join(w.lower().split()))
        if chuan and w[:1].isupper() and not w.isupper() and ' '.join(w.split()) != chuan:
            out.append((m.start(), m.end(), chuan, 'Tên cơ quan: chỉ viết hoa chữ đầu và từ chỉ loại hình'))
    dac_biet = [(m.start(), m.end()) for m in DIA_DANH_DAC_BIET.finditer(text)]
    for m in DIA_DANH_HOA.finditer(text):
        w = m.group(1)
        if w[:1].isupper() and not w.isupper() and _giua_cau(text, m.start()) \
                and not any(a <= m.start() < b for a, b in dac_biet):
            out.append((m.start(), m.end(), w.lower(), 'Địa danh: danh từ chung (tỉnh, huyện, xã…) viết thường'))
    for m in DIA_DANH_SO.finditer(text):
        w = m.group(1)
        out.append((m.start(), m.start() + 1, w[0].upper(), 'Đơn vị hành chính đặt theo số: viết hoa (Quận 1, Phường 3)'))
    return out


def _tu_dung_truoc(text, vt):
    m = re.search(rf'({CHU}+)\s+$', text[:vt])
    return m.group(1).lower() if m else ''


def _hoa_chu_dau(s):
    return s[:1].upper() + s[1:].lower()


def _loi_viet_hoa_rieng(text):
    out = []
    chuoi = [(m.start(), m.end()) for m in CHUOI_VIEN_DAN.finditer(text)]
    for m in VIEN_DAN.finditer(text):
        if m.group(1) in ('mục', 'phần') and (_tu_dung_truoc(text, m.start()) in KHONG_VIEN_DAN
                                             or not any(a <= m.start() < b for a, b in chuoi)):
            continue  # "mục 1", "phần 2" đứng riêng thường là mục của danh sách — chỉ bắt trong chuỗi viện dẫn
        if _tu_dung_truoc(text, m.start()) in ('các', 'những'):
            continue
        out.append((m.start(), m.start() + 1, m.group(1)[0].upper(), 'Viện dẫn Phần, Chương, Mục, Điều: viết hoa'))
    for m in KHOAN_DIEM.finditer(text):
        out.append((m.start(), m.start() + 1, m.group(1)[0].lower(), 'Viện dẫn khoản, điểm: viết thường'))
    for m in TEN_VB_SO.finditer(text):
        w = m.group(1)
        if not w.isupper() and w != _hoa_chu_dau(w):
            out.append((m.start(), m.end(), _hoa_chu_dau(w), 'Tên loại văn bản: viết hoa chữ đầu (Nghị định số…)'))
    for m in TEN_LUAT.finditer(text):
        if _tu_dung_truoc(text, m.start()) not in KHONG_TEN_LUAT:
            out.append((m.start(), m.end(), _hoa_chu_dau(m.group(1)), 'Tên luật: viết hoa chữ đầu (Luật Đất đai)'))
    for m in BO_LUAT_HOA.finditer(text):
        out.append((m.start(), m.end(), 'Bộ luật', 'Tên bộ luật: "Bộ luật", không viết hoa chữ "Luật"'))
    for m in DAC_BIET.finditer(text):
        w = m.group(1)
        if w == 'Nhà Nước':
            out.append((m.start(), m.end(), 'Nhà nước', 'Danh từ đặc biệt: viết "Nhà nước"'))
        elif _tu_dung_truoc(text, m.start()) in TRUOC_DANH_TU:
            out.append((m.start(), m.end(), _hoa_chu_dau(w), 'Danh từ đặc biệt viết hoa: Nhân dân, Nhà nước'))
    out += _loi_co_quan_dia_danh(text)
    kq = []
    for loi in sorted(out):
        if not any(loi[0] < b and a < loi[1] for a, b, _, _ in kq):
            kq.append(loi)
    return kq


# ==============================================================================
# THỐNG NHẤT CÁCH VIẾT TRONG VĂN BẢN
# ==============================================================================

# i/y: cả hai đều đúng (QĐ 1989/QĐ-BGDĐT), nhưng một văn bản nên dùng một kiểu
CAP_I_Y = [('tỷ', 'tỉ'), ('kỹ', 'kĩ'), ('kỷ', 'kỉ'), ('lý', 'lí'), ('mỹ', 'mĩ'), ('sỹ', 'sĩ'),
           ('hy vọng', 'hi vọng'), ('hy sinh', 'hi sinh')]
THANH = '̣̀́̉̃'
# Bỏ dấu kiểu cũ (hoà, thuỷ, khoẻ) / kiểu mới (hòa, thủy, khỏe): vần oa, oe, uy không có âm cuối
DAU_CU = re.compile(r'(?<![qQ])(o[àáảãạ]|o[èéẻẽẹ]|u[ỳýỷỹỵ])$', re.I)
DAU_MOI = re.compile(r'(?<![qQ])([òóỏõọ]a|[òóỏõọ]e|[ùúủũụ]y)$', re.I)
TU = re.compile(rf'{CHU}+')


def _chuyen_dau(tu, sang_moi):
    """hoà ↔ hòa: chuyển dấu thanh giữa 2 nguyên âm cuối (giữ hoa/thường)."""
    a, b = unicodedata.normalize('NFD', tu[-2]), unicodedata.normalize('NFD', tu[-1])
    if sang_moi:
        dau = ''.join(c for c in b if c in THANH)
        a, b = a + dau, ''.join(c for c in b if c not in THANH)
    else:
        dau = ''.join(c for c in a if c in THANH)
        a, b = ''.join(c for c in a if c not in THANH), b + dau
    return tu[:-2] + unicodedata.normalize('NFC', a) + unicodedata.normalize('NFC', b)


def _theo_kieu(goc, moi):
    if goc.isupper():
        return moi.upper()
    return moi[:1].upper() + moi[1:] if goc[:1].isupper() else moi


def _vi_tri_cap(text, cu):
    """Vị trí các lần xuất hiện của `cu` (nguyên từ, không phân biệt hoa thường) — bỏ chữ viết hoa đầu
    không ở đầu câu (thường là tên riêng: Lý, Mỹ)."""
    out = []
    for m in re.finditer(rf'(?<!\w){re.escape(cu)}(?!\w)', text, re.I):
        w = m.group(0)
        dau_cau = not text[:m.start()].strip() or text[:m.start()].rstrip()[-1:] in '.!?:\n'
        if w[:1].isupper() and not w.isupper() and not dau_cau:
            continue
        out.append((m.start(), m.end(), w))
    return out


def kiem_tra_thong_nhat(texts):
    """texts: chữ từng đoạn → {nhóm: {'mo_ta': [...], 'sua': {đoạn: [(a, b, mới)]}}} cho các nhóm dùng lẫn 2 kiểu."""
    out = {}
    # i / y
    mo_ta, sua = [], {}
    for y, i in CAP_I_Y:
        vt_y = [(k, x) for k, t in enumerate(texts) for x in _vi_tri_cap(t, y)]
        vt_i = [(k, x) for k, t in enumerate(texts) for x in _vi_tri_cap(t, i)]
        if vt_y and vt_i:
            it, nhieu, dich = (vt_i, y, i) if len(vt_y) >= len(vt_i) else (vt_y, i, y)
            mo_ta.append(f'Dùng lẫn "{y}" ({len(vt_y)} chỗ) và "{i}" ({len(vt_i)} chỗ) — thống nhất theo "{nhieu}"')
            for k, (a, b, w) in it:
                sua.setdefault(k, []).append((a, b, _theo_kieu(w, nhieu)))
    if mo_ta:
        out['i_y'] = {'mo_ta': mo_ta, 'sua': sua}
    # vị trí dấu thanh
    cu, moi = [], []
    for k, t in enumerate(texts):
        for m in TU.finditer(t):
            if DAU_CU.search(m.group(0)):
                cu.append((k, m.start(), m.end(), m.group(0)))
            elif DAU_MOI.search(m.group(0)):
                moi.append((k, m.start(), m.end(), m.group(0)))
    if cu and moi:
        sang_moi = len(moi) >= len(cu)
        it = cu if sang_moi else moi
        vd = lambda ds: ', '.join(dict.fromkeys(x[3] for x in ds[:3]))  # noqa: E731
        sua = {}
        for k, a, b, w in it:
            sua.setdefault(k, []).append((a, b, _chuyen_dau(w, sang_moi)))
        out['dau_thanh'] = {'mo_ta': [
            f'Dùng lẫn kiểu bỏ dấu cũ ({vd(cu)}…: {len(cu)} chỗ) và mới ({vd(moi)}…: {len(moi)} chỗ) — '
            f'thống nhất theo kiểu {"mới (hòa, thủy)" if sang_moi else "cũ (hoà, thuỷ)"}'], 'sua': sua}
    # QĐ 1989 Điều 10: ngày viết tắt 20-11-2017 hoặc 20/11/2017 — một văn bản dùng một kiểu
    _thong_nhat_hai_kieu(out, texts, 'ngay', NGAY_GACH_NOI, NGAY_GACH_XIEN, 'ngày', ('20-11-2017', '20/11/2017'),
                         lambda w, sang: w.replace('-' if sang == 1 else '/', '/' if sang == 1 else '-'))
    # Tách nhóm chữ số: 1.000.000 (thông dụng trong ngân hàng) hoặc 1 000 000 (QĐ 1989 Điều 11) — dùng một kiểu
    _thong_nhat_hai_kieu(out, texts, 'so', SO_CHAM, SO_CACH, 'số', ('1.000.000', '1 000 000'),
                         lambda w, sang: re.sub(r'[  ]', '.', w) if sang == 0 else w.replace('.', ' '))
    return out


# Chế độ "Chính tả theo QĐ 1989/QĐ-BGDĐT" (tùy chọn khi tải file; mặc định tắt vì văn bản hành chính theo
# NĐ 30 quen dùng tỷ, ký, hòa): Điều 9 — âm i sau phụ âm đầu, không âm đệm, không âm cuối viết "i" (tỉ, kì, lí);
# Điều 8 — dấu thanh đặt trên âm chính (hoà, thuỷ, khoẻ).
AM_I_Y = re.compile(r'^(?:b|ch|c|d|đ|gh|g|h|kh|k|l|m|ngh|ng|nh|n|ph|p|r|s|th|tr|t|v|x)[yýỳỷỹỵ]$', re.I)
Y_SANG_I = str.maketrans('yýỳỷỹỵYÝỲỶỸỴ', 'iíìỉĩịIÍÌỈĨỊ')


def sua_qd1989(doc):
    """tỷ → tỉ, kỳ → kì, lý → lí, hy vọng → hi vọng; hòa → hoà, thủy → thuỷ. Bỏ qua tên riêng (viết hoa đầu
    giữa câu: Nguyễn Vỹ, Thủy) và chữ in hoa (Quốc hiệu, tên cơ quan). → số đoạn đã sửa."""
    dem = 0
    for p, _ in _iter_doan(doc.element.body):
        t = _text(p)
        sua = []
        for m in TU.finditer(t):
            w = m.group(0)
            if w.isupper() or (w[:1].isupper() and _giua_cau(t, m.start())):
                continue
            if w[:1].isupper() and (w == 'Mỹ' or re.match(rf'\s+[{HOA}]', t[m.end():])):
                continue  # tên riêng ở đầu câu: Mỹ, Hy Lạp, Lý Văn A
            if AM_I_Y.match(w):
                sua.append((m.start(), m.end(), w.translate(Y_SANG_I)))
            elif DAU_MOI.search(w):
                sua.append((m.start(), m.end(), _chuyen_dau(w, False)))
        if sua:
            thay_doan(p, sua)
            dem += 1
    return dem


NGAY_GACH_NOI = re.compile(r'(?<![\d/\-])\d{1,2}-\d{1,2}-\d{4}(?![\d/\-])')
NGAY_GACH_XIEN = re.compile(r'(?<![\d/\-])\d{1,2}/\d{1,2}/\d{4}(?![\d/\-])')
SO_CHAM = re.compile(r'(?<![\d.,])\d{1,3}(?:\.\d{3})+(?![\d.,]\d)')
SO_CACH = re.compile(r'(?<![\d.,/\-])(?<!\d )\d{1,3}(?:[  ]\d{3})+(?![\d,.]?\d)')  # năm 2026 100… → bỏ


def _thong_nhat_hai_kieu(out, texts, nhom, rx_a, rx_b, ten, vd, doi):
    """Văn bản dùng lẫn 2 kiểu viết (rx_a, rx_b) → mục 'thong_nhat:<nhom>' đổi các chỗ ít hơn theo kiểu nhiều hơn.
    doi(chữ, sang): chuyển chữ sang kiểu `sang` (0 = kiểu a, 1 = kiểu b)."""
    a = [(k, m.start(), m.end(), m.group(0)) for k, t in enumerate(texts) for m in rx_a.finditer(t)]
    b = [(k, m.start(), m.end(), m.group(0)) for k, t in enumerate(texts) for m in rx_b.finditer(t)]
    if not (a and b):
        return
    sang = 0 if len(a) >= len(b) else 1
    it = b if sang == 0 else a
    sua = {}
    for k, x, y, w in it:
        sua.setdefault(k, []).append((x, y, doi(w, sang)))
    out[nhom] = {'mo_ta': [f'Dùng lẫn kiểu viết {ten} "{vd[0]}" ({len(a)} chỗ) và "{vd[1]}" ({len(b)} chỗ) — '
                           f'thống nhất theo "{vd[sang]}"'], 'sua': sua}


# ==============================================================================
# SỐ TRANG (NĐ 30, Phụ lục I: giữa lề trên, cỡ 13–14, đứng, không hiện số trang thứ nhất)
# ==============================================================================

PAGE_XPATH = ('.//w:fldSimple[contains(@w:instr,"PAGE") and not(contains(@w:instr,"NUMPAGES"))]'
              ' | .//w:instrText[contains(., "PAGE") and not(contains(., "NUMPAGES"))]')
NGUONG_NHIEU_TRANG = 2200  # ký tự nội dung ≈ hơn 1 trang A4 cỡ 14


def _hf(doc, section, kind, loai):
    """Phần tử header/footer (kind='header'/'footer', loai='default'/'first') của section, hoặc None."""
    ref = section._sectPr.find(f"{qn(f'w:{kind}Reference')}[@{qn('w:type')}='{loai}']")
    if ref is None:
        return None
    return doc.part.related_parts[ref.get(qn('r:id'))].element


def _doan_co_so_trang(el):
    if el is None:
        return []
    return [p for p in el.iter(qn('w:p')) if p.xpath(PAGE_XPATH)]


def _trang_dau_rieng(section):
    tp = section._sectPr.find(qn('w:titlePg'))
    return tp is not None and tp.get(qn('w:val')) not in ('0', 'false', 'off')


def kiem_tra_so_trang(doc, nc, texts):
    s = doc.sections[0]
    tren = _doan_co_so_trang(_hf(doc, s, 'header', 'default'))
    duoi = _doan_co_so_trang(_hf(doc, s, 'footer', 'default'))
    dai = sum(len(t) for t in texts) > NGUONG_NHIEU_TRANG
    loi = []
    if not tren and not duoi:
        if dai:
            loi.append('Chưa đánh số trang — NĐ 30: đặt giữa phần lề trên, không hiện số trang đầu')
        return loi
    if duoi and not tren:
        loi.append('Số trang đang ở cuối trang — NĐ 30: đặt giữa phần lề trên')
    for p in tren:
        if nc.can_le(p) != 'center':
            loi.append('Số trang chưa căn giữa')
        co = sorted({nc.co_chu(r, p) for r in _runs(p) if ''.join(r.xpath('./w:t/text()')).strip()}
                    - {13.0, 13.5, 14.0})
        if co:
            loi.append(f'Số trang cỡ chữ {", ".join(f"{c:g}" for c in co)} pt — cần 13–14')
    if not _trang_dau_rieng(s) or _doan_co_so_trang(_hf(doc, s, 'header', 'first')) or \
            _doan_co_so_trang(_hf(doc, s, 'footer', 'first')):
        loi.append('Trang đầu đang hiện số trang — NĐ 30: không hiển thị số trang thứ nhất')
    return list(dict.fromkeys(loi))


def _xoa_so_trang(el):
    """Xóa trường PAGE trong header/footer (bỏ cả đoạn chỉ chứa số trang)."""
    for p in _doan_co_so_trang(el):
        for c in list(p):
            if c.tag != qn('w:pPr'):
                p.remove(c)


def sua_so_trang(doc, co_chu):
    s = doc.sections[0]
    _xoa_so_trang(_hf(doc, s, 'footer', 'default'))
    _xoa_so_trang(_hf(doc, s, 'footer', 'first'))
    _xoa_so_trang(_hf(doc, s, 'header', 'first'))
    s.different_first_page_header_footer = True
    s.first_page_header.is_linked_to_previous = False
    header = s.header
    header.is_linked_to_previous = False
    nc = NguCanh(doc)
    ds = _doan_co_so_trang(header._element)
    if not ds:
        p = header.paragraphs[0] if header.paragraphs and not header.paragraphs[0].text.strip() \
            else header.add_paragraph()
        fld = OxmlElement('w:fldSimple')
        fld.set(qn('w:instr'), ' PAGE ')
        r = OxmlElement('w:r')
        t = OxmlElement('w:t')
        t.text = '2'
        r.append(t)
        fld.append(r)
        p._p.append(fld)
        ds = [p._p]
    for p in ds:
        Paragraph(p, None).alignment = WD_ALIGN_PARAGRAPH.CENTER
        for r in _runs(p):
            f = Run(r, None).font
            if not 13 <= nc.co_chu(r, p) <= 14:
                f.size = Pt(co_chu)
            _dat_font(r.get_or_add_rPr().get_or_add_rFonts())


# ==============================================================================
# DẤU MỨC ĐỘ KHẨN, ĐỘ MẬT
# ==============================================================================

KHAN = {'hỏa tốc', 'hoả tốc', 'thượng khẩn', 'khẩn'}
MAT = {'mật', 'tối mật', 'tuyệt mật'}


def tim_khan_mat(doan, gioi_han=40):
    """→ [(chỉ số đoạn, 'khan'|'mat')] các đoạn chỉ gồm dấu mức độ khẩn / mật ở phần đầu văn bản."""
    out = []
    for idx, (p, _) in enumerate(doan[:gioi_han]):
        t = ' '.join(_text(p).split()).lower()
        if t in KHAN:
            out.append((idx, 'khan'))
        elif t in MAT:
            out.append((idx, 'mat'))
    return out


def _co_khung(nc, p):
    bd = nc.tim(nc.chuoi_ppr(p), 'w:pBdr')
    return bd is not None and all(
        bd.find(qn(f'w:{c}')) is not None and bd.find(qn(f'w:{c}')).get(qn('w:val')) not in ('nil', 'none')
        for c in ('top', 'left', 'bottom', 'right'))


def kiem_tra_khan_mat(nc, doan):
    out = []
    for idx, loai in tim_khan_mat(doan):
        p, trong_bang = doan[idx]
        ten = 'Dấu mức độ khẩn' if loai == 'khan' else 'Dấu độ mật'
        runs = [r for r in _runs(p) if ''.join(r.xpath('./w:t/text()')).strip()]
        hien = ''.join(t.upper() if nc.dinh_dang_run(r, p)['caps'] else t
                       for r in runs for t in r.xpath('./w:t/text()'))
        loi = []
        if any(c.islower() for c in hien):
            loi.append(f'{ten}: viết chữ in hoa')
        if not all(nc.dinh_dang_run(r, p)['b'] for r in runs):
            loi.append(f'{ten}: chưa in đậm')
        if loai == 'khan':
            sai = sorted({c for c in (nc.co_chu(r, p) for r in runs) if not 13 <= c <= 14})
            if sai:
                loi.append(f'{ten}: cỡ chữ {", ".join(f"{c:g}" for c in sai)} pt — cần 13–14')
            if not trong_bang and not _co_khung(nc, p):
                loi.append(f'{ten}: chưa có khung viền đơn (NĐ 30)')
        if loi:
            out.append(_muc(f'dau:{loai}:{idx}', 'dau', [idx], loi))
    return out


def sua_khan_mat(doc, idx, loai, co_chu):
    doan = list(_iter_doan(doc.element.body))
    if idx >= len(doan):
        return
    p, trong_bang = doan[idx]
    nc = NguCanh(doc)
    for r in _runs(p):
        f = Run(r, None).font
        f.bold, f.all_caps = True, True
        if loai == 'khan' and not 13 <= nc.co_chu(r, p) <= 14:
            f.size = Pt(co_chu)
    if loai == 'khan' and not trong_bang and not _co_khung(nc, p):
        ppr = p.get_or_add_pPr()
        bd = ppr.find(qn('w:pBdr'))
        if bd is None:
            bd = chen_ppr(ppr, OxmlElement('w:pBdr'))  # đúng thứ tự schema, Word mới mở được
        for canh in ('top', 'left', 'bottom', 'right'):
            el = bd.find(qn(f'w:{canh}'))
            if el is None:
                el = OxmlElement(f'w:{canh}')
                bd.append(el)
            for k, v in (('w:val', 'single'), ('w:sz', '6'), ('w:space', '1'), ('w:color', 'auto')):
                el.set(qn(k), v)


# ==============================================================================
# GỘP VÀO KIỂM TRA / CHUẨN HÓA
# ==============================================================================

def kiem_tra_them(doc, nc, doan, dau):
    """Các mục lỗi bổ sung. dau: chỉ số đoạn thuộc phần đầu văn bản (không xét viết hoa/dấu câu kiểu nội dung)."""
    from .the_thuc_khoi import kiem_tra_font_cu, kiem_tra_khoi
    out = kiem_tra_font_cu(nc, doan) + kiem_tra_khoi(nc, doan, dau)
    texts = [_text(p) for p, _ in doan]
    loi = kiem_tra_so_trang(doc, nc, texts)
    if loi:
        out.append(_muc('so_trang', 'chung', [], loi))
    out += kiem_tra_khan_mat(nc, doan)
    truoc = ''
    for idx, t in enumerate(texts):
        if not t.strip():
            continue
        dc = loi_dau_cau(t)
        if dc:
            mo_ta = {}
            for a, b, _, mt in dc:
                mo_ta.setdefault(mt, []).append(_trich(t, a, b))
            out.append(_muc(f'dau_cau:{idx}', 'dau_cau', [idx],
                            [f'{mt} ({len(v)} chỗ): {v[0]}' for mt, v in mo_ta.items()],
                            cho=[_cho(idx, t, a, b, mt) for a, b, _, mt in dc]))
        if ngoac_kep_le(t):
            out.append(_muc(f'ngoac_kep:{idx}', 'dau_cau', [idx],
                            [f'Dấu ngoặc kép chưa đóng/mở đủ: {_trich(t, 0, 40)}'], sua_duoc=False))
        if idx not in dau:
            vh = loi_viet_hoa(t, truoc.rstrip()[-1:] in ('.', '!', '?'))
            if vh:
                out.append(_muc(f'viet_hoa:{idx}', 'viet_hoa', [idx],
                                [f'{mt}: {_trich(t, a, b)}' for a, b, _, mt in vh],
                                cho=[_cho(idx, t, a, b, mt) for a, b, _, mt in vh]))
        truoc = t
    for nhom, v in kiem_tra_thong_nhat(texts).items():
        out.append(_muc(f'thong_nhat:{nhom}', 'thong_nhat', sorted(v['sua']), v['mo_ta']))
    return out


def sua_them(doc, chon, co_chu):
    """Sửa các mục lỗi bổ sung có key trong `chon` (chạy trước khi chấp nhận track changes)."""
    doan = list(_iter_doan(doc.element.body))
    nhom_tn = {k.split(':', 1)[1] for k in chon if k.startswith('thong_nhat:')}
    if nhom_tn:
        texts = [_text(p) for p, _ in doan]
        for nhom, v in kiem_tra_thong_nhat(texts).items():
            if nhom in nhom_tn:
                for k, sua in v['sua'].items():
                    thay_doan(doan[k][0], sua)
    truoc = ''
    for idx, (p, _) in enumerate(doan):
        t = _text(p)
        if f'viet_hoa:{idx}' in chon:
            thay_doan(p, [(a, b, m) for a, b, m, _ in loi_viet_hoa(t, truoc.rstrip()[-1:] in ('.', '!', '?'))])
            t = _text(p)
        if f'dau_cau:{idx}' in chon:
            thay_doan(p, [(a, b, m) for a, b, m, _ in loi_dau_cau(t)])
        if t.strip():
            truoc = t
    for k in chon:
        if k.startswith(('dau:khan:', 'dau:mat:')):
            _, loai, idx = k.split(':')
            sua_khan_mat(doc, int(idx), loai, co_chu)
    if 'so_trang' in chon:
        sua_so_trang(doc, co_chu)
    from .the_thuc_khoi import sua_khoi
    sua_khoi(doc, chon, co_chu)
