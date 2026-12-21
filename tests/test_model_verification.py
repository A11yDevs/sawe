"""S-3b: the form of IR v1 checked before its content (R83-01), and the verification of an emitted model (table M).

S3B-01 to S3B-11. The real pairs are the golden of the S-3a; nothing here writes them.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import inspect
import itertools
import json
import random
import re
import textwrap
from pathlib import Path

import pytest

from sawe import planning_ir
from sawe.cli import COMMANDS, main
from test_planning import Documents, demo

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = Path(__file__).parent / "fixtures" / "planning" / "golden"  # read only: S3A-08 keeps the writer one
TABLE = json.loads((Path(__file__).parent / "fixtures/planning/model_verification.json").read_text())
CASES = ("documents-export", "documents-validated", "software-reassessment")
DIGESTS = json.loads((GOLDEN / "digests.json").read_text())


def pair(case="software-reassessment"):
    return (json.loads((GOLDEN / case / "domain.ir.json").read_text()),
            json.loads((GOLDEN / case / "problem.ir.json").read_text()))


def saved(case="software-reassessment", *, texts=True):
    """The answer of ``sawe plan --ir --pddl`` (or without ``--pddl``) of a golden case."""
    domain, problem = pair(case)
    pddl = dict(DIGESTS[case]["pddl"])
    if texts:
        pddl.update(domain=(GOLDEN / case / "domain.pddl").read_text(), problem=(GOLDEN / case / "problem.pddl").read_text())
    return {"status": "plan_found", "model": {"ir": planning_ir.REF, **{k: DIGESTS[case]["ir"][k]
                                                                       for k in ("domain_sha256", "problem_sha256")},
                                              "domain": domain, "problem": problem}, "pddl": pddl}


# --- S3B-01 · Part 0 -----------------------------------------------------------------------------------------------

def test_s3b_01_the_s3a_is_in_main_and_ratified_and_the_s3b_is_no_longer_typed_parameters():
    page = (ROOT / "docs/architecture/f06-planning-shadow.md").read_text()
    section = page.split('<a id="s3a"></a>', 1)[1].split("<a id=", 1)[0]
    assert "Em `main` desde [#83]" in section and "pendente de ratificação" not in section
    assert section.count("ratificada pelo mantenedor no merge da #83") == 5 and "D-S3b-1" in section
    roadmap = (ROOT / "docs/architecture/roadmap.md").read_text()
    assert "S-3a, em `main` desde [#83]" in roadmap and "S-3b (parâmetros tipados" not in roadmap


# --- S3B-02 · the 14 malformations of the prototype -----------------------------------------------------------------

MALFORMED = {
    "no facts": (lambda d, p: d.pop("facts"), "ir_form", "domain"),
    "extra key": (lambda d, p: d.update(extra=1), "ir_form", "domain"),
    "fact not object": (lambda d, p: d["facts"].__setitem__(0, "x"), "ir_form", "domain.facts[0]"),
    "symbol not of id": (lambda d, p: d["facts"][0].update(symbol="zz"), "symbol_mismatch", "domain.facts[0].symbol"),
    "effect value 'x'": (lambda d, p: d["actions"][0]["effects"][0].update(value="x"), "effect_value",
                         "domain.actions[0].effects[0].value"),
    "requires null": (lambda d, p: d["actions"][0]["requires"][0].update(value=None), "fact_value",
                      "domain.actions[0].requires[0].value"),
    "requirements typing": (lambda d, p: d.update(requirements=[":strips", ":typing"]), "ir_form", "domain.requirements"),
    "catalog version 0": (lambda d, p: d["catalog"].update(version=0), "ir_form", "domain.catalog.version"),
    "goal not object": (lambda d, p: p.update(goal=[]), "ir_form", "problem.goal"),
    "problem name": (lambda d, p: p.update(name="other"), "ir_form", "problem.name"),
    "init value null": (lambda d, p: p["init"][0].update(value=None), "fact_value", "problem.init[0].value"),
    "allowed not list": (lambda d, p: p.update(allowed="x"), "ir_form", "problem.allowed"),
    "version 2": (lambda d, p: d.update(version=2), "ir_version", "domain"),
    "parameters (v1)": (lambda d, p: d["actions"][0]["parameters"].append({"name": "?x", "type": "t"}),
                        "parameters_unsupported", "domain.actions.request_correction"),
}


@pytest.mark.parametrize("label", list(MALFORMED))
def test_s3b_02_each_malformation_is_refused_with_its_code_and_path(label):
    change, code, path = MALFORMED[label]
    domain, problem = pair()
    change(domain, problem)
    with pytest.raises(planning_ir.IRError) as refused:
        planning_ir.validate(domain, problem)
    assert (refused.value.code, refused.value.path) == (code, path)


# R84-01: the names and ids of the form, against the patterns of the specification. ``re`` is for the tests only:
# planning_ir itself may not import it (S3A-10).
NAME_PATTERN, ID_PATTERN = re.compile(r"[a-z][a-z0-9-]*"), re.compile(r"[a-z][a-z0-9_.-]{0,63}")


def _with_fact_id(found):
    domain, problem = pair()
    domain["facts"][0].update(id=found, symbol=planning_ir.symbol(found) if isinstance(found, str) else found)
    return domain, problem


def _with_name(found):
    domain, problem = pair()
    domain["name"], problem["domain"] = found, found
    problem["name"] = f"{found}-{planning_ir.symbol(problem['goal']['id'])}"
    return domain, problem


def _formed(domain, problem):
    try:
        planning_ir.check_form(domain, problem)
    except planning_ir.IRError as refused:
        return refused.code, refused.path
    return None


def test_s3b_02_names_are_those_of_the_patterns():
    # Edges, for an id (a fact renamed, with its symbol) and for a name (of the domain, and so of the problem).
    accepted_ids = ["a" * 64, "a.b-c_1", "a_b", "x"]
    refused = ["", "_x", "-x", "1x", "Xa", "a\n", "aé"]
    for found in accepted_ids:
        assert _formed(*_with_fact_id(found)) is None, found
    for found in ["a" * 65, *refused]:
        assert _formed(*_with_fact_id(found)) == ("ir_form", "domain.facts[0].id"), found
    for found in ["a" * 65, "a-b", "ab1-c"]:
        assert _formed(*_with_name(found)) is None, found
    for found in ["a_b", "a.b", *refused]:
        assert _formed(*_with_name(found)) == ("ir_form", "domain.name"), found
    # The patterns themselves, on thousands of texts whose alphabet and lengths are of the edges.
    alphabet = "abcxyzAZ0129_.-\né "
    rng, tried = random.Random(84), 0
    for _ in range(4000):
        size = rng.choice((0, 1, 2, 3, 8, 63, 64, 65, 66))
        text = "".join(rng.choice(alphabet if rng.random() < 0.3 else "abz09_.-") for _ in range(size))
        if text and rng.random() < 0.5:
            text = rng.choice("abz") + text[1:]
        for pattern, form in ((NAME_PATTERN, planning_ir._NAME), (ID_PATTERN, planning_ir._ID)):
            try:
                planning_ir._text(text, "x", form)
                got = True
            except planning_ir.IRError as exc:
                assert (exc.code, exc.path) == ("ir_form", "x")
                got = False
            assert got is bool(pattern.fullmatch(text)), (pattern.pattern, text)
            tried += 1
    assert tried == 8000


# --- S3B-03 · fail closed, everywhere -------------------------------------------------------------------------------

def _paths(node, at=()):
    if isinstance(node, dict):
        for key, value in node.items():
            yield (*at, key)
            yield from _paths(value, (*at, key))
    elif isinstance(node, list):
        for i, value in enumerate(node):
            yield (*at, i)
            yield from _paths(value, (*at, i))


def _changed(root, path, how):
    found = copy.deepcopy(root)
    parent = found
    for step in path[:-1]:
        parent = parent[step]
    if how == "delete":
        del parent[path[-1]]
    else:
        parent[path[-1]] = copy.deepcopy(how)
    return found


@pytest.mark.parametrize("part", ["domain", "problem"])
def test_s3b_03_no_malformation_leaks_another_exception(part):
    domain, problem = pair()
    root = domain if part == "domain" else problem
    tried = 0
    for path in _paths(root):
        for how in ("delete", None, 0, 1, True, "x", [], {}):
            changed = _changed(root, path, how)
            if changed == root:
                continue
            d, p = (changed, problem) if part == "domain" else (domain, changed)
            tried += 1
            try:
                planning_ir.validate(d, p)
            except planning_ir.IRError:
                continue
            planning_ir.render_problem(p, d), planning_ir.render_domain(d)  # passed: it renders
    assert tried > 300  # every key and index of the part, each deleted and given each wrong value


# --- S3B-04 · the codes of the S-3a, and the two that change --------------------------------------------------------

def test_s3b_04_the_tests_of_s3a_04_are_untouched():
    from test_planning_ir import REFUSALS, test_s3a_04_validate_refuses_each_unsound_ir as s3a_04
    assert sorted(REFUSALS) == ["domain_mismatch", "fact_value", "init_not_exclusive", "ir_version",
                                "parameters_unsupported", "symbol_not_bijective", "undeclared_action", "undeclared_fact"]
    source = inspect.getsource(s3a_04)
    assert "planning_ir.validate(d, p)" in source and "refused.value.code == code" in source


@pytest.mark.parametrize("where", ["init", "goal"])
def test_s3b_04_a_value_not_boolean_in_init_or_goal_is_fact_value(where):
    domain, problem = pair()
    facts = problem["init"] if where == "init" else problem["goal"]["facts"]
    facts[0]["value"] = "yes"  # was init_not_exclusive, and undeclared_fact, in the S-3a
    with pytest.raises(planning_ir.IRError) as refused:
        planning_ir.validate(domain, problem)
    assert (refused.value.code, refused.value.path) == ("fact_value", f"problem.{'init' if where == 'init' else 'goal.facts'}[0].value")


def test_s3b_04_a_problem_of_another_domain_is_still_domain_mismatch():
    domain, problem = pair()
    problem["domain"] = "other-v1"
    with pytest.raises(planning_ir.IRError) as refused:
        planning_ir.validate(domain, problem)
    assert refused.value.code == "domain_mismatch"


# --- S3B-05 · plan() did not change ---------------------------------------------------------------------------------

def test_s3b_05_validate_checks_the_form_before_it_reads_anything():
    body = ast.parse(textwrap.dedent(inspect.getsource(planning_ir.validate))).body[0].body
    statements = [s for s in body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
    first = statements[0]
    assert isinstance(first, ast.Expr) and isinstance(first.value, ast.Call) and first.value.func.id == "check_form"
    for statement in statements[1:]:
        assert "check_form" not in ast.unparse(statement)


def test_s3b_05_the_golden_are_those_of_main():
    pinned = {"documents-export": ("721209acbdce", "6bc8b1daa82f"), "documents-validated": ("721209acbdce", "6ad1464c7300"),
              "software-reassessment": ("675d50fd2bb0", "a022d696cffd")}
    for case, (domain, problem) in pinned.items():
        assert hashlib.sha256((GOLDEN / case / "domain.pddl").read_bytes()).hexdigest()[:12] == domain
        assert hashlib.sha256((GOLDEN / case / "problem.pddl").read_bytes()).hexdigest()[:12] == problem


# --- S3B-06, S3B-07 · verify, and table M ---------------------------------------------------------------------------

@pytest.mark.parametrize("case", CASES)
def test_s3b_06_each_golden_answer_is_verified(case):
    answer = planning_ir.verify(saved(case))
    assert (answer["status"], answer["row"]) == ("verified", "M06") and "code" not in answer and "path" not in answer
    assert answer["computed"] == {"model": {k: DIGESTS[case]["ir"][k] for k in ("domain_sha256", "problem_sha256")},
                                  "pddl": DIGESTS[case]["pddl"]}
    assert answer["facts"] == {"model": "present", "form": "ok", "ir_digests": "equal", "pddl": "equal"}
    assert "domain" not in json.dumps(answer["computed"]["model"]).replace("domain_sha256", "")  # no part of the IR


def test_s3b_07_the_table_has_one_row_for_each_of_its_36_combinations():
    assert len(TABLE["combinations"]) == 36
    rows = [(r[0], {k: list(v) for k, v in r[1].items()}, r[2], r[3]) for r in planning_ir.M_ROWS]
    assert rows == [(r["id"], r["when"], r["status"], r["code"]) for r in TABLE["rows"]]
    assert {k: list(v) for k, v in planning_ir.M_DIMS.items()} == TABLE["dims"]
    for combination in TABLE["combinations"]:
        facts = {k: combination[k] for k in TABLE["dims"]}
        assert planning_ir.row_of(facts) == (combination["row"], combination["status"], combination["code"])
    every = list(itertools.product(*planning_ir.M_DIMS.values()))
    assert sorted(every) == sorted(tuple(c[k] for k in TABLE["dims"]) for c in TABLE["combinations"])


def _tampered_pddl(s):
    s["pddl"]["problem"] = s["pddl"]["problem"].replace("(:init", "(:init ", 1)


def _shorter_allowed(s):
    s["model"]["problem"]["allowed"] = s["model"]["problem"]["allowed"][:-1]


def _no_ir_digests(s):
    for k in ("domain_sha256", "problem_sha256"):
        del s["model"][k]


def _without_ir(s):
    for k in ("domain", "problem"):
        del s["model"][k]


@pytest.mark.parametrize("change, expected", [
    (lambda s: None, {"status": "verified", "row": "M06",
                      "facts": {"model": "present", "form": "ok", "ir_digests": "equal", "pddl": "equal"}}),
    (_without_ir, {"status": "invalid", "row": "M01", "code": "model_missing",
                   "facts": {"model": "absent", "form": "ok", "ir_digests": "absent", "pddl": "absent"}}),
    (lambda s: (s.clear(), s.update({"status": "invalid_model", "reasons": [{"code": "unknown_goal"}]})),
     {"status": "invalid", "row": "M01", "code": "model_missing",
      "facts": {"model": "absent", "form": "ok", "ir_digests": "absent", "pddl": "absent"}}),
    (lambda s: s["model"].update(ir="sawe.planning-ir@2"),
     {"status": "invalid", "row": "M02", "code": "ir_version", "path": "model.ir",
      "facts": {"model": "present", "form": "refused", "ir_digests": "absent", "pddl": "absent"}}),
    (lambda s: s["model"]["domain"]["facts"][0].update(symbol="zz"),
     {"status": "invalid", "row": "M02", "code": "symbol_mismatch", "path": "domain.facts[0].symbol",
      "facts": {"model": "present", "form": "refused", "ir_digests": "absent", "pddl": "absent"}}),
    (_shorter_allowed, {"status": "mismatch", "row": "M03", "code": "ir_digest",
                        "facts": {"model": "present", "form": "ok", "ir_digests": "differ", "pddl": "differ"}}),
    (_tampered_pddl, {"status": "mismatch", "row": "M04", "code": "pddl",
                      "facts": {"model": "present", "form": "ok", "ir_digests": "equal", "pddl": "differ"}}),
    (_no_ir_digests, {"status": "incomplete", "row": "M05", "code": "ir_digest_absent",
                      "facts": {"model": "present", "form": "ok", "ir_digests": "absent", "pddl": "equal"}}),
    (lambda s: s.pop("pddl"), {"status": "verified", "row": "M06",
                               "facts": {"model": "present", "form": "ok", "ir_digests": "equal", "pddl": "absent"}}),
])
def test_s3b_07_each_row_on_a_real_answer(change, expected):
    answer = saved()
    change(answer)
    found = planning_ir.verify(answer)
    assert {k: found[k] for k in ("status", "row", "code", "path", "facts") if k in found} == expected
    assert ("computed" in found) is (expected["facts"]["form"] == "ok" and expected["facts"]["model"] == "present")


def test_s3b_07_a_tampered_pddl_with_its_original_digest_is_still_a_mismatch():
    answer = saved()
    _tampered_pddl(answer)  # the text changed, its digest is the one emitted
    assert planning_ir.verify(answer)["row"] == "M04"
    answer = saved(texts=False)
    answer["pddl"]["problem_sha256"] = "0" * 64
    assert planning_ir.verify(answer)["row"] == "M04"


# --- S3B-08, S3B-09 · the command -----------------------------------------------------------------------------------

def _compositions(tmp_path):
    from sawe_orca.runtime import OrcaRuntime
    return {"core": [], "software": [OrcaRuntime()], "documents": [demo.DocumentsHost()]}


def _verify(tmp_path, capsys, monkeypatch, file, runtimes=()):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    config, state = tmp_path / "no-config", tmp_path / "no-state"
    code = main(["model", "verify", str(file), "--config-dir", str(config), "--state-dir", str(state)], runtimes=list(runtimes))
    out = capsys.readouterr()
    assert not config.exists() and not state.exists()  # nothing was opened, nothing was written
    return code, json.loads(out.out), out


def test_s3b_08_model_verify_is_a_command_of_every_composition(tmp_path, capsys, monkeypatch):
    assert "model" in COMMANDS
    file = tmp_path / "answer.json"
    file.write_text(json.dumps(saved()))
    for name, runtimes in _compositions(tmp_path).items():
        code, answer, _ = _verify(tmp_path, capsys, monkeypatch, file, runtimes)
        assert (code, answer["row"]) == (0, "M06"), name


@pytest.mark.parametrize("change, row", [(_without_ir, "M01"), (lambda s: s["model"].update(ir="sawe.planning-ir@2"), "M02"),
                                         (_shorter_allowed, "M03"), (_tampered_pddl, "M04"), (_no_ir_digests, "M05")])
def test_s3b_08_anything_but_verified_ends_with_1(tmp_path, capsys, monkeypatch, change, row):
    answer = saved()
    change(answer)
    file = tmp_path / "answer.json"
    file.write_text(json.dumps(answer))
    code, told, _ = _verify(tmp_path, capsys, monkeypatch, file)
    assert (code, told["row"]) == (1, row)


@pytest.mark.parametrize("extra", [("--pddl",), ()])
def test_s3b_08_what_sawe_plan_ir_emits_is_verified(tmp_path, capsys, monkeypatch, extra):
    docs = Documents(tmp_path / "docs", capsys)
    emitted = docs.plan("--goal", "validated", "--ir", *extra)
    file = tmp_path / "plan.json"
    file.write_text(json.dumps(emitted))
    code, told, _ = _verify(tmp_path, capsys, monkeypatch, file, [demo.DocumentsHost()])
    assert (code, told["status"]) == (0, "verified")
    assert told["facts"]["pddl"] == "equal"  # by its texts and digests, or by its digests alone


@pytest.mark.parametrize("content", [b"{not json SECRET-MARKER", b'{"model": NaN, "x": "SECRET-MARKER"}',
                                     b'["SECRET-MARKER"]', b"\xff\xfe SECRET-MARKER"])
def test_s3b_09_what_is_not_a_json_object_is_an_error_told_without_its_content(tmp_path, capsys, monkeypatch, content):
    file = tmp_path / "answer.json"
    file.write_bytes(content)
    code, told, out = _verify(tmp_path, capsys, monkeypatch, file)
    assert code == 1 and told["status"] == "error" and "Traceback" not in out.out + out.err
    assert "SECRET-MARKER" not in out.out + out.err


# --- S3B-10, S3B-11 -------------------------------------------------------------------------------------------------

def test_s3b_10_planning_ir_imports_nothing_of_a_domain():
    tree = ast.parse((ROOT / "src/sawe/planning_ir.py").read_text())
    imported = {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert imported <= {"__future__", "hashlib", "json", "typing"}


def test_s3b_11_verify_reads_nothing_of_a_host():
    function = ast.parse(textwrap.dedent(inspect.getsource(planning_ir.verify))).body[0]
    function.body = function.body[1:]  # without its docstring
    code = ast.unparse(function)
    for word in ("journal", "catalog(", "profile", "plan(", "open(", "Path"):
        assert word not in code, word
