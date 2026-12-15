"""Thin Orca CLI adapter.

Only reusable Orca operations live here: no application-specific rules,
authorization policy or workflow semantics. Every call returns the confirmed
``result`` object of Orca's JSON envelope; nothing is inferred.
"""
from __future__ import annotations

import json
import subprocess
from typing import Any, Callable


class OrcaError(RuntimeError):
    """Orca is unavailable or answered without confirmation."""


Runner = Callable[[list[str]], Any]


class Orca:
    def __init__(self, executable: str = "orca", timeout: int = 90, runner: Runner | None = None):
        self.executable, self.timeout = executable, timeout
        self.runner = runner or self._run

    def _run(self, args: list[str]) -> str:
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=self.timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise OrcaError(f"orca unavailable: {type(exc).__name__}") from None
        if proc.returncode != 0:
            raise OrcaError(f"{' '.join(args[:3])} exited {proc.returncode}: {proc.stderr.strip()[:300]}")
        return proc.stdout

    def _json(self, args: list[str]) -> dict[str, Any]:
        raw = self.runner([self.executable, *args])
        data = json.loads(raw) if isinstance(raw, str) else raw
        if not isinstance(data, dict) or data.get("ok") is not True or not isinstance(data.get("result"), dict):
            raise OrcaError("unconfirmed Orca response")
        return data["result"]

    def status(self) -> dict[str, Any]:
        return self._json(["status", "--json"])

    def workers(self) -> list[dict[str, Any]]:
        return self._json(["orchestration", "worker-list", "--json"]).get("workers", [])

    def agents(self) -> list[dict[str, Any]]:
        result = self._json(["agent", "list", "--json"])
        return result.get("agents") or result.get("sessions") or []

    def terminals(self) -> list[dict[str, Any]]:
        result = self._json(["terminal", "list", "--json"])
        return result.get("terminals") or []

    def worker_start(self, *, task: str, worktree: str, agent: str, model: str | None = None) -> dict[str, Any]:
        args = ["orchestration", "worker-start", "--task", task, "--worktree", worktree, "--agent", agent]
        if model:
            args += ["--model", model]
        return self._json([*args, "--full", "--json"])
