"""Versioned contracts of expected effects: what they say, and how each effect is judged.

A contract is data: ``all_of`` and ``any_of`` over effects that a domain registered, each
with its own version and parameters. It is bound once, to one operation, and keeps the
whole definition it was bound with: nothing that changes later redefines it. Its digest
tells one contract from another. It authorizes nothing and authenticates no evidence.

Each effect is answered from witnesses, and each witness on its own: what one of them
lacks is never taken from another. The answers have three values, and ``None`` is
unknown: it becomes ``False`` only where the domain looked at everything there was to see.
"""
from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence

from .rules import Conclusions, Fact, Module, RuleError, Rules

# Version of the form of a contract and of the rules below. Another one is not guessed.
SCHEMA = 1
DEPTH, LEAVES = 4, 16
OPERATORS = ("all_of", "any_of")
# How surely a witness comes from the operation, from the weakest. ``none`` is that no link is known.
STRENGTHS = ("none", "consistent", "associated", "confirmed")
CURRENT, HISTORICAL, NOT_APPLICABLE, UNDETERMINED = "current", "historical", "not_applicable", "unknown"
# What a binding cannot leave out. Anything else that is not known is said to be ``None``.
_BOUND = ("domain", "work_unit", "target", "snapshot")

# How witnesses are judged and put together. Another meaning of these rules is another version of them.
RULES = Rules(Module("sawe.contracts", 1, Path(__file__).with_name("contracts.clp")))
# The words for what each witness shows, for the domain to load before its own rules.
WITNESSES = Module("sawe.witnesses", 1, Path(__file__).with_name("witnesses.clp"))
# What a contract that does not say its rules was made with. It is history: it does not follow the line above.
BASELINE = {"sawe.contracts": 1}
_CONCLUSIONS = ("satisfied", "best", "counts", "rated", "realized", "applies", "disputed", "stands", "absent", "reason", "sees-less",
                "value", "because")

# {effect: {version: {parameter: values it admits}}}
Catalog = Mapping[str, Mapping[int, Mapping[str, Sequence[str]]]]


class ContractError(ValueError):
    """The contract is wrong. It says nothing of any effect."""


def _version(value: Any) -> bool:
    return type(value) is int and value > 0


def _expression(node: Any, catalog: Catalog, path: tuple[int, ...]) -> dict[str, Any]:
    """The canonical form of one node: every default written, every effect with its identity."""
    if len(path) >= DEPTH:
        raise ContractError(f"expression deeper than {DEPTH} levels")
    if not isinstance(node, Mapping):
        raise ContractError("a requirement is an object")
    operators = set(node) & set(OPERATORS)
    if operators:
        if len(node) != 1:
            raise ContractError(f"one operator per node: {', '.join(sorted(map(str, node)))}")
        operator, = operators
        children = node[operator]
        if not isinstance(children, (list, tuple)) or not children:
            raise ContractError(f"{operator} needs requirements")
        return {operator: [_expression(child, catalog, (*path, n)) for n, child in enumerate(children)]}
    if not path:
        raise ContractError(f"the expression starts with {' or '.join(OPERATORS)}")
    if set(node) - {"effect", "version", "attribution", "with"}:
        raise ContractError(f"unknown terms: {', '.join(sorted(map(str, set(node) - {'effect', 'version', 'attribution', 'with'})))}")
    name, version, strength = node.get("effect"), node.get("version"), node.get("attribution", STRENGTHS[-1])
    if not isinstance(name, str) or name not in catalog:
        raise ContractError(f"unknown effect {name}")
    if not _version(version) or version not in catalog[name]:
        raise ContractError(f"unknown version {version} of {name}")
    if strength not in STRENGTHS:
        raise ContractError(f"{name}: unknown attribution {strength}")
    given, admitted = node.get("with", {}), catalog[name][version]
    if not isinstance(given, Mapping) or set(given) != set(admitted):
        raise ContractError(f"{name} needs exactly: {', '.join(sorted(admitted)) or 'no parameters'}")
    for parameter, value in given.items():
        if not isinstance(value, str) or value not in admitted[parameter]:
            raise ContractError(f"{name}: {parameter} cannot be {value}")
    return {"id": f"{name}@{'.'.join(map(str, path))}", "effect": name, "version": version,
            "attribution": strength, "with": dict(given)}


def requirements(expression: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The effects of an expression, in its order."""
    for operator in OPERATORS:
        if operator in expression:
            return [leaf for child in expression[operator] for leaf in requirements(child)]
    return [dict(expression)]


def digest(contract: Mapping[str, Any]) -> str:
    """SHA-256 of everything but the digest, as JSON with sorted keys, no spaces, in UTF-8."""
    return sha256(json.dumps({k: v for k, v in contract.items() if k != "digest"}, sort_keys=True, ensure_ascii=False,
                             allow_nan=False, separators=(",", ":")).encode()).hexdigest()


def label(contract: Mapping[str, Any]) -> str:
    return f"{contract['id']}@{contract['version']}"


def semantics(expectation: Mapping[str, Any]) -> str:
    """Which rules an operation is judged by: those of its contract, or the ones there were before any."""
    if "contract" not in expectation:
        return "legacy"
    contract = expectation["contract"]
    return label(contract) if isinstance(contract, Mapping) and contract.keys() >= {"id", "version"} else "unreadable"


def bind(definition: Mapping[str, Any], catalog: Catalog, binding: Mapping[str, Any], *,
         rules: Mapping[str, int] | None = None) -> dict[str, Any]:
    """The contract of one operation, complete and closed, or ``ContractError``.

    ``rules``: the versions of those the domain judges it with, which are fixed with it, as are the ones of here.
    A domain always says them, even if it has none (``{}``): a contract that does not is taken for an old one.
    It only speaks for its own: those of the kernel are the ones that are installed.
    """
    if not isinstance(definition, Mapping) or set(definition) != {"id", "version", "requires"}:
        raise ContractError("a contract has an id, a version and what it requires")
    if not isinstance(definition["id"], str) or not definition["id"] or not _version(definition["version"]):
        raise ContractError("a contract needs an id and a positive version")
    if lacking := [name for name in _BOUND if not binding.get(name)]:
        raise ContractError(f"contract not bound to: {', '.join(lacking)}")
    if taken := _taken(rules):
        raise ContractError(f"rules of the kernel, which a domain cannot give a version: {', '.join(taken)}")
    expression = _expression(definition["requires"], catalog, ())
    if len(requirements(expression)) > LEAVES:
        raise ContractError(f"more than {LEAVES} effects")
    try:
        contract = json.loads(json.dumps({"schema": SCHEMA, "id": definition["id"], "version": definition["version"],
                                          "requires": expression, "binding": dict(binding),
                                          **({"rules": {**RULES.versions, **rules}} if rules is not None else {})}, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise ContractError(f"contract is not plain data: {exc}") from exc
    return {**contract, "digest": digest(contract)}


def _taken(rules: Mapping[str, int] | None) -> list[str]:
    """Names of rules of the kernel that a domain uses for something else than what the kernel has by that name."""
    return sorted(name for name, version in (rules or {}).items() if name in RULES.versions
                  or name == WITNESSES.name and version != WITNESSES.version)


def unsupported(contract: Any, catalog: Catalog, rules: Mapping[str, int] | None = None,
                baseline: Mapping[str, int] | None = None, *,
                admits: Callable[[Mapping[str, Any]], str | None] | None = None) -> str | None:
    """Why this contract cannot be judged by what is installed; None if it can.

    ``rules``: those the domain has now. ``baseline``: those it had when contracts did not say
    them, which only the domain knows; without it, such a contract is of no domain with rules.
    ``admits``: why the domain cannot judge a binding that is whole here; it is asked last.
    """
    if not isinstance(contract, Mapping) or contract.get("schema") != SCHEMA:
        return "contract_form_not_supported"
    try:
        altered = contract.get("digest") != digest(contract)
    except (TypeError, ValueError, RecursionError):  # nothing that was bound is like that: it has no digest
        altered = True
    if altered:
        return "contract_altered"
    binding = contract.get("binding")
    if not isinstance(binding, Mapping) or any(not binding.get(name) for name in _BOUND):
        return "contract_not_bound"
    try:
        known = _expression(_plain(contract["requires"]), catalog, ())
    except (ContractError, KeyError, TypeError, AttributeError):
        return "effect_not_supported"
    if known != contract["requires"]:
        return "effect_not_supported"
    if _taken(rules) or set(baseline or {}) & set(RULES.versions):
        return "rules_not_supported"
    if "rules" in contract:
        made_with = contract["rules"]
    elif rules is None or baseline is not None:
        made_with = {**BASELINE, **(baseline or {})}
    else:
        return "rules_not_supported"
    # Each one by its name and a version in the form a version has: ``True`` or ``1.0`` are equal to 1, and are none.
    if not isinstance(made_with, Mapping) or not all(isinstance(name, str) and _version(version) for name, version in made_with.items()):
        return "rules_not_supported"
    if made_with != {**RULES.versions, **(rules or {})}:
        return "rules_not_supported"
    return admits(contract) if admits else None


def _plain(node: Mapping[str, Any]) -> dict[str, Any]:
    for operator in OPERATORS:
        if operator in node:
            return {operator: [_plain(child) for child in node[operator]]}
    return {k: v for k, v in node.items() if k != "id"}


Contested = Callable[[Mapping[str, Any]], Iterable[str]]
Refuted = Callable[[Mapping[str, Any], Mapping[str, Any], Mapping[str, Any], Mapping[str, Any] | None], Iterable[Mapping[str, Any]]]


def witness(ref: str, *, realization: bool | None, reference: bool | None, attribution: str, applicability: str,
            why: Iterable[str] = (), evidence: Mapping[str, Any] | None = None, elsewhere: str | None = None,
            conflict: Iterable[str] = (), differs: Iterable[str] = (), basis: Iterable[str] = (),
            against: Iterable[Mapping[str, Any]] = ()) -> dict[str, Any]:
    """One observation that may show an effect.

    ``realization``: what it shows happened, as the effect defines it. ``reference``: it is
    about the state the contract asks for; ``differs`` names what is not the same, if it is
    known. ``applicability``: that state next to the one of now, which never takes back what
    was shown, nor makes up for another reference. ``elsewhere``: the operation proven to
    have made it, when it is another. ``conflict``: what contradicts it and nobody resolved.
    ``basis``: what was in sight when it was judged, in the words of the domain, if it rests on
    more than itself. ``against``: what says that a premise of it does not hold.
    """
    if attribution not in STRENGTHS:
        raise ValueError(f"unknown attribution {attribution}")
    return {"ref": ref, "realization": realization, "reference": reference, "attribution": attribution,
            "applicability": applicability, "why": sorted(set(why)), "evidence": dict(evidence or {}),
            "elsewhere": elsewhere, "conflict": sorted(set(conflict)), "differs": sorted(set(differs)),
            "basis": sorted(set(basis)), "against": list(against)}


SHOWN = ("candidate", "condition", "about", "differs", "applies", "contender", "objection", "looked", "realization")


def witnesses(concluded: Conclusions, requirement: str, evidence: Callable[[str, str], Mapping[str, Any]],
              basis: Callable[[str], Iterable[str]] = lambda ref: ()) -> tuple[list[dict[str, Any]], bool, str | None]:
    """What the rules of a domain concluded of one effect, as ``evaluate`` asks for it.

    ``evidence`` is the record of a candidate, given its reference and how surely it comes from the operation.
    """
    def of(template: str, ref: str | None = None) -> list[Mapping[str, Any]]:
        return [f for f in concluded[template] if f["requirement"] == requirement and (ref is None or f["ref"] == ref)]

    def only(template: str, name: str, ref: str, unsaid: Any) -> Any:
        said = {f[name] for f in of(template, ref)}
        if len(said) > 1:
            raise RuleError(f"{template} of {ref}: more than one answer")
        return next(iter(said), unsaid)

    found = []
    for ref in dict.fromkeys(f["ref"] for f in of("candidate")):
        strength, others = only("candidate", "strength", ref, STRENGTHS[0]), of("contender", ref)
        found.append(witness(
            ref, realization=only("realization", "value", ref, None), reference=only("about", "value", ref, None), attribution=strength,
            applicability=only("applies", "to", ref, UNDETERMINED), why=(f["why"] for f in of("condition", ref) if f["why"] is not None),
            differs=(f["what"] for f in of("differs", ref)), evidence=evidence(ref, strength), basis=basis(ref),
            elsewhere=min((f["by"] for f in others if not f["claimed"]), default=None), conflict=(f["by"] for f in others if f["claimed"]),
            against=_merged(f for f in of("objection", ref) if f["when"] == "now")))
    looks = of("looked")
    return found, bool(looks) and all(f["complete"] for f in looks), min((f["reason"] for f in looks), default=None)


_TOLD = ("realization", "reference", "attribution", "applicability", "elsewhere", "conflict", "differs", "against")


def against(why: str, by: Iterable[str], *, conclusive: bool, of: Mapping[str, Iterable[str]] | None = None) -> dict[str, Any]:
    """Evidence ``by`` which a premise of a witness does not hold, or may not if it is not ``conclusive``.

    ``of``: in a witness made of several, which of them it touches, {reference: what of it}.
    """
    return {"why": why, "conclusive": conclusive, "by": sorted(set(by)),
            **({"of": {ref: sorted(set(what)) for ref, what in sorted(of.items())}} if of else {})}


def _facts(expression: Mapping[str, Any], looks: Sequence[tuple[Mapping[str, Any], Sequence[Mapping[str, Any]], bool, str | None]],
           before: Sequence[tuple[str, Mapping[str, Any], Mapping[str, Any], Sequence[Mapping[str, Any]]]],
           objections: list[Mapping[str, Any]]) -> Iterator[Fact]:
    """What is asked, what each look found and what was told ``before``, as ``contracts.clp`` takes it.

    ``objections`` gets what is against each witness, in the order of the ids that stand for it.
    """
    yield from (("strength", {"is": n, "name": name}) for n, name in enumerate(STRENGTHS))
    nodes: list[tuple[int, int, Mapping[str, Any]]] = [(-1, 0, expression)]
    for n, (parent, place, node) in enumerate(nodes):  # it grows with the parts of each one
        operator = next((o for o in OPERATORS if o in node), "leaf")
        nodes += [(n, at, child) for at, child in enumerate(node.get(operator, ()))]
        yield "node", {"id": n, "operator": operator, "parent": parent, "place": place, "requirement": node.get("id")}

    def told(when: str, leaf: str, w: Mapping[str, Any], found: Iterable[Mapping[str, Any]] = ()) -> Iterator[Fact]:
        key = {"requirement": leaf, "ref": w["ref"]}
        yield "witness", {**key, "when": when, **{k: w[k] for k in ("realization", "reference", "applicability", "elsewhere")},
                          "differs": "+".join(w["differs"]), "strength": STRENGTHS.index(w["attribution"]), "proven": w.get("proven", False)}
        yield from (("why", {**key, "text": text}) for text in w["why"])
        yield from (("conflict", {**key, "when": when, "by": by}) for by in w["conflict"])
        yield from (("basis", {**key, "when": when, "of": of}) for of in w["basis"])
        for source, item in (*((when, a) for a in w["against"]), *(("found", a) for a in found)):
            yield "objection", {**key, "id": len(objections), "when": source, **{k: item[k] for k in ("why", "conclusive", "by")}}
            objections.append(item)

    for leaf, witnesses, complete, reason in looks:
        yield "requirement", {"id": leaf["id"], "asks": STRENGTHS.index(leaf["attribution"]), "complete": complete, "reason": reason}
        for seen in witnesses:
            yield from told("now", leaf["id"], seen)
    for name, past, found in before:
        yield from told("before", name, past, found)


def _told(leaf: Mapping[str, Any], complete: bool, now: Mapping[str, Mapping[str, Any]], past: Mapping[str, Mapping[str, Any]],
          objections: Sequence[Mapping[str, Any]], concluded: Conclusions) -> dict[str, Any]:
    """The answer about one effect, as it is recorded: the conclusions of the rules, put in order."""
    def of(template: str, view: str = "all", **slots: Any) -> list[Mapping[str, Any]]:
        return [f for f in concluded[template] if f["requirement"] == leaf["id"] and f.get("view", view) == view
                and all(f[k] == v for k, v in slots.items())]

    def why(view: str, ref: str) -> list[str]:
        return [r["text"] for r in sorted(of("reason", view, ref=ref), key=lambda r: (r["turn"], r["text"]))]

    def answer(view: str) -> tuple[bool | None, list[str], list[str]]:
        best = [f["ref"] for f in of("best", view)]
        return of("satisfied", view)[0]["value"], [*(why(view, best[0]) if best else ()), *why(view, "")], best

    satisfaction, reasons, best = answer("all")
    witnesses = []
    for counted in of("counts"):
        ref = counted["ref"]
        shown = (now if counted["from"] == "now" else past)[ref]
        value, stands = of("rated", ref=ref)[0]["value"], [objections[n] for n in sorted(
            f["objection"] for f in of("stands", ref=ref))]
        fields = {**shown, "realization": of("realized", ref=ref)[0]["value"], "applicability": of("applies", ref=ref)[0]["to"],
                  "conflict": sorted(f["by"] for f in of("disputed", ref=ref)),
                  "against": _merged(stands) if counted["weighed"] else stands}
        basis = {*(past[ref]["basis"] if counted["proven"] else shown["basis"]),
                 *(shown["basis"] if of("rated", "now", ref=ref, value=True) and not fields["conflict"] else ())}
        witnesses.append((fields, {"ref": ref, "satisfaction": value, **{
            k: fields[k] for k in _TOLD if fields[k] not in (None, []) or k in ("realization", "reference")},
            **({"basis": sorted(basis)} if basis and (value or counted["proven"]) else {}),
            # What it once showed is told also when it counts no more.
            **({} if value else {**({"proven": True} if counted["proven"] else {}), "reasons": why("all", ref)})}))
    witnesses.sort(key=lambda w: w[1]["ref"])
    shown = next((fields for fields, _ in witnesses if fields["ref"] in best), {
        "realization": False if complete else None, "reference": None, "attribution": STRENGTHS[0],
        "applicability": NOT_APPLICABLE if complete else UNDETERMINED, "against": []})
    less = answer("now") if of("sees-less") else None
    return {"id": leaf["id"], "effect": leaf["effect"], "version": leaf["version"], "absent": bool(of("absent")),
            "satisfaction": satisfaction, **{k: shown[k] for k in ("realization", "reference", "attribution", "applicability")},
            "reasons": reasons, **({"against": shown["against"]} if shown["against"] else {}), "evidence": best,
            "witnesses": [told for _, told in witnesses],
            **({"later": dict(zip(("satisfaction", "reasons", "evidence"), less))} if less else {})}


def _merged(several: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """What says the same against one witness, once, with all that says it."""
    found: dict[tuple[str, bool], tuple[set[str], dict[str, set[str]]]] = {}
    for item in several:
        by, of = found.setdefault((item["why"], item["conclusive"]), (set(), {}))
        by.update(item["by"])
        for ref, what in item.get("of", {}).items():
            of.setdefault(ref, set()).update(what)
    return [against(why, by, conclusive=conclusive, of=of) for (why, conclusive), (by, of) in sorted(found.items(), key=lambda f: f[0])]


def evaluate(contract: Mapping[str, Any], catalog: Catalog,
             look: Callable[[Mapping[str, Any]], tuple[Sequence[Mapping[str, Any]], bool, str | None]],
             before: Mapping[str, Any] | None = None, *,
             contested: Contested = lambda record: (),
             refuted: Refuted = lambda leaf, told, record, now: (),
             rules: Mapping[str, int] | None = None, baseline: Mapping[str, int] | None = None,
             traces: Callable[[], Iterable[Mapping[str, Any]]] = tuple,
             admits: Callable[[Mapping[str, Any]], str | None] | None = None) -> dict[str, Any]:
    """What is known of each effect of a bound contract, and of all it requires.

    ``look`` answers one requirement: (witnesses, whether nothing else could be there,
    why not). ``before`` is the last evaluation of the same contract. ``contested`` says
    which other operations have proof of a piece of evidence that was recorded before, given
    with its ``ref``; ``refuted``, what is ``against`` a witness that was told before, given
    the witness of now, if there is one. ``rules`` and ``baseline`` are those of ``unsupported``, and
    ``traces`` what the domain ran of them, and ``admits`` as ``unsupported`` has it. If any rule fails, nothing is concluded of any effect.
    """
    contract = contract if isinstance(contract, Mapping) else {}
    last = (before or {}).get("last") or before or {}
    same = last if last.get("digest") == contract.get("digest") and not last.get("unsupported") else {}
    problem, detail = unsupported(contract, catalog, rules, baseline, admits=admits), None
    if problem is None:
        try:
            return _evaluated(contract, look, same, contested, refuted, traces)
        except RuleError as exc:
            problem, detail = "rules_failed", str(exc)
    # No other semantics stands in for it, and what was known before is only kept.
    return {"schema": SCHEMA, "contract": None, "digest": contract.get("digest"), "unsupported": problem,
            **({"detail": detail} if detail else {}),
            "satisfaction": None, "satisfied_by": [], "impeded_by": [], "requirements": [], "evidence": {},
            **({"last": same} if same else {})}


def _evaluated(contract: Mapping[str, Any], look: Callable, same: Mapping[str, Any], contested: Contested, refuted: Refuted,
               traces: Callable[[], Iterable[Mapping[str, Any]]]) -> dict[str, Any]:
    records, looks = dict(same.get("evidence") or {}), []
    for leaf in requirements(contract["requires"]):
        looks.append((leaf, *look(leaf)))
        records.update({w["ref"]: w["evidence"] for w in looks[-1][1] if w["evidence"]})
    earlier, before = {leaf["id"]: leaf for leaf in same.get("requirements", ())}, []
    for leaf, witnesses, _, _ in looks:
        now = {w["ref"]: w for w in witnesses}
        for told in (earlier.get(leaf["id"]) or {}).get("witnesses", ()):
            record = records.get(told["ref"]) or {}
            past = witness(told["ref"], evidence=record, conflict={*told.get("conflict", ()), *contested({**record, "ref": told["ref"]})},
                           **{k: told.get(k) for k in ("realization", "reference", "attribution")}, applicability=HISTORICAL,
                           basis=told.get("basis", ()), elsewhere=told.get("elsewhere"), against=told.get("against", ()))
            before.append((leaf["id"], {**past, "proven": told.get("proven", False)}, refuted(leaf, told, record, now.get(told["ref"]))))
    objections: list[Mapping[str, Any]] = []
    concluded = RULES.conclude(list(_facts(contract["requires"], looks, before, objections)), _CONCLUSIONS)
    found = [_told(leaf, complete, {w["ref"]: w for w in witnesses}, {w["ref"]: w for name, w, _ in before if name == leaf["id"]},
                   objections, concluded) for leaf, witnesses, complete, _ in looks]
    because = {value: {f["requirement"] for f in concluded["because"] if f["value"] is value} for value in (True, False)}
    used = {ref for leaf in found for ref in (*leaf["evidence"], *(w["ref"] for w in leaf["witnesses"]),
                                              *(leaf.get("later") or {}).get("evidence", ()))}
    conflicts = {leaf["id"]: sorted({o for w in leaf["witnesses"] for o in w.get("conflict", ())}) for leaf in found
                 if any(w.get("conflict") for w in leaf["witnesses"])}
    root, = (f["is"] for f in concluded["value"] if f["node"] == 0)
    return {"schema": SCHEMA, "contract": label(contract), "digest": contract["digest"], "satisfaction": root,
            "satisfied_by": [leaf["id"] for leaf in found if leaf["id"] in because[True]],
            "impeded_by": [leaf["id"] for leaf in found if leaf["id"] in because[False]],
            **({"conflicts": conflicts} if conflicts else {}), "requirements": found,
            "evidence": {ref: records[ref] for ref in sorted(used) if ref in records},
            # How it was arrived at: which rules ran, on which facts, and whether each look could have missed anything.
            "derivation": {"runs": [*traces(), concluded.trace], "complete": {leaf["id"]: complete for leaf, _, complete, _ in looks}}}


def brief(evaluation: Mapping[str, Any], name: Callable[[str, Mapping[str, Any]], str] = lambda ref, record: ref) -> dict[str, Any]:
    """What an evaluation comes to: why it is not proven, effect by effect, with what was looked at.

    ``name`` is how the domain calls a piece of evidence, given its reference and its record.
    """
    if evaluation.get("unsupported"):
        return {"contract": None, "not_judged": evaluation["unsupported"]}
    leaves = {leaf["id"]: leaf for leaf in evaluation["requirements"]}
    return {"contract": evaluation["contract"],
            **({"satisfied_by": evaluation["satisfied_by"]} if evaluation["satisfied_by"] else {}),
            **({"impeded_by": {i: {"satisfaction": leaves[i]["satisfaction"], "reasons": leaves[i]["reasons"],
                                   **({"realization": True, "applicability": leaves[i]["applicability"]}
                                      if leaves[i]["realization"] else {}),
                                   **({"against": {a["why"]: a["by"] for a in leaves[i]["against"]}}
                                      if leaves[i].get("against") else {}),
                                   **({"affects": affected} if (affected := {
                                       name(ref, evaluation["evidence"].get(ref) or {}): what
                                       for a in leaves[i].get("against", ()) for ref, what in a.get("of", {}).items()}) else {}),
                                   **({"evidence": [name(ref, evaluation["evidence"].get(ref) or {})
                                                    for ref in leaves[i]["evidence"]]} if leaves[i]["evidence"] else {})}
                               for i in evaluation["impeded_by"]}} if evaluation["impeded_by"] else {}),
            **({"conflicts": evaluation["conflicts"]} if evaluation.get("conflicts") else {})}
