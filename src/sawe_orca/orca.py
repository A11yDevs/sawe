"""Thin Orca CLI adapter.

Only reusable Orca operations live here: no application-specific rules,
authorization policy or workflow semantics. Every call returns the confirmed
``result`` object of Orca's JSON envelope; nothing is inferred.
"""
from __future__ import annotations

import json
import subprocess
from typing import Any, Callable


def directory(worktree: str) -> str:
    """Path inside ``<repo>::<path>`` or, for a folder, ``<repo>::<path>::workspace:<id>``."""
    return worktree.partition("::")[2].partition("::workspace:")[0]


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
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError as exc:
            raise OrcaError(f"invalid JSON from orca: {exc}") from None
        if not isinstance(data, dict) or data.get("ok") is not True or not isinstance(data.get("result"), dict):
            raise OrcaError("unconfirmed Orca response")
        return data["result"]

    def status(self) -> dict[str, Any]:
        result = self._json(["status", "--json"])
        app = result.get("app")
        if not isinstance(app, dict) or type(app.get("running")) is not bool:
            raise OrcaError("invalid Orca status: app.running missing")
        runtime = result.get("runtime")
        if runtime is not None and not isinstance(runtime, dict):
            raise OrcaError("invalid Orca status: runtime must be an object")
        return result

    def workers(self) -> list[dict[str, Any]]:
        result = self._json(["orchestration", "worker-list", "--json"])
        workers = result.get("workers")
        if not isinstance(workers, list):
            raise OrcaError("invalid worker inventory: workers must be a list")
        for worker in workers:
            if not isinstance(worker, dict):
                raise OrcaError("invalid worker inventory: entry must be an object")
            for key in ("dispatchId", "taskId", "state", "liveness"):
                if not isinstance(worker.get(key), str) or not worker[key]:
                    raise OrcaError(f"invalid worker inventory: {key} missing")
        return workers

    TERMINAL_STATES = ("succeeded", "failed", "stopped", "cancelled")

    def active_workers(self, workers: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
        """Workers that may still hold resources: not terminal and not exited."""
        inventory = self.workers() if workers is None else workers
        # Conservative: a terminal state is not proof of exit. Only liveness
        # "exited" releases resources; anything else may still be running.
        return [w for w in inventory if w.get("liveness") != "exited"]

    def worker(self, dispatch: str) -> dict[str, Any]:
        """One dispatch as Orca recorded it: identifiers, launch settings and state.

        ``launched`` is what Orca passed to the agent runtime, not what the runtime did.
        """
        result = self._json(["orchestration", "worker-show", "--dispatch", dispatch, "--full", "--json"])
        record, worker = result.get("dispatch"), result.get("worker")
        options = worker.get("startOptions") if isinstance(worker, dict) else None
        verdict = (result.get("projection") or {}).get("liveness")
        if not isinstance(record, dict) or record.get("id") != dispatch or not isinstance(options, dict):
            raise OrcaError(f"invalid worker record for {dispatch}")
        launch, host = options.get("launch") or {}, (record.get("hostScope") or {}).get("hostId")
        asked, launched = launch.get("requested") or {}, launch.get("effective") or {}
        found = {"dispatch": dispatch, "run": record.get("runId"), "task": record.get("taskId"),
                 "state": worker.get("state"), "liveness": (verdict or {}).get("verdict"),
                 "host": host if isinstance(host, str) else None, "worktree": worker.get("worktreeId"), "started_at": record.get("dispatchedAt"),
                 "runtime": {"requested": asked.get("agent"), "launched": launched.get("agent")},
                 "model": {"requested": asked.get("model"), "launched": launched.get("model")}}
        for key in ("run", "task", "state", "liveness", "worktree", "started_at"):
            if not isinstance(found[key], str) or not found[key]:
                raise OrcaError(f"invalid worker record for {dispatch}: {key} missing")
        return found

    def worktree(self, selector: str) -> dict[str, str]:
        """The host and directory a selector names now, if every identifier Orca gives agrees."""
        found = self._json(["worktree", "show", "--worktree", selector, "--json"]).get("worktree")
        found = found if isinstance(found, dict) else {}
        host, path, identity = found.get("hostId"), found.get("path"), found.get("identity") or {}
        if not all(isinstance(v, str) and v for v in (host, path, found.get("id"))) or directory(found["id"]) != path:
            raise OrcaError(f"{selector} does not name one worktree")
        form, _, asked = selector.partition(":")
        named = {"id": found["id"], "identity": identity.get("key")}.get(form)
        if named != asked or (identity and identity.get("executionHostId") != host):
            raise OrcaError(f"{selector}: Orca answered with another worktree")
        return {"host": host, "directory": path}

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
        result = self._json([*args, "--full", "--json"])
        if not isinstance(result.get("dispatchId"), str) or not result["dispatchId"]:
            raise OrcaError("invalid dispatch receipt: dispatchId missing")
        return result
