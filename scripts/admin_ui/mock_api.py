#!/usr/bin/env python3
"""Mock admin API for admin UI screenshots (no real data, no network).

Listens on 127.0.0.1:8000 by default and answers every endpoint the admin SPA
calls (opsroom-website/admin/src/pages/*) with realistic fake JSON. Used by
capture.mjs so the UI can be screenshotted without OAuth login or a real
database. Never deployed; never talks to OCI.

Session: returns {"authenticated": true, ...} unless the request carries the
cookie "mock_anon=1" (capture.mjs sets that cookie for the /login screenshot).

Usage:
    python scripts/admin_ui/mock_api.py [--port 8000]
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

NOW = datetime(2026, 12, 26, 18, 30, 0, tzinfo=timezone.utc)


def iso(days_ago: float = 0, hours_ago: float = 0) -> str:
    return (NOW - timedelta(days=days_ago, hours=hours_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


# --------------------------------------------------------------------------- data

MANIFEST = {
    "latest_version": "0.25.81",
    "version": "0.25.81",
    "channel": "stable",
    "mandatory": False,
    "codename": "Skyline",
    "download_url": "/downloads/latest",
    "url": "https://opsroom.live/downloads/latest",
    "fallback_download_url": "https://github.com/OpsRoomApp/ops-room-releases/releases/latest",
    "sha256": "a5c1f0e9d4b27c3846f1a0e5d2b9c7f48a6e3d1b0c9f2e7a5d8b4c1e6f3a9d20",
    "message": "OPS ROOM v0.25.81 is available.",
    "notes": "Cloud voice, live flight page and stability fixes.",
}

CATALOG = [
    {"version": "0.25.81", "channel": "stable", "state": "published", "filename": "OPS_ROOM_v0_25_81_Public_Windows_x64.zip", "size_mb": 199.1, "sha256": "a5c1f0e9d4b27c3846f1a0e5d2b9c7f48a6e3d1b0c9f2e7a5d8b4c1e6f3a9d20", "uploaded_at": iso(1), "published_at": iso(0, 3)},
    {"version": "0.25.82", "channel": "stable", "state": "draft", "filename": "OPS_ROOM_v0_25_82_Public_Windows_x64.zip", "size_mb": 200.4, "sha256": "7e2b9f4c1d8a6e3b0c5f7a9d2e4b6c8f1a3d5e7b9c2f4a6d8e1b3c5f7a9d2e4b", "uploaded_at": iso(0, 1), "published_at": None},
    {"version": "0.25.80", "channel": "stable", "state": "archived", "filename": "OPS_ROOM_v0_25_80_Public_Windows_x64.zip", "size_mb": 198.7, "sha256": "3c8d1f5a7e2b4c6d9f0a1b3c5d7e9f2a4b6c8d0e1f3a5b7c9d2e4f6a8b0c1d3e", "uploaded_at": iso(6), "published_at": iso(6)},
    {"version": "0.25.79", "channel": "beta", "state": "testing", "filename": "OPS_ROOM_v0_25_79_Public_Windows_x64.zip", "size_mb": 197.9, "sha256": "9f1e3d5c7b2a4f6e8d0c1b3a5f7e9d2c4b6a8f0e1d3c5b7a9f2e4d6c8b0a1f3e", "uploaded_at": iso(4), "published_at": None},
]

ZIPS = [
    {"filename": "OPS_ROOM_v0_25_82_Public_Windows_x64.zip", "size_mb": 200.4, "modified": iso(0, 1)},
    {"filename": "OPS_ROOM_v0_25_81_Public_Windows_x64.zip", "size_mb": 199.1, "modified": iso(1)},
    {"filename": "OPS_ROOM_v0_25_80_Public_Windows_x64.zip", "size_mb": 198.7, "modified": iso(6)},
    {"filename": "OPS_ROOM_v0_25_79_Public_Windows_x64.zip", "size_mb": 197.9, "modified": iso(4)},
    {"filename": "OPS_ROOM_v0_25_78_Public_Windows_x64.zip", "size_mb": 197.2, "modified": iso(9)},
]

ACTIONS = [
    {"action": "publish", "result": "success", "user": "exzonom", "version": "0.25.81", "time": iso(0, 3), "filename": "OPS_ROOM_v0_25_81_Public_Windows_x64.zip"},
    {"action": "upload", "result": "success", "user": "exzonom", "version": "0.25.82", "time": iso(0, 1), "filename": "OPS_ROOM_v0_25_82_Public_Windows_x64.zip"},
    {"action": "rollback", "result": "success", "user": "exzonom", "version": "0.25.80", "time": iso(6), "filename": "OPS_ROOM_v0_25_80_Public_Windows_x64.zip"},
    {"action": "upload", "result": "failed", "user": "exzonom", "version": "0.25.81", "time": iso(1, 2), "error": "SHA256 mismatch after copy"},
]

RELEASES = {
    "manifest": MANIFEST,
    "testing_manifest": {"latest_version": "0.25.79", "version": "0.25.79", "channel": "beta", "mandatory": False, "codename": "Testflight", "download_url": "/downloads/testing/latest", "sha256": CATALOG[3]["sha256"], "notes": "Beta build."},
    "catalog": CATALOG,
    "zips": ZIPS,
    "latest_symlink": "OPS_ROOM_v0_25_81_Public_Windows_x64.zip",
    "storage_total_gb": 1.6,
    "last_actions": ACTIONS,
}

DOWNLOAD_COUNTS = {
    "total_downloads": 14832,
    "by_version": [
        {"version": "0.25.81", "downloads": 4210},
        {"version": "0.25.80", "downloads": 3975},
        {"version": "0.25.79", "downloads": 2810},
        {"version": "0.25.78", "downloads": 1960},
        {"version": "0.25.77", "downloads": 1120},
        {"version": "0.25.76", "downloads": 757},
    ],
}

NOTAM_SYNC = {
    "rows": 1284,
    "active": 942,
    "last_bulk_pull_at": iso(0, 5),
    "last_incremental_pull_at": iso(0, 0.05),
    "last_sync_error": None,
}

WEB_STATUS = {"ok": True, "configured": True, "website_id": "9d1c2b3a-4e5f-6a7b-8c9d-0e1f2a3b4c5d"}
WEB_OVERVIEW = {
    "ok": True,
    "active": 14,
    "pageviews": 24816,
    "visitors": 9140,
    "visits": 11230,
    "bounceRate": 0.41,
    "averageTime": 214,
    "totalTime": 84210,
}
WEB_ROWS = {
    "top-pages": [("Home", 9120), ("Download", 4380), ("Features", 3120), ("Documentation", 2540), ("Changelog", 1960), ("Leaderboard", 1240), ("Pricing", 980), ("Community", 760)],
    "referrers": [("Direct", 5120), ("google.com", 2210), ("flightsim.to", 1480), ("discord.com", 960), ("youtube.com", 540)],
    "browsers": [("Chrome", 6240), ("Edge", 3120), ("Firefox", 980), ("Safari", 410), ("Other", 190)],
    "devices": [("Desktop", 8940), ("Mobile", 1620), ("Tablet", 280)],
    "countries": [("United Kingdom", 2140), ("United States", 1980), ("Germany", 1120), ("Canada", 640), ("Australia", 520), ("Netherlands", 410)],
}

AUDIT_ENTRIES = [
    {"t": iso(0, 3), "action": "publish", "user": "exzonom", "version": "0.25.81", "filename": "OPS_ROOM_v0_25_81_Public_Windows_x64.zip", "result": "success", "state": "published"},
    {"t": iso(0, 1), "action": "upload", "user": "exzonom", "version": "0.25.82", "filename": "OPS_ROOM_v0_25_82_Public_Windows_x64.zip", "result": "success", "state": "draft"},
    {"t": iso(1, 2), "action": "upload", "user": "exzonom", "version": "0.25.81", "result": "failed", "error": "SHA256 mismatch after copy"},
    {"t": iso(1, 4), "action": "validate", "user": "exzonom", "version": "0.25.81", "result": "success", "state": "draft"},
    {"t": iso(4), "action": "rollback", "user": "exzonom", "version": "0.25.80", "filename": "OPS_ROOM_v0_25_80_Public_Windows_x64.zip", "result": "success", "state": "published"},
    {"t": iso(6), "action": "archive", "user": "exzonom", "version": "0.25.80", "result": "success", "state": "archived"},
    {"t": iso(9), "action": "publish", "user": "exzonom", "version": "0.25.78", "result": "success", "state": "published"},
]
AUDIT_ENTRIES = AUDIT_ENTRIES * 4  # enough rows for a populated table

DISCORD_STATUS = {
    "timestamp": iso(0, 0.02),
    "users": 1284,
    "open_tickets": 7,
    "closed_tickets": 342,
    "flights_logged": 5821,
    "beta_testers": 64,
    "bugs_reported": 128,
    "active_notams": 942,
    "announcements_sent": 38,
    "simbrief_linked": 511,
}
DISCORD_ANALYTICS = {
    "total_events": 18420,
    "command_usage": [{"command": "/brief", "count": 3120}, {"command": "/weather", "count": 2640}, {"command": "/flight", "count": 2210}, {"command": "/ticket", "count": 980}, {"command": "/leaderboard", "count": 760}, {"command": "/ping", "count": 540}],
    "active_users": [{"username": "exzonom", "actions": 312}, {"username": "captain_av", "actions": 244}, {"username": "opsroom_ops", "actions": 198}, {"username": "skyline_uk", "actions": 142}, {"username": "vatsim_pilot", "actions": 96}],
    "command_timeline": [{"day": f"Nov {28 + (i % 28):02d}", "count": 40 + (i * 37) % 160} for i in range(12)],
}
DISCORD_TICKETS = {
    "tickets": [
        {"id": 1042, "username": "skyline_uk", "priority": "Critical", "category": "Dispatch", "status": "open", "assigned_to": None, "subject": "Dispatch panel freezes on route import", "description": "When I import a flight plan longer than 20 waypoints the dispatch panel stops responding.", "channel_id": "912345678901234567", "created_at": iso(0, 2)},
        {"id": 1041, "username": "vatsim_pilot", "priority": "High", "category": "Voice", "status": "open", "assigned_to": 44812, "subject": "Cloud voice cuts out on approach", "description": "The first officer voice stops after the descent checklist on a 3 hour flight.", "channel_id": "912345678901234568", "created_at": iso(0, 5)},
        {"id": 1040, "username": "captain_av", "priority": "Medium", "category": "Install", "status": "open", "assigned_to": None, "subject": "Updater fails behind proxy", "description": "Update check times out on my work PC.", "channel_id": "912345678901234569", "created_at": iso(1)},
        {"id": 1039, "username": "captain_av", "priority": "Low", "category": "Account", "status": "closed", "assigned_to": 22001, "subject": "Activate second seat", "description": "Need to move licence to my new laptop.", "channel_id": "912345678901234570", "created_at": iso(3)},
    ],
    "bugs": [
        {"id": 318, "username": "skyline_uk", "module": "Dispatch", "version": "0.25.81", "status": "open", "subject": "NOTAM badge stays red", "description": "After the airport changes the NOTAM badge keeps the previous status.", "created_at": iso(0, 4)},
        {"id": 317, "username": "vatsim_pilot", "module": "Voice", "version": "0.25.80", "status": "closed", "subject": "Cabin chime overlaps", "description": "Boarding chime plays twice.", "created_at": iso(2)},
    ],
}
DISCORD_ANNOUNCEMENTS = [
    {"id": 38, "title": "v0.25.81 released", "content": "OPS ROOM v0.25.81 is live with cloud voice, a live flight page and stability fixes.", "channel_id": "912345678901234500", "status": "sent", "queue_status": "completed", "announced_at": iso(0, 3)},
    {"id": 37, "title": "Scheduled maintenance", "content": "The licence server will be updated on Sunday 04:00 UTC.", "channel_id": "912345678901234500", "status": "scheduled", "queue_status": "scheduled", "scheduled_at": iso(-1)},
    {"id": 36, "title": "Community flight night", "content": "Join the Friday VATSIM group flight from EGLL to EHAM.", "channel_id": "912345678901234500", "status": "sent", "queue_status": "completed", "announced_at": iso(5)},
]
PENDING_ACTIONS = {
    "counts": {"pending": 2, "scheduled": 1, "processing": 1, "completed": 41, "failed": 0},
    "actions": [
        {"id": 51, "action_type": "discord_announcement", "status": "scheduled", "attempts": 0, "created_at": iso(-1)},
        {"id": 50, "action_type": "moderation_reverse", "status": "pending", "attempts": 0, "created_at": iso(0, 1)},
        {"id": 49, "action_type": "role_sync", "status": "processing", "attempts": 1, "created_at": iso(0, 0.1)},
        {"id": 48, "action_type": "discord_announcement", "status": "completed", "attempts": 1, "created_at": iso(0, 3)},
        {"id": 47, "action_type": "discord_announcement", "status": "completed", "attempts": 1, "created_at": iso(5)},
    ],
}
TICKET_ANALYTICS = {
    "volume_by_day": [{"day": f"Dec {13 + (i % 14):02d}", "count": 3 + (i * 5) % 11} for i in range(14)],
    "avg_time_to_claim_minutes": 18.5,
    "avg_time_to_close_minutes": 142.0,
    "closed_with_reason": 308,
    "volume_by_priority": {"Critical": 6, "High": 24, "Medium": 81, "Low": 43},
}
MOD_CASES = {
    "total": 6,
    "cases": [
        {"id": 201, "action_type": "timeout", "user_id": 91001, "moderator_id": 22001, "active": True, "reason": "Repeated spam in arrivals channel", "created_at": iso(0, 2), "expires_at": iso(-1)},
        {"id": 200, "action_type": "warn", "user_id": 91002, "moderator_id": 22001, "active": False, "reason": "Off-topic in support", "created_at": iso(1), "expires_at": None},
        {"id": 199, "action_type": "ban", "user_id": 91003, "moderator_id": 44812, "active": True, "reason": "Scam link", "created_at": iso(4), "expires_at": None},
        {"id": 198, "action_type": "timeout", "user_id": 91004, "moderator_id": 44812, "active": False, "reason": "Excessive mentions", "created_at": iso(7), "expires_at": None},
        {"id": 197, "action_type": "warn", "user_id": 91005, "moderator_id": 22001, "active": False, "reason": "Caps abuse", "created_at": iso(9), "expires_at": None},
    ],
}
AUTOMOD = {
    "rules": [
        {"rule_key": "spam", "enabled": True, "action": "warn", "threshold": 5},
        {"rule_key": "excessive_mentions", "enabled": True, "action": "timeout", "threshold": 8},
        {"rule_key": "excessive_caps", "enabled": False, "action": "delete", "threshold": 0.7},
        {"rule_key": "invite_links", "enabled": True, "action": "delete", "threshold": None},
    ]
}
APPEALS = {
    "appeals": [
        {"id": 14, "user_id": 91003, "username": "skyline_uk", "statement": "My account was used by a friend, I did not post the link.", "status": "pending", "resolution": "", "created_at": iso(0, 6), "reviewed_at": None},
        {"id": 13, "user_id": 91001, "username": "vatsim_pilot", "statement": "I did not spam, the messages were a Network error.", "status": "pending", "resolution": "", "created_at": iso(1)},
        {"id": 12, "user_id": 91004, "username": "captain_av", "statement": "Sorry about the mentions, I misclicked.", "status": "approved", "resolution": "Timeout removed after review.", "created_at": iso(5), "reviewed_at": iso(4)},
    ]
}
ALLOWLIST = {
    "entries": [
        {"provider": "github", "identifier": "exzonom", "display": "Owner", "added_at": iso(30)},
        {"provider": "discord", "identifier": "220010203040506070", "display": "exzonom", "added_at": iso(30)},
        {"provider": "discord", "identifier": "448120304050607080", "display": "Ops Control", "added_at": iso(20)},
    ]
}
BETA_TESTERS = [
    {"discord_id": "220010203040506070", "username": "exzonom", "display_name": "exzonom", "beta_status": True, "simulator": "MSFS 2024", "network": "VATSIM", "opsroom_version": "0.25.81"},
    {"discord_id": "910010203040506070", "username": "skyline_uk", "display_name": "Skyline UK", "beta_status": True, "simulator": "MSFS 2020", "network": "VATSIM", "opsroom_version": "0.25.81"},
    {"discord_id": "910020304050607080", "username": "captain_av", "display_name": "Captain AV", "beta_status": False, "simulator": "MSFS 2024", "network": "Offline", "opsroom_version": "0.25.80"},
    {"discord_id": "910030405060708090", "username": "vatsim_pilot", "display_name": "VATSIM Pilot", "beta_status": True, "simulator": "MSFS 2020", "network": "VATSIM", "opsroom_version": "0.25.81"},
]
DISCORD_USERS = BETA_TESTERS + [
    {"discord_id": "910040506070809010", "username": "opsroom_ops", "display_name": "OPS ROOM Ops", "beta_status": False, "simulator": "MSFS 2024", "network": "VATSIM", "is_active": True, "opsroom_version": "0.25.81"},
]
DISCORD_USER_PROFILE = {
    **DISCORD_USERS[1],
    "is_active": True,
    "first_joined": iso(120),
    "last_seen": iso(0, 2),
    "flights_logged": 142,
    "simbrief": {"username": "skyline_uk"},
    "recent_tickets": [{"id": 1042, "subject": "Dispatch panel freezes on route import", "status": "open"}],
}
AUDIT_TYPES = [{"event_type": t, "count": c} for t, c in [("command", 3120), ("ticket_created", 342), ("ticket_closed", 337), ("join", 128), ("bug", 128), ("announce", 38), ("error", 12)]]
DISCORD_AUDIT_LOGS = {
    "total": 4126,
    "offset": 0,
    "limit": 50,
    "events": [
        {"id": 9401, "event_type": "command", "user_id": "910010203040506070", "username": "skyline_uk", "guild_id": "1", "channel_id": "2", "detail": "/brief EGLL EHAM", "created_at": iso(0, 0.2)},
        {"id": 9400, "event_type": "ticket_closed", "user_id": "220010203040506070", "username": "exzonom", "guild_id": "1", "channel_id": "3", "detail": "Ticket #1039 closed: activation moved", "created_at": iso(0, 0.4)},
        {"id": 9399, "event_type": "ticket_claimed", "user_id": "448120304050607080", "username": "Ops Control", "guild_id": "1", "channel_id": "3", "detail": "Ticket #1041 claimed", "created_at": iso(0, 5)},
        {"id": 9398, "event_type": "announce", "user_id": "220010203040506070", "username": "exzonom", "guild_id": "1", "channel_id": "4", "detail": "Announcement #38 sent", "created_at": iso(0, 6)},
        {"id": 9397, "event_type": "join", "user_id": "910030405060708090", "username": "vatsim_pilot", "guild_id": "1", "channel_id": "5", "detail": "Joined the guild", "created_at": iso(1)},
        {"id": 9396, "event_type": "bug", "user_id": "910010203040506070", "username": "skyline_uk", "guild_id": "1", "channel_id": "6", "detail": "Bug report #318: NOTAM badge stays red", "created_at": iso(1, 2)},
        {"id": 9395, "event_type": "error", "user_id": "448120304050607080", "username": "Ops Control", "guild_id": "1", "channel_id": "7", "detail": "admin-api unreachable (timeout)", "created_at": iso(2)},
        {"id": 9394, "event_type": "command", "user_id": "910020304050607080", "username": "captain_av", "guild_id": "1", "channel_id": "2", "detail": "/weather EGLL", "created_at": iso(2, 3)},
    ],
}
BUG_ITEMS = [
    {"report_id": "BR-000318", "received_at": iso(0, 4), "status": "new", "version": "0.25.81", "build": "rc4", "codename": "Skyline", "module": "Dispatch", "aircraft": "A320neo", "airport": "EGLL", "contact": "skyline_uk", "user_description": "NOTAM badge stays red after the airport changes.", "diagnosticsIncluded": True, "zip_filename": "BR-000318.zip", "zip_size_bytes": 2481000, "timestamp_utc": iso(0, 4), "simulator": "MSFS 2024", "route": "EGLL-EHAM", "addons": "GSX Pro, Fenix A320", "error_summary": "KeyError: 'notam_status'", "integration_summary": "VATSIM connected", "expected_result": "Badge updates to the current airport status.", "steps_to_reproduce": "1. Open Dispatch\n2. Change airport\n3. Check badge", "report_text": "OPS ROOM Bug Report\nReport ID: BR-000318\nModule: Dispatch\n...", "notes": ""},
    {"report_id": "BR-000317", "received_at": iso(1), "status": "open", "version": "0.25.80", "build": "rc3", "codename": "Horizon", "module": "Voice", "aircraft": "B738", "airport": "EHAM", "contact": "vatsim_pilot", "user_description": "Cabin chime plays twice during boarding.", "diagnosticsIncluded": False, "timestamp_utc": iso(1), "simulator": "MSFS 2020", "route": "EHAM-EDDF", "addons": "PMDG 737", "error_summary": "", "integration_summary": "VATSIM connected", "expected_result": "One chime.", "steps_to_reproduce": "1. Start boarding", "report_text": "OPS ROOM Bug Report\nReport ID: BR-000317", "notes": "Reproduced on second flight."},
    {"report_id": "BR-000316", "received_at": iso(2), "status": "closed", "version": "0.25.79", "build": "rc2", "codename": "Horizon", "module": "Updater", "aircraft": "", "airport": "", "contact": "captain_av", "user_description": "Updater fails behind a proxy.", "diagnosticsIncluded": True, "zip_filename": "BR-000316.zip", "zip_size_bytes": 812400, "timestamp_utc": iso(2), "simulator": "MSFS 2024", "route": "", "addons": "", "error_summary": "ReadTimeout", "integration_summary": "Offline", "expected_result": "Update check completes.", "steps_to_reproduce": "1. Open updater", "report_text": "OPS ROOM Bug Report\nReport ID: BR-000316", "notes": "Proxy issue, closed."},
    {"report_id": "BR-000315", "received_at": iso(3), "status": "new", "version": "0.25.81", "build": "rc4", "codename": "Skyline", "module": "Charts", "aircraft": "A330", "airport": "KJFK", "contact": "opsroom_ops", "user_description": "Chart pins reset after restart.", "diagnosticsIncluded": False, "timestamp_utc": iso(3), "simulator": "MSFS 2024", "route": "KJFK-KBOS", "addons": "A330-900", "error_summary": "", "integration_summary": "VATSIM connected", "expected_result": "Pins persist.", "steps_to_reproduce": "1. Pin chart\n2. Restart", "report_text": "OPS ROOM Bug Report\nReport ID: BR-000315", "notes": ""},
]
BUG_COUNTS = {"new": 2, "open": 1, "closed": 1, "total": 4}
FEEDBACK_ITEMS = [
    {"id": "FB-0042", "kind": "feature", "status": "new", "title": "Add a dark map style for night flights", "description": "A night-friendly chart/map style would reduce glare in the cockpit.", "source": "website", "contact": "pilot@example.com", "received_at": iso(0, 3), "notes": ""},
    {"id": "FB-0041", "kind": "bug", "status": "accepted", "title": "Briefing text overlaps on 4K displays", "description": "At 200% scaling the OFP summary overlaps the weather card.", "source": "discord", "contact": "skyline_uk", "received_at": iso(1), "notes": "Logged for 0.26."},
    {"id": "FB-0040", "kind": "idea", "status": "planned", "title": "Remember last used callsign", "description": "Prefill the callsign from the last flight.", "source": "website", "contact": "", "received_at": iso(2), "notes": "In the 0.26 backlog."},
    {"id": "FB-0039", "kind": "feature", "status": "open", "title": "Voice pack for regional accents", "description": "More regional voices for ground and cabin.", "source": "discord", "contact": "vatsim_pilot", "received_at": iso(4), "notes": ""},
    {"id": "FB-0038", "kind": "bug", "status": "closed", "title": "Download button links to old version", "description": "Cached page showed the old release.", "source": "website", "contact": "captain_av", "received_at": iso(6), "notes": "Fixed in 0.25.81."},
]
FEEDBACK_COUNTS = {"new": 1, "open": 1, "accepted": 1, "planned": 1, "closed": 1, "total": 5}
SUPPORT_ITEMS = [
    {"id": "SUP-00214", "received_at": iso(0, 2), "status": "new", "name": "Alex Turner", "email": "alex@example.com", "subject": "Licence transfer to new PC", "message": "I built a new PC and need to move my Pro seat.", "source_ip": "203.0.113.24", "notes": ""},
    {"id": "SUP-00213", "received_at": iso(0, 7), "status": "open", "name": "M. Weber", "email": "m.weber@example.com", "subject": "Updater blocked by firewall", "message": "OPS ROOM cannot check for updates at my airline.", "source_ip": "198.51.100.12", "notes": "Asked for proxy details."},
    {"id": "SUP-00212", "received_at": iso(1), "status": "closed", "name": "J. Smith", "email": "js@example.com", "subject": "Download link returns 404", "message": "The latest ZIP link did not work.", "source_ip": "192.0.2.40", "notes": "Resolved, cache issue."},
    {"id": "SUP-00211", "received_at": iso(2), "status": "new", "name": "K. Tanaka", "email": "k.tanaka@example.com", "subject": "Cloud voice not available", "message": "The Pro voice option is greyed out after activation.", "source_ip": "203.0.113.88", "notes": ""},
]
SUPPORT_COUNTS = {"new": 2, "open": 1, "closed": 1, "total": 4}
HEALTH = {
    "healthy": True,
    "passed": 9,
    "total": 9,
    "failed": 0,
    "checks": [
        {"name": "update_manifest", "status": "PASS", "detail": {"version": "0.25.81", "channel": "stable"}},
        {"name": "latest_symlink", "status": "PASS", "detail": {"target": "OPS_ROOM_v0_25_81_Public_Windows_x64.zip"}},
        {"name": "latest_zip", "status": "PASS", "detail": {"size_mb": 199.1}},
        {"name": "sha256_format", "status": "PASS", "detail": {}},
        {"name": "downloads_dir", "status": "PASS", "detail": {"zip_count": 5}},
        {"name": "admin_api_db", "status": "PASS", "detail": {"ok": True}},
        {"name": "bot_database", "status": "PASS", "detail": {"open_tickets": 7}},
        {"name": "notams_db", "status": "PASS", "detail": {"rows": 1284}},
        {"name": "umami_bridge", "status": "PASS", "detail": {"configured": True}},
    ],
}
DIAG = {
    "production_manifest": MANIFEST,
    "live_manifest_fetch": {"status": "PASS", "data": MANIFEST},
    "releases_directory": {"path": "/opt/opsroom-releases", "exists": True, "zip_count": 5, "zips": [z["filename"] for z in ZIPS]},
    "testing_manifest": RELEASES["testing_manifest"],
    "latest_symlink_target": "OPS_ROOM_v0_25_81_Public_Windows_x64.zip",
}
SYSTEM_HEALTH = {
    "all_online": True,
    "checked_at": iso(0, 0.01),
    "services": [
        {"name": "Public website (opsroom.live)", "online": True, "response_ms": 84},
        {"name": "Update manifest (/api/update.json)", "online": True, "response_ms": 61},
        {"name": "Download redirect (/downloads/latest)", "online": True, "response_ms": 74},
        {"name": "Admin API (/api/ping)", "online": True, "response_ms": 12},
        {"name": "Discord bot", "online": True, "response_ms": 45},
    ],
}
LICENSES = {
    "licenses": [
        {"key": "OR-7K2M-9QXA-4T1P-8WND", "tier": "pro", "status": "active", "email": "", "issued_at": iso(30), "expires_at": iso(-335), "notes": "Founder"},
        {"key": "OR-3H8F-2ZCV-6L0R-5JYE", "tier": "pro", "status": "active", "email": "pilot@example.com", "issued_at": iso(20), "expires_at": iso(-345), "notes": "Beta sale"},
        {"key": "OR-9D4P-1NMB-7XQF-2TKU", "tier": "pro", "status": "active", "email": "skyline@example.com", "issued_at": iso(14), "expires_at": iso(-351), "notes": ""},
        {"key": "OR-5G6T-8RVA-3SXC-9ZLH", "tier": "pro", "status": "expired", "email": "captain@example.com", "issued_at": iso(400), "expires_at": iso(35), "notes": "Renewal due"},
        {"key": "OR-2B7N-0WQE-6YMD-4RHV", "tier": "enterprise", "status": "revoked", "email": "", "issued_at": iso(60), "expires_at": iso(-305), "notes": "Chargeback"},
    ]
}
PRICING = {
    "tiers": [
        {"id": "pro-once", "name": "Pro", "type": "one-time", "price": "29.99", "features": ["Cloud voice", "Live flight page", "Cloud logbook sync", "Pro roadmap votes"]},
        {"id": "pro-year", "name": "Pro Annual", "type": "subscription", "price": "19.99", "features": ["Cloud voice", "Live flight page", "Cloud logbook sync", "Pro roadmap votes", "Priority support"]},
        {"id": "free", "name": "Free", "type": "free", "price": "0.00", "features": ["All VATSIM features", "Local logbook", "Local voice"]},
    ]
}
ROADMAP = {
    "ok": True,
    "current_sprint": "v0.26 Development",
    "revision": 7,
    "items": [
        {"id": 11, "title": "Interactive EFB app for MSFS", "status": "in_progress", "sprint": "v0.26", "sort_order": 1},
        {"id": 12, "title": "Shared crew flights", "status": "in_progress", "sprint": "v0.26", "sort_order": 2},
        {"id": 13, "title": "Custom cabin announcements editor", "status": "planned", "sprint": "v0.26", "sort_order": 3},
        {"id": 14, "title": "Third-party traffic callsigns in voice", "status": "planned", "sprint": "", "sort_order": 4},
        {"id": 15, "title": "Community landing leaderboard seasons", "status": "planned", "sprint": "", "sort_order": 5},
        {"id": 10, "title": "Cloud neural voice packs", "status": "completed", "sprint": "v0.25", "sort_order": 1},
        {"id": 9, "title": "Live flight page for streamers", "status": "completed", "sprint": "v0.25", "sort_order": 2},
        {"id": 8, "title": "Cloud logbook sync", "status": "completed", "sprint": "v0.25", "sort_order": 3},
    ],
}


# --------------------------------------------------------------------------- handler

def match_cookie(header: str | None, name: str) -> str | None:
    for part in (header or "").split(";"):
        k, _, v = part.strip().partition("=")
        if k == name:
            return v
    return None


class Handler(BaseHTTPRequestHandler):
    server_version = "OPSRoomAdminMock/1.0"

    def log_message(self, fmt, *args):  # quiet
        pass

    def _send(self, status: int, payload) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _query(self) -> dict:
        return parse_qs(urlparse(self.path).query)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Allow", "GET, POST, PUT, DELETE, OPTIONS")
        self.end_headers()

    def do_POST(self):
        self._read_body()
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path == "/api/releases/publish":
            self._send(200, {"ok": True})
        elif path.startswith("/api/releases/state/"):
            self._send(200, {"ok": True})
        elif path.startswith("/api/releases/rollback/"):
            self._send(200, {"ok": True})
        elif path == "/api/discord/announcement":
            self._send(200, {"ok": True, "id": 77})
        elif path == "/api/v1/roadmap/publish":
            self._send(200, {"ok": True, "queued": True, "queue_id": 41})
        elif path.startswith("/api/licenses/") or path.startswith("/api/pricing"):
            self._send(200, {"ok": True, "licenses": LICENSES["licenses"], "tiers": PRICING["tiers"]})
        else:
            self._send(200, {"ok": True})

    do_PUT = do_POST
    do_DELETE = do_POST
    do_PATCH = do_POST

    def _read_body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 0:
                self.rfile.read(min(length, 1024 * 1024))
        except Exception:
            pass

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        q = parse_qs(parsed.query)

        # --- auth
        if path == "/api/auth/session":
            if match_cookie(self.headers.get("Cookie"), "mock_anon") == "1":
                self._send(200, {"authenticated": False})
            else:
                self._send(200, {"authenticated": True, "username": "exzonom", "avatar": None, "provider": "github"})
            return
        if path == "/api/auth/logout":
            self._send(200, {"ok": True})
            return

        # --- releases / dashboard
        if path == "/api/releases":
            return self._send(200, RELEASES)
        if path == "/api/analytics/counts":
            return self._send(200, DOWNLOAD_COUNTS)
        if path == "/api/v1/notams/sync/status":
            return self._send(200, NOTAM_SYNC)

        # --- analytics
        if path == "/api/analytics/web/status":
            return self._send(200, WEB_STATUS)
        if path == "/api/analytics/web/overview":
            return self._send(200, WEB_OVERVIEW)
        if path.startswith("/api/analytics/web/"):
            key = path.rsplit("/", 1)[-1]
            rows = WEB_ROWS.get(key, [])
            return self._send(200, {"ok": True, "rows": [{"label": l, "value": v} for l, v in rows]})

        # --- audit
        if path == "/api/audit":
            limit = int((q.get("limit") or ["50"])[0])
            return self._send(200, {"entries": AUDIT_ENTRIES[:limit]})

        # --- discord
        if path == "/api/discord/status":
            return self._send(200, DISCORD_STATUS)
        if path == "/api/discord/analytics":
            return self._send(200, DISCORD_ANALYTICS)
        if path == "/api/discord/analytics/tickets":
            return self._send(200, TICKET_ANALYTICS)
        if path == "/api/discord/tickets":
            return self._send(200, DISCORD_TICKETS)
        if path == "/api/discord/announcements":
            return self._send(200, DISCORD_ANNOUNCEMENTS)
        if path == "/api/discord/pending-actions":
            return self._send(200, PENDING_ACTIONS)
        if path == "/api/discord/moderation-cases":
            return self._send(200, MOD_CASES)
        if path == "/api/discord/automod-config":
            return self._send(200, AUTOMOD)
        if path == "/api/discord/appeals":
            return self._send(200, APPEALS)
        if path == "/api/discord/staff-allowlist":
            return self._send(200, ALLOWLIST)
        if path == "/api/discord/beta-testers":
            return self._send(200, BETA_TESTERS)
        if path == "/api/discord/audit-logs/types":
            return self._send(200, AUDIT_TYPES)
        if path == "/api/discord/audit-logs":
            return self._send(200, DISCORD_AUDIT_LOGS)
        if path == "/api/discord/users":
            return self._send(200, DISCORD_USERS)
        if path.startswith("/api/discord/users/"):
            return self._send(200, DISCORD_USER_PROFILE)

        # --- bug reports
        if path == "/api/v1/bug-reports":
            return self._send(200, {"items": BUG_ITEMS, "total": BUG_COUNTS["total"]})
        if path == "/api/v1/bug-reports/stats":
            return self._send(200, {"ok": True, "counts": BUG_COUNTS})
        if path.startswith("/api/v1/bug-reports/"):
            rid = path.split("/")[-1]
            item = next((b for b in BUG_ITEMS if b["report_id"] == rid), BUG_ITEMS[0])
            return self._send(200, {"item": item})

        # --- feedback
        if path == "/api/v1/feedback":
            return self._send(200, {"items": FEEDBACK_ITEMS, "total": FEEDBACK_COUNTS["total"]})
        if path == "/api/v1/feedback/stats":
            return self._send(200, {"ok": True, "counts": FEEDBACK_COUNTS})
        if path.startswith("/api/v1/feedback/"):
            fid = path.split("/")[-1]
            item = next((f for f in FEEDBACK_ITEMS if f["id"] == fid), FEEDBACK_ITEMS[0])
            return self._send(200, {"item": item})

        # --- support requests
        if path == "/api/v1/support":
            return self._send(200, {"items": SUPPORT_ITEMS, "total": SUPPORT_COUNTS["total"]})
        if path == "/api/v1/support/stats":
            return self._send(200, {"ok": True, "counts": SUPPORT_COUNTS})
        if path.startswith("/api/v1/support/"):
            sid = path.split("/")[-1]
            item = next((s for s in SUPPORT_ITEMS if s["id"] == sid), SUPPORT_ITEMS[0])
            return self._send(200, {"item": item})

        # --- health / support tools
        if path == "/api/health":
            return self._send(200, HEALTH)
        if path == "/api/health/diagnostics":
            return self._send(200, DIAG)
        if path == "/api/health/system":
            return self._send(200, SYSTEM_HEALTH)

        # --- licensing / pricing / roadmap
        if path == "/api/licenses":
            return self._send(200, LICENSES)
        if path == "/api/pricing":
            return self._send(200, PRICING)
        if path == "/api/v1/roadmap":
            return self._send(200, ROADMAP)

        # --- ping / unknown: generic ok so no page crashes
        if path == "/api/ping":
            return self._send(200, {"ok": True})
        return self._send(200, {"ok": True})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"admin mock API on http://127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
