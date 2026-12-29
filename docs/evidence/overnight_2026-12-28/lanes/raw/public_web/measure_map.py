"""Measure home page first-paint transfer and the deferred map load (local dist).

Usage: python measure_map.py [base_url]   (default http://127.0.0.1:4173)
Run from opsroom-website/dist with `python -m http.server 4173 --bind 127.0.0.1`.
"""
import json
import sys
import time

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:4173"


def measure(page, url):
    reqs = []
    page.on("response", lambda r: reqs.append(r))
    page.goto(url, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(800)
    return reqs


with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    ctx = b.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page()
    console_errors = []
    page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: console_errors.append(str(e)))
    responses = []

    def on_response(r):
        responses.append(r)

    page.on("response", on_response)
    page.goto(BASE + "/", wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(1000)
    initial = []
    for r in responses:
        try:
            body = r.body()
            size = len(body)
        except Exception:
            size = 0
        initial.append({"url": r.url.replace(BASE, ""), "status": r.status, "bytes": size, "ct": r.headers.get("content-type", "")})
    maplibre_initial = [x for x in initial if "maplibre" in x["url"] or "CommunityMap" in x["url"]]
    holder_box_before = page.locator(".home-map-holder").bounding_box()
    panel_text_before = page.locator(".home-map-holder").inner_text()[:80]
    summarize = {
        "initial_requests": len(initial),
        "initial_bytes_total": sum(x["bytes"] for x in initial),
        "initial_js_bytes": sum(x["bytes"] for x in initial if "javascript" in x["ct"]),
        "maplibre_or_map_chunk_initial": maplibre_initial,
        "map_holder_box_before_scroll": holder_box_before,
        "map_holder_text_before_scroll": panel_text_before,
    }
    # Scroll the map section into view and wait for the lazy chunk + map init.
    page.locator(".home-map-holder").scroll_into_view_if_needed()
    try:
        page.wait_for_selector(".home-map-holder canvas.maplibregl-canvas", timeout=20000)
        map_canvas = True
    except Exception:
        map_canvas = False
    page.wait_for_timeout(1500)
    after = []
    for r in responses:
        try:
            size = len(r.body())
        except Exception:
            size = 0
        after.append({"url": r.url.replace(BASE, ""), "status": r.status, "bytes": size, "ct": r.headers.get("content-type", "")})
    map_chunks_after = [x for x in after if "maplibre" in x["url"] or "CommunityMap" in x["url"]]
    holder_box_after = page.locator(".home-map-holder").bounding_box()
    summarize.update({
        "map_canvas_after_scroll": map_canvas,
        "maplibre_or_map_chunk_after_scroll": map_chunks_after,
        "map_holder_box_after_scroll": holder_box_after,
        "console_errors": console_errors,
        "page_horizontal_overflow": page.evaluate("document.documentElement.scrollWidth > document.documentElement.clientWidth"),
    })
    page.screenshot(path="map_after_scroll.png")
    page.evaluate("window.scrollTo(0, 0)")
    page.wait_for_timeout(300)
    page.screenshot(path="home_top_initial.png")
    b.close()

print(json.dumps(summarize, indent=1))
