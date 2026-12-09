from django.shortcuts import render
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import get_user_model
from django.db import models
from members.models import Member
from loans.models import Loan
from transactions.models import Transaction

User = get_user_model()

@staff_member_required
def admin_dashboard(request):
    """Custom admin dashboard with SACCO statistics"""
    
    # Get SACCO statistics
    total_members = Member.objects.count()
    active_members = Member.objects.filter(membership_status='active').count()
    total_loans = Loan.objects.count()
    active_loans = Loan.objects.filter(status__in=['approved', 'disbursed', 'active']).count()
    total_transactions = Transaction.objects.count()
    total_staff = User.objects.filter(is_staff=True).count()
    
    # Calculate totals
    total_shares = Member.objects.aggregate(total=models.Sum('share_value'))['total'] or 0
    total_savings = Member.objects.aggregate(total=models.Sum('total_savings'))['total'] or 0
    
    context = {
        'title': 'SACCO Dashboard',
        'total_members': total_members,
        'active_members': active_members,
        'total_loans': total_loans,
        'active_loans': active_loans,
        'total_transactions': total_transactions,
        'total_staff': total_staff,
        'total_shares': total_shares,
        'total_savings': total_savings,
    }
    
    return render(request, 'admin/index.html', context)
