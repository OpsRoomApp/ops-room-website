#!/usr/bin/env python3
"""Round 22 website evidence: home, features and pro at 1440 and 390.

Scrolls each page so every lazy image loads, waits until every image is
decoded, then takes a full-page screenshot. Also checks headings, overflow,
broken images, console errors, stale loupe panels, airline logo strip and FO
preset audio.
"""
from __future__ import annotations
import json
from pathlib import Path
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:5177"
OUT = Path("docs/evidence/round_website_r22")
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
    oldVersion: all.filter((img) => /-099\\.|-098\\.|lufthansa-|easyjet-|austrian-|no-airline-/.test(img.currentSrc || img.src)).map((img) => img.currentSrc || img.src),
  };
}"""

CONTENT_JS = """() => {
  const txt = (document.body.innerText || '').replace(/\\s+/g, ' ');
  const chat = document.querySelector('.fm-chat, [aria-label="First officer chat"]');
  const presets = chat ? chat.querySelectorAll('button[aria-pressed], .fm-preset, [data-fo-preset]').length : 0;
  const audio = [...document.querySelectorAll('audio')].map((a) => a.currentSrc || a.src || a.getAttribute('src') || '');
  return {
    h1: document.querySelectorAll('h1').length,
    loupes: document.querySelectorAll('.shot-visual-detail').length,
    airlineLogoStrip: document.querySelectorAll('.hp-logo-strip, .hp-logo-row').length,
    oldCannedChat: txt.includes('Understood. I have it noted'),
    fakeCabin: txt.includes('Board the whole cabin') || txt.includes('Cabin boarding stage demo'),
    emDashes: (txt.match(/\\u2014/g) || []).length,
    enDashes: (txt.match(/\\u2013/g) || []).length,
    buyWord: /\\bbuy\\b/i.test(txt) && !txt.includes('BUY PRO'),
    presets,
    audioCount: audio.length,
    audioSrcs: [...new Set(audio)],
    images: [...document.images].map((i) => (i.currentSrc || i.src).split('/').pop()),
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
                    r["content"] = pg.evaluate(CONTENT_JS)
                    shot = out_dir / f"{name}.png"
                    pg.screenshot(path=str(shot), full_page=True)
                    r["screenshot"] = str(shot)
                    r["console_errors"] = errors[:20]
                except Exception as exc:
                    r["error"] = str(exc)[:300]
                    r["console_errors"] = errors[:20]
                report[f"{vp_name}/{name}"] = r
                pg.close()
            ctx.close()
        browser.close()
    (OUT / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    problems = []
    for key, r in report.items():
        if r.get("error"):
            problems.append(f"{key}: error {r['error']}")
            continue
        if r.get("http") != 200:
            problems.append(f"{key}: http {r.get('http')}")
        if r.get("console_errors"):
            problems.append(f"{key}: console {r['console_errors'][:2]}")
        if r["overflow"]["overflow"]:
            problems.append(f"{key}: overflow scrollWidth {r['overflow']['scrollWidth']} > {r['overflow']['innerWidth']}")
        if r["images"]["pending"] or r["images"]["broken"]:
            problems.append(f"{key}: images pending {len(r['images']['pending'])} broken {len(r['images']['broken'])}")
        if r["images"]["oldVersion"]:
            problems.append(f"{key}: old assets {r['images']['oldVersion']}")
        if r["headings_missing_split"]:
            problems.append(f"{key}: headings without one split {r['headings_missing_split']}")
        if r["headings_gradient_text"]:
            problems.append(f"{key}: gradient text {r['headings_gradient_text']}")
        c = r["content"]
        if c["h1"] != 1:
            problems.append(f"{key}: h1 count {c['h1']}")
        if c["loupes"]:
            problems.append(f"{key}: loupe panels {c['loupes']}")
        if c["airlineLogoStrip"]:
            problems.append(f"{key}: airline logo strip present")
        if c["oldCannedChat"]:
            problems.append(f"{key}: old canned chat present")
        if c["fakeCabin"]:
            problems.append(f"{key}: fake cabin demo present")
        if c["emDashes"] or c["enDashes"]:
            problems.append(f"{key}: dashes em {c['emDashes']} en {c['enDashes']}")
        if name == "pro" and c["buyWord"]:
            problems.append(f"{key}: buy wording on pro")
    summary = {"problems": problems, "checked": len(report)}
    (OUT / "problems.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    print("screenshots:", len(list(OUT.glob("*/*.png"))))


if __name__ == "__main__":
    main()
