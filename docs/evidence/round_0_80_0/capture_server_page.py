"""Capture the deployed Admin Server page with a real admin session cookie.

Usage (from opsroom-website):
    python docs/evidence/round_0_80_0/capture_server_page.py /tmp/ops_admin_token

The token file is written by SSH and never printed. No secret values are read
from the page: only masked rows are recorded in the JSON proof.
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

proof: dict = {"url": "https://admin.opsroom.live/server", "screenshots": [], "console_errors": []}

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge", headless=True)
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
    page.goto("https://admin.opsroom.live/server", wait_until="networkidle", timeout=45000)
    page.wait_for_selector("text=Environment keys", timeout=20000)
    page.wait_for_timeout(1200)
    proof["title"] = page.title()
    proof["heading"] = page.locator("h1").first.inner_text()
    proof["key_rows"] = page.locator(".server-keys-table tbody tr").count()
    proof["masked_values"] = page.locator(".server-value-masked").all_inner_texts()
    proof["restart_containers"] = page.locator(".server-container-name").all_inner_texts()
    proof["usage_text"] = page.locator(".server-usage-down, .server-usage").first.inner_text()[:500]
    shot1 = OUT / "server_page_deployed.png"
    page.screenshot(path=str(shot1), full_page=True)
    proof["screenshots"].append(shot1.name)

    # Safe real edit: save the same FreeLLMAPI URL value, proving backup/audit path.
    row = page.locator("tr", has_text="FO_LLM_BASE_URL").first
    row.get_by_role("button", name="Edit").click()
    page.locator("#server-key-FO_LLM_BASE_URL").fill("http://opsroom-freellmapi:3001/v1")
    page.get_by_role("button", name="Save").click()
    page.wait_for_selector(".server-inline-notice", timeout=15000)
    page.wait_for_timeout(600)
    proof["save_notice"] = page.locator(".server-inline-notice").first.inner_text()
    shot2 = OUT / "server_page_saved.png"
    page.screenshot(path=str(shot2), full_page=True)
    proof["screenshots"].append(shot2.name)

    # Synthetic usage sample only to prove the read-only provider/usage block
    # renders rate_limited/invalid states; status/keys come from the real API.
    sample = {
        "ok": True,
        "available": True,
        "requests": 42,
        "tokens": 12345,
        "month": "2026-12",
        "resetsAt": "2027-01-01T00:00:00.000Z",
        "by_platform": [
            {"platform": "cerebras", "requests": 30, "tokens": 9000},
            {"platform": "openrouter", "requests": 12, "tokens": 3345},
        ],
        "providers": [
            {"platform": "cerebras", "name": "Cerebras", "status": "rate_limited", "keys": 1,
             "resume_at": "2026-12-27T23:00:00Z"},
            {"platform": "openrouter", "name": "OpenRouter", "status": "invalid", "keys": 1,
             "last_error": "401 Unauthorized", "requests_remaining_pct": 0},
        ],
    }
    page2 = context.new_page()
    page2.route("**/api/server/usage", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(sample)))
    page2.goto("https://admin.opsroom.live/server", wait_until="networkidle", timeout=45000)
    page2.wait_for_selector("text=Providers", timeout=20000)
    page2.wait_for_timeout(900)
    shot3 = OUT / "server_page_usage_sample.png"
    page2.screenshot(path=str(shot3), full_page=True)
    proof["screenshots"].append(shot3.name)
    proof["usage_sample_mock"] = True
    proof["usage_sample_providers"] = page2.locator(".server-provider-name").all_inner_texts()
    proof["usage_sample_statuses"] = page2.locator(".server-provider .badge").all_inner_texts()
    context.close()
    browser.close()

(OUT / "server_page_proof.json").write_text(json.dumps(proof, indent=2), encoding="utf-8")
print(json.dumps({k: proof[k] for k in ("heading", "key_rows", "restart_containers", "save_notice", "console_errors", "screenshots")}, indent=2))
