"""Reconstruct the logical state of one PR and propose the next transition.

Pure function. Lifecycle order, report-to-stage mapping and decision mapping
come from the external project profile: no repository or stage name is
hardcoded here.

Three separate notions:

- publication: which ACP reports were published, on which channel and snapshot;
- assessment: the explicit normative decisions of the applicable reports;
- advance conditions: CI, draft, mergeability, merge/close state.

Facts are tri-state: a value absent from the snapshot is unknown, never assumed.

When the caller supplies finding ``facts`` and ``transitions``, they and the
advance conditions form one fact base, and ``next``, ``merge_ready`` and
``blocked`` are all read from the same evaluation. ``next_kind`` tells an
``action`` whose preconditions are proven from a ``pending_stage``, which only
names what has not been reported yet, and from the reasons to wait.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

from sawe.transitions import NOT_ACCEPTED, propose

from .findings import evaluate_transitions, readiness
from .operations import IN_PROGRESS, OVERLAP_UNKNOWN

_PENDING_STATUS = {"QUEUED", "IN_PROGRESS", "PENDING", "WAITING", "REQUESTED"}
_FAILED = {"FAILURE", "CANCELLED", "TIMED_OUT", "STARTUP_FAILURE", "ERROR"}
_PASSED = {"SUCCESS", "SKIPPED", "NEUTRAL"}
_MERGEABLE_OK = {"MERGEABLE"}
_MERGEABLE_BAD = {"CONFLICTING", "DIRTY"}

# Most restrictive first: a positive dimension never overrides a blocking one.
_BLOCKING = ("MERGE_NOT_RECOMMENDED", "BLOCKERS_FOUND", "NOT_READY", "NOT_VERIFIABLE",
             "AWAITING_VALIDATION")
_POSITIVE = ("MERGE_RECOMMENDED", "READY", "NO_BLOCKERS")


_WORST_FIRST = ("failed", "action_required", "pending", "unknown", "passed")


def _check_state(check: Mapping[str, Any]) -> str:
    # A commit status publishes a single ``state`` instead of status + conclusion.
    conclusion = str(check.get("conclusion") or check.get("state") or "").upper()
    status = str(check.get("status") or check.get("state") or "").upper()
    if status in _PENDING_STATUS | {"EXPECTED"}:
        return "pending"  # a conclusion left from a previous attempt does not count
    if conclusion in _FAILED:
        return "failed"
    if conclusion == "ACTION_REQUIRED":
        return "action_required"  # the check ran, and asks a human to act on its result
    return "passed" if conclusion in _PASSED else "unknown"


def _name(check: Mapping[str, Any]) -> str:
    return str(check.get("name") or check.get("context") or "").lower()


def current_checks(rollup: Sequence[Mapping[str, Any]] | None) -> list[Mapping[str, Any]]:
    """Runs still in force: a finished one gives way to a later run of the same check.

    The same check means the same name, workflow and application. Runs that only
    share a name are all kept, and so is any run without a date.
    """
    def key(check: Mapping[str, Any]) -> tuple:
        return _name(check), check.get("workflowName"), check.get("app")

    checks = list(rollup or ())
    started: dict[tuple, str] = {}
    for check in checks:
        started[key(check)] = max(started.get(key(check), ""), str(check.get("startedAt") or ""))
    return [c for c in checks if _check_state(c) == "pending" or not c.get("startedAt")
            or str(c["startedAt"]) == started[key(c)]]


def checks_state(rollup: Sequence[Mapping[str, Any]] | None) -> str:
    """failed | action_required | pending | unknown | passed: the worst of all."""
    states = {_check_state(check) for check in current_checks(rollup)} or {"unknown"}
    return next(state for state in _WORST_FIRST if state in states)


def required_states(rollup: Sequence[Mapping[str, Any]] | None, required: Sequence[Any]) -> dict[str, str]:
    """State of each required check; one that did not report is ``missing``.

    A requirement is a name, or {name, app} when only that application may
    satisfy it. A run by another application does not count, and one whose
    application is not known proves nothing.
    """
    states = {}
    for item in required:
        name, app = (item, None) if isinstance(item, str) else (item["name"], item.get("app"))
        found = [c for c in rollup or () if _name(c) == name.lower()]
        if app is not None:
            unknown = [c for c in found if c.get("app") is None]
            found = [c for c in found if c.get("app") == app]
            if unknown and not found:
                states[name] = "unknown"
                continue
        state = checks_state(found) if found else "missing"
        states[name] = min(state, states.get(name, state), key=("missing", *_WORST_FIRST).index)
    return states


def requirement_status(known: bool, states: Mapping[str, str]) -> str:
    """One answer for the whole requirement; an empty one is proven, not presumed."""
    if not known:
        return "unknown"
    if not states:
        return "not_required"
    return next(s for s in ("failed", "action_required", "missing", "pending", "unknown", "passed")
                if s in states.values())


def mergeable_state(value: Any) -> str:
    """Normalize GitHub's mergeable vocabulary: mergeable | conflicting | unknown."""
    text = str(value or "").upper()
    if text in _MERGEABLE_OK:
        return "mergeable"
    if text in _MERGEABLE_BAD:
        return "conflicting"
    return "unknown"


def _administrative(pull: Mapping[str, Any], mergeable: str, ended: bool) -> bool | None:
    draft = pull.get("isDraft")
    if ended or draft is True or mergeable == "conflicting":
        return False
    return True if draft is False and mergeable == "mergeable" else None


def _next(pending_stage: str | None, mapped: str | None, primary: str | None, base: Mapping[str, Any],
          evaluated: Sequence[Mapping[str, Any]], merge_ready: bool,
          undecided: Sequence[str], held: Mapping[str, Any]) -> tuple[str, str]:
    """(label, kind): the first eligible transition, else why there is none.

    Published decisions never become an action here: their transition already
    had the chance to be eligible.
    """
    if merge_ready and not any(t["eligible"] for t in evaluated):
        return mapped or "maintainer_review", "action"  # a profile without a human transition still reports it
    # Needed and possible, but for an operation that may be doing it or not: somebody has to tell.
    doubtful = any(t["unmet"] == [OVERLAP_UNKNOWN] for t in evaluated)
    label, kind = propose(
        evaluated, base, uncertain=doubtful or base["correction_in_progress"] is None or base["reconciliation_required"],
        held=bool(held.get(pending_stage)), pending_stage=pending_stage, undecided=pending_stage in undecided)
    if label == "gates_pending" and primary not in ("MERGE_RECOMMENDED", "MERGE_NOT_RECOMMENDED") \
            and mapped and not any(t["stage"] == mapped for t in evaluated):
        return mapped, "pending_stage"
    return label, kind  # a conclusion whose facts are not proven waits; see ``blocked``


# Who or what removes each impediment. A label absent here needs evidence: the
# fact is unknown and nobody is known to owe an action.
_NEEDS = {
    "draft": "human", "closed_unmerged": "human", "checks_approval_required": "human",
    "checks_action_required": "human", "impact_unknown": "human", "operation_outcome_unproven": "human", NOT_ACCEPTED: "human",
    "classification_unresolved": "human", "reconciliation_required": "human", "conflicting_decisions": "human",
    "checks_failed": "correction", "merge_conflict": "correction", "findings_unresolved": "correction",
    "checks_pending": "wait", "pending_operations": "wait", IN_PROGRESS: "wait", OVERLAP_UNKNOWN: "human",
    "stages_missing": "report", "reassessment_required": "report", "revalidation_required": "report",
    "consolidation_required": "report", "additional_review_required": "report",
    "reviews_not_current": "report", "merge_not_recommended": "report",
}

_WAIVABLE = {"findings_unresolved": "all_required_findings_resolved",
             "findings_unknown": "all_required_findings_resolved",
             "reviews_not_current": "required_reviews_current",
             "merge_not_recommended": "merge_recommended"}


def _pending_labels(base: Mapping[str, Any], waived: Sequence[str]) -> list[str]:
    labels = {
        "findings_unresolved": base["all_required_findings_resolved"] is False,
        "findings_unknown": base["all_required_findings_resolved"] is None,
        "reassessment_required": base["reassessment_required"] is True,
        "revalidation_required": base["revalidation_required"] is True,
        "consolidation_required": base["consolidation_required"] is True,
        "reviews_not_current": base["required_reviews_current"] is not True,
        "additional_review_required": base["additional_review_required"] is True,
        "stages_missing": base["required_stages_reported"] is not True,
        "merge_not_recommended": base["merge_recommended"] is not True,
        "operation_outcome_unproven": base["operation_outcome_unproven"] is not False,
        "administrative_not_ready": base["administrative_ready"] is not True,
        "reconciliation_required": base["reconciliation_required"] is True,
    }
    not_applicable = {label for label, fact in _WAIVABLE.items() if fact in waived}
    return [label for label, present in labels.items() if present and label not in not_applicable]


def reconstruct(*, repository: str, pr: int, pull: Mapping[str, Any],
                reports: Sequence[Mapping[str, Any]], invalid_envelopes: int = 0,
                lifecycle: Sequence[str] = (), report_stages: Mapping[str, str] | None = None,
                decision_map: Mapping[str, str] | None = None,
                work_unit: str | None = None, required_checks: Sequence[Any] | None = (),
                pending_operations: int = 0, facts: Mapping[str, Any] | None = None,
                transitions: Sequence[Mapping[str, Any]] = (), waived: Sequence[str] = (),
                undecided: Sequence[str] = (), awaiting_approval: Sequence[str] = (),
                unproven_stages: Sequence[str] = (),
                impact_stages: Sequence[str] = (), held: Mapping[str, Any] | None = None,
                engaged: Mapping[str, Mapping[str, Mapping[str, str]]] | None = None, basis: bool = False) -> dict:
    """``required_checks`` is None when the requirement itself could not be read.

    ``undecided`` are stages whose need depends on an unresolved classification;
    ``unproven_stages`` were at most reported for something other than the current
    delivery; ``impact_stages`` are kept only because the impact was not stated;
    ``awaiting_approval`` are check suites that only start once a human allows it;
    ``held`` maps transitions and stages to the operations whose compliance is not
    accepted for them; ``engaged`` maps transitions to the open operations that do, or
    may do, the same work (``operations.engaged``). ``basis`` adds what the transitions
    were evaluated with, None if none was, and the ``declared_transitions``, for a shadow
    plan over the same facts (``sawe_dev.planning``), and the ``path``: each stage of the
    ``lifecycle``, about which revision it was reported and whether it is still ``missing``.

    ``gates.ci`` is the general state of every check. With finding ``facts``, only
    the required ones decide; the others are listed as ``optional``.
    """
    report_stages = dict(report_stages or {})
    decision_map = dict(decision_map or {})

    head = pull.get("headRefOid")
    base_sha = pull.get("baseRefOid")
    base_ref = pull.get("baseRefName")
    state = pull.get("state")
    merged = bool(pull.get("mergedAt")) or state == "MERGED"
    closed = state == "CLOSED" and not merged
    draft = bool(pull.get("isDraft"))
    mergeable = mergeable_state(pull.get("mergeable"))
    checks = checks_state(pull.get("statusCheckRollup"))
    required = list(required_checks or ())
    states = required_states(pull.get("statusCheckRollup"), required)
    requirement = requirement_status(required_checks is not None, states)
    missing_required = [name for name, state in states.items() if state != "passed"]
    optional: dict[str, str] = {}
    for check in current_checks(pull.get("statusCheckRollup")):
        name = str(check.get("name") or check.get("context") or "")
        if name.lower() not in {n.lower() for n in states}:
            optional[name] = min(_check_state(check), optional.get(name, "passed"), key=_WORST_FIRST.index)
    snapshot_known = isinstance(head, str) and bool(head)
    base_known = isinstance(base_sha, str) and bool(base_sha)

    # Reports nobody could verify, or that their own publication does not sustain, are shown, but prove no stage nor decision.
    observed_only = [r for r in reports if r.get("unverified") or r.get("unsustained")]
    reports = [r for r in reports if not r.get("unverified") and not r.get("unsustained")]

    current: list[Mapping[str, Any]] = []
    stale: list[Mapping[str, Any]] = []
    unverifiable: list[Mapping[str, Any]] = []
    for report in reports:
        if not snapshot_known:
            unverifiable.append(report)
        elif report.get("head_sha") != head:
            stale.append(report)
        elif report.get("base_sha") and base_known and report["base_sha"] != base_sha:
            stale.append(report)
        elif not report.get("base_sha") or not base_known:
            unverifiable.append(report)  # full snapshot cannot be proven
        else:
            current.append(report)

    completed: list[str] = []
    historical: list[str] = []
    for report in current:
        stage = report_stages.get(report["report_type"])
        if stage and stage not in completed:
            completed.append(stage)
    for report in stale:
        stage = report_stages.get(report["report_type"])
        if stage and stage not in historical:
            historical.append(stage)
    completed = [stage for stage in completed if stage not in unproven_stages]
    progress = (set(completed) | set(historical)) - set(unproven_stages)

    # Explicit normative decisions only, per reported dimension.
    dimensions: dict[str, set[str]] = {}
    # With finding facts, only conclusions no other report succeeded still speak.
    speaking = current if facts is None else [
        r for r in current if r.get("report_id") in facts["conclusions"]]
    for report in speaking:
        for key, value in (report.get("decisions") or {}).items():
            dimensions.setdefault(key, set()).add(value)
    conflicting = sorted(k for k, values in dimensions.items() if len(values) > 1)
    decisions = {k: sorted(v)[-1] for k, v in dimensions.items()} if not conflicting else {}
    observed = [v for values in dimensions.values() for v in values]
    blocking_found = [v for v in observed if v in _BLOCKING]
    primary = None
    if blocking_found:
        primary = next(v for v in _BLOCKING if v in blocking_found)
    elif observed:
        primary = next((v for v in _POSITIVE if v in observed), sorted(observed)[-1])

    gates = {"ci": checks, "draft": draft, "mergeable": mergeable,
             "merged": merged, "closed_unmerged": closed, "snapshot": "known" if snapshot_known and base_known else "unknown"}
    blocked: list[str] = []
    if draft:
        blocked.append("draft")
    if closed:
        blocked.append("closed_unmerged")
    if facts is None:
        if checks != "passed":
            blocked.append(f"checks_{checks}")
    elif not merged and not closed:
        if requirement == "unknown" and required_checks is None:
            blocked.append("required_checks_unknown")
        blocked += [f"checks_{state}" for state in ("failed", "action_required", "pending", "unknown")
                    if state in states.values()]
        if "missing" in states.values():  # a held workflow publishes nothing until it is allowed to run
            blocked.append("checks_approval_required" if awaiting_approval else "checks_missing")
    if mergeable == "conflicting":
        blocked.append("merge_conflict")
    elif mergeable == "unknown" and not merged:
        blocked.append("mergeable_unknown")
    if conflicting:
        blocked.append("conflicting_decisions")
    if facts is None:
        if unverifiable:
            blocked.append("unverifiable_reports")
        if stale and not merged and not closed:
            blocked.append("revalidation_required")
    if pending_operations:
        blocked.append("pending_operations")
    if missing_required and facts is None:
        blocked.append("required_checks_unproven")

    if merged:
        nxt = "merged"
    elif closed:
        nxt = "closed_unmerged"
    elif not snapshot_known or not base_known:
        nxt = "unknown"
    else:
        nxt = "maintainer_review"
        for stage in lifecycle:
            if stage not in progress:
                nxt = stage
                break
        mapped = decision_map.get(primary or "")
        if mapped:
            nxt = mapped

    all_stages = bool(lifecycle) and all(stage in completed for stage in lifecycle)
    # Positive evidence only: a missing or unknown decision is not readiness.
    merge_ready = (
        snapshot_known and base_known and not merged and not closed and not draft
        and checks == "passed" and mergeable == "mergeable"
        and not conflicting and not unverifiable and not stale
        and not missing_required and required_checks is not None and pending_operations == 0
        and bool(current)
        and all_stages
        and primary == "MERGE_RECOMMENDED"
    )

    evaluated: list[dict] = []
    evaluated_with: dict[str, Any] | None = None
    stopped: set[str] = set()
    pending_stage = next((stage for stage in lifecycle if stage not in progress), None)
    next_kind = "terminal" if nxt in ("merged", "closed_unmerged") else None
    if facts is not None:
        conditions = {
            "required_stages_reported": bool(lifecycle) and all(stage in progress for stage in lifecycle),
            "required_checks_passed": (False if requirement == "failed" else
                                       True if requirement in ("passed", "not_required") else None),
            "administrative_ready": _administrative(pull, mergeable, closed or merged),
            "conflicting_operation_pending": pending_operations > 0,
        }
        base = {**facts, **conditions}
        held = {name: operations for name, operations in (held or {}).items() if operations}
        reasons = {name: sorted({o["status"] for o in operations.values()}) for name, operations in (engaged or {}).items()}
        evaluated = evaluate_transitions(base, transitions, waived, held, reasons)
        evaluated_with = {"facts": {k: v for k, v in base.items() if v is None or type(v) is bool},
                          "transitions": [dict(t) for t in transitions], "waived": list(waived),
                          "held": {name: sorted(operations) for name, operations in held.items()},
                          "prevented": reasons,
                          "uncertain": any(t["unmet"] == [OVERLAP_UNKNOWN] for t in evaluated)}
        merge_ready = False
        if nxt not in ("merged", "closed_unmerged", "unknown"):
            decisions_asked = [t for t in evaluated if t["human_only"]]
            merge_ready = (all(base[name] is expected for name, expected in readiness(waived).items())
                           and all(t["eligible"] for t in decisions_asked) and (bool(decisions_asked) or not held))
            nxt, next_kind = _next(pending_stage, decision_map.get(primary or ""), primary, base,
                                   evaluated, merge_ready, undecided, held)
            if held:
                blocked.append(NOT_ACCEPTED)
            # Only what is needed now is being waited for.
            stopped = {t["name"] for t in evaluated if t["unmet"] and set(t["unmet"]) <= {IN_PROGRESS, OVERLAP_UNKNOWN}}
            blocked += sorted({reason for name in stopped for reason in reasons[name]})
            if not merge_ready:
                blocked += _pending_labels(base, waived)
                if pending_stage in undecided:
                    blocked.append("classification_unresolved")
                if any(stage not in progress for stage in impact_stages):
                    blocked.append("impact_unknown")
        else:
            evaluated = []  # nothing to advance: no transition applies
            evaluated_with = None
            next_kind = next_kind or "reconciliation"

    def reported(stage: str) -> str:
        def among(some: Iterable[Mapping[str, Any]]) -> bool:
            return any(report_stages.get(r["report_type"]) == stage for r in some)
        if among(current):  # also one that does not say that this revision was delivered: that is ``missing``
            return "current"
        # One that could not be verified, or tied to a revision, may be of this one.
        if not snapshot_known or among(unverifiable) or among(observed_only):
            return "unknown"
        return "earlier" if among(stale) else "none"

    # Over, nobody waits for a stage any more; of an unknown revision or class, nobody can tell.
    untold = set(lifecycle) if merged or closed or not snapshot_known or not base_known else set(undecided)
    path = [{"stage": stage, "report": reported(stage), "missing": None if stage in untold else stage not in progress}
            for stage in lifecycle]

    return {
        "work_unit": work_unit or f"{repository}#pr{pr}",
        "pr_ref": f"{repository}#pr{pr}",
        "pr": pr,
        "repository": repository,
        "snapshot": {"head": head, "base": base_sha, "base_ref": base_ref,
                     "known": snapshot_known and base_known},
        "state": state,
        "merged": merged,
        "delivered": snapshot_known and state in ("OPEN", "MERGED"),
        "publication": [{"type": r["report_type"], "role": r["role"], "stage": report_stages.get(r["report_type"]),
                         "channel": r.get("channel"), "head": r.get("head_sha"), "base": r.get("base_sha"),
                         "url": r.get("url"), "verified": not r.get("unverified"),
                         **({"unsustained": r["unsustained"]} if r.get("unsustained") else {}),
                         **({"inadmissible_copies": copies} if not r.get("unsustained") and (copies := {
                             a["url"]: a["inadmissible"] for a in r.get("artifacts") or () if "inadmissible" in a}) else {})}
                        for r in [*current, *observed_only]],
        "assessment": {"decisions": decisions, "primary": primary,
                       "conflicting": conflicting,
                       "blocking": primary == "MERGE_NOT_RECOMMENDED"},
        "completed_stages": completed,
        "historical_stages": historical,
        "requires_revalidation": not merged and not closed and (
            bool(stale) if facts is None else
            facts["revalidation_required"] is True or facts["consolidation_required"] is True),
        "next": nxt,
        "next_kind": next_kind,
        "pending_stage": pending_stage,
        "gates": gates,
        "merge_ready": merge_ready,
        "transitions": evaluated,
        "engaged": {name: dict((engaged or {})[name]) for name in sorted(stopped)},
        "selected_transition": next((t["name"] for t in evaluated if t["eligible"]), None),
        "blocked": blocked,
        "impediments": {label: _NEEDS.get(label, "evidence") for label in blocked},
        "stale_reports": len(stale),
        "unverifiable_reports": len(unverifiable),
        "invalid_envelopes": invalid_envelopes,
        "required_checks": {"status": requirement, "configured": required, "unproven": missing_required, "states": states,
                            "optional": optional, "awaiting_approval": list(awaiting_approval)},
        # What was declared is told also when none was evaluated: the steps that somebody proposes are of them.
        **({"basis": evaluated_with, "declared_transitions": [dict(t) for t in transitions], "path": path} if basis else {}),
    }
