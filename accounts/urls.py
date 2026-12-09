from django.urls import path
from . import views

app_name = 'accounts'

urlpatterns = [
    path('login/', views.CustomLoginView.as_view(), name='login'),
    path('logout/', views.custom_logout_view, name='logout'),
    path('profile/', views.profile, name='profile'),
    path('password-change/', views.CustomPasswordChangeView.as_view(), name='password_change'),
    path('dashboard/', views.accounts_dashboard, name='accounts_dashboard'),
    path('ajax/<int:pk>/approve/', views.approve_member_modal, name='approve_member_modal'),
    path('users/', views.user_list, name='user_list'),
    path('users/new/', views.user_form, name='user_create'),
    path('users/<int:pk>/edit/', views.user_form, name='user_edit'),
    path('users/<int:pk>/toggle-active/', views.user_toggle_active, name='user_toggle_active'),
    path('users/<int:pk>/reset-password/', views.user_reset_password, name='user_reset_password'),
]
