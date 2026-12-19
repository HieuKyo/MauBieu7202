"""
Báo cáo Điện lực.
"""
from django.shortcuts import render
from django.contrib.auth.decorators import login_required


@login_required
def dien_luc_report_view(request):
    """Giao diện báo cáo Điện lực - xử lý client-side"""
    return render(request, 'templates_app/reports/dien_luc.html')
