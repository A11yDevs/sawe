"""What the agents asked for, as a person sees it with ``worker permissions log`` (SEP-0004, E3B-08 and E3B-09). No agent runs here."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing

import pytest

from sawe_orca import permissions
from sawe_orca.dispatch_pilot import permissions_main
from test_consumers_software import Table_
from test_dispatch_contracts_and_pilot import REPO
from test_documents import needs_opa

SET = {"schema": permissions.SCHEMA, "other": "ask", "groups": ["inspect"]}


class Counter_(Table_):
    """A desk with an operation of its profile, one of each other profile or domain, and what agents asked in each."""

    def __init__(self, path, capsys):
        super().__init__(path, capsys)
        self.mine = self.register(self.host.dispatch(1, "developer"))["operation_id"]
        with closing(sqlite3.connect(self.path / "state/journal.db")) as db, db:
            names = [r[1] for r in db.execute("pragma table_info(operations)")]
            mine = dict(zip(names, db.execute("select * from operations").fetchone()))
            given = json.loads(mine["expectation"])
            given["permissions"] = {"ref": {"name": "code"}, "set": SET, "profile": "developer"}  # rules of OpenCode
            db.execute("update operations set expectation=?", (json.dumps(given),))
            for name, change in (("op_profile", {"profile": "q"}), ("op_domain", {"domain": "z"})):
                row = {**mine, "expectation": json.dumps(given), "operation_id": name, "operation_key": name, "dispatch_id": f"ctx_{name}", **change}
                db.execute(f"insert into operations ({','.join(names)}) values ({','.join('?' * len(names))})", [row[n] for n in names])
        (self.path / "state" / permissions.LOG).write_text("".join(json.dumps({"operation": o, "answer": a}) + "\n" for o, a in (
            (self.mine, "deny"), (self.mine, "auto_approve"), ("op_profile", "deny"), ("op_profile", "auto_approve"), ("op_domain", "deny"), ("gone", "deny"))))
        self.read = []

    def composed(self, *given):
        host = super().composed(*given)
        read = self.read

        class Reader:
            def session(self, directory, dispatch, started):
                read.append(dispatch)
        host.runtimes = {**host.runtimes, "opencode": Reader()}
        return host

    def expected(self, **change):
        """The record of mine as an old one: a value of None takes it out."""
        with closing(sqlite3.connect(self.path / "state/journal.db")) as db, db:
            told = json.loads(db.execute("select expectation from operations where operation_id=?", (self.mine,)).fetchone()[0])
            for name, value in change.items():
                at = told["execution"] if name == "worktree" else told
                at.pop(name) if value is None else at.update({name: value})
            db.execute("update operations set expectation=? where operation_id=?", (json.dumps(told), self.mine))


@pytest.fixture
def counter(tmp_path, capsys):
    return Counter_(tmp_path, capsys)


@needs_opa
def test_e3b_08_a_person_still_sees_them_all(counter):
    code = permissions_main(["log"], config_dir=counter.path, state_dir=counter.path / "state", profile="p", repository=REPO, runtime=counter.composed())
    out = json.loads(counter.capsys.readouterr().out)
    assert code == 0 and out.keys() == {"requests", "unread"} and len(out["requests"]) == 6 and len(out["unread"]) == 3 == len(counter.read)


@needs_opa
@pytest.mark.parametrize("change", [{"worktree": None}, {"worktree": 3}, {"started_at": None}, {"started_at": "1"}, {"started_at": True}])
def test_e3b_09_an_old_record_is_told_and_stops_nothing(counter, change):
    counter.expected(**change)
    permissions_main(["log"], config_dir=counter.path, state_dir=counter.path / "state", profile="p", repository=REPO, runtime=counter.composed())
    out = json.loads(counter.capsys.readouterr().out)
    [told] = [u for u in out["unread"] if u["operation"] == counter.mine]
    assert "record" in told["why"] and len(counter.read) == 2 and {u["operation"] for u in out["unread"]} == {counter.mine, "op_profile", "op_domain"}  # and the rest is read
