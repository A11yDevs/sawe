"""Read-only OpenCode CLI adapter: which agent profile really served a dispatch.

The harness writes the profile and the model on every message it generates, and
keeps its own permission refusals; the agent does not author any of that. The
session is found by the Dispatch id that Orca put in the brief, never by time or
directory alone. Transcripts are read in memory and not kept.
"""
from __future__ import annotations

import fnmatch
import json
import os
import subprocess
from collections import Counter
from typing import Any, Callable, Iterable, Mapping, Sequence


class RuntimeEvidenceError(RuntimeError):
    """The agent runtime did not answer, or answered something else."""


Runner = Callable[[list[str], str], Any]


class OpenCode:
    def __init__(self, executable: str = "opencode", timeout: int = 60, runner: Runner | None = None):
        self.executable, self.timeout = executable, timeout
        self.runner = runner or self._run

    def _run(self, args: list[str], directory: str) -> str:
        if not os.path.isdir(directory):
            raise RuntimeEvidenceError(f"the directory of the worker no longer exists: {directory}")
        try:
            proc = subprocess.run(args, capture_output=True, text=True, timeout=self.timeout, cwd=directory,
                                  stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise RuntimeEvidenceError(f"opencode unavailable: {type(exc).__name__}") from None
        if proc.returncode != 0:
            raise RuntimeEvidenceError(f"{' '.join(args[:3])} exited {proc.returncode}")
        return proc.stdout

    def _json(self, args: list[str], directory: str) -> Any:
        raw = self.runner([self.executable, *args], directory)
        try:
            return json.loads(raw) if isinstance(raw, str) else raw
        except json.JSONDecodeError:
            raise RuntimeEvidenceError(f"invalid JSON from opencode {args[0]}") from None

    def session(self, directory: str, dispatch: str, started_at: float) -> "Session | None":
        """The only session of ``directory`` whose brief names ``dispatch``."""
        listed = self._json(["session", "list", "--format", "json", "--max-count", "50"], directory)
        if not isinstance(listed, list):
            raise RuntimeEvidenceError("invalid session list from opencode")
        found = []
        for item in listed:
            if not isinstance(item, Mapping) or item.get("directory") != directory:
                continue
            if not isinstance(item.get("updated"), (int, float)) or item["updated"] / 1000 < started_at:
                continue  # it ended before the dispatch existed
            data = self._json(["session", "export", str(item["id"])], directory)
            messages = data.get("messages") if isinstance(data, Mapping) else None
            if not isinstance(messages, list):
                raise RuntimeEvidenceError("invalid session export from opencode")
            served = _served(messages, dispatch)
            if served:
                found.append(Session(str(item["id"]), served))
        return found[0] if len(found) == 1 else None

    def denied(self, directory: str, profile: str, required: Sequence[Mapping[str, str]]) -> list[dict[str, str]]:
        """Required actions that the resolved permissions of ``profile`` refuse (the last match wins)."""
        agents = self._json(["debug", "agents"], directory)
        rules = next((a.get("permissions") for a in agents if isinstance(a, Mapping) and a.get("id") == profile),
                     None) if isinstance(agents, list) else None
        if not isinstance(rules, list):
            raise RuntimeEvidenceError(f"opencode does not describe the profile {profile}")
        refused = []
        for action in required:
            effect = None
            for rule in rules:
                if (fnmatch.fnmatchcase(action["action"], str(rule.get("action")))
                        and fnmatch.fnmatchcase(action["resource"], str(rule.get("resource")))):
                    effect = rule.get("effect")
            if effect == "deny":
                refused.append(dict(action))
        return refused


def _served(messages: Iterable[Any], dispatch: str) -> list[Mapping[str, Any]]:
    """Messages from the brief of ``dispatch`` to the brief of another one."""
    served: list[Mapping[str, Any]] = []
    active = False
    for message in messages:
        if not isinstance(message, Mapping):
            continue
        if message.get("type") == "user":
            text = str(message.get("text") or "")
            if dispatch in text:
                active = True
            elif "ctx_" in text:
                active = False
        if active:
            served.append(message)
    return served


class Session:
    """Evidence of one dispatch inside a session."""

    def __init__(self, identifier: str, messages: Sequence[Mapping[str, Any]]):
        self.id = identifier
        self._generated = [m for m in messages if m.get("type") == "assistant"]

    def summary(self) -> dict[str, Any]:
        models = {f'{m["model"].get("providerID")}/{m["model"].get("id")}' for m in self._generated
                  if isinstance(m.get("model"), Mapping)}
        refusals = Counter(
            str(part.get("name")) for m in self._generated for part in m.get("content") or ()
            if isinstance(part, Mapping) and isinstance(part.get("state"), Mapping)
            and isinstance(part["state"].get("error"), Mapping)
            and part["state"]["error"].get("type") == "permission.rejected")
        return {"id": self.id, "profiles": sorted({str(m["agent"]) for m in self._generated if m.get("agent")}),
                "models": sorted(models), "refusals": dict(sorted(refusals.items()))}

    def authored(self, report_id: str, published_at: float) -> bool:
        """Whether the session wrote this report id before anybody could have read it.

        The id is a random UUID, so a session that only read the publication can
        have it only afterwards. Tool results do not count, only what was generated.
        """
        for message in self._generated:
            created = (message.get("time") or {}).get("created")
            if not isinstance(created, (int, float)) or created / 1000 >= published_at + 1:
                continue  # GitHub truncates to seconds
            for part in message.get("content") or ():
                if not isinstance(part, Mapping):
                    continue
                state = part.get("state")
                written = [part.get("text"), state.get("input") if isinstance(state, Mapping) else None]
                if report_id in json.dumps(written, ensure_ascii=False, default=str):
                    return True
        return False
