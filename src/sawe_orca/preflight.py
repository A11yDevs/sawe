"""What can be known before a dispatch, and what a start that failed says (#116).

Each check tells what was seen, and what was not verified: only what was seen refuses a dispatch. What could not be read
never does (D-120-8), because Orca still refuses it at ``worker-start``, and a new form of its answers must not stop
every dispatch.
"""
from __future__ import annotations

import difflib
from dataclasses import dataclass
from typing import Any, Collection, Mapping

from sawe.coordination import NotStarted

from .antigravity import Antigravity
from .opencode import OpenCode
from .orca import Orca, OrcaError, homeless, one_line
from .permissions import AGY, OPENCODE
from .transcript import RuntimeEvidenceError

# Whose list has every model it takes (D-120-6): agy takes names that its own list does not have.
_WHOLE = frozenset({OPENCODE})


@dataclass(frozen=True)
class Checked:
    """``refusal``: why it cannot work, as it was seen. ``note``: what has to be told and refuses nothing."""
    refusal: str | None = None
    note: str | None = None

    @property
    def told(self) -> list[str]:
        return [text for text in (self.refusal, self.note) if text is not None]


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
        return Checked(note=f"not verified whether this terminal is of the Run of the task: {one_line(homeless(str(exc)))}")
    return Checked()


def model(readers: Mapping[str, Any], agent: str, name: str, directory: str) -> Checked:
    """Whether the agent lists the model it would be started with, in that directory (B-06, B-07)."""
    if agent not in readers:
        return Checked(note=f"not verified whether the model exists: SAWE does not know how {agent} lists its models")
    try:
        listed = readers[agent].models(directory)
    except RuntimeEvidenceError as exc:
        return Checked(note=f"not verified whether the model exists: {one_line(homeless(str(exc)))}")
    if name in listed:
        return Checked()
    similar = difflib.get_close_matches(name, listed, n=5)
    text = f"{name} is not in the list of models of {agent}" + (f"; similar: {', '.join(similar)}" if similar else "")
    return Checked(text) if agent in _WHOLE else Checked(note=f"{text}. {agent} may take it all the same")


def start(orca: Orca, listed: Collection[str], *, task: str, **asked: Any) -> dict[str, Any]:
    """``worker-start``, once.

    ``NotStarted`` only if Orca, as it refused this very command, said that nothing changed (D-120-7). Any other failure
    is raised as it came, with what Orca has of the dispatch it made of the task, if it was not ``listed`` before (B-05).
    That text decides nothing."""
    try:
        return orca.worker_start(task=task, **asked)
    except OrcaError as exc:
        if exc.untouched:
            raise NotStarted(str(exc)) from None
        try:
            made = orca.dispatched(task)
            why = one_line(homeless(made.get("last_failure"))) if made is not None and made["id"] not in listed else None
        except Exception:  # whatever it is, the failure to tell is the first one
            why = None
        if why is not None:
            exc.args = (f"{exc}; Orca says of {one_line(made['id'])}: {why}",)
        raise
