"""Phòng của nhân viên và phạm vi giao việc, suy ra từ hồ sơ trong Quản lý Nhân viên."""
from django.contrib.auth.models import User
from django.db.models import Q

from notes7202.khach import loc_thay_duoc

ALL = 'ALL'   # toàn chi nhánh
BAN_GIAM_DOC = 'BAN_GIAM_DOC'

# Phòng giao dịch nằm ở trường Chi nhánh, các phòng khác nằm ở trường Phòng ban
PHONG_GIAO_DICH = {
    'PGD_P1': 'PHÒNG GIAO DỊCH PHƯỜNG 1',
    'PGD_LANG_TRON': 'PHÒNG GIAO DỊCH LÁNG TRÒN',
}
PHONG = {
    BAN_GIAM_DOC: 'BAN GIÁM ĐỐC',
    'KE_TOAN': 'PHÒNG KẾ TOÁN NGÂN QUỸ',
    'KHACH_HANG': 'PHÒNG KHÁCH HÀNG',
    'TONG_HOP': 'PHÒNG TỔNG HỢP',
    **PHONG_GIAO_DICH,
}

EMPLOYEE_POSITION = 'NHAN_VIEN'


def ten_phong(ma):
    return 'TOÀN CHI NHÁNH' if ma == ALL else PHONG.get(ma, ma)


def phong_cua(user):
    """Mã phòng của user, '' nếu chưa có hồ sơ hoặc chưa khai phòng ban."""
    profile = getattr(user, 'profile', None)
    if profile is None:
        return ''
    if profile.branch in PHONG_GIAO_DICH:
        return profile.branch
    return profile.department


def _trong_phong(ma):
    if ma in PHONG_GIAO_DICH:
        return Q(profile__branch=ma)
    return Q(profile__department=ma) & ~Q(profile__branch__in=PHONG_GIAO_DICH)


def can_assign_tasks(user):
    """Superuser, hoặc có chức vụ khác Nhân viên."""
    if user.is_superuser:
        return True
    profile = getattr(user, 'profile', None)
    return bool(profile and profile.position and profile.position != EMPLOYEE_POSITION)


def assignable_users(user):
    """
    Những người user được giao việc; None nếu user không có quyền giao việc.
    Ban Giám đốc ở Hội sở giao toàn chi nhánh, lãnh đạo khác chỉ giao trong phòng mình.
    (Giám đốc PGD trong hồ sơ cũng là GIAM_DOC / BAN_GIAM_DOC, nên phải xét phòng thay vì chức vụ.)
    """
    if not can_assign_tasks(user):
        return None
    active = loc_thay_duoc(user, User.objects.filter(is_active=True))
    phong = phong_cua(user)
    if user.is_superuser or phong == BAN_GIAM_DOC:
        return active
    if not phong:
        return active.filter(pk=user.pk)
    return active.filter(_trong_phong(phong))
