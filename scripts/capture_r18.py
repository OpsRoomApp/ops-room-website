#!/usr/bin/env python3
"""Round 18 website evidence: screenshots at 1440 and 390 for every page."""
from __future__ import annotations
import json, re
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5177"
OUT = Path("docs/evidence/round_website_r18")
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
        browser = p.chromium.launch(channel='chrome')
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
                    pg.goto(url, wait_until="networkidle", timeout=45000)
                    pg.wait_for_timeout(1000)
                    pg.evaluate("""async () => {
                        const h = document.documentElement.scrollHeight;
                        const vh = window.innerHeight;
                        for (let y = 0; y <= h; y += Math.max(300, Math.round(vh * 0.75))) {
                            window.scrollTo({ top: y, behavior: 'instant' });
                            await new Promise((r) => setTimeout(r, 140));
                        }
                        window.scrollTo({ top: h, behavior: 'instant' });
                        await new Promise((r) => setTimeout(r, 500));
                        window.scrollTo({ top: 0, behavior: 'instant' });
                        await new Promise((r) => setTimeout(r, 300));
                    }""")
                    pg.wait_for_timeout(800)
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
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000})
        pg = ctx.new_page()
        try:
            pg.goto(BASE + "/efb-apps", wait_until="networkidle", timeout=30000)
            report["redirect/efb-apps"] = {"final_url": pg.url, "h1": [t.strip() for t in pg.locator("h1").all_inner_texts()][:1]}
        except Exception as exc:
            report["redirect/efb-apps"] = {"error": str(exc)}
        ctx.close()
        browser.close()
    (OUT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    problems = []
    for k, r in report.items():
        if "error" in r: problems.append(f"{k}: {r['error']}")
        if r.get("overflow", {}).get("overflow"): problems.append(f"{k}: overflow {r['overflow']}")
        if r.get("images", {}).get("broken"): problems.append(f"{k}: broken images {r['images']['broken']}")
        if r.get("console_errors"): problems.append(f"{k}: console {r['console_errors'][:2]}")
        if r.get("em_dash") or r.get("en_dash"): problems.append(f"{k}: dash em={r.get('em_dash')} en={r.get('en_dash')}")
        if r.get("buy_hits"): problems.append(f"{k}: buy wording x{r['buy_hits']}")
    print("pages:", len(PAGES), "viewports:", len(VIEWPORTS))
    print("problems:", len(problems))
    for x in problems[:60]: print(" -", x)
    print("redirect:", report.get("redirect/efb-apps"))


if __name__ == "__main__":
    main()
