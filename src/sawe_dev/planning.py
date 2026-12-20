"""Shadow planning of the review cycle of one PR (F06), over the facts ``next`` evaluates.

The catalog links the transitions of ``lifecycle.default_transitions`` by name. Their
preconditions are not repeated: the kernel evaluates them, with the guards of this
domain, in every simulated state. What each one is expected to bring about is only
what a published report of that stage settles by itself: that the stage it owed is
reported, or that a correction awaits its reassessment. What the report concludes
(findings resolved or reopened, whether a merge is recommended, whether another
review is asked, whether checks pass) is not known before it is read, and is
expected to be unknown. That is why the goal is that the reviews owed are
reported, never that the PR is ready to merge.

The merge decision is the maintainer's and is not in the catalog. A profile opts in
with ``"planning": "dev.review-cycle@1"``.
"""
from __future__ import annotations

from typing import Any, Iterable, Mapping

from sawe import planning

from .findings import GUARDS, MERGE_READINESS

# A report's conclusion: nobody knows it before it is published and read.
_CONCLUDED = {"correctable_blocking_findings_present": None, "all_required_findings_resolved": None,
              "merge_recommended": None, "required_reviews_current": None, "additional_review_required": None}

CATALOG = {
    "schema_version": 1, "id": "dev.review-cycle", "version": 1, "default_goal": "owed_reviews_reported",
    "goals": {"owed_reviews_reported": {"reassessment_required": False, "revalidation_required": False,
                                        "consolidation_required": False}},
    "actions": [
        # A complete correction answers the findings; whether they are resolved is the reassessment's to say.
        {"transition": "request_correction",
         "effects": {**_CONCLUDED, "reassessment_required": True, "required_checks_passed": None}},
        {"transition": "request_reassessment", "effects": {**_CONCLUDED, "reassessment_required": False}},
        {"transition": "request_revalidation", "effects": {**_CONCLUDED, "revalidation_required": False}},
        {"transition": "request_consolidation", "effects": {**_CONCLUDED, "consolidation_required": False}},
        # A new review is one more report the conclusion has to account for.
        {"transition": "request_additional_review",
         "effects": {**_CONCLUDED, "additional_review_required": False, "consolidation_required": True}},
    ]}
OFFERED = {f"{CATALOG['id']}@{CATALOG['version']}": CATALOG}
# What has to hold at the snapshot before anything is planned; no plan changes them.
HOLDS = {"conflicting_operation_pending": False, "reconciliation_required": False}


def shadow(result: Mapping[str, Any], untold: Mapping[str, str], config: Mapping[str, Any], *,
           capabilities: Iterable[str], goal: str | None = None,
           limits: planning.Limits = planning.Limits()) -> dict[str, Any]:
    """The plan for the PR of ``result`` (``reconstruct(..., basis=True)``), compared with its ``next``.

    ``untold`` is what the reading could not say; then the observation is partial.
    """
    data = planning.enabled(config, OFFERED)
    snapshot = {k: result["snapshot"][k] for k in ("head", "base")}
    basis = result.get("basis")
    proposal = planning.proposal_of(result["transitions"], result["next"], result["next_kind"], snapshot)
    reasons = []
    if result["next_kind"] == "terminal":
        reasons.append({"code": "terminal", "state": result["next"]})
    if not result["snapshot"]["known"]:
        reasons.append({"code": "snapshot_unknown"})
    if basis is None:  # merged, closed or of an unknown snapshot: no transition was evaluated
        reasons.append({"code": "no_transition_applies", "next": result["next"]})
        return planning.abstention(data, proposal, reasons, goal=goal, limits=limits, snapshot=snapshot)
    if basis["uncertain"]:
        reasons.append({"code": "overlap_unknown"})
    facts = basis["facts"]
    return planning.shadow(
        data, basis["transitions"], facts, proposal, capabilities=capabilities, goal=goal, limits=limits,
        guards={k: v for k, v in GUARDS.items() if k in facts}, human=MERGE_READINESS, waived=basis["waived"],
        held=basis["held"], prevented=basis["prevented"], holds=HOLDS, abstain=reasons, snapshot=snapshot,
        coverage={"complete": not untold, "gaps": sorted(untold.values())})

