#!/usr/bin/env python3
"""Round 20 website evidence: 1440 and 390 screenshots for every page, plus interaction proofs."""
from __future__ import annotations
import json, re
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5177"
OUT = Path("docs/evidence/round_website_r20")
PAGES = [
    ("home", "/"), ("inside-the-app", "/features"), ("live-demo", "/demo"),
    ("pro", "/pro"), ("airline-packs", "/airline-packs"), ("download", "/download"),
    ("setup", "/getting-started"), ("screenshots", "/screenshots"),
    ("flight-story", "/flight"), ("faq", "/faq"), ("changelog", "/changelog"),
    ("documentation", "/documentation"), ("support", "/support"),
    ("discord", "/discord"), ("press", "/press"), ("privacy", "/privacy"),
    ("leaderboard", "/leaderboard"),
]
VIEWPORTS = [("1440", 1440, 1000, 1.0), ("390", 390, 844, 1.0)]

OVERFLOW_JS = """() => {
  const vw = window.innerWidth; const bad = [];
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    if (r.right > vw + 2 || r.left < -2) {
      const text = (el.innerText || '').trim().slice(0, 60);
      bad.push({tag: el.tagName, cls: String(el.className || '').slice(0, 60), left: Math.round(r.left), right: Math.round(r.right), text});
      if (bad.length >= 8) break;
    }
  }
  return {scrollWidth: document.documentElement.scrollWidth, innerWidth: vw, overflow: document.documentElement.scrollWidth > vw + 2, elements: bad};
}"""


def main():
    report = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel='msedge', args=['--autoplay-policy=no-user-gesture-required', '--mute-audio'])
        for vp_name, w, h, scale in VIEWPORTS:
            out_dir = OUT / vp_name
            out_dir.mkdir(parents=True, exist_ok=True)
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=scale)
            for name, path in PAGES:
                pg = ctx.new_page()
                errors = []
                pg.on("console", lambda m, errors=errors: errors.append(m.text) if m.type == "error" else None)
                pg.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                url = BASE + path
                r = {"url": url, "viewport": vp_name}
                try:
                    resp = pg.goto(url, wait_until="networkidle", timeout=45000)
                    r["http"] = resp.status if resp else None
                    pg.wait_for_timeout(900)
                    pg.evaluate("""async () => {
                        const h = document.documentElement.scrollHeight;
                        const vh = window.innerHeight;
                        for (let y = 0; y <= h; y += Math.max(300, Math.round(vh * 0.75))) {
                            window.scrollTo({ top: y, behavior: 'instant' });
                            await new Promise((r) => setTimeout(r, 100));
                        }
                        window.scrollTo({ top: h, behavior: 'instant' });
                        await new Promise((r) => setTimeout(r, 350));
                        window.scrollTo({ top: 0, behavior: 'instant' });
                        await new Promise((r) => setTimeout(r, 250));
                    }""")
                    pg.wait_for_timeout(500)
                    shot = out_dir / f"{name}.png"
                    pg.screenshot(path=str(shot), full_page=True)
                    r["screenshot"] = str(shot)
                    r["h1"] = [t.strip() for t in pg.locator("h1").all_inner_texts()][:2]
                    r["title"] = pg.title()
                    r["overflow"] = pg.evaluate(OVERFLOW_JS)
                    r["images"] = pg.evaluate("""() => { const bad=[]; for (const img of document.images) { if (img.complete && img.naturalWidth === 0) bad.push({src: img.currentSrc || img.src, alt: img.alt || ''}); } return {total: document.images.length, broken: bad}; }""")
                    text = pg.inner_text("body")
                    r["em_dash"] = text.count("\u2014")
                    r["en_dash"] = text.count("\u2013")
                    r["buy_hits"] = len(re.findall(r"\bbuy\b", text, re.I))
                    r["price_hits"] = len(re.findall(r"(?:€|EUR\s*)?\b24[.,]99\b", text, re.I))
                    r["pc_hits"] = len(re.findall(r"\b6\s*(?:pcs?|pc|computers?|devices?)\b|\bup to 6\b", text, re.I))
                    r["coming_soon"] = bool(re.search(r"coming soon", text, re.I))
                except Exception as exc:
                    r["error"] = str(exc)
                r["console_errors"] = list(errors)
                report[f"{vp_name}/{name}"] = r
                pg.close()
            ctx.close()

        # Interaction proofs at 1440.
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        pg = ctx.new_page()
        pg.goto(BASE + "/", wait_until="networkidle", timeout=45000)
        pg.wait_for_timeout(900)
        proof = {}

        # First officer chat.
        chat_in = pg.locator("#fm-chat-input")
        chat_in.scroll_into_view_if_needed()
        chat_in.fill("Check the weather at Munich")
        pg.locator(".fm-chat-form button[type=submit]").click()
        pg.wait_for_function("() => document.querySelector('.fm-chat-log').innerText.includes('Weather is clear')", timeout=6000)
        proof["chat"] = {"reply": pg.locator(".fm-bubble--fo").last.inner_text().strip()}
        pg.locator(".fm-chat").screenshot(path=str(OUT / "1440" / "interaction-chat.png"))

        # Cabin boarding.
        cabin = pg.locator(".fm-cabin")
        cabin.scroll_into_view_if_needed()
        cabin.get_by_role("button", name="Board the whole cabin").click()
        pg.wait_for_function("() => document.querySelector('.fm-cabin-count').innerText.includes('72 of 72')", timeout=7000)
        proof["cabin"] = {"count": pg.locator(".fm-cabin-count").inner_text().strip(), "seats": pg.locator(".fm-seat.is-filled").count()}
        cabin.screenshot(path=str(OUT / "1440" / "interaction-cabin.png"))

        # Checklist.
        checklist = pg.locator(".fm-checklist")
        checklist.scroll_into_view_if_needed()
        checklist.get_by_role("button", name="Run checks").click()
        pg.wait_for_function("() => document.querySelector('.fm-check-status').innerText.includes('All five checks')", timeout=5000)
        proof["checklist"] = {"status": pg.locator(".fm-check-status").inner_text().strip(), "checked": pg.locator(".fm-check-item.is-done").count()}
        checklist.screenshot(path=str(OUT / "1440" / "interaction-checklist.png"))

        # Radio clip.
        radio = pg.locator(".fm-radio")
        radio.scroll_into_view_if_needed()
        radio.locator(".fm-radio-play").click()
        pg.wait_for_function("() => { const a=document.querySelector('.fm-radio audio'); return a && a.currentTime > 0.35 && !a.paused; }", timeout=5000)
        pg.wait_for_timeout(150)
        proof["radio"] = pg.evaluate("""() => { const a=document.querySelector('.fm-radio audio'); return {currentTime: a ? a.currentTime : 0, src: a ? a.getAttribute('src') : '', paused: a ? a.paused : true}; }""")
        proof["radio"]["state"] = pg.locator(".fm-radio .fm-hint").inner_text().strip()
        radio.screenshot(path=str(OUT / "1440" / "interaction-radio.png"))

        # Airline switcher.
        sw = pg.locator(".fm-airline")
        sw.scroll_into_view_if_needed()
        sw.get_by_role("button", name="easyJet, airline app theme").click()
        sw.get_by_role("button", name="Cabin").click()
        pg.wait_for_function("() => (document.querySelector('.fm-airline-shot img')||{}).src.includes('easyjet-cabin.webp')", timeout=5000)
        probe = pg.evaluate("""() => { const img=document.querySelector('.fm-airline-shot img'); return {src: img.getAttribute('src'), naturalWidth: img.naturalWidth, naturalHeight: img.naturalHeight}; }""")
        pg.wait_for_timeout(500)
        probe = pg.evaluate("""() => { const img=document.querySelector('.fm-airline-shot img'); return {src: img.getAttribute('src'), naturalWidth: img.naturalWidth, naturalHeight: img.naturalHeight}; }""")
        proof["airline_switch"] = probe
        sw.screenshot(path=str(OUT / "1440" / "interaction-airline-switch.png"))

        # Career slider.
        career = pg.locator(".fm-career")
        career.scroll_into_view_if_needed()
        pg.locator("#fm-career-hours").evaluate("""(el) => { const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set; setter.call(el, '500'); el.dispatchEvent(new Event('input', { bubbles: true })); el.dispatchEvent(new Event('change', { bubbles: true })); }""")
        pg.wait_for_function("() => document.querySelector('.fm-career-rank').innerText.includes('Training Captain')", timeout=3000)
        proof["career"] = {"rank": pg.locator(".fm-career-rank").inner_text().strip(), "detail": pg.locator(".fm-career-detail").inner_text().strip()}
        career.screenshot(path=str(OUT / "1440" / "interaction-career.png"))

        # Live FIDS panel.
        live = pg.locator(".home-live")
        live.scroll_into_view_if_needed()
        pg.wait_for_timeout(2500)
        proof["live_fids"] = {"text": pg.locator(".home-live").inner_text()[:180]}
        live.screenshot(path=str(OUT / "1440" / "interaction-live-fids.png"))

        report["interactions"] = proof
        pg.close()
        ctx.close()

        # Redirect check.
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        pg = ctx.new_page()
        try:
            pg.goto(BASE + "/efb-apps", wait_until="networkidle", timeout=30000)
            report["redirect/efb-apps"] = {"final_url": pg.url, "h1": [t.strip() for t in pg.locator("h1").all_inner_texts()][:1]}
        except Exception as exc:
            report["redirect/efb-apps"] = {"error": str(exc)}
        ctx.close()
        browser.close()

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    problems = []
    for k, r in report.items():
        if not isinstance(r, dict) or k == "interactions":
            continue
        if "error" in r: problems.append(f"{k}: {r['error']}")
        if r.get("http") not in (None, 200): problems.append(f"{k}: HTTP {r.get('http')}")
        if r.get("overflow", {}).get("overflow"): problems.append(f"{k}: overflow {r['overflow']}")
        if r.get("images", {}).get("broken"): problems.append(f"{k}: broken images {r['images']['broken']}")
        if r.get("console_errors"): problems.append(f"{k}: console {r['console_errors'][:2]}")
        if r.get("em_dash") or r.get("en_dash"): problems.append(f"{k}: dash em={r.get('em_dash')} en={r.get('en_dash')}")
        if r.get("buy_hits"): problems.append(f"{k}: buy wording x{r['buy_hits']}")
    print("pages:", len(PAGES), "viewports:", len(VIEWPORTS))
    print("problems:", len(problems))
    for x in problems[:80]:
        print(" -", x)
    print("interactions:", json.dumps(proof, indent=2))
    print("redirect:", report.get("redirect/efb-apps"))


if __name__ == "__main__":
    main()
