"""Thin Orca CLI adapter.

Only reusable Orca operations live here: no application-specific rules,
authorization policy or workflow semantics. Every call returns the confirmed
``result`` object of Orca's JSON envelope; nothing is inferred.
"""
from __future__ import annotations

import json
import subprocess
import time
from dataclasses import dataclass
from typing import Any, Callable, Mapping


def directory(worktree: str) -> str:
    """Path inside ``<repo>::<path>`` or, for a folder, ``<repo>::<path>::workspace:<id>``."""
    return worktree.partition("::")[2].partition("::workspace:")[0]


def ended(liveness: Any) -> bool | None:
    """Whether a worker is no longer there. Only these answers of Orca tell; any other one does not."""
    return {"exited": True, "live": False, "running": False}.get(liveness) if isinstance(liveness, str) else None


class OrcaError(RuntimeError):
    """Orca is unavailable or answered without confirmation. ``code`` is the one it gave, if any."""

    def __init__(self, message: str, code: str | None = None):
        super().__init__(message)
        self.code = code


class OrcaMismatch(OrcaError):
    """Orca answered of another dispatch, or in no form a record of one has: nothing of it is of the one asked."""


class OrcaUnreachable(OrcaError):
    """Orca did not run, or did not answer in time: another question would not either."""


@dataclass(frozen=True)
class Inventory:
    """The workers Orca listed, one per dispatch.

    With ``incomplete``, they prove who is there, never that nobody else is. Pages
    are read one after another: it is not a picture of a single moment.
    """

    workers: list[dict[str, Any]]
    pages: int
    incomplete: str | None = None

    @property
    def active(self) -> list[dict[str, Any]]:
        """Workers that may still hold resources: a terminal state is not proof of exit, only ``exited`` is."""
        return [w for w in self.workers if w["liveness"] != "exited"]

    def summary(self) -> dict[str, Any]:
        active = self.active
        return {"total": len(self.workers), "active": len(active),
                "unverifiable": sum(w["liveness"] == "unverifiable" for w in active), "pages": self.pages,
                "complete": self.incomplete is None, **({"detail": self.incomplete} if self.incomplete else {})}


_IDENTITY = ("dispatchId", "taskId", "state", "liveness")


Runner = Callable[[list[str]], Any]


def _worker(found: Any) -> dict[str, Any]:
    if not isinstance(found, dict):
        raise OrcaError("invalid worker inventory: entry must be an object")
    for key in _IDENTITY:
        if not isinstance(found.get(key), str) or not found[key]:
            raise OrcaError(f"invalid worker inventory: {key} missing")
    return {key: found[key] for key in _IDENTITY}


def _part(found: Any, name: str) -> Mapping[str, Any]:
    """An object inside another; an empty one if it came in any other form."""
    part = found.get(name) if isinstance(found, Mapping) else None
    return part if isinstance(part, Mapping) else {}


def identified(found: Any, dispatch: str, key: str = "dispatch") -> dict[str, Any]:
    """What Orca says of a dispatch, whoever asked it, if it says that it is of this one: the end of another is not its end."""
    if not isinstance(found, Mapping):
        raise OrcaMismatch(f"invalid worker record for {dispatch}")
    if found.get(key) != dispatch:
        raise OrcaMismatch(f"Orca answered with another dispatch than {dispatch}")
    return dict(found)


def summarized(found: Any, dispatch: str) -> dict[str, Any] | None:
    """State and liveness of one dispatch, whoever asked; None if there is none. Without both it says nothing that can be used."""
    if found is None:
        return None
    found = identified(found, dispatch, "dispatchId")
    for key in ("state", "liveness"):
        if not isinstance(found.get(key), str) or not found[key]:
            raise OrcaMismatch(f"invalid worker record for {dispatch}: {key} missing")
    return found


def observed(found: Any, dispatch: str) -> dict[str, Any]:
    """The same of a whole worker record. What has to be known of it is, and the rest is None if it did not come as it should."""
    found = identified(found, dispatch)
    for key in ("run", "task", "state", "liveness", "worktree", "started_at"):
        if not isinstance(found.get(key), str) or not found[key]:
            raise OrcaMismatch(f"invalid worker record for {dispatch}: {key} missing")
    text = lambda value: value if isinstance(value, str) and value else None  # noqa: E731
    return {**found, "host": text(found.get("host")), **{
        name: {key: text(_part(found, name).get(key)) for key in ("requested", "launched")} for name in ("runtime", "model")}}


def same_execution(worker: Mapping[str, Any], execution: Mapping[str, Any]) -> bool:
    """Whether what Orca told of a dispatch is of the execution that was registered: its liveness and claim are of no other."""
    return all(worker.get(key) == execution.get(key) for key in ("dispatch", "run", "task"))


class Orca:
    PAGES, SECONDS = 200, 120  # more than this is not read: the inventory is then incomplete

    def __init__(self, executable: str = "orca", timeout: int = 90, runner: Runner | None = None):
        self.executable, self.timeout = executable, timeout
        self.runner = runner or self._run

    def _run(self, args: list[str]) -> str:
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=self.timeout)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise OrcaUnreachable(f"orca unavailable: {type(exc).__name__}") from None
        if proc.returncode != 0:
            try:  # the same envelope tells why
                code = json.loads(proc.stdout)["error"]["code"]
            except (ValueError, KeyError, TypeError):
                code = None
            raise OrcaError(f"{' '.join(args[:3])} exited {proc.returncode}: {proc.stderr.strip()[:300]}", code)
        return proc.stdout

    def _json(self, args: list[str]) -> dict[str, Any]:
        raw = self.runner([self.executable, *args])
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError as exc:  # it answered, and what it answered is no answer: not that it is unavailable
            raise OrcaMismatch(f"invalid JSON from orca: {exc}") from None
        error = data.get("error") if isinstance(data, dict) else None
        if isinstance(data, dict) and data.get("ok") is False:  # it says that it did not, and maybe why
            code = error.get("code") if isinstance(error, dict) else None
            raise OrcaError(f"unconfirmed Orca response{f': {code}' if code else ''}", code)
        if not isinstance(data, dict) or data.get("ok") is not True or not isinstance(data.get("result"), dict):
            raise OrcaMismatch("Orca answered in no form a confirmation or an error has")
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

    def inventory(self) -> Inventory:
        """Every worker, whatever its state: no filter of Orca keeps all those that may be running.

        Raises if not even the first page can be used. Any failure or doubt after it
        leaves the inventory incomplete.
        """
        found: dict[str, dict[str, Any]] = {}
        pages, cursors, cursor, total, deadline = 0, set(), None, None, time.monotonic() + self.SECONDS
        while True:
            try:
                total, cursor = self._page(cursor, total, found)
                pages += 1
                if cursor is None:
                    problem = None if len(found) == total else f"{len(found)} workers were listed of {total}"
                elif cursor in cursors:
                    problem = "Orca repeated a page"
                elif pages >= self.PAGES or time.monotonic() > deadline:
                    problem = f"only {len(found)} workers of {total} were read"
                else:
                    cursors.add(cursor)
                    continue
            except OrcaError as exc:
                if not pages:
                    raise
                problem = str(exc)
            return Inventory(list(found.values()), pages, problem)

    def _page(self, cursor: str | None, total: int | None, found: dict[str, dict[str, Any]]) -> tuple[int, str | None]:
        """Read one page into ``found``; how many workers there are, and where the next page starts."""
        result = self._json(["orchestration", "worker-list", "--limit", "100", "--full", "--json",
                             *(["--cursor", cursor] if cursor else [])])
        workers, page, scope = result.get("workers"), result.get("page"), result.get("scope")
        if not isinstance(workers, list):
            raise OrcaError("invalid worker inventory: workers must be a list")
        if not isinstance(page, dict) or type(page.get("total")) is not int or type(page.get("hasMore")) is not bool:
            raise OrcaError("invalid worker inventory: Orca does not say how many there are")
        # All are read before any is kept: one of them not understood must not hide the others.
        listed = [_worker({**w, "state": w.get("workerState"), "liveness": _part(
            _part(w, "projection"), "liveness").get("verdict")} if isinstance(w, dict) else w)
            for w in workers]
        for worker in listed:
            known = found.setdefault(worker["dispatchId"], worker)
            if known != worker:
                if known["liveness"] == "exited":
                    found[worker["dispatchId"]] = worker
                raise OrcaError(f"Orca listed {worker['dispatchId']} twice, and not the same")
        if not isinstance(scope, dict) or scope.get("source") != "all":
            # Called from a terminal bound to a Run, Orca lists that Run alone.
            raise OrcaError("Orca listed the workers of one Run, not all")
        following = page.get("nextCursor")
        if page["hasMore"] != (isinstance(following, str) and bool(following)) or total not in (None, page["total"]):
            raise OrcaError("the pages of the worker inventory contradict each other")
        return page["total"], following or None

    def seen(self, dispatch: str) -> dict[str, Any] | None:
        """State and liveness of one dispatch, read by its id; None if Orca says there is none."""
        try:
            worker = _worker(self._json(["orchestration", "worker-show", "--dispatch", dispatch, "--json"]))
        except OrcaError as exc:
            if exc.code == "dispatch_not_found":
                return None
            raise
        return summarized(worker, dispatch)

    def worker(self, dispatch: str) -> dict[str, Any]:
        """One dispatch as Orca recorded it: identifiers, launch settings and state.

        ``launched`` is what Orca passed to the agent runtime, not what the runtime did.
        """
        result = self._json(["orchestration", "worker-show", "--dispatch", dispatch, "--full", "--json"])
        record, worker = result.get("dispatch"), result.get("worker")
        options = worker.get("startOptions") if isinstance(worker, dict) else None
        projection = _part(result, "projection")
        if not isinstance(record, dict) or record.get("id") != dispatch or not isinstance(options, dict):
            raise OrcaMismatch(f"invalid worker record for {dispatch}")
        if any(part.get("dispatchId", dispatch) != dispatch for part in (result, worker, projection)):
            raise OrcaMismatch(f"Orca answered with another dispatch than {dispatch}")  # its end would not be of this one
        asked, launched = (_part(_part(options, "launch"), name) for name in ("requested", "effective"))
        return observed({
                 "dispatch": dispatch, "run": record.get("runId"), "task": record.get("taskId"),
                 "state": worker.get("state"), "liveness": _part(projection, "liveness").get("verdict"),
                 "host": _part(record, "hostScope").get("hostId"), "worktree": worker.get("worktreeId"), "started_at": record.get("dispatchedAt"),
                 "runtime": {"requested": asked.get("agent"), "launched": launched.get("agent")},
                 "model": {"requested": asked.get("model"), "launched": launched.get("model")}}, dispatch)

    def _shown(self, selector: str) -> dict[str, Any]:
        found = self._json(["worktree", "show", "--worktree", selector, "--json"]).get("worktree")
        return found if isinstance(found, dict) else {}

    def place(self, selector: str, repository: str) -> dict[str, Any] | None:
        """What one worktree has now, asked for by what is known of it; None if Orca knows none.

        By its id, it has to be that one. By a branch or an issue, which other repositories
        may have too, it has to say it is of ``repository`` and has what was asked.
        """
        try:
            found = self._shown(selector)
        except OrcaError as exc:
            if exc.code == "selector_not_found":
                return None
            raise
        form, _, asked = selector.partition(":")
        branch = str(found.get("branch") or "").removeprefix("refs/heads/") or None
        issue = found.get("linkedIssue")
        named = {"id": found.get("id"), "branch": branch, "issue": str(issue)}.get(form)
        if not isinstance(found.get("id"), str) or named != asked or (
                form != "id" and str(found.get("projectId")).lower() != f"github:{repository}".lower()):
            raise OrcaError(f"{selector}: Orca answered with another worktree", "another_resource")
        return {"id": found["id"], "branch": branch, "head": found.get("head"),
                "linked": {"issue": issue, "pr": found.get("linkedPR")}}

    def worktree(self, selector: str) -> dict[str, str]:
        """The host and directory a selector names now, if every identifier Orca gives agrees."""
        found = self.worktree_info(selector)
        return {"host": found["host"], "directory": found["directory"]}

    def worktree_info(self, selector: str) -> dict[str, str]:
        """The same, with the id Orca gives the worktree: ``<repo>::<path>``."""
        found = self._shown(selector)
        host, path, identity = found.get("hostId"), found.get("path"), found.get("identity") or {}
        if not all(isinstance(v, str) and v for v in (host, path, found.get("id"))) or directory(found["id"]) != path:
            raise OrcaError(f"{selector} does not name one worktree")
        form, _, asked = selector.partition(":")
        named = {"id": found["id"], "identity": identity.get("key")}.get(form)
        if named != asked or (identity and identity.get("executionHostId") != host):
            raise OrcaError(f"{selector}: Orca answered with another worktree")
        return {"id": found["id"], "host": host, "directory": path}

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
