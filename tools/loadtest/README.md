# OPS ROOM STT relay and TTS load test

Local load test for the speech side of Ops Room. It starts the REAL relay
(`deploy/stt-relay/relay.py`) and the REAL voice API (`admin-api/app_voice.py`) as
in-process uvicorn servers, replaces AssemblyAI, Azure Speech and ElevenLabs with local
mock upstreams, seeds temporary Pro licences and relay tokens, and fires concurrent clients.
No cloud call, no real key, no change to any production file or database.

## Run

```
cd opsroom-website
python tools/loadtest/loadtest.py --clients 100 --out E:/tmp/stt_research/round2/loadtest
python tools/loadtest/loadtest.py --quick            # 10 clients smoke run
```

Files written to `--out`: `loadtest_results.json` (all counters and latency percentiles) and
`LOADTEST.md` (tables). Exit code 0 on a completed run.

## Files

- `mock_assemblyai.py`: local websocket server on 127.0.0.1. Checks the relay's key, sends
  `Begin`, a partial `Turn` every 0.5 s of audio, a final `Turn` and `Termination` on
  `Terminate`. Optional `max_concurrent` close (1013) and latency knobs.
- `mock_tts.py`: local HTTP server with three routes. `/f0/tts` = Azure Speech free F0 key
  (20 requests per rolling 60 s, then HTTP 429 with `Retry-After: 60`), `/s0/tts` = paid S0
  key (no per-minute limit), `/eleven/<voice>` = ElevenLabs (`pcm_24000`). Every call waits
  `latency_ms` (default 40 ms) and returns real audio bytes.
- `loadtest.py`: harness. Seeds temp licence DB + relay DB, mints one relay token per Pro
  licence through `admin-api/stt_relay_link.py` (falls back to a direct relay token if the
  link module is missing), starts both servers and the mocks, runs the scenarios, writes
  the results.

## Scenarios

STT (`/v1/stream`, 16 kHz PCM, 100 distinct tokens = 100 licences):

| Scenario | What it shows |
| --- | --- |
| `stt_baseline` | 100 concurrent 2 s websocket sessions, fresh monthly cap |
| `stt_cap_fallback_off` | 50 of 100 tokens already at the 120 min monthly cap; no local engine |
| `stt_cap_fallback_on` | same with the app's local fallback: refused sessions finish locally (0.55 s per clip) |

TTS (`/api/voice/tts`, one request per licence, unique text = cache miss):

| Scenario | What it shows |
| --- | --- |
| `tts_azure_f0_only` | only the F0 key (20 req/min) in the shape the app uses, no fallback |
| `tts_azure_f0_only_fallback` | same, local voice fallback on (0.30 s per line) |
| `tts_azure_f0_then_s0` | student F0 first, paid S0 in the same request (current app design) |
| `tts_azure_s0_only` | S0 only |
| `tts_elevenlabs` | 100 concurrent ElevenLabs Flash lines through the mock |
| `tts_elevenlabs_cap_fallback` | fair-use cap reached (`fair_use_cap`, 429): 100% local, 0 provider calls |

The "local fallback" is a latency model, not the local engine itself: 0.55 s per STT clip is
the round-1 Parakeet v2 C# measurement (4 threads), 0.30 s per TTS line is an estimate.

## What is measured

- STT: connect latency, first relay event, total session time (p50/p95/p99), close codes,
  per-scenario outcome counts, error codes (`monthly_cap_reached`, `minute_cap_reached`,
  `token_busy`), cloud sessions started and cloud sessions avoided by the fallback.
- TTS: HTTP status histogram, error codes (`provider_error`, `fair_use_cap`, `rate_limited`),
  server handler time (`X-Voice-Latency-Ms`) and client total time, provider calls that
  reached the mock (F0 allowed, F0 429, S0, ElevenLabs), peak provider concurrency.

## Notes and limits

- The mock AssemblyAI has no concurrency limit by default (`max_concurrent=None`); the real
  AssemblyAI concurrent-stream quota of the account is not verified by this test.
- The mock ElevenLabs has no concurrency or credit limit; the real Creator plan concurrency
  limit is not simulated here.
- Everything runs on one PC (one process for both servers). Numbers show the shape of the
  queueing and the break points, not production capacity.
- Real per-request cost of the admin voice path is dominated by local SQLite writes (cache
  row + fair-use row + metrics per cache miss), not by the provider. The `server handler`
  column separates that from network queueing.
