"""What a dispatched agent may do without asking: a set of the profile, authorized with its dispatch.

PROTOTYPE of the 1.1 specification: only the agy adapter, and the judge of the G-3 kit.
"""
from __future__ import annotations

import json
import shlex
import sys
from pathlib import Path
from typing import Any, Mapping

from sawe.authorization import parameters_digest

SCHEMA = "sawe.permissions@1"
MARK = "sawe-permissions"
FIELDS = {"schema", "other", "hours", "read", "write", "run"}
HOOKED = {"antigravity": Path(".agents/hooks.json")}  # the agents a set can be applied to, and where


def of(config: Mapping[str, Any], purpose: str, agent: str) -> dict[str, Any] | None:
    """``{"ref": {"name", "sha256"}, "set"}`` of a purpose, or None: no set, or an agent that has no adapter."""
    operations = config.get("operations") or {}
    name = ((operations.get("purposes") or {}).get(purpose) or {}).get("permissions")
    if name is None or agent not in HOOKED:
        return None
    found = (operations.get("permission_sets") or {}).get(name)
    if not isinstance(found, Mapping) or found.get("schema") != SCHEMA or set(found) - FIELDS or found.get("other") not in ("deny", "ask"):
        raise ValueError(f"invalid permission set: {name}")
    return {"ref": {"name": name, "sha256": parameters_digest(found)}, "set": dict(found)}


def document(state_dir: Path) -> dict[str, Any]:
    """What is written in the worktree: only who to ask. What is allowed is in the journal, out of the worktree."""
    command = shlex.join([sys.executable, "-I", "-m", "sawe_orca.permissions.hook", str(Path(state_dir).resolve())])
    return {MARK: {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": command, "timeout": 20}]}]}}


def apply(state_dir: Path, directory: str | Path, agent: str = "antigravity") -> Path:
    path = Path(directory) / HOOKED[agent]
    if path.exists() and list(json.loads(path.read_text(encoding="utf-8"))) != [MARK]:
        raise ValueError(f"{path} is not of SAWE")
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(document(state_dir), indent=1), encoding="utf-8")
    return path


def difference(permissions: Mapping[str, Any], directory: str | Path) -> str | None:
    """Why the agent of this worktree will not ask SAWE; None if it will."""
    path = Path(directory) / HOOKED["antigravity"]
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        command = shlex.split(found[MARK]["PreToolUse"][0]["hooks"][0]["command"])
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        return f"no hook of SAWE in {path}"
    return None if list(found) == [MARK] and found == document(Path(command[-1])) else f"another hook in {path}"
