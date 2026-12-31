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

from typing import Any, Iterable, Mapping, Sequence

from sawe import planning, planning_basis
from sawe.coordination import PLAN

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
CATALOG_2 = {**CATALOG, "version": 2, "goals": {
    **CATALOG["goals"], "correction_awaiting_reassessment": {"reassessment_required": True}}}
OFFERED = {f"{c['id']}@{c['version']}": c for c in (CATALOG, CATALOG_2)}
BOUND = frozenset({"dev.review-cycle@2"})
# What has to hold at the snapshot before anything is planned; no plan changes them.
HOLDS = {"conflicting_operation_pending": False, "reconciliation_required": False}
# Where each fact is read from. The HEAD and base say which revision the PR is at; what is published on it,
# its checks and what they require, and the PR itself (state, draft, mergeability, body) can change at that
# revision, and are sources of their own.
REVISION, PULL, PUBLICATIONS, CHECKS, JOURNAL = ("github.revision", "github.pull", "github.publications",
                                                 "github.checks", "journal")
SOURCES = {REVISION: "acquisition", PULL: "acquisition", PUBLICATIONS: "acquisition", CHECKS: "acquisition",
           JOURNAL: "journal"}
# Facts the journal takes part in: which operations are open on the work, and how the ended ones came out.
JOURNAL_FACTS = frozenset({"correction_in_progress", "operation_outcome_unproven", "conflicting_operation_pending"})
CITED = {"required_checks_passed": (REVISION, CHECKS), "administrative_ready": (REVISION, PULL),
         **{fact: (REVISION, PULL, JOURNAL) for fact in JOURNAL_FACTS}}
READ_FROM_REPORTS = (REVISION, PULL, PUBLICATIONS)


def reading(result: Mapping[str, Any], untold: Mapping[str, str], records: Sequence[Mapping[str, Any]],
            sources: Mapping[str, tuple[str | None, bool | None]]) -> dict[str, Any]:
    """What the shadow plan of one PR rests on, as a qualified reading (``sawe.planning_basis``).

    ``sources``: for each of ``SOURCES``, (the revision read, whether it was still that revision when
    read again at the end; None if that could not be told). ``records``: the operations of the
    journal on this work, pending and ended, as read.
    """
    unit, snapshot = result["work_unit"], {k: result["snapshot"][k] for k in ("head", "base")}
    facts = {}
    for fact, value in sorted(result["basis"]["facts"].items()):
        cited = CITED.get(fact, READ_FROM_REPORTS)
        facts[fact] = [{"value": value, "origin": "observed",
                        **({"gap": "not established by what was read"} if value is None else
                           {"evidence": [{"source": s, "revision": sources[s][0]} for s in cited]})}]
    by = {o["operation_id"]: o["superseded_by"] for o in result.get("operations") or () if PLAN in o.get("releases", ())}
    return {
        "domain": "dev", "work_unit": unit, "snapshot": snapshot,
        "sources": [{"id": name, "kind": kind, "revision": sources[name][0], "scope": unit, "current": sources[name][1]}
                    for name, kind in SOURCES.items()],
        "facts": facts, "coverage": {"complete": not untold, "gaps": sorted(untold.values())},
        "operations": [{"id": r["operation_id"], "attempt": r["attempt"], "state": r["state"],
                        **({"superseded_by": by[r["operation_id"]]} if r["operation_id"] in by else {})} for r in records]}


def shadow(result: Mapping[str, Any], untold: Mapping[str, str], config: Mapping[str, Any], *,
           capabilities: Iterable[str], goal: str | None = None,
           limits: planning.Limits = planning.Limits(), records: Sequence[Mapping[str, Any]],
           sources: Mapping[str, tuple[str | None, bool | None]], executions: Any = None,
           profile: str | None = None, proposed: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """The plan for the PR of ``result`` (``reconstruct(..., basis=True)``), compared with its ``next``.

    ``untold`` is what the reading could not say; then the observation is partial. The facts
    enter the plan through the qualified ``reading``, with ``sources`` as ``reading`` takes them.
    ``executions``: what the host observed of the operations of the work, as ``planning_basis.observed`` takes it.
    ``capabilities``: those the domain declares. ``profile``: the name of the one that is asked.
    ``proposed``: steps of somebody else to judge, as ``planning.plan`` takes them.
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
        return planning.abstention(data, proposal, reasons, goal=goal, limits=limits, snapshot=snapshot, proposed=proposed,
                                   transitions=result["declared_transitions"], capabilities=capabilities)
    if basis["uncertain"]:
        reasons.append({"code": "overlap_unknown"})
    facts = basis["facts"]
    told = reading(result, untold, records, sources)
    return planning_basis.observed(
        data, basis["transitions"], told, proposal, capabilities=capabilities, goal=goal, limits=limits,
        guards={k: v for k, v in GUARDS.items() if k in facts}, human=MERGE_READINESS, waived=basis["waived"],
        held=basis["held"], prevented=basis["prevented"], holds=HOLDS,
        abstain=reasons, executions=executions, profile=profile, proposed=proposed)

