"""``sawe-role``: the entry of a role that coordinates, over Orca, with the configuration and the state of ``sawe`` (SEP-0004, E3b)."""
from __future__ import annotations

import functools
import os
import sys
from typing import Any

from sawe import role
from sawe.layout import ConfigLayout, default_state_root

from .dispatch_pilot import DispatchPilotExtension
from .opencode import OpenCode
from .runtime import OrcaRuntime
from .transcript import RuntimeEvidenceError

SESSION = "OPENCODE_SESSION_ID"  # OpenCode sets it in each command that its shell tool runs
WAIT = 10  # seconds, once for each invocation: somebody waits for the answer


def who_asks(opencode: Any, session: str | None, profiles: Any) -> str | None:
    """Whether who asks is an agent of the role, by the last message that this session generated (D-E3B-4); None if not known.

    It is what was observed, and no proof: a process may say another session. Neither the session nor the name goes on."""
    if not session or not profiles:
        return None
    try:
        acts = opencode.acting(os.getcwd(), session)
    except (RuntimeEvidenceError, OSError):
        return None
    return None if acts is None else role.EXPECTED if acts in profiles else role.ANOTHER


def main(argv=None) -> int:
    @functools.cache  # what is judged again is asked by the same command
    def read(*profiles: str) -> str | None:
        return who_asks(OpenCode(timeout=WAIT), os.environ.get(SESSION), profiles)
    return role.main(sys.argv[1:] if argv is None else argv, runtimes=[OrcaRuntime()], extensions=[DispatchPilotExtension()],
                     config_dir=ConfigLayout().root, state_dir=default_state_root(), agent=lambda told: read(*told.get("profiles", ())))
