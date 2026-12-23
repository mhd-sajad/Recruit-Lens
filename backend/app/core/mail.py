"""Sends one email through your own mail server."""

import logging
import smtplib
import ssl
from email.message import EmailMessage

from app.config import settings

logger = logging.getLogger(__name__)


def send_message(message: EmailMessage) -> str | None:
    """Returns None when the server accepted the message, otherwise a reason to show."""
    context = ssl.create_default_context()
    kind = settings.SMTP_SECURITY
    try:
        connection = (
            smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20, context=context)
            if kind == "ssl"
            else smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=20)
        )
        with connection as smtp:
            if kind == "starttls":
                smtp.starttls(context=context)
            if settings.SMTP_USERNAME:
                smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            smtp.send_message(message)
    except smtplib.SMTPRecipientsRefused:
        return "The mail server refused this address"
    except smtplib.SMTPAuthenticationError:
        return "The mail server refused the user name or password in the settings file"
    except (smtplib.SMTPException, OSError) as e:
        # Never log the message or the address.
        logger.warning("Email was not sent: %s", type(e).__name__)
        return "The mail server could not be reached or did not accept the email"
    return None
