"""Work Unit: the durable identity of some work, and the resources it refers to.

The kernel compares these values and never reads meaning into them: namespaces,
kinds, goals and the reasons for an association are words of the domain.
"""
from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote


@dataclass(frozen=True)
class ResourceRef:
    """A resource qualified by who names it; ``identifier`` is opaque.

    None means one of them, not known which: it may be any other of its kind.
    """
    namespace: str
    kind: str
    identifier: str | None

    def __post_init__(self):
        if not all(isinstance(v, str) and v for v in (self.namespace, self.kind)) or (
                self.identifier is not None and not (isinstance(self.identifier, str) and self.identifier)):
            raise ValueError("a resource needs a namespace, a kind and an identifier, None if it is not known")

    @property
    def key(self) -> str:
        """One string per resource: equal only for equal references."""
        return f"{self.group}{self.identifier or ''}"

    @property
    def group(self) -> str:
        """What the keys of all the resources of this kind start with."""
        return f"{quote(self.namespace, safe='')}/{quote(self.kind, safe='')}/"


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
        if self.subject.identifier is None:
            raise ValueError("a work unit needs a known subject")
