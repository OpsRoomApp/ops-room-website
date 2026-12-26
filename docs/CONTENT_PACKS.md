# Content packs (announcements and airline backgrounds)

Content packs let OPS ROOM download announcement packs and airline background
images on demand. Packs update without a new installer: the app reads the
manifest, compares versions, and downloads only what changed.

**Round 0.59.0 rule:** every airline announcement pack and every airline
background image lives on the server only, free packs included. Nothing
airline-specific ships in the installer. The installer ships only the owner's
RAAS sound clips and the default announcements folder.

## Where packs live

On OCI: `/opt/opsroom-releases/packs/` holds the zip files and `manifest.json`.
nginx serves that folder at `https://opsroom.live/packs/` (Cloudflare is in
front). The app fetches `https://admin.opsroom.live/api/packs/manifest`.

## Manifest format

`manifest.json`:

```json
{"packs": [
  {"id": "baw-announcements", "name": "BAW announcements",
   "summary": "Speedbird cabin PA", "version": "1.0.0",
   "file": "baw-announcements-1.0.0.zip", "size": 12345,
   "sha256": "<64 hex>", "tier": "pro",
   "airline": "BAW", "kind": "announcements", "rights": "owned",
   "updated_at": "2026-12-26T20:00:00Z"}
]}
```

| Field | Required | Meaning |
|---|---|---|
| `id` | yes | Pack slug: lowercase letters, digits, `-` or `_`, max 64 |
| `name` | yes | Display name |
| `summary` | yes | One short line |
| `version` | yes | Version text, e.g. `1.0.0`; the app updates when this changes |
| `file` | yes | Zip file name in the packs folder |
| `size` | yes | Zip size in bytes (checked after download) |
| `sha256` | yes | Zip SHA-256 (checked after download) |
| `tier` | yes | `free` or `pro` |
| `airline` | no | 2-4 letter/digit IATA or ICAO airline code, stored UPPERCASE (e.g. `BAW`, `LH`, `DLH`). Empty or absent = general pack, no airline match. A bad value is treated as empty |
| `kind` | no | `announcements` (default), `background`, `mixed` or `raas`. An unknown value falls back to `announcements` |
| `rights` | yes | Must be `owned` |
| `updated_at` | yes | UTC time, written by the builder |

The public manifest (`GET /api/packs/manifest`) includes `airline` and `kind`
for every pack. Old manifest entries without these two fields still load with
`airline: ""` and `kind: "announcements"`.

## Free and Pro rule

- Free packs: open to everyone. No licence needed.
- Pro packs: need a valid Pro licence (active, Pro flag, active device seat).
- Free and Pro airline packs both live on OCI only. The installer has no
  airline announcements and no airline backgrounds.
- Never move something that is free today behind Pro. The default
  announcements folder and the RAAS clips stay bundled in the installer and
  stay free.

## Auto download in the app

The app knows the airline from the SimBrief callsign (`general.icao_airline`).
It reads the manifest and finds the pack whose `airline` matches:

1. Not installed: the app downloads it in the background by itself and shows a
   small progress bar the first time. After that the pack is local and works
   offline.
2. Installed: the app compares `version`. A newer version downloads in the
   background and replaces the old one.
3. Pro pack without a valid licence: the app does not download. It shows one
   inline line such as "BAW announcements are in Pro" next to a small lock on
   the pack picker. That line is the only place that asks for a tap, to buy or
   activate Pro.
4. Server error or offline: the app falls back to the bundled default
   announcements with one plain message. No popup repeat.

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

# Airline announcements pack for BAW, Pro, uploaded to OCI
python tools/pack_builder.py --folder ./packs_src/baw \
  --id baw-announcements --name "BAW announcements" --summary "Speedbird cabin PA" \
  --version 1.0.0 --tier pro --rights owned \
  --airline BAW --kind announcements --upload

# Airline backgrounds pack for Lufthansa (ICAO code DLH), free, uploaded to OCI
python tools/pack_builder.py --folder ./packs_src/lufthansa-bg \
  --id lufthansa-bg --name "Lufthansa backgrounds" --summary "bg images" \
  --version 1.1.0 --tier free --rights owned \
  --airline DLH --kind background --upload

# Remove a pack
python tools/pack_builder.py --remove --id airline-bg --packs-dir ./packs-out
```

The builder makes a deterministic zip, computes size and SHA-256, adds the
manifest entry, and uploads the zip first, then the manifest. It refuses to
overwrite an existing version with different bytes: bump `--version`.
`--packs-dir` defaults to `./packs-out`.

`--airline` is optional. Use a 2-4 letter/digit IATA or ICAO code (for example
`BAW`, `LH`, `DLH`). The builder stores it UPPERCASE and refuses a bad value.
`--kind` is one of `announcements` (default), `background`, `mixed` or `raas`.
Rebuilding the same version with the same bytes is a no-op, but it updates
`airline` and `kind` on the existing entry when you give new values.

## Rights rule

Only ship files the owner has the rights to. The builder refuses to run
unless `--rights owned` is given.

Status today (round 0.59.0):

- Bundled in the installer: the default announcements folder
  (`Announcements/Default`, 18 OGG files) and the owner's RAAS sound clips
  (36 `.opus` files, `data/raas/female`). The owner confirmed in round 0.59.0
  that the RAAS clips are his own and gave permission to ship them in the app.
  Decision note: `opsroom-app/source-dotnet/docs/evidence/round_0_59_0/raas_rights_decision.md`.
- Server only (OCI packs folder), free and Pro: all airline announcement packs
  and airline background images.
- **Still not to be shipped**: the `fnx-announcements` airline packs (airline
  announcement folders and `bg.png` / `bg.jpg` backgrounds) found on the PC.
  They are third-party work with no licence file. The owner's permission is
  still needed before they go on OCI.
