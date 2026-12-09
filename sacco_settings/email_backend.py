"""Email backend that applies the configured SACCO name to outgoing senders."""
from email.utils import formataddr, parseaddr

from django.conf import settings
from django.core.mail.backends.smtp import EmailBackend as DjangoSMTPEmailBackend


def dynamic_sender_email(original=None):
    original = original or getattr(settings, "DEFAULT_FROM_EMAIL", "")
    original_name, email_address = parseaddr(original)
    display_name = original_name

    try:
        from sacco_settings.models import ClinicSettings
        display_name = ClinicSettings.get_settings().sacco_name or display_name
    except Exception:
        pass

    if not display_name:
        display_name = "SACCO"

    if email_address:
        return formataddr((display_name, email_address))
    return original


class SaccoEmailBackend(DjangoSMTPEmailBackend):
    def _send(self, email_message):
        email_message.from_email = dynamic_sender_email(
            email_message.from_email or getattr(settings, "DEFAULT_FROM_EMAIL", "")
        )
        return super()._send(email_message)
