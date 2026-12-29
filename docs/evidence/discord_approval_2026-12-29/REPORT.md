# OPS ROOM Discord changes - 2026-12-29 (owner-approved)

Guild: OPS ROOM | Operations Centre (`1522060678113001473`).

## Applied

| Item | Change | Result |
|---|---|---|
| 1 | Create role `X-Plane 12`; add to onboarding and `#choose-roles` | OK. Role id `1587482885911220416`, colour `#3B82F6`, position 12, not hoisted, not mentionable. Onboarding option id `1587483888085893242`. 12 self-role buttons in 3 rows. |
| 5 | `#beta-feedback` deny VIEW for `@everyone` | OK. `@everyone` overwrite deny includes VIEW_CHANNEL (1024). Staff roles still view. |
| 7 | `OPS CONTROL` keep Administrator, set not mentionable | **Blocked by Discord (needs owner UI click).** `OPS CONTROL` is the bot's own managed top role; PATCH returns 403 Missing Permissions. Administrator is kept. Mentionable is still **true**. Owner: Server Settings > Roles > OPS CONTROL > turn off 'Allow anyone to @mention this role'. |
| 9 | `Pro` not mentionable; move `Pro` and cosmetic roles above `Member` | OK. `Pro` mentionable=false. Order: Pro 20, Now Flying 19, Butter 18, Photographer of the Week 17, Member 16. |
| 10 | Public updates + safety alerts channels -> `#announcements` | **Blocked by Discord.** `#announcements` is an Announcement channel (type 5); Discord rejects it for both settings with `INVALID_CHANNEL` and silently clears public updates. Only Text channels (type 0) are accepted (tested: `#general`, `#release-notes`). Both fields are back at their original value `#moderator-only` (`1532756714468675584`). Owner must pick a text channel or keep as is. |
| 13 | Add server description; no 2FA requirement | OK. Description: `OPS ROOM | Operations Centre. Flight simulation operations tools for MSFS 2020, MSFS 2024 and X-Plane 12.`. MFA level unchanged at 0; verification level unchanged at 1 (Low). |
| 14 | Fix `#downloads` embed link | OK. Embed url and field now `https://opsroom.live/download`; installer and ZIP links unchanged. |
| 15 | Delete message `1586774402727411763` | OK. Message gone (404 on GET). |
| 16 | Pin rules, verification, choose-roles, ticket panel and downloads messages | OK. All 5 messages report `pinned: true`. |
| 17 | Update `#choose-roles` embed for X-Plane 12 and make it nicer; bot buttons match | OK. Live panel matches bot `SELF_ROLE_BUTTONS`: True. X-Plane id matches: True. Embed updated: True. Bot deployed commit `a7e5177`, 39 cogs loaded, 0 failed. |
| 20 | Close stale ticket #13 in bot DB | OK. `status=closed`, closed_at 2026-12-29T14:55:17+00:00, closed_by owner (307113452760203266), reason 'Closed as stale: archived channel, no transcript'. Open tickets now 0. DB backup at `/tmp/ops-control.db.bak_ticket13_20261229`. |
| 22 | Find `server-hub`, do not delete | OK (read-only). Exists: id `1568039830376419361`, channel type **20** (Discord 'server hub' channel), `parent_id: null`, position 0, not archived (no thread_metadata), no permission overwrites, 0 messages. It is not hidden by permissions; Discord keeps type 20 out of the normal category list (and rejects moving it into a category). Not deleted. |
| 2, 11, 12 | On hold | Untouched: `#general` overwrite still empty `@everyone`; verification level still Low; onboarding default channels unchanged. |
| 3, 4, 6, 8, 18, 19, 21 | Owner said no change | Untouched: `#decoy-ops`, `#atis-metar-notams`, `#submit-ticket` position, invites/create-invite, archived `#tickets` name. |

## Bot flow verification

- Bot restarted on OCI (`docker compose up -d --build`), container `Up`, log shows `Cog loading complete -- 39 loaded, 0 failed`.
- No new errors in the bot log after the restart (older `opsroom.live/api/public/releases` 523 errors at 14:18 are before the restart).
- Persistent views registered at startup (tickets, verify, role panel); no startup exception.
- Live `#choose-roles` message components match the bot code exactly: **True** (12 buttons, same ids, labels, row grouping).
- Bot role position: `OPS CONTROL` position 33, above all self-role roles (highest self-role: MSFS 2020 at 14). It can still assign/remove all self roles.
- Per-file test runs: 29 of 30 test files pass (100% of role panel tests, 7/7). One existing test fails in `tests/test_scambait.py` (`test_scambait_message_soft_bans_and_warns` expects a channel message count of 1); it is unrelated to roles and was not changed.
- Live button clicks and new-member onboarding cannot be simulated from the API; those paths are covered by the role panel unit tests and the live component/id check above.
- Ticket #13 closed in DB; ticket panel and ticket close/transcript unit tests pass (5 + 12 + 10 tests). Verification, Pro, moderation, dynamic roles, career ladder, photo of week, VATSIM, release notes tests pass.

## Role-by-role table (live, after changes)

| Pos | Role | Colour | Hoist | Mentionable | Permissions summary |
|---:|---|---|---|---|---|
| 34 | Operations Director | #9B59B6 | yes | no | **Administrator** (all permissions) |
| 33 | OPS CONTROL | none | yes | yes | **Administrator** (all permissions) |
| 32 | System Admin | #F1C40F | yes | no | create_instant_invite, kick_members, ban_members, manage_channels, view_audit_log, manage_events, moderate_members, create_events |
| 31 | Developer | #770204 | yes | no | create_instant_invite, manage_events, create_events |
| 30 | Beta Coordinator | #801F54 | yes | yes | create_instant_invite, manage_events, create_events |
| 29 | Moderator | #00D4FF | yes | yes | create_instant_invite, kick_members, ban_members, view_audit_log, manage_events, moderate_members, create_events |
| 28 | Support Dispatch | #59DD54 | yes | yes | create_instant_invite, moderate_members |
| 27 | separator (-------------) | none | no | no | none |
| 26 | Content Creator | #FF0000 | yes | no | none |
| 25 | Supporter | #E91E63 | yes | no | none |
| 24 | Server Booster | #F47FFF | no | no | create_instant_invite |
| 23 | Verified Tester | #9E6060 | yes | no | none |
| 22 | Public Beta | #529000 | no | no | none |
| 21 | Contributor | #1EFF00 | no | no | none |
| 20 | Pro | #E8B44A | yes | no | none |
| 19 | Now Flying | #22C55E | yes | no | none |
| 18 | Butter | #FACC15 | yes | no | none |
| 17 | Photographer of the Week | #EC4899 | yes | no | none |
| 16 | Member | #7283DB | yes | no | create_instant_invite |
| 15 | separator (-------------) | none | no | no | none |
| 14 | MSFS 2020 | #749BFD | no | no | none |
| 13 | MSFS 2024 | #004EAD | no | no | none |
| 12 | X-Plane 12 | #3B82F6 | no | no | none |
| 11 | VATSIM Pilot | #494DC9 | no | no | none |
| 10 | Streamer | #9146FF | yes | no | none |
| 9 | separator (-------------) | none | no | no | none |
| 8 | Dispatch | #1ABC9C | no | no | none |
| 7 | Briefing | #75BE81 | no | no | none |
| 6 | VATSIM FIDS | #504D22 | no | no | none |
| 5 | Ground Control | #5699A1 | no | no | none |
| 4 | Performance | #88527B | no | no | none |
| 3 | Camera and Charts | #61C95D | no | no | none |
| 2 | OBS Tools | #BD7319 | no | no | none |
| 1 | Live Map | #B43D3D | no | no | none |
| 0 | @everyone | none | no | no | create_instant_invite, connect |

### Notes on roles

- `X-Plane 12` is new, not hoisted, not mentionable, no server permissions. It sits in the simulator group: MSFS 2020 (14), MSFS 2024 (13), X-Plane 12 (12), VATSIM Pilot (11).
- `Pro`, `Now Flying`, `Butter`, `Photographer of the Week` are now above `Member` (16) and below `Contributor` (21).
- `OPS CONTROL` still has Administrator and is still mentionable (see item 7 above; needs one UI click).
- Separator roles stay normal roles, not mentionable, not offered in `#choose-roles`.
- Staff roles, `Verified Tester`, `Public Beta`, `Contributor`, `Content Creator`, `Supporter`, `Server Booster`, `Streamer` are not in `#choose-roles`.

## Channel-by-channel permission table (effective, live)

Legend: **view, send** = VIEW_CHANNEL + SEND_MESSAGES; **view only** = VIEW_CHANNEL, no SEND; **hidden** = no VIEW_CHANNEL; voice shows connect/speak. `moderator` column is the Moderator staff role. The bot `OPS CONTROL` has Administrator, so it can read and post in every channel. Threads inherit their parent channel.

| Category | Channel | Type | @everyone | Member | Pro | Moderator |
|---|---|---|---|---|---|---|
| none (top level) | #server-hub | server hub | view, send | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 00 \| RECEPTION | #decoy-ops | text | view, send (manage, attach, embed) | view, send (manage, attach, embed) | view, send (manage, attach, embed) | view only |
| 00 \| RECEPTION | #arrivals | text | view only | view only | view only | view only |
| 00 \| RECEPTION | #rules | text | view only | view only | view only | view only |
| 00 \| RECEPTION | #announcements | announcement | view only | view only | view only | view only |
| 00 \| RECEPTION | #downloads | text | view only | view only | view only | view only |
| 00 \| RECEPTION | #release-notes | text | view only | view only | view only | view only |
| 00 \| RECEPTION | #roadmap | text | view only | view only | view only | view only |
| 00 \| RECEPTION | #resources | text | view only | view only | view only | view only |
| 00 \| RECEPTION | #choose-roles | text | view only | view only | view only | view only |
| 00 \| RECEPTION | #verification | text | view only | view only | view only | view only |
| 01 \| PUBLIC OPS FLOOR | #general | text | view, send | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 01 \| PUBLIC OPS FLOOR | #msfs-chat | text | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 01 \| PUBLIC OPS FLOOR | #xplane-chat | text | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 01 \| PUBLIC OPS FLOOR | #vatsim-ops | text | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 01 \| PUBLIC OPS FLOOR | #screenshots-and-setups | text | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 01 \| PUBLIC OPS FLOOR | #videos-and-streams | text | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 01 \| PUBLIC OPS FLOOR | #photo-of-the-week | text | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 02 \| PRO | #pro | text | hidden | hidden | view, send (attach, embed) | view, send (manage, attach, embed) |
| 02 \| PRO | #pro-support | text | hidden | hidden | view, send (attach, embed) | view, send (manage, attach, embed) |
| 02 \| PRO | #pro-lounge | text | hidden | hidden | view, send (attach, embed) | view, send (manage, attach, embed) |
| 02 \| PRO | #pro-preview | text | hidden | hidden | view, send (attach, embed) | view, send (manage, attach, embed) |
| 03 \| SUPPORT DESK | #submit-ticket | text | hidden | view only | view only | view, send (manage, attach, embed) |
| 03 \| SUPPORT DESK | #support-general | text | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 03 \| SUPPORT DESK | #known-issues | text | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 03 \| SUPPORT DESK | #installation-help | forum | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 03 \| SUPPORT DESK | #feedback-and-feature-requests | forum | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 03 \| SUPPORT DESK | #bugs | forum | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 03 \| SUPPORT DESK | #planned-features | text | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 04 \| PUBLIC BETA | #beta-notams | text | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 04 \| PUBLIC BETA | #test-reports | text | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 04 \| PUBLIC BETA | #update-discussion | text | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 04 \| PUBLIC BETA | #compatibility-reports | forum | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 04 \| PUBLIC BETA | #beta-feedback-forum | forum | hidden | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 05 \| LIVE OPERATIONS | #atis-metar-notams | text | view, send | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 05 \| LIVE OPERATIONS | #vatsim-events | text | view only | view only | view only | view only |
| 05 \| LIVE OPERATIONS | #live-ops | text | view, send | view, send (attach, embed) | view, send (attach, embed) | view, send (manage, attach, embed) |
| 05 \| LIVE OPERATIONS | #career-ladder | text | view only | view only | view only | view only |
| VOICE \| OPERATIONS | #Dispatch Desk | voice | connect | connect speak | connect speak | connect speak |
| VOICE \| OPERATIONS | #Ramp Control | voice | connect | connect speak | connect speak | connect speak |
| VOICE \| OPERATIONS | #Briefing Room | voice | connect | connect speak | connect speak | connect speak |
| VOICE \| OPERATIONS | #Quiet Cockpit | voice | connect | connect speak | connect speak | connect speak |
| 06 \| CREW AREA | #staff-briefing | text | hidden | hidden | hidden | view, send (manage, attach, embed) |
| 06 \| CREW AREA | #moderation-log | text | hidden | hidden | hidden | view, send (manage, attach, embed) |
| 06 \| CREW AREA | #release-planning | text | hidden | hidden | hidden | view, send (manage, attach, embed) |
| 06 \| CREW AREA | #moderator-only | text | hidden | hidden | hidden | view, send (manage, attach, embed) |
| 06 \| CREW AREA | #logs | text | hidden | hidden | hidden | view, send (manage, attach, embed) |
| 07 \| TICKETS AND SUPPORT | #tickets | text | hidden | hidden | hidden | view, send (manage, attach, embed) |
| 99 \| ARCHIVE | #support | forum | hidden | hidden | hidden | view, send (manage, attach, embed) |
| 99 \| ARCHIVE | #bug-reports | text | hidden | hidden | hidden | view, send (manage, attach, embed) |
| 99 \| ARCHIVE | #support-log | text | hidden | hidden | hidden | view, send (manage, attach, embed) |
| 99 \| ARCHIVE | #ticket-13-valor | text | hidden | hidden | hidden | view, send (manage, attach, embed) |
| 99 \| ARCHIVE | #tickets | text | hidden | hidden | hidden | view, send (manage, attach, embed) |
| 99 \| ARCHIVE | #beta-feedback | text | hidden | view only | view only | view only |

### Channel notes

- `#beta-feedback` is now hidden from `@everyone` and still viewable by staff roles (`Moderator`, `System Admin`, `Developer`, `Support Dispatch`, `Beta Coordinator`, `Operations Director`) and `OPS CONTROL`.
- `#decoy-ops` and `#atis-metar-notams` are unchanged per owner decision. `#decoy-ops` still lets `@everyone` view/send/manage messages and threads (intentional honeytrap).
- `#general` is unchanged (on hold): `@everyone` can still view and send because its channel-level `@everyone` overwrite cancels the category deny.
- Public updates and safety alerts still point to `#moderator-only` (item 10 blocked, see above).
- `server-hub` is type 20 (Discord server hub), top level, no overwrites; not shown in the normal channel list. Not deleted.
