# /plan

**PLAN** — Step 2 of the E→P→A→V cycle. Produce a blueprint. No code yet.

## Prerequisite

EVALUATE must have run first. If it hasn't, run `/evaluate <task>` before continuing.

## Steps

### 1 — Blast radius check

- `graphify-out/graph.json` exists → `graphify path "<primary file/module>" "<secondary file/module>"`
- `.codegraph/codegraph.db` exists → `codegraph impact <primary symbol>` — codegraph's `impact` takes one symbol, not a file pair, so treat it as the closest available check, not an exact equivalent to `graphify path`.
- Neither exists → note in the plan that this check was unavailable and proceed on a best-effort review.

Run for every significant file the plan will touch. State what else will be affected.

### 2 — Write the implementation blueprint

Structure the plan as numbered steps:

```
PLAN
────
1. <file or module> — <what changes and why>
2. <file or module> — <what changes and why>
...

Files created:   <list>
Files modified:  <list>
Files deleted:   <list>

Blast radius:    <from the active knowledge graph — what else references these>
God nodes touched: <list any with degree > 10>
Platform:        <infrastructure: area → the document's choice, for every infrastructure choice above>
Blockers:        none | [BLOCKED] … | [ROADBLOCK] …   (as in /evaluate: what, why, who clears it, checked / not checked)
```

Add the part that fits the kind of work:

- **Infrastructure — build exactly the platform document.** Every hosting, CI, registry, deployment, IaC, secrets,
  networking and observability choice in the plan is the document's (`load_platform`), and the plan cites its area —
  no other CI system, registry, deploy tool, secret store or cloud service, even a better one. A file the repository
  already has that departs from the document is brought in line or named as out of this task's scope. **Within** those
  choices, recommend the best way to build it and say why: pipeline stages and caching, image tags, rollout and
  rollback, probes, resource limits, alerts. The task needs something the document leaves open → don't choose it:
  `[BLOCKED]`, and write the question for the architect ready to paste into the document's Open Questions as
  `OQ-P<n>` (the question, the options you see, which tasks wait); plan only the part that doesn't depend on it.
  `Diff:` the read-only command that shows the change and what you expect it to print (`tofu plan` →
  "N to add, M to change, **0 to destroy**"; `kubectl diff -k <dir>`; the GitOps tool's diff). `Rollout:` how it reaches the
  environment — the pull request and the pipeline or GitOps sync, never a command from here. `Rollback:` the revert and
  what it does *not* undo (state, data, a sent email). Anything destroyed or replaced is named on its own line.
- **Data engineering:** reversible or not (a down migration, or why there is none); the backfill and how many rows;
  locks on large tables; the consumers that see the change; a backup or restore point before an irreversible step.
- **Data analysis:** the question; the metric's definition (from its `MET-` row) and every assumption; the query or
  notebook approach; the cross-checks you will run (totals against the source, row counts before and after each join,
  nulls, time zone, values that can't be right); the output files and what the answer will look like.

### 3 — State constraints

List which AGENTS.md rules and architecture decisions apply to this plan.

A blocker from EVALUATE that is still there stays on the Blockers line; a new one found while planning is added.

### 4 — Stop and wait

Do NOT write code. End with:

> "Waiting for approval. Reply `/apply` to implement, or give feedback to revise the plan."
