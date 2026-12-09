"""
Transaction Signals for Automatic Balance Updates
Handles transaction updates and deletions to keep member balances in sync
"""

from django.db.models.signals import post_save, post_delete, pre_save
from django.dispatch import receiver
from django.db.models import Sum
from decimal import Decimal
from .models import Transaction, SavingsAccount


def recalculate_member_balances(member):
    """
    Recalculate member balances from all completed transactions.
    This ensures accuracy when transactions are modified or deleted.
    """
    # Calculate savings balance
    deposits = Transaction.objects.filter(
        member=member,
        transaction_type='savings_deposit',
        status='completed'
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0')
    
    withdrawals = Transaction.objects.filter(
        member=member,
        transaction_type='savings_withdrawal',
        status='completed'
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0')
    
    member.total_savings = deposits - withdrawals
    
    # Calculate share value and total shares
    share_purchases = Transaction.objects.filter(
        member=member,
        transaction_type='share_purchase',
        status='completed'
    ).aggregate(total=Sum('amount'))['total'] or Decimal('0')
    
    member.share_value = share_purchases
    member.total_shares = int(share_purchases / 1000) if share_purchases > 0 else 0
    
    member.save(update_fields=['total_savings', 'share_value', 'total_shares'])


def recalculate_savings_account_balance(member, account_type='regular'):
    """
    Recalculate savings account balance from completed transactions.
    """
    try:
        account = SavingsAccount.objects.get(
            member=member,
            account_type=account_type
        )
        
        # Get all completed transactions for this account
        # Note: We need to track which account each transaction belongs to
        # For now, we'll calculate based on all transactions
        deposits = Transaction.objects.filter(
            member=member,
            transaction_type='savings_deposit',
            status='completed'
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0')
        
        withdrawals = Transaction.objects.filter(
            member=member,
            transaction_type='savings_withdrawal',
            status='completed'
        ).aggregate(total=Sum('amount'))['total'] or Decimal('0')
        
        account.current_balance = deposits - withdrawals
        account.available_balance = deposits - withdrawals
        account.save(update_fields=['current_balance', 'available_balance'])
        
    except SavingsAccount.DoesNotExist:
        pass  # Account doesn't exist yet


@receiver(post_delete, sender=Transaction)
def handle_transaction_deletion(sender, instance, **kwargs):
    """
    When a transaction is deleted, recalculate member balances.
    This ensures balances stay accurate.
    """
    if instance.member and instance.status == 'completed':
        recalculate_member_balances(instance.member)
        
        # Also update savings account if it's a savings transaction
        if instance.transaction_type in ['savings_deposit', 'savings_withdrawal']:
            recalculate_savings_account_balance(instance.member)


@receiver(pre_save, sender=Transaction)
def store_old_transaction_state(sender, instance, **kwargs):
    """
    Before saving, store the old state to detect changes.
    """
    if instance.pk:  # Only for existing transactions
        try:
            instance._old_instance = Transaction.objects.get(pk=instance.pk)
        except Transaction.DoesNotExist:
            instance._old_instance = None
    else:
        instance._old_instance = None


@receiver(post_save, sender=Transaction)
def handle_transaction_update(sender, instance, created, **kwargs):
    """
    When a transaction is updated (not created), recalculate balances if needed.
    This handles cases where:
    - Transaction status changes (e.g., pending -> completed or completed -> failed)
    - Transaction amount is modified
    - Transaction type is changed
    """
    if not created and hasattr(instance, '_old_instance') and instance._old_instance:
        old = instance._old_instance
        
        # Check if any critical fields changed
        status_changed = old.status != instance.status
        amount_changed = old.amount != instance.amount
        type_changed = old.transaction_type != instance.transaction_type
        
        # If any critical field changed, recalculate balances
        if status_changed or amount_changed or type_changed:
            recalculate_member_balances(instance.member)
            
            # Also update savings account if it's a savings transaction
            if (instance.transaction_type in ['savings_deposit', 'savings_withdrawal'] or
                old.transaction_type in ['savings_deposit', 'savings_withdrawal']):
                recalculate_savings_account_balance(instance.member)
