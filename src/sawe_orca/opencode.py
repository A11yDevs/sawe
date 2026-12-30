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
from typing import Any, Callable, Mapping, Sequence
from urllib.parse import quote

from .orca import shown_text
from .transcript import Boundary, RuntimeEvidenceError, Session, Step, evaluate, strings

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

    def acting(self, directory: str, session: str) -> str | None:
        """The agent of the last message that this session generates: the one whose command is running now. None if it has no name.

        ``session export`` leaves out the message that has not ended, which is that one: it would tell who acted before."""
        last = self._last(directory, session).get("agent")
        return last if isinstance(last, str) and last else None

    def _last(self, directory: str, session: str) -> Mapping[str, Any]:
        """The last message that this session generates, empty if there is none."""
        data = self._json(["api", "get", f"/api/session/{quote(session, safe='')}/message?type=assistant&order=desc&limit=1"], directory)
        messages = data.get("data") if isinstance(data, Mapping) else None
        if not isinstance(messages, list) or not all(isinstance(m, Mapping) and m.get("type") == "assistant" for m in messages):
            raise RuntimeEvidenceError("invalid session messages from opencode", ours=True)
        return messages[0] if messages else {}

    def running(self, directory: str, session: str) -> tuple[str, list[str]]:
        """The agent of that message, and the commands that it has running now, as they were written."""
        last = self._last(directory, session)
        agent, content = last.get("agent"), last.get("content")
        if not isinstance(agent, str) or not agent or not isinstance(content, list):
            raise RuntimeEvidenceError("a message of opencode is in a form that is not known", ours=True)
        states = [part["state"] for part in content
                  if isinstance(part, Mapping) and part.get("type") == "tool" and isinstance(part.get("state"), Mapping)]
        given = [state.get("input") for state in states if state.get("status") == "running"]
        return agent, [one["command"] for one in given if isinstance(one, Mapping) and isinstance(one.get("command"), str)]

    def rules(self, directory: str, profile: str) -> list[Any]:
        """The rules that ``profile`` has now in this directory, in the order OpenCode reads them."""
        agents = self._json(["debug", "agents"], directory)
        rules = next((a.get("permissions") for a in agents if isinstance(a, Mapping) and a.get("id") == profile),
                     None) if isinstance(agents, list) else None
        if not isinstance(rules, list):
            raise RuntimeEvidenceError(f"opencode does not describe the profile {profile}", ours=True)
        return rules

    def models(self, directory: str) -> list[str]:
        """What ``opencode models`` lists in this directory: an identifier by line, ``PROVIDER/MODEL`` as it is asked for."""
        found = [line.strip() for line in str(self.runner([self.executable, "models"], directory)).splitlines() if line.strip()]
        if not found or not all(name.isprintable() and " " not in name and "/" in name for name in found):
            raise RuntimeEvidenceError("opencode listed its models in a form that is not known, or listed none", ours=True)
        return found

    def permissions(self, directory: str, profile: str, required: Sequence[Mapping[str, str]]) -> dict[str, str]:
        """What the configuration of ``profile`` says now about each required action."""
        return evaluate(self.rules(directory, profile), required)


def _outcome(state: Mapping[str, Any]) -> bool | None:
    code = (state.get("metadata") or {}).get("exit")
    return code == 0 if type(code) is int else False if state.get("status") == "error" else None


def _subject(given: Any) -> str | None:
    """The command or the path of a call, as it may be shown: never what it would write in a file, nor a here-document."""
    if not isinstance(given, Mapping):
        return None
    told = given.get("command")
    if isinstance(told, str):
        return shown_text(told.partition("<<")[0] + "<< ..." if "<<" in told else told)
    return shown_text(next((given[k] for k in ("filePath", "path") if isinstance(given.get(k), str) and given[k]), None))


def _refusal(part: Mapping[str, Any], state: Mapping[str, Any], created: Any) -> dict[str, Any]:
    times = part.get("time") or {}
    at = next((t for t in (times.get("ran"), times.get("created"), created) if type(t) in (int, float)), None)
    return {"at": None if at is None else at / 1000, "tool": shown_text(part.get("name")), "asked": _subject(state.get("input"))}


def _session(identifier: str, data: Mapping[str, Any], dispatch: str) -> Session | None:
    boundary = Boundary(dispatch)
    steps: list[Step] = []
    models, profiles, refusals, refused, unnamed = set(), set(), Counter(), [], False
    for message in data["messages"]:
        if not isinstance(message, Mapping):
            continue
        if message.get("type") == "user":
            boundary.brief(str(message.get("text") or ""))
        if message.get("type") != "assistant" or not boundary.active:
            continue
        if message.get("agent"):
            profiles.add(str(message["agent"]))
        else:
            unnamed = True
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
                refused.append(_refusal(part, state, created))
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
    info = data.get("info")
    rules = info.get("permissions") if isinstance(info, Mapping) else None
    return Session(identifier, steps, models, profiles, refusals,
                   rules if isinstance(rules, list) else (), refused, unnamed) if boundary.found else None
