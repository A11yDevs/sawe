"""Project profiles: configuration that references a domain.

A profile never carries authorization, approval or attestation fields; those
belong to the authorization file. Two profiles may reference the same domain
with different configuration.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import consumers
from .authorization import GRANTS
from .domain import Domain, DomainError, load_domain

SCHEMA_VERSION = 1

class ProfileError(ValueError):
    """Invalid project profile. ``code``: which way, if whoever asks by name is told it."""
    code: str | None = None


@dataclass(frozen=True)
class ProjectProfile:
    name: str
    file: Path
    domain: str
    config: Mapping[str, Any]
    # What it was resolved to, for the grants that name it (``sawe.effective``); None if nobody resolved it.
    configuration: Any = field(default=None, compare=False, repr=False)


def load_profile(path: Path, attestations: Iterable[str] = ()) -> ProjectProfile:
    """``attestations``: what the host only accepts from the authorization file."""
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ProfileError(f"missing profile: {path}") from None
    except json.JSONDecodeError as exc:
        raise ProfileError(f"invalid JSON in {path}: {exc}") from None
    if not isinstance(data, dict):
        raise ProfileError("profile must be an object")
    extra = sorted(set(data) - {"schema_version", "name", "domain", "config"})
    if extra:
        raise ProfileError(f"profile: unknown keys: {', '.join(extra)}")
    if type(data.get("schema_version")) is not int or data["schema_version"] != SCHEMA_VERSION:
        raise ProfileError(f"unsupported schema_version (expected {SCHEMA_VERSION})")
    name, domain = data.get("name"), data.get("domain")
    if not isinstance(name, str) or not name.strip():
        raise ProfileError("profile: name must be a non-empty string")
    if not isinstance(domain, str) or not domain.strip():
        raise ProfileError("profile: domain must be a non-empty string")
    config = data.get("config", {})
    if not isinstance(config, dict):
        raise ProfileError("profile: config must be an object")
    overlap = sorted((GRANTS | set(attestations)) & set(config))
    if overlap:
        raise ProfileError(
            "profile: authorization fields belong to the authorization file: " + ", ".join(overlap)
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
