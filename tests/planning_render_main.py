"""The PDDL renderer of ``main@58d36dc``, frozen here as the oracle of S3A-03 (S-3a).

Since the S-3a, ``sawe.planning`` renders the PDDL from the planning IR alone (``sawe.planning_ir``). This is a copy of
the renderer it had before, kept only in the tests: every rendering of the planning suites is compared with what this
would have written, byte for byte. It is never imported by the code, and never changed.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence


def symbol(name: str) -> str:
    return name.replace("_", "-")


def _proof(fact: str, value: bool) -> str:
    return f"(known-{'true' if value else 'false'}-{symbol(fact)})"


def render_domain(catalog: Any, requirements: Mapping[str, Mapping[str, bool]], vocabulary: Sequence[str]) -> str:
    lines = [f"(define (domain {symbol(catalog.id.replace('.', '-'))}-v{catalog.version})",
             "  (:requirements :strips)", "  (:predicates"]
    lines += [f"    (known-true-{symbol(f)}) (known-false-{symbol(f)})" for f in vocabulary]
    lines += [f"    (allowed-{symbol(a.name)})" for a in catalog.actions]
    lines.append("  )")
    for action in catalog.actions:
        pre = [f"(allowed-{symbol(action.name)})"] + [_proof(f, v) for f, v in sorted(requirements[action.name].items())]
        eff = []
        for f, v in action.effects:
            s = symbol(f)
            eff += ([f"(known-true-{s})", f"(not (known-false-{s}))"] if v is True else
                    [f"(known-false-{s})", f"(not (known-true-{s}))"] if v is False else
                    [f"(not (known-true-{s}))", f"(not (known-false-{s}))"])
        lines += [f"  (:action {symbol(action.name)}", "    :parameters ()",
                  f"    :precondition (and {' '.join(pre)})", f"    :effect (and {' '.join(eff)}))"]
    lines.append(")")
    return "\n".join(lines) + "\n"


def render_problem(catalog: Any, goal: Any, state: Mapping[str, Any], allowed: Sequence[str]) -> str:
    init = [_proof(f, state[f]) for f in sorted(state) if state[f] is not None]
    init += [f"(allowed-{symbol(a)})" for a in allowed]
    domain = f"{symbol(catalog.id.replace('.', '-'))}-v{catalog.version}"
    return "\n".join([
        f"(define (problem {domain}-{symbol(goal.name)})", f"  (:domain {domain})",
        "  (:init", *(f"    {atom}" for atom in init), "  )",
        f"  (:goal (and {' '.join(_proof(f, v) for f, v in goal.facts)}))",
        ")"]) + "\n"
