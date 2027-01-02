"""``sawe-setup``: the configuration of a new installation, and the one of before 1.4.0 written for this version (E2-e, IN-01 to IN-08);
and planning for who already has SAWE (P3-b of 1.5.0, IE-01 to IE-18).

The profiles of before are the two that 1.3.0 had in ``integration/profiles``, with what its schema allowed put back in the ones of now.
Orca and GitHub are simulated, and the folders of XDG are temporary.
"""
from __future__ import annotations

import copy
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
from contextlib import closing
from pathlib import Path

import pytest

from acp_fixtures import PR, REPO
from sawe import capabilities, requests
from sawe.composition import Composition
from sawe.consumers import CAPABILITIES, QUERY
from sawe.journal import Journal, JournalError
from sawe.layout import ConfigLayout
from sawe.work_unit import ResourceRef
from orca_fixtures import needs_opa
from test_planning_basis import reassessment
from sawe_orca import setup
from sawe_orca.github import GitHub
from sawe_orca.orca import Orca
from sawe_orca.runtime import OrcaRuntime

ROOT = Path(__file__).parents[1]
FIXTURE = ROOT / "tests/fixtures/domains/software-development"
NOW = {name: json.loads((ROOT / f"integration/profiles/{name}.json").read_text(encoding="utf-8"))
       for name in ("acessilia-observe", "acessilia-toolbox-observe")}
OLD_POLICY = (ROOT / "tests/fixtures/policies/consumer-1.4.0.rego").read_bytes()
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
    del operations["consumers"], old["config"]["planning"]
    operations["contracts"] = ["dev.technical-review@1"]
    operations["permission_sets"] = {"x": {"schema": "sawe.permissions@1"}}
    for role in operations["roles"].values():
        role["requires"] = [{"action": "skill", "resource": "x"}]
    operations["roles"]["reviewer"]["actions"] = ["next"]
    operations["purposes"]["technical_review"]["permissions"] = "x"
    operations["compliance"]["*"].update(authorization=["satisfied"], permissions=["satisfied"])
    return old


PLANS = ["workflow.plan@1", "workflow.plan.check@1"]
PLANNER = ["workflow.context@1", *PLANS]


def unplanned(profile):
    """The same, as 1.4.0 distributed it: with no catalog, and with nobody who may ask for a plan."""
    old = copy.deepcopy(profile)
    del old["config"]["planning"]
    consumers = old["config"]["operations"]["consumers"]
    del consumers["planner"]
    for one in consumers.values():
        one["capabilities"] = [c for c in one["capabilities"] if c not in PLANS]
    return old


@pytest.fixture
def home(tmp_path, monkeypatch, capsys):
    class Home:
        root, journal = tmp_path / "config/sawe", tmp_path / "state/sawe/journal.db"
        domain, out = root / "domains/software-development", tmp_path / "out"
        policy, pull = domain / "policies/consumer.rego", None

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

        def of_140(self, name="project"):
            """What 1.4.0 left for one repository."""
            shutil.copytree(setup.DEFINITION, self.domain)
            self.policy.write_bytes(OLD_POLICY)
            (self.root / "profiles").mkdir()
            new = json.loads(setup.NEW.read_text(encoding="utf-8"))
            new["name"], new["config"]["repository"] = name, REPO
            self.write(name, unplanned(new))

        def copies(self):
            return sorted(self.root.parent.glob("sawe.antes-*"))

        def kept(self):
            """The configuration, with what each link is."""
            return {p.relative_to(self.root): os.readlink(p) if p.is_symlink() else p.read_bytes() if p.is_file() else None
                    for p in self.root.rglob("*")}

        def asks(self, capability, consumer="planner", profile="project", **value):
            self.pull = self.pull or reassessment()
            runtime = OrcaRuntime(orca=Orca(runner=lambda args: pytest.fail("Orca was asked")), github=GitHub(runner=self.pull.gh), validator=lambda r: True)
            capabilities.main(["--profile", profile, "--consumer", consumer, capability, json.dumps({"target": f"{REPO}#{PR}", **value})],
                              runtimes=[runtime])
            return json.loads(capsys.readouterr().out)

        def plans(self, consumer="planner", profile="project"):
            """Whether it is given a plan, and is told that it holds."""
            plan = self.asks(PLANS[0], consumer, profile)
            if plan["status"] != "ok":
                return plan["status"]
            found = plan["result"]
            told = self.asks(PLANS[1], consumer, profile, based_on=found["base"]["sha256"], steps=[
                {k: s[k] for k in ("action", "capability", "purpose") if k in s} for s in found["steps"]])
            assert found["steps"]
            return (told.get("result") or told["details"])["status"]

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
        "workflow.context@1", "workflow.status@1", "workflow.operation@1", "host.doctor@1", "workflow.plan@1"}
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
        now = unplanned(now)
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


# --- P3-b of 1.5.0: planning reaches who already has SAWE -----------------------------------------------------------------------------

CURRENT = (setup.DEFINITION / "policies/consumer.rego").read_bytes()
POLICIES = {"of 1.4.0": OLD_POLICY, "current": CURRENT, "mine, accepts": CURRENT + b"# mine\n", "mine, refuses": OLD_POLICY + b"# mine\n",
            "broken": b"package sawe.consumer\nthis is not rego\n", "absent": None}


def linked(home, part):
    """That part of the configuration is a link to a folder out of it."""
    path = {"file": home.policy, "policies": home.policy.parent, "domain": home.domain, "domains": home.domain.parent, "root": home.root}[part]
    if path.exists():
        shutil.move(path, home.out)
    path.symlink_to(home.out)


def outside(home):
    return {p.relative_to(home.out): p.read_bytes() for p in home.out.rglob("*") if p.is_file()} if home.out.is_dir() else (
        home.out.read_bytes() if home.out.exists() else None)


def answers(monkeypatch, does):
    monkeypatch.setattr("sys.stdin", type("Terminal", (), {"isatty": lambda self: True})())
    monkeypatch.setattr("builtins.input", does)


def test_ie_08_every_policy_that_was_distributed_is_known_by_its_hash():
    """If this fails, the policy changed: add its SHA-256 to ``policies.json``, with the version it goes out in, and take none out."""
    assert hashlib.sha256(CURRENT).hexdigest() in setup.DISTRIBUTED
    assert setup.DISTRIBUTED["7f8979c90707c51fa8c0666453cfc371bc6c2e948a48845458b4025e291484da"] == "1.4.0"  # of the wheel that was published
    assert hashlib.sha256(OLD_POLICY).hexdigest() in setup.DISTRIBUTED


@needs_opa
@pytest.mark.parametrize("policy, plain, planning", [
    ("of 1.4.0", "current", "on"), ("current", "same", "on"), ("mine, accepts", "same", "on"),
    ("mine, refuses", "same", "stops"), ("broken", "same", "stops"), ("absent", "current", "on")])
def test_ie_01_each_policy_with_and_without_the_option(home, policy, plain, planning):
    """The first table of section 3, of a policy that is not behind a link."""
    home.of_140()
    given = POLICIES[policy]
    home.policy.unlink() if given is None else home.policy.write_bytes(given)
    profile, was = home.read("project"), home.kept()
    if planning == "stops":
        code, said = home.run("--planning", "--yes")
        assert code == 1 and home.kept() == was and not home.copies() and str(home.policy) in said
        wanted = ["workflow.plan.check@1 de planner, coordinator (UNSUPPORTED_CAPABILITY)", 'em queries: "workflow.plan.check@1",']
        assert all(w in said for w in (wanted if policy == "mine, refuses" else ["opa check"]))
    code, said = home.run("--yes")
    assert code == 0 and home.read("project") == profile  # nobody asked for more
    assert home.policy.read_bytes() == (CURRENT if plain == "current" else given)
    assert [line for line in said.splitlines() if "sawe-setup --planning" in line] == [
        "Sem planejamento: project. Para ligá-lo, rode sawe-setup --planning"]
    if planning == "on":
        home.policy.unlink() if given is None else home.policy.write_bytes(given)
        assert home.run("--planning", "--yes")[0] == 0
        assert home.policy.read_bytes() == (CURRENT if plain == "current" else given)
        assert home.plans() == home.plans("coordinator") == "valid"


@needs_opa
@pytest.mark.parametrize("policy", ["of 1.4.0", "current", "mine, accepts", "mine, refuses", "broken"])
@pytest.mark.parametrize("part", ["file", "policies", "domain", "domains", "inside"])
def test_ie_01_ie_04_ie_11_a_policy_behind_a_link_is_never_written(home, part, policy):
    """The rows of a link: one that ``sawe`` reads is asked, and one that is out of its domain is never read, whatever it has."""
    home.of_140()
    home.policy.write_bytes(POLICIES[policy])
    if part == "inside":
        home.policy.rename(home.domain / "mine.rego")
        home.policy.symlink_to(home.domain / "mine.rego")
    else:
        linked(home, part)
    was, out, real = home.kept(), outside(home), str(home.policy.resolve())
    code, said = home.run("--yes")
    apart = part in ("file", "policies")
    assert code == 0 and (home.kept(), outside(home)) == (was, out) and not home.copies()
    assert ("não a troquei" in said) == (policy == "of 1.4.0") and ("recusa todos os consumidores" in said) == apart
    assert (real in said) == (apart or policy == "of 1.4.0")
    accepts = policy in ("current", "mine, accepts") and not apart
    code, said = home.run("--planning", "--yes")
    assert (code == 0) == accepts and outside(home) == out and home.policy.read_bytes() == POLICIES[policy]
    if accepts:
        assert home.plans() == "valid" and {k: v for k, v in home.kept().items() if "profiles" not in k.parts} == {
            k: v for k, v in was.items() if "profiles" not in k.parts}
    else:
        assert home.kept() == was and real in said and ("fora da pasta do domínio" in said) == apart


@needs_opa
@pytest.mark.parametrize("words", [(), ("--planning",)])
@pytest.mark.parametrize("part", ["file", "policies", "domain", "domains"])
def test_ie_11_what_is_missing_is_not_made_through_a_link(home, part, words):
    home.of_140()
    home.policy.unlink()
    if part != "file":
        linked(home, part)
    else:
        home.policy.symlink_to(home.out)
    was, out = home.kept(), outside(home)
    code, said = home.run("--yes", *words)
    assert code == 1 and (home.kept(), outside(home)) == (was, out) and not home.copies()
    assert os.path.realpath(home.policy) in said


@needs_opa
@pytest.mark.parametrize("words", [(), ("--planning",)])
def test_ie_11_a_root_behind_a_link_is_as_any_other(home, words):
    home.of_140()
    linked(home, "root")
    assert home.run("--yes", *words)[0] == 0
    assert home.root.is_symlink() and home.policy.read_bytes() == CURRENT
    assert not words or home.plans() == "valid"


@pytest.mark.parametrize("other", [False, True])
def test_ie_11_nothing_is_deleted_through_a_link(home, other):
    """A domain of before 1.4.0, in a folder ``domains`` that is a link; with ``other``, the one of now is there already."""
    home.old()
    if other:
        shutil.copytree(setup.DEFINITION, home.domain)
    linked(home, "domains")
    was, out = home.kept(), outside(home)
    code, said = home.run("--yes")
    assert code == 1 and (home.kept(), outside(home)) == (was, out) and not home.copies()
    assert str(home.out / "acessilia-orca") in said


def test_ie_11_of_a_domain_of_before_that_is_a_link_only_the_link_leaves(home):
    home.old()
    old = home.root / "domains/acessilia-orca"
    shutil.move(old, home.out)
    old.symlink_to(home.out)
    out = outside(home)
    assert home.run("--yes")[0] == 0 and not old.is_symlink() and outside(home) == out


@needs_opa
def test_ie_01_without_opa_nothing_is_turned_on_and_only_that_stops(home, tmp_path, monkeypatch):
    home.of_140()
    was = home.kept()
    monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    code, said = home.run("--planning", "--yes")
    assert code == 1 and "não consegui rodar o opa" in said and "opa check" not in said and home.kept() == was
    assert home.run("--yes")[0] == 0 and home.policy.read_bytes() == CURRENT


def only_added(old, new):
    """What is in ``old`` is in ``new``, in its order; what was added to lists comes last. Gives what was added to each consumer."""
    before, after = copy.deepcopy(old), copy.deepcopy(new)
    more = {}
    mine, now = (p["config"]["operations"]["consumers"] for p in (before, after))
    for name, one in now.items():
        had = mine.get(name, {"capabilities": []})["capabilities"]
        assert one["capabilities"][:len(had)] == had
        more[name] = one["capabilities"][len(had):]
    assert set(mine) <= set(now)
    before["config"]["operations"]["consumers"] = after["config"]["operations"]["consumers"] = None
    assert after["config"].pop("planning") == before["config"].pop("planning", "dev.review-cycle@2")
    assert before == after
    return {name: added for name, added in more.items() if added}


def another_catalog(p):
    p["config"]["planning"] = "dev.review-cycle@1"


def an_old_planner(p):
    p["config"]["operations"]["consumers"]["planner"] = {"capabilities": ["workflow.plan@1", "workflow.status@1"]}


def nobody_else(p):
    p["config"]["operations"]["consumers"] = {"mine": {"capabilities": ["workflow.context@1"]}}


@needs_opa
@pytest.mark.parametrize("change, added", [
    (lambda p: None, {"planner": PLANNER, "coordinator": PLANS, "panel": PLANS[:1]}),
    (another_catalog, {"planner": PLANNER, "coordinator": PLANS, "panel": PLANS[:1]}),
    (an_old_planner, {"planner": [PLANNER[0], PLANS[1]], "coordinator": PLANS, "panel": PLANS[:1]}),
    (nobody_else, {"planner": PLANNER})])
def test_ie_01_ie_06_ie_07_ie_12_a_profile_only_gets_more_and_it_is_all_of_queries(home, change, added):
    """The second table of section 3."""
    home.of_140()
    was = home.read("project")
    change(was)
    home.write("project", was)
    assert home.run("--yes")[0] == 0 and home.read("project") == was
    code, said = home.run("--planning", "--yes")
    assert code == 0 and only_added(was, home.read("project")) == added
    assert {CAPABILITIES[c].kind for names in added.values() for c in names} == {QUERY}
    assert home.plans() == "valid" and f"volta a cópia: {home.copies()[-1]}" in said
    # A second time there is nothing to change, with the option or without it (IE-03).
    before = home.files()
    for words in ((), ("--planning",)):
        code, said = home.run("--yes", *words)
        assert code == 0 and "nada a mudar" in said and "--planning" not in said and home.files() == before


@needs_opa
def test_ie_01_a_profile_that_the_catalog_does_not_serve_stops_all_and_is_named(home):
    from sawe_dev.lifecycle import default_transitions
    home.of_140()
    config = home.read("project")["config"]
    given = default_transitions(config["report_stages"], config["decision_map"])
    wrong = home.read("project")
    wrong["name"], wrong["config"]["transitions"] = "wrong", [t for t in given if t["name"] != "request_revalidation"]
    home.write("wrong", wrong)
    was = home.kept()
    code, said = home.run("--planning", "--yes")
    assert code == 1 and "perfil wrong" in said and "request_revalidation" in said and "perfil project" not in said and home.kept() == was
    wrong["config"].update(transitions=given, planning="nobody.offers@1")
    home.write("wrong", wrong)
    assert home.run("--planning", "--yes")[0] == 1
    del wrong["config"]["planning"]
    home.write("wrong", wrong)
    assert home.run("--planning", "--yes")[0] == 0 and home.plans(profile="wrong") == "valid"


@needs_opa
def test_ie_01_a_profile_of_another_domain_is_not_touched(home):
    home.of_140()
    shutil.copytree(ROOT / "examples/documents/domains/documents-demo", home.root / "domains/documents-demo")
    home.write("documents", {"schema_version": 1, "name": "documents", "domain": "documents-demo", "config": {}})
    was = home.read("documents")
    code, said = home.run("--planning", "--yes")
    assert code == 0 and home.read("documents") == was and "perfil documents" not in said


@needs_opa
def test_ie_01_one_of_before_140_is_converted_and_turned_on_at_once(home):
    home.old()
    assert home.run("--planning", "--yes")[0] == 0 and home.wrong() == []
    for name, now in NOW.items():
        assert home.read(name) == {**now, "config": {**now["config"], **OWN}}
    assert len(home.copies()) == 1


@needs_opa
def test_ie_02_ie_10_an_installation_of_140_plans_after_one_command_by_what_the_skill_says(home):
    home.of_140()
    assert home.plans() == "error"  # it does not have that consumer
    assert home.run("--planning", "--yes")[0] == 0
    skill = (ROOT / "integration/SKILL.md").read_text(encoding="utf-8")
    wrote = {name: json.loads(value) for name, value in re.findall(
        r"`sawe --profile P --consumer C (workflow\.plan[a-z.]*@1) '(\{[^`]*\})'`", skill)}
    assert list(wrote) == PLANS and {k for v in wrote.values() for k in v} == {"target", "based_on", "steps"}
    plan = home.asks(PLANS[0], **{**wrote[PLANS[0]], "target": f"{REPO}#{PR}"})["result"]
    given = {**wrote[PLANS[1]], "target": f"{REPO}#{PR}", "based_on": plan["base"]["sha256"]}
    assert home.asks(PLANS[1], **given)["details"]["status"] == "inadmissible"  # the example of the skill is not what is due here
    assert home.asks(PLANS[1], **{**given, "steps": [{"action": s["action"]} for s in plan["steps"]]})["result"]["status"] == "valid"


def test_ie_10_the_skill_tells_what_each_answer_asks_for():
    skill = (ROOT / "integration/SKILL.md").read_text(encoding="utf-8")
    section = skill.partition("\n## Plans\n")[2].partition("\n## ")[0]
    for word in ("valid", "stale", "unknown", "inadmissible", "invalid_proposal", "limit", "goal_satisfied", "search_limit", "abstain"):
        assert f"`{word}`" in section, word
    assert "It is no authorization" in section and "</dev/null" in skill


@needs_opa
def test_ie_09_what_is_distributed_plans_and_judges(home):
    home.run("--repository", REPO, "--yes")
    name, = ConfigLayout().list_profiles()
    assert home.plans(profile=name) == home.plans("coordinator", name) == "valid"
    for name, now in NOW.items():
        home.write(name, {**now, "config": {**now["config"], "repository": REPO}})
        assert home.plans(profile=name) == home.plans("coordinator", name) == "valid", name


@needs_opa
@pytest.mark.parametrize("policy, told", [
    ("mine, refuses", ["recusa workflow.plan.check@1 de planner, coordinator (UNSUPPORTED_CAPABILITY)", 'em queries: "workflow.plan.check@1",']),
    ("broken", ["opa check"]), ("mine, accepts", []), ("of 1.4.0", []), ("current", []), ("without opa", ["não consegui rodar o opa"])])
def test_ie_14_a_new_profile_is_made_and_what_the_policy_refuses_is_said_before_the_question(home, tmp_path, monkeypatch, capsys, policy, told):
    home.of_140()
    home.policy.write_bytes(POLICIES.get(policy, CURRENT))
    if policy == "without opa":
        monkeypatch.setenv("PATH", str(tmp_path / "nothing"))
    before, was = [], home.read("project")

    def ask(text):
        before.append(capsys.readouterr().out)
        return "s"
    answers(monkeypatch, ask)
    code, _ = home.run("--repository", "own/b")
    [said] = before
    assert code == 0 and home.read("b")["config"]["planning"] == "dev.review-cycle@2" and home.read("project") == was
    assert said.count("O perfil novo ainda não vai poder planejar") == bool(told) and all(t in said for t in told)
    # Of the ones that were there nothing is asked, nor said.
    assert "ainda não vai poder planejar" not in home.run("--yes")[1]


@needs_opa
def test_ie_14_a_policy_out_of_its_domain_is_told_once(home):
    home.of_140()
    linked(home, "file")
    code, said = home.run("--repository", "own/b", "--yes")
    assert code == 0 and said.count("recusa todos os consumidores") == 1 and "ainda não vai poder planejar" not in said


@needs_opa
@pytest.mark.parametrize("words, code", [((), 1), (("--dry-run",), 0), (("--dry-run", "--yes"), 0)])
def test_ie_05_without_a_yes_nothing_is_written(home, words, code):
    home.of_140()
    was = home.files()
    found, said = home.run("--planning", *words)
    assert found == code and home.files() == was
    assert "trocar a política da 1.4.0" in said and "entra planning (dev.review-cycle@2)" in said and "entra o consumidor planner" in said


@needs_opa
def test_ie_05_a_yes_leaves_no_operation_open(home):
    home.old()
    pending = home.pends(uncertain=True)["operation_id"]
    was = home.kept()
    code, said = home.run("--planning", "--yes")
    assert code == 1 and pending in said and home.kept() == was


def replaced(home, path):
    """In the place of ``path`` there is now a link to the same content."""
    shutil.move(path, home.out)
    path.symlink_to(home.out)


@needs_opa
@pytest.mark.parametrize("policy", [OLD_POLICY, CURRENT])
@pytest.mark.parametrize("change, named", [
    (lambda h: h.policy.write_bytes(b"# mine\n" + CURRENT), "consumer.rego"), (lambda h: h.policy.unlink(), "consumer.rego"),
    (lambda h: replaced(h, h.policy), "consumer.rego"), (lambda h: replaced(h, h.policy.parent), "policies"),
    (lambda h: replaced(h, h.root), "sawe"), (lambda h: h.write("project", {**h.read("project"), "name": "other"}), "project.json"),
    (lambda h: h.write("more", h.read("project")), "more.json")])
def test_ie_13_what_changes_while_it_asks_stops_it(home, monkeypatch, policy, change, named):
    home.of_140()
    home.policy.write_bytes(policy)
    left = []

    def ask(text):
        change(home)
        left.append((home.kept(), outside(home)))
        return "s"
    answers(monkeypatch, ask)
    code, said = home.run("--planning")
    assert code == 1 and (home.kept(), outside(home)) == left[0]
    assert "Rode de novo" in said and named in said and str(home.copies()[0]) in said


@needs_opa
@pytest.mark.parametrize("words", [("--yes",), ()])
def test_ie_13_what_changes_after_it_was_read_stops_it_too_behind_a_link_and_with_yes(home, monkeypatch, words):
    """The change comes between the first reading and the copy, and the policy is in a folder that is a link."""
    home.of_140()
    home.policy.write_bytes(CURRENT)
    linked(home, "domain")
    tried = setup._tried

    def after(*given):
        tried(*given)
        home.policy.write_bytes(OLD_POLICY)
    monkeypatch.setattr(setup, "_tried", after)
    answers(monkeypatch, lambda text: "s")
    was = home.read("project")
    code, said = home.run("--planning", *words)
    assert code == 1 and "consumer.rego" in said and home.read("project") == was


@needs_opa
def test_ie_13_with_no_change_it_goes_on(home, monkeypatch):
    home.of_140()
    answers(monkeypatch, lambda text: "s")
    assert home.run("--planning")[0] == 0 and home.plans() == "valid"


@needs_opa
def test_d_ie_11_a_profile_that_is_a_link_is_written_where_it_is_and_that_is_said_first(home, tmp_path):
    home.of_140()
    path = home.root / "profiles/project.json"
    replaced(home, path)
    assert str(home.out) in home.run("--planning", "--dry-run")[1]
    assert home.run("--planning", "--yes")[0] == 0 and path.is_symlink() and home.plans() == "valid"


# --- What the review of #207 found ---------------------------------------------------------------------------------------------------

def of_its_own(home, tmp_path, how="absolute"):
    """A domain of software that the profile names by its path, out of the configuration or in it."""
    there = home.root / "domains/mine" if how == "inside" else tmp_path / "external"
    shutil.copytree(setup.DEFINITION, there)
    home.write("project", {**home.read("project"), "domain": {
        "absolute": str(there), "relative": "../../../external", "inside": "../domains/mine", "the one": "../domains/software-development"}[how]})
    return there


def left_over(tmp_path):
    return [p for p in tmp_path.rglob(f"{setup.OURS}*")]


@needs_opa
@pytest.mark.parametrize("given", [None, {}])
def test_r207_01_a_profile_of_now_with_no_consumers_is_given_only_the_planner_and_only_when_asked(home, given):
    home.of_140()
    was = home.read("project")
    operations = was["config"]["operations"]
    operations.pop("consumers") if given is None else operations.update(consumers=given)
    home.write("project", was)
    assert home.run("--yes")[0] == 0 and home.read("project") == was
    code, said = home.run("--planning", "--yes")
    now = home.read("project")
    assert code == 0 and now["config"]["operations"].pop("consumers") == {"planner": {"capabilities": PLANNER}}
    assert {CAPABILITIES[c].kind for c in PLANNER} == {QUERY} and now["config"].pop("planning") == "dev.review-cycle@2"
    operations.pop("consumers", None)
    assert now == was and home.plans() == "valid"


@needs_opa
def test_r207_01_a_profile_with_no_operations_is_given_only_the_planner(home):
    home.of_140()
    was = home.read("project")
    del was["config"]["operations"]
    home.write("project", was)
    assert home.run("--yes")[0] == 0 and home.read("project") == was
    assert home.run("--planning", "--yes")[0] == 0
    assert home.read("project")["config"]["operations"] == {"consumers": {"planner": {"capabilities": PLANNER}}}


@needs_opa
@pytest.mark.parametrize("words", [(), ("--yes",)])
@pytest.mark.parametrize("how", ["absolute", "relative"])
@pytest.mark.parametrize("change, named", [
    (lambda d: (d / "policies/consumer.rego").write_bytes(OLD_POLICY), "consumer.rego"),
    (lambda d: (d / "policies/consumer.rego").unlink(), "consumer.rego"),
    (lambda d: (d / "domain.json").write_text((d / "domain.json").read_text() + "\n"), "domain.json"),
    (lambda d: (shutil.move(d, d.with_name("moved")), d.symlink_to(d.with_name("moved"))), "external")])
def test_r207_02_a_domain_out_of_the_configuration_that_changes_stops_it_too(home, tmp_path, monkeypatch, change, named, how, words):
    """While it asks, and, with ``--yes``, between what was tried and what is written."""
    home.of_140()
    home.policy.write_bytes(CURRENT)
    there, tried, was = of_its_own(home, tmp_path, how), setup._tried, home.kept()

    def after(*given):
        tried(*given)
        change(there)

    def ask(text):
        change(there)
        return "s"
    answers(monkeypatch, ask)
    if words:
        monkeypatch.setattr(setup, "_tried", after)
    code, said = home.run("--planning", *words)
    assert code == 1 and "Rode de novo" in said and named in said and home.kept() == was and not left_over(tmp_path)


@needs_opa
@pytest.mark.parametrize("how", ["absolute", "relative", "inside", "the one"])
def test_r207_03_a_domain_by_its_path_is_tried_where_sawe_finds_it(home, tmp_path, monkeypatch, how):
    home.of_140()
    there = of_its_own(home, tmp_path, how)
    asked, judged = [], setup._judged
    monkeypatch.setattr(setup, "_judged", lambda given: asked.extend(given) or judged(given))
    domain = home.read("project")["domain"]
    there = home.domain if how == "the one" else there
    policy = (there / "policies/consumer.rego").read_bytes()
    code, said = home.run("--planning", "--yes")
    assert code == 0, said
    assert home.read("project")["domain"] == domain and home.plans() == "valid"
    assert [str(real) for _, _, real in asked] == [str(there / "policies/consumer.rego")]
    assert (there / "policies/consumer.rego").read_bytes() == (CURRENT if how == "the one" else policy)
    # And what that one refuses is what stops it.
    if how != "the one":
        home.write("project", {**unplanned(home.read("project")), "domain": domain})
        (there / "policies/consumer.rego").write_bytes(POLICIES["mine, refuses"])
        code, said = home.run("--planning", "--yes")
        assert code == 1 and f"política {there / 'policies/consumer.rego'}: recusa" in said


def fails(monkeypatch, home, *which, name="replace", error=OSError("the disk is full")):
    """Those calls fail, counted from 1, of the ones that change what is there: not of the copy where it is tried."""
    real, calls = getattr(os, name), []

    def one(a, b, **more):
        if str(home.root.parent) in str(b) or str(home.out) in str(b):
            calls.append(b)
            if len(calls) in which:
                raise error
        return real(a, b, **more)
    monkeypatch.setattr(os, name, one)
    return calls


@needs_opa
@pytest.mark.parametrize("error", [OSError("the disk is full"), KeyboardInterrupt()])
@pytest.mark.parametrize("link", [False, True])
def test_r207_04_a_write_that_fails_takes_back_the_ones_before_it(home, tmp_path, monkeypatch, link, error):
    home.of_140()
    if link:
        replaced(home, home.root / "profiles/project.json")
    was, out = home.kept(), outside(home)
    calls = fails(monkeypatch, home, 2, error=error)
    code, said = home.run("--planning", "--yes")
    assert len(calls) == 3 and code == 1 and "Configuração escrita" not in said
    assert (home.kept(), outside(home)) == (was, out) and not left_over(tmp_path)
    assert ("the disk is full" if isinstance(error, OSError) else "fui interrompido") in said
    assert "voltou ao que era" in said and str(home.copies()[0]) in said


@pytest.mark.parametrize("link", [False, True])
@pytest.mark.parametrize("nth", [1, 2, 3, 4])
def test_r207_04_a_conversion_that_fails_brings_back_the_domain_that_left(home, tmp_path, monkeypatch, nth, link):
    home.old()
    if link:
        replaced(home, home.root / "domains/acessilia-orca")
    was, out = home.kept(), outside(home)
    fails(monkeypatch, home, nth)
    code, said = home.run("--yes")
    assert code == 1 and "voltou ao que era" in said
    assert (home.kept(), outside(home)) == (was, out) and not left_over(tmp_path)


def test_r207_04_a_first_configuration_that_fails_leaves_nothing(home, monkeypatch):
    fails(monkeypatch, home, 2)
    assert home.run("--repository", "own/b", "--yes")[0] == 1 and not home.root.exists()


@needs_opa
def test_r207_04_what_cannot_be_prepared_changes_nothing(home, tmp_path, monkeypatch):
    """The profile is a link to a folder where nobody may write: that is known before the first change."""
    home.of_140()
    replaced(home, home.root / "profiles/project.json")
    was, out, real = home.kept(), outside(home), setup.tempfile.mkstemp

    def mkstemp(*given, dir=None, **more):
        if dir is not None and Path(dir) == home.out.parent:
            raise PermissionError(13, "Permission denied", str(dir))
        return real(*given, dir=dir, **more)
    monkeypatch.setattr(setup.tempfile, "mkstemp", mkstemp)
    calls = fails(monkeypatch, home)
    code, said = home.run("--planning", "--yes")
    assert code == 1 and "Permission denied" in said and not calls
    assert (home.kept(), outside(home)) == (was, out) and not left_over(tmp_path)


def commands(said):
    """What it says to run, as a person would paste it: the last ones, that have the path of the copy."""
    return "\n".join(line for line in said.rpartition(":\n")[2].splitlines() if line.startswith(("  cp ", "  rm ", "  ln ", "  test ")))


@pytest.mark.parametrize("error", [OSError("the disk is full"), KeyboardInterrupt()])
@pytest.mark.parametrize("link", [False, True])
def test_r207_04_one_that_cannot_be_taken_back_is_said_with_what_to_do(home, monkeypatch, link, error):
    home.old()
    if link:
        replaced(home, home.root / "domains/acessilia-orca")
    was = home.kept()
    with monkeypatch.context() as broken:
        # The domain leaves by the first, and could not come back by the second.
        fails(broken, home, 2, name="rename", error=error)
        fails(broken, home, 2, error=error)
        code, said = home.run("--yes")
    assert code == 1 and "ficou pela metade" in said and str(home.root / "domains/acessilia-orca") in said and str(home.copies()[0]) in said
    assert "nada foi escrito" not in said and "voltou ao que era" not in said and "Configuração escrita" not in said
    assert home.kept() != was and not (home.domain / "domain.json").exists()  # the rest went back
    subprocess.run(["sh", "-e"], input=commands(said), text=True, check=True)
    assert {k: v for k, v in home.kept().items() if not any(part.startswith(setup.OURS) for part in k.parts)} == was
    assert home.run("--yes")[0] == 0 and home.wrong() == []


@needs_opa
@pytest.mark.parametrize("part", ["profile", "root", "old domain", "in the old domain"])
def test_r207_05_what_it_says_to_undo_brings_back_bytes_and_links(home, tmp_path, monkeypatch, part):
    home.out = tmp_path / "o meu 'perfil'"
    if "domain" in part:
        home.old()
        old = home.root / "domains/acessilia-orca"
        replaced(home, old if part == "old domain" else old / "policies")
    else:
        home.of_140()
        replaced(home, home.root if part == "root" else home.root / "profiles/project.json")
    was, out, shown = home.kept(), outside(home), []
    home.pends("done")
    journal = home.journal.read_bytes()
    monkeypatch.setattr(setup, "_pending", lambda journal: [])
    code, said = home.run("--planning", "--dry-run")
    assert "não troque a pasta" in said and "CÓPIA" in said and commands(said.partition("\nNada foi escrito")[0])  # before the question
    code, said = home.run("--planning", "--yes")
    assert code == 0 and "ponha de volta a cópia" not in said and home.kept() != was
    subprocess.run(["sh", "-e"], input=commands(said.partition("\nConferência")[0]), text=True, check=True)
    assert home.kept() == was and outside(home) == out and home.journal.read_bytes() == journal and not left_over(tmp_path)
    assert home.run("--planning", "--yes")[0] == 0 and home.wrong() == []  # and it can be done again


def test_r207_05_a_folder_where_the_person_has_something_else_does_not_leave(home):
    home.old()
    replaced(home, home.root / "domains/acessilia-orca")
    code, said = home.run("--yes")
    (home.domain / "mine.txt").write_text("mine")
    subprocess.run(["sh"], input=commands(said.partition("\nConferência")[0]), text=True, check=False)
    assert code == 0 and (home.domain / "mine.txt").read_text() == "mine" and not home.policy.parent.exists()


@pytest.mark.parametrize("error", [OSError("the disk is full"), KeyboardInterrupt()])
def test_r207_04_what_comes_after_one_that_cannot_be_taken_back_still_goes_back(home, monkeypatch, error):
    home.old()
    was = home.kept()
    with monkeypatch.context() as broken:
        fails(broken, home, 4, 5, error=error)  # the last profile is not written, and the one before it does not go back
        code, said = home.run("--yes")
    first, last = (Path(f"profiles/{name}.json") for name in sorted(NOW))
    now = {k: v for k, v in home.kept().items() if not k.name.startswith(setup.OURS)}
    assert code == 1 and "ficou pela metade" in said and f"não desfiz: {home.root / first}" in said
    assert now.pop(first) != was.pop(first) and now == was and last in now
    subprocess.run(["sh", "-e"], input=commands(said), text=True, check=True)
    assert home.run("--yes")[0] == 0 and home.wrong() == []


def test_r207_04_an_interruption_while_it_puts_things_in_order_is_not_silent(home, monkeypatch):
    home.old()

    def applied(*given):
        raise KeyboardInterrupt
    with monkeypatch.context() as broken:
        broken.setattr(setup, "_tried", lambda *given: None)
        broken.setattr(setup, "_apply", applied)
        code, said = home.run("--yes")
    assert code == 1 and "ficou pela metade" in said and "não sei se tudo voltou" in said and commands(said)


@needs_opa
def test_r207_05_with_no_link_the_copy_is_enough(home):
    home.of_140()
    was = home.kept()
    code, said = home.run("--planning", "--yes")
    copy_, = home.copies()
    assert code == 0 and f"ponha de volta a cópia: {copy_}" in said and "Há links" not in said
    shutil.rmtree(home.root)
    copy_.rename(home.root)
    assert home.kept() == was


@needs_opa
@pytest.mark.parametrize("link", [False, True])
def test_r216_01_after_two_runs_the_first_copy_is_what_there_was_and_the_commands_go_from_the_last(home, link):
    home.of_140()
    if link:
        replaced(home, home.root / "profiles/project.json")
    was, out = home.kept(), outside(home)
    said = [home.run(*words, "--yes")[1] for words in ((), ("--planning",))]
    first, last = (Path(re.search("Cópia do que havia: (.+)", one)[1]) for one in said)
    assert (first / "domains/software-development/policies/consumer.rego").read_bytes() == OLD_POLICY
    assert (last / "domains/software-development/policies/consumer.rego").read_bytes() == CURRENT
    if link:
        for one in reversed(said):
            subprocess.run(["sh", "-e"], input=commands(one.partition("\nConferência")[0]), text=True, check=True)
    else:
        shutil.rmtree(home.root)
        first.rename(home.root)
    assert home.kept() == was and outside(home) == out


@needs_opa
def test_o207_01_what_is_refused_says_the_target_that_was_asked(home):
    home.of_140()
    home.policy.write_bytes(POLICIES["mine, refuses"])
    assert f"perguntada com o alvo {REPO}#1" in home.run("--planning", "--yes")[1]


@needs_opa
def test_o207_02_a_new_profile_that_the_catalog_does_not_serve_is_made_and_that_is_said(home):
    home.of_140()
    descriptor = json.loads((home.domain / "domain.json").read_text())
    descriptor["capabilities"].remove("dispatch_architect")
    (home.domain / "domain.json").write_text(json.dumps(descriptor))
    code, said = home.run("--repository", "own/b", "--yes")
    before, _, _ = said.partition("O que vai mudar")
    assert code == 0 and (home.root / "profiles/b.json").exists()
    assert "ainda não vai poder planejar: perfil b: o catálogo dev.review-cycle@2" in before and "dispatch_architect" in before


@needs_opa
def test_o207_03_a_planning_of_null_is_no_catalog(home):
    home.of_140()
    was = home.read("project")
    was["config"]["planning"] = None
    home.write("project", was)
    assert home.run("--yes")[0] == 0 and home.read("project") == was
    code, said = home.run("--planning", "--yes")
    assert code == 0 and "entra planning (dev.review-cycle@2)" in said and home.plans() == "valid"


def another_folder(home):
    home.policy.unlink()
    home.policy.mkdir()


@needs_opa
@pytest.mark.parametrize("words", [(), ("--yes",)])
@pytest.mark.parametrize("change, named", [
    (lambda h: replaced(h, h.policy), "consumer.rego"), (lambda h: replaced(h, h.policy.parent), "policies"),
    (another_folder, "consumer.rego"), (lambda h: shutil.rmtree(h.root), "sawe"),
    (lambda h: (h.policy.unlink(), h.policy.symlink_to(h.out / "nothing")), "consumer.rego")])
def test_r207_06_nothing_is_made_out_of_the_configuration_before_it_is_compared(home, monkeypatch, change, named, words):
    """What is new beside a file goes where the file really is: behind a link that is made while it asks, that is another folder."""
    home.of_140()
    home.out = home.root.parent.parent / "apart/out"
    home.out.parent.mkdir()
    left, made, tried, real = [], [], setup._tried, setup.tempfile.mkstemp

    def mkstemp(*given, dir=None, **more):
        if dir is not None and home.out.parent in (Path(dir), *Path(dir).parents):
            made.append(dir)
            raise PermissionError(13, "Permission denied", str(dir))
        return real(*given, dir=dir, **more)

    def then(*given):
        change(home)
        left.append((home.kept(), outside(home)))
        return "s"
    monkeypatch.setattr(setup.tempfile, "mkstemp", mkstemp)
    answers(monkeypatch, then)
    if words:
        monkeypatch.setattr(setup, "_tried", lambda *given: (tried(*given), then()))
    code, said = home.run("--planning", *words)
    assert code == 1 and "Rode de novo" in said and named in said and "não consegui escrever" not in said and not made
    assert [(home.kept(), outside(home))] == left and not left_over(home.root.parent.parent)



@needs_opa
def test_r207_06_what_changes_while_it_prepares_stops_it_too(home, tmp_path, monkeypatch):
    home.of_140()
    was, real = home.read("project"), setup.tempfile.mkstemp

    def mkstemp(*given, dir=None, **more):
        if dir is not None and Path(dir) == home.policy.parent:
            home.policy.write_bytes(b"# mine\n" + CURRENT)
        return real(*given, dir=dir, **more)
    monkeypatch.setattr(setup.tempfile, "mkstemp", mkstemp)
    code, said = home.run("--planning", "--yes")
    assert code == 1 and "Rode de novo" in said and home.read("project") == was and home.policy.read_bytes() == b"# mine\n" + CURRENT
    assert not left_over(tmp_path)


@needs_opa
def test_r207_07_a_policy_that_does_not_run_hides_nothing_of_the_others(home, tmp_path):
    home.of_140()
    home.policy.write_bytes(POLICIES["mine, refuses"])
    for name in ("external", "another"):
        shutil.copytree(setup.DEFINITION, tmp_path / name)
        (tmp_path / name / "policies/consumer.rego").write_bytes(POLICIES["broken"])
    for name, there in (("a1", "external"), ("a2", "external"), ("z", "another")):  # before and after the one that is refused
        home.write(name, {**home.read("project"), "name": name, "domain": str(tmp_path / there)})
    code, said = home.run("--planning", "--yes")
    assert code == 1 and f"política {home.policy}: recusa workflow.plan.check@1 de planner, coordinator" in said
    for name in ("external", "another"):
        assert said.count(f"política {tmp_path / name / 'policies/consumer.rego'}: o OPA não tirou") == 1


@needs_opa
def test_r207_07_each_refusal_is_told_with_its_own_targets(home):
    """Of a policy that is of several profiles, and answers by the target."""
    home.of_140()
    home.policy.write_bytes(CURRENT + b"""
elsewhere := {"org/a#1": "planner", "org/b#1": "coordinator", "org/c#1": "planner"}
reasons contains "ELSEWHERE" if { input.action.name == "workflow.plan.check@1"; elsewhere[input.action.target] == input.facts.consumer }
""")
    for name in "abc":
        profile = home.read("project")
        profile["name"], profile["config"]["repository"] = name, f"org/{name}"
        home.write(name, profile)
    was = home.kept()
    code, said = home.run("--planning", "--yes")
    assert code == 1 and home.kept() == was and said.count(": recusa ") == 2
    assert "recusa workflow.plan.check@1 de planner (ELSEWHERE), perguntada com o alvo org/a#1, org/c#1\n" in said
    assert "recusa workflow.plan.check@1 de coordinator (ELSEWHERE), perguntada com o alvo org/b#1\n" in said


# --- P1 of 1.6.0: a profile of version 2 is checked already resolved, and never changed here ---------------------------------------------

def v2_profile(domain="software-development", preset="dev.full-review@1", **config):
    return {"schema_version": 2, "name": "preset", "domain": domain, "preset": preset, "config": config}


def test_pr11_a_v2_profile_stays_byte_for_byte_and_the_v1_beside_it_is_as_before(home):
    home.of_140()
    path = home.root / "profiles/preset.json"
    text = "// a profile of version 2 may have comments\n" + json.dumps(v2_profile(repository=REPO))
    path.write_text(text, encoding="utf-8")
    before = path.read_bytes()
    code, said = home.run("--yes")
    assert code == 0 and path.read_bytes() == before
    old, was = home.read("project"), home.kept()
    code, said = home.run("--planning", "--yes")
    assert code == 0 and path.read_bytes() == before
    if home.read("project") == old:  # the first run may already have touched it, as before
        assert home.kept() != was
    assert home.read("project")["config"]["planning"] == "dev.review-cycle@2"
    assert "planner" in home.read("project")["config"]["operations"]["consumers"]
    files = home.files()
    for words in ((), ("--planning",)):
        code, said = home.run("--yes", *words)
        assert code == 0 and "nada a mudar" in said and home.files() == files and path.read_bytes() == before


def test_pr11_a_v2_profile_that_is_refused_stops_everything_and_is_named(home):
    home.of_140()
    for name, profile in (
            ("unknown", v2_profile(repository=REPO, preset="dev.none@1")),
            ("closed", v2_profile(repository=REPO, lifecycle=["merge"])),
            ("missing", {"schema_version": 2, "name": "missing", "domain": "software-development",
                         "preset": "dev.full-review@1", "config": {}})):
        profile["name"] = name
        path = home.root / f"profiles/{name}.json"
        path.write_text(json.dumps(profile), encoding="utf-8")
        was = home.files()
        for words in (("--yes",), ("--planning", "--yes")):
            code, said = home.run(*words)
            assert code == 1 and f"perfil {name}" in said and home.files() == was
        path.unlink()
