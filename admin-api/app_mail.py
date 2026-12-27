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


def _first_name(customer_name: str | None) -> str:
    """First name from the Stripe customer name, or '' when there is none."""
    text = (customer_name or "").strip()
    if not text:
        return ""
    first = text.split()[0]
    first = "".join(ch for ch in first if ch.isalpha() or ch in "-'")
    return first[:40]


# Pro highlights in the licence mail (round 0.63.0 mail pass). Quiet, plain words.
# Every line is a feature a Pro licence unlocks today (TierCatalog.cs Pro flags):
#   pro.voice.cloud + pro.first_officer + pro.cabin_simulation -> first officer and cabin voices
#   content packs (Pro tier) + pro.theme_packs                 -> airline announcements and backgrounds
#   pro.career                                                 -> pilot career
#   pro.cloud_logbook + pro.streamer_kit                       -> cloud logbook and live page
PRO_HIGHLIGHTS: tuple[str, ...] = (
    "First officer and cabin crew voices",
    "Per-airline packs: 6 free, 140 more with Pro",
    "Pilot career",
    "Cloud logbook",
    "Streamer kit",
)

# Fresh filename for the hosted mail logo: the dark-ink version of the flat mark
# used on the light card. A new URL also stops mail clients showing the old cached logo.
MAIL_LOGO_FILE = "opsroom-mail-mark-dark.png"


def build_key_email(
    licence_key: str, session_id: str, base_url: str | None = None, customer_name: str | None = ""
) -> tuple[str, str, str]:
    """Return (subject, plain text, HTML) for the licence key mail.

    Round 0.64.0 mail pass: light layout. Very pale page, one white card about
    600 px wide with a thin border, dark text, dark-ink logo, compact key box,
    four quiet highlights in a 2x2 grid with thin dividers, one dark button,
    support footer. No provider names, no hype, no caps labels. Table-based
    HTML with inline CSS and a plain text fallback that carries the same content.
    """
    base = _base(base_url)
    thanks_url = f"{base}/pro/thanks?session_id={session_id}"
    logo_url = f"{base}/{MAIL_LOGO_FILE}"
    subject = "Your OPS ROOM Pro licence key"
    first = _first_name(customer_name)
    greeting = f"Hi {first}," if first else "Hi,"
    intro = "Thanks for buying OPS ROOM Pro. Your licence key is below."
    price_line = "Pro is €24.99 once. Not a subscription. Up to 6 PCs."
    activate_line = "To activate: open OPS ROOM, open Licence & Pro, paste the key and press ACTIVATE."
    move_line = "To move Pro to a new PC, press DEACTIVATE THIS PC on the old PC first, then activate the key on the new one."
    note_line = "Keep this key safe."
    text = "\n".join(
        [
            greeting,
            "",
            intro,
            "",
            "Licence key",
            licence_key,
            "",
            price_line,
            "",
            activate_line,
            move_line,
            "",
            *PRO_HIGHLIGHTS,
            "",
            "Open your Pro page:",
            thanks_url,
            "",
            note_line,
            "",
            "Questions or a lost key: " + SUPPORT_ADDRESS,
        ]
    )
    safe_key = html.escape(licence_key)
    safe_thanks = html.escape(thanks_url, quote=True)
    safe_logo = html.escape(logo_url, quote=True)
    safe_support = html.escape(SUPPORT_ADDRESS, quote=True)
    safe_greeting = html.escape(greeting)
    font = "font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Arial,Helvetica,sans-serif;"
    cell = f"{font}padding:11px 0;font-size:14px;line-height:1.5;color:#374151;"
    div_line = "border-bottom:1px solid #e5e7eb;"
    highlight_lines = []
    for i, line in enumerate(PRO_HIGHLIGHTS):
        border = div_line if i < len(PRO_HIGHLIGHTS) - 1 else ""
        highlight_lines.append(f'                    <tr><td valign="top" style="{cell}{border}">{html.escape(line)}</td></tr>')
    highlights_grid = '                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">\n' + '\n'.join(highlight_lines) + '\n                  </table>'
    body_html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>{subject}</title>
</head>
<body style="margin:0;padding:0;background-color:#f3f4f6;color:#111827;">
  <div style="display:none;max-height:0;height:0;overflow:hidden;opacity:0;color:#f3f4f6;font-size:1px;line-height:1px;">Your OPS ROOM Pro licence key and activation link.</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#f3f4f6" style="background-color:#f3f4f6;width:100%;">
    <tr>
      <td align="center" style="padding:32px 16px;">
        <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#ffffff" style="width:100%;max-width:600px;background-color:#ffffff;border:1px solid #e1e5eb;border-radius:8px;">
          <tr>
            <td style="padding:32px 36px 0 36px;">
              <img src="{safe_logo}" width="40" height="40" alt="OPS ROOM" style="display:block;border:0;outline:none;width:40px;height:40px;" />
            </td>
          </tr>
          <tr>
            <td style="padding:20px 36px 0 36px;{font}">
              <p style="margin:0 0 14px;font-size:14px;line-height:1.5;color:#6b7280;">{safe_greeting}</p>
              <h1 style="margin:0 0 8px;font-size:22px;line-height:1.3;font-weight:600;color:#111827;">Your Pro licence key</h1>
              <p style="margin:0;font-size:15px;line-height:1.55;color:#374151;">{intro}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:22px 36px 0 36px;{font}">
              <p style="margin:0 0 7px;font-size:12.5px;line-height:1.4;color:#6b7280;">Licence key</p>
              <table role="presentation" cellpadding="0" cellspacing="0" border="0" bgcolor="#f7f8fa" style="background-color:#f7f8fa;border:1px solid #d6dbe2;border-radius:6px;">
                <tr>
                  <td style="padding:11px 14px;font-family:'Courier New',Courier,Consolas,monospace;font-size:16px;line-height:1.4;letter-spacing:0.6px;color:#111827;word-break:break-all;">{safe_key}</td>
                </tr>
              </table>
              <p style="margin:10px 0 0;font-size:13.5px;line-height:1.5;color:#4b5563;">{price_line}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:18px 36px 0 36px;{font}font-size:13.5px;line-height:1.55;color:#374151;">
              <p style="margin:0 0 4px;">{html.escape(activate_line)}</p>
              <p style="margin:0;">{move_line}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:18px 36px 0 36px;">
{highlights_grid}
            </td>
          </tr>
          <tr>
            <td style="padding:26px 36px 0 36px;{font}">
              <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td align="center" bgcolor="#111827" style="background-color:#111827;border-radius:6px;">
                    <a href="{safe_thanks}" target="_blank" style="display:inline-block;padding:12px 22px;{font}font-size:14px;font-weight:600;color:#ffffff;text-decoration:none;border-radius:6px;">Open your Pro page</a>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding:14px 36px 0 36px;{font}font-size:13px;line-height:1.55;color:#6b7280;">{note_line}</td>
          </tr>
          <tr>
            <td style="padding:24px 36px 30px 36px;{font}">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td style="border-top:1px solid #e5e7eb;padding-top:16px;font-size:13px;line-height:1.55;color:#6b7280;">
                    Questions or a lost key: <a href="mailto:{safe_support}" style="color:#374151;text-decoration:underline;">{safe_support}</a>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""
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


def send_key_email(
    to_email: str, licence_key: str, session_id: str, base_url: str | None = None, customer_name: str | None = ""
) -> dict[str, Any]:
    """Send the licence key mail. Never raises; returns {sent, provider, detail}."""
    to_address = (to_email or "").strip()
    if not to_address or "@" not in to_address:
        return {"sent": False, "provider": "none", "detail": "no recipient email"}
    subject, text, body_html = build_key_email(licence_key, session_id, base_url, customer_name)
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
