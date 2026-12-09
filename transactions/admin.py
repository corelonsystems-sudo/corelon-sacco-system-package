from django.contrib import admin
from .models import Transaction, ShareTransaction, SavingsAccount
from .models import Dividend, DividendPayout

@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    list_display = ('transaction_number', 'member', 'transaction_type', 'amount', 'status', 'transaction_date', 'processed_by')
    list_filter = ('transaction_type', 'status', 'payment_method', 'transaction_date')
    search_fields = ('transaction_number', 'member__first_name', 'member__last_name', 'member__member_number', 'reference_number')
    readonly_fields = ('created_at', 'updated_at')
    date_hierarchy = 'transaction_date'
    
    fieldsets = (
        ('Transaction Information', {
            'fields': ('transaction_number', 'member', 'transaction_type', 'status')
        }),
        ('Payment Details', {
            'fields': ('amount', 'payment_method', 'reference_number', 'transaction_date')
        }),
        ('Related Records', {
            'fields': ('related_loan',)
        }),
        ('Description', {
            'fields': ('description', 'notes')
        }),
        ('Balance Tracking', {
            'fields': ('balance_before', 'balance_after')
        }),
        ('Processing', {
            'fields': ('processed_by', 'approved_by')
        }),
    )

@admin.register(ShareTransaction)
class ShareTransactionAdmin(admin.ModelAdmin):
    list_display = ('member', 'transaction_type', 'number_of_shares', 'total_amount', 'transaction_date', 'certificate_number')
    list_filter = ('transaction_type', 'transaction_date')
    search_fields = ('member__first_name', 'member__last_name', 'member__member_number', 'certificate_number')
    readonly_fields = ('created_at',)
    date_hierarchy = 'transaction_date'

@admin.register(SavingsAccount)
class SavingsAccountAdmin(admin.ModelAdmin):
    list_display = ('account_number', 'member', 'account_type', 'current_balance', 'interest_rate', 'status', 'opening_date')
    list_filter = ('account_type', 'status', 'opening_date')
    search_fields = ('account_number', 'member__first_name', 'member__last_name', 'member__member_number')
    readonly_fields = ('created_at', 'updated_at')
    
    fieldsets = (
        ('Account Information', {
            'fields': ('account_number', 'member', 'account_type', 'status')
        }),
        ('Balance', {
            'fields': ('current_balance', 'available_balance', 'minimum_balance')
        }),
        ('Interest', {
            'fields': ('interest_rate', 'total_interest_earned', 'last_interest_date')
        }),
        ('Dates', {
            'fields': ('opening_date', 'maturity_date', 'closing_date')
        }),
        ('System', {
            'fields': ('created_by', 'created_at', 'updated_at')
        }),
    )
admin.site.register(Dividend)
admin.site.register(DividendPayout)
