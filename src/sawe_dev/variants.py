"""Declarative lifecycle variants of a change, by its class and the files it touches.

A profile states which stages each class of work omits from its lifecycle and
which conditions bring a stage back. There is one rule and no class is known
here. A variant only shortens the strictest path, so it applies on positive
evidence: the declared class is configured, every changed path is known and
each one is within what the class may touch. Work that mixes classes follows the
most restrictive path, so a path in the scope of another class keeps every stage
that class needs. Otherwise the strictest path is
kept and the stages some class could omit are ``undecided``: whether they are
needed is for a human to settle.

What was touched can prove an impact, never its absence. So the stages listed in
``impact`` are omitted only when the work itself states that it has none, and
nothing observed contradicts it. An unstated impact keeps them.
"""
from __future__ import annotations

import fnmatch
import re
from typing import Any, Iterable, Mapping, Sequence


def _strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v for v in value)


def validate_variants(variants: Any, lifecycle: Sequence[str]) -> tuple[Mapping[str, Any], list[Mapping[str, Any]]]:
    """Reject configurations that would shorten a lifecycle by mistake."""
    if not isinstance(variants, Mapping) or set(variants) - {"classes", "conditions", "impact"}:
        raise ValueError("variants must have only classes, conditions and impact")
    classes, conditions = variants.get("classes"), variants.get("conditions", [])
    if not isinstance(classes, Mapping) or not classes or not isinstance(conditions, list):
        raise ValueError("variants need an object of classes and a list of conditions")
    for name, rule in classes.items():
        if (not isinstance(rule, Mapping) or set(rule) - {"omits", "paths"}
                or not _strings(rule.get("omits", [])) or not set(rule.get("omits", [])) <= set(lifecycle)
                or ("paths" in rule and not (_strings(rule["paths"]) and rule["paths"]))):
            raise ValueError(f"variant class {name}: omits must list lifecycle stages, and paths patterns")
    for rule in conditions:
        if (not isinstance(rule, Mapping) or set(rule) - {"name", "paths", "flags", "requires"}
                or not isinstance(rule.get("name"), str) or not (rule.get("paths") or rule.get("flags"))
                or not _strings(rule.get("paths", [])) or not _strings(rule.get("flags", []))
                or not rule.get("requires") or not _strings(rule["requires"])
                or not set(rule["requires"]) <= set(lifecycle)):
            raise ValueError("a variant condition needs a name, paths or flags, and lifecycle stages it requires")
    impact = variants.get("impact")
    if impact is not None and (
            not isinstance(impact, Mapping) or set(impact) != {"declaration", "stages"}
            or not isinstance(impact["declaration"], str) or not impact["declaration"].strip()
            or not _strings(impact["stages"]) or not impact["stages"] or not set(impact["stages"]) <= set(lifecycle)):
        raise ValueError("variants impact needs a declaration name and the lifecycle stages that depend on it")
    return classes, conditions


def _matching(paths: Iterable[str], patterns: Sequence[str]) -> list[str]:
    return sorted(p for p in paths if any(fnmatch.fnmatchcase(p, pattern) for pattern in patterns))


def select(lifecycle: Sequence[str], variants: Any, *, name: str | None, paths: Sequence[str] | None,
           flags: Iterable[str] = (), impact: bool | None = None) -> dict[str, Any]:
    """Lifecycle of one unit of work.

    ``paths`` is None when not fully known, and ``impact`` when not stated.
    """
    lifecycle = list(lifecycle)
    if variants is None:
        return {"name": name, "status": "not_configured", "reason": None, "lifecycle": lifecycle,
                "omitted": [], "undecided": [], "conditions": [], "impact": None}
    classes, conditions = validate_variants(variants, lifecycle)
    flags = set(flags)
    applied = []
    for rule in conditions:
        touched = _matching(paths or (), rule.get("paths", []))
        if touched or flags & set(rule.get("flags", [])):
            applied.append({"name": rule["name"], "requires": list(rule["requires"]), "paths": touched[:5]})
    required = {stage for rule in applied for stage in rule["requires"]}
    sensitive = set((variants.get("impact") or {}).get("stages", []))
    shown = None
    if sensitive:
        shown = "present" if impact is True or sensitive & required else "absent" if impact is False else "unknown"
        if shown != "absent":
            required |= sensitive
    rule = classes.get(name) if name is not None else None
    outside, mixed = [], {}
    if rule is not None and paths is not None and "paths" in rule:
        foreign = set(paths) - set(_matching(paths, rule["paths"]))
        mixed = {other: r for other, r in classes.items() if "paths" in r and _matching(foreign, r["paths"])}
        outside = sorted(foreign.difference(*(_matching(foreign, r["paths"]) for r in mixed.values())))
    reason = ("class_not_declared" if name is None else "class_not_configured" if rule is None else
              "paths_unknown" if paths is None else "paths_outside_class" if outside else None)
    if reason:
        optional = {stage for other in classes.values() for stage in other.get("omits", [])} - required
        return {"name": name, "status": "unresolved", "reason": reason, "lifecycle": lifecycle, "omitted": [],
                "undecided": [s for s in lifecycle if s in optional], "conditions": applied, "impact": shown,
                **({"outside": outside[:5]} if outside else {})}
    omitted = set(rule.get("omits", [])).intersection(*(r.get("omits", []) for r in mixed.values())) - required
    return {"name": name, "status": "verified", "reason": None,
            "lifecycle": [s for s in lifecycle if s not in omitted],
            "omitted": [s for s in lifecycle if s in omitted], "undecided": [], "conditions": applied, "impact": shown,
            # Stages this class would omit if the work stated that it has no impact.
            "held_by_impact": [s for s in lifecycle if shown == "unknown" and s in sensitive
                               and s in rule.get("omits", [])],
            **({"mixed_with": sorted(mixed)} if mixed else {})}


_TITLE = re.compile(r"([a-z]+)(?:\([^)]*\))?(!)?: ")


def _declared_impact(body: Any, declaration: str) -> bool | None:
    """``<declaration>: none`` or ``: present`` on a line of the PR description.

    Template comments are not statements, and contradicting lines state nothing.
    """
    text = re.sub(r"<!--.*?(?:-->|\Z)", "", str(body or ""), flags=re.S)
    pattern = rf"^[ \t>*_-]*{re.escape(declaration)}[ \t*_]*:[ \t*_]*(none|present)\b[ \t.*_]*$"
    stated = {value.lower() for value in re.findall(pattern, text, flags=re.I | re.M)}
    return stated == {"present"} if len(stated) == 1 else None


def work_class(config: Mapping[str, Any], pull: Mapping[str, Any], paths: Sequence[str] | None) -> dict[str, Any]:
    """Variant of this PR: class from its title, scope from its files, impact from its description."""
    title = _TITLE.match(str(pull.get("title") or ""))
    variants = config.get("variants")
    impact = variants.get("impact") if isinstance(variants, Mapping) else None
    stated = (_declared_impact(pull.get("body"), str(impact.get("declaration")))
              if isinstance(impact, Mapping) else None)
    return select(config.get("lifecycle") or (), variants, name=title[1] if title else None, paths=paths,
                  flags=("breaking_change",) if title and title[2] else (), impact=stated)
