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
from typing import Any, Callable, Mapping, Sequence

from ..rules import Module, Rules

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
RULES = Rules(Module("sawe.contracts", 1, Path(__file__).parent / "rules" / "contracts.clp"))
# The words for what each witness shows, for the domain to load before its own rules.
WITNESSES = Module("sawe.witnesses", 1, Path(__file__).parent / "rules" / "witnesses.clp")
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


def definition_unsupported(definition: Any, catalog: Catalog, rules: Mapping[str, int] | None = None) -> str | None:
    """Why a contract that is not bound yet could not be judged by what is installed; None if it could.

    In the words of ``unsupported``, which still judges the contract bound to an operation:
    ``contract_form_not_supported`` (not an id, a positive version and what it requires),
    ``effect_not_supported`` (an effect, version or parameter the catalog does not know) or
    ``rules_not_supported`` (rules of the kernel that the domain gives a version of its own).
    """
    if not isinstance(definition, Mapping) or set(definition) != {"id", "version", "requires"}:
        return "contract_form_not_supported"
    if not isinstance(definition["id"], str) or not definition["id"] or not _version(definition["version"]):
        return "contract_form_not_supported"
    try:
        expression = _expression(definition["requires"], catalog, ())
    except (ContractError, KeyError, TypeError, AttributeError, RecursionError):
        return "effect_not_supported"
    if len(requirements(expression)) > LEAVES:
        return "effect_not_supported"
    if _taken(rules):
        return "rules_not_supported"
    return None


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
