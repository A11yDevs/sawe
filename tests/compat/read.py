"""read.py STATE : what this version tells of a journal, opening it only to read it."""
import contextlib
import hashlib
import io
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

import sawe
from sawe.cli import main

assert "site-packages" in sawe.__file__, sawe.__file__
state = Path(sys.argv[1])
journal = state / "journal.db"


def cli(*argv):
    said = io.StringIO()
    with contextlib.redirect_stdout(said), contextlib.redirect_stderr(io.StringIO()):
        code = main(["--config-dir", tempfile.mkdtemp(), "--state-dir", str(state), *argv])
    return code, json.loads(said.getvalue())


with contextlib.closing(sqlite3.connect(f"file:{journal}?mode=ro", uri=True)) as db:
    operations = [o for (o,) in db.execute("select operation_id from operations order by created_at, rowid")]
before = hashlib.sha256(journal.read_bytes()).hexdigest()
told = {"status": cli("status"), "show": {o: cli("operation", "show", o) for o in operations}}
told["same"] = hashlib.sha256(journal.read_bytes()).hexdigest() == before
print(json.dumps(told, sort_keys=True))
