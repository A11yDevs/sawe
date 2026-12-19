"""Authorizations: a delimited grant given by somebody, checked and never inferred.

A grant names a profile, a target, capabilities and the digest of the material
parameters, and it expires. Which parameters are material belongs to the domain;
that they match exactly is checked here. Eligibility, configuration or a past
approval grant nothing.

A scoped grant (``grant_mode: "scoped"``) names, instead of one operation, the digest
of a scope the domain describes: every operation the domain decides is within it, of
the capabilities it lists, on exactly its target. The two kinds never mix: an exact
grant sets no ``scope_digest`` and a scoped one no ``parameters_digest``.
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
from datetime import datetime
from typing import Any, Iterable, Mapping

# What only an authorization may say, besides what the host attests in its own words.
GRANTS = frozenset({"approved", "expires_at"})


class AuthorizationError(ValueError):
    """The authorization does not cover what is being asked."""


def parameters_digest(parameters: Mapping[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(dict(parameters), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def check_binding(authorization: Mapping[str, Any], *, profile: str, target: str, capability: str,
                  material: Mapping[str, Any], operational: Iterable[str] = ()) -> None:
    """Refuse an authorization that is not for exactly this operation.

    ``operational`` are the fields that describe the operation: an authorization
    that set one would change what it is supposed to limit.
    """
    for name in operational:
        if name in authorization:
            raise AuthorizationError(f"authorization must not set operational field: {name}")
    if "scope_digest" in authorization:
        raise AuthorizationError("exact authorization must not set scope_digest")
    if authorization.get("grant_mode") not in (None, "exact"):
        raise AuthorizationError(f"not an exact authorization: grant_mode {authorization.get('grant_mode')!r}")
    if authorization.get("profile") != profile:
        raise AuthorizationError(f"authorization not bound to profile {profile}")
    pattern = authorization.get("target")
    if not isinstance(pattern, str) or not (pattern == target or fnmatch.fnmatchcase(target, pattern)):
        raise AuthorizationError(f"authorization not bound to target {target}")
    capabilities = authorization.get("capabilities")
    if not isinstance(capabilities, list) or capability not in capabilities:
        raise AuthorizationError(f"authorization does not cover capability {capability}")
    digest = authorization.get("parameters_digest")
    if digest is None:
        raise AuthorizationError("authorization requires parameters_digest over the effective operation")
    if digest != parameters_digest(material):
        raise AuthorizationError("authorization bound to other effective parameters")


def check_scoped_binding(authorization: Mapping[str, Any], *, profile: str, target: str, capability: str,
                         scope: Mapping[str, Any], operational: Iterable[str] = ()) -> None:
    """Refuse a scoped authorization that is not for exactly this scope, target, profile and capability.

    The target is compared as it is written: a scoped grant names one target, never a pattern.
    """
    for name in operational:
        if name in authorization:
            raise AuthorizationError(f"authorization must not set operational field: {name}")
    if authorization.get("grant_mode") != "scoped":
        raise AuthorizationError("not a scoped authorization")
    if authorization.get("profile") != profile:
        raise AuthorizationError(f"authorization not bound to profile {profile}")
    pattern = authorization.get("target")
    if not isinstance(pattern, str) or pattern != target:
        raise AuthorizationError(f"authorization not bound to target {target}")
    capabilities = authorization.get("capabilities")
    if not isinstance(capabilities, list) or capability not in capabilities:
        raise AuthorizationError(f"authorization does not cover capability {capability}")
    if "parameters_digest" in authorization:
        raise AuthorizationError("scoped authorization must not set parameters_digest")
    if authorization.get("scope_digest") != parameters_digest(scope):
        raise AuthorizationError("authorization bound to another scope")


def valid_at(authorization: Mapping[str, Any], at: float) -> bool:
    """Approved by a human and not expired. A date without a timezone has no moment."""
    try:
        expires = datetime.fromisoformat(str(authorization.get("expires_at")).replace("Z", "+00:00"))
    except ValueError:
        return False
    return authorization.get("approved") is True and expires.tzinfo is not None and at < expires.timestamp()
