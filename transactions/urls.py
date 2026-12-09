from django.urls import path
from . import views

app_name = 'transactions'

urlpatterns = [
    path('', views.transactions_dashboard, name='transactions_dashboard'),
    
    # SACCO Share and Savings URLs
    path('shares/', views.shares_dashboard, name='shares'),
    path('savings/', views.savings_dashboard, name='savings'),
    path('deposits/', views.deposits_list, name='deposits_list'),
    path('withdrawals/', views.withdrawals_list, name='withdrawals_list'),
    path('all/', views.all_transactions_list, name='all_transactions_list'),
    
    # Invoice URLs
    path('invoices/', views.invoice_list, name='invoice_list'),
    path('invoices/create/', views.invoice_create, name='invoice_create'),
    path('invoices/create-for-patient/', views.invoice_create_for_patient, name='invoice_create_for_patient'),
    path('invoices/<int:pk>/', views.invoice_detail, name='invoice_detail'),
    path('invoices/<int:pk>/edit/', views.invoice_edit, name='invoice_edit'),
    path('invoices/<int:pk>/pdf/', views.invoice_pdf, name='invoice_pdf'),
    path('invoices/<int:pk>/status/', views.invoice_status_update, name='invoice_status_update'),
    path('invoices/bulk-action/', views.bulk_invoice_action, name='bulk_invoice_action'),
    path('invoices/aging-report/', views.invoice_aging_report, name='invoice_aging_report'),
    path('members/<str:patient_id>/draft-invoices/', views.patient_draft_invoices, name='patient_draft_invoices'),
    path('invoices/<int:pk>/send-email/', views.send_invoice_email, name='invoice_send_email'),
    
    # Payment URLs
    path('payments/create/', views.payment_create, name='payment_create'),
    path('invoices/<int:invoice_pk>/payment/', views.payment_create, name='payment_create_for_invoice'),
    path('payments/', views.payment_list, name='payment_list'),
    path('payments/<int:pk>/', views.payment_detail, name='payment_detail'),
    path('payments/<int:pk>/receipt/', views.payment_receipt, name='payment_receipt'),
    
    # Insurance Claim URLs
    path('claims/create/', views.insurance_claim_create, name='insurance_claim_create'),
    path('invoices/<int:invoice_pk>/claim/', views.insurance_claim_create, name='insurance_claim_create_for_invoice'),
    path('claims/', views.insurance_claim_list, name='insurance_claim_list'),
    path('claims/<int:pk>/print/', views.insurance_claim_print, name='insurance_claim_print'),
    
    # Payment Plan URLs
    path('payment-plans/', views.payment_plan_list, name='payment_plan_list'),
    path('invoices/<int:invoice_pk>/payment-plan/', views.payment_plan_create, name='payment_plan_create'),
    path('payment-plans/<int:pk>/', views.payment_plan_detail, name='payment_plan_detail'),
    
    # Transaction Receipt Printouts
    path('receipt/<int:pk>/', views.transaction_receipt, name='transaction_receipt'),
    path('receipt/savings/<int:pk>/', views.savings_receipt, name='savings_receipt'),
    path('receipt/loan/<int:pk>/', views.loan_receipt, name='loan_receipt'),
    path('receipt/shares/<int:pk>/', views.share_receipt, name='share_receipt'),
    path('receipt/dividend/<int:pk>/', views.dividend_receipt, name='dividend_receipt'),
    
    # Transaction Detail Modal (AJAX)
    path('ajax/detail/<int:pk>/', views.transaction_detail_modal, name='transaction_detail_modal'),
    
    # AJAX URLs
    path('ajax/invoices/create-full/', views.invoice_create_full_ajax, name='invoice_create_full_ajax'),
    path('ajax/invoices/create/', views.invoice_create_ajax, name='invoice_create_ajax'),
    path('api/service-price/', views.get_service_price, name='get_service_price'),
    path('ajax/payment/record/', views.payment_record_ajax, name='payment_record_ajax'),
    path('ajax/invoices/for-patient/', views.invoices_for_patient_ajax, name='invoices_for_patient_ajax'),
    path('ajax/dividends/profit/', views.get_profit_for_period, name='get_profit_for_period'),
    path('debug/payment/', views.payment_debug, name='payment_debug'),
    path('test/payment/', views.payment_test, name='payment_test'),
    
    # SACCO AJAX Endpoints for Modals
    path('ajax/shares/purchase/', views.share_purchase_ajax, name='share_purchase_ajax'),
    path('ajax/savings/deposit/', views.savings_deposit_ajax, name='savings_deposit_ajax'),
    path('ajax/savings/withdrawal/', views.savings_withdrawal_ajax, name='savings_withdrawal_ajax'),

    # Savings account detail
    path('savings/<int:pk>/', views.savings_account_detail, name='savings_account_detail'),
    
    # Dividends management
    path('dividends/', views.dividends, name='dividends'),
    path('dividends/create/', views.dividend_create, name='dividend_create'),
    path('dividends/<int:pk>/', views.dividend_detail, name='dividend_detail'),
    path('dividends/<int:pk>/approve/', views.dividend_approve, name='dividend_approve'),
    path('dividends/<int:pk>/pay/', views.dividend_pay, name='dividend_pay'),
]
