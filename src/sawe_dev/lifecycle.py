"""Lifecycle of a PR: which stages and gates apply to it, and its default transitions."""
from __future__ import annotations

import fnmatch
from typing import Any, Mapping, Sequence

from .findings import Normalized


def configured_checks(config: Mapping[str, Any], branch: str) -> list[str]:
    """Checks the profile adds to those GitHub requires, for all or some target branches."""
    value = config.get("required_checks") or []
    if isinstance(value, Mapping):
        value = [name for pattern, names in value.items() if fnmatch.fnmatchcase(branch, pattern)
                 for name in (names if isinstance(names, list) else [None])]
    if not isinstance(value, (list, tuple)) or not all(isinstance(name, str) and name for name in value):
        raise ValueError("required_checks must be a list of names, or map branch patterns to such lists")
    return list(value)


def delivered(accepted: Sequence[Mapping[str, Any]], head: Any) -> bool:
    """The Developer's deliveries lead from an implementation-report to the current HEAD.

    Each correction-report continues the delivery of its ``previous_head_sha``. The
    base is not part of it: when only the base moves, nothing new was delivered.
    """
    deliveries = [r["content"] for r in accepted if not r.get("unverified") and not r.get("unsustained") and r["role"] == "developer"
                  and (r["content"].get("delivery") or {}).get("state") == "PUBLISHED"]
    seen, reached = set(), {head}
    while reached - seen:
        seen |= reached
        here = [d for d in deliveries if d["head_sha"] in reached]
        if any(d["report_type"] == "implementation-report" for d in here):
            return True
        reached = {d.get("previous_head_sha") for d in here} - {None}
    return False


def waived(normalized: Normalized) -> tuple[str, ...]:
    """Review conditions that cannot exist for a class without any review.

    They are waived, not presumed true, and only while nobody assessed the PR
    and no evidence is in doubt.
    """
    if normalized.assessments or normalized.gaps:
        return ()
    return ("all_required_findings_resolved", "correctable_blocking_findings_present",
            "required_reviews_current", "additional_review_required", "merge_recommended")


def evidential(config: Mapping[str, Any], lifecycle: Sequence[str], report_stages: Mapping[str, str],
                normalized: Normalized) -> list[str]:
    """Lifecycle stages that a published report has to prove for this PR.

    Human stages are decided, not reported; a reassessment only exists once
    there is a correction to assess. Where the class omits the architectural
    review, that reassessment is the Architect's first conclusion.
    """
    human = config.get("human_stages", ["merge"])
    skip = set(human)
    if not any(c.answers for c in normalized.corrections):
        skip.add(report_stages.get("architectural-reassessment"))
    elif report_stages.get("architectural-review") not in lifecycle:
        if any(a.decisive for a in normalized.assessments):  # under either of its report types
            skip.add(report_stages.get("architectural-reassessment"))
    elif not any(c.answers and any(a.decisive and a.report_id in c.responds_to for a in normalized.assessments)
                 for c in normalized.corrections):
        # Corrected before the first consolidation: that consolidation assesses it.
        skip.add(report_stages.get("architectural-reassessment"))
    return [stage for stage in lifecycle if stage not in skip]


def default_transitions(report_stages: Mapping[str, str], decision_map: Mapping[str, str], *,
                        consolidated_before: bool = True, reviewer_concludes: bool = False,
                        bound: bool = False) -> list[dict[str, Any]]:
    """Correction cycle of a reviewed change, in order of precedence.

    Stage labels follow the profile vocabulary. These are recommendations: the
    capability still has to pass policy, authorization and reservation.
    """
    reassessment = report_stages.get("architectural-reassessment", "reassessment")
    if not consolidated_before:
        reassessment = report_stages.get("architectural-review", reassessment)
    # Whoever concluded is who brings the conclusion up to date.
    renewal = report_stages.get("technical-review", "technical_review") if reviewer_concludes else reassessment
    idle = {"correction_in_progress": False}
    # A finished operation without a delivery is reconciled, not dispatched again.
    settled = {**idle, "operation_outcome_unproven": False}
    correction = {"purpose": "correction"} if bound else {}
    reassessed = {"capability": "dispatch_architect", "purpose": "reassessment"} if bound else {}
    return [
        {"name": "request_correction", "stage": decision_map.get("MERGE_NOT_RECOMMENDED", "corrections"),
         "capability": "dispatch_developer", **correction,
         "requires": {"correctable_blocking_findings_present": True, "reassessment_required": False, **settled}},
        {"name": "request_reassessment", "stage": reassessment, **reassessed,
         "requires": {"reassessment_required": True, **idle}},
        {"name": "request_revalidation", "stage": renewal,
         "requires": {"revalidation_required": True, **idle}},
        {"name": "request_consolidation", "stage": renewal,
         "requires": {"consolidation_required": True, **idle}},
        {"name": "request_additional_review", "stage": report_stages.get("technical-review", "technical_review"),
         "requires": {"additional_review_required": True, "required_reviews_current": True, **idle}},
        {"name": "request_merge_decision", "stage": decision_map.get("MERGE_RECOMMENDED", "maintainer_review"),
         "human_only": True, "requires": {"required_checks_passed": True}},
    ]
