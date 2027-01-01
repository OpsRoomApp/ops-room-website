#!/usr/bin/env python3
"""Round 17 website QA: real browser checks for opsroom.live overhaul.

Checks the Home and Pro pages at 1440, 1024 and 390 widths:
- full-page screenshots, console errors, horizontal overflow, overflowing elements
- broken images and internal links
- one h1, headline and CTA links, More menu and mobile menu
- no 'Buy' wording while checkout is closed
- price and 6 PC cap shown at most once on /pro
- no em dash or en dash in visible text

Usage:
  python scripts/qa_website_r17.py https://opsroom.live --out ../opsroom-app/source-dotnet/docs/evidence/round_0_99_r17/website/qa/live_before
  python scripts/qa_website_r17.py http://127.0.0.1:5175 --out ../opsroom-app/source-dotnet/docs/evidence/round_0_99_r17/website/qa/after
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

VIEWPORTS = [
    ("1440", 1440, 1000, 1.0),
    ("1024", 1024, 768, 1.0),
    ("390", 390, 844, 2.0),
]

OVERFLOW_JS = """() => {
  const vw = window.innerWidth;
  const bad = [];
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    if (r.right > vw + 2 || r.left < -2) {
      const text = (el.innerText || '').trim().slice(0, 60);
      bad.push({ tag: el.tagName, cls: String(el.className || '').slice(0, 60), left: Math.round(r.left), right: Math.round(r.right), text });
      if (bad.length >= 10) break;
    }
  }
  return { scrollWidth: document.documentElement.scrollWidth, innerWidth: vw, overflow: document.documentElement.scrollWidth > vw + 2, elements: bad };
}"""


def check_page(pg, base, path, out_dir, vp_name, errors):
    url = base.rstrip("/") + path
    result = {"url": url, "viewport": vp_name, "console_errors": []}
    errors.clear()
    try:
        pg.goto(url, wait_until="networkidle", timeout=45000)
    except Exception as exc:  # noqa: BLE001
        result["load_error"] = str(exc)
        return result
    pg.wait_for_timeout(900)
    # Scroll once to trigger lazy images, then return to the top for the screenshot.
    try:
        pg.evaluate("() => { window.scrollTo(0, document.documentElement.scrollHeight); }")
        pg.wait_for_timeout(700)
        pg.evaluate("() => { window.scrollTo(0, 0); }")
        pg.wait_for_timeout(250)
    except Exception:
        pass

    safe = (path.strip("/") or "home").replace("/", "_")
    shot = out_dir / f"{safe}_{vp_name}.png"
    try:
        pg.screenshot(path=str(shot), full_page=True)
        result["screenshot"] = str(shot)
    except Exception as exc:  # noqa: BLE001
        result["screenshot_error"] = str(exc)

    result["console_errors"] = list(errors)
    try:
        result["overflow"] = pg.evaluate(OVERFLOW_JS)
    except Exception as exc:  # noqa: BLE001
        result["overflow_error"] = str(exc)
    text = pg.inner_text("body")
    result["h1_count"] = pg.locator("h1").count()
    result["h1"] = [t.strip() for t in pg.locator("h1").all_inner_texts()][:3]
    result["links"] = pg.evaluate("""() => {
      const out = [];
      for (const a of document.querySelectorAll('a[href]')) {
        const href = a.getAttribute('href');
        const txt = (a.innerText || a.getAttribute('aria-label') || '').trim().replace(/\\s+/g, ' ').slice(0, 60);
        out.push({ href, text: txt });
      }
      return out;
    }""")
    result["images"] = pg.evaluate("""() => {
      const bad = [];
      for (const img of document.images) {
        if (img.complete && img.naturalWidth === 0) bad.push({ src: img.currentSrc || img.src, alt: img.alt || '' });
      }
      return { total: document.images.length, broken: bad };
    }""")
    # Text rules.
    result["checks"] = {
        "em_dash": text.count("\u2014"),
        "en_dash": text.count("\u2013"),
        "buy_while_closed": len(re.findall(r"\bbuy\b", text, re.I)),
        "price_hits": len(re.findall(r"(?:€|EUR\s*)?\b24[.,]99\b", text, re.I)),
        "pc_cap_hits": len(re.findall(r"\b6\s*(?:pcs?|pc|computers?|devices?)\b|\bup to 6\b", text, re.I)),
        "coming_soon": bool(re.search(r"coming soon", text, re.I)),
        "has_download": any("download" in (a["href"] or "").lower() for a in result["links"]),
        "has_pro_link": any(a["href"] and ("/pro" in a["href"] or "pro" in a["text"].lower()) for a in result["links"]),
        "notify_mailto": any((a["href"] or "").lower().startswith("mailto:") and "pro" in (a["href"] or "").lower() for a in result["links"]),
    }
    result["headline_text_sample"] = text[:600]
    return result


def check_link(base, href):
    if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")) or href.startswith("http"):
        return None
    url = base.rstrip("/") + ("/" + href.lstrip("/") if href.startswith("/") else "/" + href)
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "OpsRoomQA/1.0"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            return {"href": href, "url": url, "status": resp.status}
    except Exception as exc:  # noqa: BLE001
        return {"href": href, "url": url, "error": str(exc)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("base", nargs="?", default="http://127.0.0.1:5175")
    ap.add_argument("--out", default="qa_out")
    ap.add_argument("--pages", default="/,/pro")
    args = ap.parse_args()
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    pages = [p.strip() for p in args.pages.split(",") if p.strip()]

    report = {"base": args.base, "pages": {}, "issues": []}
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel="msedge")
        for vp_name, w, h, dpr in VIEWPORTS:
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=dpr)
            page = ctx.new_page()
            errors: list[str] = []
            page.on("console", lambda m, errs=errors: errs.append(m.text[:200]) if m.type == "error" else None)
            page.on("pageerror", lambda e, errs=errors: errs.append(("pageerror: " + str(e))[:200]))
            for path in pages:
                key = f"{path}_{vp_name}"
                res = check_page(page, args.base, path, out_dir, vp_name, errors)
                report["pages"][key] = res
                c = res.get("checks", {})
                if res.get("console_errors"):
                    report["issues"].append(f"{key}: {len(res['console_errors'])} console error(s)")
                if res.get("overflow", {}).get("overflow"):
                    report["issues"].append(f"{key}: horizontal overflow {res['overflow']['scrollWidth']} > {res['overflow']['innerWidth']}")
                if res.get("overflow", {}).get("elements"):
                    report["issues"].append(f"{key}: {len(res['overflow']['elements'])} element(s) exceed viewport")
                if res.get("images", {}).get("broken"):
                    report["issues"].append(f"{key}: {len(res['images']['broken'])} broken image(s)")
                if res.get("h1_count", 1) != 1:
                    report["issues"].append(f"{key}: h1 count {res.get('h1_count')}")
                if c.get("em_dash"):
                    report["issues"].append(f"{key}: {c['em_dash']} em dash(es)")
                if c.get("en_dash"):
                    report["issues"].append(f"{key}: {c['en_dash']} en dash(es)")
                if c.get("buy_while_closed"):
                    report["issues"].append(f"{key}: 'Buy' wording while closed")
                if not c.get("has_download"):
                    report["issues"].append(f"{key}: no download link")
                if path == "/pro":
                    if c.get("price_hits", 0) > 1:
                        report["issues"].append(f"{key}: price shown {c['price_hits']} times")
                    if c.get("pc_cap_hits", 0) > 1:
                        report["issues"].append(f"{key}: 6 PC cap shown {c['pc_cap_hits']} times")
                    if not c.get("coming_soon"):
                        report["issues"].append(f"{key}: Coming soon missing")
                # CTA click sanity at 1440 only, so we do not repeat state changes.
                if vp_name == "1440":
                    try:
                        more = page.locator("button:has-text('More')").first
                        if more.count():
                            more.click()
                            page.wait_for_timeout(350)
                            res["more_menu_items"] = page.locator(".more-menu a").count()
                            page.keyboard.press("Escape")
                    except Exception as exc:  # noqa: BLE001
                        res["more_menu_error"] = str(exc)
                if vp_name == "390":
                    try:
                        toggle = page.locator("button[aria-label='Open menu'], .menu-toggle").first
                        if toggle.count():
                            toggle.click()
                            page.wait_for_timeout(350)
                            res["mobile_menu_visible"] = page.locator("#primary-nav.open").count() > 0
                            toggle.click()
                    except Exception as exc:  # noqa: BLE001
                        res["mobile_menu_error"] = str(exc)
            ctx.close()
        browser.close()

    # Check internal links once from the 1440 home page.
    home = report["pages"].get("/_1440") or report["pages"].get("/1440") or {}
    link_results = []
    seen = set()
    for a in home.get("links", []):
        href = a.get("href") or ""
        if href in seen:
            continue
        seen.add(href)
        r = check_link(args.base, href)
        if r:
            link_results.append(r)
            if r.get("error") or (r.get("status") and r["status"] >= 400):
                report["issues"].append(f"link {href}: {r.get('status') or r.get('error')}")
    report["internal_links"] = link_results

    report_path = out_dir / "qa.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Wrote {report_path}")
    print(f"Pages checked: {len(report['pages'])}  Issues: {len(report['issues'])}")
    for issue in report["issues"][:40]:
        print("  - " + issue)
    return 1 if report["issues"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
