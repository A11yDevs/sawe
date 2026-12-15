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
from typing import Any, Callable, Iterable, Mapping, Sequence

# Version of the form of a contract and of the rules below. Another one is not guessed.
SCHEMA = 1
DEPTH, LEAVES = 4, 16
OPERATORS = ("all_of", "any_of")
# How surely a witness comes from the operation, from the weakest. ``none`` is that no link is known.
STRENGTHS = ("none", "consistent", "associated", "confirmed")
CURRENT, HISTORICAL, NOT_APPLICABLE, UNDETERMINED = "current", "historical", "not_applicable", "unknown"
# What a binding cannot leave out. Anything else that is not known is said to be ``None``.
_BOUND = ("domain", "work_unit", "target", "snapshot")

# {effect: {version: {parameter: values it admits}}}
Catalog = Mapping[str, Mapping[int, Mapping[str, Sequence[str]]]]


class ContractError(ValueError):
    """The contract is wrong. It says nothing of any effect."""


def all_of(values: Iterable[bool | None]) -> bool | None:
    values = list(values)
    return False if False in values else None if None in values else True


def any_of(values: Iterable[bool | None]) -> bool | None:
    values = list(values)
    return True if True in values else None if None in values else False


_VALUE = {"all_of": all_of, "any_of": any_of}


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


def bind(definition: Mapping[str, Any], catalog: Catalog, binding: Mapping[str, Any]) -> dict[str, Any]:
    """The contract of one operation, complete and closed, or ``ContractError``."""
    if not isinstance(definition, Mapping) or set(definition) != {"id", "version", "requires"}:
        raise ContractError("a contract has an id, a version and what it requires")
    if not isinstance(definition["id"], str) or not definition["id"] or not _version(definition["version"]):
        raise ContractError("a contract needs an id and a positive version")
    if lacking := [name for name in _BOUND if not binding.get(name)]:
        raise ContractError(f"contract not bound to: {', '.join(lacking)}")
    expression = _expression(definition["requires"], catalog, ())
    if len(requirements(expression)) > LEAVES:
        raise ContractError(f"more than {LEAVES} effects")
    try:
        contract = json.loads(json.dumps({"schema": SCHEMA, "id": definition["id"], "version": definition["version"],
                                          "requires": expression, "binding": dict(binding)}, allow_nan=False))
    except (TypeError, ValueError) as exc:
        raise ContractError(f"contract is not plain data: {exc}") from exc
    return {**contract, "digest": digest(contract)}


def unsupported(contract: Any, catalog: Catalog) -> str | None:
    """Why this contract cannot be judged by what is installed; None if it can."""
    if not isinstance(contract, Mapping) or contract.get("schema") != SCHEMA:
        return "contract_form_not_supported"
    if contract.get("digest") != digest(contract):
        return "contract_altered"
    try:
        known = _expression(_plain(contract["requires"]), catalog, ())
    except (ContractError, KeyError, TypeError):
        return "effect_not_supported"
    return None if known == contract["requires"] else "effect_not_supported"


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


def _satisfied(seen: Mapping[str, Any], required: str) -> bool | None:
    linked = (False if seen["elsewhere"] and required != STRENGTHS[0] else
              STRENGTHS.index(seen["attribution"]) >= STRENGTHS.index(required) or None)
    value = all_of((seen["realization"], seen["reference"], linked))
    return None if seen["conflict"] and value else value


def _reasons(seen: Mapping[str, Any], required: str, value: bool | None) -> list[str]:
    """Why this witness does not satisfy; the domain adds its own words in ``why``. What refutes it comes without what it lacks."""
    found = sorted({*seen["why"], *(a["why"] for a in seen["against"])})
    if seen["conflict"]:
        found.append("conflicting_evidence")
    if seen["realization"] is None and not found:
        found.append("realization_not_known")
    if seen["reference"] is False:
        found.append(":".join(("another_reference", *(["+".join(seen["differs"])] if seen["differs"] else []))))
    elif seen["reference"] is None and value is None:
        found.append("reference_not_known")
    if seen["elsewhere"]:
        found.append("made_by_another_operation")
    elif value is None and STRENGTHS.index(seen["attribution"]) < STRENGTHS.index(required):
        found.append(f"attribution_{seen['attribution']}")
    return found


_ORDER = {True: 2, None: 1, False: 0}
_TOLD = ("realization", "reference", "attribution", "applicability", "elsewhere", "conflict", "differs", "against")


def _judge(leaf: Mapping[str, Any], witnesses: Sequence[Mapping[str, Any]], complete: bool, reason: str | None) -> dict[str, Any]:
    """One effect, from the witness that shows most of it. Without any, only a complete look denies it.

    ``absent``: nothing this operation may have done was found, and nothing else could be
    there. An effect that was done, but not as asked, is not satisfied and is not absent.
    """
    required = leaf["attribution"]
    answer = {"id": leaf["id"], "effect": leaf["effect"], "version": leaf["version"],
              "absent": complete and all(w["elsewhere"] for w in witnesses)}
    rated = [(_satisfied(w, required), w) for w in witnesses]
    satisfaction = any_of([value for value, _ in rated] + ([] if complete else [None]))
    if not rated:
        return {**answer, "satisfaction": satisfaction, "realization": False if complete else None, "attribution": STRENGTHS[0],
                "reference": None, "applicability": NOT_APPLICABLE if complete else UNDETERMINED,
                "reasons": [reason or ("nothing_found" if complete else "not_fully_observed")], "evidence": [], "witnesses": []}
    # The order in which they were read decides nothing.
    rated.sort(key=lambda r: r[1]["ref"])
    value, best = max(rated, key=lambda r: (
        _ORDER[r[0]], _ORDER[r[1]["reference"]], _ORDER[r[1]["realization"]], STRENGTHS.index(r[1]["attribution"]),
        r[1].get("proven", False), r[1]["applicability"] == CURRENT))
    reasons = [] if value else _reasons(best, required, value)
    if satisfaction is None and value is False:
        reasons.append(reason or "not_fully_observed")
    return {**answer, "satisfaction": satisfaction,
            **{k: best[k] for k in ("realization", "reference", "attribution", "applicability")},
            "reasons": reasons, **({"against": best["against"]} if best["against"] else {}), "evidence": [best["ref"]],
            "witnesses": [{"ref": w["ref"], "satisfaction": v, **{k: w[k] for k in _TOLD if w[k] not in (None, []) or
                           k in ("realization", "reference")},
                           **({"basis": w["basis"]} if w["basis"] and (v or w.get("proven")) else {}),
                           # What it once showed is told also when it counts no more.
                           **({} if v else {**({"proven": True} if w.get("proven") else {}),
                                            "reasons": _reasons(w, required, v)})} for v, w in rated]}


def against(why: str, by: Iterable[str], *, conclusive: bool, of: Mapping[str, Iterable[str]] | None = None) -> dict[str, Any]:
    """Evidence ``by`` which a premise of a witness does not hold, or may not if it is not ``conclusive``.

    ``of``: in a witness made of several, which of them it touches, {reference: what of it}.
    """
    return {"why": why, "conclusive": conclusive, "by": sorted(set(by)),
            **({"of": {ref: sorted(set(what)) for ref, what in sorted(of.items())}} if of else {})}


def _standing(*several: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """All that is against one witness. What refutes it leaves nothing to doubt."""
    found: dict[tuple[str, bool], tuple[set[str], dict[str, set[str]]]] = {}
    for item in (a for each in several for a in each):
        by, of = found.setdefault((item["why"], item["conclusive"]), (set(), {}))
        by.update(item["by"])
        for ref, what in item.get("of", {}).items():
            of.setdefault(ref, set()).update(what)
    refuted = any(conclusive for _, conclusive in found)
    return [against(why, by, conclusive=conclusive, of=of)
            for (why, conclusive), (by, of) in sorted(found.items(), key=lambda f: f[0]) if conclusive or not refuted]


def _weighed(seen: Mapping[str, Any], *several: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """The witness with what is against it: one whose premise was refuted shows the effect no more."""
    found = _standing(*several)
    if not found:
        return {**seen, "against": []}
    refuted = found[0]["conclusive"] or seen["realization"] is False
    return {**seen, "against": found, "realization": False if refuted else None}


def _remembered(leaf: Mapping[str, Any], before: Mapping[str, Any] | None, records: Mapping[str, Any],
                now: Mapping[str, Mapping[str, Any]], contested: Contested, refuted: Refuted) -> dict[str, dict[str, Any]]:
    """Earlier witnesses that showed all of this effect, or have something against them, as history.

    A later look that sees less, or an edit, does not undo what they showed. What
    contradicts them is asked again each time, and stays against them: a doubt, until
    the same witness is shown again with what raised it in sight; a refutation, for good.
    A conflict also stays: not seeing it again says nothing of who else has proof.
    """
    found = {}
    for told in (before or {}).get("witnesses", ()):
        ref, record = told["ref"], records.get(told["ref"]) or {}
        past = witness(ref, evidence=record, conflict={*told.get("conflict", ()), *contested(record)},
                       **{k: told.get(k) for k in ("realization", "reference", "attribution")}, applicability=HISTORICAL,
                       basis=told.get("basis", ()), elsewhere=told.get("elsewhere"))
        proven = told.get("proven", False) or _satisfied({**past, "conflict": []}, leaf["attribution"]) is True
        seen = now.get(ref)
        shown = set(seen["basis"]) if seen and seen["realization"] is True else set()
        stands = [a for a in told.get("against", ()) if a["conclusive"] or not set(a["by"]) <= shown]
        past = _weighed(past, stands, refuted(leaf, told, record, seen) if proven else ())
        if proven or past["against"] or past["conflict"]:
            found[ref] = {**past, "proven": proven}
    return found


def _with_history(leaf: Mapping[str, Any], past: Mapping[str, Mapping[str, Any]], witnesses: Sequence[Mapping[str, Any]],
                  complete: bool, reason: str | None) -> dict[str, Any]:
    fresh = _judge(leaf, witnesses, complete, reason)
    whole, kept = [], set()
    for now in witnesses:
        was = past.get(now["ref"])
        if was is None:
            whole.append(now)
            continue
        now = {**now, "conflict": sorted({*now["conflict"], *was["conflict"]})}
        if not was["proven"]:
            whole.append(_weighed(now, now["against"], was["against"]))
        elif (again := _satisfied(now, leaf["attribution"])) or now["conflict"] or now["elsewhere"]:
            whole.append({**_weighed(now, was["against"]), "proven": True,
                          "basis": sorted({*was["basis"], *(now["basis"] if again else ())})})
        else:  # it is the one of now, unless that one only sees less
            whole.append({**was, "applicability": now["applicability"]} if was["against"] else was)
            kept.add(now["ref"])
    seen = {w["ref"] for w in witnesses}
    whole += [w for ref, w in past.items() if ref not in seen]
    kept = {w["ref"] for w in whole if not w["against"] and (w["ref"] in kept or w["ref"] not in seen)}
    answer = _judge(leaf, whole, complete, reason)
    if fresh["satisfaction"] is True or not kept & set(answer["evidence"]):
        return answer
    return {**answer, "later": {k: fresh[k] for k in ("satisfaction", "reasons", "evidence")}}


def _aggregate(node: Mapping[str, Any], values: Mapping[str, bool | None]) -> tuple[bool | None, list[str], list[str]]:
    """(value, the effects that make it true, the ones that keep it from being true)."""
    for operator in OPERATORS:
        if operator not in node:
            continue
        parts = [_aggregate(child, values) for child in node[operator]]
        value = _VALUE[operator](part[0] for part in parts)
        if value is True:
            chosen = parts if operator == "all_of" else [next(part for part in parts if part[0] is True)]
            return True, [i for part in chosen for i in part[1]], []
        return value, [], [i for part in parts for i in part[2]]
    value = values[node["id"]]
    return value, [node["id"]] if value else [], [] if value else [node["id"]]


def evaluate(contract: Mapping[str, Any], catalog: Catalog,
             look: Callable[[Mapping[str, Any]], tuple[Sequence[Mapping[str, Any]], bool, str | None]],
             before: Mapping[str, Any] | None = None, *,
             contested: Contested = lambda record: (),
             refuted: Refuted = lambda leaf, told, record, now: ()) -> dict[str, Any]:
    """What is known of each effect of a bound contract, and of all it requires.

    ``look`` answers one requirement: (witnesses, whether nothing else could be there,
    why not). ``before`` is the last evaluation of the same contract. ``contested`` says
    which other operations have proof of a piece of evidence that was recorded before;
    ``refuted``, what is ``against`` a witness that was proven before, given the witness of
    now, if there is one.
    """
    contract = contract if isinstance(contract, Mapping) else {}
    last = (before or {}).get("last") or before or {}
    same = last if last.get("digest") == contract.get("digest") and not last.get("unsupported") else {}
    problem = unsupported(contract, catalog)
    if problem is not None:  # no other semantics stands in for it, and what was known before is only kept
        return {"schema": SCHEMA, "contract": None, "digest": contract.get("digest"), "unsupported": problem,
                "satisfaction": None, "satisfied_by": [], "impeded_by": [], "requirements": [], "evidence": {},
                **({"last": same} if same else {})}
    earlier = {leaf["id"]: leaf for leaf in same.get("requirements", ())}
    records, found = dict(same.get("evidence") or {}), []
    for leaf in requirements(contract["requires"]):
        witnesses, complete, reason = look(leaf)
        records.update({w["ref"]: w["evidence"] for w in witnesses if w["evidence"]})
        now = {w["ref"]: w for w in witnesses}
        found.append(_with_history(leaf, _remembered(leaf, earlier.get(leaf["id"]), records, now, contested, refuted),
                                   witnesses, complete, reason))
    value, by, impeded = _aggregate(contract["requires"], {leaf["id"]: leaf["satisfaction"] for leaf in found})
    used = {ref for leaf in found for ref in (*leaf["evidence"], *(w["ref"] for w in leaf["witnesses"]),
                                              *(leaf.get("later") or {}).get("evidence", ()))}
    conflicts = {leaf["id"]: sorted({o for w in leaf["witnesses"] for o in w.get("conflict", ())}) for leaf in found
                 if any(w.get("conflict") for w in leaf["witnesses"])}
    return {"schema": SCHEMA, "contract": label(contract), "digest": contract["digest"], "satisfaction": value,
            "satisfied_by": by, "impeded_by": impeded, **({"conflicts": conflicts} if conflicts else {}),
            "requirements": found, "evidence": {ref: records[ref] for ref in sorted(used) if ref in records}}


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
