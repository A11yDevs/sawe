"""What proves that an operation published its report, for the purposes that have a versioned contract.

Two things are needed, and neither stands for the other: the receipt that the publisher
gave for its one call, which says whose the publication is, and the publication as it is
read later, which says that it is there and what it says. Who wrote it, when, and what
the session of an agent tells of it are no proof.
"""
from __future__ import annotations

import re
from typing import Any, Iterable, Mapping, Sequence

from sawe.contracts import CURRENT, HISTORICAL, UNDETERMINED, ContractError, against, bind, requirements, witness
from sawe.contracts import evaluate as judge
from sawe.snapshot import matches

from . import DOMAIN
from .operations import since
from .published import REVIEW, SCOPES

# {effect: {version: {parameter: values it admits}}}. 1: one review of the PR has the report, about the snapshot of the contract.
CATALOG = {"report_published": {1: {"report": ("technical-review",)}}}
# The purposes that may have a contract, with what they have to ask for already to have this one.
CONTRACTS = {"technical_review": {"id": "dev.technical-review", "version": 1, "requires": {"all_of": [
    {"effect": "report_published", "version": 1, "attribution": "confirmed", "with": {"report": "technical-review"}}]}}}
# It has no rules of its own: what is concluded here is told to those of the kernel.
RULES: Mapping[str, int] = {}
_SHA = re.compile(r"[0-9a-f]{40}")


def contracted(config: Mapping[str, Any], spec: Mapping[str, Any]) -> bool:
    """Whether the project asks for a contract for this purpose. None has it by default."""
    names = (config.get("operations") or {}).get("contracts", [])
    if not isinstance(names, list) or not all(isinstance(n, str) and n in CONTRACTS for n in names):
        raise ValueError(f"operations.contracts must list purposes with a contract: {', '.join(CONTRACTS)}")
    if spec["purpose"] not in names:
        return False
    asked = requirements(CONTRACTS[spec["purpose"]]["requires"])
    if spec["effects"] != [leaf["effect"] for leaf in asked] or spec["reports"] != [leaf["with"]["report"] for leaf in asked]:
        raise ValueError(f"purpose {spec['purpose']} does not ask for what its contract does")
    return True


def contract(purpose: str, *, work_unit: str, target: str, profile: str, repository: str, pr: int | None,
             snapshot: Mapping[str, Any], operation: str, execution: str) -> dict[str, Any]:
    """The contract of one operation, about one PR at revisions that are known."""
    pair = {k: snapshot.get(k) for k in ("head", "base")}
    if pr is None or not all(isinstance(v, str) and _SHA.fullmatch(v) for v in pair.values()):
        raise ContractError(f"the contract of {purpose} needs a PR and its HEAD and base, in full")
    return bind(CONTRACTS[purpose], CATALOG, {
        "domain": DOMAIN, "work_unit": work_unit, "target": target, "profile": profile, "repository": repository, "pr": pr,
        "snapshot": pair, "operation": operation, "execution": execution}, rules=RULES)


def requirement(found: Any) -> dict[str, Any] | None:
    """The one publication that a contract asks for; None if this is no contract that can be judged here."""
    try:
        leaf, = requirements(found["requires"])
        return leaf if leaf["effect"] in CATALOG and leaf["version"] in CATALOG[leaf["effect"]] else None
    except (KeyError, TypeError, ValueError):
        return None


def _receipt(call: Mapping[str, Any] | None, leaf: Mapping[str, Any], binding: Mapping[str, Any], artifact: Mapping[str, Any],
             report: str) -> tuple[str, list[str]]:
    """(how surely the one call of this operation made a publication, what does not agree)."""
    answer = (call or {}).get("answer")
    said = (answer or {}).get("publication") or {}
    if not answer or (said.get("kind"), said.get("number")) != (artifact["kind"], artifact["number"]) or artifact["number"] is None:
        return "consistent", []  # nothing but its type and its date
    intent = call["intent"]
    problems = [why for why, wrong in (
        ("another_publisher", answer.get("publisher") != intent.get("publisher")),
        ("another_target", any((some.get("repository"), some.get("pr")) != (binding["repository"], binding["pr"]) for some in (said, intent))),
        ("another_snapshot", {k: intent.get(k) for k in ("head", "base")} != binding["snapshot"]),
        ("another_node", None not in (said.get("node"), artifact["node"]) and said["node"] != artifact["node"]),
        ("another_commit", any(commit not in (None, intent.get("head")) for commit in (answer.get("commit"), artifact.get("commit")))),
        ("another_text", intent.get("version") != artifact["version"]),
        ("another_report", intent.get("report") != report),
        ("receipt_in_conflict", bool(answer.get("conflict")))) if wrong]
    return ("associated" if problems else "confirmed"), problems


def publications(leaf: Mapping[str, Any], binding: Mapping[str, Any], *, calls: Sequence[Mapping[str, Any]],
                 accepted: Iterable[Mapping[str, Any]], rejected: Iterable[Mapping[str, Any]], unread: Mapping[str, str],
                 gaps: Iterable[tuple[str, str | None]], now: Mapping[str, Any],
                 started: float) -> tuple[list[dict[str, Any]], bool, str | None]:
    """The reviews that may be the one asked for, as ``evaluate`` looks at them: (witnesses, nothing else could be there, why not).

    ``accepted`` and ``rejected`` are the reports as everybody reads them, ``unread`` and ``gaps`` what could
    not be, and ``now`` the revisions of the PR. ``calls`` are the ones this operation made.
    """
    call = next((c for c in calls if (c["execution"], c["effect"]) == (binding["execution"], leaf["id"])), None)
    found, doubtful, seen = [], [], set()
    current = {True: CURRENT, False: HISTORICAL, None: UNDETERMINED}[matches(binding["snapshot"], now)]
    for report in accepted:
        if report["report_type"] != leaf["with"]["report"]:
            continue
        content = report["content"]
        about = {"head": content.get("head_sha"), "base": (content.get("base") or {}).get("sha")}
        for artifact in report["artifacts"]:
            published = since(artifact, started)
            if artifact.get("kind") != REVIEW or published is False:
                continue  # of another channel or of another attempt: it is not what was asked for
            ref = f"{artifact['kind']}:{artifact['number'] or artifact['node']}"
            seen.add(artifact["number"])
            why = [w for w, wrong in (
                ("date_not_known", published is None), ("not_normatively_verified", report.get("unverified")),
                ("edited", artifact.get("edited") is True), ("edition_not_known", artifact.get("edited") is None),
                (artifact.get("inadmissible"), artifact.get("inadmissible"))) if wrong]
            strength, problems = _receipt(call, leaf, binding, artifact, report["report_id"])
            found.append(witness(
                ref, realization=None if why else True, reference=matches(binding["snapshot"], about), attribution=strength,
                applicability=current, why=[*why, *problems], basis=() if why else [ref],
                differs=[k for k, v in about.items() if v and v != binding["snapshot"][k]],
                evidence={"kind": "review", "origin": "github", "modality": "observed", "target": binding["target"],
                          "number": artifact["number"], "node": artifact["node"], "url": artifact.get("url"),
                          "version": artifact["version"], "commit": artifact.get("commit"), "submitted_at": artifact.get("snapshot"),
                          "report": report["report_id"], "snapshot": about, "call": call["call_id"] if strength != "consistent" else None}))
    if SCOPES[REVIEW] in unread:
        doubtful.append("reviews_not_read")
    doubtful += [reason for reason, _ in gaps if reason == "conflicting_versions"]
    if any(since(r["artifact"], started) is not False and r["artifact"].get("kind") == REVIEW for r in rejected):
        doubtful.append("report_not_accepted")
    for one in calls:
        if not one["answer"]:  # it may have published, whatever it was answered
            doubtful.append("call_unresolved")
        elif (one["answer"].get("publication") or {}).get("number") not in seen:
            doubtful.append("receipt_not_observed")
    return found, not doubtful, min(doubtful, default=None)


def unresolved(calls: Sequence[Mapping[str, Any]], seen: Iterable[int]) -> list[str]:
    """The calls that may have published something that nobody has found: ``seen`` are the numbers of the reviews read.

    One without an answer may have published anything; one with an answer, the review it names, until it is found.
    """
    seen = set(seen)
    return [c["call_id"] for c in calls if not c["answer"] or (c["answer"].get("publication") or {}).get("number") not in seen]


def evaluated(found: Any, look: Mapping[str, Any], before: Mapping[str, Any] | None) -> dict[str, Any]:
    """What a contract comes to with what was read (``look``, as ``publications`` takes it), after what was known ``before``."""
    complete = SCOPES[REVIEW] not in look["unread"]

    def refuted(leaf: Mapping[str, Any], told: Mapping[str, Any], record: Mapping[str, Any], seen: Mapping[str, Any] | None):
        """What was proven by a publication that now says something else, or is not there, is in doubt until it is seen again as it was."""
        if seen is None:
            why = ["not_found"] if complete else []  # not having looked says nothing against it
        else:
            why = seen["why"] if seen["realization"] is None or seen["attribution"] != told.get("attribution") else []
        return [against(reason, [told["ref"]], conclusive=False) for reason in sorted(set(why))]

    return judge(found, CATALOG, lambda leaf: publications(leaf, found["binding"], **look), before, refuted=refuted, rules=RULES)


def delivered(evaluation: Mapping[str, Any]) -> tuple[dict[str, list[str]], dict[str, Any] | None]:
    """({strength: reports}, the revisions of the one that satisfies it), as an evaluation has them."""
    strengths: dict[str, list[str]] = {"confirmed": [], "associated": [], "consistent": []}
    records, snapshot = evaluation["evidence"], None
    for leaf in evaluation["requirements"]:
        for told in leaf["witnesses"]:
            # Confirmed is what still shows it: the rest is linked, and no more than that.
            strength = told["attribution"] if told["satisfaction"] or told["attribution"] != "confirmed" else "associated"
            if strength in strengths:
                strengths[strength].append(records[told["ref"]]["report"])
            if told["satisfaction"]:
                snapshot = {**records[told["ref"]]["snapshot"], "source": "github"}
    return strengths, snapshot
