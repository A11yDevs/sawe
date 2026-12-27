"""Q2B-06 to Q2B-09 and Q2B-14 to Q2B-16 (SEP-0003): what the runner of TLC takes for an answer, and what it does not. It needs no
Java: what TLC said of ``Small.tla`` was recorded, without what is of the machine, and ``test_kernel_formal`` asks it again."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tomllib
from dataclasses import replace
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
sys.path.insert(0, str(ROOT / "tests" / "formal"))
import tlc  # noqa: E402
from tlc import APPROVED, INCONCLUSIVE, VIOLATED, Question, read  # noqa: E402

RECORDED = ROOT / "tests" / "fixtures" / "qualification" / "tlc"


def small(name: str, *, start: str = "{0}", top: int = 2, **asked) -> Question:
    return Question(name, (RECORDED / "Small.tla",), (("From", start), ("Top", str(top))), **asked)


SAMPLES = {q.name: (q, *answer) for q, *answer in (  # what was asked, how TLC ended, the verdict, what is broken, why it is no answer
    (small("whole", invariants=("Small",)), 0, APPROVED, None, None),
    (small("broken", invariants=("Small", "Below")), 12, VIOLATED, "Below", None),
    (small("broken-at-first", invariants=("NotZero",)), 12, VIOLATED, "NotZero", None),
    (small("progress", properties=("GetsThere",), spec="Fair"), 0, APPROVED, None, None),
    (small("progress-stops", properties=("GetsThere",)), 13, VIOLATED, "GetsThere", None),
    (small("progress-loops", properties=("Rests",), spec="Loop"), 13, VIOLATED, "Rests", None),
    (small("progress-of-two", properties=("GetsThere", "Returns"), spec="Fair"), 13, INCONCLUSIVE, None, "is asked alone"),
    (small("progress-and-more", invariants=("Small",), properties=("GetsThere",)), 13, INCONCLUSIVE, None, "is asked alone"),
    (small("progress-back", properties=("Back",), spec="Fair"), 13, VIOLATED, "Back", None),
    (small("progress-with-a-view", properties=("Back",), spec="Fair", view="Hide"), 0, INCONCLUSIVE, None, "may be cut off"),
    (small("progress-with-a-constraint", properties=("Back",), spec="Fair", action_constraint="Cut"), 0, INCONCLUSIVE, None, "may be cut off"),
    (small("nothing-asked"), 0, INCONCLUSIVE, None, "nothing was asked"),
    (small("nobody", start="{}", invariants=("Small",)), 0, INCONCLUSIVE, None, "there is no state"),
    (small("deadlock", invariants=("Small",), spec="Stops"), 11, INCONCLUSIVE, None, "Deadlock reached."),
    (small("no-such-property", invariants=("Smal",)), 151, INCONCLUSIVE, None, "is not defined in the specification."),
    (small("assumption", top=0, invariants=("Small",)), 10, INCONCLUSIVE, None, "Assumption line"))}
ANSWERS = [name for name, (_, _, verdict, *_) in SAMPLES.items() if verdict != INCONCLUSIVE]


def said(name: str) -> str:
    return (RECORDED / f"{name}.txt").read_text(encoding="utf-8")


def why(question: Question, out: str, code: int) -> str:
    answer = read(question, out, code)
    assert answer.verdict == INCONCLUSIVE and answer.broken is None and not answer.trace, answer
    return answer.why


# --- Q2B-07 · the verdict --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", SAMPLES)
def test_q2b_07_what_tlc_said_is_read_for_what_it_proves(name):
    question, code, verdict, broken, reason = SAMPLES[name]
    answer = read(question, said(name), code)
    assert (answer.verdict, answer.broken) == (verdict, broken), answer.why
    assert (reason or "") in (answer.why or "") and bool(answer.why) == (verdict == INCONCLUSIVE)
    assert bool(answer.trace) == (verdict == VIOLATED)


def test_q2b_07_the_sequence_and_the_counts_are_read():
    answer = read(SAMPLES["broken"][0], said("broken"), 12)
    assert [step.state for step in answer.trace] == [
        {"n": 0, "seen": frozenset()}, {"n": 1, "seen": frozenset({0})}, {"n": 2, "seen": frozenset({0, 1})}]
    assert [step.action.split()[0] for step in answer.trace] == ["<Initial", "<Up", "<Up"]
    assert read(SAMPLES["whole"][0], said("whole"), 0).counts == {
        "generated": 6, "distinct": 3, "queue": 0, "collision": {"optimistic": "4.9E-19"}}
    assert [step.state["n"] for step in read(SAMPLES["broken-at-first"][0], said("broken-at-first"), 12).trace] == [0]


@pytest.mark.parametrize("name", SAMPLES)
def test_q2b_07_an_output_that_was_cut_is_no_answer(name):
    question, code, *_ = SAMPLES[name]
    lines = said(name).rstrip("\n").splitlines(keepends=True)
    assert lines[-1].startswith("Finished in ")
    for n in range(len(lines)):
        why(question, "".join(lines[:n]), code)


@pytest.mark.parametrize("name", ANSWERS)
def test_q2b_07_how_it_ended_has_to_agree_with_what_it_said(name):
    question, code, verdict, *_ = SAMPLES[name]
    for other in ((1, 12, -9) if verdict == APPROVED else (0,)):
        why(question, said(name), other)


def test_q2b_07_a_search_that_is_not_whole_is_no_approval():
    question, out = SAMPLES["whole"][0], said("whole")
    assert why(question, out.replace(" 0 states left", " 1,204 states left"), 0) == "there were states left to look at"
    assert why(question, re.sub(r"(?m)^6 states generated.*\n", "", out), 0) == "there were states left to look at"
    assert "is complete" in why(question, out.replace(tlc.DONE, "Model checking is over."), 0)
    assert why(question, out.replace(tlc.DONE, "Error: something new\n" + tlc.DONE), 0).startswith("something new")
    assert "end" in why(question, "", 0) and "end" in why(question, "a line that nobody knows\n", 0)


def test_q2b_07_a_violation_is_only_of_what_was_asked():
    asked, out = SAMPLES["broken"][0], said("broken")
    assert why(replace(asked, invariants=("Small",)), out, 12) == "it is Below that is violated, and it was not asked"
    stops = said("progress-stops")
    assert "none was asked" in why(replace(asked, invariants=("Small",)), stops, 13)
    for more in ({"properties": ("GetsThere", "Returns")}, {"invariants": ("Small",)}):
        assert "is asked alone" in why(replace(SAMPLES["progress-stops"][0], **more), stops, 13)


def test_r131_01_progress_is_not_asked_of_a_graph_that_may_be_cut():
    """TLC finds nothing in what it was left to look at, and says that it is complete. Invariants may still be asked so."""
    for name in ("progress-with-a-view", "progress-with-a-constraint"):
        question, out = SAMPLES[name][0], said(name)
        assert tlc.DONE in out and " 0 states left" in out and SAMPLES["progress-back"][2] == VIOLATED
        assert "may be cut off" in why(question, out, 0)
    for more in ({"view": "Hide"}, {"action_constraint": "Cut"}):
        assert "may be cut off" in why(replace(SAMPLES["progress"][0], **more), said("progress"), 0)
        assert read(replace(SAMPLES["whole"][0], **more), said("whole"), 0).verdict == APPROVED


def test_q2b_07_a_violation_without_a_sequence_is_no_answer():
    asked, out = SAMPLES["broken"][0], said("broken")
    for spoiled in (re.sub(r"(?s)State 1:.*?(?=\d+ states generated)", "", out), re.sub(r"(?s)State 2:.*?(?=State 3)", "", out),
                    out.replace("n = 2", "n = 2 $"), out.replace("seen = {0}", "seen = {0")):
        assert spoiled != out and "sequence that cannot be read" in why(asked, spoiled, 12)
    for spoiled in (out.replace("/\\ n = 1\n", ""), out.replace("/\\ n = 1\n", "/\\ n = 1\n/\\ n = 9\n")):  # R131-02
        assert spoiled != out and "the same variables, each one once" in why(asked, spoiled, 12)
    stops = said("progress-stops")
    assert "for ever" in why(SAMPLES["progress-stops"][0], re.sub(r"State \d+: Stuttering\n", "", stops), 13)


def test_q2b_08_a_property_is_not_accepted_without_what_violates_it():
    whole, broken = (read(SAMPLES[name][0], said(name), SAMPLES[name][1]) for name in ("whole", "broken"))
    question = SAMPLES["whole"][0]
    assert tlc.unproven(whole, question, []) == tlc.unproven(whole, question, [broken, whole]) == ["Small"]
    assert tlc.unproven(whole, question, [replace(broken, broken="Small")]) == []
    assert tlc.unproven(replace(whole, verdict=INCONCLUSIVE), question, [replace(broken, broken="Small")]) == ["Small"]


def test_q2b_06_a_value_is_read_whole_and_with_its_sort():
    read_ = tlc.value('<<FALSE, 0, "", {}, <<>>, {1, -2}, [a |-> TRUE,\n   b |-> <<"x\\"y", "FALSE">>]>>')
    assert repr(read_[:3]) == "(False, 0, '')" and read_[3:] == (frozenset(), (), frozenset({1, -2}), {"a": True, "b": ('x"y', "FALSE")})
    for text in ("", '"', "a", "1 2", "- 1", "1.5", "<<1", "<<1,>>", "{1 2}", "[a |-> ]", "[|-> 1]", "(1 :> 2)", "TRUEX", "<<1 $>>"):
        with pytest.raises(ValueError):
            tlc.value(text)


# --- Q2B-06, Q2B-09, Q2B-15 · one execution ----------------------------------------------------------------------------------

@pytest.fixture
def java(tmp_path, monkeypatch):
    """A Java that says what it is told to, and a .jar that the runner takes for its own."""
    jar, log = tmp_path / "tool.jar", tmp_path / "log"
    jar.write_bytes(b"the tool")
    monkeypatch.setattr(tlc, "SHA256", hashlib.sha256(b"the tool").hexdigest())

    def made(name: str = "whole", *, first: str = ":"):
        program = tmp_path / "java"
        program.write_text(f'#!/bin/sh\n[ "$1" = -version ] && {{ echo \'openjdk version "21.0.1"\' >&2; exit 0; }}\n'
                           f'echo "$PWD $*" >> "{log}"\n{first}\ncat "{RECORDED / (name + ".txt")}"\nexit {SAMPLES[name][1]}\n')
        program.chmod(0o755)
        tlc.told.cache_clear()
        return {"jar": jar, "java": str(program)}
    made.log = log
    return made


def test_q2b_06_the_jar_is_run_in_a_folder_of_its_own(java):
    for _ in range(2):
        assert tlc.ask(SAMPLES["whole"][0], **java()).verdict == APPROVED
    ran = java.log.read_text().splitlines()
    folders = [line.split()[0] for line in ran]
    assert len({*folders}) == 2 and all(f"-Djava.io.tmpdir={folder} " in line for folder, line in zip(folders, ran))
    assert all("-workers 1 " in line and "-Xmx1g" in line for line in ran) and not any(map(os.path.exists, folders))


def test_q2b_06_what_the_machine_adds_to_java_is_left_out(java, monkeypatch):
    for name in tlc.AMBIENT:
        monkeypatch.setenv(name, "-Xmx9g")
    known = java(first="env | grep -c Xmx9g >> " + str(java.log))
    assert tlc.ask(SAMPLES["whole"][0], **known).verdict == APPROVED
    assert java.log.read_text().splitlines()[-1] == "0"


def test_q2b_15_another_jar_or_none_is_not_run(java, tmp_path):
    known = java()
    known["jar"].write_bytes(b"another tool")
    answer = tlc.ask(SAMPLES["whole"][0], **known)
    assert answer.verdict == INCONCLUSIVE and "is not that of 1.7.4" in answer.why
    known["jar"].unlink()
    answer = tlc.ask(SAMPLES["whole"][0], **known)
    assert answer.verdict == INCONCLUSIVE and answer.why == "tool.jar is not there, or cannot be used"
    assert not java.log.exists() and answer.manifest["tool_sha256"] is None


def test_q2b_15_no_java_no_time_and_no_answer_are_inconclusive(java, tmp_path):
    question, known = SAMPLES["whole"][0], java()
    answer = tlc.ask(question, known["jar"], java=str(tmp_path / "no-java"))
    assert (answer.verdict, answer.why, answer.manifest["java"]) == (INCONCLUSIVE, "no-java is not there, or cannot be used", None)
    answer = tlc.ask(replace(question, seconds=0.2), **java(first="exec sleep 20"))
    assert (answer.verdict, answer.why) == (INCONCLUSIVE, "more than 0.2 s") and answer.manifest["limits"]["seconds"] == 0.2
    assert tlc.ask(question, **java(first="exit 0")).verdict == INCONCLUSIVE
    assert tlc.ask(replace(question, modules=(tmp_path / "Gone.tla",)), **java()).why == "Gone.tla is not there, or cannot be used"


def test_q2b_09_the_manifest_says_of_what_the_answer_is(java, tmp_path):
    question = replace(SAMPLES["broken"][0], hypotheses=("it goes on",))
    answer = tlc.ask(question, **java("broken"))
    manifest = json.loads(tlc.keep(answer, tmp_path).read_text())
    assert (tmp_path / "Small-broken.json").is_file()
    assert {k: manifest[k] for k in ("verdict", "broken", "why", "exit", "java", "hypotheses", "properties")} == {
        "verdict": VIOLATED, "broken": "Below", "why": None, "exit": 12, "java": "21.0.1", "hypotheses": ["it goes on"],
        "properties": ["Small", "Below"]}
    assert manifest["tool_sha256"] == tlc.SHA256 and re.fullmatch(r"[0-9a-f]{40}", manifest["commit"])
    assert manifest["counts"] == {"generated": 4, "distinct": 3, "queue": 0} and manifest["seconds"] >= 0
    assert "Error: Invariant Below is violated." in manifest["said"] and r"/\ seen = {0, 1}" in manifest["said"]
    assert manifest["limits"] == {"seconds": 60, "heap": "1g", "workers": 1} and manifest["command"][0] == "java"
    assert tlc.differs(manifest, question) == []
    whole = tlc.ask(SAMPLES["whole"][0], **java()).manifest
    assert whole["counts"]["collision"] == {"optimistic": "4.9E-19"}


def test_q2b_09_a_manifest_is_not_written_over_by_that_of_another_question(java, tmp_path):
    """Two models may have a question of the same name: each one keeps its manifest."""
    question, folder, model = SAMPLES["whole"][0], tmp_path / "manifests", tmp_path / "Other.tla"
    folder.mkdir()
    model.write_bytes(question.modules[0].read_bytes())
    first, again, other = (tlc.ask(q, **java()) for q in (question, question, replace(question, modules=(model,))))
    assert tlc.keep(first, folder) == tlc.keep(again, folder) != tlc.keep(other, folder)
    assert sorted(f.name for f in folder.iterdir()) == ["Other-whole.json", "Small-whole.json"]
    kept = (folder / "Small-whole.json").read_bytes()
    for same in ({"invariants": ("Below",)}, {"name": "whole?"}):  # one file for two questions
        with pytest.raises(ValueError, match="Small-whole.json is of another question"):
            tlc.keep(tlc.ask(replace(question, **same), **java()), folder)
    assert (folder / "Small-whole.json").read_bytes() == kept


def test_q2b_15_a_manifest_of_another_model_or_configuration_is_told(java, tmp_path):
    question = SAMPLES["whole"][0]
    model = tmp_path / "Small.tla"
    model.write_bytes(question.modules[0].read_bytes() + b"\n")
    manifest = tlc.ask(question, **java()).manifest
    changed = tlc.ask(replace(question, modules=(model,)), **java()).manifest
    assert manifest["modules"] != changed["modules"]
    assert tlc.differs(changed, question) == ["modules"]
    more = replace(question, constants=(("From", "{0}"), ("Top", "3")))
    assert tlc.ask(more, **java()).manifest["config_sha256"] != manifest["config_sha256"]
    assert tlc.differs(manifest, more) == ["config_sha256"]
    assert tlc.differs(manifest, replace(question, invariants=("Below",))) == ["config_sha256", "properties"]
    assert tlc.differs(manifest, replace(question, hypotheses=("x",))) == ["hypotheses"]
    assert tlc.differs({**manifest, "tool_sha256": "0"}, question) == ["tool_sha256"]


def test_q2b_09_nothing_of_the_machine_is_kept(java, tmp_path):
    noise = f"echo 'Parsing file {tmp_path}/x.tla'; echo \"Error: $PWD/run.cfg cannot be read\"; echo 'Finished in 1s'; exit 1"
    answer = tlc.ask(SAMPLES["whole"][0], **java(first=noise))
    assert answer.manifest["why"] == "./run.cfg cannot be read"
    kept = [json.dumps(answer.manifest), *(f.read_text(encoding="utf-8") for f in RECORDED.iterdir()),
            json.dumps(tlc.ask(SAMPLES["whole"][0], **java()).manifest)]
    for text in kept:
        assert str(tmp_path) not in text and str(Path.home()) not in text
        assert not re.search(r"/tmp|/home|/Users|pid:|cores|heap and|amd64|x86_64", text)


# --- Q2B-14, Q2B-15 · the gate -----------------------------------------------------------------------------------------------

def session(*args: str, path: str | None = None, **env: str) -> subprocess.CompletedProcess:
    kept = {k: v for k, v in os.environ.items() if not k.startswith(("SAWE_", "PYTEST_"))}
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-rs", "-p", "no:cacheprovider", *args], cwd=ROOT, text=True,
                          capture_output=True, env={**kept, **env, **({"PATH": path} if path is not None else {})})


FORMAL = "tests/test_kernel_formal.py"


def test_q2b_14_the_gate_is_skipped_only_when_it_is_not_required(tmp_path):
    jar = tmp_path / "tla2tools.jar"
    jar.write_bytes(b"another tool")
    skipped = session(FORMAL, SAWE_TLC_JAR=str(jar))
    assert skipped.returncode == 0 and re.search(r"^\d+ skipped in", skipped.stdout, re.M), skipped.stdout[-500:]
    assert "nothing was proven" in skipped.stdout
    one = f"{FORMAL}::test_q2b_05_a_domain_that_repeats_an_uncertain_attempt_is_found"
    for env in ({}, {"SAWE_TLC_JAR": str(tmp_path / "none.jar")}, {"SAWE_TLC_JAR": str(jar)}):
        failed = session(one, SAWE_REQUIRE_TLC="1", **env)
        assert failed.returncode == 1 and "1 failed" in failed.stdout, failed.stdout[-500:]


def test_q2b_14_the_job_asks_it_of_every_push_with_the_jar_that_is_pinned():
    ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert "paths" not in ci.split("jobs:")[0]
    job = re.search(r"(?ms)^  formal:\n(.*?)(?=^  \w+:\n)", ci)[1]
    assert re.search(r"^    timeout-minutes: 10$", job, re.M) and "continue-on-error" not in job and "\n    if:" not in job
    assert f"releases/download/v{tlc.VERSION}/tla2tools.jar" in job and "java-version: '21'" in job
    assert re.search(rf"^      TLC_SHA256: {tlc.SHA256}$", job, re.M)
    steps = re.split(r"^      - ", job, flags=re.M)
    [cache], [check], [ask] = ([n for n, s in enumerate(steps) if text in s] for text in ("actions/cache@", "sha256sum -c", "-m pytest"))
    assert cache < check < ask and "if:" not in steps[check] + steps[ask]  # what came from the cache is checked too
    assert re.findall(r"^          path: (.*)$", steps[cache], re.M) == ["${{ runner.temp }}/tla2tools.jar"]
    assert "SAWE_REQUIRE_TLC=1 " in steps[ask] and FORMAL in steps[ask] and "tests/test_tlc.py" in steps[ask]
    assert "needs: [tests, formal]" in ci.split("\n  package:\n", 1)[1]


# --- Q2B-16 · what is installed, and the base suite ----------------------------------------------------------------------------

def test_q2b_16_the_wheel_has_no_model_and_nothing_that_runs_knows_the_tools():
    """Only what is in ``src`` goes in the wheel. The job ``package`` asks it of the wheel that it built."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["tool"]["setuptools"]["packages"] == {"find": {"where": ["src"]}}
    assert project["tool"]["setuptools"]["package-data"] == {"*": ["rules/*.clp", "machines/*.jsonc"]}
    files = [f for f in (ROOT / "src").rglob("*") if f.is_file() and "__pycache__" not in f.parts]
    assert files and not [f for f in files if f.suffix in (".tla", ".cfg", ".jar")]
    assert not [f for f in files if f.suffix == ".py" and re.search(r"\b(tlc|tla2tools|z3|java)\b", f.read_text(encoding="utf-8"), re.I)]
    assert not re.search(r"z3|tla", json.dumps([project["project"], project["build-system"]]))
    package = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8").split("\n  package:\n", 1)[1]
    assert re.search(r"zipfile -l dist/\*\.whl", package) and "(tla|cfg|jar)" in package


def test_q2b_16_the_base_suite_needs_no_java(tmp_path):
    """No other test runs it, and those of this batch pass where there is none: the ones that need it say that they did not run."""
    runs = {f.name for f in (ROOT / "tests").rglob("*.py") if re.search(r"\bjava\b", f.read_text(encoding="utf-8"))}
    assert runs == {"tlc.py", "test_tlc.py", "test_kernel_formal.py"}
    for name in ("sh", "cat", "env", "git", "grep", "sleep"):
        (tmp_path / name).symlink_to(shutil.which(name))
    assert shutil.which("java", path=str(tmp_path)) is None
    done = session("tests/test_kernel_steps.py", FORMAL, "tests/test_tlc.py", "-k", "not q2_10 and not q2b_14 and not q2b_16",
                   path=str(tmp_path))
    assert done.returncode == 0 and "nothing was proven" in done.stdout, done.stdout[-800:]
