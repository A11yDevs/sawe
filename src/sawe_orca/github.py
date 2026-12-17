"""Thin GitHub CLI adapter. Read-only operations used as observed facts."""
from __future__ import annotations

import json
import subprocess
from typing import Any, Callable, Mapping
from urllib.parse import quote

from sawe.context import Span


class GitHubError(RuntimeError):
    """gh is unavailable or returned invalid data. ``output``: what it printed all the same, if it ended with an error."""

    def __init__(self, message: str, output: str = ""):
        super().__init__(message)
        self.output = output


Runner = Callable[[list[str]], Any]


def head_repository(pull: Mapping[str, Any], repository: str) -> str | None:
    """Where the branch of a PR is: its repository or a fork; None if GitHub does not tell which, as when it was deleted."""
    if not pull.get("isCrossRepository"):
        return repository
    owner, name = (pull.get("headRepositoryOwner") or {}).get("login"), (pull.get("headRepository") or {}).get("name")
    return f"{owner}/{name}" if owner and name else None


_PAGES = 100  # of one hundred: more than that is not read
_PUBLICATIONS = {channel: "query($owner:String!,$name:String!,$number:Int!,$after:String){repository(owner:$owner,name:$name){"
                 f"pullRequest(number:$number){{{channel}(first:100,after:$after){{totalCount pageInfo{{hasNextPage endCursor}} "
                 f"nodes{{id url body includesCreatedEdit author{{login}} {fields}}}}}}}}}}}"
                 for channel, fields in (("comments", "createdAt"), ("reviews", "state submittedAt commit{oid}"))}


class GitHub:
    def __init__(self, executable: str = "gh", timeout: int = 60, runner: Runner | None = None):
        self.executable, self.timeout = executable, timeout
        self.runner = runner or self._run
        self.asked = Span()  # since whoever reads began to count

    def _run(self, args: list[str]) -> str:
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=self.timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise GitHubError(f"gh unavailable: {type(exc).__name__}") from None
        if proc.returncode != 0:
            raise GitHubError(f"{' '.join(args[:3])} exited {proc.returncode}: {proc.stderr.strip()[:300]}", proc.stdout)
        return proc.stdout

    def _json(self, args: list[str]) -> Any:
        with self.asked:
            raw = self.runner([self.executable, *args])
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError as exc:
            raise GitHubError(f"invalid JSON from gh: {exc}") from None
        if data is None:
            raise GitHubError("empty GitHub response")
        return data

    def issue(self, repository: str, number: int) -> dict[str, Any]:
        return self._json(["issue", "view", str(number), "--repo", repository,
                           "--json", "number,state,url,title,labels,milestone"])

    def pull_request(self, repository: str, number: int) -> dict[str, Any]:
        return self._json(["pr", "view", str(number), "--repo", repository,
                           "--json", "number,state,url,title,headRefOid,baseRefName,mergeable,isDraft"])

    def pull_request_state(self, repository: str, number: int) -> dict[str, Any]:
        """PR identity, merge state and checks, without what was published on it."""
        return self._json(["pr", "view", str(number), "--repo", repository,
                           "--json", "number,state,url,title,body,isDraft,mergedAt,headRefOid,baseRefOid,baseRefName,"
                           "mergeable,statusCheckRollup,closingIssuesReferences,"
                           "changedFiles,headRefName,milestone,isCrossRepository,headRepository,headRepositoryOwner"])

    def publications(self, repository: str, number: int) -> dict[str, Any]:
        """``comments`` and ``reviews`` of a PR and, in ``unlisted``, why there may be more of one of them.

        ``gh pr view`` gives lists that do not say whether they are whole, and which fields
        they have depends on its version. Here each publication comes with its text, commit and
        whether it was edited in one answer, and a list is whole only if GitHub says that there
        is no other page and how many there are. What was read of one that is not still counts.
        """
        found: dict[str, Any] = {"unlisted": {}}
        errors = []
        for channel in _PUBLICATIONS:
            items, why, error = self._publications(repository, number, channel)
            found[channel] = items
            if why is not None:
                found["unlisted"][channel] = why
            errors += [error] if error is not None and not items else []
        if len(errors) == len(_PUBLICATIONS):
            raise errors[0]  # it did not answer at all
        return found

    def _publications(self, repository: str, number: int, channel: str) -> tuple[list[dict[str, Any]], str | None, GitHubError | None]:
        """One of those lists, why it may not be whole and what failed, if something did."""
        owner, _, name = repository.partition("/")
        found: dict[str, dict[str, Any]] = {}
        why, cursor, passed = None, None, set()
        while True:
            failed = None
            try:
                answer = self._json(["api", "graphql", "-f", f"owner={owner}", "-f", f"name={name}", "-F", f"number={number}",
                                     *(["-f", f"after={cursor}"] if cursor else []), "-f", f"query={_PUBLICATIONS[channel]}"])
            except GitHubError as exc:  # gh ends with an error if there is any in the answer, which may have the rest
                try:
                    answer, failed = json.loads(exc.output), exc
                except ValueError:
                    return list(found.values()), str(exc), exc
            try:
                page = answer["data"]["repository"]["pullRequest"][channel]
                items, info, total = page["nodes"], page["pageInfo"], page["totalCount"]
                more, after = info["hasNextPage"], info["endCursor"]
            except (KeyError, TypeError):
                return list(found.values()), str(failed or "GitHub did not tell of them"), failed
            if not isinstance(items, list):
                items, why = [], "a list of them was not told"
            if type(total) is not int or type(more) is not bool or not isinstance(after, str | None):
                why = "GitHub did not tell how many there are"
            for item in items:
                if not isinstance(item, dict) or not all(isinstance(item.get(k), str) and (item[k] or k == "body") for k in ("id", "url", "body")):
                    why = "one of them was not told"
                elif (was := found.get(item["id"])) is not None and was != item:
                    why = "one of them was told in two ways"
                    found[item["id"]] = {**item, "includesCreatedEdit": None}  # which one is there now is not known
                else:
                    found[item["id"]] = item
            if failed is not None or answer.get("errors"):
                why = str(failed or "GitHub answered with errors")
            if more is False:
                return list(found.values()), why or (None if total == len(found) else f"{len(found)} of {total} were told"), None
            if more is not True or not after or after in passed or len(passed) >= _PAGES:
                return list(found.values()), why or f"no way to go on after {len(found)} of {total}", None
            passed.add(after)
            cursor = after

    def issue_state(self, repository: str, number: int) -> dict[str, Any]:
        """An issue and the PRs that GitHub says close it."""
        item = self._json(["issue", "view", str(number), "--repo", repository,
                           "--json", "number,state,url,title,milestone,closedByPullRequestsReferences"])
        if not isinstance(item, dict) or item.get("number") != number:
            raise GitHubError(f"invalid issue from gh: {repository}#{number}")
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
            raise GitHubError(f"invalid timeline from gh: {type(exc).__name__}") from None
        return [found[n] for n in sorted(found)]

    def is_pull_request(self, repository: str, number: int) -> bool:
        """Issues and PRs share one numbering; only GitHub tells which one a number is."""
        item = self._json(["api", f"repos/{repository}/issues/{number}"])
        if not isinstance(item, dict) or item.get("number") != number:
            raise GitHubError(f"invalid issue from gh: {repository}#{number}")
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
            raise GitHubError(f"invalid commits from gh: {type(exc).__name__}") from None

    def pull_request_paths(self, repository: str, number: int, expected: Any) -> list[str] | None:
        """Every path the PR touches, old names of renamed files included; None if incomplete."""
        pages = self._json(["api", f"repos/{repository}/pulls/{number}/files?per_page=100", "--paginate", "--slurp"])
        try:
            files = [item for page in pages for item in page]
            paths = {item["filename"] for item in files} | {
                item["previous_filename"] for item in files if item.get("previous_filename")}
        except (AttributeError, KeyError, TypeError) as exc:
            raise GitHubError(f"invalid changed files from gh: {type(exc).__name__}") from None
        return sorted(paths) if files and len(files) == expected else None

    def check_applications(self, repository: str, head: str) -> dict[int, int]:
        """Application of each check run of ``head``, which the PR view does not publish."""
        pages = self._json(["api", f"repos/{repository}/commits/{head}/check-runs?per_page=100",
                            "--paginate", "--slurp"])
        try:
            return {run["id"]: run["app"]["id"] for page in pages for run in page["check_runs"] if run.get("app")}
        except (AttributeError, KeyError, TypeError) as exc:
            raise GitHubError(f"invalid check runs from gh: {type(exc).__name__}") from None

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
            raise GitHubError(f"invalid branch rules from gh: {type(exc).__name__}") from None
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
            raise GitHubError("invalid workflow runs from gh")
        latest: dict[Any, dict[str, Any]] = {}
        for run in sorted(runs, key=lambda r: str(r.get("created_at") or "")):
            latest[run.get("workflow_id") or run.get("name"), run.get("event")] = run
        return sorted({str(run.get("name")) for run in latest.values() if run.get("conclusion") == "action_required"})

    @staticmethod
    def pull_artifacts(pull: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Normalize comments and reviews as observable artifacts: those there are, whatever is ``unlisted``.

        A review that was not submitted yet is of nobody but its author: it is counted in its list, and it is no publication.
        """
        artifacts = []
        for comment in pull.get("comments") or ():
            artifacts.append({"channel": "comment", "id": comment.get("id") or comment.get("url"),
                              "url": comment.get("url"), "snapshot": comment.get("createdAt"),
                              "edited": comment.get("includesCreatedEdit"),
                              "body": comment.get("body") or ""})
        for review in pull.get("reviews") or ():
            if review.get("state") == "PENDING":
                continue
            artifacts.append({"channel": "review", "id": review.get("id") or review.get("url"),
                              "url": review.get("url"), "snapshot": review.get("submittedAt"),
                              "edited": review.get("includesCreatedEdit"),
                              "commit": (review.get("commit") or {}).get("oid"),
                              "state": review.get("state"), "body": review.get("body") or ""})
        return artifacts

    def auth_status(self) -> str:
        raw = self.runner([self.executable, "auth", "status"])
        return raw if isinstance(raw, str) else str(raw)
