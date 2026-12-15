"""Work Units of software development: an issue, or a PR that came from none.

An issue's unit keeps its identity when its PR appears. It has one PR at a time,
and how that PR is known is kept with it.
"""
from __future__ import annotations

import json
import re
from typing import Any

from sawe.journal import Journal
from sawe.work_unit import ResourceRef, WorkUnit

from . import DOMAIN

ISSUE, PULL_REQUEST = "issue", "pull_request"
GOAL = "change_delivered"
# How the PR of an issue's unit is known, from the weakest: somebody said so,
# GitHub links them, the operation itself created the PR. Only the first is
# nothing but a statement.
ASSOCIATIONS = ("declared", "closes_issue", "created_by_operation")
VERIFIED = {"declared": False, "closes_issue": True, "created_by_operation": True}

_TARGET = re.compile(r"([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#(\d+)")
_HOST = "github.com/"


def parse(target: str) -> tuple[str, int]:
    match = _TARGET.fullmatch(target)
    if not match:
        raise ValueError("target must be owner/repo#number")
    return match[1], int(match[2])


def reference(repository: str, kind: str, number: int) -> ResourceRef:
    return ResourceRef(_HOST + repository, kind, str(number))


def unit_id(repository: str, *, issue: int | None = None, pr: int | None = None) -> str:
    if pr is not None:
        return f"{repository}#pr{pr}"
    if issue is not None:
        return f"{repository}#{issue}"
    raise ValueError("a work unit needs an issue or a PR")


def unit(repository: str, *, issue: int | None = None, pr: int | None = None,
         profile: str | None = None) -> WorkUnit:
    """The unit of ``issue``, if there is one, else of ``pr``."""
    if issue is not None:
        return WorkUnit(DOMAIN, unit_id(repository, issue=issue), reference(repository, ISSUE, issue), GOAL, profile)
    return WorkUnit(DOMAIN, unit_id(repository, pr=pr), reference(repository, PULL_REQUEST, pr or 0), GOAL, profile)


def record(journal: Journal, identifier: str) -> dict[str, Any] | None:
    """One unit in the words of this domain; its PR is the one last seen with it."""
    stored = journal.unit(DOMAIN, identifier)
    if stored is None:
        return None
    subject = stored["subject"]
    found = {"unit_id": stored["unit_id"], "repository": subject.namespace.removeprefix(_HOST),
             "issue": int(subject.identifier) if subject.kind == ISSUE else None,
             "pr": int(subject.identifier) if subject.kind == PULL_REQUEST else None, "pr_basis": None,
             "profile": stored["profile"], "updated_at": stored["updated_at"]}
    locator = stored["locator"]
    if found["issue"] is not None:
        pulls = [r for r in journal.references(DOMAIN, identifier) if r["ref"].kind == PULL_REQUEST]
        if pulls:
            found.update(pr=int(pulls[-1]["ref"].identifier), pr_basis=pulls[-1]["basis"])
            locator = pulls[-1]["locator"]
    return {**found, "refs": json.dumps([locator] if locator else [])}


def observe(journal: Journal, repository: str, *, issue: int | None = None, pr: int | None = None,
            profile: str | None = None, basis: str | None = None, url: str | None = None) -> dict[str, Any]:
    """Keep the unit as it was just seen. It never replaces how its PR was known."""
    item = unit(repository, issue=issue, pr=pr, profile=profile)
    journal.register_unit(item, locator=url if issue is None else None)
    if issue is not None and pr is not None:
        journal.refer(DOMAIN, item.id, reference(repository, PULL_REQUEST, pr), basis=basis,
                      source="github" if basis else None, verified=VERIFIED.get(basis), locator=url)
    return record(journal, item.id)  # type: ignore[return-value]


def associate(journal: Journal, operation_id: str, identifier: str, pr: int, basis: str) -> dict[str, Any]:
    """Give an issue's unit its PR. A stronger basis replaces a weaker one, never the opposite."""
    if basis not in ASSOCIATIONS:
        raise ValueError(f"unknown basis of association: {basis}")
    stored = journal.unit(DOMAIN, identifier)
    weaker = ASSOCIATIONS[:ASSOCIATIONS.index(basis)]
    journal.refer(DOMAIN, identifier, ResourceRef(stored["subject"].namespace if stored else _HOST, PULL_REQUEST, str(pr)),
                  basis=basis, source={"declared": "caller", "closes_issue": "github"}.get(basis, operation_id),
                  verified=VERIFIED[basis], over=weaker, single=True, exclusive=True,
                  operation_id=operation_id, detail={"pr": pr})
    return record(journal, identifier)  # type: ignore[return-value]


def sharing(journal: Journal, repository: str, pr: int) -> list[str]:
    """Every unit this PR is known in: its own and those of the issues it is associated with."""
    return list(dict.fromkeys((unit_id(repository, pr=pr), *(
        u["unit_id"] for u in journal.units_with(DOMAIN, reference(repository, PULL_REQUEST, pr))))))


def of_pull(journal: Journal, repository: str, pr: int) -> dict[str, Any] | None:
    """The unit that started as an issue and now has this PR."""
    for stored in journal.units_with(DOMAIN, reference(repository, PULL_REQUEST, pr)):
        found = record(journal, stored["unit_id"])
        if found and found["pr"] == pr:
            return found
    return None
