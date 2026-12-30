"""
Cổng HTTPS riêng cho ứng dụng Notes7202, chạy song song với Waitress (run_waitress.py gọi chay()).

Waitress không hỗ trợ TLS và máy chủ nội bộ không có Internet để xin chứng chỉ công khai, nên máy chủ
tự tạo chứng chỉ; ứng dụng ghi nhớ vân tay của chứng chỉ ở lần kết nối đầu và từ đó chỉ chấp nhận đúng nó.
Vì vậy KHÔNG xóa thư mục chứng chỉ: tạo lại thì mọi máy trạm phải "Đặt lại kết nối mã hóa".
"""
import hashlib
import os
import ssl
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer

from django.conf import settings
from django.db import connections

from . import man_hinh_xa

CONG = 8889
DUONG = '/notes7202/api/'       # cổng này chỉ phục vụ ứng dụng, không mở cả trang web
CHO_GIAY = 60                   # máy trạm im lặng quá lâu thì ngắt, kể cả lúc bắt tay TLS
SONG_SONG = 48                  # file 20 MB qua đường truyền PGD giữ một chỗ vài phút, phải còn chỗ cho máy khác đồng bộ
DONG_BO_CUNG_LUC = 6            # Python xử lý từng việc một: cho hàng chục lượt đồng bộ chen nhau thì tất cả cùng chậm, xếp hàng nhanh hơn

dang_chay = False               # chỉ báo cho ứng dụng biết khi cổng đã mở thật


def thu_muc():
    return Path(settings.BASE_DIR) / 'private_media' / 'notes7202_https'


def chung_chi():
    """Đường dẫn (chứng chỉ, khóa); tạo ở lần chạy đầu."""
    crt, key = thu_muc() / 'chung_chi.pem', thu_muc() / 'khoa.pem'
    if crt.exists() and key.exists():
        return crt, key
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa

    khoa = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    ten = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, 'Notes7202')])
    nay = datetime.now(timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(ten).issuer_name(ten).public_key(khoa.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(nay - timedelta(days=2)).not_valid_after(nay + timedelta(days=365 * 20))
            .sign(khoa, hashes.SHA256()))
    thu_muc().mkdir(parents=True, exist_ok=True)
    key.write_bytes(khoa.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return crt, key


def van_tay():
    """SHA-256 của chứng chỉ (dạng DER), chữ thường."""
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(chung_chi()[0].read_text())).hexdigest()


class _XuLy(WSGIRequestHandler):
    timeout = CHO_GIAY

    def get_environ(self):
        return {**super().get_environ(), 'HTTPS': 'on'}

    def handle(self):
        # Bắt tay TLS ở luồng của từng kết nối để máy trạm chậm không làm nghẽn máy khác
        try:
            self.connection.do_handshake()
        except OSError:         # gồm cả ssl.SSLError và hết giờ
            return
        super().handle()

    def parse_request(self):
        if not super().parse_request():
            return False
        if self.path == man_hinh_xa.DUONG:      # kênh hỗ trợ từ xa: chuyển byte thẳng, không qua Django
            man_hinh_xa.phuc_vu(self)
            return False
        return True

    def log_message(self, *args):
        pass


class _MayChu(ThreadingMixIn, WSGIServer):
    daemon_threads = True
    request_queue_size = 64
    # Windows: SO_REUSEADDR cho phép chương trình khác chiếm cùng cổng
    allow_reuse_address = os.name != 'nt'

    def __init__(self, dia_chi, app):
        super().__init__(dia_chi, _XuLy)
        self.set_app(app)
        self.cho = threading.BoundedSemaphore(SONG_SONG)
        self.tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.tls.minimum_version = ssl.TLSVersion.TLSv1_2
        self.tls.load_cert_chain(*chung_chi())

    def get_request(self):
        s, dia_chi = super().get_request()
        s.settimeout(CHO_GIAY)
        return self.tls.wrap_socket(s, server_side=True, do_handshake_on_connect=False), dia_chi

    def process_request_thread(self, request, client_address):
        with self.cho:
            try:
                super().process_request_thread(request, client_address)
            finally:
                connections.close_all()     # mỗi kết nối một luồng: không đóng thì để lại kết nối database

    def handle_error(self, request, client_address):
        pass        # máy trạm ngắt giữa chừng; lỗi của Django đã có log riêng


def _chi_api(app):
    luot = threading.BoundedSemaphore(DONG_BO_CUNG_LUC)

    def inner(environ, start_response):
        if not environ['PATH_INFO'].startswith(DUONG):
            start_response('404 Not Found', [('Content-Type', 'text/plain')])
            return [b'']
        # Chỉ xếp hàng lượt đồng bộ; gửi, tải file qua đường truyền chậm không được giữ chỗ ở đây
        if environ['PATH_INFO'] == DUONG + 'sync/':
            with luot:
                return app(environ, start_response)
        return app(environ, start_response)
    return inner


def chay(app, host='0.0.0.0', cong=CONG):
    """Mở cổng HTTPS ở luồng nền."""
    global dang_chay
    may = _MayChu((host, cong), _chi_api(app))
    threading.Thread(target=may.serve_forever, daemon=True, name='notes7202-https').start()
    dang_chay = True
    return may
