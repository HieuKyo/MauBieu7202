"""
Chuẩn hóa văn bản Word (.docx) theo thể thức Nghị định 30/2020/NĐ-CP (Phụ lục I):
- kiem_tra(doc)          → danh sách MỤC LỖI (mỗi mục có key; không sửa file)
- chuan_hoa(doc, chon)   → chỉ sửa các mục có key trong `chon` (người dùng tích chọn)
- render_html(doc, ...)  → HTML xem trước trên web (tô đoạn lỗi, gợi ý chính tả)

Toàn bộ xử lý trong bộ nhớ, không ghi file ra đĩa.
"""
import copy
import html
import io
import re
import unicodedata
import zipfile

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml.ns import qn
from docx.shared import Cm, Mm, Pt
from docx.text.paragraph import Paragraph
from docx.text.run import Run
from lxml import etree

from .font_cu import loai_font_cu

MAX_FILE_SIZE_MB = 10
MAX_UNZIP_MB = 200  # chống file nén "bom"

FONT_CHUAN = 'Times New Roman'
# Font ký hiệu (checkbox, bullet) — không đổi sang Times New Roman
FONT_KY_HIEU = {'symbol', 'wingdings', 'wingdings 2', 'wingdings 3', 'webdings',
                'ms gothic', 'segoe ui symbol', 'ms mincho'}

# NĐ 30/2020, Phụ lục I — lề (mm): (tối thiểu, tối đa, giá trị đặt khi chuẩn hóa)
LE = {
    'top_margin': ('trên', 20, 25, 20),
    'bottom_margin': ('dưới', 20, 25, 20),
    'left_margin': ('trái', 30, 35, 30),
    'right_margin': ('phải', 15, 20, 15),
}
CO_CHU_MIN, CO_CHU_MAX = 13, 14
THUT_DONG_CM = (1.0, 1.27)
DO_DAI_NOI_DUNG = 40  # đoạn từ 40 ký tự trở lên mới coi là "đoạn nội dung"

# **chữ đậm** do AI sinh ra: chỉ khi ** dính liền chữ — không đụng dòng kẻ "***", "____" của văn bản
SAO_MD_RE = re.compile(r'\*\*(?=[^\s*])|(?<=[^\s*])\*\*')
MARKDOWN_RE = re.compile(SAO_MD_RE.pattern + r'|^\s*#{1,6}\s')
HEADING_MD_RE = re.compile(r'^\s*#{1,6}\s+')

COMMENT_RELTYPES = (
    RT.COMMENTS,
    'http://schemas.microsoft.com/office/2011/relationships/commentsExtended',
    'http://schemas.microsoft.com/office/2016/09/relationships/commentsIds',
    'http://schemas.microsoft.com/office/2018/08/relationships/commentsExtensible',
)
NS_APP = '{http://schemas.openxmlformats.org/officeDocument/2006/extended-properties}'


# ==============================================================================
# MỞ FILE
# ==============================================================================

def mo_docx(uploaded_file):
    """Kiểm tra file tải lên và trả về (Document, bytes). Lỗi → ValueError (thông báo tiếng Việt)."""
    name = (uploaded_file.name or '').lower()
    if name.endswith('.doc'):
        raise ValueError('File .doc (Word 97-2003) chưa hỗ trợ. Mở file trong Word, chọn Lưu thành .docx rồi tải lại.')
    if not name.endswith('.docx'):
        raise ValueError('Chỉ nhận file Word .docx.')
    if uploaded_file.size > MAX_FILE_SIZE_MB * 1024 * 1024:
        raise ValueError(f'File vượt quá {MAX_FILE_SIZE_MB}MB.')
    data = uploaded_file.read()
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if 'word/document.xml' not in z.namelist():
                raise ValueError('File không phải văn bản Word hợp lệ.')
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIP_MB * 1024 * 1024:
                raise ValueError('File quá lớn khi giải nén.')
        return Document(io.BytesIO(data)), data
    except zipfile.BadZipFile:
        raise ValueError('File bị hỏng hoặc không phải .docx.')


def luu_docx(doc):
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ==============================================================================
# DUYỆT VĂN BẢN & THUỘC TÍNH HIỆU LỰC (trực tiếp → style → mặc định)
# ==============================================================================

def _iter_doan(container, trong_bang=False):
    """Duyệt mọi đoạn văn theo thứ tự xuất hiện: (p_el, trong_bang). Đi vào bảng và content control."""
    for child in container.iterchildren():
        if child.tag == qn('w:p'):
            yield child, trong_bang
        elif child.tag == qn('w:tbl'):
            for tr in child.findall(qn('w:tr')):  # cùng thứ tự với _html_khoi
                for tc in tr.findall(qn('w:tc')):
                    yield from _iter_doan(tc, True)
        elif child.tag in (qn('w:sdt'), qn('w:sdtContent'), qn('w:customXml')):
            yield from _iter_doan(child, trong_bang)


def _runs(p_el, bo_xoa=True):
    """Các run của đoạn (kể cả trong hyperlink, w:ins, content control), bỏ run trong textbox."""
    q = './/w:r[not(ancestor::w:txbxContent)]'
    if bo_xoa:
        q = './/w:r[not(ancestor::w:txbxContent)][not(ancestor::w:del)][not(ancestor::w:moveFrom)]'
    return p_el.xpath(q)


NGAT_DONG = (qn('w:br'), qn('w:cr'))


def _manh(p_el):
    """Các mảnh chữ của đoạn theo thứ tự: (run, phần tử, chữ). w:t → chữ; ngắt dòng (Shift+Enter) → '\\n';
    tab → '\\t'. Bỏ run đã xóa (track changes) và run trong textbox. Vị trí ký tự trong _text, bản xem
    trước (_danh_dau) và khi áp dụng gợi ý chính tả đều đếm theo đúng các mảnh này."""
    out = []
    for r in _runs(p_el):
        for c in r:
            if c.tag == qn('w:t'):
                out.append((r, c, c.text or ''))
            elif c.tag in NGAT_DONG:
                out.append((r, c, '\n'))
            elif c.tag == qn('w:tab'):
                out.append((r, c, '\t'))
    return out


def _text(p_el):
    return ''.join(m[2] for m in _manh(p_el))


def thay_doan(p_el, sua):
    """Sửa chữ trong đoạn, giữ định dạng: sua = [(bắt đầu, kết thúc, chữ mới)] — vị trí trên _text(p_el)
    hiện tại, đoạn cần thay khác rỗng, không vắt qua ngắt dòng/tab. Sửa từ cuối lên để vị trí không lệch;
    chữ mới đặt vào w:t đầu tiên của đoạn bị thay. → số chỗ đã sửa."""
    dem = 0
    for start, end, moi in sorted(sua, reverse=True):
        if end <= start or any(c in '\n\t' for c in _text(p_el)[start:end]):
            continue
        pos, dau = 0, True
        for _, t, s in _manh(p_el):
            if t.tag != qn('w:t'):
                pos += len(s)
                continue
            if end > pos and start < pos + len(s):  # w:t này chứa một phần chỗ cần sửa
                a, b = max(start - pos, 0), min(end - pos, len(s))
                t.text = s[:a] + (moi if dau else '') + s[b:]
                t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
                dau = False
            pos += len(s)
            if pos >= end:
                break
        dem += 1
    return dem


def _bat(el):
    """Thuộc tính bật/tắt (w:b, w:i...): có thẻ và val không phải 0/false."""
    return el is not None and el.get(qn('w:val')) not in ('0', 'false', 'off')


class NguCanh:
    """Tra thuộc tính hiệu lực của đoạn/run theo chuỗi: trực tiếp → style (basedOn) → docDefaults."""

    def __init__(self, doc):
        st = doc.styles.element
        self.styles = {s.get(qn('w:styleId')): s for s in st.findall(qn('w:style'))}
        self.style_p_mac_dinh = next(
            (sid for sid, s in self.styles.items()
             if s.get(qn('w:type')) == 'paragraph' and s.get(qn('w:default')) in ('1', 'true')), None)
        dd = st.find(qn('w:docDefaults'))
        self.rpr_md = dd.find(f"{qn('w:rPrDefault')}/{qn('w:rPr')}") if dd is not None else None
        self.ppr_md = dd.find(f"{qn('w:pPrDefault')}/{qn('w:pPr')}") if dd is not None else None
        self.theme = self._doc_theme(doc)
        self._doc_danh_so(doc)
        self.dem_so = {}  # bộ đếm số thứ tự tự động khi dựng bản xem trước: numId → [đếm theo cấp]

    def _doc_danh_so(self, doc):
        """numbering.xml → self.num_lvl: {numId: {cấp: w:lvl}} (đã áp lvlOverride)."""
        self.num_lvl = {}
        try:
            goc = doc.part.numbering_part.element
        except (NotImplementedError, KeyError, AttributeError):
            return
        abs_lvl = {}
        for a in goc.findall(qn('w:abstractNum')):
            abs_lvl[a.get(qn('w:abstractNumId'))] = {lv.get(qn('w:ilvl')): lv for lv in a.findall(qn('w:lvl'))}
        for n in goc.findall(qn('w:num')):
            a = n.find(qn('w:abstractNumId'))
            cap = dict(abs_lvl.get(a.get(qn('w:val')) if a is not None else None, {}))
            for o in n.findall(qn('w:lvlOverride')):
                lv = o.find(qn('w:lvl'))
                if lv is not None:
                    cap[o.get(qn('w:ilvl'))] = lv
            self.num_lvl[n.get(qn('w:numId'))] = cap

    def danh_so(self, p_el):
        """(numId, cấp, w:lvl) của đoạn có đánh số / gạch đầu dòng tự động, hoặc None."""
        chuoi = [p_el.find(qn('w:pPr'))] + [s.find(qn('w:pPr')) for s in self._chuoi_style(self._p_style(p_el))]
        chuoi = [x for x in chuoi if x is not None]
        num = self.tim(chuoi, 'w:numPr')
        if num is None:
            return None
        ni, lv = num.find(qn('w:numId')), num.find(qn('w:ilvl'))
        ni = ni.get(qn('w:val')) if ni is not None else None
        lv = lv.get(qn('w:val')) if lv is not None else '0'
        if not ni or ni == '0':
            return None
        lvl = self.num_lvl.get(ni, {}).get(lv)
        return (ni, int(lv), lvl) if lvl is not None else None

    @staticmethod
    def _doc_theme(doc):
        fonts = {'minor': 'Calibri', 'major': 'Calibri Light'}
        for rel in doc.part.rels.values():
            if rel.reltype == RT.THEME and not rel.is_external:
                try:
                    root = etree.fromstring(rel.target_part.blob)
                    a = 'http://schemas.openxmlformats.org/drawingml/2006/main'
                    for k in ('minor', 'major'):
                        latin = root.find(f'.//{{{a}}}{k}Font/{{{a}}}latin')
                        if latin is not None and latin.get('typeface'):
                            fonts[k] = latin.get('typeface')
                except etree.XMLSyntaxError:
                    pass
        return fonts

    def _chuoi_style(self, style_id):
        seen = set()
        while style_id and style_id not in seen:
            seen.add(style_id)
            s = self.styles.get(style_id)
            if s is None:
                return
            yield s
            b = s.find(qn('w:basedOn'))
            style_id = b.get(qn('w:val')) if b is not None else None

    def _p_style(self, p_el):
        ps = p_el.find(f"{qn('w:pPr')}/{qn('w:pStyle')}")
        return ps.get(qn('w:val')) if ps is not None else self.style_p_mac_dinh

    def chuoi_ppr(self, p_el):
        """Thứ tự ưu tiên như Word: trực tiếp → cấp đánh số (thụt lề của danh sách) → style → mặc định."""
        out = [p_el.find(qn('w:pPr'))]
        ds = self.danh_so(p_el)
        if ds is not None:
            out.append(ds[2].find(qn('w:pPr')))
        out += [s.find(qn('w:pPr')) for s in self._chuoi_style(self._p_style(p_el))]
        out.append(self.ppr_md)
        return [x for x in out if x is not None]

    def chuoi_rpr(self, r_el, p_el):
        rpr = r_el.find(qn('w:rPr'))
        out = [rpr]
        if rpr is not None:
            rs = rpr.find(qn('w:rStyle'))
            if rs is not None:
                out += [s.find(qn('w:rPr')) for s in self._chuoi_style(rs.get(qn('w:val')))]
        out += [s.find(qn('w:rPr')) for s in self._chuoi_style(self._p_style(p_el))]
        out.append(self.rpr_md)
        return [x for x in out if x is not None]

    @staticmethod
    def tim(chuoi, tag, attr=None):
        """Thẻ đầu tiên trong chuỗi (nếu có attr: thẻ đầu tiên có thuộc tính đó) → (el hoặc None)."""
        for pr in chuoi:
            el = pr.find(qn(tag))
            if el is not None and (attr is None or el.get(qn(attr)) is not None):
                return el
        return None

    def font(self, r_el, p_el):
        for pr in self.chuoi_rpr(r_el, p_el):
            rf = pr.find(qn('w:rFonts'))
            if rf is None:
                continue
            theme = rf.get(qn('w:asciiTheme')) or rf.get(qn('w:hAnsiTheme'))
            if theme:
                return self.theme['major' if theme.startswith('major') else 'minor']
            if rf.get(qn('w:ascii')):
                return rf.get(qn('w:ascii'))
        return 'Times New Roman'  # Word mặc định khi không khai báo

    def co_chu(self, r_el, p_el):
        sz = self.tim(self.chuoi_rpr(r_el, p_el), 'w:sz', 'w:val')
        return int(sz.get(qn('w:val'))) / 2 if sz is not None else 10.0

    def dinh_dang_run(self, r_el, p_el):
        ch = self.chuoi_rpr(r_el, p_el)
        u = self.tim(ch, 'w:u', 'w:val')
        return {
            'b': _bat(self.tim(ch, 'w:b')),
            'i': _bat(self.tim(ch, 'w:i')),
            'u': u is not None and u.get(qn('w:val')) != 'none',
            'strike': _bat(self.tim(ch, 'w:strike')),
            'caps': _bat(self.tim(ch, 'w:caps')),
            'vert': (self.tim(ch, 'w:vertAlign', 'w:val').get(qn('w:val'))
                     if self.tim(ch, 'w:vertAlign', 'w:val') is not None else None),
        }

    def can_le(self, p_el):
        jc = self.tim(self.chuoi_ppr(p_el), 'w:jc', 'w:val')
        return jc.get(qn('w:val')) if jc is not None else 'left'

    def thuoc_tinh_p(self, p_el, tag, attr):
        el = self.tim(self.chuoi_ppr(p_el), tag, attr)
        return el.get(qn(attr)) if el is not None else None

    def co_danh_so(self, p_el):
        return self.danh_so(p_el) is not None

    def ky_hieu_so(self, p_el):
        """Ký hiệu đầu dòng / số thứ tự tự động của đoạn ("•", "-", "1.", "a)") — đếm theo thứ tự gọi (dùng khi
        dựng bản xem trước từ đầu văn bản). '' nếu không đánh số."""
        ds = self.danh_so(p_el)
        if ds is None:
            return ''
        ni, cap, lvl = ds
        cap_lvl = self.num_lvl.get(ni, {})

        def gt(lv, tag, md):
            el = lv.find(qn(tag)) if lv is not None else None
            return el.get(qn('w:val')) if el is not None and el.get(qn('w:val')) is not None else md

        dem = self.dem_so.setdefault(ni, [None] * 9)
        bat_dau = int(gt(lvl, 'w:start', '1'))
        dem[cap] = bat_dau if dem[cap] is None else dem[cap] + 1
        for k in range(cap + 1, 9):
            dem[k] = None  # cấp con bắt đầu lại
        if gt(lvl, 'w:numFmt', 'decimal') == 'bullet':
            c = gt(lvl, 'w:lvlText', '•')
            return {'': '•', '': '▪', '': '➢', '': '❖', '': '✓', '': '•'}.get(
                c, '•' if c and '' <= c[0] <= '' else c)

        def dinh_dang(n, kieu):
            if kieu in ('lowerLetter', 'upperLetter'):
                s = ''
                while n > 0:
                    n, r = divmod(n - 1, 26)
                    s = chr(97 + r) + s
                return s.upper() if kieu == 'upperLetter' else s
            if kieu in ('lowerRoman', 'upperRoman'):
                s = ''
                for v, k in ((1000, 'm'), (900, 'cm'), (500, 'd'), (400, 'cd'), (100, 'c'), (90, 'xc'), (50, 'l'),
                             (40, 'xl'), (10, 'x'), (9, 'ix'), (5, 'v'), (4, 'iv'), (1, 'i')):
                    while n >= v:
                        s, n = s + k, n - v
                return s.upper() if kieu == 'upperRoman' else s
            return '' if kieu == 'none' else str(n)

        def thay(m):
            k = int(m.group(1)) - 1
            lv = cap_lvl.get(str(k))
            n = dem[k] if dem[k] is not None else int(gt(lv, 'w:start', '1'))
            return dinh_dang(n, gt(lv, 'w:numFmt', 'decimal'))
        return re.sub(r'%(\d)', thay, gt(lvl, 'w:lvlText', ''))

    def la_tieu_de(self, p_el):
        if self.tim(self.chuoi_ppr(p_el), 'w:outlineLvl') is not None:
            return True
        sid = self._p_style(p_el) or ''
        return sid.lower().startswith(('heading', 'title'))

    def la_noi_dung(self, p_el, trong_bang):
        """Đoạn nội dung: ngoài bảng, không phải tiêu đề, không căn giữa/phải, đủ dài."""
        if trong_bang or self.la_tieu_de(p_el):
            return False
        if self.can_le(p_el) in ('center', 'right', 'end'):
            return False
        return len(_text(p_el).strip()) >= DO_DAI_NOI_DUNG

    def gian_dong(self, p_el):
        """(kiểu, giá trị): ('auto', bội số) hoặc ('exact'/'atLeast', pt)."""
        line = self.thuoc_tinh_p(p_el, 'w:spacing', 'w:line')
        rule = self.thuoc_tinh_p(p_el, 'w:spacing', 'w:lineRule') or 'auto'
        if line is None:
            return 'auto', 1.0
        return (rule, int(line) / 240) if rule == 'auto' else (rule, int(line) / 20)

    def khoang_doan(self, p_el):
        """Tổng khoảng cách trước + sau đoạn (pt)."""
        tong = 0
        for attr in ('w:before', 'w:after'):
            v = self.thuoc_tinh_p(p_el, 'w:spacing', attr)
            tong += int(v) / 20 if v else 0
        return tong

    def thut_dong_cm(self, p_el):
        """Thụt dòng đầu (cm); âm nếu là thụt treo (hanging). firstLine và hanging là MỘT thuộc tính: lấy ở cấp
        gần nhất có một trong hai (đoạn đặt firstLine thì bỏ hanging của danh sách / style)."""
        for pr in self.chuoi_ppr(p_el):
            ind = pr.find(qn('w:ind'))
            if ind is None:
                continue
            if ind.get(qn('w:hanging')) is not None:
                return -int(ind.get(qn('w:hanging'))) / 567
            if ind.get(qn('w:firstLine')) is not None:
                return int(ind.get(qn('w:firstLine'))) / 567
        return 0.0


def _la_ky_hieu(font):
    return (font or '').lower() in FONT_KY_HIEU


def _cac_part_xml(doc):
    """Phần thân + header/footer (chỉ những part có XML)."""
    parts = [doc.part]
    for rel in doc.part.rels.values():
        if rel.reltype in (RT.HEADER, RT.FOOTER) and not rel.is_external:
            parts.append(rel.target_part)
    return [p for p in parts if hasattr(p, 'element')]


def _dem_track_changes(root):
    return len(root.xpath('.//w:ins[not(parent::w:rPr)] | .//w:del[not(parent::w:rPr)] | '
                          './/w:moveFrom | .//w:moveTo | .//w:rPrChange | .//w:pPrChange'))


# ==============================================================================
# KIỂM TRA THỂ THỨC
# ==============================================================================

def _mm(length):
    return round(length / 36000, 1) if length is not None else None


# ------------------------------------------------------------------------------
# Quốc hiệu, Tiêu ngữ, địa danh – ngày tháng (NĐ 30/2020, Phụ lục I, mục II)
# ------------------------------------------------------------------------------

QUOC_HIEU = 'CỘNG HÒA XÃ HỘI CHỦ NGHĨA VIỆT NAM'
TIEU_NGU = 'Độc lập - Tự do - Hạnh phúc'
MAX_DOAN_DAU = 30  # chỉ tìm ở phần đầu văn bản
NGAY_RE = re.compile(r'^\s*(?P<dd>[^,\d]+?)\s*(?P<phay>,?)\s*ngày\s*(?P<ngay>\S*?)\s*tháng\s*(?P<thang>\S*?)'
                     r'\s*năm\s*(?P<nam>\S*)\s*$', re.I)
VACH_RE = re.compile(r'[\*\-_–—=.\s]+')  # dòng chỉ có *, ---, ___: đường kẻ/phân cách (văn bản Đảng dùng *)


def _khong_dau(s):
    s = unicodedata.normalize('NFD', s.replace('Đ', 'D').replace('đ', 'd'))
    return ' '.join(''.join(c for c in s if not unicodedata.combining(c)).lower().split())


def _dau_moi(s):
    """Coi HOÀ = HÒA (kiểu bỏ dấu cũ/mới đều đúng)."""
    return unicodedata.normalize('NFC', s).replace('HOÀ', 'HÒA')


def _tieu_ngu_chuan(s):
    """Gạch nối '-' và gạch '–' (Word tự đổi khi gõ) đều được chấp nhận, có cách chữ hai bên."""
    return ' '.join(s.split()).replace(' – ', ' - ')


def _cac_dong(nc, doan, gioi_han=MAX_DOAN_DAU, chi_so=None):
    """Tách các đoạn văn bản thành DÒNG: mỗi đoạn, và mỗi lần ngắt dòng (Shift+Enter) trong đoạn.
    chi_so: chỉ xét các đoạn có chỉ số này (mặc định: gioi_han đoạn đầu).
    → list dict: idx (chỉ số đoạn), p, bd (vị trí đầu dòng trong _text của đoạn), cuoi (dòng cuối của đoạn),
    text, hien (chữ hiển thị, tính ALL CAPS), runs (run có chữ/tab), runs_chu (run có chữ khác khoảng trắng),
    ts (các w:t)."""
    out = []
    for idx in (chi_so if chi_so is not None else range(min(gioi_han, len(doan)))):
        p = doan[idx][0]
        dong = []
        cur = None
        pos = -1  # vị trí trong _text(p); mảnh '\n' giả ở đầu
        for r, c, t in [(None, None, '\n')] + _manh(p):
            pos += len(t)
            if t == '\n':
                cur = {'idx': idx, 'p': p, 'bd': pos, 'text': '', 'hien': '',
                       'runs': [], 'runs_chu': [], 'ts': []}
                dong.append(cur)
                continue
            caps = nc.dinh_dang_run(r, p)['caps']
            cur['text'] += t
            cur['hien'] += t.upper() if caps else t
            if not cur['runs'] or cur['runs'][-1] is not r:
                cur['runs'].append(r)
            if t.strip() and (not cur['runs_chu'] or cur['runs_chu'][-1] is not r):
                cur['runs_chu'].append(r)
            if c.tag == qn('w:t'):
                cur['ts'].append(c)
        for i, d in enumerate(dong):
            d['cuoi'] = i == len(dong) - 1
            d['hien'] = ' '.join(d['hien'].split())
        out += dong
    return out


def _la_in_hoa(d):
    return all(c.isupper() for c in d['hien'] if c.isalpha())


TIEU_DE_DANG = 'ĐẢNG CỘNG SẢN VIỆT NAM'


def tim_dau_van_ban(nc, doan):
    """→ (các dòng, chỉ số dòng Quốc hiệu, Tiêu ngữ, địa danh – ngày tháng, [chỉ số dòng tên cơ quan],
    chỉ số dòng tiêu đề "ĐẢNG CỘNG SẢN VIỆT NAM" — văn bản Đảng theo HD 05-HD/VPTW, thay cho Quốc hiệu)."""
    dong = _cac_dong(nc, doan)
    qh = tn = ng = dg = None
    for i, d in enumerate(dong):
        t = d['text'].strip()
        k = _khong_dau(t)
        if qh is None and 'cong hoa xa hoi chu nghia viet nam' in k:
            qh = i
        elif dg is None and k == 'dang cong san viet nam':
            dg = i
        elif tn is None and all(x in k for x in ('doc lap', 'tu do', 'hanh phuc')):
            tn = i
        elif ng is None and len(t) < 100 and NGAY_RE.match(t):
            ng = i
    neo = qh if qh is not None else dg  # tên cơ quan nằm ở ô bên trái dòng này
    return dong, qh, tn, ng, (_tim_ten_co_quan(dong, neo) if neo is not None else []), dg


def loai_van_ban(doc):
    """'hanh_chinh' (có Quốc hiệu, NĐ 30), 'dang' (tiêu đề ĐẢNG CỘNG SẢN VIỆT NAM, HD 05) hoặc None."""
    _, qh, _, _, _, dg = tim_dau_van_ban(NguCanh(doc), list(_iter_doan(doc.element.body)))
    return 'hanh_chinh' if qh is not None else ('dang' if dg is not None else None)


def _tim_ten_co_quan(dong, qh):
    """Dòng tên cơ quan: các dòng trong ô bên trái Quốc hiệu (cùng dòng bảng), dừng ở dòng "Số:" / "V/v",
    bỏ dòng trống và dòng kẻ. Quốc hiệu không nằm trong bảng → []."""
    tc = dong[qh]['p'].xpath('ancestor::w:tc[1]')
    if not tc:
        return []
    tr = tc[0].getparent()
    o = tr.findall(qn('w:tc'))
    if not o or o[0] is tc[0]:
        return []
    # Ô bên trái của dòng Quốc hiệu và của các dòng bảng tiếp theo (mỗi dòng tên cơ quan có thể nằm ở một hàng)
    hang = [tr] + [x for x in tr.itersiblings(qn('w:tr'))]
    o_trai = {h.findall(qn('w:tc'))[0] for h in hang if h.findall(qn('w:tc'))}
    out = []
    for i, d in enumerate(dong):
        if not set(d['p'].xpath('ancestor::w:tc[1]')) & o_trai:
            continue
        t = d['text'].strip()
        if not t or VACH_RE.fullmatch(t):
            continue
        if _khong_dau(t).startswith(('so:', 'so ', 'v/v')):
            break
        out.append(i)
    return out


def _cot_bang(p):
    """(bảng, số thứ tự cột) của đoạn trong bảng; None nếu ngoài bảng."""
    tc = p.xpath('ancestor::w:tc[1]')
    if not tc:
        return None
    tr = tc[0].getparent()
    return tr.getparent(), tr.findall(qn('w:tc')).index(tc[0])


def _phan_ten_co_quan(nc, dong, ds):
    """Tách các dòng tên cơ quan thành (chủ quản, ban hành): dòng ban hành = các dòng in đậm cuối khối;
    không dòng nào đậm → dòng cuối."""
    dam = [bool(dong[i]['runs_chu']) and all(nc.dinh_dang_run(r, dong[i]['p'])['b'] for r in dong[i]['runs_chu'])
           for i in ds]
    k = len(ds)
    while k > 0 and dam[k - 1]:
        k -= 1
    if k == len(ds):  # không dòng nào đậm → dòng cuối là ban hành (dòng nào cũng đậm → cả khối là ban hành)
        k = len(ds) - 1
    # Dòng bắt đầu bằng "VÀ …" là phần tiếp của dòng trên (NGÂN HÀNG NÔNG NGHIỆP / VÀ PHÁT TRIỂN NÔNG THÔN…)
    while 0 < k < len(ds) and _khong_dau(dong[ds[k]]['text'].strip()).startswith('va '):
        k += 1
    if k >= len(ds):
        k = len(ds) - 1
    return ds[:k], ds[k:]


def _kt_dinh_dang(nc, d, ten, lo, hi, dam, nghieng, can_giua=True):
    loi = []
    p, runs = d['p'], d['runs_chu']
    sai = sorted({c for c in (nc.co_chu(r, p) for r in runs) if not lo <= c <= hi})
    if sai:
        loi.append(f'{ten}: cỡ chữ {", ".join(f"{c:g}" for c in sai)} pt — cần {lo}–{hi}')
    f = [nc.dinh_dang_run(r, p) for r in runs]
    if dam and not all(x['b'] for x in f):
        loi.append(f'{ten}: chưa in đậm')
    if not dam and any(x['b'] for x in f):
        loi.append(f'{ten}: không in đậm')
    if nghieng and not all(x['i'] for x in f):
        loi.append(f'{ten}: chưa viết nghiêng')
    if not nghieng and any(x['i'] for x in f):
        loi.append(f'{ten}: không viết nghiêng (kiểu chữ đứng)')
    if can_giua and nc.can_le(p) != 'center':
        loi.append(f'{ten}: chưa căn giữa')
    return loi


def _gach_chan(nc, d, runs):
    """→ 'ok' (gạch chân đơn hết), 'khong_lien' (gạch chân kiểu khác), None (không gạch chân hết)."""
    u = [nc.tim(nc.chuoi_rpr(r, d['p']), 'w:u', 'w:val') for r in runs]
    if runs and all(x is not None and x.get(qn('w:val')) != 'none' for x in u):
        return 'ok' if {x.get(qn('w:val')) for x in u} == {'single'} else 'khong_lien'
    return None


def _duong_ke(nc, dong, i):
    """Có đường kẻ dưới dòng i không → 'ok' | 'khong_lien' | 'thieu'. Chấp nhận: gạch chân chữ; viền dưới
    đoạn (nếu là dòng cuối của đoạn); dòng ngay sau là ___ / --- / * hoặc khoảng trắng gạch chân;
    hình vẽ (line) trong cùng ô bảng hoặc trong đoạn / đoạn kế tiếp."""
    d = dong[i]
    kq = _gach_chan(nc, d, d['runs_chu'])
    if kq:
        return kq
    if d['cuoi']:
        bd = nc.tim(nc.chuoi_ppr(d['p']), 'w:pBdr')
        duoi = bd.find(qn('w:bottom')) if bd is not None else None
        if duoi is not None and duoi.get(qn('w:val')) not in (None, 'nil', 'none'):
            return 'ok' if duoi.get(qn('w:val')) == 'single' else 'khong_lien'
    tc = d['p'].xpath('ancestor::w:tc[1]')
    vung = [tc[0]] if tc else [d['p']] + [x['p'] for x in dong[i + 1:i + 3]]
    if any(v.xpath('.//*[local-name()="drawing" or local-name()="pict"]') for v in vung):
        return 'ok'
    for x in dong[i + 1:i + 3]:
        t = x['text'].strip()
        if not t:
            if x['runs'] and _gach_chan(nc, x, x['runs']):
                return 'ok'  # dòng khoảng trắng/tab được gạch chân
            bd = nc.tim(nc.chuoi_ppr(x['p']), 'w:pBdr') if x['cuoi'] else None
            duoi = bd.find(qn('w:bottom')) if bd is not None else None
            if duoi is not None and duoi.get(qn('w:val')) not in (None, 'nil', 'none'):
                return 'ok' if duoi.get(qn('w:val')) == 'single' else 'khong_lien'  # đoạn trống có viền dưới
            continue
        if not VACH_RE.fullmatch(t):
            return 'thieu'
        # ___ (nét liền) và * (văn bản Đảng) đạt; dãy gạch nối / chấm ("-------") là nét đứt
        return 'ok' if re.fullmatch(r'[*_\s]+', t) else 'khong_lien'
    return 'thieu'


def _dong_vach_dut(dong, i):
    """Chỉ số dòng "-------" (nét đứt) ngay dưới dòng i, hoặc None — xóa khi đã thay bằng gạch chân."""
    for j in range(i + 1, min(i + 3, len(dong))):
        t = dong[j]['text'].strip()
        if t:
            return j if VACH_RE.fullmatch(t) and not re.fullmatch(r'[*_\s]+', t) else None
    return None


def _kt_duong_ke(nc, dong, i, ten):
    kq = _duong_ke(nc, dong, i)
    if kq == 'khong_lien':
        return [f'Đường kẻ dưới {ten} phải là nét liền']
    return [f'Thiếu đường kẻ ngang (gạch dưới) dưới {ten}'] if kq == 'thieu' else []


def _kt_ngay_thang(t):
    """Lỗi chữ của dòng địa danh – ngày tháng (không xét định dạng)."""
    m = NGAY_RE.match(t)
    loi = []
    if not m.group('phay'):
        loi.append('Ngày tháng: thiếu dấu phẩy sau địa danh')
    tu = m.group('dd').split()
    if any(w[:1].islower() for w in tu):
        loi.append('Ngày tháng: chữ cái đầu của địa danh phải viết hoa')
    elif len(''.join(tu)) > 3 and ''.join(tu).isupper():
        loi.append('Ngày tháng: địa danh viết chữ in thường (chỉ viết hoa chữ cái đầu)')
    ngay, thang = m.group('ngay'), m.group('thang')
    if ngay.isdigit() and int(ngay) < 10 and len(ngay) == 1:
        loi.append(f'Ngày nhỏ hơn 10 phải thêm số 0: ngày 0{ngay}')
    if thang.isdigit():
        if int(thang) in (1, 2) and len(thang) == 1:
            loi.append(f'Tháng 1, 2 phải thêm số 0: tháng 0{thang}')
        elif 3 <= int(thang) <= 9 and len(thang) == 2:
            loi.append(f'Tháng {int(thang)} không ghi số 0 phía trước')
    return loi


def _muc(key, nhom, idxs, mo_ta, sua_duoc=True, cho=None):
    """Một mục lỗi: key = mã để chọn sửa; idxs = các đoạn liên quan (tô trên bản xem trước);
    cho: [[đoạn, bắt đầu, kết thúc, mô tả]] — lỗi nằm ở chỗ cụ thể: chỉ tô chỗ đó, không tô cả đoạn."""
    m = {'key': key, 'nhom': nhom, 'idxs': sorted(set(idxs)), 'mo_ta': mo_ta, 'sua_duoc': sua_duoc}
    if cho:
        m['cho'] = cho
    return m


def _kiem_tra_dau_van_ban(nc, doan):
    """→ (các mục lỗi nhóm 'dau', {chỉ số đoạn thuộc phần đầu}). Mỗi vai trò (Quốc hiệu, Tiêu ngữ, tên cơ quan,
    ngày tháng) là MỘT mục sửa; lỗi không tự sửa an toàn được (chữ lạ, sai vị trí) tách thành mục ':tay'."""
    dong, qh, tn, ng, co_quan, dg = tim_dau_van_ban(nc, doan)
    dang = qh is None and dg is not None  # văn bản Đảng (HD 05-HD/VPTW): tiêu đề Đảng thay Quốc hiệu, không có Tiêu ngữ
    out = []
    dau = {dong[i]['idx'] for i in (qh, tn, ng, dg, *co_quan) if i is not None}
    # HD 05: chỉ kiểm tra những điểm chắc chắn (in hoa, đậm, căn giữa, dấu *, ngày tháng nghiêng), không xét cỡ chữ
    co_qh, co_tn = ((0, 99), (0, 99)) if dang else ((12, 13), (13, 14))

    def them(key, ids, mo_ta, sua_duoc=True):
        if mo_ta:
            out.append(_muc(key, 'dau', [dong[i]['idx'] for i in ids], mo_ta, sua_duoc))

    if qh is None and not dang:
        if tn is not None:
            them('dau:thieu_qh', [tn], [f'Thiếu Quốc hiệu "{QUOC_HIEU}" phía trên Tiêu ngữ'], False)
        return out, dau
    if dang:
        d = dong[dg]
        them('dau:dang', [dg], ([] if _la_in_hoa(d) else [f'Tiêu đề "{TIEU_DE_DANG}": viết chữ in hoa'])
             + _kt_dinh_dang(nc, d, f'Tiêu đề "{TIEU_DE_DANG}"', *co_qh, True, False))
    else:
        d = dong[qh]
        sua, tay = [], []
        if _dau_moi(d['hien']) != QUOC_HIEU:
            if _dau_moi(d['hien'].upper()) == QUOC_HIEU:
                sua.append('Quốc hiệu: chưa viết in hoa')
            else:
                msg = f'Quốc hiệu viết chưa đúng — đúng là: {QUOC_HIEU}'
                (sua if _khong_dau(d['text']) == _khong_dau(QUOC_HIEU) else tay).append(msg)
        them('dau:qh', [qh], sua + _kt_dinh_dang(nc, d, 'Quốc hiệu', *co_qh, True, False))
        them('dau:qh:tay', [qh], tay, False)

    if co_quan:
        chu_quan, ban_hanh = _phan_ten_co_quan(nc, dong, co_quan)
        ds = []
        for i in chu_quan:
            ds += ([] if _la_in_hoa(dong[i]) else ['Tên cơ quan chủ quản: viết chữ in hoa']) \
                + _kt_dinh_dang(nc, dong[i], 'Tên cơ quan chủ quản', *co_qh, False, False)
        if any(_gach_chan(nc, dong[i], dong[i]['runs_chu']) for i in co_quan[:-1]):
            ds.append('Tên cơ quan: chỉ gạch dưới dòng cuối (tên cơ quan ban hành), các dòng trên không gạch chân')
        for i in ban_hanh:
            ds += ([] if _la_in_hoa(dong[i]) else ['Tên cơ quan ban hành: viết chữ in hoa']) \
                + _kt_dinh_dang(nc, dong[i], 'Tên cơ quan ban hành', *co_qh, True, False)
        if not dang:
            ds += _kt_duong_ke(nc, dong, ban_hanh[-1], 'tên cơ quan ban hành')
        them('dau:co_quan', co_quan, list(dict.fromkeys(ds)))
        if dang and _duong_ke(nc, dong, ban_hanh[-1]) == 'thieu':
            them('dau:co_quan:tay', [ban_hanh[-1]], ['Thiếu dấu sao (*) dưới tên cơ quan ban hành (HD 05)'], False)

    if dang:
        pass  # văn bản Đảng không có Tiêu ngữ
    elif tn is None:
        them('dau:thieu_tn', [qh], [f'Thiếu Tiêu ngữ "{TIEU_NGU}" dưới Quốc hiệu'], False)
    else:
        d = dong[tn]
        sua, tay = [], []
        cot = _cot_bang(dong[qh]['p'])  # chỉ xét các dòng cùng cột bảng (cột trái là tên cơ quan)
        if tn < qh or any(x['text'].strip() for x in dong[qh + 1:tn] if _cot_bang(x['p']) == cot):
            tay.append('Tiêu ngữ phải nằm ngay dưới Quốc hiệu')
        hien = d['hien']
        if _tieu_ngu_chuan(hien) != TIEU_NGU:
            chuan = re.sub(r'\s*[-–—]\s*', ' - ', hien)
            if hien.isupper():
                msg = 'Tiêu ngữ viết chữ in thường, chỉ viết hoa chữ cái đầu mỗi cụm từ'
            elif '—' in hien:
                msg = 'Tiêu ngữ: giữa các cụm từ dùng gạch nối (-), không dùng gạch dài (—)'
            elif chuan == TIEU_NGU:
                msg = 'Tiêu ngữ: giữa các cụm từ có gạch nối (-) và cách chữ hai bên'
            elif chuan.lower() == TIEU_NGU.lower():
                msg = f'Tiêu ngữ: viết hoa chữ cái đầu mỗi cụm từ — {TIEU_NGU}'
            else:
                msg = f'Tiêu ngữ viết chưa đúng — đúng là: {TIEU_NGU}'
            an_toan = _khong_dau(re.sub(r'\s*[-–—]\s*', ' - ', d['text'])) == _khong_dau(TIEU_NGU)
            (sua if an_toan else tay).append(msg)
        sua += _kt_dinh_dang(nc, d, 'Tiêu ngữ', 13, 14, True, False) + _kt_duong_ke(nc, dong, tn, 'Tiêu ngữ')
        them('dau:tn', [tn], sua)
        them('dau:tn:tay', [tn], tay, False)

    if ng is not None:
        d = dong[ng]
        ds = _kt_ngay_thang(d['text'])
        if any(nc.dinh_dang_run(r, d['p'])['caps'] for r in d['runs_chu']):
            ds.append('Ngày tháng: viết chữ in thường')
        them('dau:ng', [ng], ds + _kt_dinh_dang(nc, d, 'Địa danh, ngày tháng', *co_tn, False, True))
    return out, dau


# Nhóm lỗi (hiển thị theo thứ tự này ở bảng kết quả)
NHOM = {
    'chung': 'Lỗi chung (khổ giấy, lề, ghi chú, track changes)',
    'dau': 'Phần đầu văn bản (Quốc hiệu / tiêu đề Đảng, Tiêu ngữ, tên cơ quan, ngày tháng, khẩn/mật)',
    'font': 'Font chữ',
    'co_chu': 'Cỡ chữ đoạn nội dung',
    'can_le': 'Căn đều, thụt đầu dòng',
    'gian_dong': 'Giãn dòng, cách đoạn',
    'dau_cau': 'Dấu câu, khoảng trắng',
    'viet_hoa': 'Viết hoa đầu câu, đầu đoạn',
    'thong_nhat': 'Thống nhất cách viết trong văn bản',
    'khoi': 'Tên loại, trích yếu, nơi nhận',
    'markdown': 'Ký tự Markdown do AI sinh ra (**, ##)',
}


def kiem_tra(doc):
    """Danh sách mục lỗi thể thức: [{key, nhom, idxs, mo_ta: [..], sua_duoc}]. Chỉ số đoạn khớp với id
    trong render_html. Truyền các key muốn sửa vào chuan_hoa()."""
    nc = NguCanh(doc)
    out = []

    kho, le = [], []
    for i, s in enumerate(doc.sections, 1):
        ten = f'Phần {i}: ' if len(doc.sections) > 1 else ''
        w, h = sorted([_mm(s.page_width) or 0, _mm(s.page_height) or 0])
        if abs(w - 210) > 1 or abs(h - 297) > 1:
            kho.append(f'{ten}Khổ giấy {w:g}×{h:g} mm — cần A4 (210×297 mm)'.replace('.', ','))
        for attr, (ten_le, lo, hi, _) in LE.items():
            v = _mm(getattr(s, attr))
            if v is not None and not (lo - 0.5 <= v <= hi + 0.5):
                le.append(f'{ten}Lề {ten_le} {v:g} mm — cần {lo}–{hi} mm'.replace('.', ','))
    if kho:
        out.append(_muc('kho_giay', 'chung', [], kho))
    if le:
        out.append(_muc('le', 'chung', [], le))
    so_cmt = len(doc.element.xpath('.//w:commentReference'))
    if so_cmt:
        out.append(_muc('ghi_chu', 'chung', [], [f'Còn {so_cmt} ghi chú (comment)']))
    so_tc = sum(_dem_track_changes(p.element) for p in _cac_part_xml(doc))
    if so_tc:
        out.append(_muc('track_changes', 'chung', [], [f'Còn {so_tc} thay đổi chưa chấp nhận (track changes)']))
    cp = doc.core_properties
    meta = [x for x in (cp.author, cp.last_modified_by) if x]
    if meta:
        out.append(_muc('metadata', 'chung', [], [f'Metadata còn tên người soạn/sửa: {", ".join(sorted(set(meta)))}']))

    doan = list(_iter_doan(doc.element.body))
    loi_dau, dau = _kiem_tra_dau_van_ban(nc, doan)
    out += loi_dau
    thut_dong = {1.0: [], 1.27: []}  # đoạn nội dung thụt đúng, theo mức thụt

    for idx, (p_el, trong_bang) in enumerate(doan):
        text = _text(p_el)
        if not text.strip():
            continue

        def them(loai, nhom, msg):
            out.append(_muc(f'{loai}:{idx}', nhom, [idx], [msg]))

        runs = [r for r in _runs(p_el) if ''.join(r.xpath('./w:t/text()')).strip()]
        sai_font = sorted({nc.font(r, p_el) for r in runs} - {FONT_CHUAN})
        sai_font = [f for f in sai_font if not _la_ky_hieu(f) and not loai_font_cu(f)]  # font cũ: mục 'font_cu'
        if sai_font:
            them('font', 'font', 'Font chữ: ' + ', '.join(sai_font))
        if MARKDOWN_RE.search(text):
            them('markdown', 'markdown', 'Còn ký tự Markdown (**, #)')
        if idx in dau or not nc.la_noi_dung(p_el, trong_bang):
            continue
        sai_co = sorted({nc.co_chu(r, p_el) for r in runs} - {13.0, 13.5, 14.0})
        if sai_co:
            them('co_chu', 'co_chu', 'Cỡ chữ ' + ', '.join(f'{c:g}' for c in sai_co)
                 + f' pt — cần {CO_CHU_MIN}–{CO_CHU_MAX}')
        if nc.can_le(p_el) not in ('both', 'distribute'):
            them('can_deu', 'can_le', 'Chưa căn đều hai bên')
        # Thụt lề (kể cả đoạn đánh số / gạch đầu dòng tự động: thụt lề lấy từ định nghĩa danh sách)
        td = nc.thut_dong_cm(p_el)
        trai, phai = _le_doan_cm(nc, p_el)
        loi = []
        if abs(trai) > 0.05:
            loi.append(f'Cả đoạn bị thụt lề trái {trai:.2f} cm')
        if abs(phai) > 0.05:
            loi.append(f'Đoạn bị thụt lề phải {phai:.2f} cm')
        if td < 0:
            loi.append(f'Thụt treo (hanging) {-td:.2f} cm')
        elif not any(abs(td - x) <= 0.05 for x in THUT_DONG_CM):
            loi.append(f'Thụt đầu dòng {td:.2f} cm' if td else 'Chưa thụt đầu dòng')
        # Xét đồng đều theo mức thụt SAU khi sửa: mức đúng được giữ, mức sai / thụt treo được đặt 1,27 cm
        thut_dong[1.0 if abs(td - 1.0) <= 0.05 else 1.27].append(idx)
        if loi:
            them('thut_dong', 'can_le', ('Đoạn đánh số/gạch đầu dòng tự động: ' if nc.co_danh_so(p_el) else '')
                 + '; '.join(loi).replace('.', ',') + ' — đoạn nội dung sát lề, thụt đầu dòng 1 hoặc 1,27 cm')
        kieu, gt = nc.gian_dong(p_el)
        if kieu == 'auto' and not (0.99 <= gt <= 1.51):
            them('gian_dong', 'gian_dong', f'Giãn dòng {gt:.2f} — cần từ 1 (single) đến 1,5 dòng'.replace('.', ','))
        elif kieu != 'auto' and gt < 15:
            them('gian_dong', 'gian_dong', f'Giãn dòng cố định {gt:g} pt — cần từ 15 pt')
        if nc.khoang_doan(p_el) < 6:
            them('khoang_doan', 'gian_dong', 'Khoảng cách giữa các đoạn dưới 6 pt')

    # Thụt đầu dòng 1 cm và 1,27 cm đều đúng, nhưng dùng lẫn thì các đoạn thụt không thẳng hàng
    if thut_dong[1.0] and thut_dong[1.27]:
        dich = 1.0 if len(thut_dong[1.0]) > len(thut_dong[1.27]) else 1.27
        lech = thut_dong[1.27 if dich == 1.0 else 1.0]
        out.append(_muc(f'thut_dong_deu:{dich:g}', 'can_le', lech, [
            f'Thụt đầu dòng không đồng đều: {len(thut_dong[1.0])} đoạn 1 cm, {len(thut_dong[1.27])} đoạn 1,27 cm — '
            f'thống nhất theo {dich:g} cm'.replace('1.27', '1,27')]))

    from .the_thuc_them import kiem_tra_them  # số trang, dấu câu, viết hoa, thống nhất, khẩn/mật
    return out + kiem_tra_them(doc, nc, doan, dau)


def _le_doan_cm(nc, p_el):
    """(thụt lề trái, thụt lề phải) của đoạn, cm."""
    trai = nc.thuoc_tinh_p(p_el, 'w:ind', 'w:left') or nc.thuoc_tinh_p(p_el, 'w:ind', 'w:start')
    phai = nc.thuoc_tinh_p(p_el, 'w:ind', 'w:right') or nc.thuoc_tinh_p(p_el, 'w:ind', 'w:end')
    return (int(trai) / 567 if trai else 0.0), (int(phai) / 567 if phai else 0.0)


def loi_theo_doan(muc):
    """{chỉ số đoạn: [mô tả lỗi]} — để tô các đoạn lỗi trên bản xem trước."""
    out = {}
    for m in muc:
        if m.get('cho'):
            continue  # tô đúng chỗ — xem cho_loi()
        for i in m['idxs']:
            out.setdefault(i, []).extend(m['mo_ta'])
    return out


def cho_loi(muc):
    """{chỉ số đoạn: [{'start', 'end', 'loi': mô tả}]} — các chỗ lỗi cụ thể (dấu câu, viết hoa) để tô trên
    bản xem trước, thay vì tô cả đoạn."""
    out = {}
    for m in muc:
        for i, a, b, mt in m.get('cho', ()):
            out.setdefault(i, []).append({'start': a, 'end': b, 'loi': mt})
    return out


# ==============================================================================
# LÀM SẠCH: ghi chú, track changes, metadata
# ==============================================================================

# Thứ tự phần tử con của w:pPr theo schema OOXML — Word báo file lỗi nếu sai thứ tự
THU_TU_PPR = ('pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd '
              'tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi '
              'adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc '
              'textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange').split()


def chen_ppr(ppr, el):
    """Chèn el vào w:pPr đúng vị trí theo schema (trước phần tử con đầu tiên đứng sau nó)."""
    vt = THU_TU_PPR.index(el.tag.split('}')[1])
    for c in ppr:
        ten = c.tag.split('}')[1] if isinstance(c.tag, str) else ''
        if ten in THU_TU_PPR and THU_TU_PPR.index(ten) > vt:
            c.addprevious(el)
            return el
    ppr.append(el)
    return el


def _go_vo(el):
    """Thay thẻ bằng các thẻ con của nó (dùng khi chấp nhận w:ins)."""
    parent = el.getparent()
    i = parent.index(el)
    for child in list(el):
        parent.insert(i, child)
        i += 1
    parent.remove(el)


def _xoa(el):
    if el.getparent() is not None:
        el.getparent().remove(el)


def _chap_nhan_thay_doi(root):
    # Dòng bảng bị xóa → xóa cả dòng
    for tr in root.xpath('.//w:tr[w:trPr/w:del]'):
        _xoa(tr)
    # Đoạn bị xóa hết (dấu đoạn bị xóa và không còn chữ) → xóa đoạn
    for p in root.xpath('.//w:p[w:pPr/w:rPr/w:del]'):
        if not _text(p).strip() and not p.xpath('.//w:drawing | .//w:tbl'):
            _xoa(p)
    for el in root.xpath('.//w:del[not(parent::w:rPr)][not(parent::w:trPr)] | .//w:moveFrom'):
        _xoa(el)
    for el in root.xpath('.//w:ins[not(parent::w:rPr)][not(parent::w:trPr)] | .//w:moveTo'):
        _go_vo(el)
    for el in root.xpath(
            './/w:rPr/w:ins | .//w:rPr/w:del | .//w:trPr/w:ins | .//w:trPr/w:del | '
            './/w:rPrChange | .//w:pPrChange | .//w:sectPrChange | .//w:tblPrChange | '
            './/w:tblGridChange | .//w:trPrChange | .//w:tcPrChange | .//w:numberingChange | '
            './/w:cellIns | .//w:cellDel | .//w:moveFromRangeStart | .//w:moveFromRangeEnd | '
            './/w:moveToRangeStart | .//w:moveToRangeEnd'):
        _xoa(el)


def _xoa_ghi_chu(root):
    for el in root.xpath('.//w:commentRangeStart | .//w:commentRangeEnd'):
        _xoa(el)
    for ref in root.xpath('.//w:commentReference'):
        r = ref.getparent()
        _xoa(ref)
        if r.tag == qn('w:r') and all(c.tag == qn('w:rPr') for c in r):
            _xoa(r)


def _xoa_metadata(doc):
    cp = doc.core_properties
    for attr in ('author', 'last_modified_by', 'comments', 'keywords', 'subject', 'category'):
        setattr(cp, attr, '')
    cp.revision = 1
    for part in doc.part.package.iter_parts():
        if str(part.partname) == '/docProps/app.xml':
            root = etree.fromstring(part.blob)
            for tag in ('Company', 'Manager'):
                for el in root.iter(NS_APP + tag):
                    el.text = ''
            # app.xml được python-docx giữ dạng blob, không có API sửa
            part._blob = etree.tostring(root, xml_declaration=True, encoding='UTF-8', standalone=True)


def chap_nhan_track_changes(doc):
    for part in _cac_part_xml(doc):
        _chap_nhan_thay_doi(part.element)
    tr = doc.settings.element.find(qn('w:trackRevisions'))
    if tr is not None:
        _xoa(tr)


def xoa_ghi_chu(doc):
    for part in _cac_part_xml(doc):
        _xoa_ghi_chu(part.element)
    for rid, rel in list(doc.part.rels.items()):
        if rel.reltype in COMMENT_RELTYPES:
            doc.part.drop_rel(rid)


# ==============================================================================
# CHUẨN HÓA
# ==============================================================================

def _tach_run_theo_dong(p):
    """Tách run có ngắt dòng (Shift+Enter) ở giữa thành nhiều run (chép định dạng), để sửa định dạng một
    dòng không lan sang dòng khác. Hình thức hiển thị không đổi."""
    for r in list(_runs(p)):
        noi_dung = [c for c in r if c.tag != qn('w:rPr')]
        nhom, cur = [], []
        for c in noi_dung:
            if c.tag in NGAT_DONG and cur:
                nhom.append(cur)
                cur = []
            cur.append(c)
        nhom.append(cur)
        if len(nhom) < 2:
            continue
        cha, vi_tri = r.getparent(), r.getparent().index(r)
        for k, ds in enumerate(nhom[1:], 1):
            moi = copy.deepcopy(r)
            for c in list(moi):
                if c.tag != qn('w:rPr'):
                    moi.remove(c)
            for c in ds:
                moi.append(c)  # chuyển (không chép) phần tử sang run mới
            cha.insert(vi_tri + k, moi)


def _dat_text_dong(d, text):
    """Thay chữ của MỘT dòng (giữ định dạng w:t đầu của dòng); các dòng khác trong đoạn giữ nguyên."""
    if d['ts']:
        d['ts'][0].text = text
        d['ts'][0].set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')
        for t in d['ts'][1:]:
            t.text = ''


def _sua_dinh_dang(nc, d, lo, hi, mac_dinh, dam, nghieng, in_hoa=None, gach_duoi=False, bo_gach=False):
    """Sửa định dạng các run của MỘT dòng: cỡ chữ (ngoài lo–hi → mac_dinh), đậm, nghiêng, in hoa, gạch chân;
    căn giữa đoạn. → có sửa không."""
    sua = False
    for r in d['runs']:
        f = Run(r, None).font
        fd = nc.dinh_dang_run(r, d['p'])
        if not lo <= nc.co_chu(r, d['p']) <= hi:
            f.size, sua = Pt(mac_dinh), True
        if fd['b'] != dam:
            f.bold, sua = dam, True
        if fd['i'] != nghieng:
            f.italic, sua = nghieng, True
        if in_hoa is not None and fd['caps'] != in_hoa:
            f.all_caps, sua = in_hoa, True
        if gach_duoi:
            f.underline, sua = True, True
        elif bo_gach and fd['u']:  # tên cơ quan chủ quản không gạch chân
            f.underline, sua = False, True
    if nc.can_le(d['p']) != 'center':
        Paragraph(d['p'], None).alignment = WD_ALIGN_PARAGRAPH.CENTER
        sua = True
    return sua


def _chuan_dau_van_ban(doc, co_chu, vai_tro=('qh', 'tn', 'co_quan', 'ng', 'dang')):
    """Sửa Quốc hiệu (qh), Tiêu ngữ (tn), tên cơ quan (co_quan), địa danh – ngày tháng (ng), tiêu đề Đảng
    (dang) theo NĐ 30 / HD 05, theo TỪNG DÒNG; chỉ các vai trò trong vai_tro. Chỉ viết lại chữ khi dòng chỉ
    khác mẫu chuẩn về dấu/hoa-thường/gạch nối — có nội dung khác thì chỉ sửa định dạng, không ghi đè.
    Văn bản Đảng: không đổi cỡ chữ (chưa đối chiếu đủ HD 05). → số chỗ đã sửa."""
    nc = NguCanh(doc)
    doan = list(_iter_doan(doc.element.body))
    for p, _ in doan[:MAX_DOAN_DAU]:
        _tach_run_theo_dong(p)
    dong, qh, tn, ng, co_quan, dg = tim_dau_van_ban(nc, doan)
    dang = qh is None and dg is not None
    qh = qh if 'qh' in vai_tro else None
    tn = tn if 'tn' in vai_tro and not dang else None
    ng = ng if 'ng' in vai_tro else None
    dg = dg if 'dang' in vai_tro and dang else None
    co_quan = co_quan if 'co_quan' in vai_tro else []
    co_tn = co_chu or 14              # Tiêu ngữ, ngày tháng: 13–14 (theo cỡ chữ nội dung)
    co_qh = 12 if co_tn == 13 else 13  # Quốc hiệu, tên cơ quan: 12–13
    lo_qh, hi_qh, lo_tn, hi_tn = (0, 99, 0, 99) if dang else (12, 13, 13, 14)
    dem = 0
    if dg is not None:
        d = dong[dg]
        dem += _sua_dinh_dang(nc, d, 0, 99, co_qh, True, False, in_hoa=None if _la_in_hoa(d) else True)
    if qh is not None:
        d = dong[qh]
        if _dau_moi(d['hien']) != QUOC_HIEU and _khong_dau(d['text']) == _khong_dau(QUOC_HIEU):
            _dat_text_dong(d, QUOC_HIEU)
            dem += 1
        dem += _sua_dinh_dang(nc, d, 12, 13, co_qh, True, False)
    if co_quan:
        chu_quan, ban_hanh = _phan_ten_co_quan(nc, dong, co_quan)
        for i in chu_quan:
            dem += _sua_dinh_dang(nc, dong[i], lo_qh, hi_qh, co_qh, False, False,
                                  in_hoa=None if _la_in_hoa(dong[i]) else True, bo_gach=True)
        thieu_ke = not dang and _duong_ke(nc, dong, ban_hanh[-1]) != 'ok'  # văn bản Đảng dùng dấu *: sửa tay
        j = _dong_vach_dut(dong, ban_hanh[-1]) if thieu_ke else None
        if j is not None:
            _dat_text_dong(dong[j], '')  # bỏ dòng "-------", thay bằng gạch chân chữ
        for i in ban_hanh:  # đường kẻ chỉ ở dòng cuối: bỏ gạch chân các dòng trên
            dem += _sua_dinh_dang(nc, dong[i], lo_qh, hi_qh, co_qh, True, False,
                                  in_hoa=None if _la_in_hoa(dong[i]) else True,
                                  gach_duoi=thieu_ke and i == ban_hanh[-1], bo_gach=i != ban_hanh[-1])
    if tn is not None:
        d = dong[tn]
        sua = False
        if _tieu_ngu_chuan(d['hien']) != TIEU_NGU and \
                _khong_dau(re.sub(r'\s*[-–—]\s*', ' - ', d['text'])) == _khong_dau(TIEU_NGU):
            gach = '–' if '–' in d['text'] else '-'
            _dat_text_dong(d, TIEU_NGU.replace(' - ', f' {gach} '))
            sua = True
        thieu_ke = _duong_ke(nc, dong, tn) != 'ok'
        j = _dong_vach_dut(dong, tn) if thieu_ke else None
        if j is not None:
            _dat_text_dong(dong[j], '')  # bỏ dòng "-------", thay bằng gạch chân chữ
        dem +=_sua_dinh_dang(nc, d, 13, 14, co_tn, True, False, in_hoa=False, gach_duoi=thieu_ke) or sua
    if ng is not None:
        d = dong[ng]
        t = d['text']
        m = NGAY_RE.match(t)
        thay = []  # (bắt đầu, kết thúc, chữ mới) — sửa từ cuối lên
        ngay, thang = m.group('ngay'), m.group('thang')
        if thang.isdigit() and (int(thang) in (1, 2) and len(thang) == 1 or 3 <= int(thang) <= 9 and len(thang) == 2):
            thay.append((m.start('thang'), m.end('thang'), f'{int(thang):02d}' if int(thang) <= 2 else str(int(thang))))
        if ngay.isdigit() and int(ngay) < 10 and len(ngay) == 1:
            thay.append((m.start('ngay'), m.end('ngay'), f'0{ngay}'))
        dd = ' '.join(w[:1].upper() + (w[1:].lower() if w.isupper() else w[1:]) for w in m.group('dd').split())
        if dd != m.group('dd').strip() or not m.group('phay'):
            chu_ngay = t.lower().index('ngày', m.end('phay'))  # "địa danh  ," → "Địa Danh, " tới chữ "ngày"
            thay.append((m.start('dd'), chu_ngay, dd + ', '))
        moi = t
        for a, b, s in sorted(thay, reverse=True):
            moi = moi[:a] + s + moi[b:]
        if moi != t:
            _dat_text_dong(d, moi.strip())
            dem += 1
        dem += _sua_dinh_dang(nc, d, lo_tn, hi_tn, co_tn, False, True, in_hoa=False)
    return dem


def _dat_font(rfonts):
    for a in ('w:asciiTheme', 'w:hAnsiTheme', 'w:eastAsiaTheme', 'w:cstheme'):
        rfonts.attrib.pop(qn(a), None)
    for a in ('w:ascii', 'w:hAnsi', 'w:cs', 'w:eastAsia'):
        rfonts.set(qn(a), FONT_CHUAN)


def _font_doan(nc, p):
    """Đặt Times New Roman cho các run của một đoạn (giữ font ký hiệu/checkbox)."""
    for r in _runs(p):
        f = nc.font(r, p)
        if not _la_ky_hieu(f) and not loai_font_cu(f):  # font cũ: đổi font mà không chuyển mã sẽ ra chữ rác
            _dat_font(r.get_or_add_rPr().get_or_add_rFonts())


def _chuan_le(doc, kho=True, le=True):
    for s in doc.sections:
        w, h = s.page_width, s.page_height
        if kho and w and h and (abs(_mm(min(w, h)) - 210) > 1 or abs(_mm(max(w, h)) - 297) > 1):
            s.page_width, s.page_height = (Mm(297), Mm(210)) if w > h else (Mm(210), Mm(297))
        if le:
            for attr, (_, lo, hi, dat) in LE.items():
                v = _mm(getattr(s, attr))
                if v is None or not (lo - 0.5 <= v <= hi + 0.5):
                    setattr(s, attr, Mm(dat))


def _xoa_markdown(p_el):
    ts = p_el.xpath('.//w:t[not(ancestor::w:txbxContent)]')
    for i, t in enumerate(ts):
        cu = t.text or ''
        moi = SAO_MD_RE.sub('', cu)
        if i == 0 or not ''.join(x.text or '' for x in ts[:i]).strip():
            moi = HEADING_MD_RE.sub('', moi)
        if moi != cu:
            t.text = moi
            t.set('{http://www.w3.org/XML/1998/namespace}space', 'preserve')


def chuan_hoa(doc, chon=None, co_chu=14, hai_mat=False, qd1989=False):
    """Sửa CHỈ các mục lỗi có key trong `chon` (key lấy từ kiem_tra() trên chính văn bản này).
    chon=None → sửa mọi lỗi sửa được. co_chu: 13 hoặc 14 cho đoạn nội dung. hai_mat: bố cục in 2 mặt (lề đối xứng).
    Thứ tự: sửa theo đoạn → phần đầu → khổ giấy/lề → track changes, ghi chú, metadata (sau cùng vì chấp nhận
    track changes có thể xóa đoạn, làm lệch chỉ số đoạn)."""
    if chon is None:
        chon = {m['key'] for m in kiem_tra(doc) if m['sua_duoc']}
    chon = set(chon)
    from .the_thuc_khoi import dat_hai_mat, sua_font_cu
    if 'font_cu' in chon:  # chuyển mã trước: các bước sau đọc chữ đã là Unicode
        sua_font_cu(doc)
    nc = NguCanh(doc)
    deu = next((float(k.split(':')[1]) for k in chon if k.startswith('thut_dong_deu:')), None)
    for idx, (p, trong_bang) in enumerate(list(_iter_doan(doc.element.body))):
        if f'markdown:{idx}' in chon:
            _xoa_markdown(p)
        if f'font:{idx}' in chon:
            _font_doan(nc, p)
        para = Paragraph(p, None)
        pf = para.paragraph_format
        if f'co_chu:{idx}' in chon:
            for r in _runs(p):
                if nc.co_chu(r, p) != co_chu:
                    Run(r, para).font.size = Pt(co_chu)
        if f'can_deu:{idx}' in chon:
            para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        if f'thut_dong:{idx}' in chon:  # sát lề trái/phải, bỏ thụt treo; giữ mức thụt đúng (1 / 1,27 cm) nếu có
            td = nc.thut_dong_cm(p)
            pf.left_indent, pf.right_indent = Cm(0), Cm(0)
            pf.first_line_indent = Cm(td if any(abs(td - x) <= 0.05 for x in THUT_DONG_CM) else 1.27)
        if deu is not None and nc.la_noi_dung(p, trong_bang):
            td = nc.thut_dong_cm(p)
            if any(abs(td - x) <= 0.05 for x in THUT_DONG_CM) and abs(td - deu) > 0.05:
                pf.first_line_indent = Cm(deu)
        if f'gian_dong:{idx}' in chon:
            kieu, gt = nc.gian_dong(p)
            pf.line_spacing = 1.5 if kieu == 'auto' and gt > 1.51 else 1.0
        if f'khoang_doan:{idx}' in chon:
            pf.space_after = Pt(6)
    vai_tro = {k.split(':')[1] for k in chon if k.startswith('dau:') and k.count(':') == 1}
    if vai_tro:
        _chuan_dau_van_ban(doc, co_chu, vai_tro)
    if 'kho_giay' in chon or 'le' in chon:
        _chuan_le(doc, kho='kho_giay' in chon, le='le' in chon)
    from .the_thuc_them import sua_them
    sua_them(doc, chon, co_chu)
    if qd1989:  # chính tả theo QĐ 1989/QĐ-BGDĐT: tỉ, kì, lí, hoà, thuỷ
        from .the_thuc_them import sua_qd1989
        sua_qd1989(doc)
    if hai_mat:
        dat_hai_mat(doc)
    if 'track_changes' in chon:
        chap_nhan_track_changes(doc)
    if 'ghi_chu' in chon:
        xoa_ghi_chu(doc)
    if 'metadata' in chon:
        _xoa_metadata(doc)
    sap_thu_tu_xml(doc)
    return len(chon)


# Thứ tự phần tử con theo schema OOXML (Word không mở được file nếu sai thứ tự)
_RPR_GOC = ('rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid '
            'vanish webHidden color spacing w kern position sz szCs highlight u effect bdr shd fitText vertAlign rtl '
            'cs em lang eastAsianLayout specVanish oMath').split()
THU_TU_XML = {
    'pPr': THU_TU_PPR,
    'rPr': _RPR_GOC + ['rPrChange'],
    'rPr_doan': ['ins', 'del', 'moveFrom', 'moveTo'] + _RPR_GOC + ['rPrChange'],  # rPr của dấu đoạn (trong pPr)
    'sectPr': ('headerReference footnotePr endnotePr type pgSz pgMar paperSrc pgBorders lnNumType pgNumType cols formProt vAlign noEndnote titlePg textDirection bidi rtlGutter '
               'docGrid printerSettings sectPrChange').split(),
    'pBdr': 'top left bottom right between bar'.split(),
    'tcPr': ('cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign '
             'hideMark headers cellIns cellDel cellMerge tcPrChange').split(),
}


def sap_thu_tu_xml(doc):
    """Lớp bảo vệ trước khi lưu: sắp lại phần tử con của pPr, rPr, sectPr, pBdr, tcPr theo đúng thứ tự schema
    (kể cả chỗ sai có sẵn trong file gốc). Chỉ đổi thứ tự, không đổi nội dung. Phần tử lạ (w14:…) giữ vị trí
    tương đối ngay sau phần tử chuẩn đứng trước nó. → số phần tử đã sắp lại."""
    goc = [p.element for p in _cac_part_xml(doc)] + [doc.styles.element]
    dem = 0
    for root in goc:
        for tag in ('pPr', 'rPr', 'sectPr', 'pBdr', 'tcPr'):
            for el in root.iter(qn(f'w:{tag}')):
                kieu = 'rPr_doan' if tag == 'rPr' and el.getparent().tag == qn('w:pPr') else tag
                thu_tu = THU_TU_XML[kieu]
                con = [c for c in el if isinstance(c.tag, str)]
                hang, truoc = [], -1
                for c in con:
                    ten = c.tag.split("}")[1] if c.tag.startswith(qn("w:p")[:-1]) else None
                    ten = 'headerReference' if ten == 'footerReference' else ten  # header/footer được xen kẽ
                    truoc = thu_tu.index(ten) if ten in thu_tu else truoc
                    hang.append(truoc)
                if hang == sorted(hang):
                    continue
                for _, c in sorted(zip(hang, con), key=lambda x: x[0]):  # sort ổn định
                    el.append(c)  # lxml: append phần tử đã có = chuyển xuống cuối → được đúng thứ tự
                dem += 1
    return dem


# ==============================================================================
# XEM TRƯỚC HTML
# ==============================================================================

def _css_doan(nc, p_el):
    css = []
    jc = nc.can_le(p_el)
    css.append('text-align:' + {'both': 'justify', 'distribute': 'justify', 'center': 'center',
                                'right': 'right', 'end': 'right'}.get(jc, 'left'))
    for attr, prop in (('w:before', 'margin-top'), ('w:after', 'margin-bottom')):
        v = nc.thuoc_tinh_p(p_el, 'w:spacing', attr)
        css.append(f'{prop}:{int(v) / 20 if v else 0:g}pt')
    left = nc.thuoc_tinh_p(p_el, 'w:ind', 'w:left') or nc.thuoc_tinh_p(p_el, 'w:ind', 'w:start')
    right = nc.thuoc_tinh_p(p_el, 'w:ind', 'w:right') or nc.thuoc_tinh_p(p_el, 'w:ind', 'w:end')
    if left:
        css.append(f'margin-left:{int(left) / 20:g}pt')
    if right:
        css.append(f'margin-right:{int(right) / 20:g}pt')
    css.append(f'text-indent:{nc.thut_dong_cm(p_el):.2f}cm')
    bd = nc.tim(nc.chuoi_ppr(p_el), 'w:pBdr')
    duoi = bd.find(qn('w:bottom')) if bd is not None else None
    if duoi is not None and duoi.get(qn('w:val')) not in (None, 'nil', 'none'):  # viền dưới = đường kẻ
        kieu = {'double': 'double', 'dashed': 'dashed', 'dotted': 'dotted'}.get(duoi.get(qn('w:val')), 'solid')
        css.append(f'border-bottom:{3 if kieu == "double" else 1}px {kieu} #000')
    kieu, gt = nc.gian_dong(p_el)
    css.append(f'line-height:{gt * 1.15:.2f}' if kieu == 'auto' else f'line-height:{gt:g}pt')
    return ';'.join(css)


def _danh_dau(txt, st):
    """Bọc các đoạn chữ có gợi ý chính tả bằng <mark data-gy=id>. st: {'pos': vị trí trong đoạn, 'marks': [...]}"""
    p0, out, i = st['pos'], [], 0
    for m in st['marks']:
        a, b = max(m['start'] - p0, i), min(m['end'] - p0, len(txt))
        if a >= b:
            continue
        out.append(html.escape(txt[i:a]))
        if 'loi' in m:
            out.append(f'<mark class="vb-loi-cho" title="{html.escape(m["loi"])}">{html.escape(txt[a:b])}</mark>')
        else:
            out.append(f'<mark class="vb-goiy" data-gy="{m["id"]}">{html.escape(txt[a:b])}</mark>')
        i = b
    out.append(html.escape(txt[i:]))
    st['pos'] += len(txt)
    return ''.join(out)


def _html_run(nc, r_el, p_el, st=None):
    parts = []
    da_xoa = bool(r_el.xpath('ancestor::w:del | ancestor::w:moveFrom'))
    for c in r_el:
        if c.tag == qn('w:t') and st and not da_xoa:
            parts.append(_danh_dau(c.text or '', st))
        elif c.tag in (qn('w:t'), qn('w:delText')):
            parts.append(html.escape(c.text or ''))
        elif c.tag == qn('w:tab'):
            parts.append('<span class="vb-tab"></span>')
            if st and not da_xoa:
                st['pos'] += 1  # tab = 1 ký tự trong _text
        elif c.tag in NGAT_DONG:
            parts.append('<br>')
            if st and not da_xoa:
                st['pos'] += 1  # ngắt dòng = '\n' trong _text
        elif c.tag in (qn('w:drawing'), qn('w:pict'), qn('w:object')):
            parts.append('<span class="vb-hinh">[Hình]</span>')
        elif c.tag == qn('w:commentReference'):
            parts.append('<span class="vb-cmt" title="Ghi chú (comment)"><i class="bi bi-chat-left-text"></i></span>')
        elif c.tag == qn('w:sym'):
            parts.append('&#9633;')
    if not parts:
        return ''
    d = nc.dinh_dang_run(r_el, p_el)
    css = [f"font-family:'{html.escape(nc.font(r_el, p_el))}',serif", f'font-size:{nc.co_chu(r_el, p_el):g}pt']
    if d['b']:
        css.append('font-weight:bold')
    if d['i']:
        css.append('font-style:italic')
    deco = [x for x, on in (('underline', d['u']), ('line-through', d['strike'])) if on]
    if deco:
        css.append('text-decoration:' + ' '.join(deco))
    if d['caps']:
        css.append('text-transform:uppercase')
    if d['vert'] in ('superscript', 'subscript'):
        css.append('vertical-align:' + ('super' if d['vert'] == 'superscript' else 'sub') + ';font-size:smaller')
    out = f'<span style="{";".join(css)}">{"".join(parts)}</span>'
    if da_xoa:
        return f'<del class="vb-del">{out}</del>'
    if r_el.xpath('ancestor::w:ins | ancestor::w:moveTo'):
        return f'<ins class="vb-ins">{out}</ins>'
    return out


def _gop_danh_dau(goi_y, loi_cho):
    """Gộp chỗ gợi ý chính tả và chỗ lỗi, xếp theo vị trí, bỏ chỗ chồng lên chỗ trước (gợi ý ưu tiên)."""
    out = []
    for m in sorted(goi_y, key=lambda m: m['start']) + sorted(loi_cho, key=lambda m: m['start']):
        if not any(m['start'] < x['end'] and x['start'] < m['end'] for x in out):
            out.append(m)
    return sorted(out, key=lambda m: m['start'])


def _html_khoi(nc, container, dem, loi_doan, goi_y=None, loi_cho=None):
    """HTML các đoạn/bảng trong container. dem: [số thứ tự đoạn] — dùng chung thứ tự với _iter_doan."""
    out = []
    for child in container.iterchildren():
        if child.tag == qn('w:p'):
            idx = dem[0]
            dem[0] += 1
            marks = _gop_danh_dau(goi_y.get(idx, []) if goi_y else [], loi_cho.get(idx, []) if loi_cho else [])
            st = {'pos': 0, 'marks': marks} if marks else None
            noi_dung = ''.join(_html_run(nc, r, child, st) for r in _runs(child, bo_xoa=False)) or '&nbsp;'
            ky_hieu = nc.ky_hieu_so(child)
            if ky_hieu:  # số thứ tự / gạch đầu dòng tự động: chiếm phần thụt treo để chữ thẳng hàng như trong Word
                td = nc.thut_dong_cm(child)
                rong = f'min-width:{-td:.2f}cm;' if td < -0.1 else 'margin-right:0.3em;'
                noi_dung = f'<span class="vb-so" style="display:inline-block;{rong}">{html.escape(ky_hieu)}</span>' + noi_dung
            lop, title = 'vb-p', ''
            if loi_doan and idx in loi_doan:
                lop += ' vb-loi'
                title = f' title="{html.escape("; ".join(loi_doan[idx]))}"'
            out.append(f'<p id="vbp-{idx}" class="{lop}" style="{_css_doan(nc, child)}"{title}>{noi_dung}</p>')
        elif child.tag == qn('w:tbl'):
            rows = []
            for tr in child.findall(qn('w:tr')):
                cells = []
                for tc in tr.findall(qn('w:tc')):
                    span = tc.find(f"{qn('w:tcPr')}/{qn('w:gridSpan')}")
                    vm = tc.find(f"{qn('w:tcPr')}/{qn('w:vMerge')}")
                    attrs = f' colspan="{span.get(qn("w:val"))}"' if span is not None else ''
                    if vm is not None and vm.get(qn('w:val')) != 'restart':
                        attrs += ' class="vb-gop"'
                    cells.append(f'<td{attrs}>{_html_khoi(nc, tc, dem, loi_doan, goi_y, loi_cho)}</td>')
                rows.append('<tr>' + ''.join(cells) + '</tr>')
            out.append('<table class="vb-bang">' + ''.join(rows) + '</table>')
        elif child.tag in (qn('w:sdt'), qn('w:sdtContent'), qn('w:customXml')):
            out.append(_html_khoi(nc, child, dem, loi_doan, goi_y, loi_cho))
    return ''.join(out)


def render_html(doc, loi_doan=None, goi_y=None, loi_cho=None):
    """HTML một trang giấy (theo kích thước & lề phần đầu tiên của văn bản).
    goi_y: {chỉ số đoạn: [{'start', 'end', 'id'}]} — tô các chỗ gợi ý sửa chính tả."""
    nc = NguCanh(doc)
    s = doc.sections[0]
    w = _mm(s.page_width) or 210
    pad = ' '.join(f'{_mm(getattr(s, a)) or 20:g}mm' for a in ('top_margin', 'right_margin', 'bottom_margin', 'left_margin'))
    than = _html_khoi(nc, doc.element.body, [0], loi_doan, goi_y, loi_cho)
    return f'<div class="vb-trang" style="width:{w:g}mm;padding:{pad}">{than}</div>'
