"""Transactional email via Resend. Credentials and provider payloads stay server-side."""

import logging
import os
from dataclasses import dataclass
from email.utils import parseaddr
from html import escape
from urllib.parse import urlsplit

import httpx

RESEND_EMAILS = "https://api.resend.com/emails"
LOG = logging.getLogger(__name__)


@dataclass(frozen=True, repr=False)
class Mailbox:
    api_key: str
    sender: str
    origin: str


def restricted_demo():
    return os.getenv("QUANTENGINE_RESTRICTED_DEMO") == "1"


def configuration():
    if restricted_demo():
        return None
    key = os.getenv("QUANTENGINE_RESEND_API_KEY", "").strip()
    sender = os.getenv("QUANTENGINE_RESEND_FROM", "").strip()
    origin = os.getenv("QUANTENGINE_PUBLIC_ORIGIN", "").strip().rstrip("/")
    try:
        url = urlsplit(origin)
        address = parseaddr(sender)[1]
        if url.port is not None and not 1 <= url.port <= 65535:
            return None
    except ValueError:
        return None
    loopback = url.hostname in ("localhost", "127.0.0.1", "::1")
    test_sender = address.rsplit("@", 1)[-1].lower() == "resend.dev"
    if (
        not key
        or "@" not in address
        or "\r" in sender
        or "\n" in sender
        or not url.hostname
        or url.username is not None
        or url.path
        or url.query
        or url.fragment
        or any(character.isspace() for character in origin)
        or (test_sender and not loopback)
        or (url.scheme != "https" and not (url.scheme == "http" and loopback))
    ):
        return None
    return Mailbox(key, sender, origin)


def http_client():
    return httpx.Client(timeout=8.0)


def render_message(heading, body, action, note):
    link, caption = action or ("", "")
    action_html = ""
    if action:
        href = escape(link, quote=True)
        action_html = (
            '<table role="presentation" cellspacing="0" cellpadding="0" style="margin:24px 0">'
            '<tr><td bgcolor="#49e4b1" style="border-radius:8px">'
            f'<a href="{href}" style="display:inline-block;color:#05251c;padding:13px 20px;'
            f'text-decoration:none;font-weight:bold">{escape(caption)}</a></td></tr></table>'
            '<p style="color:#bdcbdc;font-size:13px;line-height:1.6">If the button doesn’t work, copy this link:</p>'
            f'<p style="font-size:13px;overflow-wrap:anywhere;word-break:break-all">'
            f'<a href="{href}" style="color:#68eac1">{escape(link)}</a></p>'
        )
    footer = f'<p style="color:#bdcbdc;font-size:14px;line-height:1.6">{escape(note)}</p>' if note else ""
    html = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1"></head>'
        '<body style="margin:0;background:#0b1422;color:#edf2fa;font-family:Arial,sans-serif">'
        f'<span style="display:none;max-height:0;overflow:hidden;mso-hide:all">{escape(body)}</span>'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" bgcolor="#0b1422">'
        '<tr><td align="center" style="padding:28px 16px">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" bgcolor="#101c2e"'
        ' style="max-width:560px;border:1px solid #25364d;border-radius:12px">'
        '<tr><td style="padding:28px;color:#edf2fa">'
        '<p style="margin:0;color:#49e4b1;font-weight:bold;letter-spacing:.05em">QuantEngine AI</p>'
        f'<h1 style="font-size:26px;line-height:1.25">{escape(heading)}</h1>'
        f'<p style="line-height:1.65">{escape(body)}</p>{action_html}{footer}'
        '<p style="border-top:1px solid #25364d;padding-top:16px;color:#bdcbdc;font-size:12px">'
        "QuantEngine AI · Account notification</p></td></tr></table></td></tr></table></body></html>"
    )
    text = "\n\n".join(
        part for part in ("QuantEngine AI", heading, body, f"{caption}: {link}" if action else "", note) if part
    )
    return html, text


def deliver(mailbox, recipient, *, kind, subject, heading, body, action=None, note=None):
    html, text = render_message(heading, body, action, note)
    try:
        with http_client() as client:
            result = client.post(
                RESEND_EMAILS,
                headers={"Authorization": f"Bearer {mailbox.api_key}"},
                json={"from": mailbox.sender, "to": [recipient], "subject": subject, "html": html, "text": text},
            )
            if result.is_success and result.json().get("id"):
                return True
            LOG.warning("Resend did not accept %s email (HTTP %s)", kind, result.status_code)
    except (httpx.HTTPError, ValueError, AttributeError):
        LOG.warning("Resend request failed for %s email", kind)
    return False


def send_reset(mailbox, recipient, token, minutes):
    return deliver(
        mailbox,
        recipient,
        kind="password reset",
        subject="Reset your QuantEngine AI password",
        heading="Reset your password",
        body=f"We received a request to reset your QuantEngine AI password. This secure link expires in {minutes} minutes and can be used once.",
        action=(f"{mailbox.origin}/reset-password#token={token}", "Reset password"),
        note="If you did not make this request, you can ignore this email.",
    )


def send_verification(mailbox, recipient, token):
    return deliver(
        mailbox,
        recipient,
        kind="verification",
        subject="Verify your QuantEngine AI email",
        heading="Verify your email address",
        body="Verify your email to finish setting up your QuantEngine AI workspace. This link expires in 24 hours and can be used once.",
        action=(f"{mailbox.origin}/verify-email#token={token}", "Verify email"),
        note="If you did not create an account, you can ignore this email.",
    )


def send_welcome(mailbox, recipient, name):
    return deliver(
        mailbox,
        recipient,
        kind="welcome",
        subject="Welcome to QuantEngine AI",
        heading=f"Welcome, {name}",
        body="Your QuantEngine AI workspace is ready. Sign in to choose your experience and explore market research with virtual funds.",
        action=(f"{mailbox.origin}/login", "Open QuantEngine AI"),
    )


def send_password_changed(mailbox, recipient):
    return deliver(
        mailbox,
        recipient,
        kind="password change",
        subject="Your QuantEngine AI password changed",
        heading="Your password was changed",
        body="Your previous sessions were revoked when your QuantEngine AI password changed.",
        action=(f"{mailbox.origin}/forgot-password", "Secure your account"),
        note="If you did not make this change, request a new password reset immediately.",
    )
