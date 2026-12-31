import json
from pathlib import Path

import pytest

from sawe import DomainError, load_domain

ROOT = Path(__file__).parents[1]
FIXTURE = ROOT / "tests/fixtures/domains/software-development"


def write_domain(directory: Path, **overrides) -> Path:
    data = {"schema_version": 2, "name": "sample", "capabilities": ["act"], **overrides}
    (directory / "domain.json").write_text(json.dumps(data))
    return directory


def test_loads_fixture_domain():
    domain = load_domain(FIXTURE)
    assert (domain.name, domain.directory) == ("software-development", FIXTURE)
    assert "dispatch_developer" in domain.capabilities


def test_rejects_unknown_key(tmp_path):
    write_domain(tmp_path, unexpected=1)
    with pytest.raises(DomainError, match="unknown keys"):
        load_domain(tmp_path)


@pytest.mark.parametrize("version", [0, 3, "2", True, None])
def test_rejects_schema_version(tmp_path, version):
    write_domain(tmp_path, schema_version=version)
    with pytest.raises(DomainError, match="unsupported schema_version"):
        load_domain(tmp_path)


def test_ce_08_the_form_of_before_1_4_0_is_refused_and_says_what_to_change(tmp_path):
    write_domain(tmp_path, schema_version=1, capabilities={"act": {"adapter": "local"}},
                 policy={"file": "policies/guard.rego", "query": "data.x.decision"})
    with pytest.raises(DomainError, match="write 2, leave out policy, and list the names of the capabilities"):
        load_domain(tmp_path)


def test_ce_08_a_policy_is_an_unknown_key(tmp_path):
    write_domain(tmp_path, policy={"file": "policies/guard.rego", "query": "data.x.decision"})
    with pytest.raises(DomainError, match="unknown keys: policy"):
        load_domain(tmp_path)


@pytest.mark.parametrize("capabilities", [[], {}, {"act": {"adapter": "local"}}, "act", ["act", "act"], ["Act"], [1], None])
def test_capabilities_are_a_list_of_different_names(tmp_path, capabilities):
    write_domain(tmp_path, capabilities=capabilities)
    with pytest.raises(DomainError, match="capabilities"):
        load_domain(tmp_path)


def test_rejects_invalid_name(tmp_path):
    write_domain(tmp_path, name="../evil")
    with pytest.raises(DomainError, match="name"):
        load_domain(tmp_path)


def test_missing_descriptor(tmp_path):
    with pytest.raises(DomainError, match="missing domain.json"):
        load_domain(tmp_path)
