"""Simulated Orca and GitHub world persisted beside the journal across processes."""
import hashlib
import io
import json
import os
import pickle
import sqlite3
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

_x = tempfile.mkdtemp()
os.environ.update(XDG_STATE_HOME=_x + "/s", XDG_CONFIG_HOME=_x + "/c")
TESTS = Path(os.environ["SAWE_COMPAT_TESTS"])
sys.path.insert(0, str(TESTS))

import sawe
import sawe_dev
import sawe_orca
from sawe_orca.github import GitHub
from sawe_orca.orca import Orca

for _mod in (sawe, sawe_dev, sawe_orca):
    assert "site-packages" in _mod.__file__, _mod.__file__
for _svc in (Orca, GitHub):
    _svc.__init__.__defaults__ = ("/nonexistent", *_svc.__init__.__defaults__[1:])

from acp_fixtures import *  # noqa: F401, F403, E402
from acp_fixtures import BASE, H1, H2, PR, REPO, considers, finding, proposal, responds_to, supersedes  # noqa: F401, E402
import test_dispatch_contracts_and_pilot as T  # noqa: E402
from test_dispatch_contracts_and_pilot import AGENT, DROP, SELECTOR, TARGET, TASK, architect, argv, material  # noqa: F401, E402
from test_managed import MODEL  # noqa: F401, E402
from test_review_receipt import written  # noqa: F401, E402
from sawe.authorization import parameters_digest  # noqa: F401, E402
from sawe_orca import publishing  # noqa: F401, E402
from sawe_orca.dispatch_pilot import pilot_runtime  # noqa: E402
from sawe_orca.opencode import OpenCode  # noqa: E402
from sawe_orca.pi import Pi  # noqa: E402


class Cap:
    def __init__(self):
        self.b = sys.stdout = io.StringIO()

    def readouterr(self):
        v = self.b.getvalue()
        self.b.seek(0)
        self.b.truncate()
        return type("R", (), {"out": v, "err": ""})()


class World(T.Yard):
    def __getstate__(self):
        return {k: v for k, v in self.__dict__.items() if k != "capsys" and type(v).__name__ != "function"}

    def __setstate__(self, s):
        self.__dict__.update(s)
        self.capsys = Cap()
        self.reshape = lambda r: r
        self.validate = lambda report: True
        self.before_post = self.after_post = lambda: None

    def save(self):
        (self.path / "world.pkl").write_bytes(pickle.dumps(self))

    @classmethod
    def load(cls, path):
        d = pickle.loads((Path(path) / "world.pkl").read_bytes())
        d.path = Path(path)
        d.grant = d.path / "host/authorization.json"
        d.host.pi = d.path / "pi"
        return d

    def step(self, *extra):
        from sawe_orca.dispatch_pilot import guided_main
        rt = pilot_runtime(REPO, **self.transports(), validator=self.validate, runtimes={})
        code = guided_main(
            [TARGET, "--task", TASK, "--worktree", SELECTOR, "--agent", AGENT, "--model", MODEL, *extra],
            config_dir=self.path,
            state_dir=self.path / "state",
            authorization=self.grant,
            profile="p",
            repository=REPO,
            runtime=rt,
        )
        return code, json.loads(self.capsys.readouterr().out)

    def live(self, *extra):
        _, p = self.step(*extra)
        assert p["status"] == "proposed", p
        return self.step("--confirm", p["proposal_sha256"], "--live", *extra)

    def cli(self, *args):
        """(code, body) through the standard CLI, without requiring exit 0."""
        from sawe.cli import main
        from sawe_orca.runtime import OrcaRuntime
        self.host.save_pi()
        rt = OrcaRuntime(
            **self.transports(),
            validator=self.validate,
            runtimes={"opencode": OpenCode(runner=self.host.opencode), "pi": Pi(self.host.pi)},
        )
        err, sys.stderr = sys.stderr, io.StringIO()
        try:
            code = main(["--config-dir", str(self.path), "--state-dir", str(self.path / "state"), *args], runtimes=[rt])
        except SystemExit as e:
            code = f"exit {e.code}"
        finally:
            said, sys.stderr = sys.stderr.getvalue(), err
        out = self.capsys.readouterr().out
        try:
            out = json.loads(out)
        except ValueError:
            pass
        return code, out or said[-300:]

    def older(self):
        for i in (*self.pull.comments, *self.pull.reviews):
            k = "createdAt" if "createdAt" in i else "submittedAt"
            i[k] = (datetime.fromisoformat(i[k].replace("Z", "+00:00")) - timedelta(seconds=60)).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )

    def sha(self):
        return hashlib.sha256((self.path / "state/journal.db").read_bytes()).hexdigest()


def new(path, planning="dev.review-cycle@2"):
    path = Path(path)
    path.mkdir(parents=True)
    d = architect(World(path, Cap()))
    if planning:
        d.with_config(planning=planning)
    d.grant.write_text("{}")
    d.journal
    return d


def dump(path):
    with sqlite3.connect(f"file:{path}?mode=ro", uri=True) as db:
        return list(db.iterdump())
