"""Capture the admin-protected FreeLLMAPI dashboard and logged-out login redirect.

Usage (from opsroom-website):
    python docs/evidence/round_0_80_0/capture_freellmapi_dashboard.py /tmp/ops_admin_token
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(__file__).resolve().parent
token = Path(sys.argv[1]).read_text(encoding="utf-8").strip()
if not token:
    raise SystemExit("missing admin session token")

proof: dict = {"url": "https://admin.opsroom.live/freellmapi/", "screenshots": [], "console_errors": [], "failed_requests": []}

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge", headless=True)

    # Logged out: must land on the admin login, never the dashboard.
    anon = browser.new_context(viewport={"width": 1440, "height": 1000})
    anon_page = anon.new_page()
    anon_page.goto("https://admin.opsroom.live/freellmapi/", wait_until="networkidle", timeout=45000)
    anon_page.wait_for_timeout(900)
    proof["logged_out_url"] = anon_page.url
    proof["logged_out_text"] = anon_page.locator("body").inner_text()[:300]
    shot0 = OUT / "freellmapi_logged_out_login.png"
    anon_page.screenshot(path=str(shot0), full_page=False)
    proof["screenshots"].append(shot0.name)
    anon.close()

    # Logged in with the admin session cookie: the proxied dashboard loads.
    context = browser.new_context(viewport={"width": 1440, "height": 1000})
    context.add_cookies([
        {
            "name": "opsroom_admin_session",
            "value": token,
            "domain": "admin.opsroom.live",
            "path": "/",
            "secure": True,
            "httpOnly": True,
            "sameSite": "Lax",
        }
    ])
    page = context.new_page()
    page.on("console", lambda msg: proof["console_errors"].append(msg.text) if msg.type == "error" else None)
    page.on("requestfailed", lambda req: proof["failed_requests"].append({"url": req.url, "failure": req.failure}))
    page.goto("https://admin.opsroom.live/freellmapi/", wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(2500)
    proof["logged_in_url"] = page.url
    proof["logged_in_title"] = page.title()
    proof["logged_in_text"] = page.locator("body").inner_text()[:700]
    proof["has_login_form"] = page.locator("input[type=password]").count()
    shot1 = OUT / "freellmapi_dashboard_proxied.png"
    page.screenshot(path=str(shot1), full_page=False)
    proof["screenshots"].append(shot1.name)

    # The dashboard Keys page uses client-side routes under the proxy prefix.
    page.goto("https://admin.opsroom.live/freellmapi/keys", wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(1800)
    proof["keys_url"] = page.url
    proof["keys_heading"] = page.locator("h1, h2").first.inner_text() if page.locator("h1, h2").count() else ""
    proof["keys_text"] = page.locator("body").inner_text()[:700]
    shot2 = OUT / "freellmapi_dashboard_keys_proxied.png"
    page.screenshot(path=str(shot2), full_page=False)
    proof["screenshots"].append(shot2.name)
    context.close()
    browser.close()

(OUT / "freellmapi_dashboard_proof.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
print(json.dumps({k: proof[k] for k in ("logged_out_url", "logged_in_url", "logged_in_title", "has_login_form", "console_errors", "failed_requests", "screenshots")}, indent=2))
