from django.urls import path
from . import views
from . import member_portal_views
from . import portal_features

app_name = 'members'

urlpatterns = [
    # SACCO Dashboard
    path('', views.dashboard, name='dashboard'),
    
    # Member Management
    path('portal-requests/', portal_features.staff_portal_requests, name='staff_portal_requests'),
    path('portal-requests/<int:pk>/', portal_features.staff_portal_request_detail, name='staff_portal_request_detail'),
    path('list/', views.member_list, name='member_list'),
    path('register/', views.member_register, name='member_register'),
    path('<int:pk>/update/', views.MemberUpdateView.as_view(), name='member_update'),
    path('<str:member_number>/print/', views.member_details_print, name='member_details_print'),
    
    # Legacy patient URLs (kept for backward compatibility during transition)
    path('patient_list/', views.member_list, name='patient_list'),
    path('patient_register/', views.member_register, name='patient_register'),
    path('patient/<str:member_number>/', views.member_detail, name='patient_detail'),
    
    # AJAX Endpoints for Modals
    path('ajax/register/', views.member_register_ajax, name='member_register_ajax'),
    path('ajax/get-active-members/', views.get_active_members_ajax, name='get_active_members_ajax'),
    path('ajax/get-member-savings/<int:member_id>/', views.get_member_savings_ajax, name='get_member_savings_ajax'),
    path('ajax/<int:pk>/update/', views.member_update_modal, name='member_update_modal_ajax'),
    
    # ===== MEMBER PORTAL (Self-Service) =====
    path('portal/login/', member_portal_views.member_login, name='member_login'),
    path('portal/logout/', member_portal_views.member_logout, name='member_logout'),
    path('portal/change-password/', member_portal_views.member_change_password, name='member_change_password'),
    path('portal/dashboard/', member_portal_views.member_dashboard, name='member_dashboard'),
    path('portal/profile/', member_portal_views.member_profile, name='member_profile'),
    path('portal/savings/', member_portal_views.member_savings, name='member_savings'),
    path('portal/loans/', member_portal_views.member_loans, name='member_loans'),
    path('portal/shares/', member_portal_views.member_shares, name='member_shares'),
    path('portal/transactions/', member_portal_views.member_transactions, name='member_transactions'),
    path('portal/statement/', member_portal_views.member_statements, name='member_statement'),
    path('portal/statement/print/', member_portal_views.member_statement_print, name='member_statement_print'),
    path('portal/financial-statement/', member_portal_views.member_financial_statement, name='member_financial_statement'),
    path('portal/financial-statement/print/', member_portal_views.member_financial_statement_print, name='member_financial_statement_print'),
    path('portal/loans/<int:pk>/', portal_features.member_loan_detail, name='member_loan_detail'),
    path('portal/loans/<int:pk>/print/', portal_features.member_loan_print, name='member_loan_print'),
    path('portal/transactions/<int:pk>/receipt/', portal_features.member_transaction_receipt, name='member_transaction_receipt'),
    path('portal/dividends/', portal_features.member_dividends, name='member_dividends'),
    path('portal/dividends/<int:pk>/receipt/', portal_features.member_dividend_receipt, name='member_dividend_receipt'),
    path('portal/notifications/', portal_features.member_notifications, name='member_notifications'),
    path('portal/notifications/<int:pk>/', portal_features.member_notification_open, name='member_notification_open'),
    path('portal/profile/edit/', portal_features.member_profile_edit, name='member_profile_edit'),
    path('portal/savings/withdraw/', portal_features.member_withdrawal_request, name='member_withdrawal_request'),
    path('portal/requests/', portal_features.member_requests, name='member_requests'),
    path('portal/requests/<int:pk>/cancel/', portal_features.member_request_cancel, name='member_request_cancel'),
    path('portal/forgot-password/', portal_features.MemberPasswordResetView.as_view(), name='member_password_reset'),
    path('portal/forgot-password/sent/', portal_features.MemberPasswordResetDoneView.as_view(), name='member_password_reset_done'),
    path('portal/reset/<uidb64>/<token>/', portal_features.MemberPasswordResetConfirmView.as_view(), name='member_password_reset_confirm'),
    path('portal/reset/done/', portal_features.MemberPasswordResetCompleteView.as_view(), name='member_password_reset_complete'),

    path('<str:member_number>/statement/print/', views.member_statement_staff_print, name='member_statement_staff_print'),
    path('<str:member_number>/send-credentials/', views.member_send_credentials, name='member_send_credentials'),
    path('<str:member_number>/reset-password/', views.member_reset_password, name='member_reset_password'),

    # Catch-all member detail must stay last so it does not shadow other paths
    path('<str:member_number>/', views.member_detail, name='member_detail'),
]
