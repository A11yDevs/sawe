"""What is left of the command line of the 1.x until ``surface-2`` (E1-d), and what 1.4.0 took out of it (SEP-0006, D-CE-5 to D-CE-7, D-CE-12).

The surface of 1.0.0 (SP-01 to SP-15, #91) stays written as it was, in ``tests/fixtures/public_surface/surface-1.json`` and in
``docs/architecture/public-surface.md``. It is history: its promise ends in 1.3.0. The commands that remain still answer with its
codes and its fields. Everything runs in temporary directories with simulated Orca and GitHub.
"""
from __future__ import annotations

import argparse
import inspect
import json
import re
import shutil
from pathlib import Path
from typing import Any

import pytest

import public_surface as S
from acp_fixtures import PR, REPO, finding
from orca_fixtures import worker, workers_answer
from sawe import journal, managed, planning, planning_ir
from sawe.cli import COMMANDS, _parser, main
from sawe.composition import Composition, Extension, Runtime
from sawe.profile import ProjectProfile
from sawe_orca.cli import main as installed
from sawe_orca.runtime import OrcaRuntime
from test_documents import demo
from test_managed import ISSUE, TARGET, Desk

ROOT = Path(__file__).resolve().parents[1]
SURFACE_PATH = ROOT / "tests/fixtures/public_surface/surface-1.json"
PAGE_PATH = ROOT / "docs/architecture/public-surface.md"
HISTORY = json.loads(SURFACE_PATH.read_text(encoding="utf-8"))
TABLE = S.left(HISTORY)


def _between(text: str, start: str, end: str) -> str:
    assert start in text and end in text, (start, end)
    return text.split(start, 1)[1].split(end, 1)[0].strip()


class _DocsRunner:
    def __init__(self, tmp_path: Path, capsys):
        self.cfg, self.state, self.capsys = tmp_path / "docs_cfg", tmp_path / "state", capsys
        shutil.copytree(ROOT / "examples/documents", self.cfg, ignore=shutil.ignore_patterns("__pycache__"))
        file = self.cfg / "profiles/documents.json"
        data = json.loads(file.read_text(encoding="utf-8"))
        data["config"]["planning"] = "documents.planning@1"
        file.write_text(json.dumps(data), encoding="utf-8")

    def run(self, command: str, *argv: str, runtimes=None, extensions=None, code: int = 0) -> dict[str, Any]:
        found = main(["--config-dir", str(self.cfg), "--state-dir", str(self.state), *command.split(), *argv],
                     runtimes=[demo.DocumentsHost()] if runtimes is None else runtimes,
                     extensions=[demo.DocumentCommands()] if extensions is None else extensions)
        answer = json.loads(self.capsys.readouterr().out)
        assert found == code, (command, argv, found, answer)
        return answer


class _Listed(Desk):
    """A desk whose Orca also lists its workers."""

    def transports(self):
        ask = self.host.orca

        def orca(args):
            if args[1:3] == ["orchestration", "worker-list"]:
                return workers_answer(args, [worker(d, w["worker"]["state"], w["projection"]["liveness"]["verdict"], w["dispatch"]["taskId"])
                                             for d, w in self.host.workers.items()])
            return ask(args)
        told = super().transports()
        told["orca"].runner = orca
        return told


# --- SP-01 · the page and the file of the 1.x are still the same --------------------------------------------------------------------

def test_sp01_the_page_of_the_1_x_is_its_file_and_says_that_it_ended():
    page = PAGE_PATH.read_text(encoding="utf-8")
    assert "Válida a partir da 1.0.0" in page and "termina na 1.3.0" in page
    for d in range(1, 9):
        assert f"D-SP-{d}" in page
    assert _between(page, "<!-- public-surface:commands:start -->", "<!-- public-surface:commands:end -->") == S.render_commands(HISTORY)
    assert _between(page, "<!-- public-surface:fields:start -->", "<!-- public-surface:fields:end -->") == S.render_fields(HISTORY)
    told = _between(page, "<!-- public-surface:went:start -->", "<!-- public-surface:went:end -->")
    assert {f"`{name}`" for name in (*S.WENT, *S.WENT_OPTIONS)} <= set(re.findall(r"`[^`]+`", told))


# --- SP-02, SP-03 · every command that is left answers as it did -----------------------------------------------------------------------

def test_sp02_every_command_that_is_left_answers_with_the_codes_and_the_fields_it_had(tmp_path, capsys):
    rows, software_rows, lists = set(), set(), set()

    def record(command, answer, code, argv=(), software=False):
        assert S.problems(TABLE, command, answer, code, argv, software=software) == [], (command, argv, answer)
        for row in S.matching_rows(TABLE, command, answer, code, argv):
            rows.add((command, row["name"]))
            if software and row.get("software"):
                software_rows.add((command, row["name"]))
        lists.update(name for name in ("pending", "steps", "events", "checks", "observations") if answer.get(name))

    docs, P = _DocsRunner(tmp_path / "docs", capsys), ("report", "--profile", "documents")

    def asked(command, *argv, code=0):
        answer = docs.run(command, *argv, code=code)
        record(command, answer, code, argv)
        return answer
    for command, *argv in (["domain list"], ["domain show", "documents-demo"], ["profile list"], ["profile show", "documents"], ["next", *P],
                           ["next", *P, "--compact"], ["context", *P], ["context", *P, "--compact"]):
        asked(command, *argv)
    assert asked("domain show", "no-such-domain", code=1)["status"] == "error"
    (tmp_path / "plan.json").write_text(json.dumps(asked("plan", *P, "--goal", "validated", "--ir", "--pddl")), encoding="utf-8")
    asked("model verify", str(tmp_path / "plan.json"))
    (tmp_path / "bad.json").write_text("{}", encoding="utf-8")
    asked("model verify", str(tmp_path / "bad.json"), code=1)
    demo.run(docs.cfg / "library/report", "extract_structure", "run-1")
    made = asked("operation register", *P, "--dispatch", "run-1", "--purpose", "extract_structure")["operation_id"]
    asked("status")
    asked("operation show", made)
    asked("operation track", made, "--profile", "documents")

    desk = _Listed(tmp_path / "software", capsys, planning="dev.review-cycle@1")
    desk.pull.report("implementation-report")
    desk.pull.report("technical-review", [finding()])

    def told(command, *argv):
        answer = desk.run(*command.split(), *argv)
        record(command, answer, 0, argv, software=True)
        return answer
    for command, *argv in (["next", TARGET, "--profile", "p"], ["next", TARGET, "--profile", "p", "--compact"],
                           ["context", TARGET, "--profile", "p"], ["plan", TARGET, "--profile", "p", "--ir"]):
        told(command, *argv)
    dispatch = desk.host.dispatch(1, "developer")
    made = told("operation register", f"{REPO}#{ISSUE}", "--profile", "p", "--dispatch", dispatch, "--purpose", "implementation")["operation_id"]
    told("operation associate", made, "--profile", "p", "--pr", str(PR))
    told("reconcile", "--dry-run")
    desk.host.finish(dispatch)
    told("reconcile")
    told("operation track", made, "--profile", "p")

    record("doctor", docs.run("doctor", runtimes=[_Doctor(True)], extensions=[]), 0)
    of = {(name, row["name"]): row for name, spec in TABLE["commands"].items() for row in spec["answers"]}
    assert rows == set(of) and software_rows == {key for key, row in of.items() if row.get("software")}
    assert lists == {"pending", "steps", "events", "checks", "observations"}  # an empty list proves no field


# --- SP-04 · the closed lists are those of the code -----------------------------------------------------------------------------------

def test_sp04_closed_value_lists_match_code_constants():
    def values(command, field, name="answer", group="fields"):
        return next(r for r in TABLE["commands"][command]["answers"] if r["name"] == name)[group][field]["values"]
    for command, field, group in (("operation register", "state", "fields"), ("operation track", "state", "fields"),
                                  ("operation show", "state", "fields"), ("reconcile", "observations[].state", "software")):
        assert values(command, field, group=group) == list(journal.STATES), command
    assert values("status", "pending[].state") == list(journal.ACTIVE)
    assert values("plan", "status") == list(planning.STATUSES)
    assert {*values("model verify", "status", "verified"), *values("model verify", "status", "not verified")} == {
        row[2] for row in planning_ir.M_ROWS}
    assert set(values("operation track", "observation.objective.status")) == {managed.PROVEN, managed.UNMET, managed.UNPROVEN, managed.PENDING}


# --- SP-05 · the commands and their options are these, and no other -------------------------------------------------------------------

def _commands(parser: argparse.ArgumentParser, path: str = "") -> dict[str, argparse.ArgumentParser]:
    inner = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    return {k: v for a in inner for name, one in a.choices.items() for k, v in _commands(one, f"{path} {name}".strip()).items()} if inner else {
        path: parser}


def _options(parser: argparse.ArgumentParser) -> set[str]:
    return {o for a in parser._actions for o in a.option_strings} - {"-h", "--help"}


def test_ce_12_the_installed_command_line_has_what_is_left_and_nothing_else():
    runtime = OrcaRuntime()
    parser = _parser(Composition([runtime], [], COMMANDS), runtime)
    found, shared = _commands(parser), set(TABLE["global_options"])
    assert _options(parser) == shared
    assert set(found) == {*TABLE["commands"], "demo"}  # which is no part of the surface
    for command, spec in TABLE["commands"].items():
        assert _options(found[command]) - shared == {*spec["options"], *spec.get("software_options", ())}, command
        assert len([a for a in found[command]._actions if not a.option_strings]) == len(spec["positionals"]), command


def _nothing(*args, **kwargs):
    raise AssertionError(f"it was reached: {args} {kwargs}")


@pytest.mark.parametrize("argv", S.REFUSED, ids=lambda argv: " ".join(argv))
@pytest.mark.parametrize("host", ["installed", "documents"])
def test_ce_12_what_went_is_a_usage_error_that_opens_no_journal_and_calls_nothing(tmp_path, capsys, monkeypatch, argv, host):
    """D-CE-7: with a profile that is good and a grant that would have been one, too."""
    if host == "installed":
        desk = Desk(tmp_path, capsys)
        run, config = installed, desk.path
    else:
        docs = _DocsRunner(tmp_path, capsys)
        config = docs.cfg
        (config / "profiles/p.json").write_text((config / "profiles/documents.json").read_text().replace('"name": "documents"', '"name": "p"'))
        run = lambda words: main(words, runtimes=[demo.DocumentsHost()], extensions=[demo.DocumentCommands()])  # noqa: E731
    (tmp_path / "grant.json").write_text(json.dumps({"approved": True, "expires_at": "2999-01-01T00:00:00Z", "capabilities": ["dispatch_developer"]}))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("subprocess.run", _nothing)
    monkeypatch.setattr("subprocess.Popen", _nothing)
    with pytest.raises(SystemExit) as refused:
        run(["--config-dir", str(config), "--state-dir", str(tmp_path / "used"), *argv])
    told = capsys.readouterr()
    assert refused.value.code == 1 and json.loads(told.out)["type"] == "UsageError" and told.err.strip()
    assert not (tmp_path / "used").exists()


# --- SP-07, SP-08 · codes ----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("several", [False, True])
@pytest.mark.parametrize("argv", [
    ["status", "--bogus"], ["next", "report", "--prof", "documents"], ["operation", "track"], ["next", "report", "--profile"],
    ["unknown-command"], ["document", "inspect"], ["document", "export", "report", "--profile", "documents"]])
def test_sp08_usage_errors_exit_1_with_json_and_no_state_created(tmp_path, capsys, several, argv):
    docs = _DocsRunner(tmp_path, capsys)
    with pytest.raises(SystemExit) as exited:
        docs.run(argv[0], *argv[1:], runtimes=[demo.DocumentsHost(), *([OrcaRuntime()] if several else [])])
    assert exited.value.code == 1
    captured = capsys.readouterr()
    assert captured.err.strip()
    [line] = [one for one in captured.out.splitlines() if one.strip()]
    answer = json.loads(line)
    assert answer["type"] == "UsageError" and S.problems(TABLE, "status", answer, 1) == []
    assert not docs.state.exists()


class _Doctor:
    domain = "mini"

    def __init__(self, ok: bool):
        self._ok = ok

    def doctor(self, layout):
        return [{"check": "runtime_probe", "ok": self._ok}]


def test_sp09_doctor_exit_code_matches_all_checks_ok(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr("sawe.cli.shutil.which", lambda name: name)
    docs = _DocsRunner(tmp_path, capsys)
    for ok in (True, False):
        answer = docs.run("doctor", runtimes=[_Doctor(ok)], extensions=[], code=0 if ok else 1)
        assert all(one["ok"] for one in answer["checks"]) is ok
        assert S.problems(TABLE, "doctor", answer, 0 if ok else 1) == []


def test_sp10_model_verify_exit_codes(tmp_path, capsys):
    docs = _DocsRunner(tmp_path, capsys)
    good = docs.run("plan", "report", "--profile", "documents", "--goal", "validated", "--ir")
    without = {**good, "model": {k: v for k, v in good["model"].items() if not k.endswith("_sha256")}}
    other = {**good, "model": {**good["model"], "domain_sha256": "0" * 64}}
    for told, status in ((good, "verified"), ({}, "invalid"), (without, "incomplete"), (other, "mismatch")):
        (tmp_path / "m.json").write_text(json.dumps(told), encoding="utf-8")
        code = 0 if status == "verified" else 1
        answer = docs.run("model verify", str(tmp_path / "m.json"), code=code)
        assert answer["status"] == status and S.problems(TABLE, "model verify", answer, code) == []


# --- SP-13, SP-14 · what a host is ----------------------------------------------------------------------------------------------------------

def test_sp13_protocol_declares_everything_kernel_asks_and_hosts_match():
    source = "".join((ROOT / "src/sawe" / f).read_text(encoding="utf-8") for f in ("cli.py", "composition.py"))
    asked = set(re.findall(r'(?:has|get)attr\((?:\w+\.)*(?:runtime|r|selected), "(\w+)"', source))
    asked |= set(re.findall(r'offers\("(\w+)"\)', source)) | set(re.findall(r'(?:ctx\.ask|_followed)\("(\w+)"', source))
    declared = set(Runtime.__annotations__) | {n for n in vars(Runtime) if not n.startswith("_")}
    assert {"next", "register", "track", "plan", "doctor", "reconcile"} <= asked
    assert asked <= declared, asked - declared
    assert not declared & {"capabilities", "capability", "attestations", "close", "recover", "settling", "not_started", "undelivered", "unanswered",
                           "guided_parameters", "guided_operations", "supports_bindings", "supports_guided"}  # D-CE-5 to D-CE-7
    assert {"namespace", "help", "domain"} <= set(Extension.__annotations__) and callable(Extension.register_commands)
    assert list(inspect.signature(main).parameters) == ["argv", "runtimes", "extensions"]
    assert list(inspect.signature(Composition.__init__).parameters)[1:] == ["runtimes", "extensions", "reserved"]
    for runtime in (OrcaRuntime, demo.DocumentsHost):
        for name, told in inspect.getmembers(Runtime, inspect.isfunction):
            if name.startswith("_") or not hasattr(runtime, name):
                continue
            real = inspect.signature(getattr(runtime, name)).parameters.values()
            kinds = {p.name: p.kind for p in real}
            for p in list(inspect.signature(told).parameters.values())[1:]:
                if p.kind is p.KEYWORD_ONLY:
                    assert p.name in kinds or p.VAR_KEYWORD in kinds.values(), (runtime.__name__, name, p.name)


def test_sp14_a_minimal_host_is_a_name_and_what_it_answers(tmp_path, capsys):
    (tmp_path / "domains/mini").mkdir(parents=True)
    (tmp_path / "profiles").mkdir()
    (tmp_path / "domains/mini/domain.json").write_text(json.dumps({"schema_version": 2, "name": "mini", "capabilities": ["ping"]}))
    (tmp_path / "profiles/p.json").write_text(json.dumps({"schema_version": 1, "name": "p", "domain": "mini", "config": {}}))

    class Mini:
        domain = "mini"

        def next(self, journal_, profile: ProjectProfile, target: str):
            return {"work_unit": f"mini:{target}", "next": "ping", "next_kind": "action"}

    class Tools:
        namespace, help, domain = "mini-ext", "minimal extension", "mini"

        def register_commands(self, commands, parents):
            found = commands.add_parser("look", parents=parents)
            found.add_argument("target")
            found.add_argument("--profile", required=True)
            found.set_defaults(handler=lambda ctx: {"seen": ctx.args.target, "profile": ctx.profile.name})

    def invoke(*args):
        code = main(["--config-dir", str(tmp_path), "--state-dir", str(tmp_path / "state"), *args], runtimes=[Mini()], extensions=[Tools()])
        return code, json.loads(capsys.readouterr().out)
    code, answer = invoke("next", "item-1", "--profile", "p")
    assert code == 0 and S.problems(TABLE, "next", answer, code) == []
    assert invoke("mini-ext", "look", "item-1", "--profile", "p") == (0, {"seen": "item-1", "profile": "p"})


# --- SP-15 · the wheel is asked the same --------------------------------------------------------------------------------------------------

def test_sp15_ci_asks_the_wheel_for_what_is_left():
    package = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8").split("\n  package:\n", 1)[1]
    assert "open-policy-agent/setup-opa@v2" in package
    assert "python -I tests/wheel_surface.py examples/documents" in package and "surface-1.json" not in package
