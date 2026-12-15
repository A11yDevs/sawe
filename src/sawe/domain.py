"""Generic domain loading for the SAWE kernel.

A domain is a directory holding a ``domain.json`` descriptor and the policy
files it references. Loading a domain only reads and validates files: it
imports no application code and grants no execution permission. Adapters that
execute capabilities are supplied by integration packages, never by the kernel.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

DESCRIPTOR = "domain.json"
SCHEMA_VERSION = 1
_NAME = re.compile(r"[a-z][a-z0-9_-]{0,63}")
_CAPABILITY = re.compile(r"[a-z][a-z0-9_]*")


class DomainError(ValueError):
    """Invalid or unsafe domain definition."""


@dataclass(frozen=True)
class Policy:
    file: Path
    query: str


@dataclass(frozen=True)
class Domain:
    name: str
    directory: Path
    version: str
    description: str
    policy: Policy
    capabilities: Mapping[str, Mapping[str, Any]]


def _reject_unknown(data: Mapping[str, Any], allowed: tuple[str, ...], what: str) -> None:
    extra = sorted(set(data) - set(allowed))
    if extra:
        raise DomainError(f"{what}: unknown keys: {', '.join(extra)}")


def _string(data: Mapping[str, Any], key: str, what: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise DomainError(f"{what}: {key} must be a non-empty string")
    return value


def _safe_relative(base: Path, relative: str, what: str) -> Path:
    candidate = Path(relative)
    if candidate.is_absolute():
        raise DomainError(f"{what}: absolute paths are not allowed")
    resolved = (base / candidate).resolve()
    try:
        resolved.relative_to(base.resolve())
    except ValueError:
        raise DomainError(f"{what}: path escapes the domain directory") from None
    return resolved


def load_domain(directory: Path) -> Domain:
    """Load and validate one domain directory. Fails closed on any ambiguity."""
    directory = Path(directory)
    descriptor = directory / DESCRIPTOR
    if not descriptor.is_file():
        raise DomainError(f"missing {DESCRIPTOR} in {directory}")
    try:
        data = json.loads(descriptor.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise DomainError(f"invalid JSON in {descriptor}: {exc}") from None
    if not isinstance(data, dict):
        raise DomainError(f"{DESCRIPTOR} must be an object")
    _reject_unknown(data, ("schema_version", "name", "version", "description", "policy", "capabilities"), DESCRIPTOR)

    if type(data.get("schema_version")) is not int or data["schema_version"] != SCHEMA_VERSION:
        raise DomainError(f"unsupported schema_version (expected {SCHEMA_VERSION})")
    name = _string(data, "name", "domain")
    if not _NAME.fullmatch(name):
        raise DomainError("domain: name must match [a-z][a-z0-9_-]{0,63}")
    version = data.get("version", "0.0.0")
    description = data.get("description", "")
    if not isinstance(version, str) or not isinstance(description, str):
        raise DomainError("domain: version and description must be strings")

    policy = data.get("policy")
    if not isinstance(policy, dict):
        raise DomainError("domain: policy must be an object")
    _reject_unknown(policy, ("file", "query"), "domain.policy")
    policy_file = _safe_relative(directory, _string(policy, "file", "domain.policy"), "domain.policy")
    if policy_file.suffix != ".rego":
        raise DomainError("domain.policy: file must be a .rego file")
    if not policy_file.is_file():
        raise DomainError(f"domain.policy: missing {policy_file}")
    query = _string(policy, "query", "domain.policy")

    capabilities = data.get("capabilities")
    if not isinstance(capabilities, dict) or not capabilities:
        raise DomainError("domain: capabilities must be a non-empty object")
    resolved: dict[str, Mapping[str, Any]] = {}
    for capability, spec in capabilities.items():
        if not isinstance(capability, str) or not _CAPABILITY.fullmatch(capability):
            raise DomainError(f"domain: invalid capability name: {capability!r}")
        if not isinstance(spec, dict):
            raise DomainError(f"capability {capability}: must be an object")
        _reject_unknown(spec, ("adapter", "config"), f"capability {capability}")
        adapter = _string(spec, "adapter", f"capability {capability}")
        config = spec.get("config", {})
        if not isinstance(config, dict):
            raise DomainError(f"capability {capability}: config must be an object")
        resolved[capability] = {"adapter": adapter, "config": config}

    return Domain(
        name=name,
        directory=directory,
        version=version,
        description=description,
        policy=Policy(policy_file, query),
        capabilities=resolved,
    )
