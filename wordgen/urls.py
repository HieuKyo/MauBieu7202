"""
URL configuration for wordgen project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path("admin/", admin.site.urls),
    path("payroll/", include("payroll_statistics.urls")),
    path("salary/", include("salary.urls")),
    path("tax-payment/", include("tax_payment.urls")),
    path("kpi-tool/", include("kpi_tool.urls")),
    path("tasks/", include("tasks.urls")),
    path("savings/", include("savings_calculator.urls")),
    path("quiz/", include("quiz.urls")),
    path("messaging/", include("messaging.urls")),
    path("van-ban/", include("document_registry.urls")),
    path("led/", include("led_board.urls")),
    path("kh360/", include("kh360.urls")),
    path("so-tay/", include("so_tay.urls")),
    path("notes7202/", include("notes7202.urls")),
    path("", include("templates_app.urls")),
]

# Serve media files (internal system - always serve)
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
