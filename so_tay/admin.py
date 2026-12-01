from django.contrib import admin

from .models import CachLam, Buoc, GopY


class BuocInline(admin.StackedInline):
    model = Buoc
    extra = 0


@admin.register(CachLam)
class CachLamAdmin(admin.ModelAdmin):
    list_display = ('tieu_de', 'nhom', 'nguoi_tao', 'ngay_sua', 'luot_xem')
    list_filter = ('nhom',)
    search_fields = ('tieu_de', 'mo_ta', 'nguoi_tao__username')
    inlines = [BuocInline]


@admin.register(GopY)
class GopYAdmin(admin.ModelAdmin):
    list_display = ('cach_lam', 'so_buoc', 'nguoi_gui', 'ngay_tao', 'da_xu_ly')
    list_filter = ('da_xu_ly',)
    search_fields = ('noi_dung', 'cach_lam__tieu_de')
