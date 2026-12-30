"""OPS ROOM Admin API -- FastAPI backend for the release administration panel.

Serves the admin.opsroom.live subdomain.  All write endpoints require a valid
GitHub OAuth JWT session.  Read endpoints are also authenticated.
"""

from __future__ import annotations

import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

import auth
import health
import releases
import analytics
import audit
import voice_admin
import pricing
import licenses
import opensky
import nms        # v0.25.60: FAA NMS-API NOTAM proxy
import openaip    # OpenAIP airspace proxy (map enrichment)
import notams     # v0.25.63: DB-backed NOTAM serving endpoints
import rainviewer   # v0.25.80: server-cached RainViewer precipitation tiles
import notam_ingest  # v0.25.63: NOTAM bulk + incremental ingestion jobs
import transcripts  # v0.25.55 (C1)
import appeals     # v0.25.55 (C4)
import discord
import community   # community flight events + leaderboard + live feed
import bug_reports  # v0.25.x: desktop app bug report ingest + admin panel
import support       # v0.25.x: website /support contact form ingest + admin review
import flightsim     # v0.25.x: flightsim.to social-proof badge stats
import analytics_umami  # v0.25.x: Umami website analytics bridge (admin panel)
import public_releases  # v0.25.x: public release history (website changelog + Discord bot)
import roadmap         # v0.26: admin-managed roadmap (public endpoint + Discord publish)
import feedback        # v0.26: public feedback/feature-request ingest + admin review
import app_licences  # v0.45: app licence activation, device binding, signed tokens
import app_sync  # round 0.48.0: cloud pilot logbook sync API
import app_live  # round 0.48.0: hidden live flight pages + public /live/<token>
import app_voice  # round 0.49.0: cloud neural voice for the first officer and cabin packs
import app_provotes  # round 0.55.0: Pro roadmap vote (one vote per licence, revocable)
import app_packs  # round 0.58.0: content packs manifest + signed Pro download URLs
import app_stripe  # round 0.58.0: Stripe Checkout for Pro + licence key delivery mail
import app_gifts  # round 5: gift Pro licences to current Discord members (prepared)
import fo_relay  # round 0.79.0: First Officer casual conversation relay (server-side key)
import app_try_voice  # round 3: public Try the first officer demo voice (rate limited, cached)
import flightwatch  # round 2026-12-30: /flightwatch live map + Ops Room opt-in
import server_admin  # round 0.80: Admin Server page (masked env keys, restarts, FreeLLMAPI usage)
import freellmapi_admin  # round 0.80 follow-up: FreeLLMAPI dashboard proxy + provider key management
import billing  # Billing page: Stripe sales (live/test apart), expenses, projections
import stt_relay_link  # Round 2: per-licence STT relay tokens (mint on Pro activation, revoke on revoke)
import stt_relay_api  # Round 2: STT caps admin routes + app /api/licence/stt-relay route

app = FastAPI(title="OPS ROOM Admin API")


# v0.25.80: the RainViewer precipitation endpoints are public, read-only,
# non-credentialed data served to the desktop app AND LAN tablets. The global
# CORS allowlist covers localhost only, so override it with a wildcard for
# this prefix. Registered after CORSMiddleware (outermost), it replaces the
# per-origin header for these routes with "*".
@app.middleware("http")
async def _rainviewer_cors(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/v1/rainviewer/"):
        response.headers["Access-Control-Allow-Origin"] = "*"
    return response


@app.on_event("startup")
async def _startup() -> None:
    """Start background tasks (transcript retention cleanup, allowlist seed)."""
    try:
        transcripts.start_cleanup_task()
    except Exception:
        pass
    try:
        notam_ingest.start_ingest_task()
    except Exception:
        pass
    try:
        rainviewer.start_tasks()
    except Exception:
        pass
    try:
        import allowlist
        allowlist.seed_from_env()
    except Exception:
        pass
    try:
        bug_reports.init_db()
    except Exception:
        pass
    try:
        support.init_db()
    except Exception:
        pass
    try:
        roadmap.init_db()
    except Exception:
        pass
    try:
        feedback.init_db()
    except Exception:
        pass
    try:
        flightwatch.start_tasks()
    except Exception:
        pass
    try:
        stt_relay_link.reconcile()
    except Exception:
        pass

# CORS (security round 2): production allows only our own domains. Local dev
# origins are added only when ADMIN_DEV_CORS is explicitly enabled.
_CORS_ORIGINS = [
    "https://admin.opsroom.live",
    "https://opsroom.live",
    "https://www.opsroom.live",
]
if os.getenv("ADMIN_DEV_CORS", "").strip().lower() in ("1", "true", "yes"):
    _CORS_ORIGINS += [
        "http://localhost:8080",
        "http://127.0.0.1:8080",
        "http://127.0.0.1:5173",
        "http://localhost:5173",
    ]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(releases.router)
app.include_router(health.router)
app.include_router(analytics.router)
app.include_router(audit.router)
app.include_router(pricing.router)
app.include_router(licenses.router)
app.include_router(opensky.router)
app.include_router(nms.router)
app.include_router(openaip.router)
app.include_router(notams.router)
app.include_router(rainviewer.router)
app.include_router(transcripts.router)
app.include_router(appeals.router)
app.include_router(discord.router)
app.include_router(community.router)
app.include_router(bug_reports.router)
app.include_router(support.router)
app.include_router(flightsim.router)
import landing_cards
app.include_router(landing_cards.router)
app.include_router(analytics_umami.router)
app.include_router(public_releases.router)
app.include_router(roadmap.router)
app.include_router(roadmap.public_router)
app.include_router(feedback.router)
app.include_router(app_licences.router)
app.include_router(app_sync.router)
app.include_router(app_live.router)
app.include_router(app_voice.router)
app.include_router(app_provotes.router)
app.include_router(app_packs.router)
app.include_router(app_stripe.router)
app.include_router(app_gifts.router)
app.include_router(fo_relay.router)
app.include_router(app_try_voice.router)
app.include_router(server_admin.router)
app.include_router(freellmapi_admin.router)
app.include_router(freellmapi_admin.dashboard_router)
app.include_router(billing.router)
app.include_router(stt_relay_api.router)
app.include_router(stt_relay_api.licence_router)
app.include_router(voice_admin.router)
app.include_router(voice_admin.public_router)
app.include_router(flightwatch.router)


@app.get("/api/ping")
async def ping():
    return {"ok": True, "service": "opsroom-admin-api"}
