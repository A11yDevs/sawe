"""Thin GitHub CLI adapter. Read-only operations used as observed facts."""
from __future__ import annotations

import json
import re
import subprocess
from typing import Any, Callable, Iterator, Mapping
from urllib.parse import quote, urlsplit

from sawe.context import Span
from sawe.coordination import Problem
from sawe_dev.published import COMMENT, REVIEW, SCOPES, Page, Publication, Published, gather, publication

from .orca import noted, shown_text


class GitHubError(RuntimeError):
    """gh is unavailable or returned invalid data. ``output``: what it printed all the same, if it ended with an error.

    ``recorded``: what of it may be kept besides its type. ``ours``: every word of the message is of this adapter. Without
    it, the message may have what somebody else wrote: it is only shown."""

    def __init__(self, message: str, output: str = "", *, recorded: str | None = None, ours: bool = False):
        super().__init__(message)
        self.output, self.recorded, self.ours = output, recorded, ours


class GitHubMismatch(GitHubError):
    """GitHub answered, and not about what was asked or not in the form it has: no reading, and not that it is unavailable."""


Runner = Callable[[list[str]], Any]

_PAGES = 100  # of one hundred: more than that is not read
_QUERIES = {kind: "query($owner:String!,$name:String!,$number:Int!,$after:String){repository(owner:$owner,name:$name){nameWithOwner "
            f"pullRequest(number:$number){{number headRefOid baseRefOid {SCOPES[kind]}(first:100,after:$after){{"
            "totalCount pageInfo{hasNextPage endCursor} nodes{id fullDatabaseId url body includesCreatedEdit author{login} "
            f"{fields}}}}}}}}}}}" for kind, fields in ((COMMENT, "createdAt"), (REVIEW, "state submittedAt commit{oid}"))}
_PULL = re.compile(r"^https?://[^/]+/([^/]+/[^/]+)/pull/(\d+)$")
_ITEM = re.compile(r"https?://[^/\s]+/([^/\s]+/[^/\s]+)/(issues|pull)/([0-9]+)")
_ADDRESS = {COMMENT: re.compile(r"#issuecomment-(\d+)$"), REVIEW: re.compile(r"#pullrequestreview-(\d+)$")}
_REVIEW_PATH = re.compile(r"/([^/]+/[^/]+)/pull/([0-9]+)/?")
_REVIEW_FRAGMENT = re.compile(r"pullrequestreview-([0-9]+)")


def _identifier(value: Any) -> int | None:
    """A database id as ``publication`` reads it: a number, or one spelled in ASCII digits."""
    if isinstance(value, str) and value.isascii() and value.isdigit():
        value = int(value)
    return value if type(value) is int and value > 0 else None


def _foreign_review(node: Any, repository: str, number: int) -> bool:
    """Whether the locator of a review says, in a form GitHub gives, that it is of another PR or another review.

    Read by its parts: a query between path and fragment says nothing of which object it is. One in no
    form recognized here is no contradiction, and none proves anything either.
    """
    url = node.get("url") if isinstance(node, Mapping) else None
    try:
        parts = urlsplit(url) if isinstance(url, str) else None
    except ValueError:
        return False
    path = _REVIEW_PATH.fullmatch(parts.path) if parts and parts.scheme in ("http", "https") else None
    fragment = _REVIEW_FRAGMENT.fullmatch(parts.fragment) if path else None
    if fragment is None:
        return False
    told = _identifier(node.get("fullDatabaseId"))
    return (path[1].casefold() != repository.casefold() or int(path[2]) != number
            or told is not None and told != int(fragment[1]))


def _envelope(answer: Any, channel: str, repository: str, number: int, outage: bool,
              ) -> tuple[tuple[Any, Any, Mapping[str, Any], Mapping[str, Any]] | None, str | None, str | None]:
    """((name, number, PR, connection) or None, why nothing of it is lent, what of it is in no form or of another PR).

    What came is checked first, whatever else failed: a part in another form, or a name or number of
    another PR, is integrity. Only then is what did not come a gap, in an answer with errors; in one
    without, it is of no PR.
    """
    gap = "GitHub did not tell of them" + ("" if outage else ": its answer is of no PR")
    if answer is None:  # gh failed, and printed nothing that is JSON
        return None, gap, None if outage else gap
    if not isinstance(answer, Mapping):
        wrong = f"an answer of the {channel} of {repository}#{number} is in no form an answer has"
        return None, wrong, wrong
    part = lambda holder, key: holder.get(key) if isinstance(holder, Mapping) else None  # noqa: E731
    data = answer.get("data")
    scope = part(data, "repository")
    pull = part(scope, "pullRequest")
    named, told, connection = part(scope, "nameWithOwner"), part(pull, "number"), part(pull, channel)
    wrong = [name for name, value in (("data", data), ("repository", scope), ("pullRequest", pull), (channel, connection))
             if value is not None and not isinstance(value, Mapping)]
    wrong += ["nameWithOwner"] if named is not None and not isinstance(named, str) else []
    wrong += ["number"] if told is not None and type(told) is not int else []
    wrong += [key for key in ("headRefOid", "baseRefOid") if not _revision(part(pull, key))]
    if wrong:
        why = f"an answer of the {channel} of {repository}#{number} has {', '.join(wrong)} in no form an answer has"
        return None, why, why
    if isinstance(named, str) and named.casefold() != repository.casefold() or type(told) is int and told != number:
        why = Problem(f"an answer was of {named}#{told}, not about {repository}#{number}",
                      f"an answer was of another PR, not about {repository}#{number}")
        return None, why, why
    if connection is None:
        return None, gap, None if outage else gap
    return (named, told, pull, connection), None, None


def _publication(kind: str, item: Any) -> Publication | None:
    """A node of one of those lists. An address that names another object leaves it without a number."""
    if not isinstance(item, Mapping):
        return None
    inside = lambda name, key: found.get(key) if isinstance(found := item.get(name), Mapping) else None  # noqa: E731
    number, address = item.get("fullDatabaseId"), _ADDRESS[kind].search(str(item.get("url") or ""))
    if address and str(number) != address[1]:
        number = None
    return publication(kind, number=number, node=item.get("id"), body=item.get("body"), url=item.get("url"),
                       at=item.get("createdAt" if kind == COMMENT else "submittedAt"), edited=item.get("includesCreatedEdit"),
                       author=inside("author", "login"), **({} if kind == COMMENT else {
                           "state": item.get("state"), "commit": inside("commit", "oid")}))


def _about(repository: Any, number: Any, asked: str) -> tuple[str, int] | None:
    """The PR an answer says it is about, under the name it was asked by: GitHub does not distinguish letter case in them."""
    if not isinstance(repository, str) or type(number) is not int:
        return None
    return (asked if repository.casefold() == asked.casefold() else repository), number


def _revision(value: Any) -> bool:
    """Whether a revision came in the form one has, or did not come: not told is not known, another form is no answer."""
    return value is None or isinstance(value, str) and bool(value)


def _malformed(items: Any, info: Any, more: Any, after: Any, total: Any, at: tuple[Any, Any], outage: bool) -> str | None:
    """What of a page of a verified PR is in no form a page has. What did not come is only not known.

    An answer with errors may leave out where the next page starts; one that says it has none to tell has to say it.
    """
    wrong = [name for name, bad in (
        ("nodes", items is not None and not isinstance(items, list)),
        ("pageInfo", info is not None and not isinstance(info, Mapping)),
        ("hasNextPage", more is not None and type(more) is not bool),
        ("endCursor", after is not None and not isinstance(after, str) or more is True and not after and not outage),
        ("totalCount", total is not None and (type(total) is not int or total < 0)),
        ("headRefOid", not _revision(at[0])), ("baseRefOid", not _revision(at[1]))) if bad]
    return f"a page of GitHub has {', '.join(wrong)} in no form a page has" if wrong else None


def identified(pull: Any, repository: str, number: int) -> dict[str, Any]:
    """The state of a PR, if it says itself that it is of this one, at revisions in the form they have."""
    # ``gh pr view`` names the repository of a PR nowhere but in its address.
    said = _PULL.search(str(pull.get("url") or "")) if isinstance(pull, dict) else None
    if said is None or pull.get("number") != int(said[2]) or _about(said[1], pull["number"], repository) != (repository, number):
        raise GitHubMismatch(f"invalid PR from GitHub: the answer is not about {repository}#{number}", ours=True)
    if wrong := [key for key in ("headRefOid", "baseRefOid") if not _revision(pull.get(key))]:
        raise GitHubMismatch(f"invalid PR from GitHub: {', '.join(wrong)} in no form a revision has", ours=True)
    return pull


def located(item: Mapping[str, Any], kind: str, repository: str, number: int) -> dict[str, str]:
    """``url``, as GitHub gave it, if it is the one of this issue (``issues``) or PR (``pull``); otherwise nothing is told of it."""
    said = _ITEM.fullmatch(url) if isinstance(url := item.get("url"), str) else None
    return {"url": url} if said and (said[1].casefold(), said[2], int(said[3])) == (repository.casefold(), kind, number) else {}


def head_repository(pull: Mapping[str, Any], repository: str) -> str | None:
    """Where the branch of a PR is: its repository or a fork; None if GitHub does not tell, as when it was deleted."""
    if pull.get("isCrossRepository") is False:
        return repository
    owner, name = (part.get(key) if isinstance(part := pull.get(field), Mapping) else None
                   for field, key in (("headRepositoryOwner", "login"), ("headRepository", "name")))
    return f"{owner}/{name}" if all(isinstance(part, str) and part for part in (owner, name)) else None


class GitHub:
    def __init__(self, executable: str = "gh", timeout: int = 60, runner: Runner | None = None):
        self.executable, self.timeout = executable, timeout
        self.runner = runner or self._run
        self.asked = Span()  # since whoever reads began to count

    def _run(self, args: list[str]) -> str:
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=self.timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise GitHubError(f"gh unavailable: {type(exc).__name__}", recorded=type(exc).__name__, ours=True) from None
        if proc.returncode != 0:
            raise GitHubError(f"{' '.join(args[:3])} exited {proc.returncode}: {shown_text(proc.stderr) or ''}", proc.stdout,
                              recorded=f"{' '.join(args[1:3])} exited {proc.returncode}")
        return proc.stdout

    def _json(self, args: list[str]) -> Any:
        with self.asked:
            raw = self.runner([self.executable, *args])
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError as exc:
            raise GitHubMismatch(f"invalid JSON from gh: {exc}", ours=True) from None
        if data is None:
            raise GitHubMismatch("empty GitHub response", ours=True)
        return data

    def issue(self, repository: str, number: int) -> dict[str, Any]:
        return self._json(["issue", "view", str(number), "--repo", repository,
                           "--json", "number,state,url,title,labels,milestone"])

    def pull_request(self, repository: str, number: int) -> dict[str, Any]:
        return self._json(["pr", "view", str(number), "--repo", repository,
                           "--json", "number,state,url,title,headRefOid,baseRefName,mergeable,isDraft"])

    def pull_request_state(self, repository: str, number: int) -> dict[str, Any]:
        """PR identity, revisions, merge state and checks, without what was published on it."""
        pull = self._json(["pr", "view", str(number), "--repo", repository,
                           "--json", "number,state,url,title,body,isDraft,mergedAt,headRefOid,baseRefOid,baseRefName,"
                           "mergeable,statusCheckRollup,closingIssuesReferences,"
                           "changedFiles,headRefName,milestone,isCrossRepository,headRepository,headRepositoryOwner"])
        return identified(pull, repository, number)

    def publications(self, repository: str, number: int) -> Published:
        """The comments and the reviews of a PR, each list with how much of it was read.

        ``gh pr view`` gives lists that do not say whether they are whole. Here a list is whole
        only if every answer says that it is of this PR, at the same revisions, how many there are and that
        there is no other page. What failed is in
        the coverage of its own list, and what was read before it still counts.
        """
        return Published(tuple(gather(kind, self._pages(repository, number, kind), (repository, number)) for kind in SCOPES))

    def _pages(self, repository: str, number: int, kind: str) -> Iterator[Page]:
        channel, (owner, _, name) = SCOPES[kind], repository.partition("/")
        cursor, passed = None, set()
        while True:
            failed = None
            try:
                answer = self._json(["api", "graphql", "-f", f"owner={owner}", "-f", f"name={name}", "-F", f"number={number}",
                                     *(["-f", f"after={cursor}"] if cursor else []), "-f", f"query={_QUERIES[kind]}"])
            except GitHubMismatch as exc:  # it answered, and what it answered is no answer
                yield Page((), False, None, noted(exc), integrity=noted(exc))
                return
            except GitHubError as exc:  # gh ends with an error if there is any in the answer, which may have the rest
                failed = noted(exc)
                try:
                    answer = json.loads(exc.output)
                except ValueError:
                    answer = None
            outage = bool(failed or isinstance(answer, Mapping) and answer.get("errors"))
            # The same answer is classified alike, whether gh returned it or ended with it.
            found, why, integrity = _envelope(answer, channel, repository, number, outage)
            if found is None:
                yield Page((), False, None, failed or why, integrity=integrity)
                return
            named, told, pull, page = found
            items, info, total = page.get("nodes"), page.get("pageInfo"), page.get("totalCount")
            about = _about(named, told, repository)
            # Of which PR it is, in no form a name or a number has, or not said by an answer without errors: nothing of it is lent.
            if about is None and not outage:
                why = f"an answer of the {channel} of {repository}#{number} does not say in its form which PR it is of"
                yield Page((), False, None, failed or why, integrity=why)
                return
            why = failed or ("GitHub answered with errors" if outage else None)
            more, after = (info.get("hasNextPage"), info.get("endCursor")) if isinstance(info, Mapping) else (None, None)
            at = (pull.get("headRefOid"), pull.get("baseRefOid"))
            malformed = _malformed(items, info, more, after, total, at, outage)
            if type(total) is not int or total < 0 or type(more) is not bool:
                why, total = why or "GitHub did not tell how many there are", total if type(total) is int and total >= 0 else None
            if not isinstance(items, list):
                items, why = [], why or "a page of them was not told"
            observations = []
            for item in items:
                if kind == REVIEW and _foreign_review(item, repository, number):
                    malformed = malformed or "a review locator contradicts the PR of its collection"
                    observations.append(None)
                else:
                    observations.append(_publication(kind, item))
            # What it is of was verified: what came of it in its form still counts, beside what did not.
            yield Page(observations, more is False and not malformed, total, why or malformed,
                       at if all(isinstance(revision, str) and revision for revision in at) else None, about, malformed)
            if malformed or more is not True or not isinstance(after, str) or not after or after in passed or len(passed) >= _PAGES:
                return  # the last one, or no way to go on
            passed.add(after)
            cursor = after

    def issue_state(self, repository: str, number: int) -> dict[str, Any]:
        """An issue and the PRs that GitHub says close it."""
        item = self._json(["issue", "view", str(number), "--repo", repository,
                           "--json", "number,state,url,title,milestone,closedByPullRequestsReferences"])
        if not isinstance(item, dict) or item.get("number") != number:
            raise GitHubError(f"invalid issue from gh: {repository}#{number}", ours=True)
        # An address in no form recognized here is no contradiction. One of another object is: nothing of the answer is of this issue.
        said = _ITEM.fullmatch(str(item.get("url") or ""))
        if said and (said[1].casefold(), int(said[3])) != (repository.casefold(), number):
            raise GitHubMismatch(f"invalid issue from gh: the answer is not about {repository}#{number}", ours=True)
        return item

    def pulls_mentioning(self, repository: str, number: int) -> list[dict[str, Any]]:
        """PRs of the same repository that mention an issue. A mention says nothing else."""
        pages = self._json(["api", f"repos/{repository}/issues/{number}/timeline?per_page=100", "--paginate", "--slurp"])
        found: dict[int, dict[str, Any]] = {}
        try:
            for event in (event for page in pages for event in page):
                item = ((event.get("source") or {}).get("issue") or {}) if event.get("event") == "cross-referenced" else {}
                if item.get("pull_request") and (item.get("repository") or {}).get("full_name") == repository:
                    found[item["number"]] = {"pr": item["number"], "state": item.get("state")}
        except (AttributeError, KeyError, TypeError) as exc:
            raise GitHubError(f"invalid timeline from gh: {type(exc).__name__}", ours=True) from None
        return [found[n] for n in sorted(found)]

    def is_pull_request(self, repository: str, number: int) -> bool:
        """Issues and PRs share one numbering; only GitHub tells which one a number is."""
        item = self._json(["api", f"repos/{repository}/issues/{number}"])
        if not isinstance(item, dict) or item.get("number") != number:
            raise GitHubError(f"invalid issue from gh: {repository}#{number}", ours=True)
        return item.get("pull_request") is not None

    def pull_created_at(self, repository: str, number: int) -> Any:
        return self._json(["pr", "view", str(number), "--repo", repository, "--json", "createdAt"]).get("createdAt")

    def pull_commits(self, repository: str, number: int) -> tuple[str | None, dict[str, Any]]:
        """Branch of the PR and the date of each of its commits, oldest first."""
        pull = self._json(["pr", "view", str(number), "--repo", repository, "--json", "headRefName,commits"])
        try:
            return pull.get("headRefName"), {commit["oid"]: commit.get("committedDate")
                                             for commit in pull.get("commits") or ()}
        except (AttributeError, KeyError, TypeError) as exc:
            raise GitHubError(f"invalid commits from gh: {type(exc).__name__}", ours=True) from None

    def pull_request_paths(self, repository: str, number: int, expected: Any) -> list[str] | None:
        """Every path the PR touches, old names of renamed files included; None if incomplete."""
        pages = self._json(["api", f"repos/{repository}/pulls/{number}/files?per_page=100", "--paginate", "--slurp"])
        try:
            files = [item for page in pages for item in page]
            paths = {item["filename"] for item in files} | {
                item["previous_filename"] for item in files if item.get("previous_filename")}
        except (AttributeError, KeyError, TypeError) as exc:
            raise GitHubError(f"invalid changed files from gh: {type(exc).__name__}", ours=True) from None
        return sorted(paths) if files and len(files) == expected else None

    def check_applications(self, repository: str, head: str) -> dict[int, int]:
        """Application of each check run of ``head``, which the PR view does not publish."""
        pages = self._json(["api", f"repos/{repository}/commits/{head}/check-runs?per_page=100",
                            "--paginate", "--slurp"])
        try:
            return {run["id"]: run["app"]["id"] for page in pages for run in page["check_runs"] if run.get("app")}
        except (AttributeError, KeyError, TypeError) as exc:
            raise GitHubError(f"invalid check runs from gh: {type(exc).__name__}", ours=True) from None

    def required_checks(self, repository: str, branch: str) -> list[dict[str, Any]]:
        """Checks GitHub requires now to merge into ``branch``: rulesets and classic protection."""
        name = quote(branch, safe="")
        pages = self._json(["api", f"repos/{repository}/rules/branches/{name}?per_page=100",
                            "--paginate", "--slurp"])
        protection = self._json(["api", f"repos/{repository}/branches/{name}"])
        try:
            found = {(check["context"], check.get("integration_id")) for page in pages for rule in page
                     if rule["type"] == "required_status_checks"
                     for check in rule["parameters"]["required_status_checks"]}
            classic = (protection.get("protection") or {}).get("required_status_checks") or {}
            pinned = {(check["context"], check.get("app_id")) for check in classic.get("checks") or ()}
            found |= pinned | {(name, None) for name in classic.get("contexts") or ()
                               if name not in {context for context, _ in pinned}}
        except (AttributeError, KeyError, TypeError) as exc:
            raise GitHubError(f"invalid branch rules from gh: {type(exc).__name__}", ours=True) from None
        # -1 is how classic protection spells "any application".
        return [{"name": name, "app": app if type(app) is int and app > 0 else None}
                for name, app in sorted(found, key=str)]

    def runs_awaiting_approval(self, repository: str, head: str) -> list[str]:
        """Workflows of ``head`` whose latest run GitHub holds until a maintainer approves it.

        Not the ``action_required`` conclusion of a check run, which did execute.
        """
        data = self._json(["api", f"repos/{repository}/actions/runs?head_sha={head}&per_page=100"])
        runs = data.get("workflow_runs") if isinstance(data, dict) else None
        if not isinstance(runs, list):
            raise GitHubError("invalid workflow runs from gh", ours=True)
        latest: dict[Any, dict[str, Any]] = {}
        for run in sorted(runs, key=lambda r: str(r.get("created_at") or "")):
            latest[run.get("workflow_id") or run.get("name"), run.get("event")] = run
        return sorted({str(run.get("name")) for run in latest.values() if run.get("conclusion") == "action_required"})

    def auth_status(self) -> str:
        raw = self.runner([self.executable, "auth", "status"])
        return raw if isinstance(raw, str) else str(raw)
