"""write_held.py GUIDED OUT : what only the candidate records, from the guided journals: a call that was not sent, and
operations that were reopened after an attempt that was uncertain (M-3, C0-05)."""
import shutil
import sys
from pathlib import Path

from world import T, World

guided, out = Path(sys.argv[1]), Path(sys.argv[2])


def fork(name, new_name):
    shutil.copytree(guided / name, out / new_name)
    return World.load(out / new_name)


d = fork("arch-to-publish", "unsent")
op = d.journal.pending()[-1]
real = T.review_pilot.pilot_runtime  # the credential is gone by the time of the request: the transport says that nothing was sent
T.review_pilot.pilot_runtime = lambda repository, credential, **known: real(repository, lambda: "", **known)
code, told = d.publish(op["dispatch_id"], d.body)
T.review_pilot.pilot_runtime = real
call, = d.journal.calls(op["operation_id"])
assert code == 1 and call["unsent"] == "no_credential" and call["answer"] is None and not call["doubts"], (told, call)
d.save()

for proven in ("not_committed", "failed"):
    d = fork("dev-uncertain", f"reopened-{proven}")
    op = d.journal.pending()[-1]["operation_id"]
    d.journal.mark(op, proven)
    assert d.journal.reopen(op, "again")["state"] == "intended"
    assert d.journal.attempts(op)[-1]["state"] == proven
    d.save()
