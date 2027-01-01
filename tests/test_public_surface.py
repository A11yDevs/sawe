"""One grammar: names with a version, and nothing else (SEP-0006, D-SEP6-05; E1-d, UG-01 to UG-07).

What each name takes and gives is written in ``tests/fixtures/public_surface/surface-2.json``, and here it is compared with what a
host answers of itself. Everything runs in temporary directories with simulated Orca and GitHub. The wheel is asked the same by
``wheel_surface.py``.
"""
from __future__ import annotations

import importlib.util
import inspect
import json
import os
import re
import shutil
import sqlite3
from importlib import metadata
from pathlib import Path

import pytest

import public_surface as S
from ctk.cli import CODES
from ctk.schema import problem
from sawe import capabilities, requests
from sawe.composition import Composition, CompositionError, Runtime
from sawe.consumers import CAPABILITIES, SENSITIVE
from sawe.journal import Journal
from sawe.rules import RuleError
from sawe_orca import cli as installed
from sawe_orca.runtime import OrcaRuntime
from test_documents import demo

ROOT = Path(__file__).resolve().parents[1]
TABLE = json.loads(S.FILE.read_text(encoding="utf-8"))
PAGE = (ROOT / "docs/architecture/public-surface.md").read_text(encoding="utf-8")
EVERY = [name for name, of in CAPABILITIES.items() if of.kind != SENSITIVE]


def _nothing(*args, **kwargs):
    raise AssertionError(f"it was reached: {args} {kwargs}")


class Home:
    """The two domains, each with a profile whose consumer lists everything, under the folders of XDG."""

    def __init__(self, tmp_path, capsys, monkeypatch):
        self.root, self.state, self.capsys = tmp_path / "config/sawe", tmp_path / "state/sawe", capsys
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
        monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
        shutil.copytree(ROOT / "examples/documents", self.root, ignore=shutil.ignore_patterns("__pycache__", "state"))
        shutil.copytree(ROOT / "tests/fixtures/domains/software-development", self.root / "domains/software-development")
        self.profile("documents", "documents-demo", library="../library")
        self.profile("p", "software-development", repository="a/b")

    def profile(self, name, domain, operations=None, **config):
        (self.root / f"profiles/{name}.json").write_text(json.dumps({"schema_version": 1, "name": name, "domain": domain, "config": {
            **config, "operations": {"consumers": {"c": {"capabilities": EVERY}}, **(operations or {})}}}), encoding="utf-8")

    def run(self, *words, runtime=OrcaRuntime):
        code = capabilities.main(list(words), runtimes=[runtime()])
        out, err = self.capsys.readouterr()
        return code, json.loads(out) if out else None, err

    def ask(self, runtime, profile):
        front = ("--profile", profile, "--consumer", "c") if profile else ()

        def ask(name, value):
            code, told, _ = self.run(*front, name, json.dumps(value), runtime=runtime)
            assert (code, told["status"]) == (0, "ok"), told
            return told["result"]
        return ask


@pytest.fixture
def home(tmp_path, capsys, monkeypatch):
    return Home(tmp_path, capsys, monkeypatch)


# --- UG-01 · what went is an error of use -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("argv", S.REFUSED, ids=lambda argv: " ".join(argv) or "nothing")
@pytest.mark.parametrize("host", ["installed", "documents"])
def test_ug_01_a_command_is_an_error_of_use_that_reads_and_runs_nothing(home, monkeypatch, argv, host):
    """With a good profile, with and without a journal: it says what to write now, and answers nothing."""
    monkeypatch.chdir(home.root)
    for name in ("subprocess.run", "subprocess.Popen", "sawe.capabilities.Host"):
        monkeypatch.setattr(name, _nothing)
    code = installed.main(argv) if host == "installed" else capabilities.main(argv, runtimes=[demo.DocumentsHost()])
    out, err = home.capsys.readouterr()
    assert (code, out) == (1, "") and capabilities.USAGE in err and "--help" in err
    assert not home.state.exists()


def test_ug_01_a_word_that_is_no_name_is_told_what_became_of_the_commands(home):
    for words in (["status"], ["--profile", "p", "next", "a/b#1"], ["whatever"]):
        assert "The commands of before 1.4.0 are gone" in home.run(*words)[2]


@pytest.mark.parametrize("name", ["sawe.cli", "sawe.guided"])
def test_ug_01_nothing_is_left_of_the_parser(name):
    assert importlib.util.find_spec(name) is None
    assert not [f for f in (ROOT / "src").rglob("*.py") if f != ROOT / "src/sawe_orca/setup.py" and re.search(r"^\s*(import|from) argparse", f.read_text(encoding="utf-8"), re.M)]


# --- UG-02 · the help -------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("word", ["--help", "-h"])
def test_ug_02_the_help_needs_no_profile_and_lists_what_can_be_asked(home, word):
    def helped(*words):
        assert capabilities.main([*words, word], runtimes=[OrcaRuntime()]) == 0
        return home.capsys.readouterr().out
    alone, all_of_it = helped(), helped("--profile", "p", "--consumer", "c")
    assert alone.startswith(capabilities.USAGE) and "host.diagnose@1" in alone and "workflow.next@1" not in alone
    assert all(name in all_of_it for name in EVERY)
    assert "target" in helped("--profile", "p", "--consumer", "c", "workflow.next@1") and not home.state.exists()


# --- UG-03, UG-04 · what is wrong, without a profile ----------------------------------------------------------------------------------------

def checks(home, runtime=OrcaRuntime, *front):
    code, told, err = home.run(*front, "host.diagnose@1", "{}", runtime=runtime)
    assert (code, told["status"]) in ((0, "ok"), (1, "blocked"))
    return {one["check"]: one for one in told["result" if code == 0 else "details"]["checks"]}, told["status"]


def test_ug_03_the_diagnosis_needs_no_profile_asks_no_program_and_writes_nothing(home, monkeypatch):
    monkeypatch.setattr("subprocess.run", _nothing)
    monkeypatch.setattr("subprocess.Popen", _nothing)
    monkeypatch.setattr("sawe.requests.shutil.which", lambda name: name)
    found, status = checks(home)
    assert status == "ok" and {"config-dir", "domain:documents-demo", "domain:software-development", "profile:p", "profile:documents", "rules",
                               "opa", "journal"} == set(found)
    assert found["config-dir"]["path"] == str(home.root) and not home.state.exists()
    assert found["profile:p"]["runtime"] == "software-development" and found["profile:documents"]["runtime"] is None  # of another host


# (what is wrong in the profile, what the answer has to say): the same that every request refuses, with no reason, by its name
WRONG = [
    ({"operations": {"contracts": {}}}, "contracts"), ({"operations": {"permission_sets": {}}}, "permission_sets"),
    ({"operations": {"compliance": {"*": {"authorization": ["unknown"]}}}}, "authorization"),
    ({"operations": {"resolved_by_substitute": ["permissions"]}}, "must list, each once, some of: profile"),
    ({"operations": {"consumers": {"c": {"capabilities": ["workflow.check@1"]}}}}, "workflow.plan@1"),
    ({"operations": {"roles": {"r": {"actions": ["next"]}}}}, "operations.consumers"), ({"approved": True}, "takes no authorization")]


@pytest.mark.parametrize("config, says", WRONG, ids=[says for _, says in WRONG])
def test_ug_04_a_profile_that_every_request_refuses_is_told_why(home, config, says):
    home.profile("p", "software-development", **{"repository": "a/b", **config})
    found, status = checks(home, OrcaRuntime, "--profile", "p", "--consumer", "c")
    assert status == "blocked" and not found["profile:p"]["ok"] and says in found["profile:p"]["detail"]
    assert found["profile:documents"]["ok"]
    code, told, err = home.run("--profile", "p", "--consumer", "c", "--mode", "execute", "workflow.next@1", '{"target":"a/b#1"}')
    assert code == 1 and says not in json.dumps(told) + err and not home.state.exists()


@pytest.mark.parametrize("config, says", [({"compliance": {"*": {"permissions": ["unknown"]}}}, "permissions"),
                                          ({"resolved_by_substitute": ["authorization"]}, "some of: executor")])
def test_ug_04_the_same_in_the_other_domain(home, config, says):
    home.profile("documents", "documents-demo", library="../library", **config)
    found, status = checks(home, demo.DocumentsHost)
    assert status == "blocked" and says in found["profile:documents"]["detail"]


def test_ug_04_a_file_that_cannot_be_read_is_one_check_and_not_a_failure(home):
    (home.root / "profiles/broken.json").write_bytes(b"\xff\xfe")
    (home.root / "profiles/half.json").write_text("{")
    (home.root / "domains/old").mkdir()
    (home.root / "domains/old/domain.json").write_text('{"schema_version": 1, "name": "old", "policy": {}, "capabilities": {}}')
    home.state.mkdir(parents=True)
    (home.state / "journal.db").write_text("no journal")
    found, status = checks(home)
    assert status == "blocked" and {n for n, one in found.items() if not one["ok"]} - {"opa"} == {
        "profile:broken", "profile:half", "domain:old", "journal"}
    assert "write 2" in found["domain:old"]["detail"] and (home.state / "journal.db").read_text() == "no journal"


@pytest.mark.parametrize("config, says", [({"operations": ["x"]}, "operations"), ({"lifecycle": 123}, "lifecycle must be"),
                                          ({"lifecycle": "merge"}, "lifecycle must be"), ({"report_stages": "x"}, "report_stages must be"),
                                          ({"decision_map": ["x"]}, "decision_map must be"),
                                          ({"planning": ["x"]}, "has not the form")])  # the last one is of what nobody foresaw
def test_ug_04_a_part_of_another_type_is_wrong_in_its_profile_only(home, config, says):
    path = home.root / "profiles/bad.json"
    path.write_text(json.dumps({"schema_version": 1, "name": "bad", "domain": "software-development", "config": config}))
    found, status = checks(home)
    assert status == "blocked" and not found["profile:bad"]["ok"] and says in found["profile:bad"]["detail"]
    assert found["profile:p"]["ok"] and found["profile:documents"]["ok"]


def test_ug_04_rules_that_do_not_answer_are_one_check(home, monkeypatch):
    def fail(*args):
        raise RuleError("no answer")
    monkeypatch.setattr("sawe.requests.RULES", type("Rules", (), {"conclude": fail})())
    found, status = checks(home)
    assert status == "blocked" and found["rules"] == {"check": "rules", "ok": False, "detail": "no answer"} and found["profile:p"]["ok"]


# --- P1-15 · the version, and whether there is a journal (1.5.0, D-P1-9) ----------------------------------------------------------------------

def journal(home):
    """The check of the journal; what else there is has to be told too."""
    found, status = checks(home)
    assert found["profile:p"]["ok"] and found["rules"]["ok"] and found["journal"]["path"] == str(home.state / "journal.db")
    assert status == "ok" or not all(one["ok"] for one in found.values())
    return {k: v for k, v in found["journal"].items() if k not in ("check", "path")}


@pytest.fixture
def opa(monkeypatch):
    monkeypatch.setattr("sawe.requests.shutil.which", lambda name: name)


def test_p1_15_the_version_is_the_one_of_the_package_when_it_is_known(home, opa, monkeypatch):
    for ok in (True, False):  # in ``result``, and in ``details``
        if not ok:
            (home.root / "profiles/half.json").write_text("{")
        code, told, _ = home.run("host.diagnose@1", "{}")
        assert (code, told["status"]) == ((0, "ok") if ok else (1, "blocked"))
        assert told["result" if ok else "details"]["version"] == metadata.version("sawe-engine")

    def none(name):
        raise metadata.PackageNotFoundError(name)
    monkeypatch.setattr("sawe.capabilities.metadata.version", none)
    told = home.run("host.diagnose@1", "{}")[1]
    assert told["status"] == "blocked" and set(told["details"]) == {"checks"}


def test_p1_15_no_journal_is_told_and_is_not_wrong_and_none_is_made(home, opa):
    assert journal(home) == {"ok": True, "present": False} and not home.state.exists() and not home.state.parent.exists()
    home.state.mkdir(parents=True)
    assert journal(home) == {"ok": True, "present": False} and not list(home.state.iterdir())


def test_p1_15_a_journal_is_present_also_when_it_is_no_good(home, opa):
    Journal(home.state / "journal.db")
    assert journal(home) == {"ok": True, "present": True}
    (home.state / "journal.db").rename(home.state / "real.db")
    (home.state / "journal.db").symlink_to("real.db")
    assert journal(home) == {"ok": True, "present": True}
    (home.state / "journal.db").write_text("no journal")
    found = journal(home)
    assert (found["ok"], found["present"]) == (False, True) and "format" in found["detail"]


def test_p1_15_what_is_in_the_place_of_the_journal_or_of_its_folder_is_wrong(home, opa):
    """There is no journal, and none can be made there: it is not as in a new installation (R209-01)."""
    (home.state / "journal.db").mkdir(parents=True)
    assert journal(home) == {"ok": False, "present": False, "detail": "what is there is not a regular file"}
    shutil.rmtree(home.state)
    home.state.write_text("a file")
    found = journal(home)
    assert (found["ok"], found["present"]) == (False, False) and "Not a directory" in found["detail"]
    assert home.state.read_text() == "a file"


@pytest.mark.parametrize("broken", [".", "..", "journal.db"], ids=["folder", "folder above", "file"])
def test_p1_15_a_link_to_nothing_where_no_journal_can_be_made_is_wrong(home, opa, broken):
    """As of a disk that is not there now. ``Journal`` could not make one (R209-01)."""
    link, gone = Path(os.path.normpath(home.state / broken)), home.root.parent / "gone"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(gone / "journal.db" if broken == "journal.db" else gone)
    assert journal(home) == {"ok": False, "present": False, "detail": f"{link} is a link to something that is not there"}
    assert link.is_symlink() and not gone.exists()
    with pytest.raises((OSError, sqlite3.Error)):
        Journal(home.state / "journal.db")


def test_p1_15_a_link_to_a_journal_that_can_be_made_is_as_no_journal(home, opa):
    home.state.mkdir(parents=True)
    there = home.root.parent / "there"
    there.mkdir()
    (home.state / "journal.db").symlink_to(there / "real.db")
    assert journal(home) == {"ok": True, "present": False} and not list(there.iterdir())
    Journal(home.state / "journal.db")
    assert journal(home) == {"ok": True, "present": True}


@pytest.mark.parametrize("error", [PermissionError(13, "Permission denied"), OSError(5, "Input/output error")], ids=["permission", "io"])
def test_p1_15_what_cannot_be_known_is_not_told_as_no_journal(home, opa, monkeypatch, error):
    """The folder cannot be entered. It is simulated where the system is asked, because root enters any, and ``Path.is_file`` of Python
    3.14 would say that there is none."""
    real = os.stat

    def stat(path, *args, **kwargs):
        if str(path) == str(home.state / "journal.db"):
            raise error
        return real(path, *args, **kwargs)
    monkeypatch.setattr("os.stat", stat)
    found = journal(home)
    assert set(found) == {"ok", "detail"} and not found["ok"] and error.strerror in found["detail"]


def test_p1_15_a_journal_that_is_there_and_cannot_be_read_is_one_check(home, opa, monkeypatch):
    Journal(home.state / "journal.db")

    def closed(path):
        raise sqlite3.OperationalError("unable to open database file")
    monkeypatch.setattr("sawe.journal._found", closed)
    assert journal(home) == {"ok": False, "present": True, "detail": "unable to open database file"}


def test_p1_15_what_140_answered_is_still_of_the_type(home):
    ask = home.ask(OrcaRuntime, None)
    shown = ask("reflect.describe@1", {"capability": "host.diagnose@1"})
    old = {"checks": [{"check": "journal", "ok": True, "path": "/x/journal.db"}]}
    for schema in (shown["output"]["schema"], shown["details"]["schema"]):
        assert not problem(old, schema) and not problem({"version": "1.5.0", "checks": [{**old["checks"][0], "present": False}]}, schema)
        assert problem({**old, "version": None}, schema) and problem({"checks": [{**old["checks"][0], "present": None}]}, schema)


def test_p1_15_the_doctor_by_name_tells_only_what_it_told(home, opa):
    told = home.run("--profile", "documents", "--consumer", "c", "host.doctor@1", "{}", runtime=demo.DocumentsHost)[1]
    answer = told.get("result") or told["details"]
    assert set(answer) == {"checks"} and all(set(one) == {"check", "ok"} for one in answer["checks"])


def test_d_ug_7_the_status_is_of_the_journal_and_asks_no_executor(home, monkeypatch):
    monkeypatch.setattr("sawe_orca.orca.Orca._run", _nothing)
    code, told, _ = home.run("--profile", "p", "--consumer", "c", "workflow.status@1", "{}")
    assert (code, set(told["result"])) == (0, {"journal", "pending", "pending_elsewhere"})


# --- UG-05 · the names are these, with what they take and give ---------------------------------------------------------------------------------

@pytest.mark.parametrize("runtime, profile, domain", [(demo.DocumentsHost, "documents", "documents-demo"), (OrcaRuntime, "p", "software-development"),
                                                      (OrcaRuntime, None, None)])
def test_ug_05_a_host_offers_what_the_surface_says_and_nothing_else(home, runtime, profile, domain):
    assert S.portrait(home.ask(runtime, profile)) == S.expected(TABLE, domain)


def test_ug_05_the_options_and_the_codes_are_these():
    assert {status: int(code) for code, statuses in TABLE["codes"].items() for status in statuses} == {
        status: CODES.get(status, 1) for statuses in TABLE["codes"].values() for status in statuses}
    assert set(TABLE["options"]["before the name"]) == set(re.findall(r"--\w+", capabilities.USAGE.partition(" NAME@")[0]))
    assert set(TABLE["options"]["after the name"]) == {*re.findall(r"--\w+", capabilities.USAGE.partition(" NAME@")[2]), "--help"}


def test_ug_05_the_page_is_the_file():
    told = PAGE.split("<!-- surface-2:start -->", 1)[1].split("<!-- surface-2:end -->", 1)[0].strip()
    assert told == S.render(TABLE) and "termina na 1.3.0" in PAGE and "v1.3.0/docs/architecture/public-surface.md" in PAGE


# --- UG-06 · what a host is --------------------------------------------------------------------------------------------------------------

def test_ug_06_the_protocol_declares_everything_that_the_kernel_asks_and_hosts_match():
    source = "".join((ROOT / "src/sawe" / f).read_text(encoding="utf-8") for f in ("requests.py", "capabilities.py", "composition.py"))
    asked = set(re.findall(r'(?:has|get)attr\((?:\w+\.)*(?:runtime|r), "(\w+)"', source)) | set(re.findall(r'ctx\.ask\("(\w+)"', source))
    declared = set(Runtime.__annotations__) | {n for n in vars(Runtime) if not n.startswith("_")}
    by_name = {"own_target", "record_facts", "record_machine", "hidden", "reasons"}  # of ``sawe.mediation`` and of what is told by name
    assert {"next", "register", "context", "plan", "doctor", "parameters", "check_profile", "inputs"} <= asked
    assert asked - by_name <= declared, asked - declared
    assert not declared & {"options", "capabilities", "capability", "close", "recover"}
    assert list(inspect.signature(capabilities.main).parameters) == ["argv", "runtimes", "config_dir", "state_dir"]
    assert list(inspect.signature(Composition.__init__).parameters)[1:] == ["runtimes"]
    for runtime in (OrcaRuntime, demo.DocumentsHost):
        for name, told in inspect.getmembers(Runtime, inspect.isfunction):
            if name.startswith("_") or not hasattr(runtime, name):
                continue
            kinds = {p.name: p.kind for p in inspect.signature(getattr(runtime, name)).parameters.values()}
            for p in list(inspect.signature(told).parameters.values())[1:]:
                if p.kind is p.KEYWORD_ONLY:
                    assert p.name in kinds or p.VAR_KEYWORD in kinds.values(), (runtime.__name__, name, p.name)


def test_ug_06_two_runtimes_of_one_domain_are_refused():
    with pytest.raises(CompositionError, match="domain registered twice: documents-demo"):
        capabilities.main(["host.whoami@1", "{}"], runtimes=[demo.DocumentsHost(), demo.DocumentsHost()])


# --- UG-07 · no text sends anybody to a command that is not there -----------------------------------------------------------------------------

OLD = re.compile(r"\bsawe (?:--\S+ \S+ )*(domain|profile|next|context|plan|operation|status|doctor|reconcile|demo|model|document|dispatch|check|step)\b(?!\.)")


def test_ug_07_nothing_that_is_installed_or_taught_writes_a_command():
    files = [*(ROOT / "src").rglob("*.py"), *(ROOT / "examples").rglob("*.py"), ROOT / "integration/SKILL.md",
             ROOT / "AGENTS.md", *(ROOT / ".github/workflows").glob("*.yml")]
    assert {f.relative_to(ROOT).as_posix(): m[0] for f in files if (m := OLD.search(f.read_text(encoding="utf-8")))} == {}
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert not OLD.search(readme.split("\n## Quick start", 1)[1].split("\n### Moving between versions", 1)[0])


def test_ug_07_what_a_gap_needs_is_a_name_that_there_is():
    said = "".join(f.read_text(encoding="utf-8") for f in (ROOT / "src").rglob("*.py"))
    needed = set(re.findall(r'gap\("[^)]*?"((?:workflow|host)\.[a-z.]+@1)"', said))
    assert not re.findall(r'"operation (?:track|register|associate|show|close|recover)"', said)  # a command, in the place of a name
    assert needed == {"workflow.track@1", "workflow.associate@1"} and needed <= set(EVERY)


def test_ug_08_ci_asks_the_wheel_the_same():
    package = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8").split("\n  package:\n", 1)[1]
    assert "open-policy-agent/setup-opa@v2" in package and "python -I tests/wheel_surface.py examples/documents" in package


def test_the_answer_is_json_also_of_what_was_recorded_and_is_none():
    assert json.loads(requests.as_json({"a": float("nan"), "b": "\ud800"})) == {"a": "NaN", "b": "\ud800"}
