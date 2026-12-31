"""Generic domain loading for the SAWE kernel.

A domain is a directory holding a ``domain.json`` descriptor and its policies.
Its name is the one of the runtime that serves it, and ``capabilities`` names the
activities that its work is made of, which somebody else carries out. Loading it
only reads and validates files, and imports no code.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

DESCRIPTOR = "domain.json"
SCHEMA_VERSION = 2
_NAME = re.compile(r"[a-z][a-z0-9_-]{0,63}")
_CAPABILITY = re.compile(r"[a-z][a-z0-9_]*")


class DomainError(ValueError):
    """Invalid or unsafe domain definition."""


@dataclass(frozen=True)
class Domain:
    name: str
    directory: Path
    version: str
    description: str
    capabilities: tuple[str, ...]


def _reject_unknown(data: Mapping[str, Any], allowed: tuple[str, ...], what: str) -> None:
    extra = sorted(set(data) - set(allowed))
    if extra:
        raise DomainError(f"{what}: unknown keys: {', '.join(extra)}")


def _string(data: Mapping[str, Any], key: str, what: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise DomainError(f"{what}: {key} must be a non-empty string")
    return value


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
    if type(data.get("schema_version")) is int and data["schema_version"] == 1:
        raise DomainError("schema_version 1 is of before 1.4.0, when SAWE executed: write 2, leave out policy, and list the names of the"
                          " capabilities, as [\"name\"]. The name of the domain has to be the one of who serves it")
    if type(data.get("schema_version")) is not int or data["schema_version"] != SCHEMA_VERSION:
        raise DomainError(f"unsupported schema_version (expected {SCHEMA_VERSION})")
    _reject_unknown(data, ("schema_version", "name", "version", "description", "capabilities"), DESCRIPTOR)
    name = _string(data, "name", "domain")
    if not _NAME.fullmatch(name):
        raise DomainError("domain: name must match [a-z][a-z0-9_-]{0,63}")
    version = data.get("version", "0.0.0")
    description = data.get("description", "")
    if not isinstance(version, str) or not isinstance(description, str):
        raise DomainError("domain: version and description must be strings")

    capabilities = data.get("capabilities")
    if not isinstance(capabilities, list) or not capabilities or not all(
            isinstance(c, str) and _CAPABILITY.fullmatch(c) for c in capabilities) or len(set(capabilities)) != len(capabilities):
        raise DomainError("domain: capabilities must list different names, as [a-z][a-z0-9_]*")

    return Domain(
        name=name,
        directory=directory,
        version=version,
        description=description,
        capabilities=tuple(capabilities),
    )
