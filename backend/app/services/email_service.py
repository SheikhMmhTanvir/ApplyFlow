"""Transactional email (verification, password reset, reminders).

Providers (``EMAIL_PROVIDER``):
* ``console`` - development: the message is logged and kept in :data:`OUTBOX` (used by tests).
* ``resend``  - https://resend.com HTTPS API (free tier: 3,000 emails/month, 100/day).
* ``brevo``   - https://brevo.com HTTPS API (free tier: 300 emails/day).
* ``gmail_script`` - a Google Apps Script web app that sends through a Gmail account
  (free, no domain or phone needed, ~100 recipients/day). Set ``EMAIL_SCRIPT_URL`` to the web app URL
  and ``EMAIL_API_KEY`` to the shared secret saved in the script. See docs/gmail-apps-script.md.
* ``smtp``    - any SMTP server. Not usable on Render's free plan, which blocks SMTP ports.
* ``none``    - email disabled.
"""

from __future__ import annotations

import re
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage

import httpx

from app.core.config import get_settings
from app.core.logging import get_logger

logger = get_logger(__name__)


@dataclass
class OutgoingEmail:
    to: str
    subject: str
    text: str


OUTBOX: list[OutgoingEmail] = []
_OUTBOX_MAX = 200


def email_configured() -> bool:
    s = get_settings()
    if s.EMAIL_PROVIDER == "console":
        return True
    if s.EMAIL_PROVIDER in ("resend", "brevo"):
        return bool(s.EMAIL_API_KEY.get_secret_value() and s.EMAIL_FROM)
    if s.EMAIL_PROVIDER == "gmail_script":
        return bool(s.EMAIL_API_KEY.get_secret_value() and s.EMAIL_SCRIPT_URL)
    if s.EMAIL_PROVIDER == "smtp":
        return bool(s.SMTP_HOST and (s.EMAIL_FROM or s.SMTP_FROM))
    return False


def _split_sender(value: str) -> tuple[str, str]:
    m = re.match(r"^\s*(.*?)\s*<([^>]+)>\s*$", value)
    if m:
        return m.group(1).strip('" '), m.group(2).strip()
    return "", value.strip()


def send_email(to: str, subject: str, text: str, transport: httpx.BaseTransport | None = None) -> bool:
    """Send one plain-text email. Returns False (and logs) on failure; never raises."""
    s = get_settings()
    provider = s.EMAIL_PROVIDER
    subject = f"[{s.APP_NAME}] {subject}"
    if provider == "none" or not email_configured():
        logger.info("Email not sent: email delivery is not configured", extra={"subject": subject})
        return False
    if provider == "console":
        OUTBOX.append(OutgoingEmail(to=to, subject=subject, text=text))
        del OUTBOX[:-_OUTBOX_MAX]
        logger.info("Email (console provider)", extra={"to_domain": to.split("@")[-1], "subject": subject})
        if s.APP_ENV != "production":
            # Printed as-is: log redaction would turn the token in a link into "***" and make it useless.
            print(f"\n----- email to {to}: {subject} -----\n{text}\n----- end of email -----\n", flush=True)
        return True
    sender = s.EMAIL_FROM or s.SMTP_FROM
    try:
        if provider == "smtp":
            msg = EmailMessage()
            msg["Subject"], msg["From"], msg["To"] = subject, sender, to
            msg.set_content(text)
            with smtplib.SMTP(s.SMTP_HOST, s.SMTP_PORT, timeout=20) as smtp:
                smtp.starttls()
                if s.SMTP_USERNAME:
                    smtp.login(s.SMTP_USERNAME, s.SMTP_PASSWORD.get_secret_value())
                smtp.send_message(msg)
            return True
        key = s.EMAIL_API_KEY.get_secret_value()
        if provider == "gmail_script":
            return _send_via_gmail_script(key, sender, to, subject, text, transport)
        with httpx.Client(timeout=15, transport=transport) as client:
            if provider == "resend":
                resp = client.post(
                    "https://api.resend.com/emails",
                    headers={"Authorization": f"Bearer {key}"},
                    json={"from": sender, "to": [to], "subject": subject, "text": text},
                )
            else:  # brevo
                name, address = _split_sender(sender)
                resp = client.post(
                    "https://api.brevo.com/v3/smtp/email",
                    headers={"api-key": key, "accept": "application/json"},
                    json={
                        "sender": {"email": address, "name": name or s.APP_NAME},
                        "to": [{"email": to}],
                        "subject": subject,
                        "textContent": text,
                    },
                )
        if resp.status_code >= 300:
            logger.warning("Email provider rejected the message", extra={"provider": provider, "status": resp.status_code})
            return False
        return True
    except (OSError, smtplib.SMTPException, httpx.HTTPError) as exc:
        logger.warning("Email delivery failed", extra={"provider": provider, "error": type(exc).__name__})
        return False


def _send_via_gmail_script(
    secret: str, sender: str, to: str, subject: str, text: str, transport: httpx.BaseTransport | None
) -> bool:
    """POST to the Apps Script web app. Google answers with a 302 to the script's output, so follow it."""
    s = get_settings()
    name, _address = _split_sender(sender) if sender else ("", "")
    # Apps Script web apps redirect POST -> GET on script.googleusercontent.com, so redirects must be followed.
    with httpx.Client(timeout=30, transport=transport, follow_redirects=True) as client:
        resp = client.post(
            s.EMAIL_SCRIPT_URL,
            json={"secret": secret, "to": to, "subject": subject, "text": text, "name": name or s.APP_NAME},
        )
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code >= 300 or not body.get("ok"):
        logger.warning(
            "Email script rejected the message",
            extra={"provider": "gmail_script", "status": resp.status_code, "error": str(body.get("error", ""))[:120]},
        )
        return False
    return True
