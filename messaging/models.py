from django.contrib.auth.models import User, Group
from django.db import models
from django.db.models.signals import post_delete
from django.dispatch import receiver

from tasks.phong import ten_phong

from .hinh_anh import kho_anh
from .tep import kho_tep


class Message(models.Model):
    sender = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name='sent_messages'
    )
    recipient = models.ForeignKey(
        User, null=True, blank=True,
        on_delete=models.CASCADE, related_name='received_messages'
    )
    recipient_group = models.ForeignKey(
        Group, null=True, blank=True,
        on_delete=models.SET_NULL, related_name='group_messages'
    )
    # Mã phòng (tasks.phong.PHONG) hoặc ALL = toàn chi nhánh
    recipient_room = models.CharField('Gửi cả phòng', max_length=50, blank=True)
    # Mã do Notes7202 sinh ra, để gửi lại khi mất mạng không bị trùng tin
    client_id = models.CharField(max_length=36, unique=True, null=True, blank=True, editable=False)
    subject = models.CharField('Tiêu đề', max_length=200, blank=True)
    content = models.TextField('Nội dung')
    image = models.FileField('Hình ảnh', storage=kho_anh, upload_to='%Y/%m/', blank=True)
    # file trống mà còn file_name = file đã tự xóa vì quá hạn
    file = models.FileField('File', storage=kho_tep, upload_to='%Y/%m/', blank=True)
    file_name = models.CharField('Tên file', max_length=200, blank=True)
    file_size = models.PositiveIntegerField('Dung lượng', default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    # Người gửi thu hồi: nội dung thay bằng CHU_THU_HOI, hình và file đã xóa
    thu_hoi_luc = models.DateTimeField('Thu hồi lúc', null=True, blank=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', '-created_at']),
            models.Index(fields=['recipient_group', '-created_at']),
            models.Index(fields=['recipient_room', '-created_at']),
        ]

    def __str__(self):
        target = self.recipient or self.recipient_group or self.recipient_room
        return f'{self.sender} → {target}: {self.subject or self.content[:30]}'

    @property
    def display_recipient(self):
        if self.recipient:
            return self.recipient.get_full_name() or self.recipient.username
        if self.recipient_group:
            return f'[Nhóm] {self.recipient_group.name}'
        if self.recipient_room:
            return ten_phong(self.recipient_room)
        return '—'


CHU_THU_HOI = 'Tin nhắn đã được thu hồi'
GIO_THU_HOI = 24        # chỉ thu hồi được tin gửi trong bấy nhiêu giờ


def thu_hoi(msg):
    """Thu hồi với mọi người: xóa nội dung, hình, file và cảm xúc. Giữ lại tin để biết đã có tin."""
    from django.utils import timezone
    if msg.image:
        msg.image.delete(save=False)
    if msg.file:
        try:
            msg.file.delete(save=False)
        except OSError:         # đang có người tải: để xoa_qua_han xóa sau
            pass
    msg.content, msg.subject, msg.image, msg.file, msg.file_name, msg.file_size = CHU_THU_HOI, '', '', '', '', 0
    msg.thu_hoi_luc = timezone.now()
    msg.save()
    CamXuc.objects.filter(message=msg).delete()


def tin_da_an(user):
    """Id những tin user đã xóa phía mình (Notes7202 hoặc web)."""
    return TinDaAn.objects.filter(user=user).values('message_id')


@receiver(post_delete, sender=Message)
def xoa_file_anh(sender, instance, **kwargs):
    if instance.image:
        instance.image.delete(save=False)
    if instance.file:
        instance.file.delete(save=False)


class NhatKyTep(models.Model):
    """Ai gửi, ai tải file. Không ghi tên file; tin bị xóa thì nhật ký vẫn còn."""
    user = models.ForeignKey(User, null=True, on_delete=models.SET_NULL, related_name='+')
    tin_id = models.PositiveIntegerField()
    la_tai = models.BooleanField()
    duoi = models.CharField(max_length=10)
    dung_luong = models.PositiveIntegerField()
    luc = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-pk']


# Biểu tượng thả vào tin nhắn (Notes7202). Thêm thì thêm cả hình trong Notes7202 (bieu_cam.txt)
CAM_XUC = ('👍', '❤️', '😆', '😮', '😢', '🙏')


class CamXuc(models.Model):
    """Một người thả một biểu tượng vào một tin; mỗi người một biểu tượng cho mỗi tin."""
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='cam_xuc')
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    kieu = models.CharField(max_length=8)
    luc = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ['message', 'user']


class TinDaAn(models.Model):
    """Tin user đã "Xóa phía tôi" (từng tin hoặc cả cuộc hội thoại); người khác vẫn thấy."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='+')
    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name='+')

    class Meta:
        unique_together = ['user', 'message']


class MessageRead(models.Model):
    message = models.ForeignKey(
        Message, on_delete=models.CASCADE, related_name='reads'
    )
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    read_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ['message', 'user']
        indexes = [models.Index(fields=['user', 'message'])]