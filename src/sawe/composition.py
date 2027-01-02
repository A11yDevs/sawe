"""What a host puts together: the domains it serves.

Everything is given as objects already built. A profile chooses among them; it
never loads code.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any, Collection, Iterable, Mapping, Protocol

from . import presets as preset_rules
from .domain import Domain
from .journal import Journal, JournalReading
from .layout import ConfigLayout
from .presets import Preset
from .profile import ProfileError, ProjectProfile, resolve_domain


class CompositionError(ValueError):
    """What the host put together contradicts itself."""


class Runtime(Protocol):
    """One domain, with its observers.

    Targets are names only the runtime reads. It may leave out any method after
    ``domain``: the capability that needs it is then not there for its profiles.
    """

    domain: str  # what it writes as the domain of its Work Units

    presets: Mapping[str, Preset]
    """What presets of this domain it offers, by ``id@version``. One that leaves it out offers none."""

    inputs: Mapping[str, Mapping[str, Any]]
    """What the domain adds to what a capability takes: by its name, ``properties``, ``required`` and ``example``."""

    def parameters(self, capability: str, given: Mapping[str, Any]) -> dict[str, Any]:
        """What was given of that, as the arguments of the method that answers ``capability``. What was not given is not there."""

    def check_profile(self, profile: ProjectProfile) -> None:
        """``ValueError``, with what to change, for a profile that every request would refuse. It reads nothing else."""

    def record(self, row: Mapping[str, Any]) -> Mapping[str, Any]:
        """A journal record in the words of the domain."""

    # What the runtime says of itself. It is False when it is left out.
    supports_dry_run: bool  # ``reconcile`` takes ``dry_run``

    def reconcile(self, journal: Journal, *, dry_run: bool = False) -> list[Mapping[str, Any]]:
        """``dry_run`` is only given to one that ``supports_dry_run``."""

    def next(self, journal: Journal, profile: ProjectProfile, target: str) -> Mapping[str, Any]: ...

    def context(self, journal: JournalReading, profile: ProjectProfile, target: str, **parameters: Any) -> Mapping[str, Any]:
        """What ``sawe.context.assemble`` makes of what the domain reads. It writes nowhere."""

    def compact(self, result: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def register(self, journal: Journal, profile: ProjectProfile, target: str, dispatch: str, purpose: str, **parameters: Any) -> Mapping[str, Any]: ...

    def associate(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any],
                  **parameters: Any) -> Mapping[str, Any]: ...

    def track(self, journal: Journal, profile: ProjectProfile, operation: Mapping[str, Any]) -> Mapping[str, Any]: ...

    def plan(self, journal: JournalReading, profile: ProjectProfile, target: str, *, declared: Collection[str], goal: str | None,
             limits: Any, **parameters: Any) -> Mapping[str, Any]:
        """``declared``: the capabilities that its domain names. One that takes ``proposed`` hands it to ``sawe.planning_basis.observed``,
        and has ``workflow.plan.check@1`` too: it is given only for that one."""

    def doctor(self, layout: ConfigLayout) -> list[Mapping[str, Any]]:
        """Of what all the profiles use. It runs nothing that a profile names."""

    def doctor_profile(self, layout: ConfigLayout, profile: ProjectProfile) -> list[Mapping[str, Any]]:
        """Of what only this profile names, and is asked only for it."""


class Composition:
    def __init__(self, runtimes: Iterable[Runtime] = ()):
        self.runtimes = tuple(runtimes)
        domains = [r.domain for r in self.runtimes]
        if repeated := sorted({n for n in domains if domains.count(n) > 1}):
            raise CompositionError(f"domain registered twice: {', '.join(repeated)}")
        self._offered: dict[int, Mapping[str, Preset]] = {}

    def of(self, domain: str | None) -> Runtime | None:
        return next((r for r in self.runtimes if r.domain == domain), None)

    def select(self, definition: Domain) -> Runtime:
        """The one that has the name of the definition, and no other."""
        found = self.of(definition.name)
        if found is None:
            raise ProfileError(f"domain {definition.name} is not served here; available: {', '.join(r.domain for r in self.runtimes) or 'none'}")
        return found

    def _offered_by(self, runtime: Runtime | None) -> Mapping[str, Preset]:
        if runtime is None:
            return {}
        key = id(runtime)
        if key not in self._offered:
            self._offered[key] = dict(getattr(runtime, "presets", None) or {})
        return self._offered[key]

    def describe(self, path: Path, domains_dir: Path) -> tuple[ProjectProfile, Domain, Runtime | None]:
        """Read one profile and resolve its preset with the presets of the host of its domain, if any."""
        raw = preset_rules.read(path)
        definition = resolve_domain(raw, domains_dir)
        runtime = self.of(definition.name)
        profile = preset_rules.resolved(raw, lambda: self._offered_by(runtime), definition.name)
        return profile, definition, runtime

    def resolve(self, path: Path, domains_dir: Path) -> tuple[ProjectProfile, Domain, Runtime]:
        profile, definition, runtime = self.describe(path, domains_dir)
        if runtime is None:
            runtime = self.select(definition)  # the refusal says which domains there are
        return profile, definition, runtime
