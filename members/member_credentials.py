"""Staff actions for member portal logins: send/resend credentials and reset password."""
import logging
import secrets
import string

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db.models import Q
from django.template.loader import render_to_string

from sacco_settings.models import ClinicSettings

logger = logging.getLogger(__name__)


class CredentialError(Exception):
    pass


def generate_temporary_password(length=10):
    alphabet = string.ascii_letters + string.digits
    while True:
        pwd = ''.join(secrets.choice(alphabet) for _ in range(length))
        if any(c.isdigit() for c in pwd) and any(c.isalpha() for c in pwd):
            return pwd


def get_member_user(member):
    if not member.email:
        return None
    User = get_user_model()
    return User.objects.filter(Q(username__iexact=member.email) | Q(email__iexact=member.email)).first()


def _check_member_user(user):
    if user.is_staff or user.is_superuser or getattr(user, 'role', 'member') != 'member':
        raise CredentialError('This email belongs to a staff account, so it cannot be changed from here.')


def send_credentials(member):
    """Create the portal login if missing, set a new temporary password and email it.

    Returns (created, email_sent, temporary_password).
    """
    from .member_emails import send_welcome_email

    if not member.email:
        raise CredentialError('Add an email address to this member first.')

    User = get_user_model()
    temporary_password = generate_temporary_password()
    user = get_member_user(member)
    created = user is None
    if created:
        user = User.objects.create_user(
            username=member.email,
            email=member.email,
            password=temporary_password,
            first_name=member.first_name,
            last_name=member.last_name,
        )
        user.role = 'member'
    else:
        _check_member_user(user)
        user.set_password(temporary_password)
        user.is_active = True
    user.must_change_password = True
    user.save()

    try:
        email_sent = bool(send_welcome_email(member, temporary_password))
    except Exception as exc:
        logger.error('Credential email to %s failed: %s', member.email, exc)
        email_sent = False
    return created, email_sent, temporary_password


def reset_password(member):
    """Set a new temporary password on an existing portal login and email it.

    Returns (email_sent, temporary_password).
    """
    if not member.email:
        raise CredentialError('Add an email address to this member first.')
    user = get_member_user(member)
    if user is None:
        raise CredentialError('This member has no portal login yet. Use "Send login credentials" instead.')
    _check_member_user(user)

    temporary_password = generate_temporary_password()
    user.set_password(temporary_password)
    user.is_active = True
    user.must_change_password = True
    user.save()

    try:
        email_sent = send_password_reset_email(member, temporary_password)
    except Exception as exc:
        logger.error('Password reset email to %s failed: %s', member.email, exc)
        email_sent = False
    return email_sent, temporary_password


def sync_member_user_email(member, old_email):
    """Keep the portal login's username/email in step when a member's email changes."""
    new_email = (member.email or '').strip()
    if not old_email or not new_email or old_email.lower() == new_email.lower():
        return
    User = get_user_model()
    user = User.objects.filter(username__iexact=old_email).first()
    if not user or user.is_staff or user.is_superuser or getattr(user, 'role', 'member') != 'member':
        return
    if User.objects.filter(username__iexact=new_email).exclude(pk=user.pk).exists():
        logger.warning('Cannot move portal login %s to %s: username taken', old_email, new_email)
        return
    user.username = new_email
    user.email = new_email
    user.save(update_fields=['username', 'email'])


def send_password_reset_email(member, temporary_password):
    sacco_name = ClinicSettings.get_settings().sacco_name or 'Corelon SACCO System'
    login_url = f'{settings.MEMBER_PORTAL_URL}/members/portal/login/'
    name = member.get_full_name()
    subject = f'{sacco_name} - Your password has been reset'

    text = (
        f'Dear {name},\n\n'
        f'Your {sacco_name} member portal password has been reset by our staff.\n\n'
        f'Login page: {login_url}\n'
        f'Email/Username: {member.email}\n'
        f'Temporary password: {temporary_password}\n\n'
        'You will be asked to choose a new password when you sign in.\n'
        'If you did not request this, please contact us immediately.\n\n'
        f'{sacco_name}'
    )
    html = render_to_string('emails/member_password_reset_staff.html', {
        'member': member,
        'temporary_password': temporary_password,
        'sacco_name': sacco_name,
        'organization_name': sacco_name,
        'portal_url': settings.MEMBER_PORTAL_URL,
        'login_url': login_url,
    })
    return bool(send_mail(subject, text, settings.DEFAULT_FROM_EMAIL, [member.email], html_message=html, fail_silently=False))
