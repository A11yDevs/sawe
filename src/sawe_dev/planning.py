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

import hashlib
import json
from typing import Any, Iterable, Mapping, Sequence

from sawe import planning, planning_basis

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
# Facts the journal takes part in: which operations are open on the work, and how the ended ones came out.
JOURNAL_FACTS = frozenset({"correction_in_progress", "operation_outcome_unproven", "conflicting_operation_pending"})
PULL, JOURNAL = "github.pull", "journal"


def journal_revision(records: Sequence[Mapping[str, Any]]) -> str:
    """What was read of the journal for this work: each operation as it was, digested."""
    told = sorted([r["operation_id"], r["state"], r["attempt"], repr(r["updated_at"])] for r in records)
    return hashlib.sha256(json.dumps(told).encode()).hexdigest()


def reading(result: Mapping[str, Any], untold: Mapping[str, str], records: Sequence[Mapping[str, Any]], *,
            current: bool | None, journal_read: bool) -> dict[str, Any]:
    """What the shadow plan of one PR rests on: one reading of the PR, at its HEAD and base, and the journal.

    ``current``: whether the PR was still at that HEAD and base once everything was read (None:
    not known). ``records``: the operations of the journal on this work, pending and ended, as read.
    """
    unit, snapshot = result["work_unit"], {k: result["snapshot"][k] for k in ("head", "base")}
    revision = f"{snapshot['head']}:{snapshot['base']}" if None not in snapshot.values() else None
    unresolved = {o["operation_id"]: bool(o.get("unresolved", o.get("objective") == "unproven"))
                  for o in result.get("operations") or ()}
    facts = {}
    for fact, value in sorted(result["basis"]["facts"].items()):
        cited = [PULL] + ([JOURNAL] if fact in JOURNAL_FACTS else [])
        revisions = {PULL: revision, JOURNAL: journal_revision(records)}
        facts[fact] = [{"value": value, "origin": "observed",
                        **({"gap": "not established by what was read"} if value is None else
                           {"evidence": [{"source": s, "revision": revisions[s]} for s in cited]})}]
    return {
        "domain": "dev", "work_unit": unit, "snapshot": snapshot,
        "sources": [{"id": PULL, "kind": "acquisition", "revision": revision, "scope": unit, "current": current},
                    {"id": JOURNAL, "kind": "journal", "revision": journal_revision(records), "scope": unit,
                     "current": True if journal_read else None}],
        "facts": facts, "coverage": {"complete": not untold, "gaps": sorted(untold.values())},
        "operations": [{"id": r["operation_id"], "attempt": r["attempt"], "state": r["state"],
                        "unresolved": unresolved.get(r["operation_id"], False)} for r in records]}


def shadow(result: Mapping[str, Any], untold: Mapping[str, str], config: Mapping[str, Any], *,
           capabilities: Iterable[str], goal: str | None = None,
           limits: planning.Limits = planning.Limits(), records: Sequence[Mapping[str, Any]] = (),
           current: bool | None = None, journal_read: bool = False) -> dict[str, Any]:
    """The plan for the PR of ``result`` (``reconstruct(..., basis=True)``), compared with its ``next``.

    ``untold`` is what the reading could not say; then the observation is partial. The facts
    enter the plan through the qualified ``reading``; by default nothing says the PR is still
    at that snapshot, nor that the journal was read, and the plan abstains.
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
    told = reading(result, untold, records, current=current, journal_read=journal_read)
    return planning_basis.observed(
        data, basis["transitions"], told, proposal, capabilities=capabilities, goal=goal, limits=limits,
        guards={k: v for k, v in GUARDS.items() if k in facts}, human=MERGE_READINESS, waived=basis["waived"],
        held=basis["held"], prevented=basis["prevented"], holds=HOLDS, abstain=reasons)

