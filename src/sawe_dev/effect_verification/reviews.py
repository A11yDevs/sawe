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

from sawe.effect_verification import CURRENT, HISTORICAL, STRENGTHS, UNDETERMINED, WITNESSES, ContractError, against, bind, requirements, witness
from sawe.effect_verification import RULES as KERNEL
from sawe.effect_verification import evaluate as judge
from sawe.effect_verification import unsupported as check
from sawe.rules import Module, RuleError, Rules
from sawe.snapshot import matches

from .. import DOMAIN
from ..operations import moment, since
from ..published import PENDING, REVIEW, SCOPES, SUBMITTED_REVIEW_STATES

# {effect: {version: {parameter: values it admits}}}. 1: one review of the PR has the report, about the snapshot of the contract.
# Each report is its own: one never stands for another (D5 of #42), and a package that knows fewer refuses the others.
CATALOG = {"report_published": {1: {"report": ("technical-review", "architectural-review", "architectural-reassessment")}}}
# The purposes that may have a contract, with what they have to ask for already to have this one.
CONTRACTS = {
    "technical_review": {"id": "dev.technical-review", "version": 1, "requires": {"all_of": [
        {"effect": "report_published", "version": 1, "attribution": "confirmed", "with": {"report": "technical-review"}}]}},
    "architectural_review": {"id": "dev.architectural-review", "version": 1, "requires": {"all_of": [
        {"effect": "report_published", "version": 1, "attribution": "confirmed", "with": {"report": "architectural-review"}}]}},
    "reassessment": {"id": "dev.reassessment", "version": 1, "requires": {"all_of": [
        {"effect": "report_published", "version": 1, "attribution": "confirmed", "with": {"report": "architectural-reassessment"}}]}},
}
# How surely the one call of an operation made a review: the table of ``_receipt``, as rules of this domain.
ATTRIBUTION = Rules(WITNESSES, Module("sawe_dev.attribution", 1, Path(__file__).parent / "rules" / "attribution.clp"))
# What each review shows of the three other dimensions, the table of ``_shown``, in the same run as its attribution.
JUDGMENT = Rules(*ATTRIBUTION.modules, Module("sawe_dev.realization", 1, Path(__file__).parent / "rules" / "realization.clp"))
# What a contract is bound with now, beside the rules of the kernel. Those bound before had less, or none of their own.
RULES: Mapping[str, int] = JUDGMENT.versions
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
    concluded = ATTRIBUTION.conclude(_facts(call, binding, requirement, candidates, located), ("candidate", "disagrees"))
    traces.append(concluded.trace)
    mine = _mine(concluded, requirement, ("candidate", "disagrees"))
    return {key: _strength(mine, key) for key, _, _ in candidates}


def _facts(call: Mapping[str, Any] | None, binding: Mapping[str, Any], requirement: str, candidates: Sequence[Candidate],
           located: tuple[Mapping[str, Any] | None, str | None]) -> list[tuple[str, Mapping[str, Any]]]:
    """What ``sawe_dev.attribution`` is told: the call, as it was reserved and answered, where it is, and each review."""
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
    return facts


def _strength(mine: Mapping[tuple[str, str], list[Mapping[str, Any]]], key: str) -> tuple[str, list[str]]:
    """(the one strength concluded of a review, what of it does not agree), or ``RuleError``."""
    return _one(mine, "candidate", "strength", key, STRENGTHS), _all(mine, "disagrees", "why", key, _text)


# What the rules of this domain may conclude, slot by slot. Each value is checked by its exact type before it is
# compared, ordered or put in a set: for Python 1 == True, and a text and a number have no order.
def _text(value: Any) -> bool:
    return type(value) is str and bool(value)


def _mine(concluded: Any, requirement: str, templates: Sequence[str]) -> dict[tuple[str, str], list[Mapping[str, Any]]]:
    """{(template, review): its facts}, of one requirement, read once; a fact of no review is no answer."""
    mine: dict[tuple[str, str], list[Mapping[str, Any]]] = {}
    for template in templates:
        for f in concluded[template]:
            if f["requirement"] == requirement:
                if type(f["ref"]) is not str:
                    raise RuleError(f"{template}.ref: {type(f['ref']).__name__} is no review")
                mine.setdefault((template, f["ref"]), []).append(f)
    return mine


def _checked(facts: Iterable[Mapping[str, Any]], template: str, slot: str, admits: Callable[[Any], bool]) -> list[Any]:
    said = [f[slot] for f in facts]
    for value in said:
        if not admits(value):
            raise RuleError(f"{template}.{slot}: {value!r} is not a value it has")
    return said


def _one(mine: Mapping[tuple[str, str], list[Mapping[str, Any]]], template: str, slot: str, key: str, admitted: Iterable[Any]) -> Any:
    """The one value concluded of a review, among the ``admitted``, compared by type and value; else ``RuleError``."""
    allowed = {(type(v), v) for v in admitted}
    said = {(type(v), v) for v in _checked(mine.get((template, key), ()), template, slot, lambda v: (type(v), v) in allowed)}
    if len(said) != 1:
        raise RuleError(f"{template}.{slot} of {key}: {len(said)} answers")
    return said.pop()[1]


def _all(mine: Mapping[tuple[str, str], list[Mapping[str, Any]]], template: str, slot: str, key: str,
         admits: Callable[[Any], bool], *, unsaid: bool = False) -> list[Any]:
    """Every value concluded of a review, each one checked, in order; ``unsaid``: nil is one, and is left out."""
    said = _checked(mine.get((template, key), ()), template, slot, lambda v: (unsaid and v is None) or admits(v))
    return sorted({v for v in said if v is not None})


Shown = Mapping[str, Any]  # {realization, reference, applicability, why, differs}: what one review shows, beside its attribution
Read = tuple[Candidate, Mapping[str, Any], bool | None]  # (candidate, the report it is of, published since the attempt started)


def _shown(binding: Mapping[str, Any], now: Mapping[str, Any], read: Sequence[Read]) -> dict[str, Shown]:
    """The three dimensions of the contracts bound before ``JUDGMENT``: one review after another, as this table has them."""
    current = {True: CURRENT, False: HISTORICAL, None: UNDETERMINED}[matches(binding["snapshot"], now)]
    shown = {}
    for (key, artifact, _), report, published in read:
        about = _about(report)
        why = [w for w, wrong in (
            ("date_not_known", published is None), ("not_normatively_verified", report.get("unverified")),
            ("edited", artifact.get("edited") is True), ("edition_not_known", artifact.get("edited") is None),
            (artifact.get("inadmissible"), artifact.get("inadmissible"))) if wrong]
        shown[key] = {"realization": None if why else True, "reference": matches(binding["snapshot"], about), "applicability": current,
                      "why": why, "differs": [k for k, v in about.items() if v and v != binding["snapshot"][k]]}
    return shown


def _about(report: Mapping[str, Any]) -> dict[str, Any]:
    content = report["content"]
    return {"head": content.get("head_sha"), "base": (content.get("base") or {}).get("sha")}


def _flag(value: Any) -> bool | None:
    """A yes, a no or not known, as a fact has it; anything else is no input of these rules."""
    if value is None or type(value) is bool:
        return value
    raise RuleError(f"{type(value).__name__} is not a yes or a no of a review")


def _judged(call: Mapping[str, Any] | None, binding: Mapping[str, Any], requirement: str, read: Sequence[Read],
            located: tuple[Mapping[str, Any] | None, str | None], traces: list[Mapping[str, Any]],
            now: Mapping[str, Any]) -> dict[str, tuple[str, list[str], Shown]]:
    """Attribution and the three dimensions by ``JUDGMENT``, all the reviews of one requirement in one run.

    What was read of each review is told as it is, unknown as unknown, and the rules decide. A dimension of a review with
    no answer, or with more than one, is no answer (``RuleError``), and nothing of the evaluation is concluded.
    """
    if not read:
        return {}
    candidates = [candidate for candidate, _, _ in read]
    facts = _facts(call, binding, requirement, candidates, located)
    facts.append(("revisions", {"requirement": requirement, **{k: _value(now.get(k) or None) for k in ("head", "base")}}))
    for (key, artifact, _), report, published in read:
        facts.append(("published", {"requirement": requirement, "ref": key, "since": _flag(published),
                                    "verified": not report.get("unverified"), "edited": _flag(artifact.get("edited")),
                                    "inadmissible": _value(artifact.get("inadmissible") or None),
                                    **{k: _value(v or None) for k, v in _about(report).items()}}))
    concluded = JUDGMENT.conclude(facts, _CONCLUDED)
    traces.append(concluded.trace)
    mine = _mine(concluded, requirement, _CONCLUDED)
    return {key: _decoded(mine, key) for key, _, _ in candidates}


_CONCLUDED = ("candidate", "disagrees", "realization", "condition", "about", "differs", "applies")


def _decoded(mine: Mapping[tuple[str, str], list[Mapping[str, Any]]], key: str) -> tuple[str, list[str], Shown]:
    """What ``JUDGMENT`` concluded of one review (``_mine``), as a witness takes it; anything else of it is ``RuleError``.

    Pure: it reads the conclusions and nothing else, and checks each value it takes before it compares or orders it.
    """
    return (*_strength(mine, key), {
        "realization": _one(mine, "realization", "value", key, (True, None)),
        "reference": _one(mine, "about", "value", key, (True, False, None)),
        "applicability": _one(mine, "applies", "to", key, (CURRENT, HISTORICAL, UNDETERMINED)),
        "why": _all(mine, "condition", "why", key, _text, unsaid=True),
        "differs": _all(mine, "differs", "what", key, lambda v: type(v) is str and v in ("head", "base"))})


Judge = Callable[..., Mapping[str, tuple[str, list[str], Shown]]]


def _apart(attribute: Callable[..., Attributed]) -> Judge:
    """The judge of the contracts bound before ``JUDGMENT``: ``attribute``, then the table of ``_shown``."""
    def judge(call, binding, requirement, read, located, traces, now):
        attributed = attribute(call, binding, requirement, [c for c, _, _ in read], located, traces)
        shown = _shown(binding, now, read)
        return {key: (*attributed[key], shown[key]) for (key, _, _), _, _ in read}
    return judge


# {rules of this domain a contract was bound with: what judges what it shows}. Only the last one is given to new contracts.
_EVALUATORS: tuple[tuple[Mapping[str, int], Judge], ...] = (
    ({}, _apart(_before)), (ATTRIBUTION.versions, _apart(_attributed)), (JUDGMENT.versions, _judged))


def _evaluator(found: Any) -> Judge:
    rules = made_with(found)
    return next(judge for made, judge in _EVALUATORS if made == rules)


def reference(artifact: Mapping[str, Any]) -> str:
    """How a witness names a review: one of its versions, so that what one showed is never told of another."""
    return f"{REVIEW}:{artifact['number'] or artifact['node']}@{(artifact.get('version') or 'unknown')[:16]}"


def publications(leaf: Mapping[str, Any], binding: Mapping[str, Any], *, calls: Sequence[Mapping[str, Any]],
                 accepted: Iterable[Mapping[str, Any]], rejected: Iterable[Mapping[str, Any]], unread: Mapping[str, str],
                 gaps: Iterable[tuple[str, str | None]], now: Mapping[str, Any], observed: Sequence[Mapping[str, Any]],
                 started: float, attribute: Callable[..., Attributed] = _before, judge: Judge | None = None,
                 traces: list[Mapping[str, Any]] | None = None) -> tuple[list[dict[str, Any]], bool, str | None]:
    """The reviews that may be the one asked for, as ``evaluate`` looks at them: (witnesses, nothing else could be there, why not).

    ``accepted`` and ``rejected`` are the reports as everybody reads them, ``observed`` every review that was read,
    whatever it says, ``unread`` and ``gaps`` what could not be, and ``now`` the revisions of the PR. ``calls`` are
    the ones this operation made. ``judge`` is what the contract was bound with to judge each review; without it,
    ``attribute`` judges the receipt and the table of ``_shown`` the rest. ``traces`` gets what its rules ran, if any did.
    """
    call = next((c for c in calls if (c["execution"], c["effect"]) == (binding["execution"], leaf["id"])), None)
    located, found, doubtful = locate(call, binding, observed, started), [], []
    read: list[Read] = []
    for report in accepted:
        if report["report_type"] != leaf["with"]["report"]:
            continue
        for artifact in report["artifacts"]:
            published = since(artifact, started)
            if artifact.get("kind") != REVIEW or published is False:
                continue  # of another channel or of another attempt: it is not what was asked for
            # Each one by its own evidence. The key is what it is, not where it came: the same review of the same report is one.
            key = json.dumps([report["report_id"], *(artifact.get(k) for k in ("kind", "number", "node", "commit", "version"))], default=str)
            read.append(((key, artifact, report["report_id"]), report, published))
    judged = (judge or _apart(attribute))(call, binding, leaf["id"], read, located, [] if traces is None else traces, now)
    for (key, artifact, _), report, _ in read:
        strength, problems, shown = judged[key]
        ref = reference(artifact)
        found.append(witness(
            ref, realization=shown["realization"], reference=shown["reference"], attribution=strength,
            applicability=shown["applicability"], why=[*shown["why"], *problems], basis=() if shown["why"] else [ref],
            differs=shown["differs"],
            evidence={"kind": "review", "origin": "github", "modality": "observed", "target": binding["target"],
                      "number": artifact["number"], "node": artifact["node"], "url": artifact.get("url"),
                      "version": artifact["version"], "commit": artifact.get("commit"), "submitted_at": artifact.get("snapshot"),
                      "report": report["report_id"], "snapshot": _about(report), "call": call["call_id"] if strength != "consistent" else None}))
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

    shows, traces = _evaluator(found), []
    return judge(found, CATALOG, lambda leaf: publications(leaf, found["binding"], **look, judge=shows, traces=traces), before,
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
