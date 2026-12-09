"""Real email delivery for verification and password reset.

Local/test mode may use an explicit console transport. Production refuses the
console transport so a deployment can never pretend that email was delivered.
"""
from __future__ import annotations

import smtplib
from email.message import EmailMessage
from email.utils import formataddr

from config.settings import settings
from core.logging_config import logger


class EmailDeliveryError(RuntimeError):
    """Raised when an email cannot be delivered or email is misconfigured."""


def send_email(*, recipient: str, subject: str, text: str) -> None:
    transport = settings.email_transport
    if transport == "console":
        if settings.is_production:
            raise EmailDeliveryError(
                "Email delivery is not configured. Set OMNILOGY_EMAIL_TRANSPORT=smtp and SMTP settings."
            )
        logger.info("LOCAL EMAIL (not delivered) to=%s subject=%s", recipient, subject)
        return
    if transport != "smtp":
        raise EmailDeliveryError("Unsupported email transport.")
    if not (settings.smtp_host and settings.smtp_sender):
        raise EmailDeliveryError("SMTP host and sender are not configured.")

    message = EmailMessage()
    message["From"] = formataddr((settings.smtp_sender_name, settings.smtp_sender))
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(text)

    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as client:
            if settings.smtp_starttls:
                client.starttls()
            if settings.smtp_username:
                client.login(settings.smtp_username, settings.smtp_password)
            client.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        logger.warning("Email delivery failed: %s", type(exc).__name__)
        raise EmailDeliveryError("Email delivery failed. Try again later.") from exc


def public_base_url() -> str:
    return settings.public_base_url or "http://localhost:8501"


def send_verification_email(*, recipient: str, username: str, token: str) -> None:
    link = f"{public_base_url()}/?page=verify&token={token}"
    send_email(
        recipient=recipient,
        subject="Verify your OMNILOGY account",
        text=(
            f"Hello {username},\n\n"
            "Confirm your email address to activate your OMNILOGY research account:\n\n"
            f"{link}\n\n"
            f"This link expires in {settings.verification_token_hours} hours.\n"
            "If you did not create this account, ignore this message.\n"
        ),
    )


def send_password_reset_email(*, recipient: str, username: str, token: str) -> None:
    link = f"{public_base_url()}/?page=reset&token={token}"
    send_email(
        recipient=recipient,
        subject="Reset your OMNILOGY password",
        text=(
            f"Hello {username},\n\n"
            "A password reset was requested for your OMNILOGY account:\n\n"
            f"{link}\n\n"
            f"This link expires in {settings.reset_token_minutes} minutes and can be used once.\n"
            "If you did not request this, ignore this message; your password has not changed.\n"
        ),
    )
