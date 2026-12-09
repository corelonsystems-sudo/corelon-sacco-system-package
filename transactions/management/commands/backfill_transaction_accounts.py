from django.core.management.base import BaseCommand
from transactions.models import Transaction, SavingsAccount
from django.db import transaction as db_transaction
import json

class Command(BaseCommand):
    help = 'Backfill Transaction.savings_account by parsing notes or assigning default member account'

    def handle(self, *args, **options):
        qs = Transaction.objects.filter(savings_account__isnull=True).filter(
            transaction_type__in=['savings_deposit', 'savings_withdrawal']
        )
        total = qs.count()
        self.stdout.write(f'Found {total} transactions to backfill')
        updated = 0
        with db_transaction.atomic():
            for t in qs.select_for_update():
                acct = None
                # Try parse notes JSON
                if t.notes:
                    try:
                        data = json.loads(t.notes)
                        acct_id = data.get('account_id') or data.get('account')
                        acct_num = data.get('account_number')
                        if acct_id:
                            try:
                                acct = SavingsAccount.objects.get(pk=int(acct_id))
                            except Exception:
                                acct = None
                        if not acct and acct_num:
                            acct = SavingsAccount.objects.filter(account_number=acct_num).first()
                    except Exception:
                        # not JSON
                        if isinstance(t.notes, str) and t.notes.strip():
                            # try to find account number substring
                            for a in SavingsAccount.objects.filter(member=t.member):
                                if a.account_number in t.notes:
                                    acct = a
                                    break
                # Fallback: if member has single active account, attach it
                if not acct:
                    acct = SavingsAccount.objects.filter(member=t.member, status='active').first()
                if acct:
                    t.savings_account = acct
                    t.save(update_fields=['savings_account'])
                    updated += 1
        self.stdout.write(f'Backfilled {updated} transactions')
