# Architecture Guide

This guide is how this team writes architecture documents. `/architect` follows it when it
writes or updates `docs/arch-docs/<app>/ARCH-*.md` and the epic ADR files, and its VALIDATE step checks the
result against the rules below. nexus tools read architecture docs the same way.

**Edit this file to match your team.** Change section names, add your own patterns, raise or lower
a rule's severity. Only the block at the bottom is read by nexus; the rest is for people.

## Where files go

- One folder per application of the product: `docs/arch-docs/<app>/` (one app → one folder, e.g.
  `careslot`; several → `core`, `inventory`, `security` …).
- Architecture document: `ARCH-<PROJECT>-v<N>.md` (one per app; bump the version on substantial
  changes and keep the old file until the change request is closed).
- **Epics are decided here.** One file per epic: `ADR-<PROJECT>-E<NNN>-<Epic-Name>-v<N>.md`, starting
  with `Epic: E<NNN> — <name>` and `Covers: US-…, FR-…` (the stories and functional requirements it
  delivers), then one `## ADR-…-E<NNN>-NNN` heading per decision. Every story and functional
  requirement belongs to exactly one epic. Designs and dev tasks follow the epics (one task CSV per epic).
- **The platform document** (`docs/arch-docs/ARCH-<PROJECT>-PLATFORM-v<N>.md`, one per product, next to this
  guide) says where and how the product is built, deployed and run. Every app inherits it; an app's Deployment
  Topology cites it instead of re-arguing. DevOps builds exactly what it says — see *The platform document* below.
- Requirements (BRD, PRD, epic briefs) do **not** go here — they live in `docs/requirements/`, one
  set for the whole product.

## Sections of an architecture document

1. Document Metadata — version, date, status, owners, source documents (BRD/PRD versions)
2. System Overview — context, clients, a Mermaid diagram
3. Component Breakdown — each component, its responsibility, what it talks to
4. Technology Choices — one `### <area>` per decision, each with:
   - `- **Choice**: <technology and version>` — the only lines nexus reads as "the stack"
   - `- **Rationale**: …` citing requirement IDs (e.g. NFR-009)
   - `- **ADR**: <ADR id>` when the decision has one
   A dropped option is written as `- **Prior choice (superseded)**: …`, never as a Choice.
   Decision tables work too, as long as they have a `Choice` column.
5. Data Model
6. Integration and API Design
7. Deployment Topology
8. NFR Fulfillment — one line per NFR ID: how it's met, or why not yet
9. Open Questions and Deferred Decisions

## Epic file template

```
Epic: E001 — <name>
Covers: US-001, US-002, FR-BOOK-001 …

## ADR-<PROJECT>-E001-001: <decision in one sentence>
### Status        Proposed | Accepted | Superseded by ADR-…
### Type          Decision | Prescribed (dictated by the client/platform)
### Context
### Options Considered
### Decision
### Rationale
### Consequences
### Affected Epics
### Architecture Document Reference
```

## The platform document

Written by the architect, from what the client prescribes (their cloud, their CI, their security standard, a
contract) and the architect's own decisions. DevOps implements it and never re-decides it: a choice it lacks is an
Open Question for the architect, not something the DevOps commands pick.

Sections, in order:

1. Document Metadata — version, date, owner (the architect), sources (the client's documents)
2. Constraints — what the client prescribes and why (data residency, compliance, their accounts and tools), each
   with its source
3. Platform Choices — one `### <area>` per area below, each with:
   - `- **Choice**: <technology and version>` — more than one when environments differ (`Staging: …`, `Production: …`);
     `- **Choice**: Not used — <why>` when the product doesn't need it; `- **Choice**: Open — OQ-P<n>` while it's undecided;
     a table with a `Choice` column works too (first column = the environment)
   - one Type per area: `- **Type**: Prescribed` (the client or their platform dictates it) with `- **Source**: <their document>`, or
     `- **Type**: Decision` with `- **ADR**: <id>` or `- **Rationale**: …`
4. Environments — a table: Environment | Runs on | Deployed by | Promotion | Approval | Data
5. Pipeline — the stages from a commit to production and the gate before each
6. Open Questions — `OQ-P<n>`: the question, its owner, and the areas and tasks it blocks

Areas: Hosting · Region and Data Residency · Source Control and CI · Container Registry · Deployment Method ·
Infrastructure as Code · Secrets · Database and Backups · Networking and TLS · Observability · Access and Approvals.

```
### Source Control and CI
- **Choice**: GitLab CI (the client's self-hosted GitLab 17)
- **Type**: Prescribed
- **Source**: client IT standard, §3 "Build and release"
```

## Team patterns

Write your team's defaults here. A design that breaks one needs an ADR saying why. Examples:

- Authorization is enforced server-side (guards/policies), never only by hiding UI.
- Modular monolith first; split a service out only with an ADR.
- Secrets come from the deployment environment, never from the repository.

## Rules nexus checks

```nexus-guide
{
  "kind": "architecture",
  "format_version": 1,
  "required_sections": [
    "Document Metadata", "System Overview", "Component Breakdown", "Technology Choices",
    "Data Model", "Integration and API Design", "Deployment Topology", "NFR Fulfillment",
    "Open Questions and Deferred Decisions"
  ],
  "stack_section": "Technology Choices",
  "documents": {
    "platform": ["Document Metadata", "Constraints", "Platform Choices", "Environments", "Pipeline", "Open Questions"]
  },
  "platform_areas": [
    "Hosting", "Region and Data Residency", "Source Control and CI", "Container Registry", "Deployment Method",
    "Infrastructure as Code", "Secrets", "Database and Backups", "Networking and TLS", "Observability",
    "Access and Approvals"
  ],
  "id_patterns": {},
  "rules": [
    {"id": "A1", "severity": "BLOCKER", "text": "Every functional requirement (FR-, US-) of the product that this app delivers is covered by a section or an ADR."},
    {"id": "A2", "severity": "BLOCKER", "text": "Every required section is present."},
    {"id": "A3", "severity": "BLOCKER", "text": "Technology Choices states each decision on a **Choice** line or in a Choice column; dropped options are marked superseded."},
    {"id": "A4", "severity": "FIX NOW", "text": "Every major decision has an ADR, and the Choice line cites it."},
    {"id": "A5", "severity": "FIX NOW", "text": "A design that breaks a team pattern has an ADR explaining why."},
    {"id": "A6", "severity": "FIX NOW", "text": "Each client (web, mobile, API) states its own stack, and it matches what the design export targets."},
    {"id": "A7", "severity": "FIX NOW", "text": "Every NFR ID has a line in NFR Fulfillment."},
    {"id": "A8", "severity": "BACKLOG", "text": "Diagrams are written in Mermaid, not images."},
    {"id": "A9", "severity": "FIX NOW", "text": "The product is split into epics — one ADR file per epic with Epic: and Covers: lines — and every user story and functional requirement belongs to exactly one epic."},
    {"id": "P1", "severity": "BLOCKER", "text": "The product has a platform document with every required section."},
    {"id": "P2", "severity": "BLOCKER", "text": "Every platform area has a Choice line, a 'Not used — why', or 'Open — OQ-P<n>' pointing to its Open Question."},
    {"id": "P3", "severity": "FIX NOW", "text": "Every Prescribed choice names its Source; every Decision has an ADR or a Rationale."},
    {"id": "P4", "severity": "FIX NOW", "text": "The Environments table gives each environment where it runs, how a change reaches it and who approves it."},
    {"id": "P5", "severity": "FIX NOW", "text": "Every platform Open Question names its owner and the areas or tasks it blocks."},
    {"id": "P6", "severity": "FIX NOW", "text": "Each app's Deployment Topology cites the platform document and doesn't contradict it."}
  ]
}
```
