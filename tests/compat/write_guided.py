"""Write the 12 guided journals from the candidate wheel."""
import shutil
import sys
from pathlib import Path

from world import H2, World, considers, finding, material, new, proposal, responds_to, supersedes, written

out = Path(sys.argv[1])
C = ("--goal", "correction_awaiting_reassessment")


def snap(d, name):
    d.save()
    shutil.copytree(d.path, out / name)


def blocking(d):
    d.pull.report("implementation-report")
    r = d.pull.report("technical-review", [finding()])
    d.conclusion = d.pull.report("architectural-review", [finding()], [considers(r)])


def correct(d):
    _, p = d.step(*C)
    d.serves = "developer"
    d.authorize("dispatch_developer", asked=material("correction", findings=p["proposal"]["parameters"]["findings"]))
    return d.step("--confirm", p["proposal_sha256"], "--live", *C)


d = new(out / "_a")
blocking(d)
c, o = correct(d)
assert o["status"] == "submitted", o
snap(d, "dev-submitted")
x = o["receipt"]["dispatchId"]
d.host.finish(x, "failed")
snap(d, "dev-failed-untracked")


def fork(name, new_name):
    shutil.copytree(out / name, out / new_name)
    return World.load(out / new_name)


d = fork("dev-submitted", "_c")
d.host.finish(x)
snap(d, "dev-ended-undelivered")
d.track(x)
snap(d, "dev-worker_completed")

d = fork("dev-submitted", "_d")
d.correction = d.deliver(x, H2, "correction-report", [proposal()], [responds_to(d.conclusion)]) or (
    "issue_comment", d.pull._number
)
d.host.finish(x)
snap(d, "dev-delivered-untracked")
assert d.track(x)["state"] == "committed"
d.older()
snap(d, "dev-committed")

d.serves = "architect"
d.authorize("dispatch_architect", asked=material("reassessment", head=H2))
c, o = d.live()
assert o["status"] == "submitted", o
y = o["receipt"]["dispatchId"]
snap(d, "arch-submitted")
d.host.finish(y)
snap(d, "arch-ended-unpublished")

body = written(
    "architectural-reassessment",
    finding("RV-01", "RESOLVED"),
    head=H2,
    references=[supersedes(d.conclusion), considers(d.correction)],
)
d.body = body
d.save()
shutil.copytree(d.path, out / "arch-to-publish")
assert d.publish(y, body)[0] == 0
snap(d, "arch-published-untracked")
assert d.track(y)["state"] == "committed"
snap(d, "arch-committed")

# Uncertain: worker-start timed out before returning a receipt
d = new(out / "_b")
blocking(d)
real = d.orca


def lost(args):
    r = real(args)
    if args[1:3] == ["orchestration", "worker-start"]:
        from sawe_orca.orca import OrcaError
        raise OrcaError("timeout")
    return r


d.orca = lost
try:
    c, o = correct(d)
finally:
    del d.orca
snap(d, "dev-uncertain")
