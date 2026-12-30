# Cloud STT caps per licence, token lifecycle, ElevenLabs cost line and per-licence usage

Last updated: 2026-12-30. Scope: `opsroom-website` server, relay and admin side only.
No app source was changed in this round. The app-side round is queued separately (see section 9).

Related docs: `E:/tmp/stt_research/round2/SPEC.md` (work contract), `E:/tmp/stt_research/round2/COST_MODEL.md`
(prices and 100-user cost model), `E:/tmp/stt_research/round2/LOADTEST.md` (100-user load test).
Pricing and plan notes live in the cost model, not here.

## 1. What this round adds

1. **One STT relay token per Pro licence.** Minted when a Pro licence is issued or activated, revoked when the
   licence is revoked, refunded, charged back or expires. No more shared hand-made token for cloud STT.
2. **Monthly cloud STT cap per licence: 120 minutes per UTC month (default), plus a 60 s/min burst limit.**
   Stored and enforced in the relay DB. Over the cap the relay refuses cloud STT with a clear code; the app
   falls back to local STT. No hard error for the user.
3. **Admin views:** used and remaining minutes per licence on the Licensing page, cap and sync controls through
   the admin API, per-licence monthly summary (STT minutes and TTS characters) on the Billing page.
4. **App view:** `GET /api/licence/stt-relay` gives a Pro app the licence's relay token, cap, used and remaining
   minutes, so the app can show the user and decide when to go local.
5. **ElevenLabs cost line:** ElevenLabs characters (and characters per model) recorded in `usage_meter` next to
   `azure_speech`, an ElevenLabs rate block in `billing.py` (editable in `billing-rates.json`), and a row on the
   Billing page. No flat wrong credit rate: rates are per model family and configurable.

## 2. Per-licence STT tokens and caps

### 2.1 Token lifecycle

- Token name: `lic:<licence_id>` (for example `lic:lic_1a2b3c4d5e6f7a8b`). Token value: `opsr_` + 48 hex chars.
  The relay stores only its SHA-256 hash in `tokens.token_hash`, the same as before.
- **Mint:** when an active Pro licence has no token yet. Pro means `plan = 'pro'` or any flag starting with
  `pro.`, status `active`, and `expires_at` empty/0 or in the future. The mint runs on: Pro licence issue
  (Stripe fulfilment, gift licence), app activation (`POST /api/licence/activate`), app verify
  (`POST /api/licence/verify`), the app call `GET /api/licence/stt-relay`, and the admin `POST /api/stt/admin/sync`
  (also run once at admin-api startup). Minting is idempotent: one token per licence, never rotated on its own.
- **Revoke:** when the licence is no longer active Pro: admin revoke (`/api/licenses/revoke`,
  `app_licences.revoke_licence`), automatic abuse revoke, Stripe refund or chargeback
  (`_revoke_order_by_payment_intent`), expiry. A restored order or extended licence mints/re-activates the same
  token again.
- **Two files are involved.** The relay SQLite DB (`STT_RELAY_DB`, default `/opt/opsroom-stt-relay/relay.db`) is
  the source of truth for caps, token hashes and usage. Admin-api writes `tokens` rows directly into it (the
  admin-api container mounts the relay volume read-write). The plaintext token and the licence mapping live in the
  licence DB (`LICENCE_DB_PATH`, mode 0600, the same file that already holds licence keys) in table:

```
stt_relay_tokens(
    licence_id     TEXT PRIMARY KEY,
    licence_key    TEXT NOT NULL DEFAULT '',
    token          TEXT NOT NULL,             -- plaintext opsr_ token, returned only to that licence's app
    relay_token_id INTEGER,
    name           TEXT NOT NULL,             -- lic:<licence_id>
    monthly_minutes INTEGER NOT NULL DEFAULT 120,
    created_at     INTEGER NOT NULL,
    revoked_at     INTEGER,
    updated_at     INTEGER NOT NULL
)
```

- The relay reads `tokens` from SQLite on every request (no cache), so a new or revoked token works at once.
  Both sides use SQLite WAL and a busy timeout. A token revoked in the relay answers "revoked" (WS close 4403,
  HTTP 403) immediately.
- The old shared token (`opsroom-admin-pc`) keeps working for the admin PC. Tokens without `licence_id` are not
  touched by the sync and keep the default monthly cap.

### 2.2 Relay DB columns (relay 1.1.0, auto-migrated)

`tokens` gains `licence_id TEXT NOT NULL DEFAULT ''` and `monthly_minutes INTEGER NOT NULL DEFAULT 120`.
The legacy `daily_minutes` column is kept for old databases but is no longer enforced. Old databases are migrated
with `ALTER TABLE` on relay start and on first admin-api write.

### 2.3 Caps and over-cap behaviour

- **Monthly cap:** audio seconds recorded in `usage_log` for the token with `started_at` inside the current UTC
  calendar month (plus seconds of a live session), against `monthly_minutes x 60`. Default 120 minutes.
  Resets at 00:00 UTC on day 1 of the next month (`resets_at` in the usage payload).
- **Burst:** audio seconds in any rolling 60 s window against `minute_seconds` (default 60). This is the
  existing per-minute limit, kept.
- **File over cap:** HTTP 429, JSON:

```json
{"ok": false, "code": "monthly_cap_reached",
 "detail": "Cloud STT limit reached for this licence. Continue with local STT.",
 "usage": {"month": "2026-12", "month_minutes": 120.0, "monthly_cap_seconds": 7200,
           "month_remaining_seconds": 0, "month_remaining_minutes": 0.0, "resets_at": 1798761600, "...": "..."}}
```

- **Stream before start over cap:** the relay sends
  `{"type": "error", "code": "monthly_cap_reached", "message": "Cloud STT limit reached for this licence. Continue with local STT."}`
  and closes with code **4429**.
- **Stream that hits the cap mid-stream:** the relay sends the same error event with `code` set to the reason
  (`monthly_cap_reached` or `minute_cap_reached`), then the normal `done` event with `"cap_reached": true` and
  `"cap_code": "monthly_cap_reached"`, and closes with code 4429.
- `code` / `cap_code` is `monthly_cap_reached` when the monthly minutes are spent, `minute_cap_reached` when the
  60 s/min burst is hit.

### 2.4 Relay codes the app can see

| Code | Where | Meaning | App action |
| --- | --- | --- | --- |
| `monthly_cap_reached` | HTTP 429 code, WS error event + close 4429, `done.cap_code` | 120 minute month used up | Fall back to local STT (Parakeet, then Whisper if needed). Show remaining 0 and the reset date. No error toast. |
| `minute_cap_reached` | same | 60 s of audio in the last 60 s | Fall back to local STT for this clip; cloud works again in a few seconds. |
| `token_busy` | HTTP 429 / WS error + close 4429 | one active cloud session per licence already running | Fall back to local STT or retry after the current session ends. |
| `revoked` | HTTP 403 / WS close 4403 | token or licence revoked | Refresh from `GET /api/licence/stt-relay`; if still revoked, local STT. |
| `unauthorized` | HTTP 401 / WS close 4401 | bad token | Fetch the token from admin-api again; then local STT. |
| `assembly_not_configured`, `upstream_unavailable`, `upstream_lost` | 503 / WS 4503 / 4502 | provider or key problem | Local STT. |

The app never shows a hard error for any of these: local STT is the answer. This is the contract for the app
round; the app code is not in this round.

### 2.5 Usage payload (relay `usage` object)

`GET /v1/usage` and every relay response that includes `usage` now carry:

| Field | Meaning |
| --- | --- |
| `month` | `YYYY-MM` (UTC) |
| `month_seconds`, `month_minutes` | audio seconds and minutes used this UTC month (live session included) |
| `monthly_cap_seconds` (cap in minutes is `monthly_minutes` at token top level) | cap |
| `month_remaining_seconds`, `month_remaining_minutes` | cap minus used, not negative |
| `resets_at` | epoch seconds of the next UTC month start |
| `today_seconds`, `today_minutes` | kept for compatibility |
| `last_minute_seconds`, `minute_cap_seconds`, `active_seconds` | burst and in-flight fields |
| `daily_cap_seconds` | legacy alias, now equals `monthly_cap_seconds` |

`GET /v1/usage` also returns `licence_id` at top level. Admin token reports (`token_report`) carry `licence_id`,
`monthly_minutes`, `minute_seconds`, `revoked`, `revoked_at` and the `usage` object above.

## 3. STT relay HTTP API (deploy/stt-relay/relay.py, version 1.1.0)

Admin routes use the `X-Admin-Key` header (`RELAY_ADMIN_KEY`); app routes use the `opsr_` token.

| Method and path | Auth | Body / query | Answer |
| --- | --- | --- | --- |
| `POST /admin/tokens` | admin key | `{name, monthly_minutes?, minute_seconds?, licence_id?}` | 201 `{ok, id, name, token, monthly_minutes, minute_seconds, licence_id}` (token shown once) |
| `PATCH /admin/tokens/{ident}/cap` | admin key | `{monthly_minutes}` (1 to 100000) | 200 `{ok, id, name, monthly_minutes, usage}` |
| `POST /admin/tokens/{ident}/revoke` | admin key | | 200 `{ok, id, revoked: true}` |
| `GET /admin/tokens`, `GET /admin/usage?limit=N` | admin key | | token reports + recent usage log |
| `GET /v1/usage` | `opsr_` token (Bearer or `?token=`) | | `{ok, name, licence_id, usage, log}` |
| `POST /v1/transcribe` | `opsr_` token | WAV / multipart / JSON | transcript + `usage`; 429 with `code` over cap |
| `WS /v1/stream` | `opsr_` token (`?token=` or Bearer) | audio frames | events `begin`, `partial`, `final`, `error`, `done` |
| `GET /healthz` | none | | adds `monthly_minutes_default`, `minute_seconds_default`, `version: "1.1.0"` |

Relay environment variables:

| Variable | Default | Meaning |
| --- | --- | --- |
| `DEFAULT_MONTHLY_MINUTES` | `120` | monthly cap for a new token (`DEFAULT_DAILY_MINUTES` is used only when the new variable is unset) |
| `DEFAULT_MINUTE_SECONDS` | `60` | burst cap per rolling 60 s |
| `RELAY_ADMIN_KEY` | empty | admin HTTP key (empty disables admin routes) |
| `RELAY_DB_PATH` | `/data/relay.db` | SQLite file |
| `ASSEMBLY_AI_API_KEY`, `AAI_*` | | unchanged |

## 4. Admin-api API

### 4.1 Admin panel routes (GitHub session cookie)

| Method and path | Body / query | Answer |
| --- | --- | --- |
| `GET /api/stt/admin/usage?month=YYYY-MM` | month optional (default this UTC month) | `{ok, month, generated_at, relay_store, totals:{licences, pro_active, with_token, used_minutes, cap_minutes}, licences:[{licence_id, key_masked, label, plan, status, expires_at, pro_active, monthly_minutes, used_minutes, used_seconds, remaining_minutes, resets_at, relay_token}]}`. `relay_token` is `active`, `revoked` or `none`. Keys are masked (`...last4`), plaintext tokens and full keys never appear. |
| `POST /api/stt/admin/sync` | | `{ok, checked, active, revoked, errors}`. Re-runs the licence-to-token sync for every licence (same as the startup reconcile). |
| `POST /api/stt/admin/cap` | `{licence_id or ref, monthly_minutes}` | Updates the relay token cap and the mapping; 400 on bad input, 404 when the licence has no token yet. |

`relay_store` is `false` when the relay DB is missing or unreadable (for example in a local test without the
relay volume). The report still lists licences with 0 usage and `relay_token: "none"`.

### 4.2 App route (header `X-Licence-Key`)

`GET /api/licence/stt-relay` (validated with the shared licence guard; active licence required, Pro required):

```json
{"ok": true, "provider": "assemblyai", "configured": true,
 "relay_url": "", "token": "opsr_...",
 "licence_id": "lic_...", "month": "2026-12",
 "monthly_minutes": 120, "minute_seconds": 60,
 "used_minutes": 12.5, "used_seconds": 750.0,
 "remaining_minutes": 107.5, "remaining_seconds": 6450.0,
 "resets_at": 1798761600, "over_cap": false, "fallback": "local"}
```

- The call also mints the token on first use if an active Pro licence has none yet.
- `configured: false` (with an empty `token`) means the relay store is not available on the server. The app
  should treat cloud STT as unavailable and use local STT.
- Non-Pro or revoked licences get the licence guard's normal error, never a token.
- `relay_url` comes from `STT_RELAY_PUBLIC_URL` (empty when not set; the app already has its relay URL setting).

### 4.3 Environment (admin-api container)

| Variable | Default | Meaning |
| --- | --- | --- |
| `STT_RELAY_DB` | `/opt/opsroom-stt-relay/relay.db` | relay SQLite file (shared with the relay, mounted read-write) |
| `STT_MONTHLY_MINUTES` | `120` | default monthly cap for new licence tokens |
| `STT_BURST_SECONDS` | `60` | burst cap for new licence tokens |
| `STT_RELAY_PUBLIC_URL` | empty | relay URL returned to the app by `GET /api/licence/stt-relay` |
| `LICENCE_DB_PATH` | `/opt/opsroom-licences/licences.sqlite3` | licence DB (holds the `stt_relay_tokens` mapping) |
| `BILLING_RATES_FILE` | `/opt/opsroom-backups/billing-rates.json` | ElevenLabs and other rates |
| `BILLING_RATE_<KEY>` | | per-key override, for example `BILLING_RATE_ELEVENLABS_USD_PER_MONTH=22` |

## 5. ElevenLabs cost line

### 5.1 Metering

- Every successful ElevenLabs synthesis records, in `usage_meter` (same SQLite file as `azure_speech`):
  provider `elevenlabs`, metrics `characters` (total characters sent that month), `calls`, and one metric per
  model: `model:<model_id>` (for example `model:eleven_flash_v2_5`, `model:eleven_multilingual_v2`) holding the
  characters sent to that model.
- Metering happens inside `_eleven_synthesize` on success, so prewarm and voice-test lines are counted too (they
  spend real credits). Cache hits never call the provider and are not metered. Failed calls are not metered.
- `azure_speech` metering (`characters`, `seconds`, `calls`, paid key only) is unchanged.
- `usage_meter.get_month()` is the source for the Billing page and survives a restart (SQLite).

### 5.2 Rates (billing.py `DEFAULT_RATES`, editable)

ElevenLabs Creator plan: $22 per month, 131,000 credits. API credit cost per character (ElevenLabs pricing page
FAQ, fetched 2026-12-30): Eleven v4, v3 and Multilingual v2 cost 1 credit per character; Turbo, Flash and
v3 Conversational cost 0.5 credit per character. These defaults are in `billing.py`:

| Rate key | Default | Meaning |
| --- | ---: | --- |
| `elevenlabs_usd_per_month` | 22.0 | Creator plan, USD per month |
| `elevenlabs_credits_per_month` | 131000 | credits in the plan |
| `elevenlabs_credits_per_char_flash` | 0.5 | Flash models |
| `elevenlabs_credits_per_char_turbo` | 0.5 | Turbo models |
| `elevenlabs_credits_per_char_multilingual` | 1.0 | Multilingual v2 |
| `elevenlabs_credits_per_char_v3` | 1.0 | Eleven v3 (and v3 Conversational excepted by the FAQ, set here to 1.0 as configured default for non-Flash v3 ids; adjust if needed) |
| `elevenlabs_credits_per_char_v4` | 1.0 | Eleven v4 |
| `elevenlabs_credits_per_char_default` | 1.0 | any unknown model id, and characters with no model key |

Override in `/opt/opsroom-backups/billing-rates.json` (same file as the other rates, merged over the defaults) or
with `BILLING_RATE_<KEY>` env, for example `BILLING_RATE_ELEVENLABS_CREDITS_PER_CHAR_MULTILINGUAL=1.0`.

### 5.3 Billing page arithmetic

- `credits = sum over models (characters_for_model x credits_per_char_for_model)`; characters with no model key
  use the default rate.
- `cost_mtd = credits / elevenlabs_credits_per_month x elevenlabs_usd_per_month` (plan share).
  `projected = cost_mtd x days_in_month / day`.
- The usage row is `ElevenLabs` with characters, calls and estimated credits; the rate column shows the plan
  price, credits and the per-character credit rates.
- **Plan share is not the invoice.** The real charge is the flat $22 while usage stays inside 131,000 credits.
  Enter the real invoice in Monthly costs to override the meter for the true expense.
- The estimate is to be corrected after one month of real usage: adjust the rate keys (no code change) and, if
  needed, the plan price or credits in the same file.

## 6. Per-licence monthly summary

- `GET /api/billing/summary` now also returns `usage.licences`:
  `{month, relay_store, items: [{licence_id, label, key_masked, plan, status, stt_used_minutes, stt_cap_minutes, stt_remaining_minutes, tts_characters, tts_requests}], totals: {licences, stt_minutes, tts_characters, tts_requests}}`.
  STT minutes come from the relay DB (`stt_relay_link.licence_usage_report`), TTS characters from the voice DB
  `voice_usage` table summed over the month (`app_voice.monthly_licence_tts`). Both are read defensively: a
  missing DB or module gives an empty list and never breaks the Billing page.
- Billing page: new section **Per licence this month** (Licence, Plan, State, Cloud STT minutes used / cap,
  Remaining, TTS characters) with a totals row.
- Licensing page: new section **Cloud STT (speech relay) this month** (Licence, Plan, State, Relay token, Used
  minutes, Remaining minutes, Cap minutes) with totals, a Refresh button and a Sync button
  (`POST /api/stt/admin/sync`). It reads `GET /api/stt/admin/usage`.

## 7. Files changed or added in this round

Relay (`opsroom-website/deploy/stt-relay/`):
- `relay.py`: version 1.1.0, monthly cap and burst, migration, licence fields, admin cap route, usage fields,
  over-cap codes.
- `tests/test_relay_monthly.py` (new): migration, caps, rollover, burst, over-cap HTTP and WS, report math,
  restart persistence.

Admin-api (`opsroom-website/admin-api/`):
- `stt_relay_link.py` (new): mint, revoke, sync, reconcile, per-licence usage report, cap update.
- `stt_relay_api.py` (new): `/api/stt/admin/*` and `GET /api/licence/stt-relay`.
- `app_licences.py`, `licenses.py`, `app_stripe.py`, `app_gifts.py`, `main.py`: licence lifecycle hooks, router
  registration, startup reconcile.
- `app_voice.py`: ElevenLabs `usage_meter` recording, `monthly_licence_tts`.
- `billing.py`: ElevenLabs rates, manual cost item, usage row, `usage.licences` per-licence summary.
- `tests/test_stt_relay_link.py`, `tests/test_elevenlabs_billing.py` (new), `tests/test_billing.py` (adjusted).
- `../docker-compose.yml`: relay volume read-write for admin-api, new STT env defaults.
- `../.env.example`: STT env documentation.

Admin UI (`opsroom-website/admin/src/pages/`): `Billing.jsx` (ElevenLabs row, per-licence table),
`Licensing.jsx` (Cloud STT section). Built to `admin/dist`.

Tools: `opsroom-website/tools/loadtest/` (load test harness, mocks, README) and evidence under
`E:/tmp/stt_research/round2/`.

## 8. Deploy steps (OCI, when approved)

Do not deploy from an unverified state. Steps, in order:

1. Back up `/opt/opsroom-backups/billing-rates.json` and the relay volume
   (`/var/lib/docker/volumes/opsroom-stt-relay-data/_data/relay.db`) before touching anything.
2. Relay: rebuild and restart the `opsroom-stt-relay` container from the updated `relay.py` (version 1.1.0). The
   relay migrates its own DB on start. Check `curl -s http://127.0.0.1:8787/healthz` shows
   `"version": "1.1.0"`, `"monthly_minutes_default": 120`, `"minute_seconds_default": 60`.
3. Admin-api compose: the relay volume mount for admin-api must be read-write (`:rw`) and the env
   `STT_MONTHLY_MINUTES=120`, `STT_BURST_SECONDS=60` (and `STT_RELAY_PUBLIC_URL` if the relay gets a public URL)
   must be set. Rebuild `admin-api` and recreate that container only.
4. Startup reconcile runs automatically. Or press Sync on the Licensing page or call `POST /api/stt/admin/sync`.
   Existing active Pro licences get a token; revoked ones get none.
5. Optional: add ElevenLabs rate overrides to `/opt/opsroom-backups/billing-rates.json` (the defaults already
   match the 2026-12-30 FAQ). Enter the real ElevenLabs monthly invoice in Monthly costs to override the meter.
6. Copy the rebuilt admin UI (`admin/dist`) to the nginx admin folder as in the earlier rounds.
7. Check: Billing page shows the ElevenLabs row and the per-licence table; Licensing page shows the Cloud STT
   section with capped minutes; `GET /api/licence/stt-relay` with a real Pro key returns a token and remaining
   minutes.

Disk rule: keep every build output, NuGet, npm cache, log and scratch file on `E:` (never the C: root; C: is
nearly full). The model download (about 662 MB plus about 23 MB native DLLs) is app-side and must go to the
app's data folder, not the C: root; nothing in this round downloads models.

Rollback: stop using the new admin-api and relay images, restore the previous `relay.py` and admin-api image.
Relay DB changes are additive columns; the old relay ignores them. The `stt_relay_tokens` table stays harmless.

## 9. App-side round handoff (queued, not in this chat)

The app round starts after the current app round ends. It must:

1. **Primary local engine:** add Parakeet TDT 0.6B v2 int8 ONNX through the sherpa-onnx 2.0.4 NuGet packages
   (in-process, 4 threads; model about 662 MB plus about 23 MB native DLLs, into the app's data folder, never
   the C: root). Keep Whisper installed as fallback only, and as the fallback when Parakeet or its runtime fails
   to load. Do not keep Whisper as the default. Add the approved CC-BY-4.0 attribution line (NVIDIA Parakeet TDT
   0.6B v2, CC-BY-4.0, int8 quantisation by csukuangfj/sherpa-onnx) to the third-party notices.
2. **Relay token from admin-api:** after activation (and on a cached basis, for example at start and when the
   token changes), call `GET /api/licence/stt-relay` with `X-Licence-Key` and store `token` and `relay_url` in
   the speech secrets instead of the shared hand-made token. Refresh when the relay answers `unauthorized` or
   `revoked`.
3. **Local fallback, no hard error:** on relay HTTP 429 with `code` in `monthly_cap_reached`,
   `minute_cap_reached`, `token_busy`, or on WS error/close codes 4429, `upstream_unavailable`/`upstream_lost`,
   `assembly_not_configured`, or `configured: false` from admin-api, switch to local STT without an error dialog.
   The transcript still arrives; a subtle note may say cloud minutes are used up and local STT is in use.
4. **Show usage:** from the `GET /api/licence/stt-relay` response show used and remaining cloud STT minutes and
   the reset date (UTC month). Keep `GET /v1/usage` as a secondary source (it returns the same month fields).
5. **Leave TTS as is** this round except that the shared licence token change must not break cloud voices
   (voices use `X-Licence-Key` and the voice relay, not the STT relay token). Verify the voice and STT relay
   settings never overwrite each other.

Not in the app round: no cap logic in the app, no billing UI in the app, no new model download beyond the
approved Parakeet v2 payload.

## 10. What is verified and what is not

- Verified by tests in this round: the relay migration and cap logic; the licence sync, revoke and report;
  ElevenLabs metering and billing arithmetic; the admin build. See `E:/tmp/stt_research/round2/LOG.md` for the
  commands and results.
- Load behaviour (100 concurrent STT sessions and 100 concurrent TTS calls, Azure F0 against S0, fallback on) is
  measured with mock providers (no real cloud calls); see `E:/tmp/stt_research/round2/LOADTEST.md`. Real
  AssemblyAI, Azure and ElevenLabs rate limits were not hit on live accounts.
- ElevenLabs extra-credit price and the Azure S0 price today are not independently verified (see the cost model).
- No real user traffic yet: the 120 minute cap, 60 s/min burst and ElevenLabs credit rates are to be confirmed
  after one month of real usage; all are configuration, not code.
