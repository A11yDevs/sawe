"""held.py WORLD : what an earlier version makes of a journal of the candidate, and what it does when it is asked for more."""
import json
import sys

import act
from world import World, dump

d = World.load(sys.argv[1])
op = act.last(d)["operation_id"]
db = d.path / "state/journal.db"
P = ("--profile", "p")


def held():
    """What a grant would add to: attempts, calls, and what reached Orca and GitHub."""
    return {"attempts": [a["state"] for a in d.journal.attempts(op)], "calls": [c["call_id"] for c in d.journal.calls(op)],
            "started": len(d.started), "posted": len(d.posted)}


R = {"before": held(), "state": act.last(d)["state"], "told": {}}
before, sha = dump(db), d.sha()
R["told"]["status"], R["told"]["dry_run"] = d.cli("status"), d.cli("reconcile", "--dry-run")
R["told"]["show"] = d.cli("operation", "show", op)
R["read_only"] = dump(db) == before and d.sha() == sha
R["asked"] = {}
for what in sys.argv[2:]:
    if what == "begin_call":  # the journal itself, whatever comes before it
        call = d.journal.calls(op)[0]
        known, mine = d.journal.begin_call(op, execution=call["execution"], effect=call["effect"], intent={})
        R["asked"][what] = {"mine": mine, "same": known["call_id"] == call["call_id"]}
        continue
    if what == "reconcile":
        code, told = d.cli("reconcile")
    elif what == "step":
        code, told = d.step("--goal", "correction_awaiting_reassessment")
    else:
        if what != "track":
            act.grant(d, what)
        code, told = act.do(d, what)
        d.grant = d.path / "host/authorization.json"
    R["asked"][what] = {"code": code, "told": told}
R["after"], R["state_after"] = held(), act.last(d)["state"]
sys.stdout = sys.__stdout__
print(json.dumps(R, sort_keys=True, default=str))
