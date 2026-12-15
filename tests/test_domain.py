import json
import shutil
from pathlib import Path

import pytest

from sawe import Action, Capability, Engine, DomainError, load_domain
from sawe.opa import OPA

ROOT = Path(__file__).parents[1]
FIXTURE = ROOT / "tests/fixtures/domains/orca-pilot"


def write_domain(directory: Path, **overrides) -> Path:
    data = {
        "schema_version": 1,
        "name": "sample",
        "policy": {"file": "policies/guard.rego", "query": "data.sawe.sample.decision"},
        "capabilities": {"act": {"adapter": "local"}},
    }
    data.update(overrides)
    (directory / "policies").mkdir(parents=True, exist_ok=True)
    (directory / "policies/guard.rego").write_text("package sawe.sample\nimport rego.v1\ndefault allow := true\ndecision := {\"allow\": allow, \"reasons\": []}\n")
    (directory / "domain.json").write_text(json.dumps(data))
    return directory


def test_loads_fixture_domain():
    domain = load_domain(FIXTURE)
    assert domain.name == "orca-pilot"
    assert domain.policy.query == "data.sawe.pilot.decision"
    assert domain.capabilities["dispatch_developer"]["adapter"] == "orca"


def test_rejects_unknown_key(tmp_path):
    write_domain(tmp_path, unexpected=1)
    with pytest.raises(DomainError, match="unknown keys"):
        load_domain(tmp_path)


def test_rejects_schema_version(tmp_path):
    write_domain(tmp_path, schema_version=2)
    with pytest.raises(DomainError, match="schema_version"):
        load_domain(tmp_path)


def test_rejects_missing_policy(tmp_path):
    write_domain(tmp_path)
    (tmp_path / "policies/guard.rego").unlink()
    with pytest.raises(DomainError, match="missing"):
        load_domain(tmp_path)


@pytest.mark.parametrize("path", ["../outside.rego", "/etc/guard.rego"])
def test_rejects_escaping_policy(tmp_path, path):
    write_domain(tmp_path, policy={"file": path, "query": "data.x.decision"})
    with pytest.raises(DomainError):
        load_domain(tmp_path)


def test_rejects_empty_capabilities(tmp_path):
    write_domain(tmp_path, capabilities={})
    with pytest.raises(DomainError, match="capabilities"):
        load_domain(tmp_path)


def test_rejects_invalid_name(tmp_path):
    write_domain(tmp_path, name="../evil")
    with pytest.raises(DomainError, match="name"):
        load_domain(tmp_path)


def test_missing_descriptor(tmp_path):
    with pytest.raises(DomainError, match="missing domain.json"):
        load_domain(tmp_path)


def _policy(directory: Path, package: str, condition: str) -> Path:
    (directory / "policies").mkdir(parents=True)
    file = directory / "policies/guard.rego"
    file.write_text(
        f"package {package}\nimport rego.v1\n"
        f"default allow := false\nallow if {{ input.action.name == \"act\"; {condition} }}\n"
        "decision := {\"allow\": allow, \"reasons\": []}\n"
    )
    (directory / "domain.json").write_text(json.dumps({
        "schema_version": 1, "name": package.split(".")[-1],
        "policy": {"file": "policies/guard.rego", "query": f"data.{package}.decision"},
        "capabilities": {"act": {"adapter": "local"}},
    }))
    return directory


@pytest.mark.skipif(shutil.which("opa") is None, reason="OPA not installed")
def test_same_engine_executes_two_domains(tmp_path):
    first = load_domain(_policy(tmp_path / "first", "sawe.first", "input.facts.ready == true"))
    second = load_domain(_policy(tmp_path / "second", "sawe.second", "input.facts.count > 0"))

    def run(domain, facts):
        engine = Engine(OPA(domain.policy.file, domain.policy.query), {
            "act": Capability(lambda _: facts, lambda _: {"done": domain.name})})
        return engine.run(Action("act", "target"), execute=True)

    assert run(first, {"ready": True}) == {"status": "submitted", "receipt": {"done": "first"}}
    assert run(second, {"count": 2}) == {"status": "submitted", "receipt": {"done": "second"}}
    assert run(first, {"ready": False})["status"] == "denied"
    assert run(second, {"count": 0})["status"] == "denied"
