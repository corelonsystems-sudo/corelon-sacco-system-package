from django.contrib import admin
from .models import Member, Guarantor

@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ('member_number', 'account_number', 'first_name', 'last_name', 'member_type', 'membership_status', 'total_shares', 'total_savings', 'registration_date')
    list_filter = ('member_type', 'membership_status', 'gender', 'registration_date', 'is_active_member')
    search_fields = ('member_number', 'account_number', 'first_name', 'last_name', 'phone', 'email', 'national_id')
    readonly_fields = ('created_at', 'last_updated')
    date_hierarchy = 'registration_date'
    
    fieldsets = (
        ('Member Information', {
            'fields': ('member_number', 'account_number', 'member_type', 'membership_status', 'registration_date', 'registration_fee_paid', 'is_active_member')
        }),
        ('Personal Information', {
            'fields': ('first_name', 'middle_name', 'last_name', 'date_of_birth', 'gender', 'marital_status', 'national_id', 'phone', 'alternate_phone', 'email')
        }),
        ('Employment', {
            'fields': ('occupation', 'employer', 'monthly_income')
        }),
        ('Address', {
            'fields': ('address_line1', 'address_line2', 'city', 'district', 'village', 'postal_code', 'country')
        }),
        ('Next of Kin', {
            'fields': ('next_of_kin_name', 'next_of_kin_phone', 'next_of_kin_relationship', 'next_of_kin_address')
        }),
        ('SACCO Finances', {
            'fields': ('total_shares', 'share_value', 'total_savings', 'can_guarantee_loans', 'maximum_guarantee_amount')
        }),
        ('Documents', {
            'fields': ('passport_photo', 'signature', 'national_id_document', 'certificate_of_incorporation', 'proof_of_residence', 'other_document_1', 'other_document_2')
        }),
        ('System Information', {
            'fields': ('registered_by', 'created_at', 'last_updated', 'notes')
        }),
    )
    
    actions = ['activate_members', 'suspend_members']
    
    def activate_members(self, request, queryset):
        updated = queryset.update(membership_status='active')
        self.message_user(request, f'{updated} member(s) successfully activated.')
    activate_members.short_description = 'Activate selected members'
    
    def suspend_members(self, request, queryset):
        updated = queryset.update(membership_status='suspended')
        self.message_user(request, f'{updated} member(s) successfully suspended.')
    suspend_members.short_description = 'Suspend selected members'


@admin.register(Guarantor)
class GuarantorAdmin(admin.ModelAdmin):
    list_display = ('get_full_name', 'national_id', 'phone', 'occupation', 'maximum_guarantee_amount', 'current_guarantees_total', 'is_active', 'created_at')
    list_filter = ('is_active', 'gender', 'created_at')
    search_fields = ('first_name', 'last_name', 'national_id', 'phone', 'email')
    readonly_fields = ('created_at', 'last_updated', 'current_guarantees_total')
    date_hierarchy = 'created_at'
    
    fieldsets = (
        ('Personal Information', {
            'fields': ('first_name', 'middle_name', 'last_name', 'date_of_birth', 'gender', 'national_id')
        }),
        ('Contact Information', {
            'fields': ('phone', 'alternate_phone', 'email')
        }),
        ('Employment', {
            'fields': ('occupation', 'employer', 'monthly_income')
        }),
        ('Address', {
            'fields': ('address_line1', 'address_line2', 'city', 'district', 'country')
        }),
        ('Relationship & Capacity', {
            'fields': ('relationship_to_member', 'maximum_guarantee_amount', 'current_guarantees_total')
        }),
        ('Documents', {
            'fields': ('passport_photo', 'signature', 'national_id_document', 'proof_of_income', 'proof_of_residence', 'other_document')
        }),
        ('System Information', {
            'fields': ('is_active', 'registered_by', 'created_at', 'last_updated', 'notes')
        }),
    )
    
    actions = ['activate_guarantors', 'deactivate_guarantors']
    
    def activate_guarantors(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f'{updated} guarantor(s) successfully activated.')
    activate_guarantors.short_description = 'Activate selected guarantors'
    
    def deactivate_guarantors(self, request, queryset):
        updated = queryset.update(is_active=False)
        self.message_user(request, f'{updated} guarantor(s) successfully deactivated.')
    deactivate_guarantors.short_description = 'Deactivate selected guarantors'


from .models import MemberRequest, MemberNotification


@admin.register(MemberRequest)
class MemberRequestAdmin(admin.ModelAdmin):
    list_display = ('member', 'request_type', 'status', 'amount', 'created_at', 'reviewed_by')
    list_filter = ('request_type', 'status')
    search_fields = ('member__first_name', 'member__last_name', 'member__member_number', 'reference')


@admin.register(MemberNotification)
class MemberNotificationAdmin(admin.ModelAdmin):
    list_display = ('member', 'title', 'is_read', 'created_at')
    list_filter = ('is_read',)
    search_fields = ('member__member_number', 'title')
