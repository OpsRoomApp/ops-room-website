"""OPS ROOM 100-user load test: STT websocket sessions and TTS calls through the real
relay (deploy/stt-relay/relay.py) and the real admin-api voice app (admin-api/app_voice.py),
with local mock upstreams (no cloud, no real keys).

Run:
  python tools/loadtest/loadtest.py --clients 100 --out E:/tmp/stt_research/round2/loadtest
  python tools/loadtest/loadtest.py --quick            # 10 clients smoke run
Everything runs in one process: two uvicorn servers in threads, two mock upstreams in
threads, async clients in the main loop. Temp SQLite files live under a temp folder.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import sqlite3
import sys
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[1]                      # opsroom-website
ADMIN_API = SITE / "admin-api"
RELAY_DIR = SITE / "deploy" / "stt-relay"
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ADMIN_API))
sys.path.insert(0, str(RELAY_DIR))

import httpx  # noqa: E402
import uvicorn  # noqa: E402
import websockets  # noqa: E402
from fastapi import FastAPI  # noqa: E402

from mock_assemblyai import MockAssemblyAI  # noqa: E402
from mock_tts import MockTTS  # noqa: E402

AAI_KEY = "aai-loadtest-key"
ADMIN_KEY = "relay-loadtest-admin"
LOCAL_STT_S = 0.55     # round-1 measurement: Parakeet v2 in C# at 4 threads, per clip
LOCAL_TTS_S = 0.30     # local voice line estimate
REFUSE_CODES = {"monthly_cap_reached", "minute_cap_reached", "token_busy", "rate_limited",
                "fair_use_cap", "provider_error", "upstream_unavailable", "upstream_lost"}

# -- helpers --------------------------------------------------------------------


def _free_port() -> int:
    import socket
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


def start_uvicorn(app: FastAPI) -> tuple[uvicorn.Server, int]:
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error",
                            access_log=False, lifespan="off", loop="asyncio")
    server = uvicorn.Server(config)
    server.install_signal_handlers = lambda: None  # type: ignore[method-assign]
    thread = threading.Thread(target=server.run, name=f"uvicorn-{port}", daemon=True)
    thread.start()
    deadline = time.time() + 20
    while not server.started and time.time() < deadline:
        time.sleep(0.02)
    if not server.started:
        raise RuntimeError("uvicorn did not start on port %d" % port)
    return server, port


def pct(values: list[float], p: float) -> Optional[float]:
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(round((p / 100.0) * (len(ordered) - 1)))))
    return round(ordered[index], 2)


def dist(values: list[float]) -> dict[str, Any]:
    if not values:
        return {"n": 0, "mean": None, "p50": None, "p95": None, "p99": None, "max": None}
    return {
        "n": len(values),
        "mean": round(sum(values) / len(values), 2),
        "p50": pct(values, 50), "p95": pct(values, 95), "p99": pct(values, 99),
        "max": round(max(values), 2),
    }


# -- sqlite seeding ---------------------------------------------------------------

LICENCES_DDL = (
    "CREATE TABLE IF NOT EXISTS licences (licence_key TEXT PRIMARY KEY, licence_id TEXT NOT NULL UNIQUE, "
    "plan TEXT NOT NULL DEFAULT 'pro', flags TEXT NOT NULL DEFAULT '[]', seats INTEGER NOT NULL DEFAULT 2, "
    "status TEXT NOT NULL DEFAULT 'active', created_at INTEGER NOT NULL, expires_at INTEGER NOT NULL, note TEXT)",
    "CREATE TABLE IF NOT EXISTS activations (licence_key TEXT NOT NULL, seat_index INTEGER NOT NULL, "
    "device_salt TEXT NOT NULL, device_hash TEXT NOT NULL, activated_at INTEGER NOT NULL, last_check_at INTEGER, "
    "nonce TEXT, nonce_issued_at INTEGER, revoked_at INTEGER, PRIMARY KEY (licence_key, seat_index))",
)


def seed_licences(db_path: str, count: int, tag: str) -> list[dict[str, str]]:
    """Insert `count` active Pro licences with one active seat each."""
    now = int(time.time())
    conn = sqlite3.connect(db_path, timeout=15)
    out: list[dict[str, str]] = []
    try:
        for ddl in LICENCES_DDL:
            conn.execute(ddl)
        tag4 = hashlib.sha1(tag.encode("utf-8")).hexdigest()[:4].upper()
        for i in range(count):
            # licence_guard accepts OR-XXXX-XXXX-XXXX-XXXX(-XXXX): 4-character groups only
            key = "OR-%s-LOAD-%s00-%04X" % (tag4, tag4[:2], i + 1)
            licence_id = "lic_%s_%04d" % (tag.lower()[:8], i + 1)
            conn.execute(
                "INSERT OR REPLACE INTO licences(licence_key, licence_id, plan, flags, seats, status, "
                "created_at, expires_at, note) VALUES(?,?,?,?,?,?,?,?,?)",
                (key, licence_id, "pro", json.dumps(["pro.first_officer", "pro.voice.cloud"]), 2,
                 "active", now, now + 30 * 86400, "loadtest " + tag),
            )
            salt = "00" * 16
            conn.execute(
                "INSERT OR REPLACE INTO activations(licence_key, seat_index, device_salt, device_hash, "
                "activated_at, last_check_at, nonce, nonce_issued_at, revoked_at) VALUES(?,?,?,?,?,?,?,?,NULL)",
                (key, 1, salt, hashlib.sha256(bytes.fromhex(salt)).hexdigest(), now, now, None, None),
            )
            out.append({"licence_key": key, "licence_id": licence_id})
        conn.commit()
    finally:
        conn.close()
    return out


# -- STT client -------------------------------------------------------------------


async def stt_client(token: str, relay_ws: str, stream_s: float, chunk_s: float,
                     local_fallback: bool, gate: asyncio.Event) -> dict[str, Any]:
    out: dict[str, Any] = {"token_tail": token[-6:], "outcome": "", "code": "", "cloud_started": False,
                           "connect_ms": None, "first_event_ms": None, "total_ms": None,
                           "close_code": None, "events": 0}
    await gate.wait()
    start = time.perf_counter()
    url = relay_ws + "?token=" + token
    chunks = max(1, int(round(stream_s / chunk_s)))
    payload = bytes([16, 0]) * int(16000 * chunk_s)   # 16 kHz mono s16le, 32000 bytes per second
    seen_error = ""
    done = False

    def handle(raw: Any) -> None:
        nonlocal seen_error, done
        out["events"] += 1
        if out["first_event_ms"] is None:
            out["first_event_ms"] = round((time.perf_counter() - start) * 1000.0, 2)
        try:
            message = json.loads(raw)
        except Exception:
            return
        kind = str(message.get("type") or "")
        if kind in ("begin", "partial", "final", "done"):
            out["cloud_started"] = True
        if kind == "error":
            seen_error = str(message.get("code") or "relay_error")
        if kind == "done":
            done = True

    try:
        async with websockets.connect(url, open_timeout=15, close_timeout=2, max_size=4 * 1024 * 1024) as ws:
            out["connect_ms"] = round((time.perf_counter() - start) * 1000.0, 2)
            # Fast refusals (cap, busy, revoked) arrive before any audio: read the first
            # relay message briefly before streaming, like the app does.
            early_refused = False
            try:
                raw = await asyncio.wait_for(ws.recv(), timeout=0.35)
                handle(raw)
                if seen_error:
                    early_refused = True
            except asyncio.TimeoutError:
                pass
            except websockets.ConnectionClosed:
                pass
            if not early_refused:
                for _index in range(chunks):
                    try:
                        await ws.send(payload)
                    except websockets.ConnectionClosed:
                        break
                    await asyncio.sleep(0.02)
                else:
                    try:
                        await ws.send(json.dumps({"type": "Terminate"}))
                    except websockets.ConnectionClosed:
                        pass
            while not done:
                try:
                    raw = await asyncio.wait_for(ws.recv(), timeout=20.0)
                except asyncio.TimeoutError:
                    seen_error = seen_error or "client_timeout"
                    break
                except websockets.ConnectionClosed:
                    break
                handle(raw)
            out["close_code"] = ws.close_code
    except websockets.ConnectionClosed as exc:
        if exc.rcvd is not None:
            out["close_code"] = exc.rcvd.code
        seen_error = seen_error or "connection_closed"
    except Exception as exc:  # noqa: BLE001
        seen_error = seen_error or ("connect_error:" + type(exc).__name__)
    if out["first_event_ms"] is None:
        out["first_event_ms"] = round((time.perf_counter() - start) * 1000.0, 2)
    if out["cloud_started"] and done:
        out["outcome"] = "cloud_ok"
        out["total_ms"] = round((time.perf_counter() - start) * 1000.0, 2)
    else:
        out["code"] = seen_error or ("close_%s" % out["close_code"] if out["close_code"] else "no_event")
        if local_fallback and (out["code"] in REFUSE_CODES or out["close_code"] == 4429):
            await asyncio.sleep(LOCAL_STT_S)
            out["outcome"] = "local_fallback"
            out["total_ms"] = round((time.perf_counter() - start) * 1000.0, 2)
        else:
            out["outcome"] = "refused" if out["close_code"] == 4429 or out["code"] in REFUSE_CODES else "error"
            out["total_ms"] = round((time.perf_counter() - start) * 1000.0, 2)
    return out


async def run_stt(clients: int, tokens: list[str], relay_ws: str, stream_s: float,
                  local_fallback: bool) -> dict[str, Any]:
    gate = asyncio.Event()
    tasks = [asyncio.create_task(stt_client(tokens[i % len(tokens)], relay_ws, stream_s, 0.5, local_fallback, gate))
             for i in range(clients)]
    started = time.perf_counter()
    await asyncio.sleep(0.05)
    gate.set()
    results = await asyncio.gather(*tasks)
    wall = time.perf_counter() - started
    return summarise_stt(results, wall)


def summarise_stt(results: list[dict[str, Any]], wall: float) -> dict[str, Any]:
    outcomes: dict[str, int] = {}
    codes: dict[str, int] = {}
    closes: dict[str, int] = {}
    for item in results:
        outcomes[item["outcome"]] = outcomes.get(item["outcome"], 0) + 1
        if item["code"]:
            codes[item["code"]] = codes.get(item["code"], 0) + 1
        if item["close_code"] is not None:
            closes[str(item["close_code"])] = closes.get(str(item["close_code"]), 0) + 1
    cloud = [r for r in results if r["outcome"] == "cloud_ok"]
    fallback = [r for r in results if r["outcome"] == "local_fallback"]
    return {
        "clients": len(results), "wall_s": round(wall, 2),
        "outcomes": outcomes, "error_codes": codes, "close_codes": closes,
        "cloud_sessions": len(cloud), "local_fallback_sessions": len(fallback),
        "cloud_requests_avoided": len(fallback),
        "connect_ms": dist([r["connect_ms"] for r in results if r["connect_ms"] is not None]),
        "first_event_ms": dist([r["first_event_ms"] for r in results if r["first_event_ms"] is not None]),
        "first_event_ms_cloud": dist([r["first_event_ms"] for r in cloud if r["first_event_ms"] is not None]),
        "total_ms": dist([r["total_ms"] for r in results if r["total_ms"] is not None]),
        "total_ms_cloud": dist([r["total_ms"] for r in cloud if r["total_ms"] is not None]),
        "total_ms_fallback": dist([r["total_ms"] for r in fallback if r["total_ms"] is not None]),
        "sample": results[:3],
    }


# -- TTS client -------------------------------------------------------------------


async def tts_client(client: httpx.AsyncClient, base_url: str, key: str, voice: str, text: str,
                     local_fallback: bool, gate: asyncio.Event, index: int) -> dict[str, Any]:
    out: dict[str, Any] = {"index": index, "outcome": "", "status": None, "code": "", "provider": "",
                           "total_ms": None, "server_ms": None, "cache": ""}
    await gate.wait()
    start = time.perf_counter()
    try:
        resp = await client.post(base_url + "/api/voice/tts", headers={"X-Licence-Key": key},
                                 json={"text": text, "voice": voice})
        out["status"] = resp.status_code
        out["provider"] = resp.headers.get("x-voice-provider", "")
        out["cache"] = resp.headers.get("x-voice-cache", "")
        try:
            out["server_ms"] = float(resp.headers.get("x-voice-latency-ms")) if resp.headers.get("x-voice-latency-ms") else None
        except ValueError:
            out["server_ms"] = None
        if resp.status_code == 200 and resp.content[:4] == b"RIFF":
            out["outcome"] = "cloud_ok"
            out["total_ms"] = round((time.perf_counter() - start) * 1000.0, 2)
            return out
        try:
            body = resp.json()
        except Exception:
            body = {}
        out["code"] = str(body.get("detail") or body.get("error") or ("http_%d" % resp.status_code))
    except Exception as exc:  # noqa: BLE001
        out["code"] = "client_error:" + type(exc).__name__
    if local_fallback:
        await asyncio.sleep(LOCAL_TTS_S)
        out["outcome"] = "local_fallback"
    else:
        out["outcome"] = "cloud_error"
    out["total_ms"] = round((time.perf_counter() - start) * 1000.0, 2)
    return out


async def run_tts(clients: int, base_url: str, licences: list[dict[str, str]], voice: str,
                  text_prefix: str, local_fallback: bool) -> dict[str, Any]:
    limits = httpx.Limits(max_connections=clients + 20, max_keepalive_connections=clients + 10)
    gate = asyncio.Event()
    async with httpx.AsyncClient(timeout=40.0, limits=limits) as client:
        tasks = [
            asyncio.create_task(tts_client(
                client, base_url, licences[i % len(licences)]["licence_key"], voice,
                "%s Call %d." % (text_prefix, i), local_fallback, gate, i))
            for i in range(clients)
        ]
        started = time.perf_counter()
        await asyncio.sleep(0.05)
        gate.set()
        results = await asyncio.gather(*tasks)
        wall = time.perf_counter() - started
    outcomes: dict[str, int] = {}
    codes: dict[str, int] = {}
    statuses: dict[str, int] = {}
    for item in results:
        outcomes[item["outcome"]] = outcomes.get(item["outcome"], 0) + 1
        if item["code"]:
            codes[item["code"]] = codes.get(item["code"], 0) + 1
        if item["status"] is not None:
            statuses[str(item["status"])] = statuses.get(str(item["status"]), 0) + 1
    cloud = [r for r in results if r["outcome"] == "cloud_ok"]
    fallback = [r for r in results if r["outcome"] == "local_fallback"]
    return {
        "clients": len(results), "wall_s": round(wall, 2),
        "outcomes": outcomes, "error_codes": codes, "http_status": statuses,
        "cloud_ok": len(cloud), "local_fallback": len(fallback),
        "cloud_requests_avoided": len(fallback),
        "total_ms_all": dist([r["total_ms"] for r in results if r["total_ms"] is not None]),
        "total_ms_cloud": dist([r["total_ms"] for r in cloud if r["total_ms"] is not None]),
        "total_ms_fallback": dist([r["total_ms"] for r in fallback if r["total_ms"] is not None]),
        "server_ms_cloud": dist([r["server_ms"] for r in cloud if r.get("server_ms") is not None]),
        "cache_hits": sum(1 for r in results if r.get("cache") == "hit"),
    }


# -- admin voice app environment --------------------------------------------------


VOICE_ENV_KEYS = (
    "AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION", "AZURE_SPEECH_ENDPOINT", "AZURE_SPEECH_KEY_STUDENT",
    "AZURE_SPEECH_REGION_STUDENT", "AZURE_SPEECH_ENDPOINT_STUDENT", "ELEVENLABS_API_KEY", "VOICE_PROVIDER",
    "VOICE_FAIR_USE_DAILY_CHARS", "VOICE_CACHE_MAX_ENTRIES", "VOICE_CACHE_MAX_BYTES",
    "VOICE_PREWARM_MIN_INTERVAL_MS", "ELEVENLABS_MODEL_ROUTINE", "ELEVENLABS_MODEL_HERO",
)


def clear_voice_env() -> None:
    for name in VOICE_ENV_KEYS:
        os.environ.pop(name, None)


def set_voice_env(tts_mock: MockTTS, paid_route: Optional[str] = "/s0/tts", student_route: Optional[str] = None,
                  eleven: bool = False, fair_chars: int = 20000) -> None:
    clear_voice_env()
    os.environ["VOICE_PROVIDER"] = "elevenlabs" if (eleven and not paid_route) else "azure"
    if paid_route:
        os.environ["AZURE_SPEECH_KEY"] = "mock-paid-key"
        os.environ["AZURE_SPEECH_REGION"] = "westeurope"
        os.environ["AZURE_SPEECH_ENDPOINT"] = tts_mock.base_url + paid_route
    if student_route:
        os.environ["AZURE_SPEECH_KEY_STUDENT"] = "mock-student-f0-key"
        os.environ["AZURE_SPEECH_REGION_STUDENT"] = "germanywestcentral"
        os.environ["AZURE_SPEECH_ENDPOINT_STUDENT"] = tts_mock.base_url + student_route
    if eleven:
        os.environ["ELEVENLABS_API_KEY"] = "mock-eleven-key"
    os.environ["VOICE_FAIR_USE_DAILY_CHARS"] = str(fair_chars)
    os.environ["VOICE_PREWARM_MIN_INTERVAL_MS"] = "0"
    os.environ["VOICE_CACHE_MAX_ENTRIES"] = "50000"
    os.environ["VOICE_CACHE_MAX_BYTES"] = str(64 * 1024 * 1024)


def install_elevenlabs_router(av: Any, tts_mock: MockTTS) -> None:
    """Route api.elevenlabs.io calls to the local mock through the module's own _post seam."""
    original = av._post

    def routed(url: str, headers: dict[str, str], body: bytes, timeout: float = 15.0):
        if "api.elevenlabs.io" in url:
            parts = urlsplit(url)
            voice = parts.path.rstrip("/").split("/")[-1]
            url = tts_mock.base_url + "/eleven/" + voice
        return original(url, headers, body, timeout)

    av._post = routed


# -- report -------------------------------------------------------------------------


def to_markdown(results: dict[str, Any]) -> str:
    lines: list[str] = []
    meta = results["meta"]
    lines.append("# OPS ROOM load test results")
    lines.append("")
    lines.append("Run at %s, clients=%d, stream=%.1f s, host CPU count=%s." % (
        meta["started_at"], meta["clients"], meta["stream_s"], meta.get("cpu_count")))
    lines.append("Local fallback latency model: STT %.2f s per clip, TTS %.2f s per line (round-1 measurements)." % (
        LOCAL_STT_S, LOCAL_TTS_S))
    lines.append("Mock TTS latency %.0f ms; mock AssemblyAI turn latency %.0f ms; F0 limit 20 requests per 60 s." % (
        meta["tts_latency_ms"], meta["aai_final_delay_ms"]))
    lines.append("")
    lines.append("## STT websocket sessions (relay /v1/stream)")
    lines.append("")
    lines.append("| Scenario | Clients | Outcome | Cloud sessions | Local fallback | Cloud avoided | Connect p50/p95 ms | First event p50/p95 ms | Total p50/p95/p99 ms | Wall s |")
    lines.append("| --- | ---: | --- | ---: | ---: | ---: | --- | --- | --- | ---: |")
    for name, item in results["scenarios"].items():
        if not name.startswith("stt"):
            continue
        o = ", ".join("%s=%d" % (k, v) for k, v in sorted(item["outcomes"].items()))
        if item["error_codes"]:
            o += " [" + ", ".join("%s=%d" % (k, v) for k, v in sorted(item["error_codes"].items())) + "]"
        lines.append("| %s | %d | %s | %d | %d | %d | %s / %s | %s / %s | %s / %s / %s | %.2f |" % (
            name, item["clients"], o, item["cloud_sessions"], item["local_fallback_sessions"],
            item["cloud_requests_avoided"],
            item["connect_ms"]["p50"], item["connect_ms"]["p95"],
            item["first_event_ms"]["p50"], item["first_event_ms"]["p95"],
            item["total_ms"]["p50"], item["total_ms"]["p95"], item["total_ms"]["p99"], item["wall_s"]))
    lines.append("")
    lines.append("## TTS calls (admin-api /api/voice/tts)")
    lines.append("")
    lines.append("| Scenario | Clients | Outcome | HTTP status | Error codes | Provider requests reached mock | Peer provider concurrency | Cloud avoided | Server handler p50/p95 ms | Client total p50/p95/p99 ms | Wall s |")
    lines.append("| --- | ---: | --- | --- | --- | --- | ---: | ---: | --- | --- | ---: |")
    for name, item in results["scenarios"].items():
        if not name.startswith("tts"):
            continue
        o = ", ".join("%s=%d" % (k, v) for k, v in sorted(item["outcomes"].items()))
        s = ", ".join("%s=%d" % (k, v) for k, v in sorted(item["http_status"].items()))
        c = ", ".join("%s=%d" % (k, v) for k, v in sorted(item["error_codes"].items())) or "-"
        m = item["upstream"]
        prov = "f0 allowed %d, f0 429 %d, s0 %d, eleven %d" % (
            m["f0_allowed"], m["f0_rate_limited"], m["s0_requests"], m["eleven_requests"])
        srv = item.get("server_ms_cloud") or {}
        lines.append("| %s | %d | %s | %s | %s | %s | %d | %d | %s / %s | %s / %s / %s | %.2f |" % (
            name, item["clients"], o, s or "-", c, prov, m.get("peak_in_flight", 0), item["cloud_requests_avoided"],
            srv.get("p50"), srv.get("p95"),
            item["total_ms_all"]["p50"], item["total_ms_all"]["p95"], item["total_ms_all"]["p99"],
            item["wall_s"]))
    lines.append("")
    lines.append("## Mock upstream counters")
    lines.append("")
    lines.append("```json")
    lines.append(json.dumps(results["mocks"], indent=2))
    lines.append("```")
    lines.append("")
    return "\n".join(lines) + "\n"


# -- main ---------------------------------------------------------------------------


async def main_async(args: argparse.Namespace) -> dict[str, Any]:
    clients = args.clients
    stream_s = args.stream_s
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="opsroom-loadtest-"))
    licence_db = str(tmp / "licences.sqlite3")
    relay_db = str(tmp / "relay.db")
    voice_env = tmp / "voice.env"
    voice_env.write_text("", encoding="utf-8")
    os.environ["LICENCE_DB_PATH"] = licence_db
    os.environ["STT_RELAY_DB"] = relay_db
    os.environ["STT_MONTHLY_MINUTES"] = "120"
    os.environ["STT_BURST_SECONDS"] = "60"
    os.environ["VOICE_ENV_FILE"] = str(voice_env)
    os.environ["BILLING_USAGE_DB"] = str(tmp / "billing-usage.sqlite3")
    os.environ["ADMIN_API_TOKEN"] = "loadtest-admin-token"
    os.environ.pop("LICENCE_DEVICE_PROOF", None)
    clear_voice_env()

    import relay as relay_mod
    import app_voice as av
    import usage_meter as um
    um.reset_for_tests()

    aai = MockAssemblyAI(AAI_KEY, first_delay_ms=5.0, partial_every_s=0.5, final_delay_ms=10.0).start()
    tts_mock = MockTTS(latency_ms=args.tts_latency_ms).start()
    install_elevenlabs_router(av, tts_mock)

    # relay server
    cfg = relay_mod.Config(
        assembly_key=AAI_KEY, admin_key=ADMIN_KEY, db_path=relay_db,
        aai_ws_url=aai.ws_url, aai_http_url=aai.http_url,
        poll_interval_s=0.05, file_timeout_s=10.0, upstream_timeout_s=5.0,
    )
    store = relay_mod.Store(relay_db)
    relay_app = relay_mod.create_app(cfg, store)
    relay_server, relay_port = start_uvicorn(relay_app)
    relay_http = "http://127.0.0.1:%d" % relay_port
    relay_ws = "ws://127.0.0.1:%d/v1/stream" % relay_port

    # admin voice app
    admin_app = FastAPI()
    admin_app.include_router(av.router)
    admin_server, admin_port = start_uvicorn(admin_app)
    admin_http = "http://127.0.0.1:%d" % admin_port
    av._ensure_db()

    try:
        import stt_relay_link as link  # noqa: F401
    except Exception as exc:  # noqa: BLE001
        link = None  # type: ignore[assignment]
        print("note: stt_relay_link not importable (%s); tokens are seeded directly" % exc)

    results: dict[str, Any] = {
        "meta": {
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "clients": clients, "stream_s": stream_s, "cpu_count": os.cpu_count(),
            "relay_version": getattr(relay_mod, "VERSION", "?"),
            "tts_latency_ms": args.tts_latency_ms, "aai_final_delay_ms": aai.final_delay_ms,
            "local_stt_s": LOCAL_STT_S, "local_tts_s": LOCAL_TTS_S,
            "relay_http": relay_http, "admin_http": admin_http, "tmp": str(tmp),
        },
        "scenarios": {}, "mocks": {},
    }

    # ---- STT scenarios -----------------------------------------------------------
    stt_baseline_licences = seed_licences(licence_db, clients, "sttbase")
    tokens: list[str] = []
    token_rows: list[dict[str, Any]] = []
    for item in stt_baseline_licences:
        token = ""
        if link is not None:
            synced = link.sync_licence(item["licence_key"])
            mapping = link.token_for_licence(item["licence_id"])
            if synced.get("ok") and mapping:
                token = str(mapping.get("token") or "")
                token_rows.append({"licence_id": item["licence_id"], "token_id": mapping.get("relay_token_id"),
                                   "name": mapping.get("name")})
        if not token:
            name = "lic:" + item["licence_id"]
            tid, token = store.create_token(name, 120, 60, item["licence_id"])
            token_rows.append({"licence_id": item["licence_id"], "token_id": tid, "name": name})
        tokens.append(token)
    results["meta"]["stt_tokens_minted"] = len(tokens)
    results["meta"]["stt_tokens_via_link"] = link is not None and bool(token_rows) and token_rows[0].get("name", "").startswith("lic:")

    if args.only in ("all", "stt"):
        aai.reset()
        item = await run_stt(clients, tokens, relay_ws, stream_s, local_fallback=False)
        item["upstream"] = dict(aai.stats)
        results["scenarios"]["stt_baseline"] = item
        results["mocks"]["stt_baseline_aai"] = dict(aai.stats)

        # Cap scenario: half of the tokens already used their monthly cap this month.
        cap_licences = seed_licences(licence_db, clients, "sttcap")
        cap_tokens: list[str] = []
        cap_rows: list[dict[str, Any]] = []
        for item in cap_licences:
            token = ""
            if link is not None:
                link.sync_licence(item["licence_key"])
                mapping = link.token_for_licence(item["licence_id"])
                if mapping:
                    token = str(mapping.get("token") or "")
                    cap_rows.append({"licence_id": item["licence_id"], "token_id": mapping.get("relay_token_id")})
            if not token:
                name = "lic:" + item["licence_id"]
                tid, token = store.create_token(name, 120, 60, item["licence_id"])
                cap_rows.append({"licence_id": item["licence_id"], "token_id": tid})
            cap_tokens.append(token)
        month_start, _ = relay_mod.month_bounds()
        over = clients // 2
        usage_time = min(time.time() - 120.0, max(month_start + 60.0, time.time() - 120.0))
        conn = sqlite3.connect(relay_db, timeout=15)
        try:
            for row in cap_rows[:over]:
                conn.execute(
                    "INSERT INTO usage_log(token_id, mode, started_at, ended_at, seconds, ok, error, "
                    "customer_id, session_duration_seconds) VALUES(?,?,?,?,?,?,?,?,?)",
                    (row["token_id"], "stream", usage_time, usage_time + 7200.0, 7200.0, 1, "",
                     "lic:" + row["licence_id"], 7200.0),
                )
            conn.commit()
        finally:
            conn.close()
        for label, fallback in (("stt_cap_fallback_off", False), ("stt_cap_fallback_on", True)):
            aai.reset()
            item = await run_stt(clients, cap_tokens, relay_ws, stream_s, local_fallback=fallback)
            item["upstream"] = dict(aai.stats)
            item["seeded_over_cap"] = over
            results["scenarios"][label] = item
            results["mocks"][label + "_aai"] = dict(aai.stats)

    # ---- TTS scenarios -----------------------------------------------------------
    if args.only in ("all", "tts"):
        azure_voice = "azure:en-GB-RyanNeural"
        eleven_voice = "elevenlabs:Xb7hH8MSUJpSbSDYk0k2"

        async def tts_case(name: str, voice: str, paid: Optional[str], student: Optional[str], eleven: bool,
                           fair_chars: int, fallback: bool, prefix: str) -> None:
            licences = seed_licences(licence_db, clients, name[:10])
            set_voice_env(tts_mock, paid_route=paid, student_route=student, eleven=eleven, fair_chars=fair_chars)
            av._reset_env_cache()
            av._licence_limiter._hits.clear()
            tts_mock.reset()
            case_prefix = "%s %s." % (prefix, name.replace("_", " "))
            item = await run_tts(clients, admin_http, licences, voice, case_prefix, local_fallback=fallback)
            item["upstream"] = dict(tts_mock.stats)
            results["scenarios"][name] = item
            results["mocks"][name + "_tts"] = dict(tts_mock.stats)

        prefix = "Line up runway two seven left, wind zero nine zero at five, " + ("Ops Room load test line. " * 1)
        await tts_case("tts_azure_f0_only", azure_voice, "/f0/tts", None, False, 200000, False, prefix)
        await tts_case("tts_azure_f0_only_fallback", azure_voice, "/f0/tts", None, False, 200000, True, prefix)
        await tts_case("tts_azure_f0_then_s0", azure_voice, "/s0/tts", "/f0/tts", False, 200000, False, prefix)
        await tts_case("tts_azure_s0_only", azure_voice, "/s0/tts", None, False, 200000, False, prefix)
        await tts_case("tts_elevenlabs", eleven_voice, None, None, True, 200000, False, prefix)
        await tts_case("tts_elevenlabs_cap_fallback", eleven_voice, None, None, True, 10, True, prefix)

    for server in (relay_server, admin_server):
        server.should_exit = True
    aai.stop()
    tts_mock.stop()
    try:
        store.close()
    except Exception:
        pass

    (out_dir / "loadtest_results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    (out_dir / "LOADTEST.md").write_text(to_markdown(results), encoding="utf-8")
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="OPS ROOM STT/TTS relay load test (local mocks, no cloud)")
    parser.add_argument("--clients", type=int, default=100)
    parser.add_argument("--stream-s", type=float, default=2.0)
    parser.add_argument("--tts-latency-ms", type=float, default=40.0)
    parser.add_argument("--only", choices=("all", "stt", "tts"), default="all")
    parser.add_argument("--quick", action="store_true", help="10 clients smoke run")
    parser.add_argument("--out", default="E:/tmp/stt_research/round2/loadtest")
    args = parser.parse_args()
    if args.quick:
        args.clients = 10
        args.stream_s = 1.0
    results = asyncio.run(main_async(args))
    print(json.dumps({k: v.get("outcomes") for k, v in results["scenarios"].items()}, indent=1))
    print("written to", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
