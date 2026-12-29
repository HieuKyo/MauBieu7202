"""Nhắc chấm công (Notes7202): giờ "Check out chiều" đổi từ 17:00 thành 17:15.

Đổi cả các nhắc đã đặt từ trước, nhưng chỉ nhắc nào còn đúng 17:00 (giờ có sẵn cũ);
ai đã tự đổi sang giờ khác thì giữ nguyên. Chỉ đổi kỳ đang chờ (chưa xong hoặc chưa sinh kỳ sau),
không sửa các kỳ đã xong trong lịch sử.
"""
from datetime import time

from django.db import migrations
from django.db.models import Q
from django.utils import timezone


def doi_gio(apps, schema_editor):
    Task = apps.get_model('tasks', 'Task')
    # Ghi cả updated_at: Notes7202 chỉ tải lại danh sách việc khi phiên bản (số việc + updated_at mới nhất) đổi
    Task.objects.filter(
        Q(is_completed=False) | Q(recurrence_children__isnull=True),
        title='Check out chiều', recurring_type='weekdays', due_time=time(17, 0),
    ).update(due_time=time(17, 15), updated_at=timezone.now())


class Migration(migrations.Migration):

    dependencies = [
        ('tasks', '0005_lap_theo_thu'),
    ]

    operations = [
        migrations.RunPython(doi_gio, migrations.RunPython.noop),
    ]
