"""read.py WORLD : everything this version reports on a world, with @2 and @1, and after tracking."""
import json
import sqlite3
import sys

from world import TARGET, World, dump

d = World.load(sys.argv[1])
R = {}
db = d.path / "state/journal.db"
P = ("--profile", "p")
ops = [r[0] for r in sqlite3.connect(db).execute("select operation_id from operations order by created_at, rowid")]

before, sha = dump(db), d.sha()
R["status"], R["dry_run"] = d.cli("status"), d.cli("reconcile", "--dry-run")
for i, o in enumerate(ops):
    R[f"show{i}"], R[f"recover{i}"] = d.cli("operation", "show", o), d.cli("operation", "recover", o, *P)
for v in ("2", "1"):
    d.with_config(planning=f"dev.review-cycle@{v}")
    R[f"context@{v}"] = d.cli("context", TARGET, *P)
    R[f"plan@{v}"] = d.cli("plan", TARGET, *P, "--bindings", "--ir", "--pddl")
for i, (e,) in enumerate(sqlite3.connect(db).execute("select detail from events where kind='guided_basis' order by id")):
    file = d.path / f"model{i}.json"
    file.write_text(json.dumps({"model": json.loads(e)["model"]}))
    R[f"verify{i}"] = d.cli("model", "verify", str(file))
R["read_only"] = dump(db) == before and d.sha() == sha

for v in ("2", "1"):
    d.with_config(planning=f"dev.review-cycle@{v}")
    R[f"next@{v}"] = d.cli("next", TARGET, *P)
    R[f"compact@{v}"] = d.cli("next", TARGET, *P, "--compact")

for i, o in enumerate(ops):
    R[f"track{i}"] = d.cli("operation", "track", o, *P)
R["reconcile"] = d.cli("reconcile")
for i, o in enumerate(ops):
    R[f"after{i}"] = d.cli("operation", "show", o)

sys.stdout = sys.__stdout__
print(json.dumps(R, sort_keys=True, default=str))
