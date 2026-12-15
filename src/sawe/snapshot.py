"""Snapshots: the revisions of the resources that something was said about.

A snapshot maps a name chosen by the domain to a revision, or to None when it is
not known. A missing revision proves neither equality nor difference.
"""
from __future__ import annotations

from typing import Mapping


def known(snapshot: Mapping[str, str | None]) -> bool:
    return bool(snapshot) and all(snapshot.values())


def matches(mine: Mapping[str, str | None], theirs: Mapping[str, str | None]) -> bool | None:
    """Same revisions; None when the ones that are known cannot tell."""
    if any(mine[name] and theirs.get(name) and mine[name] != theirs[name] for name in mine):
        return False
    return True if known(mine) and known(theirs) and set(mine) == set(theirs) else None
