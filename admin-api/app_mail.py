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


# Round 0.62.0: Pro highlights in the licence mail. Every line is a feature a Pro
# licence unlocks today (TierCatalog.cs Pro flags):
#   pro.voice.cloud + pro.first_officer + pro.cabin_simulation -> cloud voices
#   content packs (Pro tier) + pro.theme_packs                 -> airline packs
#   pro.career                                                 -> pilot career
#   pro.cloud_logbook + pro.streamer_kit                       -> cloud logbook + live page
PRO_HIGHLIGHTS: tuple[str, ...] = (
    "Cloud first officer and cabin voices (Azure)",
    "All airline announcement and background packs",
    "Pilot career with real schedules, pay and rank",
    "Cloud pilot logbook and live page",
)


def build_key_email(
    licence_key: str, session_id: str, base_url: str | None = None, customer_name: str | None = ""
) -> tuple[str, str, str]:
    """Return (subject, plain text, HTML) for the licence key mail.

    Round 0.62.0: personal greeting (first name when Stripe gives one, else "Hi,"),
    short Pro highlight list under the key, 6 PC rule. One branded, table-based HTML
    mail that renders in Gmail, Outlook and Apple Mail (inline CSS, no external fonts,
    no tracking pixel, one small logo from the site). Colours are the public site
    tokens. The plain text part carries the same content.
    """
    base = _base(base_url)
    thanks_url = f"{base}/pro/thanks?session_id={session_id}"
    logo_url = f"{base}/opsroom-mark-128.png"
    subject = "Your OPS ROOM Pro licence key"
    first = _first_name(customer_name)
    greeting = f"Hi {first}," if first else "Hi,"
    intro = "Thanks for supporting OPS ROOM. Your Pro key is below."
    seats_line = "You can activate this key on 6 PCs."
    text = "\n".join(
        [
            greeting,
            "",
            intro,
            "",
            "Your licence key:",
            "",
            "    " + licence_key,
            "",
            seats_line,
            "",
            "Pro includes:",
            *["  - " + item for item in PRO_HIGHLIGHTS],
            "",
            "Open your Pro page to see the key and the activation steps:",
            thanks_url,
            "",
            "Keep this key safe. Anyone with the key can use your seats.",
            "",
            "Questions or a lost key: " + SUPPORT_ADDRESS,
            "",
            "OPS ROOM - Free stays free. Pro is a one-time licence.",
        ]
    )
    safe_key = html.escape(licence_key)
    safe_thanks = html.escape(thanks_url, quote=True)
    safe_logo = html.escape(logo_url, quote=True)
    safe_support = html.escape(SUPPORT_ADDRESS, quote=True)
    safe_greeting = html.escape(greeting)
    highlight_rows = "\n".join(
        '                  <tr><td valign="top" width="14" style="width:14px;padding:0 0 6px 0;font-family:Arial,Helvetica,sans-serif;font-size:13px;line-height:1.55;color:#7a8290;">&bull;</td>'
        '<td valign="top" style="padding:0 0 6px 0;font-family:Arial,Helvetica,sans-serif;font-size:13px;line-height:1.55;color:#b8c0cc;">'
        + html.escape(item)
        + "</td></tr>"
        for item in PRO_HIGHLIGHTS
    )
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
      <td align="center" style="padding:32px 12px;">
        <table role="presentation" width="560" cellpadding="0" cellspacing="0" border="0" bgcolor="#111317" style="width:560px;max-width:560px;background-color:#111317;border:1px solid #232830;border-radius:12px;">
          <tr>
            <td style="padding:26px 32px 0 32px;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td width="40" valign="middle" style="width:40px;">
                    <img src="{safe_logo}" width="40" height="40" alt="OPS ROOM" style="display:block;border:0;outline:none;width:40px;height:40px;" />
                  </td>
                  <td valign="middle" style="padding-left:12px;font-family:Arial,Helvetica,sans-serif;font-size:13px;font-weight:bold;letter-spacing:2px;color:#e2e8f0;">OPS ROOM</td>
                  <td align="right" valign="middle" style="font-family:'Courier New',Courier,monospace;font-size:10px;letter-spacing:1.5px;color:#7a8290;">PRO LICENCE</td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding:22px 32px 0 32px;font-family:Arial,Helvetica,sans-serif;">
              <p style="margin:0 0 14px;font-size:14px;line-height:1.55;color:#b8c0cc;">{safe_greeting}</p>
              <h1 style="margin:0 0 8px;font-size:22px;line-height:1.3;font-weight:bold;color:#e2e8f0;">Your Pro licence key</h1>
              <p style="margin:0 0 20px;font-size:14px;line-height:1.55;color:#b8c0cc;">{intro}</p>
            </td>
          </tr>
          <tr>
            <td style="padding:0 32px;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#06080a" style="width:100%;background-color:#06080a;border:1px solid #2f3540;border-radius:8px;">
                <tr>
                  <td align="center" style="padding:16px 14px;font-family:'Courier New',Courier,Consolas,monospace;font-size:18px;line-height:1.4;letter-spacing:1px;color:#e2e8f0;word-break:break-all;">{safe_key}</td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding:14px 32px 0 32px;font-family:Arial,Helvetica,sans-serif;font-size:14px;line-height:1.55;color:#b8c0cc;">{seats_line}</td>
          </tr>
          <tr>
            <td style="padding:18px 32px 0 32px;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td style="padding:0 0 8px 0;font-family:'Courier New',Courier,monospace;font-size:10px;letter-spacing:1.5px;color:#7a8290;">PRO INCLUDES</td>
                </tr>
                <tr>
                  <td>
                    <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
{highlight_rows}
                    </table>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td align="left" style="padding:16px 32px 0 32px;">
              <table role="presentation" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td align="center" bgcolor="#00e5ff" style="background-color:#00e5ff;border-radius:8px;">
                    <a href="{safe_thanks}" target="_blank" style="display:inline-block;padding:12px 22px;font-family:Arial,Helvetica,sans-serif;font-size:14px;font-weight:bold;letter-spacing:0.4px;color:#06080a;text-decoration:none;border-radius:8px;">Open your Pro page</a>
                  </td>
                </tr>
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding:14px 32px 0 32px;font-family:Arial,Helvetica,sans-serif;font-size:13px;line-height:1.55;color:#7a8290;">The page shows your key and the activation steps. Keep this key safe.</td>
          </tr>
          <tr>
            <td style="padding:24px 32px 26px 32px;">
              <table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0">
                <tr>
                  <td style="border-top:1px solid #232830;padding-top:16px;font-family:Arial,Helvetica,sans-serif;font-size:12px;line-height:1.6;color:#7a8290;">
                    Questions or a lost key: <a href="mailto:{safe_support}" style="color:#00b4c4;text-decoration:none;">{safe_support}</a><br />
                    OPS ROOM &middot; Free stays free. Pro is a one-time licence.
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
