"""Write the 11 baseline journals from v0.9.0 via the dispatch host (without guided step)."""
import shutil
import sys
from pathlib import Path

from world import H1, H2, World, argv, considers, finding, material, new, proposal, responds_to, supersedes, written

out = Path(sys.argv[1])


def snap(d, name):
    d.save()
    shutil.copytree(d.path, out / name)


def fork(name, new_name):
    shutil.copytree(out / name, out / new_name)
    return World.load(out / new_name)


def blocking(d):
    d.pull.report("implementation-report")
    r = d.pull.report("technical-review", [finding()])
    d.conclusion = d.pull.report("architectural-review", [finding()], [considers(r)])
    d.keys = [f["key"] for f in d.next()["findings"]["items"]]


def send(d, purpose, cap, head=H1, findings=(), **change):
    d.authorize(cap, asked=material(purpose, head=head, findings=list(findings), **change))
    more = sum((["--supersedes", change["supersedes"]] for _ in [0] if "supersedes" in change), [])
    return d.dispatch(*argv(purpose, head=head, findings=findings), *more)


d = new(out / "_a", planning="dev.review-cycle@1")
blocking(d)
d.serves = "developer"
blockers = d.next()["findings"]["blocking_open_findings"]
d.blockers = blockers
c, o = send(d, "correction", "dispatch_developer", findings=blockers)
assert o["status"] == "submitted", o
x = o["receipt"]["dispatchId"]
snap(d, "dev-submitted")

d.host.finish(x, "failed")
snap(d, "dev-failed-untracked")
d.track(x)
snap(d, "dev-failed")

d = fork("dev-submitted", "_b")
d.host.finish(x)
d.track(x)
snap(d, "dev-worker_completed")

import act  # noqa: E402
act.grant(d, "close")
assert act.do(d, "close")[0] == 0
snap(d, "dev-abandoned")

d = fork("dev-submitted", "_c")
d.correction = d.deliver(x, H2, "correction-report", [proposal()], [responds_to(d.conclusion)]) or (
    "issue_comment", d.pull._number
)
d.host.finish(x)
assert d.track(x)["state"] == "committed"
d.older()
snap(d, "dev-committed")

d.serves = "architect"
c, o = send(d, "reassessment", "dispatch_architect", head=H2)
assert o["status"] == "submitted", o
y = o["receipt"]["dispatchId"]
d.host.finish(y)
d.body = written(
    "architectural-reassessment",
    finding("RV-01", "RESOLVED"),
    head=H2,
    references=[supersedes(d.conclusion), considers(d.correction)],
)
snap(d, "arch-to-publish")
assert d.publish(y, d.body)[0] == 0
snap(d, "arch-published-untracked")
assert d.track(y)["state"] == "committed"
snap(d, "arch-committed")

d = new(out / "_d", planning="dev.review-cycle@1")
blocking(d)
d.serves = "developer"
real = d.orca


def lost(args):
    r = real(args)
    if args[1:3] == ["orchestration", "worker-start"]:
        from sawe_orca.orca import OrcaError
        raise OrcaError("timeout")
    return r


d.orca = lost
send(d, "correction", "dispatch_developer", findings=blockers and d.next()["findings"]["blocking_open_findings"])
del d.orca
snap(d, "dev-uncertain")

d = new(out / "_e", planning="dev.review-cycle@1")
z = d.host.dispatch(1, "developer")
d.register(z)
snap(d, "ext-submitted")
