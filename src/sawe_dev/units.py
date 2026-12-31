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
# the body of the PR closes it while its base is an integration branch, GitHub
# links them, the operation itself created the PR. Only the first is nothing
# but a statement.
ASSOCIATIONS = ("declared", "closes_issue_body", "closes_issue", "created_by_operation")
VERIFIED = {
    "declared": False,
    "closes_issue_body": True,
    "closes_issue": True,
    "created_by_operation": True,
}
# A closing keyword of GitHub, then the issue: ``#N`` or ``owner/repo#N``.
_CLOSING = re.compile(
    r"(?<![A-Za-z0-9_-])(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s+(?:([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+))?#([1-9][0-9]*)(?![0-9A-Za-z_])",
    re.IGNORECASE,
)
_FENCE = re.compile(r"^[ \t]{0,3}(`{3,}|~{3,})")
_INLINE = re.compile(r"(`+)(?:(?!\1).)+?\1", re.DOTALL)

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
            profile: str | None = None, basis: str | None = None, url: str | None = None,
            unless: tuple[str, str] | None = None) -> dict[str, Any]:
    """Keep the unit as it was just seen, with its PR, or nothing. It never replaces how its PR was known. ``unless``: as in the journal."""
    item = unit(repository, issue=issue, pr=pr, profile=profile)
    journal.register_unit(item, locator=url if issue is None else None, unless=unless, reference=None if issue is None or pr is None else {
        "ref": reference(repository, PULL_REQUEST, pr), "basis": basis, "verified": VERIFIED.get(basis), "locator": url,
        "source": ("github_pr_body" if basis == "closes_issue_body" else "github") if basis else None})
    return record(journal, item.id)  # type: ignore[return-value]


def seen(journal: Journal, identifier: str, profile: str, pr: int | None) -> bool:
    """Whether the unit is kept already as one of ``profile``, and with that PR, if it has one."""
    stored = journal.unit(DOMAIN, identifier)
    return stored is not None and stored["profile"] == profile and (pr is None or any(
        ref.kind == PULL_REQUEST and ref.identifier == str(pr)
        for ref in (stored["subject"], *(r["ref"] for r in journal.references(DOMAIN, identifier)))))


def associate(journal: Journal, operation_id: str, identifier: str, pr: int, basis: str,
              revision: int | None = None) -> dict[str, Any]:
    """Give an issue's unit its PR. A stronger basis replaces a weaker one, never the opposite.

    ``revision``: that of the operation it was found by; if the operation changed since, nothing is recorded.
    """
    if basis not in ASSOCIATIONS:
        raise ValueError(f"unknown basis of association: {basis}")
    stored = journal.unit(DOMAIN, identifier)
    weaker = ASSOCIATIONS[:ASSOCIATIONS.index(basis)]
    journal.refer(DOMAIN, identifier, ResourceRef(stored["subject"].namespace if stored else _HOST, PULL_REQUEST, str(pr)),
                  basis=basis, source={"declared": "caller", "closes_issue_body": "github_pr_body",
                                       "closes_issue": "github"}.get(basis, operation_id),
                  verified=VERIFIED[basis], over=weaker, single=True, exclusive=True,
                  operation_id=operation_id, detail={"pr": pr}, revision=revision)
    return record(journal, identifier)  # type: ignore[return-value]


def _prose(body: str) -> str:
    """The body without what is quoted as code: fenced blocks, closed by a fence of their own marker at least as long,
    and inline code spans."""
    kept: list[str] = []
    fence: str | None = None
    for line in body.split("\n"):
        opened = _FENCE.match(line)
        if fence is None:
            if opened:
                fence = opened[1]
            else:
                kept.append(line)
        elif opened and opened[1][0] == fence[0] and len(opened[1]) >= len(fence) and not line.strip()[len(opened[1]):].strip():
            fence = None
    return _INLINE.sub(" ", "\n".join(kept))


def closing_issues_from_body(body: str | None, repository: str) -> list[int]:
    """The issues of ``repository`` the body of a PR says it closes, outside code: what GitHub would close on merge
    into the default branch. Another repository's are not this one's."""
    if not isinstance(body, str) or not body:
        return []
    numbers = {int(found[2]) for found in _CLOSING.finditer(_prose(body))
               if found[1] is None or found[1].casefold() == repository.casefold()}
    return sorted(numbers)


def of_pull(journal: Journal, repository: str, pr: int) -> dict[str, Any] | None:
    """The unit that started as an issue and now has this PR."""
    for stored in journal.units_with(DOMAIN, reference(repository, PULL_REQUEST, pr)):
        found = record(journal, stored["unit_id"])
        if found and found["pr"] == pr:
            return found
    return None
