from django import forms
from django.forms import inlineformset_factory
from .models import Transaction, ShareTransaction, SavingsAccount
from members.models import Member
from loans.models import LoanProduct
# Legacy compatibility aliases
Invoice = Transaction
InvoiceLineItem = ShareTransaction
Payment = Transaction
InsuranceClaim = Transaction
PaymentPlan = Transaction
Patient = Member
Service = LoanProduct

class InvoiceForm(forms.ModelForm):
    class Meta:
        model = Invoice
        fields = ['member', 'transaction_type', 'amount', 'payment_method', 'reference_number', 'description', 'notes']
        widgets = {
            'member': forms.Select(attrs={'class': 'form-control'}),
            'transaction_type': forms.Select(attrs={'class': 'form-control'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '1000'}),
            'payment_method': forms.Select(attrs={'class': 'form-control'}),
            'reference_number': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.TextInput(attrs={'class': 'form-control'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['member'].queryset = Patient.objects.filter(is_active_member=True)

# Simplified SACCO forms - legacy complex invoice forms not needed

class ShareTransactionForm(forms.ModelForm):
    """Form for share purchase/sale"""
    class Meta:
        model = InvoiceLineItem  # ShareTransaction
        fields = ['member', 'transaction_type', 'number_of_shares', 'price_per_share', 'certificate_number']
        widgets = {
            'member': forms.Select(attrs={'class': 'form-control'}),
            'transaction_type': forms.Select(attrs={'class': 'form-control'}),
            'number_of_shares': forms.NumberInput(attrs={'class': 'form-control', 'min': 1}),
            'price_per_share': forms.NumberInput(attrs={'class': 'form-control', 'step': '1000'}),
            'certificate_number': forms.TextInput(attrs={'class': 'form-control'}),
        }

class PaymentForm(forms.ModelForm):
    """Simplified payment/transaction form"""
    class Meta:
        model = Payment
        fields = ['member', 'transaction_type', 'amount', 'payment_method', 'reference_number', 'description', 'notes']
        widgets = {
            'member': forms.Select(attrs={'class': 'form-control'}),
            'transaction_type': forms.Select(attrs={'class': 'form-control'}),
            'amount': forms.NumberInput(attrs={'class': 'form-control', 'step': '1000', 'min': 0}),
            'payment_method': forms.Select(attrs={'class': 'form-control'}),
            'reference_number': forms.TextInput(attrs={'class': 'form-control'}),
            'description': forms.TextInput(attrs={'class': 'form-control'}),
            'notes': forms.Textarea(attrs={'class': 'form-control', 'rows': 3}),
        }
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['member'].queryset = Patient.objects.filter(is_active_member=True)

# Legacy formsets not needed for SACCO
InvoiceLineItemFormSet = None

class SavingsAccountForm(forms.ModelForm):
    """SACCO Savings Account Form"""
    class Meta:
        model = SavingsAccount
        fields = ['member', 'account_type', 'account_number', 'interest_rate', 'minimum_balance']
        widgets = {
            'member': forms.Select(attrs={'class': 'form-control'}),
            'account_type': forms.Select(attrs={'class': 'form-control'}),
            'account_number': forms.TextInput(attrs={'class': 'form-control'}),
            'interest_rate': forms.NumberInput(attrs={'class': 'form-control', 'step': '0.1'}),
            'minimum_balance': forms.NumberInput(attrs={'class': 'form-control', 'step': '1000'}),
        }

class DummyForm(forms.Form):
    """Placeholder for removed forms"""
    pass

# Legacy aliases
InsuranceClaimForm = DummyForm
PaymentPlanForm = DummyForm


from django.forms import ModelForm
from .models import Dividend


class DividendForm(ModelForm):
    class Meta:
        model = Dividend
        fields = ['period_start', 'period_end', 'profit_source', 'calculation_method', 'ex_dividend_date', 'record_date', 'payment_date', 'description']
        widgets = {
            'period_start': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'period_end': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'profit_source': forms.Select(attrs={'class': 'form-control', 'id': 'id_profit_source'}),
            'calculation_method': forms.Select(attrs={'class': 'form-control'}),
            'ex_dividend_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'record_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'payment_date': forms.DateInput(attrs={'type': 'date', 'class': 'form-control'}),
            'description': forms.Textarea(attrs={'class': 'form-control', 'rows': 2}),
        }
