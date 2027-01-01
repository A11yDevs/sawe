"""write_named.py OUT : the journals of 1.4.0, which records only by name and for a consumer, in the two domains.

It runs with the wheel of 1.4.0 and over the tests of its own tree, with what they simulate of Orca, GitHub and the tools of documents."""
import collections
import io
import os
import shutil
import sys
import tempfile
from pathlib import Path

_x = tempfile.mkdtemp()
os.environ.update(XDG_STATE_HOME=_x + "/s", XDG_CONFIG_HOME=_x + "/c")
sys.path.insert(0, os.environ["SAWE_COMPAT_TESTS"])

import sawe  # noqa: E402
import sawe_dev  # noqa: E402
import sawe_orca  # noqa: E402
from sawe_orca.github import GitHub  # noqa: E402
from sawe_orca.opencode import OpenCode  # noqa: E402
from sawe_orca.orca import Orca  # noqa: E402

for _mod in (sawe, sawe_dev, sawe_orca):
    assert "site-packages" in _mod.__file__, _mod.__file__
for _svc in (Orca, GitHub, OpenCode):
    _svc.__init__.__defaults__ = ("/nonexistent", *_svc.__init__.__defaults__[1:])

import test_superseded as T  # noqa: E402

out = Path(sys.argv[1])


class Cap:
    """What ``capsys`` is to those tests."""

    def __init__(self):
        sys.stdout, sys.stderr = io.StringIO(), io.StringIO()

    def readouterr(self):
        said = collections.namedtuple("Said", "out err")(sys.stdout.getvalue(), sys.stderr.getvalue())
        self.__init__()
        return said


class ByName:
    """Registers and follows by name, through the mediation, as a consumer does."""

    def named(self, name, **value):
        code, told = self.call(name, value)
        assert code == 0 and told["status"] == "ok", told
        return told["result"]

    def snap(self, name):
        shutil.copytree(self.path / "state", out / name / "state")


class Documents(ByName, T.Documents):
    def record(self, execution):
        return self.named("workflow.register@1", target="report", dispatch=execution, purpose=self.kind)["operation_id"]

    def track(self, operation):
        return self.named("workflow.track@1", operation=operation)


class Software(ByName, T.Software):
    def register(self, dispatch, purpose, *_, target=T.TARGET):
        return self.named("workflow.register@1", target=target, dispatch=dispatch, purpose=purpose)

    def track(self, operation):
        return self.named("workflow.track@1", operation=operation)


for kind in (Documents, Software):
    domain = kind.__name__.lower()

    def place(name):
        (out / f"_{domain}-{name}").mkdir()
        return kind(out / f"_{domain}-{name}", Cap())
    at = place("a")
    at.fails(track=False)
    at.snap(f"{domain}-submitted")
    at = place("b")
    at.fails()
    at.snap(f"{domain}-worker_completed")
    at.proves()
    at.snap(f"{domain}-superseded")

at = place("c")  # the worker that pushed again after its report, as in the real case of 1.4.0
T.again(at)
at.snap("software-pushed-again")
