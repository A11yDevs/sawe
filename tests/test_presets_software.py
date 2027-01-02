"""The three distributed presets and the workflows they choose (P1, PR-05 to PR-11)."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from acp_fixtures import H2, PR, REPO, PullRequest, finding
from orca_fixtures import needs_opa
from sawe import planning, presets
from sawe.profile import load_profile
from sawe_orca.runtime import OrcaRuntime
from test_documents import demo
from test_planning_basis import reassessment
from test_plan_check import Asked, PLAN, CHECK, ended, steps

ROOT = Path(__file__).resolve().parents[1]
FULL, IMPACT = "dev.full-review@1", "dev.review-by-impact@1"
DOCS = "documents.checked-export@1"
SOFTWARE = "software-development"

CAPABILITIES = ("dispatch_developer", "dispatch_reviewer", "dispatch_architect", "publish_review")


def offered_software():
    return OrcaRuntime().presets


def put_profile(path: Path, preset: str, config: dict, name: str = "p") -> None:
    (path / "profiles").mkdir(parents=True, exist_ok=True)
    (path / "profiles" / f"{name}.json").write_text(json.dumps({
        "schema_version": 2, "name": name, "domain": SOFTWARE, "preset": preset, "config": config}), encoding="utf-8")


# --- PR-05 and PR-06 · the equivalence with the profiles that are distributed -------------------------------------------------------------

def test_pr05_each_distributed_profile_rewritten_with_the_impact_preset_is_the_same_configuration():
    offered = offered_software()
    for name in ("acessilia-observe", "acessilia-toolbox-observe"):
        old = load_profile(ROOT / f"integration/profiles/{name}.json")
        rewritten = replace(old, preset=IMPACT, config={
            "repository": old.config["repository"],
            "variants": {"conditions": old.config["variants"]["conditions"]},
        })
        resolved = presets.resolved(rewritten, offered, old.domain)
        assert resolved.config == old.config and resolved.preset == IMPACT


def test_pr06_new_profile_and_full_review_resolve_to_the_same_configuration():
    new = load_profile(ROOT / "src/sawe_orca/profiles/new.json")
    with_preset = replace(new, preset=FULL, config={"repository": new.config["repository"]})
    resolved = presets.resolved(with_preset, offered_software(), new.domain)
    assert resolved.config == new.config and new.config == {
        **resolved.config, "repository": new.config["repository"]}


def test_the_three_presets_have_the_open_and_required_points_of_the_specification():
    software = offered_software()
    common = {"repository", "issue", "integration_branches", "required_checks", "acp_validator",
              "acp_validator_python", "acp_role_types", "report_links", "finding_links", "operations.consumers"}
    assert set(software[FULL].open) == common and software[FULL].required == ("repository",)
    assert set(software[IMPACT].open) == common | {"variants.conditions"} and software[IMPACT].required == ("repository",)
    documents = demo.DocumentsHost().presets[DOCS]
    assert set(documents.open) == {"library", "operations.consumers"} and documents.required == ("library",)
    conditions = software[IMPACT].config["variants"]["conditions"]
    assert {c["name"] for c in conditions} == {"security", "breaking_change"}
    security = next(c for c in conditions if c["name"] == "security")
    assert security["paths"] == ["SECURITY*"]
    assert all("acessilia" not in json.dumps(p.config).lower() for p in software.values())


# --- PR-07 · the table T3 ----------------------------------------------------------------------------------------------------------------

def fixed(blocking):
    pull = PullRequest()
    body = "## Why\n\n" if blocking == "undeclared" else "## Why\n\nArchitectural impact: none\n"
    pull.title, pull.files, pull.body = "fix: x", ["src/a.py"], body
    pull.report("implementation-report")
    pull.report("technical-review", [finding()] if blocking is True else [])
    if blocking == "moved":
        pull.head = H2
    return pull


def software_desk(tmp_path, capsys, preset, blocking):
    asked = Asked(tmp_path, capsys, fixed(blocking), planning_ref="dev.review-cycle@2", capabilities=CAPABILITIES)
    put_profile(tmp_path, preset, {"repository": REPO})
    return asked


T3 = [
    # blocking, full next, full missing, full plan status, full plan steps, impact next, impact missing, impact plan status, impact steps
    (False, "architectural_review", ["architectural_review"], "goal_satisfied", [],
     "maintainer_review", [], "goal_satisfied", []),
    (True, "corrections", ["architectural_review"], "goal_satisfied", [],
     "corrections", [], "goal_satisfied", []),
    ("moved", "implementation", None, "goal_satisfied", [],
     "technical_review", None, "plan_found", ["request_consolidation"]),
    ("undeclared", "architectural_review", ["architectural_review"], "goal_satisfied", [],
     "architectural_review", ["architectural_review"], "goal_satisfied", []),
]


@pytest.mark.parametrize("row", T3, ids=["sem-achado", "achado-bloqueia", "head-mudou", "impacto-nao-declarado"])
@needs_opa
def test_pr07_table_t3(tmp_path, capsys, row):
    blocking, f_next, f_missing, f_status, f_steps, i_next, i_missing, i_status, i_steps = row
    for preset, next_, missing, status, actions in (
            (FULL, f_next, f_missing, f_status, f_steps), (IMPACT, i_next, i_missing, i_status, i_steps)):
        desk = software_desk(tmp_path / preset.replace("@", "-").replace(".", "-"), capsys, preset, blocking)
        now = desk.ask("workflow.context@1", stages=True)["result"]["now"]
        assert now["next"] == next_, preset
        if missing is not None:
            assert sorted(x["stage"] for x in now["stages"]["path"] if x["missing"]) == missing, preset
        plan = desk.ask(PLAN)
        assert plan["status"] == "ok", plan
        assert plan["result"]["status"] == status, (preset, plan["result"]["status"])
        assert [s["action"] for s in plan["result"]["steps"]] == actions, preset


# --- PR-08 · each preset has a served catalog, a plan, a valid evaluation, a refusal and an unknown ---------------------------------------

@needs_opa
def test_pr08_software_presets_plan_evaluate_refuse_and_do_not_know(tmp_path, capsys):
    for index, preset in enumerate((FULL, IMPACT)):
        desk = software_desk(tmp_path / f"p{index}", capsys, preset, False)
        plan = desk.ask(PLAN)
        assert plan["status"] == "ok" and plan["result"]["status"] in ("plan_found", "goal_satisfied"), preset
        valid = desk.check(*[s["action"] for s in plan["result"]["steps"]], based_on=plan["result"]["base"]["sha256"])
        assert ended(valid)[:2] == ("ok", "valid"), preset
        refused = desk.check("request_merge_decision")
        assert refused["status"] in ("refused", "blocked", "unknown") and refused["details"]["status"] != "valid", preset
        unknown = desk.ask(CHECK, steps=[{"action": s["action"]} for s in plan["result"]["steps"]], based_on="0" * 64)
        assert unknown["status"] == "unknown" and unknown["details"]["status"] == "stale", preset
    # The catalog serves the transitions of each resolved profile.
    for preset in (FULL, IMPACT):
        old = load_profile(ROOT / "src/sawe_orca/profiles/new.json")
        resolved = presets.resolved(replace(old, preset=preset, config={"repository": REPO}), offered_software(), old.domain)
        OrcaRuntime().check_planning(resolved, ("dispatch_developer", "dispatch_reviewer", "dispatch_architect"))


# --- PR-10 · the documents example uses its preset with the other packages blocked ------------------------------------------------------

@needs_opa
def test_pr10_documents_preset_works_without_software_packages(tmp_path):
    room = tmp_path / "documents"
    shutil.copytree(ROOT / "examples/documents", room, ignore=shutil.ignore_patterns("__pycache__", "state"))
    (room / "profiles/checked.json").write_text(json.dumps({
        "schema_version": 2, "name": "checked", "domain": "documents-demo",
        "preset": DOCS, "config": {"library": "../library"}}), encoding="utf-8")
    script = (
        "import json, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "sys.modules['sawe_dev'] = sys.modules['sawe_orca'] = None\n"
        "from pathlib import Path\n"
        "import documents_demo\n"
        "from sawe import capabilities\n"
        "room = Path(sys.argv[1])\n"
        "name, value = sys.argv[2], json.loads(sys.argv[3])\n"
        "capabilities.main(['--profile', 'checked', '--consumer', 'coordinator', name, json.dumps(value)],\n"
        "                  runtimes=[documents_demo.DocumentsHost()], config_dir=room, state_dir=room / 'state')\n"
    )
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}

    def call(name, value):
        done = subprocess.run([sys.executable, "-c", script, str(room), name, json.dumps(value)],
                              capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env)
        assert done.returncode == 0, done.stdout + done.stderr
        return json.loads(done.stdout)

    plan = call("workflow.plan@1", {"target": "report", "goal": "validated"})
    assert plan["status"] == "ok" and plan["result"]["status"] == "plan_found"
    valid = call("workflow.plan.check@1", {
        "target": "report", "goal": "validated", "based_on": plan["result"]["base"]["sha256"],
        "steps": [{"action": s["action"], "capability": s.get("capability"), "purpose": s.get("purpose")}
                  for s in plan["result"]["steps"]]})
    assert valid["status"] == "ok" and valid["result"]["status"] == "valid"
    refused = call("workflow.plan.check@1", {
        "target": "report", "goal": "validated", "based_on": plan["result"]["base"]["sha256"],
        "steps": steps("decide_export")})
    assert refused["status"] in ("refused", "blocked") and refused["details"]["status"] in ("inadmissible", "invalid_proposal")
    unknown = call("workflow.plan.check@1", {
        "target": "report", "goal": "validated", "based_on": "0" * 64, "steps": [{"action": s["action"]} for s in plan["result"]["steps"]]})
    assert unknown["status"] == "unknown" and unknown["details"]["status"] == "stale"
    assert not (room / "state").exists()
