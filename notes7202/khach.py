"""
Tài khoản khách (nhân viên chi nhánh khác, xem models.TaiKhoanKhach) và quy tắc ẩn:
khách và người từ Trưởng phòng trở lên không thấy nhau, không nhắn được cho nhau.
Không import models để messaging, tasks dùng được mà không vòng import.
"""

# Từ Trưởng phòng trở lên (Giám đốc PGD ngang Trưởng phòng)
CAP_CAO = ('GIAM_DOC', 'PHO_GIAM_DOC', 'TRUONG_PHONG', 'GD_PGD')


def la_khach(user):
    return hasattr(user, 'khach')


def cap_cao(user):
    profile = getattr(user, 'profile', None)
    return bool(profile and profile.position in CAP_CAO)


def an_nhau(a, b):
    return (la_khach(a) and cap_cao(b)) or (la_khach(b) and cap_cao(a))


def loc_thay_duoc(user, qs):
    """QuerySet User chỉ còn những người `user` được thấy."""
    if la_khach(user):
        return qs.exclude(profile__position__in=CAP_CAO)
    if cap_cao(user):
        return qs.filter(khach__isnull=True)
    return qs
