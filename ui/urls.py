from django.urls import path

from . import views
from .views import PulseForgePageView

urlpatterns = [
    path('', PulseForgePageView.as_view(page_key='landing'), name='landing'),
    path('demo', PulseForgePageView.as_view(page_key='demo'), name='demo'),
    path('client/profile', PulseForgePageView.as_view(page_key='client_profile'), name='client_profile'),
    path('client/memberships', PulseForgePageView.as_view(page_key='client_memberships'), name='client_memberships'),
    path('client/schedule', PulseForgePageView.as_view(page_key='client_schedule'), name='client_schedule'),
    path('client/bookings', PulseForgePageView.as_view(page_key='client_bookings'), name='client_bookings'),
    path('client/attendances', PulseForgePageView.as_view(page_key='client_attendances'), name='client_attendances'),
    path('client/payments', PulseForgePageView.as_view(page_key='client_payments'), name='client_payments'),
    path('staff/clients', PulseForgePageView.as_view(page_key='staff_clients'), name='staff_clients'),
    path('staff/sales', PulseForgePageView.as_view(page_key='staff_sales'), name='staff_sales'),
    path('staff/schedule', PulseForgePageView.as_view(page_key='staff_schedule'), name='staff_schedule'),
    path('staff/bookings', PulseForgePageView.as_view(page_key='staff_bookings'), name='staff_bookings'),
    path('staff/attendances', PulseForgePageView.as_view(page_key='staff_attendances'), name='staff_attendances'),
    path('staff/crm', PulseForgePageView.as_view(page_key='staff_crm'), name='staff_crm'),
    path('trainer/schedule', PulseForgePageView.as_view(page_key='trainer_schedule'), name='trainer_schedule'),
    path('trainer/groups', PulseForgePageView.as_view(page_key='trainer_groups'), name='trainer_groups'),
    path('trainer/attendances', PulseForgePageView.as_view(page_key='trainer_attendances'), name='trainer_attendances'),
    path('manager/kpis', PulseForgePageView.as_view(page_key='manager_kpis'), name='manager_kpis'),
    path('manager/reports', PulseForgePageView.as_view(page_key='manager_reports'), name='manager_reports'),
    path('admin/users', PulseForgePageView.as_view(page_key='admin_users'), name='admin_users'),
    path('admin/audit', PulseForgePageView.as_view(page_key='admin_audit'), name='admin_audit'),
    path('auth/login', views.login_view, name='login'),
    path('system/save-page-screenshot/', views.save_page_screenshot, name='save_page_screenshot'),
]
