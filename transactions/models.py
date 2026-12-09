from django.db import models
from django.contrib.auth import get_user_model
from django.utils import timezone
from decimal import Decimal
from datetime import date
from members.models import Member

User = get_user_model()

class Transaction(models.Model):
    """Main transaction model for all SACCO financial activities"""
    TRANSACTION_TYPES = [
        ('share_purchase', 'Share Purchase'),
        ('share_transfer', 'Share Transfer'),
        ('savings_deposit', 'Savings Deposit'),
        ('savings_withdrawal', 'Savings Withdrawal'),
        ('loan_disbursement', 'Loan Disbursement'),
        ('loan_repayment', 'Loan Repayment'),
        ('dividend_payout', 'Dividend Payout'),
        ('registration_fee', 'Registration Fee'),
        ('membership_fee', 'Membership Fee'),
        ('fine', 'Fine/Penalty'),
        ('interest_earned', 'Interest Earned'),
        ('other', 'Other Transaction'),
    ]
    
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('completed', 'Completed'),
        ('cancelled', 'Cancelled'),
        ('reversed', 'Reversed'),
        ('failed', 'Failed'),
    ]
    
    PAYMENT_METHODS = [
        ('cash', 'Cash'),
        ('bank_transfer', 'Bank Transfer'),
        ('mobile_money', 'Mobile Money'),
        ('check', 'Check/Cheque'),
        ('internal_transfer', 'Internal Transfer'),
    ]
    
    # Transaction identification
    transaction_number = models.CharField(max_length=20, unique=True)
    member = models.ForeignKey('members.Member', on_delete=models.CASCADE, related_name='transactions')
    
    # Transaction details
    transaction_type = models.CharField(max_length=20, choices=TRANSACTION_TYPES)
    transaction_date = models.DateTimeField(default=timezone.now)
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    
    # Payment information
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHODS)
    reference_number = models.CharField(max_length=100, blank=True, help_text="Receipt/Transaction reference")
    
    # Status
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    
    # Related records
    related_loan = models.ForeignKey('loans.Loan', on_delete=models.SET_NULL, null=True, blank=True, related_name='transactions')
    savings_account = models.ForeignKey('SavingsAccount', on_delete=models.SET_NULL, null=True, blank=True, related_name='transactions')
    
    # Description and notes
    description = models.CharField(max_length=200)
    notes = models.TextField(blank=True)
    
    # Balance tracking (before and after transaction)
    balance_before = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    balance_after = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    
    # System fields
    processed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='processed_transactions')
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_transactions')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"{self.transaction_number} - {self.get_transaction_type_display()} - UGX {self.amount:,.0f}"
    
    def save(self, *args, **kwargs):
        # Update member balances based on transaction type
        if self.status == 'completed' and not self.pk:  # New completed transaction
            member = self.member
            
            if self.transaction_type == 'share_purchase':
                # Don't update shares here - ShareTransaction details will handle it
                # This avoids double-counting
                pass
            elif self.transaction_type == 'savings_deposit':
                member.total_savings += self.amount
            elif self.transaction_type == 'savings_withdrawal':
                member.total_savings -= self.amount
            elif self.transaction_type == 'loan_disbursement' and self.savings_account_id:
                member.total_savings += self.amount
            elif self.transaction_type == 'loan_repayment' and self.savings_account_id:
                member.total_savings -= self.amount
            
            member.save()
        
        super().save(*args, **kwargs)
    
    class Meta:
        ordering = ['-transaction_date']
        verbose_name = "Transaction"
        verbose_name_plural = "Transactions"

class ShareTransaction(models.Model):
    """Detailed tracking of share purchases and transfers"""
    TRANSACTION_TYPES = [
        ('purchase', 'Share Purchase'),
        ('transfer_in', 'Share Transfer In'),
        ('transfer_out', 'Share Transfer Out'),
        ('bonus', 'Bonus Shares'),
    ]
    
    member = models.ForeignKey('members.Member', on_delete=models.CASCADE, related_name='share_transactions')
    transaction = models.ForeignKey(Transaction, on_delete=models.CASCADE, related_name='share_details')
    
    transaction_type = models.CharField(max_length=20, choices=TRANSACTION_TYPES)
    number_of_shares = models.IntegerField()
    price_per_share = models.DecimalField(max_digits=10, decimal_places=2, default=1000)  # UGX per share
    total_amount = models.DecimalField(max_digits=15, decimal_places=2)
    
    # For transfers
    transfer_from = models.ForeignKey('members.Member', on_delete=models.SET_NULL, null=True, blank=True, related_name='shares_transferred_out')
    transfer_to = models.ForeignKey('members.Member', on_delete=models.SET_NULL, null=True, blank=True, related_name='shares_transferred_in')
    
    certificate_number = models.CharField(max_length=50, blank=True)
    transaction_date = models.DateField(default=timezone.now)
    notes = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.member.get_full_name()} - {self.number_of_shares} shares - {self.get_transaction_type_display()}"
    
    def save(self, *args, **kwargs):
        # Update member share counts when purchasing shares
        if self.transaction_type == 'purchase' and not self.pk:  # New purchase
            member = self.member
            member.total_shares += self.number_of_shares
            member.share_value += self.total_amount
            member.save()
        
        super().save(*args, **kwargs)
    
    class Meta:
        ordering = ['-transaction_date']
        verbose_name = "Share Transaction"
        verbose_name_plural = "Share Transactions"

class SavingsAccount(models.Model):
    """Individual savings accounts for members"""
    ACCOUNT_TYPES = [
        ('regular', 'Regular Savings'),
        ('fixed_deposit', 'Fixed Deposit'),
        ('target', 'Target Savings'),
        ('emergency', 'Emergency Fund'),
    ]
    
    STATUS_CHOICES = [
        ('active', 'Active'),
        ('dormant', 'Dormant'),
        ('closed', 'Closed'),
        ('frozen', 'Frozen'),
    ]
    
    account_number = models.CharField(max_length=20, unique=True)
    member = models.ForeignKey('members.Member', on_delete=models.CASCADE, related_name='savings_accounts')
    account_type = models.CharField(max_length=20, choices=ACCOUNT_TYPES, default='regular')
    
    # Balance information
    current_balance = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    available_balance = models.DecimalField(max_digits=15, decimal_places=2, default=0, help_text="Balance available for withdrawal")
    
    # Interest
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2, default=5.0, help_text="Annual interest rate (%)")
    total_interest_earned = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    last_interest_date = models.DateField(null=True, blank=True)
    
    # Fixed deposit specific
    maturity_date = models.DateField(null=True, blank=True, help_text="For fixed deposits")
    minimum_balance = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    
    # Status
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='active')
    opening_date = models.DateField(default=timezone.now)
    closing_date = models.DateField(null=True, blank=True)
    
    # System fields
    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"{self.account_number} - {self.member.get_full_name()} - {self.get_account_type_display()}"
    
    def calculate_interest(self):
        """Calculate interest earned on current balance"""
        if self.current_balance > 0 and self.interest_rate > 0:
            # Simple annual interest calculation
            interest = (self.current_balance * self.interest_rate) / 100
            return interest
        return 0
    
    class Meta:
        ordering = ['-opening_date']
        verbose_name = "Savings Account"
        verbose_name_plural = "Savings Accounts"


class Dividend(models.Model):
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('approved', 'Approved'),
        ('paid', 'Paid'),
        ('cancelled', 'Cancelled'),
    ]
    
    CALCULATION_CHOICES = [
        ('shares', 'Based on Shares Only'),
        ('savings', 'Based on Savings Only'),
        ('combined', 'Based on Shares + Savings'),
    ]
    
    PROFIT_SOURCE_CHOICES = [
        ('loan_interest', 'Loan Interest & Fees Only'),
        ('all_income', 'All Organization Income (minus expenses)'),
    ]

    period_start = models.DateField()
    period_end = models.DateField()
    calculation_method = models.CharField(max_length=20, choices=CALCULATION_CHOICES, default='combined',
                                          help_text='How to calculate dividend distribution')
    profit_source = models.CharField(max_length=20, choices=PROFIT_SOURCE_CHOICES, default='loan_interest',
                                     help_text='Source of profits for dividend')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    description = models.CharField(max_length=255, blank=True)

    # Dividend Date Fields
    declaration_date = models.DateField(default=date.today, help_text='Date dividend is declared')
    ex_dividend_date = models.DateField(null=True, blank=True, help_text='Date after which new shares/savings do not receive dividend')
    record_date = models.DateField(null=True, blank=True, help_text='Date to determine eligible members')
    payment_date = models.DateField(null=True, blank=True, help_text='Scheduled payment date')

    created_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='created_dividends')
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_dividends')
    approved_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Dividend {self.period_start} - {self.period_end} ({self.get_status_display()})"

    def get_eligible_members(self):
        """Get members eligible for dividend based on the profit source or calculation method."""
        from django.db.models import Q
        if self.profit_source == 'loan_interest':
            return Member.objects.filter(total_shares__gt=0, membership_status='active')
        if self.calculation_method == 'shares':
            return Member.objects.filter(total_shares__gt=0, membership_status='active')
        elif self.calculation_method == 'savings':
            return Member.objects.filter(total_savings__gt=0, membership_status='active')
        else:  # combined
            return Member.objects.filter(
                Q(total_shares__gt=0) | Q(total_savings__gt=0),
                membership_status='active'
            )
    
    def calculate_member_contribution(self, member):
        """Calculate member's contribution for dividend distribution.
        
        For loan-interest profit, distribution is based on shares only.
        For 'shares': returns total shares
        For 'savings': returns total savings
        For 'combined': returns weighted average (60% shares, 40% savings)
        """
        if self.profit_source == 'loan_interest':
            return Decimal(member.total_shares or 0)
        if self.calculation_method == 'shares':
            return Decimal(member.total_shares or 0)
        elif self.calculation_method == 'savings':
            return Decimal(member.total_savings or 0)
        else:  # combined - weight shares 60%, savings 40%
            shares_contrib = Decimal(member.total_shares or 0)
            savings_contrib = Decimal(member.total_savings or 0)
            return (shares_contrib * Decimal('0.6')) + (savings_contrib * Decimal('0.4'))
    
    def get_total_contributions(self):
        """Get total contributions across all eligible members."""
        total = Decimal('0')
        for member in self.get_eligible_members():
            total += self.calculate_member_contribution(member)
        return total
    
    def calculate_available_profit(self):
        """Calculate total profit available for distribution based on profit_source."""
        return self.calculate_profit_for_period(self.period_start, self.period_end, self.profit_source)
    
    def calculate_member_dividend_percentage(self, member):
        """Calculate member's percentage of total dividend pool.
        
        Returns: member_contribution / total_contributions as a decimal (0-1)
        """
        total_contributions = self.get_total_contributions()
        if total_contributions <= 0:
            return Decimal('0')
        
        member_contrib = self.calculate_member_contribution(member)
        return member_contrib / total_contributions
    
    def calculate_member_dividend_amount(self, member, total_profit):
        """Calculate dividend amount for a specific member based on their percentage share.
        
        Args:
            member: Member object
            total_profit: Total profit available for distribution
            
        Returns: Decimal amount for the member
        """
        percentage = self.calculate_member_dividend_percentage(member)
        return (Decimal(total_profit) * percentage).quantize(Decimal('0.01'))
    
    @staticmethod
    def calculate_profit_for_period(start_date, end_date, profit_source='all_income'):
        """Calculate organization profit for a given period and source.
        
        profit_source options:
        - 'loan_interest': Only loan interest and fees
        - 'all_income': All income minus expenses
        
        Returns the calculated profit as a Decimal.
        """
        from django.db.models import Sum, Q
        from loans.models import LoanRepayment
        
        if profit_source == 'loan_interest':
            # Sum loan interest from repayment records and loan_interest transaction records
            loan_interest_repayments = LoanRepayment.objects.filter(
                payment_date__gte=start_date,
                payment_date__lte=end_date
            ).aggregate(total=Sum('interest_amount'))['total'] or Decimal('0')

            loan_interest_transactions = Transaction.objects.filter(
                transaction_date__date__gte=start_date,
                transaction_date__date__lte=end_date,
                transaction_type='loan_interest',
                status='completed'
            ).aggregate(total=Sum('amount'))['total'] or Decimal('0')

            # Also include repayments recorded as generic 'loan_repayment' transactions
            # where the transaction stores the full payment amount but not the interest split.
            # Estimate interest portion using the related loan's expected_interest/total_payable ratio.
            repayment_txns = Transaction.objects.filter(
                transaction_date__date__gte=start_date,
                transaction_date__date__lte=end_date,
                transaction_type='loan_repayment',
                status='completed'
            ).select_related('related_loan')

            repayment_interest_total = Decimal('0')
            for txn in repayment_txns:
                loan = getattr(txn, 'related_loan', None)
                try:
                    if loan and loan.total_payable and loan.total_payable != 0:
                        proportion = (Decimal(loan.expected_interest) / Decimal(loan.total_payable))
                        repayment_interest_total += Decimal(txn.amount) * proportion
                except Exception:
                    # Be defensive; skip any malformed loan records
                    continue

            loan_interest = Decimal(loan_interest_repayments) + Decimal(loan_interest_transactions) + repayment_interest_total

            # Also add any fee transactions separately
            transaction_fees = Transaction.objects.filter(
                transaction_date__date__gte=start_date,
                transaction_date__date__lte=end_date,
                transaction_type='fine',
                status='completed'
            ).aggregate(total=Sum('amount'))['total'] or Decimal('0')

            return loan_interest + Decimal(transaction_fees)
        
        else:  # 'all_income' - default
            # Get loan interest from repayments and loan_interest transactions
            loan_interest_repayments = LoanRepayment.objects.filter(
                payment_date__gte=start_date,
                payment_date__lte=end_date
            ).aggregate(total=Sum('interest_amount'))['total'] or Decimal('0')

            loan_interest_transactions = Transaction.objects.filter(
                transaction_date__date__gte=start_date,
                transaction_date__date__lte=end_date,
                transaction_type='loan_interest',
                status='completed'
            ).aggregate(total=Sum('amount'))['total'] or Decimal('0')

            # Include estimated interest from 'loan_repayment' transactions as above
            repayment_txns = Transaction.objects.filter(
                transaction_date__date__gte=start_date,
                transaction_date__date__lte=end_date,
                transaction_type='loan_repayment',
                status='completed'
            ).select_related('related_loan')

            repayment_interest_total = Decimal('0')
            for txn in repayment_txns:
                loan = getattr(txn, 'related_loan', None)
                try:
                    if loan and loan.total_payable and loan.total_payable != 0:
                        proportion = (Decimal(loan.expected_interest) / Decimal(loan.total_payable))
                        repayment_interest_total += Decimal(txn.amount) * proportion
                except Exception:
                    continue

            loan_interest = Decimal(loan_interest_repayments) + Decimal(loan_interest_transactions) + repayment_interest_total
            
            # Other income sources
            income_types = ['registration_fee', 'membership_fee', 'share_purchase', 'fine']
            income = Transaction.objects.filter(
                transaction_date__date__gte=start_date,
                transaction_date__date__lte=end_date,
                transaction_type__in=income_types,
                status='completed'
            ).aggregate(total=Sum('amount'))['total'] or Decimal('0')
            
            # No explicit expense transaction type exists in the current SACCO model.
            # Loan disbursements are liabilities, not expense, and savings withdrawals are
            # member equity movements, not profit-and-loss expenses.
            expenses = Decimal('0')
            
            total_income = Decimal(income) + Decimal(loan_interest)
            profit = total_income - expenses
            return max(profit, Decimal('0'))  # Return 0 if loss


class DividendPayout(models.Model):
    dividend = models.ForeignKey(Dividend, on_delete=models.CASCADE, related_name='payouts')
    member = models.ForeignKey('members.Member', on_delete=models.CASCADE, related_name='dividend_payouts')
    number_of_shares = models.IntegerField(default=0)
    amount = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    transaction = models.ForeignKey(Transaction, on_delete=models.SET_NULL, null=True, blank=True, related_name='dividend_payouts')
    paid = models.BooleanField(default=False)
    paid_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.member.get_full_name()} - {self.amount}"


# =============================================================================
# LEGACY CLINIC MODELS - COMMENTED OUT FOR SACCO CONVERSION
# These models are from the clinic system and not used in SACCO management
# Keep for reference but do not migrate
# =============================================================================

# class InsuranceClaim(models.Model):
#     CLAIM_STATUS = [
#         ('submitted', 'Submitted'),
#         ('pending', 'Pending Review'),
#         ('approved', 'Approved'),
#         ('denied', 'Denied'),
#         ('paid', 'Paid'),
#     ]
#     
#     claim_number = models.CharField(max_length=20, unique=True)
#     patient = models.ForeignKey('patients.Member', on_delete=models.CASCADE, related_name='insurance_claims')
#     
#     # Insurance details
#     insurance_provider = models.CharField(max_length=100)
#     policy_number = models.CharField(max_length=50)
#     group_number = models.CharField(max_length=50, blank=True)
#     
#     # Claim details
#     claim_amount = models.DecimalField(max_digits=10, decimal_places=2)
#     approved_amount = models.DecimalField(max_digits=10, decimal_places=2, default=0)
#     status = models.CharField(max_length=20, choices=CLAIM_STATUS, default='submitted')
#     
#     submission_date = models.DateField(auto_now_add=True)
#     response_date = models.DateField(blank=True, null=True)
#     
#     notes = models.TextField(blank=True)
#     
#     # System fields
#     submitted_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
#     created_at = models.DateTimeField(auto_now_add=True)
#     
#     def __str__(self):
#         return f"Claim {self.claim_number} - {self.patient.get_full_name()}"
#     
#     class Meta:
#         ordering = ['-submission_date']
