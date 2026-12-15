"""Work Unit: the durable association of an issue/PR, its profile and operations."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class WorkUnit:
    id: str
    repository: str
    issue: int | None
    pr: int | None
    profile: str | None
    references: tuple[str, ...] = ()
    operations: tuple[str, ...] = ()


def unit_id(repository: str, *, issue: int | None = None, pr: int | None = None) -> str:
    if pr is not None:
        return f"{repository}#pr{pr}"
    if issue is not None:
        return f"{repository}#{issue}"
    raise ValueError("a work unit needs an issue or a PR")
