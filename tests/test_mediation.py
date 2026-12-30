"""The mediation apart from the entry of ``sawe-role`` (SEP-0005, C3a part 1, lot 1): what judges, and how many times it asks.

What it decides is in ``test_role.py``, which did not change when it was taken out of ``sawe.role``."""
from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from sawe import mediation, role
from sawe.engine import Decision
from sawe.journal import StaleError
from sawe.machine import ADMITTED, REFUSED, UNKNOWN
from sawe.mediation import ACTIONS, SENSITIVE, Gate, Prepared, Seen
from sawe_orca.runtime import OrcaRuntime

ROOT = Path(__file__).resolve().parents[1]
TRACK = "operation track"


# 7.1: how many times the policy is asked, and what was asked for is run

class Counted:
    """A policy, a machine and a record, each counted. ``what``: what each run raises, or None if it ends."""

    def __init__(self, *what, machine=ADMITTED, allows=True):
        self.asked, self.ran, self.read, self._what, self._machine, self._allows = 0, 0, 0, iter(what), machine, allows

    def evaluate(self, action, facts):
        self.asked += 1
        return Decision(self._allows, () if self._allows else ("NO",))

    def observe(self):
        self.read += 1
        return Seen("submitted", self.read, {})

    def decide(self, state, event, facts):
        return SimpleNamespace(kind=self._machine, machine="m", digest="d", transition="t", unmet=(), missing=())

    def act(self, seen):
        assert seen.revision == self.read  # always the last that was judged
        self.ran += 1
        if (raised := next(self._what)) is not None:
            raise raised
        return "done"

    def ask(self, action=TRACK, allowed=(TRACK,)):
        return Gate("r", allowed, self).ask(action, "t", self.act, machine=self, observe=self.observe)


STALE, FIRST = StaleError("x"), Prepared()
TIMES = {  # what each run does: the answer, whether something was prepared, and the times of the policy and of the record
    "the usual": ((None,), "done", None, 1, 1),
    "it changed once": ((STALE, None), "done", None, 2, 2),
    "it changed twice": ((STALE, STALE), "CHANGED_MEANWHILE", None, 2, 2),
    "a record came first": ((FIRST, None), "done", None, 2, 2),
    "two records came first": ((FIRST, FIRST), "CHANGED_MEANWHILE", True, 2, 2),
    "a record came first and it changed": ((FIRST, STALE, None), "done", None, 3, 3),
    "a record came first and it changed twice": ((FIRST, STALE, STALE), "CHANGED_MEANWHILE", True, 3, 3),
    "it changed before and after a record": ((STALE, FIRST, STALE), "CHANGED_MEANWHILE", True, 3, 3)}


@pytest.mark.parametrize("what, said, prepared, asked, ran", TIMES.values(), ids=TIMES)
def test_the_policy_is_asked_again_only_of_what_was_read_again(what, said, prepared, asked, ran):
    host = Counted(*what)
    answer = host.ask()
    assert (answer["status"] if answer["status"] == "done" else answer["reasons"][0]) == said
    assert (answer.get("prepared"), host.asked, host.ran, host.read) == (prepared, asked, ran, asked)


@pytest.mark.parametrize("given, action, allowed, said, asked", [
    ({}, "no such", (TRACK,), "UNKNOWN_ACTION", 0), ({}, "dispatch", ("dispatch",), "HUMAN_ONLY", 0), ({}, TRACK, (), "NOT_OF_ROLE", 0),
    ({"machine": REFUSED}, TRACK, (TRACK,), "NOT_ADMITTED", 0), ({"machine": UNKNOWN}, TRACK, (TRACK,), "STATE_UNKNOWN", 0),
    ({"allows": False}, TRACK, (TRACK,), "NO", 1)])
def test_a_refusal_runs_nothing(given, action, allowed, said, asked):
    host = Counted(**given)
    assert host.ask(action, allowed)["reasons"] == [said] and (host.asked, host.ran) == (asked, 0)


def test_a_refusal_after_a_record_that_came_first_says_so():
    host = Counted(FIRST)
    host.evaluate = lambda *_: Decision(host.ran == 0, () if host.ran == 0 else ("NO",))
    assert host.ask() == {"status": "refused", "reasons": ["NO"], "prepared": True} and host.ran == 1


# C3A-18: nothing but its own command needs the entry

def test_the_mediation_and_the_domains_work_without_the_entry():
    code = ("import sys; sys.modules['sawe.role'] = sys.modules['sawe_orca.role_cli'] = None; sys.path.insert(0, 'examples/documents'); "
            "import sawe.mediation, sawe_orca.cli, sawe_orca.runtime, sawe_orca.dispatch_pilot, documents_demo; "
            "from sawe.mediation import declared; print(sorted(declared({'operations': {'roles': {'a': {'actions': ['status']}}}})))")
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True)
    assert (done.returncode, done.stdout) == (0, "['a']\n"), done.stderr


def test_the_mediation_knows_no_entry_and_no_host():
    text = (ROOT / "src/sawe/mediation.py").read_text(encoding="utf-8").lower()
    assert not [w for w in ("sawe_dev", "sawe_orca", "opencode", "orca", "argparse", "sawe-role") if w in text]


def imported(text, package):
    """Every module that a text imports, wherever it does, by its whole name; and what it takes from each."""
    found = set()
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.Import):
            found |= {one.name for one in node.names}
        elif isinstance(node, ast.ImportFrom):
            source = ".".join(filter(None, (package if node.level else None, node.module)))
            found |= {source, *(f"{source}.{one.name}" for one in node.names)}
    return found


@pytest.mark.parametrize("text", ["import sawe.role", "import sawe.role as r", "from sawe.role import main", "from sawe import cli, role", "from . import role",
                                  "from .role import main", "def f():\n    from .role import main"])
def test_every_way_to_import_the_entry_is_seen(text):
    assert "sawe.role" in imported(text, "sawe")


def test_only_its_own_command_imports_the_entry():
    files = [(package, file) for package in ("sawe", "sawe_dev", "sawe_orca") for file in (ROOT / "src" / package).rglob("*.py")]
    found = {file.name for package, file in files if imported(file.read_text(encoding="utf-8"), package) & {"sawe.role", "sawe_orca.role_cli"}}
    assert found == {"role_cli.py"}


def test_what_was_taken_from_the_entry_is_still_there_and_is_the_same():
    for name in ("ACTIONS", "ANOTHER", "DECISION", "EXPECTED", "FORBIDDEN", "LIMITS", "LOCAL", "NOT_OFFERED", "POLICY", "QUERY", "SENSITIVE",
                 "Asked", "Gate", "Mediated", "Prepared", "Seen", "declared", "offered", "refused"):
        assert getattr(role, name) is getattr(mediation, name), name


# C3A-17: what the entry of 1.2.0 takes, written here and not read from the code. It gains nothing more (D-C3A-4)

LIMITS = ["--goal", "--max-depth", "--max-states"]
FROZEN = {
    "status": ("query", []), "doctor": ("query", []), "model verify": ("query", []),
    "domain list": ("query", []), "domain show": ("query", []), "profile list": ("query", []), "profile show": ("query", []),
    "check": ("query", ["--capability"]), "context": ("query", ["--compact"]),
    "plan": ("query", [*LIMITS, "--pddl", "--ir", "--bindings"]), "step": ("query", LIMITS),
    "operation show": ("query", []), "reconcile --dry-run": ("query", []),
    "next": ("local", ["--compact"]), "operation register": ("local", ["--dispatch", "--purpose"]),
    "operation track": ("local", []), "operation associate": ("local", []), "reconcile": ("local", []),
    "dispatch": ("sensitive", []), "operation close": ("sensitive", []), "operation recover": ("sensitive", [])}
OF_SOFTWARE = {"operation register": ["--finding", "--head", "--base"], "operation associate": ["--pr"], "context": ["--dispatch"],
               "check": ["--issue", "--task", "--worktree", "--agent", "--model"]}


PROFILE, OPERATION = {"check", "context", "plan", "step", "next", "operation register", "operation track", "operation associate"}, {
    "operation show", "reconcile --dry-run", "operation track", "operation associate", "reconcile"}  # it takes one; it is about one
PERSON = {"dispatch": "sawe dispatch TARGET --profile NAME --live", "operation close": "sawe operation close OPERATION --profile NAME --reason TEXT",
          "operation recover": "sawe operation recover OPERATION --profile NAME"}


def test_the_entry_takes_what_it_took():
    assert {name: (asked.kind, list(asked.options)) for name, asked in ACTIONS.items()} == FROZEN
    assert {name for name, asked in ACTIONS.items() if asked.profile} == PROFILE
    assert {name for name, asked in ACTIONS.items() if asked.operation} == OPERATION
    assert {name: asked.person for name, asked in ACTIONS.items() if asked.person is not None} == PERSON
    assert not [name for name, asked in ACTIONS.items() if asked.of]
    assert mediation.FORBIDDEN == ("--live", "--confirm", "--authorization", "--config", "--config-dir", "--state-dir")
    assert mediation.NOT_OFFERED == ("demo",)
    assert {name: list(options) for name, options in OrcaRuntime.role_options.items()} == OF_SOFTWARE


@pytest.mark.parametrize("name", ["workflow.status@1", "workflow.track@1", "reflect.list@1", "status@1"])
def test_the_entry_takes_no_new_name(name, tmp_path, capsys):
    code = role.main(["--role", "r", "--profile", "p", name, "{}"], runtimes=[OrcaRuntime(orca=object(), github=object())],
                     config_dir=tmp_path, state_dir=tmp_path)
    assert (code, json.loads(capsys.readouterr().out)["reasons"]) == (2, ["UNKNOWN_ACTION"]) and not list(tmp_path.iterdir())


def test_every_sensitive_action_is_for_a_person():
    assert all(ACTIONS[name].person for name in ACTIONS if ACTIONS[name].kind == SENSITIVE)
