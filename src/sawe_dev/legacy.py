"""Journals written before they had a version, when they only knew issues and PRs.

That format named this domain's concepts, so only this domain can translate it.
What an old record does not say stays unknown.
"""
from __future__ import annotations

import json
import sqlite3

from sawe.journal import Imported
from sawe.work_unit import ResourceRef

from . import DOMAIN
from .units import PULL_REQUEST, VERIFIED, reference, unit

# Columns added one release after another; any of them may be missing.
_ADDED = ("profile", "worktree", "task", "dispatch_id", "origin", "run_id", "expectation", "observation")


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in connection.execute(f"pragma table_info({table})")}


def upgrade(connection: sqlite3.Connection) -> Imported:
    """From the unversioned format to version 1, inside the caller's transaction."""
    for column in _ADDED:
        if column not in _columns(connection, "operations"):
            connection.execute(f"alter table operations add column {column} text")
    connection.execute("drop index if exists operations_active_worktree")
    connection.execute("alter table operations rename column worktree to resource")
    for column in ("executor", "domain", "unit_id"):  # not recorded then: unknown, not presumed
        connection.execute(f"alter table operations add column {column} text")

    result = Imported()
    if _columns(connection, "work_units"):
        for row in map(dict, connection.execute("select * from work_units").fetchall()):
            issue, pr, repository = row["issue"], row["pr"], row["repository"]
            item = unit(repository, issue=issue, pr=pr, profile=row["profile"])
            if item.id != row["unit_id"]:
                raise ValueError(f"work unit {row['unit_id']} does not match its issue or PR")
            urls = [u for u in json.loads(row["refs"] or "[]") if u]
            first = urls.pop(0) if pr is not None and urls else None
            result.units.append((item, first if issue is None else None, row["updated_at"]))
            if issue is not None and pr is not None:
                basis = row.get("pr_basis")
                result.references.append((item, reference(repository, PULL_REQUEST, pr), basis,
                                          VERIFIED.get(basis), first, row["updated_at"]))
            result.references += [(item, ResourceRef(item.subject.namespace, "url", url), None, None, url,
                                   row["updated_at"]) for url in urls]
        connection.execute("drop table work_units")
    known = {item.id for item, _, _ in result.units}
    for row in connection.execute("select operation_id, expectation from operations where expectation is not null"):
        identifier = json.loads(row["expectation"]).get("work_unit")
        if identifier in known:
            result.operations[row["operation_id"]] = (DOMAIN, identifier)
    return result
