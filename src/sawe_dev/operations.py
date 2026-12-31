"""Operations of a PR: what each purpose has to achieve, and which of it was achieved.

Roles, the profiles that may serve them and the effects of each purpose belong to
the project profile. Who executes, and how it is observed, is the integration's.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Callable, Mapping, Sequence

from sawe import supersession
from sawe.journal import SLOT_STATES
from sawe.managed import CONDITIONAL, PROVEN, SATISFIED, UNKNOWN, VIOLATED
from sawe.snapshot import matches

from .findings import Normalized
from .published import DISMISSED

# Capabilities whose worker may be writing a correction.
CORRECTING = frozenset({"dispatch_developer"})
EFFECTS = ("head_advanced", "report_published", "findings_answered")


def is_followed(record: Mapping[str, Any]) -> bool:
    """Whether an operation is followed by what it has to achieve: registered from a dispatch somebody else made, or
    dispatched here with a purpose. One dispatched without one, as it always was, is not."""
    if record.get("origin") == "external":
        return True
    if record.get("origin") is not None:
        return False
    found = record.get("expectation")
    if isinstance(found, str):
        try:
            found = json.loads(found) if found else None
        except ValueError:
            return False
    told = found.get("purpose") if isinstance(found, Mapping) else None
    return isinstance(told, str) and bool(told)


def _names(value: Any) -> bool:
    return isinstance(value, list) and bool(value) and all(isinstance(v, str) and v for v in value)


def _current(rules: Mapping[str, Any]) -> None:
    """Refuse what only had a meaning while SAWE dispatched and published (SEP-0006, E1-c), and say what to do of it."""
    if "contracts" in rules:
        raise ValueError("operations.contracts: take it out: SAWE publishes nothing any more, and an assessment is proven by the"
                         " publication of whoever was dispatched")
    roles = rules.get("roles")
    for name, role in roles.items() if isinstance(roles, Mapping) else ():
        if isinstance(role, Mapping) and "requires" in role:
            raise ValueError(f"operations.roles.{name}: take requires out: SAWE does not check permissions any more")
    if "permission_sets" in rules:
        raise ValueError("operations.permission_sets: take it out: SAWE does not say what an agent may do any more, the platform does")
    purposes = rules.get("purposes")
    for name, spec in purposes.items() if isinstance(purposes, Mapping) else ():
        if isinstance(spec, Mapping) and "permissions" in spec:
            raise ValueError(f"operations.purposes.{name}: take permissions out: SAWE does not say what an agent may do any more")


def purpose(config: Mapping[str, Any], name: str) -> dict[str, Any]:
    """What ``name`` means in this project: role, capability, reports and effects."""
    rules = config.get("operations")
    if not isinstance(rules, Mapping) or not isinstance(rules.get("roles"), Mapping) \
            or not isinstance(rules.get("purposes"), Mapping):
        raise ValueError("profile config requires operations with roles and purposes")
    spec = rules["purposes"].get(name)
    if not isinstance(spec, Mapping):
        raise ValueError(f"unknown purpose {name}; configured: {', '.join(sorted(rules['purposes']))}")
    role = rules["roles"].get(spec.get("role"))
    if not isinstance(role, Mapping) or not isinstance(role.get("capability"), str) or not _names(role.get("profiles")):
        raise ValueError(f"purpose {name} needs a role with a capability and profiles")
    _current(rules)
    if not _names(spec.get("reports")) or not _names(spec.get("effects")) or not set(spec["effects"]) <= set(EFFECTS):
        raise ValueError(f"purpose {name} needs reports and effects ({', '.join(EFFECTS)})")
    return {"purpose": name, "role": spec["role"], "capability": role["capability"],
            "profiles": list(role["profiles"]),
            "writes": role.get("writes") is True, "reports": list(spec["reports"]), "effects": list(spec["effects"])}


def stage_mismatch(config: Mapping[str, Any], spec: Mapping[str, Any], result: Mapping[str, Any]) -> dict[str, Any] | None:
    """A purpose that expects another report than the stage ``next`` recommends, when the same role has one that does.

    It only warns: whoever dispatched may have meant it. Another role is other work, not a mistake in the name.
    """
    stage = result["next"] if result["next_kind"] == "action" else None
    due = {report for report, reported in (config.get("report_stages") or {}).items() if reported == stage}
    if not due or due & set(spec["reports"]):
        return None
    fitting = sorted(name for name, other in config["operations"]["purposes"].items()
                     if other.get("role") == spec["role"] and due & set(other.get("reports") or ()))
    return {"stage": stage, "transition": result["selected_transition"], "stage_expects": sorted(due),
            "purpose_expects": spec["reports"], "purposes_for_the_stage": fitting} if fitting else None


# Why a transition is not recommended while an operation of this work is open.
IN_PROGRESS, OVERLAP_UNKNOWN = "operation_in_progress", "operation_overlap_unknown"
# The findings behind a need, by the fact that states it.
_BEHIND = {"reassessment_required": "awaiting_reassessment_findings", "revalidation_required": "revalidation_findings",
           "correctable_blocking_findings_present": "blocking_open_findings"}


def engaged(config: Mapping[str, Any], transitions: Sequence[Mapping[str, Any]], records: Sequence[Mapping[str, Any]],
            facts: Mapping[str, Any], *, belongs: Callable[[Mapping[str, Any]], bool]) -> dict[str, dict[str, dict[str, str]]]:
    """Known open operations that may already be doing what a transition would start: {transition: {operation: ...}}.

    The same work (``operation_in_progress``) is proven by the Work Unit, the snapshot and
    what it has to produce: a report the stage asks for or, of the same role, an answer
    about every finding behind the need. Another role or capability does other work. Between the two
    nothing is proven, either way: ``operation_overlap_unknown``, and why. ``belongs``
    tells whether the association of an operation with this work is more than a statement.

    It only knows what was recorded: it is not a lock, and says nothing of other work.
    A human decision is not here, since no operation may be pending for it.
    """
    rules = config.get("operations") or {}
    roles, purposes = rules.get("roles") or {}, rules.get("purposes") or {}
    current, found = facts["snapshot"], {}
    for transition in transitions:
        if transition.get("human_only"):
            continue
        stage = transition.get("stage") or transition["name"]
        due = {report for report, reported in (config.get("report_stages") or {}).items() if reported == stage}
        able = {p.get("role") for p in purposes.values() if due & set(p.get("reports") or ())}
        if transition.get("capability"):
            able |= {name for name, role in roles.items() if role.get("capability") == transition["capability"]}
        behind = {key for fact, name in _BEHIND.items() if transition["requires"].get(fact) is True for key in facts[name]}
        for record in records:
            expected = json.loads(record["expectation"] or "{}")
            acting = ({expected["role"]} if expected.get("role") else
                      {name for name, role in roles.items() if role.get("capability") == record["capability"]})
            if (acting and able and not acting & able) or (
                    not acting and transition.get("capability") not in (None, record["capability"])):
                continue
            targets, reports = set(expected.get("findings") or ()), set(expected.get("reports") or ())
            same = matches({k: current[k] for k in ("head", "base")}, {
                k: (expected.get("snapshot") or {}).get(k) for k in ("head", "base")})
            if not belongs(record):
                why = "association_not_proven"
            elif same is not True:
                why = "another_snapshot" if same is False else "snapshot_not_known"
            elif not acting or not able:
                why = "role_not_known"
            elif targets and not behind <= targets:
                why = "other_findings"
            elif not due & reports and not (behind and targets):
                why = "another_report_expected"
            else:
                why = None
            found.setdefault(transition["name"], {})[record["operation_id"]] = (
                {"status": OVERLAP_UNKNOWN, "why": why} if why else {"status": IN_PROGRESS})
    return found


def moment(value: Any) -> float | None:
    """Epoch of an ISO date; Orca writes some of them in UTC without saying so."""
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)).timestamp()


def since(artifact: Mapping[str, Any], started: float) -> bool | None:
    """Whether something was published after an operation started; None if its date is not known."""
    at = moment(artifact.get("snapshot"))
    return None if at is None else at >= int(started)  # GitHub truncates to seconds


def _awaited(expectation: Mapping[str, Any], report: Mapping[str, Any]) -> bool:
    """Whether a report is of the kind this operation has to publish."""
    delivery = report["content"].get("delivery")
    return not report.get("unverified") and report["report_type"] in expectation["reports"] and (
        report["role"] != "developer" or isinstance(delivery, Mapping) and delivery.get("state") == "PUBLISHED")


def undated(expectation: Mapping[str, Any], accepted: Sequence[Mapping[str, Any]]) -> bool:
    """Whether what this operation had to publish is there without a date: nobody can tell that it is not its delivery."""
    return any(_awaited(expectation, r) and any(since(a, expectation["started_at"]) is None for a in r["artifacts"]) for r in accepted)


def deliveries(expectation: Mapping[str, Any], accepted: Sequence[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """Verified reports this operation may have published: {report id: what was published}.

    ``copies`` are its publications since the operation started: an older one is of another attempt, and
    says nothing of this one. ``artifact`` is the first of them that sustains the report, if any does.
    """
    found = {}
    for report in accepted:
        if not _awaited(expectation, report):
            continue
        copies = sorted((a for a in report["artifacts"] if since(a, expectation["started_at"])), key=lambda a: moment(a["snapshot"]))
        if copies:
            first = next((a for a in copies if "inadmissible" not in a), copies[0])
            found[report["report_id"]] = {
                "at": moment(first["snapshot"]), "artifact": first, "copies": copies, "head": report["head_sha"],
                "base": (report["content"].get("base") or {}).get("sha")}
    return found


def effects(expectation: Mapping[str, Any], *, current: str | None, delivered: str | None,
            published: Mapping[str, Any], proven: set[str], doubtful: bool,
            normalized: Normalized) -> dict[str, bool | None]:
    """Expected effects as far as this operation is known to have produced them.

    None when the evidence cannot tell, which includes an effect that exists but
    may come from another attempt.
    """
    start = expectation["snapshot"].get("head")
    answers = {c.report_id: set(c.answers) for c in normalized.corrections if c.report_id in published}
    targets = set(expectation["findings"])
    answered = lambda reports: targets <= {k for r in reports for k in answers.get(r, ())}  # noqa: E731
    # One that names what does not stand answered something: what, nobody can tell.
    unclear = doubtful or any(c.unproven for c in normalized.corrections if c.report_id in published)
    values: dict[str, bool | None] = {
        "head_advanced": True if delivered else False if start and current == start else None,
        "report_published": True if proven else None if published or doubtful else False,
        "findings_answered": (True if answered(proven) else None if answered(published) or unclear else False),
    }
    return {name: values[name] for name in expectation["effects"]}


CHECKS = ("profile", "runtime", "model")
GONE = frozenset({"authorization", "permissions"})  # what SAWE does not check any more: the platform does (SEP-0006)


def well_formed(config: Mapping[str, Any]) -> None:
    """``ValueError`` for a part of the configuration that is of another type than the one that is read."""
    for name in ("operations", "report_stages", "decision_map"):
        if not isinstance(config.get(name) or {}, Mapping):
            raise ValueError(f"{name} must be an object")
    if config.get("lifecycle") and not _names(config["lifecycle"]):
        raise ValueError("lifecycle must be a list of names")


def compliance_rules(config: Mapping[str, Any], names: Sequence[str]) -> dict[str, dict[str, list[str]]]:
    """Answers the project accepts, by transition or stage; ``*`` stands for all of them."""
    _current(config.get("operations") or {})
    rules = (config.get("operations") or {}).get("compliance", {})
    if not isinstance(rules, Mapping):
        raise ValueError("operations.compliance must be an object")
    for name, accepted in rules.items():
        if name != "*" and name not in names:
            raise ValueError(f"operations.compliance: unknown transition {name}; known: {', '.join(names)}")
        if isinstance(accepted, Mapping) and (gone := sorted(GONE & set(accepted))):
            raise ValueError(f"operations.compliance.{name}: take {' and '.join(gone)} out: SAWE does not check it any more")
        if not isinstance(accepted, Mapping) or not set(accepted) <= set(CHECKS) or not all(
                _names(v) and set(v) <= {SATISFIED, CONDITIONAL, UNKNOWN, VIOLATED} for v in accepted.values()):
            raise ValueError(f"operations.compliance.{name}: expected {{{', '.join(CHECKS)}}} with lists of answers")
        if VIOLATED in accepted.get("profile", ()):
            raise ValueError(f"operations.compliance.{name}: another profile is never accepted")
    return {name: dict(accepted) for name, accepted in rules.items()}


RESOLVABLE = CHECKS  # the ones a profile may say that a substitute resolves


# Why a publication that is there witnesses nothing, when what is missing is only that somebody tells it.
_UNTOLD = frozenset({"edition_unknown", "publication_ambiguous", "review_submission_unknown", "review_commit_unknown"})


def resolved_by_substitute(config: Mapping[str, Any]) -> tuple[str, ...]:
    """The checks of an operation that the one that superseded it resolves in this project (``sawe.supersession``)."""
    rules = config.get("operations")
    return supersession.resolved_by(rules.get("resolved_by_substitute") if isinstance(rules, Mapping) else None, RESOLVABLE,
                                    "operations.resolved_by_substitute")


def stands(record: Mapping[str, Any], accepted: Sequence[Mapping[str, Any]], artifacts: Sequence[Mapping[str, Any]], repository: str,
           pr: int, *, whole: bool) -> tuple[bool | None, float | None]:
    """(whether every delivery that proved an operation still witnesses it, when the first of them was published), by a reading of
    now. None if that does not tell: it is not ``whole``, what proved it is of another PR, or it is there and nobody could judge it.
    ``artifacts``: all that was published on the PR, whatever is read in it now."""
    delivery = json.loads(record["observation"])["delivery"]
    if not whole or not delivery["confirmed"]:
        return None, None
    published, unjudged = deliveries(json.loads(record["expectation"]), accepted), {r["report_id"] for r in accepted if r.get("unverified")}
    told, dates = True, []
    for report in delivery["confirmed"]:
        proofs = [p for p in recorded_proofs(delivery) if p["report"] == report]
        if any(_dismissed(p, artifacts, repository, pr) for p in proofs):  # contested: it does not stand any more (SEP-0006, §6)
            return False, None
        found = [witness(p, published, repository, pr) for p in proofs]
        there = next((artifact for artifact, _ in found if artifact is not None), None)
        if there is not None:
            dates.append(moment(there["snapshot"]))
        elif report in unjudged or any(why in _UNTOLD for _, why in found) or any(
                (p["publication"] or {}).get("pr") not in (None, pr) for p in proofs):
            told = None
        else:
            return False, None
    return told, min(dates) if dates and None not in dates else None


def current_then(record: Mapping[str, Any], accepted: Sequence[Mapping[str, Any]]) -> bool | None:
    """Whether what proved an operation was of the revision that was current when it was judged. None if nobody can tell.

    A worker may push again after it published its report. The HEAD it delivered is then known from git, and no report says of which
    base: it is the one that the reports that proved this same operation say it worked on, if they say one, and only one."""
    snapshots = json.loads(record["observation"]).get("snapshots") or {}
    applies, delivered, current = snapshots.get("applies_to_current"), snapshots.get("delivered") or {}, snapshots.get("current") or {}
    if applies is not None or delivered.get("source") != "git" or delivered.get("base") is not None:
        return applies
    published = deliveries(json.loads(record["expectation"]), accepted)
    bases = {(published.get(report) or {}).get("base") for report in json.loads(record["observation"])["delivery"]["confirmed"]}
    return matches({"head": delivered.get("head"), "base": bases.pop()}, current) if len(bases) == 1 else None


def bound(artifact: Mapping[str, Any], repository: str, pr: int) -> dict[str, Any]:
    """Which publication something was proven of, and which text it had."""
    return {"repository": repository, "pr": pr, **{k: artifact.get(k) for k in ("kind", "number", "node", "version")}}


def recorded_proofs(delivery: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every delivery ever proven. Before they named the publication they were of, what is left of them is only history."""
    proofs = [dict(p) for p in delivery.get("proofs") or ()]
    named = {p["report"] for p in proofs}
    return proofs + [{"report": r, "publication": None, "evidence": (delivery.get("evidence") or {}).get(r) or {}}
                     for r in delivery.get("confirmed") or () if r not in named]


def witness(proof: Mapping[str, Any], published: Mapping[str, Mapping[str, Any]], repository: str,
            pr: int) -> tuple[Mapping[str, Any] | None, str | None]:
    """(the publication a proof is of, None), or (None, why it witnesses nothing now). Another copy does not stand for it."""
    was = proof["publication"]
    if not was or None in (was.get("number"), was.get("version")):
        return None, "publication_not_named"
    for artifact in (published.get(proof["report"]) or {}).get("copies", ()):
        now = bound(artifact, repository, pr)
        if any(now[k] != was.get(k) for k in ("repository", "pr", "kind", "number")) or (
                None not in (now["node"], was.get("node")) and now["node"] != was["node"]):
            continue
        if now["version"] != was["version"]:
            return None, "another_text"
        if artifact.get("edited") is not False:  # it may say the same again, or be said by somebody else
            return None, "edited" if artifact.get("edited") else "edition_unknown"
        return (None, artifact["inadmissible"]) if "inadmissible" in artifact else (artifact, None)
    return None, "not_found"


def _dismissed(proof: Mapping[str, Any], artifacts: Sequence[Mapping[str, Any]], repository: str, pr: int) -> bool:
    """Whether the review that a proof is of was dismissed, also when not enough is known of it to say what ``witness`` says, or
    its text is no report any more (R192-04). It is the one with the same number, and with the same node if both are told."""
    was = proof["publication"] or {}
    if was.get("number") is None:
        return False
    for artifact in artifacts:
        now = bound(artifact, repository, pr)
        if artifact.get("state") == DISMISSED and all(now[k] == was.get(k) for k in ("repository", "pr", "kind", "number")) and (
                None in (now["node"], was.get("node")) or now["node"] == was["node"]):
            return True
    return False


def standing(proof: Mapping[str, Any], published: Mapping[str, Mapping[str, Any]], repository: str, pr: int) -> Mapping[str, Any] | None:
    """The publication a proof is of, as long as it still witnesses it."""
    return witness(proof, published, repository, pr)[0]


def describe(record: Mapping[str, Any], reports: Sequence[Mapping[str, Any]],
               normalized: Normalized) -> dict[str, Any]:
    """Associate one operation of this Work Unit with the deliveries it may explain.

    A followed operation has one assessment, the recorded one. For the others the
    journal knows only the target and when they were recorded, and ACP does not
    name operations: the association excludes older Developer reports, and what
    remains is ``consistent``, never proof of causality.
    """
    finished = record["state"] not in SLOT_STATES
    if is_followed(record):
        expectation, seen = json.loads(record["expectation"]), json.loads(record["observation"] or "{}")
        worker = (seen.get("worker") or {}).get("status")
        ended = worker == "ended" or (worker is None and finished)
        objective = (seen.get("objective") or {}).get("status", "unproven" if ended else "pending")
        delivery = seen.get("delivery") or {}
        deliveries = sorted(r for strength in ("confirmed", "associated", "consistent")
                            for r in delivery.get(strength, ()))
        answering = set(delivery.get("confirmed", ()))
        followed = {"purpose": expectation["purpose"], "role": expectation["role"],
                    "compliance": (seen.get("compliance") or {}).get("status", "unknown"),
                    "checks": (seen.get("compliance") or {}).get("checks") or dict.fromkeys(CHECKS, UNKNOWN),
                    "delivery": delivery.get("status", "none"),
                    # Once its slot is free, only a worker known to have ended and a proven
                    # objective let the next transition go; compliance is judged for each one.
                    "unresolved": finished and not (ended and objective == PROVEN)}
    else:
        correcting, followed, ended = record["capability"] in CORRECTING, {}, finished
        deliveries = sorted(
            r["report_id"] for r in reports
            if correcting and not r.get("unverified") and r["role"] == "developer"
            and (r["content"].get("delivery") or {}).get("state") == "PUBLISHED"
            and any("inadmissible" not in a and since(a, record["created_at"]) for a in r["artifacts"]))
        objective = ("not_assessed" if not correcting or not finished else
                     "delivery_consistent" if deliveries else "unproven")
        answering = set(deliveries)
    answered = {key for c in normalized.corrections if c.report_id in answering for key in c.answers}
    return {"operation_id": record["operation_id"], "capability": record["capability"],
            "state": record["state"], "worker": "finished" if ended else "may_be_running",
            "objective": objective, "consistent_deliveries": deliveries, "findings": sorted(answered), **followed}
