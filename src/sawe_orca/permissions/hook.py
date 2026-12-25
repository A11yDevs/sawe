"""What agy asks before each tool: ``python -m sawe_orca.permissions.hook STATE_DIR``, with the request in its input.

It reads a copy of the journal and writes a line of a log: it never changes an operation. It answers for the one open
operation of the worktree, with the set that was authorized for it, whatever the profile says now. With none, or with
more than one, it leaves agy to its usual flow (``allow``), which approves nothing by itself. Agy takes a hook that
fails for one that said nothing, so an error of its own is an answer too: ``force_ask``.
"""
from __future__ import annotations

import json
import sys
import time
from contextlib import closing
from pathlib import Path
from typing import Any, Mapping

from sawe.journal import JournalReading
from sawe_orca.orca import directory

from . import AGY, MAX_HOURS, PROBE, record
from .judge import decide

# While its worker may be running: from the reservation, because the first tool may come before the receipt is recorded.
OPEN = ("intended", "submitted")
_LONGEST = 300


def standing(journal: Any, paths: list[str], now: float) -> tuple[dict[str, Any] | None, str]:
    """(the operation of this worktree and its set, why there is none)."""
    wanted, found = {Path(p).resolve() for p in paths}, []
    for row in journal.pending():
        expected = json.loads(row["expectation"] or "{}")
        execution = expected.get("execution") or {}
        where = directory(str(execution.get("worktree") or ""))
        if row["state"] in OPEN and where and Path(where).resolve() in wanted:
            found.append((row, expected, execution, where))
    if len(found) != 1:
        return None, f"{len(found)} operations open in this worktree"
    row, expected, execution, where = found[0]
    given = expected.get("permissions") or {}
    if "set" not in given:
        return None, "the operation has no permission set"
    if ((execution.get("runtime") or {}).get("requested") or AGY) != AGY:
        return None, "the permission set is of another agent"
    if now >= row["created_at"] + 3600 * given["set"].get("hours", MAX_HOURS):
        return None, "the permission set expired"
    return {"operation": row["operation_id"], "worktree": where, "task": execution.get("task"), **given}, ""


def _subject(args: Mapping[str, Any]) -> str | None:
    """The command or the path, never what is written in a file: not the text of a here-document either."""
    told = args.get("CommandLine")
    if isinstance(told, str) and "<<" in told:
        told = told.partition("<<")[0] + "<< ..."
    if told is None:
        told = next((args[k] for k in ("Path", "AbsolutePath", "TargetFile", "DirectoryPath", "SearchPath") if args.get(k)), None)
    return None if told is None else str(told)[:_LONGEST]


def answer(state_dir: Path, asked: Any, now: float) -> dict[str, Any]:
    call, paths = asked["toolCall"], asked["workspacePaths"]
    name, args = call["name"], call.get("args") or {}
    if not isinstance(name, str) or not isinstance(args, dict) or not isinstance(paths, list) or not paths or not all(
            isinstance(p, str) and p for p in paths):
        raise ValueError("not a request of agy")
    with closing(JournalReading(state_dir / "journal.db")) as journal:
        given = standing(journal, paths, now)[0] if journal.exists and journal.available else None
    if given is None:
        return {"decision": "allow"}
    allowed, own = given["set"], asked.get("artifactDirectoryPath")  # where agy keeps its own plans
    root = Path(given["worktree"]).resolve()
    if isinstance(own, str) and own.startswith("/") and not {root, Path(own).resolve()} & {
            *root.parents, *Path(own).resolve().parents} and Path(own).resolve() != root:  # neither holds the other
        allowed = {**allowed, "write": [*allowed.get("write", ()), own]}
    good, why = decide(given["worktree"], allowed, name, args, given["task"])
    told = {"decision": "auto_approve"} if good else {"decision": allowed["other"], "reason": f"SAWE: {why}"[:_LONGEST]}
    if name != PROBE:
        record(state_dir, {"at": now, "operation": given["operation"], "set": given["ref"], "tool": name[:_LONGEST],
                           "asked": _subject(args), "answer": told["decision"], **({} if good else {"why": told["reason"]})})
    return told


def main() -> None:
    try:
        told = answer(Path(sys.argv[1]), json.load(sys.stdin), time.time())
    except Exception as exc:  # never the usual flow in silence, and never an approval
        told = {"decision": "force_ask", "reason": f"SAWE could not decide: {type(exc).__name__}"}
    print(json.dumps(told))


if __name__ == "__main__":
    main()
