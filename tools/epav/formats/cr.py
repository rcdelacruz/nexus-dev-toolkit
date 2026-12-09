"""
Change-request records: docs/change-requests/CR-004.json.

Written by /change-request, read by /dev-tasks-planner to re-plan only the task rows linked
to the IDs a change request touched.
"""

import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from tools.epav.formats import FORMAT_VERSION


@dataclass
class ChangeRequest:
    id: str                                            # CR-004
    title: str
    date: str                                          # YYYY-MM-DD
    format_version: int = FORMAT_VERSION
    changed_ids: list[str] = field(default_factory=list)
    added_ids: list[str] = field(default_factory=list)
    removed_ids: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)     # docs/ files the CR edited
    reason: str = ""
    # Areas of the platform document (ARCH-<PROJECT>-PLATFORM-v<N>.md) the change edited — "Hosting",
    # "Source Control and CI", "Environments". Platform areas have no IDs; the DevOps rows that name
    # an area (or, when none does, every DevOps row) are the ones to re-plan.
    platform_areas: list[str] = field(default_factory=list)
    # Screens, ADRs and epics the change edited for a requirement it changes (a frame redrawn for a
    # changed story). Listed so the record shows them; their rows are re-planned through that
    # requirement, so they don't pull in rows of their own.
    related_ids: list[str] = field(default_factory=list)
    # Later parts of the same change request (e.g. the designer's screens, merged after the
    # requirements): one entry per update — date, the IDs (and platform areas) it added, its files.
    updates: list[dict] = field(default_factory=list)

    @property
    def touched_ids(self) -> list[str]:
        seen, out = set(), []
        for i in self.changed_ids + self.added_ids + self.removed_ids:
            if i not in seen:
                seen.add(i)
                out.append(i)
        return out

    def to_json(self) -> str:
        data = asdict(self)
        for k in ("platform_areas", "related_ids"):        # added later: a record without them reads the same
            if not data[k]:
                data.pop(k)
        return json.dumps(data, indent=2, ensure_ascii=False) + "\n"

    @classmethod
    def from_json(cls, text: str) -> "ChangeRequest":
        data = json.loads(text)
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in known})   # a field a newer nexus added is ignored


def affected_rows(rows: list[dict[str, str]], cr: ChangeRequest, patterns: dict[str, str] | None = None) -> list[dict[str, str]]:
    """Task rows whose trace_ids (or, if empty, text) mention any ID the CR touched."""
    from tools.epav.formats.ids import extract_ids
    touched = set(cr.touched_ids)
    hit = []
    for r in rows:
        ids = extract_ids(r.get("trace_ids", ""), patterns) or extract_ids(
            " ".join(v for k, v in r.items() if k != "trace_ids"), patterns)
        if touched & set(ids):
            hit.append(r)
    return hit


def read_cr(path: Path) -> ChangeRequest:
    return ChangeRequest.from_json(Path(path).read_text(encoding="utf-8"))


def write_cr(path: Path, cr: ChangeRequest) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(cr.to_json(), encoding="utf-8", newline="\n")
    tmp.replace(p)
