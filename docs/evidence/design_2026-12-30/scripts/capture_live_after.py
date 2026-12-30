#!/usr/bin/env python3
"""Capture and check the deployed opsroom.live home after the FO sample line fix.

Live checks: all four intro rows play only <id>-intro.mp3 and reset at the natural
end; all four <id>-sample.mp3 files at ?v=2026-12-30d return 200 and play to the
natural end; 0 new console errors (the one pre-existing Cloudflare CSP error is
recorded separately), 0 overflow, no old sample wording on the page. Screenshots
to after/live/ and live-check.json.
"""
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

EVID = Path(__file__).resolve().parents[1]
OUT = EVID / "after" / "live"
OUT.mkdir(parents=True, exist_ok=True)
BASE = "https://opsroom.live"
VERSION = "2026-12-30b"  # intro cache key (intros unchanged)
SAMPLE_VERSION = "2026-12-30d"  # sample cache key (contact departure line)
SAMPLE_SECONDS = {"iris": 3.36, "miles": 3.60, "sana": 3.46, "rex": 3.77}
SAMPLE_BYTES = {"iris": 40764, "miles": 43645, "sana": 41916, "rex": 45659}

# fid, name, intro seconds, displayed total, intro min bytes, sample min bytes
EXPECTED = [
    ("iris", "Iris", 13.87, "0:14", 140000, 45000),
    ("miles", "Miles", 11.04, "0:11", 110000, 55000),
    ("sana", "Sana", 12.91, "0:13", 130000, 60000),
    ("rex", "Rex", 13.13, "0:13", 130000, 55000),
]

AUDIT_JS = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(), s = getComputedStyle(e); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  const txt = document.body.innerText || '';
  const attrs = [...document.querySelectorAll('[alt],[aria-label],[title],[placeholder]')].map(e => [e.getAttribute('alt'), e.getAttribute('aria-label'), e.getAttribute('title'), e.getAttribute('placeholder')].filter(Boolean).join(' ')).join(' ');
  const em = (txt.match(/\u2014/g) || []).length + (attrs.match(/\u2014/g) || []).length;
  const en = (txt.match(/\u2013/g) || []).length + (attrs.match(/\u2013/g) || []).length;
  const bad = ((txt + ' ' + attrs).match(/seventy|knots/gi) || []).length;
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
    emDashes: em, enDashes: en, badWords: bad, shadows, gradients, proLinks,
    heroImg: heroEl ? {src: heroEl.currentSrc.split('/').pop(), w: heroEl.naturalWidth, shownW: Math.round(heroEl.getBoundingClientRect().width)} : null,
    rows: [...document.querySelectorAll('#crew .crew-row')].map(b => ({text: b.innerText.replace(/\n/g, ' | '), label: b.getAttribute('aria-label') || ''})),
    footerCredit: document.querySelector('.footer-credit')?.innerText || '',
    live: document.querySelector('.footer-live')?.innerText || '',
    tryForm: document.querySelectorAll('.crew-try, #try-fo-text').length,
  };
}"""

STATE_JS = r"""(i) => {
  const a = document.querySelector('#crew audio');
  const r = document.querySelectorAll('#crew .crew-row')[i];
  return {src: a.getAttribute('src'), current: a.currentTime, duration: a.duration, paused: a.paused, ended: a.ended,
          cls: r.className, fill: r.querySelector('.crew-progress-fill')?.style.width || '',
          time: r.querySelector('.crew-time')?.innerText || '', label: r.getAttribute('aria-label') || '',
          live: document.querySelector('#crew .sr-only[aria-live]')?.innerText || ''};
}"""

FINISHED_JS = r"""(i) => {
  const r = document.querySelectorAll('#crew .crew-row')[i];
  const live = document.querySelector('#crew .sr-only[aria-live]')?.innerText || '';
  return !r.classList.contains('is-active') && live === 'Finished.';
}"""

PLAY_JS = r"""async (url) => new Promise((resolve) => {
  const a = new Audio();
  const out = {};
  let done = false;
  const finish = (extra) => { if (done) return; done = true; Object.assign(out, extra); resolve(out); };
  a.addEventListener('ended', () => finish({ended: true, duration: a.duration, currentTime: a.currentTime, paused: a.paused}));
  a.addEventListener('error', () => finish({error: (a.error && a.error.code) || 'error', duration: a.duration || 0}));
  setTimeout(() => finish({timeout: true, duration: a.duration || 0, currentTime: a.currentTime || 0, paused: a.paused}), 12000);
  a.src = url;
  a.play().catch((e) => finish({playError: String(e), duration: a.duration || 0}));
})"""


def is_known_csp(entry):
    """Pre-existing Cloudflare edge-injected inline script blocked by the host CSP."""
    text = entry.get("text", "") if isinstance(entry, dict) else str(entry)
    return "Content Security Policy directive 'script-src 'self''" in text and "inline script" in text.lower()


def get(path):
    req = urllib.request.Request(BASE + path, headers={"Cache-Control": "no-cache", "User-Agent": "opsroom-design-check/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def main():
    rep = {"started": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "http": {}, "viewports": {}, "audio_rows": {}, "sample_playback": {}, "failures": []}

    def fail(where, issue):
        rep["failures"].append({"where": where, "issues": [issue]})

    def head(path):
        st, hd, body = get(path)
        return {"status": st, "type": hd.get("Content-Type"), "len": len(body), "cache": hd.get("cf-cache-status"),
                "head": body[:60].decode("latin1", "replace")}

    rep["http"]["pro_page"] = head("/api/pro-page.json")
    rep["http"]["update"] = head("/api/update.json")
    rep["http"]["old_cabin_fresh"] = head("/audio/crew/cabin-madrid.mp3?fresh=1")
    rep["http"]["old_cabin_bare"] = head("/audio/crew/cabin-madrid.mp3")
    rep["http"]["old_combined_iris_fresh"] = head("/audio/crew/iris.mp3?fresh=1")
    rep["http"]["old_combined_iris_bare"] = head("/audio/crew/iris.mp3")

    expected_bytes = {}
    for fid, _nm, _secs, _t, intro_min, sample_min in EXPECTED:
        for kind, minimum in (("intro", intro_min), ("sample", sample_min)):
            key = f"{fid}-{kind}.mp3"
            ver = VERSION if kind == "intro" else SAMPLE_VERSION
            h = head(f"/audio/crew/{key}?v={ver}")
            rep["http"][key] = h
            expected_bytes[key] = minimum
            ok_len = (h["len"] == SAMPLE_BYTES[fid]) if kind == "sample" else (h["len"] >= minimum)
            if h["status"] != 200 or "audio/mpeg" not in (h["type"] or "") or not ok_len:
                fail("http", f"{key} live bad: {h} (want {SAMPLE_BYTES[fid]} bytes for sample)")
        rep["http"][f"old_{fid}_sample_vb"] = head(f"/audio/crew/{fid}-sample.mp3?v={VERSION}")
        rep["http"][f"old_{fid}_sample_vc"] = head(f"/audio/crew/{fid}-sample.mp3?v=2026-12-30c")
        old = head(f"/audio/crew/{fid}.mp3?fresh=1")
        rep["http"][f"old_{fid}_fresh"] = old
        if old["status"] != 404:
            fail("http", f"old combined {fid}.mp3 still on origin: {old}")

    if '"enabled": false' not in rep["http"]["pro_page"]["head"] and '"enabled":false' not in rep["http"]["pro_page"]["head"]:
        fail("http", f"/api/pro-page.json not off: {rep['http']['pro_page']}")
    if "0.25.1" not in rep["http"]["update"]["head"]:
        fail("http", f"/api/update.json changed: {rep['http']['update']}")
    if rep["http"]["old_cabin_fresh"]["status"] != 404:
        fail("http", f"old cabin clip still on origin: {rep['http']['old_cabin_fresh']['status']}")

    known_csp = []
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
            new_errors = [c for c in errors if not is_known_csp(c)]
            known = [c for c in errors if is_known_csp(c)]
            known_csp.extend(known)
            rec["newConsoleErrors"] = new_errors
            rec["knownCspErrors"] = len(known)
            if resp.status != 200:
                fail(name, f"status {resp.status}")
            if new_errors:
                fail(name, f"new console errors: {[e['text'][:160] for e in new_errors]}")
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
            if audit["badWords"]:
                fail(name, f"old sample wording on page: {audit['badWords']}")
            if audit["shadows"] or audit["gradients"]:
                fail(name, f"shadows/gradients {audit['shadows']}/{audit['gradients']}")
            if audit["proLinks"]:
                fail(name, f"/pro links: {audit['proLinks']}")
            if "made with <3 by exzonom" not in audit["footerCredit"]:
                fail(name, f"footer credit: {audit['footerCredit']!r}")
            if "VATSIM live" not in audit["live"]:
                fail(name, f"live status: {audit['live']!r}")
            if [r["text"].split(" | ")[0] for r in audit["rows"]] != [e[1] for e in EXPECTED]:
                fail(name, f"rows {[r['text'] for r in audit['rows']]}")
            for row, (fid, nm, _secs, tlabel, _imin, _smin) in zip(audit["rows"], EXPECTED):
                if nm not in row["text"] or f"| {tlabel} |" not in row["text"]:
                    fail(name, f"row {fid} time wrong: {row['text']!r} expected {tlabel}")
            ctx.close()

        # Live audio: all four rows play only the intro and reset at the natural end
        ctx = browser.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
        pg = ctx.new_page()
        console, pageerr, reqs = [], [], []
        pg.on("console", lambda m: console.append({"type": m.type, "text": m.text[:400], "loc": m.location}) if m.type == "error" else None)
        pg.on("pageerror", lambda e: pageerr.append(str(e)[:300]))
        pg.on("request", lambda r: reqs.append(r.url))
        pg.goto(BASE + "/", wait_until="load", timeout=60000)
        pg.wait_for_timeout(800)
        rows = pg.locator("#crew .crew-row")
        for i, (fid, nm, secs, tlabel, _imin, _smin) in enumerate(EXPECTED):
            row = rows.nth(i)
            row.scroll_into_view_if_needed()
            row.click()
            pg.wait_for_timeout(1000)
            start = pg.evaluate(STATE_JS, i)
            rec = {"start": start}
            if f"/audio/crew/{fid}-intro.mp3" not in (start["src"] or ""):
                fail("live audio", f"{fid}: wrong src {start['src']}")
            if f"v={VERSION}" not in (start["src"] or ""):
                fail("live audio", f"{fid}: missing cache version in {start['src']}")
            if start["paused"] or start["current"] < 0.2:
                fail("live audio", f"{fid}: not playing {start}")
            if "is-playing" not in start["cls"] or not start["label"].startswith("Pause "):
                fail("live audio", f"{fid}: state/label {start['cls']} {start['label']}")
            if not (start["duration"] and abs(start["duration"] - secs) <= 0.35):
                fail("live audio", f"{fid}: duration {start['duration']} expected about {secs}")
            if not start["time"].startswith("0:0") or not start["time"].endswith(f"/ {tlabel}"):
                fail("live audio", f"{fid}: time text {start['time']!r} expected / {tlabel}")
            if not start["fill"] or start["fill"] == "0%":
                fail("live audio", f"{fid}: progress not moving {start['fill']}")
            try:
                pg.wait_for_function(FINISHED_JS, arg=i, timeout=int((secs + 9) * 1000))
            except Exception as exc:  # noqa: BLE001
                fail("live audio", f"{fid}: end wait failed: {str(exc)[:110]}")
            pg.wait_for_timeout(400)
            end = pg.evaluate(STATE_JS, i)
            rec["end"] = end
            if (not end["paused"] or not end["ended"] or "is-active" in (end["cls"] or "")
                    or "is-playing" in (end["cls"] or "") or end["time"] != tlabel
                    or end["live"] != "Finished." or not end["label"].startswith(f"Play {nm}")
                    or end["fill"] not in ("0%", "")):
                fail("live audio", f"{fid}: end state wrong: {end}")
            rep["audio_rows"][fid] = rec

        mp3 = sorted(set(u.split("?")[0].rsplit("/", 1)[-1] for u in reqs if "/audio/crew/" in u))
        rep["live_mp3_requests"] = mp3
        want = sorted(f"{e[0]}-intro.mp3" for e in EXPECTED)
        if mp3 != want:
            fail("live audio", f"audio requests {mp3} expected only intros {want}")

        # Live sample clips (app / in-flight line): each returns 200 and plays to its natural end
        sample_resp = []

        def on_sample_resp(r):
            if "-sample.mp3" in r.url:
                sample_resp.append({"url": r.url, "status": r.status, "type": r.headers.get("content-type", "")})

        pg.on("response", on_sample_resp)
        for fid, _nm, _secs, _t, _imin, _smin in EXPECTED:
            url = f"{BASE}/audio/crew/{fid}-sample.mp3?v={SAMPLE_VERSION}"
            res = pg.evaluate(PLAY_JS, url)
            res["expected_seconds"] = SAMPLE_SECONDS[fid]
            rep["sample_playback"][fid] = res
            if res.get("error") or res.get("playError") or res.get("timeout") or not res.get("ended"):
                fail("live sample", f"{fid}: did not play to end: {res}")
            else:
                if not (3.0 <= res["duration"] <= 6.1) or abs(res["duration"] - SAMPLE_SECONDS[fid]) > 0.25:
                    fail("live sample", f"{fid}: duration {res['duration']} not near {SAMPLE_SECONDS[fid]}")
                if abs(res.get("currentTime", 0) - res["duration"]) > 0.2:
                    fail("live sample", f"{fid}: did not reach end: {res}")
        pg.remove_listener("response", on_sample_resp)
        rep["live_sample_requests"] = sorted(r["url"] for r in sample_resp)
        got = sorted(u.split("?")[0].rsplit("/", 1)[-1] for u in rep["live_sample_requests"])
        want_samples = sorted(f"{e[0]}-sample.mp3" for e in EXPECTED)
        if got != want_samples:
            fail("live sample", f"sample requests {got} expected {want_samples}")
        # Media range requests answer 206 Partial Content with audio/mpeg; both 200 and 206 are good.
        if any(r["status"] not in (200, 206) or "audio/mpeg" not in r["type"] for r in sample_resp):
            fail("live sample", f"sample response not 200/206 audio/mpeg: {sample_resp}")

        # screenshot with Iris playing, then pause
        rows.nth(0).scroll_into_view_if_needed()
        rows.nth(0).click()
        pg.wait_for_timeout(1500)
        playing = pg.evaluate(STATE_JS, 0)
        rep["audio_click"] = playing
        if playing["paused"] or playing["current"] < 0.5 or "/audio/crew/iris-intro.mp3" not in str(playing["src"]):
            fail("live audio", f"iris replay not playing: {playing}")
        pg.locator("#crew").scroll_into_view_if_needed()
        pg.evaluate("document.querySelector('#crew').scrollIntoView({block: 'start'})")
        pg.wait_for_timeout(300)
        pg.screenshot(path=str(OUT / "crew-1440-playing.png"))
        rows.nth(0).click()
        pg.wait_for_timeout(300)
        rep["audio_click"]["pausedAfterClick"] = pg.evaluate("() => document.querySelector('#crew audio').paused")
        if not rep["audio_click"]["pausedAfterClick"]:
            fail("live audio", "pause click failed")

        errors = [c for c in console if c["type"] == "error"]
        new_errors = [c for c in errors if not is_known_csp(c)]
        known_csp.extend([c for c in errors if is_known_csp(c)])
        if new_errors or pageerr:
            fail("live audio", f"new console={new_errors[:2]} pageerr={pageerr[:2]}")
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
        errs = [c for c in console if c["type"] == "error"]
        new_e = [c for c in errs if not is_known_csp(c)]
        known_csp.extend([c for c in errs if is_known_csp(c)])
        fw["newConsoleErrors"] = new_e
        fw["knownCspErrors"] = len(errs) - len(new_e)
        fw["pageErrors"] = pageerr
        rep["routes"] = fw
        ctx.close()
        browser.close()

    rep["known_csp_error_count"] = len(known_csp)
    rep["finished"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    rep["failure_count"] = len(rep["failures"])
    (EVID / "live-check.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    brief = {
        "failure_count": rep["failure_count"], "failures": rep["failures"][:20],
        "http": {k: {kk: v[kk] for kk in ("status", "type", "len", "cache")} for k, v in rep["http"].items() if k not in ("pro_page", "update")},
        "pro_page": rep["http"]["pro_page"]["head"].strip(), "update": rep["http"]["update"]["head"][:80],
        "viewports": {k: {"status": v["status"], "sections": v["audit"]["sectionCount"], "docH": v["audit"]["docH"],
                          "xOverflow": v["audit"]["xOverflow"], "shadows": v["audit"]["shadows"], "gradients": v["audit"]["gradients"],
                          "rows": [r["text"] for r in v["audit"]["rows"]], "newConsoleErrors": v["newConsoleErrors"],
                          "knownCspErrors": v["knownCspErrors"], "failed": v["failedRequests"]} for k, v in rep["viewports"].items()},
        "audio_rows": {fid: {"src": v["start"]["src"], "duration": round(v["start"]["duration"], 2), "time": v["start"]["time"],
                             "end_time": v["end"]["time"], "end_live": v["end"]["live"], "end_cls": v["end"]["cls"],
                             "end_fill": v["end"]["fill"], "end_paused": v["end"]["paused"], "end_ended": v["end"]["ended"]}
                       for fid, v in rep["audio_rows"].items()},
        "live_mp3_requests": rep["live_mp3_requests"],
        "sample_playback": {fid: {k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()} for fid, r in rep["sample_playback"].items()},
        "live_sample_requests": rep.get("live_sample_requests"),
        "audio_click": rep["audio_click"],
        "known_csp_error_count": rep["known_csp_error_count"],
        "routes": rep["routes"],
    }
    print(json.dumps(brief, indent=2))
    return 1 if rep["failure_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
