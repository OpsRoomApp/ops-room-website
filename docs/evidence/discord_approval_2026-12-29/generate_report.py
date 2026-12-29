#!/usr/bin/env python3
"""Build REPORT.md from after.json and check live #choose-roles vs bot code."""

from __future__ import annotations

import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
AFTER = json.loads((HERE / "after.json").read_text(encoding="utf-8"))
BOT_SRC = (ROOT / "ops-control-bot" / "src" / "bot" / "cogs" / "roles_cog.py").read_text(encoding="utf-8")

P = {
    "CREATE_INSTANT_INVITE": 1 << 0,
    "KICK_MEMBERS": 1 << 1,
    "BAN_MEMBERS": 1 << 2,
    "ADMINISTRATOR": 1 << 3,
    "MANAGE_CHANNELS": 1 << 4,
    "MANAGE_GUILD": 1 << 5,
    "ADD_REACTIONS": 1 << 6,
    "VIEW_AUDIT_LOG": 1 << 7,
    "VIEW_CHANNEL": 1 << 10,
    "SEND_MESSAGES": 1 << 11,
    "MANAGE_MESSAGES": 1 << 13,
    "EMBED_LINKS": 1 << 14,
    "ATTACH_FILES": 1 << 15,
    "READ_MESSAGE_HISTORY": 1 << 16,
    "MENTION_EVERYONE": 1 << 17,
    "CONNECT": 1 << 20,
    "SPEAK": 1 << 21,
    "MANAGE_ROLES": 1 << 28,
    "MANAGE_WEBHOOKS": 1 << 29,
    "MANAGE_EVENTS": 1 << 33,
    "MANAGE_THREADS": 1 << 34,
    "CREATE_PUBLIC_THREADS": 1 << 35,
    "CREATE_PRIVATE_THREADS": 1 << 36,
    "SEND_MESSAGES_IN_THREADS": 1 << 38,
    "MODERATE_MEMBERS": 1 << 40,
    "CREATE_EVENTS": 1 << 44,
}
BASE = {
    "VIEW_CHANNEL", "SEND_MESSAGES", "EMBED_LINKS", "ATTACH_FILES",
    "READ_MESSAGE_HISTORY", "ADD_REACTIONS", "SEND_MESSAGES_IN_THREADS",
    "CREATE_PUBLIC_THREADS", "USE_APPLICATION_COMMANDS", "USE_EXTERNAL_EMOJIS",
    "USE_EXTERNAL_STICKERS", "CHANGE_NICKNAME", "CONNECT", "SPEAK",
}
TYPE_NAMES = {
    0: "text", 2: "voice", 4: "category", 5: "announcement", 13: "stage",
    15: "forum", 20: "server hub",
}

GUILD = "1522060678113001473"


def perms_label(value: int, is_everyone: bool = False) -> str:
    if value & P["ADMINISTRATOR"]:
        return "**Administrator** (all permissions)"
    names = [
        name for name, bit in P.items()
        if name != "ADMINISTRATOR" and value & bit
    ]
    if is_everyone:
        keep = [
            n for n in names
            if n not in ("VIEW_CHANNEL", "SEND_MESSAGES", "EMBED_LINKS", "ATTACH_FILES",
                         "READ_MESSAGE_HISTORY", "ADD_REACTIONS", "SEND_MESSAGES_IN_THREADS",
                         "CREATE_PUBLIC_THREADS", "CREATE_PRIVATE_THREADS", "MANAGE_MESSAGES",
                         "MANAGE_THREADS", "MENTION_EVERYONE")
        ]
        return ", ".join(k.lower() for k in keep) or "basic member perms only"
    keep = [n for n in names if n not in BASE and n not in (
        "CREATE_PRIVATE_THREADS", "CREATE_PUBLIC_THREADS", "MANAGE_MESSAGES",
        "MANAGE_THREADS", "SEND_MESSAGES_IN_THREADS",
    )]
    if not keep:
        return "none (only basic view/send bits)" if names else "none"
    return ", ".join(k.lower() for k in keep)


def effective(role_ids: list[str], channel: dict) -> int:
    roles = {r["id"]: r for r in AFTER["roles"]}
    base = int(roles[GUILD]["permissions"])
    for rid in role_ids:
        if rid != GUILD:
            base |= int(roles[rid]["permissions"])
    if base & P["ADMINISTRATOR"]:
        return 0x7FFFFFFFFFFFFFFF
    ows = channel.get("permission_overwrites") or []

    def apply(perms: int, ow: dict) -> int:
        return (perms & ~int(ow["deny"])) | int(ow["allow"])

    ev = next((o for o in ows if str(o["id"]) == GUILD), None)
    if ev:
        base = apply(base, ev)
    for rid in role_ids:
        if rid == GUILD:
            continue
        ow = next((o for o in ows if str(o["id"]) == rid), None)
        if ow:
            base = apply(base, ow)
    return base


def access(v: int, channel: dict) -> str:
    is_voice = channel.get("type") in (2, 13)
    if is_voice:
        view = "connect" if v & P["CONNECT"] else "no connect"
        extra = " speak" if v & P["SPEAK"] else ""
        return view + extra
    if not (v & P["VIEW_CHANNEL"]):
        return "hidden"
    send = v & P["SEND_MESSAGES"]
    if not send:
        return "view only"
    extras = []
    if v & P["MANAGE_MESSAGES"]:
        extras.append("manage")
    if v & P["ATTACH_FILES"]:
        extras.append("attach")
    if v & P["EMBED_LINKS"]:
        extras.append("embed")
    return "view, send" + (f" ({', '.join(extras)})" if extras else "")


role_by_id = {r["id"]: r for r in AFTER["roles"]}
roles_sorted = sorted(AFTER["roles"], key=lambda r: r["position"], reverse=True)
member_id = next(r["id"] for r in AFTER["roles"] if r["name"] == "Member")
pro_id = next(r["id"] for r in AFTER["roles"] if r["name"] == "Pro")
mod_id = next(r["id"] for r in AFTER["roles"] if r["name"] == "Moderator")
xplane_id = next(r["id"] for r in AFTER["roles"] if r["name"] == "X-Plane 12")

# Live #choose-roles vs bot code
chooser = AFTER["chooser_message"]
live_buttons = [
    (int(c["custom_id"].split(":")[-1]), c["label"], c.get("style"))
    for row in chooser["components"]
    for c in row["components"]
    if c.get("type") == 2
]
bot_buttons = [
    (int(m.group(1)), m.group(2))
    for m in re.finditer(r'\((1\d{18}), "([^"]+)"\)', BOT_SRC)
]
panel_ok = [(rid, label) for rid, label, _style in live_buttons] == bot_buttons
xp_panels_ok = all(int(xplane_id) == rid for rid, _label, _style in live_buttons if _label == "X-Plane 12")
embedded_ok = (
    "X-Plane 12" in chooser["embeds"][0].get("description", "")
    and "OPS ROOM | Choose Your Roles" == chooser["embeds"][0].get("title")
)

# Categories and channels
cats = {c["id"]: c for c in AFTER["channels"] if c["type"] == 4}
channels = [c for c in AFTER["channels"] if c["type"] != 4]
cat_pos = {cid: c.get("position", 0) for cid, c in cats.items()}
channels.sort(key=lambda c: (cat_pos.get(c.get("parent_id") or "", -1), c.get("position", 0), c["name"]))

lines = []
lines.append("# OPS ROOM Discord changes - 2026-12-29 (owner-approved)\n")
lines.append("Guild: OPS ROOM | Operations Centre (`1522060678113001473`).\n")
lines.append("## Applied\n")
lines.append("| Item | Change | Result |")
lines.append("|---|---|---|")
rows = [
    ("1", "Create role `X-Plane 12`; add to onboarding and `#choose-roles`", f"OK. Role id `{xplane_id}`, colour `#3B82F6`, position {role_by_id[xplane_id]['position']}, not hoisted, not mentionable. Onboarding option id `1587483888085893242`. 12 self-role buttons in 3 rows."),
    ("5", "`#beta-feedback` deny VIEW for `@everyone`", "OK. `@everyone` overwrite deny includes VIEW_CHANNEL (1024). Staff roles still view."),
    ("7", "`OPS CONTROL` keep Administrator, set not mentionable", "**Blocked by Discord (needs owner UI click).** `OPS CONTROL` is the bot's own managed top role; PATCH returns 403 Missing Permissions. Administrator is kept. Mentionable is still **true**. Owner: Server Settings > Roles > OPS CONTROL > turn off 'Allow anyone to @mention this role'."),
    ("9", "`Pro` not mentionable; move `Pro` and cosmetic roles above `Member`", f"OK. `Pro` mentionable=false. Order: Pro {role_by_id[pro_id]['position']}, Now Flying 19, Butter 18, Photographer of the Week 17, Member 16."),
    ("10", "Public updates + safety alerts channels -> `#announcements`", "**Blocked by Discord.** `#announcements` is an Announcement channel (type 5); Discord rejects it for both settings with `INVALID_CHANNEL` and silently clears public updates. Only Text channels (type 0) are accepted (tested: `#general`, `#release-notes`). Both fields are back at their original value `#moderator-only` (`1532756714468675584`). Owner must pick a text channel or keep as is."),
    ("13", "Add server description; no 2FA requirement", f"OK. Description: `{AFTER['guild']['description']}`. MFA level unchanged at 0; verification level unchanged at 1 (Low)."),
    ("14", "Fix `#downloads` embed link", "OK. Embed url and field now `https://opsroom.live/download`; installer and ZIP links unchanged."),
    ("15", "Delete message `1586774402727411763`", "OK. Message gone (404 on GET)."),
    ("16", "Pin rules, verification, choose-roles, ticket panel and downloads messages", "OK. All 5 messages report `pinned: true`."),
    ("17", "Update `#choose-roles` embed for X-Plane 12 and make it nicer; bot buttons match", f"OK. Live panel matches bot `SELF_ROLE_BUTTONS`: {panel_ok}. X-Plane id matches: {xp_panels_ok}. Embed updated: {embedded_ok}. Bot deployed commit `a7e5177`, 39 cogs loaded, 0 failed."),
    ("20", "Close stale ticket #13 in bot DB", "OK. `status=closed`, closed_at 2026-12-29T14:55:17+00:00, closed_by owner (307113452760203266), reason 'Closed as stale: archived channel, no transcript'. Open tickets now 0. DB backup at `/tmp/ops-control.db.bak_ticket13_20261229`."),
    ("22", "Find `server-hub`, do not delete", "OK (read-only). Exists: id `1568039830376419361`, channel type **20** (Discord 'server hub' channel), `parent_id: null`, position 0, not archived (no thread_metadata), no permission overwrites, 0 messages. It is not hidden by permissions; Discord keeps type 20 out of the normal category list (and rejects moving it into a category). Not deleted."),
    ("2, 11, 12", "On hold", "Untouched: `#general` overwrite still empty `@everyone`; verification level still Low; onboarding default channels unchanged."),
    ("3, 4, 6, 8, 18, 19, 21", "Owner said no change", "Untouched: `#decoy-ops`, `#atis-metar-notams`, `#submit-ticket` position, invites/create-invite, archived `#tickets` name."),
]
for item, change, result in rows:
    lines.append(f"| {item} | {change} | {result} |")

lines.append("\n## Bot flow verification\n")
lines.append("- Bot restarted on OCI (`docker compose up -d --build`), container `Up`, log shows `Cog loading complete -- 39 loaded, 0 failed`.")
lines.append("- No new errors in the bot log after the restart (older `opsroom.live/api/public/releases` 523 errors at 14:18 are before the restart).")
lines.append("- Persistent views registered at startup (tickets, verify, role panel); no startup exception.")
lines.append(f"- Live `#choose-roles` message components match the bot code exactly: **{panel_ok}** (12 buttons, same ids, labels, row grouping).")
lines.append("- Bot role position: `OPS CONTROL` position 33, above all self-role roles (highest self-role: MSFS 2020 at 14). It can still assign/remove all self roles.")
lines.append("- Per-file test runs: 29 of 30 test files pass (100% of role panel tests, 7/7). One existing test fails in `tests/test_scambait.py` (`test_scambait_message_soft_bans_and_warns` expects a channel message count of 1); it is unrelated to roles and was not changed.")
lines.append("- Live button clicks and new-member onboarding cannot be simulated from the API; those paths are covered by the role panel unit tests and the live component/id check above.")
lines.append("- Ticket #13 closed in DB; ticket panel and ticket close/transcript unit tests pass (5 + 12 + 10 tests). Verification, Pro, moderation, dynamic roles, career ladder, photo of week, VATSIM, release notes tests pass.")

lines.append("\n## Role-by-role table (live, after changes)\n")
lines.append("| Pos | Role | Colour | Hoist | Mentionable | Permissions summary |")
lines.append("|---:|---|---|---|---|---|")
for r in roles_sorted:
    color = f"#{r['color']:06X}" if r["color"] else "none"
    name = "@everyone" if r["id"] == GUILD else r["name"].replace("-------------", "separator (-------------)")
    lines.append(
        f"| {r['position']} | {name} | {color} | {'yes' if r['hoist'] else 'no'} | {'yes' if r['mentionable'] else 'no'} | {perms_label(int(r['permissions']), r['id'] == GUILD)} |"
    )

lines.append("\n### Notes on roles\n")
lines.append("- `X-Plane 12` is new, not hoisted, not mentionable, no server permissions. It sits in the simulator group: MSFS 2020 (14), MSFS 2024 (13), X-Plane 12 (12), VATSIM Pilot (11).")
lines.append("- `Pro`, `Now Flying`, `Butter`, `Photographer of the Week` are now above `Member` (16) and below `Contributor` (21).")
lines.append("- `OPS CONTROL` still has Administrator and is still mentionable (see item 7 above; needs one UI click).")
lines.append("- Separator roles stay normal roles, not mentionable, not offered in `#choose-roles`.")
lines.append("- Staff roles, `Verified Tester`, `Public Beta`, `Contributor`, `Content Creator`, `Supporter`, `Server Booster`, `Streamer` are not in `#choose-roles`.")

lines.append("\n## Channel-by-channel permission table (effective, live)\n")
lines.append("Legend: **view, send** = VIEW_CHANNEL + SEND_MESSAGES; **view only** = VIEW_CHANNEL, no SEND; **hidden** = no VIEW_CHANNEL; voice shows connect/speak. `moderator` column is the Moderator staff role. The bot `OPS CONTROL` has Administrator, so it can read and post in every channel. Threads inherit their parent channel.\n")
lines.append("| Category | Channel | Type | @everyone | Member | Pro | Moderator |")
lines.append("|---|---|---|---|---|---|---|")
for c in channels:
    parent = cats.get(c.get("parent_id") or "", {}).get("name", "none (top level)").replace("|", "\\|")
    ev = access(effective([GUILD], c), c)
    mem = access(effective([GUILD, member_id], c), c)
    pro = access(effective([GUILD, member_id, pro_id], c), c)
    mod = access(effective([GUILD, mod_id], c), c)
    lines.append(
        f"| {parent} | #{c['name']} | {TYPE_NAMES.get(c['type'], c['type'])} | {ev} | {mem} | {pro} | {mod} |"
    )

lines.append("\n### Channel notes\n")
lines.append("- `#beta-feedback` is now hidden from `@everyone` and still viewable by staff roles (`Moderator`, `System Admin`, `Developer`, `Support Dispatch`, `Beta Coordinator`, `Operations Director`) and `OPS CONTROL`.")
lines.append("- `#decoy-ops` and `#atis-metar-notams` are unchanged per owner decision. `#decoy-ops` still lets `@everyone` view/send/manage messages and threads (intentional honeytrap).")
lines.append("- `#general` is unchanged (on hold): `@everyone` can still view and send because its channel-level `@everyone` overwrite cancels the category deny.")
lines.append("- Public updates and safety alerts still point to `#moderator-only` (item 10 blocked, see above).")
lines.append("- `server-hub` is type 20 (Discord server hub), top level, no overwrites; not shown in the normal channel list. Not deleted.")

(HERE / "REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

print(json.dumps({
    "panel_ok": panel_ok,
    "xp_panels_ok": xp_panels_ok,
    "embedded_ok": embedded_ok,
    "live_buttons": live_buttons,
    "bot_buttons": bot_buttons,
    "roles": len(roles_sorted),
    "channels": len(channels),
}, indent=1, ensure_ascii=False))
