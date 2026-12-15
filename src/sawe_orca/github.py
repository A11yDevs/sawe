"""Thin GitHub CLI adapter. Read-only operations used as observed facts."""
from __future__ import annotations

import json
import subprocess
from typing import Any, Callable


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
        """PR identity, merge state, comments, reviews and checks in one read."""
        return self._json(["pr", "view", str(number), "--repo", repository,
                           "--json", "number,state,url,title,isDraft,mergedAt,headRefOid,baseRefName,"
                           "mergeable,comments,reviews,statusCheckRollup"])

    def auth_status(self) -> str:
        raw = self.runner([self.executable, "auth", "status"])
        return raw if isinstance(raw, str) else str(raw)
