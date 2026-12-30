"""The CTK serves three queries of SAWE as the commands of today answer them (SEP-0005, slice C1, 7). Nothing in ``src`` uses it."""
from __future__ import annotations

import ast
import importlib.util
import io
import json
import re
import shutil
import tomllib
from importlib.metadata import version
from pathlib import Path

import pytest
from ctk import Service
from ctk.cli import main as command
from ctk.sdk import Client

import ctk_queries
from sawe.cli import load_profile
from sawe.cli import main as legacy
from sawe.engine import Action, Decision, Engine
from sawe.journal import Journal

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("documents_demo", ROOT / "examples/documents/documents_demo.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)


class Mediation:
    """False: it shows that the CTK obeys the port, and not that a policy of SAWE is right."""

    def __init__(self, against=()):
        self.against = against

    def visible(self, context, descriptor):
        return True

    def decide(self, context, descriptor, value):
        return self.against


class Both:
    """One folder, seen by the command of today and by the capability."""

    def __init__(self, path, capsys, planning=True, mediation=Mediation()):
        self.path, self.capsys = path / "d", capsys
        shutil.copytree(ROOT / "examples/documents", self.path)
        file = self.path / "profiles/documents.json"
        profile = json.loads(file.read_text())
        if planning:
            profile["config"]["planning"] = "documents.planning@1"
        file.write_text(json.dumps(profile))
        self.told = []
        host = ctk_queries.Host(self.path, self.path / "state", "documents")
        self.service = Service([ctk_queries.queries([demo.DocumentsHost()])], mediation=mediation, context=lambda: host,
                               diagnose=lambda *all: self.told.append(all))

    def old(self, *args):
        code = legacy(["--config-dir", str(self.path), "--state-dir", str(self.path / "state"), *args],
                      runtimes=[demo.DocumentsHost()], extensions=[demo.DocumentCommands()])
        return code, json.loads(self.capsys.readouterr().out)

    def new(self, name, **value):
        """By the client and by the command line, which answer the same."""
        answer, out = Client(self.service).invoke(name, value), io.StringIO()
        code = command(self.service, [name, json.dumps(value)], stdin=io.StringIO(), stdout=out)
        assert json.loads(out.getvalue()) == answer
        assert code == {"ok": 0, "denied": 2}.get(answer["status"], 1)
        return answer


@pytest.fixture
def both(tmp_path, capsys):
    return Both(tmp_path, capsys)


def test_the_ctk_is_exactly_one_version_and_only_for_development():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    assert not [d for d in project["dependencies"] if "ctk" in d]
    pinned, = [d for d in project["optional-dependencies"]["dev"] if "ctk" in d]
    found = re.fullmatch(r"a11ydevs-ctk @ https://github\.com/A11yDevs/ctk/releases/download/v(.+)/a11ydevs_ctk-\1-py3-none-any\.whl#sha256=[0-9a-f]{64}", pinned)
    assert found and version("a11ydevs-ctk") == found[1]


def _imports_ctk(text):
    names = [name for node in ast.walk(ast.parse(text)) for name in (
        [one.name for one in node.names] if isinstance(node, ast.Import) else [node.module or ""] if isinstance(node, ast.ImportFrom) and not node.level else [])]
    return any(name.partition(".")[0] == "ctk" for name in names)


def test_nothing_that_runs_imports_the_ctk():
    assert all(map(_imports_ctk, ("import os, ctk", "import ctk.cli as c", "def f():\n    from ctk.sdk import Client")))
    assert not any(map(_imports_ctk, ("import ctk_queries", "from .ctk import a", "'import ctk'")))
    files = [*(ROOT / "src").rglob("*.py"), *(ROOT / "examples").rglob("*.py")]
    assert files and not [f for f in files if _imports_ctk(f.read_text(encoding="utf-8"))]


def test_the_domains_are_the_same(both):
    assert (0, both.new("domain.list@1")["result"]) == both.old("domain", "list")


# (options of the command, input of the capability, status of today, its code, status of the capability): written by hand
@pytest.mark.parametrize("options, value, was, code, status", [
    (("report",), {"target": "report"}, "abstain", 0, "unknown"),
    (("absent",), {"target": "absent"}, "abstain", 0, "unknown"),
    (("report", "--max-depth", "1"), {"target": "report", "max_depth": 1}, "search_limit", 0, "unknown"),
    (("report", "--goal", "nope"), {"target": "report", "goal": "nope"}, "invalid_model", 0, "error"),
    (("report", "--goal", "validated"), {"target": "report", "goal": "validated"}, "plan_found", 0, "ok"),
    (("report", "--max-depth", "0"), {"target": "report", "max_depth": 0}, "error", 1, "error"),
    (("../report",), {"target": "../report"}, "error", 1, "error")])
def test_a_plan_keeps_its_meaning(both, options, value, was, code, status):
    ended, old = both.old("plan", "--profile", "documents", *options)
    new = both.new("workflow.plan@1", **value)
    assert (old["status"], ended, new["status"]) == (was, code, status)
    if status == "ok":
        assert new["result"] == old
    elif code:  # the depth is of the type of the input; the target is refused by the domain
        assert new["error"]["code"] == ("INVALID_INPUT" if "max_depth" in value else "IMPLEMENTATION_FAILED")
    else:
        assert (new["details"], new["detailsType"]) == (old, "sawe.no-plan@1")
        assert new["error"] == {"code": "INVALID_MODEL"} if status == "error" else [r["code"] for r in new["reasons"]] == [r["code"] for r in old["reasons"]]
    assert not (both.path / "state").exists()


def test_a_goal_that_is_met_is_a_result(both):
    demo.extract(both.path / "library/report", "a")
    demo.validate(both.path / "library/report", "b")
    _, old = both.old("plan", "--profile", "documents", "report", "--goal", "validated")
    new = both.new("workflow.plan@1", target="report", goal="validated")
    assert old["status"] == "goal_satisfied" and (new["status"], new["result"]) == ("ok", old)


def test_every_status_of_a_plan_has_the_outcome_of_the_inventory():
    surface = json.loads((ROOT / "tests/fixtures/public_surface/surface-1.json").read_text())["commands"]
    assert set(surface["plan"]["answers"][0]["fields"]["status"]["values"]) == set(ctk_queries.PLANS)
    assert set(surface["operation show"]["answers"][0]["fields"]["state"]["values"]) == set(ctk_queries.STATES)
    page = (ROOT / "docs/specs/sep-0005/inventario.md").read_text(encoding="utf-8")
    for status, outcome in ctk_queries.PLANS.items():
        assert f"| `plan` | `{status}` | 0 | `{outcome}` |" in page


def test_a_profile_without_planning_is_an_error_in_both(tmp_path, capsys):
    both = Both(tmp_path, capsys, planning=False)
    assert both.old("plan", "--profile", "documents", "report")[0] == 1
    assert both.new("workflow.plan@1", target="report")["error"] == {"code": "PLANNING_NOT_ENABLED"}


def test_an_operation_is_shown_as_it_is_recorded(both):
    class Yes:
        def evaluate(self, action, facts):
            return Decision(True, ())
    journal = Journal(both.path / "state/journal.db")
    capability = demo.DocumentsHost().capability("local", "extract_structure", {"adapter": "local"}, parameters={}, authorization={},
                                                 profile=load_profile(both.path / "profiles/documents.json"), journal=journal)
    Engine(Yes(), {"extract_structure": capability}).run(Action("extract_structure", "report", {}), execute=True)
    name = journal.pending()[0]["operation_id"]
    code, old = both.old("operation", "show", name)
    assert (code, old["state"]) == (0, "submitted") and old["dispatch_id"] and old["events"]
    for asked in (name, old["dispatch_id"]):
        new = both.new("workflow.operation@1", operation=asked)
        assert (new["status"], new["result"]) == ("ok", old)  # the state of the operation is not the one of the reading


def test_an_operation_that_was_only_reserved_has_nulls(both):
    row, _ = Journal(both.path / "state/journal.db").reserve(operation_key="k", capability="extract_structure", target="report",
                                                                  unit=("documents-demo", "report"))
    code, old = both.old("operation", "show", row["operation_id"])
    new = both.new("workflow.operation@1", operation=row["operation_id"])
    assert (code, old["state"], old["dispatch_id"], old["profile"]) == (0, "intended", None, None)
    assert (new["status"], new["result"]) == ("ok", old)


def test_a_journal_that_cannot_be_read_is_closed_and_is_an_error(both, monkeypatch):
    (both.path / "state").mkdir()
    (both.path / "state/journal.db").write_bytes(b"not a journal")
    closed, close = [], ctk_queries.JournalReading.close
    monkeypatch.setattr(ctk_queries.JournalReading, "close", lambda self: (closed.append(1), close(self)))
    assert both.new("workflow.operation@1", operation="a")["error"]["code"] == "IMPLEMENTATION_FAILED"
    assert len(closed) == 2  # by the client and by the command line


def test_an_operation_that_is_not_there_is_an_error_and_a_query_creates_no_journal(both):
    code, old = both.old("operation", "show", "nope")
    assert (code, old["status"]) == (1, "error")
    shutil.rmtree(both.path / "state")  # the command of today creates it
    assert both.new("workflow.operation@1", operation="nope")["error"] == {"code": "UNKNOWN_OPERATION"}
    assert not (both.path / "state").exists()


def test_without_a_yes_nothing_of_sawe_is_read(tmp_path, capsys):
    both = Both(tmp_path, capsys, mediation=Mediation(({"code": "NOT_YOURS"},)))
    shutil.rmtree(both.path)
    for name, value in (("domain.list@1", {}), ("workflow.operation@1", {"operation": "a"}), ("workflow.plan@1", {"target": "report"})):
        assert both.new(name, **value) == {"protocol": 1, "capability": name, "status": "denied", "reasons": [{"code": "NOT_YOURS"}]}
    alone = Service([ctk_queries.queries([demo.DocumentsHost()])])  # no host at all
    assert alone.invoke("domain.list@1", {})["error"]["code"] == "UNKNOWN_CAPABILITY"
    assert not both.told
