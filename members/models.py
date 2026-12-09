import random

from django.db import models
from django.contrib.auth import get_user_model
from django.core.validators import RegexValidator
from django.utils import timezone
from decimal import Decimal

User = get_user_model()

class Member(models.Model):
    """SACCO Member Model"""
    GENDER_CHOICES = [
        ('M', 'Male'),
        ('F', 'Female'),
        ('O', 'Other'),
    ]
    
    MEMBER_TYPE_CHOICES = [
        ('regular', 'Regular Member'),
        ('associate', 'Associate Member'),
        ('junior', 'Junior Member'),
    ]
    
    MARITAL_STATUS_CHOICES = [
        ('single', 'Single'),
        ('married', 'Married'),
        ('divorced', 'Divorced'),
        ('widowed', 'Widowed'),
    ]
    
    # Member Information
    member_number = models.CharField(max_length=20, unique=True)
    account_number = models.CharField(max_length=10, unique=True, help_text="10-digit account number")
    member_type = models.CharField(max_length=20, choices=MEMBER_TYPE_CHOICES, default='regular')
    is_active_member = models.BooleanField(default=True)
    # Personal Details
    first_name = models.CharField(max_length=50)
    middle_name = models.CharField(max_length=50, blank=True)
    last_name = models.CharField(max_length=50)
    date_of_birth = models.DateField()
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES)
    marital_status = models.CharField(max_length=20, choices=MARITAL_STATUS_CHOICES, blank=True)
    national_id = models.CharField(max_length=50, unique=True, help_text="National ID/Passport Number")
    phone_regex = RegexValidator(regex=r'^\+?1?\d{9,15}$')
    phone = models.CharField(validators=[phone_regex], max_length=17)
    alternate_phone = models.CharField(validators=[phone_regex], max_length=17, blank=True)
    email = models.EmailField(blank=True)
    
    # Occupation and Employment
    occupation = models.CharField(max_length=100, blank=True)
    employer = models.CharField(max_length=200, blank=True)
    monthly_income = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    
    # Address Information
    address_line1 = models.CharField(max_length=100)
    address_line2 = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=50)
    district = models.CharField(max_length=50, help_text="District/County")
    village = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=10, blank=True)
    country = models.CharField(max_length=50, default='Uganda')
    
    # Next of Kin / Emergency Contact
    next_of_kin_name = models.CharField(max_length=100)
    next_of_kin_phone = models.CharField(validators=[phone_regex], max_length=17)
    next_of_kin_relationship = models.CharField(max_length=50)
    next_of_kin_address = models.TextField(blank=True)
    
    # SACCO Membership Details
    registration_date = models.DateField(default=timezone.now)
    registration_fee_paid = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    membership_status = models.CharField(max_length=20, choices=[
        ('active', 'Active'),
        ('suspended', 'Suspended'),
        ('dormant', 'Dormant'),
        ('terminated', 'Terminated'),
    ], default='active')
    
    # Shares Information
    total_shares = models.IntegerField(default=0)
    share_value = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    
    # Savings Information
    total_savings = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    
    # Guarantor Information (for loans)
    can_guarantee_loans = models.BooleanField(default=False)
    maximum_guarantee_amount = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    
    # Photo and Documents
    passport_photo = models.ImageField(upload_to='member_photos/', blank=True, null=True, help_text="Passport-size photo")
    signature = models.ImageField(upload_to='member_signatures/', blank=True, null=True)
    national_id_document = models.FileField(upload_to='member_documents/national_ids/', blank=True, null=True, help_text="National ID/Passport scan")
    certificate_of_incorporation = models.FileField(upload_to='member_documents/incorporation/', blank=True, null=True, help_text="For business members")
    proof_of_residence = models.FileField(upload_to='member_documents/residence/', blank=True, null=True)
    other_document_1 = models.FileField(upload_to='member_documents/other/', blank=True, null=True, help_text="Additional document 1")
    other_document_2 = models.FileField(upload_to='member_documents/other/', blank=True, null=True, help_text="Additional document 2")
    
    # System Information
    registered_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='registered_members')
    created_at = models.DateTimeField(auto_now_add=True)
    last_updated = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True, help_text="Internal notes about the member")
    
    def __str__(self):
        return f"{self.get_full_name()} ({self.member_number})"
    
    def get_full_name(self):
        if self.middle_name:
            return f"{self.first_name} {self.middle_name} {self.last_name}"
        return f"{self.first_name} {self.last_name}"
    
    def calculate_total_contributions(self):
        """Calculate total shares + savings"""
        return self.share_value + self.total_savings
    
    def get_loan_limit(self):
        """Calculate maximum loan amount based on shares (typically 3x shares)"""
        return self.share_value * Decimal('3.0')
    
    def is_eligible_for_loan(self):
        """Check if member is eligible for a loan"""
        return (
            self.membership_status == 'active' and
            self.total_shares >= 10 and  # Minimum 10 shares
            not self.has_active_loan()
        )
    
    def has_active_loan(self):
        """Check if member has an active loan"""
        return self.loans.filter(status__in=['pending', 'committee_review', 'approved', 'disbursed', 'active']).exists()
    
    def get_age(self):
        if not self.date_of_birth:
            return "Unknown"
        from datetime import date
        today = date.today()
        return today.year - self.date_of_birth.year - ((today.month, today.day) < (self.date_of_birth.month, self.date_of_birth.day))

    def generate_unique_account_number(self):
        """Generate a unique 10-digit account number for the member."""
        if self.account_number and self.account_number.strip():
            return self.account_number

        while True:
            account_number = str(random.randint(1, 9)) + ''.join(str(random.randint(0, 9)) for _ in range(9))
            if not Member.objects.exclude(pk=self.pk).filter(account_number=account_number).exists():
                return account_number

    def generate_member_number(self):
        """Generate a unique member number in MEM-000001 format."""
        if self.member_number and self.member_number.strip():
            return self.member_number

        max_number = 0
        existing_numbers = Member.objects.exclude(member_number__isnull=True).exclude(member_number='').values_list('member_number', flat=True)
        for member_number in existing_numbers:
            try:
                number = int(member_number.split('-')[1])
                if number > max_number:
                    max_number = number
            except (ValueError, IndexError):
                continue

        return f"MEM-{max_number + 1:06d}" if max_number else "MEM-000001"

    def save(self, *args, **kwargs):
        auto_fields = []
        if not self.account_number or not self.account_number.strip():
            self.account_number = self.generate_unique_account_number()
            auto_fields.append('account_number')

        if not self.member_number or not self.member_number.strip():
            self.member_number = self.generate_member_number()
            auto_fields.append('member_number')

        if auto_fields and kwargs.get('update_fields') is not None:
            kwargs['update_fields'] = list(set(kwargs['update_fields']) | set(auto_fields))

        super().save(*args, **kwargs)
    
    class Meta:
        db_table = 'members_patient'  # Legacy table name from conversion
        ordering = ['last_name', 'first_name']
        verbose_name = "SACCO Member"
        verbose_name_plural = "SACCO Members"


class Guarantor(models.Model):
    """Guarantor model for member loans - separate from Member"""
    GENDER_CHOICES = [
        ('M', 'Male'),
        ('F', 'Female'),
        ('O', 'Other'),
    ]
    
    # Personal Information
    first_name = models.CharField(max_length=50)
    middle_name = models.CharField(max_length=50, blank=True)
    last_name = models.CharField(max_length=50)
    date_of_birth = models.DateField()
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES)
    national_id = models.CharField(max_length=50, unique=True, help_text="National ID/Passport Number")
    
    # Contact Information
    phone_regex = RegexValidator(regex=r'^\+?1?\d{9,15}$')
    phone = models.CharField(validators=[phone_regex], max_length=17)
    alternate_phone = models.CharField(validators=[phone_regex], max_length=17, blank=True)
    email = models.EmailField(blank=True)
    
    # Occupation
    occupation = models.CharField(max_length=100)
    employer = models.CharField(max_length=200, blank=True)
    monthly_income = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    
    # Address
    address_line1 = models.CharField(max_length=100)
    address_line2 = models.CharField(max_length=100, blank=True)
    city = models.CharField(max_length=50)
    district = models.CharField(max_length=50)
    country = models.CharField(max_length=50, default='Uganda')
    
    # Relationship to Member
    relationship_to_member = models.CharField(max_length=100, help_text="e.g., Spouse, Sibling, Friend, Colleague")
    
    # Documents - REQUIRED for guarantors
    passport_photo = models.ImageField(upload_to='guarantor_photos/', help_text="Passport-size photo (REQUIRED)")
    signature = models.ImageField(upload_to='guarantor_signatures/', blank=True, null=True)
    national_id_document = models.FileField(upload_to='guarantor_documents/national_ids/', help_text="National ID/Passport scan (REQUIRED)")
    proof_of_income = models.FileField(upload_to='guarantor_documents/income/', blank=True, null=True, help_text="Salary slip or business license")
    proof_of_residence = models.FileField(upload_to='guarantor_documents/residence/', blank=True, null=True)
    other_document = models.FileField(upload_to='guarantor_documents/other/', blank=True, null=True)
    
    # Guarantor Capacity
    maximum_guarantee_amount = models.DecimalField(max_digits=15, decimal_places=2, default=0, help_text="Maximum amount willing to guarantee")
    current_guarantees_total = models.DecimalField(max_digits=15, decimal_places=2, default=0, help_text="Total currently guaranteed")
    
    # System fields
    is_active = models.BooleanField(default=True)
    registered_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, related_name='registered_guarantors')
    created_at = models.DateTimeField(auto_now_add=True)
    last_updated = models.DateTimeField(auto_now=True)
    notes = models.TextField(blank=True, help_text="Internal notes about the guarantor")
    
    def __str__(self):
        return f"{self.get_full_name()} - {self.national_id}"
    
    def get_full_name(self):
        if self.middle_name:
            return f"{self.first_name} {self.middle_name} {self.last_name}"
        return f"{self.first_name} {self.last_name}"
    
    def get_available_guarantee_capacity(self):
        """Calculate how much more can be guaranteed"""
        return self.maximum_guarantee_amount - self.current_guarantees_total
    
    def can_guarantee_amount(self, amount):
        """Check if guarantor can guarantee a specific amount"""
        return self.is_active and self.get_available_guarantee_capacity() >= amount
    
    class Meta:
        ordering = ['last_name', 'first_name']
        verbose_name = "Guarantor"
        verbose_name_plural = "Guarantors"


class MemberRequest(models.Model):
    """Requests members submit from the portal for staff to review."""
    TYPE_CHOICES = [
        ('profile_update', 'Profile update'),
        ('withdrawal', 'Savings withdrawal'),
    ]
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('approved', 'Approved'),
        ('rejected', 'Rejected'),
        ('cancelled', 'Cancelled'),
    ]

    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name='portal_requests')
    request_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    amount = models.DecimalField(max_digits=15, decimal_places=2, null=True, blank=True)
    savings_account = models.ForeignKey('transactions.SavingsAccount', on_delete=models.SET_NULL, null=True, blank=True, related_name='member_requests')
    loan = models.ForeignKey('loans.Loan', on_delete=models.SET_NULL, null=True, blank=True, related_name='member_requests')
    payment_method = models.CharField(max_length=20, blank=True)
    reference = models.CharField(max_length=150, blank=True)
    data = models.JSONField(default=dict, blank=True)
    photo = models.ImageField(upload_to='member_photos/requests/', blank=True, null=True)
    member_note = models.TextField(blank=True)
    staff_note = models.TextField(blank=True)
    transaction = models.ForeignKey('transactions.Transaction', on_delete=models.SET_NULL, null=True, blank=True, related_name='member_requests')
    reviewed_by = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True, related_name='reviewed_member_requests')
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = "Member Portal Request"
        verbose_name_plural = "Member Portal Requests"

    def __str__(self):
        return f"{self.get_request_type_display()} - {self.member.get_full_name()} ({self.get_status_display()})"


class MemberNotification(models.Model):
    """In-portal notifications for members."""
    member = models.ForeignKey(Member, on_delete=models.CASCADE, related_name='notifications')
    title = models.CharField(max_length=120)
    message = models.TextField(blank=True)
    link = models.CharField(max_length=200, blank=True)
    key = models.CharField(max_length=100, blank=True, db_index=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.member.member_number}: {self.title}"
