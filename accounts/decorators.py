"""
Custom decorators for SACCO system
"""
from django.contrib.auth.decorators import user_passes_test
from django.shortcuts import redirect
from django.contrib import messages
from functools import wraps


def sacco_staff_required(function=None, redirect_url='accounts:login'):
    """
    Decorator for views that checks if the user is SACCO staff.
    SACCO staff includes: managers, loan officers, tellers, and admin.
    """
    def check_staff(user):
        if not user.is_authenticated:
            return False
        # Check if user is superuser/staff or has staff role
        if user.is_superuser or user.is_staff:
            return True
        # Check for SACCO staff roles
        if hasattr(user, 'role'):
            staff_roles = ['manager', 'loan_officer', 'teller', 'accountant', 'admin']
            return user.role in staff_roles
        return False
    
    actual_decorator = user_passes_test(
        check_staff,
        login_url=redirect_url,
        redirect_field_name='next'
    )
    
    if function:
        return actual_decorator(function)
    return actual_decorator


def manager_required(function=None, redirect_url='accounts:login'):
    """
    Decorator for views that require manager-level access.
    """
    def check_manager(user):
        if not user.is_authenticated:
            return False
        if user.is_superuser:
            return True
        if hasattr(user, 'role'):
            return user.role in ['manager', 'admin']
        return False
    
    actual_decorator = user_passes_test(
        check_manager,
        login_url=redirect_url,
        redirect_field_name='next'
    )
    
    if function:
        return actual_decorator(function)
    return actual_decorator


def loan_officer_required(function=None, redirect_url='accounts:login'):
    """
    Decorator for views that require loan officer access.
    """
    def check_loan_officer(user):
        if not user.is_authenticated:
            return False
        if user.is_superuser:
            return True
        if hasattr(user, 'role'):
            return user.role in ['loan_officer', 'manager', 'admin']
        return False
    
    actual_decorator = user_passes_test(
        check_loan_officer,
        login_url=redirect_url,
        redirect_field_name='next'
    )
    
    if function:
        return actual_decorator(function)
    return actual_decorator


def teller_required(function=None, redirect_url='accounts:login'):
    """
    Decorator for views that require teller access.
    """
    def check_teller(user):
        if not user.is_authenticated:
            return False
        if user.is_superuser:
            return True
        if hasattr(user, 'role'):
            return user.role in ['teller', 'manager', 'admin']
        return False
    
    actual_decorator = user_passes_test(
        check_teller,
        login_url=redirect_url,
        redirect_field_name='next'
    )
    
    if function:
        return actual_decorator(function)
    return actual_decorator


# Legacy compatibility - alias for medical_staff_required
medical_staff_required = sacco_staff_required


def admin_required(function=None, redirect_url='accounts:login'):
    """
    Decorator for views that require SACCO administrator access.
    """
    def check_admin(user):
        if not user.is_authenticated:
            return False
        if user.is_superuser:
            return True
        if hasattr(user, 'role'):
            return user.role == 'admin'
        return False

    actual_decorator = user_passes_test(
        check_admin,
        login_url=redirect_url,
        redirect_field_name='next'
    )

    if function:
        return actual_decorator(function)
    return actual_decorator
