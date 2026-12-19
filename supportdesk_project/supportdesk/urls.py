from django.urls import include, path
from django.contrib.auth import views as auth_views
from . import views

app_name = 'supportdesk'
urlpatterns = [
    path('', views.landing, name='landing'),
    path('login/', views.RateLimitedLoginView.as_view(), name='login'),
    path('logout/', auth_views.LogoutView.as_view(), name='logout'),
    path('password-reset/', auth_views.PasswordResetView.as_view(template_name='supportdesk/auth.html', extra_context={'mode': 'Reset password'}), name='password_reset'),
    path('password-reset/done/', auth_views.PasswordResetDoneView.as_view(template_name='supportdesk/auth.html', extra_context={'mode': 'Email sent'}), name='password_reset_done'),
    path('password-reset/<uidb64>/<token>/', auth_views.PasswordResetConfirmView.as_view(template_name='supportdesk/auth.html', extra_context={'mode': 'Choose a new password'}), name='password_reset_confirm'),
    path('password-reset/complete/', auth_views.PasswordResetCompleteView.as_view(template_name='supportdesk/auth.html', extra_context={'mode': 'Password updated'}), name='password_reset_complete'),
    path('password/change/', views.password_change, name='password_change'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('tickets/', views.ticket_list, name='ticket_list'),
    path('submit/', views.ticket_create, name='submit'),
    path('tickets/new/', views.ticket_create, name='ticket_create'),
    path('tickets/<int:pk>/', views.ticket_detail, name='ticket_detail'),
    path('tickets/<int:pk>/reply/', views.ticket_reply, name='ticket_reply'),
    path('tickets/<int:pk>/update/', views.ticket_update, name='ticket_update'),
    path('tickets/<int:pk>/routing/', views.ticket_routing, name='ticket_routing'),
    path('attachments/<int:pk>/', views.ticket_attachment, name='ticket_attachment'),
    path('notifications/', views.notifications, name='notifications'),
    path('reports/', views.reports, name='reports'),
    path('profile/', views.profile_settings, name='profile'),
    path('admin-area/', views.admin_area, name='admin_area'),
    path('admin-area/accounts/', views.accounts, name='accounts'),
    path('admin-area/accounts/<int:pk>/', views.accounts, name='account_edit'),
    path('admin-area/accounts/<int:pk>/deactivate/', views.account_access, {'active':False}, name='account_deactivate'),
    path('admin-area/accounts/<int:pk>/reactivate/', views.account_access, {'active':True}, name='account_reactivate'),
]