"""What agy asks before each tool. It reads the journal and writes a line of a log: it never changes an operation."""
from __future__ import annotations

import json
import sys
import time
from contextlib import closing
from pathlib import Path
from typing import Any, Mapping

from sawe.journal import JournalReading
from sawe_orca.orca import directory

from .judge import decide

# While it may be running: a dispatch is there from its reservation, and its first tool may come before its receipt.
ANSWERED = ("intended", "submitted")


def standing(journal: Any, where: str, now: float) -> tuple[Mapping[str, Any] | None, str]:
    """(the one operation with a set in this worktree, why none)."""
    found = []
    for row in journal.pending():
        expected = json.loads(row["expectation"] or "{}")
        worktree = (expected.get("execution") or {}).get("worktree")
        if row["state"] in ANSWERED and worktree and Path(directory(worktree)).resolve() == Path(where).resolve():
            found.append((row, expected))
    if len(found) != 1:
        return None, f"{len(found)} operations open in this worktree"
    row, expected = found[0]
    given = expected.get("permissions")
    if given is None:
        return None, "the operation has no permission set"
    if now > row["created_at"] + 3600 * given["set"].get("hours", 8):
        return None, "the permission set expired"
    return {"operation": row["operation_id"], **given}, ""


def answer(state_dir: Path, asked: Mapping[str, Any], now: float) -> dict[str, Any]:
    call = asked.get("toolCall") or {}
    name, args = str(call.get("name")), call.get("args") if isinstance(call.get("args"), dict) else {}
    paths = asked.get("workspacePaths") or []
    if len(paths) != 1:
        return {"decision": "allow"}  # the usual flow of agy: nothing is approved, and it asks when it would
    with closing(JournalReading(state_dir / "journal.db")) as journal:
        given, why = standing(journal, paths[0], now) if journal.available and journal.exists else (None, "no journal")
    if given is None:
        return {"decision": "allow"}
    own = asked.get("artifactDirectoryPath")  # where agy keeps its own plans, out of the worktree
    given = {**given, "set": {**given["set"], "write": [*given["set"].get("write", ()), *([own] if own else [])]}}
    good, reason = decide(paths[0], given["set"], name, args)
    with open(state_dir / "permissions.jsonl", "a", encoding="utf-8") as log:
        log.write(json.dumps({"at": now, "operation": given["operation"], "set": given["ref"]["sha256"][:12], "tool": name,
                              "answer": "allowed" if good else given["set"]["other"], **({} if good else {"why": reason})}) + "\n")
    if good:
        return {"decision": "auto_approve"}
    return {"decision": "deny", "reason": reason} if given["set"]["other"] == "deny" else {"decision": "ask", "reason": reason}


if __name__ == "__main__":
    try:
        told = answer(Path(sys.argv[1]), json.load(sys.stdin), time.time())
    except Exception as exc:  # it never approves by an error
        told = {"decision": "force_ask", "reason": f"SAWE could not decide: {type(exc).__name__}"}
    print(json.dumps(told))
