import json
import threading
from datetime import timedelta
from dateutil.relativedelta import relativedelta

from django.shortcuts import render, get_object_or_404
from django.http import JsonResponse
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.db.models import Case, When, Value, IntegerField, Q
from django.utils import timezone

from .models import Task
from .forms import TaskForm
from .phong import can_assign_tasks


# Các kiểu lặp tính theo ngày
KY_NGAN = (Task.RECURRING_DAILY, Task.RECURRING_WEEKDAYS, Task.RECURRING_WEEKLY)

# Số ngày trước hạn để tính là "sắp đến hạn" (dùng cho popup nhắc nhở)
REMINDER_DAYS_AHEAD = 3


@login_required
def task_list_view(request):
    """
    Hiển thị danh sách công việc với phân quyền người dùng (User Isolation).
    Chỉ hiển thị:
    - Task do user tạo (created_by == request.user)
    - HOẶC task được giao cho user (assigned_to == request.user)

    Sắp xếp: Việc gấp lên đầu, sau đó đến hạn chót gần nhất.
    """
    user = request.user

    # Tự động sinh công việc kế tiếp cho các task lặp lại đã quá hạn
    generate_due_recurring_tasks()

    # User Isolation: Chỉ lấy task của user hoặc được giao cho user
    tasks = Task.objects.filter(
        Q(created_by=user) | Q(assigned_to=user)
    ).annotate(
        priority_order=Case(
            When(priority=Task.PRIORITY_URGENT, then=Value(0)),
            default=Value(1),
            output_field=IntegerField()
        )
    ).select_related('created_by', 'assigned_to', 'created_by__profile', 'assigned_to__profile'
    ).order_by('is_completed', 'priority_order', 'due_date', '-created_at')

    # Lọc theo trạng thái nếu có
    filter_status = request.GET.get('status', 'all')
    if filter_status == 'pending':
        tasks = tasks.filter(is_completed=False)
    elif filter_status == 'completed':
        tasks = tasks.filter(is_completed=True)

    # Lọc theo category nếu có
    filter_category = request.GET.get('category', '')
    if filter_category:
        tasks = tasks.filter(category=filter_category)

    # Lọc theo priority nếu có
    filter_priority = request.GET.get('priority', '')
    if filter_priority:
        tasks = tasks.filter(priority=filter_priority)

    # Lọc theo loại task (của tôi / được giao)
    filter_task_type = request.GET.get('task_type', '')
    if filter_task_type == 'own':
        tasks = tasks.filter(created_by=user)
    elif filter_task_type == 'assigned':
        tasks = tasks.filter(assigned_to=user).exclude(created_by=user)

    # Annotate task type for each task for display
    task_list = []
    for task in tasks:
        task.task_type = task.get_task_type_for_user(user)
        task_list.append(task)

    # Kiểm tra quyền giao việc
    user_can_assign = can_assign_tasks(user)

    # Form cho modal thêm mới (truyền user để kiểm tra quyền)
    form = TaskForm(user=user)

    context = {
        'tasks': task_list,
        'form': form,
        'filter_status': filter_status,
        'filter_category': filter_category,
        'filter_priority': filter_priority,
        'filter_task_type': filter_task_type,
        'priority_choices': Task.PRIORITY_CHOICES,
        'category_choices': Task.CATEGORY_CHOICES,
        'recurring_choices': Task.RECURRING_CHOICES,
        'cac_thu': list(zip('0123456', ('T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'))),
        'current_user': user,
        'can_assign': user_can_assign,
    }
    return render(request, 'tasks/task_list.html', context)


@login_required
@require_POST
def task_toggle_api(request):
    """
    API xử lý toggle checkbox (đánh dấu hoàn thành/chưa hoàn thành).
    Khi đánh dấu hoàn thành, nếu task có recurring_type thì tự động tạo bản sao.

    User phải là người tạo hoặc người được giao mới được phép toggle.
    """
    try:
        data = json.loads(request.body)
        task_id = data.get('task_id')
        is_completed = data.get('is_completed', False)

        # User Isolation: Chỉ cho phép toggle task của mình hoặc được giao
        task = get_object_or_404(
            Task,
            Q(created_by=request.user) | Q(assigned_to=request.user),
            id=task_id
        )
        new_task = set_completed(task, is_completed)

        response_data = {
            'success': True,
            'message': 'Cập nhật thành công!',
            'task': {
                'id': task.id,
                'title': task.title,
                'is_completed': task.is_completed,
            }
        }

        # Thêm thông tin task mới nếu có
        if new_task:
            response_data['new_task'] = {
                'id': new_task.id,
                'title': new_task.title,
                'due_date': new_task.due_date.strftime('%d/%m/%Y') if new_task.due_date else None,
                'message': f'Đã tạo công việc lặp lại mới: "{new_task.title}"'
            }

        return JsonResponse(response_data)

    except json.JSONDecodeError:
        return JsonResponse({
            'success': False,
            'message': 'Dữ liệu không hợp lệ!'
        }, status=400)
    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Lỗi: {str(e)}'
        }, status=500)


def set_completed(task, is_completed):
    """Đánh dấu hoàn thành / mở lại. Trả về task kỳ sau nếu vừa sinh ra."""
    task.is_completed = is_completed
    new_task = None
    # Nếu đánh dấu hoàn thành và task có recurring_type (và chưa có task kế tiếp
    # được tự động sinh ra do quá hạn trước đó)
    if is_completed and task.recurring_type != Task.RECURRING_NONE:
        if not Task.objects.filter(recurrence_parent=task).exists():
            new_task = create_recurring_task(task)
    # Tích nhầm rồi bỏ tích việc của chính mình: gỡ kỳ sau vừa sinh ra, nếu chưa ai đụng tới.
    # Việc được giao thì giữ, vì kỳ cũ chưa xong và kỳ mới vốn được nằm song song.
    if not is_completed and not task.needs_accept:
        for ky in task.recurrence_children.filter(is_completed=False, recurrence_children=None):
            if ky.updated_at - ky.created_at < timedelta(seconds=1):
                task.recurrence_children.filter(pk=ky.pk).update(recurrence_parent=None)    # gỡ khỏi chuỗi để việc gốc vẫn lặp
                Task.objects.get(pk=ky.pk).delete()
    task.save()
    return new_task


@login_required
@require_POST
def task_accept_api(request, task_id):
    """Người được giao bấm "Đã nhận"."""
    task = get_object_or_404(Task, id=task_id, assigned_to=request.user)
    accept(task)
    return JsonResponse({'success': True, 'message': 'Đã nhận việc!'})


def accept(task):
    if task.status == 'waiting':
        task.accepted_at = timezone.now()
        task.save()


def _ngay_cua_ky(task):
    """Việc lặp không ghi hạn chót thì tính theo ngày tạo."""
    return task.due_date or timezone.localdate(task.created_at)


def _ky_sau(task):
    """Kỳ kế tiếp của việc lặp hàng ngày / theo thứ / hàng tuần, không sớm hơn hôm nay."""
    buoc = timedelta(days=7 if task.recurring_type == Task.RECURRING_WEEKLY else 1)
    ngay = _ngay_cua_ky(task) + buoc
    while ngay < timezone.localdate() or (task.recurring_type == Task.RECURRING_WEEKDAYS and not task.dung_thu(ngay)):
        ngay += buoc
    return ngay


def create_recurring_task(original_task):
    """
    Tạo bản sao của task với due_date được cộng thêm.
    - Monthly: cộng 1 tháng
    - Quarterly: cộng 3 tháng
    - Daily / Weekdays / Weekly: kỳ kế tiếp tính từ hôm nay (bỏ qua các kỳ đã trôi qua)

    Giữ nguyên assigned_to để người được giao cũng nhận task mới.
    """
    # Tính toán due_date mới
    if original_task.recurring_type in KY_NGAN:
        new_due_date = _ky_sau(original_task)
    elif original_task.due_date:
        if original_task.recurring_type == Task.RECURRING_MONTHLY:
            new_due_date = original_task.due_date + relativedelta(months=1)
        elif original_task.recurring_type == Task.RECURRING_QUARTERLY:
            new_due_date = original_task.due_date + relativedelta(months=3)
        else:
            new_due_date = original_task.due_date
    else:
        # Nếu không có due_date, tính từ ngày hiện tại
        today = timezone.now().date()
        if original_task.recurring_type == Task.RECURRING_MONTHLY:
            new_due_date = today + relativedelta(months=1)
        elif original_task.recurring_type == Task.RECURRING_QUARTERLY:
            new_due_date = today + relativedelta(months=3)
        else:
            new_due_date = None

    # Tạo task mới (bản sao) - giữ nguyên assigned_to
    new_task = Task.objects.create(
        title=original_task.title,
        description=original_task.description,
        due_date=new_due_date,
        due_time=original_task.due_time,
        remind_before=original_task.remind_before,
        is_completed=False,
        priority=original_task.priority,
        category=original_task.category,
        recurring_type=original_task.recurring_type,
        recurring_days=original_task.recurring_days,
        created_by=original_task.created_by,
        assigned_to=original_task.assigned_to,  # Giữ nguyên người được giao
        recurrence_parent=original_task,
    )

    return new_task


_khoa_sinh_viec = threading.Lock()     # đầu ngày nhiều máy cùng gọi một lúc, không khóa thì sinh trùng


def generate_due_recurring_tasks():
    """
    Tự động sinh công việc kế tiếp cho các task lặp lại đã quá hạn (due_date < hôm nay),
    kể cả khi task đó chưa được đánh dấu hoàn thành.

    Mỗi task gốc chỉ được sinh 1 lần (kiểm tra qua recurrence_children) nên gọi lại
    hàm này nhiều lần trong ngày không tạo trùng. Lặp nhiều vòng để "bắt kịp" ngay cả
    khi một chuỗi task đã bị bỏ quên nhiều kỳ liên tiếp (VD: quá hạn 3 tháng liền).
    """
    today = timezone.localdate()
    with _khoa_sinh_viec:
        for task in list(Task.objects.filter(recurring_type__in=KY_NGAN, is_completed=False, recurrence_children__isnull=True)):
            if _ngay_cua_ky(task) >= today:
                continue
            if task.needs_accept:
                create_recurring_task(task)     # chỉ một kỳ mới, không sinh bù các kỳ đã trôi qua
                continue
            # Việc tự nhắc mình (VD chấm công) quên tích: dời sang kỳ hôm nay để nhắc lại, không để dồn đống.
            # Chưa tới kỳ kế tiếp thì vẫn để quá hạn.
            ky = _ky_sau(task)
            if ky == today:
                task.due_date = ky
                task.save()

        for _ in range(60):  # giới hạn an toàn: đủ bắt kịp 5 năm với chu kỳ hàng tháng
            due_tasks = list(Task.objects.filter(
                recurring_type__in=[Task.RECURRING_MONTHLY, Task.RECURRING_QUARTERLY],
                due_date__lt=today,
                recurrence_children__isnull=True,
            ))
            if not due_tasks:
                break
            for task in due_tasks:
                create_recurring_task(task)


@login_required
def task_reminder_api(request):
    """
    API cho popup nhắc nhở tự động: trả về các việc chưa hoàn thành của user
    (do user tạo hoặc được giao) đã quá hạn hoặc sắp đến hạn trong
    REMINDER_DAYS_AHEAD ngày tới.
    """
    generate_due_recurring_tasks()

    user = request.user
    today = timezone.now().date()
    deadline = today + timedelta(days=REMINDER_DAYS_AHEAD)

    tasks = Task.objects.filter(
        Q(created_by=user) | Q(assigned_to=user),
        is_completed=False,
        due_date__isnull=False,
        due_date__lte=deadline,
    ).order_by('due_date')

    items = [{
        'id': t.id,
        'title': t.title,
        'due_date': (t.due_time.strftime('%H:%M ') if t.due_time else '') + t.due_date.strftime('%d/%m/%Y'),
        'is_overdue': t.is_overdue,
        'priority': t.priority,
    } for t in tasks]

    return JsonResponse({'items': items})


@login_required
@require_POST
def task_create_api(request):
    """API tạo task mới."""
    try:
        form = TaskForm(request.POST, user=request.user)

        if form.is_valid():
            task = form.save(commit=False)
            task.created_by = request.user
            task.save()

            # Determine task type for current user
            task_type = task.get_task_type_for_user(request.user)

            return JsonResponse({
                'success': True,
                'message': 'Tạo công việc thành công!',
                'task': {
                    'id': task.id,
                    'title': task.title,
                    'description': task.description or '',
                    'due_date': task.due_date.strftime('%d/%m/%Y') if task.due_date else '',
                    'priority': task.priority,
                    'priority_display': task.get_priority_display(),
                    'category': task.category,
                    'category_display': task.get_category_display(),
                    'recurring_type': task.recurring_type,
                    'recurring_type_display': task.recurring_display,
                    'is_completed': task.is_completed,
                    'priority_display_class': task.priority_display_class,
                    'category_badge_class': task.category_badge_class,
                    'recurring_badge_class': task.recurring_badge_class,
                    'assigned_to_id': task.assigned_to.id if task.assigned_to else None,
                    'assigned_to_display': task.assigned_to_display,
                    'created_by_display': task.created_by_display,
                    'task_type': task_type,
                }
            })
        else:
            return JsonResponse({
                'success': False,
                'message': 'Dữ liệu không hợp lệ!',
                'errors': form.errors
            }, status=400)

    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Lỗi: {str(e)}'
        }, status=500)


@login_required
def task_detail_api(request, task_id):
    """API lấy chi tiết task để edit."""
    # User Isolation: Chỉ cho phép xem task của mình hoặc được giao
    task = get_object_or_404(
        Task,
        Q(created_by=request.user) | Q(assigned_to=request.user),
        id=task_id
    )

    return JsonResponse({
        'success': True,
        'task': {
            'id': task.id,
            'title': task.title,
            'description': task.description or '',
            'due_date': task.due_date.strftime('%Y-%m-%d') if task.due_date else '',
            'due_time': task.due_time.strftime('%H:%M') if task.due_time else '',
            'remind_before': task.remind_before,
            'priority': task.priority,
            'category': task.category,
            'recurring_type': task.recurring_type,
            'recurring_days': task.recurring_days,
            'is_completed': task.is_completed,
            'assigned_to': task.assigned_to.id if task.assigned_to else '',
            'assigned_to_display': task.assigned_to_display,
            'created_by_display': task.created_by_display,
        }
    })


@login_required
@require_POST
def task_update_api(request, task_id):
    """API cập nhật task."""
    try:
        # User Isolation: Chỉ cho phép update task của mình hoặc được giao
        task = get_object_or_404(
            Task,
            Q(created_by=request.user) | Q(assigned_to=request.user),
            id=task_id
        )

        # Nhân viên không có trường "Giao cho" trong form nên người được giao giữ nguyên
        form = TaskForm(request.POST, instance=task, user=request.user)

        if form.is_valid():
            task = form.save()

            # Determine task type for current user
            task_type = task.get_task_type_for_user(request.user)

            return JsonResponse({
                'success': True,
                'message': 'Cập nhật thành công!',
                'task': {
                    'id': task.id,
                    'title': task.title,
                    'description': task.description or '',
                    'due_date': task.due_date.strftime('%d/%m/%Y') if task.due_date else '',
                    'priority': task.priority,
                    'priority_display': task.get_priority_display(),
                    'category': task.category,
                    'category_display': task.get_category_display(),
                    'recurring_type': task.recurring_type,
                    'recurring_type_display': task.recurring_display,
                    'is_completed': task.is_completed,
                    'priority_display_class': task.priority_display_class,
                    'category_badge_class': task.category_badge_class,
                    'recurring_badge_class': task.recurring_badge_class,
                    'assigned_to_id': task.assigned_to.id if task.assigned_to else None,
                    'assigned_to_display': task.assigned_to_display,
                    'created_by_display': task.created_by_display,
                    'task_type': task_type,
                }
            })
        else:
            return JsonResponse({
                'success': False,
                'message': 'Dữ liệu không hợp lệ!',
                'errors': form.errors
            }, status=400)

    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Lỗi: {str(e)}'
        }, status=500)


@login_required
@require_POST
def task_delete_api(request, task_id):
    """API xóa task."""
    try:
        # User Isolation: Chỉ người tạo mới được xóa task
        task = get_object_or_404(Task, id=task_id, created_by=request.user)
        task_title = task.title
        task.delete()

        return JsonResponse({
            'success': True,
            'message': f'Đã xóa công việc "{task_title}"!'
        })

    except Exception as e:
        return JsonResponse({
            'success': False,
            'message': f'Lỗi: {str(e)}'
        }, status=500)
