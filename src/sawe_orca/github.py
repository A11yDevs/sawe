"""Thin GitHub CLI adapter. Read-only operations used as observed facts."""
from __future__ import annotations

import json
import subprocess
from typing import Any, Callable, Mapping
from urllib.parse import quote


class GitHubError(RuntimeError):
    """gh is unavailable or returned invalid data."""


Runner = Callable[[list[str]], Any]


class GitHub:
    def __init__(self, executable: str = "gh", timeout: int = 60, runner: Runner | None = None):
        self.executable, self.timeout = executable, timeout
        self.runner = runner or self._run

    def _run(self, args: list[str]) -> str:
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=self.timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise GitHubError(f"gh unavailable: {type(exc).__name__}") from None
        if proc.returncode != 0:
            raise GitHubError(f"{' '.join(args[:3])} exited {proc.returncode}: {proc.stderr.strip()[:300]}")
        return proc.stdout

    def _json(self, args: list[str]) -> Any:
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
        """PR identity, merge state, comments, reviews and checks."""
        pull = self._json(["pr", "view", str(number), "--repo", repository,
                           "--json", "number,state,url,title,isDraft,mergedAt,headRefOid,baseRefOid,baseRefName,"
                           "mergeable,comments,reviews,statusCheckRollup,closingIssuesReferences,"
                           "files,changedFiles"])
        reviews = pull.get("reviews") or []
        if any(not review.get("url") for review in reviews):
            # ``gh pr view`` exposes only the node id of a review; reports refer to
            # reviews by the numeric id that REST publishes.
            pages = self._json(["api", f"repos/{repository}/pulls/{number}/reviews?per_page=100",
                                "--paginate", "--slurp"])
            urls = {item.get("node_id"): item.get("html_url")
                    for page in pages for item in (page if isinstance(page, list) else [page])}
            pull["reviews"] = [{**review, "url": review.get("url") or urls.get(review.get("id"))}
                               for review in reviews]
        return pull

    def required_checks(self, repository: str, branch: str) -> list[str]:
        """Checks GitHub requires now to merge into ``branch``: rulesets and classic protection."""
        name = quote(branch, safe="")
        pages = self._json(["api", f"repos/{repository}/rules/branches/{name}?per_page=100",
                            "--paginate", "--slurp"])
        protection = self._json(["api", f"repos/{repository}/branches/{name}"])
        try:
            contexts = {check["context"] for page in pages for rule in page
                        if rule["type"] == "required_status_checks"
                        for check in rule["parameters"]["required_status_checks"]}
            classic = (protection.get("protection") or {}).get("required_status_checks") or {}
            contexts |= set(classic.get("contexts") or ())
        except (AttributeError, KeyError, TypeError) as exc:
            raise GitHubError(f"invalid branch rules from gh: {type(exc).__name__}") from None
        return sorted(contexts)

    def runs_awaiting_approval(self, repository: str, head: str) -> list[str]:
        """Workflows of ``head`` that GitHub holds until a maintainer approves them."""
        data = self._json(["api", f"repos/{repository}/actions/runs?head_sha={head}&per_page=100"])
        runs = data.get("workflow_runs") if isinstance(data, dict) else None
        if not isinstance(runs, list):
            raise GitHubError("invalid workflow runs from gh")
        return sorted({str(run.get("name")) for run in runs if run.get("conclusion") == "action_required"})

    @staticmethod
    def pull_artifacts(pull: Mapping[str, Any]) -> list[dict[str, Any]]:
        """Normalize comments and reviews as observable artifacts."""
        artifacts = []
        for comment in pull.get("comments") or []:
            artifacts.append({"channel": "comment", "id": comment.get("id") or comment.get("url"),
                              "url": comment.get("url"), "snapshot": comment.get("createdAt"),
                              "body": comment.get("body") or ""})
        for review in pull.get("reviews") or []:
            artifacts.append({"channel": "review", "id": review.get("id") or review.get("url"),
                              "url": review.get("url"), "snapshot": review.get("submittedAt"),
                              "state": review.get("state"), "body": review.get("body") or ""})
        return artifacts

    def auth_status(self) -> str:
        raw = self.runner([self.executable, "auth", "status"])
        return raw if isinstance(raw, str) else str(raw)
