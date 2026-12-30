# Live home review before editing (2026-12-30, opsroom.live)

Screenshots: `before/home-1440-*.png`, `before/home-1024-*.png`, `before/home-390-*.png`.
Captured with Chrome via Playwright at 1440, 1024 and 390 wide. Live before state: 8 sections,
10 h2 headings, page height 8273 px at 1440, 7619 px at 1024, 12395 px at 390. No horizontal
scroll, no em or en dashes in the rendered copy. One CSP console error from the live nginx
inline-script policy (pre-existing, host side; local build has none).

## What makes it crowded and clumsy

1. Eight sections and ten h2 headings on one page. The hero alone has a kicker, h1, paragraph,
   two buttons, a dot-separated sim list, a meta line, a screenshot with caption and a four-cell
   stat wall. That is nine pieces of chrome around one promise.
2. The hero repeats the same facts as the stat wall and the free section: four first officers,
   146 packs, 6 free, 140 in Pro, 7 ranks, 6 PCs. The numbers are stated in the hero paragraph,
   again in the stat wall, again in the compare table, again in the chapters, again in the price
   list and again in the free list.
3. Stacked badges and labels: the cyan uppercase kicker above every heading, the amber "Coming
   soon" pill, the bullet dots, the "PRO" tags in copy and the numbered "01 FIRST OFFICER" chapter
   labels all sit on top of the same plain facts. Every section uses a different label style.
4. Two dense interactive panels side by side under "Press play. Then type a line." The left panel
   is five voice-test rows; the right panel is a form with a voice picker (four stacked persona
   buttons with voice names), an input with a character counter, three dashed example chips, a big
   button and a status line. It reads as a product demo form, not a calm first impression.
5. The labels in the audio rows ("Spanish voice test", "Cabin PA / Voice test clip") describe the
   old listening test, not what the first officer does for the pilot. The clip times are 0:02 to
   0:03, the player has no real content behind it.
6. Free vs Pro is an eight-row, three-column table with fourteen lines of small text per row on
   desktop and a 1900 px tall stacked card on mobile. It repeats the same feature words that the
   chapters, price list and free list state again.
7. "Inside Pro" is four alternating chapters of about 90 words plus four bullets each, with a
   separate "Also in Pro" list of eight more bullets. That is a specification document pasted
   under a hero. On 390 wide it runs for roughly 5000 px of text and screenshots.
8. The price section has a big price, three tax lines, a pill plus two sentences of availability
   copy, two buttons and a second card with eleven bullets and a footnote. The price is clear; the
   other ten lines bury it.
9. The free app section is a heading, paragraph, two actions and eight bullets in two columns.
   Setup is two cards with four sentences of detail each and two links that both go to the same
   page. FAQ is five full-sentence answers. None of these are needed to decide to download.
10. Card and shadow clutter: every screenshot and panel has a tinted border, 16 px radius, a
    large soft drop shadow and a caption strip. The body background adds a cyan radial glow at
    the top right. The header uses backdrop blur. The result looks like a template.
11. Typography and rhythm change per section: 0.75 rem uppercase cyan kickers, 1.08 rem card
    headings, 1.55 to 2.05 rem chapter headings, 4.15 rem hero heading, 4.75 rem price, mixed
    line heights (1.0 to 1.65) and different gaps (1.75 to 6.5 rem). The eye has to re-learn the
    hierarchy at every scroll stop.
12. Mobile at 390 wide is 12395 px tall. The hero pushes the real screenshot below the first
    screen with a 12-line paragraph above it, and the badge row wraps the build number onto an
    orphan line.

## What stays

Hero with one promise and the real crew screenshot; the four first officers with new spoken
introductions and one calm row each; the Pro offer with the plain price and a short list; free
download, setup and Modules. Footer credit "made with <3 by exzonom", the live VATSIM status,
/flightwatch, /pro gated off, FIDS files untouched. Real app screenshots only.
