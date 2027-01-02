"""Presets: versioned recipes that a host offers and a profile may derive from.

A preset is data of a package: it names no code, command or address. Reading and resolving it is
deterministic and has no external effect. A profile of schema version 2 names one preset and gives
only the points that the preset leaves open; the value given replaces the whole point.
"""
from __future__ import annotations

import copy
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from . import consumers
from .machine import MachineError, parse
from .planning_ir import digest
from .profile import PRESET_REF, ProfileError, ProjectProfile, load_profile

SCHEMA = "sawe.preset@1"
KEYS = frozenset({"schema", "id", "version", "domain", "description", "config", "open", "required"})
_ID = re.compile(r"[A-Za-z][A-Za-z0-9._-]{0,63}")
_POINT = re.compile(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*")


class PresetError(ProfileError):
    """A preset, or what a profile gives to it, is refused. ``code`` says which way and ``at`` where."""

    def __init__(self, code: str, at: str, message: str):
        super().__init__(f"{at}: {message}")
        self.code, self.at = code, at


@dataclass(frozen=True)
class Preset:
    """What one preset says, whole and checked. It never changes."""

    id: str
    version: int
    domain: str
    description: str
    config: Mapping[str, Any]
    open: tuple[str, ...]
    required: tuple[str, ...]

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"

    @property
    def digest(self) -> str:
        return digest({"id": self.id, "version": self.version, "domain": self.domain,
                       "description": self.description, "config": self.config,
                       "open": sorted(self.open), "required": sorted(self.required)})


def _invalid(at: str, message: str) -> PresetError:
    return PresetError("PRESET_INVALID", at, message)


def _point(value: Any) -> bool:
    return isinstance(value, str) and bool(_POINT.fullmatch(value))


def _built(told: Any, at: str) -> Preset:
    if not isinstance(told, dict) or set(told) != KEYS:
        raise _invalid(at, "not the form of a preset")
    if told["schema"] != SCHEMA:
        raise _invalid(at, f"schema has to be {SCHEMA}")
    if not isinstance(told["id"], str) or not _ID.fullmatch(told["id"]):
        raise _invalid(at, "id: a letter, and then up to 63 letters, digits, '.', '_' or '-'")
    if type(told["version"]) is not int or not 1 <= told["version"] <= 999_999_999:
        raise _invalid(at, "version: a whole number from 1 to 999999999")
    if not isinstance(told["domain"], str) or not told["domain"].strip():
        raise _invalid(at, "domain: a non-empty text")
    if not isinstance(told["description"], str) or not told["description"].strip():
        raise _invalid(at, "description: a non-empty text")
    if not isinstance(told["config"], dict):
        raise _invalid(at, "config: an object")
    if not isinstance(told["open"], list) or not all(_point(p) for p in told["open"]) or len(set(told["open"])) != len(told["open"]):
        raise _invalid(at, "open: different points, each a path of keys")
    if not isinstance(told["required"], list) or not all(_point(p) for p in told["required"]) or len(set(told["required"])) != len(told["required"]):
        raise _invalid(at, "required: different points, each a path of keys")
    opened = set(told["open"])
    for one in sorted(opened):
        if any(other.startswith(f"{one}.") for other in opened):
            raise _invalid(at, f"open: {one!r} is inside another open point")
        node = told["config"]
        for name in one.split(".")[:-1]:
            if name not in node:
                break
            node = node[name]
            if not isinstance(node, dict):
                raise _invalid(at, f"open: {one!r} goes through a value that is not an object")
    if not set(told["required"]) <= opened:
        raise _invalid(at, "required: every required point has to be open")
    return Preset(told["id"], told["version"], told["domain"], told["description"], told["config"],
                  tuple(told["open"]), tuple(told["required"]))


def load(path: Path) -> Preset:
    path = Path(path)
    try:
        told = parse(path.read_bytes())
    except (MachineError, OSError) as exc:
        raise _invalid(path.name, str(exc)) from None
    return _built(told, path.name)


def offered(source: Iterable[Path] | Path | str) -> dict[str, Preset]:
    """The presets offered, by ``id@version``. A repeated one is refused, as one out of form."""
    if isinstance(source, (str, Path)):
        where = Path(source)
        paths = sorted(where.glob("*.jsonc")) if where.is_dir() else [where]
    else:
        paths = sorted(Path(one) for one in source)
    found: dict[str, Preset] = {}
    for path in paths:
        one = load(path)
        if one.ref in found:
            raise _invalid(one.ref, "offered twice")
        found[one.ref] = one
    return found


def read(path: Path) -> ProjectProfile:
    """The only place that reads a profile file. Resolution is in ``resolved``, and every caller passes here."""
    return load_profile(path)


def _points(config: Mapping[str, Any], open_: frozenset[str], at: str = "") -> Iterable[tuple[str, Any]]:
    """What a profile gives, by the open point it is of. A way to a point below is only an object."""
    for key, value in config.items():
        point = f"{at}{key}"
        if point in open_:
            yield point, value
        elif any(one.startswith(f"{point}.") for one in open_):
            if not isinstance(value, Mapping):
                raise PresetError("OVERRIDE_NOT_OPEN", f"config.{point}",
                                  "this is a way to open points, and has to be an object")
            yield from _points(value, open_, f"{point}.")
        else:
            raise PresetError("OVERRIDE_NOT_OPEN", f"config.{point}", "the preset does not leave this to a profile")


def _put(config: dict[str, Any], point: str, value: Any) -> None:
    parts = point.split(".")
    into: Any = config
    for name in parts[:-1]:
        if name not in into:
            into[name] = {}
        elif not isinstance(into[name], dict):
            raise PresetError("PRESET_INVALID", f"config.{name}", "an open point is below a value that is not an object")
        into = into[name]
    into[parts[-1]] = value


def resolved(profile: ProjectProfile, offered: Mapping[str, Preset] | Callable[[], Mapping[str, Preset] | None],
             domain: str) -> ProjectProfile:
    """The profile with its preset resolved. A profile without a preset is returned as it is, and nothing is read."""
    if profile.preset is None:
        return profile
    found_offered = offered() if callable(offered) else offered
    found_offered = dict(found_offered or {})
    found = found_offered.get(profile.preset)
    if found is None:
        names = ", ".join(sorted(one.ref for one in found_offered.values() if one.domain == domain)) or "none"
        raise PresetError("PRESET_UNKNOWN", "preset", f"{profile.preset!r} is not offered here: {names}")
    if found.domain != domain:
        raise PresetError("PRESET_DOMAIN", "preset", f"{found.ref} is of {found.domain}, and the profile is of {domain}")
    config = copy.deepcopy(dict(found.config))
    given = dict(_points(profile.config, frozenset(found.open)))
    missing = sorted(set(found.required) - set(given))
    if missing:
        raise PresetError("PARAMETER_MISSING", f"config.{missing[0]}", "the preset requires it")
    for point, value in given.items():
        _put(config, point, copy.deepcopy(value))
    answer = replace(profile, config=config, given=tuple(sorted(given)))
    try:
        consumers.declared(config)
    except consumers.Invalid as exc:
        wrong = ProfileError(f"profile {profile.name}: {exc}")
        wrong.code = exc.code
        raise wrong from None
    return answer
