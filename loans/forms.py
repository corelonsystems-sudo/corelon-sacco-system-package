from django import forms
from .models import Loan, LoanProduct, LoanGuarantor, LoanRepayment
from members.models import Member
# Legacy compatibility aliases
Appointment = Loan
Service = LoanProduct
TreatmentSession = LoanGuarantor
NutritionConsultation = LoanRepayment
Patient = Member
from django.contrib.auth import get_user_model

User = get_user_model()

class AppointmentForm(forms.ModelForm):
    class Meta:
        model = Appointment
        fields = ['member', 'loan_product', 'requested_amount', 'repayment_period_months', 'purpose', 'notes']
        widgets = {
            'member': forms.Select(attrs={'class': 'form-control'}),
            'loan_product': forms.Select(attrs={'class': 'form-control'}),
            'requested_amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '1000'}),
            'repayment_period_months': forms.NumberInput(attrs={'class': 'form-control', 'min': '1'}),
            'purpose': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Filter to show only loan officers and managers
        self.fields['member'].queryset = Patient.objects.filter(is_active_member=True)
        self.fields['loan_product'].queryset = Service.objects.filter(is_active=True)

class LoanProductForm(forms.ModelForm):
    """Loan Product Management Form"""
    class Meta:
        model = LoanProduct
        fields = [
            'name', 'category', 'description', 'is_active',
            'interest_rate', 'interest_calculation_method',
            'processing_fee_percentage', 'insurance_fee_percentage',
            'minimum_amount', 'maximum_amount',
            'minimum_period_months', 'maximum_period_months',
            'minimum_shares_required', 'minimum_savings_required',
            'requires_guarantors', 'number_of_guarantors',
            'requires_collateral'
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'e.g., Emergency Loan'}),
            'category': forms.Select(attrs={'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 3, 'placeholder': 'Product description'}),
            'is_active': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            
            'interest_rate': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': '2.5'}),
            'interest_calculation_method': forms.Select(attrs={'class': 'form-control'}),
            'processing_fee_percentage': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': '0.5'}),
            'insurance_fee_percentage': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.01', 'placeholder': '0.25'}),
            
            'minimum_amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '1000', 'placeholder': '100000'}),
            'maximum_amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '1000', 'placeholder': '1000000'}),
            'minimum_period_months': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'placeholder': '1'}),
            'maximum_period_months': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'placeholder': '60'}),
            
            'minimum_shares_required': forms.NumberInput(attrs={'class': 'form-control', 'min': '0', 'placeholder': '10'}),
            'minimum_savings_required': forms.NumberInput(attrs={'class': 'form-control', 'step': '1000', 'placeholder': '50000'}),
            'requires_guarantors': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'number_of_guarantors': forms.NumberInput(attrs={'class': 'form-control', 'min': '1', 'placeholder': '2'}),
            'requires_collateral': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }

class TreatmentSessionForm(forms.ModelForm):
    """Loan Guarantor Form"""
    class Meta:
        model = TreatmentSession
        fields = ['guarantor', 'guaranteed_amount', 'guarantor_relationship', 'notes']
        widgets = {
            'guarantor': forms.Select(attrs={'class': 'form-control'}),
            'guaranteed_amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '1000'}),
            'guarantor_relationship': forms.TextInput(attrs={'class': 'form-control'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }

class NutritionConsultationForm(forms.ModelForm):
    """Loan Repayment Form"""
    class Meta:
        model = NutritionConsultation
        fields = ['payment_date', 'amount', 'payment_method', 'reference_number', 'notes']
        widgets = {
            'payment_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '1000'}),
            'payment_method': forms.Select(attrs={'class': 'form-control'}),
            'reference_number': forms.TextInput(attrs={'class': 'form-control'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
