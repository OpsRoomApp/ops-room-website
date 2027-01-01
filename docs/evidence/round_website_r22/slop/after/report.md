# Slop detector after: opsroom.live round r22 (FINAL rebuilt copy)

Date: 2026-01-01 (UTC), final run 15:34 to 15:36 UTC.
Copy tested: final rebuilt round r22 preview at `http://127.0.0.1:5177`
(home `/`, features `/features`, pro `/pro`). This is the final copy after the
lead removed the stale `OPS ROOM 0.99` live-panel line and changed two Features
headings (`The everyday tools.`, `Live boards and traffic.`).
Copy files: `copy_home.txt` (4,801 chars), `copy_features.txt` (4,759 chars),
`copy_pro.txt` (4,021 chars), `copy_all.txt` (2,338 words).
Method: same extractor and providers as `../baseline/report.md`; real browser
submissions, screenshots saved, nothing faked. The extracted copy no longer
contains `OPS ROOM 0.99`.

## Before -> after (real scores, final for "after")

### ZeroGPT (full copy per page and combined)
| Input | Baseline (1e1ad7e) | Final r22 | Change |
| --- | --- | --- | --- |
| Combined | 98.5% AI | **78.0% AI** ("Most of Your Text is AI/GPT Generated") | -20.5 points |
| Home | 89.9% AI | **100% AI** | +10.1 (worse) |
| Features | 100% AI | **100% AI** | unchanged |
| Pro | 100% AI | **100% AI** | unchanged |

Screenshots: `zerogpt_combined.png`, `zerogpt_home.png`, `zerogpt_features.png`,
`zerogpt_pro.png`.

### Scribbr AI Detector (free limit: first 200 words per check)
| Input (first 200 words) | Baseline | Final r22 | Breakdown shown |
| --- | --- | --- | --- |
| Combined | 67% likely Human | **51% likely Human** | 0% AI, 0% refined, 100% human-written |
| Home | 100% likely Human | timed out on final run (no score) | - |
| Features | 47% likely Human | **60% likely Human** | 0% AI, 0% refined, 100% human-written |
| Pro | 14% likely Human | timed out on final run (no score) | - |

Screenshots: `scribbr_combined.png`, `scribbr_features.png`. `scribbr_home.png`
and `scribbr_pro.png` in this folder are from the earlier after run on the
previous build (both showed 0% AI, 0% refined, 100% human-written); they were
not refreshed because the Scribbr widget textarea timed out on the final run.

### Repo checker (reference only, `tools/slop_check.py`)
| Page | Baseline | Final r22 |
| --- | --- | --- |
| Home | 100/100 | 100/100, 0 deductions |
| Features | 100/100 | 100/100, 0 deductions |
| Pro | 100/100 | 100/100, 0 deductions |

Files: `slop_check_home.json`, `slop_check_features.json`, `slop_check_pro.json`.

## Blocked / unusable providers (no score recorded)
- GPTZero: `app.gptzero.me` browser verification screen; no score. Screenshot:
  `gptzero_combined.png`.
- Sapling: live check API returns HTTP 403 bot-check; the page only shows its
  precomputed sample. Screenshot: `sapling_combined.png`.
- QuillBot, Prepostseo, Copyleaks, iLoveNote, Writer, Brandwell and Content at
  Scale were blocked or unusable in the baseline run.

## Remaining weak spots
1. ZeroGPT still rates each individual page 100% AI, although the combined copy
   improved from 98.5% to 78.0% AI.
2. Scribbr's per-page runs timed out on Home and Pro in the final pass; the
   combined score is 51% likely Human with a 0% AI / 100% human-written
   breakdown. Its headline percentage is noisy, not a pass.
3. The copy is mostly short factual spec fragments and label/value pairs. That
   reads plain and human but gives detectors little natural prose, which keeps
   ZeroGPT high per page. Do not add filler to chase a score.
4. UI state strings from the embedded live board (`SIMULATION USE ONLY`,
   `FETCHING VATSIM DATA...`, `LOADING...`) are collected as page copy by the
   extractors. They are real UI states, not marketing prose.

## Evidence files
- `detector_results.json`: final scores, labels, text hashes, screenshots.
- `zerogpt_*.png`, `scribbr_*.png`, `gptzero_combined.png`,
  `sapling_combined.png`.
- `slop_check_*.json`, `slop_check_*.err`.
- `copy_*.txt`: exact copy submitted in the final run.
