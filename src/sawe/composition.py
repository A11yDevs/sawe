"""What a host puts together: the domains it serves and the commands they add.

Everything is given as objects already built. A profile chooses among them; it
never loads code, and being chosen authorizes nothing.
"""
from __future__ import annotations

import argparse
import re
from dataclasses import replace
from pathlib import Path
from typing import Any, Collection, Iterable, Mapping, Protocol, Sequence

from .domain import Domain
from .effective import Configuration
from .engine import Capability
from .journal import Journal, JournalReading
from .layout import ConfigLayout
from .profile import ProfileError, ProjectProfile, load_profile, resolve_domain

_NAMESPACE = re.compile(r"[a-z][a-z0-9-]*")


class CompositionError(ValueError):
    """What the host put together contradicts itself."""


class Runtime(Protocol):
    """One domain, with its observers and executors.

    Targets are names only the runtime reads. It may leave out any method after
    ``capabilities``: the command that needs it is then not offered, or refused
    for its profiles when another domain offers it.
    """

    domain: str  # what it writes as the domain of its Work Units
    capabilities: Collection[tuple[str, str]]  # what it can execute, by adapter and name

    attestations: Iterable[str]  # fields only the authorization may carry

    def options(self, command: str, parser: argparse.ArgumentParser) -> None:
        """Add the options of the domain to a command that every domain has."""

    def parameters(self, command: str, args: argparse.Namespace) -> dict[str, Any]:
        """Those options, as the arguments of the method that answers ``command``."""

    def record(self, row: Mapping[str, Any]) -> Mapping[str, Any]:
        """A journal record in the words of the domain."""

    def capability(self, adapter: str, name: str, spec: Mapping[str, Any], *, profile: ProjectProfile,
                   authorization: Mapping[str, Any], parameters: Mapping[str, Any],
                   journal: Journal) -> Capability: ...

    def status(self, journal: Journal) -> Mapping[str, Any]: ...

    # What the runtime says of itself. Each is False when it is left out.
    supports_dry_run: bool  # ``reconcile`` takes ``dry_run``
    supports_bindings: bool  # ``plan`` takes ``declared`` and ``bindings``
    supports_guided: bool  # it answers ``guided_parameters``

    def reconcile(self, journal: Journal, *, dry_run: bool = False) -> list[Mapping[str, Any]]:
        """``dry_run`` is only given to one that ``supports_dry_run``."""

    def next(self, journal: Journal, profile: ProjectProfile, target: str) -> Mapping[str, Any]: ...

    def context(self, journal: JournalReading, profile: ProjectProfile, target: str, **parameters: Any) -> Mapping[str, Any]:
        """What ``sawe.context.assemble`` makes of what the domain reads. It writes nowhere."""

    def compact(self, result: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def register(self, journal: Journal, profile: ProjectProfile, target: str, dispatch: str, purpose: str, *,
                 authorization: Mapping[str, Any], **parameters: Any) -> Mapping[str, Any]: ...

    def associate(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any],
                  **parameters: Any) -> Mapping[str, Any]: ...

    def track(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def close(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any], reason: str,
              authorization: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def recover(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any], dispatch: str | None,
                reason: str | None, authorization: Mapping[str, Any], *, dry_run: bool = False,
                reading: JournalReading | None = None) -> Mapping[str, Any]: ...

    def settling(self, operation: str, profile: str, located: Sequence[str] = ()) -> str:
        """The command with which a human authorizes closing an ``uncertain`` attempt. ``located``: the options that say
        which configuration and state are used."""

    def not_started(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any], reason: str,
                    authorization: Mapping[str, Any], *, settling: str | None = None,
                    reading: JournalReading | None = None) -> Mapping[str, Any]:
        """Settle an ``uncertain`` attempt that the executor proves to have started nothing, if a human authorized it.

        With ``reading``, only say what would be done. ``settling``: the command to tell, when an authorization is lacking."""

    def undelivered(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any], dispatch: str, reason: str,
                    authorization: Mapping[str, Any], *, settling: str | None = None) -> Mapping[str, Any]:
        """Give up an ``uncertain`` attempt whose task did not reach its executor: that it ran nothing is not proven."""

    def unanswered(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any], call: str, reason: str,
                   authorization: Mapping[str, Any], *, settling: str | None = None) -> Mapping[str, Any]:
        """Give up an ended operation held by one call without an answer: that it had no effect is not proven."""

    def plan(self, journal: JournalReading, profile: ProjectProfile, target: str, *, goal: str | None, limits: Any,
             **parameters: Any) -> Mapping[str, Any]:
        """``declared``, ``bindings`` and ``include_qualified`` are only given to one that ``supports_bindings``."""

    def guided_parameters(self, step: Mapping[str, Any], answer: Mapping[str, Any], profile: ProjectProfile, target: str,
                          **parameters: Any) -> tuple[str, Mapping[str, Any]]:
        """The capability and parameters of a planned step; ``sawe.guided.Blocked`` when it has none."""

    def guided_operations(self, journal: JournalReading, operations: list[Mapping[str, Any]]) -> list[Mapping[str, Any]]: ...

    def doctor(self, layout: ConfigLayout) -> list[Mapping[str, Any]]: ...


class Extension(Protocol):
    """Commands of one domain or integration, under a name of their own."""

    namespace: str
    help: str
    domain: str | None  # the only one its profiles may be of; None for any

    def register_commands(self, commands: Any, parents: Sequence[argparse.ArgumentParser]) -> None:
        """Add each command with ``commands.add_parser(name, parents=parents)`` and ``set_defaults(handler=...)``.

        A handler receives a ``sawe.cli.Context`` and returns what is printed. It
        delegates: effects only go through ``Context.perform``.
        """


class Composition:
    def __init__(self, runtimes: Iterable[Runtime] = (), extensions: Iterable[Extension] = (),
                 reserved: Collection[str] = ()):
        self.runtimes, self.extensions = tuple(runtimes), tuple(extensions)
        domains = [r.domain for r in self.runtimes]
        names = [e.namespace for e in self.extensions]
        for what, given in (("domain", domains), ("namespace", names)):
            repeated = sorted({n for n in given if given.count(n) > 1})
            if repeated:
                raise CompositionError(f"{what} registered twice: {', '.join(repeated)}")
        for extension in self.extensions:
            if not _NAMESPACE.fullmatch(extension.namespace):
                raise CompositionError(f"invalid namespace: {extension.namespace!r}")
            if extension.namespace in reserved:
                raise CompositionError(f"reserved namespace: {extension.namespace}")
            if extension.domain is not None and extension.domain not in domains:
                raise CompositionError(f"{extension.namespace} needs a domain that is not here: {extension.domain}")

    def offers(self, method: str) -> bool:
        return any(hasattr(r, method) for r in self.runtimes)

    def of(self, domain: str | None) -> Runtime | None:
        return next((r for r in self.runtimes if r.domain == domain), None)

    def select(self, definition: Domain) -> Runtime:
        """The one that has the name of the definition, or else the only one that can do something it declares."""
        named = self.of(definition.name)
        if named is not None:
            return named
        declared = {(spec["adapter"], name) for name, spec in definition.capabilities.items()}
        found = [r for r in self.runtimes if declared & set(r.capabilities)]
        if len(found) != 1:
            raise ProfileError(
                f"domain {definition.name} " + (f"fits more than one here: {', '.join(r.domain for r in found)}" if found
                                                else "is not served here; available: "
                                                     f"{', '.join(r.domain for r in self.runtimes) or 'none'}"))
        return found[0]

    def resolve(self, path: Path, domains_dir: Path) -> tuple[ProjectProfile, Domain, Runtime]:
        profile = load_profile(path)
        definition = resolve_domain(profile, domains_dir)
        runtime = self.select(definition)
        profile = load_profile(path, getattr(runtime, "attestations", ()))
        return replace(profile, configuration=Configuration(profile, definition, domains_dir, runtime, self.select)), definition, runtime
