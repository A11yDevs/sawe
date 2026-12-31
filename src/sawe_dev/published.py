"""What was published on a PR, as facts: which object each one is, which version of it was read, and how much was read.

An integration translates what its source answers into these, and nothing here knows which one
it was. A field the source did not give, or gave in another form, is ``None``: not known. What
was read stands by itself; that there is nothing else is only known of a list that was read to
the end.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from hashlib import sha256
from typing import Any, Iterable, Mapping, Sequence

from sawe.coordination import Problem

COMMENT, REVIEW = "issue_comment", "review"
SCOPES = {COMMENT: "comments", REVIEW: "reviews"}
DISMISSED = "DISMISSED"  # it was published, and somebody contested it later
PENDING = "PENDING"  # a review that only its author sees
SUBMITTED_REVIEW_STATES = ("COMMENTED", "APPROVED", "CHANGES_REQUESTED", DISMISSED)


def version_of(body: str) -> str:
    """Which text it is, as it was sent or as it was read."""
    return sha256(body.encode("utf-8", "surrogatepass")).hexdigest()


@dataclass(frozen=True)
class Publication:
    """``number`` and ``node`` are the identity its source gives it; ``url`` is only where a person finds it."""
    kind: str
    number: int | None
    node: str | None
    body: str | None  # None: which text it has is not known
    url: str | None = None
    at: str | None = None
    edited: bool | None = None
    author: str | None = None
    state: str | None = None  # of a review
    commit: str | None = None  # the one its source ties a review to
    conflicting: bool = False
    ambiguous: bool = False  # another object came with its number, by which reports name it

    @property
    def key(self) -> str:
        return self.node or f"{self.kind}:{self.number}"

    @property
    def version(self) -> str | None:
        """Of the text: an edition is another one, of the same publication."""
        return None if self.body is None else version_of(self.body)

    def artifact(self) -> dict[str, Any]:
        """As reports are looked for in it."""
        return {"channel": "review" if self.kind == REVIEW else "comment", "kind": self.kind, "number": self.number, "node": self.node, "id": self.key,
                "url": self.url, "snapshot": self.at, "edited": self.edited, "version": self.version, "body": self.body or "",
                **({"commit": self.commit, "state": self.state} if self.kind == REVIEW else {}),
                **({"ambiguous": True} if self.ambiguous else {})}


def publication(kind: str, *, number: Any = None, node: Any = None, body: Any = None, **known: Any) -> Publication | None:
    """One of them, with what came in its own form; None if not even which one it is, or what it says, was told."""
    if isinstance(number, str) and number.isascii() and number.isdigit():
        number = int(number)  # 64 bits do not fit in every JSON number
    number = number if type(number) is int and 0 < number < 2 ** 63 else None
    node = node if isinstance(node, str) and node else None
    if not isinstance(body, str) or number is None and node is None:
        return None
    forms = {"url": str, "at": str, "edited": bool, "author": str, "state": str, "commit": str}
    return Publication(kind, number, node, body, **{k: v if isinstance(v, forms[k]) else None for k, v in known.items()})


@dataclass(frozen=True)
class Page:
    """One answer of a list. ``None`` among the items is one that could not be read.

    ``why`` and ``integrity`` are recorded as they are: one with a text of somebody else has to be a ``Problem``."""
    items: Sequence[Publication | None]
    last: bool  # its source says that there is no other
    total: int | None = None  # how many its source says there are, if it does
    why: str | None = None  # what is missing from this one
    snapshot: tuple[str, str] | None = None  # HEAD and base of the PR in the same answer
    about: tuple[str, int] | None = None  # the repository and the PR that the answer itself says it is about
    integrity: str | None = None  # what of it contradicts what was asked, or is in no form an answer has: not an outage


@dataclass(frozen=True)
class Coverage:
    """How much of one list was read. ``why`` is what is missing: without it, the list is whole."""
    scope: str
    read: int
    total: int | None = None
    why: str | None = None
    integrity: str | None = None  # an answer of something else, or in no form: what else was read still counts

    @property
    def complete(self) -> bool:
        return self.why is None

    def describe(self) -> dict[str, Any]:
        return {"complete": self.complete, "read": self.read, **({"total": self.total} if self.total is not None else {}),
                **({"why": self.why} if self.why else {}), **({"integrity": self.integrity} if self.integrity else {})}


@dataclass(frozen=True)
class Listed:
    """One list of a PR, as far as it was read."""
    items: tuple[Publication, ...]
    coverage: Coverage
    snapshots: frozenset[tuple[str, str]] = frozenset()
    about: tuple[str, int] | None = None  # the one PR all of it was verified to be of


def _twice(item: Publication) -> str:
    told = "one of them was told in two ways"
    return Problem(f"{told}: {item.url or item.key}", told)


def gather(kind: str, pages: Iterable[Page], about: tuple[str, int] | None = None) -> Listed:
    """The pages of one list together, however each one was asked for.

    ``about``: the PR they were asked of. A page whose answer does not say that it is of that
    one tells nothing of it. What was asked is never taken for what was answered.

    The same publication told twice counts once. Told in two ways, which one is there is not
    known: neither is chosen, and it stays as one whose text nobody knows.
    """
    found: dict[str, Publication] = {}
    why, last, totals, snapshots, integrity = None, False, [], set(), None
    for page in pages:
        if page.integrity and not page.items:  # an answer that is none says of no PR that it is about it
            integrity, why, last = page.integrity, why or page.integrity, False
            break
        if about is not None and page.about is not None and page.about != about:
            integrity = Problem(f"an answer was of {page.about[0]}#{page.about[1]}, not about {about[0]}#{about[1]}",
                                f"an answer was of another PR, not about {about[0]}#{about[1]}")
            why, last = why or integrity, False
            break
        if about is not None and page.about != about:  # nothing of it is lent; what is wrong with it is told all the same
            integrity, why, last = integrity or page.integrity, why or page.why or f"an answer was not about {about[0]}#{about[1]}", False
            break  # nor is what it says that comes next
        why, last = why or page.why, page.last
        if type(page.total) is int and page.total >= 0:
            totals += [page.total] if page.total not in totals else []
        else:
            why = why or "a page did not tell how many there are"
        if page.snapshot is None:
            why = why or "a page did not tell of which revisions of the PR it is"
        else:
            snapshots.add(page.snapshot)
        for item in page.items:
            if item is None:
                why = why or "one of them could not be read"
                continue
            if item.kind != kind:  # it may be there, and not as one of these
                why = why or "one of them is not of this list"
                continue
            if item.number is None:
                why = why or "one of them came without its number"
            if item.conflicting:
                why = why or _twice(item)
            known = found.setdefault(item.key, item)
            if known != item:
                same = {name: getattr(item, name) if getattr(item, name) == getattr(known, name) else None
                        for name in ("number", "url", "at", "edited", "author", "state", "commit")}
                found[item.key] = replace(known, **same, body=item.body if item.body == known.body else None, conflicting=True)
                why = why or _twice(item)
        if page.integrity:  # what came with it was read before, as far as it says; nothing after it is followed
            integrity, why, last = page.integrity, why or page.integrity, False
            break
    numbers = [item.number for item in found.values() if item.number is not None]
    if shared := {n for n in numbers if numbers.count(n) > 1}:
        why = why or "two of them came with the same number"
        found = {key: replace(item, ambiguous=True) if item.number in shared else item for key, item in found.items()}
    if why is None and len(totals) > 1:  # even if the last one is what was counted
        why = f"how many there are changed while they were read: {', '.join(map(str, totals))}"
    total = totals[0] if len(totals) == 1 else None
    if why is None and not last:
        why = f"the end was not reached after {len(found)}{'' if total is None else f' of {total}'}"
    if why is None and total not in (None, len(found)):
        why = f"{len(found)} of {total} were told"
    if why is None and len(snapshots) > 1:
        why = "the PR changed while it was read"
    ordered = sorted(found.values(), key=lambda item: (item.number is None, item.number or 0, item.key))  # not by how it arrived
    return Listed(tuple(ordered), Coverage(SCOPES[kind], len(found), total, why, integrity), frozenset(snapshots), about)


def _verified(kind: str, told: Sequence[Listed], about: tuple[str, int]) -> Listed:
    """One list, gathered again from what a transport made of it: its word that it is whole proves nothing."""
    pages = [] if told else [Page((), True, None, "nobody told of them", about=about)]
    for listed in told:
        why = None if listed.about == about else f"it was not verified to be about {about[0]}#{about[1]}"
        why = why or listed.coverage.why or ("it was told more than once" if len(told) > 1 else None)
        if listed.coverage.read != len(listed.items):
            why = why or f"{len(listed.items)} came of {listed.coverage.read} that were read"
        pages += [Page(listed.items, True, listed.coverage.total, why, revisions, listed.about, listed.coverage.integrity)
                  for revisions in listed.snapshots or (None,)]
    return gather(kind, pages, about)


@dataclass(frozen=True)
class Published:
    """Everything published on one PR that could be read, for whoever asks."""
    lists: tuple[Listed, ...] = ()

    @property
    def items(self) -> tuple[Publication, ...]:
        return tuple(item for listed in self.lists for item in listed.items)

    @property
    def withheld(self) -> tuple[Publication, ...]:
        """Known, and not published: a review nobody submitted."""
        return tuple(item for item in self.items if item.state == PENDING)

    @property
    def artifacts(self) -> list[dict[str, Any]]:
        return [item.artifact() for item in self.items if item.state != PENDING]

    @property
    def missing(self) -> dict[str, str]:
        """{list: why it may not be whole}."""
        return {listed.coverage.scope: listed.coverage.why for listed in self.lists if not listed.coverage.complete}

    @property
    def integrity(self) -> str | None:
        """What an answer of one of the lists contradicted of what was asked; None if none did."""
        return next((listed.coverage.integrity for listed in self.lists if listed.coverage.integrity), None)

    @property
    def gaps(self) -> list[tuple[str, str | None]]:
        """(reason, where): what could change a conclusion, and nobody read."""
        return [*((f"{scope}_not_read", None) for scope in self.missing),
                *(("conflicting_versions", item.url) for item in self.items if item.conflicting)]

    def of(self, repository: str, number: int) -> "Published":
        """The same, as what is known of this PR, whoever read it: every list there is, with what it proves by itself.

        A list that was not verified to be of this PR tells nothing, and one nobody told of is not empty.
        """
        return Published(tuple(_verified(kind, [x for x in self.lists if x.coverage.scope == scope], (repository, number))
                               for kind, scope in SCOPES.items()))

    def at(self, head: str | None, base: str | None) -> "Published":
        """The same, for a PR that was read at these revisions: one that moved meanwhile was not seen whole."""
        return replace(self, lists=tuple(
            listed if not listed.coverage.complete or head and base and listed.snapshots == {(head, base)} else
            replace(listed, coverage=replace(listed.coverage, why="the PR changed while it was read")) for listed in self.lists))

    def describe(self) -> dict[str, Any]:
        return {"coverage": {listed.coverage.scope: listed.coverage.describe() for listed in self.lists},
                **({"withheld": [{"publication": f"{p.kind}:{p.number}", "why": "not_submitted"} for p in self.withheld]}
                   if self.withheld else {})}


def describe_pull(pull: Mapping[str, Any], repository: str, number: int, head_repository: str | None) -> dict[str, Any]:
    """Which PR was read, at which revisions, and where its branch is: None if its source does not tell."""
    return {"repository": repository, "number": number, "head": pull.get("headRefOid"), "base": pull.get("baseRefOid"),
            "branch": pull.get("headRefName"), "head_repository": head_repository}
