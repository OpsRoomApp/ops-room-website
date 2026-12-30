# OPS ROOM security fixes, round 2 (2026-12-30)

Repo: `opsroom-website`, branch `main` (local, not pushed). Bot/app repos untouched.
Round 1 report: `docs/evidence/security_2026-12-30/REPORT.md`.

Rules kept: no push, live site stayed up, `/pro` flag, `PRO_CHECKOUT_ENABLED`,
`update.json` and app version were not changed. Pre-existing dirty files
(`admin-api/billing.py`, `admin-api/tests/test_billing.py`,
`admin/src/pages/Billing.jsx`, `docs/evidence/round_pro_2026-12-29/`,
`tools/roadmap/`) were not staged or touched. All keys are masked in this folder.

## Status

| # | Item | Status | Live proof / limit |
|---|------|--------|--------------------|
| 1 | `/packs/` licence gate + 404 | Fixed & live | `/packs/*`, `/_packs/*` 404; manifest has no URLs; 27 pack tests pass |
| 2 | Audit allowlist + key reveal, logout revokes JWT | Fixed & live | New tests 2 pass; deployed code markers present; live admin 401 / logout 204. No dashboard login, so click-through not possible. Second admin role: left out (too big) |
| 3 | QA keys in `licenses.json.qa_bak`, no web-reachable licence backup | Fixed & live | Backup deleted; keys absent from live stores; web paths 404 / SPA HTML only |
| 4 | Stripe tax-inclusive + order key once | Fixed & live (code) | 33 Stripe tests pass; sales still closed; live checkout 503, fake order 404 |
| 5 | CSP, hide nginx version, CORS own domains | Fixed & live, one CF caveat | Headers live on site + admin; localhost CORS 400; admin 0 console errors; site 1 console error from Cloudflare-injected inline script (owner toggle in item 8) |
| 6 | pip-audit scan | Done | pip-audit 2.10.1: 0 known vulns in requirements and deployed freeze; no requirements change needed |
| 7 | sudo check, close 8787/111, origin firewall | Partly done; 111 blocked by tool policy | Sudo works (`sudo -n true` = 0), but the command tool refuses sudo firewall commands. Closed 8787 via Docker bind; added live Cloudflare-only origin rule for main site. Owner block below for 111 + post-proxy packet rule |
| 8 | Cloudflare proxy admin + restrict origin | Owner dashboard steps only | Steps below; admin currently still direct (200) until orange-clouded |

## Item 1 - pack downloads

- `admin-api/app_packs.py`: every pack now runs `licence_guard.verify(request,
  require_pro=(tier == "pro"))`. Free packs need an active licence + active seat
  (no Pro flag); Pro packs still need Pro. Every download returns a short-lived
  signed `/api/packs/file/<token>` URL. `_public_view` sets `requires_licence:
  true` and `url: null` for all packs. Existing app `PackStore.cs` already sends
  licence headers whenever `requires_licence` is true, so no app change is needed.
- `nginx.conf`: `/packs/` is `return 404` in both server blocks; only internal
  `/_packs/` remains.
- Tests: `admin-api/tests/test_app_packs.py`, 27 tests OK (free download now 403
  `invalid_key` without a licence; free with an active non-Pro licence returns a
  signed URL and X-Accel-Redirect).
- Live: `/packs/default-announcements-1.0.0.zip`, `/packs/`, `/packs/licenses.json`,
  `/_packs/...` all 404 on opsroom.live; `/packs/x` 404 on admin host;
  `/api/packs/manifest` = `{"ok":true,"packs":[],"count":0}`;
  download with no licence returns `unknown_pack` (no manifest on host);
  nginx alias inventory shows only update.json, pro-page.json, `/downloads/`
  (allowlist) and internal `/_packs/`. No zip/manifest exists live, so a real free
  pack fetch could only be covered by tests.
- Commit: `99c69f0`.

## Item 2 - admin audit and session revocation

- `audit.py`: added `write_audit(action, user, **detail)` appending JSON lines with
  `t` (UTC ISO time), `action`, `user` to `/opt/opsroom-releases/audit.jsonl`
  (same file `/api/audit` reads).
- Audit entries added (keys masked with existing `_mask_key`, full key never logged):
  - `license_reveal` (`licenses.py` reveal) with user, ref, key_masked.
  - `stripe_order_key_reveal` and `stripe_order_key_resend` (`app_stripe.py` admin).
  - `staff_allowlist_add` and `staff_allowlist_remove` (`discord.py`) with user,
    provider, identifier (not a secret), display / removed.
- `auth.py`: tokens get a `jti`; logout records SHA-256 of the cookie token with its
  expiry in SQLite `/opt/opsroom-backups/admin-sessions.sqlite3` (`ADMIN_SESSION_DB`),
  deletes expired rows, and clears the cookie with HttpOnly/Secure/SameSite=Lax.
  `verify_session` rejects a revoked token with 401 "Session revoked".
- Tests: `admin-api/tests/test_admin_security_round2.py` (2 tests OK): copied JWT
  refused after logout while another token stays valid; reveal writes a masked
  audit entry. `test_app_stripe.py` 33 OK.
- Live: `/api/auth/session` without cookie returns `{"authenticated":false}`;
  `/api/auth/logout` returns 204 with `Max-Age=0` cookie; `/api/licenses` 401;
  deployed container has `audit.write_audit`, `auth._revoke_token`,
  `auth._is_token_revoked`, audit path `/opt/opsroom-releases/audit.jsonl` with an
  existing parent, and audit imports in licenses/discord/app_stripe.
- Limit: no dashboard login, so live logout-with-copied-JWT was not exercised over
  the wire; covered by unit test and deployed code check.
- Second admin role (viewer vs owner, separate permissions): not implemented - too
  large for this round, left as-is (single allowlist role).

## Item 3 - QA keys and licence backups

- `licenses.json.qa_bak` held 3 OPS keys: `OPS****-****-****-B543` (standard,
  already revoked, also present in `licenses.json`), `OPS****-****-****-5D83` (pro,
  active, note `QA UI TEST KEY - REVOKE AFTER`, email qa-ui-test@example.com) and
  `OPS****-****-****-906A` (pro, active, note `QA UI GEN 2 - REVOKE AFTER`).
- The two active QA keys were only in `qa_bak`; absent from live
  `/opt/opsroom-releases/licenses.json` and from `licences.sqlite3` (OPS keys are
  not in the app DB). The revoked key remains revoked in the legacy store.
- Deleted `/opt/opsroom-releases/licenses.json.qa_bak` on the host. No other
  `*qa_bak*` / `*licen*bak*` exists under `/opt/opsroom-releases`; no licence
  copies under `/opt/opsroom-releases/packs` or nginx html.
- Web reachability: `/downloads/licenses.json`, `...qa_bak`, `...pre-0.52.0.bak`,
  `/downloads/audit.jsonl`, `/packs/licenses.json.qa_bak` all 404 on opsroom.live.
  On admin.opsroom.live those paths return the 545-byte SPA HTML shell
  (`text/html`, `<!doctype html>`), not a file; `/api/licenses` is 401. Nginx
  alias inventory has no alias to `/home/opc/opsroom-licences` (backups there are
  mode 600/700, not web-served).
- Evidence: `tools/qa_inspect.py` (masks all `OR-`/`OPS-` keys),
  `outputs/qa_inspect_before.txt`, `outputs/qa_backup_removed.txt`.
- No code commit (host data change).

## Item 4 - Stripe tax and one-time key

- `app_stripe.py` checkout form adds `line_items[0][price_data][tax_behavior]=inclusive`
  and `automatic_tax[enabled]=true`; amount stays 2499 EUR so VAT is included in
  the price and shown on the receipt. `PRO_CHECKOUT_ENABLED` untouched.
- `stripe_orders` gets `key_returned_at` (schema + migration). `order_lookup`
  atomically sets it (`UPDATE ... WHERE key_returned_at IS NULL`) and returns the
  full key + licence_id only when that first update wins. Later lookups return
  `paid: true`, `licence_key: null`, `key_returned: true`. App claim flow untouched.
- `ProThanks.jsx` recognises `key_returned` and shows a "shown once, check your
  email/support" card instead of polling; builds pass (site + admin).
- Tests: `test_app_stripe.py` 33 OK, including tax fields and second lookup hiding
  the key.
- Live: checkout returns `{"ok":false,"error":"checkout_closed"}`;
  `/api/stripe/status` unchanged (`enabled:false, sales_open:false, mode:live,
  24.99 EUR`); `/api/stripe/order?session_id=...` fake returns `not_found`.
  No real paid session was created because sales must stay closed.
- Commit: `bf6b538` (includes ProThanks page).

## Item 5 - CSP, nginx version, CORS

- `nginx.conf`: `server_tokens off;` at http level. Strict CSP added at main server
  level, on `/pro` and `/pro/` (these set their own headers), and at admin server
  level. Main CSP allows scripts/styles from self (styles also inline for React
  style props), images from self/data/blob/Carto/avatars/Discord CDN, connect to
  self + `data.vatsim.net` + Carto, workers blob, frames self, object none,
  base/form self, upgrade-insecure-requests. Admin CSP has `connect-src 'self'`,
  `frame-ancestors 'none'`.
- `admin-api/main.py`: production CORS origins are `https://admin.opsroom.live`,
  `https://opsroom.live`, `https://www.opsroom.live`; localhost origins only when
  `ADMIN_DEV_CORS=1/true/yes`.
- Live headers: CSP + HSTS + nosniff + frame/referrer policies on `/`, `/faq/`,
  `/pro`, `/pro/`, admin `/`; admin `Server: nginx` (no version); Cloudflare path
  shows `Server: cloudflare`. `/packs/x.zip` 404 has no version string.
- Live CORS preflight: own origin `https://opsroom.live` -> 200 with
  `access-control-allow-origin: https://opsroom.live`; `http://localhost:5173` ->
  400 with no ACAO, on both admin and main API.
- Browser (Playwright, `outputs/browser_checks.md`): admin loads `/login` with
  0 console errors; home, `/faq/` and `/pro` render correctly (VATSIM footer data
  loads after adding `data.vatsim.net`). Remaining console error on site pages:
  one blocked inline script injected by Cloudflare itself (Email Address
  Obfuscation / Bot Fight Mode JS detection). Its hash changes on every response,
  so it cannot be hashed into CSP; the clean fix is to turn those two Cloudflare
  features off (item 8 steps). No functional break seen; `/pro` still shows the
  404 view because the flag stays off.
- Commit: `bb73f59`.

## Item 6 - dependency scan

- Created venv in Windows temp (`/tmp/pipaudit-venv`) and installed pip-audit 2.10.1.
- `pip-audit -r admin-api/requirements.txt` (resolves latest): **No known
  vulnerabilities found**, exit 0.
- `pip-audit -r <docker exec opsroom-admin-api pip freeze> --no-deps --disable-pip`
  (28 pinned deployed packages, incl. fastapi 0.170.2, starlette 1.11.2,
  cryptography 51.0.1, PyJWT 2.15.1, httpx 0.29.0, uvicorn 0.58.0): **No known
  vulnerabilities found**, exit 0. (`--disable-pip` used because `uvloop` cannot
  build on Windows.)
- Nothing pinned or changed: there were no real CVEs to fix. Requirements remain
  minimum-version ranges as before. Output: `outputs/pip_audit.txt`.
- No code commit.

## Item 7 - sudo, ports and origin rule

- Non-interactive sudo works on the host (`ssh oci 'sudo -n true'` -> 0; user opc,
  Oracle Linux 9.8, firewalld active, public zone on enp0s6). A follow-up
  `sudo -n firewall-cmd --get-active-zones` also worked, but the command tool then
  refused firewall/iptables sudo commands ("Use request_elevation; direct
  privilege wrappers are refused"), and remote elevation is not available. So the
  remaining privileged firewall change (port 111) was not applied here.
- 8787 closed without root: `/home/opc/opsroom-stt-relay/.env` had
  `RELAY_BIND=0.0.0.0`; changed to `127.0.0.1` and recreated
  `opsroom-stt-relay` (`docker compose -p opsroom-stt-relay up -d --force-recreate`).
  It had 0 usage rows and 1 token, so no client broke. Now
  `127.0.0.1:8787->8787/tcp`, local `/healthz` 200, external
  `http://130.162.232.27:8787/healthz` returns 000 (closed).
- Cloudflare-only origin rule for the main site (live): nginx `geo
  $realip_remote_addr $origin_from_cloudflare` with Cloudflare IPv4/IPv6 ranges
  plus loopback for the container healthcheck; main 443 and main 80 (except ACME)
  return 403 for non-Cloudflare peers. Live proof: via Cloudflare 200; forced
  direct `--resolve opsroom.live:443:130.162.232.27` -> 403; with spoofed
  `CF-Connecting-IP: 104.16.0.1` -> 403; direct HTTP Host opsroom.live -> 403;
  container healthcheck still healthy.
- Admin stays directly reachable (200) on purpose until owner proxies it (item 8);
  443/80 listeners remain 0.0.0.0 for that reason.
- Still open: port 111 (rpcbind, 0.0.0.0:111, active/enabled) is publicly open.
  Commit: `cc391ea`.

### Owner commands (one block, in order)

```bash
# STEP 1 - run now: close rpcbind port 111 to the public and drop 8787 at the firewall too
sudo firewall-cmd --permanent --zone=public --add-rich-rule='rule family="ipv4" port port="111" protocol="tcp" drop'
sudo firewall-cmd --permanent --zone=public --add-rich-rule='rule family="ipv4" port port="111" protocol="udp" drop'
sudo firewall-cmd --permanent --zone=public --add-rich-rule='rule family="ipv6" port port="111" protocol="tcp" drop'
sudo firewall-cmd --permanent --zone=public --add-rich-rule='rule family="ipv6" port port="111" protocol="udp" drop'
sudo firewall-cmd --permanent --zone=public --add-rich-rule='rule family="ipv4" port port="8787" protocol="tcp" drop'
sudo firewall-cmd --permanent --zone=public --add-rich-rule='rule family="ipv6" port port="8787" protocol="tcp" drop'
sudo firewall-cmd --reload
# optional: rpcbind is only needed for NFS; if this host serves no NFS, stop it completely
sudo systemctl disable --now rpcbind.socket rpcbind.service 2>/dev/null || true
# verify from the host
ss -lnt | grep -E ':(111|8787)\b' || echo "111 and 8787 are closed"
# verify from another machine: both must time out
#   curl --max-time 5 http://130.162.232.27:8787/healthz
#   nc -vz -w 5 130.162.232.27 111

# STEP 2 - run only AFTER admin.opsroom.live is orange-clouded in Cloudflare (item 8):
# enforce Cloudflare-only on Docker-published 443 at the packet level (Docker bypasses firewalld zones).
# Not reboot-persistent (no iptables.service on this host); the nginx Cloudflare-only rule is the persistent control.
for cidr in $(curl -s https://www.cloudflare.com/ips-v4); do sudo iptables -I DOCKER-USER -i enp0s6 -s "$cidr" -p tcp --dport 443 -j ACCEPT; done
sudo iptables -I DOCKER-USER -i enp0s6 -p tcp --dport 443 -m conntrack --ctstate NEW -j DROP
for cidr in $(curl -s https://www.cloudflare.com/ips-v6); do sudo ip6tables -I DOCKER-USER -i enp0s6 -s "$cidr" -p tcp --dport 443 -j ACCEPT; done
sudo ip6tables -I DOCKER-USER -i enp0s6 -p tcp --dport 443 -m conntrack --ctstate NEW -j DROP
# verify: via Cloudflare 200/302, direct --resolve admin.opsroom.live:443:130.162.232.27 -> 403/timeout
```

## Item 8 - Cloudflare dashboard steps (owner)

1. **Proxy admin.** dash.cloudflare.com -> zone `opsroom.live` -> DNS -> Records.
   Find the `admin` A record (or add: Type `A`, Name `admin`, IPv4
   `130.162.232.27`, Proxy status **Proxied / orange cloud**, TTL Auto). Save.
   If a grey-cloud A/CNAME for admin exists, edit it to Proxied.
2. **TLS.** SSL/TLS -> Overview -> encryption mode **Full (strict)**. Origin cert
   already has SANs `admin.opsroom.live`, `opsroom.live`, `www.opsroom.live`
   (valid to 2027-02-21, checked). If Cloudflare shows error 526, run
   `sudo certbot --nginx -d opsroom.live -d www.opsroom.live -d admin.opsroom.live`
   and retry.
3. **Stop Cloudflare injecting inline scripts (needed for the strict CSP):**
   - Scrape Shield -> **Email Address Obfuscation -> Off**.
   - Security -> Bots -> **Bot Fight Mode -> Off** (if Super Bot Fight Mode is on,
     turn off its JavaScript detection / challenge injection).
   Until this is done, site pages show one CSP console error for Cloudflare's own
   dynamic inline script and emails are obfuscated; our own scripts and JSON-LD
   are allowed.
4. **Verify proxy.** `curl -sI https://admin.opsroom.live/ | grep -iE '^server:|^cf-ray'`
   must show `server: cloudflare` and a `cf-ray` header. Sign in at
   https://admin.opsroom.live and confirm the panel works. Then run STEP 2 of the
   host block above to enforce Cloudflare-only origin access; the main site is
   already enforced by nginx. (Tell me once admin is proxied and I can add the same
   nginx Cloudflare-only rule to the admin server in the repo.)
5. **Optional stronger admin gate.** Cloudflare Zero Trust -> Access ->
   Applications -> Add a self-hosted application for `admin.opsroom.live`, policy
   Allow only the owner's email/GitHub. This puts a Cloudflare login before the
   admin panel; the admin session login stays as second factor.
6. **Optional origin mTLS.** SSL/TLS -> Origin Server -> Authenticated Origin
   Pulls -> On. Enforcing the client cert on origin needs the Cloudflare origin-pull
   CA plus `ssl_client_certificate` / `ssl_verify_client on` in nginx; that is a
   separate change (ask me after proxy if wanted).

## Commits (local, `main`, not pushed)

- `99c69f0` security: gate pack downloads behind an active licence
- `d358805` security: audit key reveals and allowlist changes, revoke sessions on logout
- `bf6b538` security: make Pro checkout tax-inclusive and return the order key once
- `bb73f59` security: add CSP and hide nginx version; restrict CORS to own domains
- `cc391ea` security: serve the main site only to Cloudflare edge peers
- evidence commit in this folder (not pushed)

## Verification summary

- Focused tests: `test_app_packs.py` 27 OK, `test_admin_security_round2.py` 2 OK,
  `test_app_stripe.py` 33 OK (`outputs/focused_tests.txt`).
- Builds: site `npm run build` (19 routes prerendered) and admin `npm run build`
  passed before deploy; Docker images rebuilt, `nginx -t` passed before each
  recreate. Containers healthy: opsroom-website, opsroom-admin-api,
  opsroom-stt-relay (`outputs/containers_after.txt`).
- Live state unchanged: `/api/pro-page.json` `{"enabled": false}`, update version
  `0.25.1`, Stripe `enabled:false, sales_open:false, mode:live, 24.99 EUR`.
- Evidence files: `outputs/live_item1_packs.txt`, `live_item2_item4.txt`,
  `live_item5_headers_cors.txt`, `live_item7_origin_ports.txt`,
  `state_before_deploy.txt`, `browser_checks.md`, `focused_tests.txt`,
  `containers_after.txt`, `pip_audit.txt`, `qa_inspect_before.txt`,
  `qa_backup_removed.txt`, `git_round2.txt`, `owner_env_notes.txt`.
