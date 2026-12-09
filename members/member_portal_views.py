"""
SACCO Member Portal Views
Self-service portal for members to view their account details
"""

from django.db import models
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Sum, Q
from django.utils import timezone
from datetime import datetime, timedelta
from decimal import Decimal
from functools import wraps

from django.core.paginator import Paginator
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme, urlencode

from .models import Member
from .portal_utils import member_loan_summary, sync_due_reminders, upcoming_loan_payments
from transactions.models import Transaction, SavingsAccount
from loans.models import Loan, LoanRepayment


# Decorator to ensure only members can access
def member_required(view_func):
    """Decorator to restrict access to member users only"""
    @wraps(view_func)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            messages.warning(request, 'Please log in to access your account.')
            return redirect(f"{reverse('members:member_login')}?{urlencode({'next': request.get_full_path()})}")
        
        # Check if user is linked to a member account
        try:
            # Use filter().first() to handle potential duplicate emails
            # Prioritize active members
            member = Member.objects.filter(
                email=request.user.email,
                is_active_member=True
            ).order_by('-registration_date').first()
            
            if not member:
                # If no active member, try any member with this email
                member = Member.objects.filter(email=request.user.email).order_by('-registration_date').first()
            
            if not member:
                messages.error(request, 'No member account found for your user. Please contact admin.')
                logout(request)
                return redirect('members:member_login')
            
            request.member = member  # Attach member to request
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error in member_required decorator: {str(e)}")
            messages.error(request, 'An error occurred. Please contact admin.')
            logout(request)
            return redirect('members:member_login')

        # Enforce password change before accessing the portal
        if getattr(request.user, 'must_change_password', False):
            if request.resolver_match and request.resolver_match.url_name != 'member_change_password':
                messages.warning(request, 'For security, please change your password before continuing.')
                return redirect('members:member_change_password')

        try:
            sync_due_reminders(member)
        except Exception:
            pass
        request.unread_notifications = member.notifications.filter(is_read=False).count()
        return view_func(request, *args, **kwargs)
    return wrapper


def member_login(request):
    """Member login page"""
    if request.user.is_authenticated:
        # If already logged in, redirect to dashboard
        try:
            # Use filter().first() to handle potential duplicate emails
            member = Member.objects.filter(email=request.user.email, is_active_member=True).first()
            if member:
                return redirect('members:member_dashboard')
            logout(request)
        except Exception:
            logout(request)
    
    if request.method == 'POST':
        email = request.POST.get('email')
        password = request.POST.get('password')
        
        # Try to find member by email
        try:
            # Use filter().first() to get the most recent active member with this email
            # Prioritize active members, then order by most recent registration
            member = Member.objects.filter(email=email).filter(
                is_active_member=True
            ).order_by('-registration_date').first()
            
            if not member:
                # If no active member, check for any member with this email
                member = Member.objects.filter(email=email).order_by('-registration_date').first()
            
            if not member:
                messages.error(request, 'No member account found with this email.')
                return render(request, 'members/portal/login_theme.html')
            
            # Authenticate using username (email)
            user = authenticate(request, username=email, password=password)
            
            if user is not None:
                # Check member status
                if member.membership_status != 'active':
                    messages.error(request, f'Your membership is {member.membership_status}. Please contact admin.')
                    return render(request, 'members/portal/login_theme.html')
                
                # Capture first-login state before login() updates last_login
                is_first_login = user.last_login is None or getattr(user, 'must_change_password', False)

                login(request, user)

                # Force password change if flagged or on first login
                if is_first_login:
                    if not user.must_change_password:
                        user.must_change_password = True
                        user.save(update_fields=['must_change_password'])
                    messages.warning(request, 'Welcome! For security, please change your temporary password.')
                    return redirect('members:member_change_password')
                
                messages.success(request, f'Welcome back, {member.get_full_name()}!')
                
                # Redirect to next page or dashboard
                next_url = request.POST.get('next') or request.GET.get('next')
                if next_url and url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
                    return redirect(next_url)
                return redirect('members:member_dashboard')
            else:
                messages.error(request, 'Invalid email or password.')
        except Exception as e:
            import logging
            logger = logging.getLogger(__name__)
            logger.error(f"Error during member login for {email}: {str(e)}")
            messages.error(request, 'An error occurred during login. Please contact admin.')
    
    return render(request, 'members/portal/login_theme.html')


def member_logout(request):
    """Member logout"""
    logout(request)
    messages.success(request, 'You have been logged out successfully.')
    return redirect('members:member_login')


@member_required
def member_change_password(request):
    """Change member password"""
    from django.contrib.auth import update_session_auth_hash
    from .member_emails import send_password_changed_email
    
    member = request.member
    
    if request.method == 'POST':
        old_password = request.POST.get('old_password')
        new_password1 = request.POST.get('new_password1')
        new_password2 = request.POST.get('new_password2')
        
        # Validate old password
        if not request.user.check_password(old_password):
            messages.error(request, 'Your current password is incorrect.')
            return render(request, 'members/portal/change_password_theme.html', {'member': member})
        
        # Validate new passwords match
        if new_password1 != new_password2:
            messages.error(request, 'New passwords do not match.')
            return render(request, 'members/portal/change_password_theme.html', {'member': member})
        
        # Validate password strength
        if len(new_password1) < 8:
            messages.error(request, 'Password must be at least 8 characters long.')
            return render(request, 'members/portal/change_password_theme.html', {'member': member})
        
        # Check password is different from old
        if old_password == new_password1:
            messages.error(request, 'New password must be different from current password.')
            return render(request, 'members/portal/change_password_theme.html', {'member': member})
        
        # Change password
        request.user.set_password(new_password1)
        request.user.must_change_password = False
        request.user.save()
        
        # Update session to prevent logout
        update_session_auth_hash(request, request.user)
        
        # Send confirmation email
        try:
            send_password_changed_email(member)
        except Exception:
            import logging
            logging.getLogger(__name__).exception('Password-changed email to %s failed', member.email)
        
        messages.success(request, '✅ Password changed successfully! You can now access your account.')
        return redirect('members:member_dashboard')
    
    # Check if this is forced password change (first login)
    is_first_login = getattr(request.user, 'must_change_password', False)
    
    return render(request, 'members/portal/change_password_theme.html', {
        'member': member,
        'is_first_login': is_first_login
    })


@member_required
def member_dashboard(request):
    """Member personal dashboard"""
    member = request.member
    
    # Get savings accounts
    savings_accounts = SavingsAccount.objects.filter(member=member)
    total_savings = savings_accounts.aggregate(Sum('current_balance'))['current_balance__sum'] or 0
    
    # Get share capital (from Member model)
    total_shares = member.share_value or 0
    
    loan_summary = member_loan_summary(member)
    active_loans = loan_summary['active_loans']
    pending_loans = loan_summary['pending_loans']
    completed_loans = loan_summary['completed_loans']
    total_borrowed = loan_summary['total_borrowed']
    total_repaid = loan_summary['total_repaid']
    outstanding_balance = loan_summary['outstanding_balance']
    upcoming_payments = upcoming_loan_payments(member)

    # Recent transactions (last 10)
    recent_transactions = Transaction.objects.filter(
        member=member,
        status='completed'
    ).order_by('-transaction_date')[:10]
    
    # Get monthly activity
    thirty_days_ago = timezone.now().date() - timedelta(days=30)
    monthly_deposits = Transaction.objects.filter(
        member=member,
        transaction_type='savings_deposit',
        transaction_date__date__gte=thirty_days_ago,
        status='completed'
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    monthly_withdrawals = Transaction.objects.filter(
        member=member,
        transaction_type='savings_withdrawal',
        transaction_date__date__gte=thirty_days_ago,
        status='completed'
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    # Calculate total balance
    total_balance = total_savings + total_shares
    
    context = {
        'member': member,
        'savings_accounts': savings_accounts,
        'total_savings': total_savings,
        'total_shares': total_shares,
        'total_balance': total_balance,
        'active_loans': active_loans,
        'pending_loans': pending_loans,
        'completed_loans_count': completed_loans.count(),
        'total_borrowed': total_borrowed,
        'total_repaid': total_repaid,
        'outstanding_balance': outstanding_balance,
        'recent_transactions': recent_transactions,
        'monthly_deposits': monthly_deposits,
        'monthly_withdrawals': monthly_withdrawals,
        'upcoming_payments': upcoming_payments,
    }
    
    # Use new themed template for all devices
    return render(request, 'members/portal/dashboard_theme.html', context)


@member_required
def member_profile(request):
    """Member profile view"""
    member = request.member
    
    context = {
        'member': member,
    }
    
    return render(request, 'members/portal/profile_theme.html', context)


@member_required
def member_savings(request):
    """Member savings accounts view"""
    member = request.member
    
    # Get all savings accounts
    savings_accounts = SavingsAccount.objects.filter(member=member).order_by('-created_at')
    
    # Get savings transactions
    savings_transactions = Transaction.objects.filter(
        member=member,
        transaction_type__in=['savings_deposit', 'savings_withdrawal'],
        status='completed'
    ).order_by('-transaction_date')
    
    # Calculate totals
    total_deposits = Transaction.objects.filter(
        member=member,
        transaction_type='savings_deposit',
        status='completed'
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    total_withdrawals = Transaction.objects.filter(
        member=member,
        transaction_type='savings_withdrawal',
        status='completed'
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    context = {
        'member': member,
        'savings_accounts': savings_accounts,
        'savings_transactions': savings_transactions,
        'total_deposits': total_deposits,
        'total_withdrawals': total_withdrawals,
    }
    
    return render(request, 'members/portal/savings_theme.html', context)


@member_required
def member_loans(request):
    """Member loans view"""
    member = request.member
    
    loan_summary = member_loan_summary(member)
    loan_repayments = LoanRepayment.objects.filter(
        loan__member=member
    ).select_related('loan__loan_product').order_by('-payment_date', '-pk')[:20]
    payments_by_loan = {item['loan'].pk: item for item in upcoming_loan_payments(member)}
    active_loans = list(loan_summary['active_loans'])
    for loan in active_loans:
        loan.next_payment = payments_by_loan.get(loan.pk)

    context = {
        'member': member,
        **loan_summary,
        'active_loans': active_loans,
        'loan_repayments': loan_repayments,
        'total_approved': loan_summary['total_borrowed'],
    }
    
    return render(request, 'members/portal/loans_theme.html', context)


@member_required
def member_transactions(request):
    """Member transaction history"""
    member = request.member
    
    transactions = Transaction.objects.filter(member=member).order_by('-transaction_date', '-pk')

    transaction_type = request.GET.get('transaction_type') or request.GET.get('type')
    if transaction_type:
        transactions = transactions.filter(transaction_type=transaction_type)

    date_from = _parse_date(request.GET.get('date_from'), None)
    date_to = _parse_date(request.GET.get('date_to'), None)
    if date_from:
        transactions = transactions.filter(transaction_date__date__gte=date_from)
    if date_to:
        transactions = transactions.filter(transaction_date__date__lte=date_to)

    completed = transactions.filter(status='completed')

    def total(kind):
        return completed.filter(transaction_type=kind).aggregate(Sum('amount'))['amount__sum'] or 0

    page = Paginator(transactions, 25).get_page(request.GET.get('page'))
    query = request.GET.copy()
    query.pop('page', None)

    context = {
        'member': member,
        'transactions': page,
        'page_obj': page,
        'page_query': query.urlencode(),
        'total_deposits': total('savings_deposit'),
        'total_withdrawals': total('savings_withdrawal'),
        'total_share_purchases': total('share_purchase'),
        'selected_type': transaction_type,
    }
    
    return render(request, 'members/portal/transactions_theme.html', context)


@member_required
def member_shares(request):
    """Member shares view"""
    member = request.member
    
    # Get share transactions
    share_transactions = Transaction.objects.filter(
        member=member,
        transaction_type='share_purchase',
        status='completed'
    ).order_by('-transaction_date')
    
    # Calculate statistics
    total_share_value = share_transactions.aggregate(Sum('amount'))['amount__sum'] or 0
    number_of_purchases = share_transactions.count()
    
    context = {
        'member': member,
        'share_transactions': share_transactions,
        'total_share_value': total_share_value,
        'number_of_purchases': number_of_purchases,
    }
    
    return render(request, 'members/portal/shares_theme.html', context)


STATEMENT_CREDIT_TYPES = ('savings_deposit', 'share_purchase')
STATEMENT_DEBIT_TYPES = ('savings_withdrawal',)


def _parse_date(value, default):
    try:
        return datetime.strptime(value, '%Y-%m-%d').date() if value else default
    except (TypeError, ValueError):
        return default


def build_member_statement(member, params):
    """Statement data for a member over the date range in params (default: last 3 months)."""
    date_to = _parse_date(params.get('date_to'), timezone.localdate())
    date_from = _parse_date(params.get('date_from'), date_to - timedelta(days=90))
    if date_from > date_to:
        date_from, date_to = date_to, date_from

    transactions = Transaction.objects.filter(
        member=member,
        transaction_date__date__range=(date_from, date_to),
        status='completed'
    ).order_by('transaction_date', 'pk')

    rows = []
    net = total_credit = total_debit = Decimal('0')
    for transaction in transactions:
        credit = transaction.amount if transaction.transaction_type in STATEMENT_CREDIT_TYPES else None
        debit = transaction.amount if transaction.transaction_type in STATEMENT_DEBIT_TYPES else None
        total_credit += credit or 0
        total_debit += debit or 0
        net += (credit or 0) - (debit or 0)
        rows.append({'transaction': transaction, 'credit': credit, 'debit': debit, 'net': net})

    closing_balance = member.total_savings or Decimal('0')
    opening_balance = closing_balance - net
    for row in rows:
        row['balance'] = opening_balance + row.pop('net')

    return {
        'member': member,
        'transactions_with_balance': rows,
        'date_from': date_from,
        'date_to': date_to,
        'opening_balance': opening_balance,
        'closing_balance': closing_balance,
        'total_credit': total_credit,
        'total_debit': total_debit,
    }


@member_required
def member_statements(request):
    """Member account statement"""
    context = build_member_statement(request.member, request.GET)
    return render(request, 'members/portal/statement_theme.html', context)


@member_required
def member_statement_print(request):
    """Printable account statement document"""
    context = build_member_statement(request.member, request.GET)
    return render(request, 'members/statement_print.html', context)


def build_financial_summary(member, params):
    """Assets, liabilities and money in/out for a member over a date range (default: last 12 months)."""
    from dateutil.relativedelta import relativedelta
    from django.db.models.functions import TruncMonth

    date_to = _parse_date(params.get('date_to'), timezone.localdate())
    date_from = _parse_date(params.get('date_from'), date_to - relativedelta(months=12))
    if date_from > date_to:
        date_from, date_to = date_to, date_from

    savings_accounts = SavingsAccount.objects.filter(member=member).exclude(status='closed')
    total_savings = savings_accounts.aggregate(Sum('current_balance'))['current_balance__sum'] or 0
    total_shares = member.share_value or 0
    total_assets = total_savings + total_shares

    loan_summary = member_loan_summary(member)
    period = Transaction.objects.filter(
        member=member, transaction_date__date__range=(date_from, date_to), status='completed'
    ).order_by('-transaction_date', '-pk')
    income_transactions = period.filter(transaction_type__in=['savings_deposit', 'share_purchase', 'dividend_payout', 'loan_disbursement'])
    expense_transactions = period.filter(transaction_type__in=['savings_withdrawal', 'loan_repayment'])
    total_income = income_transactions.aggregate(Sum('amount'))['amount__sum'] or 0
    total_expenses = expense_transactions.aggregate(Sum('amount'))['amount__sum'] or 0

    monthly_summary = period.annotate(month=TruncMonth('transaction_date')).values('month').annotate(
        total_deposits=Sum('amount', filter=models.Q(transaction_type='savings_deposit')),
        total_withdrawals=Sum('amount', filter=models.Q(transaction_type='savings_withdrawal')),
    ).order_by('month')

    return {
        'member': member,
        'date_from': date_from,
        'date_to': date_to,
        'savings_accounts': savings_accounts,
        'total_savings': total_savings,
        'total_shares': total_shares,
        'total_assets': total_assets,
        'active_loans': loan_summary['active_loans'],
        'total_loan_balance': loan_summary['outstanding_balance'],
        'income_transactions': income_transactions,
        'total_income': total_income,
        'expense_transactions': expense_transactions,
        'total_expenses': total_expenses,
        'net_income': total_income - total_expenses,
        'net_worth': total_assets - loan_summary['outstanding_balance'],
        'monthly_summary': monthly_summary,
    }


@member_required
def member_financial_statement(request):
    """Financial summary for the member"""
    context = build_financial_summary(request.member, request.GET)
    context['income_transactions'] = context['income_transactions'][:10]
    context['expense_transactions'] = context['expense_transactions'][:10]
    return render(request, 'members/portal/financial_statement.html', context)


@member_required
def member_financial_statement_print(request):
    """Printable financial summary document"""
    return render(request, 'members/financial_summary_print.html', build_financial_summary(request.member, request.GET))
