"""Transactional email — arch §21.1, §37.2 (SES integration).

``SesEmailSender`` is used when SES credentials are configured; otherwise
``DevEmailSender`` logs (and records) the message so flows stay testable
without network access. Sending is best-effort after the DB commit: a
delivery failure is logged, never rolls back the account.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Protocol

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class EmailMessage:
    to: str
    subject: str
    html: str
    text: str = ""
    tags: tuple[str, ...] = field(default_factory=tuple)


class EmailSender(Protocol):
    def send(self, message: EmailMessage) -> None: ...


class DevEmailSender:
    """Development/test sender: records messages instead of delivering."""

    def __init__(self, sink: list[EmailMessage] | None = None) -> None:
        self.sent: list[EmailMessage] = sink if sink is not None else []

    def send(self, message: EmailMessage) -> None:
        self.sent.append(message)
        logger.info("dev email to=%s subject=%r", message.to, message.subject)


class SesEmailSender:
    """Amazon SES sender (boto3); used when credentials are configured."""

    def __init__(self) -> None:
        settings = get_settings()
        import boto3  # lazy import: only needed when SES is configured

        self._client = boto3.client(
            "ses",
            region_name=settings.ses_region,
            aws_access_key_id=settings.ses_access_key_id,
            aws_secret_access_key=settings.ses_secret_access_key,
        )
        self._from = settings.email_from

    def send(self, message: EmailMessage) -> None:
        self._client.send_email(
            Source=self._from,
            Destination={"ToAddresses": [message.to]},
            Message={
                "Subject": {"Data": message.subject, "Charset": "utf-8"},
                "Body": {
                    "Html": {"Data": message.html, "Charset": "utf-8"},
                    "Text": {"Data": message.text or message.subject, "Charset": "utf-8"},
                },
            },
        )


@lru_cache
def get_email_sender() -> EmailSender:
    """Factory: SES when configured, dev fallback otherwise."""
    settings = get_settings()
    if settings.ses_access_key_id and settings.ses_secret_access_key:
        return SesEmailSender()
    return DevEmailSender()


def verification_email(to: str, token: str, base_url: str) -> EmailMessage:
    """Email-verification message with the single-use token link."""
    url = f"{base_url.rstrip('/')}/auth/verify?token={token}"
    subject = "Verify your Nyaya account"
    html = (
        "<p>Welcome to Nyaya.</p>"
        f"<p>Please confirm your email address by opening this link:</p>"
        f'<p><a href="{url}">{url}</a></p>'
        "<p>The link expires in 30 minutes. If you did not create an account, "
        "you can ignore this email.</p>"
    )
    text = f"Verify your Nyaya account: {url} (expires in 30 minutes)."
    return EmailMessage(to=to, subject=subject, html=html, text=text, tags=("verify_email",))


def reset_password_email(to: str, token: str, base_url: str) -> EmailMessage:
    """Password-reset message with the single-use token link (30-min TTL, §22.2)."""
    url = f"{base_url.rstrip('/')}/auth/reset?token={token}"
    subject = "Reset your Nyaya password"
    html = (
        "<p>We received a request to reset the password for your Nyaya account.</p>"
        f'<p><a href="{url}">{url}</a></p>'
        "<p>The link expires in 30 minutes and can be used only once. If you did "
        "not request a reset, you can ignore this email — your password will not "
        "change.</p>"
    )
    text = f"Reset your Nyaya password: {url} (expires in 30 minutes, single-use)."
    return EmailMessage(to=to, subject=subject, html=html, text=text, tags=("password_reset",))
