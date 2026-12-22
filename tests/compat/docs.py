"""docs.py DIR step... : documents domain, using each version's own documents_demo.py alongside its wheel."""
import contextlib
import io
import json
import os
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

_x = tempfile.mkdtemp()
os.environ.update(XDG_STATE_HOME=_x, XDG_CONFIG_HOME=_x)
EX = Path(os.environ["DOCS"])
sys.path.insert(0, str(EX))

import documents_demo as demo  # noqa: E402
import sawe  # noqa: E402
from sawe.cli import main  # noqa: E402

assert "site-packages" in sawe.__file__, sawe.__file__
d = Path(sys.argv[1])


def run(*a):
    b = io.StringIO()
    with contextlib.redirect_stdout(b), contextlib.redirect_stderr(io.StringIO()):
        try:
            c = main(
                ["--config-dir", str(d), "--state-dir", str(d / "state"), *a],
                runtimes=[demo.DocumentsHost(demo.TOOLS)],
                extensions=[demo.DocumentCommands()],
            )
        except SystemExit as e:
            return e.code, {}
    return c, json.loads(b.getvalue())


if sys.argv[2] == "init":
    for f in ("domains", "profiles", "library"):
        shutil.copytree(EX / f, d / f)
    p = d / "profiles/documents.json"
    v = json.loads(p.read_text())
    v["config"]["planning"] = "documents.planning@1"
    p.write_text(json.dumps(v))
    sys.exit()

P = ("--profile", "documents")
S = ("step", "report", *P, "--goal", "validated")
for w in sys.argv[2:]:
    ops = (
        [r[0] for r in sqlite3.connect(d / "state/journal.db").execute("select operation_id from operations order by rowid")]
        if (d / "state/journal.db").exists()
        else []
    )
    if w == "guided":
        _, p = run(*S)
        r = run(*S, "--confirm", p["proposal_sha256"], "--live")
    elif w == "step":
        r = run(*S)
    elif w == "track":
        r = run("operation", "track", ops[-1], *P)
    elif w == "show":
        r = run("operation", "show", ops[-1])
    elif w == "plan":
        r = run("plan", "report", *P, "--goal", "validated")
    elif w in ("next", "context"):
        r = run(w, "report", *P)
    elif w == "status":
        r = run("status")
    else:
        r = run("dispatch", "report", *P, "--capability", w, "--live")
    print(
        json.dumps(
            {
                "do": w,
                "code": r[0],
                "status": r[1].get("status") or r[1].get("state"),
                "next": r[1].get("next"),
                "kinds": [e["kind"] for e in r[1].get("events", [])],
            }
        )
    )
