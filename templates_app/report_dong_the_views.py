"""
Báo cáo Đóng thẻ ATM: chụp mặt thẻ bằng camera → AI đọc số thẻ, tên khách hàng → file Excel cho FimiAutoClick.

Không lưu ảnh, số thẻ hay danh sách vào máy chủ, không ghi log: thông tin thẻ ngân hàng là dữ liệu cá nhân nhạy cảm.
Danh sách chỉ nằm trên trang đang mở; file Excel do trình duyệt tạo.
"""
import logging
import threading

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.http import require_POST
from PIL import Image

from .doc_the_atm import _nap, doc_the

logger = logging.getLogger(__name__)
ANH_TOI_DA = 8 * 1024 * 1024
# Waitress chỉ có 4 luồng cho mọi trang: mỗi lúc chỉ đọc 1 thẻ, yêu cầu đến lúc đang bận trả 429 ngay để trình duyệt tự gửi lại.
_dang_doc = threading.Lock()


@login_required
def dong_the_report_view(request):
    threading.Thread(target=_nap, daemon=True).start()      # nạp sẵn AI để lượt chụp đầu không phải chờ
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
        return JsonResponse(doc_the(img))
    except Exception as e:
        logger.error('Đọc thẻ ATM lỗi: %s', type(e).__name__)   # không ghi nội dung thẻ
        return JsonResponse({'error': 'AI đọc thẻ trên máy chủ bị lỗi. Vui lòng nhập tay và báo IT.'}, status=500)
    finally:
        _dang_doc.release()
