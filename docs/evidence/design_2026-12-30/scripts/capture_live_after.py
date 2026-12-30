#!/usr/bin/env python3
"""Capture and check the deployed opsroom.live home after the design + audio round.

Screenshots to docs/evidence/design_2026-12-30/after/live/ and live-check.json.
"""
import json
import time
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

EVID = Path(__file__).resolve().parents[1]
OUT = EVID / "after" / "live"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://opsroom.live"

EXPECTED = ["iris", "miles", "sana", "rex"]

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
  const heroEl = document.querySelector('.home-shot img');
  const sections = [...document.querySelectorAll('.home > section')].filter(vis).map(s => ({id: s.id, cls: s.className, h: Math.round(s.getBoundingClientRect().height)}));
  const proLinks = [...document.querySelectorAll('a[href]')].map(a => a.getAttribute('href')).filter(h => h && (h === '/pro' || h.startsWith('/pro#') || (h.startsWith('/pro/') && !h.startsWith('/pro/thanks'))));
  const shadows = [...document.querySelectorAll('.home *, .crew-studio *')].filter(vis).map(e => getComputedStyle(e).boxShadow).filter(s => s && s !== 'none').length;
  const gradients = [...document.querySelectorAll('.home *, .crew-studio *, body')].filter(vis).map(e => getComputedStyle(e).backgroundImage).filter(s => s && s !== 'none' && s.includes('gradient')).length;
  return {
    title: document.title,
    h1s: [...document.querySelectorAll('h1')].filter(vis).map(e => e.innerText.trim()),
    h2s: [...document.querySelectorAll('.home h2')].filter(vis).map(e => e.innerText.trim()),
    sectionCount: sections.length, sections,
    docW: document.documentElement.scrollWidth, innerW: innerWidth, xOverflow: document.documentElement.scrollWidth - innerWidth,
    docH: document.documentElement.scrollHeight, overflow: overflow.slice(0, 8), broken,
    emDashes: em, enDashes: en, shadows, gradients, proLinks,
    heroImg: heroEl ? {src: heroEl.currentSrc.split('/').pop(), w: heroEl.naturalWidth, shownW: Math.round(heroEl.getBoundingClientRect().width)} : null,
    rows: [...document.querySelectorAll('#crew .crew-row')].map(b => ({text: b.innerText.replace(/\n/g, ' | '), label: b.getAttribute('aria-label') || ''})),
    footerCredit: document.querySelector('.footer-credit')?.innerText || '',
    live: document.querySelector('.footer-live')?.innerText || '',
    tryForm: document.querySelectorAll('.crew-try, #try-fo-text').length,
    questionDetails: document.querySelectorAll('.home-faq-item').length,
  };
}"""


def get(path):
    req = urllib.request.Request(BASE + path, headers={"Cache-Control": "no-cache", "User-Agent": "opsroom-design-check/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def main():
    rep = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "http": {}, "viewports": {}, "failures": []}

    def fail(where, issue):
        rep["failures"].append({"where": where, "issues": [issue]})

    def head(path):
        st, hd, body = get(path)
        return {"status": st, "type": hd.get("Content-Type"), "len": len(body), "head": body[:60].decode("latin1", "replace")}

    rep["http"]["pro_page"] = head("/api/pro-page.json")
    rep["http"]["update"] = head("/api/update.json")
    rep["http"]["old_clip"] = head("/audio/crew/cabin-madrid.mp3?fresh=1")
    rep["http"]["old_clip_bare"] = head("/audio/crew/cabin-madrid.mp3")
    for fid in EXPECTED:
        rep["http"][fid] = head(f"/audio/crew/{fid}.mp3?v=2026-12-30")
    if '"enabled": false' not in rep["http"]["pro_page"]["head"] and '"enabled":false' not in rep["http"]["pro_page"]["head"]:
        fail("http", f"/api/pro-page.json not off: {rep['http']['pro_page']}")
    if "0.25.1" not in rep["http"]["update"]["head"]:
        fail("http", f"/api/update.json changed: {rep['http']['update']}")
    if rep["http"]["old_clip"]["status"] != 404:
        fail("http", f"old clip still served: {rep['http']['old_clip']['status']}")
    for fid in EXPECTED:
        h = rep["http"][fid]
        if h["status"] != 200 or "audio/mpeg" not in (h["type"] or "") or h["len"] < 150000:
            fail("http", f"{fid}.mp3 live bad: {h}")

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=["--autoplay-policy=no-user-gesture-required"])
        for name, w, h in [("1440", 1440, 900), ("1024", 1024, 768), ("390", 390, 844)]:
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
            pg = ctx.new_page()
            console, pageerr, failed = [], [], []
            pg.on("console", lambda m: console.append({"type": m.type, "text": m.text[:400], "loc": m.location}) if m.type in ("error", "warning") else None)
            pg.on("pageerror", lambda e: pageerr.append(str(e)[:400]))
            pg.on("requestfailed", lambda r: failed.append(f"{r.method} {r.url} {r.failure}"))
            resp = pg.goto(BASE + "/", wait_until="load", timeout=60000)
            pg.wait_for_timeout(1200)
            pg.evaluate("document.documentElement.style.scrollBehavior = 'auto'")
            height = pg.evaluate("document.documentElement.scrollHeight")
            y = 0
            while y < height:
                pg.evaluate(f"window.scrollTo(0, {y})")
                pg.wait_for_timeout(140)
                y += int(h * 0.8)
                height = pg.evaluate("document.documentElement.scrollHeight")
            pg.evaluate("window.scrollTo(0, 0)")
            pg.wait_for_timeout(500)
            pg.evaluate("window.scrollTo(0, 0)")
            pg.wait_for_timeout(200)
            audit = pg.evaluate(AUDIT_JS)
            rec = {"status": resp.status, "audit": audit, "console": console, "pageErrors": pageerr,
                   "failedRequests": [f for f in failed if "ERR_ABORTED" not in f]}
            pg.screenshot(path=str(OUT / f"home-{name}-top.png"))
            pg.screenshot(path=str(OUT / f"home-{name}-full.png"), full_page=True)
            rep["viewports"][name] = rec
            errors = [c for c in console if c["type"] == "error"]
            if resp.status != 200:
                fail(name, f"status {resp.status}")
            if errors:
                fail(name, f"console errors: {[e['text'][:160] for e in errors]}")
            if pageerr:
                fail(name, f"page errors: {pageerr[:2]}")
            if rec["failedRequests"]:
                fail(name, f"failed requests: {rec['failedRequests'][:3]}")
            if audit["xOverflow"] > 1 or audit["overflow"]:
                fail(name, f"horizontal overflow {audit['xOverflow']} {audit['overflow'][:3]}")
            if audit["broken"]:
                fail(name, f"broken images {audit['broken']}")
            if len(audit["h1s"]) != 1 or audit["sectionCount"] != 4:
                fail(name, f"h1/sections {audit['h1s']} {audit['sectionCount']}")
            if audit["emDashes"] or audit["enDashes"]:
                fail(name, f"dashes em={audit['emDashes']} en={audit['enDashes']}")
            if audit["shadows"] or audit["gradients"]:
                fail(name, f"shadows/gradients {audit['shadows']}/{audit['gradients']}")
            if audit["proLinks"]:
                fail(name, f"/pro links: {audit['proLinks']}")
            if "made with <3 by exzonom" not in audit["footerCredit"]:
                fail(name, f"footer credit: {audit['footerCredit']!r}")
            if "VATSIM live" not in audit["live"]:
                fail(name, f"live status: {audit['live']!r}")
            if [r["text"].split(" | ")[0] for r in audit["rows"]] != ["Iris", "Miles", "Sana", "Rex"]:
                fail(name, f"rows {[r['text'] for r in audit['rows']]}")
            ctx.close()

        # Live audio click on desktop
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        pg = ctx.new_page()
        console, pageerr = [], []
        pg.on("console", lambda m: console.append({"type": m.type, "text": m.text[:300], "loc": m.location}) if m.type == "error" else None)
        pg.on("pageerror", lambda e: pageerr.append(str(e)[:300]))
        pg.goto(BASE + "/", wait_until="load", timeout=60000)
        pg.wait_for_timeout(800)
        row = pg.locator("#crew .crew-row").first
        row.scroll_into_view_if_needed()
        row.click()
        pg.wait_for_timeout(1800)
        st = pg.evaluate("""() => {
          const a = document.querySelector('#crew audio');
          const r = document.querySelectorAll('#crew .crew-row')[0];
          return {src: a.getAttribute('src'), current: a.currentTime, duration: a.duration, paused: a.paused,
                  cls: r.className, fill: r.querySelector('.crew-progress-fill')?.style.width || '',
                  label: r.getAttribute('aria-label') || '', live: document.querySelector('#crew .sr-only[aria-live]')?.innerText || ''};
        }""")
        row.click()
        pg.wait_for_timeout(300)
        st["pausedAfterClick"] = pg.evaluate("() => document.querySelector('#crew audio').paused")
        rep["audio_click"] = st
        if st["paused"] or st["current"] < 0.5 or "/audio/crew/iris.mp3" not in str(st["src"]) or "is-playing" not in st["cls"]:
            fail("live audio", f"iris not playing: {st}")
        if not st["pausedAfterClick"]:
            fail("live audio", "pause click failed")
        pg.locator("#crew").scroll_into_view_if_needed()
        pg.evaluate("document.querySelector('#crew').scrollIntoView({block: 'start'})")
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(OUT / "crew-1440-playing.png"))
        if console or pageerr:
            fail("live audio", f"console={console[:2]} pageerr={pageerr[:2]}")
        ctx.close()

        # /flightwatch and /pro live baseline
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        pg = ctx.new_page()
        console, pageerr = [], []
        pg.on("console", lambda m: console.append({"type": m.type, "text": m.text[:300], "loc": m.location}) if m.type in ("error", "warning") else None)
        pg.on("pageerror", lambda e: pageerr.append(str(e)[:300]))
        fw = {}
        for route in ("/flightwatch?callsign=BAW5", "/pro"):
            r = pg.goto(BASE + route, wait_until="load", timeout=60000)
            pg.wait_for_timeout(2500)
            fw[route] = {"status": r.status if r else None, "title": pg.title(), "h1": pg.locator("h1").first.inner_text() if pg.locator("h1").count() else "",
                         "textStart": (pg.locator("main").inner_text()[:260] if pg.locator("main").count() else pg.locator("body").inner_text()[:260])}
            pg.screenshot(path=str(OUT / ("flightwatch-live.png" if "flightwatch" in route else "pro-live.png")))
        fw["console"] = console
        fw["pageErrors"] = pageerr
        rep["routes"] = fw
        ctx.close()
        browser.close()

    rep["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    rep["failure_count"] = len(rep["failures"])
    (EVID / "live-check.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    brief = {
        "failure_count": rep["failure_count"], "failures": rep["failures"][:20],
        "http": {k: (v if k in ("pro_page", "update", "old_clip", "old_clip_bare") else {"status": v["status"], "type": v["type"], "len": v["len"]}) for k, v in rep["http"].items()},
        "viewports": {k: {"status": v["status"], "h1": v["audit"]["h1s"], "h2": v["audit"]["h2s"], "sections": v["audit"]["sectionCount"], "docH": v["audit"]["docH"],
                          "xOverflow": v["audit"]["xOverflow"], "shadows": v["audit"]["shadows"], "gradients": v["audit"]["gradients"], "heroImg": v["audit"]["heroImg"],
                          "rows": [r["text"] for r in v["audit"]["rows"]], "console": v["console"], "failed": v["failedRequests"]} for k, v in rep["viewports"].items()},
        "audio_click": rep["audio_click"], "routes": rep["routes"],
    }
    print(json.dumps(brief, indent=2))
    return 1 if rep["failure_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
