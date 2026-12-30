"""What a dispatched agent may do without asking: a set of the profile, authorized with its dispatch (#107).

The profile declares sets (``operations.permission_sets``) and names one in a purpose. The human who authorizes the
dispatch authorizes the set, by the digest of its text, and the operation records it. The adapter of agy makes it ask
SAWE before each tool; ``hook`` answers from what the operation recorded, and ``judge`` decides. OpenCode asks nobody:
its adapter writes the set as ``rules`` in a file of the worktree, which stay there until somebody removes them (#108).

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
import time
from contextlib import closing
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

from sawe.authorization import parameters_digest
from sawe.journal import JournalReading
from sawe.stateful_observation import identity

from ..orca import directory as path_of
from ..orca import noted
from ..transcript import RuntimeEvidenceError, Session
from . import rules
from .judge import Judge, refused

SCHEMA = "sawe.permissions@1"
MAX_HOURS = 8
MARK = rules.MARK
LOG = "permissions.jsonl"
PROBE = "sawe.probe"  # what ``apply`` asks the hook as: no tool of any agent, and not logged
_TIMEOUT = 20
_TRIES = 10
_WARNINGS = 20
_FIELDS = {"schema", "other", "hours", "groups", "read", "write", "run", "must"}
# Every group there is. What each one allows is in ``judge``, and to change it is another version of SCHEMA.
GROUPS = {"inspect": "read the worktree, and read with git and GitHub",
          "test": "run pytest, unittest, ruff and mypy, without changing files",
          "setup": "prepare the environment: uv sync, and pip in .venv",
          "deliver": "tell Orca about its own task: the end, a question, its state",
          "commit": "commit on the current branch",
          "publish": "push the current branch, open a PR and comment on it"}
# The agents a set can be applied to: where, and the groups its adapter has.
AGY, OPENCODE = "antigravity", "opencode"
# What the rules of a role that coordinates need of an agent, and ``role``: which of it its adapter can say (D-E3B-8).
FOR_A_ROLE = {"refuse": "refuse a command or a file without asking",
              "command": "allow a command by how it starts, and refuse it by what it has",
              "subagents": "refuse to start another agent",
              "no_operation": "hold for an agent that serves no operation"}
ADAPTERS: dict[str, dict[str, Any]] = {
    AGY: {"file": ".agents/hooks.json", "groups": ("inspect", "test", "setup", "deliver"), "role": ()},  # its hook answers of an operation
    OPENCODE: {"file": ".opencode/opencode.json", "groups": tuple(GROUPS), "role": tuple(FOR_A_ROLE),
               "document": rules.document}}
_SLOTS = ("intended", "submitted", "uncertain")  # its worker may still be there
_PROTECTED = ("main", "master", "develop")  # and the bases of the PRs: nothing is pushed to them (D-03)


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
    return _named(operations, (operations.get("purposes") or {}).get(purpose) or {}, f"purpose {purpose}")


def _named(operations: Mapping[str, Any], asked: Mapping[str, Any], of_whom: str) -> dict[str, Any] | None:
    if "permissions" not in asked:
        return None
    name, sets = asked["permissions"], operations.get("permission_sets")
    if not isinstance(name, str) or not name:
        raise ValueError(f"{of_whom}: permissions must be the name of a permission set")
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
    return (_for_opencode(config, purpose, found) if agent == OPENCODE else found), None


def of_role(config: Mapping[str, Any], profile: str, role: str, given: Mapping[str, Any], agent: str,
            closed: Sequence[Path]) -> tuple[dict[str, Any] | None, list[str]]:
    """(the set of a role that coordinates, what this agent cannot be held to of what its rules need). None if it has no set.

    ``given``: the role as the profile declares it. ``closed``: the folders of SAWE. It authorizes nothing: what a role asks,
    its entry judges."""
    operations = config["operations"]
    found = _named(operations, given, f"role {role}")
    if found is None:
        return None, []
    if used := sorted(n for n, p in (operations.get("purposes") or {}).items() if isinstance(p, Mapping) and p.get("role") == role):
        raise ValueError(f"role {role} coordinates, and nothing is dispatched to it: purpose {', '.join(used)}")
    if problem := rules.problem(found["set"]) or rules.problem_of_role(found["set"], role, profile):
        raise ValueError(f"invalid permission set {found['ref']['name']}: {problem}")
    if "profiles" not in given:
        raise ValueError(f"role {role} needs profiles, with the agent that the rules are of")
    if agent not in ADAPTERS:
        raise ValueError(f"SAWE has no permission adapter for {agent}")
    folders = list(dict.fromkeys(os.path.abspath(p) for p in closed))
    return {**found, "profile": given["profiles"][0], "role": {"name": role, "profile": profile, "closed": folders,
                                                                      "actions": list(given["actions"])}}, [
        n for n in FOR_A_ROLE if n not in ADAPTERS[agent]["role"]]


def _for_opencode(config: Mapping[str, Any], purpose: str, found: dict[str, Any]) -> dict[str, Any]:
    """The set with what else its rules are made of: the profile of OpenCode the purpose is served with and, to publish,
    the bases a PR may be opened to. What a human authorizes is the digest of the set with these bases."""
    given = found["set"]
    if "publish" in given.get("groups", ()):
        bases = config.get("integration_branches")
        if not _texts(bases) or not bases:
            raise ValueError(f"invalid permission set {found['ref']['name']}: to publish, integration_branches of the profile "
                             "has to name the base of the PRs")
        given = {**given, "base": sorted(set(bases))}
    if problem := rules.problem(given):
        raise ValueError(f"invalid permission set {found['ref']['name']}: {problem}")
    operations = config["operations"]
    role = (operations.get("roles") or {}).get(operations["purposes"][purpose].get("role")) or {}
    if not _texts(role.get("profiles")) or not role["profiles"]:
        raise ValueError(f"purpose {purpose} needs a role with the profile that OpenCode serves it with")
    return {"ref": {**found["ref"], "sha256": parameters_digest(given)}, "set": given, "profile": role["profiles"][0]}


def described(found: Mapping[str, Any], agent: str = AGY) -> list[str]:
    """A set in lines a human can read before authorizing it. Its texts are in JSON: nothing in them is invisible."""
    given = found["set"]

    def listed(name: str) -> list[str]:
        return [f"  {name + ':':<9} {json.dumps(v)}" for v in given.get(name, ())]
    return [f"set {json.dumps(found['ref']['name'])}, sha256 {found['ref']['sha256']}",
            *(f"  {'group:':<9} {g} ({GROUPS[g]})" for g in given.get("groups", ())),
            *listed("base"), *listed("read"), *listed("write"), *listed("run"), *listed("must"),
            f"  {'the rest:':<9} {'refused without asking' if given['other'] == 'deny' else 'asked'}",
            f"  {'for:':<9} " + (f"{given.get('hours', MAX_HOURS)} h from the dispatch" if agent != OPENCODE else
                                 f"until its file is removed: the rules of OpenCode do not end by themselves after {given.get('hours', MAX_HOURS)} h")]


# --- the worktree -------------------------------------------------------------------------------

def _document(state_dir: Path) -> dict[str, Any]:
    """What is written in the worktree: only whom to ask. What is allowed is in the journal, out of the worktree."""
    command = shlex.join([sys.executable, "-I", "-m", "sawe_orca.permissions.hook", str(Path(state_dir).resolve())])
    return {MARK: {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": command, "timeout": _TIMEOUT}]}]}}


def _written(found: Mapping[str, Any], directory: str | Path, agent: str, state_dir: Path) -> dict[str, Any]:
    write = ADAPTERS[agent].get("document")
    return _document(state_dir) if write is None else write(found, directory)


def _refused(found: Mapping[str, Any], directory: str | Path, agent: str) -> list[str]:
    """What the set must allow and does not; and, to publish, a branch that nothing is pushed to."""
    if agent != OPENCODE:
        return list(refused(directory, found["set"]))
    problems = rules.refused(directory, found["set"], rules.of(found, directory))
    if "publish" in found["set"].get("groups", ()):
        try:
            branch = _git(Path(directory), "symbolic-ref", "--short", "HEAD")
        except ValueError:
            return [*problems, "the worktree is on no branch, and the set publishes the current one"]
        if branch.casefold() in (*_PROTECTED, *(b.casefold() for b in found["set"].get("base", ()))):
            problems.append(f"the worktree is on {branch}, and the set would push to it")
    return problems


def _read(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _is_ours(path: Path, agent: str) -> bool:
    if path.is_symlink() or path.parent.is_symlink():
        return False
    found = _read(path)
    return rules.is_document(found) if agent == OPENCODE else isinstance(found, dict) and list(found) == [MARK]


def difference(found: Mapping[str, Any], directory: str | Path, agent: str, state_dir: Path) -> str | None:
    """Why the agent of this worktree would not work with this set; None if it would. It writes nothing."""
    path = Path(directory) / ADAPTERS[agent]["file"]
    if not _is_ours(path, agent):
        return f"no {'rules' if agent == OPENCODE else 'hook'} of SAWE in {path}"
    if _read(path) != _written(found, directory, agent, state_dir):
        return (f"{path} has the rules of another set, or they were changed: apply the set again" if agent == OPENCODE else
                f"{path} asks another SAWE, or another journal: apply the set again")
    if problems := _refused(found, directory, agent):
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


def in_use(found: Mapping[str, Any], directory: str | Path, opencode: Any, *, tries: int = 1,
           wait: Callable[[float], None] = time.sleep) -> str | None:
    """Why OpenCode, in this worktree, does not work with these rules; None if it does. Its service takes a while to read them."""
    if opencode is None:
        return "nothing here reads what OpenCode uses"
    wanted, why = rules.of(found, directory), ""
    for left in reversed(range(tries)):
        try:
            if rules.in_use(wanted, opencode.rules(str(directory), found["profile"])):
                return None
            why = f"opencode debug agents does not show these rules as the last ones of {found['profile']}"
        except RuntimeEvidenceError as exc:
            why = str(exc)
        if left:
            wait(2)
    return why


def apply(found: Mapping[str, Any], directory: str | Path, agent: str, state_dir: Path, opencode: Any = None) -> Path:
    """Give the agent of this worktree the set. It refuses a file that is not of SAWE, or that git follows.

    ``opencode``: what reads the rules that OpenCode uses, which has to show them before this ends well (D-04)."""
    directory, file = Path(directory), ADAPTERS[agent]["file"]
    path = directory / file
    if path.parent.is_symlink() or os.path.lexists(path) and not _is_ours(path, agent):
        raise ValueError(f"{path} is not of SAWE: nothing was written")
    if _git(directory, "ls-files", "--", file):
        raise ValueError(f"{path} is versioned: nothing was written")
    if problems := _refused(found, directory, agent):
        raise ValueError(f"the set refuses what it must allow, and nothing was written: {'; '.join(problems)}")
    if agent != OPENCODE:
        with closing(JournalReading(Path(state_dir) / "journal.db")) as journal:  # the hook would leave agy to itself
            if not journal.available:
                raise ValueError(f"the journal cannot be read, and nothing was written: {journal.detail}")
    before, made = path.read_bytes() if path.exists() else None, not path.parent.exists()
    excluded = _exclude(directory, file)
    try:
        path.parent.mkdir(exist_ok=True)
        path.write_text(json.dumps(_written(found, directory, agent, state_dir), indent=1) + "\n", encoding="utf-8")
        if agent != OPENCODE:
            _tested(path, directory)
        elif why := in_use(found, directory, opencode, tries=_TRIES):
            raise ValueError(f"OpenCode does not use the rules, and nothing was applied: {why}")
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
    if not _is_ours(path, agent):
        raise ValueError(f"{path} is not of SAWE: nothing was removed")
    path.unlink()
    return path, True


def linked_out(found: Mapping[str, Any], directory: str | Path, agent: str) -> list[str]:
    """The links in the folders of ``read`` that lead to what the set does not let read, each with the path to add (B-11).

    Only the first level of each folder, and of ``skills`` in it, is looked at. OpenCode follows no link: of it, none is told."""
    if agent == OPENCODE:
        return []
    judge, told = Judge(directory, found["set"]), {}
    covered = [judge.root, *judge.read]
    for root in judge._roots(found["set"].get("read", ())):
        skills = root / "skills"
        for folder in (root, *([skills] if judge._inside(Path(os.path.realpath(skills)), covered) else [])):
            try:
                links = sorted(e.path for e in os.scandir(folder) if e.is_symlink())
            except OSError:  # a file, or what cannot be listed: nothing is known of it
                continue
            for link in links:
                real = Path(os.path.realpath(link))
                if real.exists() and not judge._inside(real, covered):
                    told[link] = f"{link} is a link to {real}, which the agent may not read: add {json.dumps(str(real), ensure_ascii=False)} to read"
    return list(told.values())[:_WARNINGS]


def _ruled_here(journal: JournalReading, directory: Path) -> list[tuple[dict[str, Any], Mapping[str, Any]]]:
    """(each operation dispatched to this worktree with rules of OpenCode, its set)."""
    found = []
    for row in journal.every():
        expected = json.loads(row["expectation"] or "{}")
        where = path_of(str((expected.get("execution") or {}).get("worktree") or ""))
        if where and Path(where).resolve() == directory.resolve() and ruled(expected):
            found.append((row, expected["permissions"]["set"]))
    return found


def serving(directory: str | Path, state_dir: Path) -> str | None:
    """Why a role does not get its rules in this worktree: they are of a worker that may still be there (E3B-14)."""
    with closing(JournalReading(Path(state_dir) / "journal.db")) as journal:
        if not journal.available:
            return f"the journal cannot be read, so nobody knows whose rules are in this worktree: {journal.detail}"
        open_ = [row["operation_id"] for row, _ in _ruled_here(journal, Path(directory)) if row["state"] in _SLOTS]
    return f"this worktree has the rules of {', '.join(open_)}, which did not end" if open_ else None


def left_behind(directory: str | Path, state_dir: Path, now: float, owner: tuple[str, str] | None = None) -> str | None:
    """That the rules of OpenCode outlived what they were authorized for (D-05): nothing else ends them. None if they did not.

    ``owner``: (domain, profile) of the only operations to name; None for any."""
    path = Path(directory) / ADAPTERS[OPENCODE]["file"]
    if not _is_ours(path, OPENCODE):
        return None
    with closing(JournalReading(Path(state_dir) / "journal.db")) as journal:
        if not journal.available:
            return f"the journal cannot be read, so nobody knows whether these rules are still needed: {journal.detail}"
        found = _ruled_here(journal, Path(directory))
    if not found:
        return None
    running = [(row, given) for row, given in found if row["state"] in _SLOTS]
    if not running:
        row = max((row for row, _ in found), key=lambda r: r["updated_at"])
        if path.stat().st_mtime > row["updated_at"]:
            return None
        return f"what the rules in {path} were for ended: remove them" if owner not in (None, (row["domain"], row["profile"])) else (
            f"{row['operation_id']} ended ({row['state']}) and its rules are still in {path}: remove them")
    row, given = running[-1]
    hours = given.get("hours", MAX_HOURS)
    if now < row["created_at"] + 3600 * hours:
        return None
    return f"the hours of the rules in {path} are over, and they do not end by themselves" if owner not in (
        None, (row["domain"], row["profile"])) else (
        f"the {hours} h of {row['operation_id']} are over and its rules are still in use in {path}: they do not end by themselves")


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


def ruled(expectation: Mapping[str, Any]) -> bool:
    """Whether the operation was dispatched with a set that is rules of OpenCode: only those name the profile they are of."""
    given = expectation.get("permissions") or {}
    return "set" in given and "profile" in given


def in_force(given: Mapping[str, Any], session: Session | None) -> tuple[bool | None, str | None]:
    """(whether every message of the dispatch is of the profile that has the rules, what to say if not); None: not known.

    ``session``: what was read now, of this very execution. An earlier reading does not tell who acted since."""
    if session is None:
        return None, None  # why is already told
    acted = sorted(set(session.profiles))
    if set(acted) - {given["profile"]}:
        return False, (f"the rules of the permission set {given['ref']['name']} did not apply: they are of the agent "
                       f"{given['profile']}, and who acted was {', '.join(acted)}")
    if not acted or session.unnamed:
        return None, "the session does not say which agent wrote every message: whether the rules of the permission set applied is not known"
    return True, None


def refused_by_opencode(state_dir: Path, opencode: Any, operation: str | None = None,
                        owner: tuple[str, str] | None = None) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(what OpenCode refused to each operation it served, the operations of which nobody knows it, with why).

    It is read now, of the sessions of OpenCode, and copied nowhere (D-120-11). ``rejected`` is all that OpenCode says: not
    whether a rule or a person refused it. ``owner``: (domain, profile) of the only operations to look at; None for all."""
    found, unread = [], []
    with closing(JournalReading(Path(state_dir) / "journal.db")) as journal:
        if not journal.available:
            return [], [{"operation": operation, "why": f"the journal cannot be read: {journal.detail}"}]
        for row in journal.every():
            if owner is not None and (row["domain"], row["profile"]) != owner:
                continue  # not even its session is read
            expected = json.loads(row["expectation"] or "{}")
            execution = expected.get("execution") or {}
            runtime = execution.get("runtime") or {}
            if operation not in (None, row["operation_id"]) or not (
                    ruled(expected) or (runtime.get("launched") or runtime.get("requested")) == OPENCODE):
                continue
            if row["state"] == "not_committed" and not row["dispatch_id"]:
                continue  # nothing was started, so there is no session
            try:
                missing = identity(row, journal.attempts(row["operation_id"]))[1]
                if missing:
                    raise RuntimeEvidenceError(f"its execution is not identified ({', '.join(missing)})", ours=True)
                if not isinstance(execution.get("worktree"), str) or type(expected.get("started_at")) not in (int, float):
                    raise RuntimeEvidenceError("its record does not say its worktree, or when it started", ours=True)
                if opencode is None:
                    raise RuntimeEvidenceError("nothing here reads the sessions of OpenCode", ours=True)
                session = opencode.session(path_of(execution["worktree"]), row["dispatch_id"], expected["started_at"])
                if session is None:
                    raise RuntimeEvidenceError("no single session of OpenCode has its dispatch in the brief", ours=True)
            except RuntimeEvidenceError as exc:
                unread.append({"operation": row["operation_id"], "why": noted(exc)})
                continue
            found += [{"at": r["at"], "operation": row["operation_id"], "tool": r["tool"], "asked": r["asked"],
                       "answer": "rejected", "source": "opencode_session"} for r in session.refused]
    return found, unread
