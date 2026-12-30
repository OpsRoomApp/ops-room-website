# Website round r6 log (UTC)

- 2026-12-30 16:05 UTC: Started Part B. Read DEPLOY_WORKFLOW.md, landing and marketing skills, current Home/Pro source and live state. Live /api/pro-page.json is {"enabled": false}; /api/stripe/status is enabled false, sales_open false; update.json is 0.25.1. /pro live currently renders NotFound client-side because of the Pro switch.
- 2026-12-30 16:05 UTC: Confirmed public/audio/crew/*.mp3 hashes match the app first-officer sample files exactly (8 files, intro and sample per FO).
- 2026-12-30 16:25 UTC: Built local site (npm run build, 20 routes incl /pro). Local preview checks: 1440/1024/390 on / and /pro all 200, 0 horizontal overflow, 0 console errors, 0 broken images (home 4/4, pro 6/6). 8 audio clip buttons played and paused, all 8 mp3 files 200. 28 internal links checked, 0 errors. Lint 0 errors.
- 2026-12-30 16:26 UTC: Local branch is 33 commits ahead of origin/main. Server /opt/opsroom-website is at origin/main 2610777 with 38 modified and 66 untracked files. Plan: push local main, stash server drift with git stash -u, pull --ff-only, rebuild only opsroom-website.
