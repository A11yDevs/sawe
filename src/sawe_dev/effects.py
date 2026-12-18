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
from sawe.contracts import unsupported as check
from sawe.snapshot import matches

from . import DOMAIN
from .operations import moment, since
from .published import PENDING, REVIEW, SCOPES, SUBMITTED_REVIEW_STATES

# {effect: {version: {parameter: values it admits}}}. 1: one review of the PR has the report, about the snapshot of the contract.
CATALOG = {"report_published": {1: {"report": ("technical-review",)}}}
# The purposes that may have a contract, with what they have to ask for already to have this one.
CONTRACTS = {"technical_review": {"id": "dev.technical-review", "version": 1, "requires": {"all_of": [
    {"effect": "report_published", "version": 1, "attribution": "confirmed", "with": {"report": "technical-review"}}]}}}
# It has no rules of its own: what is concluded here is told to those of the kernel.
RULES: Mapping[str, int] = {}
_SHA = re.compile(r"[0-9a-f]{40}")
# What an answer may contradict of where its review is, as the publisher names it: with any, which one it made is not known.
IDENTITY = frozenset({"target", "identity", "locator", "node"})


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


def admitted(contract: Mapping[str, Any]) -> str | None:
    """Why the binding of a contract is none that is judged here, as ``contract`` makes it; None if it is."""
    bound = contract.get("binding")
    known = isinstance(bound, Mapping) and isinstance(bound.get("snapshot"), Mapping) and type(bound.get("pr")) is int
    if not known or not all(isinstance(bound.get(k), str) and bound[k] for k in ("repository", "target", "operation", "execution")) \
            or not all(isinstance(bound["snapshot"].get(k), str) and _SHA.fullmatch(bound["snapshot"][k]) for k in ("head", "base")):
        return "binding_not_supported"
    return None


def unsupported(found: Any) -> str | None:
    """Why a contract recorded for an operation cannot be judged here; None if it can. Nothing of it is used before."""
    return check(found, CATALOG, RULES, admits=admitted)


def requirement(found: Any) -> dict[str, Any] | None:
    """The one publication that a contract asks for; None if this is no contract that can be judged here."""
    try:
        leaf, = requirements(found["requires"])
        return leaf if leaf["effect"] in CATALOG and leaf["version"] in CATALOG[leaf["effect"]] else None
    except (KeyError, TypeError, ValueError):
        return None


def locate(call: Mapping[str, Any] | None, binding: Mapping[str, Any], observed: Sequence[Mapping[str, Any]],
           started: float) -> tuple[Mapping[str, Any] | None, str | None]:
    """The one review that the answer of a call names, among those ``observed``; or why it is not known which one it is.

    Where it is, and nothing of what it says: a review found may say something else and still be the one that was made.
    """
    answer = (call or {}).get("answer")
    if not answer:
        return None, "call_unresolved"  # it may have published anything
    if IDENTITY & set(answer.get("conflict") or ()):
        return None, "receipt_identity_in_conflict"  # the answer itself does not agree on where it published
    said = answer.get("publication") or {}
    if (said.get("repository"), said.get("pr"), said.get("kind")) != (binding["repository"], binding["pr"], REVIEW):
        return None, "receipt_of_another_target"
    same = [o for o in observed if o["number"] == said.get("number")]
    if not same:
        return None, "receipt_not_observed"
    if len(same) > 1 or same[0].get("ambiguous"):
        return None, "receipt_ambiguous"
    found, at = same[0], moment(same[0].get("at"))
    if None not in (said.get("node"), found.get("node")) and said["node"] != found["node"]:
        return None, "receipt_of_another_node"
    if found.get("state") == PENDING:
        return None, "receipt_not_submitted"
    if found.get("state") not in SUBMITTED_REVIEW_STATES or at is None:
        return None, "receipt_submission_unknown"
    if at < int(started):
        return None, "receipt_before_the_execution"
    return found, None


def _receipt(call: Mapping[str, Any] | None, binding: Mapping[str, Any], artifact: Mapping[str, Any], report: str,
             located: tuple[Mapping[str, Any] | None, str | None]) -> tuple[str, list[str]]:
    """(how surely the one call of this operation made a publication, what does not agree)."""
    answer = (call or {}).get("answer")
    said = (answer or {}).get("publication") or {}
    if not answer or artifact["number"] is None or (said.get("kind"), said.get("number")) != (artifact["kind"], artifact["number"]):
        return "consistent", []  # nothing but its type and its date
    intent, (found, where) = call["intent"], located
    problems = [why for why, wrong in (
        (where, where is not None),
        ("another_node", found is not None and None not in (found.get("node"), artifact["node"]) and found["node"] != artifact["node"]),
        ("another_publisher", answer.get("publisher") != intent.get("publisher")),
        ("another_snapshot", {k: intent.get(k) for k in ("head", "base")} != binding["snapshot"]),
        ("another_commit", any(commit not in (None, intent.get("head")) for commit in (answer.get("commit"), artifact.get("commit")))),
        ("another_text", intent.get("version") != artifact["version"]),
        ("another_report", intent.get("report") != report),
        ("receipt_in_conflict", bool(answer.get("conflict")))) if wrong]
    return ("associated" if problems else "confirmed"), problems


def reference(artifact: Mapping[str, Any]) -> str:
    """How a witness names a review: one of its versions, so that what one showed is never told of another."""
    return f"{REVIEW}:{artifact['number'] or artifact['node']}@{(artifact.get('version') or 'unknown')[:16]}"


def publications(leaf: Mapping[str, Any], binding: Mapping[str, Any], *, calls: Sequence[Mapping[str, Any]],
                 accepted: Iterable[Mapping[str, Any]], rejected: Iterable[Mapping[str, Any]], unread: Mapping[str, str],
                 gaps: Iterable[tuple[str, str | None]], now: Mapping[str, Any], observed: Sequence[Mapping[str, Any]],
                 started: float) -> tuple[list[dict[str, Any]], bool, str | None]:
    """The reviews that may be the one asked for, as ``evaluate`` looks at them: (witnesses, nothing else could be there, why not).

    ``accepted`` and ``rejected`` are the reports as everybody reads them, ``observed`` every review that was read,
    whatever it says, ``unread`` and ``gaps`` what could not be, and ``now`` the revisions of the PR. ``calls`` are
    the ones this operation made.
    """
    call = next((c for c in calls if (c["execution"], c["effect"]) == (binding["execution"], leaf["id"])), None)
    located, found, doubtful = locate(call, binding, observed, started), [], []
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
            ref = reference(artifact)
            why = [w for w, wrong in (
                ("date_not_known", published is None), ("not_normatively_verified", report.get("unverified")),
                ("edited", artifact.get("edited") is True), ("edition_not_known", artifact.get("edited") is None),
                (artifact.get("inadmissible"), artifact.get("inadmissible"))) if wrong]
            strength, problems = _receipt(call, binding, artifact, report["report_id"], located)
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
    doubtful += [why for one in calls if (why := locate(one, binding, observed, started)[1])]
    return found, not doubtful, min(doubtful, default=None)


def unresolved(calls: Sequence[Mapping[str, Any]], binding: Mapping[str, Any], observed: Sequence[Mapping[str, Any]],
               started: float) -> dict[str, str]:
    """{call: why}: the calls that may have published something nobody has identified, as ``locate`` tells."""
    return {c["call_id"]: why for c in calls if (why := locate(c, binding, observed, started)[1])}


def evaluated(found: Any, look: Mapping[str, Any], before: Mapping[str, Any] | None) -> dict[str, Any]:
    """What a contract comes to with what was read (``look``, as ``publications`` takes it), after what was known ``before``."""
    complete, observed = SCOPES[REVIEW] not in look["unread"], look["observed"]

    def refuted(leaf: Mapping[str, Any], told: Mapping[str, Any], record: Mapping[str, Any], seen: Mapping[str, Any] | None):
        """What was proven by a publication that now says something else, or is not there, is in doubt until it is seen again as it was.

        It is the same review if it has its number or its node, and nothing it has contradicts the other; what it
        says now is seen even if it is no report any more, and even if not all could be read. One that has the
        number and not the node, or the other way round, is no one of whom anything is said but that.
        """
        def relation(o: Mapping[str, Any]) -> str | None:
            agree = [o.get(k) == record.get(k) for k in ("number", "node") if None not in (o.get(k), record.get(k))]
            return None if not any(agree) else "same" if all(agree) else "contradicted"

        if seen is not None:
            why = seen["why"] if seen["realization"] is None or seen["attribution"] != told.get("attribution") else []
        else:
            same = [o for o in observed if relation(o) == "same"]
            why = ["identity_contradicted"] if any(relation(o) == "contradicted" for o in observed) else []
            why += [w for o in same for w, wrong in (
                ("conflicting_versions", o.get("conflicting")), ("publication_ambiguous", o.get("ambiguous") or len(same) > 1),
                ("another_text", o.get("version") not in (None, record.get("version"))), ("edited", o.get("edited") is True),
                ("not_accepted", o.get("version") == record.get("version"))) if wrong]
            if not why and complete:
                why = ["not_found"]  # not having looked says nothing against it
        return [against(reason, [told["ref"]], conclusive=False) for reason in sorted(set(why))]

    return judge(found, CATALOG, lambda leaf: publications(leaf, found["binding"], **look), before, refuted=refuted, rules=RULES,
                 admits=admitted)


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
