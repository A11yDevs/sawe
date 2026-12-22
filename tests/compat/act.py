"""act.py WORLD grant|do ACTION : write an authorization or perform an action in separate processes."""
import json
import sqlite3
import sys

from world import AGENT, BASE, H1, H2, MODEL, PR, REPO, TARGET, Orca, World, argv, dump, material, parameters_digest


def last(d):
    row = sqlite3.connect(d.path / "state/journal.db").execute(
        "select operation_id, dispatch_id, state, expectation, target from operations order by created_at desc, rowid desc"
    ).fetchone()
    return dict(zip(("operation_id", "dispatch_id", "state", "expectation", "target"), row))


F = "host/grant.json"


def grant(d, what):
    o = last(d)
    base = {"approved": True, "authority_id": "human-9", "expires_at": "2999-01-01T00:00:00Z", "profile": "p", "target": TARGET}
    from test_dispatch_contracts_and_pilot import ATTESTATIONS
    att = dict.fromkeys(ATTESTATIONS, True)
    if what == "close":
        run = json.loads(o["expectation"])["execution"]
        g = {
            **base,
            "capabilities": ["abandon_operation"],
            "parameters_digest": parameters_digest(
                {
                    "repository": REPO,
                    "pr": PR,
                    "task_id": run["task"],
                    "worktree": f"id:{run['worktree']}",
                    "agent": run["runtime"]["launched"],
                    "model": run["model"]["launched"],
                }
            ),
        }
    elif what == "recover":
        from sawe_orca.runtime import recovery_material
        x = list(d.host.workers)[-1]
        rec = Orca(runner=d.orca).worker(x)
        g = {
            **base,
            "capabilities": ["recover_receipt"],
            "parameters_digest": parameters_digest(recovery_material(d.journal.get(o["operation_id"]), rec)),
        }
    elif what == "publish":
        g = d.authorization(o["dispatch_id"], d.body)
    elif what in ("correct", "supersede"):
        b = d.next()["findings"]["blocking_open_findings"] if what == "correct" else json.loads(o["expectation"])["findings"]
        g = {
            **base,
            **att,
            "capabilities": ["dispatch_developer"],
            "parameters_digest": parameters_digest(
                material("correction", findings=b, **({"supersedes": o["operation_id"]} if what == "supersede" else {}))
            ),
        }
    elif what in ("reassess", "step-reassess"):
        g = {
            **base,
            **att,
            "capabilities": ["dispatch_architect"],
            "parameters_digest": parameters_digest(material("reassessment", head=H2)),
        }
    elif what == "scoped":
        g = {
            **base,
            **att,
            "grant_mode": "scoped",
            "allowed_agents": [AGENT],
            "allowed_models": [MODEL],
            "capabilities": ["dispatch_architect"],
            "scope_digest": parameters_digest({"repository": REPO, "pr": PR, "head": H2, "base": BASE}),
        }
    elif what in ("wrong", "step-wrong"):
        g = {
            **base,
            **att,
            "capabilities": ["dispatch_architect"],
            "parameters_digest": parameters_digest(material("reassessment", head=H1)),
        }
    else:
        raise ValueError(f"unknown grant action: {what}")
    (d.path / F).write_text(json.dumps(g, sort_keys=True))


def do(d, what):
    o = last(d)
    d.grant = d.path / F
    P = ("--profile", "p")
    auth = ("--authorization", str(d.grant))
    if what == "close":
        return d.cli(*auth, "operation", "close", o["operation_id"], *P, "--reason", "fim")
    if what == "recover":
        return d.cli(*auth, "operation", "recover", o["operation_id"], *P, "--dispatch", list(d.host.workers)[-1], "--reason", "matched")
    if what == "track":
        return d.cli("operation", "track", o["operation_id"], *P)
    if what == "publish":
        g = json.loads(d.grant.read_text())
        d.authorization = lambda *a: g
        try:
            return d.publish(o["dispatch_id"], d.body)
        finally:
            del d.authorization
    if what == "supersede":
        return d.dispatch(*argv("correction", findings=json.loads(o["expectation"])["findings"]), "--supersedes", o["operation_id"])
    if what == "correct":
        return d.dispatch(*argv("correction", findings=json.loads(o["expectation"])["findings"]))
    if what in ("reassess", "scoped", "wrong"):
        d.serves = "architect"
        return d.dispatch(*argv("reassessment", head=H2))
    if what == "step":
        return d.step()
    if what in ("step-reassess", "step-wrong"):
        d.serves = "architect"
        return d.live()
    if what == "p1":
        return d.with_config(planning="dev.review-cycle@1"), {}
    if what == "p2":
        return d.with_config(planning="dev.review-cycle@2"), {}
    raise ValueError(f"unknown action: {what}")


if __name__ == "__main__":
    d = World.load(sys.argv[1])
    db = d.path / "state/journal.db"
    before, before_sha = dump(db), d.sha()
    r = {"grant": grant, "do": do}[sys.argv[2]](d, sys.argv[3])
    d.grant = d.path / "host/authorization.json"
    d.save()
    sys.stdout = sys.__stdout__
    if sys.argv[2] == "do":
        v = r[1] if isinstance(r[1], dict) else {}
        print(
            json.dumps(
                {
                    "code": r[0],
                    "status": v.get("status") or v.get("state"),
                    "reasons": v.get("reasons"),
                    "operation": last(d)["state"],
                    "wrote": dump(db) != before or d.sha() != before_sha,
                }
            )
        )
