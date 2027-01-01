"""What the candidate wheel reads of the journals that 0.9.0, 1.1.0, 1.3.0 and 1.4.0 wrote (CE-04 and CE-13 of the E1-c of 1.4.0).

1.3.0 is the last version that executes something. The journals of until then are written by each old wheel with the scripts of the
tree of 1.3.0, over its simulated Orca and GitHub; those of 1.4.0, that records only by name, by its wheel with ``write_named.py``, over
the tests of its own tree. The candidate only reads them: it tells the same that who wrote them tells, and
leaves the file as it was, byte for byte. Going back and forth between versions (CP-01 to CP-23) was proven until 1.3.0, by its own
tree, and ended there: the candidate starts, publishes, closes and recovers nothing (D-CE-13).

Every act runs in a fresh subprocess with the venv Python of its own wheel and a clean environment (never inheriting
PYTHONPATH=src). Without the SAWE_COMPAT_* environment variables, wheel tests are skipped locally; with SAWE_REQUIRE_COMPAT=1 (CI),
missing wheel configuration fails the suite.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent / "compat"
NAMES = {"0.9.0": "BASE", "1.1.0": "PREVIOUS", "1.3.0": "LAST", "1.4.0": "NAMED", "candidate": "CANDIDATE"}
PLAIN = ("ext-submitted", "dev-submitted", "dev-failed-untracked", "dev-failed", "dev-worker_completed", "dev-abandoned",
         "dev-committed", "dev-uncertain", "arch-to-publish", "arch-published-untracked", "arch-committed")
GUIDED = ("dev-submitted", "dev-failed-untracked", "dev-ended-undelivered", "dev-worker_completed", "dev-delivered-untracked",
          "dev-committed", "dev-uncertain", "arch-submitted", "arch-ended-unpublished", "arch-to-publish", "arch-published-untracked",
          "arch-committed")
# A call that was not sent, and an operation that was reopened: only 1.2.0 and 1.3.0 record them.
HELD = ("unsent", "reopened-not_committed", "reopened-failed")
# What 1.4.0 records, in the two domains: one that goes on, one without proof, the same with another that proves it, and the real case.
BY_NAME = (*(f"{domain}-{state}" for domain in ("documents", "software") for state in ("submitted", "worker_completed", "superseded")),
           "software-pushed-again")
WRITTEN = [*((version, "plain", name) for version in ("0.9.0", "1.1.0", "1.3.0") for name in PLAIN),
           *(("1.3.0", "guided", name) for name in GUIDED), *(("1.3.0", "held", name) for name in HELD),
           *(("1.4.0", "named", name) for name in BY_NAME)]


@pytest.fixture(scope="session")
def wheels():
    found = {version: tuple(os.environ.get(f"SAWE_COMPAT_{name}_{what}", "") for what in ("PYTHON", "TREE")) for version, name in NAMES.items()}
    if not all(part for pair in found.values() for part in pair):
        msg = "compatibility wheels not configured; set SAWE_COMPAT_* or run tests/compat/build_env.sh"
        if os.environ.get("SAWE_REQUIRE_COMPAT") == "1":
            pytest.fail(f"SAWE_REQUIRE_COMPAT=1: {msg}")
        pytest.skip(msg)
    return found


def run(wheels, version: str, script: Path, *args) -> str:
    # The environment is built from scratch, so that PYTHONPATH=src never leaks in.
    python, tree = wheels[version]
    tests = wheels["1.4.0" if version == "1.4.0" else "1.3.0"][1]
    got = subprocess.run([python, str(script), *map(str, args)], capture_output=True, text=True, cwd="/", env={
        "PATH": os.environ["PATH"], "HOME": "/nonexistent", "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": str(script.parent),
        "SAWE_COMPAT_TESTS": f"{tests}/tests", "DOCS": f"{tree}/examples/documents"})
    assert got.returncode == 0, got.stderr[-3000:]
    return got.stdout


def settled(journal: Path) -> None:
    """One journal was copied while its writer had it open: the first who closes it would move its -wal into the file."""
    with sqlite3.connect(journal) as db:
        db.execute("pragma wal_checkpoint(truncate)")
    db.close()


@pytest.fixture(scope="session")
def written(wheels, tmp_path_factory):
    """Each set of journals is written once, when it is first asked for, so that a failure in one does not hide the other."""
    root, made = tmp_path_factory.mktemp("written"), set()
    scripts = Path(wheels["1.3.0"][1]) / "tests/compat"

    def of(version: str, kind: str) -> Path:
        out = root / version / kind
        if out not in made:
            shutil.rmtree(out, ignore_errors=True)
            given = [of(version, "guided")] if kind == "held" else []
            out.mkdir(parents=True)
            run(wheels, version, (HERE if kind == "named" else scripts) / f"write_{kind}.py", *given, out)
            for journal in out.glob("*/state/journal.db"):
                settled(journal)
            made.add(out)
        return out
    return of


def reads(wheels, version: str, state: Path, to: Path) -> dict:
    shutil.copytree(state, to)
    before = (to / "journal.db").read_bytes()
    told = json.loads(run(wheels, version, HERE / "read.py", to))
    assert (to / "journal.db").read_bytes() == before
    return told


@pytest.mark.parametrize("version, kind, name", WRITTEN)
def test_ce13_the_candidate_reads_what_each_version_wrote_and_changes_no_byte(wheels, written, tmp_path, version, kind, name):
    state = written(version, kind) / name / "state"
    told = reads(wheels, "candidate", state, tmp_path / "candidate")
    assert told == reads(wheels, version, state, tmp_path / "writer")
    assert told["status"][0] == 0 and told["show"] and all(code == 0 for code, _ in told["show"].values())
    if name.startswith("reopened"):
        assert [one["state"] for _, one in told["show"].values()] == ["intended"]
    if kind == "guided":  # the basis of a guided step has no command any more, and is still told
        assert all("guided_basis" in {e["kind"] for e in one["events"]} for _, one in told["show"].values())
    if kind == "named":  # for which consumer each thing was recorded is still told
        asked = [[json.loads(e["detail"])["by"] for e in one["events"] if e["kind"] == "requested"] for _, one in told["show"].values()]
        assert all(asked) and all(by == {"consumer": "coordinator", "assurance": "declared"} for of in asked for by in of)
        states = {"superseded": ["worker_completed", "committed"], "again": ["worker_completed", "committed"]}
        last = name.rpartition("-")[2]
        assert sorted(one["state"] for _, one in told["show"].values()) == sorted(states.get(last, [last]))


@pytest.mark.parametrize("version", ("0.9.0", "1.1.0", "1.3.0"))
def test_ce13_and_what_the_other_domain_wrote(wheels, tmp_path, version):
    world = tmp_path / "world"
    world.mkdir()
    script = Path(wheels["1.3.0"][1]) / "tests/compat/docs.py"
    run(wheels, version, script, world, "init")
    did = [json.loads(line) for line in run(wheels, version, script, world, "extract_structure", "track").splitlines()]
    assert [one["status"] for one in did] == ["submitted", "committed"]
    settled(world / "state/journal.db")
    told = reads(wheels, "candidate", world / "state", tmp_path / "candidate")
    assert told == reads(wheels, version, world / "state", tmp_path / "writer")
    assert [one["state"] for _, one in told["show"].values()] == ["committed"]


def test_cp11_identifiers_of_0_9_0_mean_the_same_in_the_candidate(wheels):
    old, new = (json.loads(run(wheels, version, HERE / "ids.py")) for version in ("0.9.0", "candidate"))
    # Two went with what they decided about (D-CE-6, D-CE-7), and no other thing has their names.
    gone = {"rules sawe.binding@1", "rules sawe.recovery@1"}
    assert set(old) - set(new) == gone
    assert {k: new[k] for k in set(old) - gone} == {k: v for k, v in old.items() if k not in gone}
    assert any(k.startswith("rules sawe_dev.") for k in old) and "catalog dev.review-cycle@1" in old
    # 1.x may add identifiers; the ones of 0.9.0 never change meaning.
    assert "catalog dev.review-cycle@2" in set(new) - set(old)


def test_cp17_packages_come_from_site_packages_and_match_expected_versions(wheels, tmp_path):
    probe = tmp_path / "probe.py"
    probe.write_text("import importlib.metadata as m, json, sawe, sawe_dev, sawe_orca\n"
                     "print(json.dumps([m.version('sawe-engine'), sawe.__file__, sawe_dev.__file__, sawe_orca.__file__]))\n")
    declared = tomllib.loads((Path(wheels["candidate"][1]) / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    for version in NAMES:
        told, *files = json.loads(run(wheels, version, probe))
        assert told == (declared if version == "candidate" else version)
        assert all("site-packages" in file and str(ROOT / "src") not in file for file in files), files


def test_going_back_to_1_4_0_needs_the_profile_of_before(wheels, tmp_path):
    """It refuses every consumer of a profile that lists ``workflow.plan.check@1``, which it does not know (D-IE-9): planning is not why."""
    probe = tmp_path / "probe.py"
    probe.write_text("import json, pathlib, sys\nfrom sawe.consumers import Invalid, declared\n"
                     "try:\n    print(json.dumps(sorted(declared(json.loads(pathlib.Path(sys.argv[1]).read_text())['config']))))\n"
                     "except Invalid:\n    print('null')\n")
    now, before = (Path(wheels[version][1]) / "src/sawe_orca/profiles/new.json" for version in ("candidate", "1.4.0"))
    without, profile = tmp_path / "without.json", json.loads(now.read_text(encoding="utf-8"))
    for one in profile["config"]["operations"]["consumers"].values():
        one["capabilities"] = [c for c in one["capabilities"] if c != "workflow.plan.check@1"]
    assert profile["config"]["planning"] == "dev.review-cycle@2"
    without.write_text(json.dumps(profile), encoding="utf-8")
    two, three = ["coordinator", "panel"], ["coordinator", "panel", "planner"]
    for file, old, new in ((before, two, two), (now, None, three), (without, three, three)):
        assert [json.loads(run(wheels, version, probe, file)) for version in ("1.4.0", "candidate")] == [old, new], file


def test_cp18_documentation_describes_1_0_0_migration_and_rollback():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    moving = readme.split("### Moving between versions", 1)[1].split("\n## ", 1)[0]
    assert "- 1.0.0 (" in moving
    line = next(l for l in moving.splitlines() if l.startswith("- 1.0.0 ("))
    assert "not released yet" not in readme and "docs/releases/1.0.0.md" in line
    notes = (ROOT / "docs/releases/1.0.0.md").read_text(encoding="utf-8")
    limits = notes.split("## What was not demonstrated", 1)[1].split("\n## ", 1)[0]
    assert "guided cycle on ongoing work" in limits and "V1-05b" in limits
    assert "historical pull request" in notes and "told the historical finding" in notes
    assert "does not need to be restored" in line
    assert ".backup" in line and "dev.review-cycle@2" in line and "tests/test_compatibility.py" in line

    current = (ROOT / "docs/architecture/current.md").read_text(encoding="utf-8")
    assert "## Compatibilidade 1.0.0 ↔ 0.9.0" in current
    assert current.index("## Compatibilidade 1.0.0 ↔ 0.9.0") < current.index("## Política e regras")
    section = current.split("## Compatibilidade 1.0.0 ↔ 0.9.0", 1)[1].split("## Política e regras", 1)[0]
    for token in ("C-1", "C-2", "C-3", "C-4", "C-5", "D-CP-1", "D-CP-5", "ratificadas pelo mantenedor no merge da #98 (22/12/2026)", "P-b", "P-e", "Parte B"):
        assert token in section, token
    assert "V1-06 cumprida" not in section and "1.0.0 foi lançada" not in section


def test_the_version_of_the_package_has_its_notes_and_its_way_back():
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    notes = (ROOT / f"docs/releases/{version}.md").read_text(encoding="utf-8")
    for section in ("Before you upgrade", "What was demonstrated", "What was not demonstrated", "Known limits", "Install"):
        assert f"\n## {section}\n" in notes, section
    assert f"sawe_engine-{version}-py3-none-any.whl" in notes
    moving = (ROOT / "README.md").read_text(encoding="utf-8").split("### Moving between versions", 1)[1].split("\n## ", 1)[0]
    line = next(l for l in moving.splitlines() if l.startswith(f"- {version} ("))
    assert f"docs/releases/{version}.md" in line and ".backup" in line and "Going back to" in line


def test_the_way_back_from_1_1_0_says_what_1_0_0_ignores():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    line = next(l for l in readme.splitlines() if l.startswith("- 1.1.0 ("))
    notes = (ROOT / "docs/releases/1.1.0.md").read_text(encoding="utf-8")
    for text in (line, notes):
        assert "worker permissions remove" in text and "1.0.0 ignores `purposes` and `permissions`" in text
