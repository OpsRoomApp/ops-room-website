"""Licence delivery mail for OPS ROOM Pro purchases (round 0.58.0).

Sends the short "here is your licence key" mail from support@opsroom.live.
The provider is selected from the environment at call time:

  RESEND_API_KEY      -> Resend  (POST https://api.resend.com/emails)
  BREVO_API_KEY       -> Brevo   (POST https://api.brevo.com/v3/smtp/email)
  SMTP_HOST           -> plain SMTP (SMTP_PORT, SMTP_USER, SMTP_PASSWORD,
                         SMTP_FROM; STARTTLS on 587, SSL on 465)
  none of the above   -> not configured: no mail is sent and the caller keeps
                         the key in the orders table (shown in the admin panel
                         and on the thank-you page).

MAIL_FROM overrides the sender (default: "OPS ROOM <support@opsroom.live>");
the bare address support@opsroom.live is always used as reply-to.

The licence key is only ever placed in the mail body and the orders table.
It is never written to a log line.

send_key_email() returns {"sent": bool, "provider": str, "detail": str}.
The HTTP calls go through the module-level _post_json() function and SMTP
through _smtp_send(), so tests can replace them without network access.
"""

from __future__ import annotations

import html
import os
import smtplib
import ssl
from email.message import EmailMessage
from typing import Any

import httpx

SUPPORT_ADDRESS = "support@opsroom.live"
DEFAULT_FROM = "OPS ROOM <support@opsroom.live>"
RESEND_URL = "https://api.resend.com/emails"
BREVO_URL = "https://api.brevo.com/v3/smtp/email"


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _base(base_url: str | None) -> str:
    return (base_url or _env("PUBLIC_BASE_URL", "https://opsroom.live")).rstrip("/")


def _from_address() -> str:
    return _env("MAIL_FROM", DEFAULT_FROM) or DEFAULT_FROM


def build_key_email(licence_key: str, session_id: str, base_url: str | None = None) -> tuple[str, str, str]:
    """Return (subject, plain_text, html) for the licence key mail."""
    base = _base(base_url)
    thanks_url = f"{base}/pro/thanks?session_id={session_id}"
    activate_url = f"{base}/pro#activate"
    subject = "Your OPS ROOM Pro licence key"
    text = "\n".join(
        [
            "Thank you for buying OPS ROOM Pro.",
            "",
            "Your licence key:",
            "    " + licence_key,
            "",
            "You can activate the key on up to 2 PCs.",
            "On a second PC, use the same key in the Activation screen.",
            "",
            "How to activate:",
            "  1. Open OPS ROOM on the PC.",
            "  2. Open the Activation screen (Pro licence).",
            "  3. Paste the key above and select Activate.",
            "",
            "Keep this key safe. Anyone with the key can use your seats.",
            "Your key is also shown on the thank-you page:",
            "  " + thanks_url,
            "",
            "Activation help: " + activate_url,
            "Questions or a lost key: " + SUPPORT_ADDRESS,
            "",
            "OPS ROOM - free stays free. Pro is an optional one-time licence.",
        ]
    )
    safe_key = html.escape(licence_key)
    safe_thanks = html.escape(thanks_url, quote=True)
    safe_activate = html.escape(activate_url, quote=True)
    body_html = f"""<!doctype html>
<html><body style="margin:0;padding:24px;background:#0b0d11;color:#e6e9ef;font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;line-height:1.5">
  <div style="max-width:560px;margin:0 auto;background:#12151c;border:1px solid #242a36;border-radius:14px;padding:28px">
    <h1 style="margin:0 0 8px;font-size:20px;color:#ffffff">Your OPS ROOM Pro licence key</h1>
    <p style="margin:0 0 18px;color:#9aa3b2;font-size:14px">Thank you for buying OPS ROOM Pro. Here is your key.</p>
    <div style="margin:0 0 18px;padding:14px 16px;background:#0b0d11;border:1px solid #2d3544;border-radius:10px;font-family:Consolas,Menlo,monospace;font-size:22px;letter-spacing:0.04em;color:#ffffff;text-align:center">{safe_key}</div>
    <p style="margin:0 0 12px;font-size:14px"><strong>2 PC rule:</strong> you can activate this key on up to 2 PCs. On a second PC, use the same key in the Activation screen.</p>
    <h2 style="margin:18px 0 8px;font-size:15px;color:#ffffff">How to activate</h2>
    <ol style="margin:0 0 16px;padding-left:20px;font-size:14px;color:#c7cdd8">
      <li>Open OPS ROOM on the PC.</li>
      <li>Open the Activation screen (Pro licence).</li>
      <li>Paste the key above and select Activate.</li>
    </ol>
    <p style="margin:0 0 16px;font-size:14px;color:#9aa3b2">Keep this key safe. Anyone with the key can use your seats.</p>
    <p style="margin:0 0 16px;font-size:14px"><a href="{safe_thanks}" style="color:#5fa8f5">Open your thank-you page (key shown there)</a> &nbsp;&middot;&nbsp; <a href="{safe_activate}" style="color:#5fa8f5">Activation help</a></p>
    <p style="margin:0;font-size:12px;color:#7a8394">Questions or a lost key: <a href="mailto:{SUPPORT_ADDRESS}" style="color:#9aa3b2">{SUPPORT_ADDRESS}</a><br>OPS ROOM - free stays free. Pro is an optional one-time licence.</p>
  </div>
</body></html>"""
    return subject, text, body_html


def _post_json(url: str, headers: dict[str, str], payload: dict[str, Any], timeout: float = 10.0) -> tuple[int, str]:
    """HTTP seam for Resend / Brevo. Returns (status_code, response_text)."""
    reply = httpx.post(url, json=payload, headers=headers, timeout=timeout)
    return int(reply.status_code), reply.text[:500]


def _smtp_send(
    host: str, port: int, user: str, password: str, sender: str, to_address: str, subject: str, text: str, body_html: str
) -> None:
    """SMTP seam. Raises on failure."""
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to_address
    msg["Reply-To"] = SUPPORT_ADDRESS
    msg["Subject"] = subject
    msg.set_content(text)
    msg.add_alternative(body_html, subtype="html")
    context = ssl.create_default_context()
    if port == 465:
        with smtplib.SMTP_SSL(host, port, timeout=15, context=context) as server:
            if user:
                server.login(user, password)
            server.send_message(msg)
    else:
        with smtplib.SMTP(host, port, timeout=15) as server:
            server.ehlo()
            if server.has_extn("starttls"):
                server.starttls(context=context)
                server.ehlo()
            if user:
                server.login(user, password)
            server.send_message(msg)


def send_key_email(to_email: str, licence_key: str, session_id: str, base_url: str | None = None) -> dict[str, Any]:
    """Send the licence key mail. Never raises; returns {sent, provider, detail}."""
    to_address = (to_email or "").strip()
    if not to_address or "@" not in to_address:
        return {"sent": False, "provider": "none", "detail": "no recipient email"}
    subject, text, body_html = build_key_email(licence_key, session_id, base_url)
    sender = _from_address()
    resend_key = _env("RESEND_API_KEY")
    brevo_key = _env("BREVO_API_KEY")
    smtp_host = _env("SMTP_HOST")

    if resend_key:
        try:
            status, detail = _post_json(
                RESEND_URL,
                {"Authorization": "Bearer " + resend_key, "Content-Type": "application/json"},
                {"from": sender, "to": [to_address], "reply_to": SUPPORT_ADDRESS, "subject": subject, "text": text, "html": body_html},
            )
            if 200 <= status < 300:
                return {"sent": True, "provider": "resend", "detail": "accepted"}
            return {"sent": False, "provider": "resend", "detail": f"http {status}"}
        except Exception as exc:  # noqa: BLE001
            return {"sent": False, "provider": "resend", "detail": type(exc).__name__}

    if brevo_key:
        try:
            status, detail = _post_json(
                BREVO_URL,
                {"api-key": brevo_key, "Content-Type": "application/json"},
                {
                    "sender": {"name": "OPS ROOM", "email": SUPPORT_ADDRESS},
                    "to": [{"email": to_address}],
                    "replyTo": {"email": SUPPORT_ADDRESS},
                    "subject": subject,
                    "textContent": text,
                    "htmlContent": body_html,
                },
            )
            if 200 <= status < 300:
                return {"sent": True, "provider": "brevo", "detail": "accepted"}
            return {"sent": False, "provider": "brevo", "detail": f"http {status}"}
        except Exception as exc:  # noqa: BLE001
            return {"sent": False, "provider": "brevo", "detail": type(exc).__name__}

    if smtp_host:
        try:
            port = int(_env("SMTP_PORT", "587") or "587")
            _smtp_send(
                smtp_host,
                port,
                _env("SMTP_USER"),
                _env("SMTP_PASSWORD"),
                _env("SMTP_FROM", sender) or sender,
                to_address,
                subject,
                text,
                body_html,
            )
            return {"sent": True, "provider": "smtp", "detail": "sent"}
        except Exception as exc:  # noqa: BLE001
            return {"sent": False, "provider": "smtp", "detail": type(exc).__name__}

    return {"sent": False, "provider": "none", "detail": "mail provider not configured"}
