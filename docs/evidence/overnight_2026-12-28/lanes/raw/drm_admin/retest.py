"""Post-deploy live retest for the DRM-admin lane (Licensing page).

Run from anywhere:  python opsroom-website/docs/evidence/overnight_2026-12-28/lanes/raw/drm_admin/retest.py
Needs the admin session cookie text at %TEMP%/opsqa/admin_jwt.txt (or /tmp/opsqa/admin_jwt.txt).
Writes screenshots next to this script and prints a JSON result block.
Does not change any licence data: it only opens tabs and checks the UI.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUT = HERE


def _jwt() -> str:
    for candidate in (
        Path(os.environ.get("TEMP", "")) / "opsqa" / "admin_jwt.txt",
        Path("/tmp/opsqa/admin_jwt.txt"),
        Path("C:/Users/badgu/AppData/Local/Temp/opsqa/admin_jwt.txt"),
    ):
        try:
            if candidate.is_file():
                return candidate.read_text(encoding="utf-8").strip()
        except OSError:
            continue
    raise SystemExit("admin_jwt.txt not found")


def main() -> int:
    jwt = _jwt()
    res: dict = {"pages": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        ctx.add_cookies([{
            "name": "opsroom_admin_session",
            "value": jwt,
            "domain": "admin.opsroom.live",
            "path": "/",
            "httpOnly": True,
            "secure": True,
        }])
        page = ctx.new_page()
        errs: list[str] = []
        failed: list[str] = []
        page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.on("requestfailed", lambda r: failed.append(r.url))

        errs.clear(); failed.clear()
        page.goto("https://admin.opsroom.live/licensing", wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(1200)
        body = page.inner_text("body")
        rows = page.locator("table tbody tr").count()
        masked_ok = page.locator("td.mono-dim").first.inner_text().find("****") >= 0
        page.screenshot(path=str(OUT / "licensing_1440_all.png"))
        info = {
            "tab": "all",
            "rows": rows,
            "console_errors": list(errs),
            "failed_requests": list(failed),
            "em_or_en_dash": ("\u2014" in body or "\u2013" in body),
            "overflow_1440": page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"),
            "first_key_masked": masked_ok,
            "tabs": page.locator('[role="tab"]').all_inner_texts(),
        }
        # The Client reports tab.
        tab = page.get_by_role("tab", name="Client reports")
        info["has_reports_tab"] = tab.count() == 1
        if tab.count():
            tab.click()
            page.wait_for_timeout(900)
            rbody = page.inner_text("body")
            info["reports_empty_or_table"] = (
                "No tamper or crash reports" in rbody or page.locator("table tbody tr").count() > 0
            )
            info["reports_has_key_column"] = "App version" in rbody and "Last seen" in rbody
            page.screenshot(path=str(OUT / "licensing_1440_reports.png"))
            info["console_errors_after_reports"] = list(errs)
            # Back to All and test Show/Hide on an active row if present.
            page.get_by_role("tab", name="All").click()
            page.wait_for_timeout(500)
            active = page.locator("table tbody tr").filter(has_text="active")
            if active.count():
                row = active.first
                before = row.locator("td").first.inner_text()
                row.get_by_role("button", name="Show").click()
                page.wait_for_timeout(700)
                after = row.locator("td").first.inner_text()
                info["reveal_works"] = after.startswith("OR-") and before.split("\n")[0].startswith("OR-****")
                row.get_by_role("button", name="Hide").click()
                page.wait_for_timeout(300)
                info["hide_restores"] = row.locator("td").first.inner_text().split("\n")[0] == before.split("\n")[0]
            # Revoked tab: revoke reason text visible if any revoked rows exist.
            page.get_by_role("tab", name="Revoked").click()
            page.wait_for_timeout(500)
            info["revoked_rows"] = page.locator("table tbody tr").count()
            page.screenshot(path=str(OUT / "licensing_1440_revoked.png"))
        # Mobile width.
        page.get_by_role("tab", name="All").click()
        page.set_viewport_size({"width": 390, "height": 844})
        page.wait_for_timeout(600)
        info["overflow_390"] = page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth")
        page.screenshot(path=str(OUT / "licensing_390.png"))
        res["pages"].append(info)
        browser.close()
    print(json.dumps(res, indent=1))
    (OUT / "retest_result.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
    bad = any(p["console_errors"] or p["em_or_en_dash"] or p["overflow_1440"] or p["overflow_390"] for p in res["pages"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
