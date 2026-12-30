#!/usr/bin/env python3
"""Capture real OPS ROOM 0.99.0 app screens at 100% and 150% from the installed build.

Starts the installed OpsRoom.Launcher.exe in tray mode against a throw-away profile on a
private port, drives the local web UI in Playwright with the app-window class, writes raw
PNGs, web-ready PNGs and WebP, and stops only the processes it started.
The user's real profile and other running OPS ROOM instances are not touched.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
INSTALL = Path(r"C:\Users\badgu\AppData\Local\Programs\OPS ROOM")
LAUNCHER = INSTALL / "OpsRoom.Launcher.exe"
EXE = INSTALL / "OpsRoom.exe"
PORT = 19062
BASE = f"http://127.0.0.1:{PORT}"
TMP = Path(tempfile.gettempdir()) / f"opsroom_website_shots_{PORT}"
RAW100 = HERE / "raw-100"
RAW150 = HERE / "raw-150"
FINAL = HERE / "final"
FINAL150 = HERE / "final-150"
WEBP = HERE / "webp"
WEBP150 = HERE / "webp-150"

INIT = (
    "window.__OPSROOM_APP_WINDOW__ = true; (function(){ function m(){ if(!document.documentElement) return false; "
    "document.documentElement.classList.add('opsroom-app-window'); return true;} if(m()) return; "
    "var mo=new MutationObserver(function(){ if(m()) mo.disconnect(); }); mo.observe(document,{childList:true}); })();"
)
NOANIM = "*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important;}"

PLAN = {
    "ok": True, "plan_id": "web-099-shots", "callsign": "DLH7AM",
    "general": {"icao_airline": "DLH"},
    "origin": {"icao": "EDDF", "name": "Frankfurt/Main"},
    "destination": {"icao": "EDDM", "name": "Munich"},
    "alternate": {"icao": "EDDS"},
    "aircraft": {"icao": "A320", "registration": "D-AIHM"},
    "cruise_altitude_ft": 23000, "ete_seconds": 3000, "distance_nm": 164, "cost_index": 21,
    "times": {"scheduled_out": "2026-12-30T09:10:00Z"},
}
TEL = {
    "ok": True, "source": "file", "lat": 50.05, "lon": 8.5761,
    "altitude_ft": 360, "indicated_altitude_ft": 223, "agl_ft": 9, "radio_altitude_ft": 9,
    "indicated_speed_kts": 0, "ground_speed_kts": 0, "vertical_speed_fpm": 0,
    "heading_deg": 39, "track_deg": 122, "on_ground": True,
    "fuel_total_lb": 6614, "fuel_flow_pph": 0,
    "aircraft": {"title": "Fenix A320", "model": "A320", "type": "A320", "icao": "A320", "registration": "D-AIHM"},
    "aircraft_adapter": {"supported": True, "key": "fenix", "label": "FENIX"},
    "autopilot": {"ap1": False, "modes": [], "selected_altitude_ft": None, "selected_heading_deg": None,
                  "selected_speed_kts": None, "selected_vertical_speed_fpm": None,
                  "control_support": {"label": "READ ONLY TARGETS"}},
    "systems": {"doors": []},
}
SEED_SETTINGS = {
    "launcher": {"mode": "tray", "setup_done": True, "start_with_sim": False},
    "cockpit": {"floating_windows": False},
}

STOP = threading.Event()
TEL_PATH = TMP / "telemetry.json"
MANIFEST = {"started_utc": datetime.now(timezone.utc).isoformat(), "launcher": str(LAUNCHER), "port": PORT,
            "captures": [], "errors": [], "view_backend": {}}


def port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.25)
        return s.connect_ex(("127.0.0.1", port)) == 0


def http_json(path: str):
    with urllib.request.urlopen(BASE + path, timeout=4) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def healthy() -> bool:
    try:
        return bool(http_json("/api/health").get("ok"))
    except Exception:
        return False


def write_tel():
    tmp = TEL_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(TEL), encoding="utf-8")
    for _ in range(4):
        try:
            os.replace(tmp, TEL_PATH)
            return
        except OSError:
            time.sleep(0.05)


def keepalive():
    while not STOP.wait(0.8):
        try:
            write_tel()
        except Exception:
            pass


def dismiss(page):
    try:
        page.evaluate("""() => {
          try { if (typeof onbHide === 'function') onbHide(); } catch (e) {}
          for (const id of ['proIntroOverlay','onboardingOverlay','tourPrompt','opsTour','firstRunOverlay']) {
            const el = document.getElementById(id);
            if (el) { try { el.hidden = true; el.style.display = 'none'; } catch (e) {} }
          }
          for (const id of ['proIntroClose','proIntroDismiss','tourSkip','opsTourSkip']) {
            const b = document.getElementById(id);
            if (b) { const r = b.getBoundingClientRect(); if (r.width > 0 && r.height > 0) { try { b.click(); } catch (e) {} } }
          }
        }""")
    except Exception:
        pass


def shot(page, tag, name, raw_dir: Path, note=""):
    page.wait_for_timeout(260)
    dismiss(page)
    page.wait_for_timeout(140)
    path = raw_dir / f"{name}-{tag}.png"
    page.screenshot(path=str(path), timeout=15000)
    info = page.evaluate("""() => {
      const active = document.querySelector('.page.active');
      const txt = (document.body.innerText || '').replace(/\\s+/g, ' ').trim();
      const h1 = document.querySelector('h1');
      return {title: document.title, url: location.pathname + location.hash,
              activePage: active ? active.id : '', h1: h1 ? (h1.innerText || '').trim() : '',
              text: txt.slice(0, 180), locked: (txt.match(/\\bLOCKED\\b/g) || []).length,
              proBadges: (txt.match(/\\bPRO\\b/g) || []).length,
              emDashes: (txt.match(/\\u2014/g) || []).length,
              errorToast: txt.includes('OPS ROOM is not responding') || txt.includes('Failed to fetch'),
              fatal: txt.includes('CAREER UNAVAILABLE') || txt.includes('Flight records unavailable'),
              docW: document.documentElement.scrollWidth, innerW: innerWidth,
              docH: document.documentElement.scrollHeight, innerH: innerHeight};
    }""")
    with Image.open(path) as im:
        size = im.size
    entry = {"tag": tag, "name": name, "raw": str(path.relative_to(HERE)).replace("\\", "/"),
             "viewport": {"w": info["innerW"], "h": info["innerH"]}, "pixel_size": list(size),
             "url": info["url"], "active_page": info["activePage"], "title": info["title"],
             "h1": info["h1"], "text_sample": info["text"], "locked_markers": info["locked"],
             "pro_markers": info["proBadges"], "em_dashes": info["emDashes"],
             "error_toast": bool(info["errorToast"] or info["fatal"]),
             "doc_w": info["docW"], "note": note}
    MANIFEST["captures"] = [c for c in MANIFEST["captures"] if not (c["tag"] == tag and c["name"] == name)]
    MANIFEST["captures"].append(entry)
    print(tag, name, size, "active", info["activePage"], "toast", entry["error_toast"], "locked", info["locked"], "pro", info["proBadges"], flush=True)
    return entry


def scroll_text(page, needles, amount=0):
    return page.evaluate("""([needles, amount]) => {
      const roots = [document.querySelector('.workspace'), document.querySelector('main'), document.scrollingElement, document.body];
      for (const needle of needles) {
        const all = [...document.querySelectorAll('body *')];
        const el = all.find(e => (e.innerText || '').trim().toUpperCase().includes(needle.toUpperCase()) && e.children.length <= 4 && e.getBoundingClientRect().height > 0);
        if (el) {
          el.scrollIntoView({block: 'start', behavior: 'instant'});
          if (amount) { for (const r of roots) { if (r && r.scrollHeight > r.clientHeight) { r.scrollTop += amount; break; } } }
          return needle + ': ' + (el.innerText || '').slice(0, 60);
        }
      }
      // fall back to scrolling the main workspace to the bottom
      const w = document.querySelector('.workspace') || document.scrollingElement;
      if (w) { w.scrollTop = w.scrollHeight; return 'bottom'; }
      return '';
    }""", [needles, amount])


def set_plan(page):
    try:
        page.evaluate("""(p) => {
          try { flightPlan = p; } catch (e) {}
          if (typeof renderActiveFlight === 'function') { try { renderActiveFlight(p); } catch (e) {} }
          if (typeof renderBriefing === 'function') { try { renderBriefing(p); } catch (e) {} }
        }""", PLAN)
    except Exception:
        pass


def capture_view(browser, tag, width, height, dsf, raw_dir, backend):
    if not healthy():
        raise RuntimeError(f"backend unhealthy before {tag}")
    MANIFEST["view_backend"][tag] = backend
    ctx = browser.new_context(viewport={"width": width, "height": height}, device_scale_factor=dsf)
    ctx.add_init_script(INIT)
    ctx.set_default_timeout(18000)
    page = ctx.new_page()
    errs = []
    page.on("console", lambda m: errs.append({"type": m.type, "text": m.text[:200]}) if m.type == "error" else None)
    page.on("pageerror", lambda e: errs.append({"type": "pageerror", "text": str(e)[:200]}))

    def home():
        if not healthy():
            raise RuntimeError("backend unhealthy")
        page.goto(BASE + "/", wait_until="load", timeout=20000)
        page.wait_for_timeout(900)
        dismiss(page)
        page.add_style_tag(content=NOANIM)
        page.wait_for_timeout(120)
        set_plan(page)

    home()
    show = lambda pid: page.evaluate("(id) => { if (typeof showPage === 'function') showPage(id); }", pid)

    # 1. Status Board (wait for the file plan/telemetry poll to land)
    show("status")
    page.wait_for_timeout(3200)
    set_plan(page)
    page.wait_for_timeout(800)
    shot(page, tag, "status-board", raw_dir, "Status Board with sample SimBrief DLH7AM EDDF-EDDM Lufthansa A320 and EDDF telemetry.")

    # 2. Crew (Pro preview in free tier)
    page.goto(BASE + "/first-officer", wait_until="load", timeout=20000)
    try:
        page.wait_for_selector('#page-crew.active', timeout=7000)
    except Exception as exc:
        MANIFEST["errors"].append(f"{tag}/crew wait: {str(exc)[:80]}")
    page.wait_for_timeout(700)
    dismiss(page)
    page.add_style_tag(content=NOANIM)
    page.wait_for_timeout(200)
    shot(page, tag, "crew", raw_dir, "Crew page at /first-officer. Free tier: Iris playable sample, roster preview and What Pro Unlocks list.")

    # 3. Announcer / cabin
    home()
    show("announcer")
    page.wait_for_timeout(750)
    dismiss(page)
    shot(page, tag, "announcer", raw_dir, "Announcer page with Cabin overview, Cabin crew and passengers (Pro) and Cabin service timeline (Pro).")

    # 4. Career (rank, pay, contract, type ratings; real 0.99 layout)
    show("finances")
    page.wait_for_timeout(900)
    shot(page, tag, "career", raw_dir, "Career page: career profiles, current rank and pay, reputation, contract, duty line, type ratings and Fleet Hangar.")

    # 5. Live Map (external map tiles allowed; wait for the map to paint)
    show("map")
    page.wait_for_timeout(3000)
    shot(page, tag, "live-map", raw_dir, "Live Map with VATSIM layers and the Ground Route (Pro) panel.")

    # 6. Ground Control
    show("ground")
    page.wait_for_timeout(750)
    shot(page, tag, "ground", raw_dir, "Ground Control with turnaround status, service sequence and GSX panel.")

    # 7. Logbook top and scrolled debrief/fleet
    show("logbook")
    page.wait_for_timeout(750)
    shot(page, tag, "logbook", raw_dir, "Logbook: landing rate, career totals, current flight, flight records and flight debrief.")
    found = scroll_text(page, ["FLEET HANGAR", "FLIGHT DEBRIEF"], 450)
    page.wait_for_timeout(450)
    shot(page, tag, "logbook-debrief", raw_dir, "Logbook scrolled to the Flight Debrief and Fleet Hangar (Pro) section.")

    # 8. Black Box
    show("blackbox")
    page.wait_for_timeout(700)
    shot(page, tag, "black-box", raw_dir, "Black Box recorder and replay panel.")

    # 9. OBS Tools
    show("obs")
    page.wait_for_timeout(700)
    shot(page, tag, "obs-tools", raw_dir, "OBS Tools overlay setup, visible data and browser source URL.")

    # 10. Audio and voice settings
    show("system")
    page.wait_for_timeout(650)
    page.evaluate("""() => {
      const b = [...document.querySelectorAll('.settings-navigation button, #unifiedSettings nav button')].find(x => (x.textContent || '').trim() === 'Audio and voice');
      if (b) b.click();
    }""")
    page.wait_for_timeout(600)
    shot(page, tag, "audio", raw_dir, "Settings > Audio and voice: outputs, radio character, cabin PA character, callout volume, local voice pack.")
    found = scroll_text(page, ["VOICE PROFILE", "CLOUD VOICES", "LOCAL VOICE PACK"], 0)
    if found and ("VOICE PROFILE" in found or "CLOUD" in found):
        page.wait_for_timeout(350)
        shot(page, tag, "audio-voices", raw_dir, f"Settings > Audio and voice scrolled to voice profile/cloud voices ({found}).")

    # 11. Packs
    page.goto(BASE + "/packs", wait_until="load", timeout=20000)
    page.wait_for_timeout(1100)
    dismiss(page)
    page.add_style_tag(content=NOANIM)
    shot(page, tag, "packs", raw_dir, "Theme & airline packs page at /packs: theme packs and airline backgrounds with Pro labels, licence key box and BUY PRO button (app free-tier page; no purchase attempted).")

    MANIFEST.setdefault("console_errors", {})[tag] = errs[:30]
    ctx.close()


def cleanup_processes(launcher_proc, backend_tag):
    # Stop only our own launcher tree / backend listener; never the global --exit event.
    if launcher_proc is not None and launcher_proc.poll() is None:
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(launcher_proc.pid)], capture_output=True, text=True, timeout=12)
        except Exception as exc:
            MANIFEST["errors"].append(f"taskkill launcher: {exc}")
    if backend_tag == "exe_fallback" and MANIFEST.get("fallback_proc") is not None:
        try:
            MANIFEST["fallback_proc"].terminate()
            MANIFEST["fallback_proc"].wait(timeout=6)
        except Exception:
            try:
                MANIFEST["fallback_proc"].kill()
            except Exception:
                pass
    time.sleep(1.5)
    if port_open(PORT):
        ps = ("$p = (Get-NetTCPConnection -LocalPort %d -State Listen -ErrorAction SilentlyContinue).OwningProcess; "
              "if ($p) { Stop-Process -Id $p -Force -ErrorAction SilentlyContinue; 'stopped ' + $p }") % PORT
        try:
            r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=15)
            MANIFEST.setdefault("cleanup", []).append(r.stdout.strip())
        except Exception as exc:
            MANIFEST["errors"].append(f"cleanup: {exc}")


def start_backend(kind: str, env: dict, launcher_log):
    """kind 'launcher' starts OpsRoom.Launcher.exe --tray; 'exe' starts installed OpsRoom.exe."""
    if port_open(PORT):
        raise RuntimeError(f"port {PORT} already in use")
    if kind == "launcher":
        proc = subprocess.Popen([str(LAUNCHER), "--port", str(PORT), "--tray"], cwd=str(INSTALL), env=env,
                                stdout=launcher_log, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        deadline = time.time() + 35
        while time.time() < deadline:
            if healthy():
                return proc
            if proc.poll() is not None:
                break
            time.sleep(0.3)
        raise RuntimeError("launcher backend did not become healthy")
    else:
        proc = subprocess.Popen([str(EXE), "--port", str(PORT), "--Logging:LogLevel=Warning"], cwd=str(INSTALL), env=env,
                                stdout=launcher_log, stderr=subprocess.STDOUT,
                                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        MANIFEST["fallback_proc"] = proc
        deadline = time.time() + 35
        while time.time() < deadline:
            if healthy():
                return proc
            if proc.poll() is not None:
                break
            time.sleep(0.3)
        raise RuntimeError("OpsRoom.exe backend did not become healthy")


def main() -> int:
    if port_open(PORT):
        print(f"port {PORT} already in use", flush=True)
        return 2
    shutil.rmtree(TMP, ignore_errors=True)
    (TMP / "data").mkdir(parents=True, exist_ok=True)
    (TMP / "msfs").mkdir(parents=True, exist_ok=True)
    (TMP / "data" / "settings.json").write_text(json.dumps(SEED_SETTINGS), encoding="utf-8")
    PLAN_PATH = TMP / "plan.json"
    PLAN_PATH.write_text(json.dumps(PLAN), encoding="utf-8")
    write_tel()
    for d in (RAW100, RAW150, FINAL, FINAL150, WEBP, WEBP150):
        if d.exists():
            for f in d.glob("*.png"):
                f.unlink()
            for f in d.glob("*.webp"):
                f.unlink()
        d.mkdir(parents=True, exist_ok=True)
    threading.Thread(target=keepalive, daemon=True).start()

    env = os.environ.copy()
    env.update({
        "OPSROOM_USER_DATA_DIR": str(TMP / "data"),
        "OPSROOM_PORT": str(PORT),
        "OPSROOM_PLAN_FILE": str(PLAN_PATH),
        "OPSROOM_TELEMETRY_FILE": str(TEL_PATH),
        "OPSROOM_MSFS2024_DIR": str(TMP / "msfs"),
        "OPSROOM_GSX_REMOTE": "0",
        "OPSROOM_LAUNCHER_NO_BROWSER": "1",
    })
    log_path = TMP / "backend.log"
    backend_log = open(log_path, "w", encoding="utf-8")
    backend = None
    backend_tag = ""
    browser = None
    try:
        launcher_proc = start_backend("launcher", env, backend_log)
        backend_tag = "launcher"
        MANIFEST["backend_proc"] = {"kind": backend_tag, "pid": launcher_proc.pid}
        try:
            st = http_json("/api/launcher/status")
            MANIFEST["launcher_status"] = {"mode": st.get("mode"), "setup_done": st.get("setup_done"),
                                           "first_run": st.get("first_run"), "floating_windows": st.get("floating_windows")}
        except Exception as exc:
            MANIFEST["launcher_status"] = {"error": str(exc)}
        try:
            MANIFEST["health"] = http_json("/api/health")
        except Exception as exc:
            MANIFEST["health"] = {"error": str(exc)}
        try:
            t = http_json("/api/tier/status")
            MANIFEST["tier"] = {"plan": t.get("plan"), "licensed": t.get("licensed")}
        except Exception:
            pass
        print("launcher status", MANIFEST.get("launcher_status"), "health version", (MANIFEST.get("health") or {}).get("version"), flush=True)

        with sync_playwright() as p:
            browser = p.chromium.launch(channel="chrome", headless=True)
            for tag, w, h, dsf, raw_dir in (("100", 1600, 1000, 1.0, RAW100), ("150", 1267, 791, 1.5, RAW150)):
                try:
                    if not healthy():
                        raise RuntimeError("backend died before view")
                    capture_view(browser, tag, w, h, dsf, raw_dir, backend_tag)
                except Exception as exc:
                    MANIFEST["errors"].append(f"{tag}/{backend_tag}: {str(exc)[:200]}")
                    print("VIEW FAILED", tag, str(exc)[:160], flush=True)
                    # Fall back to the installed OpsRoom.exe from the same build if the launcher/backend vanished.
                    cleanup_processes(launcher_proc, "launcher")
                    backend_log.close()
                    backend_log = open(log_path, "a", encoding="utf-8")
                    launcher_proc = start_backend("exe", env, backend_log)
                    MANIFEST["backend_proc_fallback"] = {"kind": "exe", "pid": launcher_proc.pid}
                    capture_view(browser, tag, w, h, dsf, raw_dir, "exe")
            browser.close()
            browser = None
    except Exception as exc:
        MANIFEST["errors"].append(f"fatal: {str(exc)[:300]}")
        print("FATAL", str(exc)[:300], flush=True)
    finally:
        STOP.set()
        try:
            if "launcher_proc" in locals() and launcher_proc is not None:
                cleanup_processes(launcher_proc, MANIFEST.get("backend_proc", {}).get("kind", "launcher"))
        finally:
            if browser is not None:
                try:
                    browser.close()
                except Exception:
                    pass
            backend_log.close()
        MANIFEST["port_closed_after_exit"] = not port_open(PORT)

    # Web-ready exports: both DPI captures resized to 1600x1000.
    for tag, final_dir, webp_dir in (("100", FINAL, WEBP), ("150", FINAL150, WEBP150)):
        for entry in [c for c in MANIFEST["captures"] if c["tag"] == tag]:
            src = HERE / entry["raw"]
            out_png = final_dir / f"{entry['name']}-099.png"
            with Image.open(src) as im:
                im = im.convert("RGB")
                if im.size != (1600, 1000):
                    im = im.resize((1600, 1000), Image.LANCZOS)
                im.save(out_png, "PNG", optimize=True)
                for w in (1600, 800, 400):
                    hh = round(1000 * w / 1600)
                    im.resize((w, hh), Image.LANCZOS).save(webp_dir / f"{entry['name']}-099-{w}.webp", "WEBP", quality=82, method=6)
            entry[f"final_{tag}"] = str(out_png.relative_to(HERE)).replace("\\", "/")
            entry[f"final_{tag}_bytes"] = out_png.stat().st_size
            entry[f"webp_{tag}"] = [f"{webp_dir.name}/{entry['name']}-099-{w}.webp" for w in (1600, 800, 400)]
    MANIFEST["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (HERE / "manifest.json").write_text(json.dumps(MANIFEST, indent=2), encoding="utf-8")
    print("DONE captures", len(MANIFEST["captures"]), "errors", MANIFEST["errors"], "port_closed", MANIFEST.get("port_closed_after_exit"), "backend", MANIFEST.get("backend_proc"), MANIFEST.get("backend_proc_fallback"), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
