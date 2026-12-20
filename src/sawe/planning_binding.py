"""What each action of a planning catalog is bound to, as the host composed it (S-2a).

``planning.catalog`` already binds an action, by name, to its declared transition, whose
``requires``, stage, capability and ``human_only`` it takes; a catalog has no
preconditions of its own. This module, in the queries that opt in to it, checks the
rest of the chain against what the host composed in code: the capability the
transition is of, the adapter the domain declares for it, the (adapter, capability)
pair installed on this host, and the effect contract, ``id@version``, the catalog
names.

A capability is bound only by its exact pair: the same name under another adapter is
not it, and being declared is not being installed. Nothing is instantiated, asked or
run to tell: the host says what it installed. An action without a capability is a
step of the workflow nobody executes directly, and says so. Being bound is neither an
authorization nor a decision: policy, human approval and a new reading still come
before any execution, and none of them is asked here.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable, Mapping

from .planning import Catalog, PlanningError


def _declared(data: Any) -> dict[str, str]:
    if not isinstance(data, Mapping):
        raise PlanningError("type", "bindings.declared", "must be an object of capability to adapter")
    for capability, adapter in data.items():
        if not isinstance(capability, str) or not capability or not isinstance(adapter, str) or not adapter:
            raise PlanningError("type", f"bindings.declared.{capability}", "a capability is declared with its adapter")
    return dict(data)


def _installed(data: Any) -> set[tuple[str, str]]:
    if isinstance(data, (str, bytes, Mapping)) or not isinstance(data, Iterable):
        raise PlanningError("type", "bindings.installed", "must be (adapter, capability) pairs")
    pairs = set()
    for i, pair in enumerate(sorted(data, key=repr)):
        if (not isinstance(pair, tuple) or len(pair) != 2
                or not all(isinstance(p, str) and p for p in pair)):
            raise PlanningError("type", f"bindings.installed[{i}]", "an (adapter, capability) pair of names")
        pairs.add(pair)
    return pairs


def _definition(transition: Mapping[str, Any]) -> str:
    told = {k: transition.get(k) for k in ("name", "stage", "capability", "human_only", "requires")}
    return hashlib.sha256(json.dumps(told, sort_keys=True).encode()).hexdigest()


def bindings(built: Catalog, *, declared: Any, installed: Any) -> list[dict[str, Any]]:
    """By action, in name order, what it is bound to. Fails closed, saying which action and which pair."""
    declared, installed = _declared(declared), _installed(installed)
    told = []
    for i, (action, transition) in enumerate(zip(built.actions, built.transitions)):
        path = f"catalog.actions[{i}]"
        entry: dict[str, Any] = {"action": action.name, "stage": action.stage, "capability": action.capability,
                                 "human_only": action.human_only, "contract": action.contract,
                                 "definition": {"transition": transition["name"], "sha256": _definition(transition)}}
        if action.capability is None:
            told.append({**entry, "adapter": None, "status": "no_direct_capability"})
            continue
        adapter = declared.get(action.capability)
        if adapter is None:
            raise PlanningError("capability_undeclared", f"{path}.capability",
                                f"{action.capability!r} is not declared by the domain",
                                detail={"action": action.name, "expected": [None, action.capability]})
        if (adapter, action.capability) not in installed:
            found = sorted(a for a, c in installed if c == action.capability)
            raise PlanningError("adapter_mismatch" if found else "capability_not_installed", f"{path}.capability",
                                f"{action.name} needs ({adapter}, {action.capability}) installed"
                                + (f"; installed under {', '.join(found)}" if found else ""),
                                detail={"action": action.name, "expected": [adapter, action.capability],
                                        "found": [[a, action.capability] for a in found]})
        told.append({**entry, "adapter": adapter, "status": "bound"})
    return sorted(told, key=lambda e: e["action"])


def digest(told: list[dict[str, Any]]) -> str:
    return hashlib.sha256(json.dumps(told, sort_keys=True).encode()).hexdigest()
