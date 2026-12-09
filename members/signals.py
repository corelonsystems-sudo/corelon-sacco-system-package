"""Create member portal notifications when transactions and loans change."""
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.urls import reverse

from loans.models import Loan
from transactions.models import Transaction

from .portal_utils import notify

TRANSACTION_TITLES = {
    'savings_deposit': 'Deposit received',
    'savings_withdrawal': 'Withdrawal processed',
    'loan_repayment': 'Loan repayment received',
    'loan_disbursement': 'Loan disbursed',
    'share_purchase': 'Shares purchased',
    'dividend_payout': 'Dividend paid',
}

LOAN_MESSAGES = {
    'approved': ('Loan approved', 'Your loan {n} has been approved and is awaiting disbursement.'),
    'disbursed': ('Loan disbursed', 'Your loan {n} has been disbursed.'),
    'rejected': ('Loan application declined', 'Your loan application {n} was not approved. Please contact the SACCO office for details.'),
    'completed': ('Loan fully repaid', 'Congratulations! Your loan {n} is now fully repaid.'),
    'defaulted': ('Loan in default', 'Your loan {n} has been marked as defaulted. Please contact the SACCO office.'),
}


@receiver(post_save, sender=Transaction, dispatch_uid='portal_transaction_notification')
def transaction_notification(sender, instance, **kwargs):
    title = TRANSACTION_TITLES.get(instance.transaction_type)
    if not title or instance.status != 'completed' or not instance.member_id:
        return
    try:
        notify(
            instance.member,
            title,
            f'UGX {instance.amount:,.0f} - {instance.get_transaction_type_display()} ({instance.transaction_number}).',
            link=reverse('members:member_transaction_receipt', args=[instance.pk]),
            key=f'txn-{instance.pk}',
        )
    except Exception:
        pass


@receiver(pre_save, sender=Loan, dispatch_uid='portal_loan_old_status')
def remember_loan_status(sender, instance, **kwargs):
    instance._portal_old_status = (
        Loan.objects.filter(pk=instance.pk).values_list('status', flat=True).first() if instance.pk else None
    )


@receiver(post_save, sender=Loan, dispatch_uid='portal_loan_notification')
def loan_notification(sender, instance, **kwargs):
    if instance.status == getattr(instance, '_portal_old_status', None) or instance.status not in LOAN_MESSAGES:
        return
    title, message = LOAN_MESSAGES[instance.status]
    try:
        notify(
            instance.member,
            title,
            message.format(n=instance.loan_number),
            link=reverse('members:member_loan_detail', args=[instance.pk]),
            key=f'loan-{instance.pk}-{instance.status}',
        )
    except Exception:
        pass
