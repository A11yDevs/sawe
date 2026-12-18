"""What proves that an operation published its report, for the purposes that have a versioned contract.

Two things are needed, and neither stands for the other: the receipt that the publisher
gave for its one call, which says whose the publication is, and the publication as it is
read later, which says that it is there and what it says. Who wrote it, when, and what
the session of an agent tells of it are no proof.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from sawe.contracts import CURRENT, HISTORICAL, STRENGTHS, UNDETERMINED, WITNESSES, ContractError, against, bind, requirements, witness
from sawe.contracts import RULES as KERNEL
from sawe.contracts import evaluate as judge
from sawe.contracts import unsupported as check
from sawe.rules import Module, RuleError, Rules
from sawe.snapshot import matches

from . import DOMAIN
from .operations import moment, since
from .published import PENDING, REVIEW, SCOPES, SUBMITTED_REVIEW_STATES

# {effect: {version: {parameter: values it admits}}}. 1: one review of the PR has the report, about the snapshot of the contract.
CATALOG = {"report_published": {1: {"report": ("technical-review",)}}}
# The purposes that may have a contract, with what they have to ask for already to have this one.
CONTRACTS = {"technical_review": {"id": "dev.technical-review", "version": 1, "requires": {"all_of": [
    {"effect": "report_published", "version": 1, "attribution": "confirmed", "with": {"report": "technical-review"}}]}}}
# How surely the one call of an operation made a review: the table of ``_receipt``, as rules of this domain.
ATTRIBUTION = Rules(WITNESSES, Module("sawe_dev.attribution", 1, Path(__file__).with_name("attribution.clp")))
# What a contract is bound with now, beside the rules of the kernel. Those bound before had none of their own.
RULES: Mapping[str, int] = ATTRIBUTION.versions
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


def made_with(found: Any) -> Mapping[str, int]:
    """The rules of this domain that a recorded contract was bound with, if they are any that judge here; else those of now.

    Read from the contract itself, before anything else of it: ``unsupported`` and ``evaluated`` are then given the
    same ones, and one that was altered, or bound with others, is told so by ``unsupported`` as before.
    """
    made = found.get("rules") if isinstance(found, Mapping) else None
    if isinstance(made, Mapping):
        domain = {name: version for name, version in made.items() if name not in KERNEL.versions}
        if any(domain == rules for rules, _ in _EVALUATORS):
            return domain
    return RULES


def unsupported(found: Any) -> str | None:
    """Why a contract recorded for an operation cannot be judged here; None if it can. Nothing of it is used before."""
    return check(found, CATALOG, made_with(found), admits=admitted)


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


Candidate = tuple[str, Mapping[str, Any], str]  # (key, the review as its report has it, the id of that report)
Attributed = Mapping[str, tuple[str, list[str]]]  # {key: (strength, what does not agree)}


def _before(call: Mapping[str, Any] | None, binding: Mapping[str, Any], requirement: str, candidates: Sequence[Candidate],
            located: tuple[Mapping[str, Any] | None, str | None], traces: list[Mapping[str, Any]]) -> Attributed:
    """The attribution of the contracts bound before ``ATTRIBUTION``: the table of ``_receipt``, one review after another."""
    return {key: _receipt(call, binding, artifact, report, located) for key, artifact, report in candidates}


def _value(value: Any) -> Any:
    """A value as a fact has it; one of no form a fact has is no input of these rules, which then conclude nothing."""
    if value is None or isinstance(value, (str, int)) and not isinstance(value, bool):
        return value
    raise RuleError(f"{type(value).__name__} is not a value of the attribution of a review")


def _attributed(call: Mapping[str, Any] | None, binding: Mapping[str, Any], requirement: str, candidates: Sequence[Candidate],
                located: tuple[Mapping[str, Any] | None, str | None], traces: list[Mapping[str, Any]]) -> Attributed:
    """The attribution by ``ATTRIBUTION``: what is known of the call and of each review, as facts, and the rules decide.

    All the reviews of one requirement in one run, each one by what is its own. One with no strength, or with more
    than one, is no answer (``RuleError``), and nothing of the evaluation is concluded.
    """
    if not candidates:
        return {}
    answer = (call or {}).get("answer")
    intent, said = (call or {}).get("intent") or {}, (answer or {}).get("publication") or {}
    found, where = located
    facts = [("bound", {"requirement": requirement, **{k: _value(binding["snapshot"].get(k)) for k in ("head", "base")}}),
             ("located", {"requirement": requirement, "node": _value((found or {}).get("node")), "problem": _value(where)})]
    if answer:  # without one, nothing links a review to the call
        conflict = answer.get("conflict") or ()
        facts += [("receipt", {"requirement": requirement, "kind": _value(said.get("kind")), "number": _value(said.get("number")),
                               "publisher": _value(answer.get("publisher")), "commit": _value(answer.get("commit")),
                               "conflict": [_value(c) for c in (conflict if isinstance(conflict, (list, tuple)) else [conflict])]}),
                  ("intent", {"requirement": requirement, **{k: _value(intent.get(k)) for k in ("publisher", "head", "base", "version", "report")}})]
    facts += [("review", {"requirement": requirement, "ref": key, "report": _value(report),
                          **{k: _value(artifact.get(k)) for k in ("kind", "number", "node", "commit", "version")}})
              for key, artifact, report in candidates]
    concluded = ATTRIBUTION.conclude(facts, ("candidate", "disagrees"))
    traces.append(concluded.trace)
    told: dict[str, tuple[str, list[str]]] = {}
    for key, _, _ in candidates:
        strengths = {f["strength"] for f in concluded["candidate"] if (f["requirement"], f["ref"]) == (requirement, key)}
        if len(strengths) != 1 or not strengths <= set(STRENGTHS):
            raise RuleError(f"attribution of {key}: {len(strengths)} answers")
        told[key] = (strengths.pop(), sorted(f["why"] for f in concluded["disagrees"] if (f["requirement"], f["ref"]) == (requirement, key)))
    return told


# {rules of this domain a contract was bound with: what judges its receipts}. Only the last one is given to new contracts.
_EVALUATORS: tuple[tuple[Mapping[str, int], Callable[..., Attributed]], ...] = (({}, _before), (RULES, _attributed))


def _evaluator(found: Any) -> Callable[..., Attributed]:
    rules = made_with(found)
    return next(judge for made, judge in _EVALUATORS if made == rules)


def reference(artifact: Mapping[str, Any]) -> str:
    """How a witness names a review: one of its versions, so that what one showed is never told of another."""
    return f"{REVIEW}:{artifact['number'] or artifact['node']}@{(artifact.get('version') or 'unknown')[:16]}"


def publications(leaf: Mapping[str, Any], binding: Mapping[str, Any], *, calls: Sequence[Mapping[str, Any]],
                 accepted: Iterable[Mapping[str, Any]], rejected: Iterable[Mapping[str, Any]], unread: Mapping[str, str],
                 gaps: Iterable[tuple[str, str | None]], now: Mapping[str, Any], observed: Sequence[Mapping[str, Any]],
                 started: float, attribute: Callable[..., Attributed] = _before,
                 traces: list[Mapping[str, Any]] | None = None) -> tuple[list[dict[str, Any]], bool, str | None]:
    """The reviews that may be the one asked for, as ``evaluate`` looks at them: (witnesses, nothing else could be there, why not).

    ``accepted`` and ``rejected`` are the reports as everybody reads them, ``observed`` every review that was read,
    whatever it says, ``unread`` and ``gaps`` what could not be, and ``now`` the revisions of the PR. ``calls`` are
    the ones this operation made. ``attribute`` is the judge of the receipt that the contract was bound with, and
    ``traces`` gets what its rules ran, if any did.
    """
    call = next((c for c in calls if (c["execution"], c["effect"]) == (binding["execution"], leaf["id"])), None)
    located, found, doubtful = locate(call, binding, observed, started), [], []
    current = {True: CURRENT, False: HISTORICAL, None: UNDETERMINED}[matches(binding["snapshot"], now)]
    candidates: list[tuple[Candidate, Mapping[str, Any], Mapping[str, Any], bool | None]] = []
    for report in accepted:
        if report["report_type"] != leaf["with"]["report"]:
            continue
        for artifact in report["artifacts"]:
            published = since(artifact, started)
            if artifact.get("kind") != REVIEW or published is False:
                continue  # of another channel or of another attempt: it is not what was asked for
            # Each one by its own evidence. The key is what it is, not where it came: the same review of the same report is one.
            key = json.dumps([report["report_id"], *(artifact.get(k) for k in ("kind", "number", "node", "commit", "version"))], default=str)
            candidates.append(((key, artifact, report["report_id"]), report, artifact, published))
    attributed = attribute(call, binding, leaf["id"], [c for c, _, _, _ in candidates], located, [] if traces is None else traces)
    for (key, _, _), report, artifact, published in candidates:
        content = report["content"]
        about = {"head": content.get("head_sha"), "base": (content.get("base") or {}).get("sha")}
        ref = reference(artifact)
        why = [w for w, wrong in (
            ("date_not_known", published is None), ("not_normatively_verified", report.get("unverified")),
            ("edited", artifact.get("edited") is True), ("edition_not_known", artifact.get("edited") is None),
            (artifact.get("inadmissible"), artifact.get("inadmissible"))) if wrong]
        strength, problems = attributed[key]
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

    attribute, traces = _evaluator(found), []
    return judge(found, CATALOG, lambda leaf: publications(leaf, found["binding"], **look, attribute=attribute, traces=traces), before,
                 refuted=refuted, rules=made_with(found), admits=admitted, traces=lambda: traces)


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
