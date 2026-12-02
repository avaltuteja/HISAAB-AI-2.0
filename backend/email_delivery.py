"""Optional Gmail-compatible SMTP transport. Secrets are read only from environment."""
from __future__ import annotations

import os
import re
import smtplib
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, parseaddr
from html import escape
from typing import Callable


@dataclass(frozen=True)
class SMTPConfig:
    host: str
    port: int
    username: str
    app_password: str
    from_name: str
    transport: str
    live_enabled: bool
    test_recipient: str


def smtp_config(environ=None) -> SMTPConfig:
    env = os.environ if environ is None else environ
    try:
        port = int(env.get("SMTP_PORT", "587"))
    except (TypeError, ValueError):
        port = 0
    return SMTPConfig(
        host=(env.get("SMTP_HOST") or "smtp.gmail.com").strip(), port=port,
        username=(env.get("SMTP_USERNAME") or "").strip(),
        app_password=(env.get("SMTP_APP_PASSWORD") or "").replace(" ", ""),
        from_name=(env.get("SMTP_FROM_NAME") or "HISAAB AI").strip()[:100],
        transport=(env.get("EMAIL_TRANSPORT") or "demo").strip().lower(),
        live_enabled=(env.get("EMAIL_LIVE_ENABLED") or "false").strip().lower() in {"1", "true", "yes", "on"},
        test_recipient=(env.get("EMAIL_TEST_RECIPIENT") or "").strip(),
    )


def valid_email(address: str) -> bool:
    parsed_name, parsed_address = parseaddr(address or "")
    return not parsed_name and parsed_address == address and bool(re.fullmatch(r"[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+", address))


def smtp_readiness(config: SMTPConfig | None = None) -> dict:
    c = config or smtp_config()
    missing = [name for name, ok in (
        ("SMTP_USERNAME", bool(c.username)), ("SMTP_APP_PASSWORD", bool(c.app_password)),
        ("EMAIL_TEST_RECIPIENT", valid_email(c.test_recipient)),
    ) if not ok]
    return {
        "transport": c.transport if c.transport in {"demo", "smtp"} else "demo",
        "smtp_configured": not missing and bool(c.host) and 1 <= c.port <= 65535,
        "missing_settings": missing,
        "live_enabled_by_environment": c.live_enabled,
        "test_recipient_configured": valid_email(c.test_recipient),
        "from_name": c.from_name,
    }


def live_delivery_ready(config: SMTPConfig | None = None, *, app_enabled: bool = False) -> bool:
    c = config or smtp_config()
    return c.transport == "smtp" and c.live_enabled and app_enabled and smtp_readiness(c)["smtp_configured"]


def effective_recipient(customer_email: str | None, *, demo_workspace: bool, config: SMTPConfig | None = None) -> str:
    c = config or smtp_config()
    if demo_workspace:
        if not valid_email(c.test_recipient):
            raise ValueError("EMAIL_TEST_RECIPIENT must be configured before live delivery from the demo workspace")
        return c.test_recipient
    if not valid_email(customer_email or ""):
        raise ValueError("A valid customer email address is required for delivery")
    return customer_email  # non-demo workspace only; delivery remains opt-in


def render_html_email(*, organization: str, subject: str, body: str, invoice_number: str,
                      customer_name: str, due_date: str, outstanding_amount: str,
                      payment_instructions: str, contact: str) -> str:
    """Small responsive email body; all database/user strings are HTML escaped."""
    safe_body = "<br>".join(escape(line) for line in body.splitlines())
    return f"""<!doctype html><html><body style="margin:0;background:#f2f5f8;font-family:Arial,sans-serif;color:#172033">
<div style="display:none;max-height:0;overflow:hidden">Payment reminder for invoice {escape(invoice_number)} · {escape(outstanding_amount)}</div>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f2f5f8;padding:24px 10px"><tr><td align="center">
<table role="presentation" width="600" cellspacing="0" cellpadding="0" style="max-width:600px;width:100%;background:#fff;border:1px solid #e1e7ee;border-radius:14px;overflow:hidden">
<tr><td style="background:#0d1b2b;padding:22px 28px;color:#fff"><div style="font-size:18px;font-weight:700;letter-spacing:.3px">HISAAB AI <span style="color:#39d6ad">हिसाबAI</span></div><div style="margin-top:4px;font-size:12px;color:#afbdcc">{escape(organization)} · Receivables</div></td></tr>
<tr><td style="padding:28px"><h1 style="font-size:21px;line-height:1.3;margin:0 0 14px;color:#152238">{escape(subject)}</h1><p style="font-size:14px;line-height:1.7;margin:0 0 20px">Dear {escape(customer_name)},</p><p style="font-size:14px;line-height:1.7;margin:0 0 22px">{safe_body}</p>
<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse;background:#f7fafc;border:1px solid #e5ebf1;border-radius:10px"><tr><td style="padding:12px 14px;color:#657386;font-size:12px">Invoice</td><td align="right" style="padding:12px 14px;font-size:13px;font-weight:700">{escape(invoice_number)}</td></tr><tr><td style="padding:12px 14px;color:#657386;font-size:12px;border-top:1px solid #e5ebf1">Due date</td><td align="right" style="padding:12px 14px;font-size:13px;border-top:1px solid #e5ebf1">{escape(due_date)}</td></tr><tr><td style="padding:12px 14px;color:#657386;font-size:12px;border-top:1px solid #e5ebf1">Outstanding amount</td><td align="right" style="padding:12px 14px;font-size:16px;font-weight:700;color:#087e66;border-top:1px solid #e5ebf1">{escape(outstanding_amount)}</td></tr></table>
<h2 style="font-size:13px;margin:24px 0 6px">Payment instructions</h2><p style="font-size:13px;line-height:1.6;color:#536174;margin:0">{escape(payment_instructions).replace(chr(10), '<br>')}</p>
<p style="font-size:12px;line-height:1.6;color:#6b7788;margin:22px 0 0">If you have already paid or have a question about this invoice, please contact {escape(contact)}. Thank you for your business.</p></td></tr>
<tr><td style="padding:16px 28px;border-top:1px solid #e8edf2;color:#8793a2;font-size:11px">This message was sent by {escape(organization)} using HISAAB AI. Please do not share payment credentials by email.</td></tr></table>
</td></tr></table></body></html>"""


def create_message(*, recipient: str, sender: str, from_name: str, subject: str,
                   text_body: str, html_body: str, message_id: str | None = None) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = subject.replace("\r", " ").replace("\n", " ")[:250]
    msg["From"] = formataddr((from_name, sender))
    msg["To"] = recipient
    msg["Message-ID"] = message_id or make_msgid(domain=sender.rsplit("@", 1)[-1])
    msg.set_content(text_body)
    msg.add_alternative(html_body, subtype="html")
    return msg


def _connection(config: SMTPConfig, factory: Callable = smtplib.SMTP):
    server = factory(config.host, config.port, timeout=20)
    server.ehlo()
    server.starttls()
    server.ehlo()
    server.login(config.username, config.app_password)
    return server


def test_smtp_connection(config: SMTPConfig | None = None, *, factory: Callable = smtplib.SMTP) -> dict:
    c = config or smtp_config()
    readiness = smtp_readiness(c)
    if not readiness["smtp_configured"]:
        return {"ok": False, "detail": "SMTP configuration is incomplete", "missing_settings": readiness["missing_settings"]}
    server = None
    try:
        server = _connection(c, factory)
        return {"ok": True, "detail": "SMTP connection and authentication succeeded"}
    except Exception as exc:
        return {"ok": False, "detail": f"SMTP connection failed ({type(exc).__name__})"}
    finally:
        if server:
            try: server.quit()
            except Exception: pass


def send_email(*, recipient: str, subject: str, text_body: str, html_body: str,
               config: SMTPConfig | None = None, factory: Callable = smtplib.SMTP,
               message_id: str | None = None) -> None:
    c = config or smtp_config()
    if not smtp_readiness(c)["smtp_configured"]:
        raise RuntimeError("SMTP configuration is incomplete")
    if not valid_email(recipient):
        raise ValueError("Invalid delivery recipient")
    message = create_message(recipient=recipient, sender=c.username, from_name=c.from_name,
                             subject=subject, text_body=text_body, html_body=html_body, message_id=message_id)
    server = _connection(c, factory)
    try:
        server.send_message(message)
    finally:
        try: server.quit()
        except Exception: pass
