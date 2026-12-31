"""read.py STATE : what this version tells of a journal, opening it only to read it."""
import contextlib
import hashlib
import importlib.util
import io
import json
import sqlite3
import sys
import tempfile
import types
from pathlib import Path

import sawe

assert "site-packages" in sawe.__file__, sawe.__file__
state = Path(sys.argv[1])
journal = state / "journal.db"


def old(*argv):
    from sawe.cli import main
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(io.StringIO()):
        code = main(["--config-dir", tempfile.mkdtemp(), "--state-dir", str(state), *argv])
    return code, json.loads(said.getvalue())


def new(*argv):
    """1.4.0 has no commands: what answers ``workflow.status@1`` and ``workflow.operation@1``, over the copy that a query reads."""
    from sawe import requests
    from sawe.composition import Composition
    from sawe.journal import JournalReading
    ctx = requests.Context(types.SimpleNamespace(config_dir=tempfile.mkdtemp(), state_dir=state, operation=argv[-1]), Composition())
    with contextlib.closing(JournalReading(journal)) as ctx.journal:
        return 0, json.loads(requests.as_json(requests.status(ctx) if argv == ("status",) else requests.operation(ctx)))


tell = old if importlib.util.find_spec("sawe.cli") else new

with contextlib.closing(sqlite3.connect(f"file:{journal}?mode=ro", uri=True)) as db:
    operations = [o for (o,) in db.execute("select operation_id from operations order by created_at, rowid")]
before = hashlib.sha256(journal.read_bytes()).hexdigest()
told = {"status": tell("status"), "show": {o: tell("operation", "show", o) for o in operations}}
told["same"] = hashlib.sha256(journal.read_bytes()).hexdigest() == before
print(json.dumps(told, sort_keys=True))
