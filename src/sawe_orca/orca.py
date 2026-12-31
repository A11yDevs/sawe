"""Thin Orca CLI adapter.

Only reusable Orca operations live here: no application-specific rules,
authorization policy or workflow semantics. Every call returns the confirmed
``result`` object of Orca's JSON envelope; nothing is inferred.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Any, Callable, Mapping

from sawe.coordination import Problem


def directory(worktree: str) -> str:
    """Path inside ``<repo>::<path>`` or, for a folder, ``<repo>::<path>::workspace:<id>``."""
    return worktree.partition("::")[2].partition("::workspace:")[0]


def ended(liveness: Any) -> bool | None:
    """Whether a worker is no longer there. Only these answers of Orca tell; any other one does not."""
    return {"exited": True, "live": False, "running": False}.get(liveness) if isinstance(liveness, str) else None


def one_line(text: Any) -> str | None:
    """What a failure says, for whoever reads it: one line, of a length to read, that a terminal shows as it is. It
    decides nothing."""
    if not isinstance(text, str):
        return None
    return "".join(c if c.isprintable() else "?" for c in " ".join(text.split())[:300]) or None


def homeless(text: Any) -> Any:
    """The same text without the home of the user, which it may have in a path; anything else as it is."""
    home = str(Path.home())
    return re.sub(re.escape(home) + r"(?![\w-])", "~", text) if isinstance(text, str) and home != os.sep else text


_SECRET = (
    (re.compile(r"(\w+://)[^/\s@]+@"), r"\1***@"),
    (re.compile(r"(?i)\b(bearer|basic)\s+[^\s,;\"']+"), r"\1 ***"),
    (re.compile(r"(?i)([\w-]*(?:token|secret|password|passwd|key|credential|authorization|sig|signature)s?[\\\"']*\s*[=:]\s*)"
                r"(?:\"[^\"]*\"|'[^']*'|[^\s,;&]+)"), r"\1***"),
    (re.compile(r"\b(?:sk-|gh[a-z]_|github_pat_|xox[a-z]-|AKIA|AIza|eyJ)[-\w.]{8,}"), "***"))


def shown_text(text: Any) -> str | None:
    """A text of somebody else, for a screen or an answer: one line, without the home nor what looks like a credential.
    That lowers the risk and does not end it, so such a text is never recorded (D-120-12)."""
    text = homeless(text)
    if isinstance(text, str):
        for form, instead in _SECRET:
            text = form.sub(instead, text)
    return one_line(text)


def noted(exc: BaseException) -> str:
    """A failure of a source, as an observation has it. Said in words of an adapter (``ours``), it is as it is. Any other
    has a text of somebody else: it is shown, and what is recorded is its type and its code, or that this is not known."""
    if getattr(exc, "ours", False) is True:
        return str(exc)
    kind = type(exc).__name__
    return Problem(shown_text(str(exc)) or kind, f"{kind}: {getattr(exc, 'recorded', None) or 'not known'}")


# The codes that were read of Orca. Any other is a text like any other: it is shown, and not recorded.
_CODES = frozenset({"another_resource", "busy", "consumer_fenced", "dispatch_not_found", "run_required", "runtime_unavailable",
                    "selector_not_found", "task_not_found"})


def known_code(code: Any) -> str | None:
    """The code, if it may be recorded; that it is not known, if it may not; None if there is none."""
    return None if code is None else code if isinstance(code, str) and code in _CODES else "not known"


class OrcaError(RuntimeError):
    """Orca is unavailable or answered without confirmation. ``code`` is the one it gave, if any.

    ``untouched``: it refused, and said itself that the command changed nothing. ``recorded``: all that the journal keeps
    of it besides its type, in words made here. The message may have what somebody else wrote: it is only shown (R124-14),
    unless whoever raises it says that every word of it is ``ours``."""

    def __init__(self, message: str, code: str | None = None, *, untouched: bool = False, recorded: str | None = None,
                 ours: bool = False):
        super().__init__(message)
        self.ours = ours
        self.code, self.untouched = code, untouched
        self.recorded = known_code(code) if recorded is None else recorded


class OrcaMismatch(OrcaError):
    """Orca answered of another dispatch, or in no form a record of one has: nothing of it is of the one asked.

    ``answered``: the dispatch it named instead, when it named one."""
    answered: Any = None


class OrcaUnreachable(OrcaError):
    """Orca did not run, or did not answer in time: another question would not either."""


class OrcaScope(OrcaError):
    """Orca answered, of one Run alone: there may be workers it did not list."""


@dataclass(frozen=True)
class Inventory:
    """The workers Orca listed, one per dispatch.

    With ``incomplete``, they prove who is there, never that nobody else is. Pages
    are read one after another: it is not a picture of a single moment.

    ``non_occupying`` names the ``unverifiable`` dispatches whose record proves, by its structure alone, that they
    hold nothing (Q03-R1, Q03-R2 of #60): ``transferred`` or ``not_materialized``. It frees their slot only when
    the inventory is complete.
    """

    workers: list[dict[str, Any]]
    pages: int
    incomplete: str | None = None
    non_occupying: Mapping[str, str] = field(default_factory=dict)

    def _holds_nothing(self, worker: Mapping[str, Any]) -> bool:
        return (self.incomplete is None and worker["liveness"] == "unverifiable"
                and worker["dispatchId"] in self.non_occupying)

    @property
    def active(self) -> list[dict[str, Any]]:
        """Workers that may still hold resources: a terminal state is not proof of exit, only ``exited`` is.

        In a complete inventory, an ``unverifiable`` one whose record proves it holds nothing does not count either.
        """
        return [w for w in self.workers if w["liveness"] != "exited" and not self._holds_nothing(w)]

    def summary(self) -> dict[str, Any]:
        active = self.active
        counts: dict[str, int] = {}
        for worker in self.workers:
            if self._holds_nothing(worker):
                reason = self.non_occupying[worker["dispatchId"]]
                counts[reason] = counts.get(reason, 0) + 1
        return {"total": len(self.workers), "active": len(active),
                "unverifiable": sum(w["liveness"] == "unverifiable" for w in active), "pages": self.pages,
                "complete": self.incomplete is None, **({"detail": self.incomplete} if self.incomplete else {}),
                **({"non_occupying": counts} if counts else {})}


_IDENTITY = ("dispatchId", "taskId", "state", "liveness")


Runner = Callable[[list[str]], Any]
# What tells Orca which terminal is calling, and so which Run it is bound to. The list of workers is read without it, and
# every other command with it. What tells which Orca answers (its profile, environment, pairing or source) is never
# removed: the inventory of another Orca would say it is of all, and be of others.
_CALLER_ENV = frozenset({"ORCA_AGENT_SESSION_ID", "ORCA_AGENT_SESSION_SPAWN_TOKEN", "ORCA_TERMINAL_HANDLE",
                         "ORCA_PANE_KEY", "ORCA_TAB_ID", "ORCA_WORKTREE_ID", "ORCA_WORKSPACE_ID", "ORCA_CLI_CWD"})
# Without them Orca guesses the caller by the directory, or by the only terminal there is. The root is in no worktree;
# the mark says that the caller has no terminal, and Orca then guesses none. It is internal to Orca, so it is tried only
# if the first way is not enough, and it never decides: ``_page`` does, by what Orca answered.
_LISTINGS: tuple[Mapping[str, str], ...] = ({}, {"ORCA_STRUCTURED_SESSION": "1"})


def _ask_again(raw: str) -> bool:
    """Whether ``worker-list`` answered, and not of every Run. An error or no answer at all is not asked again."""
    try:
        data = json.loads(raw)
    except ValueError:
        return False
    if not isinstance(data, dict) or data.get("ok") is not True or not isinstance(data.get("result"), dict):
        return False
    return _part(data["result"], "scope").get("source") != "all"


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


def _untouched(answer: Any) -> bool:
    """Whether an answer of Orca is a refusal that says that nothing changed: only the ``false`` of JSON says it."""
    return (isinstance(answer, Mapping) and answer.get("ok") is False
            and _part(_part(answer, "error"), "data").get("effectsApplied") is False)


# A dispatch never materialized holds nothing only once it ended without running.
_NOT_MATERIALIZED_STATES = frozenset({"failed", "cancelled", "stopped"})


def _non_occupying_reason(raw: Any, worker: Mapping[str, Any]) -> str | None:
    """Why an ``unverifiable`` dispatch holds nothing, if its record proves it by its structure alone; None if not.

    Both terminal keys have to be there, and null: a field that was not sent is no proof that there is none. Free
    text (``liveness.detail``) is never read.
    """
    if not isinstance(raw, Mapping) or worker["liveness"] != "unverifiable":
        return None
    if "terminalState" not in raw or raw["terminalState"] is not None:
        return None
    if "agentTerminalHandle" not in raw or raw["agentTerminalHandle"] is not None:
        return None
    projection = _part(raw, "projection")
    liveness, resource = _part(projection, "liveness"), _part(projection, "resource")
    if liveness.get("reason") == "handed_on" and resource.get("state") == "transferred":
        return "transferred"  # Q03-R1: its successor is listed on its own
    if (resource.get("state") == "absent" and resource.get("reason") == "not_materialized"
            and worker["state"] in _NOT_MATERIALIZED_STATES):
        return "not_materialized"  # Q03-R2
    return None


def _entry(raw: Any) -> tuple[dict[str, Any], str | None]:
    """One entry of ``worker-list --full``: the worker, and why it holds nothing if its record proves it."""
    worker = _worker({**raw, "state": raw.get("workerState"), "liveness": _part(
        _part(raw, "projection"), "liveness").get("verdict")} if isinstance(raw, dict) else raw)
    return worker, _non_occupying_reason(raw, worker)


def identified(found: Any, dispatch: str, key: str = "dispatch") -> dict[str, Any]:
    """What Orca says of a dispatch, whoever asked it, if it says that it is of this one: the end of another is not its end."""
    if not isinstance(found, Mapping):
        raise OrcaMismatch(f"invalid worker record for {dispatch}", ours=True)
    if found.get(key) != dispatch:
        mismatch = OrcaMismatch(f"Orca answered with another dispatch than {dispatch}", ours=True)
        mismatch.answered = found.get(key)  # the one it named, which is an identity of its own
        raise mismatch
    return dict(found)


def summarized(found: Any, dispatch: str) -> dict[str, Any] | None:
    """State and liveness of one dispatch, whoever asked; None if there is none. Without both it says nothing that can be used."""
    if found is None:
        return None
    found = identified(found, dispatch, "dispatchId")
    for key in ("state", "liveness"):
        if not isinstance(found.get(key), str) or not found[key]:
            raise OrcaMismatch(f"invalid worker record for {dispatch}: {key} missing", ours=True)
    return found


def observed(found: Any, dispatch: str) -> dict[str, Any]:
    """The same of a whole worker record. What has to be known of it is, and the rest is None if it did not come as it should."""
    found = identified(found, dispatch)
    for key in ("run", "task", "state", "liveness", "worktree", "started_at"):
        if not isinstance(found.get(key), str) or not found[key]:
            raise OrcaMismatch(f"invalid worker record for {dispatch}: {key} missing", ours=True)
    text = lambda value: value if isinstance(value, str) and value else None  # noqa: E731
    return {**found, "host": text(found.get("host")), **({"effort": text(found["effort"])} if "effort" in found else {}), **{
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
        if args[1:3] == ["orchestration", "worker-list"]:
            return self._list({}, args)
        return self._call(args)  # every other command is run where it was called, with the environment it was given

    def _list(self, first: dict[str, str], args: list[str]) -> str:
        """``worker-list`` as no terminal calls it: of a terminal bound to a Run, Orca lists only that Run.

        ``first`` is of one inventory alone: what its first page was read with, and so what the others are read with.
        """
        if os.path.dirname(args[0]):  # it is run from another directory, where a relative path is of another file
            try:
                args = [os.path.abspath(args[0]), *args[1:]]
            except OSError as exc:  # the directory it was called from is no longer there
                raise OrcaUnreachable(f"orca unavailable: {type(exc).__name__}", recorded=type(exc).__name__, ours=True) from None
        kept = {k: v for k, v in os.environ.items() if k not in _CALLER_ENV}
        raw = ""
        for listing in (dict(first),) if "--cursor" in args else _LISTINGS:
            first.clear()
            first.update(listing)
            raw = self._call(args, env={**kept, **listing}, cwd=os.path.abspath(os.sep))
            if not _ask_again(raw):
                break
        return raw  # of one Run whatever was tried: ``_page`` refuses it

    def _call(self, args: list[str], env: Mapping[str, str] | None = None, cwd: str | None = None) -> str:
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=self.timeout, env=env, cwd=cwd)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise OrcaUnreachable(f"orca unavailable: {type(exc).__name__}", recorded=type(exc).__name__, ours=True) from None
        except UnicodeDecodeError:
            raise OrcaMismatch("Orca answered what is not text", ours=True) from None
        if proc.returncode != 0:
            code, detail, untouched = None, shown_text(proc.stderr), False
            try:  # the same envelope tells why; of what it answered, only its code and message are said
                payload = json.loads(proc.stdout)
                error = payload.get("error") if isinstance(payload, dict) else None
                untouched = _untouched(payload)
                if isinstance(error, dict):
                    if isinstance(error.get("code"), str) and error["code"]:
                        code = error["code"]
                    detail = detail or shown_text(error.get("message"))
            except (ValueError, TypeError):
                pass
            asked, ended = " ".join(args[1:3]), f"exited {proc.returncode}"
            raise OrcaError(f"{os.path.basename(args[0])} {asked} {ended}{f' ({shown_text(code)})' if code else ''}: {detail or ''}",
                            code, untouched=untouched, recorded=f"{asked} {ended}{f' ({known_code(code)})' if code else ''}")
        return proc.stdout

    def _json(self, args: list[str], runner: Runner | None = None) -> dict[str, Any]:
        raw = (runner or self.runner)([self.executable, *args])
        try:
            data = json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError as exc:  # it answered, and what it answered is no answer: not that it is unavailable
            raise OrcaMismatch(f"invalid JSON from orca: {exc}", ours=True) from None
        error = data.get("error") if isinstance(data, dict) else None
        if isinstance(data, dict) and data.get("ok") is False:  # it says that it did not, and maybe why
            code = error.get("code") if isinstance(error, dict) else None
            why = shown_text(error.get("message")) if isinstance(error, dict) else None  # as with any other exit code (R124-16)
            raise OrcaError(": ".join(["unconfirmed Orca response", *([shown_text(str(code))] if code else []), *([why] if why else [])]),
                            code, untouched=_untouched(data),
                            recorded=f"{' '.join(args[:2])} refused{f' ({known_code(code)})' if code else ''}")
        if not isinstance(data, dict) or data.get("ok") is not True or not isinstance(data.get("result"), dict):
            raise OrcaMismatch("Orca answered in no form a confirmation or an error has", ours=True)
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
        non_occupying: dict[str, str] = {}
        runner = partial(self._list, {}) if self.runner == self._run else self.runner
        pages, cursors, cursor, total, deadline = 0, set(), None, None, time.monotonic() + self.SECONDS
        while True:
            try:
                total, cursor = self._page(cursor, total, found, non_occupying, runner)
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
            return Inventory(list(found.values()), pages, problem, non_occupying)

    def _page(self, cursor: str | None, total: int | None, found: dict[str, dict[str, Any]],
              non_occupying: dict[str, str], runner: Runner) -> tuple[int, str | None]:
        """Read one page into ``found`` and ``non_occupying``; how many workers there are, and where the next page starts."""
        result = self._json(["orchestration", "worker-list", "--limit", "100", "--full", "--json",
                             *(["--cursor", cursor] if cursor else [])], runner)
        workers, page, scope = result.get("workers"), result.get("page"), result.get("scope")
        if not isinstance(workers, list):
            raise OrcaError("invalid worker inventory: workers must be a list")
        if not isinstance(page, dict) or type(page.get("total")) is not int or type(page.get("hasMore")) is not bool:
            raise OrcaError("invalid worker inventory: Orca does not say how many there are")
        # All are read before any is kept: one of them not understood must not hide the others.
        listed = [_entry(w) for w in workers]
        for worker, reason in listed:
            dispatch = worker["dispatchId"]
            if dispatch in found:
                known, known_reason = found[dispatch], non_occupying.get(dispatch)
                if known != worker or known_reason != reason:
                    # Two answers of one dispatch: the one that may hold a slot is kept, and neither frees it.
                    if known["liveness"] == "exited" or (known_reason is not None and reason is None):
                        found[dispatch] = worker
                    non_occupying.pop(dispatch, None)
                    raise OrcaError(f"Orca listed {dispatch} twice, and not the same")
                continue
            found[dispatch] = worker
            if reason is not None:
                non_occupying[dispatch] = reason
        if not isinstance(scope, dict) or scope.get("source") != "all":
            # Called from a terminal bound to a Run, Orca lists that Run alone.
            raise OrcaScope("Orca listed the workers of one Run, not all")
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

        ``launched`` is what Orca passed to the agent runtime, not what the runtime did. ``effort`` is told apart from the
        model, even if it was asked for in its name.
        """
        result = self._json(["orchestration", "worker-show", "--dispatch", dispatch, "--full", "--json"])
        record, worker = result.get("dispatch"), result.get("worker")
        options = worker.get("startOptions") if isinstance(worker, dict) else None
        projection = _part(result, "projection")
        if not isinstance(record, dict) or record.get("id") != dispatch or not isinstance(options, dict):
            raise OrcaMismatch(f"invalid worker record for {dispatch}", ours=True)
        other = next((part["dispatchId"] for part in (result, worker, projection)
                      if part.get("dispatchId", dispatch) != dispatch), None)
        if other is not None:
            mismatch = OrcaMismatch(f"Orca answered with another dispatch than {dispatch}", ours=True)  # its end would not be of this one
            mismatch.answered = other
            raise mismatch
        asked, launched = (_part(_part(options, "launch"), name) for name in ("requested", "effective"))
        return observed({
                 "dispatch": dispatch, "run": record.get("runId"), "task": record.get("taskId"),
                 "state": worker.get("state"), "liveness": _part(projection, "liveness").get("verdict"),
                 "host": _part(record, "hostScope").get("hostId"), "worktree": worker.get("worktreeId"), "started_at": record.get("dispatchedAt"),
                 "runtime": {"requested": asked.get("agent"), "launched": launched.get("agent")},
                 "model": {"requested": asked.get("model"), "launched": launched.get("model")},
                 "effort": launched.get("effort"),
                 **({"ended_at": record["completedAt"]} if record.get("completedAt") is not None else {})}, dispatch)

    def dispatched(self, task: str) -> dict[str, Any] | None:
        """The dispatch Orca has of a task, as it recorded it; None only if it says that there is none."""
        result = self._json(["orchestration", "dispatch-show", "--task", task, "--json"])
        if "dispatch" not in result:
            raise OrcaMismatch(f"Orca does not say whether {task} has a dispatch")
        if result["dispatch"] is None:
            return None
        found = _part(result, "dispatch")
        if not isinstance(found.get("id"), str) or not found["id"]:
            raise OrcaMismatch(f"Orca answered of the dispatch of {task} in no form one has")
        if found.get("task_id", task) != task:
            raise OrcaMismatch(f"Orca answered with the dispatch of another task than {task}")
        return dict(found)

    def ending(self, dispatch: str) -> dict[str, Any]:
        """How far the worker of a dispatch got: its state, liveness and stage, and the error it ended with, as Orca says them."""
        result = self._json(["orchestration", "worker-show", "--dispatch", dispatch, "--full", "--json"])
        record, worker, projection = (_part(result, name) for name in ("dispatch", "worker", "projection"))
        identified(record, dispatch, "id")
        if any(part.get("dispatchId", dispatch) != dispatch for part in (result, worker, projection)):
            raise OrcaMismatch(f"Orca answered with another dispatch than {dispatch}", ours=True)
        return {"task": record.get("taskId"), "state": worker.get("state"), "stage": worker.get("stage"),
                "liveness": _part(projection, "liveness").get("verdict"), "error": worker.get("lastError")}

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

    def current_run(self) -> str | None:
        """The Run that the calling terminal is bound to, as ``worker-start`` would find it; None only if Orca says none."""
        result = self._json(["orchestration", "run-current", "--json"])
        if "runId" not in result:
            raise OrcaMismatch("Orca does not say whether this terminal has a Run")
        run = result["runId"]
        if run is not None and (not isinstance(run, str) or not run):
            raise OrcaMismatch("Orca answered of the Run of this terminal in no form one has")
        return run

    def has_task(self, task: str, run: str) -> bool:
        """Whether ``run``, that of the calling terminal, has a task. What is not known raises.

        The list has to say that it is of that very Run, before anything of it is believed. Orca 1.4.322 answers it with no
        ``page``, and its command has no limit: only then a task that is not there is not of the Run. Orca does not say that
        the list is whole."""
        result = self._json(["orchestration", "task-list", "--json"])
        tasks = result.get("tasks")
        if not isinstance(result.get("runId"), str) or result["runId"] != run:
            raise OrcaMismatch("Orca does not say that the tasks it listed are those of the Run of this terminal")
        if not isinstance(tasks, list) or not all(isinstance(t, Mapping) and isinstance(t.get("id"), str) and t["id"] for t in tasks):
            raise OrcaMismatch("Orca listed the tasks in a form that is not known")
        if any(t["id"] == task for t in tasks):
            return True
        if "page" in result:
            raise OrcaMismatch("Orca listed the tasks in pages, and the task may be in another one")
        return False

    def worker_start(self, *, task: str, worktree: str, agent: str, model: str | None = None) -> dict[str, Any]:
        args = ["orchestration", "worker-start", "--task", task, "--worktree", worktree, "--agent", agent]
        if model:
            args += ["--model", model]
        result = self._json([*args, "--full", "--json"])
        if not isinstance(result.get("dispatchId"), str) or not result["dispatchId"]:
            raise OrcaError("invalid dispatch receipt: dispatchId missing")
        return result
