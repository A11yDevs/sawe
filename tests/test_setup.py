"""``sawe-setup``: the configuration of a new installation, and the one of before 1.4.0 written for this version (E2-e, IN-01 to IN-08).

The profiles of before are the two that 1.3.0 had in ``integration/profiles``, with what its schema allowed put back in the ones of now.
Orca and GitHub are simulated, and the folders of XDG are temporary.
"""
from __future__ import annotations

import copy
import json
import os
import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from sawe import capabilities, requests
from sawe.composition import Composition
from sawe.journal import Journal, JournalError
from sawe.layout import ConfigLayout
from sawe.work_unit import ResourceRef
from orca_fixtures import needs_opa
from sawe_orca import setup
from sawe_orca.runtime import OrcaRuntime

ROOT = Path(__file__).parents[1]
FIXTURE = ROOT / "tests/fixtures/domains/software-development"
NOW = {name: json.loads((ROOT / f"integration/profiles/{name}.json").read_text(encoding="utf-8"))
       for name in ("acessilia-observe", "acessilia-toolbox-observe")}
OWN = {"acp_validator": "/opt/validate.py", "integration_branches": ["develop"]}


class Runtime(OrcaRuntime):
    def doctor(self, layout):
        return [{"check": "gh-auth", "ok": True}, {"check": "orca", "ok": False, "detail": "no"}]

    def doctor_profile(self, layout, name):  # the validator of these profiles is not here
        return []


def before(name):
    """A profile as 1.3.0 had it."""
    old = copy.deepcopy(NOW[name])
    old["domain"] = "acessilia-orca"
    old["config"].update(OWN)
    operations = old["config"]["operations"]
    del operations["consumers"]
    operations["contracts"] = ["dev.technical-review@1"]
    operations["permission_sets"] = {"x": {"schema": "sawe.permissions@1"}}
    for role in operations["roles"].values():
        role["requires"] = [{"action": "skill", "resource": "x"}]
    operations["roles"]["reviewer"]["actions"] = ["next"]
    operations["purposes"]["technical_review"]["permissions"] = "x"
    operations["compliance"]["*"].update(authorization=["satisfied"], permissions=["satisfied"])
    return old


@pytest.fixture
def home(tmp_path, monkeypatch, capsys):
    class Home:
        root, journal = tmp_path / "config/sawe", tmp_path / "state/sawe/journal.db"

        def old(self):
            domain = self.root / "domains/acessilia-orca"
            (domain / "policies").mkdir(parents=True)
            (domain / "domain.json").write_text(json.dumps({
                "schema_version": 1, "name": "acessilia-orca", "policy": {"file": "policies/guard.rego", "query": "data.x"},
                "capabilities": {"dispatch_developer": {"adapter": "orca"}, "abandon_operation": {"adapter": "orca"}}}))
            (domain / "policies/guard.rego").write_text("package x\n")
            (self.root / "profiles").mkdir()
            for name in NOW:
                self.write(name, before(name))

        def write(self, name, data):
            (self.root / f"profiles/{name}.json").write_text(json.dumps(data), encoding="utf-8")

        def read(self, name):
            return json.loads((self.root / f"profiles/{name}.json").read_text(encoding="utf-8"))

        def run(self, *words):
            code = setup.main(list(words), composition=Composition([Runtime()]))
            return code, "".join(capsys.readouterr())

        def wrong(self):
            checks = requests.installation(Composition([Runtime()]), ConfigLayout(), self.journal)
            return [c for c in checks if not c["ok"] and c["check"] != "opa"]

        def files(self):
            return {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}

        def pends(self, key="k", target="a/b#1", uncertain=False):
            self.journal.parent.mkdir(parents=True, exist_ok=True)
            journal = Journal(self.journal)
            made = journal.reserve(operation_key=key, capability="dispatch_reviewer", target=target, profile="p")[0]["operation_id"]
            if uncertain:
                journal.record_failure(made, journal.begin_attempt(made), "no answer")
            return journal.get(made)

    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr("sys.stdin", open(os.devnull))
    monkeypatch.setattr(shutil, "which", lambda name: f"/bin/{name}")
    return Home()


def test_in_01_a_new_installation_is_ready_after_one_answer(home):
    code, said = home.run("--repository", "Some/Project", "--yes")
    assert (code, home.wrong()) == (0, [])
    made = home.read("project")
    assert (made["name"], made["domain"], made["config"]["repository"]) == ("project", "software-development", "Some/Project")
    assert set(made["config"]["operations"]["consumers"]["panel"]["capabilities"]) == {
        "workflow.context@1", "workflow.status@1", "workflow.operation@1", "host.doctor@1"}
    assert "Perfis: project" in said and not home.journal.exists()


def test_in_02_what_is_shipped_is_what_the_suite_qualifies():
    for name in ("domain.json", "policies/consumer.rego"):
        assert (setup.DEFINITION / name).read_bytes() == (FIXTURE / name).read_bytes()
    shipped, now = json.loads(setup.NEW.read_text())["config"], copy.deepcopy(NOW["acessilia-toolbox-observe"]["config"])
    del now["variants"], now["repository"], shipped["repository"]
    assert shipped == now


def test_in_03_the_configuration_of_before_becomes_the_one_of_now_and_keeps_the_rest(home):
    home.old()
    was = home.files()
    code, said = home.run("--yes")
    assert (code, home.wrong()) == (0, [])
    for name, now in NOW.items():
        assert home.read(name) == {**now, "config": {**now["config"], **OWN}}
    assert not (home.root / "domains/acessilia-orca").exists()
    kept, = home.root.parent.glob("sawe.antes-*")
    assert {p.relative_to(kept): p.read_bytes() for p in kept.rglob("*") if p.is_file()} == {
        p.relative_to("config/sawe"): text for p, text in was.items()}
    assert str(kept) in said


def test_in_04_a_second_time_there_is_nothing_to_change(home):
    home.old()
    home.run("--yes")
    was = home.files()
    code, said = home.run("--yes")
    assert code == 0 and "nada a mudar" in said and home.files() == was


@pytest.mark.parametrize("words, code", [((), 1), (("--dry-run",), 0)])
def test_in_05_without_a_yes_nothing_is_written(home, words, code):
    home.old()
    was = home.files()
    found, said = home.run(*words)
    assert found == code and home.files() == was
    assert "operations.contracts" in said and "consumers" in said


def test_in_05_a_person_who_says_no_changes_nothing(home, monkeypatch):
    home.old()
    was = home.files()
    monkeypatch.setattr("sys.stdin", type("Tty", (), {"isatty": lambda self: True})())
    monkeypatch.setattr("builtins.input", lambda text: "n")
    assert home.run()[0] == 1 and home.files() == was
    monkeypatch.setattr("builtins.input", lambda text: "s")
    assert home.run()[0] == 0 and home.wrong() == []


def test_in_06_what_is_pending_is_solved_first_and_the_journal_is_not_written(home):
    home.old()
    pending = home.pends()["operation_id"]
    was = home.files()
    code, said = home.run("--yes")
    after = {p: text for p, text in home.files().items() if not p.name.startswith("journal.db-")}
    assert code == 1 and pending in said and after == {p: t for p, t in was.items() if not p.name.startswith("journal.db-")}


def test_in_11_only_naming_each_one_leaves_it_open_and_nothing_of_it_changes(home, monkeypatch):
    home.old()
    kept = [home.pends(key, f"a/b#{key}", uncertain=True) for key in "12"]
    ids = [k["operation_id"] for k in kept]
    was = home.read("acessilia-observe")
    assert home.run("--yes", "--keep-pending", ids[0])[0] == 1
    assert home.run("--dry-run")[0] == 0 and home.read("acessilia-observe") == was
    monkeypatch.setattr("sys.stdin", type("Terminal", (), {"isatty": lambda self: True})())
    monkeypatch.setattr("builtins.input", lambda text: "sim")
    assert home.run("--yes")[0] == 1 and home.read("acessilia-observe") == was
    monkeypatch.setattr("builtins.input", lambda text: "MANTER")
    assert home.run("--yes")[0] == 0 and home.wrong() == []
    assert Journal(home.journal).pending() == kept
    with pytest.raises(JournalError, match="unresolved uncertainty for a/b#1"):
        home.pends("again")
    home.pends("independent", "a/b#3")


def test_in_11_the_ids_of_all_are_enough_without_a_terminal(home):
    home.old()
    kept = home.pends(uncertain=True)
    assert home.run("--yes", "--keep-pending", kept["operation_id"])[0] == 0 and Journal(home.journal).pending() == [kept]


@pytest.mark.parametrize("what", [{}, {"uncertain": True, "target": "somewhere"}])
def test_in_11_what_may_still_run_or_is_of_unknown_work_is_never_left_open(home, what):
    home.old()
    kept = home.pends(**what)["operation_id"]
    was = home.read("acessilia-observe")
    code, said = home.run("--yes", "--keep-pending", kept)
    assert code == 1 and kept in said and home.read("acessilia-observe") == was


def test_in_06_what_is_pending_in_this_version_stops_nothing(home):
    home.run("--repository", "a/b", "--yes")
    home.pends()
    assert home.run("--repository", "a/c", "--yes")[0] == 0


def test_in_06_a_journal_that_cannot_be_read_is_not_one_with_nothing_pending(home):
    home.old()
    home.journal.parent.mkdir(parents=True)
    home.journal.write_text("not a journal")
    was = home.files()
    assert home.run("--yes")[0] == 1 and home.files() == was


@pytest.mark.parametrize("spoil", [
    lambda p: p["config"].update(approved=True), lambda p: p["config"]["operations"].update(consumers={"c": {}}),
    lambda p: p["config"]["operations"]["compliance"].update(nowhere={}), lambda p: p.update(domain="none"), lambda p: p.update(more=1)])
def test_in_07_one_that_would_still_be_refused_stops_all_of_it_and_is_named(home, spoil):
    home.old()
    wrong = before("acessilia-observe")
    spoil(wrong)
    home.write("acessilia-observe", wrong)
    was = home.files()
    code, said = home.run("--yes")
    assert code == 1 and "perfil acessilia-observe" in said and home.files() == was


def test_in_08_what_the_person_has_is_left_as_it_is(home):
    home.run("--repository", "a/b", "--yes")
    policy = home.root / "domains/software-development/policies/consumer.rego"
    policy.write_text(policy.read_text() + "# mine\n")
    shutil.copytree(ROOT / "examples/documents/domains/documents-demo", home.root / "domains/documents-demo")
    home.write("documents", {"schema_version": 1, "name": "documents", "domain": "documents-demo", "config": {}})
    was = home.files()
    assert home.run("--repository", "A/B", "--yes")[0] == 0 and home.files() == was
    policy.unlink()
    assert home.run("--yes")[0] == 0 and policy.read_bytes() == (FIXTURE / "policies/consumer.rego").read_bytes()


def test_in_08_a_profile_that_is_a_link_stays_one(home, tmp_path):
    home.old()
    path, real = home.root / "profiles/acessilia-observe.json", tmp_path / "mine.json"
    path.rename(real)
    path.symlink_to(real)
    assert home.run("--yes")[0] == 0
    assert path.is_symlink() and json.loads(real.read_text())["domain"] == "software-development"


@pytest.mark.parametrize("given", ["x", "a/b/c", "../x", "a/ b", "/b", ""])
def test_a_repository_has_a_form(home, given):
    assert home.run("--repository", given, "--yes")[0] == 1 and home.files() == {}


@needs_opa
def test_in_10_the_doctor_tells_a_validator_that_does_not_run_and_only_to_its_profile(home, tmp_path, capsys):
    class Quiet(OrcaRuntime):
        def __init__(self):
            super().__init__(orca=type("Orca", (), {"status": lambda s: {}, "inventory": lambda s: type("I", (), {"summary": lambda s: {
                "complete": True, "total": 0}})()})(), github=type("GitHub", (), {"auth_status": lambda s: ""})())
    scripts = {"runs": "raise SystemExit(0)", "refuses": "print('not valid'); raise SystemExit(1)", "misses": "raise SystemExit('Dependency missing: jsonschema')"}
    home.run("--repository", "a/none", "--yes")
    for name, text in scripts.items():
        (tmp_path / f"{name}.py").write_text(text)
        profile = home.read("none")
        profile["name"], profile["config"]["acp_validator"] = name, str(tmp_path / f"{name}.py")
        home.write(name, profile)
    told = {c["check"]: c for name in ConfigLayout().list_profiles() for c in Quiet().doctor_profile(ConfigLayout(), name)}
    assert {name: told[f"profile:{name}:acp-validator"]["ok"] for name in scripts} == {"runs": True, "refuses": True, "misses": False}
    assert "jsonschema" in told["profile:misses:acp-validator"]["detail"] and "profile:none:acp-validator" not in told
    for name in (*scripts, "none"):
        capabilities.main(["--profile", name, "--consumer", "panel", "host.doctor@1", "{}"], runtimes=[Quiet()])
        answer = json.loads(capsys.readouterr().out)
        assert answer["status"] == ("blocked" if name == "misses" else "ok"), answer
        assert [n for n in scripts if f"profile:{n}:" in json.dumps(answer)] == ([name] if name in scripts else [])


@needs_opa
def test_in_10_another_profile_neither_breaks_nor_runs_anything_in_the_answer(home, tmp_path, capsys):
    ran = tmp_path / "ran"
    (tmp_path / "other.py").write_text(f"open({str(ran)!r}, 'w')")
    home.run("--repository", "a/mine", "--yes")
    other = home.read("mine")
    for name, config in {"runs": {"acp_validator": str(tmp_path / "other.py")}, "number": {"acp_validator": 3},
                         "list": {"acp_validator": "x", "acp_validator_python": ["y"]}}.items():
        home.write(name, {**other, "name": name, "config": {**other["config"], **config}})
    (home.root / "profiles/bytes.json").write_bytes(b"\xff\xfe")

    class Quiet(OrcaRuntime):
        def doctor(self, layout):
            return []
    capabilities.main(["--profile", "mine", "--consumer", "panel", "host.doctor@1", "{}"], runtimes=[Quiet()])
    assert json.loads(capsys.readouterr().out)["status"] == "ok" and not ran.exists()
    found = {name: Quiet().doctor_profile(ConfigLayout(), name) for name in ConfigLayout().list_profiles()}
    assert found["mine"] == found["bytes"] == [] and found["runs"][0]["ok"] and ran.exists()
    assert not found["number"][0]["ok"] and not found["list"][0]["ok"]


@pytest.mark.parametrize("change", [lambda c: c.update(operations=[1]), lambda c: c.update(approved=True),
                                    lambda c: c["operations"].update(consumers=3)])
def test_in_07_a_profile_with_nothing_to_convert_is_tried_too(home, change):
    home.old()
    wrong = copy.deepcopy(NOW["acessilia-observe"])
    wrong["name"] = "wrong"
    change(wrong["config"])
    home.write("wrong", wrong)
    shutil.copytree(FIXTURE, home.root / "domains/software-development")
    was = home.files()
    code, said = home.run("--yes")
    assert code == 1 and "perfil wrong" in said and home.files() == was


def test_in_07_an_old_domain_that_no_profile_names_leaves_and_another_that_is_refused_stops_all(home):
    home.old()
    shutil.copytree(home.root / "domains/acessilia-orca", home.root / "domains/forgotten")
    (home.root / "domains/broken").mkdir()
    (home.root / "domains/broken/domain.json").write_text("{}")
    was = home.files()
    code, said = home.run("--yes")
    assert code == 1 and "domínio broken" in said and home.files() == was
    shutil.rmtree(home.root / "domains/broken")
    assert home.run("--yes")[0] == 0 and home.wrong() == []
    assert ConfigLayout().list_domains() == ["software-development"]


def test_in_03_a_folder_behind_a_link_and_a_domain_by_its_path_are_converted(home, tmp_path, monkeypatch):
    home.old()
    for name in NOW:
        home.write(name, {**home.read(name), "domain": "../domains/acessilia-orca"})
    (tmp_path / "linked").symlink_to(tmp_path / "config")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "linked"))
    assert home.run("--yes")[0] == 0 and home.wrong() == [] and ConfigLayout().list_domains() == ["software-development"]


@pytest.mark.parametrize("wrong", [[1], {"config": [1]}, {"config": None}])
def test_in_07_a_profile_that_is_no_profile_is_told_when_another_is_asked_for(home, wrong):
    home.old()
    home.write("wrong", wrong)
    code, said = home.run("--repository", "a/b", "--yes")
    assert code == 1 and "perfil wrong: não consegui ler" in said


def test_in_11_nobody_is_asked_about_a_conversion_that_cannot_be_done(home, monkeypatch):
    home.old()
    home.pends(uncertain=True)
    home.write("acessilia-observe", {**before("acessilia-observe"), "more": 1})
    monkeypatch.setattr("sys.stdin", type("Terminal", (), {"isatty": lambda self: True})())
    monkeypatch.setattr("builtins.input", lambda text: pytest.fail("it asked"))
    code, said = home.run()
    assert code == 1 and "perfil acessilia-observe" in said


@pytest.mark.parametrize("known, code", [(None, 1), ("one", 0)])
def test_in_11_one_that_may_reach_any_worktree_is_never_left_open(home, known, code):
    home.old()
    home.journal.parent.mkdir(parents=True)
    journal = Journal(home.journal)
    made = journal.reserve(operation_key="k", capability="dispatch_developer", target="a/b#1", profile="p",
                           resource=ResourceRef("orca", "worktree", "one"))[0]["operation_id"]
    journal.record_failure(made, journal.begin_attempt(made), "no answer")
    if known is None:  # as ``adopt`` records one that Orca did not tell
        with closing(sqlite3.connect(home.journal)) as connection, connection:
            connection.execute("update operations set resource=?", (ResourceRef("orca", "worktree", None).key,))
    assert home.run("--yes", "--keep-pending", made)[0] == code
