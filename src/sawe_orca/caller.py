"""Which agent asks for this very command, by what OpenCode says of its session (SEP-0005, C3a part 1, 5).

A process may say any session. What corroborates it is that the last message of that session has, running now, this command and
no other. That is evidence against a mistake and against a changed variable, and no proof of identity: everything runs as the same
user. Nothing here ever says that it is a person.
"""
from __future__ import annotations

import os
from typing import Any, Sequence

from .opencode import OpenCode
from .permissions import shell
from .transcript import RuntimeEvidenceError

SESSION = "OPENCODE_SESSION_ID"  # OpenCode sets it in each command that its shell tool runs
WAIT = 10  # seconds, once for each process: somebody waits for the answer


def same(line: str, argv: Sequence[str]) -> bool:
    """Whether a line is one ``sawe`` with exactly these arguments: no operator, redirection, assignment or wildcard."""
    try:
        found = shell.commands(line)
    except shell.Refused:
        return False
    if len(found) != 1:
        return False
    one = found[0]
    return not (one.redirects or one.before or one.after or any(word.live for word in one.words)) and one.words == ["sawe", *argv]


def who(argv: Sequence[str], given: bool, opencode: Any = None) -> tuple[str | None, str | None]:
    """The agent, or why it is not known (``sawe.capabilities.Who``). ``given``: the value came in the arguments."""
    session = os.environ.get(SESSION)
    if not session:
        return None, "NO_SESSION"
    if not given:  # the line would not say what was asked for
        return None, "NOT_THIS_COMMAND"
    try:
        agent, lines = (opencode or OpenCode(timeout=WAIT)).running(os.getcwd(), session)
    except (RuntimeEvidenceError, OSError):
        return None, "UNREADABLE"
    if sum(same(line, argv) for line in lines) != 1:  # two of them say nothing of which one this is
        return None, "NOT_THIS_COMMAND"
    return agent, None


def answer(argv: Sequence[str]) -> int:
    """``sawe [context] NAME@VERSION``, with the runtime of the command line. The extension only says which actions a role may have."""
    from sawe import capabilities

    from .dispatch_pilot import DispatchPilotExtension
    from .runtime import OrcaRuntime
    return capabilities.main(argv, runtimes=[OrcaRuntime()], extensions=[DispatchPilotExtension()], who=who)
