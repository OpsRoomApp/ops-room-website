# Admin portal roadmap rewrite (unpublished draft)

Status: **draft only, nothing was written to the live roadmap.** The live roadmap
(`/opt/opsroom-roadmap/roadmap.sqlite3`, public API `/api/public/roadmap`) is still
revision 33 with sprint label `v0.26 Development` (15 completed / 7 in_progress / 4 planned).
The live Pro roadmap (`pro_roadmap_items`) is still 4 planned items.

## Files

- `drafts/roadmap_v1.0.0_draft.json` - the new roadmap: sprint label `v1.0.0`, 42 public
  items (40 completed / 1 in_progress / 1 planned) and 4 Pro items (1 completed /
  1 in_progress / 2 planned). Each item has a `verified` note with the code evidence.
- `publish_roadmap_draft.py` - publish script. Default is a dry run; `--apply` writes
  the draft into the live databases inside the `opsroom-admin-api` container over
  `ssh oci`. It makes timestamped backups of the roadmap DB and the Pro rows first,
  and running it a second time changes nothing (idempotent).
- `backups/roadmap_live_rev33_2026-12-27.json` + `.sqlite3.bak` - backup of the live
  roadmap before any change.
- `backups/pro_roadmap_live_2026-12-27.json` - backup of the live Pro roadmap before
  any change.

## Publish later (owner only)

```bash
# dry run: shows the projected counts and changes, writes nothing
python opsroom-website/tools/roadmap/publish_roadmap_draft.py

# apply: backs up the live data, then writes the draft
python opsroom-website/tools/roadmap/publish_roadmap_draft.py --apply
```

The script requires `ssh oci` to work on the machine that runs it. It can also be
tested against local SQLite copies with `--local --roadmap-db <path> --pro-db <path>`.

## Before / after counts

| List | Before (live rev 33) | After (draft) |
| --- | --- | --- |
| Sprint label | v0.26 Development | v1.0.0 |
| Public items | 26 (15 done / 7 in progress / 4 planned) | 42 (40 done / 1 in progress / 1 planned) |
| Pro items | 4 planned | 4 (1 done / 1 in progress / 2 planned) |

Remaining not built: GSX passenger-door hold-open for cabin cleaning (in progress),
key-moment auto-capture timeline (planned), Pro airline cloud voice packs (in progress),
Pro streamer scene packs and Black Box share links (planned).

The offline fallback list in `ops-control-bot/src/bot/cogs/releases.py`
(`ROADMAP_DATA`) now matches this draft.
