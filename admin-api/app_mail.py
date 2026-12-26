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
    "Realistic first officer and cabin voices",
    "Real airline announcements and backgrounds",
    "Pilot career with real schedules, pay and rank",
    "Cloud logbook and live page",
)

# Fresh filename for the hosted mail logo (round 0.63.0): the old opsroom-mark-128.png
# URL kept showing the cached old mark in mail clients and browsers.
MAIL_LOGO_FILE = "opsroom-mail-mark.png"


def build_key_email(
    licence_key: str, session_id: str, base_url: str | None = None, customer_name: str | None = ""
) -> tuple[str, str, str]:
    """Return (subject, plain text, HTML) for the licence key mail.

    Round 0.63.0 mail pass: calm receipt-like layout. Dark background, one small
    logo, plain sans text, a compact key box with a small label, four quiet
    highlights in a 2x2 grid with thin dividers, one restrained button, support
    footer. No provider names, no hype, no caps labels. Table-based HTML with
    inline CSS and a plain text fallback that carries the same content.
    """
    base = _base(base_url)
    thanks_url = f"{base}/pro/thanks?session_id={session_id}"
    logo_url = f"{base}/{MAIL_LOGO_FILE}"
    subject = "Your OPS ROOM Pro licence key"
    first = _first_name(customer_name)
    greeting = f"Hi {first}," if first else "Hi,"
    intro = "Thanks for supporting OPS ROOM. Your Pro key is below."
    seats_line = "You can activate this key on 6 PCs."
    note_line = "The page shows your key and the steps. Keep this key safe."
    text = "\n".join(
        [
            greeting,
            "",
            intro,
            "",
            "Licence key",
            licence_key,
            "",
            seats_line,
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
    cell = f'{font}padding:13px 0;font-size:13.5px;line-height:1.5;color:#cfd6df;'
    div_line = "border-bottom:1px solid #232830;"
    div_col = "border-left:1px solid #232830;"
    highlights_grid = f"""                  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                    <tr>
                      <td width="50%" valign="top" style="{cell}padding-right:18px;{div_line}">{html.escape(PRO_HIGHLIGHTS[0])}</td>
                      <td width="50%" valign="top" style="{cell}padding-left:18px;{div_line}{div_col}">{html.escape(PRO_HIGHLIGHTS[1])}</td>
                    </tr>
                    <tr>
                      <td width="50%" valign="top" style="{cell}padding-right:18px;">{html.escape(PRO_HIGHLIGHTS[2])}</td>
                      <td width="50%" valign="top" style="{cell}padding-left:18px;{div_col}">{html.escape(PRO_HIGHLIGHTS[3])}</td>
                    </tr>
                  </table>"""
    body_html = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <meta name="color-scheme" content="dark">
  <meta name="supported-color-schemes" content="dark">
  <title>{subject}</title>
</head>
<body style="margin:0;padding:0;background-color:#0a0b0d;color:#e2e8f0;">
  <div style="display:none;max-height:0;height:0;overflow:hidden;opacity:0;color:#0a0b0d;font-size:1px;line-height:1px;">Your OPS ROOM Pro licence key and activation link.</div>
  <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#0a0b0d" style="background-color:#0a0b0d;width:100%;">
    <tr>
      <td align="center" style="padding:40px 16px;">
        <table role="presentation" width="520" cellpadding="0" cellspacing="0" border="0" bgcolor="#111317" style="width:520px;max-width:520px;background-color:#111317;border:1px solid #232830;border-radius:10px;">
          <tr>
            <td style="padding:36px 40px 0 40px;">
              <img src="{safe_logo}" width="32" height="32" alt="OPS ROOM" style="display:block;border:0;outline:none;width:32px;height:32px;" />
            </td>
          </tr>
          <tr>
            <td style="padding:26px 40px 0 40px;{font}">
              <p style="margin:0 0 16px;font-size:14px;line-height:1.5;color:#9aa3af;">{safe_greeting}</p>
              <h1 style="margin:0 0 8px;font-size:20px;line-height:1.3;font-weight:600;color:#f1f5f9;">Your Pro licence key</h1>
              <p style="margin:0;font-size:14px;line-height:1.55;color:#b8c0cc;">{intro}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:26px 40px 0 40px;{font}">
              <p style="margin:0 0 7px;font-size:12px;line-height:1.4;color:#7a8290;">Licence key</p>
              <table role="presentation" cellpadding="0" cellspacing="0" border="0" bgcolor="#0d1014" style="background-color:#0d1014;border:1px solid #2a3038;border-radius:6px;">
                <tr>
                  <td style="padding:10px 14px;font-family:'Courier New',Courier,Consolas,monospace;font-size:15px;line-height:1.4;letter-spacing:0.6px;color:#f1f5f9;word-break:break-all;">{safe_key}</td>
                </tr>
              </table>
              <p style="margin:10px 0 0;font-size:13px;line-height:1.5;color:#8b94a1;">{seats_line}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:24px 40px 0 40px;">
{highlights_grid}
            </td>
          </tr>
          <tr>
            <td style="padding:28px 40px 0 40px;{font}">
              <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td align="center" bgcolor="#1a212a" style="background-color:#1a212a;border:1px solid #323c48;border-radius:6px;">
                    <a href="{safe_thanks}" target="_blank" style="display:inline-block;padding:10px 18px;{font}font-size:13.5px;font-weight:600;color:#e6edf5;text-decoration:none;border-radius:6px;">Open your Pro page</a>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding:14px 40px 0 40px;{font}font-size:12.5px;line-height:1.55;color:#7a8290;">{note_line}</td>
          </tr>
          <tr>
            <td style="padding:28px 40px 34px 40px;{font}">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td style="border-top:1px solid #232830;padding-top:16px;font-size:12.5px;line-height:1.55;color:#7a8290;">
                    Questions or a lost key: <a href="mailto:{safe_support}" style="color:#9aa3af;text-decoration:underline;">{safe_support}</a>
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
