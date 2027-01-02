"""Project profiles: configuration that references a domain.

A profile never carries authorization or approval fields: SAWE authorizes nothing
outside it. Two profiles may reference the same domain
with different configuration. Version 1 is read as JSON, as it always was; version 2 names a preset and
is read by the strict reader of JSONC.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from . import consumers
from .domain import Domain, DomainError, load_domain
from .machine import MachineError, parse

SCHEMA_VERSION = 1
PRESET_REF = re.compile(r"[A-Za-z][A-Za-z0-9._-]{0,63}@[1-9][0-9]{0,8}")

class ProfileError(ValueError):
    """Invalid project profile. ``code``: which way, if whoever asks by name is told it."""
    code: str | None = None


@dataclass(frozen=True)
class ProjectProfile:
    name: str
    file: Path
    domain: str
    config: Mapping[str, Any]
    preset: str | None = None
    given: tuple[str, ...] = ()  # the points of the preset that the profile gave


def _version_2(path: Path, data: Any) -> ProjectProfile:
    """A profile of version 2, already read by the strict reader."""
    if not isinstance(data, dict):
        raise ProfileError("profile must be an object")
    extra = sorted(set(data) - {"schema_version", "name", "domain", "preset", "config"})
    if extra:
        raise ProfileError(f"profile: unknown keys: {', '.join(extra)}")
    if type(data.get("schema_version")) is not int or data["schema_version"] != 2:
        raise ProfileError("unsupported schema_version (expected 1 or 2)")
    preset = data.get("preset")
    if not isinstance(preset, str) or not PRESET_REF.fullmatch(preset):
        raise ProfileError("profile: preset must be an id@version")
    name, domain = data.get("name"), data.get("domain")
    if not isinstance(name, str) or not name.strip():
        raise ProfileError("profile: name must be a non-empty string")
    if not isinstance(domain, str) or not domain.strip():
        raise ProfileError("profile: domain must be a non-empty string")
    config = data.get("config", {})
    if not isinstance(config, dict):
        raise ProfileError("profile: config must be an object")
    overlap = sorted(({"approved", "expires_at"}) & set(config))
    if overlap:
        raise ProfileError(
            "profile: SAWE takes no authorization: " + ", ".join(overlap)
        )
    return ProjectProfile(name=name, file=path, domain=domain, config=config, preset=preset)


def load_profile(path: Path) -> ProjectProfile:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise ProfileError(f"missing profile: {path}") from None
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        # A profile of version 2 may have comments. Only one with that version is read by the strict reader.
        try:
            strict = parse(path.read_bytes())
        except MachineError:
            raise ProfileError(f"invalid JSON in {path}: {exc}") from None
        if (isinstance(strict, dict) and type(strict.get("schema_version")) is int
                and strict["schema_version"] == 2):
            return _version_2(path, strict)
        raise ProfileError(f"invalid JSON in {path}: {exc}") from None
    if isinstance(data, dict) and type(data.get("schema_version")) is int and data["schema_version"] == 2:
        try:
            strict = parse(path.read_bytes())
        except MachineError as exc:
            raise ProfileError(f"profile: {exc}") from None
        return _version_2(path, strict)
    if not isinstance(data, dict):
        raise ProfileError("profile must be an object")
    if type(data.get("schema_version")) is not int or data["schema_version"] not in (1, 2):
        raise ProfileError("unsupported schema_version (expected 1 or 2)")
    extra = sorted(set(data) - {"schema_version", "name", "domain", "config"})
    if extra:
        raise ProfileError(f"profile: unknown keys: {', '.join(extra)}")
    name, domain = data.get("name"), data.get("domain")
    if not isinstance(name, str) or not name.strip():
        raise ProfileError("profile: name must be a non-empty string")
    if not isinstance(domain, str) or not domain.strip():
        raise ProfileError("profile: domain must be a non-empty string")
    config = data.get("config", {})
    if not isinstance(config, dict):
        raise ProfileError("profile: config must be an object")
    overlap = sorted(({"approved", "expires_at"}) & set(config))
    if overlap:
        raise ProfileError(
            "profile: SAWE takes no authorization: " + ", ".join(overlap)
        )
    try:
        consumers.declared(config)
    except consumers.Invalid as exc:
        wrong = ProfileError(f"profile {name}: {exc}")
        wrong.code = exc.code
        raise wrong from None
    return ProjectProfile(name=name, file=path, domain=domain, config=config)


def resolve_domain(profile: ProjectProfile, domains_dir: Path) -> Domain:
    """Resolve the profile's domain reference, by name or by relative path."""
    reference = profile.domain
    if reference.endswith("/") or "/" in reference:
        directory = (profile.file.parent / reference).resolve()
    else:
        directory = Path(domains_dir) / reference
    try:
        domain = load_domain(directory)
    except DomainError as exc:
        raise ProfileError(f"profile {profile.name}: {exc}") from None
    if domain.name != reference and "/" not in reference and domain.name != Path(reference).name:
        raise ProfileError(f"profile {profile.name}: domain name mismatch")
    return domain
