"""What each action of a planning catalog is bound to, as the host composed it (S-2a, S-2b).

``planning.catalog`` already binds an action, by name, to its declared transition, whose
``requires``, stage, capability and ``human_only`` it takes; a catalog has no
preconditions of its own. ``check`` checks the rest of the chain against what the host
composed in code: the capability the transition is of, the adapter the domain declares
for it, the (adapter, capability) pair installed on this host, the version of the
implementation installed for that pair, whether the installed F03 could judge the
contract the catalog names, and whether an execution of the action could be observed.

A capability is bound only by its exact pair: the same name under another adapter is
not it, and being declared is not being installed. Nothing is instantiated, asked or
run to tell, and nothing of the work is read: a host checks before it reads anything.
An action without a capability is a step of the workflow nobody executes directly, and
says so. Being bound is neither an authorization nor a decision: policy, human approval
and a new reading still come before any execution, and none of them is asked here.
Observable does not mean followed: it says that the host has an observer for the pair.

The host declares in code, besides ``declared`` and ``installed`` (S-2b, D-S2b-3):

- ``implementations``: ``{(adapter, capability): "id@version"}``, the implementation of each pair;
- ``verifiers``: ``{"contract@version": None | code}``, whether the installed F03 could judge each contract
  (``sawe.contracts.definition_unsupported``: ``None``, or the code saying why not);
- ``observers``: ``{(adapter, capability): "id@version"}``, the observer of the executions of each pair.

An entry for a pair that is not installed is ignored: a host may have a fixed table. A malformed one is
``invalid_model`` with ``type``, saying where.

Python computes six facts of each action; the module ``sawe.binding`` (tables V and Q of the S-2b, D-S2b-2)
concludes its ``status`` with the row of table V, and whether it is ``observable`` with the row of table Q.

``status`` (table V): ``no_direct_capability`` (V01), ``capability_undeclared`` (V02),
``capability_not_installed`` (V03), ``adapter_mismatch`` (V04), ``implementation_unversioned`` (V05),
``contract_verifier_missing`` (V06), ``contract_not_supported`` (V07) or ``bound`` (V08, V09). A
divergence says ``expected``, the pair it needs (``[None, capability]`` when the domain declares no
adapter for it), and, for V02 to V04, ``found``: the pairs of that capability under other adapters.

How a divergence is answered (S-2a, option A, ratified by the maintainer in #79): bindings are a dimension
of their own. Every action is checked, and each says its own ``status``; the answer says ``bindings_status``,
``complete`` or ``broken``, and ``observability_status``, ``complete`` or ``partial``, which never changes
the other (D-S2b-4). What is planned does not depend on them. A ``PlanningError`` of ``type`` has no
``detail``.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

from .. import planning
from ..planning import Catalog, PlanningError
from ..rules import Module, Rules

MODULE = Module("sawe.binding", 1, Path(__file__).parent / "rules" / "binding.clp")
RULES = Rules(MODULE)
BOUND, NO_DIRECT = "bound", "no_direct_capability"
DIVERGENCES = ("capability_undeclared", "capability_not_installed", "adapter_mismatch", "implementation_unversioned",
               "contract_verifier_missing", "contract_not_supported")
# Why the installed F03 could not judge a contract (``sawe.contracts.definition_unsupported``).
VERIFIER_CODES = ("contract_form_not_supported", "effect_not_supported", "rules_not_supported")
_VERSIONED = re.compile(r"^[a-z][a-z0-9_.-]*@[1-9][0-9]*$")
_OBSERVABLE = {"true": True, "false": False, "none": None}


@dataclass(frozen=True)
class Checked:
    """What ``check`` answered: the catalog to plan with, and what each of its actions is bound to."""
    catalog: Catalog
    bindings: tuple[Mapping[str, Any], ...]
    sha256: str
    status: str  # complete | broken
    observability: str  # complete | partial
    rules: Mapping[str, Any]  # the versions and digest of the rules that judged

    def summary(self) -> dict[str, Any]:
        return {"action_bindings": [dict(b) for b in self.bindings], "action_bindings_sha256": self.sha256,
                "bindings_status": self.status, "observability_status": self.observability,
                "binding_rules": dict(self.rules)}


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


def _pair(pair: Any) -> bool:
    return isinstance(pair, tuple) and len(pair) == 2 and all(isinstance(p, str) and p for p in pair)


def _installed(data: Any) -> set[tuple[str, str]]:
    if isinstance(data, (str, bytes, Mapping)) or not isinstance(data, Iterable):
        raise PlanningError("type", "bindings.installed", "must be (adapter, capability) pairs")
    pairs = set()
    for i, pair in enumerate(sorted(data, key=repr)):
        if not _pair(pair):
            raise PlanningError("type", f"bindings.installed[{i}]", "an (adapter, capability) pair of names")
        pairs.add(pair)
    return pairs


def _versions(data: Any, name: str, installed: set[tuple[str, str]]) -> dict[tuple[str, str], str]:
    """``{(adapter, capability): "id@version"}`` of the installed pairs; an entry of another pair is ignored."""
    if not isinstance(data, Mapping):
        raise PlanningError("type", f"bindings.{name}", "must be an object of (adapter, capability) to id@version")
    found = {}
    for pair, version in sorted(data.items(), key=lambda item: repr(item[0])):
        if not _pair(pair):
            raise PlanningError("type", f"bindings.{name}[{pair!r}]", "an (adapter, capability) pair of names")
        if not isinstance(version, str) or not _VERSIONED.fullmatch(version):
            raise PlanningError("type", f"bindings.{name}[{pair[0]}/{pair[1]}]", "id@version, a positive version")
        if pair in installed:
            found[pair] = version
    return found


def _verifiers(data: Any) -> dict[str, str | None]:
    if not isinstance(data, Mapping):
        raise PlanningError("type", "bindings.verifiers", "must be an object of contract@version to null or a code")
    for contract, code in sorted(data.items(), key=lambda item: repr(item[0])):
        if not isinstance(contract, str) or not _VERSIONED.fullmatch(contract):
            raise PlanningError("type", f"bindings.verifiers[{contract!r}]", "a contract is named id@version")
        if code is not None and code not in VERIFIER_CODES:
            raise PlanningError("type", f"bindings.verifiers[{contract}]", f"null or one of {', '.join(VERIFIER_CODES)}")
    return dict(data)


def _definition(action: Any, transition: Mapping[str, Any]) -> str:
    """The digest of what a binding is (``planning.binding_key``): the declared stage is not in it."""
    return hashlib.sha256(json.dumps(planning.binding_key(action, transition), sort_keys=True).encode()).hexdigest()


def _dimensions(action: Any, declared: Mapping[str, str], installed: set[tuple[str, str]],
                implementations: Mapping[tuple[str, str], str], verifiers: Mapping[str, str | None],
                observers: Mapping[tuple[str, str], str]) -> dict[str, str]:
    """The six facts of tables V and Q of one action, computed from what the host composed."""
    capability = action.capability
    adapter = None if capability is None else declared.get(capability)
    pair = (adapter, capability)
    others = capability is not None and any(c == capability and a != adapter for a, c in installed)
    contract = action.contract
    return {
        "capability": "none" if capability is None else "undeclared" if adapter is None else "declared",
        "installed": "exact" if adapter is not None and pair in installed else "other_adapter" if others else "absent",
        "implementation": "versioned" if pair in implementations else "unversioned",
        "contract": "named" if contract else "none",
        "verifier": ("absent" if not contract or contract not in verifiers else
                     "supported" if verifiers[contract] is None else "unsupported"),
        "observer": "installed" if pair in observers else "absent"}


def bindings(built: Catalog, *, declared: Any, installed: Any, implementations: Any, verifiers: Any,
             observers: Any, rules: Rules = RULES) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """By action, in name order, what it is bound to; every action, whatever the others are. With the trace of
    the rules that judged them, in one run for the whole catalog."""
    declared, installed = _declared(declared), _installed(installed)
    implementations = _versions(implementations, "implementations", installed)
    observers = _versions(observers, "observers", installed)
    verifiers = _verifiers(verifiers)
    facts = {action.name: _dimensions(action, declared, installed, implementations, verifiers, observers)
             for action in built.actions}
    found = rules.conclude([("action", {"name": name, **dims}) for name, dims in facts.items()],
                           ("binding", "observability"))
    told = []
    for action, transition in zip(built.actions, built.transitions):
        binding = [b for b in found["binding"] if b["action"] == action.name]
        seen = [o for o in found["observability"] if o["action"] == action.name]
        if len(binding) != 1 or len(seen) != 1:  # the tables cover every combination, each in one row
            raise RuntimeError(f"{action.name}: {len(binding)} bindings and {len(seen)} observabilities concluded")
        adapter = None if action.capability is None else declared.get(action.capability)
        pair = (adapter, action.capability)
        contract = action.contract
        dims = facts[action.name]
        verification = None if not contract else {
            "contract": contract, "status": dims["verifier"],
            **({"why": verifiers[contract]} if dims["verifier"] == "unsupported" else {})}
        entry: dict[str, Any] = {
            "action": action.name, "stage": action.stage, "capability": action.capability,
            **({"purpose": action.purpose} if action.purpose is not None else {}),
            "human_only": action.human_only, "contract": contract,
            "definition": {"transition": transition["name"], "sha256": _definition(action, transition)},
            "adapter": adapter, "status": binding[0]["status"], "row": binding[0]["row"],
            "implementation": implementations.get(pair), "verification": verification,
            "observable": _OBSERVABLE[seen[0]["observable"]], "observer": observers.get(pair),
            "observable_row": seen[0]["row"]}
        if binding[0]["row"] in ("V02", "V03", "V04"):
            entry["expected"] = [adapter, action.capability]
            entry["found"] = [[a, action.capability] for a in sorted(a for a, c in installed
                                                                    if c == action.capability and a != adapter)]
        elif binding[0]["row"] == "V05":
            entry["expected"] = [adapter, action.capability]
        told.append(entry)
    return sorted(told, key=lambda e: e["action"]), {"rules": dict(found.trace["rules"]), "digest": found.trace["digest"]}


def digest(told: Iterable[Mapping[str, Any]]) -> str:
    return hashlib.sha256(json.dumps(list(told), sort_keys=True).encode()).hexdigest()


def check(data: Any, transitions: Iterable[Mapping[str, Any]], *, capabilities: Iterable[str] | None,
          contracts: Mapping[str, str | None] | None, declared: Any, installed: Any, implementations: Any,
          verifiers: Any, observers: Any) -> Checked:
    """Build the catalog and check every action against what the host composed. Pure: reads nothing.

    ``capabilities``: those the domain declares, for ``planning.catalog``. Raises ``PlanningError`` for a
    catalog F06 refuses, with its codes, and for registries of the wrong type; a divergence is an answer.
    """
    built = planning.catalog(data, transitions, capabilities=capabilities, contracts=contracts)
    told, rules = bindings(built, declared=declared, installed=installed, implementations=implementations,
                           verifiers=verifiers, observers=observers)
    told = tuple(told)
    status = "complete" if all(b["status"] in (BOUND, NO_DIRECT) for b in told) else "broken"
    observability = "partial" if any(b["observable_row"] == "Q03" for b in told) else "complete"
    return Checked(built, told, digest(told), status, observability, rules)
