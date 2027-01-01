from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('templates_app', '0110_quyet_toan_ky_bao_cao'),
    ]

    operations = [
        migrations.AlterField(
            model_name='baocaoky',
            name='loai',
            field=models.CharField(choices=[('ton_quy_atm', 'Tồn quỹ bình quân ATM'), ('tien_mat_bq', 'Tiền mặt bình quân tại quỹ'), ('mo_tai_khoan', 'Mở tài khoản'), ('nop_rut_atm', 'Nộp/rút ATM'), ('thu_ho', 'Thu hộ học phí và điện lực'), ('tiet_kiem_tra_lai', 'KH Tiết kiệm trả lãi qua TKTGTT'), ('lai_ton_dong', 'Lãi tồn đọng (GLST07)'), ('lai_du_thu_6_thang', 'Lãi dự thu trên 6 tháng (GLST80)'), ('qt_mau_30', 'Quyết toán - Mẫu 30/QT'), ('qt_mau_31', 'Quyết toán - Mẫu 31/QT'), ('mau_1a_thien_tinh', 'Mẫu 1A Thiện Tính')], max_length=30, verbose_name='Báo cáo'),
        ),
    ]
