"""Read-only adapter for the sessions Pi keeps on disk.

Pi has neither named agent profiles nor a permission configuration: the session
shows the model and what was run, so it can confirm deliveries. Which role the
worker played stays unknown.
"""
from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any, Mapping, Sequence

from .transcript import Boundary, RuntimeEvidenceError, Session, Step, execution, strings


class Pi:
    def __init__(self, root: Path | None = None):
        self.root = root or Path.home() / ".pi/agent/sessions"

    def session(self, directory: str, dispatch: str, started_at: float) -> Session | None:
        """The only session started in ``directory`` whose brief names ``dispatch``."""
        found = []
        try:
            for path in sorted((self.root / f'--{directory.strip("/").replace("/", "-")}--').glob("*.jsonl")):
                if path.stat().st_mtime < started_at:
                    continue
                # The last line may still be being written.
                lines = path.read_text(encoding="utf-8").split("\n")[:-1]
                session = _session([json.loads(line) for line in lines if line], directory, dispatch)
                if session is not None:
                    found.append(session)
        except (OSError, ValueError) as exc:
            raise RuntimeEvidenceError(f"unreadable Pi session: {type(exc).__name__}") from None
        return found[0] if len(found) == 1 else None

    def permissions(self, directory: str, profile: str, required: Sequence[Mapping[str, str]]) -> None:
        return None


def _session(entries: Sequence[Any], directory: str, dispatch: str) -> Session | None:
    if not entries or not isinstance(entries[0], Mapping) or entries[0].get("cwd") != directory:
        return None
    boundary = Boundary(dispatch)
    steps: list[Step] = []
    models, calls = set(), {}  # {call: where its step is}
    for entry in entries:
        message = entry.get("message") if isinstance(entry, Mapping) else None
        if not isinstance(message, Mapping) or not isinstance(message.get("timestamp"), (int, float)):
            continue
        at = message["timestamp"] / 1000
        if message.get("role") == "user":
            boundary.brief(strings(message.get("content")))
        if not boundary.active:
            continue
        if message.get("role") == "assistant":
            models.add(f'{message.get("provider")}/{message.get("model")}')
            for part in message.get("content") or ():
                if not isinstance(part, Mapping):
                    continue
                if part.get("type") == "toolCall":
                    calls[part.get("id")] = len(steps)
                    steps.append(Step(at, strings(part.get("arguments")), **execution(part.get("name"), part.get("arguments"))))
                else:
                    steps.append(Step(at, strings(part.get("text")), ran=""))
        elif message.get("role") == "toolResult" and message.get("toolCallId") in calls:
            took = message.get("durationMs")
            if isinstance(took, (int, float)):
                number = calls[message["toolCallId"]]  # the call and its result are one execution
                steps[number] = replace(
                    steps[number], began=at - took / 1000, ended=at, answer=strings(message.get("content")),
                    ok=not message["isError"] if type(message.get("isError")) is bool else None)
    return Session(str(entries[0].get("id")), steps, models) if boundary.found else None
