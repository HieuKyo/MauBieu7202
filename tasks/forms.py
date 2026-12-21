from datetime import timedelta

from django import forms
from django.contrib.auth.models import User
from django.db.models import Q
from django.utils import timezone
from .models import Task
from .phong import assignable_users


class UserChoiceField(forms.ModelChoiceField):
    """Custom field to display user with their position."""

    def label_from_instance(self, obj):
        """
        Hiển thị user kèm chức vụ.
        Format: "Họ tên - Chức vụ" hoặc "Username" nếu không có profile
        """
        try:
            profile = obj.profile
            name = profile.full_name or obj.username
            position = profile.get_position_display() if profile.position else ''
            if position:
                return f"{name} - {position}"
            return name
        except Exception:
            return obj.username


class TaskForm(forms.ModelForm):
    """Form để tạo và chỉnh sửa Task."""

    assigned_to = UserChoiceField(
        queryset=User.objects.filter(is_active=True).select_related('profile'),
        required=False,
        empty_label="-- Chọn người nhận việc --",
        widget=forms.Select(attrs={
            'class': 'form-select',
        }),
        label='Giao cho'
    )

    class Meta:
        model = Task
        fields = [
            'title',
            'description',
            'due_date',
            'due_time',
            'remind_before',
            'priority',
            'category',
            'recurring_type',
            'recurring_days',
            'assigned_to',
        ]
        widgets = {
            'recurring_days': forms.HiddenInput(),
            'title': forms.TextInput(attrs={
                'class': 'form-control',
                'placeholder': 'Nhập tiêu đề công việc...',
                'required': True,
            }),
            'description': forms.Textarea(attrs={
                'class': 'form-control',
                'placeholder': 'Mô tả chi tiết công việc (tùy chọn)...',
                'rows': 3,
            }),
            'due_date': forms.DateInput(attrs={
                'class': 'form-control',
                'type': 'date',
            }),
            'due_time': forms.TimeInput(format='%H:%M', attrs={
                'class': 'form-control',
                'type': 'time',
            }),
            'remind_before': forms.Select(attrs={
                'class': 'form-select',
            }),
            'priority': forms.Select(attrs={
                'class': 'form-select',
            }),
            'category': forms.Select(attrs={
                'class': 'form-select',
            }),
            'recurring_type': forms.Select(attrs={
                'class': 'form-select',
            }),
        }
        labels = {
            'title': 'Tiêu đề',
            'description': 'Mô tả',
            'due_date': 'Hạn chót',
            'priority': 'Độ ưu tiên',
            'category': 'Phân loại',
            'recurring_type': 'Loại lặp',
        }
        help_texts = {
            'recurring_type': 'Khi hoàn thành hoặc khi đã qua hạn, hệ thống sẽ tự động tạo công việc mới với hạn chót tương ứng.',
            'assigned_to': 'Để trống nếu đây là công việc cá nhân của bạn.',
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        # Form cũ không gửi trường này thì giữ giá trị đang có
        self.fields['remind_before'].required = False

        people = assignable_users(user)
        if people is not None:
            # Người đang được giao luôn hợp lệ, kể cả khi ngoài phạm vi (việc giao trước đây)
            current = self.instance.assigned_to_id
            self.fields['assigned_to'].queryset = User.objects.filter(
                Q(pk__in=people) | Q(pk=current)
            ).select_related('profile').order_by('profile__full_name', 'username')
        else:
            # Nhân viên: xóa trường assigned_to khỏi form
            del self.fields['assigned_to']

    def clean_remind_before(self):
        value = self.cleaned_data.get('remind_before')
        return self.instance.remind_before if value in (None, '') else value

    def clean(self):
        data = super().clean()
        if data.get('recurring_type') == Task.RECURRING_WEEKDAYS:
            chon = data['recurring_days'] = ''.join(n for n in '0123456' if n in (data.get('recurring_days') or ''))
            if not chon:
                self.add_error('recurring_days', 'Chọn ít nhất một thứ để lặp lại.')
                return data
            # Không chọn ngày thì bắt đầu từ hôm nay (ngày mai nếu giờ hẹn đã qua); rơi vào thứ không chọn thì dời tới thứ kế tiếp
            ngay = data.get('due_date')
            if not ngay:
                nay = timezone.localtime()
                ngay = nay.date() + timedelta(days=bool(data.get('due_time') and data['due_time'] <= nay.time()))
            while str(ngay.weekday()) not in chon:
                ngay += timedelta(days=1)
            data['due_date'] = ngay
        else:
            data['recurring_days'] = ''
        if data.get('due_time') and not data.get('due_date'):
            self.add_error('due_date', 'Có giờ hẹn thì phải chọn ngày.')
        return data

    def save(self, commit=True):
        # Giao lại cho người khác thì người mới phải bấm nhận
        if 'assigned_to' in self.changed_data:
            self.instance.accepted_at = None
        return super().save(commit)

    def clean_title(self):
        title = self.cleaned_data.get('title')
        if title:
            title = title.strip()
            if len(title) < 3:
                raise forms.ValidationError('Tiêu đề phải có ít nhất 3 ký tự.')
        return title
