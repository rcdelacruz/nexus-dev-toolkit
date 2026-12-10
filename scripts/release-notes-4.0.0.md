## [4.0.0]

nexus 4: the whole team, not only developers. Each role gets its own commands, guide and training; their work lands in
`docs/`, is checked against the team's own guides, and a client change reaches exactly the dev tasks it affects.
On nexus 3? `nexus update --sync` — see [Upgrade from nexus 3](https://nexus.coderstudio.co/docs#upgrade). To go back: [Go back to nexus 3](https://nexus.coderstudio.co/docs#go-back).

### Added
- **Roles for the whole team.** `nexus init . --role product | architect | designer | developer | devops | data` installs each role's own commands; every role has a guide with its training, and the Team Training runs a whole team through one product.
- **Requirements, architecture and screens before code.** Product owners write `/brd`, `/prd` and `/requirements`; architects split the product into epics with `/architect <app>` (one ADR file per epic, and the platform document: where and how it is built, deployed and run); designers copy a Claude Design or Figma Make export into `docs/designs/<app>/`, or create screens with `/design` (React Native and Flutter exports included: their own colour file counts as the tokens).
- **Change requests reach only the affected tasks.** `/change-request` changes the docs first and records which IDs changed; `/dev-tasks-planner cr <CR-id>` re-plans only the task rows that trace to them.
- **Day 0 is a working app.** `/scaffold` builds a mock sign-in per role and every screen on mock data, with Docker and the CI config for the CI system the platform document names. A product with no UI gets an API on mock data instead; a repository that already has an app is left alone (`/evaluate` is the way in there).
- **DevOps and data engineers.** The EPAV loop on infrastructure, pipelines, SQL and notebooks: the plan has the diff, rollout and rollback; apply changes files, never a live system.
- **TypeSafe built in.** With `TYPESAFE_API_KEY` set, nexus asks TypeSafe where it would otherwise guess from keywords; without it, nothing is sent.
- **A task board.** `next_task` lists the tasks ready to start and who has what in progress; `/apply` and `/validate` set a task's status.
- **Every step reports blockers.** `[BLOCKED]` stops the step, `[ROADBLOCK]` names what will stop a later one, each with who clears it.
- **`nexus uninstall`.** Removes from a checkout what nexus wrote and nobody changed since, and nexus's own entries in the MCP and AI tool configs; lists what is left to delete by hand, with the command for each. `--dry-run` shows it first.
- **Windows.** Tested in CI on Windows as well as Linux, and on a Windows PC. Paths nexus writes use `/` and files are written with LF on every OS, so teammates on Windows and macOS produce the same files; `npm`, `yarn` and other `.cmd` tools are found; the commit check runs through Git's own `sh`. Output piped to Claude Code's shell or a file is UTF-8: 3.x stopped with `UnicodeEncodeError` there. `.mcp.json` and other config files saved with a BOM (PowerShell 5.1, Notepad) are read.

### Changed
- **Nothing goes into git before a person has reviewed it.** No command commits by itself; `/commit` and `/create-pr` show what they will do and wait, and git commit, git push and gh pr steps ask first.
- **`nexus sync` keeps your edits.** A built-in you edited is saved in `.nexus/backup/` before it is replaced; a file nexus no longer ships is removed only if unedited.
- **Commit messages are checked from the first commit.** `nexus init` installs the commitizen commit-msg check in every clone.
