"""Unit tests for email delivery helpers."""

import smtplib
from unittest.mock import MagicMock, patch

import pytest

from src.config import RuntimeSecrets
from src.notifier.email_sender import send_via_smtp


def test_send_via_smtp_strips_app_password_spaces():
    secrets = RuntimeSecrets(
        smtp_email="user@gmail.com",
        smtp_app_password="abcd efgh ijkl mnop",
        recipient_email="user@gmail.com",
    )
    mock_server = MagicMock()
    with patch("src.notifier.email_sender.smtplib.SMTP_SSL") as mock_ssl:
        mock_ssl.return_value.__enter__.return_value = mock_server
        send_via_smtp(secrets, "Subject", "<p>Hi</p>", "Hi")

    mock_server.login.assert_called_once_with("user@gmail.com", "abcdefghijklmnop")
    mock_server.sendmail.assert_called_once()


def test_send_via_smtp_raises_clear_error_on_auth_disconnect():
    secrets = RuntimeSecrets(
        smtp_email="user@gmail.com",
        smtp_app_password="regular_password",
        recipient_email="user@gmail.com",
    )
    mock_server = MagicMock()
    mock_server.login.side_effect = smtplib.SMTPServerDisconnected("Connection unexpectedly closed")
    with patch("src.notifier.email_sender.smtplib.SMTP_SSL") as mock_ssl:
        mock_ssl.return_value.__enter__.return_value = mock_server
        with pytest.raises(RuntimeError, match="16-character Google App Password"):
            send_via_smtp(secrets, "Subject", "<p>Hi</p>", "Hi")
