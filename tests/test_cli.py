import json
from pathlib import Path

from sawe_orca.cli import main

ROOT = Path(__file__).parents[1]
EXAMPLES = ROOT / "examples"


def run(capsys, *args):
    code = main(["--config-dir", str(EXAMPLES), *args])
    return code, json.loads(capsys.readouterr().out)


def test_domain_list_and_show(capsys):
    code, out = run(capsys, "domain", "list")
    assert code == 0 and out == {"domains": ["files-demo"]}
    code, out = run(capsys, "domain", "show", "files-demo")
    assert code == 0 and out["name"] == "files-demo"
    assert out["capabilities"]["validate_file"]["adapter"] == "local"


def test_profile_list_and_show(capsys):
    code, out = run(capsys, "profile", "list")
    assert code == 0 and out == {"profiles": ["demo-a", "demo-b"]}
    code, out = run(capsys, "profile", "show", "demo-a")
    assert code == 0 and out["domain"] == "files-demo"
    assert "path" in out["config_keys"]


def test_unknown_domain_fails_safely(capsys):
    code, out = run(capsys, "domain", "show", "absent")
    assert code == 1 and out["status"] == "error"


def test_check_requires_profile(capsys):
    code, out = run(capsys, "check", "A11yDevs/acessilia#1")
    assert code == 1 and out["status"] == "error"
    assert "--profile" in out["message"]
