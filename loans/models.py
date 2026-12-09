from django.db import models
from django.db.models import Sum
from django.contrib.auth import get_user_model
from django.utils import timezone
from decimal import Decimal
from dateutil.relativedelta import relativedelta

User = get_user_model()

class LoanProduct(models.Model):
    """Different types of loans offered by the SACCO"""
    LOAN_CATEGORIES = [
        ('emergency', 'Emergency Loan'),
        ('development', 'Development Loan'),
        ('business', 'Business Loan'),
        ('education', 'Education Loan'),
        ('agricultural', 'Agricultural Loan'),
        ('personal', 'Personal Loan'),
    ]
    
    INTEREST_CALCULATION = [
        ('reducing_balance', 'Reducing Balance'),
        ('flat_rate', 'Flat Rate'),
        ('compound', 'Compound Interest'),
    ]
    
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=20, choices=LOAN_CATEGORIES)
    description = models.TextField(blank=True)
    
    # Interest and fees
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2, help_text="Monthly interest rate (%)")
    interest_calculation_method = models.CharField(max_length=20, choices=INTEREST_CALCULATION, default='reducing_balance')
    processing_fee_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0, help_text="% of loan amount")
    insurance_fee_percentage = models.DecimalField(max_digits=5, decimal_places=2, default=0, help_text="% of loan amount")
    
    # Loan limits
    minimum_amount = models.DecimalField(max_digits=15, decimal_places=2)
    maximum_amount = models.DecimalField(max_digits=15, decimal_places=2)
    minimum_period_months = models.IntegerField(default=1, help_text="Minimum repayment period in months")
    maximum_period_months = models.IntegerField(default=60, help_text="Maximum repayment period in months")
    
    # Requirements
    minimum_shares_required = models.IntegerField(default=10, help_text="Minimum number of shares member must have")
    minimum_savings_required = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    requires_guarantors = models.BooleanField(default=True)
    number_of_guarantors = models.IntegerField(default=2)
    requires_collateral = models.BooleanField(default=False)
    
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"{self.name} ({self.get_category_display()})"
    
    class Meta:
        ordering = ['category', 'name']
        verbose_name = "Loan Product"
        verbose_name_plural = "Loan Products"

class Loan(models.Model):
    """Main loan model representing a member's loan"""
    STATUS_CHOICES = [
        ('draft', 'Draft'),
        ('pending', 'Pending Approval'),
        ('committee_review', 'Committee Review'),
        ('approved', 'Approved'),
        ('disbursed', 'Disbursed'),
        ('active', 'Active/Repaying'),
        ('completed', 'Fully Paid'),
        ('defaulted', 'Defaulted'),
        ('rejected', 'Rejected'),
        ('cancelled', 'Cancelled'),
    ]
    
    # Loan identification
    loan_number = models.CharField(max_length=20, unique=True)
    member = models.ForeignKey('members.Member', on_delete=models.CASCADE, related_name='loans')
    loan_product = models.ForeignKey(LoanProduct, on_delete=models.PROTECT)
    
    # Loan details
    requested_amount = models.DecimalField(max_digits=15, decimal_places=2)
    approved_amount = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    repayment_period_months = models.IntegerField()
    interest_rate = models.DecimalField(max_digits=5, decimal_places=2, help_text="Monthly interest rate (%)")
    monthly_installment = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    
    # Fees
    processing_fee = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    insurance_fee = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    total_payable = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    
    # Purpose and collateral
    purpose = models.TextField(help_text="Purpose of the loan")
    collateral_description = models.TextField(blank=True)
    collateral_value = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    
    # Status and dates
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='draft')
    application_date = models.DateField(auto_now_add=True)
    approval_date = models.DateField(null=True, blank=True)
    disbursement_date = models.DateField(null=True, blank=True)
    expected_completion_date = models.DateField(null=True, blank=True)
    actual_completion_date = models.DateField(null=True, blank=True)
    
    # Payment tracking
    total_paid = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    outstanding_balance = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    
    # Staff actions
    processed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='processed_loans')
    approved_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='approved_loans')
    disbursed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='disbursed_loans')
    
    # Notes and documents
    notes = models.TextField(blank=True)
    rejection_reason = models.TextField(blank=True)
    
    # System fields
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"Loan {self.loan_number} - {self.member.get_full_name()} - UGX {self.requested_amount:,.0f}"
    
    def save(self, *args, **kwargs):
        # Calculate fees and total payable if approved_amount is set
        if self.approved_amount:
            self.processing_fee = (self.approved_amount * self.loan_product.processing_fee_percentage) / Decimal('100')
            self.insurance_fee = (self.approved_amount * self.loan_product.insurance_fee_percentage) / Decimal('100')

            # Use monthly interest rate as stored in the loan record.
            # The system treats interest_rate as a monthly percentage, not an annual percentage.
            if self.loan_product.interest_calculation_method == 'flat_rate':
                terms = self.calculate_flat_rate_terms(principal=self.approved_amount,
                                                      months=self.repayment_period_months)
            else:
                terms = self.calculate_reducing_balance_terms(principal=self.approved_amount,
                                                             months=self.repayment_period_months)

            self.monthly_installment = terms['monthly_payment']
            self.total_payable = terms['total_repayment'] + self.processing_fee + self.insurance_fee
            self.outstanding_balance = self.total_payable - self.total_paid

        super().save(*args, **kwargs)

    @property
    def monthly_rate_decimal(self):
        """Monthly interest rate as a decimal, based on stored monthly percentage."""
        return (self.interest_rate or Decimal('0')) / Decimal('100')

    def calculate_flat_rate_terms(self, principal=None, months=None):
        """Calculate flat-rate loan totals using monthly interest."""
        principal = Decimal(principal or self.approved_amount or self.requested_amount or Decimal('0'))
        months = int(months or self.repayment_period_months or 1)
        monthly_rate = self.monthly_rate_decimal

        total_interest = principal * monthly_rate * Decimal(months)
        total_repayment = principal + total_interest
        monthly_payment = (total_repayment / Decimal(months)) if months > 0 else total_repayment

        return {
            'principal': principal,
            'monthly_rate': monthly_rate,
            'total_interest': total_interest,
            'total_repayment': total_repayment,
            'monthly_payment': monthly_payment,
        }

    def calculate_reducing_balance_terms(self, principal=None, months=None):
        """Calculate reducing-balance amortized loan totals using monthly interest."""
        principal = Decimal(principal or self.approved_amount or self.requested_amount or Decimal('0'))
        months = int(months or self.repayment_period_months or 1)
        monthly_rate = self.monthly_rate_decimal

        if monthly_rate > 0 and months > 0:
            numerator = monthly_rate * (1 + monthly_rate) ** months
            denominator = (1 + monthly_rate) ** months - Decimal('1')
            monthly_payment = principal * (numerator / denominator)
        elif months > 0:
            monthly_payment = principal / Decimal(months)
        else:
            monthly_payment = principal

        total_repayment = monthly_payment * Decimal(months)
        total_interest = total_repayment - principal

        return {
            'principal': principal,
            'monthly_rate': monthly_rate,
            'total_interest': total_interest,
            'total_repayment': total_repayment,
            'monthly_payment': monthly_payment,
        }

    def generate_repayment_schedule(self):
        """Generate an amortization schedule based on disbursement_date and repayment_period_months.

        Returns a list of dicts: {due_date, principal, interest, fees, total, balance}
        Requires `disbursement_date` to be set. Uses loan_product.interest_calculation_method
        to choose flat or reducing balance method.
        """
        from decimal import Decimal, ROUND_HALF_UP
        schedule = []
        # Use approved amount if available, else requested
        principal = Decimal(self.approved_amount or self.requested_amount or 0)
        months = int(self.repayment_period_months or 0)
        start_date = self.disbursement_date

        if not start_date or months <= 0 or principal <= 0:
            return schedule

        monthly_rate = (self.interest_rate or Decimal('0')) / Decimal('100')

        # Helper to quantize money
        def q(x):
            return Decimal(x).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)

        if self.loan_product and self.loan_product.interest_calculation_method == 'flat_rate':
            total_interest = principal * monthly_rate * Decimal(months)
            total_repayment = principal + total_interest
            monthly_payment = (total_repayment / Decimal(months)) if months else total_repayment
            principal_portion = principal / Decimal(months)
            interest_portion = total_interest / Decimal(months)

            balance = principal
            for i in range(1, months + 1):
                due = start_date + relativedelta(months=i)
                principal_paid = q(principal_portion)
                interest_paid = q(interest_portion)
                total_paid = q(principal_paid + interest_paid)
                balance = q(balance - principal_paid)
                # For last payment, adjust for rounding diffs
                if i == months:
                    principal_paid = q(principal_paid + balance)
                    total_paid = q(principal_paid + interest_paid)
                    balance = q(0)

                schedule.append({
                    'period': i,
                    'due_date': due,
                    'principal': principal_paid,
                    'interest': interest_paid,
                    'fees': Decimal('0.00'),
                    'total': total_paid,
                    'balance': balance,
                })
        else:
            # Reducing balance amortization
            if monthly_rate > 0 and months > 0:
                numerator = monthly_rate * (1 + monthly_rate) ** months
                denominator = (1 + monthly_rate) ** months - Decimal('1')
                monthly_payment = principal * (numerator / denominator)
            else:
                monthly_payment = principal / Decimal(months) if months > 0 else principal

            monthly_payment = q(monthly_payment)
            balance = principal
            for i in range(1, months + 1):
                due = start_date + relativedelta(months=i)
                interest_paid = q(balance * monthly_rate)
                principal_paid = q(monthly_payment - interest_paid)
                # Prevent negative on last
                if i == months:
                    principal_paid = q(balance)
                    monthly_payment = q(principal_paid + interest_paid)
                    balance = q(0)
                else:
                    balance = q(balance - principal_paid)

                schedule.append({
                    'period': i,
                    'due_date': due,
                    'principal': principal_paid,
                    'interest': interest_paid,
                    'fees': Decimal('0.00'),
                    'total': q(principal_paid + interest_paid),
                    'balance': balance,
                })

        return schedule

    @property
    def repayment_schedule(self):
        """Property wrapper returning generated repayment schedule."""
        return self.generate_repayment_schedule()

    @property
    def total_repaid(self):
        """Alias for total_paid for template compatibility"""
        return self.total_paid
    
    @property
    def loan_term(self):
        """Alias for repayment_period_months for template compatibility"""
        return self.repayment_period_months
    
    def get_balance_due(self):
        """Get current outstanding balance"""
        return self.total_payable - self.total_paid
    
    @property
    def expected_interest(self):
        """Calculate expected interest amount based on loan terms"""
        if self.loan_product.interest_calculation_method == 'flat_rate':
            terms = self.calculate_flat_rate_terms()
        else:
            terms = self.calculate_reducing_balance_terms()
        return terms.get('total_interest', Decimal('0'))
    
    @property
    def expected_interest_paid(self):
        """Calculate interest paid so far (total_paid - (approved_amount + fees already accounted))"""
        if self.total_payable <= 0:
            return Decimal('0')
        # Interest portion = (total_paid / total_payable) * total_interest
        interest_percentage = self.total_paid / self.total_payable if self.total_payable > 0 else 0
        return self.expected_interest * Decimal(str(interest_percentage))
    
    @property
    def expected_interest_remaining(self):
        """Calculate remaining interest to be paid"""
        return self.expected_interest - self.expected_interest_paid
    
    def get_payment_progress_percentage(self):
        """Calculate payment progress as percentage"""
        if self.total_payable > 0:
            return (self.total_paid / self.total_payable) * 100
        return 0
    
    def is_overdue(self):
        """Check if loan has overdue payments"""
        if self.status not in ['active', 'disbursed']:
            return False
        if not self.disbursement_date:
            return False
        # Check if current date is past expected completion date
        return timezone.now().date() > self.expected_completion_date if self.expected_completion_date else False
    
    class Meta:
        ordering = ['-application_date']
        verbose_name = "Loan"
        verbose_name_plural = "Loans"

class LoanGuarantor(models.Model):
    """Guarantors for loans"""
    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name='guarantors')
    guarantor = models.ForeignKey('members.Member', on_delete=models.CASCADE, related_name='guaranteed_loans')
    
    guaranteed_amount = models.DecimalField(max_digits=15, decimal_places=2)
    guarantor_relationship = models.CharField(max_length=100, blank=True, help_text="Relationship to borrower")
    
    # Guarantor acceptance
    status = models.CharField(max_length=20, choices=[
        ('pending', 'Pending Acceptance'),
        ('accepted', 'Accepted'),
        ('declined', 'Declined'),
    ], default='pending')
    accepted_date = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"{self.guarantor.get_full_name()} guarantees {self.guaranteed_amount:,.0f} for {self.loan.loan_number}"
    
    class Meta:
        ordering = ['-created_at']
        verbose_name = "Loan Guarantor"
        verbose_name_plural = "Loan Guarantors"

class LoanRepayment(models.Model):
    """Individual loan repayment/installment record"""
    PAYMENT_METHOD_CHOICES = [
        ('cash', 'Cash'),
        ('bank_transfer', 'Bank Transfer'),
        ('mobile_money', 'Mobile Money'),
        ('check', 'Check/Cheque'),
        ('deduction', 'Salary Deduction'),
    ]
    
    loan = models.ForeignKey(Loan, on_delete=models.CASCADE, related_name='repayments')
    
    # Payment details
    payment_date = models.DateField(default=timezone.now)
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHOD_CHOICES)
    reference_number = models.CharField(max_length=100, blank=True, help_text="Receipt/Transaction number")
    
    # Repayment tracking
    principal_amount = models.DecimalField(max_digits=15, decimal_places=2, default=0, help_text="Amount applied to principal")
    interest_amount = models.DecimalField(max_digits=15, decimal_places=2, default=0, help_text="Amount applied to interest")
    penalty_amount = models.DecimalField(max_digits=15, decimal_places=2, default=0, help_text="Late payment penalty")
    
    # Notes
    notes = models.TextField(blank=True)
    
    # System fields
    recorded_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return f"Repayment for {self.loan.loan_number} - UGX {self.amount:,.0f}"
    
    def save(self, *args, **kwargs):
        """Update loan's total_paid when repayment is saved"""
        super().save(*args, **kwargs)
        # Recalculate loan's total_paid from all repayments
        self.loan.total_paid = self.loan.repayments.aggregate(
            total=Sum('amount')
        )['total'] or 0
        self.loan.outstanding_balance = self.loan.total_payable - self.loan.total_paid
        self.loan.save(update_fields=['total_paid', 'outstanding_balance'])
    
    def delete(self, *args, **kwargs):
        """Update loan's total_paid when repayment is deleted"""
        loan = self.loan
        super().delete(*args, **kwargs)
        # Recalculate loan's total_paid from remaining repayments
        loan.total_paid = loan.repayments.aggregate(
            total=Sum('amount')
        )['total'] or 0
        loan.outstanding_balance = loan.total_payable - loan.total_paid
        loan.save(update_fields=['total_paid', 'outstanding_balance'])
    
    class Meta:
        ordering = ['-payment_date']
        verbose_name = "Loan Repayment"
        verbose_name_plural = "Loan Repayments"


# =============================================================================
# LEGACY CLINIC MODELS - COMMENTED OUT FOR SACCO CONVERSION
# These models are from the clinic appointment reminder system
# Not needed for SACCO loan management
# =============================================================================

# class ReminderSettings(models.Model):
#     """Clinic-wide reminder settings"""
#     first_reminder_hours = models.IntegerField(default=48)
#     second_reminder_hours = models.IntegerField(default=24)
#     final_reminder_hours = models.IntegerField(default=2)
#     email_enabled = models.BooleanField(default=True)
#     sms_enabled = models.BooleanField(default=True)
#     is_active = models.BooleanField(default=True)
#     created_at = models.DateTimeField(auto_now_add=True)
#     updated_at = models.DateTimeField(auto_now=True)

# class AppointmentReminder(models.Model):
#     """Track sent appointment reminders"""
#     appointment = models.ForeignKey('Loan', on_delete=models.CASCADE, related_name='reminders')
#     reminder_type = models.CharField(max_length=10)
#     recipient_type = models.CharField(max_length=15)
#     method = models.CharField(max_length=10)
#     scheduled_for = models.DateTimeField()
#     sent_at = models.DateTimeField(null=True, blank=True)
#     status = models.CharField(max_length=10, default='pending')
#     created_at = models.DateTimeField(auto_now_add=True)
