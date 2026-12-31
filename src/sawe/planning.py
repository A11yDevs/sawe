"""Symbolic planning in shadow mode, the same way for every domain (F06).

A domain names, in an opt-in versioned catalog, which of its declared transitions
can be planned with, what each is expected to bring about and which goals can be
asked for. The preconditions are not repeated there: they are those of the
transition, with the guards and the human conditions the domain evaluates them
with, and the search evaluates them again in every simulated state.

Facts are tri-state. ``True`` becomes the proof symbol ``known-true-<fact>``,
``False`` becomes ``known-false-<fact>`` and ``None`` becomes neither: an unknown
fact never satisfies a requirement, whatever it requires. An expected effect
changes only a simulated copy, and only what the catalog can say beforehand: an
outcome that depends on a later inspection is expected to be unknown (``None``).
Guards and the facts the domain holds to the snapshot are never changed by a plan.

The result is a hypothesis. Eligible is not authorized, and nothing here executes,
records or asks anybody for anything.

A sequence that somebody else proposes is judged by the same model over the same
facts, step by step, with no search. A plan and a judgement say what they rest on:
the ``base``, which is the same for any goal, and changes with the work and with what was read.
"""
from __future__ import annotations

import hashlib
import re
from collections import deque
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any, Callable, Iterable, Mapping, Sequence

from . import planning_ir
from .transitions import GUARDS, NOT_ACCEPTED, evaluate, validate_transitions

SCHEMA_VERSION = 1
STATUSES = ("goal_satisfied", "plan_found", "search_limit", "unsolvable_in_model", "abstain", "invalid_model")
MAX_DEPTH, MAX_STATES = 64, 100_000
_ID = re.compile(r"[a-z][a-z0-9_.-]{0,63}")
_SYMBOL = re.compile(r"[a-z][a-z0-9-]*")
# A goal names the PDDL problem: letters, digits, "-" and "_" (PDDL 3.1 <name>), never a dot.
_GOAL = re.compile(r"[a-z][a-z0-9_-]{0,63}")


class PlanningError(ValueError):
    """A catalog, goal or problem that cannot be planned with, said where."""

    def __init__(self, code: str, path: str, message: str, *, detail: Mapping[str, Any] | None = None):
        detail = dict(detail or {})
        reserved = sorted(set(detail) & RESERVED)
        if reserved:  # the reason is flat: these are said once, by the error itself
            raise ValueError(f"detail cannot carry {', '.join(reserved)}")
        super().__init__(f"{path}: {message}")
        self.code, self.path, self.detail = code, path, detail


RESERVED = frozenset({"code", "path", "message"})


def invalid_model(exc: PlanningError, data: Any, proposal: Mapping[str, Any] | None = None, *,
                  goal: str | None = None, snapshot: Any = None) -> dict[str, Any]:
    """The answer for what cannot be planned with: said where, with nothing planned. The one place it is built.
    """
    found = data if isinstance(data, Mapping) else {}
    result = {"shadow": True, "catalog": {"id": found.get("id"), "version": found.get("version")},
              "goal": {"name": goal}, "snapshot": snapshot, "status": "invalid_model", "steps": [],
              "reasons": [{"code": exc.code, "path": exc.path, "message": str(exc), **exc.detail}],
              "comparison": {"result": "abstain",
                             "propose": {k: (proposal or {}).get(k) for k in ("label", "kind", "transition")},
                             "reasons": [{"code": "plan_not_conclusive", "status": "invalid_model"}]}}
    return result


@dataclass(frozen=True)
class Limits:
    max_depth: int = 8
    max_states: int = 1000

    def __post_init__(self):
        for name, cap in (("max_depth", MAX_DEPTH), ("max_states", MAX_STATES)):
            value = getattr(self, name)
            if type(value) is not int or not 0 < value <= cap:
                raise PlanningError("limit", name, f"must be an integer from 1 to {cap}")


@dataclass(frozen=True)
class Action:
    name: str
    stage: str
    capability: str | None
    human_only: bool
    contract: str | None
    effects: tuple[tuple[str, bool | None], ...]
    purpose: str | None = None


@dataclass(frozen=True)
class Goal:
    name: str
    facts: tuple[tuple[str, bool], ...]


@dataclass(frozen=True)
class Catalog:
    id: str
    version: int
    actions: tuple[Action, ...]
    goals: tuple[Goal, ...]
    default_goal: str
    transitions: tuple[Mapping[str, Any], ...]  # the declared ones the actions are, in the order of the catalog

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"

    def goal(self, name: str | None) -> Goal:
        name = self.default_goal if name is None else name
        found = next((g for g in self.goals if g.name == name), None)
        if found is None:
            raise PlanningError("unknown_goal", "goal", f"{name!r} is not a goal of {self.ref}: "
                                                        f"{', '.join(g.name for g in self.goals)}")
        return found


def _keys(data: Any, allowed: Sequence[str], required: Sequence[str], path: str) -> Mapping[str, Any]:
    if not isinstance(data, Mapping):
        raise PlanningError("type", path, "must be an object")
    extra = sorted(set(data) - set(allowed))
    if extra:
        raise PlanningError("unknown_key", path, f"unknown keys: {', '.join(map(str, extra))}")
    missing = [k for k in required if k not in data]
    if missing:
        raise PlanningError("missing", path, f"missing: {', '.join(missing)}")
    return data


def _fact(name: Any, path: str) -> str:
    if not isinstance(name, str) or not _SYMBOL.fullmatch(name.replace("_", "-")):
        raise PlanningError("fact_name", path, f"not a fact name: {name!r}")
    return name


# The PDDL name of a fact or an action; the PDDL itself is rendered from the IR (``planning_ir``) alone.
symbol = planning_ir.symbol


def catalog(data: Any, transitions: Iterable[Mapping[str, Any]], *, capabilities: Iterable[str] | None = None,
            contracts: Mapping[str, str | None] | None = None) -> Catalog:
    """Validate a catalog against the transitions of its domain. Fails closed on anything ambiguous.

    ``capabilities``: those the domain declares; a capability outside them is refused.
    ``contracts``: by ``id@version``, the capability each effect contract is of.
    """
    data = _keys(data, ("schema_version", "id", "version", "default_goal", "goals", "actions"),
                 ("schema_version", "id", "version", "default_goal", "goals", "actions"), "catalog")
    if type(data["schema_version"]) is not int or data["schema_version"] != SCHEMA_VERSION:
        raise PlanningError("schema_version", "catalog.schema_version", f"expected {SCHEMA_VERSION}")
    if not isinstance(data["id"], str) or not _ID.fullmatch(data["id"]):
        raise PlanningError("type", "catalog.id", "must be a lower-case identifier")
    if type(data["version"]) is not int or data["version"] < 1:
        raise PlanningError("type", "catalog.version", "must be a positive integer")
    try:
        declared = {t["name"]: t for t in validate_transitions(list(transitions))}
    except ValueError as exc:
        raise PlanningError("transition_invalid", "transitions", str(exc)) from None
    known = None if capabilities is None else set(capabilities)
    contracts = dict(contracts or {})
    if not isinstance(data["actions"], (list, tuple)) or not data["actions"]:
        raise PlanningError("type", "catalog.actions", "must be a non-empty list")
    actions, linked, symbols = [], [], {}

    def claim(kind: str, name: str, path: str) -> None:
        sym = f"{kind}:{symbol(name)}"
        if symbols.setdefault(sym, name) != name:
            raise PlanningError("name_collision", path, f"{name!r} and {symbols[sym]!r} have the same PDDL name")

    for i, entry in enumerate(data["actions"]):
        path = f"catalog.actions[{i}]"
        entry = _keys(entry, ("transition", "capability", "contract", "effects"), ("transition", "effects"), path)
        name = entry["transition"]
        if not isinstance(name, str):
            raise PlanningError("type", f"{path}.transition", "must be the name of a declared transition")
        for key in ("capability", "contract"):
            if entry.get(key) is not None and not isinstance(entry[key], str):
                raise PlanningError("type", f"{path}.{key}", "must be a string or null")
        if name not in declared:
            raise PlanningError("unknown_transition", f"{path}.transition", f"no declared transition {name!r}")
        if any(a.name == name for a in actions):
            raise PlanningError("duplicate_action", f"{path}.transition", f"{name!r} is in the catalog twice")
        if not _SYMBOL.fullmatch(symbol(name)):
            raise PlanningError("fact_name", f"{path}.transition", f"not an action name: {name!r}")
        claim("action", name, f"{path}.transition")
        transition = declared[name]
        capability = transition.get("capability")
        if "capability" in entry and entry["capability"] != capability:
            raise PlanningError("capability_mismatch", f"{path}.capability",
                                f"{name} is of capability {capability!r}, not {entry['capability']!r}")
        if capability is not None and known is not None and capability not in known:
            raise PlanningError("unknown_capability", f"{path}.capability", f"{capability!r} is not declared")
        contract = entry.get("contract")
        if contract is not None:
            if contract not in contracts:
                raise PlanningError("unknown_contract", f"{path}.contract", f"no effect contract {contract!r}")
            if contracts[contract] != capability:
                raise PlanningError("contract_capability", f"{path}.contract",
                                    f"{contract} is of {contracts[contract]!r}, {name} of {capability!r}")
        effects = entry["effects"]
        if not isinstance(effects, Mapping) or not effects:
            raise PlanningError("type", f"{path}.effects", "must be a non-empty object")
        for fact, value in effects.items():
            _fact(fact, f"{path}.effects")
            claim("fact", fact, f"{path}.effects.{fact}")
            if value is not None and type(value) is not bool:
                raise PlanningError("effect_value", f"{path}.effects.{fact}", "must be true, false or null")
        actions.append(Action(name, transition.get("stage") or name, capability, transition.get("human_only", False),
                              contract, tuple(sorted(effects.items())), transition.get("purpose")))
        linked.append(MappingProxyType(dict(transition)))
    goals = data["goals"]
    if not isinstance(goals, Mapping) or not goals:
        raise PlanningError("type", "catalog.goals", "must be a non-empty object")
    built = []
    for name, facts in sorted(goals.items()):
        path = f"catalog.goals.{name}"
        if not isinstance(name, str) or not _GOAL.fullmatch(name):
            raise PlanningError("goal_name", path, "a goal is named with lower-case letters, digits, '-' and '_'")
        if not isinstance(facts, Mapping) or not facts:
            raise PlanningError("goal_empty", path, "a goal states at least one fact")
        for fact, value in facts.items():
            _fact(fact, path)
            claim("fact", fact, f"{path}.{fact}")
            if type(value) is not bool:
                raise PlanningError("effect_value", f"{path}.{fact}", "a goal is proven true or false")
        claim("goal", name, path)
        built.append(Goal(name, tuple(sorted(facts.items()))))
    if not isinstance(data["default_goal"], str):
        raise PlanningError("type", "catalog.default_goal", "must be the name of a goal")
    if data["default_goal"] not in goals:
        raise PlanningError("unknown_goal", "catalog.default_goal", f"{data['default_goal']!r} is not a goal")
    for transition in linked:  # what the actions require has to be nameable too
        for fact in transition["requires"]:
            claim("fact", _fact(fact, f"transitions.{transition['name']}.requires"), f"transitions.{transition['name']}")
    return Catalog(data["id"], data["version"], tuple(actions), tuple(built), data["default_goal"], tuple(linked))


def _requirements(transition: Mapping[str, Any], guards: Mapping[str, bool], human: Mapping[str, bool],
                  waived: Iterable[str]) -> dict[str, bool]:
    """What ``transitions.evaluate`` requires of one transition, for the PDDL and the labels of the steps."""
    requires = {**guards, **transition["requires"]}
    if transition.get("human_only", False):
        requires.update({name: expected for name, expected in human.items() if name not in set(waived)})
    return requires


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _frozen(state: Mapping[str, Any]) -> tuple:
    return tuple(sorted(state.items()))


def _reason(code: str, **detail: Any) -> dict[str, Any]:
    return {"code": code, **detail}


def plan(catalog: Catalog, facts: Mapping[str, Any], *, goal: str | None = None, limits: Limits = Limits(),
         guards: Mapping[str, bool] = GUARDS, human: Mapping[str, bool] | None = None, waived: Iterable[str] = (),
         held: Mapping[str, Any] | None = None, prevented: Mapping[str, Sequence[str]] | None = None,
         holds: Mapping[str, bool] | None = None, abstain: Iterable[Mapping[str, Any]] = (),
         snapshot: Any = None, coverage: Mapping[str, Any] | None = None,
         read: Mapping[str, Any] | None = None, proposed: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Plan for one goal over what was observed. Writes nothing and returns plain data.

    ``guards``, ``human``, ``waived``, ``held`` and ``prevented`` are those the domain
    evaluates its transitions with (``transitions.evaluate``). ``holds`` are facts the
    domain needs at these values before anything is planned, such as no reconciliation
    being required. ``abstain`` are reasons the domain already has not to plan.
    ``coverage`` says how much was read; one that is not complete is a reason too.
    ``read``: the ``work`` that the facts are of and the ``sources`` they were read from. Only the base has them.
    ``proposed``: ``steps`` of somebody else, with the ``catalog`` and the base (``based_on``) they were
    thought on, if told. Then nothing is searched: the answer is whether the model admits them.
    """
    human, waived = dict(human or {}), tuple(sorted(set(waived)))
    holds = dict(holds or {})
    result: dict[str, Any] = {
        "shadow": True, "catalog": {"id": catalog.id, "version": catalog.version}, "limits":
        {"max_depth": limits.max_depth, "max_states": limits.max_states}, "snapshot": snapshot,
        "coverage": dict(coverage or {"complete": True}), "steps": [], "reasons": []}
    try:
        chosen = catalog.goal(goal)
        result["goal"] = {"name": chosen.name, "facts": dict(chosen.facts)}
    except PlanningError as exc:
        result["goal"] = {"name": goal}
        if proposed is None:
            return {**result, "status": "invalid_model", "reasons": [_reason(exc.code, path=exc.path, message=str(exc))]}
        chosen = catalog.goal(None)  # the proposal is refused below, and is told the base, which is of no goal
    bound = {**guards, **holds}
    # One vocabulary for both files: every fact the problem may state is a predicate of the domain, the
    # holds included. A hold is in it only to be stated: no action has it as effect, and it is still
    # checked against the snapshot before anything is planned.
    vocabulary = sorted({f for a in catalog.actions for f, _ in a.effects} | {f for f, _ in chosen.facts}
                        | {f for t in catalog.transitions for f in _requirements(t, guards, human, waived)}
                        | set(holds))
    state: dict[str, Any] = {}
    try:
        for fact, expected in sorted(holds.items()):
            if type(expected) is not bool:
                raise PlanningError("fact_value", f"holds.{fact}", "a hold is required true or false")
        for action in catalog.actions:
            for fact, _ in action.effects:
                if fact in bound:
                    raise PlanningError("effect_on_bound_fact", f"actions.{action.name}.effects.{fact}",
                                        f"{fact} holds to the snapshot; no plan changes it")
        for fact in vocabulary:
            if fact not in facts and fact not in guards and fact not in holds:  # an untold hold is unknown
                raise PlanningError("unknown_fact", f"facts.{fact}", "the observation does not tell it, not even as unknown")
            value = facts.get(fact)
            if value is not None and type(value) is not bool:
                raise PlanningError("fact_value", f"facts.{fact}", "a fact is true, false or null")
            state[fact] = value
        seen: dict[str, str] = {}
        for fact in vocabulary:
            if seen.setdefault(symbol(_fact(fact, f"facts.{fact}")), fact) != fact:
                raise PlanningError("name_collision", f"facts.{fact}", f"{fact!r} and {seen[symbol(fact)]!r} have the same PDDL name")
        requirements = {t["name"]: _requirements(t, guards, human, waived) for t in catalog.transitions}
        evaluate(state, catalog.transitions, guards=guards, human=human, waived=waived, held=held,
                           prevented=prevented)
    except PlanningError as exc:
        return {**result, "status": "invalid_model", "reasons": [_reason(exc.code, path=exc.path, message=str(exc))]}
    except ValueError as exc:  # what evaluate refuses of the transitions
        return {**result, "status": "invalid_model", "reasons": [_reason("transition_invalid", message=str(exc))]}
    # Held and prevented are of the snapshot: in every simulated state they stop the same transitions.
    blocked = {name: ([NOT_ACCEPTED] if (held or {}).get(name) else []) + list((prevented or {}).get(name, ()))
               for name in requirements}
    allowed = [a.name for a in catalog.actions if not blocked[a.name]]
    # The model, versioned and checked before anything is rendered of it; the PDDL is rendered from it alone (S-3a).
    domain = planning_ir.domain_ir(catalog, requirements, vocabulary)
    problem = planning_ir.problem_ir(catalog, chosen, state, allowed)
    try:
        planning_ir.validate(domain, problem)
    except planning_ir.IRError as exc:
        return {**result, "status": "invalid_model", "reasons": [_reason(exc.code, path=exc.path, message=str(exc))]}
    domain_text, problem_text = planning_ir.render_domain(domain), planning_ir.render_problem(problem, domain)
    result["pddl"] = {"domain": domain_text, "problem": problem_text,
                      "domain_sha256": _digest(domain_text), "problem_sha256": _digest(problem_text)}
    result["model"] = {"ir": planning_ir.REF, "domain_sha256": planning_ir.digest(domain),
                       "problem_sha256": planning_ir.digest(problem), "domain": domain, "problem": problem}
    result["base"] = _base(catalog, facts, requirements, vocabulary, allowed, snapshot, read)
    if proposed is not None:
        refused = _refused(catalog, goal, proposed)
        if refused is None and proposed.get("based_on") not in (None, result["base"]["sha256"]):
            refused = {"status": "stale", "reasons": [
                _reason("base_changed", told=proposed["based_on"], now=result["base"]["sha256"])]}
        if refused is not None:
            return {**result, **refused}
    result["observation"] = {"facts": dict(sorted(state.items()))}
    result["blocked_at_snapshot"] = {name: reasons for name, reasons in sorted(blocked.items()) if reasons}

    reasons = [dict(r) for r in abstain]
    if not result["coverage"].get("complete", False):
        reasons.append(_reason("observation_incomplete", gaps=list(result["coverage"].get("gaps") or ())))
    reasons += [_reason("guard_unproven", fact=f, expected=v, observed=state.get(f))
                for f, v in sorted(bound.items()) if state.get(f) is not v]
    if reasons:
        return {**result, "status": "abstain" if proposed is None else "unknown", "reasons": reasons}
    if proposed is not None:
        return {**result, **_judged(catalog, chosen, state, proposed["steps"], requirements, blocked, lambda now: evaluate(
            now, catalog.transitions, guards=guards, human=human, waived=waived, held=held, prevented=prevented))}
    satisfied = lambda s: all(s.get(f) is v for f, v in chosen.facts)  # noqa: E731
    if satisfied(state):
        return {**result, "status": "goal_satisfied"}

    by_name = {a.name: a for a in catalog.actions}
    start = _frozen(state)
    parents: dict[tuple, tuple[tuple, str] | None] = {start: None}
    queue, cut, found = deque([(start, 0)]), False, None
    unknown: set[str] = set()
    stopped: dict[str, list[str]] = {}
    while queue and found is None:
        here, depth = queue.popleft()
        current = dict(here)
        for t in evaluate(current, catalog.transitions, guards=guards, human=human, waived=waived, held=held,
                          prevented=prevented):
            if not t["eligible"]:
                facts_unmet = [r for r in t["unmet"] if r in requirements[t["name"]]]
                others = [r for r in t["unmet"] if r not in requirements[t["name"]]]
                if others:
                    stopped[t["name"]] = sorted(set(stopped.get(t["name"], [])) | set(others))
                elif facts_unmet and all(current.get(r) is None for r in facts_unmet):
                    unknown.update(facts_unmet)
                continue
            following = {**current, **dict(by_name[t["name"]].effects)}
            key = _frozen(following)
            if key in parents:
                continue
            if depth + 1 > limits.max_depth or len(parents) >= limits.max_states:
                cut = True
                continue
            parents[key] = (here, t["name"])
            if satisfied(following):
                found = key
                break
            queue.append((key, depth + 1))
    result["search"] = {"states": len(parents), "exhausted": found is None and not cut}
    if found is not None:
        path, node = [], found
        while parents[node] is not None:
            previous, name = parents[node]
            path.append(name)
            node = previous
        path.reverse()
        touched: set[str] = set()
        for name in path:
            action = by_name[name]
            relies = sorted(touched & set(requirements[name]))
            touched.update(f for f, _ in action.effects)
            result["steps"].append({
                "action": name, "stage": action.stage, "capability": action.capability,
                **({"purpose": action.purpose} if action.purpose is not None else {}),
                "human_only": action.human_only, "contract": action.contract, "expected_only": True,
                "predicted_only": bool(relies), **({"relies_on_predicted": relies} if relies else {}),
                "requires": dict(sorted(requirements[name].items())), "expected_effects": dict(action.effects)})
        return {**result, "status": "plan_found"}
    if cut:
        return {**result, "status": "search_limit", "reasons": [_reason("limit_reached", **result["limits"])]}
    gaps = [_reason("unknown_requirement", fact=f) for f in sorted(unknown)]
    gaps += [_reason("not_allowed_at_snapshot", action=a, because=r) for a, r in sorted(stopped.items())]
    if gaps:  # the model does not tell whether a way exists
        return {**result, "status": "abstain", "reasons": gaps}
    return {**result, "status": "unsolvable_in_model",
            "reasons": [_reason("exhausted", states=len(parents), facts=len(vocabulary))]}


def _base(catalog: Catalog, facts: Mapping[str, Any], requirements: Mapping[str, Mapping[str, bool]],
          vocabulary: Sequence[str], allowed: Sequence[str], snapshot: Any, read: Mapping[str, Any] | None) -> dict[str, Any]:
    """What a plan rests on, whatever its goal: the facts of every goal of the catalog are in it, and no goal is.

    The work and the revision of each source are in it too: the same facts of another work, or read of other evidence, are
    another base.
    """
    every = sorted({*vocabulary, *(f for g in catalog.goals for f, _ in g.facts)})
    return {"snapshot": snapshot, "sha256": planning_ir.digest({
        "work": (read or {}).get("work"), "sources": (read or {}).get("sources"),
        "snapshot": snapshot, "domain": planning_ir.domain_ir(catalog, requirements, every), "allowed": list(allowed),
        "init": [{"fact": f, "value": facts[f]} for f in every if type(facts.get(f)) is bool]})}


def _refused(catalog: Catalog, goal: str | None, proposed: Mapping[str, Any]) -> dict[str, Any] | None:
    """Why steps that somebody proposes are not judged at all, whatever was read: they are not of the catalog, or too many.

    As many as any plan may have are judged, whatever depth a plan is searched to when nobody says.
    """
    if proposed.get("catalog") not in (None, catalog.ref):
        return {"status": "invalid_proposal", "reasons": [_reason("another_catalog", told=proposed["catalog"], catalog=catalog.ref)]}
    known, wrong = {a.name: a for a in catalog.actions}, []
    if goal is not None and goal not in {g.name for g in catalog.goals}:
        wrong.append(_reason("unknown_goal", goal=goal))
    for i, step in enumerate(proposed["steps"]):
        action = known.get(step["action"])
        if action is None:
            wrong.append(_reason("unknown_action", step=i, action=step["action"]))
            continue
        wrong += [_reason("another_binding", step=i, action=action.name, field=k, told=step[k], declared=getattr(action, k))
                  for k in ("capability", "purpose") if k in step and step[k] != getattr(action, k)]
    if wrong:
        return {"status": "invalid_proposal", "reasons": wrong}
    if len(proposed["steps"]) > MAX_DEPTH:
        return {"status": "limit", "reasons": [_reason("too_many_steps", steps=len(proposed["steps"]), max_depth=MAX_DEPTH)]}
    return None


def _judged(catalog: Catalog, goal: Goal, state: Mapping[str, Any], steps: Sequence[Mapping[str, Any]],
            requirements: Mapping[str, Mapping[str, bool]], blocked: Mapping[str, Sequence[str]],
            evaluated: Callable[[Mapping[str, Any]], Sequence[Mapping[str, Any]]]) -> dict[str, Any]:
    """The steps in their order, over a simulated copy, up to the first that is not admitted; and then the goal.

    A fact that an earlier step touches is predicted from there on, also when its value is the one that was read. One
    proven to be otherwise decides; one that is unknown only leaves it undecided.
    """
    by_name, now, touched, told = {a.name: a for a in catalog.actions}, dict(state), set(), []
    for i, step in enumerate(steps):
        action = by_name[step["action"]]
        needs, why = requirements[action.name], list(blocked[action.name])
        found = next(t for t in evaluated(now) if t["name"] == action.name)
        relies = sorted(touched & set(needs))
        view = {"action": action.name, "stage": action.stage, "capability": action.capability, "human_only": action.human_only,
                "expected_only": True, "predicted_only": bool(relies), **({"relies_on_predicted": relies} if relies else {})}
        if not found["eligible"]:
            unmet = sorted(f for f in found["unmet"] if f in needs)
            contrary = [f for f in unmet if now.get(f) is not None]
            certain = bool(contrary or why)
            reasons = [_reason("requirement_unmet" if certain else "requirement_unknown", step=i, action=action.name, fact=f,
                               expected=needs[f], found=now.get(f), predicted=f in touched) for f in (contrary if certain else unmet)]
            if why:
                reasons.append(_reason("not_allowed_at_snapshot", step=i, action=action.name, because=why))
            return {"status": "inadmissible" if certain else "unknown", "reasons": reasons,
                    "steps": [*told, {**view, "admitted": False if certain else None}]}
        told.append({**view, "admitted": True})
        now.update(action.effects)
        touched.update(f for f, _ in action.effects)
    short = [(f, v) for f, v in goal.facts if now.get(f) is not v]
    contrary = [(f, v) for f, v in short if now.get(f) is not None]
    return {"status": "inadmissible" if contrary else "unknown" if short else "valid", "steps": told, "reasons": [
        _reason("goal_not_reached" if contrary else "goal_unknown", fact=f, expected=v, found=now.get(f), predicted=f in touched)
        for f, v in contrary or short]}


def compare(result: Mapping[str, Any], proposal: Mapping[str, Any]) -> dict[str, Any]:
    """The first planned action against the recommendation of ``propose`` on the same snapshot.

    ``proposal`` has ``label`` and ``kind`` (as ``propose`` returns them), ``transition``
    (the eligible one it took, if any, with its ``stage`` and ``capability``) and the
    ``snapshot`` it was calculated on.
    """
    told = {k: proposal.get(k) for k in ("label", "kind", "transition")}
    if proposal.get("snapshot") != result.get("snapshot") or result.get("snapshot") is None:
        return {"result": "abstain", "propose": told, "reasons": [_reason("snapshot_mismatch")]}
    status, steps = result.get("status"), result.get("steps") or []
    acts = proposal.get("kind") == "action"
    planned = {a["name"] for a in result.get("actions") or ()}
    if acts and proposal.get("transition") not in planned:
        return {"result": "abstain", "propose": told, "reasons": [_reason("no_equivalent_action", label=proposal.get("label"))]}
    if status == "goal_satisfied" and acts:
        return {"result": "diverge", "propose": told,
                "reasons": [_reason("goal_satisfied_but_propose_acts", label=proposal.get("label"))]}
    if status != "plan_found":
        return {"result": "abstain", "propose": told, "reasons": [_reason("plan_not_conclusive", status=status)]}
    if not acts:
        return {"result": "abstain", "propose": told, "reasons": [_reason("propose_not_an_action", kind=proposal.get("kind"))]}
    first, transition = steps[0], proposal.get("transition")
    same = (first["action"], first["stage"], first["capability"]) == (
        transition, proposal.get("stage"), proposal.get("capability"))
    if same:
        return {"result": "agree", "propose": told, "first": first["action"], "reasons": []}
    return {"result": "diverge", "propose": told, "first": first["action"], "reasons": [
        _reason("different_first_action", planned=first["action"], proposed=transition)]}


def proposal_of(evaluated: Sequence[Mapping[str, Any]], label: str, kind: str, snapshot: Any) -> dict[str, Any]:
    """What ``propose`` recommended, with the transition it took when it is one."""
    taken = next((t for t in evaluated if t["eligible"]), None) if kind == "action" else None
    if taken is not None and taken["stage"] != label:
        taken = None  # the label came from elsewhere, such as a decision with no transition
    return {"label": label, "kind": kind, "snapshot": snapshot, "transition": taken and taken["name"],
            "stage": taken and taken["stage"], "capability": taken and taken["capability"]}


def enabled(config: Mapping[str, Any], offered: Mapping[str, Any]) -> Any:
    """The catalog a profile opts in to, as ``id@version`` among those its host offers. None is planning."""
    ref = config.get("planning")
    if ref is None:
        raise PlanningError("not_enabled", "config.planning", "planning is not enabled for this profile")
    if not isinstance(ref, str) or ref not in offered:
        raise PlanningError("unknown_catalog", "config.planning",
                            f"{ref!r} is not offered here: {', '.join(sorted(offered)) or 'none'}")
    return offered[ref]


def abstention(data: Mapping[str, Any], proposal: Mapping[str, Any], reasons: Sequence[Mapping[str, Any]], *,
               goal: str | None = None, limits: Limits = Limits(), snapshot: Any = None,
               proposed: Mapping[str, Any] | None = None, transitions: Iterable[Mapping[str, Any]] = (),
               capabilities: Iterable[str] | None = None, contracts: Mapping[str, str | None] | None = None) -> dict[str, Any]:
    """The answer when the domain has nothing a plan could start from, such as finished work.

    Steps that somebody proposes are still refused for what they are, by the ``transitions``, ``capabilities`` and
    ``contracts`` that the domain declares, as ``shadow`` takes them; otherwise it is unknown whether they are admitted. There is no base, because nothing was evaluated.
    """
    result = {"shadow": True, "catalog": {"id": data.get("id"), "version": data.get("version")},
              "goal": {"name": data.get("default_goal") if goal is None else goal},
              "limits": {"max_depth": limits.max_depth, "max_states": limits.max_states}, "snapshot": snapshot,
              "base": None, "status": "abstain", "steps": [], "reasons": [dict(r) for r in reasons]}
    if proposed is not None:
        try:
            built = catalog(data, transitions, capabilities=capabilities, contracts=contracts)
        except PlanningError as exc:
            return invalid_model(exc, data, proposal, goal=goal, snapshot=snapshot)
        result.update(_refused(built, goal, proposed) or {"status": "unknown"})
    result["comparison"] = compare(result, proposal)
    return result


def shadow(data: Any, transitions: Iterable[Mapping[str, Any]], facts: Mapping[str, Any],
           proposal: Mapping[str, Any], *, capabilities: Iterable[str] | None = None,
           contracts: Mapping[str, str | None] | None = None,
           **how: Any) -> dict[str, Any]:
    """The query a host answers: validate the catalog, ``plan`` and ``compare``. It writes nothing.
    """
    try:
        built = catalog(data, transitions, capabilities=capabilities, contracts=contracts)
    except PlanningError as exc:
        return invalid_model(exc, data, proposal, goal=how.get("goal"), snapshot=how.get("snapshot"))
    result = plan(built, facts, **how)
    result["actions"] = [{"name": a.name, "stage": a.stage, "capability": a.capability, "human_only": a.human_only,
                          "contract": a.contract} for a in built.actions]
    result["comparison"] = compare(result, proposal)
    return result
