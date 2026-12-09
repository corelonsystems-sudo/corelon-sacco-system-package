"""Member portal self-service features: loan schedules, receipts, dividends,
notifications, profile update and withdrawal requests, password reset,
and the staff screens that review portal requests."""
import json
import logging
from decimal import Decimal, InvalidOperation

from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordResetForm
from django.core.paginator import Paginator
from django.db import transaction as db_transaction
from django.db.models import Sum
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import sacco_staff_required
from loans.models import Loan
from sacco_settings.models import ClinicSettings
from transactions.models import DividendPayout, SavingsAccount, ShareTransaction, Transaction

from .member_portal_views import member_required
from .models import Member, MemberNotification, MemberRequest
from .portal_utils import ACTIVE_LOAN_STATUSES, loan_schedule_with_status, next_transaction_number, notify

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------- loans

def _member_loan(request, pk):
    return get_object_or_404(Loan.objects.select_related('loan_product'), pk=pk, member=request.member)


def _loan_context(request, loan):
    rows, next_due = loan_schedule_with_status(loan)
    overdue = [r for r in rows if r['status'] == 'overdue']
    return {
        'member': request.member,
        'loan': loan,
        'schedule': rows,
        'next_due': next_due if loan.status in ACTIVE_LOAN_STATUSES else None,
        'overdue_count': len(overdue),
        'overdue_amount': sum((r['remaining'] for r in overdue), Decimal('0')),
        'schedule_total': sum((r['total'] for r in rows), Decimal('0')),
        'repayments': loan.repayments.order_by('-payment_date', '-pk'),
        'loan_transactions': Transaction.objects.filter(
            member=request.member, related_loan=loan, status='completed'
        ).order_by('-transaction_date', '-pk'),
    }


@member_required
def member_loan_detail(request, pk):
    loan = _member_loan(request, pk)
    return render(request, 'members/portal/loan_detail_theme.html', _loan_context(request, loan))


@member_required
def member_loan_print(request, pk):
    loan = _member_loan(request, pk)
    return render(request, 'members/loan_schedule_print.html', _loan_context(request, loan))


# ---------------------------------------------------------------- receipts

@member_required
def member_transaction_receipt(request, pk):
    txn = get_object_or_404(Transaction, pk=pk, member=request.member)
    if txn.status != 'completed':
        messages.warning(request, 'A receipt is only available once the transaction is completed.')
        return redirect('members:member_transactions')
    context = {'transaction': txn, 'member': request.member}
    if txn.transaction_type in ('savings_deposit', 'savings_withdrawal'):
        context['account'] = txn.savings_account
        template = 'transactions/receipt_savings.html'
    elif txn.transaction_type in ('loan_disbursement', 'loan_repayment'):
        context['loan'] = txn.related_loan
        template = 'transactions/receipt_loan.html'
    elif txn.transaction_type in ('share_purchase', 'share_transfer'):
        context['share_transaction'] = ShareTransaction.objects.filter(transaction=txn).first()
        template = 'transactions/receipt_shares.html'
    else:
        template = 'transactions/receipt_transaction.html'
    return render(request, template, context)


# ---------------------------------------------------------------- dividends

@member_required
def member_dividends(request):
    payouts = DividendPayout.objects.filter(
        member=request.member, dividend__status__in=['approved', 'paid']
    ).select_related('dividend', 'transaction').order_by('-dividend__period_end', '-pk')
    return render(request, 'members/portal/dividends_theme.html', {
        'member': request.member,
        'payouts': payouts,
        'total_paid': payouts.filter(paid=True).aggregate(s=Sum('amount'))['s'] or 0,
        'total_pending': payouts.filter(paid=False).aggregate(s=Sum('amount'))['s'] or 0,
    })


@member_required
def member_dividend_receipt(request, pk):
    payout = get_object_or_404(DividendPayout.objects.select_related('dividend'), pk=pk, member=request.member)
    return render(request, 'transactions/receipt_dividend.html', {
        'dividend_payout': payout, 'member': request.member, 'dividend': payout.dividend,
    })


# ---------------------------------------------------------------- notifications

@member_required
def member_notifications(request):
    notes = request.member.notifications.all()
    if request.method == 'POST':
        notes.filter(is_read=False).update(is_read=True)
        return redirect('members:member_notifications')
    page = Paginator(notes, 20).get_page(request.GET.get('page'))
    return render(request, 'members/portal/notifications_theme.html', {
        'member': request.member, 'notifications': page, 'page_obj': page, 'page_query': '',
    })


@member_required
def member_notification_open(request, pk):
    note = get_object_or_404(MemberNotification, pk=pk, member=request.member)
    if not note.is_read:
        note.is_read = True
        note.save(update_fields=['is_read'])
    if note.link and note.link.startswith('/'):
        return redirect(note.link)
    return redirect('members:member_notifications')


# ---------------------------------------------------------------- requests

PROFILE_FIELDS = [
    'phone', 'alternate_phone', 'marital_status', 'occupation', 'employer',
    'address_line1', 'address_line2', 'city', 'district', 'village', 'postal_code',
    'next_of_kin_name', 'next_of_kin_phone', 'next_of_kin_relationship', 'next_of_kin_address',
]


class ProfileUpdateForm(forms.ModelForm):
    photo = forms.ImageField(required=False, label='New passport photo')

    class Meta:
        model = Member
        fields = PROFILE_FIELDS
        widgets = {'next_of_kin_address': forms.Textarea(attrs={'rows': 2})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            field.widget.attrs.setdefault('class', 'form-control')


def _pending(member, request_type):
    return member.portal_requests.filter(request_type=request_type, status='pending')


@member_required
def member_profile_edit(request):
    member = request.member
    pending = _pending(member, 'profile_update').first()
    if pending:
        messages.info(request, 'You already have a profile update waiting for review. Cancel it first to submit a new one.')
        return redirect('members:member_requests')

    original = {name: getattr(member, name) for name in PROFILE_FIELDS}
    form = ProfileUpdateForm(request.POST or None, request.FILES or None, instance=member)
    if request.method == 'POST' and form.is_valid():
        changes = {}
        for name in PROFILE_FIELDS:
            new = form.cleaned_data.get(name)
            if (new or '') != (original[name] or ''):
                changes[name] = {
                    'label': str(form.fields[name].label),
                    'old': str(original[name] or ''),
                    'new': str(new or ''),
                }
        photo = form.cleaned_data.get('photo')
        if not changes and not photo:
            messages.info(request, 'No changes were made.')
            return redirect('members:member_profile')
        MemberRequest.objects.create(
            member=member, request_type='profile_update', data=changes, photo=photo,
            member_note=request.POST.get('member_note', '')[:1000],
        )
        messages.success(request, 'Your update has been sent to the SACCO office for approval.')
        return redirect('members:member_requests')
    if request.method == 'POST':
        for name in PROFILE_FIELDS:
            setattr(member, name, original[name])
    return render(request, 'members/portal/profile_edit_theme.html', {'member': member, 'form': form})


def _withdrawable(account):
    pending = account.member_requests.filter(request_type='withdrawal', status='pending').aggregate(s=Sum('amount'))['s'] or 0
    return max(Decimal('0'), (account.current_balance or 0) - (account.minimum_balance or 0) - pending)


@member_required
def member_withdrawal_request(request):
    member = request.member
    accounts = list(SavingsAccount.objects.filter(member=member, status='active').order_by('account_type', 'account_number'))
    for account in accounts:
        account.withdrawable = _withdrawable(account)
    errors, values = {}, request.POST if request.method == 'POST' else {}

    if request.method == 'POST':
        account = next((a for a in accounts if str(a.pk) == request.POST.get('account')), None)
        method = request.POST.get('payment_method')
        details = request.POST.get('payout_details', '').strip()
        try:
            amount = Decimal(request.POST.get('amount', '').replace(',', ''))
        except (InvalidOperation, AttributeError):
            amount = None
        if not account:
            errors['account'] = 'Choose an active savings account.'
        if amount is None or amount <= 0:
            errors['amount'] = 'Enter an amount greater than zero.'
        elif account and amount > account.withdrawable:
            errors['amount'] = f'You can withdraw at most UGX {account.withdrawable:,.0f} from this account.'
        if method not in ('bank_transfer', 'cash'):
            errors['payment_method'] = 'Choose how you want to receive the money.'
        elif method != 'cash' and not details:
            errors['payout_details'] = 'Enter the bank name and account number to pay to.'
        if not errors:
            MemberRequest.objects.create(
                member=member, request_type='withdrawal', amount=amount, savings_account=account,
                payment_method=method, reference=details[:150],
                member_note=request.POST.get('member_note', '')[:1000],
            )
            messages.success(request, f'Your withdrawal request of UGX {amount:,.0f} has been sent for approval.')
            return redirect('members:member_requests')

    return render(request, 'members/portal/withdrawal_theme.html', {
        'member': member, 'accounts': accounts, 'errors': errors, 'values': values,
    })


@member_required
def member_requests(request):
    reqs = request.member.portal_requests.select_related('savings_account', 'loan', 'transaction')
    return render(request, 'members/portal/requests_theme.html', {'member': request.member, 'requests_list': reqs})


@member_required
@require_POST
def member_request_cancel(request, pk):
    req = get_object_or_404(MemberRequest, pk=pk, member=request.member)
    if req.status == 'pending':
        req.status = 'cancelled'
        req.save(update_fields=['status'])
        messages.success(request, 'Request cancelled.')
    return redirect('members:member_requests')


# ---------------------------------------------------------------- password reset

class MemberPasswordResetForm(PasswordResetForm):
    def get_users(self, email):
        return [
            user for user in super().get_users(email)
            if not user.is_staff and not user.is_superuser and getattr(user, 'role', 'member') == 'member'
        ]


def _email_context():
    return {
        'sacco_name': ClinicSettings.get_settings().sacco_name or 'Corelon SACCO System',
        'site_url': settings.MEMBER_PORTAL_URL,
    }


class MemberPasswordResetView(auth_views.PasswordResetView):
    template_name = 'members/portal/password_reset_form.html'
    email_template_name = 'members/portal/emails/password_reset_email.txt'
    html_email_template_name = 'members/portal/emails/password_reset_email.html'
    subject_template_name = 'members/portal/emails/password_reset_subject.txt'
    form_class = MemberPasswordResetForm
    success_url = reverse_lazy('members:member_password_reset_done')

    def form_valid(self, form):
        self.extra_email_context = _email_context()
        try:
            return super().form_valid(form)
        except Exception:
            logger.exception('Member password reset email failed')
            messages.error(self.request, 'We could not send the email right now. Please try again later or contact the SACCO office.')
            return redirect('members:member_password_reset')


class MemberPasswordResetDoneView(auth_views.PasswordResetDoneView):
    template_name = 'members/portal/password_reset_done.html'


class MemberPasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = 'members/portal/password_reset_confirm.html'
    success_url = reverse_lazy('members:member_password_reset_complete')

    def form_valid(self, form):
        response = super().form_valid(form)
        if getattr(form.user, 'must_change_password', False):
            form.user.must_change_password = False
            form.user.save(update_fields=['must_change_password'])
        return response


class MemberPasswordResetCompleteView(auth_views.PasswordResetCompleteView):
    template_name = 'members/portal/password_reset_complete.html'


# ---------------------------------------------------------------- staff review

@login_required
@sacco_staff_required
def staff_portal_requests(request):
    status = request.GET.get('status', 'pending')
    reqs = MemberRequest.objects.select_related('member', 'savings_account', 'loan', 'reviewed_by')
    if status != 'all':
        reqs = reqs.filter(status=status)
    request_type = request.GET.get('type')
    if request_type:
        reqs = reqs.filter(request_type=request_type)
    page = Paginator(reqs, 30).get_page(request.GET.get('page'))
    return render(request, 'members/portal_requests.html', {
        'requests_page': page, 'status': status, 'request_type': request_type,
        'pending_count': MemberRequest.objects.filter(status='pending').count(),
        'type_choices': MemberRequest.TYPE_CHOICES,
    })


def _apply_profile_update(req):
    member = req.member
    fields = []
    for name, change in (req.data or {}).items():
        if name in PROFILE_FIELDS:
            setattr(member, name, change.get('new', ''))
            fields.append(name)
    if req.photo:
        member.passport_photo = req.photo.name
        fields.append('passport_photo')
    if fields:
        member.save(update_fields=fields + ['last_updated'])


def _apply_withdrawal(req, user):
    account = SavingsAccount.objects.select_for_update().get(pk=req.savings_account_id)
    if account.status != 'active':
        raise ValueError('The savings account is no longer active.')
    available = (account.current_balance or 0) - (account.minimum_balance or 0)
    if req.amount > available:
        raise ValueError(f'Insufficient balance. Available: UGX {available:,.0f}')
    balance_before = account.current_balance
    txn = Transaction.objects.create(
        transaction_number=next_transaction_number(),
        member=req.member,
        transaction_type='savings_withdrawal',
        amount=req.amount,
        payment_method=req.payment_method or 'cash',
        reference_number=req.reference[:100],
        description=f'Savings withdrawal from {account.get_account_type_display()} account (portal request)',
        notes=json.dumps({'account_id': account.pk, 'account_number': account.account_number, 'portal_request': req.pk}),
        savings_account=account,
        processed_by=user,
        approved_by=user,
        balance_before=balance_before,
        balance_after=balance_before - req.amount,
        status='completed',
    )
    account.current_balance = balance_before - req.amount
    account.available_balance = (account.available_balance or 0) - req.amount
    account.save(update_fields=['current_balance', 'available_balance', 'updated_at'])
    return txn


REQUEST_APPLIERS = {
    'profile_update': lambda req, user: _apply_profile_update(req),
    'withdrawal': _apply_withdrawal,
}


@login_required
@sacco_staff_required
def staff_portal_request_detail(request, pk):
    req = get_object_or_404(MemberRequest.objects.select_related('member', 'savings_account', 'loan'), pk=pk)
    if request.method == 'POST' and req.status == 'pending':
        action = request.POST.get('action')
        req.staff_note = request.POST.get('staff_note', '')[:1000]
        if action == 'approve':
            applier = REQUEST_APPLIERS.get(req.request_type)
            if not applier:
                messages.error(request, 'This type of request cannot be approved here.')
                return redirect('members:staff_portal_request_detail', pk=pk)
            try:
                with db_transaction.atomic():
                    req = MemberRequest.objects.select_for_update().get(pk=pk)
                    if req.status != 'pending':
                        raise ValueError('This request has already been reviewed.')
                    req.staff_note = request.POST.get('staff_note', '')[:1000]
                    txn = applier(req, request.user)
                    req.transaction = txn if isinstance(txn, Transaction) else None
                    req.status = 'approved'
                    req.reviewed_by = request.user
                    req.reviewed_at = timezone.now()
                    req.save()
            except (ValueError, SavingsAccount.DoesNotExist, Loan.DoesNotExist) as exc:
                messages.error(request, f'Could not approve: {exc}')
                return redirect('members:staff_portal_request_detail', pk=pk)
            notify(req.member, f'{req.get_request_type_display()} approved',
                   req.staff_note or 'Your request has been approved.',
                   link=reverse('members:member_requests'), key=f'req-{req.pk}-approved')
            messages.success(request, 'Request approved.')
        elif action == 'reject':
            req.status = 'rejected'
            req.reviewed_by = request.user
            req.reviewed_at = timezone.now()
            req.save(update_fields=['status', 'staff_note', 'reviewed_by', 'reviewed_at'])
            notify(req.member, f'{req.get_request_type_display()} declined',
                   req.staff_note or 'Your request was declined. Please contact the SACCO office for details.',
                   link=reverse('members:member_requests'), key=f'req-{req.pk}-rejected')
            messages.success(request, 'Request rejected.')
        return redirect('members:staff_portal_requests')

    context = {'req': req, 'member': req.member}
    if req.savings_account_id:
        context['account_available'] = (req.savings_account.current_balance or 0) - (req.savings_account.minimum_balance or 0)
    return render(request, 'members/portal_request_detail.html', context)
