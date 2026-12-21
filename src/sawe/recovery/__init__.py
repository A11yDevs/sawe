"""Recovering the receipt of an attempt that became ``uncertain`` without one (S-1b3).

A call that failed may have started its execution anyway: the attempt is ``uncertain`` and has no receipt, so
nothing identifies its execution, and the operation holds its resource with no way out. This judges, without
reading or writing anything, the executions a host lists as candidates for that attempt (table C), and what may
be done with the operation (table K). Nothing here ever chooses one: only a human names a candidate, with a
reason and an authorization, and a single candidate is only listed (D-S1b3-1). The journal records the receipt
of the one named through ``Journal.recover_receipt``.

Python computes the facts; the module ``sawe.recovery`` 1 (tables C and K of the S-1b3, D-S1b3-6) concludes,
each conclusion with its row. Nothing here knows what an executor, a task or a workspace is: the host does.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Iterable, Mapping

from ..rules import Module, Rules

MODULE = Module("sawe.recovery", 1, Path(__file__).parent / "rules" / "recovery.clp")
RULES = Rules(MODULE)
# The facts of one candidate (table C) and of the operation (table K), with what each may be.
CANDIDATE = {"reading": ("complete", "incomplete"), "bound": ("free", "elsewhere"),
             "identity": ("match", "differs", "unknown"), "precall": ("absent", "present", "unknown"),
             "started": ("in_window", "before", "late", "unknown")}
OPERATION = {"state": ("uncertain_no_receipt", "uncertain_with_receipt", "other_active", "terminal"),
             "revision": ("unchanged", "changed"), "named": ("none", "candidate", "not_candidate"),
             "expectation": ("bound", "not_needed", "unbindable"), "authorization": ("covered", "not_covered"),
             "mode": ("dry_run", "write")}
CANDIDATES = ("C09", "C10")  # the rows of a dispatch that may be named


def _facts(given: Mapping[str, Any], dims: Mapping[str, tuple[str, ...]], what: str) -> dict[str, str]:
    if set(given) - {"dispatch", "id"} != set(dims):
        raise ValueError(f"{what} facts are {', '.join(dims)}")
    for name, values in dims.items():
        if given[name] not in values:
            raise ValueError(f"{what} {name} is one of {', '.join(values)}, not {given[name]!r}")
    return {name: given[name] for name in dims}


def _code(found: Mapping[str, Any]) -> dict[str, Any]:
    return {"row": found["row"], **{k: found[k] for k in ("verdict", "kind") if k in found},
            **({"code": found["code"]} if isinstance(found.get("code"), str) else {})}


def candidates(facts: Iterable[Mapping[str, Any]], *, rules: Rules = RULES) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Each candidate (``{"dispatch", **CANDIDATE}``) judged by table C, in one run; with the trace of the rules."""
    given = list(facts)
    found = rules.conclude([("candidate", {"id": f"c{i}", **_facts(c, CANDIDATE, "candidate")})
                            for i, c in enumerate(given)], ("judged",))
    judged = []
    for i, c in enumerate(given):
        one = [j for j in found["judged"] if j["id"] == f"c{i}"]
        if len(one) != 1:  # table C covers every combination, each in one row
            raise RuntimeError(f"{c['dispatch']}: {len(one)} verdicts concluded")
        judged.append({"dispatch": c["dispatch"], **_code(one[0])})
    return judged, {"rules": dict(found.trace["rules"]), "digest": found.trace["digest"]}


def decide(operation: Mapping[str, Any], *, rules: Rules = RULES) -> tuple[dict[str, Any], dict[str, Any]]:
    """What may be done with the operation (table K), with the trace of the rules."""
    found = rules.conclude([("operation", {"id": "op", **_facts(operation, OPERATION, "operation")})], ("decided",))
    if len(found["decided"]) != 1:
        raise RuntimeError(f"{len(found['decided'])} decisions concluded")
    return _code(found["decided"][0]), {"rules": dict(found.trace["rules"]), "digest": found.trace["digest"]}


def named(judged: Iterable[Mapping[str, Any]], dispatch: str | None) -> str:
    """The ``named`` fact of table K: none named, a candidate, or not one (any other verdict, or unknown)."""
    if dispatch is None:
        return "none"
    return "candidate" if any(j["dispatch"] == dispatch and j["row"] in CANDIDATES for j in judged) else "not_candidate"
