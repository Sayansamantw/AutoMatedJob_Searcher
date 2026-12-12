"""Email delivery via Gmail SMTP or Resend API."""

from __future__ import annotations

import logging
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import requests

from src.config import RuntimeSecrets

logger = logging.getLogger(__name__)


def send_via_smtp(
    secrets: RuntimeSecrets,
    subject: str,
    html_body: str,
    text_body: str,
) -> None:
    """Send multipart HTML + plain-text email using Gmail SMTP SSL."""
    if not secrets.smtp_email or not secrets.smtp_app_password:
        raise ValueError(
            "SMTP_EMAIL and SMTP_APP_PASSWORD must be configured to send via Gmail SMTP."
        )
    if not secrets.recipient_email:
        raise ValueError("RECIPIENT_EMAIL must be configured.")

    app_password = secrets.smtp_app_password.replace(" ", "")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = f"Job Radar <{secrets.smtp_email}>"
    msg["To"] = secrets.recipient_email
    msg.attach(MIMEText(text_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
        try:
            server.login(secrets.smtp_email, app_password)
        except (smtplib.SMTPAuthenticationError, smtplib.SMTPServerDisconnected) as exc:
            # Gmail closes the connection if smtplib retries AUTH LOGIN after a 535 BadCredentials on AUTH PLAIN.
            raise RuntimeError(
                "Gmail SMTP authentication failed for SMTP_EMAIL / SMTP_APP_PASSWORD. "
                "Ensure 2-Step Verification is enabled on your Google Account and "
                "SMTP_APP_PASSWORD is a valid 16-character Google App Password "
                "(not your regular Gmail login password)."
            ) from exc
        server.sendmail(secrets.smtp_email, [secrets.recipient_email], msg.as_string())

    logger.info("Digest email sent via Gmail SMTP to %s", secrets.recipient_email)


def send_via_resend(
    secrets: RuntimeSecrets,
    subject: str,
    html_body: str,
    text_body: str,
) -> None:
    """Send email via Resend REST API when RESEND_API_KEY is configured."""
    if not secrets.resend_api_key or not secrets.recipient_email:
        raise ValueError("RESEND_API_KEY and RECIPIENT_EMAIL are required for Resend.")

    resp = requests.post(
        "https://api.resend.com/emails",
        headers={
            "Authorization": f"Bearer {secrets.resend_api_key}",
            "Content-Type": "application/json",
        },
        json={
            "from": secrets.resend_from,
            "to": [secrets.recipient_email],
            "subject": subject,
            "html": html_body,
            "text": text_body,
        },
        timeout=25,
    )
    resp.raise_for_status()
    logger.info("Digest email sent via Resend API to %s", secrets.recipient_email)


def send_digest_email(
    secrets: RuntimeSecrets,
    subject: str,
    html_body: str,
    text_body: str,
) -> str:
    """Dispatch the email using available credentials (Gmail SMTP preferred, Resend fallback).

    Returns the provider name used ('smtp' or 'resend').
    """
    if secrets.smtp_email and secrets.smtp_app_password:
        send_via_smtp(secrets, subject, html_body, text_body)
        return "smtp"
    if secrets.resend_api_key:
        send_via_resend(secrets, subject, html_body, text_body)
        return "resend"
    raise RuntimeError(
        "No email credentials found. Set SMTP_EMAIL + SMTP_APP_PASSWORD (Gmail App Password) "
        "or RESEND_API_KEY in GitHub Actions Secrets / .env."
    )
