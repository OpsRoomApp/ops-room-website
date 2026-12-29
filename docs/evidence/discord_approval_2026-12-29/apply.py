#!/usr/bin/env python3
"""Apply the owner-approved Discord changes from the 2026-12-29 audit.

Scope (approved only): items 1, 5, 7, 9, 10, 13, 14, 15, 16, 17, 20.
Item 22 is inspection only (server-hub). Items 2, 11, 12 stay on hold.
Items 3, 4, 6, 8, 18, 19, 21 are NOT changed.

Runs on OCI; reads DISCORD_TOKEN and GUILD_ID from /opt/ops-control-bot/.env.
Never prints the token.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request

API = "https://discord.com/api/v10"
ENV_PATH = "/opt/ops-control-bot/.env"

GUILD_ID = "1522060678113001473"
EVERYONE_ID = GUILD_ID
OPS_CONTROL_ROLE = "1532786008926589008"
PRO_ROLE = "1586740511526359091"
ANNOUNCEMENTS_CHANNEL = "1522225431242080377"
BETA_FEEDBACK_CHANNEL = "1522235025712742471"
DOWNLOADS_CHANNEL = "1522225534514499724"
DOWNLOADS_MESSAGE = "1538176370583142453"
SUBMIT_TICKET_CHANNEL = "1522225886282121447"
STRAY_MESSAGE = "1586774402727411763"
TICKET_PANEL_MESSAGE = "1532857311293604024"
CHOOSE_ROLES_CHANNEL = "1532758789223219282"
CHOOSE_ROLES_MESSAGE = "1537244010836394055"
RULES_CHANNEL = "1522225386719809718"
RULES_MESSAGE = "1537211822011191326"
VERIFY_CHANNEL = "1536723890259099839"
VERIFY_MESSAGE = "1536772819843686501"
ONBOARDING_PROMPT = "1533080319370989680"
SERVER_HUB_CHANNEL = "1568039830376419361"
VIEW_CHANNEL = 1 << 10

DESCRIPTION = (
    "OPS ROOM | Operations Centre. Flight simulation operations tools "
    "for MSFS 2020, MSFS 2024 and X-Plane 12."
)

# Final role order, top to bottom (ids). @everyone stays at position 0.
ROLE_ORDER = [
    "1522236548005892196",  # Operations Director
    OPS_CONTROL_ROLE,       # OPS CONTROL
    "1522239628298424430",  # System Admin
    "1522239714164478033",  # Developer
    "1522240043685646348",  # Beta Coordinator
    "1522239890597740544",  # Moderator
    "1522239775099322459",  # Support Dispatch
    "1532760666233110749",  # separator
    "1522240977979576351",  # Content Creator
    "1522241111798841486",  # Supporter
    "1532761317876961400",  # Server Booster
    "1522240748420989169",  # Verified Tester
    "1522240651368992918",  # Public Beta
    "1522240839806488586",  # Contributor
    PRO_ROLE,               # Pro
    "1586775033559257159",  # Now Flying
    "1586775040102244493",  # Butter
    "1586775041352138867",  # Photographer of the Week
    "1532769094011588850",  # Member
    "1532760785137303663",  # separator
    "1522242332051902495",  # MSFS 2020
    "1522242451816054814",  # MSFS 2024
    # X-Plane 12 goes here (new id)
    "1522243082488385556",  # VATSIM Pilot
    "1522243190709682266",  # Streamer
    "1532761035302502460",  # separator
    "1522243311417426045",  # Dispatch
    "1522333693014839296",  # Briefing
    "1522333870526169221",  # VATSIM FIDS
    "1522334694484738130",  # Ground Control
    "1522334774746812558",  # Performance
    "1522334893349015752",  # Camera and Charts
    "1522335128137891892",  # OBS Tools
    "1522335332140454069",  # Live Map
]

# Self-role rows: (label, role id or "XPLANE", style). Styles: 1 primary,
# 2 secondary, 3 success. custom_id = role:id:<id>.
SELF_ROLE_ROWS = [
    [
        ("MSFS 2020", "1522242332051902495", 1),
        ("MSFS 2024", "1522242451816054814", 1),
        ("X-Plane 12", "XPLANE", 1),
        ("VATSIM Pilot", "1522243082488385556", 3),
    ],
    [
        ("OBS Tools", "1522335128137891892", 2),
        ("Camera and Charts", "1522334893349015752", 2),
        ("Performance", "1522334774746812558", 2),
        ("Ground Control", "1522334694484738130", 2),
    ],
    [
        ("VATSIM FIDS", "1522333870526169221", 2),
        ("Briefing", "1522333693014839296", 2),
        ("Dispatch", "1522243311417426045", 2),
        ("Live Map", "1522335332140454069", 2),
    ],
]
CHOOSER_TITLE = "OPS ROOM | Choose Your Roles"
CHOOSER_DESCRIPTION = (
    "**Choose your roles**\n"
    "Pick any role below. Click it again to remove it.\n\n"
    "**Simulator**\n"
    "MSFS 2020  ·  MSFS 2024  ·  X-Plane 12\n\n"
    "**Network**\n"
    "VATSIM Pilot\n\n"
    "**Modules**\n"
    "OBS Tools  ·  Camera and Charts  ·  Performance  ·  Ground Control\n"
    "VATSIM FIDS  ·  Briefing  ·  Dispatch  ·  Live Map"
)
CHOOSER_FOOTER = "OPS ROOM | Operations Centre"

PINS = [
    (RULES_CHANNEL, RULES_MESSAGE, "rules"),
    (VERIFY_CHANNEL, VERIFY_MESSAGE, "verification"),
    (CHOOSE_ROLES_CHANNEL, CHOOSE_ROLES_MESSAGE, "choose-roles"),
    (SUBMIT_TICKET_CHANNEL, TICKET_PANEL_MESSAGE, "submit-ticket panel"),
    (DOWNLOADS_CHANNEL, DOWNLOADS_MESSAGE, "downloads"),
]


def load_env(path: str) -> dict:
    out = {}
    with open(path, "r", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip().strip('"').strip("'")
    return out


_ENV = load_env(ENV_PATH)
TOKEN = _ENV["DISCORD_TOKEN"]
GUILD = _ENV.get("GUILD_ID", GUILD_ID)


def api(method: str, path: str, body=None, ok=(200, 201, 204)):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method)
    req.add_header("Authorization", "Bot " + TOKEN)
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", "DiscordBot (https://opsroom.live, 1.0)")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            if resp.status not in ok:
                raise RuntimeError(f"Discord API {method} {path} -> HTTP {resp.status}")
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")
        raise RuntimeError(f"Discord API {method} {path} -> HTTP {exc.code}: {detail}") from exc


def ow_payload(overwrites):
    return [
        {
            "id": str(o["id"]),
            "type": int(o.get("type", 0)),
            "allow": str(o.get("allow", 0)),
            "deny": str(o.get("deny", 0)),
        }
        for o in overwrites or []
    ]


def snapshot() -> dict:
    guild = api("GET", f"/guilds/{GUILD}")
    roles = api("GET", f"/guilds/{GUILD}/roles")
    channels = api("GET", f"/guilds/{GUILD}/channels")
    onboarding = api("GET", f"/guilds/{GUILD}/onboarding")
    server_hub = api("GET", f"/channels/{SERVER_HUB_CHANNEL}")
    dl = api("GET", f"/channels/{DOWNLOADS_CHANNEL}/messages/{DOWNLOADS_MESSAGE}")
    chooser = api("GET", f"/channels/{CHOOSE_ROLES_CHANNEL}/messages/{CHOOSE_ROLES_MESSAGE}")
    pins = {}
    for cid, mid, label in PINS:
        m = api("GET", f"/channels/{cid}/messages/{mid}")
        pins[label] = {"channel_id": cid, "message_id": mid, "pinned": bool(m.get("pinned"))}
    return {
        "captured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "guild": {
            k: guild.get(k)
            for k in (
                "id", "name", "description", "verification_level", "mfa_level",
                "public_updates_channel_id", "safety_alerts_channel_id",
                "rules_channel_id", "system_channel_id",
            )
        },
        "roles": [
            {
                "id": str(r["id"]), "name": r["name"], "position": r.get("position"),
                "color": r.get("color"), "hoist": r.get("hoist"),
                "mentionable": r.get("mentionable"), "managed": r.get("managed"),
                "permissions": str(r.get("permissions", "0")),
            }
            for r in sorted(roles, key=lambda r: r.get("position", 0), reverse=True)
        ],
        "channels": [
            {
                "id": str(c["id"]), "name": c.get("name"), "type": c.get("type"),
                "parent_id": c.get("parent_id"), "position": c.get("position"),
                "topic": c.get("topic"),
                "permission_overwrites": c.get("permission_overwrites", []),
            }
            for c in sorted(channels, key=lambda c: (c.get("type", 0), c.get("position", 0)))
        ],
        "onboarding": onboarding,
        "server_hub": {
            "id": server_hub.get("id"), "name": server_hub.get("name"),
            "type": server_hub.get("type"), "parent_id": server_hub.get("parent_id"),
            "position": server_hub.get("position"), "flags": server_hub.get("flags"),
            "permission_overwrites": server_hub.get("permission_overwrites", []),
            "thread_metadata": server_hub.get("thread_metadata"),
        },
        "downloads_message": {
            "id": dl.get("id"),
            "embeds": dl.get("embeds", []),
        },
        "chooser_message": {
            "id": chooser.get("id"),
            "embeds": chooser.get("embeds", []),
            "components": chooser.get("components", []),
        },
        "pins": pins,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--before-out")
    parser.add_argument("--after-out")
    args = parser.parse_args()

    before = snapshot()
    if args.before_out:
        with open(args.before_out, "w", encoding="utf-8") as fh:
            json.dump(before, fh, indent=1, ensure_ascii=False)
    print("before snapshot captured")

    # --- 1. X-Plane 12 role ------------------------------------------------
    roles = api("GET", f"/guilds/{GUILD}/roles")
    xp = next((r for r in roles if r.get("name") == "X-Plane 12"), None)
    if xp is None:
        xp = api(
            "POST",
            f"/guilds/{GUILD}/roles",
            {
                "name": "X-Plane 12",
                "permissions": "0",
                "color": 0x3B82F6,
                "hoist": False,
                "mentionable": False,
            },
        )
        print(f"created role X-Plane 12 id={xp['id']}")
    else:
        print(f"role X-Plane 12 already exists id={xp['id']}")
        api(
            "PATCH",
            f"/guilds/{GUILD}/roles/{xp['id']}",
            {"color": 0x3B82F6, "hoist": False, "mentionable": False},
        )
    xp_id = str(xp["id"])

    # --- 7. OPS CONTROL: keep Administrator, set not mentionable -----------
    # OPS CONTROL is the bot's own top role (managed). Discord returns 403
    # Missing Permissions when the bot tries to edit its own role, so this
    # one change must be done by the owner in Server Settings > Roles.
    # We do not touch its permissions: Administrator stays.
    ops_control_editable = False
    try:
        api("PATCH", f"/guilds/{GUILD}/roles/{OPS_CONTROL_ROLE}", {"mentionable": False})
        ops_control_editable = True
        print("OPS CONTROL: mentionable=false, permissions kept")
    except RuntimeError as exc:
        if "403" in str(exc):
            print("OPS CONTROL: cannot edit (bot's own top role, 403); owner must toggle in UI")
        else:
            raise

    # --- 9. Pro: set not mentionable ---------------------------------------
    api("PATCH", f"/guilds/{GUILD}/roles/{PRO_ROLE}", {"mentionable": False})
    print("Pro: mentionable=false")

    # --- 9. Role positions: Pro + cosmetic roles above Member --------------
    # Operations Director (29) and OPS CONTROL (28) stay as they are; the bot
    # cannot move roles at or above its own role. Roles below them are packed
    # into positions 27..1 (ties at 1 are normal, as before).
    order = list(ROLE_ORDER)
    if xp_id not in order:
        order.insert(order.index("1522242451816054814") + 1, xp_id)
    if order[:2] != ["1522236548005892196", OPS_CONTROL_ROLE]:
        raise RuntimeError("unexpected top role order")
    editable_order = order[2:]
    fresh_roles = api("GET", f"/guilds/{GUILD}/roles")
    known = {r["id"] for r in fresh_roles}
    unknown = sorted(known - set(order) - {GUILD})
    missing = sorted(set(order) - known)
    if unknown or missing:
        raise RuntimeError(f"role order mismatch unknown={unknown} missing={missing}")
    top = 27
    positions = [
        {"id": rid, "position": max(1, top - idx)}
        for idx, rid in enumerate(editable_order)
    ]
    api("PATCH", f"/guilds/{GUILD}/roles", positions)
    print(f"role positions set: {len(positions)} roles below OPS CONTROL")

    # --- 13. Server description; NO 2FA change -----------------------------
    if len(DESCRIPTION) > 120:
        raise RuntimeError(f"description too long: {len(DESCRIPTION)}")
    api("PATCH", f"/guilds/{GUILD}", {"description": DESCRIPTION})
    print("guild: description set")
    # --- 10. Public updates + safety alerts -> #announcements --------------
    # BLOCKED: Discord rejects #announcements (type 5, Announcement channel)
    # for public_updates_channel_id and safety_alerts_channel_id; the API only
    # accepts Text channels (type 0). #moderator-only is kept as before until
    # the owner picks a text channel. No change is made here.
    print("guild: item 10 skipped (#announcements is not a valid channel for these settings)")

    # --- 5. #beta-feedback: @everyone deny VIEW_CHANNEL --------------------
    beta = api("GET", f"/channels/{BETA_FEEDBACK_CHANNEL}")
    ows = ow_payload(beta.get("permission_overwrites", []))
    ev = next((o for o in ows if o["id"] == GUILD and o["type"] == 0), None)
    if ev is None:
        ows.append({"id": GUILD, "type": 0, "allow": "0", "deny": str(VIEW_CHANNEL)})
    else:
        ev["deny"] = str(int(ev["deny"]) | VIEW_CHANNEL)
        ev["allow"] = str(int(ev["allow"]) & ~VIEW_CHANNEL)
    api("PATCH", f"/channels/{BETA_FEEDBACK_CHANNEL}", {"permission_overwrites": ows})
    print("#beta-feedback: @everyone deny VIEW_CHANNEL added")

    # --- 1. Onboarding: add X-Plane 12 option ------------------------------
    onboarding = api("GET", f"/guilds/{GUILD}/onboarding")
    prompts = onboarding.get("prompts", [])
    prompt = next((p for p in prompts if str(p.get("id")) == ONBOARDING_PROMPT), None)
    if prompt is None:
        raise RuntimeError("onboarding prompt not found")
    has_xp = any(xp_id in [str(r) for r in (opt.get("role_ids") or [])] for opt in prompt.get("options", []))
    if not has_xp:
        # Omit the option id: Discord assigns one to a new option.
        prompt["options"].append(
            {
                "title": "X-Plane 12",
                "description": "",
                "role_ids": [xp_id],
                "channel_ids": [],
            }
        )
        payload = {
            "prompts": prompts,
            "default_channel_ids": onboarding.get("default_channel_ids", []),
            "enabled": onboarding.get("enabled", True),
            "mode": onboarding.get("mode", 1),
        }
        try:
            api("PUT", f"/guilds/{GUILD}/onboarding", payload)
        except RuntimeError as exc:
            # Fallback: give the new option a unique numeric snowflake-like id.
            prompt["options"][-1]["id"] = str(int(time.time() * 1000) * 4194304 + 1)
            api("PUT", f"/guilds/{GUILD}/onboarding", payload)
            print(f"onboarding option added with explicit id after: {exc}")
    print("onboarding: X-Plane 12 option present")

    # --- 14. #downloads embed link -----------------------------------------
    dl = api("GET", f"/channels/{DOWNLOADS_CHANNEL}/messages/{DOWNLOADS_MESSAGE}")
    e = (dl.get("embeds") or [{}])[0]
    fields = []
    for f in e.get("fields") or []:
        name = f.get("name")
        value = f.get("value")
        if name == "Downloads page":
            value = "[opsroom.live/download](https://opsroom.live/download)"
        fields.append({"name": name, "value": value, "inline": bool(f.get("inline"))})
    new_embed = {
        "title": e.get("title"),
        "url": "https://opsroom.live/download",
        "fields": fields,
    }
    if e.get("color") is not None:
        new_embed["color"] = e["color"]
    api(
        "PATCH",
        f"/channels/{DOWNLOADS_CHANNEL}/messages/{DOWNLOADS_MESSAGE}",
        {"embeds": [new_embed]},
    )
    print("#downloads embed link fixed")

    # --- 17. #choose-roles embed + buttons ---------------------------------
    rows = []
    for row in SELF_ROLE_ROWS:
        comps = []
        for label, rid, style in row:
            role_id = xp_id if rid == "XPLANE" else rid
            comps.append(
                {
                    "type": 2,
                    "style": style,
                    "label": label,
                    "custom_id": f"role:id:{role_id}",
                }
            )
        rows.append({"type": 1, "components": comps})
    chooser_payload = {
        "embeds": [
            {
                "title": CHOOSER_TITLE,
                "description": CHOOSER_DESCRIPTION,
                "color": 0x6366F1,
                "footer": {"text": CHOOSER_FOOTER},
            }
        ],
        "components": rows,
    }
    api(
        "PATCH",
        f"/channels/{CHOOSE_ROLES_CHANNEL}/messages/{CHOOSE_ROLES_MESSAGE}",
        chooser_payload,
    )
    print("#choose-roles panel updated: 12 buttons in 3 rows")

    # --- 15. Delete stray message ------------------------------------------
    try:
        api("DELETE", f"/channels/{SUBMIT_TICKET_CHANNEL}/messages/{STRAY_MESSAGE}")
        print("stray message deleted")
    except RuntimeError as exc:
        if "404" in str(exc):
            print("stray message already gone")
        else:
            raise

    # --- 16. Pins -----------------------------------------------------------
    for cid, mid, label in PINS:
        # Confirm message exists before pinning.
        api("GET", f"/channels/{cid}/messages/{mid}")
        api("PUT", f"/channels/{cid}/pins/{mid}")
        print(f"pinned {label} ({mid})")

    # --- 22. server-hub: inspect only, never edit ---------------------------
    hub = api("GET", f"/channels/{SERVER_HUB_CHANNEL}")
    print(
        "server-hub: type=%s parent_id=%s archived=%s overwrites=%s"
        % (
            hub.get("type"),
            hub.get("parent_id"),
            bool((hub.get("thread_metadata") or {}).get("archived")),
            len(hub.get("permission_overwrites") or []),
        )
    )

    after = snapshot()
    if args.after_out:
        with open(args.after_out, "w", encoding="utf-8") as fh:
            json.dump(after, fh, indent=1, ensure_ascii=False)

    # --- Verification of every approved change -----------------------------
    failures = []
    role_by_id = {r["id"]: r for r in after["roles"]}
    if xp_id not in role_by_id or role_by_id[xp_id]["name"] != "X-Plane 12":
        failures.append("X-Plane 12 role missing")
    else:
        xp_role = role_by_id[xp_id]
        if xp_role["color"] != 0x3B82F6 or xp_role["hoist"] or xp_role["mentionable"]:
            failures.append("X-Plane 12 role settings wrong")
        if xp_role["position"] >= role_by_id["1532769094011588850"]["position"]:
            failures.append("X-Plane 12 role not below Member")
    if not (int(role_by_id[OPS_CONTROL_ROLE]["permissions"]) & (1 << 3)):
        failures.append("OPS CONTROL lost Administrator")
    if role_by_id[PRO_ROLE]["mentionable"]:
        failures.append("Pro still mentionable")
    member_pos = role_by_id["1532769094011588850"]["position"]
    for rid in (PRO_ROLE, "1586775033559257159", "1586775040102244493", "1586775041352138867"):
        if role_by_id[rid]["position"] <= member_pos:
            failures.append(f"cosmetic role {role_by_id[rid]['name']} not above Member")
    g = after["guild"]
    if g["description"] != DESCRIPTION:
        failures.append("guild description wrong")
    # Item 10 is blocked (see note); both must still be at their original value.
    if g["public_updates_channel_id"] != "1532756714468675584":
        failures.append("public updates channel changed unexpectedly")
    if g["safety_alerts_channel_id"] != "1532756714468675584":
        failures.append("safety alerts channel changed unexpectedly")
    if g["mfa_level"] != before["guild"]["mfa_level"] or g["verification_level"] != before["guild"]["verification_level"]:
        failures.append("verification/2FA level changed unexpectedly")
    beta_after = next(c for c in after["channels"] if c["id"] == BETA_FEEDBACK_CHANNEL)
    ev = next((o for o in beta_after["permission_overwrites"] if str(o["id"]) == GUILD), None)
    if ev is None or not (int(ev.get("deny", 0)) & VIEW_CHANNEL):
        failures.append("#beta-feedback @everyone deny VIEW missing")
    ob = after["onboarding"]
    prompt = next((p for p in ob.get("prompts", []) if str(p.get("id")) == ONBOARDING_PROMPT), {})
    if not any(xp_id in [str(r) for r in (o.get("role_ids") or [])] for o in prompt.get("options", [])):
        failures.append("onboarding missing X-Plane 12 option")
    if ob.get("default_channel_ids") != before["onboarding"].get("default_channel_ids"):
        failures.append("onboarding default channels changed unexpectedly")
    dl_embed = (after["downloads_message"]["embeds"] or [{}])[0]
    dl_fields = dl_embed.get("fields", [])
    dl_page = next((f for f in dl_fields if f.get("name") == "Downloads page"), {})
    if dl_embed.get("url") != "https://opsroom.live/download":
        failures.append("#downloads embed url not fixed")
    if "[opsroom.live/download](https://opsroom.live/download)" != dl_page.get("value", ""):
        failures.append("#downloads field link not fixed")
    if "opsroom.live/downloads" in dl_page.get("value", ""):
        failures.append("#downloads field still has /downloads link")
    # Installer and ZIP links must stay as they were.
    if "OPS_ROOM_Setup_0.25.1.exe" not in json.dumps(dl_fields):
        failures.append("#downloads installer link missing")
    if "OPS_ROOM_v0_25_1_Public_Windows_x64.zip" not in json.dumps(dl_fields):
        failures.append("#downloads ZIP link missing")
    chooser = after["chooser_message"]
    labels = [
        c.get("label")
        for row in chooser.get("components", [])
        for c in row.get("components", [])
        if c.get("type") == 2
    ]
    cids = [
        c.get("custom_id")
        for row in chooser.get("components", [])
        for c in row.get("components", [])
        if c.get("type") == 2
    ]
    expected_labels = [label for row in SELF_ROLE_ROWS for label, _rid, _s in row]
    if labels != expected_labels:
        failures.append(f"chooser labels wrong: {labels}")
    if f"role:id:{xp_id}" not in cids:
        failures.append("chooser missing X-Plane 12 button")
    if len(labels) != 12:
        failures.append(f"chooser has {len(labels)} buttons")
    try:
        api("GET", f"/channels/{SUBMIT_TICKET_CHANNEL}/messages/{STRAY_MESSAGE}")
        failures.append("stray message still exists")
    except RuntimeError as exc:
        if "404" not in str(exc):
            failures.append(f"stray message check error: {exc}")
    for _cid, _mid, label in PINS:
        if not after["pins"][label]["pinned"]:
            failures.append(f"{label} not pinned")
    if after["server_hub"] != before["server_hub"]:
        failures.append("server-hub changed unexpectedly")

    summary = {
        "ok": not failures,
        "failures": failures,
        "xplane_role_id": xp_id,
        "ops_control_editable_by_bot": ops_control_editable,
        "ops_control_mentionable": role_by_id[OPS_CONTROL_ROLE]["mentionable"],
        "role_positions": [
            {"position": r["position"], "name": r["name"], "id": r["id"]}
            for r in after["roles"]
        ],
        "guild": after["guild"],
        "blocked": {
            "item_10": (
                "Discord rejects #announcements (type 5) for public_updates_channel_id "
                "and safety_alerts_channel_id; only Text channels (type 0) are accepted. "
                "Both stay at #moderator-only (1532756714468675584)."
            ),
            "item_7_ops_control_mentionable": (
                "OPS CONTROL is the bot's own managed top role; Discord returns 403 "
                "when the bot tries to edit it. Administrator is kept. Owner must "
                "toggle 'Allow anyone to @mention this role' off in Server Settings > Roles."
            ),
        },
        "onboarding_prompt": prompt,
        "chooser_labels": labels,
        "chooser_custom_ids": cids,
        "downloads_embed": after["downloads_message"]["embeds"],
        "pins": after["pins"],
        "server_hub": after["server_hub"],
    }
    print("VERIFY " + json.dumps(summary, indent=1))
    if failures:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
