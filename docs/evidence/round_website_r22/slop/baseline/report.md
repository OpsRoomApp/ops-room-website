# Slop detector baseline: opsroom.live before round r22

Date: 2026-01-01 (UTC)
Copy tested: live site at commit `1e1ad7e` (before the r22 rewrite).
Pages: `https://opsroom.live/`, `https://opsroom.live/features/`, `https://opsroom.live/pro/`.
Copy source files: `copy_home.txt` (835 words), `copy_features.txt` (698 words), `copy_pro.txt` (347 words), `copy_all.txt` (1,880 words combined).
The visible text was extracted with nav, header, footer, script and style removed, using a browser User-Agent.

## Working public detectors (real results)

### ZeroGPT (full copy per page and combined)
| Input | Result | Label shown |
| --- | --- | --- |
| Combined (all 3 pages) | 98.5% AI | "Your Text is AI/GPT Generated" |
| Home | 89.9% AI | "Your Text is AI/GPT Generated" |
| Features | 100% AI | "Your Text is AI/GPT Generated" |
| Pro | 100% AI | "Your Text is AI/GPT Generated" |

Screenshots: `zerogpt_combined.png`, `zerogpt_home.png`, `zerogpt_features.png`, `zerogpt_pro.png`.

### Scribbr AI Detector (free limit: 200 words per check)
Scribbr's free tier rejects text over 200 words, so each input is the first 200 words of that copy, clearly labelled `_first200words` in `detector_results.json`.
| Input (first 200 words) | Result | Breakdown |
| --- | --- | --- |
| Combined | 67% likely Human | 14% AI-generated, 58% AI-refined, 28% human-written |
| Home | 100% likely Human | (per screenshot) |
| Features | 47% likely Human | (per screenshot) |
| Pro | 14% likely Human | 74% AI-generated, 6% AI-refined, 20% human-written |

Screenshots: `scribbr_combined.png`, `scribbr_home.png`, `scribbr_features.png`, `scribbr_pro.png`.

## Blocked / unusable detectors (no score recorded, nothing faked)
- **GPTZero** (`gptzero.me` -> `app.gptzero.me`): landing textarea accepts copy and opens the app, but the app shows "Hang on while we verify your browser" and never returns a score (headless and headed Chrome both blocked). Screenshot: `gptzero_combined.png`.
- **Sapling** (`sapling.ai/ai-content-detector`): editor accepts copy, but the live detector API `/api/v1/web/aidetect` returns HTTP 403 (Cloudflare Turnstile bot check). The page only shows its precomputed 511-character sample ("Mixed: one passage is likely AI-generated"), which is not our copy, so no score is recorded. Screenshot: `sapling_combined.png`.
- **QuillBot**: Cloudflare "Just a moment..." security page.
- **Prepostseo**: stayed on "Processing... 0%" for 50 s.
- **CopyLeaks / iLoveNote / Writer / Brandwell / Content at Scale**: no usable free tool without login, or Cloudflare 520.
- **Undetectable.ai**: free detector requires trial/sign-in path; not used.

## Repo's own deterministic checker (reference only)
`python opsroom-website/tools/slop_check.py <live URL> --checkout-off --json`
- Home: 100/100 (pass, no deductions)
- Features: 100/100 (pass, no deductions)
- Pro: 100/100 (pass, no deductions)

Files: `slop_check_home.json`, `slop_check_features.json`, `slop_check_pro.json`.

## Notes
- ZeroGPT flags almost all marketing copy as high-percentage AI, so treat its 89.9-100% baseline as the main "before" number to reduce.
- Scribbr's 200-word limit makes its number a proxy for the opening of the page, not the full copy.
- The baseline shows the old copy (Home 89.9% and Features/Pro 100% on ZeroGPT). The after run must use the same inputs and method.

## After-run command (lead)
From `opsroom-website/`:

1. Build and start the local preview on `127.0.0.1:5177` (with the new copy).
2. Run:
```
cd docs/evidence/round_website_r22/slop
python run_detectors.py --base http://127.0.0.1:5177 --out after --per-page
```
This saves `after/copy_*.txt`, `after/detector_results.json` and screenshots `after/zerogpt_*.png`, `after/scribbr_*.png`, `after/gptzero_*.png` (blocked), `after/sapling_*.png` (blocked). It uses the same first-200-word rule for Scribbr and the same full-copy input for ZeroGPT.

3. For the repo checker on the built copy:
```
python tools/slop_check.py http://127.0.0.1:5177/ --checkout-off --json > docs/evidence/round_website_r22/slop/after/slop_check_home.json
python tools/slop_check.py http://127.0.0.1:5177/features --checkout-off --json > docs/evidence/round_website_r22/slop/after/slop_check_features.json
python tools/slop_check.py http://127.0.0.1:5177/pro --checkout-off --json > docs/evidence/round_website_r22/slop/after/slop_check_pro.json
```
