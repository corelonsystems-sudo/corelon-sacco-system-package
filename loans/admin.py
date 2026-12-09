from django.contrib import admin
from .models import LoanProduct, Loan, LoanGuarantor, LoanRepayment

@admin.register(LoanProduct)
class LoanProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'category', 'interest_rate', 'minimum_amount', 'maximum_amount', 'is_active')
    list_filter = ('category', 'is_active', 'requires_guarantors', 'requires_collateral')
    search_fields = ('name', 'description')
    
    fieldsets = (
        ('Product Information', {
            'fields': ('name', 'category', 'description', 'is_active')
        }),
        ('Interest & Fees', {
            'fields': ('interest_rate', 'interest_calculation_method', 'processing_fee_percentage', 'insurance_fee_percentage')
        }),
        ('Loan Limits', {
            'fields': ('minimum_amount', 'maximum_amount', 'minimum_period_months', 'maximum_period_months')
        }),
        ('Requirements', {
            'fields': ('minimum_shares_required', 'minimum_savings_required', 'requires_guarantors', 'number_of_guarantors', 'requires_collateral')
        }),
    )

@admin.register(Loan)
class LoanAdmin(admin.ModelAdmin):
    list_display = ('loan_number', 'member', 'loan_product', 'requested_amount', 'approved_amount', 'status', 'application_date')
    list_filter = ('status', 'loan_product__category', 'application_date', 'disbursement_date')
    search_fields = ('loan_number', 'member__first_name', 'member__last_name', 'member__member_number')
    date_hierarchy = 'application_date'
    readonly_fields = ('application_date', 'created_at', 'updated_at')
    
    fieldsets = (
        ('Loan Information', {
            'fields': ('loan_number', 'member', 'loan_product', 'status')
        }),
        ('Loan Details', {
            'fields': ('requested_amount', 'approved_amount', 'repayment_period_months', 'interest_rate', 'monthly_installment')
        }),
        ('Fees & Totals', {
            'fields': ('processing_fee', 'insurance_fee', 'total_payable', 'total_paid', 'outstanding_balance')
        }),
        ('Purpose & Collateral', {
            'fields': ('purpose', 'collateral_description', 'collateral_value')
        }),
        ('Dates', {
            'fields': ('application_date', 'approval_date', 'disbursement_date', 'expected_completion_date', 'actual_completion_date')
        }),
        ('Processing', {
            'fields': ('processed_by', 'approved_by', 'disbursed_by', 'notes', 'rejection_reason')
        }),
    )

@admin.register(LoanGuarantor)
class LoanGuarantorAdmin(admin.ModelAdmin):
    list_display = ('loan', 'guarantor', 'guaranteed_amount', 'status', 'accepted_date')
    list_filter = ('status', 'accepted_date')
    search_fields = ('loan__loan_number', 'guarantor__first_name', 'guarantor__last_name', 'guarantor__member_number')

@admin.register(LoanRepayment)
class LoanRepaymentAdmin(admin.ModelAdmin):
    list_display = ('loan', 'payment_date', 'amount', 'payment_method', 'reference_number', 'recorded_by')
    list_filter = ('payment_method', 'payment_date')
    search_fields = ('loan__loan_number', 'reference_number', 'loan__member__first_name', 'loan__member__last_name')
    date_hierarchy = 'payment_date'

# =============================================================================
# LEGACY CLINIC ADMIN - ALL COMMENTED OUT FOR SACCO CONVERSION
# =============================================================================
# Old appointment reminder admin code removed for SACCO loan system
