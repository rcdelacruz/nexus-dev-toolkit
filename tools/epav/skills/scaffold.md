# /scaffold

**Day 0 — Production Scaffold** (one-time project setup)

Generates a complete production-grade scaffold from the architecture document and the design export
(HTML frames + tokens, optionally a code export — any UI stack, not only React).
Output: infrastructure + design system + UI shell + AGENTS.md + knowledge/. A product with no UI (an API, a
service, a worker) has no designs: it gets an API shell instead — see **No UI** below.

**Goal: structure and standards, not live integrations.**
Day 0 prepares developers to follow golden paths and best practices from the very start.
Real auth providers, live databases, and external service integrations are Day 1.

- No business logic. No API wiring. No placeholder pages.
- **Auth = mock only** — login form redirects to dashboard, no real provider calls (no Supabase Auth, no NextAuth, no OAuth). Real auth is wired in Day 1.
- **Data = mock only** — all components use local mock data, no live DB queries.
- **Actions = mock only** — every form and button answers with the frame's success or error state from the mock data and saves nothing (no UI: every endpoint answers with its documented response from the mock data). Day 0 is a working app on mock data, never a set of empty shells.
- **No external service dependency** — the project must build and run without any credentials or services configured.
- The install + dev command must work out of the box — use the stack's row in **Ecosystem reference** below.

---

## Ecosystem reference

Nexus is stack-agnostic: use the row for the stack the arch doc prescribes. If the stack is not listed, apply the same columns using that ecosystem's own official tooling — look the tools up, never guess from memory.

| Ecosystem | `package_manager` | Manifest → lock file | Install + dev | Build (VALIDATE gate) | Lint / format | Pre-commit hooks |
|---|---|---|---|---|---|---|
| Node / TS (Next.js, Vite, Nuxt, SvelteKit, Angular, NestJS, Express…) | npm / pnpm / yarn / bun | `package.json` → `package-lock.json` / `pnpm-lock.yaml` / `yarn.lock` / `bun.lock` | `npm install && npm run dev` | `npm run build` | ESLint + Prettier (or Biome) | husky + lint-staged |
| Python (Django, FastAPI, Flask…) | uv / poetry / pipenv / pip | `pyproject.toml` → `uv.lock` / `poetry.lock`; `Pipfile` → `Pipfile.lock` | `uv sync && uv run <server>` | `uv build` or `python -m compileall .` + tests | ruff (lint + format) + mypy/pyright | pre-commit framework |
| Java / Kotlin (Spring Boot, Quarkus, Micronaut, Ktor, Android) | maven / gradle | `pom.xml` / `build.gradle(.kts)` (+ `gradle.lockfile` with locking on) | `./mvnw spring-boot:run` / `./gradlew run` | `./mvnw package -DskipTests` / `./gradlew build -x test` | Checkstyle or Spotless; ktlint/detekt for Kotlin | pre-commit framework or Gradle/Maven git-hook plugin |
| Scala (Play, Akka/Pekko) | sbt | `build.sbt` | `sbt run` | `sbt compile` | scalafmt + scalafix | pre-commit framework |
| .NET (ASP.NET Core, Blazor, MAUI) | dotnet | `*.csproj` → `packages.lock.json` (`RestorePackagesWithLockFile`) | `dotnet restore && dotnet run` | `dotnet build -c Release` | `dotnet format` + analyzers | Husky.Net or pre-commit framework |
| Go (Gin, Echo, Fiber, Chi) | go | `go.mod` → `go.sum` | `go mod download && go run ./cmd/<app>` | `go build ./...` | gofmt + golangci-lint | pre-commit framework or Makefile hook |
| Rust (Axum, Actix, Tauri) | cargo | `Cargo.toml` → `Cargo.lock` | `cargo run` | `cargo build` | rustfmt + clippy | pre-commit framework or cargo-husky |
| PHP (Laravel, Symfony) | composer | `composer.json` → `composer.lock` | `composer install && php artisan serve` / `symfony serve` | `composer validate && php -l` + tests | PHP-CS-Fixer or Pint + PHPStan/Psalm | GrumPHP or pre-commit framework |
| Ruby (Rails, Sinatra) | bundler | `Gemfile` → `Gemfile.lock` | `bundle install && bin/rails server` | `bin/rails zeitwerk:check` + `bin/rails assets:precompile` | RuboCop | lefthook or overcommit |
| Elixir (Phoenix) | mix | `mix.exs` → `mix.lock` | `mix deps.get && mix phx.server` | `mix compile --warnings-as-errors` | `mix format` + Credo | pre-commit framework or git_hooks |
| Swift (SwiftUI, Vapor) | swiftpm / cocoapods | `Package.swift` → `Package.resolved`; `Podfile` → `Podfile.lock` | `swift run` / open in Xcode | `swift build` / `xcodebuild build` | SwiftFormat + SwiftLint | pre-commit framework |
| Dart / Flutter | pub | `pubspec.yaml` → `pubspec.lock` | `flutter pub get && flutter run` | `flutter build apk --debug` (or `web` / `ios --no-codesign`) | `dart format` + `flutter analyze` | lefthook or pre-commit framework |
| React Native / Expo | npm / pnpm / yarn / bun | `package.json` → lock file | `npx expo start` | `npx expo export` (or a debug native build) | ESLint + Prettier | husky + lint-staged |
| C / C++ (Qt, native) | conan (or vcpkg) | `conanfile.txt`/`conanfile.py` → `conan.lock` | `conan install . && cmake --preset default && cmake --build` | `cmake --build --preset default` | clang-format + clang-tidy | pre-commit framework |
| Haskell | cabal | `*.cabal` → `cabal.project.freeze` | `cabal run` | `cabal build` | ormolu/fourmolu + hlint | pre-commit framework |

**Design token format by UI stack** (never copy oklch/hex from a design export raw):
- Web with Tailwind v4: `hsl()` — never oklch, hex, or rgb
- Web without Tailwind: CSS custom properties in `hsl()`
- Flutter: `Color(0xFF...)` in a generated `color_theme.dart` / `ThemeData`
- React Native: hex strings in a `colors.ts` theme file
- SwiftUI: an Asset Catalog color set or a `Color` extension
- Jetpack Compose / KMP: a `Color(0xFF...)` palette in `ui/theme/Color.kt` + `MaterialTheme`
- .NET MAUI / WPF: a `ResourceDictionary` of `Color` resources

---

## Prerequisites

Start from the team's latest work: `git fetch -q origin` (skip it when `git remote` prints nothing); if `git rev-list --count HEAD..origin/main` is above 0, say how many commits behind the user is and that they should pull `main` first (`git switch main && git pull`) — then wait for them.

**Only for a repo with no app yet.** /scaffold builds a new app; on an existing one it would write a second app over
the first. Run:

```bash
git ls-files | grep -Ev '^docs/|(^|/)(node_modules|\.venv|venv|vendor|target)/' \
  | grep -E '(^|/)(pyproject\.toml|setup\.py|requirements\.txt|package\.json|go\.mod|Cargo\.toml|pom\.xml|build\.gradle(\.kts)?|Gemfile|composer\.json|mix\.exs|pubspec\.yaml|manage\.py|Package\.swift)$|\.(csproj|sln)$'
```

It prints nothing → go on. It prints a file → **stop**: name the files, say this repo already has an app, so Day 0 is
done (or was never needed), and the work starts with `/evaluate` on a task — new screens there come from the designs
for those screens. Go on only if the user says the listed file is not an app (e.g. a `package.json` that only holds
repo tooling); a design export's `package.json` under `docs/designs/` is already left out above.

Before running /scaffold:
1. Requirements in `docs/requirements/` (the product's BRD/PRD) and the architecture document in
   `docs/arch-docs/<app>/` with its epic ADR files (ideally written with `/architect`).
2. Designs in `docs/designs/<app>/` — folder or .zip. **`/design` is optional:** designers who use
   Claude Design (Claude Desktop) or Figma Make just copy the exported files there and commit.
   `design.json` exists only if `/design` ran; you don't need it. **No UI** (the requirements and the architecture name
   no screen and the Choice lines no frontend): no designs — skip this and step 4, and follow **No UI** below. Screens
   in the requirements but no designs is not "no UI": stop and ask the designer.
3. Run: `ingest_architecture_doc` MCP tool with `module=<app>`, `save_summary=true` (it writes
   `knowledge/rules/arch-summary.md`, which `generate_project_rules` reads in "3. AGENTS.md"). Use its `stack` — taken from the
   doc's **Choice** lines — and its `epics`. If `stack_source` is `mentions`, the doc records no
   decisions: stop and ask for them instead of guessing.
4. Run: `ingest_design_export` MCP tool with `module=<app>` (preview, `write=false`) — it reads the
   copied files directly (HTML frames, tokens, a React/Next.js/Vue export, a .zip) — or read
   `docs/designs/<app>/design.json` if `/design` already wrote it. If its `status` is `blocked`,
   stop and send the findings back to the designer. `needs_fixes` (e.g. off-token colours): list
   them for the designer and go on — the scaffold uses the tokens, never the stray colours.
   No `design.json` yet → run it once more with `write=true`: that fixes each screen's DES ID, so the
   IDs the scaffold and the dev tasks use don't shift when the designer adds a frame later. Say so —
   `design.json` goes into the scaffold's pull request for the designer to review.

---

## No UI — an API, a service or a worker

When prerequisite 2 found no UI, Day 0 is still a **working** service on mock data. Everything in this file applies
except what is about screens and designs; these replace it:

- **EVALUATE** — instead of the design points 7–10: 7. every endpoint (or queue message / job) the architecture names,
  with its request and response shape; 8. which role may call each; 9. the error format for 400, 401, 403, 404 and 409;
  10. the API description the stack produces (OpenAPI for HTTP APIs). An endpoint the architecture leaves without a
  shape is a gap for the architect, not something to invent.
- **PLAN 2. API SHELL** (instead of UI SHELL) — every endpoint from 7. with typed request and response models, the mock
  data module it answers from, and the mock auth below.
- **APPLY 2. API shell** (instead of UI shell):
  - Every endpoint answers with its documented status and shape from one mock data module (the tasks delete it piece
    by piece). Writes validate their input and answer success or the error format **without saving**. A worker runs
    each job on a mock input and returns or logs its documented result.
  - **Mock auth per role:** `Authorization: Bearer mock-<role>` (or the stack's equivalent) is that role. No token →
    401, another role → 403, both in the error format. No real provider, no JWT check.
  - The API description is served or committed (FastAPI and NestJS make it; others: the stack's own generator).
  - **Do NOT implement** still holds: no database writes, no external calls, no business rule beyond what the mock
    data needs. The endpoints are the shell, not "real API endpoints".
- **AGENTS.md** — no `## Design system`; `## Structure` names where each endpoint and its tests live.
- **VALIDATE** — instead of the UI fidelity checks 11–18, the build gate calls every endpoint as each role with its
  mock token and expects the documented status and shape, 401 without a token and 403 as a role that may not call
  it, every error in the error format, and the API description listing every endpoint.

---

## EVALUATE — Understand the Architecture and Design

Load `docs/arch-docs/<app>/` (ARCH doc + epic ADRs) and the design summary (`design.json`, or the
`ingest_design_export` preview's `manifest` when there is none: tokens, screens with DES IDs, which
export component matches which frame). Then walk through:

**Architecture:**
1. The stack decisions and why they were made
2. The data model — tables, relationships, indexes
3. What infrastructure is needed from the start
4. The middleware stack and auth flow
5. Error response format and error handling strategy
6. Security rules and constraints

**Design:**
7. Design tokens (colors, typography, spacing, radii, shadows)
8. Component inventory (every component, variants, states)
9. Layout patterns (grid, breakpoints, responsive behavior)
10. Iconography (style, sizes, library)

**Read the design-system reference file itself, in full — not a summary of
it.** If a `knowledge/*.md` design-system doc already exists from a prior
pass, treat it as a lead, not a substitute: it can go stale or compress away
detail. Read the actual `Design System.dc.html` (or equivalent) export
directly before relying on any derived summary.

**These generated design-system pages often restate the same fact in
multiple places, and the restatements can disagree** — an early illustrative
example may show one value while the file's own underlying data (the
JS/script section actually driving the page's swatches, e.g. a `TYPE_SCALE`
or `COLORS` array) declares another. Don't stop at the first section that
seems to answer the question — read the whole file. When two statements in
the same file conflict, prefer whichever one is more specific or names an
actual file path in the codebase (e.g. "`lib/icons.jsx` now imports from
lucide-react") over a generic illustrative swatch — the specific one is
usually the more recently updated, authoritative one.

**Also check for sibling token files in the same export folder** (e.g.
`tokens.css`, `design-tokens.css`, `tailwind.config.js` alongside the `.dc.html`
files) — these can be more authoritative than the HTML page, or in rare cases
be misplaced/leftover from a different sibling app's export (verify the
palette and page names inside actually match this app before trusting one).

**Which stack builds the UI:** the architecture doc's Choice lines decide, never the export's
framework. The design is framework-neutral:
- **React / Next.js stack** and the design summary lists a matching export component for a screen → you
  may reuse that component (and its UI kit), adapted to the project's structure and tokens.
- **Any other stack** (Vue, Angular, Svelte, Go + htmx, Flutter, SwiftUI, Compose, …) → build each
  screen natively from its HTML frame + the tokens; use the export component only as a reference
  for behaviour and state.
- Frames are the visual truth. Where a frame and an export component disagree, follow the frame
  and note it.

**Design token conversion (before writing any design file):**
Exports carry colors in oklch, hex or rgb — never copy them raw. Convert to the target stack's native format — see **Design token format by UI stack** in the Ecosystem reference. Colours the design summary lists as "not in the tokens" are not tokens: ask before inventing one.

Do NOT generate code yet. Produce an EVALUATE SUMMARY covering all 10 points, ending with **Blockers** (as defined
at the end of VALIDATE: `none`, or each `[BLOCKED]` / `[ROADBLOCK]` with who clears it and `checked` / `not checked` —
e.g. no platform document, or its CI area open, is a `[ROADBLOCK]` for the CI config).
Stop and wait for confirmation before proceeding to PLAN.

---

## PLAN — Boilerplate + UI Shell + Project Rules

Based on the architecture document and the design export, plan four things:

**1. INFRASTRUCTURE BOILERPLATE**
- Project structure — every directory, annotated
- Database schema — from the architecture doc's data model
- Environment variables — complete list, documented
- Auth flow — as specified in the architecture
- Error handling — using the format from the architecture

**2. UI SHELL (from the design export)**
- Design system config in the stack's native format (e.g. Tailwind config + CSS custom properties for web, `ThemeData` for Flutter, `MaterialTheme` for Compose) plus font loading
- Component architecture (name, path, props interface, variants, composition, accessibility)
- Page layouts (every screen in the design summary, keyed by its DES ID, structured with placeholder data)
- Build order (component dependency chain)

**3. AGENTS.md (cross-tool project rules)**
- Project description and stack summary
- Backend and frontend coding standards
- Security rules, git conventions, quality gates

**4. KNOWLEDGE DIRECTORY STRUCTURE**
- `knowledge/rules/coding-standards.md`
- `knowledge/prompts/dev/` (initial prompt templates)
- `knowledge/patterns/` (implement-and-test chain)
- Design system spec saved to `knowledge/`

Output as a blueprint, ending with **Blockers** (EVALUATE's that still stand, plus any new one). No code yet.
Stop and wait for the user's **go** before proceeding — a correction, a narrower scope or a question is not a go:
change the blueprint, show it again and wait. Don't ask them to type `/apply`: that starts the developer's /apply
command, not this step.

---

## APPLY — Generate the Complete Boilerplate

Plan approved. Generate everything in one scaffold.

**MANDATORY FIRST STEP — call `resolve_package_versions` before writing any file.**

`resolve_package_versions` runs the real package manager in a temp directory and returns exact pinned versions from the lock file. Use those exact versions in the manifest — no guessing, no ranges, no AI memory.

```
Step 1 — call resolve_package_versions with all deps + stack hint from arch doc
  packages: in the ecosystem's own naming, e.g.
    npm      ["next@16", "@supabase/supabase-js@2"]
    Python   ["django@5", "psycopg[binary]@3"]
    JVM      ["org.springframework.boot:spring-boot-starter-web@3"]
    Go       ["github.com/gin-gonic/gin@1"]
    Composer ["laravel/framework@11"]
    SwiftPM  ["https://github.com/vapor/vapor@4"]
  package_manager: the stack's value from the Ecosystem reference (or omit and pass stack_hint)
  stack_hint: the stack with its runtime version from the arch doc, e.g. "Django 5.2 on Python 3.12" — the
    versions are resolved for that runtime (a Python stack resolves with the project's lock tool, else uv)
  → returns: { "status": "resolved", "versions": { "next": "16.2.9", ... } }

  status is not "resolved"?
    "partial" / "failed"  → read `errors`, fix the package names/constraints, call again
    "tool_missing"        → the package manager binary is not installed — install it, call again
    "unsupported"         → follow `instructions`: pin from the official registry / CLI, never memory

Step 2 — write the package manifest (Ecosystem reference → Manifest column)
  with the EXACT versions from Step 1 — no ^, ~, *, or open ranges

Step 3 — run the package manager to produce the lock file
  (Ecosystem reference → lock file; e.g. npm install → package-lock.json,
   uv lock → uv.lock, bundle lock → Gemfile.lock, dotnet restore → packages.lock.json)
```

NEVER write "latest" in any manifest.
NEVER write semver ranges (^ or ~) in the final manifest.
NEVER write patch versions from AI memory — training data is always stale.

**1. Infrastructure:**
- `.gitignore` — **merge** into the existing file (`nexus init` already added the tool folder, e.g. `.claude/`, and
  `graphify-out/`): add the stack's dependencies (node_modules, .venv, vendor), `.env*` (keep `!.env.example`),
  build output and OS/editor files. Never remove or reorder a line that is already there.
  A project generator (create-next-app, `django-admin startproject`, `flutter create`, `dotnet new`, …) may write
  its own `.gitignore` over this one: afterwards, put back every line that was there before scaffold, then add the
  generator's lines that are missing.
- `.graphifyignore` — what the knowledge graph skips (graphify reads `.gitignore` first, then this). `nexus init`
  wrote nexus's lines; keep them and **append** the stack's vendored, minified and generated paths
  (e.g. `static/vendor/`, generated API clients, compiled CSS such as Tailwind's output).
- `.env.example` — all variables documented, no real secrets
- Initial migration — exact schema from arch doc
- Auth middleware — as specified
- Error handler — consistent format from arch doc
- Health-check endpoint
- Seed script — idempotent test data
- Linter + formatter config — the stack's **Lint / format** column in the Ecosystem reference
- Pre-commit hooks — the stack's **Pre-commit hooks** column. Commit messages are already checked: `nexus init` wrote `.pre-commit-config.yaml` with the **commitizen** `commit-msg` check and installed it in every clone. Keep that one rule for the whole team — never add a second message checker (no commitlint). Details for the common ones:
  - **pre-commit framework** (Python, Go, Rust, JVM, Elixir, C/C++, Haskell, Swift): **add** the stack's formatter + linter hooks to the existing `.pre-commit-config.yaml` — never replace the file, keep the commitizen entry — then `uvx pre-commit install` (its `default_install_hook_types` installs both the pre-commit and commit-msg hooks)
  - **Hooks get file names, so they must still skip what the project excludes.** pre-commit and lint-staged pass each staged file by name, and many tools ignore their own exclude settings for a file named on the command line — measured: ruff with `extend-exclude = ["*/migrations/*"]` passes `ruff check .` but fails 19 × E501 on Django's generated migrations when pre-commit names them, so the very first commit is refused. Ruff: `ruff check --fix --force-exclude` **and** `ruff format --force-exclude`. Black: `--force-exclude '<the same pattern>'`. ESLint 9 (flat config): `--no-warn-ignored`, or an ignored file is a warning that `--max-warnings 0` turns into a failure. Any other tool: the same paths in the hook's own `exclude:` (pre-commit) or the lint-staged glob. Generated code (migrations, API clients, compiled CSS) is excluded once in the tool's config and honoured here.
  - **npm:** husky + lint-staged
    - `package.json` must have `"prepare": "husky"` in scripts
    - Write `.husky/pre-commit` with `npx lint-staged`, then `chmod +x .husky/pre-commit`
    - Write `.lintstagedrc.json` (lint + format on staged files)
    - husky takes over git hooks (`core.hooksPath`), so the commitizen check must move into it: write `.husky/commit-msg` with `uvx --from commitizen==4.20.0 cz check --allow-abort --commit-msg-file "$1"`, then `chmod +x .husky/commit-msg`
    - CI pipeline must set `HUSKY=0` env var — husky fails in CI without a git repo
  - **Other hook tools** (lefthook, overcommit, GrumPHP, Husky.Net, cargo-husky, git_hooks): if the tool writes its own git hooks, give it a `commit-msg` hook running the same `cz check` command above
  - **Ruby:** lefthook (`lefthook.yml`) or overcommit · **PHP:** GrumPHP · **.NET:** Husky.Net
- README with local setup instructions
- **Docker** (server and web apps; skip for mobile/desktop-only apps and say so). All three files, each with every point below:
  - `Dockerfile` — multi-stage (build stage, then a slim runtime stage), the production build, installs from the lock file, runs as a non-root user (`USER`), a `HEALTHCHECK` on the health-check endpoint. Base image tags looked up on the registry (Docker Hub / the vendor's), never from memory; pin the exact tag. When the platform document says the product runs without containers (its Deployment Method uses none, Container Registry is `not used`), skip the Dockerfile and say so — `docker-compose.yml` for local development is still written.
  - `docker-compose.yml` — local development: the app plus every backing service the architecture doc names (database, cache, queue, worker…), **each** with a `healthcheck` and the app's `depends_on` waiting for `service_healthy`; configuration from `.env` (documented in `.env.example`), no real secrets.
  - `.dockerignore` — dependencies, build output, `.env*` (keep `!.env.example`), `.git`, the tool folders, `graphify-out/`.
- CI pipeline config **for the CI system the platform document names** (`load_platform` → Source Control and CI: a
  `.gitlab-ci.yml` for GitLab CI, a `Jenkinsfile` for Jenkins, `.github/workflows/` for GitHub Actions …). No platform
  document (`not_found`), two of them (`ambiguous`), or that area open → write none, and list it under Blockers as
  `[ROADBLOCK]` — CI system not decided, cleared by the architect. On every pull request it runs **every check in `AGENTS.md` → `## Commands`** — install, lint,
  format check, type check, tests, build and any other check listed there (e.g. a missing-migrations check); not the
  dev server or `docker compose up` — plus `docker build` when there's a Dockerfile. When the platform document's
  Pipeline lists more for the pull-request stage, add what needs no secret or live system and list the rest as the
  task that adds it. Day 0 CI only checks and builds; pushing the image and deploying are platform tasks.
  - **No secrets and no live systems:** CI never deploys, never pushes to a registry, never runs migrations or `db push` against a real database, and needs no credentials. Tests that need a database use a CI service container (e.g. `services: postgres:` with a throw-away password) or the stack's in-memory/SQLite test setting.

**2. UI shell (matching the HTML frames exactly):**
- Design system config — tokens from the design export, in the stack's native format (web: tailwind.config.ts + globals.css)
- **(Web + Tailwind)** **Any hand-written base selector in globals.css (`a`, `body`, `input:focus`,
  `thead th`, etc.) MUST be wrapped in `@layer base { ... }`.** Tailwind v4
  emits its own utilities into a cascade layer; an unlayered rule beats a
  layered one regardless of specificity — so a plain `a { color: ... }` will
  silently override every `text-*` utility ever applied to a link, app-wide,
  not just on hover. This is invisible when diffing declared values against
  the Figma export (which sets colors via inline `style`, immune to this),
  and only shows up once rendered — verify by checking the generated
  `globals.css` has no selector outside `@layer base`/`@theme`/`@import`.
- Icons ported from a Figma export's raw `<svg>` relying on a parent's
  `text-align: center` for centering will NOT center once run through
  Tailwind: preflight sets `svg { display: block }`, and block elements
  ignore `text-align`. Give such icons `mx-auto` (or center via flex)
  instead — don't assume `text-align: center` survives the port.
- A shell never requests a route that doesn't exist yet. An element that will load data later (htmx `hx-get`,
  `fetch`, SWR, a form `action`) gets its URL in the task that builds the endpoint; until then the shell shows the
  empty state. An empty `hx-get=""` requests the page itself and swaps it into itself, endlessly (measured on the
  CareSlot staging run: 173 requests in 10 s, the page nested 171 times). Name that task in a template comment —
  in Django, `{# #}` is one line only; a two-line `{# … {% url %} … #}` is rendered and its `{% url %}` raises.
  A shell form posts to a view that answers it (a 405 is a dead page); every screen links to the other screens its
  role can open, even when the frames show no navigation — say so as a design gap. The build gate signs in as each
  role (mock auth), GETs every screen of that role and expects 200 with no template syntax in the HTML and links to
  the role's other screens, and posts every form expecting no 405.
- Day 0 is a **working** app, not a set of empty shells: every screen shows the frame's content from mock data
  (one mock module the tasks delete piece by piece), and every action answers with the frame's success or error
  state without saving. CareSlot's first staging run had only empty states and a sign-in that answered "not built
  yet" — nobody reviewing staging could use a single screen.
- All components with typed props (TypeScript props, Dart/Swift/Kotlin constructor params, C# properties…) and ALL visual states:
  (default, hover, focus, disabled, loading, empty, error)
- All page layouts responsive to the breakpoints the frames and requirements define
- Semantic HTML + ARIA attributes throughout
- Placeholder/mock data — NOT real API calls
- Prop interfaces defined so Day 1 can wire real data without changing the component

**3. AGENTS.md at project root**

Start from the `generate_project_rules` MCP tool (`overwrite=false` — it never replaces a full AGENTS.md or an existing `knowledge/rules/coding-standards.md`; an AGENTS.md that holds only `## Commands`, from `nexus init --role devops|data`, is built around and that section kept): it writes the AGENTS.md skeleton with the stack from the Choice lines, `knowledge/rules/coding-standards.md` and `knowledge/patterns/`. Then fill it in. What every later command reads first — keep it short and exact:
- `## Commands` — the exact commands that work in this repo, one per line: install, dev server, lint, format check, type check, tests, build, and `docker compose up` when there's Docker. `/validate` runs these; each must pass on the scaffold as committed.
- `## Structure` — where each epic's code lives (folders), where tests go.
- `## Coding standards` — from the architecture doc (patterns, naming, error format, logging).
- `## Design system` — tokens only: where they live, "no raw colours, sizes or fonts outside the tokens", and the accessibility bar (labels, keyboard, focus, WCAG AA contrast).

**4. knowledge/ directory with initial content**

**Package requirements:**
- Exact versions from `resolve_package_versions` — not from memory, not ranges
- NEVER write "latest" — it is not a version
- NEVER write patch versions from AI memory
- Run the package manager after writing the manifest to produce the lock file
- No beta, canary, or RC packages
- No deprecated packages or APIs

**Production-grade standards:**
- No placeholder pages or unused dependencies
- Auth protecting all routes that need it
- Consistent error response format throughout
- Proper logging setup (not console.log)
- Environment-based configuration (dev/staging/prod)
- Security headers configured (next.config.ts for Next.js; framework middleware for others — e.g. Spring Security, Django `SecurityMiddleware`, Rails `config.action_dispatch.default_headers`, ASP.NET Core middleware, helmet for Express)
- Database connection pooling (use pooler URL, not direct)

**Next.js 16 specifics:**
- Route proxy file is `proxy.ts` not `middleware.ts` — export function `proxy`, not `middleware`
- `tsconfig.json` must use `"jsx": "react-jsx"` not `"jsx": "preserve"`

**Do NOT implement** (real behaviour is Day 1 — the dev tasks build it):
- Real auth provider integration (Supabase Auth, NextAuth, OAuth, etc.) — mock auth per role only (below)
- Live database queries or mutations — screens read the mock data module; nothing is saved
- External service calls (email, storage, payment, etc.)
- Real API endpoints or business rules beyond the health check — no requirement's rule is enforced on Day 0
- Real persistence or a real backend behind a form — a form still posts to a view that answers with the frame's
  success or error state from the mock data, saving nothing (that answer **is** Day 0: a 405 or a "not built yet"
  page fails the build gate above)
- Dev tasks from the CSV — that is Day 1

**Mock auth pattern:**
The login page accepts any input and sets a session cookie (preferred over localStorage — cookies are readable server-side for route guarding). No credentials checked.
- Cookie holds the user's mock role (e.g. `mock-role=admin`), 8h expiry
- Route guard (middleware/proxy) reads the cookie and redirects unauthenticated requests to login
- Server components read the cookie to get the current session (no Context provider needed)
- All role-gating uses the mock role value — no JWT, no OAuth token
Real auth provider replaces the cookie on Day 1.

Output as complete files. The install + dev command must work — the stack's **Install + dev** column in the Ecosystem reference.

---

## VALIDATE — Validate Infrastructure + Design Fidelity

**MANDATORY FIRST STEP — run the build. VALIDATE is not started until this passes.**

Use the **Build (VALIDATE gate)** command for the stack prescribed in the arch doc — see the Ecosystem reference at the top of this skill. Stack not listed: use that ecosystem's standard release/compile command.

If the build fails, fix ALL errors before running any other checks. Do not proceed to the checklist until the build exits with code 0. A failed build is an automatic [BLOCKER] that overrides everything else.

---

Review everything against the architecture doc AND the design frames.

**Packages:**
1. Are all dependencies on stable versions (no beta/canary/RC)?
2. Any deprecated packages or APIs in use?
3. Are versions pinned exactly in the lock file (the stack's lock file from the Ecosystem reference)?
4. Any known security vulnerabilities? (npm audit / pip-audit / bundle audit / composer audit / `dotnet list package --vulnerable` / govulncheck / cargo audit / OWASP dependency-check / etc.)

**Infrastructure:**
5. Does the project structure match the architecture?
6. Does the schema match the data model?
7. Are all env vars from the architecture doc present?
8. Is logging production-grade (a structured logger, not console.log / print / println)?
9. Are security headers and CORS configured?
10. Is database connection pooling set up?

**UI fidelity** (no UI: the API checks in **No UI** instead):
11. Do components match the design frames (each screen by its DES ID)?
12. Responsive at 320px, 768px, 1024px, 1440px?
13. All visual states render with placeholder data?
14. Accessibility — keyboard nav, WCAG AA contrast?
15. Prop interfaces typed for Day 1 wiring?
16. No business logic or API calls in components?
17. `grep` `globals.css` for any selector outside `@layer base { }` /
    `@theme { }` / `@import` — an unlayered rule there silently overrides
    every matching Tailwind utility app-wide (not just on hover; see
    "UI shell" above). Matching declared hex/px values against the Figma
    export is NOT sufficient proof of correctness — that only confirms the
    *value* is present somewhere, not that the cascade actually resolves to
    it once rendered.
18. Any icon centered via a parent's `text-align: center` — confirm it
    carries `mx-auto` (or sits in a flex-centered parent), since Tailwind's
    preflight makes `<svg>` block-level and text-align won't center it.

**AGENTS.md + knowledge directory:**
19. Coding standards match the architecture?
20. Design system spec saved to knowledge/?
21. `AGENTS.md` → `## Commands`: run every command listed — each exits 0 (dev server: starts and the health check answers).

**Docker + CI:**
22. `docker compose config -q` passes and `docker build .` succeeds — or, if Docker isn't installed here, say "not run (no Docker)", never "passed".
23. The CI config is for the platform document's CI system (`load_platform` lists no `departures` for it), runs every check in `## Commands` (not the dev server or `docker compose up`) plus `docker build` when there's a Dockerfile, and has no deploy or registry push, no migration or `db push` against a real database, and no secret it needs to pass.

**Git hygiene:**
24. Pre-commit hooks configured and working? (the stack's Pre-commit hooks column — e.g. husky executable + lint-staged for npm, `pre-commit install` done for the pre-commit framework) — the hooks pass on the whole scaffold with file names given one by one, as a commit gives them: `uvx pre-commit run --files $(git ls-files --cached --others --exclude-standard)` (pre-commit framework; `--all-files` skips files not yet added) or the lint-staged commands on that same file list (npm) exits 0 — nothing is staged or committed — and commit messages still checked, without committing anything: write `bad message` to a temp file and `git hook run commit-msg -- <file>` must fail; the same with `chore: check commit messages` must pass
25. Ignore files — no line that was in `.gitignore` before scaffold is gone: `git diff main -- .gitignore | grep '^-[^-]'` prints nothing. One path per check (`git check-ignore -q` takes a single path): `for p in .env graphify-out .claude; do git check-ignore -q "$p" || echo "NOT ignored: $p"; done` prints nothing (use your tool's folder instead of `.claude`), `git check-ignore -q .env.example` fails (it must stay committed), and `.graphifyignore` exists with nexus's lines plus the stack's vendored/generated paths?

Classify every issue: [BLOCKER] / [FIX NOW] / [BACKLOG]
Fix every [BLOCKER] and [FIX NOW] before calling Day 0 complete.

End with **Blockers** — what only someone else can clear, `none` when nothing: `[BLOCKED]` (Day 0 can't be finished)
or `[ROADBLOCK]` (Day 0 is done, but a later task will stop on it — e.g. the CI system isn't decided), each with who
clears it and `checked` / `not checked`.

**Never commit, push or open a pull request.** When done, stop: the user reviews the changes (`git diff`) and runs `/commit` (it makes a branch when they're on `main`) and then `/create-pr`. Suggested commit message: `chore: day 0 scaffold`.
