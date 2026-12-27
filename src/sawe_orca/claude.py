"""Read-only adapter for the sessions Claude Code keeps on disk (V08-R4, #68).

Claude Code writes one JSONL file per session under ``~/.claude/projects/<directory as a slug>``. Like Pi, it has no
named agent profiles and no permission configuration SAWE can read: the session shows the model and what was run, so
it can confirm deliveries; which role the worker played stays unknown.

A slug is not a directory: two directories may have the same one. Only a session whose entries all say they ran in
``directory``, and at least one does, is of it. Side conversations (``isSidechain``) are not the worker's own, and what
a tool answered is never taken for a brief.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Mapping, Sequence

from sawe_dev.operations import moment

from .transcript import Boundary, RuntimeEvidenceError, Session, Step, strings


def slug(directory: str) -> str:
    """The folder Claude Code keeps the sessions of ``directory`` in."""
    return re.sub(r"[^A-Za-z0-9-]", "-", directory.rstrip("/") or "/")


class ClaudeCode:
    def __init__(self, root: Path | None = None):
        self.root = root or Path.home() / ".claude/projects"

    def session(self, directory: str, dispatch: str, started_at: float) -> Session | None:
        """The only session started in ``directory`` whose brief names ``dispatch``."""
        found = []
        try:
            for path in sorted((self.root / slug(directory)).glob("*.jsonl")):
                if path.stat().st_mtime < started_at:
                    continue
                # The last line may still be being written.
                lines = path.read_text(encoding="utf-8").split("\n")[:-1]
                session = _session([json.loads(line) for line in lines if line], directory, dispatch, path.stem)
                if session is not None:
                    found.append(session)
        except (OSError, ValueError) as exc:
            raise RuntimeEvidenceError(f"unreadable Claude session: {type(exc).__name__}", ours=True) from None
        return found[0] if len(found) == 1 else None

    def permissions(self, directory: str, profile: str, required: Sequence[Mapping[str, str]]) -> None:
        return None


def _message(entry: Any) -> Mapping[str, Any] | None:
    """The message of an entry of the worker's own conversation, if it is one."""
    if not isinstance(entry, Mapping) or entry.get("isSidechain") is True or entry.get("type") not in ("user", "assistant"):
        return None
    message = entry.get("message")
    return message if isinstance(message, Mapping) else None


def _prompt(content: Any) -> str:
    """What a user message says, without what a tool answered."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return strings([p for p in content if not (isinstance(p, Mapping) and p.get("type") == "tool_result")])
    return ""


def _session(entries: Sequence[Any], directory: str, dispatch: str, fallback_id: str) -> Session | None:
    norm = directory.rstrip("/") or "/"
    own = [e for e in entries if _message(e) is not None]
    cwds = [e.get("cwd") for e in own if e.get("cwd") is not None]
    if any(c != norm for c in cwds) or norm not in cwds:
        return None  # another directory with the same slug, or none that says it is this one
    boundary = Boundary(dispatch)
    steps: list[Step] = []
    models: set[str] = set()
    calls: dict[Any, tuple[float | None, str]] = {}
    session_id = None
    for entry in own:
        message = _message(entry)
        if session_id is None and isinstance(entry.get("sessionId"), str) and entry["sessionId"]:
            session_id = entry["sessionId"]
        content = message.get("content")
        if entry["type"] == "user":
            boundary.brief(_prompt(content))
        if not boundary.active:
            continue
        at = moment(entry.get("timestamp")) if entry.get("timestamp") is not None else None
        if entry["type"] == "assistant":
            if isinstance(message.get("model"), str) and message["model"]:
                models.add(message["model"])
            for part in content if isinstance(content, list) else ():
                if not isinstance(part, Mapping):
                    continue
                if part.get("type") == "tool_use" and part.get("name") == "Bash":
                    given = part.get("input")
                    command = (given["command"] if isinstance(given, Mapping) and isinstance(given.get("command"), str)
                               else strings(given))
                    calls[part.get("id")] = (at, command)
                    if at is not None:
                        steps.append(Step(at, command))
                elif part.get("type") == "text" and at is not None:
                    steps.append(Step(at, strings(part.get("text"))))
        else:
            for part in content if isinstance(content, list) else ():
                if not (isinstance(part, Mapping) and part.get("type") == "tool_result" and part.get("tool_use_id") in calls):
                    continue
                began, command = calls[part["tool_use_id"]]
                if began is not None and at is not None:
                    steps.append(Step(began, command, at, strings(part.get("content")),
                                      not part["is_error"] if type(part.get("is_error")) is bool else None))
    return Session(session_id or fallback_id, steps, models) if boundary.found else None
