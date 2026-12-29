from django import template

from notes7202.models import TaiKhoanKhach

register = template.Library()


@register.simple_tag
def so_khach_cho():
    """Số đơn đăng ký khách đang chờ duyệt (chấm đỏ trên tab)."""
    return TaiKhoanKhach.objects.filter(trang_thai=TaiKhoanKhach.CHO).count()
