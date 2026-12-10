# /design

**DESIGN** — the designer's step, and an **optional** one. It does one of two jobs in `docs/designs/<app>/`:

- **create** the screens from the designer's **own design system** (`--system`) — the way Claude Design works: every screen of every epic, built only from that system's tokens and components;
- **review** an export the designer already has (Claude Design, Figma Make, any HTML/React/Next.js export) against the team's design guide and the requirements.

Either way it hands developers a framework-neutral summary (`design.json`). Runs EVALUATE → PLAN → stop for approval → APPLY → VALIDATE.

**Without this command:** a designer who works in Claude Desktop (Claude Design) or Figma Make copies the exported files into `docs/designs/<app>/` and commits them. The tech lead's `/scaffold` reads them directly (`ingest_design_export` in preview) — `design.json` is not required.

## Usage

- `/design <app> --system <path>` — create. `<path>` is the design system: a folder or .zip with its tokens (CSS variables, `tailwind.config.*`, W3C `tokens.json`, or a React Native / Flutter `colors.ts` / `app_colors.dart`), components, brand rules, or a Claude Design design-system export. Kept product-wide in `docs/designs/design-system/`.
- `/design <app> [path]` — review an export (folder or .zip: HTML frames, tokens, optional code export). Default: `docs/designs/<app>/`.

## Rules for the whole command

- Follow `docs/designs/DESIGN-GUIDE.md`: its rules and severities. If it doesn't exist, nexus's defaults apply (same rules); say so once.
- The HTML frames are the visual truth for every stack. A code export (React, Next.js, …) is a bonus, used as code only when the architecture's stack is the same framework.
- **Create mode uses the design system and nothing else:** colours, type, spacing and radius come from its tokens; components from its components. Never invent a colour or a component the system doesn't have — if a screen needs one, ask the designer (it's a new token/component for the system, or the screen changes).
- Screens follow the **epics** from the architecture (`ingest_architecture_doc` → `epics`): each screen names its epic and the story / requirement IDs it serves.
- Explain every finding in plain words for a designer: which screen, which colour/state, and what to do — never just a rule number.
- Write only under `docs/designs/`. Never touch code, `docs/requirements/` or `docs/arch-docs/`. Never copy `node_modules/`, `.next/`, `dist/` or `build/`.
- **Blockers** — every output of this command ends with them, `none` when there are none. A blocker is what only someone
  else can clear: a design-system file or export that was named but isn't there, a screen the requirements don't settle
  (who uses it, on which device), a new token or component only the design-system owner can add. A finding you can fix in
  your own frames is an issue, not a blocker. `[BLOCKED]` — this step can't go on until it's cleared. `[ROADBLOCK]` — the
  screens can be written, but a later step (the scaffold, a task) will stop on it. Each names what, why, who clears it and
  `checked` (what you read) or `not checked`.
- **Never commit, push or open a pull request.** Write the files, check them, then stop: the user reviews the changes (`git diff`) and runs `/commit` (it makes a branch when they're on `main`) and then `/create-pr`.
- **Start from the team's latest docs.** First `git fetch -q origin` (skip it when `git remote` prints nothing). If `git rev-list --count HEAD..origin/main` is above 0, say how many commits behind they are and that they should pull `main` first (`git switch main && git pull`) — then wait for them.

## EVALUATE

1. Read the guide. Read the requirement IDs from `docs/requirements/` (the product's BRD/PRD) — note which have a UI part (screens, forms, reports).
2. Run `ingest_architecture_doc` (`module=<app>`, `save_summary=false`) for the stack per client and the **epics** with the IDs each covers. No architecture yet → say so; screens are grouped by PRD area instead, and the architect maps them later.
3. **Create:** read the design system — token roles (light/dark), type scale, components and their states, brand rules. Missing core roles (background, foreground, primary) are a BLOCKER to raise now.
   **Review:** run `ingest_design_export` with `path`, `module=<app>`, `requirement_ids=<UI requirement IDs>`, **write=false** (preview).
   Pass `requirement_ids` every time you run it here: with them, a UI requirement without a screen is a BLOCKER (rule D2). Without them the tool checks every user story and functional requirement in the PRD and reports gaps only as FIX NOW, because some have no UI part (an import, a background job) — those are listed on a `No screen: <IDs>` line in a note next to the frames.

```
DESIGN — EVALUATE
─────────────────
App:           <app>
Mode:          create from <design system> | review <export path>
Design system: <token roles found, components, gaps>            (create)
Export:        <frames: n, exports: <framework list>, tokens: <files>; skipped build output>   (review)
Epics:         <E001 name — UI IDs …>
Screens:       <planned (create) | found: DES-id  name  ← frame  → component (review)>
Stack:         <from the architecture: per client> — React reuse: yes/no
Findings:      <BLOCKER / FIX NOW / BACKLOG counts>
Blockers:      none | [BLOCKED] / [ROADBLOCK] <what> — <why> — clears it: <who> — <checked | not checked>
```

## PLAN

Show, then **stop**:

```
DESIGN — PLAN
─────────────
Screens:     <epic — screen name — serves US/FR/AC ids — states (empty / loading / error / disabled) — breakpoints>
Coverage:    <each UI requirement ID → screen(s)>; <IDs with no screen>
Tokens:      <roles used, from the design system>; <anything the system lacks → question>
To fix:      <review: each BLOCKER / FIX NOW, in plain words, with what to change>
Write:       docs/designs/design-system/ (create: the system, as given)
             docs/designs/<app>/ — one frame per screen, tokens.css, Design System frame, design.json
Blockers:    none | <[BLOCKED] / [ROADBLOCK] lines, as in EVALUATE>
```

Ask the designer to confirm the screen list, the screen ↔ requirement links, and (review) whether each off-token colour is a new token or a mistake.

> Plan ready. Reply **go**, or send an updated design system / export.

Do not write anything before the designer approves. A correction, a narrower scope or a question is not approval: change the plan, show it again and wait for a
clear go — measured on /design: "only the Booking epic's screens this time" was taken as the go-ahead and frames were written.

## APPLY

1. Stay on the current branch — don't create one (`/commit` does, when the user commits).
2. **Create:**
   - copy the design system, unchanged, into `docs/designs/design-system/` (unzipped, build output excluded);
   - write `docs/designs/<app>/tokens.css` from the system's tokens (CSS variables, light and dark; a first-line comment says which file it came from — edit the system, not the copy);
   - write one HTML frame per screen, `Frame - <Screen>.dc.html`: plain HTML + CSS whose colours are only `tokens.css` values (as `var(--…)` or the token's exact value), the system's components, every state the screen has (each marked with a `<!-- state: empty -->` / `loading` / `error` / `disabled` comment), width `@media` rules when the requirements ask for phone and desktop (rule D6), images only from `assets/` (rule D8), and a note naming its epic and the IDs it serves;
   - write `Design System.dc.html`, a reference board of the tokens and components.
   **Review:** copy the export into `docs/designs/<app>/` (unzipped, build output excluded).
3. Run `ingest_design_export` with **write=true**. Then add the confirmed requirement IDs to each screen's `trace_ids` in `docs/designs/<app>/design.json` (keep its JSON layout).
4. Screen IDs are stable: an existing screen keeps its DES-id on re-import; new screens get the next number. A renamed frame keeps its screen's ID when its requirement IDs match the old screen — `screen_changes.renamed` says so; `screen_changes.gone` lists screens that disappeared (tasks tracing them need a look). To be sure, keep the ID in the frame's file name or `<title>`.

## VALIDATE

1. Run `ingest_design_export` (write=false, the same `requirement_ids` as EVALUATE) once more and report every finding as BLOCKER / FIX NOW / BACKLOG, in the designer's words. It checks D1–D8: tokens (D1), UI requirements without a screen (D2), one frame per screen (D3), off-token colours (D4), states (D5), phone and desktop layouts when the requirements ask for both (D6: width `@media` rules, `<Screen> Mobile` / `<Screen> Desktop` frames, or a note that one layout serves all widths), pairing with a code export (D7), images in `assets/` (D8).
2. **Create:** fix your own frames until no BLOCKER or FIX NOW is left. **Review:** BLOCKERs (no tokens file, missing core colour roles, a UI requirement without a screen) and FIX NOWs (off-token colours, missing states, missing breakpoints) go back to the designer with the exact fix; re-import after they send a new export. Do not "fix" a designer's own export by editing their files yourself.
3. When none are left:
   - Stop — don't commit. Suggested commit message: `docs(design): <app> …` (commit messages follow Conventional Commits — commitizen refuses others).
   - For the pull request (`/create-pr`): title `Design: <app>`, with the screen list and coverage.

```
DESIGN — VALIDATE COMPLETE
──────────────────────────
Screens:      <n> (DES-001 … DES-0nn), by epic; paired with a code export: <n>
Coverage:     <n/n UI requirements>
Checks:       <rule → PASS / FIXED / BACKLOG>
Blockers:     none | <[BLOCKED] / [ROADBLOCK] lines>
Next:           review the changes (`git status` lists the new files — open them; `git diff` shows edits to existing ones), then `/commit` and `/create-pr`
```

Next: the tech lead runs `/scaffold` (Day 0, once) — it builds the screens from the frames and tokens — and then
`/dev-tasks-planner <app>` against that code, one task CSV per epic.
