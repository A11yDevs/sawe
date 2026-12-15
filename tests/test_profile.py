import json
from pathlib import Path

import pytest

from sawe import ConfigLayout, ProfileError, load_profile, resolve_domain
from sawe_orca.runtime import OrcaRuntime

ROOT = Path(__file__).parents[1]
EXAMPLES = ROOT / "examples"


def test_two_profiles_reuse_one_domain():
    layout = ConfigLayout(EXAMPLES)
    first = load_profile(layout.profile("demo-a"))
    second = load_profile(layout.profile("demo-b"))
    assert first.domain == second.domain == "files-demo"
    assert first.config != second.config
    assert resolve_domain(first, layout.domains_dir).name == "files-demo"
    assert resolve_domain(second, layout.domains_dir).name == "files-demo"


def test_layout_discovers_domains_and_profiles():
    layout = ConfigLayout(EXAMPLES)
    assert layout.list_domains() == ["files-demo"]
    assert layout.list_profiles() == ["demo-a", "demo-b"]
    assert layout.authorization_file == EXAMPLES / "pilot.json"


def test_resolves_domain_by_relative_path(tmp_path):
    domain = tmp_path / "my-domain"
    (domain / "policies").mkdir(parents=True)
    (domain / "policies/guard.rego").write_text("package x\n")
    (domain / "domain.json").write_text(json.dumps({
        "schema_version": 1, "name": "my-domain",
        "policy": {"file": "policies/guard.rego", "query": "data.x.decision"},
        "capabilities": {"act": {"adapter": "local"}},
    }))
    profile = tmp_path / "profiles/p.json"
    profile.parent.mkdir()
    profile.write_text(json.dumps({"schema_version": 1, "name": "p", "domain": "../my-domain", "config": {}}))
    assert resolve_domain(load_profile(profile), tmp_path / "domains").name == "my-domain"


@pytest.mark.parametrize("key", ["approved", "expires_at", "single_launch_within_global_limit"])
def test_rejects_authorization_in_profile(tmp_path, key):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"schema_version": 1, "name": "p", "domain": "d", "config": {key: True}}))
    with pytest.raises(ProfileError, match="authorization"):
        load_profile(path, OrcaRuntime.attestations)


def test_rejects_unknown_key(tmp_path):
    path = tmp_path / "p.json"
    path.write_text(json.dumps({"schema_version": 1, "name": "p", "domain": "d", "config": {}, "extra": 1}))
    with pytest.raises(ProfileError, match="unknown keys"):
        load_profile(path)


def test_missing_profile(tmp_path):
    with pytest.raises(ProfileError, match="missing profile"):
        load_profile(tmp_path / "absent.json")
