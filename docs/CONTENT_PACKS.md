# Content packs (announcements and airline backgrounds)

Content packs let OPS ROOM download announcement packs and airline background
images on demand. Packs update without a new installer: the app reads the
manifest, compares versions, and downloads only what changed.

## Where packs live

On OCI: `/opt/opsroom-releases/packs/` holds the zip files and `manifest.json`.
nginx serves that folder at `https://opsroom.live/packs/` (Cloudflare is in
front). The app fetches `https://admin.opsroom.live/api/packs/manifest`.

## Manifest format

`manifest.json`:

```json
{"packs": [
  {"id": "default-announcements", "name": "Default announcements",
   "summary": "Cabin PA set", "version": "1.0.0",
   "file": "default-announcements-1.0.0.zip", "size": 12345,
   "sha256": "<64 hex>", "tier": "free", "rights": "owned",
   "updated_at": "2026-12-26T20:00:00Z"}
]}
```

`tier` is `free` or `pro`. `rights` must be `owned`.

## Free and Pro rule

- Free packs: open to everyone. No licence needed.
- Pro packs: need a valid Pro licence (active, Pro flag, active device seat).
- Never move something that is free today behind Pro. The bundled
  `Announcements/Default` and `audio_wav` stay in the installer and stay free.

## Download flow

1. Free pack: `POST /api/packs/download {id}` returns `url: /packs/<file>`.
   The app downloads it directly.
2. Pro pack: the app sends its licence key and device proof headers to
   `POST /api/packs/download {id}`. admin-api checks the licence through
   `licence_guard` and returns a short-lived signed URL
   `/api/packs/file/<token>` (5 minutes by default, `PACK_URL_TTL_SECONDS`).
3. `GET /api/packs/file/<token>` checks the HMAC and expiry, then returns
   `X-Accel-Redirect: /_packs/<file>`. nginx serves the zip from the internal
   `/_packs/` location. The zip path is never taken from the request.
4. The app checks the zip SHA-256 against the manifest, caches it under the
   user data folder, and falls back to the bundled content with a plain
   message when the server is unreachable.

## Env vars (admin-api)

| Name | Default | What it does |
|---|---|---|
| `PACKS_DIR` | `/opt/opsroom-releases/packs` | Pack folder with `manifest.json` |
| `PACK_URL_SECRET` | derived from `JWT_SECRET` | HMAC secret for signed URLs |
| `PACK_URL_TTL_SECONDS` | `300` | Signed URL lifetime |
| `PACKS_RATE_LIMIT_PER_MIN` | `60` | In-memory per-IP request limit |

nginx needs `location /_packs/ { internal; alias /opt/opsroom-releases/packs/; }`
and the public `/packs/` alias to the same folder.

## Adding a pack (no assistant needed)

Run from `opsroom-website/`:

```bash
# Build locally first (no upload)
python tools/pack_builder.py --folder ./packs_src/default-announcements \
  --id default-announcements --name "Default announcements" \
  --summary "Cabin PA set" --version 1.0.0 --tier free --rights owned

# Build and upload to OCI (uses ~/.ssh/oracle_oci)
python tools/pack_builder.py --folder ./packs_src/airline-bg \
  --id airline-bg --name "Airline backgrounds" --summary "bg images" \
  --version 1.1.0 --tier pro --rights owned --upload

# Remove a pack
python tools/pack_builder.py --remove --id airline-bg --packs-dir ./packs-out
```

The builder makes a deterministic zip, computes size and SHA-256, adds the
manifest entry, and uploads the zip first, then the manifest. It refuses to
overwrite an existing version with different bytes: bump `--version`.
`--packs-dir` defaults to `./packs-out`.

## Rights rule

Only ship files the owner has the rights to. The builder refuses to run
unless `--rights owned` is given.

Status today:

- Owner-owned and already bundled free in the installer:
  `Announcements/Default` (18 OGG files) and `audio_wav` (21 WAV files).
- **Not to be shipped**: the Honeywell voice package (`raas_voice/female`,
  36 `.opus` RAAS clips) and the `fnx-announcements` airline packs (airline
  announcement folders and `bg.png` / `bg.jpg` backgrounds) found on the PC.
  Both are third-party work with no licence file. Ship them only after the
  owner confirms in writing that he holds redistribution rights.
