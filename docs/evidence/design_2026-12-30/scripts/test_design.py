#!/usr/bin/env python3
"""Design round 2026-12-30: local dist checks and after screenshots.

Server: docs/evidence/website-2026-12-30/scripts/serve_test.py on http://127.0.0.1:4193
with PRO_ON=false (matches live). Writes to docs/evidence/design_2026-12-30/after/
and test-results.json. Exits 1 on any failure.
"""
import json
import re
import sys
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

EVID = Path(__file__).resolve().parents[1]
OUT = EVID / "after"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "http://127.0.0.1:4193"

EXPECTED = [
    ("iris", "Iris", "Bubbly, cheerful and friendly, with the occasional cute roast.", 18.6),
    ("miles", "Miles", "Relaxed veteran with a dry sense of humour who stays calm.", 16.1),
    ("sana", "Sana", "Warm, calm and reassuring, precise with every callout.", 18.5),
    ("rex", "Rex", "Stern, by-the-book and no-nonsense, short and direct.", 17.0),
]

AUDIT_JS = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const txt = document.body.innerText || '';
  const attrs = [...document.querySelectorAll('[alt],[aria-label],[title],[placeholder]')].map(e => [e.getAttribute('alt'), e.getAttribute('aria-label'), e.getAttribute('title'), e.getAttribute('placeholder')].filter(Boolean).join(' ')).join(' ');
  const em = (txt.match(/\u2014/g) || []).length + (attrs.match(/\u2014/g) || []).length;
  const en = (txt.match(/\u2013/g) || []).length + (attrs.match(/\u2013/g) || []).length;
  const overflow = [];
  for (const e of document.querySelectorAll('body *')) {
    if (!vis(e)) continue;
    const r = e.getBoundingClientRect();
    if (r.right > innerWidth + 2 || r.left < -2) {
      if (['IMG','SVG','PATH','CANVAS'].includes(e.tagName)) continue;
      if (e.closest('.site-links:not(.open)') || e.closest('.skip-link')) continue;
      overflow.push({tag:e.tagName, cls:(typeof e.className==='string'?e.className:'').slice(0,60), left:Math.round(r.left), right:Math.round(r.right)});
    }
  }
  const broken = [...document.images].filter(i => vis(i) && (!i.complete || i.naturalWidth === 0)).map(i => i.currentSrc || i.src);
  const imgs = [...document.images].filter(vis).map(i => ({src: i.currentSrc.split('/').pop().split('?')[0], alt: i.getAttribute('alt') || '', w: i.naturalWidth, h: i.naturalHeight, shownW: Math.round(i.getBoundingClientRect().width)}));
  const sections = [...document.querySelectorAll('main section, .home > section')].filter(vis).map(s => ({id: s.id, cls: s.className, h: Math.round(s.getBoundingClientRect().height)}));
  const h1s = [...document.querySelectorAll('h1')].filter(vis).map(e => e.innerText.trim());
  const h2s = [...document.querySelectorAll('h2')].filter(vis).map(e => e.innerText.trim());
  const proLinks = [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')).filter(h => h && (h === '/pro' || h.startsWith('/pro#') || h.startsWith('/pro/') && !h.startsWith('/pro/thanks')));
  const shadows = [...document.querySelectorAll('.home *, .crew-studio *')].filter(vis).map(e => getComputedStyle(e).boxShadow).filter(s => s && s !== 'none').length;
  const gradients = [...document.querySelectorAll('.home *, .crew-studio *, body')].filter(vis).map(e => getComputedStyle(e).backgroundImage).filter(s => s && s !== 'none' && s.includes('gradient')).length;
  const rows = [...document.querySelectorAll('#crew .crew-row')].map(b => ({text: b.innerText.replace(/\n/g, ' | '), label: b.getAttribute('aria-label')}));
  const footerCredit = document.querySelector('.footer-credit')?.innerText || '';
  const live = document.querySelector('.footer-live')?.innerText || '';
  const anchors = [...document.querySelectorAll('main a[href]')].map(a => ({href: a.getAttribute('href'), text: a.innerText.trim()}));
  const heroEl = document.querySelector('.home-shot img');
  const heroImg = heroEl ? {src: heroEl.currentSrc.split('/').pop().split('?')[0], alt: heroEl.getAttribute('alt') || '', w: heroEl.naturalWidth, h: heroEl.naturalHeight, shownW: Math.round(heroEl.getBoundingClientRect().width)} : null;
  return {
    title: document.title, h1s, h2s, sectionCount: sections.length, sections, heroImg,
    docW: document.documentElement.scrollWidth, innerW: innerWidth,
    xOverflow: document.documentElement.scrollWidth - innerWidth,
    docH: document.documentElement.scrollHeight,
    overflow: overflow.slice(0, 8), broken, images: imgs, emDashes: em, enDashes: en,
    shadows, gradients, rows, footerCredit, live, anchors, proLinks,
    tryForm: document.querySelectorAll('.crew-try, #try-fo-text').length,
    questionDetails: document.querySelectorAll('.home-faq-item').length,
  };
}"""


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=15) as r:
        return r.status, dict(r.headers), r.read()


def main():
    report = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "viewports": {}, "audio": {}, "failures": []}

    def fail(where, issue):
        report["failures"].append({"where": where, "issues": [issue]})

    # Direct HTTP checks: pro flag off, new audio served, old clip gone.
    status, headers, body = get("/api/pro-page.json")
    pro = json.loads(body)
    report["pro_page"] = pro
    if status != 200 or pro.get("enabled") is not False:
        fail("api", f"/api/pro-page.json not off: {status} {pro}")
    for fid, _name, _meta, _secs in EXPECTED:
        st, hd, data = get(f"/audio/crew/{fid}.mp3")
        report["audio"][fid] = {"status": st, "type": hd.get("Content-Type"), "bytes": len(data), "head": data[:3].decode("latin1")}
        if st != 200 or "audio/mpeg" not in (hd.get("Content-Type") or "") or len(data) < 150000 or data[:3] != b"ID3":
            fail("audio", f"{fid}.mp3 bad response {st} {hd.get('Content-Type')} {len(data)}")
    try:
        st, _hd, data = get("/audio/crew/cabin-madrid.mp3")
        report["old_clip"] = {"status": st, "bytes": len(data), "is_html": data[:15].lower().startswith(b"<!doctype")}
        if not report["old_clip"]["is_html"]:
            fail("audio", "old cabin-madrid.mp3 still served")
    except Exception as exc:  # noqa: BLE001
        report["old_clip"] = {"status": getattr(exc, "code", None), "error": str(exc)[:80]}

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=["--autoplay-policy=no-user-gesture-required"])
        for name, w, h in [("1440", 1440, 900), ("1024", 1024, 768), ("768", 768, 1024), ("390", 390, 844), ("360", 360, 740)]:
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
            pg = ctx.new_page()
            console, pageerr, failed, reqs = [], [], [], []
            pg.on("console", lambda m: console.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: pageerr.append(str(e)))
            pg.on("requestfailed", lambda r: failed.append(f"{r.method} {r.url} {r.failure}"))
            pg.on("request", lambda r: reqs.append(r.url))
            resp = pg.goto(BASE + "/", wait_until="load", timeout=45000)
            pg.wait_for_timeout(900)
            pg.evaluate("document.documentElement.style.scrollBehavior = 'auto'")
            # scroll through to load images, then back to top
            height = pg.evaluate("document.documentElement.scrollHeight")
            y = 0
            while y < height:
                pg.evaluate(f"window.scrollTo(0, {y})")
                pg.wait_for_timeout(110)
                y += int(h * 0.8)
                height = pg.evaluate("document.documentElement.scrollHeight")
            pg.evaluate("window.scrollTo(0, 0);")
            pg.wait_for_timeout(500)
            pg.evaluate("window.scrollTo(0, 0);")
            pg.wait_for_timeout(200)
            audit = pg.evaluate(AUDIT_JS)
            top = pg.evaluate("""() => { const q=s=>document.querySelector(s), r=e=>{if(!e) return null; const b=e.getBoundingClientRect(); return {top:Math.round(b.top), bottom:Math.round(b.bottom), h:Math.round(b.height)};}; return {h1:r(q('h1')), lead:r(q('.home-hero-copy .lead')), shot:r(q('.home-shot')), crew:r(q('#crew')), vh:innerHeight}; }""")
            real_failed = [f for f in failed if "ERR_ABORTED" not in f]
            rec = {
                "status": resp.status, "audit": audit, "top": top,
                "consoleErrors": console, "pageErrors": pageerr, "failedRequests": real_failed,
                "screenshot_top": f"home-{name}-top.png", "screenshot_full": f"home-{name}-full.png",
            }
            pg.screenshot(path=str(OUT / f"home-{name}-top.png"))
            pg.screenshot(path=str(OUT / f"home-{name}-full.png"), full_page=True)
            report["viewports"][name] = rec

            if resp.status != 200:
                fail(f"{name}", f"status {resp.status}")
            if console:
                fail(f"{name}", f"console errors: {console[:3]}")
            if pageerr:
                fail(f"{name}", f"page errors: {pageerr[:3]}")
            if real_failed:
                fail(f"{name}", f"failed requests: {real_failed[:3]}")
            if audit["xOverflow"] > 1 or audit["overflow"]:
                fail(f"{name}", f"horizontal overflow {audit['xOverflow']}px {audit['overflow'][:3]}")
            if audit["broken"]:
                fail(f"{name}", f"broken images: {audit['broken']}")
            if len(audit["h1s"]) != 1:
                fail(f"{name}", f"h1 count {len(audit['h1s'])}")
            if audit["emDashes"] or audit["enDashes"]:
                fail(f"{name}", f"dashes em={audit['emDashes']} en={audit['enDashes']}")
            if audit["sectionCount"] > 5:
                fail(f"{name}", f"too many home sections: {audit['sectionCount']}")
            if audit["proLinks"]:
                fail(f"{name}", f"/pro links present while OFF: {audit['proLinks']}")
            if audit["tryForm"] or audit["questionDetails"]:
                fail(f"{name}", "old try form or FAQ still on home")
            if "made with <3 by exzonom" not in audit["footerCredit"]:
                fail(f"{name}", f"footer credit missing: {audit['footerCredit']!r}")
            if "VATSIM live" not in audit["live"]:
                fail(f"{name}", f"live status missing: {audit['live']!r}")
            if audit["shadows"]:
                fail(f"{name}", f"{audit['shadows']} box shadows on home")
            if audit["gradients"]:
                fail(f"{name}", f"{audit['gradients']} CSS gradients on home or body")
            names = [r["text"].split(" | ")[0] for r in audit["rows"]]
            if names != [e[1] for e in EXPECTED]:
                fail(f"{name}", f"FO rows {names}")
            for row, (fid, nm, meta, _s) in zip(audit["rows"], EXPECTED):
                if nm not in row["text"] or meta not in row["text"]:
                    fail(f"{name}", f"row {fid} text missing: {row['text']!r}")
            if not audit["heroImg"] or not str(audit["heroImg"]["src"]).startswith("crew-099-150-") or audit["heroImg"]["src"].endswith(".png"):
                fail(f"{name}", f"hero image unexpected: {audit['heroImg']}")
            if audit["heroImg"] and audit["heroImg"]["w"] < audit["heroImg"]["shownW"] * 0.98:
                fail(f"{name}", f"hero image soft: natural {audit['heroImg']['w']} at {audit['heroImg']['shownW']} css px")
            ctx.close()

        # Audio interaction on desktop and phone
        for label, w, h in [("desktop", 1440, 900), ("phone", 390, 844)]:
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
            pg = ctx.new_page()
            console, pageerr, reqs = [], [], []
            pg.on("console", lambda m: console.append(m.text) if m.type == "error" else None)
            pg.on("pageerror", lambda e: pageerr.append(str(e)))
            pg.on("request", lambda r: reqs.append(r.url))
            pg.goto(BASE + "/", wait_until="load", timeout=45000)
            pg.wait_for_timeout(500)
            res = {}
            rows = pg.locator("#crew .crew-row")
            res["rowCount"] = rows.count()
            for i, (fid, nm, _meta, secs) in enumerate(EXPECTED):
                row = rows.nth(i)
                row.scroll_into_view_if_needed()
                row.click()
                pg.wait_for_timeout(1200)
                state = pg.evaluate("""(i) => {
                  const a = document.querySelector('#crew audio');
                  const row = document.querySelectorAll('#crew .crew-row')[i];
                  const fill = row.querySelector('.crew-progress-fill');
                  return {src: a.getAttribute('src'), current: a.currentTime, duration: a.duration, paused: a.paused,
                          cls: row.className, fillW: fill ? fill.style.width : '', time: row.querySelector('.crew-time')?.innerText || '',
                          label: row.getAttribute('aria-label') || '', live: document.querySelector('#crew .sr-only[aria-live]')?.innerText || ''};
                }""", i)
                res[fid] = state
                if f"/audio/crew/{fid}.mp3" not in (state["src"] or ""):
                    fail(f"audio {label}", f"{fid}: wrong src {state['src']}")
                if state["paused"] or state["current"] < 0.2:
                    fail(f"audio {label}", f"{fid}: not playing {state}")
                if "is-playing" not in state["cls"] or not state["label"].startswith("Pause "):
                    fail(f"audio {label}", f"{fid}: state/label {state['cls']} {state['label']}")
                if not (state["duration"] and abs(state["duration"] - secs) < 1.2):
                    fail(f"audio {label}", f"{fid}: duration {state['duration']} expected about {secs}")
                if not state["fillW"] or state["fillW"] == "0%":
                    fail(f"audio {label}", f"{fid}: progress not moving {state['fillW']}")
                # pause before next row
                row.click()
                pg.wait_for_timeout(250)
                paused = pg.evaluate("() => document.querySelector('#crew audio').paused")
                if not paused:
                    fail(f"audio {label}", f"{fid}: pause click did not pause")
            # desktop: play Iris to its natural end and check the row resets
            if label == "desktop":
                rows.nth(0).click()
                pg.wait_for_timeout(400)
                started = pg.evaluate("() => { const a = document.querySelector('#crew audio'); return {playing: !a.paused, src: a.getAttribute('src'), duration: a.duration}; }")
                res["replay"] = started
                if not started["playing"] or "/audio/crew/iris.mp3" not in str(started["src"]):
                    fail(f"audio {label}", f"iris did not restart: {started}")
                try:
                    pg.wait_for_function("""() => {
                      const r = document.querySelectorAll('#crew .crew-row')[0];
                      const live = document.querySelector('#crew .sr-only[aria-live]')?.innerText || '';
                      return !r.classList.contains('is-active') && live === 'Finished.';
                    }""", timeout=26000)
                except Exception as exc:  # noqa: BLE001
                    fail(f"audio {label}", f"ended wait failed: {str(exc)[:120]}")
                pg.wait_for_timeout(400)
                end = pg.evaluate("""() => {
                  const a = document.querySelector('#crew audio');
                  const row = document.querySelectorAll('#crew .crew-row')[0];
                  return {paused: a.paused, ended: a.ended, current: a.currentTime, cls: row.className,
                          time: row.querySelector('.crew-time')?.innerText || '',
                          fill: row.querySelector('.crew-progress-fill')?.style.width || '',
                          label: row.getAttribute('aria-label') || '',
                          live: document.querySelector('#crew .sr-only[aria-live]')?.innerText || ''};
                }""")
                res["ended"] = end
                if (not end["paused"] or "is-active" in (end["cls"] or "") or "is-playing" in (end["cls"] or "")
                        or end["time"] != "0:19" or end["live"] != "Finished." or not end["label"].startswith("Play Iris")
                        or end["fill"] not in ("0%", "")):
                    fail(f"audio {label}", f"ended state wrong: {end}")
            # anchor scroll from hero button
            pg.evaluate("window.scrollTo(0, 0)")
            pg.wait_for_timeout(300)
            pg.locator(".home-hero-copy a[href='#crew']").click()
            pg.wait_for_timeout(1200)
            pos = pg.evaluate("window.scrollY")
            res["anchorScrollY"] = pos
            if pos < 200:
                fail(f"audio {label}", f"hero hear-the-crew anchor did not scroll: {pos}")
            res["mp3Requests"] = [u for u in reqs if "/audio/crew/" in u]
            res["voiceTryRequests"] = [u for u in reqs if "/api/voice/try" in u]
            if res["voiceTryRequests"]:
                fail(f"audio {label}", f"unexpected voice relay request: {res['voiceTryRequests']}")
            if console or pageerr:
                fail(f"audio {label}", f"console={console[:2]} pageerr={pageerr[:2]}")
            res["screenshot_crew"] = f"crew-{label}.png"
            pg.locator("#crew").scroll_into_view_if_needed()
            pg.evaluate("document.querySelector('#crew').scrollIntoView({block: 'start'})")
            pg.wait_for_timeout(300)
            pg.screenshot(path=str(OUT / f"crew-{label}.png"))
            report["audio"][label] = res
            ctx.close()

        # /pro stays NotFound while the switch is off
        ctx = browser.new_context(viewport={"width": 1440, "height": 900})
        pg = ctx.new_page()
        pg.goto(BASE + "/pro", wait_until="load", timeout=45000)
        pg.wait_for_timeout(700)
        h1 = pg.locator("h1").first.inner_text()
        report["pro_route_h1"] = h1
        if "does not exist" not in h1:
            fail("pro", f"/pro rendered while OFF: {h1!r}")
        ctx.close()
        browser.close()

    report["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    report["failure_count"] = len(report["failures"])
    (EVID / "test-results.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    brief = {
        "failure_count": report["failure_count"],
        "failures": report["failures"][:25],
        "viewports": {k: {"status": v["status"], "h1": v["audit"]["h1s"], "h2": v["audit"]["h2s"], "sections": v["audit"]["sectionCount"],
                          "docH": v["audit"]["docH"], "xOverflow": v["audit"]["xOverflow"], "shadows": v["audit"]["shadows"],
                          "gradients": v["audit"]["gradients"], "images": v["audit"]["images"], "rows": [r["text"] for r in v["audit"]["rows"]],
                          "console": v["consoleErrors"], "failed": v["failedRequests"], "top": v["top"]}
                      for k, v in report["viewports"].items()},
        "audio": {k: ({kk: vv for kk, vv in v.items() if kk in ("rowCount", "anchorScrollY", "mp3Requests", "voiceTryRequests", "ended")} if isinstance(v, dict) and "rowCount" in v else v) for k, v in report["audio"].items()},
        "old_clip": report.get("old_clip"),
        "pro_route_h1": report.get("pro_route_h1"),
        "pro_page": report.get("pro_page"),
    }
    print(json.dumps(brief, indent=2))
    return 1 if report["failure_count"] else 0


if __name__ == "__main__":
    sys.exit(main())
