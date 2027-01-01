#!/usr/bin/env python3
"""Capture fresh OPS ROOM 0.99.20 app screens for round r22.

Uses an isolated copy of the installed app profile on port 19062, so the
running user app on 8080 is never touched. The profile copy includes the
active Pro licence. Each airline theme uses a controlled plan file, the real
app theme resolver and the real announcement airline backgrounds.
"""
from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

WS = Path(__file__).resolve().parents[4]
EVID = Path(__file__).resolve().parent
RAW = EVID / "raw"
PUB = WS / "public" / "screenshots"
RAW.mkdir(parents=True, exist_ok=True)
PUB.mkdir(parents=True, exist_ok=True)
PROFILE = Path(r"C:/Users/badgu/AppData/Local/Ops Room")
TMP = Path(r"C:/Users/badgu/AppData/Local/Temp/r22/temp_profile")
INSTALL = Path(r"C:/Users/badgu/AppData/Local/Programs/OPS ROOM")
PORT = 19062
BASE = f"http://127.0.0.1:{PORT}"
INIT = (
    "window.__OPSROOM_APP_WINDOW__ = true; (function(){ function m(){ "
    "if(!document.documentElement) return false; "
    "document.documentElement.classList.add('opsroom-app-window'); return true;} "
    "if(m()) return; var mo=new MutationObserver(function(){ if(m()){ mo.disconnect(); } }); "
    "mo.observe(document,{childList:true}); })();"
)
NOANIM = "*,*::before,*::after{animation:none!important;transition:none!important;scroll-behavior:auto!important;}"
MANIFEST = {
    "started_utc": datetime.now(timezone.utc).isoformat(),
    "build": None,
    "captures": [],
    "errors": [],
    "scenarios": [],
}


def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.25)
        return s.connect_ex(("127.0.0.1", port)) == 0


def kill_port(port: int) -> str:
    ps = (
        f"$p = (Get-NetTCPConnection -LocalPort {port} -State Listen -ErrorAction SilentlyContinue).OwningProcess; "
        f"if ($p) {{ Stop-Process -Id $p -Force -ErrorAction SilentlyContinue; 'stopped ' + $p }}"
    )
    r = subprocess.run(["powershell.exe", "-NoProfile", "-Command", ps], capture_output=True, text=True)
    return r.stdout.strip()


def stop_proc(proc) -> None:
    try:
        if proc and proc.poll() is None:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, text=True, timeout=15)
    except Exception:
        pass
    time.sleep(1.0)
    if port_open(PORT):
        kill_port(PORT)
    for _ in range(10):
        if not port_open(PORT):
            break
        time.sleep(0.5)


def prepare_data() -> Path:
    shutil.rmtree(TMP, ignore_errors=True)
    data = TMP / "data"
    data.mkdir(parents=True)
    for item in PROFILE.iterdir():
        if item.is_file():
            if item.name in ("recording_quality.log", "simbrief_latest.json", "simbrief_latest_raw.json"):
                continue
            try:
                shutil.copy2(item, data / item.name)
            except Exception as exc:
                MANIFEST["errors"].append(f"copy {item.name}: {exc}")
        elif item.is_dir() and item.name == "licence":
            shutil.copytree(item, data / "licence")
    # Isolated profile: no SimBrief account fetch, so the controlled plan file wins.
    for name in ("simbrief_latest.json", "simbrief_latest_raw.json"):
        try:
            (data / name).unlink()
        except FileNotFoundError:
            pass
    shutil.rmtree(data / "simbrief_ofp_cache", ignore_errors=True)
    settings_path = data / "settings.json"
    if settings_path.exists():
        settings = json.loads(settings_path.read_text(encoding="utf-8"))
        settings.setdefault("identity", {})["simbrief_user_id"] = ""
        settings.setdefault("integrations", {})["announcements_airline_override"] = ""
        settings_path.write_text(json.dumps(settings), encoding="utf-8")
    return data


BASE_PLAN = json.load(open(PROFILE / "simbrief_latest.json", encoding="utf-8"))["plan"]


def plan_for(code, callsign, airline, flt, orig, dest, oname, dname, reg):
    if not code:
        return {}
    p = json.loads(json.dumps(BASE_PLAN))
    p["callsign"] = callsign
    p["airline"] = code
    p["flight_number"] = flt
    p["general"] = {"icao_airline": code, "airline": airline, "callsign": callsign}
    p["origin"] = dict(p.get("origin", {}), icao=orig, name=oname, iata=orig[:3] if len(orig) == 4 else orig)
    p["destination"] = dict(p.get("destination", {}), icao=dest, name=dname, iata=dest[:3] if len(dest) == 4 else dest)
    p["aircraft"] = dict(p.get("aircraft", {}), icao="A320", name="FENIX A320", registration=reg)
    return p


SCENARIOS = {
    "no-airline": {
        "plan": {},
        "note": "Empty plan, default graphite look, no airline override.",
    },
    "lufthansa": {
        "plan": plan_for("DLH", "DLH7AM", "Lufthansa", "7AM", "EDDF", "EDDM", "FRANKFURT/MAIN", "MUNICH", "D-AIHM"),
        "note": "Real SimBrief plan DLH7AM EDDF-EDDM, Lufthansa A320.",
    },
    "easyjet": {
        "plan": plan_for("EZY", "EZY4821", "easyJet", "4821", "EGKK", "LEPA", "LONDON GATWICK", "PALMA DE MALLORCA", "G-EZAA"),
        "note": "Sample easyJet plan EZY4821 EGKK-LEPA, A320.",
    },
    "austrian": {
        "plan": plan_for("AUA", "AUA741", "Austrian Airlines", "741", "LOWW", "EDDF", "VIENNA", "FRANKFURT/MAIN", "OE-LBA"),
        "note": "Sample Austrian plan AUA741 LOWW-EDDF, A320.",
    },
}


def start_app(data: Path, plan_path, scenario: str):
    (TMP / "plan.json").write_text(json.dumps(plan_path, ensure_ascii=False), encoding="utf-8")
    env = os.environ.copy()
    env.update({
        "OPSROOM_USER_DATA_DIR": str(data),
        "OPSROOM_PORT": str(PORT),
        "OPSROOM_PLAN_FILE": str(TMP / "plan.json"),
        "OPSROOM_LAUNCHER_NO_BROWSER": "1",
        "OPSROOM_GSX_REMOTE": "0",
    })
    log = open(TMP / f"exe_{scenario}.log", "w", encoding="utf-8")
    proc = subprocess.Popen(
        [str(INSTALL / "OpsRoom.exe"), "--port", str(PORT)],
        cwd=str(INSTALL),
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
    )
    deadline = time.time() + 40
    health = None
    while time.time() < deadline:
        if port_open(PORT):
            try:
                with urllib.request.urlopen(BASE + "/api/health", timeout=2) as r:
                    health = json.loads(r.read())
                if health.get("ok"):
                    break
            except Exception:
                pass
        time.sleep(0.5)
    if not health:
        raise RuntimeError(f"app did not start for {scenario}")
    return proc, log, health


def dismiss(pg) -> None:
    try:
        pg.evaluate("""() => {
          try { if (typeof onbHide === 'function') onbHide(); } catch (e) {}
          for (const id of ['proIntroOverlay','onboardingOverlay','tourPrompt','opsTour','firstRunOverlay']) {
            const el = document.getElementById(id);
            if (el) { try { el.hidden = true; el.style.display = 'none'; } catch (e) {} }
          }
        }""")
    except Exception:
        pass


def inject_plan(pg, scenario):
    plan = SCENARIOS[scenario]["plan"]
    if not plan:
        return
    try:
        pg.evaluate("""(p) => {
          try { flightPlan = p; } catch (e) {}
          if (typeof renderActiveFlight === 'function') { try { renderActiveFlight(p); } catch (e) {} }
          if (typeof renderBriefing === 'function') { try { renderBriefing(p); } catch (e) {} }
        }""", plan)
    except Exception:
        pass


def snap(pg, name, scenario, note, page_id=""):
    dismiss(pg)
    inject_plan(pg, scenario)
    pg.wait_for_timeout(450)
    raw = RAW / f"{name}.png"
    pg.screenshot(path=str(raw), timeout=15000)
    im = Image.open(raw).convert("RGB")
    if im.size != (1600, 1000):
        im = im.resize((1600, 1000), Image.LANCZOS)
    png = PUB / f"{name}.png"
    webp = PUB / f"{name}.webp"
    im.save(png, "PNG", optimize=True)
    im.save(webp, "WEBP", quality=82, method=6)
    info = pg.evaluate("""() => {
      const a = document.querySelector('.page.active');
      return {title: document.title, url: location.pathname + location.hash,
              active: a ? a.id : '', docW: document.documentElement.scrollWidth, innerW: innerWidth,
              docH: document.documentElement.scrollHeight,
              versionText: ((document.body.innerText||'').match(/OPS ROOM v[0-9.]+/)||[''])[0]};
    }""")
    rec = {
        "file": f"{name}.webp",
        "png": f"{name}.png",
        "scenario": scenario,
        "raw": str(raw.relative_to(EVID)).replace("\\\\", "/"),
        "note": note,
        "meta": info,
        "captured_utc": datetime.now(timezone.utc).isoformat(),
    }
    MANIFEST["captures"].append(rec)
    print("CAP", name, info.get("url"), info.get("active"), info.get("versionText"), flush=True)


def show(pg, pid, wait=1800):
    pg.evaluate("(id) => { if (typeof showPage === 'function') showPage(id); }", pid)
    pg.wait_for_timeout(wait)


def capture_scenario(browser, scenario, data):
    spec = SCENARIOS[scenario]
    proc, log, health = start_app(data, spec["plan"], scenario)
    if not MANIFEST.get("build"):
        MANIFEST["build"] = health.get("version")
    sc = {"name": scenario, "note": spec["note"], "health_version": health.get("version"), "captures": []}
    try:
        ctx = browser.new_context(viewport={"width": 1600, "height": 1000}, device_scale_factor=1)
        ctx.add_init_script(INIT)
        ctx.set_default_timeout(20000)
        pg = ctx.new_page()
        pg.goto(BASE + "/", wait_until="load", timeout=30000)
        pg.wait_for_timeout(2200)
        dismiss(pg)
        pg.add_style_tag(content=NOANIM)
        pg.wait_for_timeout(300)
        try:
            with urllib.request.urlopen(BASE + "/api/interface/theme", timeout=5) as r:
                th = json.loads(r.read())
            sc["theme"] = {k: th.get(k) for k in ("airline", "active", "accent", "source")}
        except Exception as exc:
            sc["theme"] = {"error": str(exc)}
        if scenario == "no-airline":
            show(pg, "status", 2200)
            snap(pg, "r22-status-board", scenario, "Status Board in the default no-airline graphite look, empty plan, OPS ROOM v0.99.20.", "page-status")
            snap(pg, "r22-airline-no-airline", scenario, "Airline theme: no airline (default graphite), Status Board.", "page-status")
        elif scenario == "lufthansa":
            show(pg, "status", 2200)
            snap(pg, "r22-airline-lufthansa", scenario, "Airline theme: Lufthansa. Status Board with DLH7AM EDDF-EDDM, OPS ROOM v0.99.20.", "page-status")
            show(pg, "crew", 7500)
            snap(pg, "r22-crew", scenario, "Crew page: Iris, Miles, Sana and Rex first officers, Lufthansa theme.", "page-crew")
            show(pg, "announcer", 2800)
            snap(pg, "r22-announcer", scenario, "Announcer page top: Cabin overview and Cabin crew and passengers panel.", "page-announcer")
            show(pg, "finances", 2800)
            snap(pg, "r22-career", scenario, "Career page: rank, pay, contract and type ratings.", "page-finances")
            show(pg, "briefing", 3000)
            snap(pg, "r22-briefing", scenario, "Briefing page with weather, NOTAMs, fuel and operational briefing.", "page-briefing")
            pg.goto(BASE + "/packs", wait_until="load", timeout=30000)
            pg.wait_for_timeout(2000)
            dismiss(pg)
            pg.add_style_tag(content=NOANIM)
            pg.wait_for_timeout(300)
            snap(pg, "r22-packs", scenario, "Theme and airline packs page with Pro licence and theme packs.", "")
            pg.goto(BASE + "/cabin", wait_until="load", timeout=30000)
            pg.wait_for_timeout(4000)
            dismiss(pg)
            pg.add_style_tag(content=NOANIM)
            pg.wait_for_timeout(400)
            snap(pg, "r22-cabin", scenario, "Real Cabin Deck at /cabin: A320 cabin plan, passengers panel, cabin state, doors and crew, Lufthansa theme.", "")
        elif scenario == "easyjet":
            show(pg, "status", 2200)
            snap(pg, "r22-airline-easyjet", scenario, "Airline theme: easyJet (EZY4821 EGKK-LEPA), Status Board.", "page-status")
            show(pg, "announcer", 2600)
            pg.fill("#announcerAirlineOverride", "EZY")
            pg.click("#announcerAirlineApply")
            pg.wait_for_timeout(1800)
            pg.evaluate("() => { const el=document.getElementById('announcerAirlineOverride'); if(el) el.scrollIntoView({block:'center'}); }")
            pg.wait_for_timeout(500)
            state = pg.evaluate("() => document.getElementById('announcerAirlineState').textContent")
            sc["override_state"] = state
            snap(pg, "r22-announcer-override", scenario, f"Announcer page scrolled to the Airline override control, state: {state}.", "page-announcer")
        elif scenario == "austrian":
            show(pg, "status", 2200)
            snap(pg, "r22-airline-austrian", scenario, "Airline theme: Austrian (AUA741 LOWW-EDDF), Status Board.", "page-status")
        for rec in MANIFEST["captures"][-8:]:
            if rec["scenario"] == scenario:
                sc["captures"].append(rec["file"])
        ctx.close()
    finally:
        stop_proc(proc)
        try:
            log.close()
        except Exception:
            pass
    MANIFEST["scenarios"].append(sc)
    print("SCENARIO DONE", scenario, sc.get("theme"), flush=True)


def main() -> int:
    if port_open(PORT):
        print("killing stale temp listener", kill_port(PORT), flush=True)
    data = prepare_data()
    MANIFEST["profile_copy"] = str(data)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=True)
        for scenario in ("no-airline", "lufthansa", "easyjet", "austrian"):
            try:
                capture_scenario(browser, scenario, data)
            except Exception as exc:
                MANIFEST["errors"].append(f"{scenario}: {exc}")
                print("SCENARIO FAIL", scenario, exc, flush=True)
                if port_open(PORT):
                    kill_port(PORT)
        browser.close()
    MANIFEST["finished_utc"] = datetime.now(timezone.utc).isoformat()
    MANIFEST["port_closed_after_exit"] = not port_open(PORT)
    (EVID / "capture_manifest.json").write_text(json.dumps(MANIFEST, indent=2), encoding="utf-8")
    print("DONE captures", len(MANIFEST["captures"]), "errors", MANIFEST["errors"], "port_closed", MANIFEST["port_closed_after_exit"], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
