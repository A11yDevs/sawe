"""S-3a: the planning IR v1, validated before every rendering, and the PDDL rendered from it alone (S3A-01..S3A-11).

The oracle of the bytes is the renderer of ``main@58d36dc``, frozen in ``planning_render_main``; ``conftest`` compares
every rendering of the planning suites with it (S3A-03), and the golden fixtures fix the three stable cases.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import inspect
import json
import os
import random
import stat
import textwrap
from pathlib import Path

import pytest

from conftest import SWEEP
from sawe import planning, planning_ir
from test_planning import HUMAN, LAMP, Documents, Software, facts, lamp_catalog, needs_opa
from test_planning_basis import CAPABILITIES, qualified_case

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = Path(__file__).parent / "fixtures/planning/golden"
CASES = ("documents-validated", "documents-export", "software-reassessment",
         "software-v2-reassessment", "software-v2-correction")
STABLE = {"documents-validated": ("721209acbdce", "6ad1464c7300"), "documents-export": ("721209acbdce", "6bc8b1daa82f"),
          "software-reassessment": ("675d50fd2bb0", "a022d696cffd"),
          "software-v2-reassessment": ("d6cd6ed7d53e", "04702f8b7515"),
          "software-v2-correction": ("d6cd6ed7d53e", "e8828873c8df")}


def lamp(**how):
    built = planning.catalog(lamp_catalog(), LAMP, capabilities=CAPABILITIES)
    return planning.plan(built, facts(), human=HUMAN, **how)


def pair(result):
    return result["model"]["domain"], result["model"]["problem"]


def without_opa(name):
    import shutil
    return name.startswith("software") and not os.environ.get("SAWE_REQUIRE_OPA") and shutil.which("opa") is None


def case(name, tmp_path, capsys, *extra):
    if without_opa(name):
        pytest.skip("opa is not installed")
    import test_planning_basis as basis
    original = basis.Documents.plan, basis.Software.plan
    basis.Documents.plan = lambda self, *a, **k: original[0](self, *a, *extra, **k)
    basis.Software.plan = lambda self, *a, **k: original[1](self, *a, *extra, **k)
    try:
        return qualified_case(name, tmp_path, capsys)
    finally:
        basis.Documents.plan, basis.Software.plan = original


# --- S3A-01 · Part 0 -----------------------------------------------------------------------------------------------

def test_s3a_01_the_s1b3_is_in_main_and_its_decisions_ratified():
    page = (ROOT / "docs/architecture/f06-planning-shadow.md").read_text()
    section = page.split('<a id="s1b3"></a>', 1)[1].split("<a id=", 1)[0]
    assert "Em `main` desde [#82]" in section and "pendente de ratificação" not in section
    assert section.count("ratificada pelo mantenedor no merge da #82") == 6
    assert "S-1b3, em `main` desde [#82]" in (ROOT / "docs/architecture/roadmap.md").read_text()


# --- S3A-02 · the PDDL is rendered from the IR alone ----------------------------------------------------------------

def test_s3a_02_plan_renders_only_through_the_ir():
    calls = {f"{n.func.value.id}.{n.func.attr}" for n in ast.walk(ast.parse(textwrap.dedent(inspect.getsource(planning.plan))))
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name)}
    assert {"planning_ir.render_domain", "planning_ir.render_problem", "planning_ir.validate"} <= calls
    text = (ROOT / "src/sawe/planning.py").read_text()
    assert "(define (domain" not in text and "(define (problem" not in text
    assert not hasattr(planning, "_render_domain") and not hasattr(planning, "_render_problem")
    assert not hasattr(planning, "_proof")  # one ``_proof``, in planning_ir
    assert planning.symbol is planning_ir.symbol


# --- S3A-03 · parity with main --------------------------------------------------------------------------------------

def test_s3a_03_every_rendering_is_the_pddl_main_rendered(tmp_path, capsys):
    before = dict(SWEEP)
    lamp(goal="inspected")
    Documents(tmp_path, capsys).plan("--goal", "validated")
    assert SWEEP["domains"] > before["domains"] and SWEEP["problems"] > before["problems"]  # the sweep compared them


def test_s3a_03_the_effects_keep_the_order_of_the_catalog():
    """``catalog()`` gives them sorted; the IR keeps whatever order the catalog has, as main's renderer did."""
    from types import SimpleNamespace
    import planning_render_main as main_renderer
    action = SimpleNamespace(name="act", effects=(("zeta", True), ("alpha", False), ("mid", None)))
    built = SimpleNamespace(id="lamp.order", version=1, actions=(action,))
    requirements, vocabulary = {"act": {"alpha": True}}, ["alpha", "mid", "zeta"]
    domain = planning_ir.domain_ir(built, requirements, vocabulary)
    assert [e["fact"] for e in domain["actions"][0]["effects"]] == ["zeta", "alpha", "mid"]
    assert planning_ir.render_domain(domain) == main_renderer.render_domain(built, requirements, vocabulary)


# --- S3A-04 · each refusal of validate ------------------------------------------------------------------------------

REFUSALS = {
    "ir_version": lambda d, p: d.update(version=2),
    "symbol_not_bijective": lambda d, p: d["facts"].append(dict(d["facts"][0])),
    "parameters_unsupported": lambda d, p: d["actions"][0]["parameters"].append({"name": "?x", "type": "t"}),
    "undeclared_fact": lambda d, p: d["actions"][0]["effects"].append({"fact": "ghost", "value": True}),
    "fact_value": lambda d, p: d["actions"][0]["requires"].append({"fact": d["facts"][0]["id"], "value": None}),
    "domain_mismatch": lambda d, p: p.update(domain="other-v1"),
    "init_not_exclusive": lambda d, p: p["init"].append(dict(p["init"][0], value=not p["init"][0]["value"])),
    "undeclared_action": lambda d, p: p["allowed"].append("ghost"),
}


@pytest.mark.parametrize("code", sorted(REFUSALS))
def test_s3a_04_validate_refuses_each_unsound_ir(code):
    domain, problem = pair(lamp())
    planning_ir.validate(domain, problem)
    d, p = copy.deepcopy(domain), copy.deepcopy(problem)
    REFUSALS[code](d, p)
    with pytest.raises(planning_ir.IRError) as refused:
        planning_ir.validate(d, p)
    assert refused.value.code == code and refused.value.path


def test_s3a_04_an_undeclared_fact_of_the_goal_and_two_actions_of_one_symbol_are_refused():
    domain, problem = pair(lamp())
    p = copy.deepcopy(problem)
    p["goal"]["facts"].append({"fact": "ghost", "value": True})
    with pytest.raises(planning_ir.IRError, match="ghost") as refused:
        planning_ir.validate(domain, p)
    assert (refused.value.code, refused.value.path) == ("undeclared_fact", "problem.goal")
    d = copy.deepcopy(domain)
    d["actions"].append(dict(d["actions"][0]))
    with pytest.raises(planning_ir.IRError) as refused:
        planning_ir.validate(d, problem)
    assert (refused.value.code, refused.value.path) == ("symbol_not_bijective", "domain.actions")


# --- S3A-05 · every rendering is validated --------------------------------------------------------------------------

def _refusing(monkeypatch):
    def refuse(domain, problem):
        raise planning_ir.IRError("ir_version", "domain", "refused by the test")
    monkeypatch.setattr(planning_ir, "validate", refuse)


def test_s3a_05_a_refusal_of_validate_is_invalid_model_in_any_catalog(tmp_path, capsys, monkeypatch):
    _refusing(monkeypatch)
    result = lamp()
    assert result["status"] == "invalid_model" and "pddl" not in result and "model" not in result
    assert result["reasons"] == [{"code": "ir_version", "path": "domain", "message": "refused by the test"}]
    docs = Documents(tmp_path, capsys).plan("--goal", "validated")
    assert docs["status"] == "invalid_model" and docs["reasons"][0]["code"] == "ir_version"


@needs_opa
def test_s3a_05_the_software_catalog_too(tmp_path, capsys, monkeypatch):
    from test_planning_basis import reassessment
    _refusing(monkeypatch)
    result = Software(tmp_path, capsys, reassessment()).plan()
    assert result["status"] == "invalid_model" and result["reasons"][0]["code"] == "ir_version"


# --- S3A-06, S3A-07 · the answer and the CLI ------------------------------------------------------------------------

def test_s3a_06_model_says_the_ir_and_its_digests_and_shows_its_parts_only_when_asked(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    plain, shown = docs.plan("--goal", "validated"), docs.plan("--goal", "validated", "--ir")
    assert set(plain["model"]) == {"ir", "domain_sha256", "problem_sha256"} and plain["model"]["ir"] == "sawe.planning-ir@1"
    assert set(shown["model"]) == {"ir", "domain_sha256", "problem_sha256", "domain", "problem"}
    for part in ("domain", "problem"):
        canonical = planning_ir.canonical(shown["model"][part])
        assert hashlib.sha256(canonical.encode()).hexdigest() == shown["model"][f"{part}_sha256"] == plain["model"][f"{part}_sha256"]
        assert canonical == json.dumps(shown["model"][part], sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def test_s3a_07_the_pddl_block_is_the_one_main_had(tmp_path, capsys):
    docs = Documents(tmp_path, capsys)
    assert set(docs.plan("--goal", "validated")["pddl"]) == {"domain_sha256", "problem_sha256"}
    assert set(docs.plan("--goal", "validated", "--pddl")["pddl"]) == {"domain", "problem", "domain_sha256", "problem_sha256"}
    assert "model" not in docs.plan("--goal", "validated", "--pddl")["pddl"]


# What main@58d36dc answered of the three stable cases, by key (see the PR: the answers themselves are equal but for
# a revision of a fixture source that changes between two runs of main itself).
MAIN_KEYS = {"documents": ['actions', 'blocked_at_snapshot', 'catalog', 'comparison', 'coverage', 'domain', 'goal', 'limits',
                           'observation', 'observation_basis', 'pddl', 'profile', 'reasons', 'search', 'shadow', 'snapshot',
                           'status', 'steps', 'work_unit']}


@pytest.mark.parametrize("name", CASES)
def test_s3a_07_the_answer_is_main_s_and_model(tmp_path, capsys, name):
    if without_opa(name):
        pytest.skip("opa is not installed")
    result = qualified_case(name, tmp_path, capsys)
    if name.startswith("documents"):
        assert sorted(k for k in result if k != "model") == MAIN_KEYS["documents"]
    assert set(result["pddl"]) == {"domain", "problem", "domain_sha256", "problem_sha256"}
    assert (result["pddl"]["domain_sha256"][:12], result["pddl"]["problem_sha256"][:12]) == STABLE[name]


# --- S3A-08 · golden ------------------------------------------------------------------------------------------------

@pytest.fixture
def golden(tmp_path):
    """A copy of the golden fixtures that cannot be written: a test that writes them fails."""
    copied = tmp_path / "golden"
    for file in GOLDEN.rglob("*"):
        if file.is_file() and file.suffix in (".pddl", ".json"):
            target = copied / file.relative_to(GOLDEN)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(file.read_bytes())
    for path in sorted(copied.rglob("*"), reverse=True) + [copied]:
        path.chmod(stat.S_IRUSR | (stat.S_IXUSR if path.is_dir() else 0))
    yield copied
    for path in [copied, *copied.rglob("*")]:
        path.chmod(stat.S_IRWXU)


@pytest.mark.parametrize("name", CASES)
def test_s3a_08_the_three_stable_cases_are_their_golden_bytes(tmp_path, capsys, golden, name):
    stamps = {f: f.stat().st_mtime_ns for f in GOLDEN.rglob("*") if f.is_file()}
    result = case(name, tmp_path / "work", capsys, "--ir")
    fixed = golden / name
    assert result["pddl"]["domain"] == (fixed / "domain.pddl").read_text(encoding="utf-8")
    assert result["pddl"]["problem"] == (fixed / "problem.pddl").read_text(encoding="utf-8")
    for part in ("domain", "problem"):
        assert planning_ir.canonical(result["model"][part]) == (fixed / f"{part}.ir.json").read_text(encoding="utf-8")
    digests = json.loads((golden / "digests.json").read_text())[name]
    assert digests["pddl"] == {k: result["pddl"][k] for k in ("domain_sha256", "problem_sha256")}
    assert digests["ir"] == {k: result["model"][k] for k in ("ir", "domain_sha256", "problem_sha256")}
    assert (digests["pddl"]["domain_sha256"][:12], digests["pddl"]["problem_sha256"][:12]) == STABLE[name]
    assert {f: f.stat().st_mtime_ns for f in GOLDEN.rglob("*") if f.is_file()} == stamps  # nothing was written


def test_s3a_08_only_the_script_writes_the_golden():
    for file in Path(__file__).parent.glob("test_*.py"):
        text = file.read_text()
        assert "fixtures/planning/golden" not in text or file.name == "test_planning_ir.py", file
    mine = Path(__file__).read_text()
    assert ".write_text(" not in mine.split("def golden(tmp_path):", 1)[0] and "regenerate" not in mine.split("def test_s3a_08_only", 1)[0]
    assert "write_text" in (GOLDEN / "regenerate.py").read_text()


# --- S3A-09 · determinism -------------------------------------------------------------------------------------------

def test_s3a_09_the_same_query_is_the_same_ir():
    first, second = lamp(goal="inspected"), lamp(goal="inspected")
    assert first["model"] == second["model"]
    domain = copy.deepcopy(first["model"]["domain"])
    rebuilt = {k: domain[k] for k in random.Random(9).sample(list(domain), len(domain))}  # another order of building
    assert planning_ir.canonical(rebuilt) == planning_ir.canonical(domain)
    assert planning_ir.digest(rebuilt) == first["model"]["domain_sha256"]


def test_s3a_09_the_order_of_the_registries_of_a_host_changes_nothing():
    from test_planning_binding import INSTALLED, VERSIONS, bound, shadow
    answers = {shadow(bindings=bound(installed=list(order), implementations=dict(sorted(VERSIONS.items(), reverse=r))))
               ["model"]["domain_sha256"] for r, order in ((False, sorted(INSTALLED)), (True, sorted(INSTALLED, reverse=True)))}
    assert answers == {shadow()["model"]["domain_sha256"]}


# --- S3A-10, S3A-11 · the kernel, and what did not change -----------------------------------------------------------

def test_s3a_10_planning_ir_imports_nothing_of_a_domain_or_of_the_other_slices():
    tree = ast.parse((ROOT / "src/sawe/planning_ir.py").read_text())
    imported = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert imported <= {"__future__", "hashlib", "json", "typing"}


# The rules and tables of the S-1b2, S-2b and S-1b3, as they are in main@58d36dc (SHA-256, first 16).
PINNED = {
    "src/sawe/reconciliation/rules/reconciliation.clp": "eeded7593dcac66c",
    "src/sawe_orca/rules/reconciliation.clp": "3151138da026a132",
    "src/sawe/planning_binding/rules/binding.clp": "b58549dc2b611145",
    "src/sawe/recovery/rules/recovery.clp": "d2f2f6b7ed9a7953",
    "tests/fixtures/reconciliation/tables.json": "8c6a3c612a9331cb",
    "tests/fixtures/binding/tables.json": "7b1d8b30cd8aa33f",
    "tests/fixtures/recovery/tables.json": "00dc2abe0e375942"}


def test_s3a_11_the_rules_and_tables_of_the_earlier_slices_are_main_s():
    assert {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()[:16] for name in PINNED} == PINNED
