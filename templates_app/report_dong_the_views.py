"""
Báo cáo Đóng thẻ ATM: chụp mặt thẻ bằng camera → AI đọc số thẻ, tên khách hàng → file Excel cho FimiAutoClick.

Không lưu ảnh, số thẻ hay danh sách vào máy chủ, không ghi log: thông tin thẻ ngân hàng là dữ liệu cá nhân nhạy cảm.
Danh sách chỉ nằm trên trang đang mở; file Excel do trình duyệt tạo.
"""
import json
import logging
import subprocess
import sys
import threading

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST
from PIL import Image

logger = logging.getLogger(__name__)
ANH_TOI_DA = 8 * 1024 * 1024
# Waitress chỉ có 4 luồng cho mọi trang: mỗi lúc chỉ đọc 1 thẻ, yêu cầu đến lúc đang bận trả 429 ngay để trình duyệt tự gửi lại.
_dang_doc = threading.Lock()

# AI chạy ở tiến trình riêng: thư viện AI có sập thì trang web vẫn chạy (30/12/2026 máy LAN từng bị tắt cả server vì vậy)
_khoa_ai = threading.Lock()
_ai = None
CHO_TOI_DA = 60     # giây


def _tien_trinh_ai():
    """Tiến trình AI đang chạy; chưa có hoặc đã chết thì mở lại."""
    global _ai
    with _khoa_ai:
        if _ai is None or _ai.poll() is not None:
            _ai = subprocess.Popen([sys.executable, '-m', 'templates_app.doc_the_atm'], cwd=settings.BASE_DIR,
                                   stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        return _ai


def _doc_the(anh):
    """Gửi ảnh (bytes) cho tiến trình AI, trả kết quả. Chỉ gọi khi đang giữ _dang_doc."""
    ai = _tien_trinh_ai()
    hen_gio = threading.Timer(CHO_TOI_DA, ai.kill)
    hen_gio.start()
    try:
        ai.stdin.write(len(anh).to_bytes(4, 'big') + anh)
        ai.stdin.flush()
        dong = ai.stdout.readline()
    except OSError:
        dong = b''
    finally:
        hen_gio.cancel()
    if not dong:
        raise RuntimeError(f'tiến trình AI bị sập, mã {ai.wait(5) & 0xFFFFFFFF:#x}')
    kq = json.loads(dong)
    if 'loi' in kq:
        raise RuntimeError(kq['loi'])
    return kq


@login_required
def dong_the_report_view(request):
    _tien_trinh_ai()      # nạp sẵn AI để lượt chụp đầu không phải chờ
    return render(request, 'templates_app/reports/dong_the.html')


@login_required
@require_POST
def doc_the_api(request):
    """Nhận 1 ảnh mặt thẻ (đã cắt theo khung vàng), trả số thẻ, tên, loại thẻ."""
    anh = request.FILES.get('anh')
    if not anh or anh.size > ANH_TOI_DA:
        return JsonResponse({'error': 'Thiếu ảnh hoặc ảnh quá lớn.'}, status=400)
    try:
        img = Image.open(anh)
        if img.width * img.height > 40_000_000:
            raise ValueError
        img.load()
    except Exception:
        return JsonResponse({'error': 'Không đọc được file ảnh.'}, status=400)
    if not _dang_doc.acquire(blocking=False):
        return JsonResponse({'error': 'Máy chủ đang đọc thẻ của người khác, vui lòng chụp lại sau ít giây.'}, status=429)
    try:
        anh.seek(0)
        return JsonResponse(_doc_the(anh.read()))
    except Exception as e:
        logger.error('Đọc thẻ ATM lỗi: %s', e)   # chỉ có loại lỗi, không có nội dung thẻ
        return JsonResponse({'error': 'AI đọc thẻ trên máy chủ bị lỗi. Vui lòng nhập tay và báo IT.'}, status=500)
    finally:
        _dang_doc.release()
