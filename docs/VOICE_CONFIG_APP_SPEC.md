# Voice config contract for the app (from admin Voice tab)

Status: proposed for the app chat. The admin API already serves this.
Do not edit app source from the admin workstream.

## Endpoint

GET https://opsroom.live/api/voice/config
Optional header: X-Licence-Key (accepted, not required today; the published config holds no secrets).
Query: ?since=<version> returns `{"ok":true,"unchanged":true,"version":N}` when the client already has that version.

200 response:
```json
{
  "ok": true,
  "version": 3,
  "published_at": "2026-12-31T00:30:00+00:00",
  "published_by": "owner",
  "rows": [
    {
      "id": "fo_iris",
      "label": "Iris (first officer)",
      "tts_provider": "elevenlabs",
      "voices": {"elevenlabs": "voice_id", "azure": "voice_id", "local": "en-gb"},
      "speed": 1.0,
      "enabled": true
    }
  ],
  "stt": {
    "provider": "assemblyai",
    "relay_url": "https://opsroom.live/api/stt-relay",
    "monthly_cap_minutes": 120,
    "per_minute_cap_seconds": 60
  }
}
```
Rows: `fo_iris`, `fo_rex`, `fo_sana`, `fo_miles`, `cabin`, `captain`, `ground`, `raas`.
`tts_provider` is one of `elevenlabs`, `azure`, `local`. `stt.provider` is `assemblyai` or `parakeet`.
Keys are never in this payload. Provider API keys stay on the relay.

## What the app must do

1. **Fetch at start.** After the licence call succeeds at app start, send GET /api/voice/config with the same timeout budget. Store the body as the last good copy on disk (keyed by `version`), along with the fetch time.
2. **Fetch on refresh.** Fetch again on every licence refresh and when the user opens the Voice, Announcer or First Officer settings, and on the same timer as the licence refresh. Use `?since=<cached version>`: on `unchanged:true`, keep the cache and do nothing.
3. **Use the published row.** For a speaker row, if `enabled` is false, the voice is off: no TTS for that speaker, fall back to the next enabled provider or silent/local behaviour. Pick `tts_provider`, read `voices[provider]` as the voice id, and pass `speed` to the TTS call (`rate` for Azure, `speed` for ElevenLabs).
4. **Cache the last good copy.** A valid 200 replaces the cache only after it parses with `ok:true`, an integer `version`, and `rows` + `stt`. Never replace a good cache with an error body, an HTML page, a timeout or a partial payload.
5. **Offline and failed fetch.** If the fetch fails (timeout, 5xx, network, bad JSON), keep working with the cached copy and show no error popup. If there is no cache yet, keep the app's built-in defaults. Never block startup, PTT, STT or the licence call on this fetch.
6. **When a cap is reached.** If the relay answers `monthly_cap_reached` or `minute_cap_reached` (HTTP 429, WebSocket close 4429 / error frame), stop calling cloud STT for this session until the next UTC month (monthly cap) or for 60 s (minute cap), and switch STT to `local Parakeet` if `stt.provider` is `assemblyai`; otherwise keep local STT. Show the existing quiet notice, not a hard error. TTS keeps working.
7. **Provider switch while running.** When a refresh returns a higher `version`, apply the new rows on the next utterance or next STT session. Do not interrupt speech already playing or a transcription already streaming.

## Admin side (already built)

- `GET /api/admin/voice`, `PUT /api/admin/voice/publish`, `POST /api/admin/voice/rollback`, `POST /api/admin/voice/preview` on admin.opsroom.live. Session cookie, admin only, audited as `VOICE_CONFIG_PUBLISH`, `VOICE_CONFIG_ROLLBACK`, `VOICE_PREVIEW`.
- Publish bumps `version` and keeps the previous config; rollback restores it as a new version.
- Each publish also writes the STT cap sidecar the STT relay reads as its default for new tokens.
