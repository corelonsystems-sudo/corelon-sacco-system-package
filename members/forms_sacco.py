"""
SACCO Member Forms
Forms for member registration and management
"""

from django import forms
from .models import Member


class MemberRegistrationForm(forms.ModelForm):
    """Form for registering a new SACCO member"""
    
    class Meta:
        model = Member
        fields = [
            # Personal Information
            'first_name', 'middle_name', 'last_name', 'date_of_birth', 'gender',
            'marital_status', 'national_id', 'phone', 'alternate_phone', 'email',
            
            # Address
            'address_line1', 'address_line2', 'city', 'district', 'village', 
            'postal_code', 'country',
            
            # Employment
            'occupation', 'employer', 'monthly_income',
            
            # Next of Kin
            'next_of_kin_name', 'next_of_kin_phone', 'next_of_kin_relationship',
            'next_of_kin_address',
            
            # Membership
            'member_type', 'registration_fee_paid',
            
            # Documents
            'photo', 'signature',
        ]
        
        widgets = {
            'date_of_birth': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'first_name': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'middle_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'gender': forms.Select(attrs={'class': 'form-select', 'required': True}),
            'marital_status': forms.Select(attrs={'class': 'form-select'}),
            'national_id': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'phone': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'alternate_phone': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'address_line1': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'address_line2': forms.TextInput(attrs={'class': 'form-control'}),
            'city': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'district': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'village': forms.TextInput(attrs={'class': 'form-control'}),
            'postal_code': forms.TextInput(attrs={'class': 'form-control'}),
            'country': forms.TextInput(attrs={'class': 'form-control', 'value': 'Uganda'}),
            'occupation': forms.TextInput(attrs={'class': 'form-control'}),
            'employer': forms.TextInput(attrs={'class': 'form-control'}),
            'monthly_income': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'next_of_kin_name': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'next_of_kin_phone': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'next_of_kin_relationship': forms.TextInput(attrs={'class': 'form-control', 'required': True}),
            'next_of_kin_address': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'member_type': forms.Select(attrs={'class': 'form-select'}),
            'registration_fee_paid': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'photo': forms.FileInput(attrs={'class': 'form-control'}),
            'signature': forms.FileInput(attrs={'class': 'form-control'}),
        }
    
    def clean_national_id(self):
        national_id = self.cleaned_data.get('national_id')
        if Member.objects.filter(national_id=national_id).exists():
            raise forms.ValidationError('A member with this National ID already exists.')
        return national_id
    
    def clean_phone(self):
        phone = self.cleaned_data.get('phone')
        # Basic phone validation - can be enhanced
        if phone and not phone.replace('+', '').replace('-', '').replace(' ', '').isdigit():
            raise forms.ValidationError('Please enter a valid phone number.')
        return phone


class MemberUpdateForm(forms.ModelForm):
    """Form for updating member information"""
    
    class Meta:
        model = Member
        fields = [
            # Personal Information (exclude national_id as it shouldn't change)
            'first_name', 'middle_name', 'last_name', 'gender',
            'marital_status', 'phone', 'alternate_phone', 'email',
            
            # Address
            'address_line1', 'address_line2', 'city', 'district', 'village', 
            'postal_code', 'country',
            
            # Employment
            'occupation', 'employer', 'monthly_income',
            
            # Next of Kin
            'next_of_kin_name', 'next_of_kin_phone', 'next_of_kin_relationship',
            'next_of_kin_address',
            
            # Membership status (admin only)
            'membership_status', 'member_type',
            
            # Guarantor settings
            'can_guarantee_loans', 'maximum_guarantee_amount',
            
            # Documents
            'photo', 'signature',
            
            # Notes
            'notes',
        ]
        
        widgets = {
            'first_name': forms.TextInput(attrs={'class': 'form-control'}),
            'middle_name': forms.TextInput(attrs={'class': 'form-control'}),
            'last_name': forms.TextInput(attrs={'class': 'form-control'}),
            'gender': forms.Select(attrs={'class': 'form-select'}),
            'marital_status': forms.Select(attrs={'class': 'form-select'}),
            'phone': forms.TextInput(attrs={'class': 'form-control'}),
            'alternate_phone': forms.TextInput(attrs={'class': 'form-control'}),
            'email': forms.EmailInput(attrs={'class': 'form-control'}),
            'address_line1': forms.TextInput(attrs={'class': 'form-control'}),
            'address_line2': forms.TextInput(attrs={'class': 'form-control'}),
            'city': forms.TextInput(attrs={'class': 'form-control'}),
            'district': forms.TextInput(attrs={'class': 'form-control'}),
            'village': forms.TextInput(attrs={'class': 'form-control'}),
            'postal_code': forms.TextInput(attrs={'class': 'form-control'}),
            'country': forms.TextInput(attrs={'class': 'form-control'}),
            'occupation': forms.TextInput(attrs={'class': 'form-control'}),
            'employer': forms.TextInput(attrs={'class': 'form-control'}),
            'monthly_income': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'next_of_kin_name': forms.TextInput(attrs={'class': 'form-control'}),
            'next_of_kin_phone': forms.TextInput(attrs={'class': 'form-control'}),
            'next_of_kin_relationship': forms.TextInput(attrs={'class': 'form-control'}),
            'next_of_kin_address': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'membership_status': forms.Select(attrs={'class': 'form-select'}),
            'member_type': forms.Select(attrs={'class': 'form-select'}),
            'can_guarantee_loans': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'maximum_guarantee_amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01'}),
            'photo': forms.FileInput(attrs={'class': 'form-control'}),
            'signature': forms.FileInput(attrs={'class': 'form-control'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 4}),
        }


class SharePurchaseForm(forms.Form):
    """Form for purchasing shares"""
    number_of_shares = forms.IntegerField(
        min_value=1,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'placeholder': 'Number of shares'})
    )
    payment_method = forms.ChoiceField(
        choices=[
            ('cash', 'Cash'),
            ('bank_transfer', 'Bank Transfer'),
            ('mobile_money', 'Mobile Money'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    reference_number = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Transaction reference (optional)'})
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Additional notes (optional)'})
    )


class SavingsDepositForm(forms.Form):
    """Form for depositing savings"""
    amount = forms.DecimalField(
        max_digits=15,
        decimal_places=2,
        min_value=0.01,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': 'Amount to deposit'})
    )
    account_type = forms.ChoiceField(
        choices=[
            ('regular', 'Regular Savings'),
            ('fixed_deposit', 'Fixed Deposit'),
            ('target', 'Target Savings'),
            ('emergency', 'Emergency Fund'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    payment_method = forms.ChoiceField(
        choices=[
            ('cash', 'Cash'),
            ('bank_transfer', 'Bank Transfer'),
            ('mobile_money', 'Mobile Money'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    reference_number = forms.CharField(
        max_length=100,
        required=False,
        widget=forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Transaction reference (optional)'})
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Additional notes (optional)'})
    )


class SavingsWithdrawalForm(forms.Form):
    """Form for withdrawing savings"""
    amount = forms.DecimalField(
        max_digits=15,
        decimal_places=2,
        min_value=0.01,
        widget=forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': 'Amount to withdraw'})
    )
    account_type = forms.ChoiceField(
        choices=[
            ('regular', 'Regular Savings'),
            ('fixed_deposit', 'Fixed Deposit'),
            ('target', 'Target Savings'),
            ('emergency', 'Emergency Fund'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    payment_method = forms.ChoiceField(
        choices=[
            ('cash', 'Cash'),
            ('bank_transfer', 'Bank Transfer'),
            ('mobile_money', 'Mobile Money'),
        ],
        widget=forms.Select(attrs={'class': 'form-select'})
    )
    reason = forms.CharField(
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Reason for withdrawal'})
    )
    notes = forms.CharField(
        required=False,
        widget=forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Additional notes (optional)'})
    )
    
    def __init__(self, *args, member=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.member = member
    
    def clean_amount(self):
        amount = self.cleaned_data.get('amount')
        if self.member and amount > self.member.total_savings:
            raise forms.ValidationError(f'Withdrawal amount cannot exceed available savings (UGX {self.member.total_savings:,.0f})')
        return amount
