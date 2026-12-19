from django.urls import path

from . import views

app_name = 'so_tay'

urlpatterns = [
    path('', views.danh_sach, name='danh_sach'),
    path('them/', views.them, name='them'),
    path('<int:pk>/', views.chi_tiet, name='chi_tiet'),
    path('<int:pk>/sua/', views.sua, name='sua'),
    path('<int:pk>/xoa/', views.xoa, name='xoa'),
    path('<int:pk>/word/', views.xuat_word, name='xuat_word'),
    path('<int:pk>/huu-ich/', views.huu_ich, name='huu_ich'),
    path('<int:pk>/gop-y/', views.gop_y, name='gop_y'),
    path('<int:pk>/lich-su/', views.lich_su, name='lich_su'),
    path('<int:pk>/lich-su/<int:so>/', views.phien_ban, name='phien_ban'),
    path('gop-y/<int:pk>/xu-ly/', views.gop_y_xu_ly, name='gop_y_xu_ly'),
    path('gop-y/<int:pk>/xoa/', views.gop_y_xoa, name='gop_y_xoa'),
    path('anh/<int:pk>/', views.xem_anh, name='anh'),
]
