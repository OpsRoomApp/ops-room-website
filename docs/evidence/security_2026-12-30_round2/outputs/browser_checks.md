# Browser checks (Playwright MCP, 2026-12-30 ~06:19-06:22 UTC)

Live site through Cloudflare: https://opsroom.live
Admin panel direct (not proxied yet): https://admin.opsroom.live

## https://opsroom.live/ (after CSP + VATSIM connect-src fix)

- Title: `OPS ROOM: Free Cockpit Ops Suite for MSFS 2020, 2024 & X-Plane 12`
- Rendered H1: `A first officer who knows your airline.`
- `#root` has 4 children, 42 links, footer shows VATSIM data (fetch to data.vatsim.net now allowed).
- Console after fix: 1 error, 0 warnings:
  `Executing inline script violates the following Content Security Policy directive 'script-src 'self'' ... @ https://opsroom.live/:79`
- That blocked inline script is Cloudflare's injected email/bot-detection bootstrap. Its
  suggested hash changes on every response (seen: `4jwcr...`, `qUfb...`, `rhuX...`, `Yf+r...`),
  so it cannot be whitelisted; it needs Email Address Obfuscation / Bot Fight Mode JS
  injection turned off in the Cloudflare dashboard (owner steps, item 8).
- Before the VATSIM fix the page also had 2 CSP errors for
  `https://data.vatsim.net/v3/vatsim-data.json`; those are gone after adding it to connect-src.

## https://opsroom.live/faq/

- Renders FAQ page; 1 console error, the same Cloudflare-injected inline script
  (hash differs per response, dynamic).
- Both JSON-LD blocks (`application/ld+json`) are served and parsed; they are not blocked.

## https://opsroom.live/pro

- Pro page flag still off: renders the 404 view (`Page not found: OPS ROOM`), as before.
- 1 console error, the same Cloudflare-injected inline script.

## https://admin.opsroom.live/ (redirects to /login)

- Title `OPS ROOM Admin`; text: `OPS ROOM Admin / Sign in with an approved GitHub or Discord account.`
- Buttons/links: 2 (GitHub and Discord sign-in). No admin login was performed.
- Console: **0 errors, 0 warnings** (admin host is not behind Cloudflare yet, so no injected script).

## Limits

- No admin dashboard login was available, so audit entries and logout revocation were verified
  by automated tests and deployed-code checks, not by clicking through the live admin UI.
- Checkout/order tax and one-time key behaviour was verified by automated tests; live checkout
  stays closed by design, so no real Stripe session or paid order was created.
