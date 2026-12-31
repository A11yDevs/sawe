"""The intermediate representation of what the shadow planner plans with, versioned (S-3a): ``sawe.planning-ir`` 1.

Two parts, ``domain`` and ``problem``, each plain data: ``{"ir": "sawe.planning-ir", "version": 1, "part": ...}``.
Its canonical form (JSON with sorted keys, no spaces, UTF-8, no NaN) is what its SHA-256 is of. The PDDL is
rendered from it alone, by one renderer; the search does not read it.

IR v1 is propositional: an action has no parameters. ``validate`` runs before every rendering and refuses, with a
stable code and path, what would make the PDDL unsound or not the one of this IR (D-S3a-3).
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Mapping, Sequence

NAME, VERSION = "sawe.planning-ir", 1
REF = f"{NAME}@{VERSION}"


class IRError(ValueError):
    """An IR that does not render a sound PDDL, said with a stable code and where."""

    def __init__(self, code: str, path: str, message: str):
        super().__init__(message)
        self.code, self.path = code, path


def symbol(name: str) -> str:
    """The PDDL name of a fact or an action: lower case, hyphens for underscores."""
    return name.replace("_", "-")


def canonical(ir: Mapping[str, Any]) -> str:
    return json.dumps(ir, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def digest(ir: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical(ir).encode("utf-8")).hexdigest()


def _domain_name(catalog: Any) -> str:
    return f"{symbol(catalog.id.replace('.', '-'))}-v{catalog.version}"


def domain_ir(catalog: Any, requirements: Mapping[str, Mapping[str, bool]], vocabulary: Sequence[str]) -> dict[str, Any]:
    """The domain: facts in the order of the vocabulary, actions in that of the catalog, requirements by fact, and
    effects in the order of the catalog (``value: null``: it makes the fact unknown)."""
    return {
        "ir": NAME, "version": VERSION, "part": "domain", "name": _domain_name(catalog),
        "catalog": {"id": catalog.id, "version": catalog.version}, "requirements": [":strips"],
        "facts": [{"id": f, "symbol": symbol(f)} for f in vocabulary],
        "actions": [{"id": a.name, "symbol": symbol(a.name), "parameters": [],
                     "requires": [{"fact": f, "value": v} for f, v in sorted(requirements[a.name].items())],
                     "effects": [{"fact": f, "value": v} for f, v in a.effects]} for a in catalog.actions]}


def problem_ir(catalog: Any, goal: Any, state: Mapping[str, Any], allowed: Sequence[str]) -> dict[str, Any]:
    """The problem: only the facts that are proven at the start, sorted, and the actions allowed at the snapshot."""
    return {
        "ir": NAME, "version": VERSION, "part": "problem", "domain": _domain_name(catalog),
        "name": f"{_domain_name(catalog)}-{symbol(goal.name)}",
        "goal": {"id": goal.name, "facts": [{"fact": f, "value": v} for f, v in goal.facts]},
        "init": [{"fact": f, "value": state[f]} for f in sorted(state) if state[f] is not None],
        "allowed": list(allowed)}


def _proof(symbols: Mapping[str, str], fact: str, value: bool) -> str:
    return f"(known-{'true' if value else 'false'}-{symbols[fact]})"


def render_domain(ir: Mapping[str, Any]) -> str:
    symbols = {f["id"]: f["symbol"] for f in ir["facts"]}
    lines = [f"(define (domain {ir['name']})", "  (:requirements " + " ".join(ir["requirements"]) + ")", "  (:predicates"]
    lines += [f"    (known-true-{f['symbol']}) (known-false-{f['symbol']})" for f in ir["facts"]]
    lines += [f"    (allowed-{a['symbol']})" for a in ir["actions"]]
    lines.append("  )")
    for a in ir["actions"]:
        pre = [f"(allowed-{a['symbol']})"] + [_proof(symbols, r["fact"], r["value"]) for r in a["requires"]]
        eff = []
        for e in a["effects"]:
            s, v = symbols[e["fact"]], e["value"]
            eff += ([f"(known-true-{s})", f"(not (known-false-{s}))"] if v is True else
                    [f"(known-false-{s})", f"(not (known-true-{s}))"] if v is False else
                    [f"(not (known-true-{s}))", f"(not (known-false-{s}))"])
        lines += [f"  (:action {a['symbol']}", "    :parameters ()",
                  f"    :precondition (and {' '.join(pre)})", f"    :effect (and {' '.join(eff)}))"]
    lines.append(")")
    return "\n".join(lines) + "\n"


def render_problem(ir: Mapping[str, Any], domain: Mapping[str, Any]) -> str:
    symbols = {f["id"]: f["symbol"] for f in domain["facts"]}
    actions = {a["id"]: a["symbol"] for a in domain["actions"]}
    init = [_proof(symbols, i["fact"], i["value"]) for i in ir["init"]]
    init += [f"(allowed-{actions[a]})" for a in ir["allowed"]]
    return "\n".join([
        f"(define (problem {ir['name']})", f"  (:domain {ir['domain']})",
        "  (:init", *(f"    {atom}" for atom in init), "  )",
        f"  (:goal (and {' '.join(_proof(symbols, g['fact'], g['value']) for g in ir['goal']['facts'])}))",
        ")"]) + "\n"


# The form of IR v1 (S-3b, R83-01): what ``check_form`` requires before anything of its content is read.
_LOWER, _DIGITS = "abcdefghijklmnopqrstuvwxyz", "0123456789"
# ``[a-z][a-z0-9-]*`` and ``[a-z][a-z0-9_.-]{0,63}``: the first character, then the others and how many may follow.
_NAME = (frozenset(_LOWER + _DIGITS + "-"), None)
_ID = (frozenset(_LOWER + _DIGITS + "_.-"), 63)
_PARTS = {"domain": {"ir", "version", "part", "name", "catalog", "requirements", "facts", "actions"},
          "problem": {"ir", "version", "part", "domain", "name", "goal", "init", "allowed"}}
_ACTION = {"id", "symbol", "parameters", "requires", "effects"}


def _keys(found: Any, keys: set[str], path: str) -> None:
    if not isinstance(found, dict) or set(found) != keys:
        raise IRError("ir_form", path, f"an object with exactly: {', '.join(sorted(keys))}")


def _list(found: Any, path: str) -> list[Any]:
    if not isinstance(found, list):
        raise IRError("ir_form", path, "a list")
    return found


def _text(found: Any, path: str, pattern: tuple[frozenset[str], int | None] = _ID) -> None:
    rest, most = pattern
    if (not isinstance(found, str) or not found or found[0] not in _LOWER or not set(found[1:]) <= rest
            or (most is not None and len(found) - 1 > most)):
        raise IRError("ir_form", path, "a name of the form the IR gives")


def _pairs(items: Any, path: str, values: tuple[Any, ...]) -> None:
    for i, item in enumerate(_list(items, path)):
        _keys(item, {"fact", "value"}, f"{path}[{i}]")
        _text(item["fact"], f"{path}[{i}].fact")
        if not any(item["value"] is v for v in values):  # by identity: 1 and 0 are no booleans
            raise IRError("effect_value" if None in values else "fact_value", f"{path}[{i}].value",
                          "true, false or null" if None in values else "true or false")


def check_form(domain: Any, problem: Any) -> None:
    """Refuse, with ``IRError``, whatever is not the shape of IR v1: first its version, then exactly its keys and
    the type of each value. Nothing malformed reaches the content checks as a ``KeyError`` or a ``TypeError``."""
    for part, ir in (("domain", domain), ("problem", problem)):
        if not isinstance(ir, dict):
            raise IRError("ir_form", part, "an object")
        if ir.get("ir") != NAME or ir.get("version") != VERSION or ir.get("part") != part:
            raise IRError("ir_version", part, f"not {REF} {part}")  # a known version first, then its form
        _keys(ir, _PARTS[part], part)
    _text(domain["name"], "domain.name", _NAME)
    _keys(domain["catalog"], {"id", "version"}, "domain.catalog")
    _text(domain["catalog"]["id"], "domain.catalog.id")
    if type(domain["catalog"]["version"]) is not int or domain["catalog"]["version"] < 1:
        raise IRError("ir_form", "domain.catalog.version", "a positive integer")
    if domain["requirements"] != [":strips"]:
        raise IRError("ir_form", "domain.requirements", f"{REF} requires only :strips")
    for i, fact in enumerate(_list(domain["facts"], "domain.facts")):
        _keys(fact, {"id", "symbol"}, f"domain.facts[{i}]")
        _text(fact["id"], f"domain.facts[{i}].id")
        if fact["symbol"] != symbol(fact["id"]):
            raise IRError("symbol_mismatch", f"domain.facts[{i}].symbol", "not the PDDL name of its id")
    for i, action in enumerate(_list(domain["actions"], "domain.actions")):
        path = f"domain.actions[{i}]"
        _keys(action, _ACTION, path)
        _text(action["id"], f"{path}.id")
        if action["symbol"] != symbol(action["id"]):
            raise IRError("symbol_mismatch", f"{path}.symbol", "not the PDDL name of its id")
        _list(action["parameters"], f"{path}.parameters")
        _pairs(action["requires"], f"{path}.requires", (True, False))
        _pairs(action["effects"], f"{path}.effects", (True, False, None))
    _text(problem["domain"], "problem.domain", _NAME)
    _text(problem["name"], "problem.name", _NAME)
    _keys(problem["goal"], {"id", "facts"}, "problem.goal")
    _text(problem["goal"]["id"], "problem.goal.id")
    # Of the domain part, not of problem.domain: a problem of another domain stays domain_mismatch, not a form error.
    if problem["name"] != f"{domain['name']}-{symbol(problem['goal']['id'])}":
        raise IRError("ir_form", "problem.name", "not the name of its domain and goal")
    _pairs(problem["goal"]["facts"], "problem.goal.facts", (True, False))
    _pairs(problem["init"], "problem.init", (True, False))
    for i, allowed in enumerate(_list(problem["allowed"], "problem.allowed")):
        _text(allowed, f"problem.allowed[{i}]")


def validate(domain: Mapping[str, Any], problem: Mapping[str, Any]) -> None:
    """Refuse what would make the PDDL unsound or not the one of this IR. The codes and paths are stable.

    Its form first (``check_form``, S-3b), then its content, as in the S-3a."""
    check_form(domain, problem)
    ids, syms = [f["id"] for f in domain["facts"]], [f["symbol"] for f in domain["facts"]]
    if len(set(ids)) != len(ids) or len(set(syms)) != len(syms):
        raise IRError("symbol_not_bijective", "domain.facts", "two facts, or two symbols, are one")
    acts = [a["id"] for a in domain["actions"]]
    if len(set(acts)) != len(acts) or len({a["symbol"] for a in domain["actions"]}) != len(acts):
        raise IRError("symbol_not_bijective", "domain.actions", "two actions, or two symbols, are one")
    known = set(ids)
    for a in domain["actions"]:
        if a["parameters"]:
            raise IRError("parameters_unsupported", f"domain.actions.{a['id']}", f"{REF} is propositional")
        for key in ("requires", "effects"):
            for r in a[key]:
                if r["fact"] not in known:
                    raise IRError("undeclared_fact", f"domain.actions.{a['id']}.{key}", r["fact"])
                if key == "requires" and type(r["value"]) is not bool:
                    raise IRError("fact_value", f"domain.actions.{a['id']}.requires", r["fact"])
    if problem["domain"] != domain["name"]:
        raise IRError("domain_mismatch", "problem.domain", "of another domain")
    seen = set()
    for i in problem["init"]:
        if i["fact"] not in known:
            raise IRError("undeclared_fact", "problem.init", i["fact"])
        if type(i["value"]) is not bool or i["fact"] in seen:  # known-true and known-false are never together
            raise IRError("init_not_exclusive", "problem.init", i["fact"])
        seen.add(i["fact"])
    if not set(problem["allowed"]) <= set(acts):
        raise IRError("undeclared_action", "problem.allowed", "an action the domain does not have")
    for g in problem["goal"]["facts"]:
        if g["fact"] not in known or type(g["value"]) is not bool:
            raise IRError("undeclared_fact", "problem.goal", g["fact"])


# Table M (S-3b, D-S3b-5): what a verification of a saved model concludes. The rows are in order of precedence.
M_DIMS = {"model": ("present", "absent"), "form": ("ok", "refused"), "ir_digests": ("equal", "differ", "absent"),
          "pddl": ("equal", "differ", "absent")}
M_ROWS = (
    ("M01", {"model": ("absent",)}, "invalid", "model_missing"),
    ("M02", {"form": ("refused",)}, "invalid", None),  # the code of the IRError, with its path
    ("M03", {"ir_digests": ("differ",)}, "mismatch", "ir_digest"),
    ("M04", {"pddl": ("differ",)}, "mismatch", "pddl"),
    ("M05", {"ir_digests": ("absent",)}, "incomplete", "ir_digest_absent"),
    ("M06", {}, "verified", None),
)


def row_of(facts: Mapping[str, str]) -> tuple[str, str, str | None]:
    """(row, status, code) of table M for these facts: the first row that matches."""
    found = next(r for r in M_ROWS if all(facts[k] in v for k, v in r[1].items()))
    return found[0], found[2], found[3]


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def verify(saved: Any) -> dict[str, Any]:
    """Whether ``saved``, an answer of ``workflow.plan@1`` with ``ir`` (with ``pddl`` or without), is a model well formed and the
    one its digests and PDDL say (S-3b, D-S3b-3). Pure: it never plans, never reads a catalog, a profile or a journal,
    and never trusts a digest it was given without computing it again. It answers no part of the IR or of the PDDL."""
    model = saved.get("model") if isinstance(saved, dict) else None
    facts = {"model": "absent", "form": "ok", "ir_digests": "absent", "pddl": "absent"}
    detail: dict[str, Any] = {}
    if isinstance(model, dict) and "domain" in model and "problem" in model:
        facts["model"] = "present"
        try:
            if model.get("ir") != REF:
                raise IRError("ir_version", "model.ir", f"not {REF}")
            validate(model["domain"], model["problem"])
        except IRError as exc:
            facts["form"], detail = "refused", {"code": exc.code, "path": exc.path}
        if facts["form"] == "ok":
            now = {"domain_sha256": digest(model["domain"]), "problem_sha256": digest(model["problem"])}
            told = {k: model.get(k) for k in now}
            if all(isinstance(v, str) and v for v in told.values()):
                facts["ir_digests"] = "equal" if told == now else "differ"
            texts = {"domain": render_domain(model["domain"]), "problem": render_problem(model["problem"], model["domain"])}
            pddl = saved.get("pddl") if isinstance(saved.get("pddl"), dict) else {}
            compared = []
            for part, text in texts.items():
                if part in pddl:
                    compared.append(pddl[part] == text)
                if f"{part}_sha256" in pddl:
                    compared.append(pddl[f"{part}_sha256"] == _sha256(text))
            if compared:
                facts["pddl"] = "equal" if all(compared) else "differ"
            detail = {"computed": {"model": now, "pddl": {f"{k}_sha256": _sha256(t) for k, t in texts.items()}}}
    row, status, code = row_of(facts)
    if row == "M02":
        code = detail.get("code")
    answer = {"status": status, "row": row, **({"code": code} if code else {})}
    if row == "M02":
        answer["path"] = detail["path"]
    if "computed" in detail:
        answer["computed"] = detail["computed"]
    answer["facts"] = facts
    return answer
