# OPS ROOM Discord server audit - read-only

Date: 2026-12-29
Guild: OPS ROOM | Operations Centre (1522060678113001473), owner exzonom (307113452760203266)
Members: about 101 (24 online). Channels: 64 (10 categories + 54 channels/threads level). Roles: 34.
Method: GET only to Discord API v10 from OCI with the OPS CONTROL bot token (token never printed or saved). Bot source at `ops-control-bot/src/bot/` read for intended setup. DB read read-only at `/opt/ops-control-bot/data/ops-control.db`. Raw dump (no secrets): `raw_guild.json`, `extra.json`. Derived tables: `analyze.txt`, `eff.txt`.
Nothing on Discord, the bot or the server was changed.

## Issues, ranked

### HIGH

1. **`#general` is open to unverified users (read and write).**
   Channel `general` id 1522225570711077034 has its own `@everyone` overwrite with allow=0, deny=0. A channel-level `@everyone` overwrite replaces the category overwrite, so the `01 | PUBLIC OPS FLOOR` category deny VIEW_CHANNEL is cancelled for `@everyone`. Effective for `@everyone` (no roles): VIEW_CHANNEL = yes, SEND_MESSAGES = yes, ATTACH_FILES = no, EMBED_LINKS = no. `#general` is also an onboarding default channel (`default_channel_ids`), so a brand-new member can read and post there before clicking Verify. Every other channel in the category correctly denies VIEW_CHANNEL to `@everyone`.
   Fix: delete the empty `@everyone` overwrite on `#general` (sync with category), or set the same deny as the category: deny VIEW_CHANNEL for `@everyone`.

2. **`#decoy-ops` gives `@everyone` MANAGE_MESSAGES and MANAGE_THREADS.**
   Channel `decoy-ops` id 1536709558704283800 overwrite for `@everyone`: allow ADD_REACTIONS, VIEW_CHANNEL, SEND_MESSAGES, **MANAGE_MESSAGES**, EMBED_LINKS, ATTACH_FILES, READ_MESSAGE_HISTORY, USE_EXTERNAL_EMOJIS, **MANAGE_THREADS**, CREATE_PUBLIC_THREADS, CREATE_PRIVATE_THREADS, USE_EXTERNAL_STICKERS, SEND_MESSAGES_IN_THREADS; deny none. Any unverified user can delete messages, manage threads and post links/attachments there. Sending is intended for the bait; managing other messages is not (the bot warning embed can be deleted).
   Fix: in `#decoy-ops` `@everyone` overwrite remove MANAGE_MESSAGES, MANAGE_THREADS, CREATE_PUBLIC_THREADS, CREATE_PRIVATE_THREADS. Keep VIEW_CHANNEL, SEND_MESSAGES, ADD_REACTIONS, READ_MESSAGE_HISTORY. Optionally deny ATTACH_FILES and EMBED_LINKS to stop link/attachment spam.

3. **Guild public updates / safety alerts channel points to a private staff channel.**
   `public_updates_channel_id` = 1532756714468675584 = `#moderator-only` (topic "Staff-only moderation notes and alerts", `@everyone` denied VIEW). `safety_alerts_channel_id` is the same channel. Discord community updates and safety alerts must go to a public channel.
   Fix: set both to `#announcements` (1522225431242080377) or `#moderator-only`'s staff visibility is not acceptable. Recommended: `#announcements`.

4. **Onboarding "Which sim do you use?" has no X-Plane 12 option, and no X-Plane 12 role exists.**
   Onboarding prompt 1533080319370989680 has only "MSFS 2020" (role 1522242332051902495) and "MSFS 2024" (role 1522242451816054814). The role list has MSFS 2020 and MSFS 2024 only. The `#choose-roles` panel (message 1537244010836394055) has buttons for MSFS 2020 and MSFS 2024 only, and its embed says "**Simulators:** MSFS 2020 | MSFS 2024". The bot's `/roles` command does list X-Plane 12, and `#xplane-chat` exists, so the server is inconsistent.
   Fix: create role `X-Plane 12` (below `Member`, above the label separator, color e.g. 0x3b82f6), add an option "X-Plane 12" to the onboarding prompt with that role, add a self-role button `role:id:<new id>` to the `#choose-roles` panel and update its embed text, and add the new role id to `SELF_ROLE_BUTTONS` in `ops-control-bot/src/bot/cogs/roles_cog.py` for the bot panel.

### MEDIUM

5. **`#atis-metar-notams` accepts messages from `@everyone` (including unverified).**
   Channel 1522235406819786782 has no overwrites and the category `05 | LIVE OPERATIONS` has none. Effective `@everyone`: VIEW yes, SEND yes. It is a bot feed channel. `#vatsim-events` and `#career-ladder` are correctly read-only for `@everyone`; this one is not.
   Fix: add `@everyone` overwrite deny SEND_MESSAGES, CREATE_PUBLIC_THREADS, CREATE_PRIVATE_THREADS, SEND_MESSAGES_IN_THREADS (match `#vatsim-events`). The bot has Administrator, so it still posts.

6. **`@everyone` and `Member` can create invites; a non-staff member owns a permanent invite.**
   `@everyone` role has CREATE_INSTANT_INVITE; `Member` role also has it. Live invites: `Dv6fNAjhAt` (#arrivals, permanent, 126 uses, owner), `tNscx7C64b` (#arrivals, permanent, 0 uses, owner), `GkjQk47QXn` (#resources, permanent, 0 uses, inviter `ballerg` 350213550788050944, only roles Member + MSFS 2024), `aP5fcRECs` (Dispatch Desk voice, expires 2027-01-19, inviter f7r.json), `kV6QQnRvH` (#vatsim-events, expires 2027-01-26, inviter owner).
   Fix: revoke `GkjQk47QXn` and the short-lived member invites `aP5fcRECs`, `kV6QQnRvH` if not needed. Remove CREATE_INSTANT_INVITE from `@everyone` and `Member`; keep a controlled invite for staff/owner only.

7. **`#downloads` message contains a broken link (`/downloads` is 404).**
   Message 1538176370583142453 field "Downloads page" links `https://opsroom.live/downloads` (checked 2026-12-29: HTTP 404). The real site route is `/download`. The two file links (installer 0.25.1, ZIP 0.25.1) are correct and match live 0.25.1.
   Fix: edit the message field to `https://opsroom.live/download`.

8. **Stray test message in `#submit-ticket`.**
   Message 1586774402727411763 by OPS CONTROL, 2026-12-27 15:54 UTC: "probe-public-thread". Visible to all members in the ticket panel channel above the real panel embed (1532857311293604024).
   Fix: delete message 1586774402727411763.

9. **Bot has Administrator, not least privilege.**
   `OPS CONTROL` role 1532786008926589008 has ADMINISTRATOR plus all other bits; it is hoisted and mentionable. It works, but it can do anything and a compromised token owns the server. The role is also mentionable (`@OPS CONTROL` pings the bot role).
   Fix: remove Administrator; keep the permissions the cogs use: VIEW_CHANNEL, SEND_MESSAGES, SEND_MESSAGES_IN_THREADS, EMBED_LINKS, ATTACH_FILES, READ_MESSAGE_HISTORY, MANAGE_MESSAGES, MANAGE_CHANNELS, MANAGE_ROLES, MANAGE_THREADS, CREATE_PUBLIC_THREADS, CREATE_PRIVATE_THREADS, KICK_MEMBERS, BAN_MEMBERS, MODERATE_MEMBERS, MUTE_MEMBERS, MANAGE_NICKNAMES, MANAGE_EVENTS, CREATE_EVENTS, MANAGE_GUILD, VIEW_AUDIT_LOG, ADD_REACTIONS, USE_APPLICATION_COMMANDS. Test every flow after (verify, ticket open/close/transcript, role panel, moderation, photo, live-ops, Pro role). Also set the role to not mentionable.

10. **Ticket config is split across two categories; SUPPORT_CATEGORY_ID does not hold tickets.**
    `SUPPORT_CATEGORY_ID` = 1532835008186683463 = category `07 | TICKETS AND SUPPORT`, which contains only `#tickets` (transcripts, 1532835195844038666). Tickets are private threads under `#submit-ticket` (1522225886282121447), which sits in category `03 | SUPPORT DESK`. The old `_create_ticket_channel` helper uses SUPPORT_CATEGORY_ID; the live thread flow (`_create_ticket_thread`) uses `TICKET_PANEL_CHANNEL_ID` and ignores the category. Ticket #17 thread 1587267194474201122 is a private thread under `#submit-ticket` (confirmed).
    Fix: choose one layout. Recommended: move `#submit-ticket` to `#07 | TICKETS AND SUPPORT` next to `#tickets`, rename that category if needed, or set SUPPORT_CATEGORY_ID to the category that holds the panel. Do not leave a ticket category with only transcripts.

11. **Stale open ticket #13 hangs in the archive.**
    DB ticket 13 (Valor, created 2026-08-31, status `open`, channel 1543820096722567218 = `#ticket-13-valor` in `99 | ARCHIVE`, claimed by owner) has no thread metadata and no transcript. It is the only `open` ticket in the DB but its channel is archived.
    Fix: close ticket 13 in the DB/bot (or generate/attach its transcript), then confirm the stale closer handles old channel tickets. Low code impact.

12. **Verification wall is weak and partly bypassed.**
    Guild verification level = 1 (Low, only email verified). `@everyone` can still view and write in `#general` (issue 1), `#decoy-ops` (issue 2), `#atis-metar-notams` (issue 5), `#live-ops` (intended community feed), `#beta-feedback` archive (read-only), and the four voice rooms. New members get no roles (no Unverified role; `VERIFY_UNVERIFIED_ROLE_ID` is empty), so the wall is only the channel overwrites.
    Fix: after fixing 1/2/5, raise server verification level to Medium (or High if you want), and optionally set `VERIFY_UNVERIFIED_ROLE_ID` to a read-only Unverified role granted on join. If you add that role, give it VIEW on reception only and remove it in verify (code already supports it).

13. **Permanent invite created by a regular member on `#resources`.**
    See issue 6: `GkjQk47QXn`, inviter `ballerg` (roles Member, MSFS 2024), 0 uses, never expires. This shows Member can invite; revoke it.

14. **Key messages are not pinned.**
    Pins exist only in `#staff-briefing` (1 pin). `#rules` (1537211822011191326), `#verification` (1536772819843686501), `#choose-roles` (1537244010836394055), `#submit-ticket` panel (1532857311293604024), `#downloads` (1538176370583142453) are not pinned.
    Fix: pin those five messages; unpin the staff-briefing pin if it was temporary.

### LOW

15. **Pro role is mentionable and sits at position 1.**
    Role `Pro` 1586740511526359091: mentionable=True, position 1 (same as Now Flying, Butter, Photographer of the Week), below `Member` (position 15) and below the separator roles. Hoisted at the bottom of the member list. Anyone can ping `@Pro`.
    Fix: set Pro mentionable=False; move Pro (and Now Flying, Butter, Photographer of the Week) above `Member` and below the separator at 14, e.g. Pro 15, Now Flying 14, Butter 13, Photographer 12 (or a dedicated "COSMETIC ROLES" group). The bot has admin so assigning is not blocked today.

16. **Separator roles are normal roles and appear as assignable.**
    Three roles named `-------------` (1532760666233110749 pos 22, 1532760785137303663 pos 14, 1532761035302502460 pos 9). They are fine as separators but non-managed and visible in role pickers. Make them not mentionable (already off), and keep them out of onboarding/self-role lists (they are).

17. **`#tickets` name is duplicated.**
    Active `#tickets` 1532835195844038666 in `07 | TICKETS AND SUPPORT`; archived `#tickets` 1522235694620344381 (topic "Staff notes about support tickets") in `99 | ARCHIVE`. Different IDs, same visible name in different categories. Low risk; rename the archive one to `ticket-notes-archive` if you want clarity.

18. **Archive channels still visible to `@everyone`.**
    `#beta-feedback` 1522235025712742471 in `99 | ARCHIVE` is viewable by `@everyone` (send denied). The rest of the archive denies VIEW to `@everyone`. If the archive should be staff-only, add deny VIEW_CHANNEL for `@everyone` on `#beta-feedback`.

19. **Unparented channel `server-hub`.**
    Channel 1568039830376419361 `server-hub`, type 20, no category, `@everyone` has VIEW and SEND. It is not in the category tree. Check what this channel is used for; if it is a leftover, delete or move it into a category and restrict send.

20. **Guild has no description; MFA level 0.**
    `description` is null; `mfa_level` = 0. Optional: add a one-line description; enable "Require 2FA for moderator actions" if any staff role has moderation perms (Moderator, System Admin, Operations Director, OPS CONTROL).

21. **Ticket 16 content is placeholder text.**
    Ticket 16 subject "Brief description of your issue", description "Describe ur issue in detail, Add relevant information.", priority "Low, Normal or High". Same for the thread name `ticket-14-slwfroggy-brief-description-of-your-issue`. Ticket 17 says "Help i cant write". This suggests a user submitted the modal with only placeholder-like text; check the modal after the recent thread-permission fix. No action unless it repeats.

22. **Announcement `@everyone` is plain text, not a ping.**
    Announcements message 1537211822011191326-era older post has "Hello @everyone ," as plain content (not a mention, no issue, just note). Also the latest announcement "Sneak peek of the new Career Mode, coming with the new update!" has no link. No action required.

23. **Bot's `#resources` post is fine.** #resources is read-only to members; the old posts by royale2072 (Sept 30) predate the overwrite. No action.

## What is fine

- Bot member `OPS CONTROL` (1532784515418951721) has role `OPS CONTROL`; it works everywhere because of Administrator. Every configured channel/role ID in `/opt/ops-control-bot/.env` exists in this guild (checked all 35 IDs).
- Ticket panel message exists in `#submit-ticket` with persistent buttons `support:create_ticket` and `support:report_bug`; private ticket threads are created under `#submit-ticket`, the creator is added, the thread `ticket-15-slwfroggy-ban` is archived and locked after close; transcripts channel `#tickets` receives Ticket Closed embeds; transcripts URL `https://opsroom.live/transcripts/17` is the live host format.
- Verification button message exists in `#verification` (message 1536772819843686501, custom_id `verify:grant`), stored in `guild_settings.verify_message`, and the welcome flow posts a welcome image + verify prompt in `#arrivals` (latest 2026-12-29).
- Role panel in `#choose-roles` matches the bot's `SELF_ROLE_BUTTONS` (11 buttons, all 11 role IDs exist and match). The panel excludes staff, Pro, Verified Tester, Public Beta.
- Rules message is complete (12 rules) with appeal link `https://opsroom.live/appeal`; decoy warning embed links the same appeal URL. Both live links answer 200 (appeal checked earlier).
- Pro category `02 | PRO` and four Pro channels (`#pro`, `#pro-support`, `#pro-lounge`, `#pro-preview`) are hidden from `@everyone`; `@Pro` and staff can view and post; the bot can post. `PRO_ROLE_ID` and `PRO_CHANNEL_ID` match.
- Release channel `#release-notes` and `#downloads` show 0.25.1, which matches live `/api/update.json` 0.25.1. Installer and ZIP links in the download embed use the live `/downloads/...` paths.
- `@everyone` cannot post in `#announcements`, `#downloads`, `#release-notes`, `#roadmap`, `#rules`, `#arrivals`, `#choose-roles`, `#verification`, `#vatsim-events`, `#career-ladder`.
- `#vatsim-events`, `#live-ops`, `#career-ladder`, `#bugs`, `#planned-features`, `#photo-of-the-week` and all Pro/staff channels exist and have overwrites that match their purpose (except the issues above).
- Channel IDs for tracker, scam bait, verify, photo, career ladder and planned features all exist and match `.env`.

## Exact changes I would make (need owner approval)

Create:
1. Role `X-Plane 12` (color 0x3b82f6, hoist false, mentionable false), placed under `Member` in the simulator group. Add it to onboarding prompt 1533080319370989680 and to the `#choose-roles` panel (+ bot `SELF_ROLE_BUTTONS`).

Edit channel permission overwrites:
2. `#general` (1522225570711077034): delete the empty `@everyone` overwrite so it inherits the category, or set `@everyone` deny VIEW_CHANNEL (recommended: sync with category `01 | PUBLIC OPS FLOOR`).
3. `#decoy-ops` (1536709558704283800): `@everyone` remove allow MANAGE_MESSAGES, MANAGE_THREADS, CREATE_PUBLIC_THREADS, CREATE_PRIVATE_THREADS (optionally also deny ATTACH_FILES, EMBED_LINKS). Keep VIEW and SEND.
4. `#atis-metar-notams` (1522235406819786782): add `@everyone` deny SEND_MESSAGES, CREATE_PUBLIC_THREADS, CREATE_PRIVATE_THREADS, SEND_MESSAGES_IN_THREADS.
5. `#beta-feedback` (1522235025712742471): add `@everyone` deny VIEW_CHANNEL (if archive should be staff-only).
6. `#submit-ticket` (1522225886282121447): move to category `07 | TICKETS AND SUPPORT` (1532835008186683463) next to `#tickets`, or point SUPPORT_CATEGORY_ID to `03 | SUPPORT DESK` and rename; pick one.

Edit roles:
7. `OPS CONTROL` (1532786008926589008): remove ADMINISTRATOR, grant the minimal permissions listed in issue 9; set mentionable false. Test bot flows after.
8. `@everyone` and `Member` (1532769094011588850): remove CREATE_INSTANT_INVITE.
9. `Pro` (1586740511526359091): set mentionable false; move positions so Pro/Now Flying/Butter/Photographer sit above Member (see issue 15).

Edit guild settings:
10. Set public updates channel and safety alerts channel to `#announcements` (1522225431242080377).
11. Set guild verification level to Medium (or High).
12. Optionally remove `#general` (1522225570711077034) and category `05 | LIVE OPERATIONS` (1522223687716175942) from onboarding `default_channel_ids`, keep `#00 | RECEPTION`, `#rules`, `#arrivals`, `#verification`.
13. Optionally set a one-line guild description; enable 2FA requirement for moderation.

Messages:
14. Edit `#downloads` embed message 1538176370583142453: change `https://opsroom.live/downloads` to `https://opsroom.live/download`.
15. Delete stray bot message 1586774402727411763 ("probe-public-thread") in `#submit-ticket`.
16. Pin: `#rules` 1537211822011191326, `#verification` 1536772819843686501, `#choose-roles` 1537244010836394055, `#submit-ticket` 1532857311293604024, `#downloads` 1538176370583142453.
17. Update `#choose-roles` message 1537244010836394055 embed to list X-Plane 12 and add its button when the role exists.

Invites:
18. Revoke invite `GkjQk47QXn` (created by Member `ballerg`); revoke `aP5fcRECs` and `kV6QQnRvH` if not in use (both expire in Jan 2027). Keep the two owner `#arrivals` invites.
19. Decide whether members may invite at all (currently `@everyone` can).

Data:
20. Close stale ticket 13 (channel 1543820096722567218 in archive) in the bot DB and mark it closed/archived; confirm whether ticket 16 placeholder content matters.
21. Optional: rename archived `#tickets` 1522235694620344381 to `ticket-notes-archive`.
22. Optional: delete or move `server-hub` (1568039830376419361).

## Evidence index

- `opsroom-website/docs/evidence/discord_audit/raw_guild.json` - full read-only API dump (guild, roles, 64 channels with overwrites, bot member, invites, last 5 messages per readable channel, pins, read-only DB rows; no token).
- `opsroom-website/docs/evidence/discord_audit/extra.json` - onboarding, counts, ticket thread metadata, announcements/downloads embeds, inviter member.
- `opsroom-website/docs/evidence/discord_audit/analyze.txt` - decoded overwrites and messages.
- `opsroom-website/docs/evidence/discord_audit/eff.txt` - computed effective permissions for `@everyone`, `Member`, `Pro`.
- `opsroom-website/docs/evidence/discord_audit/_audit_fetch.py`, `_audit_extra.py`, `_audit_analyze.py`, `_audit_compact.py`, `_audit_eff.py`, `_audit_msgs.py` - scripts used (GET only).
