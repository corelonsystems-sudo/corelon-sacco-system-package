from django.shortcuts import render, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Sum, Avg, Q
from django.utils import timezone
from django.http import JsonResponse, HttpResponse
from django.views.decorators.http import require_http_methods
from django.core.cache import cache
from datetime import date, timedelta, datetime
from decimal import Decimal
import json
import time
from members.models import Member
from loans.models import Loan, LoanProduct
from transactions.models import Transaction, ShareTransaction
from accounts.models import User
from .models import ReportAuditLog, ReportExport, ReportConfiguration
from .utils import ReportAuditMixin, create_report_export, get_report_performance_metrics

# Legacy compatibility aliases
Patient = Member
Appointment = Loan
Service = LoanProduct
Invoice = Transaction
Payment = Transaction
InvoiceLineItem = ShareTransaction

class ReportsView(ReportAuditMixin):
    """Base class for report views with audit logging"""
    pass

@login_required
def reports_dashboard(request):
    """Enhanced reports dashboard with audit logging"""
    start_time = time.time()
    audit_mixin = ReportAuditMixin()
    # Date range for reports (default to current month)
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    
    if not start_date:
        start_date = date.today().replace(day=1)
    else:
        start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
    
    if not end_date:
        end_date = date.today()
    else:
        end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
    
    # Patient statistics
    total_patients = Patient.objects.filter(is_active=True).count()
    new_patients = Patient.objects.filter(
        registration_date__range=[start_date, end_date]
    ).count()
    
    # Appointment statistics
    total_appointments = Appointment.objects.filter(
        appointment_date__range=[start_date, end_date]
    ).count()
    
    completed_appointments = Appointment.objects.filter(
        appointment_date__range=[start_date, end_date],
        status='completed'
    ).count()
    
    # Revenue statistics
    total_revenue = Payment.objects.filter(
        payment_date__date__range=[start_date, end_date],
        status='completed'
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    # Outstanding balance - calculate from unpaid/partially paid invoices
    unpaid_invoices = Invoice.objects.filter(
        status__in=['sent', 'overdue']
    )
    outstanding_balance = 0
    for invoice in unpaid_invoices:
        outstanding_balance += invoice.get_balance_due()
    
    # Service popularity
    popular_services = Service.objects.annotate(
        appointment_count=Count('appointment')
    ).order_by('-appointment_count')[:5]
    
    service_labels = []
    service_data = []
    for service in popular_services:
        service_labels.append(service.name)
        service_data.append(service.appointment_count)
    
    # Chart data for dashboard - 7 day revenue trend
    revenue_labels = []
    revenue_data = []
    for i in range(7):
        day = end_date - timedelta(days=i)
        revenue = Payment.objects.filter(
            payment_date__date=day,
            status='completed'
        ).aggregate(Sum('amount'))['amount__sum'] or 0
        revenue_labels.insert(0, day.strftime('%m/%d'))
        revenue_data.insert(0, float(revenue))
    
    # Patient demographics
    gender_data = Patient.objects.values('gender').annotate(count=Count('id'))
    gender_labels = []
    gender_counts = []
    for item in gender_data:
        gender_labels.append(item['gender'])
        gender_counts.append(item['count'])
    
    # Department statistics
    from members.models import Assessment
    physio_count = Assessment.objects.filter(
        department='physiotherapy',
        assessment_date__range=[start_date, end_date]
    ).count()
    
    nutrition_count = Assessment.objects.filter(
        department='nutrition',
        assessment_date__range=[start_date, end_date]
    ).count()
    
    general_count = Assessment.objects.filter(
        department='general',
        assessment_date__range=[start_date, end_date]
    ).count()
    
    # Appointment status breakdown
    scheduled_appointments = Appointment.objects.filter(
        appointment_date__range=[start_date, end_date],
        status='scheduled'
    ).count()
    
    cancelled_appointments = Appointment.objects.filter(
        appointment_date__range=[start_date, end_date],
        status='cancelled'
    ).count()
    
    no_show_appointments = Appointment.objects.filter(
        appointment_date__range=[start_date, end_date],
        status='no_show'
    ).count()
    
    # Calculate execution time and log activity
    execution_time = time.time() - start_time
    audit_mixin.log_report_activity(
        request=request,
        report_type='dashboard',
        report_name='Reports Dashboard',
        action='viewed',
        execution_time=execution_time,
        record_count=total_patients + total_appointments,
        parameters={
            'start_date': start_date.isoformat(),
            'end_date': end_date.isoformat()
        }
    )
    
    # Get recent audit activities for dashboard
    recent_activities = ReportAuditLog.objects.filter(
        user=request.user
    ).order_by('-timestamp')[:10]
    
    # Get performance metrics
    performance_metrics = get_report_performance_metrics()
    
    context = {
        'start_date': start_date,
        'end_date': end_date,
        'total_patients': total_patients,
        'new_patients': new_patients,
        'total_appointments': total_appointments,
        'completed_appointments': completed_appointments,
        'scheduled_appointments': scheduled_appointments,
        'cancelled_appointments': cancelled_appointments,
        'no_show_appointments': no_show_appointments,
        'total_revenue': total_revenue,
        'outstanding_balance': outstanding_balance,
        'popular_services': popular_services,
        'service_labels': json.dumps(service_labels),
        'service_data': json.dumps(service_data),
        'revenue_labels': json.dumps(revenue_labels),
        'revenue_data': json.dumps(revenue_data),
        'gender_labels': json.dumps(gender_labels),
        'gender_data': json.dumps(gender_counts),
        'physio_count': physio_count,
        'nutrition_count': nutrition_count,
        'general_count': general_count,
        'satisfaction_score': 0,  # Calculate from real data if needed
        'recent_activities': recent_activities,
        'performance_metrics': performance_metrics,
        'execution_time': round(execution_time, 2),
    }
    return render(request, 'reports/dashboard.html', context)

@login_required
def patient_reports(request):
    # Get filter parameters
    date_range = request.GET.get('date_range', 'last_30_days')
    age_group = request.GET.get('age_group', '')
    gender = request.GET.get('gender', '')
    
    # Calculate date range
    end_date = date.today()
    if date_range == 'last_30_days':
        start_date = end_date - timedelta(days=30)
    elif date_range == 'last_3_months':
        start_date = end_date - timedelta(days=90)
    elif date_range == 'last_6_months':
        start_date = end_date - timedelta(days=180)
    elif date_range == 'last_year':
        start_date = end_date - timedelta(days=365)
    else:
        start_date = end_date - timedelta(days=30)
    
    # Base patient queryset
    patients = Patient.objects.filter(is_active=True)
    
    # Apply filters
    if gender:
        patients = patients.filter(gender=gender)
    
    # Patient statistics
    total_patients = patients.count()
    new_patients = patients.filter(
        registration_date__range=[start_date, end_date]
    ).count()
    active_patients = patients.filter(
        last_visit__gte=start_date
    ).count() if hasattr(Patient, 'last_visit') else total_patients
    
    # Calculate average age
    ages = []
    for p in members:
        try:
            age = p.get_age()
            if age and isinstance(age, (int, float)):
                ages.append(int(age))
        except (ValueError, TypeError, AttributeError):
            continue
    
    average_age = sum(ages) / len(ages) if ages else 0
    
    # Age distribution
    age_labels = ['0-18', '19-35', '36-55', '56+']
    age_data = [0, 0, 0, 0]
    for patient in members:
        try:
            age = patient.get_age()
            if age and isinstance(age, (int, float)):
                age = int(age)
                if age <= 18:
                    age_data[0] += 1
                elif age <= 35:
                    age_data[1] += 1
                elif age <= 55:
                    age_data[2] += 1
                else:
                    age_data[3] += 1
        except (ValueError, TypeError, AttributeError):
            continue
    
    # Gender distribution
    gender_stats = patients.values('gender').annotate(count=Count('id'))
    gender_labels = []
    gender_data = []
    for item in gender_stats:
        gender_labels.append(item['gender'])
        gender_data.append(item['count'])
    
    # Registration trend (last 6 months)
    trend_labels = []
    trend_data = []
    for i in range(6):
        month_start = (end_date.replace(day=1) - timedelta(days=i*30)).replace(day=1)
        month_end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        
        registrations = Patient.objects.filter(
            registration_date__range=[month_start, month_end]
        ).count()
        
        trend_labels.insert(0, month_start.strftime('%b %Y'))
        trend_data.insert(0, registrations)
    
    # Common conditions - get from actual patient data
    common_conditions = []
    
    # Insurance data - get from actual patient records
    insurance_stats = patients.values('insurance_provider').annotate(count=Count('id')).order_by('-count')[:5]
    insurance_labels = []
    insurance_data = []
    for item in insurance_stats:
        if item['insurance_provider']:
            insurance_labels.append(item['insurance_provider'])
            insurance_data.append(item['count'])
    
    # Department Statistics - Get ALL patients by department (all-time)
    from members.models import Assessment
    
    # Get unique patients per department (all-time, not filtered by date)
    physio_patients = patients.filter(
        assessments__department='physiotherapy'
    ).distinct().count()
    
    nutrition_patients = patients.filter(
        assessments__department='nutrition'
    ).distinct().count()
    
    general_patients = patients.filter(
        assessments__department='general'
    ).distinct().count()
    
    # If no assessments exist, try counting from appointments
    if physio_patients == 0 and nutrition_patients == 0 and general_patients == 0:
        from loans.models import Appointment
        
        # Try to get department info from appointments via service
        physio_patients = patients.filter(
            appointment__service__category__icontains='physiotherapy'
        ).distinct().count()
        
        nutrition_patients = patients.filter(
            appointment__service__category__icontains='nutrition'
        ).distinct().count()
        
        general_patients = patients.filter(
            appointment__service__category__icontains='general'
        ).distinct().count()
    
    # Department distribution for chart
    dept_labels = ['Physiotherapy', 'Nutrition', 'General Medicine']
    dept_data = [physio_patients, nutrition_patients, general_patients]
    
    # Provider Statistics - Get patients by provider from assessments
    provider_stats = Assessment.objects.filter(
        assessment_date__range=[start_date, end_date]
    ).values(
        'assessed_by__first_name', 
        'assessed_by__last_name',
        'department'
    ).annotate(
        patient_count=Count('patient', distinct=True),
        assessment_count=Count('id')
    ).order_by('-patient_count')
    
    # Format provider stats for display
    provider_data = []
    for stat in provider_stats:
        if stat['assessed_by__first_name']:
            provider_data.append({
                'name': f"{stat['assessed_by__first_name']} {stat['assessed_by__last_name']}",
                'department': stat['department'].title() if stat['department'] else 'N/A',
                'patient_count': stat['patient_count'],
                'assessment_count': stat['assessment_count']
            })
    
    # Patients with no assessments by department
    members_no_general = patients.exclude(
        assessments__department='general'
    ).distinct()[:50]
    
    members_no_physio = patients.exclude(
        assessments__department='physiotherapy'
    ).distinct()[:50]
    
    members_no_nutrition = patients.exclude(
        assessments__department='nutrition'
    ).distinct()[:50]
    
    context = {
        'date_range': date_range,
        'age_group': age_group,
        'gender': gender,
        'total_patients': total_patients,
        'new_patients': new_patients,
        'active_patients': active_patients,
        'average_age': round(average_age, 1),
        'members': patients[:50],  # Limit for display
        'age_labels': json.dumps(age_labels),
        'age_data': json.dumps(age_data),
        'gender_labels': json.dumps(gender_labels),
        'gender_data': json.dumps(gender_data),
        'trend_labels': json.dumps(trend_labels),
        'trend_data': json.dumps(trend_data),
        'common_conditions': common_conditions,
        'insurance_labels': json.dumps(insurance_labels),
        'insurance_data': json.dumps(insurance_data),
        'retention_1_month': 0,  # Calculate from real data if needed
        'retention_3_months': 0,  # Calculate from real data if needed
        'retention_6_months': 0,  # Calculate from real data if needed
        'retention_1_year': 0,  # Calculate from real data if needed
        # Department statistics
        'physio_patients': physio_patients,
        'nutrition_patients': nutrition_patients,
        'general_patients': general_patients,
        'dept_labels': json.dumps(dept_labels),
        'dept_data': json.dumps(dept_data),
        # Provider statistics
        'provider_data': provider_data,
        # Patients with no assessments
        'members_no_general': members_no_general,
        'members_no_physio': members_no_physio,
        'members_no_nutrition': members_no_nutrition,
    }
    return render(request, 'reports/patient_reports.html', context)

@login_required
def financial_reports(request):
    # Get filter parameters
    period = request.GET.get('period', 'this_month')
    service_type = request.GET.get('service_type', '')
    
    # Calculate date range based on period
    end_date = date.today()
    if period == 'this_month':
        start_date = end_date.replace(day=1)
    elif period == 'last_month':
        start_date = (end_date.replace(day=1) - timedelta(days=1)).replace(day=1)
        end_date = end_date.replace(day=1) - timedelta(days=1)
    elif period == 'this_quarter':
        quarter = (end_date.month - 1) // 3 + 1
        start_date = date(end_date.year, (quarter - 1) * 3 + 1, 1)
    elif period == 'this_year':
        start_date = date(end_date.year, 1, 1)
    else:
        start_date = end_date.replace(day=1)
    
    # Financial metrics
    total_revenue = Payment.objects.filter(
        payment_date__date__range=[start_date, end_date],
        status='completed'
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    outstanding_amount = Invoice.objects.filter(
        status__in=['sent', 'overdue']
    ).aggregate(Sum('total_amount'))['total_amount__sum'] or 0
    
    payments_received = Payment.objects.filter(
        payment_date__date__range=[start_date, end_date],
        status='completed'
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    total_invoices = Invoice.objects.filter(
        created_at__date__range=[start_date, end_date]
    ).count()
    
    # Calculate collection rate
    collection_rate = (float(payments_received) / float(total_revenue) * 100) if total_revenue > 0 else 0
    
    # Average invoice value
    avg_invoice_value = Invoice.objects.filter(
        created_at__date__range=[start_date, end_date]
    ).aggregate(Avg('total_amount'))['total_amount__avg'] or 0
    
    # Revenue trend (last 7 days)
    revenue_trend_labels = []
    revenue_trend_data = []
    for i in range(7):
        day = end_date - timedelta(days=i)
        revenue = Payment.objects.filter(
            payment_date__date=day,
            status='completed'
        ).aggregate(Sum('amount'))['amount__sum'] or 0
        revenue_trend_labels.insert(0, day.strftime('%m/%d'))
        revenue_trend_data.insert(0, float(revenue))
    
    # Payment methods
    payment_methods = Payment.objects.filter(
        payment_date__date__range=[start_date, end_date],
        status='completed'
    ).values('payment_method').annotate(total=Sum('amount'))
    
    payment_method_labels = []
    payment_method_data = []
    for item in payment_methods:
        payment_method_labels.append(item['payment_method'])
        payment_method_data.append(float(item['total']))
    
    # Service revenue by category
    service_revenue = InvoiceLineItem.objects.filter(
        invoice__created_at__date__range=[start_date, end_date],
        invoice__status__in=['sent', 'paid']
    ).values('service__category').annotate(
        total_revenue=Sum('total_amount')
    ).order_by('-total_revenue')
    
    service_labels = []
    service_revenue_data = []
    for item in service_revenue:
        category_display = dict(Service.SERVICE_CATEGORIES).get(item['service__category'], item['service__category'])
        service_labels.append(category_display)
        service_revenue_data.append(float(item['total_revenue']))
    
    # Monthly revenue comparison (current vs previous year)
    monthly_labels = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
    current_year_data = []
    previous_year_data = []
    
    current_year = date.today().year
    previous_year = current_year - 1
    
    for month in range(1, 13):
        # Current year monthly revenue
        current_month_revenue = Payment.objects.filter(
            payment_date__year=current_year,
            payment_date__month=month,
            status='completed'
        ).aggregate(Sum('amount'))['amount__sum'] or 0
        current_year_data.append(float(current_month_revenue))
        
        # Previous year monthly revenue
        previous_month_revenue = Payment.objects.filter(
            payment_date__year=previous_year,
            payment_date__month=month,
            status='completed'
        ).aggregate(Sum('amount'))['amount__sum'] or 0
        previous_year_data.append(float(previous_month_revenue))
    
    # Calculate period comparisons with real data
    # Calculate previous period dates
    if period == 'this_month':
        prev_start = (start_date.replace(day=1) - timedelta(days=1)).replace(day=1)
        prev_end = start_date - timedelta(days=1)
    elif period == 'last_month':
        prev_start = (start_date.replace(day=1) - timedelta(days=1)).replace(day=1)
        prev_end = start_date - timedelta(days=1)
    else:
        # For other periods, calculate equivalent previous period
        period_days = (end_date - start_date).days
        prev_end = start_date - timedelta(days=1)
        prev_start = prev_end - timedelta(days=period_days)
    
    previous_revenue = Payment.objects.filter(
        payment_date__date__range=[prev_start, prev_end],
        status='completed'
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    revenue_change = total_revenue - previous_revenue
    revenue_change_percent = (revenue_change / previous_revenue * 100) if previous_revenue > 0 else 0
    
    # Top performing services
    top_services_data = InvoiceLineItem.objects.filter(
        invoice__created_at__date__range=[start_date, end_date],
        invoice__status__in=['sent', 'paid']
    ).values('service__name').annotate(
        total_revenue=Sum('total_amount'),
        service_count=Count('id')
    ).order_by('-total_revenue')[:5]
    
    top_services = []
    for item in top_services_data:
        top_services.append({
            'name': item['service__name'] or 'Unknown Service',
            'total_revenue': float(item['total_revenue'] or 0),
            'appointment_count': item['service_count']
        })
    
    # Outstanding invoices by age - calculate real aging data
    from django.utils import timezone
    today = timezone.now().date()
    
    outstanding_0_30 = Invoice.objects.filter(
        status__in=['sent', 'overdue'],
        due_date__gte=today - timedelta(days=30)
    ).aggregate(Sum('total_amount'))['total_amount__sum'] or 0
    
    outstanding_31_60 = Invoice.objects.filter(
        status__in=['sent', 'overdue'],
        due_date__range=[today - timedelta(days=60), today - timedelta(days=31)]
    ).aggregate(Sum('total_amount'))['total_amount__sum'] or 0
    
    outstanding_61_90 = Invoice.objects.filter(
        status__in=['sent', 'overdue'],
        due_date__range=[today - timedelta(days=90), today - timedelta(days=61)]
    ).aggregate(Sum('total_amount'))['total_amount__sum'] or 0
    
    outstanding_90_plus = Invoice.objects.filter(
        status__in=['sent', 'overdue'],
        due_date__lt=today - timedelta(days=90)
    ).aggregate(Sum('total_amount'))['total_amount__sum'] or 0
    
    # Calculate percentages for aging
    total_outstanding = outstanding_0_30 + outstanding_31_60 + outstanding_61_90 + outstanding_90_plus
    outstanding_0_30_percent = (outstanding_0_30 / total_outstanding * 100) if total_outstanding > 0 else 0
    outstanding_31_60_percent = (outstanding_31_60 / total_outstanding * 100) if total_outstanding > 0 else 0
    outstanding_61_90_percent = (outstanding_61_90 / total_outstanding * 100) if total_outstanding > 0 else 0
    outstanding_90_plus_percent = (outstanding_90_plus / total_outstanding * 100) if total_outstanding > 0 else 0
    
    # Insurance claims data
    from transactions.models import InsuranceClaim
    claims_submitted = InsuranceClaim.objects.filter(
        submission_date__range=[start_date, end_date]
    ).count()
    claims_approved = InsuranceClaim.objects.filter(
        submission_date__range=[start_date, end_date],
        status='approved'
    ).count()
    claims_pending = InsuranceClaim.objects.filter(
        submission_date__range=[start_date, end_date],
        status__in=['submitted', 'pending']
    ).count()
    claims_denied = InsuranceClaim.objects.filter(
        submission_date__range=[start_date, end_date],
        status='denied'
    ).count()
    claims_total_amount = InsuranceClaim.objects.filter(
        submission_date__range=[start_date, end_date]
    ).aggregate(Sum('claim_amount'))['claim_amount__sum'] or 0
    claims_reimbursed = InsuranceClaim.objects.filter(
        submission_date__range=[start_date, end_date],
        status__in=['approved', 'paid']
    ).aggregate(Sum('approved_amount'))['approved_amount__sum'] or 0
    
    context = {
        'period': period,
        'service_type': service_type,
        'total_revenue': total_revenue,
        'outstanding_amount': outstanding_amount,
        'collection_rate': round(collection_rate, 1),
        'avg_invoice_value': avg_invoice_value,
        'payments_received': payments_received,
        'total_invoices': total_invoices,
        'previous_revenue': previous_revenue,
        'revenue_change': revenue_change,
        'revenue_change_percent': round(revenue_change_percent, 1),
        'previous_invoices': Invoice.objects.filter(
            created_at__date__range=[prev_start, prev_end]
        ).count(),
        'invoice_change': total_invoices - Invoice.objects.filter(
            created_at__date__range=[prev_start, prev_end]
        ).count(),
        'invoice_change_percent': round(((total_invoices - Invoice.objects.filter(
            created_at__date__range=[prev_start, prev_end]
        ).count()) / Invoice.objects.filter(
            created_at__date__range=[prev_start, prev_end]
        ).count() * 100) if Invoice.objects.filter(
            created_at__date__range=[prev_start, prev_end]
        ).count() > 0 else 0, 1),
        'previous_payments': previous_revenue,
        'payment_change': revenue_change,
        'payment_change_percent': round(revenue_change_percent, 1),
        'previous_outstanding': Invoice.objects.filter(
            status__in=['sent', 'overdue'],
            created_at__date__range=[prev_start, prev_end]
        ).aggregate(Sum('total_amount'))['total_amount__sum'] or 0,
        'outstanding_change': outstanding_amount - (Invoice.objects.filter(
            status__in=['sent', 'overdue'],
            created_at__date__range=[prev_start, prev_end]
        ).aggregate(Sum('total_amount'))['total_amount__sum'] or 0),
        'outstanding_change_percent': round(((outstanding_amount - (Invoice.objects.filter(
            status__in=['sent', 'overdue'],
            created_at__date__range=[prev_start, prev_end]
        ).aggregate(Sum('total_amount'))['total_amount__sum'] or 0)) / (Invoice.objects.filter(
            status__in=['sent', 'overdue'],
            created_at__date__range=[prev_start, prev_end]
        ).aggregate(Sum('total_amount'))['total_amount__sum'] or 1) * 100), 1),
        'revenue_trend_labels': json.dumps(revenue_trend_labels),
        'revenue_trend_data': json.dumps(revenue_trend_data),
        'payment_method_labels': json.dumps(payment_method_labels),
        'payment_method_data': json.dumps(payment_method_data),
        'service_labels': json.dumps(service_labels),
        'service_revenue_data': json.dumps(service_revenue_data),
        'monthly_labels': json.dumps(monthly_labels),
        'current_year_data': json.dumps(current_year_data),
        'previous_year_data': json.dumps(previous_year_data),
        'top_services': top_services,
        'outstanding_0_30': outstanding_0_30,
        'outstanding_31_60': outstanding_31_60,
        'outstanding_61_90': outstanding_61_90,
        'outstanding_90_plus': outstanding_90_plus,
        'outstanding_0_30_percent': round(outstanding_0_30_percent, 1),
        'outstanding_31_60_percent': round(outstanding_31_60_percent, 1),
        'outstanding_61_90_percent': round(outstanding_61_90_percent, 1),
        'outstanding_90_plus_percent': round(outstanding_90_plus_percent, 1),
        'claims_submitted': claims_submitted,
        'claims_approved': claims_approved,
        'claims_pending': claims_pending,
        'claims_denied': claims_denied,
        'claims_total_amount': float(claims_total_amount),
        'claims_reimbursed': float(claims_reimbursed),
    }
    return render(request, 'reports/financial_reports.html', context)

@login_required
def appointment_report(request):
    # Date range
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    
    if not start_date:
        start_date = date.today().replace(day=1)
    else:
        start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
    
    if not end_date:
        end_date = date.today()
    else:
        end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
    
    # Appointment statistics
    appointments = Appointment.objects.filter(
        appointment_date__range=[start_date, end_date]
    )
    
    total_appointments = appointments.count()
    
    # Status distribution
    status_stats = appointments.values('status').annotate(count=Count('id'))
    
    # Calculate individual status counts
    completed_count = appointments.filter(status='completed').count()
    scheduled_count = appointments.filter(status='scheduled').count()
    cancelled_count = appointments.filter(status='cancelled').count()
    no_show_count = appointments.filter(status='no_show').count()
    
    # Calculate rates
    completion_rate = (completed_count / total_appointments * 100) if total_appointments > 0 else 0
    cancellation_rate = (cancelled_count / total_appointments * 100) if total_appointments > 0 else 0
    no_show_rate = (no_show_count / total_appointments * 100) if total_appointments > 0 else 0
    
    # Service distribution with detailed stats
    service_stats = appointments.values('service__name').annotate(
        count=Count('id'),
        completed=Count('id', filter=Q(status='completed')),
        cancelled=Count('id', filter=Q(status='cancelled'))
    ).order_by('-count')
    
    # Provider workload with performance metrics
    provider_stats = appointments.values(
        'provider__first_name', 
        'provider__last_name'
    ).annotate(
        total_count=Count('id'),
        completed=Count('id', filter=Q(status='completed')),
        scheduled=Count('id', filter=Q(status='scheduled')),
        cancelled=Count('id', filter=Q(status='cancelled')),
        no_show=Count('id', filter=Q(status='no_show'))
    ).order_by('-total_count')
    
    # Calculate unique patients and providers
    unique_patients = appointments.values('patient').distinct().count()
    unique_providers = appointments.values('provider').distinct().count()
    
    # Average appointments per day
    date_diff = (end_date - start_date).days + 1
    avg_loans_per_day = total_appointments / date_diff if date_diff > 0 else 0
    
    # Peak hours analysis (if time data available)
    hourly_distribution = []
    for hour in range(8, 18):  # 8 AM to 6 PM
        count = appointments.filter(
            appointment_time__hour=hour
        ).count() if hasattr(appointments.first(), 'appointment_time') else 0
        hourly_distribution.append({
            'hour': f"{hour}:00",
            'count': count
        })
    
    # Daily appointment trend (last 7 days within range)
    daily_labels = []
    daily_data = []
    daily_completed = []
    daily_cancelled = []
    
    current_date = max(start_date, end_date - timedelta(days=6))
    while current_date <= end_date:
        day_appointments = appointments.filter(appointment_date=current_date)
        daily_labels.append(current_date.strftime('%m/%d'))
        daily_data.append(day_appointments.count())
        daily_completed.append(day_appointments.filter(status='completed').count())
        daily_cancelled.append(day_appointments.filter(status='cancelled').count())
        current_date += timedelta(days=1)
    
    # Monthly trend (last 6 months)
    monthly_labels = []
    monthly_data = []
    for i in range(6):
        month_start = (end_date.replace(day=1) - timedelta(days=i*30)).replace(day=1)
        month_end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        count = Appointment.objects.filter(
            appointment_date__range=[month_start, min(month_end, end_date)]
        ).count()
        monthly_labels.insert(0, month_start.strftime('%b %Y'))
        monthly_data.insert(0, count)
    
    # Department distribution (if applicable)
    dept_stats = appointments.values('service__name').annotate(
        count=Count('id')
    ).order_by('-count')[:5]
    
    # Revenue from completed appointments (if linked to invoices)
    completed_appointments = appointments.filter(status='completed')
    total_revenue = 0
    for apt in completed_loans:
        if hasattr(apt, 'service') and apt.service:
            total_revenue += apt.service.price
    
    context = {
        'start_date': start_date,
        'end_date': end_date,
        'total_appointments': total_appointments,
        'completed_count': completed_count,
        'scheduled_count': scheduled_count,
        'cancelled_count': cancelled_count,
        'no_show_count': no_show_count,
        'completion_rate': round(completion_rate, 1),
        'cancellation_rate': round(cancellation_rate, 1),
        'no_show_rate': round(no_show_rate, 1),
        'unique_patients': unique_patients,
        'unique_providers': unique_providers,
        'avg_loans_per_day': round(avg_loans_per_day, 1),
        'total_revenue': total_revenue,
        'status_stats': status_stats,
        'service_stats': service_stats,
        'provider_stats': provider_stats,
        'hourly_distribution': hourly_distribution,
        'daily_labels': json.dumps(daily_labels),
        'daily_data': json.dumps(daily_data),
        'daily_completed': json.dumps(daily_completed),
        'daily_cancelled': json.dumps(daily_cancelled),
        'monthly_labels': json.dumps(monthly_labels),
        'monthly_data': json.dumps(monthly_data),
        'dept_stats': dept_stats,
    }
    return render(request, 'reports/appointment_report.html', context)

@login_required
@require_http_methods(["POST"])
def export_report(request):
    """Export report to PDF, Excel, or CSV"""
    try:
        report_type = request.POST.get('report_type')
        export_format = request.POST.get('export_format')
        report_name = request.POST.get('report_name', f'{report_type.title()} Report')
        
        # Get report parameters from POST data
        parameters = {}
        for key, value in request.POST.items():
            if key not in ['report_type', 'export_format', 'report_name', 'csrfmiddlewaretoken']:
                parameters[key] = value
        
        # Generate report data based on type
        if report_type == 'dashboard':
            content_data = generate_dashboard_export_data(parameters)
        elif report_type == 'patient':
            content_data = generate_patient_export_data(parameters)
        elif report_type == 'financial':
            content_data = generate_financial_export_data(parameters)
        elif report_type == 'appointment':
            content_data = generate_appointment_export_data(parameters)
        else:
            return JsonResponse({'error': 'Invalid report type'}, status=400)
        
        # Create export
        response, export_record = create_report_export(
            user=request.user,
            report_type=report_type,
            report_name=report_name,
            export_format=export_format,
            content_data=content_data,
            parameters=parameters
        )
        
        # Log export activity
        audit_mixin = ReportAuditMixin()
        audit_mixin.log_report_activity(
            request=request,
            report_type=report_type,
            report_name=report_name,
            action=f'exported_{export_format}',
            record_count=len(content_data.get('tables', [{}])[0].get('data', [])),
            file_size=export_record.file_size,
            parameters=parameters
        )
        
        return response
        
    except Exception as e:
        # Log error
        audit_mixin = ReportAuditMixin()
        audit_mixin.log_report_activity(
            request=request,
            report_type=request.POST.get('report_type', 'unknown'),
            report_name=request.POST.get('report_name', 'Unknown Report'),
            action=f'exported_{request.POST.get("export_format", "unknown")}',
            success=False,
            error_message=str(e)
        )
        return JsonResponse({'error': str(e)}, status=500)

def generate_dashboard_export_data(parameters):
    """Generate export data for dashboard report"""
    # Parse date parameters
    start_date = datetime.strptime(parameters.get('start_date', date.today().replace(day=1).isoformat()), '%Y-%m-%d').date()
    end_date = datetime.strptime(parameters.get('end_date', date.today().isoformat()), '%Y-%m-%d').date()
    
    # Get dashboard data
    total_patients = Patient.objects.filter(is_active=True).count()
    new_patients = Patient.objects.filter(registration_date__range=[start_date, end_date]).count()
    total_appointments = Appointment.objects.filter(appointment_date__range=[start_date, end_date]).count()
    completed_appointments = Appointment.objects.filter(
        appointment_date__range=[start_date, end_date], status='completed'
    ).count()
    total_revenue = Payment.objects.filter(
        payment_date__date__range=[start_date, end_date], status='completed'
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    # Popular services data
    popular_services = Service.objects.annotate(
        appointment_count=Count('appointment')
    ).order_by('-appointment_count')[:10]
    
    services_data = []
    for service in popular_services:
        services_data.append([
            service.name,
            service.category,
            f"UGX {service.price:,.0f}",
            service.appointment_count
        ])
    
    return {
        'summary_stats': {
            'Total Patients': total_patients,
            'New Patients': new_patients,
            'Total Appointments': total_appointments,
            'Completed Appointments': completed_appointments,
            'Total Revenue': f"UGX {total_revenue:,.0f}",
            'Report Period': f"{start_date} to {end_date}"
        },
        'tables': [
            {
                'title': 'Popular Services',
                'headers': ['Service Name', 'Category', 'Price', 'Appointments'],
                'data': services_data
            }
        ]
    }

def generate_patient_export_data(parameters):
    """Generate export data for patient report"""
    # Get filter parameters
    date_range = parameters.get('date_range', 'last_30_days')
    gender = parameters.get('gender', '')
    
    # Calculate date range
    end_date = date.today()
    if date_range == 'last_30_days':
        start_date = end_date - timedelta(days=30)
    elif date_range == 'last_3_months':
        start_date = end_date - timedelta(days=90)
    elif date_range == 'last_6_months':
        start_date = end_date - timedelta(days=180)
    elif date_range == 'last_year':
        start_date = end_date - timedelta(days=365)
    else:
        start_date = end_date - timedelta(days=30)
    
    # Base patient queryset
    patients = Patient.objects.filter(is_active=True)
    if gender:
        patients = patients.filter(gender=gender)
    
    # Patient data for export
    patient_data = []
    for patient in patients[:100]:  # Limit for export
        try:
            age = patient.get_age() if hasattr(patient, 'get_age') else None
            age_display = str(int(age)) if age and isinstance(age, (int, float)) else 'N/A'
        except (ValueError, TypeError, AttributeError):
            age_display = 'N/A'
            
        patient_data.append([
            f"{patient.first_name} {patient.last_name}",
            patient.email,
            patient.phone,
            patient.gender,
            age_display,
            patient.registration_date.strftime('%Y-%m-%d'),
            patient.insurance_provider or 'None'
        ])
    
    # Calculate average age safely
    ages = []
    for p in members:
        try:
            age = p.get_age() if hasattr(p, 'get_age') else None
            if age and isinstance(age, (int, float)):
                ages.append(int(age))
        except (ValueError, TypeError, AttributeError):
            continue
    
    avg_age = round(sum(ages) / len(ages), 1) if ages else 0
    
    return {
        'summary_stats': {
            'Total Patients': patients.count(),
            'New Patients (Period)': patients.filter(registration_date__range=[start_date, end_date]).count(),
            'Average Age': avg_age,
            'Report Period': f"{start_date} to {end_date}"
        },
        'tables': [
            {
                'title': 'Patient List',
                'headers': ['Name', 'Email', 'Phone', 'Gender', 'Age', 'Registration Date', 'Insurance'],
                'data': patient_data
            }
        ]
    }

def generate_financial_export_data(parameters):
    """Generate export data for financial report"""
    period = parameters.get('period', 'this_month')
    
    # Calculate date range based on period
    end_date = date.today()
    if period == 'this_month':
        start_date = end_date.replace(day=1)
    elif period == 'last_month':
        start_date = (end_date.replace(day=1) - timedelta(days=1)).replace(day=1)
        end_date = end_date.replace(day=1) - timedelta(days=1)
    elif period == 'this_quarter':
        quarter = (end_date.month - 1) // 3 + 1
        start_date = date(end_date.year, (quarter - 1) * 3 + 1, 1)
    elif period == 'this_year':
        start_date = date(end_date.year, 1, 1)
    else:
        start_date = end_date.replace(day=1)
    
    # Financial metrics
    total_revenue = Payment.objects.filter(
        payment_date__date__range=[start_date, end_date], status='completed'
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    outstanding_amount = Invoice.objects.filter(
        status__in=['sent', 'overdue']
    ).aggregate(Sum('total_amount'))['total_amount__sum'] or 0
    
    # Recent invoices data
    recent_invoices = Invoice.objects.filter(
        created_at__date__range=[start_date, end_date]
    ).order_by('-created_at')[:50]
    
    invoice_data = []
    for invoice in recent_invoices:
        invoice_data.append([
            invoice.invoice_number,
            f"{invoice.patient.first_name} {invoice.patient.last_name}" if invoice.patient else 'N/A',
            f"UGX {invoice.total_amount:,.0f}",
            invoice.status.title(),
            invoice.created_at.strftime('%Y-%m-%d'),
            invoice.due_date.strftime('%Y-%m-%d') if invoice.due_date else 'N/A'
        ])
    
    return {
        'summary_stats': {
            'Total Revenue': f"UGX {total_revenue:,.0f}",
            'Outstanding Amount': f"UGX {outstanding_amount:,.0f}",
            'Total Invoices': recent_invoices.count(),
            'Report Period': f"{start_date} to {end_date}"
        },
        'tables': [
            {
                'title': 'Recent Invoices',
                'headers': ['Invoice #', 'Patient', 'Amount', 'Status', 'Created', 'Due Date'],
                'data': invoice_data
            }
        ]
    }

def generate_appointment_export_data(parameters):
    """Generate export data for appointment report"""
    start_date = datetime.strptime(parameters.get('start_date', date.today().replace(day=1).isoformat()), '%Y-%m-%d').date()
    end_date = datetime.strptime(parameters.get('end_date', date.today().isoformat()), '%Y-%m-%d').date()
    
    # Appointment data
    appointments = Appointment.objects.filter(
        appointment_date__range=[start_date, end_date]
    ).order_by('-appointment_date')[:100]
    
    appointment_data = []
    for appointment in loans:
        appointment_data.append([
            appointment.appointment_date.strftime('%Y-%m-%d %H:%M'),
            f"{appointment.patient.first_name} {appointment.patient.last_name}" if appointment.patient else 'N/A',
            f"{appointment.provider.first_name} {appointment.provider.last_name}" if appointment.provider else 'N/A',
            appointment.service.name if appointment.service else 'N/A',
            appointment.status.title(),
            appointment.notes[:100] + '...' if appointment.notes and len(appointment.notes) > 100 else appointment.notes or ''
        ])
    
    return {
        'summary_stats': {
            'Total Appointments': appointments.count(),
            'Completed': appointments.filter(status='completed').count(),
            'Cancelled': appointments.filter(status='cancelled').count(),
            'No Show': appointments.filter(status='no_show').count(),
            'Report Period': f"{start_date} to {end_date}"
        },
        'tables': [
            {
                'title': 'Appointments',
                'headers': ['Date/Time', 'Patient', 'Provider', 'Service', 'Status', 'Notes'],
                'data': appointment_data
            }
        ]
    }

@login_required
def audit_log(request):
    """View audit log for reports"""
    # Get filter parameters
    user_filter = request.GET.get('user')
    report_type_filter = request.GET.get('report_type')
    action_filter = request.GET.get('action')
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    
    # Base queryset
    audit_logs = ReportAuditLog.objects.all()
    
    # Apply filters
    if user_filter:
        audit_logs = audit_logs.filter(user__username__icontains=user_filter)
    if report_type_filter:
        audit_logs = audit_logs.filter(report_type=report_type_filter)
    if action_filter:
        audit_logs = audit_logs.filter(action=action_filter)
    if date_from:
        audit_logs = audit_logs.filter(timestamp__date__gte=date_from)
    if date_to:
        audit_logs = audit_logs.filter(timestamp__date__lte=date_to)
    
    # Pagination
    from django.core.paginator import Paginator
    paginator = Paginator(audit_logs, 50)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    # Get filter options
    users = User.objects.filter(report_activities__isnull=False).distinct()
    report_types = ReportAuditLog.objects.values_list('report_type', flat=True).distinct()
    actions = ReportAuditLog.objects.values_list('action', flat=True).distinct()
    
    context = {
        'page_obj': page_obj,
        'users': users,
        'report_types': report_types,
        'actions': actions,
        'filters': {
            'user': user_filter,
            'report_type': report_type_filter,
            'action': action_filter,
            'date_from': date_from,
            'date_to': date_to,
        }
    }
    return render(request, 'reports/audit_log.html', context)

@login_required
def report_performance(request):
    """View report performance metrics with comprehensive analytics"""
    metrics = get_report_performance_metrics()
    
    # Get detailed performance data
    from django.db.models import Avg, Max, Min, Sum
    
    # Date range for analysis
    end_date = date.today()
    start_date = end_date - timedelta(days=30)
    
    # Total reports generated
    total_reports = ReportAuditLog.objects.filter(
        timestamp__date__range=[start_date, end_date]
    ).count()
    
    # Success rate
    successful_reports = ReportAuditLog.objects.filter(
        timestamp__date__range=[start_date, end_date],
        success=True
    ).count()
    success_rate = (successful_reports / total_reports * 100) if total_reports > 0 else 0
    
    # Execution time statistics by report type
    execution_stats = ReportAuditLog.objects.filter(
        timestamp__date__range=[start_date, end_date],
        success=True
    ).values('report_type').annotate(
        avg_time=Avg('execution_time'),
        max_time=Max('execution_time'),
        min_time=Min('execution_time'),
        total_count=Count('id'),
        total_records=Sum('record_count')
    ).order_by('-avg_time')
    
    # Most used reports
    popular_reports = ReportAuditLog.objects.filter(
        timestamp__date__range=[start_date, end_date]
    ).values('report_type', 'report_name').annotate(
        count=Count('id')
    ).order_by('-count')[:10]
    
    # User activity
    user_activity = ReportAuditLog.objects.filter(
        timestamp__date__range=[start_date, end_date]
    ).values('user__first_name', 'user__last_name').annotate(
        report_count=Count('id'),
        avg_execution_time=Avg('execution_time')
    ).order_by('-report_count')[:10]
    
    # Action distribution
    action_stats = ReportAuditLog.objects.filter(
        timestamp__date__range=[start_date, end_date]
    ).values('action').annotate(
        count=Count('id')
    ).order_by('-count')
    
    action_labels = []
    action_data = []
    for stat in action_stats:
        action_labels.append(stat['action'].title())
        action_data.append(stat['count'])
    
    # Daily report generation trend (last 30 days)
    daily_stats = []
    daily_success = []
    daily_failures = []
    
    for i in range(30):
        day = end_date - timedelta(days=i)
        total = ReportAuditLog.objects.filter(
            timestamp__date=day
        ).count()
        success = ReportAuditLog.objects.filter(
            timestamp__date=day,
            success=True
        ).count()
        failed = total - success
        
        daily_stats.insert(0, {
            'date': day.strftime('%m/%d'),
            'count': total,
            'success': success,
            'failed': failed
        })
        daily_success.insert(0, success)
        daily_failures.insert(0, failed)
    
    # Hourly distribution (peak usage times)
    hourly_stats = []
    for hour in range(24):
        count = ReportAuditLog.objects.filter(
            timestamp__date__range=[start_date, end_date],
            timestamp__hour=hour
        ).count()
        hourly_stats.append({
            'hour': f"{hour}:00",
            'count': count
        })
    
    # Performance recommendations
    recommendations = []
    
    # Check for slow reports
    slow_reports = execution_stats.filter(avg_time__gt=5)
    if slow_reports.exists():
        recommendations.append({
            'type': 'warning',
            'message': f"{slow_reports.count()} report type(s) have average execution time > 5 seconds. Consider optimization."
        })
    
    # Check failure rate
    if success_rate < 95:
        recommendations.append({
            'type': 'danger',
            'message': f"Success rate is {success_rate:.1f}%. Investigate failed reports."
        })
    
    # Check for high usage
    if total_reports > 1000:
        recommendations.append({
            'type': 'info',
            'message': f"{total_reports} reports generated in last 30 days. Consider implementing caching."
        })
    
    # Average response time
    avg_response_time = ReportAuditLog.objects.filter(
        timestamp__date__range=[start_date, end_date],
        success=True
    ).aggregate(Avg('execution_time'))['execution_time__avg'] or 0
    
    # Fastest and slowest reports
    fastest_report = execution_stats.order_by('avg_time').first()
    slowest_report = execution_stats.order_by('-avg_time').first()
    
    context = {
        'metrics': metrics,
        'total_reports': total_reports,
        'successful_reports': successful_reports,
        'success_rate': round(success_rate, 1),
        'avg_response_time': round(avg_response_time, 3),
        'fastest_report': fastest_report,
        'slowest_report': slowest_report,
        'execution_stats': execution_stats,
        'popular_reports': popular_reports,
        'user_activity': user_activity,
        'action_stats': action_stats,
        'action_labels': json.dumps(action_labels),
        'action_data': json.dumps(action_data),
        'daily_stats': daily_stats,
        'daily_labels': json.dumps([stat['date'] for stat in daily_stats]),
        'daily_data': json.dumps([stat['count'] for stat in daily_stats]),
        'daily_success': json.dumps(daily_success),
        'daily_failures': json.dumps(daily_failures),
        'hourly_stats': hourly_stats,
        'recommendations': recommendations,
        'start_date': start_date,
        'end_date': end_date,
    }
    return render(request, 'reports/performance.html', context)

@login_required
def physiotherapy_reports(request):
    """Physiotherapy department specific reports"""
    from members.models import Assessment
    
    # Get filter parameters
    start_date = request.GET.get('start_date', date.today().replace(day=1).isoformat())
    end_date = request.GET.get('end_date', date.today().isoformat())
    
    start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
    end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
    
    # Physiotherapy assessments
    physio_assessments = Assessment.objects.filter(
        department='physiotherapy',
        assessment_date__range=[start_date, end_date]
    ).select_related('patient', 'assessed_by')
    
    # Statistics
    total_assessments = physio_assessments.count()
    first_visits = physio_assessments.filter(assessment_type='first_visit').count()
    follow_ups = physio_assessments.filter(assessment_type='follow_up').count()
    
    # Common diagnoses
    diagnoses = {}
    for assessment in physio_assessments:
        if assessment.diagnosis:
            diagnosis = assessment.diagnosis.strip()
            diagnoses[diagnosis] = diagnoses.get(diagnosis, 0) + 1
    
    common_diagnoses = sorted(diagnoses.items(), key=lambda x: x[1], reverse=True)[:10]
    
    # Treatment outcomes
    follow_up_required = physio_assessments.filter(follow_up_required=True).count()
    
    # Therapist performance
    therapist_stats = physio_assessments.values('assessed_by__first_name', 'assessed_by__last_name').annotate(
        count=Count('id')
    ).order_by('-count')
    
    # Monthly trend
    monthly_labels = []
    monthly_data = []
    for i in range(6):
        month_start = (end_date.replace(day=1) - timedelta(days=i*30)).replace(day=1)
        month_end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        
        count = Assessment.objects.filter(
            department='physiotherapy',
            assessment_date__range=[month_start, month_end]
        ).count()
        
        monthly_labels.insert(0, month_start.strftime('%b %Y'))
        monthly_data.insert(0, count)
    
    context = {
        'start_date': start_date,
        'end_date': end_date,
        'total_assessments': total_assessments,
        'first_visits': first_visits,
        'follow_ups': follow_ups,
        'common_diagnoses': common_diagnoses,
        'follow_up_required': follow_up_required,
        'therapist_stats': therapist_stats,
        'monthly_labels': json.dumps(monthly_labels),
        'monthly_data': json.dumps(monthly_data),
        'recent_assessments': physio_assessments.order_by('-assessment_date')[:20],
    }
    return render(request, 'reports/physiotherapy_reports.html', context)

@login_required
def nutrition_reports(request):
    """Nutrition department specific reports"""
    from members.models import Assessment
    
    # Get filter parameters
    start_date = request.GET.get('start_date', date.today().replace(day=1).isoformat())
    end_date = request.GET.get('end_date', date.today().isoformat())
    
    start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
    end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
    
    # Nutrition assessments
    nutrition_assessments = Assessment.objects.filter(
        department='nutrition',
        assessment_date__range=[start_date, end_date]
    ).select_related('patient', 'assessed_by')
    
    # Statistics
    total_assessments = nutrition_assessments.count()
    first_visits = nutrition_assessments.filter(assessment_type='first_visit').count()
    follow_ups = nutrition_assessments.filter(assessment_type='follow_up').count()
    
    # Common diagnoses/conditions
    diagnoses = {}
    for assessment in nutrition_assessments:
        if assessment.diagnosis:
            diagnosis = assessment.diagnosis.strip()
            diagnoses[diagnosis] = diagnoses.get(diagnosis, 0) + 1
    
    common_conditions = sorted(diagnoses.items(), key=lambda x: x[1], reverse=True)[:10]
    
    # Follow-up tracking
    follow_up_required = nutrition_assessments.filter(follow_up_required=True).count()
    
    # Nutritionist performance
    nutritionist_stats = nutrition_assessments.values('assessed_by__first_name', 'assessed_by__last_name').annotate(
        count=Count('id')
    ).order_by('-count')
    
    # Monthly trend
    monthly_labels = []
    monthly_data = []
    for i in range(6):
        month_start = (end_date.replace(day=1) - timedelta(days=i*30)).replace(day=1)
        month_end = (month_start + timedelta(days=32)).replace(day=1) - timedelta(days=1)
        
        count = Assessment.objects.filter(
            department='nutrition',
            assessment_date__range=[month_start, month_end]
        ).count()
        
        monthly_labels.insert(0, month_start.strftime('%b %Y'))
        monthly_data.insert(0, count)
    
    context = {
        'start_date': start_date,
        'end_date': end_date,
        'total_assessments': total_assessments,
        'first_visits': first_visits,
        'follow_ups': follow_ups,
        'common_conditions': common_conditions,
        'follow_up_required': follow_up_required,
        'nutritionist_stats': nutritionist_stats,
        'monthly_labels': json.dumps(monthly_labels),
        'monthly_data': json.dumps(monthly_data),
        'recent_assessments': nutrition_assessments.order_by('-assessment_date')[:20],
    }
    return render(request, 'reports/nutrition_reports.html', context)

@login_required
def clinical_summary_report(request):
    """Comprehensive clinical summary report across all departments"""
    from members.models import Assessment, VitalSigns
    
    # Get filter parameters
    start_date = request.GET.get('start_date', date.today().replace(day=1).isoformat())
    end_date = request.GET.get('end_date', date.today().isoformat())
    
    start_date = datetime.strptime(start_date, '%Y-%m-%d').date()
    end_date = datetime.strptime(end_date, '%Y-%m-%d').date()
    
    # Assessment statistics by department
    physio_count = Assessment.objects.filter(
        department='physiotherapy',
        assessment_date__range=[start_date, end_date]
    ).count()
    
    nutrition_count = Assessment.objects.filter(
        department='nutrition',
        assessment_date__range=[start_date, end_date]
    ).count()
    
    general_count = Assessment.objects.filter(
        department='general',
        assessment_date__range=[start_date, end_date]
    ).count()
    
    # Vital signs monitoring
    vital_signs_count = VitalSigns.objects.filter(
        recorded_date__range=[start_date, end_date]
    ).count()
    
    # Patient engagement
    unique_patients = Assessment.objects.filter(
        assessment_date__range=[start_date, end_date]
    ).values('patient').distinct().count()
    
    # Department distribution
    dept_labels = ['Physiotherapy', 'Nutrition', 'General']
    dept_data = [physio_count, nutrition_count, general_count]
    
    # Assessment type distribution
    first_visits = Assessment.objects.filter(
        assessment_date__range=[start_date, end_date],
        assessment_type='first_visit'
    ).count()
    
    follow_ups = Assessment.objects.filter(
        assessment_date__range=[start_date, end_date],
        assessment_type='follow_up'
    ).count()
    
    # Recent assessments across all departments
    recent_assessments = Assessment.objects.filter(
        assessment_date__range=[start_date, end_date]
    ).select_related('patient', 'assessed_by').order_by('-assessment_date')[:30]
    
    context = {
        'start_date': start_date,
        'end_date': end_date,
        'physio_count': physio_count,
        'nutrition_count': nutrition_count,
        'general_count': general_count,
        'vital_signs_count': vital_signs_count,
        'unique_patients': unique_patients,
        'first_visits': first_visits,
        'follow_ups': follow_ups,
        'dept_labels': json.dumps(dept_labels),
        'dept_data': json.dumps(dept_data),
        'recent_assessments': recent_assessments,
    }
    return render(request, 'reports/clinical_summary.html', context)
