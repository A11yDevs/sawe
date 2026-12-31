"""Whose dispatches these are, and the worktree as a resource."""
from __future__ import annotations

from urllib.parse import quote

from sawe.work_unit import ResourceRef

EXECUTOR = "orca"


def worktree_ref(host: str | None, path: str | None) -> ResourceRef:
    """The worktree as a resource: a directory of a host, however a selector named it.

    Two workspaces in one directory are the same resource, because their files are.
    """
    return ResourceRef(EXECUTOR, "worktree", f"{quote(host, safe='')}:{path}" if host and path else None)
