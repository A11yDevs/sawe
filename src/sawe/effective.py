"""The effective configuration a grant was given under (SEP-0005, C3g).

A grant may say, in ``configuration``, what SAWE would do its operation with: how the domain binds each capability of the
grant, the policy that judges it, the code that does it and what of the profile matters. It then covers nothing under
another. Facts, revisions and snapshots are no configuration: the other guards look at them.

What is material belongs to the runtime. It leaves out of the profile, with ``material``, what it declares that cannot
change a sensitive operation, and says in ``code`` where the code that does it is. What nobody left out is material.

It is no signature: who can write a grant can write this too.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

from .authorization import AuthorizationError
from .domain import Domain
from .profile import ProfileError, ProjectProfile, load_profile, resolve_domain

SCHEMA = "sawe.effective-configuration@1"
PARTS = ("bindings", "policy", "implementation", "profile")


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def implementation(code: Mapping[str, Path]) -> str:
    """The digest of this code as it is on the disk now: the names and the contents, and not where it is."""
    found = {}
    for name, place in code.items():
        files = [place] if place.is_file() else [
            f for f in place.rglob("*") if f.is_file() and f.suffix != ".pyc" and not any(
                part.startswith(".") or part == "__pycache__" for part in f.relative_to(place).parts)]
        if not files:
            raise FileNotFoundError(name)
        found[name] = {f.relative_to(place.parent).as_posix(): hashlib.sha256(f.read_bytes()).hexdigest() for f in files}
    return _digest(found)


def _names(capabilities: Any) -> list[str]:
    if not isinstance(capabilities, list) or not capabilities or not all(isinstance(c, str) and c for c in capabilities):
        raise AuthorizationError("a grant that names a configuration has a list of one or more capabilities")
    return sorted(set(capabilities))


@dataclass(frozen=True)
class Configuration:
    """What a profile was resolved to. ``Composition.resolve`` gives it to the profile, and who checks a grant asks it."""
    profile: ProjectProfile
    domain: Domain
    domains_dir: Path
    runtime: Any
    select: Callable[[Domain], Any] | None = None  # which runtime serves a domain, where there is more than one to ask

    @cached_property
    def _loaded(self) -> tuple[str, str]:
        return self._files(self.domain)

    def hold(self) -> None:
        """Keep the policy and the code as they are now, as what this process goes on with; once, however often it is asked.

        It reads all of the code, so it is only asked where a grant names its configuration. What cannot be read now is
        read again, and refused, when the grant is checked."""
        try:
            self._loaded
        except (OSError, AttributeError, TypeError):
            pass

    def _files(self, domain: Domain) -> tuple[str, str]:
        """The digests of the policy and of the code, as they are on the disk now."""
        return (hashlib.sha256(domain.policy.file.read_bytes()).hexdigest(),
                implementation({"sawe": Path(__file__).parent, **self.runtime.code}))

    def _parts(self, profile: ProjectProfile, domain: Domain, files: tuple[str, str], capabilities: Iterable[str]) -> dict[str, Any]:
        policy, code = files
        material = getattr(self.runtime, "material", dict)
        return {"schema": SCHEMA,
                "bindings": _digest([domain.name, {name: domain.capabilities.get(name) for name in capabilities}]),
                "policy": _digest([domain.policy.query, policy]),
                "implementation": code,
                "profile": _digest(material(profile.config))}

    def _again(self) -> tuple[ProjectProfile, Domain]:
        """The profile and the domain as they are on the disk now, read by the same rules as the first time."""
        profile = load_profile(self.profile.file, getattr(self.runtime, "attestations", ()))
        domain = resolve_domain(profile, self.domains_dir)
        if self.select is not None and self.select(domain) is not self.runtime:
            raise ProfileError("the domain is served by another runtime")
        return profile, domain

    def told(self, capabilities: Iterable[str]) -> dict[str, Any]:
        """What a grant of these capabilities says of the configuration it is given under. One that the domain does not declare
        is told as such: declaring it later is a change."""
        return self._parts(self.profile, self.domain, self._loaded, _names(list(capabilities)))

    def check(self, authorization: Mapping[str, Any]) -> None:
        """Refuse a grant given under another configuration: than the one that was loaded, which is what is done, or than
        the one there is now. One that cannot be read is no reason to go on."""
        given = authorization["configuration"]
        if not isinstance(given, Mapping) or given.get("schema") != SCHEMA or set(given) != {"schema", *PARTS}:
            raise AuthorizationError("authorization names a configuration in a form that is not known here")
        names = _names(authorization.get("capabilities"))
        try:
            profile, domain = self._again()
            found = (self.told(names), self._parts(profile, domain, self._files(domain), names))
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:  # ``ValueError``: what is no profile, domain or text
            raise AuthorizationError(f"the configuration could not be read: {type(exc).__name__}") from None
        if different := [part for part in PARTS if any(given[part] != one[part] for one in found)]:
            raise AuthorizationError(f"authorization given under another configuration: {', '.join(different)}")


def check_configuration(authorization: Mapping[str, Any], configuration: Configuration | None, *, bound: bool = False) -> None:
    """``bound``: a grant that names no configuration is refused too. Who has no configuration to compare refuses one that
    names it: what is not checked is said, and never passed over."""
    if "configuration" not in authorization:
        if bound:
            raise AuthorizationError("authorization names no configuration")
        return
    if configuration is None:
        raise AuthorizationError("authorization names a configuration, and there is none here to compare it with")
    configuration.check(authorization)
