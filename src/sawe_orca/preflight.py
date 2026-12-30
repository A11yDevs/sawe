"""What can be known before a dispatch, and what a start that failed says (#116).

Each check tells what was seen, and what was not verified: only what was seen refuses a dispatch. What could not be read
never does (D-120-8), because Orca still refuses it at ``worker-start``, and a new form of its answers must not stop
every dispatch.
"""
from __future__ import annotations

import difflib
import re
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from typing import Any, Callable, Collection, Iterator, Mapping

from sawe.coordination import NotStarted, Problem, kept
from sawe.journal import Journal

from .antigravity import Antigravity
from .opencode import OpenCode
from .orca import Orca, OrcaError, known_code, shown_text
from .permissions import AGY, OPENCODE
from .transcript import RuntimeEvidenceError

# Whose list has every model it takes (D-120-6): agy takes names that its own list does not have.
_WHOLE = frozenset({OPENCODE})
_ID = re.compile(r"[\w.:-]{1,100}")  # of a dispatch, to be recorded


@dataclass(frozen=True)
class Checked:
    """``refusal``: why it cannot work, as it was seen. ``note``: what has to be told and refuses nothing."""
    refusal: str | None = None
    note: str | None = None


def told(stage: str, *checks: Checked) -> list[dict[str, str]]:
    """The notes of these checks, made as somebody looked (``observation``) or right before the start (``start``)."""
    return [{"stage": stage, "text": text} for c in checks for text in (c.refusal, c.note) if text is not None]


def model_readers() -> dict[str, Any]:
    """Who says the models of an agent, by its id in Orca. An agent that is not here has none that is known."""
    return {OPENCODE: OpenCode(), AGY: Antigravity()}


def terminal(orca: Orca, task: str) -> Checked:
    """Whether the calling terminal is of the Run of the task, which ``worker-start`` asks for (B-02)."""
    try:
        if (run := orca.current_run()) is None:
            return Checked("this terminal is bound to no Run of Orca: dispatch from the terminal of the Run of the task")
        if not orca.has_task(task, run):
            return Checked(f"{task} is not a task of the Run of this terminal")
    except OrcaError as exc:
        return Checked(note=f"not verified whether this terminal is of the Run of the task: {shown_text(str(exc))}")
    return Checked()


def model(readers: Mapping[str, Any], agent: str, name: str, directory: str | None) -> Checked:
    """Whether the agent lists the model it would be started with, in that directory (B-06, B-07)."""
    if agent not in readers:
        return Checked(note=f"not verified whether the model exists: no list of the models of {agent} is read here")
    if directory is None:
        return Checked(note="not verified whether the model exists: Orca did not identify the worktree")
    try:
        listed = readers[agent].models(directory)
    except RuntimeEvidenceError as exc:
        return Checked(note=f"not verified whether the model exists: {shown_text(str(exc))}")
    if name in listed:
        return Checked()
    similar = difflib.get_close_matches(name, listed, n=5)
    text = f"{name} is not in the list of models of {agent}" + (f"; similar: {', '.join(similar)}" if similar else "")
    return Checked(Problem(text, f"{name} is not in the list of models of {agent}")) if agent in _WHOLE else Checked(note=f"{text}. {agent} may take it all the same")


_STOPPED = {"authorization_expired": "the authorization expired", "configuration_changed": "the configuration changed"}


def start(orca: Orca, valid: Callable[[], bool], *, unchanged: Callable[[], bool] = lambda: True, **asked: Any) -> dict[str, Any]:
    """``worker-start``, once, if the authorization is ``valid`` still and of a configuration that is ``unchanged``: what was read before it may have taken minutes.

    ``NotStarted`` if it is not, or if Orca, as it refused this very command, said that nothing changed (D-120-7). Any
    other failure is raised as it came."""
    if (why := "authorization_expired" if not valid() else "configuration_changed" if not unchanged() else None) is not None:
        raise NotStarted(f"{_STOPPED[why]} before the start, and Orca was not asked", {"source": "sawe", "reason": why}, recorded=why)
    try:
        return orca.worker_start(**asked)
    except OrcaError as exc:
        if exc.untouched:
            raise NotStarted(str(exc), {"source": "orca", "effects_applied": False, "code": known_code(exc.code)},
                             recorded=kept(exc)) from None
        raise


@contextmanager
def explained(orca: Orca, journal: Journal, listed: Collection[str], task: str) -> Iterator[None]:
    """Around ``coordination.submit``: a start that failed is told with what Orca has of the dispatch it made of the task,
    if it was not ``listed`` before (B-05).

    Orca is asked once the failure is recorded. The cause is a text of anybody: it goes in the answer and never in the
    journal (D-120-12), which has only the id of the dispatch. None of it decides anything, nor hides the failure."""
    try:
        yield
    except Exception as exc:
        if isinstance(exc, OrcaError) and (operation := getattr(exc, "uncertain", None)) is not None:
            with suppress(Exception):
                made = orca.dispatched(task)
                if made is not None and made["id"] not in listed and _ID.fullmatch(made["id"]):
                    why = shown_text(made.get("last_failure"))
                    exc.told = {"dispatch": made["id"], **({"cause": why} if why is not None else {})}
                    journal.record_seen(operation, journal.attempts(operation)[-1]["attempt_id"], made["id"])
        raise
