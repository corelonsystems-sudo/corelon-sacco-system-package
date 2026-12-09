from django.urls import path
from . import views

app_name = 'loans'

urlpatterns = [
    # Loan Management
    path('', views.loan_dashboard, name='loan_dashboard'),
    path('list/', views.loan_list, name='loan_list'),
    path('create/', views.loan_create, name='loan_create'),
    path('<int:pk>/', views.loan_detail, name='loan_detail'),
    path('<int:pk>/update/', views.loan_update, name='loan_update'),
    path('<int:pk>/approve/', views.loan_approve, name='loan_approve'),
    path('<int:pk>/reject/', views.loan_reject, name='loan_reject'),
    path('<int:pk>/disburse/', views.loan_disburse, name='loan_disburse'),
    path('<int:pk>/repayment/', views.loan_repayment, name='loan_repayment'),
    path('<int:pk>/print/', views.loan_print, name='loan_print'),
    
    # Loan Products
    path('products/', views.loan_products, name='loan_products'),
    path('products/create/', views.loan_product_create, name='loan_product_create'),
    path('products/<int:pk>/update/', views.loan_product_update, name='loan_product_update'),
    path('products/<int:pk>/delete/', views.loan_product_delete, name='loan_product_delete'),
    
    # Guarantors
    path('<int:loan_pk>/guarantors/', views.loan_guarantors, name='loan_guarantors'),
    path('<int:loan_pk>/guarantors/add/', views.add_guarantor, name='add_guarantor'),
    path('<int:loan_pk>/guarantors/add/ajax/', views.add_guarantor_ajax, name='add_guarantor_ajax'),
    
    # Legacy appointment URLs (for backward compatibility)
    path('appointment_list/', views.loan_list, name='appointment_list'),
    path('appointment/<int:pk>/', views.loan_detail, name='appointment_detail'),
    
    # AJAX Endpoints for Modals
    path('ajax/appointment-create/', views.appointment_create_ajax, name='appointment_create_ajax'),
    path('ajax/application/', views.loan_application_ajax, name='loan_application_ajax'),
    path('<int:pk>/ajax/update/', views.appointment_update_ajax, name='appointment_update_ajax'),
    path('ajax/get-loan-products/', views.get_loan_products_ajax, name='get_loan_products_ajax'),
    path('ajax/repayment/', views.loan_repayment_ajax, name='loan_repayment_ajax'),
    path('ajax/member-loans/<int:member_id>/', views.get_member_loans_ajax, name='get_member_loans_ajax'),
]
