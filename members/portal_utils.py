"""Shared helpers for the member portal (no view imports, to avoid cycles)."""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Sum
from django.urls import reverse
from django.utils import timezone

ACTIVE_LOAN_STATUSES = ('disbursed', 'active', 'defaulted')
PENDING_LOAN_STATUSES = ('pending', 'committee_review', 'approved')
DUE_REMINDER_DAYS = 3


def notify(member, title, message='', link='', key=''):
    from .models import MemberNotification
    if key and MemberNotification.objects.filter(member=member, key=key).exists():
        return None
    return MemberNotification.objects.create(member=member, title=title, message=message, link=link, key=key)


def next_transaction_number():
    from transactions.models import Transaction
    last = Transaction.objects.order_by('-id').first()
    if last and last.transaction_number:
        try:
            return f"TXN-{int(last.transaction_number.split('-')[1]) + 1:08d}"
        except (ValueError, IndexError):
            pass
    return f"TXN-{Transaction.objects.count() + 1:08d}"


def member_loan_summary(member):
    from loans.models import Loan
    loans = Loan.objects.filter(member=member).select_related('loan_product').order_by('-application_date', '-pk')
    active = loans.filter(status__in=ACTIVE_LOAN_STATUSES)
    borrowed = loans.filter(status__in=ACTIVE_LOAN_STATUSES + ('completed',))
    return {
        'loans': loans,
        'active_loans': active,
        'pending_loans': loans.filter(status__in=PENDING_LOAN_STATUSES),
        'completed_loans': loans.filter(status='completed'),
        'total_borrowed': borrowed.aggregate(s=Sum('approved_amount'))['s'] or Decimal('0'),
        'total_repaid': borrowed.aggregate(s=Sum('total_paid'))['s'] or Decimal('0'),
        'outstanding_balance': active.aggregate(s=Sum('outstanding_balance'))['s'] or Decimal('0'),
    }


def loan_schedule_with_status(loan):
    """Repayment schedule with what has been paid against each instalment.

    Payments are applied to instalments in order. Returns (rows, next_due_row).
    """
    rows = loan.generate_repayment_schedule()
    paid_left = loan.total_paid or Decimal('0')
    today = timezone.localdate()
    next_due = None
    for row in rows:
        applied = min(paid_left, row['total'])
        paid_left -= applied
        row['paid'] = applied
        row['remaining'] = row['total'] - applied
        if row['remaining'] <= 0:
            row['status'] = 'paid'
        elif row['due_date'] < today:
            row['status'] = 'overdue'
        elif applied > 0:
            row['status'] = 'partial'
        else:
            row['status'] = 'upcoming'
        if next_due is None and row['remaining'] > 0:
            next_due = row
    return rows, next_due


def upcoming_loan_payments(member):
    """Next unpaid instalment for each active loan, soonest first."""
    from loans.models import Loan
    items = []
    for loan in Loan.objects.filter(member=member, status__in=ACTIVE_LOAN_STATUSES).select_related('loan_product'):
        rows, next_due = loan_schedule_with_status(loan)
        if next_due:
            overdue = [r for r in rows if r['status'] == 'overdue']
            items.append({
                'loan': loan,
                'row': next_due,
                'overdue_count': len(overdue),
                'overdue_amount': sum((r['remaining'] for r in overdue), Decimal('0')),
            })
    return sorted(items, key=lambda i: i['row']['due_date'])


def sync_due_reminders(member):
    today = timezone.localdate()
    for item in upcoming_loan_payments(member):
        row, loan = item['row'], item['loan']
        if row['due_date'] > today + timedelta(days=DUE_REMINDER_DAYS):
            continue
        overdue = row['due_date'] < today
        notify(
            member,
            'Loan payment overdue' if overdue else 'Loan payment due soon',
            f"Instalment {row['period']} of UGX {row['remaining']:,.0f} for loan {loan.loan_number} "
            f"{'was' if overdue else 'is'} due on {row['due_date']:%d %b %Y}.",
            link=reverse('members:member_loan_detail', args=[loan.pk]),
            key=f"due-{loan.pk}-{row['period']}-{'o' if overdue else 'd'}",
        )
