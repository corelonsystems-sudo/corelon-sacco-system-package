"""
SACCO Member Management Views
Complete rewrite for SACCO operations
"""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Sum, Count
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_POST
from django.conf import settings
from decimal import Decimal, InvalidOperation
from django.urls import reverse
from django.db import transaction as db_transaction
import json

from .models import Member
from .forms import MemberUpdateForm, MemberRegistrationForm
from loans.models import Loan
from transactions.models import Transaction, ShareTransaction, SavingsAccount, DividendPayout
from accounts.decorators import sacco_staff_required


def _generate_transaction_number():
    """Generate a unique transaction number following TXN-00000001 pattern."""
    prefix = "TXN-"
    last_transaction = Transaction.objects.order_by('-id').first()
    if last_transaction and last_transaction.transaction_number:
        try:
            last_num = int(last_transaction.transaction_number.split('-')[1])
            return f"{prefix}{last_num + 1:08d}"
        except (ValueError, IndexError):
            return f"{prefix}{Transaction.objects.count() + 1:08d}"
    return f"{prefix}00000001"


def _parse_transaction_notes(notes):
    """Safely parse JSON stored in transaction notes."""
    if not notes:
        return {}
    try:
        return json.loads(notes)
    except (json.JSONDecodeError, TypeError):
        return {}


def _ensure_member_savings_account(member, account_id=None, account_type='regular', created_by=None, for_update=False):
    """Fetch or create a savings account for the member."""
    account_qs = SavingsAccount.objects.filter(member=member)
    if for_update:
        account_qs = account_qs.select_for_update()

    if account_id:
        account = account_qs.filter(id=account_id).first()
        if account:
            return account

    valid_types = {choice[0] for choice in SavingsAccount.ACCOUNT_TYPES}
    account_type_value = account_type if account_type in valid_types else 'regular'

    account = account_qs.filter(account_type=account_type_value).order_by('id').first()
    if account:
        return account

    # Fall back to any existing account
    account = account_qs.order_by('id').first()
    if account:
        return account

    # Create default account if none exists
    suffix = (account_type_value or 'regular').upper()[:3] or 'REG'
    base_number = f"SAV-{member.member_number}-{suffix}"
    account_number = base_number
    counter = 1
    while SavingsAccount.objects.filter(account_number=account_number).exists():
        counter += 1
        account_number = f"{base_number}-{counter}"

    return SavingsAccount.objects.create(
        account_number=account_number,
        member=member,
        account_type=account_type_value,
        created_by=created_by
    )


def _finalize_momo_transaction(transaction):
    """Apply business updates when a MoMo transaction succeeds."""
    with db_transaction.atomic():
        txn = Transaction.objects.select_for_update().get(pk=transaction.pk)
        if txn.status == 'completed':
            return

        notes_data = _parse_transaction_notes(txn.notes)
        account_id = notes_data.get('account_id')
        account_type = notes_data.get('account_type', 'regular')
        member = txn.member

        account = _ensure_member_savings_account(
            member,
            account_id=account_id,
            account_type=account_type,
            created_by=txn.processed_by,
            for_update=True
        )

        current_balance = account.current_balance or Decimal('0')
        available_balance = account.available_balance or Decimal('0')
        member_total = member.total_savings or Decimal('0')

        if txn.transaction_type == 'savings_deposit':
            account.current_balance = current_balance + txn.amount
            account.available_balance = available_balance + txn.amount
            member.total_savings = member_total + txn.amount
        elif txn.transaction_type == 'savings_withdrawal':
            new_balance = current_balance - txn.amount
            if new_balance < 0:
                new_balance = Decimal('0')
            account.current_balance = new_balance

            new_available = available_balance - txn.amount
            if new_available < 0:
                new_available = Decimal('0')
            account.available_balance = new_available

            new_member_total = member_total - txn.amount
            if new_member_total < 0:
                new_member_total = Decimal('0')
            member.total_savings = new_member_total
        else:
            # Unsupported type for auto-finalization
            return

        account.save()
        member.save(update_fields=['total_savings'])

        notes_data['processed'] = True
        notes_data['processed_at'] = timezone.now().isoformat()
        txn.status = 'completed'
        txn.balance_after = member.total_savings
        txn.notes = json.dumps(notes_data)
        txn.save(update_fields=['status', 'balance_after', 'notes'])

    transaction.refresh_from_db()


def _update_momo_transaction_status(transaction):
    """Query MTN API and sync transaction status."""
    if not transaction.reference_number:
        return {
            'success': False,
            'status': 'UNKNOWN',
            'message': 'No reference number available for this transaction.',
            'transaction_status': transaction.status,
        }

    # MTN Mobile Money functions removed


@login_required
@sacco_staff_required
def dashboard(request):
    """SACCO Dashboard with key metrics and charts"""
    from datetime import datetime, timedelta
    import json
    
    # Basic metrics
    total_members_all = Member.objects.count()
    total_members = Member.objects.filter(membership_status='active').count()
    total_shares = Member.objects.aggregate(Sum('share_value'))['share_value__sum'] or 0
    total_savings = Member.objects.aggregate(Sum('total_savings'))['total_savings__sum'] or 0
    active_loans = Loan.objects.filter(status='active').count()
    pending_loans = Loan.objects.filter(status='pending').count()
    
    # Member type breakdown for pie chart
    regular_count = Member.objects.filter(member_type='regular').count()
    associate_count = Member.objects.filter(member_type='associate').count()
    junior_count = Member.objects.filter(member_type='junior').count()
    
    # Membership status breakdown for pie chart
    active_count = Member.objects.filter(membership_status='active').count()
    suspended_count = Member.objects.filter(membership_status='suspended').count()
    dormant_count = Member.objects.filter(membership_status='dormant').count()
    terminated_count = Member.objects.filter(membership_status='terminated').count()
    
    # Loan status breakdown for chart
    approved_loans = Loan.objects.filter(status='approved').count()
    disbursed_loans = Loan.objects.filter(status='disbursed').count()
    rejected_loans = Loan.objects.filter(status='rejected').count()
    completed_loans = Loan.objects.filter(status='completed').count()
    
    # Monthly member registration trend (last 6 months)
    today = datetime.now()
    monthly_registrations = []
    month_labels = []
    
    for i in range(5, -1, -1):
        month_date = today - timedelta(days=30*i)
        month_start = month_date.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        if i > 0:
            next_month = today - timedelta(days=30*(i-1))
            month_end = next_month.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        else:
            month_end = today
        
        count = Member.objects.filter(
            registration_date__gte=month_start,
            registration_date__lt=month_end
        ).count()
        monthly_registrations.append(count)
        month_labels.append(month_start.strftime('%b %Y'))
    
    total_disbursed = Loan.objects.filter(status__in=['disbursed', 'active']).aggregate(Sum('approved_amount'))['approved_amount__sum'] or 0
    total_repaid = Transaction.objects.filter(transaction_type='loan_repayment', status='completed').aggregate(Sum('amount'))['amount__sum'] or 0

    context = {
        'total_members': total_members,
        'total_members_all': total_members_all,
        'total_shares': total_shares,
        'total_savings': total_savings,
        'active_loans': active_loans,
        'pending_loans': pending_loans,
        
        # Recent members
        'recent_members': Member.objects.filter(is_active_member=True).order_by('-registration_date')[:10],
        
        # Recent transactions
        'recent_transactions': Transaction.objects.filter(status='completed').order_by('-transaction_date')[:10],
        
        # Loan statistics
        'total_disbursed': total_disbursed,
        'total_repaid': total_repaid,
        'outstanding_balance': total_disbursed - total_repaid,
        
        # Chart data - Member Types
        'member_types_labels': json.dumps(['Regular', 'Associate', 'Junior']),
        'member_types_data': json.dumps([regular_count, associate_count, junior_count]),
        # Parsed list for template iteration (avoid template-side JSON parsing)
        'member_types_list': ['Regular', 'Associate', 'Junior'],
        
        # Chart data - Membership Status
        'status_labels': json.dumps(['Active', 'Suspended', 'Dormant', 'Terminated']),
        'status_data': json.dumps([active_count, suspended_count, dormant_count, terminated_count]),
        
        # Chart data - Loan Status
        'loan_status_labels': json.dumps(['Active', 'Pending', 'Approved', 'Disbursed', 'Rejected', 'Completed']),
        'loan_status_data': json.dumps([active_loans, pending_loans, approved_loans, disbursed_loans, rejected_loans, completed_loans]),
        
        # Chart data - Monthly Registrations
        'monthly_labels': json.dumps(month_labels),
        'monthly_data': json.dumps(monthly_registrations),
    }
    
    return render(request, 'members/dashboard.html', context)


@login_required
@sacco_staff_required
def member_list(request):
    """List all SACCO members with search and filter"""
    members = Member.objects.all()
    
    # Search
    search_query = request.GET.get('search', '')
    if search_query:
        members = members.filter(
            Q(member_number__icontains=search_query) |
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(phone__icontains=search_query) |
            Q(national_id__icontains=search_query)
        )
    
    # Filter by membership status
    status = request.GET.get('status', '')
    if status:
        members = members.filter(membership_status=status)
    
    # Filter by member type
    member_type = request.GET.get('type', '')
    if member_type:
        members = members.filter(member_type=member_type)
    
    # Ordering
    members = members.order_by('-registration_date')
    
    # Pagination
    paginator = Paginator(members, 25)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'page_obj': page_obj,
        'search_query': search_query,
        'status_filter': status,
        'type_filter': member_type,
    }
    
    return render(request, 'members/member_list.html', context)


@login_required
@sacco_staff_required
def member_detail(request, member_number):
    """Member profile with financial details"""
    member = get_object_or_404(Member, member_number=member_number)
    
    # Get member's financial data
    loans = Loan.objects.filter(member=member).order_by('-application_date')
    
    # For display (sliced)
    transactions = Transaction.objects.filter(member=member).order_by('-transaction_date')[:20]
    share_transactions = ShareTransaction.objects.filter(member=member).order_by('-transaction_date')[:10]
    savings_accounts = SavingsAccount.objects.filter(member=member).order_by('account_type')
    
    # For aggregation (not sliced)
    all_transactions = Transaction.objects.filter(member=member)
    
    # Aggregate data
    total_borrowed = loans.filter(status__in=['disbursed', 'active', 'completed']).aggregate(Sum('approved_amount'))['approved_amount__sum'] or 0
    total_repaid = all_transactions.filter(transaction_type='loan_repayment', status='completed').aggregate(Sum('amount'))['amount__sum'] or 0
    outstanding_balance = total_borrowed - total_repaid
    
    context = {
        'member': member,
        'all_transactions': all_transactions,
        'transactions': transactions,  # Template expects 'transactions'
        'recent_transactions': transactions,  # Keep for backwards compatibility
        'loans': loans,
        'active_loans': loans.filter(status__in=['active', 'disbursed']).count(),
        'total_borrowed': total_borrowed,
        'total_repaid': total_repaid,
        'outstanding_balance': outstanding_balance,
        'total_outstanding': outstanding_balance,
        'loan_limit': member.get_loan_limit(),
        'is_loan_eligible': member.is_eligible_for_loan(),
        'savings_accounts': savings_accounts,
        'dividend_payouts': DividendPayout.objects.filter(member=member).order_by('-created_at'),
        'total_dividends_received': DividendPayout.objects.filter(member=member, paid=True).aggregate(Sum('amount'))['amount__sum'] or 0,
    }
    
    from .member_credentials import get_member_user
    context['portal_user'] = get_member_user(member)
    return render(request, 'members/member_detail_sacco.html', context)


@login_required
@sacco_staff_required
def member_register(request):
    """Register a new SACCO member"""
    from .forms import MemberRegistrationForm
    from django.contrib.auth import get_user_model
    from .member_emails import send_welcome_email
    import random
    import string
    
    User = get_user_model()
    
    if request.method == 'POST':
        form = MemberRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            member = form.save(commit=False)
            member.registered_by = request.user
            
            # Generate member number
            last_member = Member.objects.order_by('-id').first()
            if last_member and last_member.member_number:
                try:
                    last_num = int(last_member.member_number.split('-')[1])
                    member.member_number = f"MEM-{last_num + 1:06d}"
                except (ValueError, IndexError):
                    member.member_number = f"MEM-{Member.objects.count() + 1:06d}"
            else:
                member.member_number = "MEM-000001"
            
            # Generate unique 10-digit account number
            while True:
                # Generate 10-digit number (first digit 1-9, rest 0-9)
                account_number = str(random.randint(1, 9)) + ''.join([str(random.randint(0, 9)) for _ in range(9)])
                
                # Check if account number is unique
                if not Member.objects.filter(account_number=account_number).exists():
                    member.account_number = account_number
                    break
            
            member.save()
            
            # Auto-create user account if member has email
            user_created = False
            temporary_password = None
            
            if member.email:
                try:
                    # Check if user already exists
                    if not User.objects.filter(username=member.email).exists():
                        # Generate temporary password (12 characters: letters, digits, special chars)
                        temporary_password = ''.join(random.choices(
                            string.ascii_letters + string.digits + '!@#$%^&*',
                            k=12
                        ))
                        
                        # Create user account
                        user = User.objects.create_user(
                            username=member.email,
                            email=member.email,
                            password=temporary_password,
                            first_name=member.first_name,
                            last_name=member.last_name
                        )
                        
                        # Assign member role
                        user.role = 'member'

                        # Force password change on first login
                        user.must_change_password = True
                        user.last_login = None
                        user.save()
                        
                        user_created = True
                        
                        # Send welcome email with credentials
                        import logging
                        logger = logging.getLogger(__name__)
                        logger.info(f"Attempting to send welcome email to {member.email}")
                        
                        try:
                            email_sent = send_welcome_email(member, temporary_password)
                            logger.info(f"Email send result: {email_sent}")
                        except Exception as email_error:
                            logger.error(f"Exception during email send: {str(email_error)}")
                            email_sent = False
                        
                        if email_sent:
                            messages.success(
                                request,
                                f'✅ Member {member.get_full_name()} registered successfully! '
                                f'Member #: {member.member_number} | Account #: {member.account_number} | '
                                f'📧 Welcome email sent to {member.email}'
                            )
                        else:
                            messages.warning(
                                request,
                                f'✅ Member registered but email failed to send. '
                                f'Temporary Password: {temporary_password} (Please provide to member manually)'
                            )
                    else:
                        messages.success(
                            request,
                            f'Member {member.get_full_name()} registered successfully! '
                            f'Member #: {member.member_number} | Account #: {member.account_number} '
                            f'(User account already exists for this email)'
                        )
                except Exception as e:
                    messages.warning(
                        request,
                        f'Member registered but user account creation failed: {str(e)}'
                    )
            else:
                messages.success(
                    request,
                    f'Member {member.get_full_name()} registered successfully! '
                    f'Member #: {member.member_number} | Account #: {member.account_number} '
                    f'⚠️ No email provided - user account not created'
                )
            
            return redirect('members:member_detail', member_number=member.member_number)
    else:
        form = MemberRegistrationForm()
    
    return render(request, 'members/member_register.html', {'form': form})


@login_required
@sacco_staff_required  
def member_update(request, member_number):
    """Update member information"""
    from .forms import MemberUpdateForm
    
    member = get_object_or_404(Member, member_number=member_number)
    
    if request.method == 'POST':
        form = MemberUpdateForm(request.POST, request.FILES, instance=member)
        if form.is_valid():
            form.save()
            messages.success(request, f'Member {member.get_full_name()} updated successfully!')
            return redirect('members:member_detail', member_number=member.member_number)
    else:
        form = MemberUpdateForm(instance=member)
    
    return render(request, 'members/member_update.html', {'form': form, 'member': member})


@login_required
@sacco_staff_required
def member_details_print(request, member_number):
    """Print member details"""
    member = get_object_or_404(Member, member_number=member_number)
    
    loans = Loan.objects.filter(member=member).order_by('-application_date')
    transactions = Transaction.objects.filter(member=member).order_by('-transaction_date')[:50]
    
    context = {
        'member': member,
        'loans': loans,
        'transactions': transactions,
        'print_date': timezone.now(),
    }
    
    return render(request, 'members/member_print.html', context)


@login_required
@sacco_staff_required
def member_statement_staff_print(request, member_number):
    """Printable account statement for staff"""
    from .member_portal_views import build_member_statement
    member = get_object_or_404(Member, member_number=member_number)
    context = build_member_statement(member, request.GET)
    return render(request, 'members/statement_print.html', context)


# Legacy compatibility views - redirect to new names
def patient_list(request):
    """Legacy: redirect to member_list"""
    return member_list(request)


def patient_detail(request, patient_id):
    """Legacy: redirect to member_detail"""
    return member_detail(request, patient_id)


def patient_register(request):
    """Legacy: redirect to member_register"""
    return member_register(request)


# Class-based view for updating
from django.views.generic import UpdateView
from django.urls import reverse_lazy
from django.contrib.auth.mixins import LoginRequiredMixin
from django.utils.decorators import method_decorator

@method_decorator(sacco_staff_required, name='dispatch')
class MemberUpdateView(LoginRequiredMixin, UpdateView):
    model = Member
    form_class = MemberUpdateForm
    template_name = 'members/member_update.html'
    
    def get_success_url(self):
        return reverse_lazy('members:member_detail', kwargs={'member_number': self.object.member_number})
    
    def form_valid(self, form):
        from .member_credentials import sync_member_user_email
        old_email = Member.objects.filter(pk=self.object.pk).values_list('email', flat=True).first()
        response = super().form_valid(form)
        sync_member_user_email(self.object, old_email)
        messages.success(self.request, 'Member information updated successfully!')
        return response


# AJAX Views for Modals
@login_required
def member_register_ajax(request):
    """AJAX endpoint for member registration modal"""
    from django.contrib.auth import get_user_model
    from .member_emails import send_welcome_email
    import random
    import string
    
    User = get_user_model()
    
    if request.method == 'POST':
        try:
            # Generate member number
            last_member = Member.objects.order_by('-id').first()
            if last_member and last_member.member_number:
                try:
                    last_num = int(last_member.member_number.split('-')[1])
                    member_number = f"MEM-{last_num + 1:06d}"
                except (ValueError, IndexError):
                    member_number = f"MEM-{Member.objects.count() + 1:06d}"
            else:
                member_number = "MEM-000001"
            
            # Generate unique 10-digit account number
            while True:
                account_number = str(random.randint(1, 9)) + ''.join([str(random.randint(0, 9)) for _ in range(9)])
                if not Member.objects.filter(account_number=account_number).exists():
                    break
            
            # Create member
            member = Member.objects.create(
                member_number=member_number,
                account_number=account_number,
                first_name=request.POST.get('first_name'),
                middle_name=request.POST.get('middle_name', ''),
                last_name=request.POST.get('last_name'),
                date_of_birth=request.POST.get('date_of_birth'),
                gender=request.POST.get('gender'),
                national_id=request.POST.get('national_id'),
                phone=request.POST.get('phone'),
                email=request.POST.get('email', ''),
                address_line1=request.POST.get('address_line1'),
                address_line2=request.POST.get('address_line2', ''),
                city=request.POST.get('city'),
                district=request.POST.get('district'),
                next_of_kin_name=request.POST.get('next_of_kin_name'),
                next_of_kin_phone=request.POST.get('next_of_kin_phone'),
                next_of_kin_relationship=request.POST.get('next_of_kin_relationship', 'Not specified'),
                registered_by=request.user,
                membership_status='active',
                is_active_member=True
            )
            
            # Auto-create user account if member has email
            import logging
            logger = logging.getLogger(__name__)
            
            email_info = ''
            if member.email:
                logger.info(f"AJAX Registration: Member has email {member.email}, creating user account...")
                try:
                    if not User.objects.filter(username=member.email).exists():
                        # Generate temporary password
                        temporary_password = ''.join(random.choices(
                            string.ascii_letters + string.digits + '!@#$%^&*',
                            k=12
                        ))
                        
                        logger.info(f"Generated temporary password for {member.email}")
                        
                        # Create user account
                        user = User.objects.create_user(
                            username=member.email,
                            email=member.email,
                            password=temporary_password,
                            first_name=member.first_name,
                            last_name=member.last_name
                        )
                        
                        # Assign member role
                        user.role = 'member'

                        # Force password change on first login
                        user.must_change_password = True
                        user.last_login = None
                        user.save()
                        
                        logger.info(f"User account created for {member.email}, attempting to send welcome email...")
                        
                        # Send welcome email
                        try:
                            email_sent = send_welcome_email(member, temporary_password)
                            logger.info(f"Email send result for {member.email}: {email_sent}")
                            
                            if email_sent:
                                email_info = ' 📧 Welcome email sent!'
                            else:
                                email_info = f' ⚠️ Email failed. Temp Password: {temporary_password}'
                                logger.warning(f"Email sending returned False for {member.email}")
                        except Exception as e:
                            logger.error(f"Exception sending welcome email to {member.email}: {str(e)}", exc_info=True)
                            email_info = f' ⚠️ Email error. Temp Password: {temporary_password}'
                    else:
                        logger.info(f"User account already exists for {member.email}")
                        email_info = ' ℹ️ User account already exists'
                except Exception as e:
                    logger.error(f"Error creating user account for {member.email}: {str(e)}", exc_info=True)
                    email_info = f' ⚠️ User creation failed: {str(e)}'
            else:
                logger.info(f"AJAX Registration: Member {member.member_number} has no email, skipping user account creation")
            
            return JsonResponse({
                'success': True,
                'message': f'Member {member.get_full_name()} registered successfully! Account #: {member.account_number}{email_info}',
                'member_id': member.pk,
                'member_number': member.member_number,
                'account_number': member.account_number,
                'redirect_url': f'/members/{member.member_number}/'
            })
            
        except Exception as e:
            return JsonResponse({
                'success': False,
                'errors': {'__all__': [str(e)]}
            }, status=400)
    
    return JsonResponse({'success': False, 'errors': {'__all__': ['Invalid request method']}}, status=400)


@login_required
def get_active_members_ajax(request):
    """AJAX endpoint to get list of active members for dropdowns"""
    members = Member.objects.filter(is_active_member=True).order_by('first_name', 'last_name')
    data = [
        {
            'id': m.pk,
            'member_number': m.member_number,
            'name': m.get_full_name(),
            'text': f"{m.member_number} - {m.get_full_name()}"
        }
        for m in members
    ]
    return JsonResponse({'members': data})


@login_required
def get_member_savings_ajax(request, member_id):
    """Return JSON list of active savings accounts for a member."""
    try:
        member = Member.objects.get(pk=member_id)
        accounts = SavingsAccount.objects.filter(member=member, status='active').order_by('account_type')
        data = [
            {
                'id': acc.pk,
                'account_number': acc.account_number,
                'account_type': acc.account_type,
                'current_balance': float(acc.current_balance or 0)
            }
            for acc in accounts
        ]
        return JsonResponse({'accounts': data})
    except Member.DoesNotExist:
        return JsonResponse({'accounts': []})


@login_required
def member_update_modal(request, pk):
    """AJAX endpoint to load member update form in a modal"""
    member = get_object_or_404(Member, pk=pk)
    
    if request.method == 'GET':
        # Return the form HTML for the modal
        form = MemberUpdateForm(instance=member)
        return render(request, 'members/member_update_modal.html', {
            'form': form,
            'object': member,
            'member': member
        })
    
    elif request.method == 'POST':
        # Handle form submission (allow file uploads)
        from .member_credentials import sync_member_user_email
        old_email = member.email
        form = MemberUpdateForm(request.POST, request.FILES, instance=member)
        if form.is_valid():
            form.save()
            sync_member_user_email(member, old_email)
            return JsonResponse({
                'success': True,
                'message': f'Member {member.get_full_name()} updated successfully!',
                'redirect_url': reverse('members:member_detail', kwargs={'member_number': member.member_number})
            })
        else:
            # Return form errors as JSON
            return JsonResponse({
                'success': False,
                'errors': form.errors
            }, status=400)
    
    return JsonResponse({'success': False, 'error': 'Invalid request method'}, status=400)


@login_required
@sacco_staff_required
def member_send_credentials(request, member_number):
    """Send (or resend) portal login credentials with a new temporary password."""
    from .member_credentials import send_credentials, CredentialError

    member = get_object_or_404(Member, member_number=member_number)
    if request.method != 'POST':
        return redirect('members:member_detail', member_number=member_number)
    try:
        created, email_sent, temporary_password = send_credentials(member)
    except CredentialError as exc:
        messages.error(request, str(exc))
        return redirect('members:member_detail', member_number=member_number)

    action = 'Portal login created' if created else 'New temporary password set'
    if email_sent:
        messages.success(request, f'{action}. Login credentials emailed to {member.email}.')
    else:
        messages.warning(
            request,
            f'{action}, but the email could not be sent. '
            f'Temporary password: {temporary_password} (give it to the member directly).'
        )
    return redirect('members:member_detail', member_number=member_number)


@login_required
@sacco_staff_required
def member_reset_password(request, member_number):
    """Reset a member's portal password and email the new temporary password."""
    from .member_credentials import reset_password, CredentialError

    member = get_object_or_404(Member, member_number=member_number)
    if request.method != 'POST':
        return redirect('members:member_detail', member_number=member_number)
    try:
        email_sent, temporary_password = reset_password(member)
    except CredentialError as exc:
        messages.error(request, str(exc))
        return redirect('members:member_detail', member_number=member_number)

    if email_sent:
        messages.success(request, f'Password reset. The new temporary password was emailed to {member.email}.')
    else:
        messages.warning(
            request,
            'Password reset, but the email could not be sent. '
            f'Temporary password: {temporary_password} (give it to the member directly).'
        )
    return redirect('members:member_detail', member_number=member_number)
