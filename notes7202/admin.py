from django.contrib import admin

from .models import DesktopToken


@admin.register(DesktopToken)
class DesktopTokenAdmin(admin.ModelAdmin):
    """Xóa một dòng = buộc máy đó đăng nhập lại."""
    list_display = ['user', 'machine', 'ip', 'created_at', 'last_used']
    search_fields = ['user__username', 'machine', 'ip']
    readonly_fields = ['user', 'machine', 'ip', 'created_at', 'last_used']

    def has_add_permission(self, request):
        return False
