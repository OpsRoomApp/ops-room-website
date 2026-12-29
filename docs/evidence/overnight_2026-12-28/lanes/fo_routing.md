# FO routing round 4 (2026-12-29 03:30-04:00 UTC)

## Result

FO relay now asks FreeLLMAPI for `auto`, which follows a strict priority chain
(routing strategy `priority`). The owner's Cerebras key was present in FreeLLMAPI
but disabled, and the current FreeLLMAPI catalog (2026.12.28) has no Cerebras model
rows, so the key's one working model was registered through the admin API first.
No provider key was added or changed.

## Final priority list (FreeLLMAPI /api/fallback, profile Default, strategy priority)

| # | Model (exact name) | Platform | Notes |
|---|---|---|---|
| 1 | `gpt-oss-120b` | cerebras | Primary. Works on the owner's key; ~230-380 ms. Trial key has a low requests-per-minute limit, so bursts fall back. |
| 2 | `@cf/daily-co/phonellm-mini-alpha-2` | cloudflare | First fallback. Proven fast (~450-950 ms), also the previous pinned model. |
| 3 | `@cf/openai/gpt-oss-120b` | cloudflare | Second fallback, tested live (1.2-1.8 s). |
| 4 | `glm-4.5-flash` | zhipu | Next fallback in the chain. |
| 5 | `@cf/meta/llama-3.3-70b-instruct-fp8-fast` | cloudflare | Next fallback in the chain. |
| - | `z-ai/glm-5.3-flash` | nvidia | Disabled in the chain (hangs; was eating the 8 s budget). |
| - | `@cf/qwen/qwen3.8-27b` | cloudflare | Disabled in the chain (empty completion at finish_reason=length). |

After #5 the remaining 530+ models keep their old priority numbers and still act as
lower fallbacks. FO_LLM_MODEL=auto and FO_LLM_MAX_TOKENS=400 read from the mounted
host .env. FO timeout stays 8 s.

## Changes made through the supported admin path (FreeLLMAPI dashboard API)

- `PATCH /api/keys/platform/cerebras {"enabled": true}` (key was disabled).
- `POST /api/models` x 8 to find working Cerebras models; only
  `gpt-oss-120b` (modelDbId 721) tested OK; the other 7 returned Cerebras 404 and
  were removed with `DELETE /api/models/{id}`.
- `PUT /api/fallback` with the order above; `PUT /api/fallback/routing {"strategy":"priority"}`.
- FO_LLM_MODEL changed from `phonellm-mini-alpha-2` to `auto` in
  `/opt/opsroom-website/.env` in place (backup `env_pre_fo_auto_20261229T033233Z`).
- FO_LLM_MAX_TOKENS=400 added to `.env` (backup `env_pre_fo_maxtokens_20261229T033513Z`):
  at 96 tokens the reasoning model used the whole cap and returned no content on
  half of the requests.

## Live test 1: 10 real questions, valid Pro grant (script fo_routing/retest.py)

QA key with 15 Pro flags, one activated EC P-256 device, ORP1 grant (ttl 300 s),
X-Opsroom-Grant + X-Device-Public-Key sent. Questions and results in
`lanes/raw/fo_routing/routing_result.json`.

| # | Model that answered | Platform | Total latency | Upstream | Fallback | Result |
|---|---|---|---|---|---|---|
| 1 | gpt-oss-120b | cerebras | 0.63 s | 351 ms | none | OK |
| 2 | gpt-oss-120b | cerebras | 0.65 s | 347 ms | none | OK |
| 3 | gpt-oss-120b | cerebras | 0.47 s | 232 ms | none | OK |
| 4 | gpt-oss-120b | cerebras | 0.69 s | 381 ms | none | OK |
| 5 | gpt-oss-120b | cerebras | 0.50 s | 258 ms | none | OK |
| 6 | gpt-oss-120b | cerebras | 0.66 s | 341 ms | none | OK |
| 7 | gpt-oss-120b | cerebras | 0.50 s | 282 ms | none | OK |
| 8 | gpt-oss-120b | cerebras | 0.61 s | 247 ms | none | OK |
| 9 | gpt-oss-120b | cerebras | 0.67 s | 354 ms | none | OK |
| 10 | @cf/daily-co/phonellm-mini-alpha-2 | cloudflare | 0.82 s | 542 ms | cerebras 429 rpm -> #2 | OK |

10/10 answered. 9 by the Cerebras primary. The one fallback was the Cerebras trial
key's requests-per-minute limit (429), not a hang; the answer arrived in 0.82 s total.

## Live test 2: forced failure of the first provider

- Cerebras platform disabled through the admin API (`PATCH /api/keys/platform/cerebras
  {"enabled": false}`). 2 questions: both answered by
  `cloudflare/@cf/daily-co/phonellm-mini-alpha-2` (0.73 s, 0.53 s), 200 OK, no delay.
- Cerebras re-enabled. While its rate-limit penalty was still active the next request
  was still answered by #2 (0.49 s). The next 10-question run after the cooldown
  started again with Cerebras answering #1 (questions 1-9). So fallback works and the
  primary takes over again when its cooldown clears.
- Deep fallback (Cerebras and phonellm both disabled through the admin API): 3 of 3
  answered by `cloudflare/@cf/openai/gpt-oss-120b` in 1.2-1.8 s. Both restored.

## Notes

- FreeLLMAPI charges a short penalty to a model after a rate limit; with strategy
  `priority` the effective priority is priority + penalty. A burst fro
