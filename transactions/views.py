from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q, Sum
from django.http import JsonResponse, HttpResponse
from django.db import transaction
from django.utils import timezone
from datetime import date, datetime, timedelta
from decimal import Decimal
from .models import Transaction, ShareTransaction, SavingsAccount
from .forms import InvoiceForm, InvoiceLineItemFormSet, PaymentForm, InsuranceClaimForm, PaymentPlanForm, DividendForm
from .models import Dividend, DividendPayout
from members.models import Member
from loans.models import Loan, LoanProduct
# Legacy compatibility aliases  
Invoice = Transaction
InvoiceLineItem = ShareTransaction
Payment = Transaction
InsuranceClaim = Transaction
PaymentPlan = Transaction
Patient = Member
Appointment = Loan
Service = LoanProduct
from clinic_system.pagination_utils import paginate_queryset
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet
import io
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.conf import settings
from django.urls import reverse

@login_required
def transactions_dashboard(request):
    from django.utils import timezone
    from django.db.models import Count
    
    # Calculate key metrics
    today = timezone.now().date()
    current_month = today.replace(day=1)
    
    # Monthly revenue
    monthly_revenue = Payment.objects.filter(
        status='completed', 
        transaction_date__gte=current_month
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    # Outstanding amount (sent + overdue invoices)
    outstanding_amount = Invoice.objects.filter(
        status__in=['sent', 'overdue']
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    # Daily payments
    daily_payments = Payment.objects.filter(
        status='completed',
        transaction_date=today
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    # Overdue count
    overdue_count = Invoice.objects.filter(status='overdue').count()
    
    # Combined recent and draft invoices (last 15)
    all_invoices = Invoice.objects.select_related('member').order_by('-created_at')[:15]
    
    # Payment methods summary for current month
    payment_methods_data = Payment.objects.filter(
        status='completed',
        transaction_date__gte=current_month
    ).values('payment_method').annotate(
        total=Sum('amount')
    ).order_by('-total')
    
    # Overdue invoices
    overdue_invoices = Invoice.objects.filter(status='overdue').select_related('member')[:5]
    
    # Insurance claims summary
    insurance_claims_summary = {
        'pending': InsuranceClaim.objects.filter(status='pending').count(),
        'approved': InsuranceClaim.objects.filter(status='approved').count(),
        'processing': InsuranceClaim.objects.filter(status='processing').count(),
        'denied': InsuranceClaim.objects.filter(status='denied').count(),
    }
    
    # Revenue chart data (last 6 months)
    import json
    revenue_chart_labels = []
    revenue_chart_data = []
    for i in range(5, -1, -1):
        month_date = (current_month - timedelta(days=32*i)).replace(day=1)
        next_month = (month_date + timedelta(days=32)).replace(day=1)
        
        month_revenue = Payment.objects.filter(
            status='completed',
            transaction_date__gte=month_date,
            transaction_date__lt=next_month
        ).aggregate(Sum('amount'))['amount__sum'] or 0
        
        revenue_chart_labels.append(month_date.strftime('%b %Y'))
        revenue_chart_data.append(float(month_revenue))
    
    # Active members for invoice creation
    active_patients = Patient.objects.filter(is_active_member=True).order_by('first_name', 'last_name')

    # Total transactions metric (capture all transactions)
    total_transactions = Transaction.objects.count()
    
    context = {
        'monthly_revenue': monthly_revenue,
        'outstanding_amount': outstanding_amount,
        'daily_payments': daily_payments,
        'overdue_count': overdue_count,
        'recent_invoices': all_invoices,  # Combined recent and draft
        'total_transactions': total_transactions,
        'payment_methods_data': payment_methods_data,
        'overdue_invoices': overdue_invoices,
        'insurance_claims_summary': insurance_claims_summary,
        'revenue_chart_labels': json.dumps(revenue_chart_labels),
        'revenue_chart_data': json.dumps(revenue_chart_data),
        'active_patients': active_patients,
        'modal_active_patients': active_patients,
    }
    return render(request, 'transactions/transactions_dashboard.html', context)

@login_required
def invoice_create_for_patient(request):
    """Create a new invoice directly for a selected patient"""
    if request.method == 'POST':
        patient_id = request.POST.get('patient_id')
        if patient_id:
            patient = get_object_or_404(Patient, pk=patient_id)
            
            # Generate invoice number
            last_invoice = Invoice.objects.order_by('-id').first()
            if last_invoice and last_invoice.invoice_number:
                try:
                    last_number = int(last_invoice.invoice_number.split('-')[1])
                    invoice_number = f"INV-{last_number + 1:06d}"
                except (ValueError, IndexError):
                    invoice_count = Invoice.objects.count()
                    invoice_number = f"INV-{invoice_count + 1:06d}"
            else:
                invoice_number = "INV-000001"
            
            # Create draft invoice
            from django.utils import timezone
            due_date = timezone.now().date() + timedelta(days=30)
            
            invoice = Invoice.objects.create(
                invoice_number=invoice_number,
                patient=patient,
                due_date=due_date,
                status='draft',
                subtotal=0,
                tax_rate=0,
                tax_amount=0,
                discount_amount=0,
                total_amount=0,
                notes=f'Invoice created directly for {patient.get_full_name()} on {timezone.now().date()}',
                created_by=request.user,
            )
            
            messages.success(request, f'Draft invoice {invoice_number} created for {patient.get_full_name()}. You can now add services.')
            
            # Handle AJAX request
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': True,
                    'message': f'Draft invoice {invoice_number} created successfully!',
                    'invoice_number': invoice_number,
                    'invoice_id': invoice.pk,
                    'redirect_url': f'/billing/invoices/{invoice.pk}/edit/'
                })
            
            return redirect('transactions:invoice_edit', pk=invoice.pk)
        else:
            messages.error(request, 'Please select a patient.')
            
            # Handle AJAX request for error
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': False,
                    'message': 'Please select a patient.'
                })
    
    return redirect('transactions:transactions_dashboard')

@login_required
def invoice_create_ajax(request):
    """AJAX-only endpoint to create a new invoice header via modal.
    Returns JSON and rejects non-AJAX GETs."""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)

    post_data = request.POST.copy()
    if not post_data.get('tax_rate'):
        post_data['tax_rate'] = '0'
    if not post_data.get('discount_amount'):
        post_data['discount_amount'] = '0'
    form = InvoiceForm(post_data)
    if form.is_valid():
        try:
            with transaction.atomic():
                invoice = form.save(commit=False)
                invoice.created_by = request.user

                # Generate invoice number
                last_invoice = Invoice.objects.order_by('-id').first()
                if last_invoice and last_invoice.invoice_number:
                    try:
                        last_number = int(last_invoice.invoice_number.split('-')[1])
                        invoice.invoice_number = f"INV-{last_number + 1:06d}"
                    except (ValueError, IndexError):
                        invoice.invoice_number = f"INV-{Invoice.objects.count() + 1:06d}"
                else:
                    invoice.invoice_number = "INV-000001"

                invoice.subtotal = invoice.subtotal or 0
                invoice.tax_rate = invoice.tax_rate or 0
                invoice.tax_amount = invoice.tax_amount or 0
                invoice.discount_amount = invoice.discount_amount or 0
                invoice.total_amount = invoice.total_amount or 0
                invoice.status = invoice.status or 'draft'

                invoice.save()

                # No line items handled here; follow-up happens on edit page

                # Respond based on request type
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({
                        'success': True,
                        'invoice_id': invoice.pk,
                        'invoice_number': invoice.invoice_number,
                        'redirect_url': "/billing/invoices/"
                    })
                else:
                    return redirect('transactions:invoice_edit', pk=invoice.pk)
        except Exception as e:
            return JsonResponse({'success': False, 'errors': {'__all__': [str(e)]}}, status=400)

    # Return validation errors
    return JsonResponse({'success': False, 'errors': form.errors}, status=400)

@login_required
def invoice_create_full_ajax(request):
    """Create invoice header and multiple line items in one AJAX POST."""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)

    post_data = request.POST.copy()
    if not post_data.get('tax_rate'):
        post_data['tax_rate'] = '0'
    if not post_data.get('discount_amount'):
        post_data['discount_amount'] = '0'

    header_form = InvoiceForm(post_data)
    if not header_form.is_valid():
        return JsonResponse({'success': False, 'errors': header_form.errors}, status=400)

    # Parse dynamic line items from fields: items-<idx>-service, description, quantity, unit_price
    items = []
    idx = 0
    while True:
        svc = post_data.get(f'items-{idx}-service')
        desc = post_data.get(f'items-{idx}-description')
        qty = post_data.get(f'items-{idx}-quantity')
        price = post_data.get(f'items-{idx}-unit_price')
        if svc is None and desc is None and qty is None and price is None:
            break
        # Only add if service or description is provided
        if (svc or desc) and qty and price:
            items.append({
                'service': svc,
                'description': desc or '',
                'quantity': qty,
                'unit_price': price,
            })
        idx += 1

    if not items:
        return JsonResponse({'success': False, 'errors': {'__all__': ['Please add at least one line item.']}}, status=400)

    try:
        with transaction.atomic():
            invoice = header_form.save(commit=False)
            invoice.created_by = request.user

            # Generate invoice number
            last_invoice = Invoice.objects.order_by('-id').first()
            if last_invoice and last_invoice.invoice_number:
                try:
                    last_number = int(last_invoice.invoice_number.split('-')[1])
                    invoice.invoice_number = f"INV-{last_number + 1:06d}"
                except (ValueError, IndexError):
                    invoice.invoice_number = f"INV-{Invoice.objects.count() + 1:06d}"
            else:
                invoice.invoice_number = "INV-000001"

            # Ensure numeric defaults
            invoice.subtotal = 0
            invoice.tax_amount = 0
            invoice.total_amount = 0
            if not invoice.status:
                invoice.status = 'draft'
            invoice.save()

            # Create line items
            for it in items:
                service = None
                if it['service']:
                    try:
                        service = Service.objects.get(pk=it['service'])
                    except Service.DoesNotExist:
                        service = None
                InvoiceLineItem.objects.create(
                    invoice=invoice,
                    service=service,
                    description=it['description'],
                    quantity=int(float(it['quantity'])),
                    unit_price=float(it['unit_price'])
                )

            # Calculate totals
            invoice.calculate_totals()

            return JsonResponse({
                'success': True,
                'invoice_id': invoice.pk,
                'invoice_number': invoice.invoice_number,
                'redirect_url': "/billing/invoices/"
            })
    except Exception as e:
        return JsonResponse({'success': False, 'errors': {'__all__': [str(e)]}}, status=400)

@login_required
def invoice_list(request):
    # Get all invoices for statistics (before filtering)
    all_invoices = Invoice.objects.select_related('member').all()
    
    # Calculate invoice statistics
    from django.db.models import Sum, Count, Q
    from datetime import date
    
    stats = {
        'total_invoices': all_invoices.count(),
        'total_amount': all_invoices.aggregate(total=Sum('total_amount'))['total'] or 0,
        'draft_count': all_invoices.filter(status='draft').count(),
        'sent_count': all_invoices.filter(status='sent').count(),
        'paid_count': all_invoices.filter(status='paid').count(),
        'overdue_count': all_invoices.filter(status='overdue').count(),
        'cancelled_count': all_invoices.filter(status='cancelled').count(),
    }
    
    # Calculate paid and outstanding amounts
    paid_amount = 0
    outstanding_amount = 0
    
    for invoice in all_invoices:
        if invoice.status == 'paid':
            paid_amount += invoice.total_amount
        elif invoice.status in ['sent', 'overdue']:
            balance_due = invoice.get_balance_due()
            outstanding_amount += balance_due
    
    stats['paid_amount'] = paid_amount
    stats['outstanding_amount'] = outstanding_amount
    
    # Now filter invoices for the list display
    invoices = all_invoices
    
    # Filter by status
    status_filter = request.GET.get('status')
    if status_filter:
        invoices = invoices.filter(status=status_filter)
    
    # Search functionality
    search_query = request.GET.get('search')
    if search_query:
        invoices = invoices.filter(
            Q(invoice_number__icontains=search_query) |
            Q(patient__first_name__icontains=search_query) |
            Q(patient__last_name__icontains=search_query)
        )
    
    # Paginate with dynamic page size
    pagination_data = paginate_queryset(request, invoices, default_page_size=25)
    
    context = {
        'page_obj': pagination_data['page_obj'],
        'invoices': pagination_data['items'],
        'status_choices': Invoice.STATUS_CHOICES,
        'selected_status': status_filter,
        'search_query': search_query,
        'page_size': pagination_data['page_size'],
        'query_string': pagination_data['query_string'],
        'stats': stats,  # Add statistics to context
        # Add individual variables for template compatibility
        'total_amount': stats['total_amount'],
        'total_paid': stats['paid_amount'],
        'total_outstanding': stats['outstanding_amount'],
        # For global invoice/payment modals
        'active_patients': Patient.objects.filter(is_active_member=True).order_by('first_name', 'last_name'),
        'modal_active_patients': Patient.objects.filter(is_active_member=True).order_by('first_name', 'last_name'),
        'services': Service.objects.all().order_by('name'),
    }
    return render(request, 'transactions/invoice_list.html', context)

@login_required
def invoice_create(request):
    if request.method == 'POST':
        form = InvoiceForm(request.POST)
        formset = InvoiceLineItemFormSet(request.POST)
        
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                invoice = form.save(commit=False)
                invoice.created_by = request.user
                
                # Generate invoice number
                last_invoice = Invoice.objects.order_by('-id').first()
                if last_invoice:
                    last_number = int(last_invoice.invoice_number.split('-')[1])
                    invoice.invoice_number = f"INV-{last_number + 1:06d}"
                else:
                    invoice.invoice_number = "INV-000001"
                
                invoice.save()
                
                # Save line items
                formset.instance = invoice
                formset.save()
                
                # Calculate totals
                invoice.calculate_totals()
                
                messages.success(request, f'Invoice {invoice.invoice_number} created successfully!')
                return redirect('transactions:invoice_detail', pk=invoice.pk)
    else:
        form = InvoiceForm()
        formset = InvoiceLineItemFormSet()
    
    context = {
        'form': form,
        'formset': formset,
        'services': Service.objects.all(),
    }
    return render(request, 'transactions/invoice_create.html', context)

@login_required
def invoice_detail(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    line_items = invoice.line_items.all()
    payments = invoice.payments.all()
    
    context = {
        'invoice': invoice,
        'line_items': line_items,
        'payments': payments,
    }
    return render(request, 'transactions/invoice_detail.html', context)

@login_required
def invoice_pdf(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    line_items = invoice.line_items.all()
    payments = invoice.payments.all()
    
    context = {
        'invoice': invoice,
        'line_items': line_items,
        'payments': payments,
    }
    return render(request, 'transactions/invoice_pdf.html', context)

@login_required
def payment_create(request, invoice_pk=None):
    invoice = None
    if invoice_pk:
        invoice = get_object_or_404(Invoice, pk=invoice_pk)
    elif request.GET.get('invoice'):
        # Handle query parameter case
        invoice = get_object_or_404(Invoice, pk=request.GET.get('invoice'))
    
    # Check if invoice is already fully paid
    if invoice and invoice.status == 'paid':
        messages.warning(request, f'Invoice {invoice.invoice_number} is already fully paid. No additional payment needed.')
        
        # Handle AJAX request
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({
                'success': False,
                'already_paid': True,
                'message': f'Invoice {invoice.invoice_number} is already fully paid.',
                'invoice_number': invoice.invoice_number,
                'total_amount': float(invoice.total_amount),
                'redirect_url': f'/billing/invoices/{invoice.pk}/'
            })
        
        return redirect('transactions:invoice_detail', pk=invoice.pk)
    
    if request.method == 'POST':
        # Create a mutable copy of POST data and ensure invoice/patient are set
        post_data = request.POST.copy()
        if invoice:
            post_data['patient'] = str(invoice.patient.pk)
            post_data['invoice'] = str(invoice.pk)
        
        form = PaymentForm(post_data, invoice=invoice)
        if form.is_valid():
            try:
                with transaction.atomic():
                    payment = form.save(commit=False)
                    payment.processed_by = request.user
                    
                    # Generate payment ID
                    last_payment = Payment.objects.order_by('-id').first()
                    if last_payment and last_payment.payment_id:
                        try:
                            last_number = int(last_payment.payment_id.split('-')[1])
                            payment.payment_id = f"PAY-{last_number + 1:06d}"
                        except (ValueError, IndexError):
                            payment_count = Payment.objects.count()
                            payment.payment_id = f"PAY-{payment_count + 1:06d}"
                    else:
                        payment.payment_id = "PAY-000001"
                    
                    payment.save()
                    
                    # Update invoice status if fully paid and invoice exists
                    if payment.invoice:
                        total_payments = payment.invoice.payments.filter(status='completed').aggregate(Sum('amount'))['amount__sum'] or 0
                        if total_payments >= payment.invoice.total_amount:
                            payment.invoice.status = 'paid'
                            payment.invoice.save()
                            messages.success(request, f'Payment {payment.payment_id} recorded successfully! Invoice is now fully paid.')
                        else:
                            remaining = payment.invoice.total_amount - total_payments
                            messages.success(request, f'Payment {payment.payment_id} recorded successfully! Remaining balance: ${remaining:.2f}')
                        
                        # Handle AJAX request for quick payment
                        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                            return JsonResponse({
                                'success': True,
                                'message': f'Payment {payment.payment_id} recorded successfully!',
                                'payment_id': payment.payment_id,
                                'amount': float(payment.amount),
                                'balance_due': float(payment.invoice.get_balance_due()),
                                'invoice_status': payment.invoice.status,
                            })
                        
                        return redirect('transactions:invoice_detail', pk=payment.invoice.pk)
                    else:
                        messages.success(request, f'Payment {payment.payment_id} recorded successfully!')
                        return redirect('transactions:payment_list')
            except Exception as e:
                messages.error(request, f'Error creating payment: {str(e)}')
                if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                    return JsonResponse({
                        'success': False,
                        'errors': {'__all__': [str(e)]}
                    })
        else:
            # Add debug information for form errors
            messages.error(request, 'Please correct the errors below.')
            # Handle AJAX form errors
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({
                    'success': False,
                    'errors': form.errors
                })
    else:
        initial_data = {}
        if invoice:
            balance_due = invoice.get_balance_due()
            initial_data['amount'] = balance_due if balance_due > 0 else invoice.total_amount
            initial_data['status'] = 'completed'
        form = PaymentForm(initial=initial_data, invoice=invoice)
    
    context = {
        'form': form,
        'invoice': invoice,
    }
    return render(request, 'transactions/payment_create.html', context)

@login_required
def payment_detail(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    
    context = {
        'payment': payment,
    }
    return render(request, 'transactions/payment_detail.html', context)

@login_required
def payment_receipt(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    
    context = {
        'payment': payment,
    }
    return render(request, 'transactions/payment_receipt.html', context)

@login_required
def payment_list(request):
    payments = Payment.objects.select_related('patient', 'invoice').all()
    
    # Filter by status
    status_filter = request.GET.get('status')
    if status_filter:
        payments = payments.filter(status=status_filter)
    
    # Filter by payment method
    method_filter = request.GET.get('method')
    if method_filter:
        payments = payments.filter(payment_method=method_filter)
    
    # Paginate with dynamic page size
    pagination_data = paginate_queryset(request, payments, default_page_size=25)
    
    context = {
        'page_obj': pagination_data['page_obj'],
        'payments': pagination_data['items'],
        'status_choices': Payment.PAYMENT_STATUS,
        'method_choices': Payment.PAYMENT_METHODS,
        'selected_status': status_filter,
        'selected_method': method_filter,
        'page_size': pagination_data['page_size'],
        'query_string': pagination_data['query_string'],
        # For global payment modal patient selector (dedicated var to avoid conflicts)
        'modal_active_patients': Patient.objects.filter(is_active_member=True).order_by('first_name', 'last_name'),
    }
    return render(request, 'transactions/payment_list.html', context)

@login_required
def insurance_claim_list(request):
    claims = InsuranceClaim.objects.select_related('patient', 'invoice').all()
    
    # Filter by status
    status_filter = request.GET.get('status')
    if status_filter:
        claims = claims.filter(status=status_filter)
    
    # Filter by provider
    provider_filter = request.GET.get('provider')
    if provider_filter:
        claims = claims.filter(insurance_provider__icontains=provider_filter)
    
    # Filter by date range
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    if date_from:
        claims = claims.filter(submission_date__gte=date_from)
    if date_to:
        claims = claims.filter(submission_date__lte=date_to)
    
    # Calculate summary statistics
    approved_count = claims.filter(status='approved').count()
    pending_count = claims.filter(status__in=['submitted', 'pending']).count()
    total_claim_amount = claims.aggregate(Sum('claim_amount'))['claim_amount__sum'] or 0
    
    paginator = Paginator(claims, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'page_obj': page_obj,
        'status_choices': InsuranceClaim.CLAIM_STATUS,
        'selected_status': status_filter,
        'approved_count': approved_count,
        'pending_count': pending_count,
        'total_claim_amount': total_claim_amount,
    }
    return render(request, 'transactions/insurance_claim_list.html', context)

@login_required
def insurance_claim_create(request, invoice_pk=None):
    invoice = None
    if invoice_pk:
        invoice = get_object_or_404(Invoice, pk=invoice_pk)
    
    if request.method == 'POST':
        form = InsuranceClaimForm(request.POST)
        if form.is_valid():
            claim = form.save(commit=False)
            if invoice:
                claim.invoice = invoice
                claim.patient = invoice.patient
            claim.submitted_by = request.user
            
            # Generate claim number
            last_claim = InsuranceClaim.objects.order_by('-id').first()
            if last_claim:
                last_number = int(last_claim.claim_number.split('-')[1])
                claim.claim_number = f"CLM-{last_number + 1:06d}"
            else:
                claim.claim_number = "CLM-000001"
            
            claim.save()
            messages.success(request, f'Insurance claim {claim.claim_number} submitted successfully!')
            return redirect('transactions:insurance_claim_list')
    else:
        initial_data = {}
        if invoice:
            # Pre-populate with patient's insurance information
            initial_data = {
                'insurance_provider': invoice.patient.insurance_provider,
                'policy_number': invoice.patient.insurance_policy_number,
                'group_number': invoice.patient.insurance_group_number,
                'claim_amount': invoice.total_amount,
            }
        form = InsuranceClaimForm(initial=initial_data)
    
    context = {
        'form': form,
        'invoice': invoice,
    }
    return render(request, 'transactions/insurance_claim_create.html', context)

@login_required
def insurance_claim_print(request, pk):
    """Print view for insurance claim"""
    from sacco_settings.models import ClinicSettings
    
    claim = get_object_or_404(InsuranceClaim, pk=pk)
    
    # Get clinic settings for logo
    try:
        clinic_settings = ClinicSettings.objects.first()
    except:
        clinic_settings = None
    
    context = {
        'claim': claim,
        'patient': claim.patient,
        'invoice': claim.invoice,
        'sacco_settings': clinic_settings,
    }
    return render(request, 'transactions/insurance_claim_print.html', context)

@login_required
def payment_plan_list(request):
    payment_plans = PaymentPlan.objects.select_related('patient', 'invoice').all()
    
    # Filter by status
    status_filter = request.GET.get('status')
    if status_filter:
        payment_plans = payment_plans.filter(status=status_filter)
    
    paginator = Paginator(payment_plans, 20)
    page_number = request.GET.get('page')
    page_obj = paginator.get_page(page_number)
    
    context = {
        'page_obj': page_obj,
        'status_choices': PaymentPlan.PLAN_STATUS,
        'selected_status': status_filter,
    }
    return render(request, 'transactions/payment_plan_list.html', context)

@login_required
def payment_plan_create(request, invoice_pk):
    invoice = get_object_or_404(Invoice, pk=invoice_pk)
    
    if request.method == 'POST':
        form = PaymentPlanForm(request.POST)
        if form.is_valid():
            payment_plan = form.save(commit=False)
            payment_plan.invoice = invoice
            payment_plan.patient = invoice.patient
            payment_plan.created_by = request.user
            
            # Generate payment plan ID
            last_plan = PaymentPlan.objects.order_by('-id').first()
            if last_plan:
                last_number = int(last_plan.plan_id.split('-')[1])
                payment_plan.plan_id = f"PP-{last_number + 1:06d}"
            else:
                payment_plan.plan_id = "PP-000001"
            
            payment_plan.save()
            messages.success(request, f'Payment plan {payment_plan.plan_id} created successfully!')
            return redirect('transactions:payment_plan_detail', pk=payment_plan.pk)
    else:
        form = PaymentPlanForm(initial={'total_amount': invoice.total_amount})
    
    context = {
        'form': form,
        'invoice': invoice,
    }
    return render(request, 'transactions/payment_plan_create.html', context)

@login_required
def payment_plan_detail(request, pk):
    payment_plan = get_object_or_404(PaymentPlan, pk=pk)
    
    context = {
        'payment_plan': payment_plan,
    }
    return render(request, 'transactions/payment_plan_detail.html', context)

@login_required
def invoice_status_update(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    
    if request.method == 'POST':
        new_status = request.POST.get('status')
        if new_status in dict(Invoice.STATUS_CHOICES):
            invoice.status = new_status
            invoice.save()
            messages.success(request, f'Invoice status updated to {invoice.get_status_display()}')
        else:
            messages.error(request, 'Invalid status selected')
    
    return redirect('transactions:invoice_detail', pk=pk)

@login_required
def bulk_invoice_action(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        invoice_ids = request.POST.getlist('invoice_ids')
        
        if not invoice_ids:
            messages.error(request, 'No invoices selected')
            return redirect('transactions:invoice_list')
        
        invoices = Invoice.objects.filter(id__in=invoice_ids)
        
        if action == 'mark_sent':
            invoices.update(status='sent')
            messages.success(request, f'{len(invoice_ids)} invoices marked as sent')
        elif action == 'mark_paid':
            invoices.update(status='paid')
            messages.success(request, f'{len(invoice_ids)} invoices marked as paid')
        elif action == 'mark_overdue':
            invoices.update(status='overdue')
            messages.success(request, f'{len(invoice_ids)} invoices marked as overdue')
        else:
            messages.error(request, 'Invalid action selected')
    
    return redirect('transactions:invoice_list')

@login_required
def payment_receipt_pdf(request, pk):
    payment = get_object_or_404(Payment, pk=pk)
    
    # Create PDF
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter)
    styles = getSampleStyleSheet()
    story = []
    
    # Header
    title = Paragraph(f"PAYMENT RECEIPT", styles['Title'])
    story.append(title)
    story.append(Spacer(1, 12))
    
    # Receipt details
    receipt_data = [
        ['Payment ID:', payment.payment_id],
        ['Payment Date:', payment.payment_date.strftime('%Y-%m-%d %H:%M')],
        ['Amount:', f"${payment.amount}"],
        ['Method:', payment.get_payment_method_display()],
        ['Status:', payment.get_status_display()],
    ]
    
    if payment.reference_number:
        receipt_data.append(['Reference:', payment.reference_number])
    
    receipt_table = Table(receipt_data, colWidths=[2*72, 3*72])
    receipt_table.setStyle(TableStyle([
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
        ('FONTSIZE', (0, 0), (-1, -1), 10),
    ]))
    story.append(receipt_table)
    story.append(Spacer(1, 12))
    
    # Patient and invoice information
    patient_info = Paragraph(f"<b>Patient:</b><br/>{payment.patient.get_full_name()}<br/><b>Invoice:</b> {payment.invoice.invoice_number}", styles['Normal'])
    story.append(patient_info)
    
    doc.build(story)
    buffer.seek(0)
    
    response = HttpResponse(buffer.getvalue(), content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="receipt_{payment.payment_id}.pdf"'
    return response

@login_required
def invoice_aging_report(request):
    # Calculate aging buckets
    today = date.today()
    
    current_invoices = Invoice.objects.filter(
        status__in=['sent', 'overdue'],
        due_date__gte=today
    )
    
    overdue_1_30 = Invoice.objects.filter(
        status__in=['sent', 'overdue'],
        due_date__lt=today,
        due_date__gte=today - timedelta(days=30)
    )
    
    overdue_31_60 = Invoice.objects.filter(
        status__in=['sent', 'overdue'],
        due_date__lt=today - timedelta(days=30),
        due_date__gte=today - timedelta(days=60)
    )
    
    overdue_61_90 = Invoice.objects.filter(
        status__in=['sent', 'overdue'],
        due_date__lt=today - timedelta(days=60),
        due_date__gte=today - timedelta(days=90)
    )
    
    overdue_90_plus = Invoice.objects.filter(
        status__in=['sent', 'overdue'],
        due_date__lt=today - timedelta(days=90)
    )
    
    context = {
        'current_invoices': current_invoices,
        'overdue_1_30': overdue_1_30,
        'overdue_31_60': overdue_31_60,
        'overdue_61_90': overdue_61_90,
        'overdue_90_plus': overdue_90_plus,
        'current_total': current_invoices.aggregate(Sum('total_amount'))['total_amount__sum'] or 0,
        'overdue_1_30_total': overdue_1_30.aggregate(Sum('total_amount'))['total_amount__sum'] or 0,
        'overdue_31_60_total': overdue_31_60.aggregate(Sum('total_amount'))['total_amount__sum'] or 0,
        'overdue_61_90_total': overdue_61_90.aggregate(Sum('total_amount'))['total_amount__sum'] or 0,
        'overdue_90_plus_total': overdue_90_plus.aggregate(Sum('total_amount'))['total_amount__sum'] or 0,
    }
    return render(request, 'transactions/invoice_aging_report.html', context)

@login_required
def get_service_price(request):
    """AJAX endpoint to get service price"""
    service_id = request.GET.get('service_id')
    if service_id:
        try:
            service = Service.objects.get(id=service_id)
            return JsonResponse({
                'price': float(service.price),
                'description': service.name
            })
        except Service.DoesNotExist:
            pass
    
    return JsonResponse({'price': 0, 'description': ''})

@login_required
def payment_debug(request):
    """Debug view to test payment creation"""
    from django.http import HttpResponse
    import json
    
    debug_info = {
        'user': str(request.user),
        'user_authenticated': request.user.is_authenticated,
        'payment_count': Payment.objects.count(),
        'invoice_count': Invoice.objects.count(),
        'patient_count': Patient.objects.count(),
        'available_invoices': list(Invoice.objects.filter(status__in=['draft', 'sent', 'overdue']).values('id', 'invoice_number', 'status')),
        'recent_payments': list(Payment.objects.order_by('-id')[:5].values('payment_id', 'amount', 'status')),
    }
    
    return HttpResponse(json.dumps(debug_info, indent=2), content_type='application/json')

@login_required
def payment_test(request):
    """Test view for payment creation debugging"""
    context = {
        'members': Patient.objects.filter(is_active_member=True)[:10],
        'invoices': Invoice.objects.filter(status__in=['draft', 'sent', 'overdue'])[:10],
        'payments': Payment.objects.order_by('-id')[:5],
    }
    return render(request, 'transactions/payment_test.html', context)


@login_required
def dividends(request):
    """List declared dividends with statistics and provide quick access to create new declaration."""
    from django.db.models import Q, Sum
    
    dividends_qs = Dividend.objects.order_by('-declaration_date')
    recent_dividends = dividends_qs[:10]  # Last 10 dividends for display
    
    # Calculate statistics
    draft_dividends = dividends_qs.filter(status='draft').count()
    approved_dividends = dividends_qs.filter(status='approved').count()
    paid_dividends = dividends_qs.filter(status='paid').count()
    total_dividends = dividends_qs.count()
    
    # Calculate total paid out from DividendPayout (use paid=True, not status)
    total_paid_out = DividendPayout.objects.filter(paid=True).aggregate(
        total=Sum('amount')
    )['total'] or 0
    
    # Calculate pending payment (approved but not yet paid)
    pending_payment_dividends = dividends_qs.filter(status='approved').count()
    
    context = {
        'draft_dividends': draft_dividends,
        'approved_dividends': approved_dividends,
        'paid_dividends': paid_dividends,
        'total_dividends': total_dividends,
        'total_paid_out': total_paid_out,
        'pending_payment_dividends': pending_payment_dividends,
        'recent_dividends': recent_dividends,
        'all_dividends': dividends_qs,
    }
    return render(request, 'transactions/dividends.html', context)


@login_required
def dividend_create(request):
    if request.method == 'POST':
        form = DividendForm(request.POST)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.created_by = request.user
            obj.save()
            messages.success(request, 'Dividend declared.')
            return redirect('transactions:dividends')
    else:
        form = DividendForm()
    if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.GET.get('ajax'):
        return render(request, 'transactions/dividend_form_modal.html', {'form': form})
    return render(request, 'transactions/dividend_form.html', {'form': form})


@login_required
def dividend_detail(request, pk):
    dividend = get_object_or_404(Dividend, pk=pk)
    return render(request, 'transactions/dividend_detail.html', {'dividend': dividend})


@login_required
def dividend_approve(request, pk):
    dividend = get_object_or_404(Dividend, pk=pk)
    if dividend.status != 'draft':
        messages.error(request, 'Only draft dividends can be approved.')
        return redirect('transactions:dividend_detail', pk=pk)

    eligible_members = dividend.get_eligible_members()
    total_contributions = dividend.get_total_contributions()
    
    if total_contributions <= 0:
        messages.error(request, 'No eligible members with shares or savings found.')
        return redirect('transactions:dividend_detail', pk=pk)

    # Calculate total profit available for distribution
    available_profit = dividend.calculate_available_profit()
    
    if available_profit <= 0:
        messages.error(request, f'No profit available for distribution from {dividend.get_profit_source_display()}.')
        return redirect('transactions:dividend_detail', pk=pk)

    created = 0
    with transaction.atomic():
        # Create DividendPayout entries for all eligible members
        for member in eligible_members:
            contribution = dividend.calculate_member_contribution(member)
            if contribution <= 0:
                continue
            
            # Calculate payout based on member's percentage of total contributions
            amt = dividend.calculate_member_dividend_amount(member, available_profit)
            if amt <= 0:
                continue
            
            DividendPayout.objects.create(
                dividend=dividend,
                member=member,
                number_of_shares=member.total_shares or 0,
                amount=amt,
            )
            created += 1

        dividend.status = 'approved'
        dividend.approved_by = request.user
        dividend.approved_at = timezone.now()
        dividend.save()

    messages.success(request, f'Dividend approved for {created} members based on {dividend.get_calculation_method_display()}. Total distributed: UGX {available_profit:,.2f}')
    return redirect('transactions:dividend_detail', pk=pk)


@login_required
def dividend_pay(request, pk):
    dividend = get_object_or_404(Dividend, pk=pk)
    if dividend.status != 'approved':
        messages.error(request, 'Only approved dividends can be paid.')
        return redirect('transactions:dividend_detail', pk=pk)

    payouts = dividend.payouts.filter(paid=False)
    if not payouts.exists():
        messages.error(request, 'No unpaid payouts found.')
        return redirect('transactions:dividend_detail', pk=pk)

    created_count = 0
    failed_emails = []

    # Process each payout in its own short transaction to avoid long-lived DB write locks on SQLite.
    for p in payouts:
        member = p.member
        try:
            with transaction.atomic():
                # Generate tx number in-transaction to reduce race window
                last = Transaction.objects.order_by('-id').first()
                if last and getattr(last, 'transaction_number', None):
                    try:
                        num = int(last.transaction_number.split('-')[-1]) + 1
                        tx_number = f'DIV-{num:06d}'
                    except Exception:
                        tx_number = f'DIV-{Transaction.objects.count() + 1:06d}'
                else:
                    tx_number = 'DIV-000001'


                # Prefer paying into member's first active savings account when available
                from transactions.models import SavingsAccount
                import json

                # Allow caller to override whether to pay into savings accounts (modal option)
                use_accounts = True
                if request.method == 'POST' and request.POST.get('pay_into_account') == 'no':
                    use_accounts = False

                savings_account = None
                if use_accounts:
                    savings_account = member.savings_accounts.filter(status='active').first()

                if savings_account:
                    balance_before = savings_account.current_balance or Decimal('0')
                    balance_after = balance_before + p.amount
                else:
                    balance_before = member.total_savings or Decimal('0')
                    balance_after = balance_before + p.amount

                # Build notes JSON including account metadata when present
                notes_obj = {'dividend_id': dividend.pk}
                if savings_account:
                    notes_obj.update({
                        'account_id': int(savings_account.pk),
                        'account_number': savings_account.account_number,
                    })

                notes_json = json.dumps(notes_obj)

                tx = Transaction.objects.create(
                    transaction_number=tx_number,
                    member=member,
                    transaction_type='dividend_payout',
                    transaction_date=timezone.now(),
                    amount=p.amount,
                    payment_method='internal_transfer',
                    reference_number=f'Dividend {dividend.pk}',
                    status='completed',
                    description=dividend.description or 'Dividend payout',
                    notes=notes_json,
                    savings_account=savings_account if savings_account else None,
                    balance_before=balance_before,
                    balance_after=balance_after,
                    processed_by=request.user,
                    approved_by=request.user,
                )

                # If paid to an account, update the savings account balance
                if savings_account:
                    savings_account.current_balance = (savings_account.current_balance or Decimal('0')) + p.amount
                    savings_account.save()

                # mark payout
                p.transaction = tx
                p.paid = True
                p.paid_at = timezone.now()
                p.save()

                member.total_savings = (member.total_savings or Decimal('0')) + p.amount
                member.save()

            # Email sending and counters outside the DB transaction (so lock is released)
            created_count += 1
            try:
                sent = send_dividend_email(member, dividend, p)
                if not sent:
                    failed_emails.append(f"{member.get_full_name()}: email not sent")
            except Exception as e:
                failed_emails.append(f"{member.get_full_name()}: {str(e)}")

        except Exception as e:
            # Log and continue processing other payouts
            import traceback
            logger = logging.getLogger(__name__)
            logger.exception('Error processing dividend payout for member %s: %s', getattr(member, 'pk', 'unknown'), e)
            failed_emails.append(f"{member.get_full_name()}: {str(e)}")

    # After processing all payouts, mark the dividend as paid if at least one succeeded
    if created_count > 0:
        dividend.status = 'paid'
        dividend.paid_at = timezone.now()
        dividend.save()

    msg = f'Paid {created_count} payouts for dividend {dividend.pk}.'
    if failed_emails:
        msg += f' Warning: {len(failed_emails)} email(s) failed to send.'
        messages.warning(request, msg)
    else:
        messages.success(request, msg)
    return redirect('transactions:dividend_detail', pk=pk)


def send_dividend_email(member, dividend, payout):
    """Send dividend payment notification email to member."""
    # Prefer member.email if available; fall back to associated user email if present
    recipient = None
    if getattr(member, 'email', None):
        recipient = member.email
    elif hasattr(member, 'user') and getattr(member.user, 'email', None):
        recipient = member.user.email

    if not recipient:
        return False

    try:
        from sacco_settings.models import ClinicSettings
        organization_name = ClinicSettings.get_settings().sacco_name or 'Corelon SACCO System'
    except Exception:
        organization_name = 'Corelon SACCO System'

    context = {
        'member_name': member.get_full_name(),
        'amount': payout.amount,
        'dividend_period_start': dividend.period_start,
        'dividend_period_end': dividend.period_end,
        'declaration_date': dividend.declaration_date,
        'record_date': dividend.record_date,
        'payment_date': dividend.payment_date or timezone.now().date(),
        'calculation_method': dividend.get_calculation_method_display(),
        'organization_name': organization_name,
        'portal_url': getattr(settings, 'MEMBER_PORTAL_URL', ''),
    }
    
    subject = f'Dividend Payment Received - {dividend.period_start.strftime("%B %Y")}'
    html_message = render_to_string('transactions/emails/dividend_payment.html', context)
    
    email = EmailMessage(
        subject=subject,
        body=html_message,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[recipient],
    )
    email.content_subtype = 'html'
    try:
        return bool(email.send())
    except Exception:
        return False

@login_required
def invoice_edit(request, pk):
    """Edit an existing invoice (especially useful for draft invoices)"""
    invoice = get_object_or_404(Invoice, pk=pk)
    
    if request.method == 'POST':
        form = InvoiceForm(request.POST, instance=invoice)
        formset = InvoiceLineItemFormSet(request.POST, instance=invoice)
        
        if form.is_valid() and formset.is_valid():
            with transaction.atomic():
                invoice = form.save()
                formset.save()
                
                # Calculate totals
                invoice.calculate_totals()
                
                messages.success(request, f'Invoice {invoice.invoice_number} updated successfully!')
                return redirect('transactions:invoice_detail', pk=invoice.pk)
    else:
        form = InvoiceForm(instance=invoice)
        formset = InvoiceLineItemFormSet(instance=invoice)
    
    context = {
        'form': form,
        'formset': formset,
        'invoice': invoice,
        'services': Service.objects.all(),
        'is_edit': True,
    }
    return render(request, 'transactions/invoice_create.html', context)

@login_required
def patient_draft_invoices(request, patient_id):
    """View draft invoices for a specific patient"""
    patient = get_object_or_404(Patient, patient_id=patient_id)
    draft_invoices = Invoice.objects.filter(patient=patient, status='draft').order_by('-created_at')
    
    context = {
        'patient': patient,
        'draft_invoices': draft_invoices,
    }
    return render(request, 'transactions/patient_draft_invoices.html', context)

@login_required
def send_invoice_email(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    
    if not invoice.patient.email:
        return JsonResponse({'success': False, 'error': 'Patient has no email address'})
    
    try:
        # Build absolute link to the printable invoice page (can be saved as PDF by recipient)
        pdf_link = request.build_absolute_uri(
            reverse('transactions:invoice_pdf', kwargs={'pk': invoice.pk})
        )

        # Prepare email body with link
        clinic_name = getattr(settings, 'CLINIC_NAME', 'PhysioNutrition Clinic')
        subject = f"Invoice #{invoice.invoice_number} from {clinic_name}"
        message = render_to_string('transactions/email/invoice_email.txt', {
            'invoice': invoice,
            'clinic_name': clinic_name,
            'pdf_link': pdf_link,
        })

        email = EmailMessage(
            subject,
            message,
            settings.DEFAULT_FROM_EMAIL,
            [invoice.patient.email],
        )
        email.send()
        
        # Update invoice status
        invoice.status = 'sent'
        invoice.save()
        
        return JsonResponse({'success': True})
    except Exception as e:
        return JsonResponse({'success': False, 'error': str(e)})


@login_required
def get_profit_for_period(request):
    """AJAX endpoint to calculate profit for a given period and source."""
    start_date = request.GET.get('start_date')
    end_date = request.GET.get('end_date')
    profit_source = request.GET.get('profit_source', 'loan_interest')
    
    if not start_date or not end_date:
        return JsonResponse({
            'success': False,
            'error': 'Both start_date and end_date are required'
        })
    
    try:
        from datetime import datetime
        from loans.models import LoanRepayment
        
        start = datetime.strptime(start_date, '%Y-%m-%d').date()
        end = datetime.strptime(end_date, '%Y-%m-%d').date()
        
        profit = Dividend.calculate_profit_for_period(start, end, profit_source)
        
        # Get breakdown details
        breakdown = {}
        if profit_source == 'loan_interest':
            # Get loan interest from repayments and loan_interest transactions
            loan_interest_repayments = LoanRepayment.objects.filter(
                payment_date__gte=start,
                payment_date__lte=end
            ).aggregate(total=Sum('interest_amount'))['total'] or Decimal('0')

            loan_interest_transactions = Transaction.objects.filter(
                transaction_date__date__gte=start,
                transaction_date__date__lte=end,
                transaction_type='loan_interest',
                status='completed'
            ).aggregate(total=Sum('amount'))['total'] or Decimal('0')

            # Include estimated interest from 'loan_repayment' transactions
            repayment_txns = Transaction.objects.filter(
                transaction_date__date__gte=start,
                transaction_date__date__lte=end,
                transaction_type='loan_repayment',
                status='completed'
            ).select_related('related_loan')

            repayment_interest_total = Decimal('0')
            for txn in repayment_txns:
                loan = getattr(txn, 'related_loan', None)
                try:
                    if loan and loan.total_payable and loan.total_payable != 0:
                        proportion = (Decimal(loan.expected_interest) / Decimal(loan.total_payable))
                        repayment_interest_total += Decimal(txn.amount) * proportion
                except Exception:
                    continue

            loan_interest = Decimal(loan_interest_repayments) + Decimal(loan_interest_transactions) + repayment_interest_total
            
            # Get transaction fees separately
            transaction_fees = Transaction.objects.filter(
                transaction_date__date__gte=start,
                transaction_date__date__lte=end,
                transaction_type='fine',
                status='completed'
            ).aggregate(total=Sum('amount'))['total'] or Decimal('0')
            
            breakdown['description'] = 'Calculated from loan interest and fees only'
            breakdown['loan_interest'] = float(loan_interest)
            breakdown['loan_interest_repayments'] = float(loan_interest_repayments)
            breakdown['loan_interest_transactions'] = float(loan_interest_transactions)
            breakdown['loan_repayment_estimated'] = float(repayment_interest_total)
            breakdown['transaction_fees'] = float(transaction_fees)
            
        elif profit_source == 'all_income':
            # Get loan interest from repayments and loan_interest transactions
            loan_interest_repayments = LoanRepayment.objects.filter(
                payment_date__gte=start,
                payment_date__lte=end
            ).aggregate(total=Sum('interest_amount'))['total'] or Decimal('0')

            loan_interest_transactions = Transaction.objects.filter(
                transaction_date__date__gte=start,
                transaction_date__date__lte=end,
                transaction_type='loan_interest',
                status='completed'
            ).aggregate(total=Sum('amount'))['total'] or Decimal('0')

            # Include estimated interest from 'loan_repayment' transactions
            repayment_txns = Transaction.objects.filter(
                transaction_date__date__gte=start,
                transaction_date__date__lte=end,
                transaction_type='loan_repayment',
                status='completed'
            ).select_related('related_loan')

            repayment_interest_total = Decimal('0')
            for txn in repayment_txns:
                loan = getattr(txn, 'related_loan', None)
                try:
                    if loan and loan.total_payable and loan.total_payable != 0:
                        proportion = (Decimal(loan.expected_interest) / Decimal(loan.total_payable))
                        repayment_interest_total += Decimal(txn.amount) * proportion
                except Exception:
                    continue

            loan_interest = Decimal(loan_interest_repayments) + Decimal(loan_interest_transactions) + repayment_interest_total
            
            # Other income
            income = Transaction.objects.filter(
                transaction_date__date__gte=start,
                transaction_date__date__lte=end,
                transaction_type__in=['registration_fee', 'membership_fee', 'share_purchase', 'fine'],
                status='completed'
            ).aggregate(total=Sum('amount'))['total'] or Decimal('0')
            
            # No explicit expense transaction type exists in the current SACCO model.
            # Loan disbursements are liabilities and savings withdrawals are member equity
            # movements, so they are not included as profit-and-loss expenses here.
            expenses = Decimal('0')
            
            breakdown['description'] = 'Calculated from all income sources (liabilities and withdrawals excluded)'
            breakdown['loan_interest'] = float(loan_interest)
            breakdown['loan_interest_repayments'] = float(loan_interest_repayments)
            breakdown['loan_interest_transactions'] = float(loan_interest_transactions)
            breakdown['loan_repayment_estimated'] = float(repayment_interest_total)
            breakdown['other_income'] = float(income)
            breakdown['total_income'] = float(Decimal(loan_interest) + Decimal(income))
            breakdown['expenses'] = float(expenses)
            
        else:  # custom
            breakdown['description'] = 'Enter custom amount manually'
        
        return JsonResponse({
            'success': True,
            'profit': float(profit),
            'formatted_profit': f"UGX {profit:,.2f}",
            'period': f"{start.strftime('%b %d, %Y')} - {end.strftime('%b %d, %Y')}",
            'breakdown': breakdown
        })
    except ValueError as e:
        return JsonResponse({
            'success': False,
            'error': f'Invalid date format: {str(e)}'
        })
    except Exception as e:
        return JsonResponse({
            'success': False,
            'error': f'Error calculating profit: {str(e)}'
        })

# ==================== AJAX-ONLY VIEWS ====================

@login_required
def payment_record_ajax(request):
    """AJAX-only payment recording view"""
    if request.method != 'POST':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    # Accept both AJAX and regular form POSTs
    
    # Get invoice if provided
    invoice = None
    invoice_pk = request.POST.get('invoice') or request.GET.get('invoice')
    if invoice_pk:
        try:
            invoice = get_object_or_404(Invoice, pk=invoice_pk)
            
            # Check if invoice is already fully paid
            if invoice.status == 'paid':
                return JsonResponse({
                    'success': False,
                    'already_paid': True,
                    'message': f'Invoice {invoice.invoice_number} is already fully paid.',
                    'invoice_number': invoice.invoice_number,
                    'total_amount': float(invoice.total_amount),
                    'redirect_url': f'/billing/invoices/{invoice.pk}/'
                }, status=400)
        except:
            pass
    
    # Create a mutable copy of POST data
    post_data = request.POST.copy()
    
    # Debug logging
    import logging
    logger = logging.getLogger(__name__)
    logger.error(f"RAW POST DATA: {dict(request.POST)}")
    logger.error(f"Invoice param: {invoice}")
    
    if invoice:
        post_data['patient'] = str(invoice.patient.pk)
        post_data['invoice'] = str(invoice.pk)
    else:
        # Handle empty string for invoice - convert to None/remove field
        if 'invoice' in post_data and not post_data.get('invoice'):
            logger.error(f"Removing empty invoice field. Value was: '{post_data.get('invoice')}'")
            del post_data['invoice']
    
    logger.error(f"CLEANED POST DATA: {dict(post_data)}")
    
    form = PaymentForm(post_data, invoice=invoice)
    if form.is_valid():
        try:
            with transaction.atomic():
                payment = form.save(commit=False)
                payment.processed_by = request.user
                
                # Force invoice to None if it's empty (critical for NULL constraint)
                logger.error(f"BEFORE FIX - payment.invoice: {payment.invoice}, payment.invoice_id: {payment.invoice_id}")
                if not payment.invoice or payment.invoice == '' or payment.invoice_id == '':
                    payment.invoice = None
                    payment.invoice_id = None
                logger.error(f"AFTER FIX - payment.invoice: {payment.invoice}, payment.invoice_id: {payment.invoice_id}")
                
                # Generate payment ID
                last_payment = Payment.objects.order_by('-id').first()
                if last_payment and last_payment.payment_id:
                    try:
                        last_number = int(last_payment.payment_id.split('-')[1])
                        payment.payment_id = f"PAY-{last_number + 1:06d}"
                    except (ValueError, IndexError):
                        payment_count = Payment.objects.count()
                        payment.payment_id = f"PAY-{payment_count + 1:06d}"
                else:
                    payment.payment_id = "PAY-000001"
                
                logger.error(f"ABOUT TO SAVE - invoice: {payment.invoice}, invoice_id: {payment.invoice_id}")
                payment.save()
                logger.error(f"SAVE SUCCESSFUL!")
                
                # Update invoice status if fully paid and invoice exists
                if payment.invoice:
                    total_payments = payment.invoice.payments.filter(status='completed').aggregate(Sum('amount'))['amount__sum'] or 0
                    if total_payments >= payment.invoice.total_amount:
                        payment.invoice.status = 'paid'
                        payment.invoice.save()
                        message = f'Payment {payment.payment_id} recorded successfully! Invoice is now fully paid.'
                    else:
                        remaining = payment.invoice.total_amount - total_payments
                        message = f'Payment {payment.payment_id} recorded successfully! Remaining balance: UGX {remaining:,.0f}'
                    
                    from django.urls import reverse
                    # If AJAX, return JSON; otherwise redirect
                    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                        return JsonResponse({
                            'success': True,
                            'message': message,
                            'payment_id': payment.payment_id,
                            'amount': float(payment.amount),
                            'balance_due': float(payment.invoice.get_balance_due()),
                            'invoice_status': payment.invoice.status,
                            'redirect_url': reverse('transactions:invoice_detail', kwargs={'pk': payment.invoice.pk})
                        })
                    else:
                        return redirect('transactions:invoice_detail', pk=payment.invoice.pk)
                else:
                    from django.urls import reverse
                    if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                        return JsonResponse({
                            'success': True,
                            'message': f'Payment {payment.payment_id} recorded successfully!',
                            'payment_id': payment.payment_id,
                            'amount': float(payment.amount),
                            'redirect_url': reverse('transactions:payment_list')
                        })
                    else:
                        return redirect('transactions:payment_list')
        except Exception as e:
            return JsonResponse({
                'success': False,
                'errors': {'__all__': [str(e)]},
                'message': f'Error creating payment: {str(e)}'
            }, status=400)
    else:
        # Return form errors for client-side display
        logger.error(f"❌ FORM VALIDATION FAILED!")
        logger.error(f"Form errors: {form.errors}")
        logger.error(f"Form errors as dict: {form.errors.as_data()}")
        logger.error(f"Non-field errors: {form.non_field_errors()}")
        
        errors = {}
        for field, error_list in form.errors.items():
            errors[field] = [str(e) for e in error_list]  # Convert to strings
        
        return JsonResponse({
            'success': False,
            'errors': errors,
            'message': 'Please correct the errors below and try again.',
            'form_errors': str(form.errors)  # Add raw form errors for debugging
        }, status=400)

@login_required
def invoices_for_patient_ajax(request):
    """Return a list of open (unpaid) invoices for a given patient (by pk)."""
    import logging
    logger = logging.getLogger(__name__)
    
    logger.error(f"🔍 INVOICE FETCH - Method: {request.method}")
    logger.error(f"🔍 INVOICE FETCH - GET params: {dict(request.GET)}")
    
    if request.method != 'GET':
        return JsonResponse({'error': 'Method not allowed'}, status=405)
    patient_id = request.GET.get('patient')
    logger.error(f"🔍 INVOICE FETCH - Patient ID: {patient_id}")
    
    if not patient_id:
        return JsonResponse({'error': 'Missing patient parameter'}, status=400)
    try:
        patient = Patient.objects.get(pk=patient_id)
        logger.error(f"🔍 INVOICE FETCH - Patient found: {patient.get_full_name()}")
    except Patient.DoesNotExist:
        logger.error(f"🔍 INVOICE FETCH - Patient NOT found!")
        return JsonResponse({'error': 'Patient not found'}, status=404)

    # Consider invoices not fully paid
    invoices_qs = Invoice.objects.filter(patient=patient).exclude(status='paid').order_by('-created_at')
    logger.error(f"🔍 INVOICE FETCH - Total invoices found: {invoices_qs.count()}")

    data = []
    for inv in invoices_qs[:50]:
        try:
            balance = float(inv.get_balance_due()) if hasattr(inv, 'get_balance_due') else float(inv.total_amount)
        except Exception:
            balance = float(inv.total_amount)
        
        logger.error(f"🔍 INVOICE {inv.invoice_number} - Balance: {balance}")
        
        # Only include invoices with outstanding balance
        if balance > 0:
            data.append({
                'id': inv.pk,
                'invoice_number': getattr(inv, 'invoice_number', f'INV-{inv.pk}'),
                'status': inv.status,
                'total_amount': float(inv.total_amount),
                'balance_due': balance,
                'created_at': inv.created_at.isoformat() if hasattr(inv, 'created_at') else None,
            })

    logger.error(f"🔍 INVOICE FETCH - Returning {len(data)} unpaid invoices")
    return JsonResponse({'success': True, 'invoices': data})


# SACCO Share Management Views
@login_required
def shares_dashboard(request):
    """SACCO shares management dashboard"""
    from django.db.models import Sum, Count
    
    # Get share statistics
    total_share_transactions = ShareTransaction.objects.filter(
        transaction_type='share_purchase'
    ).count()
    
    total_share_value = ShareTransaction.objects.filter(
        transaction_type='share_purchase'
    ).aggregate(Sum('total_amount'))['total_amount__sum'] or 0
    
    # Recent share transactions
    recent_shares = ShareTransaction.objects.filter(
        transaction_type='share_purchase'
    ).select_related('member').order_by('-transaction_date')[:20]
    
    # Members with shares
    members_with_shares = Member.objects.filter(
        total_shares__gt=0
    ).order_by('-share_value')[:10]
    
    context = {
        'total_share_transactions': total_share_transactions,
        'total_share_value': total_share_value,
        'recent_shares': recent_shares,
        'members_with_shares': members_with_shares,
    }
    
    return render(request, 'transactions/shares_dashboard.html', context)


@login_required
def savings_dashboard(request):
    """Comprehensive savings management dashboard with statistics and filtering"""
    from django.db.models import Sum, Count, Avg, Q
    from django.core.paginator import Paginator
    from datetime import datetime, timedelta
    
    # Base queryset for deposits
    deposits = Transaction.objects.filter(
        transaction_type='savings_deposit'
    ).select_related('member', 'processed_by')
    
    # Get filter parameters
    search = request.GET.get('search', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    status = request.GET.get('status', '')
    
    # Apply filters
    if search:
        deposits = deposits.filter(
            Q(member__first_name__icontains=search) |
            Q(member__last_name__icontains=search) |
            Q(member__member_number__icontains=search) |
            Q(transaction_number__icontains=search)
        )
    
    if date_from:
        deposits = deposits.filter(transaction_date__gte=date_from)
    
    if date_to:
        deposits = deposits.filter(transaction_date__lte=date_to)
    
    if status:
        deposits = deposits.filter(status=status)
    
    # Calculate statistics
    today = datetime.now().date()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    year_start = today.replace(month=1, day=1)
    
    stats = {
        'today_count': Transaction.objects.filter(
            transaction_type='savings_deposit',
            transaction_date=today
        ).count(),
        'today_total': Transaction.objects.filter(
            transaction_type='savings_deposit',
            transaction_date=today
        ).aggregate(Sum('amount'))['amount__sum'] or 0,
        
        'week_count': Transaction.objects.filter(
            transaction_type='savings_deposit',
            transaction_date__gte=week_start
        ).count(),
        'week_total': Transaction.objects.filter(
            transaction_type='savings_deposit',
            transaction_date__gte=week_start
        ).aggregate(Sum('amount'))['amount__sum'] or 0,
        
        'month_count': Transaction.objects.filter(
            transaction_type='savings_deposit',
            transaction_date__gte=month_start
        ).count(),
        'month_total': Transaction.objects.filter(
            transaction_type='savings_deposit',
            transaction_date__gte=month_start
        ).aggregate(Sum('amount'))['amount__sum'] or 0,
        
        'year_count': Transaction.objects.filter(
            transaction_type='savings_deposit',
            transaction_date__gte=year_start
        ).count(),
        'year_total': Transaction.objects.filter(
            transaction_type='savings_deposit',
            transaction_date__gte=year_start
        ).aggregate(Sum('amount'))['amount__sum'] or 0,
        
        'all_time_count': Transaction.objects.filter(
            transaction_type='savings_deposit'
        ).count(),
    }
    
    # Total savings balance
    total_savings_balance = Member.objects.aggregate(
        Sum('total_savings')
    )['total_savings__sum'] or 0
    
    # Active accounts
    total_savings_accounts = Member.objects.filter(
        total_savings__gt=0
    ).count()
    
    # Recent 5 deposits
    recent_deposits = Transaction.objects.filter(
        transaction_type='savings_deposit'
    ).select_related('member', 'processed_by').order_by('-created_at', '-id')[:5]
    
    # Highest deposits
    highest_deposits = Transaction.objects.filter(
        transaction_type='savings_deposit'
    ).select_related('member').order_by('-amount')[:5]
    
    # Paginate all deposits
    deposits = deposits.order_by('-transaction_date', '-created_at')
    paginator = Paginator(deposits, 25)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    
    context = {
        'stats': stats,
        'total_savings_balance': total_savings_balance,
        'total_savings_accounts': total_savings_accounts,
        'recent_deposits': recent_deposits,
        'highest_deposits': highest_deposits,
        'page_obj': page_obj,
    }
    
    return render(request, 'transactions/savings_management.html', context)


@login_required
def savings_account_detail(request, pk):
    """Show details for a single savings account."""
    account = get_object_or_404(SavingsAccount, pk=pk)
    # Best-effort: identify transactions related to this specific account.
    # Some transactions store account references inside `notes` (JSON) or in `description`.
    from django.db.models import Q, Sum

    account_filter = (
        Q(notes__icontains=account.account_number) |
        Q(description__icontains=account.account_number) |
        Q(notes__icontains=f'"account_id": {account.pk}') |
        Q(notes__icontains=f"'account_id': {account.pk}")
    )

    account_qs = Transaction.objects.filter(member=account.member).filter(account_filter)

    # Fallback: if no transactions explicitly reference the account, show member's savings transactions
    if not account_qs.exists():
        account_qs = Transaction.objects.filter(member=account.member).filter(
            Q(transaction_type='savings_deposit') | Q(transaction_type='savings_withdrawal')
        )

    # Recent transactions (limited) for display
    transactions = account_qs.order_by('-transaction_date')[:50]

    # Totals per transaction type for this account/member fallback
    totals_qs = account_qs.values('transaction_type').annotate(total_amount=Sum('amount'))
    totals_list = []
    type_labels = dict(Transaction.TRANSACTION_TYPES)
    for row in totals_qs:
        t = row['transaction_type']
        totals_list.append({
            'type': t,
            'label': type_labels.get(t, t),
            'total': row['total_amount'] or 0,
        })

    # Also include all transactions for the member (across accounts)
    member_qs = Transaction.objects.filter(member=account.member).order_by('-transaction_date')
    member_transactions = member_qs[:50]
    account_count = member_qs.count()

    # Totals for member-wide transactions (by type)
    member_totals_qs = member_qs.values('transaction_type').annotate(total_amount=Sum('amount'))
    member_totals = []
    for row in member_totals_qs:
        t = row['transaction_type']
        member_totals.append({
            'type': t,
            'label': type_labels.get(t, t),
            'total': row['total_amount'] or 0,
        })

    context = {
        'account': account,
        'transactions': transactions,
        'totals_list': totals_list,
        'account_count': account_count,
        'member_transactions': member_transactions,
        'member_totals': member_totals,
    }
    return render(request, 'transactions/savings_account_detail.html', context)


# ============================================================================
# TRANSACTION RECEIPT PRINTOUT VIEWS
# ============================================================================

@login_required
def transaction_receipt(request, pk):
    """Print receipt for a specific transaction"""
    transaction = get_object_or_404(Transaction, pk=pk)
    
    context = {
        'transaction': transaction,
        'member': transaction.member,
    }
    return render(request, 'transactions/receipt_transaction.html', context)


@login_required
def savings_receipt(request, pk):
    """Print receipt for savings transaction (deposit/withdrawal)"""
    transaction = get_object_or_404(Transaction, pk=pk)
    
    if transaction.transaction_type not in ['savings_deposit', 'savings_withdrawal']:
        messages.error(request, 'Invalid transaction type')
        return redirect('transactions:transactions_dashboard')
    
    context = {
        'transaction': transaction,
        'member': transaction.member,
        'account': transaction.savings_account,
    }
    return render(request, 'transactions/receipt_savings.html', context)


@login_required
def loan_receipt(request, pk):
    """Print receipt for loan transaction (disbursement/repayment)"""
    transaction = get_object_or_404(Transaction, pk=pk)
    
    if transaction.transaction_type not in ['loan_disbursement', 'loan_repayment']:
        messages.error(request, 'Invalid transaction type')
        return redirect('transactions:transactions_dashboard')
    
    context = {
        'transaction': transaction,
        'member': transaction.member,
        'loan': transaction.related_loan,
    }
    return render(request, 'transactions/receipt_loan.html', context)


@login_required
def share_receipt(request, pk):
    """Print receipt for share purchase/transfer"""
    transaction = get_object_or_404(Transaction, pk=pk)
    
    if transaction.transaction_type not in ['share_purchase', 'share_transfer']:
        messages.error(request, 'Invalid transaction type')
        return redirect('transactions:transactions_dashboard')
    
    # Get the share transaction details
    share_txn = ShareTransaction.objects.filter(transaction=transaction).first()
    
    context = {
        'transaction': transaction,
        'member': transaction.member,
        'share_transaction': share_txn,
    }
    return render(request, 'transactions/receipt_shares.html', context)


@login_required
def dividend_receipt(request, pk):
    """Print receipt for dividend payout"""
    dividend_payout = get_object_or_404(DividendPayout, pk=pk)
    
    context = {
        'dividend_payout': dividend_payout,
        'member': dividend_payout.member,
        'dividend': dividend_payout.dividend,
    }
    return render(request, 'transactions/receipt_dividend.html', context)


@login_required
@login_required
def transaction_detail_modal(request, pk):
    """AJAX view to return transaction details as a modal"""
    try:
        transaction = get_object_or_404(Transaction, pk=pk)
        
        # Get related objects based on transaction type
        share_transaction = None
        if transaction.transaction_type in ['share_purchase', 'share_transfer']:
            share_transaction = ShareTransaction.objects.filter(transaction=transaction).first()
        
        context = {
            'transaction': transaction,
            'member': transaction.member,
            'share_transaction': share_transaction,
            'loan': transaction.related_loan,
            'account': transaction.savings_account,
        }
        return render(request, 'transactions/transaction_detail_modal.html', context)
    except Exception as e:
        return render(request, 'transactions/transaction_detail_modal.html', {
            'error': str(e),
        }, status=500)


# AJAX Views for Modals
@login_required
def share_purchase_ajax(request):
    """AJAX endpoint for share purchase modal"""
    if request.method == 'GET':
        # Return the modal HTML
        member_id = request.GET.get('member')
        member = get_object_or_404(Member, pk=member_id) if member_id else None
        return render(request, 'transactions/share_purchase_modal.html', {'member': member})
    
    if request.method == 'POST':
        try:
            # Debug: log incoming POST data for troubleshooting
            print('Share purchase POST data:', dict(request.POST))

            member_id = request.POST.get('member')
            if not member_id:
                return JsonResponse({'success': False, 'message': 'Member is required.'}, status=400)
            try:
                member = Member.objects.get(pk=member_id)
            except Member.DoesNotExist:
                return JsonResponse({'success': False, 'message': 'Member not found.'}, status=400)

            # Validate number_of_shares
            nos = request.POST.get('number_of_shares')
            if not nos:
                return JsonResponse({'success': False, 'message': 'Number of shares is required.'}, status=400)
            try:
                number_of_shares = int(nos)
            except Exception:
                return JsonResponse({'success': False, 'message': 'Invalid number_of_shares value.'}, status=400)

            # Validate price_per_share
            pps = request.POST.get('price_per_share')
            if not pps:
                return JsonResponse({'success': False, 'message': 'Price per share is required.'}, status=400)
            try:
                price_per_share = Decimal(pps)
            except Exception:
                return JsonResponse({'success': False, 'message': 'Invalid price_per_share value.'}, status=400)

            total_amount = number_of_shares * price_per_share

            payment_method = request.POST.get('payment_method', 'cash')
            from_savings_account_id = request.POST.get('from_savings_account')

            # If payment_method is 'savings' but no account was provided, attempt server-side fallback
            auto_selected_account = False
            if payment_method == 'savings' and not from_savings_account_id:
                # Try to find an active savings account with sufficient balance
                # First priority: use available_balance; fallback to current_balance if available_balance is 0/null
                fallback_acc = SavingsAccount.objects.filter(
                    member=member, 
                    status='active'
                ).order_by('id').first()
                
                if fallback_acc:
                    # Check if account has sufficient balance (prefer available_balance, fallback to current_balance)
                    available = fallback_acc.available_balance if fallback_acc.available_balance else fallback_acc.current_balance
                    if available and available >= total_amount:
                        from_savings_account_id = str(fallback_acc.pk)
                        auto_selected_account = True
                        print(f"Auto-selected savings account {fallback_acc.pk} (balance: {available}) for member {member.pk} during share purchase")
                    else:
                        # Account exists but doesn't have enough balance
                        avail_display = available or Decimal('0')
                        return JsonResponse({
                            'success': False, 
                            'message': f'No active savings account has sufficient available balance to cover UGX {total_amount}. Available: UGX {avail_display}. Please deposit funds or choose a different payment method.'
                        }, status=400)
                else:
                    return JsonResponse({'success': False, 'message': 'Please select a savings account to deduct from.'}, status=400)

            # Helper to generate next transaction number
            def next_txn_number():
                last_transaction = Transaction.objects.order_by('-id').first()
                if last_transaction and last_transaction.transaction_number:
                    try:
                        last_num = int(last_transaction.transaction_number.split('-')[1])
                        return f"TXN-{last_num + 1:08d}"
                    except (ValueError, IndexError):
                        return f"TXN-{Transaction.objects.count() + 1:08d}"
                return "TXN-00000001"

            savings_account = None
            # If user chose to deduct from a savings account, perform withdrawal first
            if payment_method == 'savings' and from_savings_account_id:
                savings_account = get_object_or_404(SavingsAccount, pk=from_savings_account_id, member=member, status='active')
                # Ensure sufficient balance (check available_balance first, fallback to current_balance)
                account_balance = savings_account.available_balance if savings_account.available_balance else savings_account.current_balance
                if not account_balance or account_balance < total_amount:
                    avail = account_balance or Decimal('0')
                    if auto_selected_account:
                        return JsonResponse({'success': False, 'message': f'Auto-selected account {savings_account.account_number} has insufficient available balance (UGX {avail}). Please choose a different account or deposit funds.'}, status=400)
                    return JsonResponse({'success': False, 'message': f'Insufficient savings balance for this purchase. Available: UGX {avail}.'}, status=400)

                from django.db import transaction as db_transaction

                # Perform withdrawal and share purchase atomically to avoid partial updates
                with db_transaction.atomic():
                    # Create withdrawal transaction
                    withdrawal_number = next_txn_number()
                    withdrawal_txn = Transaction.objects.create(
                        transaction_number=withdrawal_number,
                        member=member,
                        transaction_type='savings_withdrawal',
                        amount=total_amount,
                        payment_method='internal_transfer',
                        reference_number=request.POST.get('reference_number', ''),
                        description=f'Deduction for share purchase',
                        transaction_date=timezone.now().date(),
                        processed_by=request.user,
                        status='completed',
                        savings_account=savings_account,
                        balance_before=savings_account.current_balance,
                    )

                    # Adjust account balances (sync both current and available)
                    savings_account.current_balance = (savings_account.current_balance or Decimal('0')) - total_amount
                    savings_account.available_balance = (savings_account.available_balance or Decimal('0')) - total_amount
                    savings_account.save()

                    # Update withdrawal balance_after and save
                    withdrawal_txn.balance_after = savings_account.current_balance
                    withdrawal_txn.save()
                    
                    print(f"Share purchase withdrawal: deducted {total_amount} from account {savings_account.pk}, new balance: {savings_account.current_balance}, available: {savings_account.available_balance}")

            # Now create share purchase transaction (linking savings_account if used)
            transaction_number = next_txn_number()
            transaction = Transaction.objects.create(
                transaction_number=transaction_number,
                member=member,
                transaction_type='share_purchase',
                amount=total_amount,
                payment_method=('internal_transfer' if savings_account else payment_method),
                reference_number=request.POST.get('reference_number', ''),
                description=f'Purchase of {number_of_shares} shares',
                transaction_date=timezone.now().date(),
                processed_by=request.user,
                status='completed',
                savings_account=(savings_account if savings_account else None),
            )

            # Create share transaction details
            share_transaction = ShareTransaction.objects.create(
                member=member,
                transaction=transaction,
                transaction_type='purchase',
                number_of_shares=number_of_shares,
                price_per_share=price_per_share,
                total_amount=total_amount,
                transaction_date=timezone.now().date()
            )
            
            # Note: member.total_shares and member.share_value are automatically updated 
            # by Transaction.save() method. No need to manually update here to avoid double counting.
            
            return JsonResponse({
                'success': True,
                'message': f'{number_of_shares} shares purchased successfully for {member.get_full_name()}!',
                'transaction_id': share_transaction.pk,
                'total_amount': float(total_amount)
            })
            
        except Member.DoesNotExist:
            return JsonResponse({
                'success': False,
                'errors': {'member': ['Member not found']}
            }, status=400)
        except Exception as e:
            return JsonResponse({
                'success': False,
                'errors': {'__all__': [str(e)]}
            }, status=400)
    
    return JsonResponse({'success': False, 'errors': {'__all__': ['Invalid request method']}}, status=400)


@login_required
def savings_deposit_ajax(request):
    """AJAX endpoint for savings deposit modal"""
    if request.method == 'GET':
        # Return the modal HTML
        member_id = request.GET.get('member')
        member = get_object_or_404(Member, pk=member_id) if member_id else None
        savings_accounts = member.savings_accounts.filter(status='active').order_by('account_type', 'account_number') if member else []
        return render(request, 'transactions/deposit_modal.html', {
            'member': member,
            'savings_accounts': savings_accounts,
        })
    
    if request.method == 'POST':
        try:
            # Debug logging
            print(f"=== Savings Deposit Request ===")
            print(f"POST data: {request.POST}")
            print(f"User: {request.user}")
            
            # Validate required fields
            member_id = request.POST.get('member')
            amount_str = request.POST.get('amount')
            
            if not member_id:
                return JsonResponse({
                    'success': False,
                    'message': 'Please select a member',
                    'errors': {'member': ['This field is required']}
                }, status=400)
            
            if not amount_str:
                return JsonResponse({
                    'success': False,
                    'message': 'Please enter an amount',
                    'errors': {'amount': ['This field is required']}
                }, status=400)
            
            member = Member.objects.get(pk=member_id)
            amount = Decimal(amount_str)
            
            if amount <= 0:
                return JsonResponse({
                    'success': False,
                    'message': 'Amount must be greater than zero',
                    'errors': {'amount': ['Amount must be greater than zero']}
                }, status=400)
            
            account_id = request.POST.get('account_id')
            account_type = request.POST.get('account_type', 'regular')
            payment_method = request.POST.get('payment_method', 'cash')
            notes = request.POST.get('notes', '')
            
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

            if account_id:
                savings_account = get_object_or_404(SavingsAccount, pk=account_id, member=member, status='active')
                account_type = savings_account.account_type
            else:
                valid_types = {choice[0] for choice in SavingsAccount.ACCOUNT_TYPES}
                account_type_value = account_type if account_type in valid_types else 'regular'
                suffix = account_type_value.upper()[:3] or 'REG'
                base_number = f"SAV-{member.member_number}-{suffix}"
                account_number = base_number
                counter = 1
                while SavingsAccount.objects.filter(account_number=account_number).exists():
                    counter += 1
                    account_number = f"{base_number}-{counter}"

                savings_account = SavingsAccount.objects.create(
                    account_number=account_number,
                    member=member,
                    account_type=account_type_value,
                    current_balance=0,
                    available_balance=0,
                    status='active',
                    created_by=request.user
                )
                account_type = account_type_value
            
            # Ensure notes includes account reference for later lookup
            import json
            try:
                notes_obj = json.loads(notes) if notes else {}
                if not isinstance(notes_obj, dict):
                    notes_obj = {'notes_text': str(notes)}
            except Exception:
                notes_obj = {'notes_text': str(notes)}

            notes_obj.update({
                'account_id': int(savings_account.pk),
                'account_number': savings_account.account_number,
            })
            notes_json = json.dumps(notes_obj)

            # Create transaction
            transaction = Transaction.objects.create(
                transaction_number=transaction_number,
                member=member,
                transaction_type='savings_deposit',
                amount=amount,
                payment_method=payment_method,
                description=f'Savings deposit to {account_type} account',
                notes=notes_json,
                savings_account=savings_account,
                transaction_date=timezone.now().date(),
                processed_by=request.user,
                balance_before=savings_account.current_balance,
                balance_after=savings_account.current_balance + amount,
                status='completed'
            )
            
            # Update savings account balance (both current and available)
            savings_account.current_balance += amount
            savings_account.available_balance = (savings_account.available_balance or Decimal('0')) + amount
            savings_account.save()
            
            # Note: member.total_savings is automatically updated by Transaction.save() method
            # No need to manually update here to avoid double counting
            
            # Send email notification (optional - won't fail transaction if email fails)
            try:
                from .emails import send_savings_deposit_email
                send_savings_deposit_email(transaction, member)
            except Exception as email_error:
                # Log email error but don't fail the transaction
                print(f"Email notification failed: {str(email_error)}")
            
            return JsonResponse({
                'success': True,
                'message': f'UGX {amount:,.0f} deposited successfully to {member.get_full_name()}\'s {account_type} account!',
                'transaction_id': transaction.pk,
                'new_balance': float(savings_account.current_balance),
                'redirect_url': f'/members/{member.member_number}/'
            })
            
        except Member.DoesNotExist:
            return JsonResponse({
                'success': False,
                'message': 'Member not found. Please select a valid member.',
                'errors': {'member': ['Member not found']}
            }, status=400)
        except ValueError as e:
            return JsonResponse({
                'success': False,
                'message': 'Invalid amount format. Please enter a valid number.',
                'errors': {'amount': ['Invalid number format']}
            }, status=400)
        except Exception as e:
            import traceback
            error_details = traceback.format_exc()
            print(f"Savings deposit error: {error_details}")  # Log to console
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
def savings_withdrawal_ajax(request):
    """AJAX endpoint for savings withdrawal modal - requires explicit account selection"""
    if request.method == 'GET':
        # Return the modal HTML
        member_id = request.GET.get('member')
        member = get_object_or_404(Member, pk=member_id) if member_id else None
        savings_accounts = member.savings_accounts.filter(status='active').order_by('account_type', 'account_number') if member else []
        return render(request, 'transactions/withdrawal_modal.html', {
            'member': member,
            'savings_accounts': savings_accounts,
        })
    
    if request.method == 'POST':
        try:
            member = Member.objects.get(pk=request.POST.get('member'))
            amount = Decimal(request.POST.get('amount'))
            account_id = request.POST.get('account_id')
            account_type = request.POST.get('account_type', 'regular')
            
            # Get savings account
            # Require explicit account selection for withdrawals
            if not account_id:
                return JsonResponse({
                    'success': False,
                    'errors': {'account': ['Please select an active savings account to withdraw from.']}
                }, status=400)
            try:
                savings_account = get_object_or_404(SavingsAccount, pk=account_id, member=member, status='active')
                account_type = savings_account.account_type
            except SavingsAccount.DoesNotExist:
                return JsonResponse({
                    'success': False,
                    'errors': {'account': [f'No active savings account found for this member']}
                }, status=400)
            
            # Check if sufficient balance
            if savings_account.current_balance < amount:
                return JsonResponse({
                    'success': False,
                    'errors': {'amount': [f'Insufficient balance. Available: UGX {savings_account.current_balance:,.2f}']}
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
            
            # Ensure notes includes account reference for later lookup
            import json
            reason = request.POST.get('reason', '')
            try:
                notes_obj = json.loads(reason) if reason else {}
                if not isinstance(notes_obj, dict):
                    notes_obj = {'notes_text': str(reason)}
            except Exception:
                notes_obj = {'notes_text': str(reason)}

            notes_obj.update({
                'account_id': int(savings_account.pk),
                'account_number': savings_account.account_number,
            })
            notes_json = json.dumps(notes_obj)

            # Create transaction
            transaction = Transaction.objects.create(
                transaction_number=transaction_number,
                member=member,
                transaction_type='savings_withdrawal',
                amount=amount,
                payment_method=request.POST.get('payment_method', 'cash'),
                description=f'Savings withdrawal from {account_type} account',
                notes=notes_json,
                savings_account=savings_account,
                transaction_date=timezone.now().date(),
                processed_by=request.user,
                balance_before=savings_account.current_balance,
                balance_after=savings_account.current_balance - amount,
                status='completed'
            )
            
            # Update savings account balance (both current and available)
            savings_account.current_balance -= amount
            savings_account.available_balance = (savings_account.available_balance or Decimal('0')) - amount
            savings_account.save()
            
            # Note: member.total_savings is automatically updated by Transaction.save() method
            # No need to manually update here to avoid double counting
            
            # Send email notification (optional - won't fail transaction if email fails)
            try:
                from .emails import send_savings_withdrawal_email
                send_savings_withdrawal_email(transaction, member)
            except Exception as email_error:
                # Log email error but don't fail the transaction
                print(f"Email notification failed: {str(email_error)}")
            
            return JsonResponse({
                'success': True,
                'message': f'UGX {amount:,.2f} withdrawn successfully from {member.get_full_name()}\'s {account_type} account!',
                'transaction_id': transaction.pk,
                'new_balance': float(savings_account.current_balance)
            })
            
        except Member.DoesNotExist:
            return JsonResponse({
                'success': False,
                'errors': {'member': ['Member not found']}
            }, status=400)
        except Exception as e:
            return JsonResponse({
                'success': False,
                'errors': {'__all__': [str(e)]}
            }, status=400)
    
    return JsonResponse({'success': False, 'errors': {'__all__': ['Invalid request method']}}, status=400)


# Transaction List Views
@login_required
def deposits_list(request):
    """List all deposit transactions (savings deposits and share purchases)"""
    from django.db.models import Sum, Count, Q
    from django.core.paginator import Paginator
    
    # Get all deposit transactions (loan disbursements into a savings account count as deposits)
    deposits = Transaction.objects.filter(
        Q(transaction_type='savings_deposit') | Q(transaction_type='share_purchase') |
        Q(transaction_type='loan_disbursement', savings_account__isnull=False)
    ).select_related('member', 'processed_by').order_by('-transaction_date', '-created_at')
    
    # Filters
    member_id = request.GET.get('member')
    transaction_type = request.GET.get('type')
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    
    if member_id:
        deposits = deposits.filter(member_id=member_id)
    if transaction_type:
        deposits = deposits.filter(transaction_type=transaction_type)
    if date_from:
        deposits = deposits.filter(transaction_date__gte=date_from)
    if date_to:
        deposits = deposits.filter(transaction_date__lte=date_to)
    
    # Statistics
    stats = deposits.aggregate(
        total_amount=Sum('amount'),
        total_count=Count('id')
    )
    
    # Pagination
    paginator = Paginator(deposits, 50)
    page = request.GET.get('page', 1)
    deposits_page = paginator.get_page(page)
    
    context = {
        'deposits': deposits_page,
        'stats': stats,
        'members': Member.objects.filter(is_active_member=True).order_by('first_name', 'last_name'),
    }
    return render(request, 'transactions/deposits_list.html', context)


@login_required
def withdrawals_list(request):
    """Comprehensive withdrawals management dashboard with statistics and filtering"""
    from django.db.models import Sum, Count, Avg, Q
    from django.core.paginator import Paginator
    from datetime import datetime, timedelta
    
    # Base queryset for withdrawals
    withdrawals = Transaction.objects.filter(
        transaction_type='savings_withdrawal'
    ).select_related('member', 'processed_by')
    
    # Get filter parameters
    search = request.GET.get('search', '')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    status = request.GET.get('status', '')
    
    # Apply filters
    if search:
        withdrawals = withdrawals.filter(
            Q(member__first_name__icontains=search) |
            Q(member__last_name__icontains=search) |
            Q(member__member_number__icontains=search) |
            Q(transaction_number__icontains=search)
        )
    
    if date_from:
        withdrawals = withdrawals.filter(transaction_date__gte=date_from)
    
    if date_to:
        withdrawals = withdrawals.filter(transaction_date__lte=date_to)
    
    if status:
        withdrawals = withdrawals.filter(status=status)
    
    # Calculate statistics
    today = datetime.now().date()
    week_start = today - timedelta(days=today.weekday())
    month_start = today.replace(day=1)
    year_start = today.replace(month=1, day=1)
    
    stats = {
        'today_count': Transaction.objects.filter(
            transaction_type='savings_withdrawal',
            transaction_date=today
        ).count(),
        'today_total': Transaction.objects.filter(
            transaction_type='savings_withdrawal',
            transaction_date=today
        ).aggregate(Sum('amount'))['amount__sum'] or 0,
        
        'week_count': Transaction.objects.filter(
            transaction_type='savings_withdrawal',
            transaction_date__gte=week_start
        ).count(),
        'week_total': Transaction.objects.filter(
            transaction_type='savings_withdrawal',
            transaction_date__gte=week_start
        ).aggregate(Sum('amount'))['amount__sum'] or 0,
        
        'month_count': Transaction.objects.filter(
            transaction_type='savings_withdrawal',
            transaction_date__gte=month_start
        ).count(),
        'month_total': Transaction.objects.filter(
            transaction_type='savings_withdrawal',
            transaction_date__gte=month_start
        ).aggregate(Sum('amount'))['amount__sum'] or 0,
        
        'year_count': Transaction.objects.filter(
            transaction_type='savings_withdrawal',
            transaction_date__gte=year_start
        ).count(),
        'year_total': Transaction.objects.filter(
            transaction_type='savings_withdrawal',
            transaction_date__gte=year_start
        ).aggregate(Sum('amount'))['amount__sum'] or 0,
        
        'all_time_count': Transaction.objects.filter(
            transaction_type='savings_withdrawal'
        ).count(),
    }
    
    # Total withdrawals
    total_withdrawals = Transaction.objects.filter(
        transaction_type='savings_withdrawal'
    ).aggregate(Sum('amount'))['amount__sum'] or 0
    
    # Average withdrawal
    average_withdrawal = Transaction.objects.filter(
        transaction_type='savings_withdrawal'
    ).aggregate(Avg('amount'))['amount__avg'] or 0
    
    # Recent 5 withdrawals
    recent_withdrawals = Transaction.objects.filter(
        transaction_type='savings_withdrawal'
    ).select_related('member', 'processed_by').order_by('-created_at', '-id')[:5]
    
    # Highest withdrawals
    highest_withdrawals = Transaction.objects.filter(
        transaction_type='savings_withdrawal'
    ).select_related('member').order_by('-amount')[:5]
    
    # Paginate all withdrawals
    withdrawals = withdrawals.order_by('-transaction_date', '-created_at')
    paginator = Paginator(withdrawals, 25)
    page_number = request.GET.get('page', 1)
    page_obj = paginator.get_page(page_number)
    
    context = {
        'stats': stats,
        'total_withdrawals': total_withdrawals,
        'average_withdrawal': average_withdrawal,
        'recent_withdrawals': recent_withdrawals,
        'highest_withdrawals': highest_withdrawals,
        'page_obj': page_obj,
    }
    
    return render(request, 'transactions/withdrawals_management.html', context)


@login_required
def all_transactions_list(request):
    """List all SACCO transactions with comprehensive filters"""
    from django.db.models import Sum, Count, Q
    from django.core.paginator import Paginator
    
    # Get all SACCO transactions
    transactions = Transaction.objects.select_related(
        'member', 'processed_by'
    ).order_by('-transaction_date', '-created_at')
    
    # Filters
    member_id = request.GET.get('member')
    transaction_type = request.GET.get('type')
    status = request.GET.get('status')
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    search = request.GET.get('search')
    
    if member_id:
        transactions = transactions.filter(member_id=member_id)
    if transaction_type:
        transactions = transactions.filter(transaction_type=transaction_type)
    if status:
        transactions = transactions.filter(status=status)
    if date_from:
        transactions = transactions.filter(transaction_date__gte=date_from)
    if date_to:
        transactions = transactions.filter(transaction_date__lte=date_to)
    if search:
        transactions = transactions.filter(
            Q(member__first_name__icontains=search) |
            Q(member__last_name__icontains=search) |
            Q(member__member_number__icontains=search) |
            Q(description__icontains=search)
        )
    
    # Statistics by type
    stats = {
        'total': transactions.aggregate(total=Sum('amount'), count=Count('id')),
        'deposits': transactions.filter(
            Q(transaction_type='savings_deposit') | Q(transaction_type='share_purchase') |
            Q(transaction_type='loan_disbursement', savings_account__isnull=False)
        ).aggregate(total=Sum('amount'), count=Count('id')),
        'withdrawals': transactions.filter(
            transaction_type='savings_withdrawal'
        ).aggregate(total=Sum('amount'), count=Count('id')),
    }
    
    # Pagination
    paginator = Paginator(transactions, 50)
    page = request.GET.get('page', 1)
    transactions_page = paginator.get_page(page)
    
    context = {
        'transactions': transactions_page,
        'stats': stats,
        'members': Member.objects.filter(is_active_member=True).order_by('first_name', 'last_name'),
        'transaction_types': Transaction.TRANSACTION_TYPES,
    }
    return render(request, 'transactions/all_transactions_list.html', context)
