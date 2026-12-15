"""Work Unit: the durable identity of some work, and the resources it refers to.

The kernel compares these values and never reads meaning into them: namespaces,
kinds, goals and the reasons for an association are words of the domain.
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote


@dataclass(frozen=True)
class ResourceRef:
    """A resource qualified by who names it; ``identifier`` is opaque."""
    namespace: str
    kind: str
    identifier: str

    def __post_init__(self):
        if not all(isinstance(v, str) and v for v in (self.namespace, self.kind, self.identifier)):
            raise ValueError("a resource needs a namespace, a kind and an identifier")

    @property
    def key(self) -> str:
        """One string per resource: equal only for equal references. It has no ``:``."""
        return "/".join(quote(v, safe="") for v in (self.namespace, self.kind, self.identifier))


@dataclass(frozen=True)
class WorkUnit:
    """What is worked on and to what end, whoever does it and whatever comes out of it."""
    domain: str
    id: str
    subject: ResourceRef
    goal: str
    profile: str | None = None

    def __post_init__(self):
        if not all(isinstance(v, str) and v for v in (self.domain, self.id, self.goal)):
            raise ValueError("a work unit needs a domain, an id and a goal")
