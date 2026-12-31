"""``install.sh`` without the network: what it refuses before anything is fetched, and what it names (E2-e, IN-09). What it installs is
asked by the workflow ``Installer``, which runs it."""
from __future__ import annotations

import os
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SCRIPT = ROOT / "install.sh"


@pytest.fixture
def place(tmp_path):
    """A home where ``curl`` only says that it was reached."""
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "curl").write_text("#!/bin/sh\necho REACHED >&2\nexit 7\n")
    (tools / "unzip").write_text("#!/bin/sh\nexit 0\n")
    for one in tools.iterdir():
        one.chmod(0o755)

    def run(*words, **more):
        done = subprocess.run(["sh", str(SCRIPT), *words], capture_output=True, text=True, stdin=subprocess.DEVNULL, env={
            "HOME": str(tmp_path), "PATH": f"{tools}:{os.environ['PATH']}", "SAWE_BIN": str(tmp_path / "bin"), "SAWE_NO_SETUP": "1", **more})
        return done.returncode, done.stdout + done.stderr
    run.bin, run.app = tmp_path / "bin", tmp_path / ".local/share/sawe-engine"
    return run


@pytest.mark.parametrize("name", ["sawe", "sawe-setup"])
def test_a_command_of_somebody_else_stops_it_before_anything_is_fetched(place, name):
    place.bin.mkdir()
    (place.bin / name).write_text("mine")
    code, said = place()
    assert code == 1 and "não é deste instalador" in said and "REACHED" not in said
    assert (place.bin / name).read_text() == "mine" and not place.app.exists()


def test_a_folder_of_somebody_else_stops_it_and_is_not_taken_out(place):
    place.app.mkdir(parents=True)
    (place.app / "mine").write_text("x")
    code, said = place()
    assert code == 1 and "REACHED" not in said
    assert place("--uninstall")[0] == 0 and (place.app / "mine").exists()


def test_a_failure_leaves_what_was_installed_working(place):
    old = place.app / "versions/old/venv/bin/sawe"
    old.parent.mkdir(parents=True)
    old.write_text("old")
    (place.app / ".sawe-install").touch()
    place.bin.mkdir()
    (place.bin / "sawe").symlink_to(old)
    code, said = place()
    assert code == 1 and "REACHED" in said
    assert (place.bin / "sawe").read_text() == "old" and [p.name for p in (place.app / "versions").iterdir()] == ["old"]


def test_it_takes_out_only_what_it_put(place):
    ours = place.app / "versions/v/venv/bin/sawe"
    ours.parent.mkdir(parents=True)
    ours.touch()
    (place.app / ".sawe-install").touch()
    place.bin.mkdir()
    (place.bin / "sawe").symlink_to(ours)
    (place.bin / "opa").write_text("mine")
    assert place("--uninstall")[0] == 0
    assert [p.name for p in place.bin.iterdir()] == ["opa"] and not place.app.exists()


@pytest.mark.parametrize("words, more", [(("--other",), {}), ((), {"SAWE_BIN": "bin"}), ((), {"HOME": "x"}), ((), {"XDG_DATA_HOME": "x"})])
def test_what_it_does_not_understand_does_nothing(place, words, more):
    code, said = place(*words, **more)
    assert code == 1 and "REACHED" not in said and not place.app.exists()


def test_the_requirements_are_the_ones_of_the_package_each_with_its_hash():
    text = (ROOT / "packaging/requirements.txt").read_text(encoding="utf-8")
    pinned = re.findall(r"(?m)^([\w-]+)(?:==| @ )(\S+)((?: ;[^\\]*)?) \\\n    --hash=sha256:", text)
    lines = [one for one in text.splitlines() if one and not one.startswith(("#", " "))]
    assert len(pinned) == len(lines) and "jsonschema" in dict((n, v) for n, v, _ in pinned)
    known = {name: version for name, version, _ in pinned}
    for needed in tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]:
        name, _, url = needed.partition(" @ ")
        name = re.match(r"[\w-]+", name)[0]
        assert name in known and (not url or known[name] == url)
    assert known["clipspy"].startswith("1.0.")


def test_the_python_and_the_opa_are_ones_that_ci_runs():
    script, ci = SCRIPT.read_text(encoding="utf-8"), (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    assert f"'{re.search(r'--python (3[.][0-9]+) ', script)[1]}'" in re.search(r"python: \[(.*)\]", ci)[1]
    assert {re.search(r"opa/releases/download/v([\d.]+)", script)[1]} == set(re.findall(r"version: '(1\.[\d.]+)'", ci))
