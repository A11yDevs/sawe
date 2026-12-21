"""What each action of a planning catalog is bound to, as the host composed it (S-2a).

``planning.catalog`` already binds an action, by name, to its declared transition, whose
``requires``, stage, capability and ``human_only`` it takes; a catalog has no
preconditions of its own. ``check`` checks the rest of the chain against what the host
composed in code: the capability the transition is of, the adapter the domain declares
for it, the (adapter, capability) pair installed on this host, and the effect contract
the catalog names. The contract is checked as named and coherent with the transition's
capability, against the ``id@version -> capability`` map the host gives the catalog; not
against an installed F03 verifier, and naming a contract proves no effect.

A capability is bound only by its exact pair: the same name under another adapter is
not it, and being declared is not being installed. Nothing is instantiated, asked or
run to tell, and nothing of the work is read: a host checks before it reads anything.
An action without a capability is a step of the workflow nobody executes directly, and
says so. Being bound is neither an authorization nor a decision: policy, human approval
and a new reading still come before any execution, and none of them is asked here.

How a divergence is answered (S-2a, option A, proposed by the Architect and pending its
ratification by the maintainer): bindings are a dimension of their own. Every action is
checked, and each says its own ``status``; the answer says ``bindings_status``,
``complete`` or ``broken``. What is planned does not depend on them. Only registries of
the wrong type, or a catalog F06 refuses, are ``invalid_model``.

``status`` of an action: ``bound``, ``no_direct_capability``, ``capability_undeclared``,
``capability_not_installed`` or ``adapter_mismatch``. A divergence also says
``expected``, the pair it needs (``[None, capability]`` when the domain declares no
adapter for it), and ``found``, the pairs of that capability under other adapters,
sorted. A ``PlanningError`` of ``type`` has no ``detail``.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any, Iterable, Mapping

from . import planning
from .planning import Catalog, PlanningError

BOUND, NO_DIRECT = "bound", "no_direct_capability"
DIVERGENCES = ("capability_undeclared", "capability_not_installed", "adapter_mismatch")


@dataclass(frozen=True)
class Checked:
    """What ``check`` answered: the catalog to plan with, and what each of its actions is bound to."""
    catalog: Catalog
    bindings: tuple[Mapping[str, Any], ...]
    sha256: str
    status: str  # complete | broken

    def summary(self) -> dict[str, Any]:
        return {"action_bindings": [dict(b) for b in self.bindings], "action_bindings_sha256": self.sha256,
                "bindings_status": self.status}


def declared_of(domain: Any) -> dict[str, str]:
    """The adapter a domain definition (``sawe.domain.Domain``) declares for each of its capabilities."""
    return {name: spec["adapter"] for name, spec in domain.capabilities.items()}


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


def _definition(action: Any, transition: Mapping[str, Any]) -> str:
    """The digest of what a binding is (``planning.binding_key``): the declared stage is not in it."""
    return hashlib.sha256(json.dumps(planning.binding_key(action, transition), sort_keys=True).encode()).hexdigest()


def bindings(built: Catalog, *, declared: Any, installed: Any) -> list[dict[str, Any]]:
    """By action, in name order, what it is bound to; every action, whatever the others are."""
    declared, installed = _declared(declared), _installed(installed)
    told = []
    for action, transition in zip(built.actions, built.transitions):
        entry: dict[str, Any] = {"action": action.name, "stage": action.stage, "capability": action.capability,
                                 "human_only": action.human_only, "contract": action.contract,
                                 "definition": {"transition": transition["name"], "sha256": _definition(action, transition)}}
        if action.capability is None:
            told.append({**entry, "adapter": None, "status": NO_DIRECT})
            continue
        adapter = declared.get(action.capability)
        found = sorted(a for a, c in installed if c == action.capability and a != adapter)
        if adapter is None:
            status = "capability_undeclared"
        elif (adapter, action.capability) in installed:
            told.append({**entry, "adapter": adapter, "status": BOUND})
            continue
        else:
            status = "adapter_mismatch" if found else "capability_not_installed"
        told.append({**entry, "adapter": adapter, "status": status, "expected": [adapter, action.capability],
                     "found": [[a, action.capability] for a in found]})
    return sorted(told, key=lambda e: e["action"])


def digest(told: Iterable[Mapping[str, Any]]) -> str:
    return hashlib.sha256(json.dumps(list(told), sort_keys=True).encode()).hexdigest()


def check(data: Any, transitions: Iterable[Mapping[str, Any]], *, capabilities: Iterable[str] | None,
          contracts: Mapping[str, str | None] | None, declared: Any, installed: Any) -> Checked:
    """Build the catalog and check every action against ``declared`` and ``installed``. Pure: reads nothing.

    ``capabilities``: those the domain declares, for ``planning.catalog``. Raises ``PlanningError`` for a
    catalog F06 refuses, with its codes, and for registries of the wrong type; a divergence is an answer.
    """
    built = planning.catalog(data, transitions, capabilities=capabilities, contracts=contracts)
    told = tuple(bindings(built, declared=declared, installed=installed))
    status = "complete" if all(b["status"] in (BOUND, NO_DIRECT) for b in told) else "broken"
    return Checked(built, told, digest(told), status)
