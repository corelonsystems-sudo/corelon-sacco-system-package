"""
Email notifications for SACCO members
"""

from django.core.mail import send_mail
from django.conf import settings
from django.template.loader import render_to_string
from sacco_settings.models import ClinicSettings


def _sacco_name():
    return ClinicSettings.get_settings().sacco_name or 'Corelon SACCO System'


def send_welcome_email(member, temporary_password):
    """Send welcome email to new member with login credentials."""
    sacco_name = _sacco_name()
    portal_url = settings.MEMBER_PORTAL_URL
    subject = f'Welcome to {sacco_name} - Your Login Credentials'

    html_message = render_to_string('emails/member_welcome.html', {
        'member': member,
        'temporary_password': temporary_password,
        'sacco_name': sacco_name,
        'organization_name': sacco_name,
        'portal_url': portal_url,
    })

    plain_message = f"""
Welcome to {sacco_name}!

Dear {member.get_full_name()},

Your member account has been successfully created.

ACCOUNT DETAILS:
- Member Number: {member.member_number}
- Account Number: {member.account_number}
- Email/Username: {member.email}
- Temporary Password: {temporary_password}

Sign in: {portal_url}/members/portal/login/

IMPORTANT:
- This is a temporary password.
- You will be asked to choose a new password when you first sign in.
- Keep your credentials secure and never share your password.

Thank you for choosing {sacco_name}.
"""

    try:
        send_mail(
            subject=subject,
            message=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[member.email],
            html_message=html_message,
            fail_silently=False,
        )
        return True
    except Exception as e:
        import logging
        logger = logging.getLogger(__name__)
        logger.error("Failed to send welcome email to %s: %s", member.email, e)
        return False


def send_password_changed_email(member):
    """Send confirmation email after password change."""
    sacco_name = _sacco_name()
    subject = f'{sacco_name} - Password Changed Successfully'

    html_message = render_to_string('emails/member_password_changed.html', {
        'member': member,
        'changed_at': member.last_updated,
        'sacco_name': sacco_name,
        'organization_name': sacco_name,
        'portal_url': getattr(settings, 'MEMBER_PORTAL_URL', ''),
    })

    plain_message = f"""
Password Changed Successfully

Dear {member.get_full_name()},

Your {sacco_name} member portal password was changed successfully.

If you did not make this change, please contact the SACCO office immediately.

Thank you for using {sacco_name}.
"""

    try:
        send_mail(
            subject=subject,
            message=plain_message,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[member.email],
            html_message=html_message,
            fail_silently=True,
        )
        return True
    except Exception as e:
        print(f"Failed to send password change confirmation to {member.email}: {str(e)}")
        return False
