# Admin UI checklist

Use this for every admin UI change or new page. Keep it short.

## 1. Screenshots (before + after)

- Every page/view gets screenshots at 1440x900 and 390x844, before and after.
- Save them in `docs/admin-ui/evidence/<round>/before/` and `.../after/`
  as `<route>-1440.png` and `<route>-390.png`.
- Use the harness in `scripts/admin_ui/` (see `docs/admin-ui/README.md`).

## 2. One title per view

- Each page renders exactly one `<h1>`: the title in `PageHeader`.
- The shell (sidebar/top bar) must not render a second title.
- Titles are plain sentence case. No `/ RELEASE DASHBOARD` style.

## 3. Tokens and shared components

- Use the tokens in `admin/src/App.css` (`--sp-1..6`, `--surface`, `--border`,
  `--text`, `--text-dim`, `--acc`, `--r-sm/md/lg`, `--focus-ring`).
- No new hex colours, no ad-hoc font sizes, no magic margins.
- Use `admin/src/components/ui.jsx`:
  `PageHeader`, `Section`, `Tabs`, `Toolbar`, `EmptyState`, `ErrorState`,
  `Loading`, `Badge`, `Stat`.

## 4. Declutter

- Group the page into a few `Section`s or `Tabs`, not a wall of cards.
- Tables go in `Section flush` and inside `.table-wrap`; calm row height.
- Plain sentence-case labels. Do not set every label in ALL-CAPS mono.
- Do not nest cards. One border per panel.
- No filler text. Every line must tell the admin something.

## 5. States

- Every async area has loading, empty and error states.
- Errors use `ErrorState` with a retry action when retry is possible.
- Buttons show in-progress text and are disabled while the request runs.

## 6. Accessibility

- Use real `button` and `a` elements.
- Every input has a visible label (`label` or `aria-label`).
- Tabs use `role="tab"`, `aria-selected` (the `Tabs` component does this).
- Check text contrast on panels; keep the focus-visible ring.
- Respect `prefers-reduced-motion`.

## 7. Responsive (390px)

- No horizontal page scroll at 390px.
- Grids collapse to one column.
- Tables scroll inside `.table-wrap`, not the whole page.
- Long hashes, keys and URLs wrap; toolbars wrap.

## 8. Before you commit

- `cd opsroom-website/admin && npm run build` passes.
- Only the UI layer changed: API paths, request bodies, data and behaviour
  are the same.
- `git diff --stat` touches only the files you meant to change.
- Look at the after screenshots at 1440 and 390.
- OCI rebuild only when no voice prewarm is running:
  `ps aux | grep -i prewarm | grep -v grep` must be empty.
