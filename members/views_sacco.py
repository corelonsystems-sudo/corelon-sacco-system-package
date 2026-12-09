"""
SACCO Member Management Views
Complete rewrite for SACCO operations
"""

from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Sum, Count
from django.http import JsonResponse
from django.utils import timezone
from decimal import Decimal

from .models import Member
from loans.models import Loan
from transactions.models import Transaction, ShareTransaction, SavingsAccount
from accounts.decorators import sacco_staff_required


@login_required
@sacco_staff_required
def dashboard(request):
    """SACCO Dashboard with key metrics"""
    context = {
        'total_members': Member.objects.filter(membership_status='active').count(),
        'total_members_all': Member.objects.count(),
        'total_shares': Member.objects.aggregate(Sum('share_value'))['share_value__sum'] or 0,
        'total_savings': Member.objects.aggregate(Sum('total_savings'))['total_savings__sum'] or 0,
        'active_loans': Loan.objects.filter(status='active').count(),
        'pending_loans': Loan.objects.filter(status='pending').count(),
        
        # Recent members
        'recent_members': Member.objects.filter(is_active_member=True).order_by('-registration_date')[:10],
        
        # Recent transactions
        'recent_transactions': Transaction.objects.filter(status='completed').order_by('-transaction_date')[:10],
        
        # Loan statistics
        'total_disbursed': Loan.objects.filter(status__in=['disbursed', 'active']).aggregate(Sum('approved_amount'))['approved_amount__sum'] or 0,
        'total_repaid': Transaction.objects.filter(transaction_type='loan_repayment', status='completed').aggregate(Sum('amount'))['amount__sum'] or 0,
    }
    
    return render(request, 'members/dashboard.html', context)


@login_required
@sacco_staff_required
def member_list(request):
    """List all SACCO members with search and filter"""
    members = Member.objects.all()
    
    # Search
    search_query = request.GET.get('search', '')
    if search_query:
        members = members.filter(
            Q(member_number__icontains=search_query) |
            Q(first_name__icontains=search_query) |
            Q(last_name__icontains=search_query) |
            Q(phone__icontains=search_query) |
            Q(national_id__icontains=search_query)
        )
    
    # Filter by membership status
    status = request.GET.get('status', '')
    if status:
        members = members.filter(membership_status=status)
    
    # Filter by member type
    member_type = request.GET.get('type', '')
    if member_type:
        members = members.filter(member_type=member_type)
    
    # Ordering
    members = members.order_by('-registration_date')
    
    # Pagination
    paginator = Paginator(members, 25)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'page_obj': page_obj,
        'search_query': search_query,
        'status_filter': status,
        'type_filter': member_type,
    }
    
    return render(request, 'members/member_list.html', context)


@login_required
@sacco_staff_required
def member_detail(request, member_number):
    """Member profile with financial details"""
    member = get_object_or_404(Member, member_number=member_number)
    
    # Get member's financial data
    loans = Loan.objects.filter(member=member).order_by('-application_date')
    transactions = Transaction.objects.filter(member=member).order_by('-transaction_date')[:20]
    share_transactions = ShareTransaction.objects.filter(member=member).order_by('-transaction_date')[:10]
    
    # Aggregate data
    total_borrowed = loans.filter(status__in=['disbursed', 'active', 'completed']).aggregate(Sum('approved_amount'))['approved_amount__sum'] or 0
    total_repaid = transactions.filter(transaction_type='loan_repayment', status='completed').aggregate(Sum('amount'))['amount__sum'] or 0
    outstanding_balance = total_borrowed - total_repaid
    
    context = {
        'member': member,
        'loans': loans,
        'transactions': transactions,
        'share_transactions': share_transactions,
        'total_borrowed': total_borrowed,
        'total_repaid': total_repaid,
        'outstanding_balance': outstanding_balance,
        'active_loans': loans.filter(status='active').count(),
        'loan_limit': member.get_loan_limit(),
        'is_loan_eligible': member.is_eligible_for_loan(),
    }
    
    return render(request, 'members/member_detail.html', context)


@login_required
@sacco_staff_required
def member_register(request):
    """Register a new SACCO member"""
    from .forms import MemberRegistrationForm
    
    if request.method == 'POST':
        form = MemberRegistrationForm(request.POST, request.FILES)
        if form.is_valid():
            member = form.save(commit=False)
            member.registered_by = request.user
            
            # Generate member number
            last_member = Member.objects.order_by('-id').first()
            if last_member and last_member.member_number:
                try:
                    last_num = int(last_member.member_number.split('-')[1])
                    member.member_number = f"MEM-{last_num + 1:06d}"
                except (ValueError, IndexError):
                    member.member_number = f"MEM-{Member.objects.count() + 1:06d}"
            else:
                member.member_number = "MEM-000001"
            
            member.save()
            
            messages.success(request, f'Member {member.get_full_name()} registered successfully with number {member.member_number}!')
            return redirect('members:member_detail', member_number=member.member_number)
    else:
        form = MemberRegistrationForm()
    
    return render(request, 'members/member_register.html', {'form': form})


@login_required
@sacco_staff_required  
def member_update(request, member_number):
    """Update member information"""
    from .forms import MemberUpdateForm
    
    member = get_object_or_404(Member, member_number=member_number)
    
    if request.method == 'POST':
        form = MemberUpdateForm(request.POST, request.FILES, instance=member)
        if form.is_valid():
            form.save()
            messages.success(request, f'Member {member.get_full_name()} updated successfully!')
            return redirect('members:member_detail', member_number=member.member_number)
    else:
        form = MemberUpdateForm(instance=member)
    
    return render(request, 'members/member_update.html', {'form': form, 'member': member})


@login_required
@sacco_staff_required
def member_details_print(request, member_number):
    """Print member details"""
    member = get_object_or_404(Member, member_number=member_number)
    
    loans = Loan.objects.filter(member=member).order_by('-application_date')
    transactions = Transaction.objects.filter(member=member).order_by('-transaction_date')[:50]
    
    context = {
        'member': member,
        'loans': loans,
        'transactions': transactions,
        'print_date': timezone.now(),
    }
    
    return render(request, 'members/member_print.html', context)


# Legacy compatibility views - redirect to new names
def patient_list(request):
    """Legacy: redirect to member_list"""
    return member_list(request)


def patient_detail(request, patient_id):
    """Legacy: redirect to member_detail"""
    return member_detail(request, patient_id)


def patient_register(request):
    """Legacy: redirect to member_register"""
    return member_register(request)


# Class-based view for updating
from django.views.generic import UpdateView
from django.urls import reverse_lazy

class MemberUpdateView(UpdateView):
    model = Member
    fields = ['first_name', 'middle_name', 'last_name', 'phone', 'alternate_phone', 'email', 
              'address_line1', 'address_line2', 'city', 'district', 'occupation', 'employer', 
              'monthly_income', 'next_of_kin_name', 'next_of_kin_phone']
    template_name = 'members/member_update.html'
    
    def get_success_url(self):
        return reverse_lazy('members:member_detail', kwargs={'member_number': self.object.member_number})
    
    def form_valid(self, form):
        messages.success(self.request, 'Member information updated successfully!')
        return super().form_valid(form)
