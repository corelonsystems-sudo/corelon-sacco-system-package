from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from datetime import date, datetime, timedelta
import calendar
import logging
from .models import Loan, LoanProduct, LoanGuarantor, LoanRepayment
from .forms import AppointmentForm, TreatmentSessionForm, NutritionConsultationForm, LoanProductForm
from members.models import Member
from transactions.models import SavingsAccount
import json
# Legacy compatibility aliases
Appointment = Loan
Service = LoanProduct
TreatmentSession = LoanGuarantor
NutritionConsultation = LoanRepayment
Patient = Member
from clinic_system.pagination_utils import paginate_queryset

logger = logging.getLogger(__name__)

@login_required
def appointment_list(request):
    """List all loans with filtering and search"""
    loans = Loan.objects.select_related('member', 'loan_product', 'processed_by').all()
    
    # Get filter parameters
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    status_filter = request.GET.get('status')
    search_query = request.GET.get('search')
    
    # Filter by date range
    if date_from:
        loans = loans.filter(application_date__gte=date_from)
    if date_to:
        loans = loans.filter(application_date__lte=date_to)
    
    # Filter by status
    if status_filter:
        # Treat 'active' filter to include both 'active' and 'disbursed' loans
        if status_filter == 'active':
            loans = loans.filter(status__in=['active', 'disbursed'])
        else:
            loans = loans.filter(status=status_filter)
    
    # Search functionality
    if search_query:
        loans = loans.filter(
            Q(member__first_name__icontains=search_query) |
            Q(member__last_name__icontains=search_query) |
            Q(member__member_number__icontains=search_query) |
            Q(loan_number__icontains=search_query) |
            Q(loan_product__name__icontains=search_query)
        )
    
    # Order by application date
    loans = loans.order_by('-application_date', '-created_at')
    
    # Calculate statistics
    stats = {
        'pending': Loan.objects.filter(status='pending').count(),
        'approved': Loan.objects.filter(status='approved').count(),
        'active': Loan.objects.filter(status__in=['disbursed', 'active']).count(),
        'completed': Loan.objects.filter(status='completed').count(),
    }
    
    # Paginate
    paginator = Paginator(loans, 25)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    
    context = {
        'page_obj': page_obj,
        'stats': stats,
        'date_from': date_from,
        'date_to': date_to,
        'status': status_filter,
        'search_query': search_query,
    }
    return render(request, 'loans/loan_list_enhanced.html', context)

@login_required
def appointment_create(request):
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.GET.get('ajax')

    if request.method == 'POST':
        form = AppointmentForm(request.POST)
        if form.is_valid():
            appointment = form.save(commit=False)
            appointment.created_by = request.user
            # Keep legacy compatibility: duration from service if available
            try:
                appointment.duration_minutes = appointment.service.duration_minutes
            except Exception:
                pass
            appointment.save()
            messages.success(request, 'Appointment scheduled successfully!')
            return redirect('loans:appointment_detail', pk=appointment.pk)
    else:
        form = AppointmentForm()

    context = {'form': form}

    # If this is an AJAX request, return a fragment suitable for the modal
    if request.method == 'GET' and is_ajax:
        return render(request, 'loans/appointment_create_fragment.html', context)

    return render(request, 'loans/appointment_create.html', context)

@login_required
def appointment_update(request, pk):
    appointment = get_object_or_404(Appointment, pk=pk)
    
    if not request.user.is_staff:
        messages.error(request, "You don't have permission to update this appointment.")
        return redirect('loans:appointment_detail', pk=appointment.pk)
    
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.GET.get('ajax')

    if request.method == 'POST':
        form = AppointmentForm(request.POST, instance=appointment)
        if form.is_valid():
            updated_appointment = form.save(commit=False)
            if updated_appointment.service and not updated_appointment.duration_minutes:
                updated_appointment.duration_minutes = updated_appointment.service.duration_minutes
            updated_appointment.save()
            messages.success(request, 'Appointment updated successfully!')
            return redirect('loans:appointment_detail', pk=updated_appointment.pk)
    else:
        form = AppointmentForm(instance=appointment)
    
    context = {
        'form': form,
        'appointment': appointment,
        'title': 'Update Appointment',
    }
    # If AJAX requested, return the compact fragment for modal insertion
    if request.method == 'GET' and is_ajax:
        return render(request, 'loans/appointment_update_fragment.html', context)

    return render(request, 'loans/appointment_form.html', context)

@login_required
def appointment_detail(request, pk):
    appointment = get_object_or_404(Appointment, pk=pk)
    
    # Check if treatment session or nutrition consultation exists
    treatment_session = getattr(appointment, 'treatment_session', None)
    nutrition_consultation = getattr(appointment, 'nutrition_consultation', None)
    
    # Get all patients, services, and providers for the update modal
    from accounts.models import User
    
    all_patients = Member.objects.filter(is_active_member=True).order_by('first_name', 'last_name')
    all_services = Service.objects.all().order_by('name')
    all_providers = User.objects.filter(
        role__in=['doctor', 'nurse', 'therapist', 'nutritionist'],
        is_active=True
    ).order_by('first_name', 'last_name')
    
    # Reminder functionality not yet implemented
    reminders = []
    
    # Get recent loans for this member
    recent_appointments = Appointment.objects.filter(
        member=appointment.member
    ).exclude(pk=appointment.pk).order_by('-application_date', '-created_at')[:5]

    repayments = appointment.transactions.filter(
        transaction_type='loan_repayment'
    ).order_by('-transaction_date')
    
    context = {
        'appointment': appointment,
        'treatment_session': treatment_session,
        'nutrition_consultation': nutrition_consultation,
        'all_patients': all_patients,
        'all_services': all_services,
        'all_providers': all_providers,
        'reminders': reminders,
        'recent_appointments': recent_appointments,
        'repayments': repayments,
    }
    return render(request, 'loans/loan_detail.html', context)

@login_required
def appointment_update_status(request, pk):
    appointment = get_object_or_404(Appointment, pk=pk)
    
    if request.method == 'POST':
        new_status = request.POST.get('status')
        if new_status in dict(Appointment.STATUS_CHOICES):
            appointment.status = new_status
            appointment.save()
            messages.success(request, f'Appointment status updated to {appointment.get_status_display()}')
        else:
            messages.error(request, 'Invalid status')
    
    return redirect('loans:appointment_detail', pk=pk)

@login_required
def treatment_session_create(request, appointment_pk):
    appointment = get_object_or_404(Appointment, pk=appointment_pk)
    
    # Check if treatment session already exists
    if hasattr(appointment, 'treatment_session'):
        messages.info(request, 'Treatment session already exists for this appointment.')
        return redirect('loans:treatment_session_update', appointment_pk=appointment_pk)
    
    if request.method == 'POST':
        form = TreatmentSessionForm(request.POST)
        if form.is_valid():
            treatment_session = form.save(commit=False)
            treatment_session.appointment = appointment
            if form.cleaned_data.get('session_completed'):
                treatment_session.completed_at = datetime.now()
            treatment_session.save()
            
            # Update appointment status
            appointment.status = 'completed' if treatment_session.session_completed else 'in_progress'
            appointment.save()
            
            messages.success(request, 'Treatment session recorded successfully!')
            return redirect('loans:appointment_detail', pk=appointment.pk)
    else:
        form = TreatmentSessionForm()
    
    context = {
        'form': form,
        'appointment': appointment,
    }
    return render(request, 'loans/treatment_session.html', context)

@login_required
def treatment_session_update(request, appointment_pk):
    appointment = get_object_or_404(Appointment, pk=appointment_pk)
    treatment_session = get_object_or_404(TreatmentSession, appointment=appointment)
    
    if request.method == 'POST':
        form = TreatmentSessionForm(request.POST, instance=treatment_session)
        if form.is_valid():
            treatment_session = form.save(commit=False)
            if form.cleaned_data.get('session_completed') and not treatment_session.completed_at:
                treatment_session.completed_at = datetime.now()
            treatment_session.save()
            
            # Update appointment status
            appointment.status = 'completed' if treatment_session.session_completed else 'in_progress'
            appointment.save()
            
            messages.success(request, 'Treatment session updated successfully!')
            return redirect('loans:appointment_detail', pk=appointment.pk)
    else:
        form = TreatmentSessionForm(instance=treatment_session)
    
    context = {
        'form': form,
        'appointment': appointment,
        'treatment_session': treatment_session,
    }
    return render(request, 'loans/treatment_session.html', context)

@login_required
def nutrition_consultation_create(request, appointment_pk):
    appointment = get_object_or_404(Appointment, pk=appointment_pk)
    
    # Check if nutrition consultation already exists
    if hasattr(appointment, 'nutrition_consultation'):
        messages.info(request, 'Nutrition consultation already exists for this appointment.')
        return redirect('loans:nutrition_consultation_update', appointment_pk=appointment_pk)
    
    if request.method == 'POST':
        form = NutritionConsultationForm(request.POST)
        if form.is_valid():
            consultation = form.save(commit=False)
            consultation.appointment = appointment
            if form.cleaned_data.get('consultation_completed'):
                consultation.completed_at = datetime.now()
            consultation.save()
            
            # Update appointment status
            appointment.status = 'completed' if consultation.consultation_completed else 'in_progress'
            appointment.save()
            
            messages.success(request, 'Nutrition consultation recorded successfully!')
            return redirect('loans:appointment_detail', pk=appointment.pk)
    else:
        form = NutritionConsultationForm()
    
    context = {
        'form': form,
        'appointment': appointment,
    }
    return render(request, 'loans/nutrition_consultation.html', context)

@login_required
def confirm_appointment(request, pk):
    """
    View to confirm an appointment.
    Accessible by staff and the patient the appointment belongs to.
    Handles both GET and POST requests.
    """
    appointment = get_object_or_404(Appointment, pk=pk)
    
    # Check permissions - either staff or the patient
    if not (request.user.is_staff or request.user == appointment.patient.user):
        messages.error(request, "You don't have permission to confirm this appointment.")
        return redirect('login')
    
    if request.method == 'POST':
        # Update appointment status
        appointment.status = 'confirmed'
        appointment.save()
        
        # Add success message
        messages.success(request, f"Appointment for {appointment.patient} has been confirmed.")
        
        # Redirect back to appointment detail or dashboard
        if request.user.is_staff:
            return redirect('loans:appointment_detail', pk=appointment.pk)
        return redirect('members:dashboard')
    
    # For GET requests, show a confirmation page
    context = {
        'appointment': appointment,
        'title': 'Confirm Appointment',
    }
    return render(request, 'loans/appointment_confirm.html', context)

@login_required
@require_POST
def send_reminder_manual(request, pk):
    """
    Manually send appointment reminder via email and SMS
    Accessible by staff only
    """
    if not request.user.is_staff:
        messages.error(request, "You don't have permission to send reminders.")
        return redirect('login')
    
    appointment = get_object_or_404(Appointment, pk=pk)
    
    # Get reminder settings
    from .models import ReminderSettings
    settings_obj = ReminderSettings.get_settings()
    
    if not settings_obj.is_active:
        messages.warning(request, "Reminder system is currently disabled.")
        return redirect('loans:appointment_detail', pk=appointment.pk)
    
    # Send reminders
    from datetime import datetime
    from django.utils import timezone
    
    try:
        sent_count = send_appointment_reminders(
            appointment=appointment,
            reminder_type='manual',
            settings_obj=settings_obj,
            now=timezone.now()
        )
        
        if sent_count > 0:
            messages.success(
                request, 
                f'Successfully sent {sent_count} reminder(s) for loan application on '
                f'{appointment.application_date}'
            )
        else:
            messages.warning(
                request,
                'No reminders were sent. Please check reminder settings and recipient contact information.'
            )
    except Exception as e:
        logger.error(f'Error sending manual reminder: {str(e)}')
        messages.error(request, f'Error sending reminders: {str(e)}')
    
    return redirect('loans:appointment_detail', pk=appointment.pk)


def send_appointment_reminders(appointment, reminder_type, settings_obj, now):
    """
    Send reminders for a specific appointment
    Returns: Number of reminders sent successfully
    """
    from .utils import send_sms
    from django.core.mail import send_mail
    from django.conf import settings
    
    sent_count = 0
    recipients = []
    
    # Collect recipients
    if settings_obj.notify_patient and appointment.patient.email:
        recipients.append({
            'type': 'patient',
            'name': appointment.patient.get_full_name(),
            'email': appointment.patient.email,
            'phone': appointment.patient.phone,
        })
    
    if settings_obj.notify_provider and appointment.provider.email:
        recipients.append({
            'type': 'provider',
            'name': appointment.provider.get_full_name(),
            'email': appointment.provider.email,
            'phone': getattr(appointment.provider, 'phone', ''),
        })
    
    # Send to each recipient
    for recipient in recipients:
        # Email
        if settings_obj.email_enabled and recipient['email']:
            try:
                subject = f"Appointment Reminder: {appointment.application_date.strftime('%B %d, %Y')} at {appointment.appointment_time.strftime('%I:%M %p')}"
                
                if recipient['type'] == 'patient':
                    message = f"""
Dear {recipient['name']},

This is a reminder about your upcoming appointment:

Date: {appointment.application_date.strftime('%A, %B %d, %Y')}
Time: {appointment.appointment_time.strftime('%I:%M %p')}
Service: {appointment.service.name}
Provider: {appointment.provider.get_full_name()}
Duration: {appointment.duration_minutes} minutes

Please arrive 10 minutes early to complete any necessary paperwork.

If you need to reschedule or cancel, please contact us as soon as possible.

Thank you,
Physio & Nutrition Clinic
"""
                else:
                    message = f"""
Appointment Reminder:

Patient: {appointment.patient.get_full_name()}
Date: {appointment.application_date.strftime('%A, %B %d, %Y')}
Time: {appointment.appointment_time.strftime('%I:%M %p')}
Service: {appointment.service.name}
Provider: {appointment.provider.get_full_name()}

Status: {appointment.get_status_display()}

Physio & Nutrition Clinic Management System
"""
                
                # Create reminder record
                from .models import AppointmentReminder
                reminder = AppointmentReminder.objects.create(
                    appointment=appointment,
                    reminder_type=reminder_type,
                    recipient_type=recipient['type'],
                    method='email',
                    recipient_name=recipient['name'],
                    recipient_email=recipient['email'],
                    scheduled_for=now,
                    message_subject=subject,
                    message_body=message,
                    status='pending'
                )
                
                # Send email
                from_email = settings_obj.reminder_from_email or settings.DEFAULT_FROM_EMAIL
                send_mail(
                    subject,
                    message,
                    from_email,
                    [recipient['email']],
                    fail_silently=False,
                )
                
                reminder.status = 'sent'
                reminder.sent_at = now
                reminder.save()
                sent_count += 1
                logger.info(f'Email reminder sent to {recipient["email"]}')
                
            except Exception as e:
                logger.error(f'Failed to send email reminder: {str(e)}')
                if 'reminder' in locals():
                    reminder.status = 'failed'
                    reminder.error_message = str(e)
                    reminder.save()
        
        # SMS
        if settings_obj.sms_enabled and recipient['phone']:
            try:
                if recipient['type'] == 'patient':
                    sms_message = f"""Appointment Reminder:

Date: {appointment.application_date.strftime('%b %d, %Y')}
Time: {appointment.appointment_time.strftime('%I:%M %p')}
Service: {appointment.service.name}
Provider: {appointment.provider.get_full_name()}

Please arrive 10 minutes early.

Physio & Nutrition Clinic"""
                else:
                    sms_message = f"""Appointment: {appointment.patient.get_full_name()}
Date: {appointment.application_date.strftime('%b %d, %Y')}
Time: {appointment.appointment_time.strftime('%I:%M %p')}
Service: {appointment.service.name}"""
                
                # Create reminder record
                from .models import AppointmentReminder
                reminder = AppointmentReminder.objects.create(
                    appointment=appointment,
                    reminder_type=reminder_type,
                    recipient_type=recipient['type'],
                    method='sms',
                    recipient_name=recipient['name'],
                    recipient_phone=recipient['phone'],
                    scheduled_for=now,
                    message_body=sms_message,
                    status='pending'
                )
                
                # Send SMS
                success = send_sms(recipient['phone'], sms_message)
                
                if success:
                    reminder.status = 'sent'
                    reminder.sent_at = now
                    reminder.save()
                    sent_count += 1
                    logger.info(f'SMS reminder sent to {recipient["phone"]}')
                else:
                    raise Exception('SMS sending failed')
                    
            except Exception as e:
                logger.error(f'Failed to send SMS reminder: {str(e)}')
                if 'reminder' in locals():
                    reminder.status = 'failed'
                    reminder.error_message = str(e)
                    reminder.save()
    
    return sent_count


@login_required
def loan_print(request, pk):
    """Render a printable loan agreement / statement"""
    loan = get_object_or_404(Loan, pk=pk)

    # Build a simple repayment history from recorded repayments
    repayments = loan.repayments.order_by('payment_date')

    context = {
        'loan': loan,
        'repayments': repayments,
        'today': timezone.now().date(),
    }
    return render(request, 'loans/loan_print.html', context)


@login_required
def nutrition_consultation_update(request, appointment_pk):
    appointment = get_object_or_404(Appointment, pk=appointment_pk)
    consultation = get_object_or_404(NutritionConsultation, appointment=appointment)
    
    if request.method == 'POST':
        form = NutritionConsultationForm(request.POST, instance=consultation)
        if form.is_valid():
            consultation = form.save(commit=False)
            if form.cleaned_data.get('consultation_completed') and not consultation.completed_at:
                consultation.completed_at = datetime.now()
            consultation.save()
            
            # Update appointment status
            appointment.status = 'completed' if consultation.consultation_completed else 'in_progress'
            appointment.save()
            
            messages.success(request, 'Nutrition consultation updated successfully!')
            return redirect('loans:appointment_detail', pk=appointment.pk)
    else:
        form = NutritionConsultationForm(instance=consultation)
    
    context = {
        'form': form,
        'appointment': appointment,
        'consultation': consultation,
    }
    return render(request, 'loans/nutrition_consultation.html', context)

@login_required
def calendar_view(request):
    # Get current date or requested date
    today = date.today()
    
    # If no specific month/year requested, try to show a month with appointments
    if not request.GET.get('year') and not request.GET.get('month'):
        # Check if there are appointments in current month
        current_month_appointments = Appointment.objects.filter(
            application_date__year=today.year,
            application_date__month=today.month
        ).exists()
        
        if not current_month_loans:
            # Find the most recent month with appointments
            recent_appointment = Appointment.objects.order_by('-application_date').first()
            if recent_appointment:
                year = recent_appointment.application_date.year
                month = recent_appointment.application_date.month
            else:
                year = today.year
                month = today.month
        else:
            year = today.year
            month = today.month
    else:
        year = int(request.GET.get('year', today.year))
        month = int(request.GET.get('month', today.month))
    
    # Ensure valid month/year
    if month < 1:
        month = 12
        year -= 1
    elif month > 12:
        month = 1
        year += 1
    
    # Get calendar data
    cal = calendar.Calendar(firstweekday=0)  # Monday = 0
    month_days = list(cal.itermonthdates(year, month))
    
    # Get appointments for the month
    month_start = date(year, month, 1)
    if month == 12:
        month_end = date(year + 1, 1, 1) - timedelta(days=1)
    else:
        month_end = date(year, month + 1, 1) - timedelta(days=1)
    
    appointments = Appointment.objects.select_related('member', 'loan_product', 'processed_by').filter(
        application_date__range=[month_start, month_end]
    ).order_by('application_date', 'created_at')
    
    # Filter by provider if user is doctor/nutritionist
    if hasattr(request.user, 'role') and request.user.role in ['doctor', 'nutritionist']:
        appointments = appointments.filter(provider=request.user)
    
    # Group appointments by date
    loans_by_date = {}
    for appointment in loans:
        date_key = appointment.application_date
        if date_key not in loans_by_date:
            loans_by_date[date_key] = []
        loans_by_date[date_key].append(appointment)
    
    # Create calendar weeks
    weeks = []
    week = []
    for day in month_days:
        if len(week) == 7:
            weeks.append(week)
            week = []
        
        day_appointments = loans_by_date.get(day, [])
        week.append({
            'date': day,
            'is_current_month': day.month == month,
            'is_today': day == today,
            'loans': day_appointments,
            'appointment_count': len(day_appointments)
        })
    
    if week:
        weeks.append(week)
    
    # Navigation dates
    prev_month = month - 1 if month > 1 else 12
    prev_year = year if month > 1 else year - 1
    next_month = month + 1 if month < 12 else 1
    next_year = year if month < 12 else year + 1
    
    # Check if this is an AJAX request for JSON data
    if request.headers.get('Accept') == 'application/json' or 'application/json' in request.headers.get('Accept', ''):
        # Return JSON data for AJAX requests
        loans_data = {}
        for date_key, day_appointments in loans_by_date.items():
            loans_data[date_key.strftime('%Y-%m-%d')] = [
                {
                    'id': apt.id,
                    'appointment_time': apt.appointment_time.strftime('%H:%M'),
                    'patient_name': apt.patient.get_full_name(),
                    'service_name': apt.service.name if apt.service else 'No Service',
                    'provider_name': apt.provider.get_full_name(),
                    'status': apt.status
                }
                for apt in day_appointments
            ]
        
        return JsonResponse({
            'year': year,
            'month': month,
            'month_name': calendar.month_name[month],
            'loans_by_date': loans_data,
            'total_appointments': appointments.count(),
        })
    
    context = {
        'year': year,
        'month': month,
        'month_name': calendar.month_name[month],
        'weeks': weeks,
        'today': today,
        'prev_month': prev_month,
        'prev_year': prev_year,
        'next_month': next_month,
        'next_year': next_year,
        'loans_by_date': loans_by_date,
        'total_appointments': appointments.count(),
    }
    
    return render(request, 'loans/calendar_view.html', context)

@login_required
def calendar_day_detail(request, year, month, day):
    """Get appointments for a specific day (AJAX endpoint)"""
    try:
        selected_date = date(year, month, day)
    except ValueError:
        return JsonResponse({'error': 'Invalid date'}, status=400)
    
    appointments = Appointment.objects.select_related('member', 'loan_product', 'processed_by').filter(
        application_date=selected_date
    ).order_by('created_at')
    
    # Filter by provider if user is doctor/nutritionist
    if hasattr(request.user, 'role') and request.user.role in ['doctor', 'nutritionist']:
        appointments = appointments.filter(provider=request.user)
    
    loans_data = []
    for appointment in loans:
        loans_data.append({
            'id': appointment.id,
            'patient_name': appointment.patient.get_full_name(),
            'patient_id': appointment.patient.patient_id,
            'service': appointment.service.name,
            'provider': f"{appointment.provider.first_name} {appointment.provider.last_name}",
            'time': appointment.appointment_time.strftime('%H:%M'),
            'duration': appointment.duration_minutes,
            'status': appointment.status,
            'status_display': appointment.get_status_display(),
            'notes': appointment.notes,
        })
    
    return JsonResponse({
        'date': selected_date.strftime('%Y-%m-%d'),
        'date_display': selected_date.strftime('%B %d, %Y'),
        'loans': loans_data
    })

@login_required
def appointment_cancel(request, pk):
    """Cancel an appointment"""
    appointment = get_object_or_404(Appointment, pk=pk)
    
    if request.method == 'POST':
        # Update appointment status to cancelled
        appointment.status = 'cancelled'
        appointment.save()
        
        messages.success(request, f'Appointment for {appointment.patient.get_full_name()} has been cancelled.')
        
        # Redirect to the referring page or appointment list
        next_url = request.POST.get('next') or request.GET.get('next')
        if next_url:
            return redirect(next_url)
        return redirect('loans:appointment_list')
    
    # For GET requests, show confirmation page
    context = {
        'appointment': appointment,
    }
    return render(request, 'loans/appointment_cancel_confirm.html', context)

@login_required
def appointment_reschedule(request, pk):
    """Reschedule an appointment"""
    appointment = get_object_or_404(Appointment, pk=pk)
    
    if request.method == 'POST':
        # Get new date and time from form
        new_date = request.POST.get('application_date')
        new_time = request.POST.get('appointment_time')
        
        if new_date and new_time:
            appointment.application_date = new_date
            appointment.appointment_time = new_time
            appointment.save()
            
            messages.success(request, f'Appointment rescheduled to {appointment.application_date} at {appointment.appointment_time}.')
            
            # Redirect to the referring page or appointment list
            next_url = request.POST.get('next') or request.GET.get('next')
            if next_url:
                return redirect(next_url)
            return redirect('loans:appointment_detail', pk=appointment.pk)
        else:
            messages.error(request, 'Please provide both date and time.')
    
    # For GET requests, show reschedule form
    context = {
        'appointment': appointment,
    }
    return render(request, 'loans/appointment_reschedule.html', context)


# ==================== AJAX-ONLY VIEWS ====================

@login_required
def appointment_create_ajax(request):
    """AJAX-only appointment creation view"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Check if request is AJAX
    if not request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'error': 'AJAX request required'}, status=400)
    
    form = AppointmentForm(request.POST)
    if form.is_valid():
        appointment = form.save(commit=False)
        appointment.created_by = request.user
        appointment.duration_minutes = appointment.service.duration_minutes
        appointment.save()
        
        from django.urls import reverse
        return JsonResponse({
            'success': True,
            'message': f'Appointment for {appointment.patient.get_full_name()} scheduled successfully!',
            'appointment_id': appointment.id,
            'redirect_url': reverse('loans:appointment_detail', kwargs={'pk': appointment.pk})
        })
    else:
        # Return form errors for client-side display
        errors = {}
        for field, error_list in form.errors.items():
            errors[field] = error_list
        
        return JsonResponse({
            'success': False,
            'errors': errors,
            'message': 'Please correct the errors below and try again.'
        }, status=400)


@login_required
def appointment_update_ajax(request, pk):
    """AJAX-only appointment update view"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Check if request is AJAX
    if not request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'error': 'AJAX request required'}, status=400)
    
    appointment = get_object_or_404(Appointment, pk=pk)
    
    if not request.user.is_staff:
        return JsonResponse({
            'success': False,
            'error': "You don't have permission to update this appointment."
        }, status=403)
    
    form = AppointmentForm(request.POST, instance=appointment)
    if form.is_valid():
        updated_appointment = form.save(commit=False)
        if updated_appointment.service and not updated_appointment.duration_minutes:
            updated_appointment.duration_minutes = updated_appointment.service.duration_minutes
        updated_appointment.save()
        
        from django.urls import reverse
        return JsonResponse({
            'success': True,
            'message': 'Appointment updated successfully!',
            'appointment_id': updated_appointment.id,
            'redirect_url': reverse('loans:appointment_detail', kwargs={'pk': updated_appointment.pk})
        })
    else:
        # Return form errors for client-side display
        errors = {}
        for field, error_list in form.errors.items():
            errors[field] = error_list
        
        return JsonResponse({
            'success': False,
            'errors': errors,
            'message': 'Please correct the errors below and try again.'
        }, status=400)


@login_required
def appointment_cancel_ajax(request, pk):
    """AJAX-only appointment cancellation view"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Check if request is AJAX
    if not request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'error': 'AJAX request required'}, status=400)
    
    appointment = get_object_or_404(Appointment, pk=pk)
    
    # Update appointment status to cancelled
    appointment.status = 'cancelled'
    appointment.save()
    
    return JsonResponse({
        'success': True,
        'message': f'Appointment for {appointment.patient.get_full_name()} has been cancelled.',
        'appointment_id': appointment.id
    })


@login_required
def appointment_reschedule_ajax(request, pk):
    """AJAX-only appointment reschedule view"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Check if request is AJAX
    if not request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'error': 'AJAX request required'}, status=400)
    
    appointment = get_object_or_404(Appointment, pk=pk)
    
    # Get new date and time from form
    new_date = request.POST.get('application_date')
    new_time = request.POST.get('appointment_time')
    
    if not new_date or not new_time:
        return JsonResponse({
            'success': False,
            'message': 'Please provide both date and time.'
        }, status=400)
    
    appointment.application_date = new_date
    appointment.appointment_time = new_time
    appointment.save()
    
    from django.urls import reverse
    return JsonResponse({
        'success': True,
        'message': f'Appointment rescheduled to {appointment.application_date} at {appointment.appointment_time}.',
        'appointment_id': appointment.id,
        'redirect_url': reverse('loans:appointment_detail', kwargs={'pk': appointment.pk})
    })


@login_required
def treatment_session_ajax(request, appointment_pk):
    """AJAX-only treatment session create/update view"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Check if request is AJAX
    if not request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'error': 'AJAX request required'}, status=400)
    
    appointment = get_object_or_404(Appointment, pk=appointment_pk)
    
    # Check if treatment session already exists
    treatment_session = getattr(appointment, 'treatment_session', None)
    
    if treatment_session:
        # Update existing session
        form = TreatmentSessionForm(request.POST, instance=treatment_session)
    else:
        # Create new session
        form = TreatmentSessionForm(request.POST)
    
    if form.is_valid():
        treatment_session = form.save(commit=False)
        treatment_session.appointment = appointment
        
        if form.cleaned_data.get('session_completed'):
            if not treatment_session.completed_at:
                treatment_session.completed_at = datetime.now()
        
        treatment_session.save()
        
        # Update appointment status
        appointment.status = 'completed' if treatment_session.session_completed else 'in_progress'
        appointment.save()
        
        from django.urls import reverse
        return JsonResponse({
            'success': True,
            'message': 'Treatment session recorded successfully!',
            'appointment_id': appointment.id,
            'redirect_url': reverse('loans:appointment_detail', kwargs={'pk': appointment.pk})
        })
    else:
        # Return form errors for client-side display
        errors = {}
        for field, error_list in form.errors.items():
            errors[field] = error_list
        
        return JsonResponse({
            'success': False,
            'errors': errors,
            'message': 'Please correct the errors below and try again.'
        }, status=400)


@login_required
def nutrition_consultation_ajax(request, appointment_pk):
    """AJAX-only nutrition consultation create/update view"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    
    # Check if request is AJAX
    if not request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        return JsonResponse({'error': 'AJAX request required'}, status=400)
    
    appointment = get_object_or_404(Appointment, pk=appointment_pk)
    
    # Check if nutrition consultation already exists
    consultation = getattr(appointment, 'nutrition_consultation', None)
    
    if consultation:
        # Update existing consultation
        form = NutritionConsultationForm(request.POST, instance=consultation)
    else:
        # Create new consultation
        form = NutritionConsultationForm(request.POST)
    
    if form.is_valid():
        consultation = form.save(commit=False)
        consultation.appointment = appointment
        
        if form.cleaned_data.get('consultation_completed'):
            if not consultation.completed_at:
                consultation.completed_at = datetime.now()
        
        consultation.save()
        
        # Update appointment status
        appointment.status = 'completed' if consultation.consultation_completed else 'in_progress'
        appointment.save()
        
        from django.urls import reverse
        return JsonResponse({
            'success': True,
            'message': 'Nutrition consultation recorded successfully!',
            'appointment_id': appointment.id,
            'redirect_url': reverse('loans:appointment_detail', kwargs={'pk': appointment.pk})
        })
    else:
        # Return form errors for client-side display
        errors = {}
        for field, error_list in form.errors.items():
            errors[field] = error_list
        
        return JsonResponse({
            'success': False,
            'errors': errors,
            'message': 'Please correct the errors below and try again.'
        }, status=400)


# SACCO Loan View Aliases (for compatibility with new URLs)
loan_list = appointment_list
loan_detail = appointment_detail
loan_create = appointment_create
loan_update = appointment_update
loan_approve = appointment_update_status
loan_reject = appointment_cancel
loan_disburse = appointment_update_status
loan_repayment = appointment_update_status

# Loan Products Management
@login_required
def loan_products(request):
    """List all loan products with filtering and statistics"""
    all_products = LoanProduct.objects.all().order_by('-created_at')
    products = all_products
    
    # Filter by category if provided
    category = request.GET.get('category')
    if category:
        products = products.filter(category=category)
    
    # Filter by status
    status = request.GET.get('status')
    if status == 'active':
        products = products.filter(is_active=True)
    elif status == 'inactive':
        products = products.filter(is_active=False)
    
    # Calculate statistics
    active_products = all_products.filter(is_active=True).count()
    inactive_products = all_products.filter(is_active=False).count()
    total_products = all_products.count()
    
    context = {
        'products': products,
        'categories': LoanProduct.LOAN_CATEGORIES,
        'selected_category': category,
        'selected_status': status,
        'active_products': active_products,
        'inactive_products': inactive_products,
        'total_products': total_products,
    }
    return render(request, 'loans/loan_products.html', context)

@login_required  
def loan_product_create(request):
    """Create new loan product"""
    if request.method == 'POST':
        form = LoanProductForm(request.POST)
        if form.is_valid():
            product = form.save(commit=False)
            product.save()
            messages.success(request, f'Loan product "{product.name}" created successfully!')
            return redirect('loans:loan_products')
    else:
        form = LoanProductForm()
    
    context = {
        'form': form,
        'title': 'Create Loan Product',
        'submit_button': 'Create Product',
    }
    return render(request, 'loans/loan_product_form.html', context)

@login_required
def loan_product_update(request, pk):
    """Update loan product"""
    product = get_object_or_404(LoanProduct, pk=pk)
    
    if request.method == 'POST':
        form = LoanProductForm(request.POST, instance=product)
        if form.is_valid():
            product = form.save()
            messages.success(request, f'Loan product "{product.name}" updated successfully!')
            return redirect('loans:loan_products')
    else:
        form = LoanProductForm(instance=product)
    
    context = {
        'form': form,
        'product': product,
        'title': 'Edit Loan Product',
        'submit_button': 'Update Product',
    }
    return render(request, 'loans/loan_product_form.html', context)

@login_required
def loan_product_delete(request, pk):
    """Delete loan product"""
    product = get_object_or_404(LoanProduct, pk=pk)
    product_name = product.name
    
    if request.method == 'POST':
        # Check if product has associated loans
        if Loan.objects.filter(loan_product=product).exists():
            messages.error(request, f'Cannot delete "{product_name}" - it has associated loans. Deactivate it instead.')
        else:
            product.delete()
            messages.success(request, f'Loan product "{product_name}" deleted successfully!')
        return redirect('loans:loan_products')
    
    context = {'product': product}
    return render(request, 'loans/loan_product_confirm_delete.html', context)

@login_required  
def loan_guarantors(request, loan_pk):
    """View loan guarantors - stub"""
    loan = get_object_or_404(Loan, pk=loan_pk)
    guarantors = LoanGuarantor.objects.filter(loan=loan)
    return render(request, 'loans/loan_guarantors.html', {'loan': loan, 'guarantors': guarantors})

@login_required
def add_guarantor(request, loan_pk):
    """Add guarantor to loan - stub"""
    messages.info(request, 'Guarantor management coming soon')
    return redirect('loans:loan_detail', pk=loan_pk)


@login_required
def add_guarantor_ajax(request, loan_pk):
    """AJAX endpoint to add a guarantor to a loan. GET -> fragment, POST -> create and return updated list."""
    loan = get_object_or_404(Loan, pk=loan_pk)
    from members.models import Member
    if request.method == 'GET':
        # Provide a small form fragment
        members = Member.objects.filter(is_active_member=True).order_by('first_name', 'last_name')
        return render(request, 'loans/add_guarantor_fragment.html', {'loan': loan, 'members': members})

    # POST -> create guarantor
    if request.method == 'POST' and request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        member_id = request.POST.get('member')
        amount = request.POST.get('guaranteed_amount')
        relationship = request.POST.get('guarantor_relationship', '')
        if not member_id or not amount:
            return JsonResponse({'success': False, 'message': 'Member and amount are required.'}, status=400)

        try:
            member = Member.objects.get(pk=member_id)
        except Member.DoesNotExist:
            return JsonResponse({'success': False, 'message': 'Selected member not found.'}, status=404)

        try:
            from decimal import Decimal
            amt = Decimal(amount)
        except Exception:
            return JsonResponse({'success': False, 'message': 'Invalid amount.'}, status=400)

        # Prevent adding same guarantor twice
        if LoanGuarantor.objects.filter(loan=loan, guarantor=member).exists():
            return JsonResponse({'success': False, 'message': 'This member is already a guarantor for this loan.'}, status=400)

        # Check member's ability to guarantee
        if hasattr(member, 'can_guarantee_loans') and not member.can_guarantee_loans:
            return JsonResponse({'success': False, 'message': 'Selected member is not allowed to guarantee loans.'}, status=400)

        # Check available guarantee capacity if field exists
        if hasattr(member, 'maximum_guarantee_amount'):
            try:
                max_cap = Decimal(member.maximum_guarantee_amount or 0)
                current_total = Decimal(member.current_guarantees_total or 0)
                if (current_total + amt) > max_cap:
                    return JsonResponse({'success': False, 'message': 'Selected member does not have enough guarantee capacity.'}, status=400)
            except Exception:
                pass

        guarantor = LoanGuarantor.objects.create(
            loan=loan,
            guarantor=member,
            guaranteed_amount=amt,
            guarantor_relationship=relationship
        )

        # Update member's current guarantees total if field exists
        if hasattr(member, 'current_guarantees_total'):
            try:
                member.current_guarantees_total = (Decimal(member.current_guarantees_total or 0) + amt)
                member.save(update_fields=['current_guarantees_total'])
            except Exception:
                pass

        # Render updated list fragment
        guarantors = LoanGuarantor.objects.filter(loan=loan)
        html = render(request, 'loans/guarantor_list_fragment.html', {'guarantors': guarantors}).content.decode('utf-8')
        return JsonResponse({'success': True, 'html': html})

    return JsonResponse({'success': False, 'message': 'Method not allowed'}, status=405)


# AJAX Views for Modals
@login_required
def loan_application_ajax(request):
    """AJAX endpoint for loan application modal"""
    if request.method == 'POST':
        try:
            from decimal import Decimal
            from django.utils import timezone
            
            # Validate required fields
            member_id = request.POST.get('member')
            loan_product_id = request.POST.get('loan_product')
            amount_str = request.POST.get('amount_requested')
            repayment_period_str = request.POST.get('repayment_period')
            
            if not member_id:
                return JsonResponse({
                    'success': False,
                    'message': 'Please select a member',
                    'errors': {'member': ['This field is required']}
                }, status=400)
            
            if not loan_product_id:
                return JsonResponse({
                    'success': False,
                    'message': 'Please select a loan product',
                    'errors': {'loan_product': ['This field is required']}
                }, status=400)
            
            if not amount_str:
                return JsonResponse({
                    'success': False,
                    'message': 'Please enter loan amount',
                    'errors': {'amount_requested': ['This field is required']}
                }, status=400)
            
            if not repayment_period_str:
                return JsonResponse({
                    'success': False,
                    'message': 'Please enter repayment period',
                    'errors': {'repayment_period': ['This field is required']}
                }, status=400)
            
            member = Member.objects.get(pk=member_id)
            loan_product = LoanProduct.objects.get(pk=loan_product_id)
            requested_amount = Decimal(amount_str)
            repayment_period = int(repayment_period_str)
            
            if requested_amount <= 0:
                return JsonResponse({
                    'success': False,
                    'message': 'Loan amount must be greater than zero',
                    'errors': {'amount_requested': ['Amount must be greater than zero']}
                }, status=400)
            
            if repayment_period <= 0:
                return JsonResponse({
                    'success': False,
                    'message': 'Repayment period must be greater than zero',
                    'errors': {'repayment_period': ['Must be at least 1 month']}
                }, status=400)
            
            # Generate loan number
            last_loan = Loan.objects.order_by('-id').first()
            if last_loan and last_loan.loan_number:
                try:
                    last_num = int(last_loan.loan_number.split('-')[1])
                    loan_number = f"LOAN-{last_num + 1:06d}"
                except (ValueError, IndexError):
                    loan_number = f"LOAN-{Loan.objects.count() + 1:06d}"
            else:
                loan_number = "LOAN-000001"
            
            # Create loan application
            loan = Loan.objects.create(
                loan_number=loan_number,
                member=member,
                loan_product=loan_product,
                requested_amount=requested_amount,
                repayment_period_months=repayment_period,
                interest_rate=loan_product.interest_rate,
                purpose=request.POST.get('purpose', 'Not specified'),
                collateral_description=request.POST.get('collateral', ''),
                processed_by=request.user,
                status='pending'
            )
            
            # Send email notification
            from transactions.emails import send_loan_application_email
            send_loan_application_email(loan, member)
            
            return JsonResponse({
                'success': True,
                'message': f'Loan application of UGX {requested_amount:,.0f} submitted successfully for {member.get_full_name()}!',
                'loan_id': loan.pk,
                'loan_number': loan.loan_number,
                'amount': float(requested_amount),
                'redirect_url': f'/loans/{loan.pk}/'
            })
            
        except Member.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Member not found. Please select a valid member.',
                'errors': {'member': ['Member not found']}
            }, status=400)
        except LoanProduct.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Loan product not found. Please select a valid loan product.',
                'errors': {'loan_product': ['Loan product not found']}
            }, status=400)
        except ValueError as e:
            return JsonResponse({
                'success': False,
                'message': 'Invalid amount or repayment period format',
                'errors': {'__all__': ['Please enter valid numbers']}
            }, status=400)
        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f"Loan application error: {error_details}")  # Log to console
            return JsonResponse({
                'success': False,
                'message': f'Error: {str(e)}',
                'errors': {'__all__': [str(e)]}
            }, status=400)
    
    return JsonResponse({
        'success': False,
        'message': 'Invalid request method',
        'errors': {'__all__': ['Invalid request method']}
    }, status=400)


@login_required
def get_loan_products_ajax(request):
    """AJAX endpoint to get list of loan products for dropdowns"""
    products = LoanProduct.objects.all().order_by('name')
    data = [
        {
            'id': p.pk,
            'name': p.name,
            'interest_rate': float(p.interest_rate) if hasattr(p, 'interest_rate') else 0,
            'max_amount': float(p.max_amount) if hasattr(p, 'max_amount') else 0,
            'text': p.name
        }
        for p in products
    ]
    return JsonResponse({'loan_products': data})


@login_required
def get_member_loans_ajax(request, member_id):
    """AJAX endpoint to get active loans for a member"""
    try:
        from members.models import Member
        member = Member.objects.get(pk=member_id)
        
        # Get active and disbursed loans
        loans = Loan.objects.filter(
            member=member,
            status__in=['disbursed', 'active']
        ).exclude(
            outstanding_balance=0
        ).order_by('-disbursement_date')
        
        data = [
            {
                'id': loan.pk,
                'loan_number': loan.loan_number,
                'outstanding_balance': float(loan.outstanding_balance),
                'monthly_installment': float(loan.monthly_installment),
                'requested_amount': float(loan.requested_amount),
            }
            for loan in loans
        ]
        return JsonResponse({'loans': data})
    except Member.DoesNotExist:
        return JsonResponse({'loans': []})


@login_required
def loan_repayment_ajax(request):
    """AJAX endpoint for loan repayment modal"""
    if request.method == 'POST':
        try:
            from decimal import Decimal
            from django.utils import timezone
            from members.models import Member
            from transactions.models import Transaction
            
            # Validate required fields
            member_id = request.POST.get('member')
            loan_id = request.POST.get('loan')
            amount_str = request.POST.get('amount')
            
            if not loan_id:
                return JsonResponse({
                    'success': False,
                    'message': 'Please select a loan',
                    'errors': {'loan': ['This field is required']}
                }, status=400)
            
            if not amount_str:
                return JsonResponse({
                    'success': False,
                    'message': 'Please enter repayment amount',
                    'errors': {'amount': ['This field is required']}
                }, status=400)
            
            loan = Loan.objects.get(pk=loan_id)
            if member_id:
                member = Member.objects.get(pk=member_id)
                if loan.member_id != member.id:
                    return JsonResponse({
                        'success': False,
                        'message': 'Selected loan does not belong to the selected member.',
                        'errors': {'loan': ['Loan and member do not match']}
                    }, status=400)
            else:
                member = loan.member

            amount = Decimal(amount_str)
            
            if amount <= 0:
                return JsonResponse({
                    'success': False,
                    'message': 'Repayment amount must be greater than zero',
                    'errors': {'amount': ['Amount must be greater than zero']}
                }, status=400)
            
            if amount > loan.outstanding_balance:
                return JsonResponse({
                    'success': False,
                    'message': f'Repayment amount cannot exceed outstanding balance of UGX {loan.outstanding_balance:,.0f}',
                    'errors': {'amount': [f'Cannot exceed UGX {loan.outstanding_balance:,.0f}']}
                }, status=400)
            
            # Generate transaction number
            last_transaction = Transaction.objects.order_by('-id').first()
            if last_transaction and last_transaction.transaction_number:
                try:
                    last_num = int(last_transaction.transaction_number.split('-')[1])
                    transaction_number = f"TXN-{last_num + 1:08d}"
                except (ValueError, IndexError):
                    transaction_number = f"TXN-{Transaction.objects.count() + 1:08d}"
            else:
                transaction_number = "TXN-00000001"
            
            # Create repayment transaction and link it to the loan
            # Check if repayment should be taken from a savings account
            savings_account = None
            sa_id = request.POST.get('from_savings_account') or request.POST.get('savings_account')
            if sa_id:
                try:
                    savings_account = SavingsAccount.objects.get(pk=int(sa_id), member=member)
                except Exception:
                    return JsonResponse({'success': False, 'message': 'Selected savings account not found for member.'}, status=400)

            # If coming from savings, validate balance
            if savings_account and (savings_account.current_balance or 0) < amount:
                return JsonResponse({'success': False, 'message': 'Insufficient funds in selected savings account.'}, status=400)

            # Build notes JSON
            notes_obj = {}
            try:
                notes_obj = json.loads(request.POST.get('notes', '') or '{}')
            except Exception:
                notes_obj = {'notes_text': request.POST.get('notes', '')}
            if savings_account:
                notes_obj.update({'account_id': int(savings_account.pk), 'account_number': savings_account.account_number})
            notes_json = json.dumps(notes_obj)

            transaction = Transaction.objects.create(
                transaction_number=transaction_number,
                member=member,
                related_loan=loan,
                transaction_type='loan_repayment',
                amount=amount,
                payment_method=request.POST.get('payment_method', 'cash') if not savings_account else 'internal_transfer',
                reference_number=request.POST.get('reference_number', ''),
                description=f'Loan repayment for {loan.loan_number}',
                notes=notes_json,
                savings_account=savings_account if savings_account else None,
                transaction_date=timezone.now().date(),
                processed_by=request.user,
                balance_before=loan.outstanding_balance,
                balance_after=loan.outstanding_balance - amount,
                status='completed'
            )
            
            # Update loan balances using outstanding balance formula
            loan.total_paid += amount
            loan.outstanding_balance = max(loan.total_payable - loan.total_paid, Decimal('0'))
            
            # Check if loan is fully paid
            is_completed = False
            if loan.outstanding_balance == 0:
                loan.status = 'completed'
                loan.actual_completion_date = timezone.now().date()
                is_completed = True
            # If repayment came from a savings account, debit it
            if savings_account:
                savings_account.current_balance = (savings_account.current_balance or 0) - amount
                savings_account.available_balance = (savings_account.available_balance or 0) - amount
                savings_account.save()
            # Note: Keep 'disbursed' status - don't change to 'active'
            # Both 'disbursed' and 'active' are treated as active loans
            
            loan.save()
            
            # Send email notifications
            from transactions.emails import send_loan_repayment_email, send_loan_completion_email
            send_loan_repayment_email(loan, transaction, member)
            
            # If loan is completed, send completion email
            if is_completed:
                send_loan_completion_email(loan, member)
            
            return JsonResponse({
                'success': True,
                'message': f'UGX {amount:,.0f} repayment recorded successfully for {member.get_full_name()}!',
                'transaction_id': transaction.pk,
                'loan_id': loan.pk,
                'new_balance': float(loan.outstanding_balance),
                'is_completed': is_completed,
                'redirect_url': f'/loans/{loan.pk}/'
            })
            
        except Member.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Member not found. Please select a valid member.',
                'errors': {'member': ['Member not found']}
            }, status=400)
        except Loan.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Loan not found. Please select a valid loan.',
                'errors': {'loan': ['Loan not found']}
            }, status=400)
        except ValueError as e:
            return JsonResponse({
                'success': False,
                'message': 'Invalid repayment amount format',
                'errors': {'__all__': ['Please enter a valid number']}
            }, status=400)
        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f"Loan repayment error: {error_details}")  # Log to console
            return JsonResponse({
                'success': False,
                'message': f'Error: {str(e)}',
                'errors': {'__all__': [str(e)]}
            }, status=400)
    
    return JsonResponse({
        'success': False,
        'message': 'Invalid request method',
        'errors': {'__all__': ['Invalid request method']}
    }, status=400)


# Loan Dashboard
@login_required
def loan_dashboard(request):
    """Comprehensive loan management dashboard"""
    from django.db.models import Sum, Count, Q
    from transactions.models import Transaction
    
    # Loan statistics
    pending_loans = Loan.objects.filter(status='pending').count()
    approved_loans = Loan.objects.filter(status='approved').count()
    active_loans = Loan.objects.filter(status__in=['active', 'disbursed']).count()
    completed_loans = Loan.objects.filter(status='completed').count()
    overdue_loans = Loan.objects.filter(
        status__in=['active', 'disbursed'],
        expected_completion_date__lt=timezone.now().date()
    ).count()
    rejected_loans = Loan.objects.filter(status='rejected').count()
    defaulted_loans = Loan.objects.filter(status='defaulted').count()
    total_loans = Loan.objects.count()
    
    # Financial statistics
    total_disbursed = Loan.objects.filter(
        status__in=['disbursed', 'active', 'completed']
    ).aggregate(total=Sum('approved_amount'))['total'] or 0
    
    total_repaid = Loan.objects.aggregate(total=Sum('total_paid'))['total'] or 0
    
    total_outstanding = Loan.objects.filter(
        status__in=['disbursed', 'active']
    ).aggregate(total=Sum('outstanding_balance'))['total'] or 0
    
    # Recent loan applications (allow simple dashboard filtering via GET)
    recent_qs = Loan.objects.select_related('member', 'loan_product', 'processed_by').order_by('-application_date', '-created_at')
    q = request.GET.get('q')
    status = request.GET.get('status')
    product = request.GET.get('product')
    from django.db.models import Q
    if q:
        q = q.strip()
        recent_qs = recent_qs.filter(
            Q(member__first_name__icontains=q) |
            Q(member__last_name__icontains=q) |
            Q(member__member_number__icontains=q) |
            Q(loan_number__icontains=q)
        )
    if status:
        recent_qs = recent_qs.filter(status__iexact=status)
    if product:
        try:
            recent_qs = recent_qs.filter(loan_product__pk=int(product))
        except Exception:
            pass
    recent_loans = recent_qs[:10]

    # All loans that have been disbursed (including active and completed repayment states)
    disbursed_loans = Loan.objects.filter(
        status__in=['disbursed', 'active', 'completed']
    ).select_related('member', 'loan_product').order_by('-disbursement_date')
    
    # Loans pending approval
    pending_approval = Loan.objects.filter(
        status='pending'
    ).select_related('member', 'loan_product').order_by('-application_date')[:5]
    
    # Loans ready for disbursement
    ready_to_disburse = Loan.objects.filter(
        status='approved'
    ).select_related('member', 'loan_product').order_by('-approval_date')[:5]

    # Available loan products
    loan_products = LoanProduct.objects.all().order_by('name')
    # --- Build per-month activity for current year (months with activity only) ---
    from django.db.models.functions import ExtractMonth
    import json, datetime
    now = datetime.date.today()
    current_year = now.year

    # Repayments per month (principal and interest)
    repayments_qs = LoanRepayment.objects.filter(payment_date__year=current_year)
    repayments_by_month = repayments_qs.annotate(month=ExtractMonth('payment_date')).values('month').annotate(
        principal=Sum('principal_amount'),
        interest=Sum('interest_amount'),
        total=Sum('amount')
    ).order_by('month')

    # Disbursements per month (approved_amount on disbursement_date)
    disbursed_qs = Loan.objects.filter(disbursement_date__year=current_year, status__in=['disbursed','active'])
    disbursed_by_month = disbursed_qs.annotate(month=ExtractMonth('disbursement_date')).values('month').annotate(
        disbursed=Sum('approved_amount')
    ).order_by('month')

    # Collect months that have either repayments, disbursements, or any active loan during that month
    months_set = set()
    repayments_map = {}
    for r in repayments_by_month:
        m = int(r['month'])
        months_set.add(m)
        repayments_map[m] = {
            'principal': float(r['principal'] or 0),
            'interest': float(r['interest'] or 0),
            'total': float(r['total'] or 0)
        }

    disbursed_map = {}
    for d in disbursed_by_month:
        m = int(d['month'])
        months_set.add(m)
        disbursed_map[m] = float(d['disbursed'] or 0)

    # Also include months where loans are active (disbursement -> expected completion overlap current year)
    active_qs = Loan.objects.filter(status__in=['disbursed', 'active'], disbursement_date__isnull=False)
    from dateutil.relativedelta import relativedelta
    for loan in active_qs:
        sd = loan.disbursement_date
        ed = loan.expected_completion_date or sd
        if sd.year > current_year or ed.year < current_year:
            # no overlap with current year
            continue
        # clamp to current year
        start = max(sd, datetime.date(current_year, 1, 1))
        end = min(ed, datetime.date(current_year, 12, 31))
        cur = start.replace(day=1)
        while cur <= end:
            months_set.add(cur.month)
            # advance one month
            cur_year = cur.year + (cur.month // 12)
            cur_month = (cur.month % 12) + 1
            cur = datetime.date(cur_year, cur_month, 1)

    months_sorted = sorted(list(months_set))

    month_labels = []
    principal_cum = []
    interest_cum = []
    balance_series = []
    total_cost_series = []

    cum_principal = 0.0
    cum_interest = 0.0
    total_principal = float(total_disbursed or 0)

    import calendar
    for m in months_sorted:
        month_labels.append(f"{calendar.month_abbr[m]} {current_year}")
        rp = repayments_map.get(m, {'principal':0.0,'interest':0.0})
        dis = disbursed_map.get(m, 0.0)

        # assume disbursements increase principal outstanding
        # but balance for dashboard: starting principal minus cumulative principal paid
        cum_principal += float(rp.get('principal', 0.0))
        cum_interest += float(rp.get('interest', 0.0))

        principal_cum.append(round(cum_principal))
        interest_cum.append(round(cum_interest))
        balance_series.append(round(max(0.0, total_principal - cum_principal)))
        total_cost_series.append(round(cum_principal + cum_interest))

    # Provide JSON-serializable arrays to template (use safe dumps in template)
    chart_month_labels_json = json.dumps(month_labels)
    chart_principal_cum_json = json.dumps(principal_cum)
    chart_interest_cum_json = json.dumps(interest_cum)
    chart_balance_json = json.dumps(balance_series)
    chart_total_cost_json = json.dumps(total_cost_series)

    context = {
        'pending_loans': pending_loans,
        'approved_loans': approved_loans,
        'active_loans': active_loans,
        'completed_loans': completed_loans,
        'overdue_loans': overdue_loans,
        'rejected_loans': rejected_loans,
        'defaulted_loans': defaulted_loans,
        'total_loans': total_loans,
        'loan_status_labels': json.dumps(['Pending', 'Approved', 'Active', 'Completed', 'Rejected', 'Defaulted']),
        'loan_status_data': json.dumps([pending_loans, approved_loans, active_loans, completed_loans, rejected_loans, defaulted_loans]),
        'total_disbursed': total_disbursed,
        'total_repaid': total_repaid,
        'total_outstanding': total_outstanding,
        'recent_loans': recent_loans,
        'disbursed_loans': disbursed_loans,
        'pending_approval': pending_approval,
        'ready_to_disburse': ready_to_disburse,
        'loan_products': loan_products,
        'chart_month_labels': chart_month_labels_json,
        'chart_principal_cum': chart_principal_cum_json,
        'chart_interest_cum': chart_interest_cum_json,
        'chart_balance': chart_balance_json,
        'chart_total_cost': chart_total_cost_json,
    }
    return render(request, 'loans/loan_dashboard.html', context)


# Create aliases for loan views to match URL patterns
loan_list = appointment_list
loan_create = appointment_create
loan_detail = appointment_detail
loan_update = appointment_update

# Stub implementations for loan actions
@login_required
def loan_approve(request, pk):
    """Approve a loan application"""
    from decimal import Decimal
    loan = get_object_or_404(Loan, pk=pk)
    
    # If this is an AJAX GET, return the modal HTML only
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.GET.get('ajax')
    if request.method == 'GET' and is_ajax:
        return render(request, 'loans/loan_approve_modal.html', {'loan': loan})

    if request.method == 'POST':
        # Get approved amount from form (can differ from requested)
        approved_amount = Decimal(request.POST.get('approved_amount', loan.requested_amount))
        approval_notes = request.POST.get('approval_notes', '')
        
        # Validate product/member requirements before approving
        errors = []
        prod = loan.loan_product
        member = loan.member

        # Shares requirement
        try:
            member_shares = int(getattr(member, 'total_shares', 0) or 0)
        except Exception:
            member_shares = 0
        if getattr(prod, 'minimum_shares_required', None) and member_shares < prod.minimum_shares_required:
            errors.append(f"Member has {member_shares} shares but product requires at least {prod.minimum_shares_required} shares.")

        # Savings requirement
        try:
            member_savings = Decimal(getattr(member, 'total_savings', 0) or 0)
        except Exception:
            member_savings = Decimal('0')
        if getattr(prod, 'minimum_savings_required', None) and member_savings < prod.minimum_savings_required:
            errors.append(f"Member savings UGX {member_savings:,.2f} is less than required UGX {prod.minimum_savings_required:,.2f}.")

        # Guarantors requirement
        if getattr(prod, 'requires_guarantors', False):
            from .models import LoanGuarantor
            accepted_guarantors = LoanGuarantor.objects.filter(loan=loan, status='accepted').count()
            if accepted_guarantors < getattr(prod, 'number_of_guarantors', 0):
                errors.append(f"Requires {prod.number_of_guarantors} accepted guarantors; only {accepted_guarantors} accepted.")

        # Collateral requirement
        if getattr(prod, 'requires_collateral', False):
            if not loan.collateral_description or (getattr(loan, 'collateral_value', 0) or 0) <= 0:
                errors.append("Collateral is required by this product but not provided or has zero value.")

        if errors:
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.POST.get('ajax'):
                return JsonResponse({'success': False, 'errors': errors}, status=400)
            for e in errors:
                messages.error(request, e)
            return redirect('loans:loan_detail', pk=pk)
        
        loan.status = 'approved'
        loan.approved_by = request.user
        loan.approval_date = timezone.now().date()
        loan.approved_amount = approved_amount
        
        # Save the approved loan and let the model compute loan totals with monthly interest.
        # Loan.save() now uses the configured interest method and monthly interest rate.
        if approval_notes:
            loan.notes = (loan.notes or '') + f'\n\nApproval Notes: {approval_notes}'

        loan.save()

        # Set expected completion date approximately with 30-day months
        if loan.approval_date:
            loan.expected_completion_date = loan.approval_date + timedelta(days=loan.repayment_period_months * 30)
            loan.save(update_fields=['expected_completion_date'])
        messages.success(request, f'Loan {loan.loan_number} approved for UGX {approved_amount:,.0f}!')
        # If AJAX POST, return JSON so frontend can update without full redirect
        if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.POST.get('ajax'):
            from django.urls import reverse
            return JsonResponse({'success': True, 'redirect': reverse('loans:loan_detail', args=[pk]), 'message': f'Loan {loan.loan_number} approved.'})
        return redirect('loans:loan_detail', pk=pk)
    
    return render(request, 'loans/loan_approve.html', {'loan': loan})


@login_required
def loan_reject(request, pk):
    """Reject a loan application"""
    loan = get_object_or_404(Loan, pk=pk)
    if request.method == 'POST':
        reason = request.POST.get('reason', 'Not specified')
        details = request.POST.get('details', '')
        
        loan.status = 'rejected'
        
        # Combine reason and details
        full_reason = reason
        if details:
            full_reason += f': {details}'
        
        # Store in notes field if rejection_reason doesn't exist
        if hasattr(loan, 'rejection_reason'):
            loan.rejection_reason = full_reason
        else:
            loan.notes = (loan.notes or '') + f'\n\nRejection Reason: {full_reason}'
        
        loan.save()
        messages.warning(request, f'Loan {loan.loan_number} has been rejected.')
        return redirect('loans:loan_detail', pk=pk)
    return render(request, 'loans/loan_reject.html', {'loan': loan})


@login_required
def loan_disburse(request, pk):
    """Disburse an approved loan"""
    loan = get_object_or_404(Loan, pk=pk)
    from decimal import Decimal
    if loan.status != 'approved':
        messages.error(request, 'Only approved loans can be disbursed.')
        return redirect('loans:loan_detail', pk=pk)
    
    if request.method == 'GET':
        # Check if this is an AJAX request for the modal
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return render(request, 'loans/loan_disburse_modal.html', {'loan': loan})
        # Otherwise render full page (for non-AJAX requests)
        return render(request, 'loans/loan_disburse.html', {'loan': loan})
    
    if request.method == 'POST':
        from transactions.models import Transaction
        
        # Validate loan product requirements before disbursing
        errors = []
        prod = loan.loan_product
        member = loan.member

        # Shares requirement
        try:
            member_shares = int(getattr(member, 'total_shares', 0) or 0)
        except Exception:
            member_shares = 0
        if prod.minimum_shares_required and member_shares < prod.minimum_shares_required:
            errors.append(f"Member has {member_shares} shares but product requires at least {prod.minimum_shares_required} shares.")

        # Savings requirement
        try:
            member_savings = Decimal(getattr(member, 'total_savings', 0) or 0)
        except Exception:
            member_savings = Decimal('0')
        if prod.minimum_savings_required and member_savings < prod.minimum_savings_required:
            errors.append(f"Member savings UGX {member_savings:,.2f} is less than required UGX {prod.minimum_savings_required:,.2f}.")

        # Guarantors requirement
        if prod.requires_guarantors:
            from .models import LoanGuarantor
            accepted_guarantors = LoanGuarantor.objects.filter(loan=loan, status='accepted').count()
            if accepted_guarantors < prod.number_of_guarantors:
                errors.append(f"Requires {prod.number_of_guarantors} accepted guarantors; only {accepted_guarantors} accepted.")

        # Collateral requirement
        if prod.requires_collateral:
            if not loan.collateral_description or (getattr(loan, 'collateral_value', 0) or 0) <= 0:
                errors.append("Collateral is required by this product but not provided or has zero value.")

        if errors:
            # If AJAX, return json with errors
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.POST.get('ajax'):
                return JsonResponse({'success': False, 'errors': errors}, status=400)

            for e in errors:
                messages.error(request, e)
            return redirect('loans:loan_detail', pk=pk)

        def fail(message):
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.POST.get('ajax'):
                return JsonResponse({'success': False, 'message': message}, status=400)
            messages.error(request, message)
            return redirect('loans:loan_detail', pk=pk)

        # 'new' opens a savings account for the member; 'external' (or blank) pays out directly
        sa_id = (request.POST.get('disbursement_account') or request.POST.get('savings_account') or '').strip()
        if sa_id and sa_id not in ('new', 'external') and not (
            sa_id.isdigit() and SavingsAccount.objects.filter(pk=int(sa_id), member=member, status='active').exists()
        ):
            return fail('The selected savings account was not found or is not active.')

        try:
            from django.db import transaction as db_transaction
            with db_transaction.atomic():
                disbursement_account = None
                if sa_id == 'new':
                    from members.views import _ensure_member_savings_account
                    disbursement_account = _ensure_member_savings_account(member, created_by=request.user, for_update=True)
                elif sa_id and sa_id != 'external':
                    disbursement_account = SavingsAccount.objects.select_for_update().get(pk=int(sa_id), member=member)

                loan.status = 'disbursed'
                loan.disbursed_by = request.user
                loan.disbursement_date = timezone.now().date()
                loan.outstanding_balance = loan.total_payable
                loan.save()

                last_transaction = Transaction.objects.order_by('-id').first()
                if last_transaction and last_transaction.transaction_number:
                    try:
                        last_num = int(last_transaction.transaction_number.split('-')[1])
                        transaction_number = f"TXN-{last_num + 1:08d}"
                    except (ValueError, IndexError):
                        transaction_number = f"TXN-{Transaction.objects.count() + 1:08d}"
                else:
                    transaction_number = "TXN-00000001"

                raw_notes = request.POST.get('disbursement_notes') or request.POST.get('notes') or ''
                try:
                    notes_obj = json.loads(raw_notes or '{}')
                    if not isinstance(notes_obj, dict):
                        notes_obj = {'notes_text': raw_notes}
                except Exception:
                    notes_obj = {'notes_text': raw_notes}
                if disbursement_account:
                    notes_obj.update({'account_id': int(disbursement_account.pk), 'account_number': disbursement_account.account_number})

                amount = loan.approved_amount
                balance_before = (disbursement_account.current_balance or 0) if disbursement_account else 0
                transaction = Transaction.objects.create(
                    transaction_number=transaction_number,
                    member=member,
                    transaction_type='loan_disbursement',
                    amount=amount,
                    payment_method='internal_transfer' if disbursement_account else request.POST.get('disbursement_method', 'bank_transfer'),
                    reference_number=request.POST.get('reference_number', '').strip(),
                    description=f'Loan disbursement for {loan.loan_number}',
                    transaction_date=timezone.now().date(),
                    processed_by=request.user,
                    status='completed',
                    notes=json.dumps(notes_obj),
                    savings_account=disbursement_account,
                    related_loan=loan,
                    balance_before=balance_before,
                    balance_after=balance_before + amount if disbursement_account else 0,
                )

                if disbursement_account:
                    disbursement_account.current_balance = (disbursement_account.current_balance or 0) + amount
                    disbursement_account.available_balance = (disbursement_account.available_balance or 0) + amount
                    disbursement_account.save()

            from transactions.emails import send_loan_disbursement_email
            send_loan_disbursement_email(loan, transaction, member)

            success_message = f'Loan {loan.loan_number} disbursed successfully!'
            if disbursement_account:
                success_message += f' UGX {amount:,.0f} credited to account {disbursement_account.account_number}.'

            if request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.POST.get('ajax'):
                return JsonResponse({
                    'success': True,
                    'message': success_message,
                    'redirect': f'/loans/{loan.pk}/'
                })

            messages.success(request, success_message)
            return redirect('loans:loan_detail', pk=pk)

        except Exception as e:
            import traceback
            print(f"Loan disbursement error: {traceback.format_exc()}")
            return fail(f'Error disbursing loan: {str(e)}')

@login_required
def loan_repayment(request, pk):
    """View for loan repayment page (non-AJAX)"""
    loan = get_object_or_404(Loan, pk=pk)
    from transactions.models import Transaction
    
    repayments = Transaction.objects.filter(
        member=loan.member,
        transaction_type='loan_repayment',
        description__icontains=loan.loan_number
    ).order_by('-transaction_date')
    
    context = {
        'loan': loan,
        'repayments': repayments
    }
    return render(request, 'loans/loan_repayments.html', context)
