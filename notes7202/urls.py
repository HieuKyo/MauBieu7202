from django.urls import path

from . import quan_tri, views

app_name = 'notes7202'

urlpatterns = [
    path('kiem-tra-ip/', views.check_ip_view, name='check_ip'),
    path('api/https/', views.https_api, name='https'),
    path('api/login/', views.login_api, name='login'),
    path('api/logout/', views.logout_api, name='logout'),
    path('api/register/', views.register_api, name='register'),
    path('api/avatar/', views.avatar_set_api, name='avatar_set'),
    path('api/avatar/delete/', views.avatar_delete_api, name='avatar_delete'),
    path('api/avatar/<int:user_id>/', views.avatar_api, name='avatar'),
    path('api/directory/', views.directory_api, name='directory'),
    path('api/sync/', views.sync_api, name='sync'),
    path('api/messages/send/', views.message_send_api, name='message_send'),
    path('api/messages/read/', views.message_read_api, name='message_read'),
    path('api/messages/<int:message_id>/image/', views.message_image_api, name='message_image'),
    path('api/messages/<int:message_id>/file/', views.message_file_api, name='message_file'),
    path('api/messages/<int:message_id>/react/', views.message_react_api, name='message_react'),
    path('api/messages/<int:message_id>/recall/', views.message_recall_api, name='message_recall'),
    path('api/messages/hide/', views.message_hide_api, name='message_hide'),
    path('api/messages/<int:message_id>/status/', views.message_status_api, name='message_status'),
    path('api/notices/<int:notice_id>/read/', views.notice_read_api, name='notice_read'),
    path('api/remote/machines/<int:user_id>/', views.remote_machines_api, name='remote_machines'),
    path('api/remote/ask/', views.remote_ask_api, name='remote_ask'),
    path('api/remote/start/', views.remote_start_api, name='remote_start'),
    path('api/remote/<int:phien_id>/refuse/', views.remote_refuse_api, name='remote_refuse'),
    path('api/update/', views.update_download_api, name='update_download'),
    path('api/tasks/create/', views.task_create_api, name='task_create'),
    path('api/docs/act/', views.docs_act_api, name='docs_act'),
    path('api/tasks/<int:task_id>/update/', views.task_update_api, name='task_update'),
    path('api/tasks/<int:task_id>/status/', views.task_status_api, name='task_status'),
    path('api/tasks/<int:task_id>/delete/', views.task_delete_api, name='task_delete'),

    # Quản trị (superuser)
    path('quan-tri/', quan_tri.nhan_vien_view, name='qt_nhan_vien'),
    path('quan-tri/duyet-ip/<int:user_id>/', quan_tri.duyet_ip, name='qt_duyet_ip'),
    path('quan-tri/dang-xuat/<int:token_id>/', quan_tri.dang_xuat_may, name='qt_dang_xuat'),
    path('quan-tri/khach/', quan_tri.khach_view, name='qt_khach'),
    path('quan-tri/khach/<int:pk>/<str:viec>/', quan_tri.xu_ly_khach, name='qt_xu_ly_khach'),
    path('quan-tri/xoa-anh/<int:user_id>/', quan_tri.xoa_anh, name='qt_xoa_anh'),
    path('quan-tri/anh/<int:user_id>/', quan_tri.xem_anh, name='qt_xem_anh'),
    path('quan-tri/thong-bao/', quan_tri.thong_bao_view, name='qt_thong_bao'),
    path('quan-tri/thong-bao/<int:pk>/ket-thuc/', quan_tri.ket_thuc_thong_bao, name='qt_ket_thuc_thong_bao'),
    path('quan-tri/thong-ke/', quan_tri.thong_ke_view, name='qt_thong_ke'),
    path('quan-tri/cap-nhat/', quan_tri.cap_nhat_view, name='qt_cap_nhat'),
    path('quan-tri/cap-nhat/<int:pk>/doi/', quan_tri.doi_phat_hanh, name='qt_doi_phat_hanh'),
    path('quan-tri/gui-file/', quan_tri.gui_file_view, name='qt_gui_file'),
    path('quan-tri/tu-xa/', quan_tri.tu_xa_view, name='qt_tu_xa'),
    path('quan-tri/cai-dat/', quan_tri.cai_dat_view, name='qt_cai_dat'),
]
