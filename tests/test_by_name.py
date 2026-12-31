"""The same work by a command and by its name, and what is written for whoever asks by name (SEP-0005, C3a part 1, 8; SEP-0006, CG-12)."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import pytest
from ctk.schema import problem

from sawe import capabilities, context
from sawe.consumers import CAPABILITIES, declared
from sawe.profile import load_profile
from sawe_orca.runtime import OrcaRuntime
from test_capabilities import Desk
from test_capabilities_software import Asked
from test_consumers import EVERY, codes
from test_documents import needs_opa
from test_managed import ISSUE, PR, REPO, TARGET

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def one_moment(monkeypatch):
    """``Desk.ask`` compares two answers, which may be of two seconds."""
    monkeypatch.setattr(context, "moment", lambda at: "now")


@pytest.fixture
def desk(tmp_path, capsys):
    return Desk(tmp_path, capsys)


@needs_opa
def test_c3a_20_the_entry_refuses_what_is_not_of_the_grammar_or_of_the_profile(desk):
    operation = desk.submitted()
    before = desk.recorded
    for field in ("mode", "consumer", "profile", "authorization"):
        assert codes(desk.ask("workflow.status@1", {field: "x"})) == ["INVALID_INPUT"]
    assert desk.ask("workflow.track@1", {"operation": operation}, execute=False)["status"] == "refused"
    for name in ("workflow.dispatch@1", "workflow.close@1"):
        assert codes(desk.ask(name)) == ["UNKNOWN_CAPABILITY"]
    desk.declares({"coordinator": ["workflow.status@1"]})
    for name, value in (("reflect.describe@1", {}), ("reflect.validate@1", {"input": {}})):
        assert (codes(desk.ask(name, {**value, "capability": "workflow.next@1"})) == codes(desk.ask(name, {**value, "capability": "no.such@1"}))
                == ["UNKNOWN_CAPABILITY"])

    def checked(name):
        made = {"compositionVersion": 1, "inputType": "workflow.next.input@1", "outputType": "workflow.next.output@1", "output": "a",
                "steps": [{"id": "a", "capability": name, "from": "$input"}], "limits": {"maxCalls": 1, "timeoutMs": 1000}}
        return json.dumps(desk.ask("compose.check@1", {"composition": made})).replace(name, "NAME")
    assert checked("workflow.next@1") == checked("no.such@1") and desk.recorded == before


# --- the same work, by a command and by its name -------------------------------------------------------------------------------------

SAID = {"detail", "error", "notes", "unread", "why", "why_withheld"}  # what somebody else wrote does not go out by name (7.5)


def plain(value):
    """An answer without the words of others, and without what is new each time: the ids of operations and the times."""
    if isinstance(value, dict):
        return {plain(k): plain(v) for k, v in value.items() if k not in SAID and not re.search(r"(_at|^at|revision|asked|read_at|as_of|observed_at|elapsed)$", k)}
    if isinstance(value, list):
        return [plain(v) for v in value]
    if isinstance(value, str):
        return re.sub(r"\d{4}-\d\d-\d\dT[\d:.]+(Z|\+00:00)", "TIME", re.sub(r"\b(op|at)_[0-9a-f]{32}", r"\1_ID", value))
    return value


def unnamed(result):
    """Without what only a name tells."""
    return result if "events" not in result else {**result, "events": [
        {k: v for k, v in e.items() if k != "by"} for e in result["events"] if e["kind"] != "requested"]}


def kept(path):
    """The journal, without the same, and without what only a name records: for which consumer it was."""
    with sqlite3.connect(path / "state/journal.db") as db:
        db.row_factory = sqlite3.Row
        found = {table: [dict(r) for r in db.execute(f"select * from {table} order by rowid")] for table in ("operations", "events", "units", "unit_references")}
    for rows in found.values():
        for row in rows:
            row.update({k: json.loads(v) for k, v in row.items() if isinstance(v, str) and v[:1] in "{["})
    found["events"] = [{k: v for k, v in row.items() if k != "id"} for row in found["events"] if row["kind"] != "requested"]
    return plain(found)


@needs_opa
def test_c3a_20_in_software_a_name_does_what_its_command_did(tmp_path, capsys):
    issue = f"{REPO}#{ISSUE}"
    desks = []
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        desks.append(Asked(tmp_path / name, capsys))
    one, two = desks
    one.declares({"coordinator": EVERY})  # a work remembers the profile that it was seen with
    dispatch, = {d.host.dispatch(1, "developer") for d in desks}
    second, = {d.host.dispatch(2, "reviewer") for d in desks}
    P = ("--profile", "p")

    def same(words, name, value, told=lambda old: old):
        old = one.run(*words)
        code, new = two.named(name, value)
        assert (code, new["status"]) == (0, "ok"), (name, new)
        assert plain(unnamed(new["result"])) == plain(told(old)), name
        assert kept(one.path) == kept(two.path), name
        return old, new["result"]
    first = same(("operation", "register", issue, *P, "--dispatch", dispatch, "--purpose", "implementation"),
                 "workflow.register@1", {"target": issue, "dispatch": dispatch, "purpose": "implementation"})
    same(("operation", "register", TARGET, *P, "--dispatch", second, "--purpose", "technical_review"),
         "workflow.register@1", {"target": TARGET, "dispatch": second, "purpose": "technical_review"})
    same(("operation", "associate", dispatch, *P, "--pr", str(PR)), "workflow.associate@1", {"operation": dispatch, "pr": PR})
    for d in desks:
        d.host.finish(dispatch)
    same(("operation", "track", dispatch, *P), "workflow.track@1", {"operation": dispatch})
    same(("next", TARGET, *P, "--compact"), "workflow.next@1", {"target": TARGET, "compact": True})
    same(("next", TARGET, *P), "workflow.next@1", {"target": TARGET})
    same(("context", TARGET, *P), "workflow.context@1", {"target": TARGET})
    same(("operation", "show", dispatch), "workflow.operation@1", {"operation": dispatch})
    with sqlite3.connect(one.path / "state/journal.db") as a, sqlite3.connect(two.path / "state/journal.db") as b:
        keys = [db.execute("select operation_key from operations order by rowid").fetchall() for db in (a, b)]
    assert keys[0] == keys[1] and len(keys[0]) == 2 and first[0]["operation_id"] != first[1]["operation_id"]
    # The differences that are accepted: one operation, and not every one.
    for d in desks:
        d.host.finish(second)
    same(("reconcile", "--dry-run"), "workflow.reconcile.preview@1", {"operation": second},
         lambda old: {**old, "observations": [o for o in old["observations"] if o["dispatch"] == second]} if "dispatch" in old["observations"][0] else
         {**old, "observations": old["observations"][-1:]})


@needs_opa
def test_c3a_20_in_documents_a_name_does_what_its_command_did(tmp_path, capsys):
    one, two = (Desk(tmp_path / name, capsys) for name in ("a", "b"))
    ids = one.submitted(), two.submitted()
    P = ("--profile", "documents")
    for words, name, value in ((("next", "report", *P), "workflow.next@1", {"target": "report"}),
                               (("operation", "track", ids[0], *P), "workflow.track@1", {"operation": ids[1]}),
                               (("plan", "report", *P, "--ir"), "workflow.plan@1", {"target": "report", "ir": True}),
                               (("context", "report", *P), "workflow.context@1", {"target": "report"}),
                               (("operation", "show", ids[0]), "workflow.operation@1", {"operation": ids[1]})):
        old, new = one.run(*words), two.ask(name, value)
        said = unnamed(new["result"] if new["status"] == "ok" else new["details"])
        executions = [json.dumps(plain(x)) for x in (old, said)]
        assert re.sub(r"[0-9a-f]{64}", "DIGEST", executions[0]) == re.sub(r"[0-9a-f]{64}", "DIGEST", executions[1]), name


def test_c3a_20_a_query_by_name_makes_no_journal(desk):
    for name, value in (("workflow.status@1", {}), ("workflow.context@1", {"target": "report"}), ("workflow.plan@1", {"target": "report"})):
        desk.ask(name, value)
    assert not (desk.path / "state").exists()


# --- what is written for whoever asks ------------------------------------------------------------------------------------------------

def test_what_the_skill_says_to_write_is_of_its_type_and_of_a_consumer():
    """Each command by name of ``integration/SKILL.md``: it says for which consumer, asks to execute what records, and its JSON is valid."""
    text = (ROOT / "integration/SKILL.md").read_text(encoding="utf-8").replace('"pr":N', '"pr":1')
    found = re.findall(r"sawe ([^`\n]*?)([a-z]+\.[a-z.]+@1) '(\{[^']*\})'", text)
    assert len(found) >= 10
    for before, name, value in found:
        assert ("--mode execute" in before) == (name in CAPABILITIES and CAPABILITIES[name].kind == "local"), name
        assert name not in capabilities.CARDS or name == capabilities.NEUTRAL or "--profile" in before and "--consumer" in before, name
        if name in capabilities.CARDS:
            card, added = capabilities.CARDS[name], OrcaRuntime.inputs.get(name, {}) if capabilities.CARDS[name].extended else {}
            schema = {**card.takes, "properties": {**card.takes["properties"], **added.get("properties", {})}}
            assert problem(json.loads(value), schema) is None, name


def test_c3a_22_each_document_tells_mediation_from_isolation():
    for name in ("docs/architecture/current.md", "docs/architecture/public-surface.md", "README.md", "integration/SKILL.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert re.search(r"mediação, e não isolamento|Não é isolamento|mediation and not isolation|not a sandbox", text), name


QUERIES = {name for name, of in CAPABILITIES.items() if of.kind == "query"}


PLANNER = {"workflow.context@1", "workflow.plan@1", "workflow.plan.check@1"}
PANEL = {"workflow.context@1", "workflow.status@1", "workflow.operation@1", "host.doctor@1"}


def test_cg_12_the_skill_and_the_readme_teach_a_consumer_and_that_it_proves_nothing():
    said = {"README.md": "does not prove who asks", "integration/SKILL.md": "It does not prove who you are"}
    for name, words in said.items():
        text = (ROOT / name).read_text(encoding="utf-8")
        [profile] = [json.loads(block) for block in re.findall(r"```json\n(.*?)```", text, re.S) if "consumers" in block]
        found = declared(profile)
        assert "--consumer" in text and words in text, name
        assert set(found) == {"coordinator", "planner", "panel"} and not found["coordinator"] <= QUERIES, name
        assert (found["panel"], found["planner"]) == (PANEL | {"workflow.plan@1"}, PLANNER) and PANEL | PLANNER <= QUERIES, name
    for file in (*(ROOT / "integration/profiles").glob("*.json"), ROOT / "examples/documents/profiles/documents.json"):
        found, plans = declared(load_profile(file).config), "integration" in file.parts
        assert set(found) == {"coordinator", "panel"} | ({"planner"} if plans else set()) and not found["coordinator"] <= QUERIES, file.name
        assert found["panel"] == PANEL | ({"workflow.plan@1"} if plans else set()), file.name  # without the diagnosis it could not say which tool is missing (D-PN-5)
