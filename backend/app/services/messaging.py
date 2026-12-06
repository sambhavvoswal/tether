"""Outbound email and SMS adapters. Development adapters log instead of sending."""

import logging
import smtplib
from email.message import EmailMessage

from app.core.config import settings

log = logging.getLogger("tether.messaging")

# Development/test outbox so flows (verification links, OTPs) can be exercised.
outbox: list[dict] = []


def send_email(to: str, subject: str, body: str) -> None:
    if settings.email_backend == "console":
        outbox.append({"channel": "email", "to": to, "subject": subject, "body": body})
        if settings.environment != "test":
            log.warning("[email to %s] %s\n%s", to, subject, body)
        return
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
        if settings.smtp_starttls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(msg)


def send_sms(to: str, body: str) -> None:
    # Integrate an Indian SMS/OTP gateway here (DLT-registered templates are
    # required in India). The console adapter only records the message.
    outbox.append({"channel": "sms", "to": to, "body": body})
    if settings.environment != "test":
        log.warning("[sms to %s] %s", to, body)
