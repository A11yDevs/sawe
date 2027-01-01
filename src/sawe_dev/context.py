"""What matters of one PR, or of the issue it comes from, for whoever resumes it.

Nothing is decided here: the next step, the findings and the gates are copied from
what ``next`` calculates. This adds who said each thing, about which revision,
and what is declared next to what is calculated.
"""
from __future__ import annotations

import json
from typing import Any, Iterable, Mapping, Sequence

from sawe.context import FOUND, NOT_OBSERVED, gap, quoted

from .findings import RESOLVED, SETTLED, Assessment, Normalized, Snapshot, count_states, explain_transitions
from .operations import OVERLAP_UNKNOWN, is_followed, moment
from .projection import reference
from .published import Published

# Fixed words of an assessment. Its reasons are free text, and stay out.
_DIMENSIONS = ("technical", "ci", "administrative", "verdict", "additional_reviewer_required")


def now(result: Mapping[str, Any], addresses: Mapping[str, str]) -> dict[str, Any]:
    """The answer of ``next`` about this PR, with the checks that do not pass."""
    checks, work = result["required_checks"], result.get("work_class") or {}
    view = {"next": result["next"], "next_kind": result["next_kind"], "transition": result["selected_transition"],
            "merge_ready": result["merge_ready"], "impediments": result["impediments"],
            **({"engaged": result["engaged"]} if result["engaged"] else {}),
            "pending_stage": result["pending_stage"], "required_checks": checks["status"],
            "checks": [{"name": name, "state": state, "required": required,
                        **({"url": addresses[name]} if name in addresses else {})}
                       for required, states in ((True, checks["states"]), (False, checks["optional"]))
                       for name, state in states.items() if state != "passed"],
            "class": {k: work[k] for k in ("name", "status", "reason", "impact") if work.get(k)}}
    return {**view, "detail": {"transitions": result["transitions"], "gates": result["gates"],
                               "completed_stages": result["completed_stages"],
                               "historical_stages": result["historical_stages"]}}


def stages(result: Mapping[str, Any], sequenced: bool) -> dict[str, Any]:
    """The path and the transitions of a PR (``reconstruct(..., basis=True)``), for whoever draws them.

    ``sequenced``: whether the profile declares a sequence of stages at all.
    """
    basis, path = result["basis"], result["path"]
    if any(not c["complete"] for c in result["publications"]["coverage"].values()):
        # In what nobody read there may be a report, or a later one.
        path = [{**step, "report": step["report"] if step["report"] == "current" else "unknown"} for step in path]
    # Without a basis none was evaluated: nothing is left to do, or the revision is not known.
    actions = (explain_transitions(result["transitions"], basis["facts"], basis["transitions"], basis["waived"], (OVERLAP_UNKNOWN,))
               if basis else [] if result["next_kind"] == "terminal" else None)
    return {"path": path if sequenced else None, "actions": actions}


# What ``now`` concludes, and cannot if something it needs was not read. The rest was observed.
CONCLUDED = ("transition", "merge_ready", "pending_stage", "engaged", "transitions")


def stands_without_checks(result: Mapping[str, Any]) -> bool:
    """Whether the conclusion is the same whatever the checks that could not be read say.

    A transition is eligible only over proven facts, so the one selected does not need
    them; but one that comes before it may be waiting for them alone.
    """
    if result["selected_transition"] is None:
        return not result["merge_ready"]
    before = [t["name"] for t in result["transitions"]].index(result["selected_transition"])
    return not any(t["unmet"] == ["required_checks_passed"] for t in result["transitions"][:before])


def stands_without_publications(result: Mapping[str, Any]) -> bool:
    """Whether the conclusion is the same whatever else was published: that a PR is over is said by the PR itself."""
    return result["merged"] or result["state"] == "CLOSED"


def check_addresses(pull: Mapping[str, Any]) -> dict[str, str]:
    found = {}
    for check in pull.get("statusCheckRollup") or ():
        name, url = check.get("name") or check.get("context"), check.get("detailsUrl") or check.get("targetUrl")
        if name and url:
            found[str(name)] = str(url)
    return found


class Reports:
    """The accepted reports of a PR, by id, with the relations that were understood."""

    def __init__(self, accepted: Sequence[Mapping[str, Any]], normalized: Normalized, snapshot: Snapshot):
        self.accepted, self.normalized, self.snapshot = accepted, normalized, snapshot
        self.refs = {r["report_id"]: reference(r.get("url")) for r in accepted}
        self.assessments: dict[str, Assessment] = {a.report_id: a for a in normalized.assessments}
        self.corrections = {c.report_id: c for c in normalized.corrections}

    def _named(self, reports: Iterable[str]) -> list[str]:
        return sorted(self.refs[r] for r in reports if self.refs.get(r))

    def _about(self, report: Mapping[str, Any]) -> Snapshot:
        return Snapshot(report["head_sha"], report["base_sha"])

    def _successors(self, report: Mapping[str, Any]) -> list[str]:
        mine = self.assessments.get(report["report_id"])
        if mine is not None:
            return self._named(a.report_id for a in self.assessments.values() if a is not mine and a.prevails_over(mine))
        if report["role"] != "developer" or self._about(report).matches(self.snapshot) is not False:
            return []
        # A delivery of another revision: the one of this revision took its place.
        return self._named(r["report_id"] for r in self.accepted if r["role"] == "developer" and not r.get("unverified")
                           and self._about(r).matches(self.snapshot) is True)

    def records(self) -> list[dict[str, Any]]:
        """Each report, by when it was published, which settles nothing."""
        found = []
        for report in sorted(self.accepted, key=lambda r: str(r.get("snapshot") or "")):
            identifier, content = report["report_id"], report["content"]
            said = content.get("assessment") if isinstance(content.get("assessment"), Mapping) else {}
            mine, answer = self.assessments.get(identifier), self.corrections.get(identifier)
            links = {"supersedes": self._named(mine.supersedes) if mine else [],
                     "considers": self._named(mine.considers) if mine else [],
                     "responds_to": self._named(answer.responds_to) if answer else [],
                     "succeeded_by": self._successors(report)}
            found.append({
                "ref": self.refs[identifier], "type": report["report_type"], "role": report["role"],
                "published_at": report.get("snapshot"), "about": report["head_sha"], "current": self._about(report).matches(self.snapshot),
                **{k: v for k, v in (("declares", said.get("verdict") or said.get("technical")),
                                     ("unverified", report.get("unverified") or None),
                                     ("unsustained", report.get("unsustained"))) if v},
                **{k: v for k, v in links.items() if v},
                "detail": {"report_id": identifier, "base": report["base_sha"],
                           "assessment": {k: said[k] for k in _DIMENSIONS if isinstance(said.get(k), (str, bool))},
                           "url": report.get("url")}})
        return found

    def _statement(self, report_id: str, local_id: Any) -> Any:
        content = next(r["content"] for r in self.accepted if r["report_id"] == report_id)
        return next((i.get("reason") for i in content["findings"] if isinstance(i, Mapping) and i.get("id") == local_id), None)

    def _divergent(self, item: Mapping[str, Any], observations: Sequence[Any], answers: Sequence[Mapping[str, Any]]) -> bool:
        """Whether something still in force declares of a settled finding other than what was calculated.

        An older report that it was open is how it began, not a divergence.
        """
        if item["state"] not in SETTLED:
            return False
        said = {o.status for o in observations
                if o.report_id not in item["history"] or o.snapshot.matches(self.snapshot) is not False}
        expected = said == {"RESOLVED"} if item["state"] == RESOLVED else len(said) == 1 and "RESOLVED" not in said
        return not expected or any(a["proposal"] == "DISPUTED" for a in answers)

    def findings(self, items: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
        """What each report declares of a finding, next to the state that was calculated, and why."""
        said: dict[str, list] = {}
        for assessment in self.normalized.assessments:
            for seen in assessment.observations:
                said.setdefault(seen.finding.key, []).append(seen)
        view = []
        for item in items:
            observations = sorted(said[item["key"]], key=lambda o: (o.report_id in item["history"], o.report_id))
            last = observations[0]
            answers = [{"by": self.refs[c.report_id], "proposal": word} for c in self.normalized.corrections
                       for word, keys in (("FIX_REPORTED", c.fixed), ("DISPUTED", c.disputed)) if item["key"] in keys]
            view.append({
                "key": item["key"], "state": item["state"], "settled": item["state"] in SETTLED, "why": item["reason"],
                "blocking": last.blocking, "severity": last.assessed_severity,
                "origin": self.refs.get(last.finding.report_id), "by": self.refs[last.report_id],
                "about": last.snapshot.head,
                **({"divergent": True} if self._divergent(item, observations, answers) else {}),
                "declared": [{"by": self.refs[o.report_id], "status": o.status, "blocking": o.blocking}
                             for o in observations],
                **({"answers": answers} if answers else {}),
                "quote": quoted(self._statement(last.report_id, last.local_id)),
                "detail": {"observations": item["observations"], "unassessed_corrections": [
                    self.refs[c] for c in item["corrections"]]}})
        return {"counts": count_states(items), "items": view}

    def unexplained(self, items: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
        """Findings a current report declares settled, and the calculation does not: nobody promotes them."""
        found = []
        for item in items:
            if item["state"] in SETTLED:
                continue
            local, named = item["key"].rpartition(":")[2], {o["report"] for o in item["observations"]}
            for assessment in self.normalized.assessments:
                if assessment.snapshot.matches(self.snapshot) is not True:
                    continue
                for seen in assessment.observations:
                    if seen.local_id == local and seen.status in ("RESOLVED", "WITHDRAWN"):
                        same = assessment.report_id in named and seen.finding.key == item["key"]
                        found.append(gap("finding_disposition", item["reason"] if same else "not_traced_to_this_finding",
                                         "report", finding=item["key"], declared=seen.status,
                                         by=self.refs[assessment.report_id]))
        return found

    def same_role_since(self, role: str, started_at: float) -> list[dict[str, Any]]:
        """Verified reports of the role of an operation, published after it started. It does not attribute them."""
        return [{"ref": self.refs[r["report_id"]], "type": r["report_type"]} for r in self.accepted
                if r["role"] == role and not r.get("unverified")
                and (moment(r.get("snapshot")) or 0) >= int(started_at)]


def operation(view: Mapping[str, Any], row: Mapping[str, Any], reports: Reports | None) -> dict[str, Any]:
    """An operation in the words of this domain: what was asked, launched and observed stay apart."""
    expected = json.loads(row["expectation"] or "{}")
    seen = json.loads(row["observation"] or "{}")
    if not is_followed(row):
        return {**view, "target": row["target"]}
    # Dispatched here, it may not have been started yet: what only its receipt tells is not known before it.
    execution, session, start = expected.get("execution") or {}, seen.get("session") or {}, expected.get("snapshot") or {}
    runtime, model, started = execution.get("runtime") or {}, execution.get("model") or {}, expected.get("started_at")
    since = reports.same_role_since(expected["role"], started) if reports and started is not None else None
    return {
        **view, "purpose": expected["purpose"], "role": expected["role"], "expects": expected["reports"],
        # Published by the same role since it started: whose they are is what ``delivery`` says.
        **({"published_since": since} if since is not None else {}),
        "started_from": start.get("head"),
        # The session is looked for where the launched runtime keeps its own. That it is there says which
        # reader found it, not which runtime ran: no reader attests that. Models and profiles are in its messages.
        "runtime": {**runtime, "observed": None, **({"session_read_as": runtime.get("launched")} if session else {})},
        "model": {**model, "observed": session.get("models") or None,
                  **({"observed_in": "session"} if session.get("models") else {})},
        "acts_as": {"expected": expected["profiles"], "observed": session.get("profiles") or None,
                    "status": (seen.get("compatibility") or {}).get("status", NOT_OBSERVED)},
        "authority": {k: v for k, v in (expected.get("authority") or {}).items() if k in ("status", "id", "expires_at")},
        "detail": {"effects": expected["effects"], "missing": (seen.get("objective") or {}).get("missing"),
                   "findings": expected["findings"], "run": execution.get("run"), "task": execution.get("task"),
                   "snapshots": seen.get("snapshots"), "checks": (seen.get("compliance") or {}).get("checks"),
                   "notes": seen.get("notes"), "divergences": seen.get("divergences")}}


def operation_gaps(operations: Sequence[Mapping[str, Any]], readable: Iterable[str]) -> list[dict[str, Any]]:
    """What cannot be told of the open operations, and whether because it was not looked for or cannot be."""
    found, readable = [], set(readable)
    for view in operations:
        if not view["open"] or "purpose" not in view:
            continue
        if view["recorded"]["delivery"] != "confirmed":
            launched = view["runtime"]["launched"]
            found.append(gap("delivery_attribution", "runtime_not_supported", "human", operation=view["id"], runtime=launched)
                         if launched not in readable else
                         gap("delivery_attribution", "not_tracked_yet" if view["recorded"]["worker"] == NOT_OBSERVED
                             else "not_proven", "workflow.track@1", operation=view["id"]))
        fresh = view.get("observed_now") or {}
        if fresh.get("liveness") == "exited" and view["recorded"]["worker"] != "ended":
            found.append(gap("recorded_outcome", "older_than_the_end_of_the_worker", "workflow.track@1", operation=view["id"]))
    return found


def decisions(result: Mapping[str, Any] | None, records: Sequence[Mapping[str, Any]],
              findings: Sequence[Mapping[str, Any]], operations: Sequence[Mapping[str, Any]],
              resources: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """What only a human decides, each on its own and only if something read here raises it."""
    found: list[dict[str, Any]] = []
    if result is not None and result["state"] == "OPEN":
        asked = [r["ref"] for r in records if r["current"] and r.get("declares") == "MERGE_RECOMMENDED"]
        if asked or result["merge_ready"]:
            found.append({"decision": "merge", "ready": result["merge_ready"], "recommended_by": asked})
        if waiting := result["required_checks"]["awaiting_approval"]:
            found.append({"decision": "allow_checks", "workflows": waiting})
    if result is not None and (result["merged"] or result["state"] == "CLOSED"):
        found += [{"decision": "cleanup", "resource": r["id"]} for r in resources if r["answer"] == FOUND]
    # A finding nobody has to correct before the merge. It is not an issue, and none is known to exist.
    found += [{"decision": "follow_up", "finding": f["key"], "issue": None} for f in findings
              if f["state"] == "not_blocking" and f["declared"][0]["status"] != "WITHDRAWN"]
    return found


def unclassified(published: Published, known: Iterable[Any]) -> dict[str, Any]:
    """Publications of a PR that carry no report: how many, whose, and where. Their text is not read."""
    known = set(known)
    items = [{"by": item.author, "at": item.at, "ref": reference(item.url), **({} if item.body else {"empty": True})}
             for item in published.items if item.key not in known and item not in published.withheld]
    items.sort(key=lambda i: (str(i["at"]), str(i["ref"])))
    return {"count": len(items), "latest": items[-1] if items else None, "detail": items}
