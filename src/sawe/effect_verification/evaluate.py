"""Evaluation of a bound contract: witnesses, how they are put together, and what was known before.

The rules of ``sawe.contracts`` judge; this module tells them what each domain saw, and reads back what they
concluded. It reads no source of its own, writes nothing and publishes nothing: ``look`` and the other callbacks are
the domain's, and ``contracts.RULES`` is the one engine it runs.
"""
from __future__ import annotations

from typing import Any, Callable, Iterable, Iterator, Mapping, Sequence

from ..rules import Conclusions, Fact, RuleError
from . import contracts
from .contracts import (_CONCLUSIONS, HISTORICAL, NOT_APPLICABLE, OPERATORS, SCHEMA, STRENGTHS, UNDETERMINED, Catalog, label,
                        requirements, unsupported)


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
    concluded = contracts.RULES.conclude(list(_facts(contract["requires"], looks, before, objections)), _CONCLUSIONS)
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
