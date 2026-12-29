# IP logging audit (round 3)

Date: 2026-12-29 ~02:40 UTC. Code changed locally, not deployed by this lane.
Deploy: `nginx.conf`, `admin-api/Dockerfile`, `admin-api/clientip.py`,
`admin-api/appeals.py`, `admin-api/auth.py`, `admin-api/bug_reports.py`,
`admin-api/feedback.py`, `admin-api/support.py`, `admin-api/tests/test_ip_ref.py`.
Two OCI rebuilds are needed: `opsroom-website` (nginx.conf) and `admin-api`.

Answer to "are we not logging user IPs?": **we were, in three places.** nginx wrote
the real client IP into every access log line (and the query string and the
X-Forwarded-For value), uvicorn wrote its access line with the socket address and
query string, and six application log lines wrote the client IP as text. Support,
feedback and bug report rows also stored the raw IP in `source_ip`. All of that is
now removed or replaced by a salted reference. The licence database never stored an
IP.

## Audit: every place a client IP could be written

| Place | Before | After | How |
|---|---|---|---|
| nginx access log (`opsroom-website` container, both hosts) | Default `main` format at http level: `$remote_addr` (real user IP after `real_ip_header CF-Connecting-IP`), `$request` with query string, referer, UA and `$http_x_forwarded_for`. Live sample had the user IP at start and end of the line. | `log_format privacy '$time_iso8601 $server_name $request_method $uri $status $body_bytes_sent $request_time'` used by `access_log` in all four server blocks. No IP, no query string. Locations that already had `access_log off` (licence, FO, sync, packs, admin APIs, Stripe, Health, 404 catch-all) stay off. | `nginx.conf` |
| nginx error log | http-level `error_log ... notice`; warn/error lines can contain `client: <ip>` | `error_log /var/log/nginx/error.log crit;` in all four server blocks. Only critical failures are written. | `nginx.conf` |
| Real client IP in memory (rate limits) | `real_ip_header CF-Connecting-IP` + Cloudflare ranges | Unchanged. Needed for per-IP rate limits in memory only; nothing is written to disk. | no change |
| admin-api uvicorn access log | `INFO: 172.18.0.3:... "GET /api/v1/notams/near?latitude=... HTTP/1.1" 200 OK` on stdout every request (nginx container IP, query string) | `--no-access-log` in the Docker CMD. Application logs stay on. | `admin-api/Dockerfile` |
| app log: support form rate limit | `Support form rate limited for <ip>` | `Support form rate limited` | `support.py` |
| app log: feedback form rate limit | `Feedback form rate limited for <ip>` | `Feedback form rate limited` | `feedback.py` |
| app log: bug report rate limit / bad secret | `... for <ip>` / `... bad secret from <ip>` | no IP in the text | `bug_reports.py` |
| app log: login rate limit | `Rate limit hit for login from <ip>` | `Rate limit hit for login` | `auth.py` |
| app log: appeal submitted | `Appeal submitted by <user> (IP: <ip>)` | `Appeal submitted by <user>` | `appeals.py` |
| appeal fallback file name (DB not mounted) | `<time>-<ip with dots to _>.json` | `<time>-<random 12 hex>.json` | `appeals.py` |
| DB `support_messages.source_ip` | Raw IP stored (3 rows live) | New rows store `h:<16 hex>` salted SHA-256 reference; raw IP never stored | `support.py`, `clientip.ip_ref` |
| DB `feedback.source_ip` | Raw IP stored (1 row live) | Same salted reference | `feedback.py`, `clientip.ip_ref` |
| DB `bug_reports.source_ip` | Raw IP stored in every report | Same salted reference | `bug_reports.py`, `clientip.ip_ref` |
| Download analytics (`/api/analytics/record`) | Salted SHA-256 hash only, in memory / JSONL; skipped when salt is default | Unchanged (already privacy safe) | audited |
| Admin audit log (`/var/log/opsroom-admin.log`, audit.py, server_admin.py, allowlist.py) | No IP field, no IP in lines (live grep: 0 matches) | Unchanged | audited |
| `freellmapi_admin.py` | IP used only in the in-memory rate-limit key; no log line with IP | Unchanged | audited |
| FO relay (`fo_relay.py`, admin-api) | IP used for limiter and HMAC-hashed `many_ips` counter in memory only; `_log` lines have no IP | Unchanged (not owned) | audited |
| Cloud sync, packs, voice, live, Pro votes (`app_sync.py`, `app_packs.py`, `app_voice.py`, `app_live.py`, `app_provotes.py`, `licence_guard.py`) | IP read for in-memory limiters only; no IP in any `_log` line (grep clean) | Unchanged | audited |
| Licence service (`app_licences.py`) | No IP column, no IP in logs; failure logs masked key only; `many_ips` uses HMAC-hashed in-memory counters | Unchanged; DB check on live: no IP column in licences, activations, licence_alerts, licence_telemetry, licence_challenges | audited |
| Stripe (`app_stripe.py`) | IP only in in-memory rate-limit key; logs have no IP; order rows have no IP column | Unchanged | audited |
| Bot (`ops-control-bot`) | No IP logged (grep over `src/bot`: no `client.host`, no forwarded headers, logger format has no IP). No HTTP server. | Unchanged | audited |
| `opsroom-admin-api` log file `/var/log/opsroom-admin.log` | 0 IPv4 matches live | Unchanged | audited |
| `transcripts.py` | No IP read or logged | Unchanged | audited |

No full licence keys, tokens (`ORL1`/`ORP1`/`ORC1`, JWTs) or device hashes are in
the log lines touched here; licence logs use `mask_key()`. The proof script checks
these patterns after live traffic.

## What remains (cannot be removed here)

1. **Cloudflare at the edge.** Cloudflare terminates TLS and sees the visitor IP
   for every request to opsroom.live and admin.opsroom.live. Their logs and
   retention run under Cloudflare's policy, outside this repo. Cloudflare also
   sends `CF-Connecting-IP`, which nginx uses in memory for rate limits only.
2. **Other services on the same host that are not opsroom-website code.**
   `opsroom-freellmapi` (FreeLLMAPI) and `opsroom-stt-relay` write their own logs;
   live grep found 3 and 1 lines with IPv4 addresses in their current logs. These
   are separate apps; they can be masked in their own configs in a later round.
3. **Existing raw rows in the support / feedback / bug report DBs** stay until the
   one-time mask script runs: 3 support rows and 1 feedback row (live count), plus
   older bug report rows. Script: `lanes/raw/ip_audit/hash_existing_ips.py` (backs
   up each DB first, then replaces raw `source_ip` with `h:<16 hex>`; run with
   `docker exec -i opsroom-admin-api python3 - /opt/opsroom-backups < hash_existing_ips.py`).
4. **Old container stdout logs** (docker json-file) still contain earlier lines
   with IPs until the container is recreated. The round 3 deploy recreates
   `opsroom-website` and `opsroom-admin-api`, which clears their old json logs.
   Docker json-file rotation is not set (`max-size`); add it later if wanted.
5. **Admin UI label** `SupportRequests.jsx` line 187 still says "Source IP"; new
   rows show `h:<16 hex>`. Rename the label to "Source ref" in a UI pass.
6. **Umami** (self-hosted analytics) sits behind nginx `/api/send`; its database
   policy is Umami's own. Not changed here.
7. **OCI host** kernel/network/firewall logs, if the provider or host keeps any.

## Local checks done by this lane

- `python -m py_compile` on all edited Python files: OK.
- `admin-api/tests/test_ip_ref.py` (new): 6/6 pass (stable ref, no raw IP, changes by IP).
- `tests/test_support.py` 14/14, `tests/test_bug_reports.py` 17/17, `tests/test_feedback.py` 10 passed (run one file at a time in `admin-api`).
- `nginx -t` on OCI in a throwaway container (not the running one, no service touched):
  `syntax is ok`, `test is successful` with the new `privacy` format and error_log lines.
- No local nginx binary on the Windows PC.

## Live proof (lead runs after deploy)

```
python opsroom-website/docs/evidence/overnight_2026-12-28/lanes/raw/ip_audit/prove.py
```

It sends real traffic from this PC to both hosts, finds this PC's public IP, and
greps the last 10 minutes of `docker logs` for opsroom-website,
opsroom-admin-api, opsroom-freellmapi, opsroom-stt-relay and ops-control-bot for
the exact IP and any IPv4, plus OR- keys, `eyJ`, `ORL1/ORP1/ORC1` and 64 hex
strings, and checks the licence DB for IP columns. Expected: 0 hits for this PC
IP in opsroom-website and opsroom-admin-api logs, 0 secret hits, no IP column in
the licence DB; the one `opsroom-website` sample line looks like
`2026-12-29T02:45:00+00:00 opsroom.live GET / 200 48213 0.012` with no address.

## Files

- `docs/evidence/overnight_2026-12-28/ip_logging.md` (this file)
- `docs/evidence/overnight_2026-12-28/lanes/raw/ip_audit/prove.py`
- `docs/evidence/overnight_2026-12-28/lanes/raw/ip_audit/hash_existing_ips.py`
