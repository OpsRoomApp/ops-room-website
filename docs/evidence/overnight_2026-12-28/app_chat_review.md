# Reviewer notes for chat A (opsroom-app), 2026-12-29 ~02:00 UTC

Method: the app chat's app (OpsRoom.exe, OpsRoom.Windows.exe) and MSFS/X-Plane were
live on the PC during this window, so a second installed copy was NOT launched to
avoid disturbing the running sim session. Review is based on the 0.96.0 live evidence
screenshots in opsroom-app/source-dotnet/docs/evidence/live_096/screens (final_status,
final_settings_floating, final_settings_legal, xp_orb/01, 08, 12) and the scout log.
No opsroom-app file was edited.

## Ranked defects and design items

1. High, Settings > Legal tab: the LOCAL CACHE card ("Clear local cache") is shown
   under Legal. It belongs to one tab only. Cause: shared section rendered for more
   than one settings tab (final_settings_legal.png).
2. High, test notification overlaps the page header: a "OPS ROOM / SECOND DETAIL /
   second / OPEN / DISMISS" toast sits over the Settings title at top centre in both
   Settings screenshots. If this is the real notification surface, it covers the page
   title and looks like debug text ("second", "SECOND DETAIL"). Move it to a corner,
   or do not show test text in the final build.
3. Medium, icon family inconsistency inside the orb window: orb tiles use filled white
   glyphs; the Options list uses blue outlined square icons; the header has an avatar
   and an amber Muted badge. Pick one family (one stroke weight, one colour role).
4. Medium, two close buttons in one orb panel: top-right X closes the window, the X in
   the section header closes the section. Same glyph for two different actions; use a
   chevron/collapse for the section or label it.
5. Medium, Floating bubble tab: "Position / edge" is drawn as a plain text box with no
   chevron, so it does not read as a dropdown. Add a control affordance.
6. Low, settings helper text under the sliders ("Orb size changes the floating window.
   UI scale changes the icons and text inside it. Opacity applies to the whole orb.")
   restates the labels; cut it to one short line or remove.
7. Low, Privacy Policy / End User Licence Agreement links sit bottom-left under the
   settings nav, outside the content column; move them into the Legal tab or the
   sidebar footer as one block.
8. Low, label drift: orb tile says "Ground", intercom chooser says "Ground crew"; both
   are fine, but pick one term if they are the same action.
9. Low, orb Options list shows 11 rows in a short window with a thin scrollbar and the
   last row cut ("Ground map day colours" half visible); give the list its own scroll
   area with a consistent bottom padding so a row is never cut in half.
10. Low, 3x3 orb tile grid: icons are small in a 135-158 px tile; at 130% UI scale the
    label is close to the tile edge. Check 100% and 150% DPI on a 2560 wide display.

Positive notes (keep): the intercom ask-first sheet ("Who do you want to call?" then
Ground crew / Cabin with chevrons) is clear and matches the request. The orb window now
sizes to its content. The tablet grid page has one clear title, consistent tiles and a
calm status bar. The Floating bubble tab controls are real and persisted.
