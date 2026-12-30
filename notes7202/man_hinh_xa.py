"""
Hỗ trợ từ xa: Admin xem và điều khiển màn hình máy trạm đang mở Notes7202.

Hình và thao tác chuột, phím đi qua máy chủ trên cổng HTTPS (https.py): mỗi bên giữ một kết nối TLS, máy chủ chỉ
chuyển byte từ bên này sang bên kia, không đọc, không lưu hình. Phiên đang chạy nằm trong bộ nhớ (web và cổng HTTPS
chung một tiến trình); nhật ký ai, máy nào, lúc nào, lý do gì lưu ở bảng PhienTuXa.

Admin chỉ kết nối được vào máy vừa gửi yêu cầu hỗ trợ (cho_phep). Không có chế độ xem ngầm: máy trạm luôn báo trước, có khung đỏ và nút Dừng trong suốt phiên.
"""
import secrets
import select
import ssl
import struct
import threading
import time

from django.core.cache import cache
from django.db import connection
from django.utils import timezone

from .models import CaiDatChung, PhienTuXa

DUONG = '/notes7202/tu-xa'
BAO_TRUOC = 10              # giây máy trạm báo trước khi kết nối
CHO_KET_NOI = 60            # máy trạm không trả lời trong bấy nhiêu giây thì hủy
IM_LANG = 20                # đang nối mà một bên không gửi gì: coi như mất kết nối (hai bên đều gửi nhịp vài giây một lần)
TOI_DA_PHUT = 60
HAN_YEU_CAU = 30            # phút: yêu cầu hỗ trợ có hiệu lực, trong thời gian này Admin nối lại được nếu rớt mạng
SO_PHIEN = 3                # mỗi phiên giữ 2 chỗ trong https.SONG_SONG
LOAI_KET_THUC = b'X'        # máy chủ báo lý do kết thúc cho Admin: 1 byte loại + 4 byte độ dài + chữ UTF-8

_khoa = threading.Lock()
_phien = {}                 # id nhật ký -> _Phien


class _Dau:
    """
    Một đầu kết nối TLS, một luồng đọc và một luồng khác ghi cùng lúc. OpenSSL không cho hai luồng dùng chung một kết nối
    cùng lúc nên mỗi lần đọc/ghi đều giữ khóa, lúc phải chờ thì chờ ngoài khóa.
    """
    def __init__(self, s):
        self.s, self.khoa = s, threading.Lock()
        s.setblocking(False)

    def _lam(self, viec, cho):
        het = time.monotonic() + cho
        while True:
            try:
                with self.khoa:
                    return viec()
            except ssl.SSLWantReadError:
                doc, ghi = [self.s], []
            except ssl.SSLWantWriteError:
                doc, ghi = [], [self.s]
            con = het - time.monotonic()
            if con <= 0:
                raise TimeoutError
            select.select(doc, ghi, [], con)

    def doc(self, cho):
        return self._lam(lambda: self.s.recv(65536), cho)

    def ghi(self, data):
        data = memoryview(data)
        while data:
            data = data[self._lam(lambda: self.s.send(data[:16384]), IM_LANG):]

    def dong(self):
        try:
            self.s.shutdown(2)      # luồng kia đang chờ đọc sẽ thức dậy; việc đóng hẳn do luồng giữ kết nối làm
        except OSError:
            pass


class _Phien:
    def __init__(self, pk, token_pk, ip_admin, ten_admin, ly_do):
        self.pk, self.token_pk, self.ten_admin, self.ly_do = pk, token_pk, ten_admin, ly_do
        self.luc = time.monotonic()
        self.ve = {'admin': secrets.token_urlsafe(32), 'may': secrets.token_urlsafe(32)}
        self.ip = {'admin': ip_admin, 'may': None}
        self.dau = {}
        self.du = threading.Event()         # đủ hai bên, hoặc đã kết thúc
        self.xong = False


def _ghi(pk, **truong):
    PhienTuXa.objects.filter(pk=pk).update(**truong)


def _ket_thuc(p, ly_do, bao_admin=False):
    """Kết thúc một lần duy nhất. bao_admin: chỉ khi luồng gọi là luồng đang ghi cho Admin (hoặc chưa ai ghi)."""
    with _khoa:
        if p.xong:
            return
        p.xong = True
        _phien.pop(p.pk, None)
    _ghi(p.pk, ket_thuc=timezone.now(), ket_qua=ly_do)
    if bao_admin and 'admin' in p.dau:
        chu = ly_do.encode()
        try:
            p.dau['admin'].ghi(LOAI_KET_THUC + struct.pack('>I', len(chu)) + chu)
        except (OSError, TimeoutError):
            pass
    p.du.set()
    for d in list(p.dau.values()):
        d.dong()


def _don_qua_han():
    for p in list(_phien.values()):
        if not p.du.is_set() and time.monotonic() - p.luc > CHO_KET_NOI + 10:
            _ket_thuc(p, 'Máy trạm không trả lời')


# ---------- API gọi ----------

def ghi_nhan_may(token):
    """Máy này đang mở bản Notes7202 biết hỗ trợ từ xa và đã nối mã hóa."""
    cache.set(f'notes7202-tuxa-{token.pk}', 1, 60)


def nhan_duoc(token_pk):
    return cache.get(f'notes7202-tuxa-{token_pk}') is not None


def cho_phep(token, admin_ids):
    """Người dùng vừa gửi yêu cầu hỗ trợ từ máy này: chỉ các Admin nhận yêu cầu được kết nối, chỉ vào máy này."""
    cache.set(f'notes7202-choxa-{token.pk}', list(admin_ids), HAN_YEU_CAU * 60)


def duoc_phep(token_pk, admin_id):
    return admin_id in (cache.get(f'notes7202-choxa-{token_pk}') or ())


def _thu_hoi_phep(p):
    """Người dùng bấm Từ chối hoặc Dừng: Admin phải chờ yêu cầu mới."""
    cache.delete(f'notes7202-choxa-{p.token_pk}')


def tao(admin, ten_admin, token, ly_do, ip):
    """Trả về (_Phien, '') hoặc (None, câu báo lỗi)."""
    _don_qua_han()
    with _khoa:
        if any(p.token_pk == token.pk for p in _phien.values()):
            return None, 'Máy này đang có phiên hỗ trợ khác.'
        if len(_phien) >= SO_PHIEN:
            return None, f'Đang có {SO_PHIEN} phiên hỗ trợ cùng lúc, đợi một phiên kết thúc.'
        nk = PhienTuXa.objects.create(admin=admin, user=token.user, may=token.machine, ip=token.ip, ly_do=ly_do)
        p = _phien[nk.pk] = _Phien(nk.pk, token.pk, ip, ten_admin, ly_do)
    return p, ''


def dang_cho(token, ip):
    """Yêu cầu kết nối đang chờ máy này, None nếu không có."""
    for p in list(_phien.values()):
        if p.token_pk == token.pk and 'may' not in p.dau and time.monotonic() - p.luc < CHO_KET_NOI:
            if not CaiDatChung.lay().cho_tu_xa:
                return None
            p.ip['may'] = ip
            return {'id': p.pk, 'by': p.ten_admin, 'reason': p.ly_do, 'ticket': p.ve['may'], 'seconds': BAO_TRUOC}
    return None


def tu_choi(token, pk):
    p = _phien.get(pk)
    if p and p.token_pk == token.pk and 'may' not in p.dau:
        _thu_hoi_phep(p)
        _ket_thuc(p, 'Người dùng từ chối', bao_admin=True)


# ---------- Chuyển tiếp ----------

def phuc_vu(yeu_cau):
    """https._XuLy gọi khi máy trạm hoặc Admin mở kênh; giữ luồng của kết nối đó tới khi phiên kết thúc."""
    ve, ip = yeu_cau.headers.get('X-Ve', ''), yeu_cau.client_address[0]
    p = ben = None
    with _khoa:
        for x in _phien.values():
            for b, v in x.ve.items():
                if v and secrets.compare_digest(v.encode(), ve.encode('utf-8', 'replace')) and x.ip[b] == ip:
                    p, ben = x, b
        if p is None or time.monotonic() - p.luc > CHO_KET_NOI:
            p = None
        else:
            p.ve[ben] = ''          # vé dùng một lần
    if p is None:
        yeu_cau.connection.sendall(b'HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')
        return
    yeu_cau.connection.sendall(b'HTTP/1.1 101 Switching Protocols\r\nConnection: Upgrade\r\nUpgrade: notes7202\r\n\r\n')
    dau = _Dau(yeu_cau.connection)
    with _khoa:
        if p.xong:
            return
        p.dau[ben] = dau
        du = len(p.dau) == 2
    som = b''
    try:
        if du:
            _ghi(p.pk, bat_dau=timezone.now())
            p.du.set()
        else:
            som = _cho_ben_kia(p, ben, dau)
        if p.xong:
            return
        connection.close()          # luồng này còn sống tới hết phiên, không giữ kết nối database
        _chuyen(p, ben, dau, som)
    finally:
        _ket_thuc(p, 'Lỗi máy chủ')     # không có tác dụng nếu đã kết thúc bình thường


def _cho_ben_kia(p, ben, dau):
    """Chờ tới khi đủ hai bên hoặc kết thúc. Trả về phần đọc được đúng lúc bên kia vừa vào: phải chuyển tiếp, không được bỏ."""
    data = b''
    while not p.du.is_set():
        if time.monotonic() - p.luc > CHO_KET_NOI:
            _ket_thuc(p, 'Máy trạm không trả lời', bao_admin=True)
            break
        try:
            data = dau.doc(0.3)
            if not data:
                _ket_thuc(p, 'Admin hủy trước khi kết nối' if ben == 'admin' else 'Admin không còn chờ')
                break
        except TimeoutError:
            pass
        except OSError:
            _ket_thuc(p, 'Mất kết nối trước khi bắt đầu')
            break
    return data


def _chuyen(p, ben, dau, som):
    may = ben == 'may'
    kia = p.dau['admin' if may else 'may']
    het = time.monotonic() + TOI_DA_PHUT * 60
    while not p.xong:
        try:
            data, som = som or dau.doc(IM_LANG), b''
        except (OSError, TimeoutError):
            return _ket_thuc(p, 'Mất kết nối với ' + ('máy trạm' if may else 'máy Admin'), bao_admin=may)
        if not data:
            if may:
                _thu_hoi_phep(p)
            return _ket_thuc(p, 'Người dùng dừng' if may else 'Admin ngắt', bao_admin=may)
        if may and time.monotonic() > het:
            return _ket_thuc(p, f'Quá {TOI_DA_PHUT} phút', bao_admin=True)
        try:
            kia.ghi(data)
        except (OSError, TimeoutError):
            return _ket_thuc(p, 'Mất kết nối với ' + ('máy Admin' if may else 'máy trạm'))
