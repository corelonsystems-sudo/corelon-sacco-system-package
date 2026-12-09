from django.shortcuts import render, redirect
from django.contrib.auth import login, authenticate, update_session_auth_hash, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.contrib.auth.views import LoginView, LogoutView, PasswordChangeView
from django.urls import reverse_lazy
from django.contrib.auth.forms import PasswordChangeForm
from .models import User
from .decorators import admin_required

class CustomLoginView(LoginView):
    template_name = 'accounts/login.html'
    redirect_authenticated_user = True
    
    def get_success_url(self):
        if getattr(self.request.user, 'must_change_password', False):
            return reverse_lazy('accounts:password_change')
        return reverse_lazy('members:dashboard')

def custom_logout_view(request):
    """Custom logout view that handles both GET and POST requests"""
    logout(request)
    messages.success(request, 'You have been successfully logged out.')
    return redirect('accounts:login')

class CustomPasswordChangeView(PasswordChangeView):
    template_name = 'accounts/password_change.html'
    success_url = reverse_lazy('accounts:profile')
    
    def form_valid(self, form):
        messages.success(self.request, 'Your password has been changed successfully!')
        return super().form_valid(form)

@login_required
def dashboard(request):
    context = {
        'user': request.user,
        'role': request.user.role,
    }
    return render(request, 'dashboard/dashboard.html', context)

@login_required
def profile(request):
    return render(request, 'accounts/profile.html', {'user': request.user})


@login_required
def accounts_dashboard(request):
    """Accounts management dashboard showing transactions and savings accounts summary."""
    from django.db.models import Sum
    from transactions.models import Transaction, SavingsAccount

    total_deposits = Transaction.objects.filter(transaction_type='savings_deposit', status='completed').aggregate(total=Sum('amount'))['total'] or 0
    total_withdrawals = Transaction.objects.filter(transaction_type='savings_withdrawal', status='completed').aggregate(total=Sum('amount'))['total'] or 0
    active_accounts = SavingsAccount.objects.filter(status='active').count()
    total_savings_balance = SavingsAccount.objects.aggregate(total=Sum('current_balance'))['total'] or 0

    recent_transactions = Transaction.objects.select_related('member').order_by('-transaction_date')[:12]
    recent_accounts = SavingsAccount.objects.select_related('member').order_by('-opening_date')[:12]
    from members.models import Member
    pending_members = Member.objects.filter(is_active_member=False).order_by('-registration_date')[:12]

    context = {
        'total_deposits': total_deposits,
        'total_withdrawals': total_withdrawals,
        'active_accounts': active_accounts,
        'total_savings_balance': total_savings_balance,
        'recent_transactions': recent_transactions,
        'recent_accounts': recent_accounts,
        'pending_members': pending_members,
    }
    return render(request, 'accounts/accounts_dashboard.html', context)


@login_required
def approve_member_modal(request, pk):
    """AJAX endpoint to show approve-member modal and handle approval."""
    from django.shortcuts import get_object_or_404
    from django.http import JsonResponse
    from members.models import Member

    member = get_object_or_404(Member, pk=pk)

    # If GET, return modal HTML
    if request.method == 'GET':
        return render(request, 'accounts/approve_member_modal.html', {'member': member})

    # POST: perform approval
    if request.method == 'POST':
        try:
            member.is_active_member = True
            member.membership_status = 'active'
            member.save(update_fields=['is_active_member', 'membership_status'])
            return JsonResponse({'success': True, 'message': f'Member {member.get_full_name()} approved.'})
        except Exception as e:
            return JsonResponse({'success': False, 'message': str(e)}, status=400)

    return JsonResponse({'success': False, 'message': 'Invalid method'}, status=400)


# ---------------- User management (front-end admin) ----------------

def _generate_temp_password(length=12):
    import random
    import string
    return ''.join(random.choices(
        string.ascii_letters + string.digits, k=length
    ))


@admin_required
def user_list(request):
    """Front-end admin page listing all user accounts."""
    from django.db.models import Q

    users = User.objects.all().order_by('first_name', 'last_name', 'username')

    q = request.GET.get('q', '').strip()
    role = request.GET.get('role', '').strip()
    status = request.GET.get('status', '').strip()
    if q:
        users = users.filter(
            Q(username__icontains=q) | Q(email__icontains=q) |
            Q(first_name__icontains=q) | Q(last_name__icontains=q) |
            Q(employee_id__icontains=q)
        )
    if role:
        users = users.filter(role=role)
    if status == 'active':
        users = users.filter(is_active=True)
    elif status == 'inactive':
        users = users.filter(is_active=False)

    # member_number lookup for member-role accounts (linked by email)
    from members.models import Member
    member_by_email = {
        m.email.lower(): m.member_number
        for m in Member.objects.exclude(email__isnull=True).exclude(email='')
    }
    for u in users:
        u.member_number = member_by_email.get((u.email or '').lower())

    context = {
        'users': users,
        'q': q,
        'role': role,
        'status': status,
        'role_choices': User.ROLE_CHOICES,
        'total_users': User.objects.count(),
        'staff_users': User.objects.exclude(role='member').count(),
        'member_users': User.objects.filter(role='member').count(),
        'active_users': User.objects.filter(is_active=True).count(),
        'inactive_users': User.objects.filter(is_active=False).count(),
        'pending_password_change': User.objects.filter(must_change_password=True).count(),
    }
    return render(request, 'accounts/user_list.html', context)


@admin_required
def user_form(request, pk=None):
    """Create (pk=None) or edit a user. GET returns modal fragment; POST saves."""
    from django.shortcuts import get_object_or_404

    user_obj = get_object_or_404(User, pk=pk) if pk else None

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        role = request.POST.get('role', 'member')
        phone = request.POST.get('phone', '').strip()
        department = request.POST.get('department', '').strip()
        employee_id = request.POST.get('employee_id', '').strip() or None
        password = request.POST.get('password', '').strip()
        is_active = request.POST.get('is_active') == 'on'
        must_change = request.POST.get('must_change_password') == 'on'

        if role not in dict(User.ROLE_CHOICES):
            role = 'member'

        errors = []
        if not username:
            errors.append('Username is required.')
        else:
            dup = User.objects.filter(username__iexact=username)
            if user_obj:
                dup = dup.exclude(pk=user_obj.pk)
            if dup.exists():
                errors.append('A user with that username already exists.')
        if employee_id:
            dup = User.objects.filter(employee_id=employee_id)
            if user_obj:
                dup = dup.exclude(pk=user_obj.pk)
            if dup.exists():
                errors.append('Employee ID is already in use.')
        if user_obj is None and not password:
            errors.append('A password is required for a new user.')

        if errors:
            for e in errors:
                messages.error(request, e)
            return redirect('accounts:user_list')

        if user_obj is None:
            user_obj = User(username=username)
            user_obj.set_password(password)

        user_obj.email = email
        user_obj.first_name = first_name
        user_obj.last_name = last_name
        user_obj.role = role
        user_obj.phone = phone
        user_obj.department = department
        user_obj.employee_id = employee_id
        user_obj.is_active = is_active
        user_obj.is_active_employee = is_active
        user_obj.must_change_password = must_change
        # Guard: an admin cannot deactivate or demote their own account
        if user_obj == request.user:
            user_obj.is_active = user_obj.is_active_employee = True
            user_obj.role = 'admin' if not user_obj.is_superuser else user_obj.role
        # Only superusers may hold staff/superuser flags
        if request.user.is_superuser:
            user_obj.is_staff = request.POST.get('is_staff') == 'on'
            user_obj.is_superuser = request.POST.get('is_superuser') == 'on'
            if user_obj.is_superuser:
                user_obj.is_staff = True
        if password and pk:
            user_obj.set_password(password)
        user_obj.save()

        if pk:
            messages.success(request, f'User "{user_obj.username}" updated.')
        else:
            messages.success(request, f'User "{user_obj.username}" created.')
        return redirect('accounts:user_list')

    # GET → modal fragment
    return render(request, 'accounts/user_form_modal.html', {
        'user_obj': user_obj,
        'role_choices': User.ROLE_CHOICES,
    })


@admin_required
def user_toggle_active(request, pk):
    """POST: activate/deactivate a user account."""
    from django.shortcuts import get_object_or_404
    if request.method != 'POST':
        return redirect('accounts:user_list')
    user_obj = get_object_or_404(User, pk=pk)
    if user_obj == request.user:
        messages.error(request, 'You cannot deactivate your own account.')
        return redirect('accounts:user_list')
    user_obj.is_active = not user_obj.is_active
    user_obj.is_active_employee = user_obj.is_active
    user_obj.save(update_fields=['is_active', 'is_active_employee'])
    state = 'activated' if user_obj.is_active else 'deactivated'
    messages.success(request, f'User "{user_obj.username}" {state}.')
    return redirect('accounts:user_list')


@admin_required
def user_reset_password(request, pk):
    """POST: reset a user's password to a temporary one; force change at next login."""
    from django.shortcuts import get_object_or_404
    if request.method != 'POST':
        return redirect('accounts:user_list')
    user_obj = get_object_or_404(User, pk=pk)
    temp = _generate_temp_password()
    user_obj.set_password(temp)
    user_obj.must_change_password = True
    user_obj.save(update_fields=['password', 'must_change_password'])
    messages.success(
        request,
        f'Password for "{user_obj.username}" reset. Temporary password: {temp} '
        f'(share it with the user — they will be asked to set a new password at next login).'
    )
    return redirect('accounts:user_list')
