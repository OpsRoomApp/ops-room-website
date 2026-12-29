"""Live retest for QA round 2 public-web fixes.

Run after the lead deploys:  python retest.py
Uses a browser User-Agent because Cloudflare answers 403 (error 1010) to
Python-urllib. Playwright uses the installed Chrome.
"""
import json
import urllib.error
import urllib.request

from playwright.sync_api import sync_playwright

SITE = "https://opsroom.live"
ADMIN = "https://admin.opsroom.live"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) opsroom-qa/2.0"
OUT = {}
FAILS = []


def req(url, method="GET", follow=True, headers=None):
    r = urllib.request.Request(url, method=method, headers={"User-Agent": UA, **(headers or {})})

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None

    opener = urllib.request.build_opener() if follow else urllib.request.build_opener(NoRedirect)
    try:
        with opener.open(r, timeout=25) as resp:
            return resp.status, dict(resp.headers), resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read().decode("utf-8", "replace")


def check(name, cond, detail=""):
    OUT[name] = {"ok": bool(cond), "detail": detail}
    if not cond:
        FAILS.append(f"{name}: {detail}")


# 1. HSTS on both hosts over https
for name, base in (("site", SITE), ("admin", ADMIN)):
    s, h, _ = req(base + "/")
    hsts = h.get("Strict-Transport-Security", "")
    check(f"hsts_{name}_home", s == 200 and "max-age=31536000" in hsts and "includeSubDomains" in hsts, f"{s} {hsts!r}")
    s2, h2, _ = req(base.replace("https://", "http://") + "/", follow=False)
    check(f"http_{name}_redirects", s2 in (301, 302) and h2.get("Location", "").startswith("https://"), f"{s2} {h2.get('Location')}")

# 2. Real 404 for unknown routes, 200 for every real route
KNOWN = ["/", "/features", "/flight", "/airline-packs", "/screenshots", "/demo", "/getting-started",
         "/documentation", "/download", "/changelog", "/support", "/contact", "/discord", "/faq",
         "/privacy", "/appeal", "/leaderboard", "/efb-apps", "/press", "/pro", "/pro/thanks"]
bad_known = []
for path in KNOWN:
    s, _, _ = req(SITE + path)
    if s != 200:
        bad_known.append((path, s))
check("known_routes_200", not bad_known, str(bad_known))

for path in ("/this-page-does-not-exist-qa", "/features/nope", "/profile-placeholder"):
    s, h, body = req(SITE + path)
    is_html = "text/html" in h.get("Content-Type", "")
    has_app = "<div id=\"root\">" in body or "OPS ROOM" in body
    check(f"unknown_404{path}", s == 404 and is_html and has_app, f"{s} {h.get('Content-Type')} app={has_app}")

# dynamic routes stay 200
for path in ("/transcripts/abc", "/transcripts/999999999", "/pro/thanks", "/f/none"):
    s, _, _ = req(SITE + path)
    check(f"dynamic_200{path}", s == 200, str(s))

# /pro is still off and version is unchanged
s, _, body = req(SITE + "/api/pro-page.json")
check("pro_page_off", s == 200 and json.loads(body).get("enabled") is False, body[:80])
s, _, body = req(SITE + "/api/update.json")
manifest = json.loads(body)
check("manifest_version_0251", manifest.get("version") == "0.25.1", str(manifest.get("version")))

# 3. /update.json redirects to the single manifest, stale file gone
s, h, body = req(SITE + "/update.json", follow=False)
loc = h.get("Location", "")
check("update_json_redirect", s in (301, 302) and loc.endswith("/api/update.json"), f"{s} {loc}")
s, _, body = req(SITE + "/update.json")
check("update_json_body_0251", s == 200 and json.loads(body).get("version") == "0.25.1", f"{s} {body[:60]}")
s, h, body = req(SITE + "/update.json?direct=0", follow=False)
check("update_json_no_stale_0250", "0.25.0" not in body, body[:60])

# 4. transcripts bad id: 404 JSON, not 422, and no 422 on any bad form
for bad in ("abc", "12x", "-1"):
    s, h, body = req(SITE + f"/api/v1/transcripts/view/{bad}")
    ok_json = "application/json" in h.get("Content-Type", "")
    check(f"transcript_bad_{bad}", s == 404 and ok_json and json.loads(body).get("expired") is True, f"{s} {body[:80]}")

# 6. transcript page with bad id: no 422 request in the browser
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    seen = []
    page.on("response", lambda r: seen.append((r.url, r.status)))
    errs = []
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(SITE + "/transcripts/not-a-number", wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(700)
    api_hits = [x for x in seen if "/api/v1/transcripts/" in x[0]]
    h1 = page.locator("h1").first.inner_text()
    check("transcript_page_bad_no_api_call", len(api_hits) == 0, str(api_hits))
    check("transcript_page_bad_no_console_error", len(errs) == 0, str(errs))
    check("transcript_page_bad_state", "expired" in h1.lower() or "unavailable" in h1.lower(), h1)

    # 5. Home: maplibre not at first paint, loads on scroll, no console errors, no overflow
    reqs = []
    page.on("response", lambda r: reqs.append(r))
    serrs = []
    page2 = ctx.new_page()
    page2.on("console", lambda m: serrs.append(m.text) if m.type == "error" else None)
    page2.on("pageerror", lambda e: serrs.append(str(e)))
    resp2 = []
    page2.on("response", lambda r: resp2.append(r))
    page2.goto(SITE + "/", wait_until="networkidle", timeout=60000)
    page2.wait_for_timeout(1200)
    initial_map = [r.url for r in resp2 if "maplibre" in r.url or "CommunityMap" in r.url]
    box_before = page2.locator(".home-map-holder").bounding_box()
    js_initial = 0
    for r in resp2:
        if "javascript" in r.headers.get("content-type", ""):
            try:
                js_initial += len(r.body())
            except Exception:
                pass
    check("home_no_maplibre_first_paint", len(initial_map) == 0, str(initial_map))
    page2.locator(".home-map-holder").scroll_into_view_if_needed()
    try:
        page2.wait_for_selector(".home-map-holder canvas.maplibregl-canvas", timeout=25000)
        canvas = True
    except Exception:
        canvas = False
    page2.wait_for_timeout(800)
    after_urls = [r.url for r in resp2 if "maplibre" in r.url or "CommunityMap" in r.url]
    box_after = page2.locator(".home-map-holder").bounding_box()
    check("home_map_loads_on_scroll", canvas and any("maplibre" in u for u in after_urls), f"canvas={canvas} {after_urls}")
    check("home_map_no_layout_shift", box_before and box_after and abs(box_before["height"] - box_after["height"]) < 2,
          f"{box_before} -> {box_after}")
    check("home_no_console_errors", len(serrs) == 0, str(serrs))
    check("home_no_overflow", not page2.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"), "")
    page2.evaluate("window.scrollTo(0, 0)")
    page2.wait_for_timeout(400)
    page2.screenshot(path="live_home_top.png")
    page2.locator(".home-map-holder").scroll_into_view_if_needed()
    page2.wait_for_timeout(1500)
    page2.screenshot(path="live_home_map.png")
    OUT["home_js_first_paint_bytes"] = js_initial
    # desktop known pages still render without console errors
    page_errs = {}
    for path in ("/", "/features", "/download", "/discord", "/faq", "/changelog"):
        pe = []
        page3 = ctx.new_page()
        page3.on("console", lambda m, pe=pe: pe.append(m.text) if m.type == "error" else None)
        page3.on("pageerror", lambda e, pe=pe: pe.append(str(e)))
        page3.goto(SITE + path, wait_until="networkidle", timeout=60000)
        page3.wait_for_timeout(500)
        page_errs[path] = pe
        page3.close()
    check("pages_no_console_errors", all(not v for v in page_errs.values()), json.dumps(page_errs))
    b.close()

print(json.dumps({"fails": FAILS, "results": OUT}, indent=1))
print("RESULT:", "ALL PASS" if not FAILS else f"{len(FAILS)} FAIL")
