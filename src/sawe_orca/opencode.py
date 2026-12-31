"""Read-only OpenCode CLI adapter: which agent profile served a dispatch, and what it did.

The harness writes the profile and the model on every message it generates, and
keeps its own permission refusals; the agent does not author any of that. What a
refused call would write in a file is never kept (#119). The
session is found by the Dispatch id that Orca put in the brief, never by time or
directory alone. Transcripts are read in memory and not kept.
"""
from __future__ import annotations

import json
import os
import subprocess
from collections import Counter
from typing import Any, Callable, Mapping


from .transcript import Boundary, RuntimeEvidenceError, Session, Step, strings

Runner = Callable[[list[str], str], Any]


class OpenCode:
    def __init__(self, executable: str = "opencode", timeout: int = 60, runner: Runner | None = None):
        self.executable, self.timeout = executable, timeout
        self.runner = runner or self._run

    def _run(self, args: list[str], directory: str) -> str:
        if not os.path.isdir(directory):
            raise RuntimeEvidenceError(f"the directory of the worker no longer exists: {directory}", ours=True)
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=self.timeout, cwd=directory,
                                  stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired, UnicodeDecodeError) as exc:
            raise RuntimeEvidenceError(f"opencode unavailable: {type(exc).__name__}", ours=True) from None
        if proc.returncode != 0:
            raise RuntimeEvidenceError(f"{' '.join(args[:3])} exited {proc.returncode}", ours=True)
        return proc.stdout

    def _json(self, args: list[str], directory: str) -> Any:
        raw = self.runner([self.executable, *args], directory)
        try:
            return json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError:
            raise RuntimeEvidenceError(f"invalid JSON from opencode {args[0]}", ours=True) from None

    def session(self, directory: str, dispatch: str, started_at: float) -> Session | None:
        """The only session of ``directory`` whose brief names ``dispatch``."""
        listed = self._json(["session", "list", "--format", "json", "--max-count", "50"], directory)
        if not isinstance(listed, list):
            raise RuntimeEvidenceError("invalid session list from opencode", ours=True)
        found = []
        for item in listed:
            if not isinstance(item, Mapping) or item.get("directory") != directory:
                continue
            if not isinstance(item.get("updated"), (int, float)) or item["updated"] / 1000 < started_at:
                continue  # it ended before the dispatch existed
            data = self._json(["session", "export", str(item.get("id"))], directory)
            if not isinstance(data, Mapping) or not isinstance(data.get("messages"), list):
                raise RuntimeEvidenceError("invalid session export from opencode", ours=True)
            try:
                session = _session(str(item.get("id")), data, dispatch)
            except (AttributeError, TypeError, ValueError):
                raise RuntimeEvidenceError("a session of opencode is in a form that is not known", ours=True) from None
            if session is not None:
                found.append(session)
        return found[0] if len(found) == 1 else None


def _outcome(state: Mapping[str, Any]) -> bool | None:
    code = (state.get("metadata") or {}).get("exit")
    return code == 0 if type(code) is int else False if state.get("status") == "error" else None


def _session(identifier: str, data: Mapping[str, Any], dispatch: str) -> Session | None:
    boundary = Boundary(dispatch)
    steps: list[Step] = []
    models, profiles, refusals = set(), set(), Counter()
    for message in data["messages"]:
        if not isinstance(message, Mapping):
            continue
        if message.get("type") == "user":
            boundary.brief(str(message.get("text") or ""))
        if message.get("type") != "assistant" or not boundary.active:
            continue
        if message.get("agent"):
            profiles.add(str(message["agent"]))
        if isinstance(message.get("model"), Mapping):
            models.add(f'{message["model"].get("providerID")}/{message["model"].get("id")}')
        created = (message.get("time") or {}).get("created")
        for part in message.get("content") or ():
            if not isinstance(part, Mapping):
                continue
            state = part.get("state")
            if (isinstance(state, Mapping) and isinstance(state.get("error"), Mapping)
                    and state["error"].get("type") == "permission.rejected"):  # also without a date: it was refused
                refusals[str(part.get("name"))] += 1
            if not isinstance(created, (int, float)):
                continue
            if not isinstance(state, Mapping):
                steps.append(Step(created / 1000, strings(part.get("text"))))
                continue
            times = part.get("time") or {}
            ended = times.get("completed") if state.get("status") == "completed" else None
            steps.append(Step((times.get("ran") or created) / 1000, strings(state.get("input")),
                              ended / 1000 if isinstance(ended, (int, float)) else None,
                              strings(state.get("content")), _outcome(state)))
    return Session(identifier, steps, models, profiles, refusals) if boundary.found else None
