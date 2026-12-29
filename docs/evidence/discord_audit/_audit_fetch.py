#!/usr/bin/env python3
"""Read-only Discord server audit fetch. Runs on OCI; reads bot token from env file.
Only GET requests to Discord API. Never prints the token."""
import json, sys, urllib.request, urllib.error, os, re, time

ENV_PATH = "/opt/ops-control-bot/.env"
API = "https://discord.com/api/v10"

def env():
    out = {}
    with open(ENV_PATH) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out

E = env()
TOKEN = E["DISCORD_TOKEN"]
GUILD = E["GUILD_ID"]

def get(path, allow=(200,)):
    req = urllib.request.Request(API + path, headers={
        "Authorization": "Bot " + TOKEN,
        "User-Agent": "DiscordBot (opsroom-audit, 1.0)",
    })
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read().decode()
            return r.status, (json.loads(body) if body else None)
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode()
            data = json.loads(body) if body else None
        except Exception:
            data = None
        return e.code, data
    except Exception as e:
        return 0, {"error": str(e)}

result = {}
st, guild = get(f"/guilds/{GUILD}?with_counts=true")
result["guild_status"] = st
result["guild"] = {k: guild.get(k) for k in ("id","name","description","icon","owner_id","verification_level","default_message_notifications","explicit_content_filter","mfa_level","premium_tier","premium_subscription_count","preferred_locale","nsfw_level","system_channel_id","rules_channel_id","public_updates_channel_id","safety_alerts_channel_id","max_members","features","vanity_url_code","widget_enabled")} if isinstance(guild, dict) else guild

st, roles = get(f"/guilds/{GUILD}/roles")
result["roles_status"] = st
result["roles"] = roles
st, channels = get(f"/guilds/{GUILD}/channels")
result["channels_status"] = st
result["channels"] = channels
st, me = get("/users/@me")
result["me_status"] = st
result["me"] = {k: me.get(k) for k in ("id","username","bot","avatar")} if isinstance(me, dict) else me
bot_id = result["me"]["id"] if isinstance(result["me"], dict) else None
if bot_id:
    st, member = get(f"/guilds/{GUILD}/members/{bot_id}")
    result["bot_member_status"] = st
    result["bot_member"] = member
st, invites = get(f"/guilds/{GUILD}/invites")
result["invites_status"] = st
result["invites"] = invites if isinstance(invites, list) else invites
st, widget = get(f"/guilds/{GUILD}/widget.json")
result["widget_status"] = st
result["widget"] = widget

# Fetch messages for channels the bot can read (5 latest messages each, skip huge categories)
msgs = {}
if isinstance(channels, list):
    for c in channels:
        if c.get("type") in (4,):  # category
            continue
        st, m = get(f"/channels/{c['id']}/messages?limit=5")
        if st == 200 and isinstance(m, list):
            msgs[c["id"]] = [{
                "id": x.get("id"), "author": (x.get("author") or {}).get("username"),
                "author_id": (x.get("author") or {}).get("id"),
                "content": (x.get("content") or "")[:2000],
                "timestamp": x.get("timestamp"),
                "pinned": x.get("pinned"),
                "embeds": [{"title": e.get("title"), "description": (e.get("description") or "")[:1000], "fields": e.get("fields")} for e in (x.get("embeds") or [])],
                "components": x.get("components"),
            } for x in m]
        else:
            msgs[c["id"]] = {"error_status": st, "error": m if isinstance(m, dict) else None}
result["messages"] = msgs

# Pinned messages for select channels (all readable)
pins = {}
if isinstance(channels, list):
    for c in channels:
        if c.get("type") in (4,):
            continue
        st, m = get(f"/channels/{c['id']}/messages/pins")
        if st == 200 and isinstance(m, dict):
            pins[c["id"]] = [{"id": i.get("id"), "author": (i.get("author") or {}).get("username"), "content": (i.get("content") or "")[:1500]} for i in (m.get("items") or [])]
result["pins"] = pins

# Env id map
env_ids = {}
for k, v in E.items():
    if k in ("DISCORD_TOKEN",):
        continue
    if re.fullmatch(r"\d{15,25}", v) or re.match(r"^\d{15,25}\b", v):
        m = re.match(r"^(\d{15,25})", v)
        if m:
            env_ids[k] = m.group(1)
result["env_ids"] = env_ids

# Optional: staff/role checks in bot DB
try:
    import sqlite3
    db = "/opt/ops-control-bot/data/ops-control.db"
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    tables = [r[0] for r in c.execute("select name from sqlite_master where type='table'").fetchall()]
    result["db_tables"] = tables
    for t in ("tickets","ticket_settings","guild_settings","schema_meta","pro_orders","pro_redeems","staff_allowlist"):
        if t in tables:
            try:
                cols = [r[1] for r in c.execute(f"pragma table_info({t})").fetchall()]
                rows = c.execute(f"select * from {t} order by rowid desc limit 10").fetchall()
                result["db_" + t] = {"cols": cols, "rows": [[str(x)[:300] for x in r] for r in rows], "count": c.execute(f"select count(*) from {t}").fetchone()[0]}
            except Exception as ex:
                result["db_" + t] = {"error": str(ex)}
    c.close()
except Exception as ex:
    result["db_error"] = str(ex)

print(json.dumps(result, indent=1, ensure_ascii=False))
