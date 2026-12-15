"""Finding identity and correction lifecycle (domain-independent).

Internal model only: these are not ACP envelopes or new wire enums.

    Work Unit          -> one task (issue/PR)
    Finding            -> stable identity of a problem across snapshots
    Finding observation-> the finding's condition at one snapshot
    Correction         -> intervention linked to treated findings
    Reassessment       -> independent verification of corrections

A finding's identity is its origin (repository, PR, origin report, local id).
HEAD, severity, model, agent or authorization are observation attributes, never
identity. Facts are tri-state: True, False or None (unknown).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping

RESOLVED_STATES = frozenset({"RESOLVED", "WITHDRAWN"})
OPEN_STATES = frozenset({"OPEN", "REOPENED", "PARTIALLY_RESOLVED", "NOT_VERIFIABLE"})


@dataclass(frozen=True)
class Snapshot:
    head: str | None
    base: str | None

    @property
    def known(self) -> bool:
        return bool(self.head and self.base)

    def matches(self, other: "Snapshot") -> bool | None:
        if not self.known or not other.known:
            return None
        return self.head == other.head and self.base == other.base


@dataclass(frozen=True)
class Finding:
    repository: str
    pr: int
    report_id: str
    local_id: str
    origin: str
    snapshot: Snapshot
    status: str
    blocking: bool
    original_severity: str | None = None
    assessed_severity: str | None = None
    evidence_ids: tuple[str, ...] = ()
    report_type: str | None = None
    channel: str | None = None
    url: str | None = None

    @property
    def key(self) -> str:
        return f"{self.repository}:pr{self.pr}:{self.report_id}:{self.local_id}"

    def observation(self) -> dict[str, Any]:
        return {"key": self.key, "origin": self.origin, "status": self.status,
                "blocking": self.blocking, "snapshot": {"head": self.snapshot.head,
                                                        "base": self.snapshot.base},
                "severity": {"original": self.original_severity, "assessed": self.assessed_severity},
                "evidence_ids": list(self.evidence_ids), "report_type": self.report_type,
                "channel": self.channel, "url": self.url}


@dataclass(frozen=True)
class Correction:
    report_id: str
    snapshot: Snapshot
    finding_keys: tuple[str, ...] = ()
    operation_id: str | None = None
    evidence_ids: tuple[str, ...] = ()

    @property
    def key(self) -> str:
        return f"correction:{self.report_id}"


@dataclass(frozen=True)
class Reassessment:
    report_id: str
    snapshot: Snapshot
    resolved: Mapping[str, bool] = field(default_factory=dict)
    evidence_ids: tuple[str, ...] = ()

    @property
    def key(self) -> str:
        return f"reassessment:{self.report_id}"


def _tri(value: bool | None) -> bool | None:
    return value


def derive_facts(*, findings: list[Finding], corrections: list[Correction],
                 reassessments: list[Reassessment], snapshot: Snapshot,
                 active_operations: int = 0) -> dict[str, Any]:
    """Normalized facts with evidence references; None means unknown."""
    applicable: list[Finding] = []
    unverifiable: list[Finding] = []
    historical: list[Finding] = []
    for finding in findings:
        match = finding.snapshot.matches(snapshot)
        if match is True:
            applicable.append(finding)
        elif match is None:
            unverifiable.append(finding)
        else:
            historical.append(finding)

    blocking_open = [f for f in applicable if f.blocking and f.status not in RESOLVED_STATES]
    if not snapshot.known:
        correctable = None
    elif blocking_open:
        correctable = True
    else:
        correctable = False

    current_corrections = [c for c in corrections if c.snapshot.matches(snapshot) is True]
    verified = [c for c in current_corrections if c.finding_keys]
    correction_in_progress: bool | None = (
        True if active_operations else (False if current_corrections else None))
    delivery_verified: bool | None = bool(verified) if snapshot.known else None

    current_reassessments = [r for r in reassessments if r.snapshot.matches(snapshot) is True]
    reassessment_required: bool | None
    if delivery_verified is True:
        reassessment_required = not current_reassessments
    elif delivery_verified is False:
        reassessment_required = False
    else:
        reassessment_required = None

    # Required set spans snapshots: a resolved finding keeps its identity, and
    # history alone must not block when a valid reassessment resolved it.
    required = {f.key for f in findings if f.blocking and f.status not in RESOLVED_STATES}
    resolutions: dict[str, bool] = {}
    for reassessment in current_reassessments:
        for key, value in reassessment.resolved.items():
            resolutions[key] = resolutions.get(key, True) and value
    if not snapshot.known:
        all_resolved = None
    elif not required:
        all_resolved = True if applicable or current_reassessments else None
    elif all(key in resolutions for key in required):
        all_resolved = all(resolutions[key] for key in required)
    else:
        all_resolved = False

    return {
        "correctable_blocking_findings_present": _tri(correctable),
        "correction_in_progress": _tri(correction_in_progress),
        "correction_delivery_verified": _tri(delivery_verified),
        "reassessment_required": _tri(reassessment_required),
        "all_required_findings_resolved": _tri(all_resolved),
        "applicable_findings": [f.key for f in applicable],
        "blocking_open_findings": [f.key for f in blocking_open],
        "unverifiable_findings": [f.key for f in unverifiable],
        "historical_findings": [f.key for f in historical],
        "corrections": [c.key for c in corrections],
        "reassessments": [r.key for r in reassessments],
        "snapshot": {"head": snapshot.head, "base": snapshot.base, "known": snapshot.known},
    }


def evaluate_transitions(facts: Mapping[str, Any], transitions: list[Mapping[str, Any]]) -> list[dict]:
    """Declarative preconditions: a required fact must be positively proven."""
    eligible = []
    for transition in transitions:
        requires = transition.get("requires") or {}
        unmet = [name for name, expected in requires.items() if facts.get(name) is not expected]
        if not unmet:
            eligible.append({"name": transition.get("name"), "capability": transition.get("capability"),
                             "human_only": bool(transition.get("human_only"))})
        else:
            eligible.append({"name": transition.get("name"), "capability": transition.get("capability"),
                             "human_only": bool(transition.get("human_only")), "unmet": unmet})
    return eligible
