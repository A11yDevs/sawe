"""Findings of a PR, their correction lifecycle and the merge gates.

Internal model only: integrations translate their protocol into these records.

    Finding     -> stable identity of a problem: where it was first reported
    Observation -> what one assessment report says about a finding at a snapshot
    Assessment  -> an evaluator's report: its observations and its relations
    Correction  -> a claimed delivery answering findings; never a resolution
    EvidenceGap -> published evidence that could not be used

Two explicit relations order reports; timestamps and collection order never do:

- ``supersedes``: the report replaces an earlier one of its own author role;
- ``considers``: the report took another into account. This replaces nothing,
  except that a *conclusive* assessment consolidates the non-conclusive ones it
  considered, for the findings it restates.

Each finding is classified from the observations no other assessment succeeded;
facts are then aggregated from those classifications. Facts are tri-state: True
(proven), False (its negation is proven) or None (unknown).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Collection, Iterable, Mapping, Sequence

from sawe import snapshot as snapshots
from sawe.transitions import evaluate, explained

# Classification of one finding at the current snapshot.
RESOLVED = "resolved"
NOT_BLOCKING = "not_blocking"
OPEN = "open"                                    # proven blocker, no unassessed correction
AWAITING_REASSESSMENT = "awaiting_reassessment"  # a correction answered it, nobody assessed it
REVALIDATION = "revalidation_required"           # observed only at another snapshot
UNKNOWN = "unknown"
STATES = (OPEN, AWAITING_REASSESSMENT, REVALIDATION, UNKNOWN, NOT_BLOCKING, RESOLVED)
SETTLED = (RESOLVED, NOT_BLOCKING)


@dataclass(frozen=True)
class Snapshot:
    head: str | None
    base: str | None

    @property
    def known(self) -> bool:
        return snapshots.known(self.revisions)

    @property
    def revisions(self) -> dict[str, str | None]:
        return {"head": self.head, "base": self.base}

    def matches(self, other: "Snapshot") -> bool | None:
        return snapshots.matches(self.revisions, other.revisions)


@dataclass(frozen=True)
class Finding:
    """Identity only; condition belongs to observations."""
    repository: str
    pr: int
    report_id: str  # report that originated the finding
    local_id: str

    @property
    def key(self) -> str:
        return f"{self.repository}:pr{self.pr}:{self.report_id}:{self.local_id}"


@dataclass(frozen=True)
class Observation:
    finding: Finding
    report_id: str  # report that carries this observation
    snapshot: Snapshot
    resolved: bool | None
    blocking: bool | None
    status: str | None = None  # the protocol's own term, kept for provenance
    local_id: str | None = None
    original_severity: str | None = None
    assessed_severity: str | None = None
    evidence_ids: tuple[str, ...] = ()

    @property
    def cleared(self) -> bool | None:
        """Does it stop blocking? Contradictory or missing values prove nothing."""
        if self.resolved is True:
            return None if self.blocking is True else True
        if self.blocking is False:
            return True
        return False if self.resolved is False and self.blocking is True else None

    def describe(self) -> dict[str, Any]:
        return {"report": self.report_id, "local_id": self.local_id, "status": self.status,
                "resolved": self.resolved, "blocking": self.blocking,
                "snapshot": self.snapshot.revisions,
                "severity": {"original": self.original_severity, "assessed": self.assessed_severity},
                "evidence_ids": list(self.evidence_ids)}


@dataclass(frozen=True)
class Assessment:
    report_id: str
    snapshot: Snapshot
    observations: tuple[Observation, ...] = ()
    supersedes: frozenset[str] = frozenset()  # transitively
    considers: frozenset[str] = frozenset()  # including what superseded versions considered
    complete: bool = True  # every finding it carries could be read
    decisive: bool = False  # it concludes on the whole change, not only on findings
    additional_review: bool | None = None
    recommends: bool | None = None  # a decisive report's conclusion on the merge
    role: str | None = None  # whose it is
    at: float | None = None  # when it was first published, as it is now: None if it was edited since, or nothing tells
    by: float | None = None  # when it is known to have been published already
    # Each one it says itself that it supersedes, and whether it does: False if it cannot, None if nothing tells.
    alleged: tuple[tuple[str, bool | None], ...] = ()

    @property
    def accounts_for(self) -> frozenset[str]:
        return self.supersedes | self.considers | {self.report_id}

    def prevails_over(self, other: "Assessment") -> bool:
        return other.report_id in self.supersedes or (
            self.decisive and not other.decisive and other.report_id in self.considers)


@dataclass(frozen=True)
class Correction:
    report_id: str
    snapshot: Snapshot
    fixed: frozenset[str] = frozenset()  # finding keys claimed as fixed
    disputed: frozenset[str] = frozenset()  # finding keys contested by the author
    responds_to: frozenset[str] = frozenset()  # reports it answers, transitively
    unproven: bool = False  # it, or one it continues, names something that does not show what it answers

    @property
    def answers(self) -> frozenset[str]:
        return self.fixed | self.disputed


@dataclass(frozen=True)
class EvidenceGap:
    """Unusable evidence: it proves nothing, but it may hide a blocker."""
    reason: str
    source: str | None = None
    snapshot: Snapshot = Snapshot(None, None)
    acknowledged_by: frozenset[str] = frozenset()  # reports that explicitly considered it


@dataclass(frozen=True)
class Doubt:
    """What may be an assessment, and nobody could admit or read. ``role``: whose it would be, if that is known."""
    reason: str
    source: str | None = None
    at: float | None = None
    role: str | None = None
    copy_of: str | None = None  # the report it is one more copy of, which other copies sustain


@dataclass(frozen=True)
class Normalized:
    """What the published reports of one PR say, once translated."""
    assessments: tuple[Assessment, ...]
    corrections: tuple[Correction, ...]
    gaps: tuple[EvidenceGap, ...]
    # What reports cite and no publication of this PR explains: traceable, never facts.
    cited: tuple[Mapping[str, Any], ...] = ()
    doubts: tuple[Doubt, ...] = ()


PRIOR, NO_PRIOR, PRIOR_UNKNOWN = "admissible", "absent", "unknown"


def antecedent(normalized: Normalized, report_id: str) -> dict[str, Any]:
    """Whether there was an assessment of the same role before this one, and which ones it replaces.

    ``prior``: one was admitted; or it is proven that there was none, which takes everything to
    have been read; or nobody can tell. Whoever judges a contract decides what each one is worth.
    """
    mine = next((a for a in normalized.assessments if a.report_id == report_id), None)
    if mine is None:
        return {"prior": PRIOR_UNKNOWN, "supersedes": [], "why": ["not_an_admitted_assessment"]}
    doubts = [d for d in normalized.doubts if d.role in (None, mine.role) and d.copy_of != report_id]
    doubted = {d.source for d in doubts}
    others = [a for a in normalized.assessments if a.role == mine.role and a.report_id not in (report_id, *doubted)]
    superseded = sorted({a.report_id for a in others} & mine.supersedes)
    before = lambda at: None if at is None or mine.at is None or at == mine.at else at < mine.at  # noqa: E731
    why = sorted({d.reason for d in doubts if d.source == report_id or before(d.at) is not False}
                 | ({"supersedes_not_sustained"} if any(holds is None for _, holds in mine.alleged) else set())
                 | ({"order_unknown"} if any(before(a.at) is None for a in others if a.report_id not in superseded) else set()))
    if report_id in doubted:
        prior = PRIOR_UNKNOWN
    elif superseded or any(before(a.by) for a in others):
        prior, why = PRIOR, []
    else:
        prior = PRIOR_UNKNOWN if why else NO_PRIOR
    return {"prior": prior, "supersedes": superseded, **({"why": why} if why else {}),
            **({"not_superseded": refused} if (refused := sorted(r for r, holds in mine.alleged if holds is not True)) else {})}


def _heads(observations: Sequence[Observation], reports: Mapping[str, Assessment]) -> list[Observation]:
    reporters = {o.report_id for o in observations}
    return [o for o in observations
            if not any(reports[other].prevails_over(reports[o.report_id])
                       for other in reporters if other != o.report_id)]


def _classify(key: str, observations: Sequence[Observation], corrections: Sequence[Correction],
              reports: Mapping[str, Assessment], snapshot: Snapshot) -> dict[str, Any]:
    heads = _heads(observations, reports)
    matches = {id(o): o.snapshot.matches(snapshot) for o in heads}
    current = [o for o in heads if matches[id(o)] is True]
    cleared = {o.cleared for o in heads}
    pending = [c for c in corrections if key in c.answers and c.snapshot.matches(snapshot) is True
               and not any(c.report_id in reports[o.report_id].considers for o in current)]

    if not snapshot.known:
        state, reason = UNKNOWN, "snapshot_unknown"
    elif all(o.blocking is False for o in observations) and cleared == {True}:
        state = RESOLVED if all(o.resolved is True for o in heads) else NOT_BLOCKING
        reason = "never_blocking"
    elif not heads:
        state, reason = UNKNOWN, "no_prevailing_observation"
    elif len(current) == len(heads) and cleared == {True}:
        state = RESOLVED if all(o.resolved is True for o in heads) else NOT_BLOCKING
        reason = "assessed_at_snapshot"
    elif pending:
        state, reason = AWAITING_REASSESSMENT, "correction_not_assessed"
    elif None in matches.values():
        state, reason = UNKNOWN, "observation_snapshot_unknown"
    elif len(current) < len(heads):
        state, reason = REVALIDATION, "observation_from_other_snapshot"
    elif cleared == {False}:
        state, reason = OPEN, "assessed_at_snapshot"
    else:
        state = UNKNOWN
        reason = "conflicting_observations" if len(cleared) > 1 else "not_verifiable"
    return {"key": key, "state": state, "reason": reason,
            # A blocker whose last word is "open" stays outstanding as it ages.
            "outstanding": state not in (RESOLVED, NOT_BLOCKING) and cleared == {False},
            "corrections": sorted(c.report_id for c in pending),
            "observations": [o.describe() for o in sorted(heads, key=lambda o: (o.report_id, o.local_id or ""))],
            "history": sorted({o.report_id for o in observations} - {o.report_id for o in heads})}


def derive_facts(*, assessments: Sequence[Assessment], corrections: Sequence[Correction],
                 snapshot: Snapshot, correction_operations: Sequence[str] | None = (),
                 unproven_operations: Sequence[str] = (), gaps: Sequence[EvidenceGap] = ()) -> dict[str, Any]:
    """Facts about findings at ``snapshot``, with the records that support them.

    ``correction_operations`` lists the operations that may still be writing a
    correction for this target; None means the inventory could not be proven.
    ``unproven_operations`` lists finished ones whose objective has no evidence.
    """
    reports = {a.report_id: a for a in assessments}
    grouped: dict[str, list[Observation]] = {}
    for assessment in assessments:
        for observation in assessment.observations:
            grouped.setdefault(observation.finding.key, []).append(observation)
    items = [_classify(key, grouped[key], corrections, reports, snapshot) for key in sorted(grouped)]
    states = {item["state"] for item in items}

    current = [a for a in assessments if a.snapshot.matches(snapshot) is True]
    decisive = [a for a in current if a.decisive
                and not any(a.report_id in other.supersedes for other in assessments)]
    # The whole evaluation is current when one conclusion accounts for every other report.
    consolidated = [a for a in decisive
                    if set(reports) <= a.accounts_for]
    open_gaps = [g for g in gaps if not any(a.report_id in g.acknowledged_by for a in decisive)]
    # A gap from another snapshot cannot be a correction delivered at this one.
    hidden_delivery = [g for g in open_gaps if g.snapshot.matches(snapshot) is not False]
    inventory = bool(current) and all(a.complete for a in current) and not open_gaps

    def known(value: bool | None) -> bool | None:
        return value if snapshot.known else None

    if OPEN in states:
        correctable: bool | None = True
    else:
        correctable = False if inventory and states <= {RESOLVED, NOT_BLOCKING} else None
    if any(item["outstanding"] for item in items):
        resolved: bool | None = False
    else:
        resolved = True if inventory and states <= {RESOLVED, NOT_BLOCKING} else None

    waiting = {item["key"] for item in items if item["state"] == AWAITING_REASSESSMENT}
    unassessed = {report for item in items for report in item["corrections"]
                  if item["state"] == AWAITING_REASSESSMENT}
    delivered = any(c.report_id in unassessed and c.fixed & waiting for c in corrections)
    absent = None if hidden_delivery else False
    additional = {a.additional_review for a in decisive}
    recommends = {a.recommends for a in decisive}

    by_state = lambda state: [item["key"] for item in items if item["state"] == state]  # noqa: E731
    return {
        "correctable_blocking_findings_present": known(correctable),
        "correction_in_progress": None if correction_operations is None else bool(correction_operations),
        "operation_outcome_unproven": (None if correction_operations is None else bool(unproven_operations)),
        "correction_delivery_verified": known(True if delivered else absent),
        "reassessment_required": known(True if waiting else absent),
        "revalidation_required": known(REVALIDATION in states or (None if UNKNOWN in states else False)),
        "consolidation_required": known(any(a.decisive for a in assessments) and not consolidated),
        "required_reviews_current": known(bool(consolidated)),
        "additional_review_required": known(
            True if True in additional else (False if additional == {False} else None)),
        "merge_recommended": known(False if False in recommends else (True if recommends == {True} else None)),
        "all_required_findings_resolved": known(resolved),
        "reconciliation_required": bool(open_gaps) or any(
            item["reason"] in ("conflicting_observations", "no_prevailing_observation",
                               "observation_snapshot_unknown") for item in items),
        "items": items,
        "blocking_open_findings": by_state(OPEN),
        "awaiting_reassessment_findings": by_state(AWAITING_REASSESSMENT),
        "revalidation_findings": by_state(REVALIDATION),
        "resolved_findings": by_state(RESOLVED),
        "unknown_findings": by_state(UNKNOWN),
        "assessments": sorted(a.report_id for a in assessments),
        "conclusions": sorted(a.report_id for a in decisive),
        "corrections": sorted(c.report_id for c in corrections),
        "correction_operations": None if correction_operations is None else sorted(correction_operations),
        "gaps": sorted(({"reason": g.reason, "source": g.source} for g in open_gaps),
                       key=lambda g: (g["reason"], g["source"] or "")),
        "snapshot": {"head": snapshot.head, "base": snapshot.base, "known": snapshot.known},
    }


def count_states(items: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """How many findings are in each state, zeros included: one that is not listed is still told."""
    found = [item["state"] for item in items]
    return {state: found.count(state) for state in STATES}


# What must be proven before a human is asked to decide on the merge.
MERGE_READINESS: Mapping[str, bool] = {
    "all_required_findings_resolved": True,
    "correctable_blocking_findings_present": False,
    "reassessment_required": False,
    "revalidation_required": False,
    "consolidation_required": False,
    "required_reviews_current": True,
    "additional_review_required": False,
    "required_stages_reported": True,
    "merge_recommended": True,
    "required_checks_passed": True,
    "administrative_ready": True,
    "conflicting_operation_pending": False,
    "operation_outcome_unproven": False,
}

# A correction that may still be written, or whose result nobody proved, comes
# first: no transition is recommended over it unless its configuration says so.
# Other pending operations hold only readiness: they need not conflict.
GUARDS: Mapping[str, bool] = {
    "correction_in_progress": False,
    "operation_outcome_unproven": False,
}


def readiness(waived: Iterable[str] = ()) -> dict[str, bool]:
    """Conditions still required once the ones that do not apply are waived."""
    return {name: expected for name, expected in MERGE_READINESS.items() if name not in set(waived)}


def evaluate_transitions(facts: Mapping[str, Any], transitions: Iterable[Mapping[str, Any]],
                         waived: Iterable[str] = (), held: Mapping[str, Any] | None = None,
                         prevented: Mapping[str, Sequence[str]] | None = None) -> list[dict]:
    """The kernel's evaluation with the guards of this domain and its merge gates.

    Every ``human_only`` transition asks for the merge decision, so it always
    carries the readiness conditions, whatever the configuration says. Only the
    caller may waive some, for work that has no review to prove them.
    """
    return evaluate(facts, transitions, guards={k: v for k, v in GUARDS.items() if k in facts},
                    human=MERGE_READINESS, waived=waived, held=held, prevented=prevented)


def explain_transitions(evaluated: Iterable[Mapping[str, Any]], facts: Mapping[str, Any], transitions: Iterable[Mapping[str, Any]],
                        waived: Iterable[str] = (), uncertain: Collection[str] = ()) -> list[dict]:
    """What ``evaluate_transitions`` answered, told by the kernel, with the same guards and gates."""
    return explained(evaluated, facts, transitions, guards={k: v for k, v in GUARDS.items() if k in facts},
                     human=MERGE_READINESS, waived=waived, uncertain=uncertain)
