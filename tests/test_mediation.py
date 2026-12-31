"""The mediation of what is asked by name (SEP-0005, C3a part 1, lot 1; SEP-0006, D-CG-5 and 8): what judges, and how many times it asks.

What it decides is in ``test_consumers.py``."""
from __future__ import annotations

import argparse
import importlib
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

from sawe import cli, consumers, mediation
from sawe.composition import Composition
from sawe.engine import Decision
from sawe.journal import StaleError
from sawe.machine import ADMITTED, REFUSED, UNKNOWN
from sawe.mediation import Gate, Prepared, Seen
from sawe_orca.runtime import OrcaRuntime

ROOT = Path(__file__).resolve().parents[1]
TRACK = "workflow.track@1"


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
    ({}, "no such", (TRACK,), "UNKNOWN_CAPABILITY", 0), ({}, "workflow.dispatch@1", ("workflow.dispatch@1",), "UNKNOWN_CAPABILITY", 0),
    ({}, TRACK, (), "UNKNOWN_CAPABILITY", 0),
    ({"machine": REFUSED}, TRACK, (TRACK,), "NOT_ADMITTED", 0), ({"machine": UNKNOWN}, TRACK, (TRACK,), "STATE_UNKNOWN", 0),
    ({"allows": False}, TRACK, (TRACK,), "NO", 1)])
def test_a_refusal_runs_nothing(given, action, allowed, said, asked):
    host = Counted(**given)
    assert host.ask(action, allowed)["reasons"] == [said] and (host.asked, host.ran) == (asked, 0)


def test_a_refusal_after_a_record_that_came_first_says_so():
    host = Counted(FIRST)
    host.evaluate = lambda *_: Decision(host.ran == 0, () if host.ran == 0 else ("NO",))
    assert host.ask() == {"status": "refused", "reasons": ["NO"], "prepared": True} and host.ran == 1


# D-CG-8: the entry of a role is gone, and nobody asks a session who it is

def test_the_mediation_knows_no_entry_and_no_host():
    for name in ("mediation", "consumers"):
        text = (ROOT / f"src/sawe/{name}.py").read_text(encoding="utf-8").lower()
        assert not [w for w in ("sawe_dev", "sawe_orca", "opencode", "orca", "argparse", "sawe-role") if w in text]


def test_cg_11_nothing_reads_a_session_to_know_who_asks():
    found = {file.relative_to(ROOT).as_posix(): file.read_text(encoding="utf-8") for file in (ROOT / "src").rglob("*.py")}
    assert not [name for name in found if name.endswith(("/role.py", "/role_cli.py", "/caller.py"))]
    for word in ("OPENCODE_SESSION", "sawe-role", "role_cli", "NOT_THIS_COMMAND", "SEVERAL_ROLES", "corroborated", "ANOTHER_AGENT"):
        assert not [name for name, text in found.items() if word in text], word
    scripts = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["scripts"]
    assert scripts == {"sawe": "sawe_orca.cli:main"}


def test_the_host_of_the_package_works_without_a_session_and_says_the_same_with_one():
    code = "import sys; from sawe_orca.cli import main; sys.exit(main(['--consumer', 'c', 'host.whoami@1', '{}']))"
    told = [subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL, env={**os.environ, **more}).stdout
            for more in ({}, {"OPENCODE_SESSION_ID": "ses_1"})]
    assert told[0] == told[1] and json.loads(told[0])["result"] == {
        "recognized": False, "why": "NO_PROFILE", "consumer": None, "profile": None, "assurance": "unknown"}


@pytest.mark.parametrize("name", ["sawe.role", "sawe_orca.role_cli", "sawe_orca.caller"])
def test_the_modules_of_the_entry_are_not_there(name):
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module(name)


# The commands that take a name, as they were in 1.3.0

def test_each_capability_that_is_offered_is_of_a_command_that_is_there():
    """D-CE-7: those that are not, kept by name to be refused, are of commands that went."""
    parser = cli._parser(Composition([OrcaRuntime()], [], cli.COMMANDS), None)
    [commands] = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    for name, of in consumers.CAPABILITIES.items():
        first, _, second = of.command.partition(" --")[0].partition(" ")
        found = commands.choices.get(first)
        if second:
            [inner] = [a for a in found._actions if isinstance(a, argparse._SubParsersAction)]
            found = inner.choices.get(second)
        assert (found is None) is (of.kind == consumers.SENSITIVE), name
    assert not [name for name in vars(mediation) if "role" in name.lower()]
