<!-- Example project for nexus v4. CareSlot and everything in it is made up. -->
# CareSlot design system

The product designer's own system. `/design <app> --system docs/designs/design-system` builds every screen
from it — nothing else. A screen that needs something not listed here is a question for the designer.
`Design System.dc.html` shows every token and component; open it in a browser.

## Tokens — `tokens.css`

Colour roles, light and dark (`.dark`): `--background` (cards, app bar), `--foreground`, `--surface` (the page),
`--primary`, `--primary-foreground`, `--primary-soft` (selected nav item, avatars, icons, bookings), `--muted`,
`--muted-foreground`, `--border`, `--destructive` / `--destructive-soft`, `--success` / `--success-soft`,
`--warning` / `--warning-soft`. Every text colour on its background is at least 4.5:1, in both themes.

Shape and type: `--radius` 12 px (buttons, fields, slots), `--radius-card` 16 px, `--shadow-card`,
`--font-sans` Inter (system UI font where Inter isn't installed).

## Components

| Component | Look | States |
|---|---|---|
| App bar (`.app-bar`) | logo + "CareSlot", nav links as pills (Book, My appointments, Schedule), Sign in on the right; on phones the links wrap under the logo | current page: `--primary-soft` / `--primary` (`aria-current="page"`) |
| Environment badge (`.env-badge`) | next to the logo, caps, `--warning-soft` / `--warning`; the page title starts with "[Staging]" | shown only outside production |
| Page head (`.page-head`) | eyebrow (12 px caps, `--primary`), title 28 px bold, lead in `--muted-foreground` | — |
| Card (`.card`) | `--background` on `--surface`, 1 px `--border`, `--radius-card`, `--shadow-card`, 24 px padding | — |
| Button (`.btn`) | `--primary` / `--primary-foreground`, 44 px tall, 600 weight; `.btn-secondary` (outlined), `.btn-danger` (outlined, `--destructive` text), `.btn-sm`, `.btn-block` | disabled: `--muted` / `--muted-foreground`, not-allowed cursor; busy: label "…ing"; focus: 3 px `--primary-soft` ring |
| Field (`.field`) | label above (14 px, 500), 44 px input, 1 px `--border`, `--radius` | error: an alert or `.err` below, 13 px `--destructive` |
| Day and slot pickers (`.day`, `.slot`) | outlined tiles; times in tabular figures | selected: `--primary` filled (`aria-pressed="true"`); taken: `--muted`, struck through, disabled |
| Badge (`.badge-…`) | pill, 12 px, soft background with its role colour: primary, ok, warn, err, muted | — |
| Alert (`.alert-err`, `.alert-ok`) | soft background, icon + one line | — |
| Empty state (`.empty`) | calendar icon in a `--primary-soft` circle, a bold line, a hint, optionally one action | — |
| Stat (`.stat`) | small label, 22 px number | — |
| Table | header row on `--muted`, 12 px caps; rows divided by `--border`; scrolls sideways on phones | — |
| Hint (`.hint`), status (`.ok`, `.warn`, `.err`) | 13 px `--muted-foreground`; `--success`, `--warning`, `--destructive` | — |

## Rules

- Every screen shows its **empty**, **loading** and **error** states where it has them, and **disabled** for
  actions that can't run yet — each marked in the frame with a `<!-- state: … -->` comment.
- Errors are inline, next to what caused them — no toasts.
- Every screen has the app bar, then a page head, then cards.
- Patient screens are one column, max 560 px, phones first. Staff screens (the schedule) use up to 1120 px,
  desktop first: the schedule beside the no-show report.
- Colours only from the tokens; icons use `currentColor`.
- The logo is `assets/careslot-logo.svg`.
- Frames name their epic and the IDs they serve in their first comment.
