"""What a dispatched agent may do without asking: a set of the profile, authorized with its dispatch (#107).

The profile declares sets (``operations.permission_sets``) and names one in a purpose. The human who authorizes the
dispatch authorizes the set, by the digest of its text, and the operation records it. An adapter makes the agent ask
SAWE before each tool; ``hook`` answers from what the operation recorded, and ``judge`` decides.

Applying a set changes a file of the worktree, and only an explicit command does it (``apply``). A dispatch only
verifies (``difference``). None of it is a sandbox, and SAWE does not see in what mode the agent was started.
"""
from __future__ import annotations

import copy
import json
import os
import shlex
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from typing import Any, Mapping

from sawe.authorization import parameters_digest
from sawe.journal import JournalReading

from .judge import refused

SCHEMA = "sawe.permissions@1"
MAX_HOURS = 8
MARK = "sawe-permissions"
LOG = "permissions.jsonl"
PROBE = "sawe.probe"  # what ``apply`` asks the hook as: no tool of any agent, and not logged
_TIMEOUT = 20
_FIELDS = {"schema", "other", "hours", "groups", "read", "write", "run", "must"}
# Every group there is. What each one allows is in ``judge``, and to change it is another version of SCHEMA.
GROUPS = {"inspect": "read the worktree, and read with git and GitHub",
          "test": "run pytest, unittest, ruff and mypy, without changing files",
          "setup": "prepare the environment: uv sync, and pip in .venv",
          "deliver": "tell Orca about its own task: the end, a question, its state",
          "commit": "commit on the current branch",
          "publish": "push the current branch, open a PR and comment on it"}
# The agents a set can be applied to: where, and the groups its adapter has.
ADAPTERS = {"antigravity": {"file": ".agents/hooks.json", "groups": ("inspect", "test", "setup", "deliver")}}


def _texts(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) and v.strip() and "\0" not in v for v in value)


def _problem(given: Any) -> str | None:
    """What is wrong with a set, whatever agent it is for."""
    if not isinstance(given, Mapping):
        return "it is not in permission_sets"
    if unknown := sorted(set(given) - _FIELDS):
        return f"unknown fields: {', '.join(unknown)}"
    if given.get("schema") != SCHEMA:
        return f"schema must be {SCHEMA}"
    if given.get("other") not in ("deny", "ask"):
        return "other must be deny or ask"
    if type(given.get("hours", MAX_HOURS)) is not int or not 1 <= given.get("hours", MAX_HOURS) <= MAX_HOURS:
        return f"hours goes from 1 to {MAX_HOURS}"
    for name in ("groups", "read", "write", "must"):
        if not _texts(given.get(name, [])):
            return f"{name} must be a list of texts"
    if unknown := sorted(set(given.get("groups", ())) - set(GROUPS)):
        return f"unknown groups: {', '.join(unknown)}"
    for path in (*given.get("read", ()), *given.get("write", ())):
        if ".." in path.split("/") or path.startswith("~") and path != "~" and not path.startswith("~/"):
            return f"a path of the worktree, of ~/ or from /, without ..: {path}"
    if not isinstance(given.get("run", []), list) or not all(r and _texts(r) for r in given.get("run", [])):
        return "run must be a list of commands, each a list of words"
    return None


def declared(config: Mapping[str, Any], purpose: str) -> dict[str, Any] | None:
    """``{"ref": {"name", "sha256"}, "set"}`` that the profile gives a purpose, or None; ``ValueError`` if it is invalid."""
    operations = config.get("operations") or {}
    asked = (operations.get("purposes") or {}).get(purpose) or {}
    if "permissions" not in asked:
        return None
    name, sets = asked["permissions"], operations.get("permission_sets")
    if not isinstance(name, str) or not name:
        raise ValueError(f"purpose {purpose}: permissions must be the name of a permission set")
    found = sets.get(name) if isinstance(sets, Mapping) else None
    if problem := _problem(found):
        raise ValueError(f"invalid permission set {name}: {problem}")
    return {"ref": {"name": name, "sha256": parameters_digest(found)}, "set": copy.deepcopy(dict(found))}


def of(config: Mapping[str, Any], purpose: str, agent: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """(the set this agent is dispatched with, what to say if the purpose has one and the agent has no adapter)."""
    found = declared(config, purpose)
    if found is None:
        return None, None
    if agent not in ADAPTERS:
        return None, {"ref": found["ref"], "applied": False,
                      "why": f"SAWE has no permission adapter for {agent}: what it may do is what its own configuration says"}
    if missing := sorted(set(found["set"].get("groups", ())) - set(ADAPTERS[agent]["groups"])):
        raise ValueError(f"invalid permission set {found['ref']['name']}: {agent} has no group {', '.join(missing)}")
    return found, None


def described(found: Mapping[str, Any]) -> list[str]:
    """A set in lines a human can read before authorizing it. Its texts are in JSON: nothing in them is invisible."""
    given = found["set"]

    def listed(name: str) -> list[str]:
        return [f"  {name + ':':<9} {json.dumps(v)}" for v in given.get(name, ())]
    return [f"set {json.dumps(found['ref']['name'])}, sha256 {found['ref']['sha256']}",
            *(f"  {'group:':<9} {g} ({GROUPS[g]})" for g in given.get("groups", ())),
            *listed("read"), *listed("write"), *listed("run"), *listed("must"),
            f"  {'the rest:':<9} {'refused without asking' if given['other'] == 'deny' else 'asked'}",
            f"  {'for:':<9} {given.get('hours', MAX_HOURS)} h from the dispatch"]


# --- the worktree -------------------------------------------------------------------------------

def _document(state_dir: Path) -> dict[str, Any]:
    """What is written in the worktree: only whom to ask. What is allowed is in the journal, out of the worktree."""
    command = shlex.join([sys.executable, "-I", "-m", "sawe_orca.permissions.hook", str(Path(state_dir).resolve())])
    return {MARK: {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": command, "timeout": _TIMEOUT}]}]}}


def _read(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _is_ours(path: Path) -> bool:
    found = _read(path)
    return not path.is_symlink() and not path.parent.is_symlink() and isinstance(found, dict) and list(found) == [MARK]


def difference(found: Mapping[str, Any], directory: str | Path, agent: str, state_dir: Path) -> str | None:
    """Why the agent of this worktree would not work with this set; None if it would. It writes nothing."""
    path = Path(directory) / ADAPTERS[agent]["file"]
    if not _is_ours(path):
        return f"no hook of SAWE in {path}"
    if _read(path) != _document(state_dir):
        return f"{path} asks another SAWE, or another journal: apply the set again"
    if problems := refused(directory, found["set"]):
        return f"the set refuses what it must allow: {'; '.join(problems)}"
    return None


def _git(directory: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(directory), *args], capture_output=True, text=True, timeout=30)
    if done.returncode != 0:
        raise ValueError(f"git {args[0]} failed in {directory}: {done.stderr.strip()[:300]}")
    return done.stdout.strip()


def _exclude(directory: Path, file: str) -> tuple[Path, bytes | None] | None:
    """Out of ``git status``, in the clone alone: it enters no commit. (The file changed, what it had), if it was."""
    path = Path(_git(directory, "rev-parse", "--path-format=absolute", "--git-path", "info/exclude"))
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if f"/{file}" in text.splitlines():
        return None
    before = path.read_bytes() if path.exists() else None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"{text}{'' if not text or text.endswith(chr(10)) else chr(10)}/{file}\n", encoding="utf-8")
    except BaseException:
        _restore(path, before)
        raise
    return path, before


def _restore(path: Path, before: bytes | None) -> None:
    path.unlink(missing_ok=True) if before is None else path.write_bytes(before)


def _tested(path: Path, directory: Path) -> None:
    """The very command that was written answers as agy would call it, and does not take nonsense for a request."""
    command = _read(path)[MARK]["PreToolUse"][0]["hooks"][0]["command"]
    asked = {"toolCall": {"name": PROBE, "args": {}}, "workspacePaths": [str(directory)]}
    for text, good in ((json.dumps(asked), {"allow", "deny", "ask"}), ("no request", {"force_ask"})):
        try:
            done = subprocess.run(command, shell=True, input=text, capture_output=True, text=True, cwd=directory, timeout=_TIMEOUT)
            told = json.loads(done.stdout)["decision"] if done.returncode == 0 else f"exit {done.returncode}"
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
            told = type(exc).__name__
        if told not in good:
            raise ValueError(f"the hook does not answer ({told}): nothing was applied")


def apply(found: Mapping[str, Any], directory: str | Path, agent: str, state_dir: Path) -> Path:
    """Make the agent of this worktree ask SAWE. It refuses a file that is not of SAWE, or that git follows."""
    directory, file = Path(directory), ADAPTERS[agent]["file"]
    path = directory / file
    if path.parent.is_symlink() or os.path.lexists(path) and not _is_ours(path):
        raise ValueError(f"{path} is not of SAWE: nothing was written")
    if _git(directory, "ls-files", "--", file):
        raise ValueError(f"{path} is versioned: nothing was written")
    if problems := refused(directory, found["set"]):
        raise ValueError(f"the set refuses what it must allow, and nothing was written: {'; '.join(problems)}")
    with closing(JournalReading(Path(state_dir) / "journal.db")) as journal:  # the hook would leave agy to itself
        if not journal.available:
            raise ValueError(f"the journal cannot be read, and nothing was written: {journal.detail}")
    before, made = path.read_bytes() if path.exists() else None, not path.parent.exists()
    excluded = _exclude(directory, file)
    try:
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(_document(state_dir), indent=1) + "\n", encoding="utf-8")
        _tested(path, directory)
    except BaseException:
        # As it was, whatever failed: the file, its directory and the exclusion.
        _restore(path, before)
        if made and path.parent.is_dir():
            path.parent.rmdir()
        if excluded is not None:
            _restore(*excluded)
        raise
    return path


def remove(directory: str | Path, agent: str) -> tuple[Path, bool]:
    """(the file, whether it was there). One that is not of SAWE is refused."""
    path = Path(directory) / ADAPTERS[agent]["file"]
    if not os.path.lexists(path):
        return path, False
    if not _is_ours(path):
        raise ValueError(f"{path} is not of SAWE: nothing was removed")
    path.unlink()
    return path, True


# --- what was asked -----------------------------------------------------------------------------

def record(state_dir: Path, line: Mapping[str, Any]) -> None:
    """One line of the log, out of the worktree and of the user alone."""
    descriptor = os.open(Path(state_dir) / LOG, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
    try:
        os.fchmod(descriptor, 0o600)
        os.write(descriptor, (json.dumps(line) + "\n").encode())
    finally:
        os.close(descriptor)


def recorded(state_dir: Path, operation: str | None = None, refused_only: bool = False) -> list[dict[str, Any]]:
    path = Path(state_dir) / LOG
    lines = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] if path.exists() else []
    return [x for x in lines if operation in (None, x["operation"]) and not (refused_only and x["answer"] == "auto_approve")]
