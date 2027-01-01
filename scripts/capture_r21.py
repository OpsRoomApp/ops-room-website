#!/usr/bin/env python3
"""Round 21 website evidence: home, features and pro at 1440 and 390.

Scrolls each page slowly so every lazy image loads, waits until every image is
decoded, then takes a full-page screenshot. Also checks two-tone headings,
overflow, broken images and console errors.
"""
from __future__ import annotations
import json
import re
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5177"
OUT = Path("docs/evidence/round_website_r21")
PAGES = [("home", "/"), ("features", "/features"), ("pro", "/pro")]
VIEWPORTS = [("1440", 1440, 1000), ("390", 390, 844)]

OVERFLOW_JS = """() => {
  const vw = window.innerWidth; const bad = [];
  for (const el of document.querySelectorAll('body *')) {
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    const r = el.getBoundingClientRect();
    if (r.width <= 0 || r.height <= 0) continue;
    if (r.right > vw + 2 || r.left < -2) {
      const text = (el.innerText || '').trim().slice(0, 60);
      bad.push({tag: el.tagName, cls: String(el.className || '').slice(0, 70), left: Math.round(r.left), right: Math.round(r.right), text});
      if (bad.length >= 8) break;
    }
  }
  return {scrollWidth: document.documentElement.scrollWidth, innerWidth: vw, overflow: document.documentElement.scrollWidth > vw + 2, elements: bad};
}"""

HEADINGS_JS = """() => {
  const main = document.querySelector('main') || document.body;
  return [...main.querySelectorAll('h1, h2')].map((el) => {
    if (el.closest('.site-footer')) return null;
    const tones = el.querySelectorAll('.tone-acc, .tone-mute');
    const tone = tones[0] ? getComputedStyle(tones[0]).color : null;
    return {
      tag: el.tagName,
      text: el.innerText.trim().replace(/\\s+/g, ' '),
      splits: tones.length,
      tone,
      color: getComputedStyle(el).color,
      hasGradientText: /gradient/.test(getComputedStyle(el).backgroundImage + getComputedStyle(el).webkitBackgroundClip),
    };
  }).filter(Boolean);
}"""

IMAGES_JS = """() => {
  const all = [...document.images];
  const bad = all.filter((img) => !(img.complete && img.naturalWidth > 0)).map((img) => ({
    src: img.currentSrc || img.src,
    alt: img.alt || '',
    complete: img.complete,
    naturalWidth: img.naturalWidth,
    loading: img.loading,
  }));
  const lazy = all.filter((img) => img.loading === 'lazy');
  return {
    total: all.length,
    lazy: lazy.length,
    lazyLoaded: lazy.filter((img) => img.complete && img.naturalWidth > 0).length,
    pending: bad,
    broken: all.filter((img) => img.complete && img.naturalWidth === 0).map((img) => img.currentSrc || img.src),
  };
}"""


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    report = {}
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", args=["--autoplay-policy=no-user-gesture-required", "--mute-audio"])
        for vp_name, w, h in VIEWPORTS:
            out_dir = OUT / vp_name
            out_dir.mkdir(parents=True, exist_ok=True)
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1.0)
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
                        const step = Math.max(260, Math.round(vh * 0.55));
                        for (let y = 0; y <= h; y += step) {
                            window.scrollTo({ top: y, behavior: 'instant' });
                            await new Promise((r) => setTimeout(r, 140));
                        }
                        window.scrollTo({ top: h, behavior: 'instant' });
                        await new Promise((r) => setTimeout(r, 700));
                        window.scrollTo({ top: 0, behavior: 'instant' });
                        await new Promise((r) => setTimeout(r, 300));
                    }""")
                    try:
                        pg.wait_for_function(
                            "() => [...document.images].every((img) => img.complete && img.naturalWidth > 0)",
                            timeout=15000,
                        )
                    except Exception:
                        pass
                    pg.wait_for_timeout(350)
                    r["images"] = pg.evaluate(IMAGES_JS)
                    r["headings"] = pg.evaluate(HEADINGS_JS)
                    r["headings_missing_split"] = [x["text"] for x in r["headings"] if x["splits"] != 1]
                    r["headings_gradient_text"] = [x["text"] for x in r["headings"] if x["hasGradientText"]]
                    r["overflow"] = pg.evaluate(OVERFLOW_JS)
                    shot = out_dir / f"{name}.png"
                    pg.screenshot(path=str(shot), full_page=True)
                    r["screenshot"] = str(shot)
                    r["title"] = pg.title()
                    text = pg.inner_text("body")
                    r["em_dash"] = text.count("\u2014")
                    r["en_dash"] = text.count("\u2013")
                    r["coming_soon"] = bool(re.search(r"coming soon", text, re.I))
                except Exception as exc:
                    r["error"] = str(exc)
                r["console_errors"] = list(errors)
                report[f"{vp_name}/{name}"] = r
                pg.close()
            ctx.close()
        browser.close()

    (OUT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    problems = []
    for key, r in report.items():
        if "error" in r:
            problems.append(f"{key}: {r['error']}")
        if r.get("http") not in (None, 200):
            problems.append(f"{key}: HTTP {r.get('http')}")
        if r.get("overflow", {}).get("overflow"):
            problems.append(f"{key}: overflow {r['overflow']}")
        imgs = r.get("images", {})
        if imgs.get("pending"):
            problems.append(f"{key}: {len(imgs['pending'])} images not loaded")
        if imgs.get("broken"):
            problems.append(f"{key}: broken images {imgs['broken']}")
        if r.get("headings_missing_split"):
            problems.append(f"{key}: headings without one split {r['headings_missing_split']}")
        if r.get("headings_gradient_text"):
            problems.append(f"{key}: gradient heading text {r['headings_gradient_text']}")
        if r.get("console_errors"):
            problems.append(f"{key}: console {r['console_errors'][:2]}")
        if r.get("em_dash") or r.get("en_dash"):
            problems.append(f"{key}: dash em={r.get('em_dash')} en={r.get('en_dash')}")
    print("pages:", len(PAGES), "viewports:", len(VIEWPORTS))
    print("problems:", len(problems))
    for item in problems:
        print(" -", item)
    for key, r in report.items():
        imgs = r.get("images", {})
        print(key, "imgs", imgs.get("lazyLoaded"), "/", imgs.get("lazy"), "lazy;", imgs.get("total"), "total; headings", len(r.get("headings", [])), "split", len(r.get("headings", [])) - len(r.get("headings_missing_split", [])))


if __name__ == "__main__":
    main()
