"""
Email notifications for SACCO transactions
"""
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.conf import settings
from django.utils.html import strip_tags
from sacco_settings.models import ClinicSettings


def _email_context(**values):
    try:
        organization_name = ClinicSettings.get_settings().sacco_name or 'Corelon SACCO System'
    except Exception:
        organization_name = 'Corelon SACCO System'
    context = {
        'organization_name': organization_name,
        'portal_url': getattr(settings, 'MEMBER_PORTAL_URL', ''),
    }
    context.update(values)
    return context


def send_savings_deposit_email(transaction, member):
    """Send email notification for savings deposit"""
    subject = f'Savings Deposit Confirmation - {transaction.transaction_number}'
    
    context = _email_context(
        member=member,
        transaction=transaction,
        transaction_type='Savings Deposit',
    )
    
    html_message = render_to_string('emails/savings_deposit.html', context)
    plain_message = strip_tags(html_message)
    
    try:
        send_mail(
            subject=subject,
            message=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[member.email] if member.email else [],
            html_message=html_message,
            fail_silently=True,
        )
        return True
    except Exception as e:
        print(f"Failed to send savings deposit email: {e}")
        return False


def send_savings_withdrawal_email(transaction, member):
    """Send email notification for savings withdrawal"""
    subject = f'Savings Withdrawal Confirmation - {transaction.transaction_number}'
    
    context = _email_context(
        member=member,
        transaction=transaction,
        transaction_type='Savings Withdrawal',
    )
    
    html_message = render_to_string('emails/savings_withdrawal.html', context)
    plain_message = strip_tags(html_message)
    
    try:
        send_mail(
            subject=subject,
            message=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[member.email] if member.email else [],
            html_message=html_message,
            fail_silently=True,
        )
        return True
    except Exception as e:
        print(f"Failed to send savings withdrawal email: {e}")
        return False


def send_loan_application_email(loan, member):
    """Send email notification for loan application"""
    subject = f'Loan Application Received - {loan.loan_number}'
    
    context = _email_context(
        member=member,
        loan=loan,
    )
    
    html_message = render_to_string('emails/loan_application.html', context)
    plain_message = strip_tags(html_message)
    
    try:
        send_mail(
            subject=subject,
            message=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[member.email] if member.email else [],
            html_message=html_message,
            fail_silently=True,
        )
        return True
    except Exception as e:
        print(f"Failed to send loan application email: {e}")
        return False


def send_loan_disbursement_email(loan, transaction, member):
    """Send email notification for loan disbursement"""
    subject = f'Loan Disbursement Confirmation - {loan.loan_number}'
    
    context = _email_context(
        member=member,
        loan=loan,
        transaction=transaction,
    )
    
    html_message = render_to_string('emails/loan_disbursement.html', context)
    plain_message = strip_tags(html_message)
    
    try:
        send_mail(
            subject=subject,
            message=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[member.email] if member.email else [],
            html_message=html_message,
            fail_silently=True,
        )
        return True
    except Exception as e:
        print(f"Failed to send loan disbursement email: {e}")
        return False


def send_loan_repayment_email(loan, transaction, member):
    """Send email notification for loan repayment"""
    subject = f'Loan Repayment Confirmation - {loan.loan_number}'
    
    context = _email_context(
        member=member,
        loan=loan,
        transaction=transaction,
    )
    
    html_message = render_to_string('emails/loan_repayment.html', context)
    plain_message = strip_tags(html_message)
    
    try:
        send_mail(
            subject=subject,
            message=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[member.email] if member.email else [],
            html_message=html_message,
            fail_silently=True,
        )
        return True
    except Exception as e:
        print(f"Failed to send loan repayment email: {e}")
        return False


def send_loan_completion_email(loan, member):
    """Send email notification for loan completion"""
    subject = f'Loan Fully Repaid - Congratulations! - {loan.loan_number}'
    
    context = _email_context(
        member=member,
        loan=loan,
    )
    
    html_message = render_to_string('emails/loan_completion.html', context)
    plain_message = strip_tags(html_message)
    
    try:
        send_mail(
            subject=subject,
            message=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[member.email] if member.email else [],
            html_message=html_message,
            fail_silently=True,
        )
        return True
    except Exception as e:
        print(f"Failed to send loan completion email: {e}")
        return False
