"""Compatibility and rollback matrix between v0.9.0 and the 1.0.0 candidate wheels (CP-01 to CP-18, #92 / V1-06), and what
v1.1.0 makes of what only the candidate records (CP-19, C0-05 of SEP-0004). CP-21 to CP-23 are the way of 1.2.0 from 1.1.0 and back (RC-Q07).

Every cross-version act runs in a fresh subprocess with the venv Python of its own wheel
and a clean environment (never inheriting PYTHONPATH=src). Without the six SAWE_COMPAT_*
environment variables, wheel tests are skipped locally; with SAWE_REQUIRE_COMPAT=1 (CI),
missing wheel configuration fails the suite.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import subprocess
import tomllib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent / "compat"
VOLATILE = {"at", "until", "observed_at", "updated_at", "time", "first_seen", "last_seen", "created_at"}
GUIDED = (
    "dev-submitted",
    "dev-failed-untracked",
    "dev-ended-undelivered",
    "dev-worker_completed",
    "dev-delivered-untracked",
    "dev-committed",
    "dev-uncertain",
    "arch-submitted",
    "arch-ended-unpublished",
    "arch-to-publish",
    "arch-published-untracked",
    "arch-committed",
)
PLAIN = (
    "ext-submitted",
    "dev-submitted",
    "dev-failed-untracked",
    "dev-failed",
    "dev-worker_completed",
    "dev-abandoned",
    "dev-committed",
    "dev-uncertain",
    "arch-to-publish",
    "arch-published-untracked",
    "arch-committed",
)


def _compat_config() -> tuple[dict[str, str], dict[str, str]]:
    py = {
        "0.9.0": os.environ.get("SAWE_COMPAT_BASE_PYTHON", ""),
        "1.1.0": os.environ.get("SAWE_COMPAT_PREVIOUS_PYTHON", ""),
        "nova": os.environ.get("SAWE_COMPAT_CANDIDATE_PYTHON", ""),
    }
    tree = {
        "0.9.0": os.environ.get("SAWE_COMPAT_BASE_TREE", ""),
        "1.1.0": os.environ.get("SAWE_COMPAT_PREVIOUS_TREE", ""),
        "nova": os.environ.get("SAWE_COMPAT_CANDIDATE_TREE", ""),
    }
    if not all((*py.values(), *tree.values())):
        msg = "compatibility wheels not configured; set SAWE_COMPAT_* or run tests/compat/build_env.sh"
        if os.environ.get("SAWE_REQUIRE_COMPAT") == "1":
            pytest.fail(f"SAWE_REQUIRE_COMPAT=1: {msg}")
        pytest.skip(msg)
    return py, tree


def _run(py: dict[str, str], tree: dict[str, str], version: str, script: str, *args, **extra_env) -> str:
    # Build the subprocess env from scratch so PYTHONPATH=src never leaks in.
    env = {
        "PATH": os.environ["PATH"],
        "HOME": "/nonexistent",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONPATH": str(HERE),
        "SAWE_COMPAT_TESTS": f"{tree['nova']}/tests",
        "DOCS": f"{tree[version]}/examples/documents",
        **extra_env,
    }
    got = subprocess.run(
        [py[version], str(HERE / script), *map(str, args)],
        capture_output=True,
        text=True,
        env=env,
        cwd="/",
    )
    assert got.returncode == 0, got.stderr[-3000:]
    return got.stdout


class Worlds:
    """Write each set of journals once per session, lazily, so a failure in one does not hide the other."""

    def __init__(self, root: Path, py: dict[str, str], tree: dict[str, str]):
        self.root, self.py, self.tree, self.made = root, py, tree, set()

    def __call__(self, kind: str, name: str) -> Path:
        if kind not in self.made:
            shutil.rmtree(self.root / kind, ignore_errors=True)
            (self.root / kind).mkdir()
            version, script, *given = {"guided": ("nova", "write_guided.py"), "plain": ("0.9.0", "write_plain.py"), "before": ("1.1.0", "write_plain.py"),
                                       "held": ("nova", "write_held.py", self.root / "guided")}[kind]
            if kind == "held":  # made from the guided ones
                self("guided", "")
            _run(self.py, self.tree, version, script, *given, self.root / kind)
            if kind == "before":  # one was copied while its writer had it open: the first who closes it would move its -wal into the file
                for journal in (self.root / kind).glob("*/state/journal.db"):
                    with sqlite3.connect(journal) as db:
                        db.execute("pragma wal_checkpoint(truncate)")
                    db.close()
            self.made.add(kind)
        return self.root / kind / name


@pytest.fixture(scope="session")
def compat_env():
    return _compat_config()


@pytest.fixture(scope="session")
def worlds(tmp_path_factory, compat_env):
    py, tree = compat_env
    return Worlds(tmp_path_factory.mktemp("compat-worlds"), py, tree)


def calm(v):
    if isinstance(v, dict):
        return {k: calm(x) for k, x in v.items() if k not in VOLATILE}
    if isinstance(v, list):
        return [calm(x) for x in v]
    if isinstance(v, str):
        if v[:1] in ("{", "["):
            try:
                return calm(json.loads(v))
            except ValueError:
                pass
        return re.sub(r"\d{4}-\d\d-\d\dT[\d:.]+(Z|\+00:00)?", "T", v)
    return v


def told(py: dict[str, str], tree: dict[str, str], world: Path, tmp_path: Path, old: str = "0.9.0"):
    def one(version: str):
        copy = tmp_path / version
        shutil.copytree(world, copy)
        return calm(json.loads(_run(py, tree, version, "read.py", copy)))

    with ThreadPoolExecutor(2) as pool:
        return pool.map(one, (old, "nova"))


def _mask_reassessment_capability(transitions: list[dict], expected_cap: str | None) -> list[dict]:
    """Strip only request_reassessment's capability, asserting its exact expected value."""
    masked = []
    for t in transitions:
        if t.get("name") == "request_reassessment":
            assert t.get("capability") == expected_cap, t
            masked.append({k: v for k, v in t.items() if k != "capability"})
        else:
            masked.append(t)
    return masked


def _mask_context_at_2(answer, expected_cap: str | None):
    code, body = answer
    transitions = _mask_reassessment_capability(body["now"]["detail"]["transitions"], expected_cap)
    return code, {**body, "now": {**body["now"], "detail": {**body["now"]["detail"], "transitions": transitions}}}


def _mask_next_at_2(answer, expected_cap: str | None):
    code, body = answer
    if "transitions" in body:
        return code, {**body, "transitions": _mask_reassessment_capability(body["transitions"], expected_cap)}
    return code, body


# --- CP-01, CP-02, CP-03, CP-10, CP-12, CP-13 ------------------------------------------------------------------

@pytest.mark.parametrize("kind, name", [*(("guided", n) for n in GUIDED), *(("plain", n) for n in PLAIN)])
def test_cp01_cp02_cp03_cp10_cp12_cp13_both_versions_match_on_every_journal(compat_env, worlds, tmp_path, kind, name):
    py, tree = compat_env
    old, new = told(py, tree, worlds(kind, name), tmp_path)

    # CP-03: all read-only queries leave journal bytes and SQLite dump identical in both versions
    assert old["read_only"] is new["read_only"] is True

    # CP-12 (C-5): plan with @2 is refused by 0.9.0 with exit 1, PlanningError, nothing written
    code, refused = old.pop("plan@2")
    assert new.pop("plan@2")[0] == 0
    assert (code, refused["type"]) == (1, "PlanningError") and "'dev.review-cycle@2' is not offered here" in refused["message"]

    # CP-13: context and next with @2 match except for request_reassessment's capability (None vs dispatch_architect)
    assert _mask_context_at_2(old.pop("context@2"), None) == _mask_context_at_2(new.pop("context@2"), "dispatch_architect")
    assert _mask_next_at_2(old.pop("next@2"), None) == _mask_next_at_2(new.pop("next@2"), "dispatch_architect")
    assert _mask_next_at_2(old.pop("compact@2"), None) == _mask_next_at_2(new.pop("compact@2"), "dispatch_architect")

    # CP-01 (C-1), CP-02 (C-2), CP-10 (C-4): full responses equal on @1, status, show, recover, track, reconcile
    assert old == new
    assert old["plan@1"][0] == 0 and all(
        v[0] == 0 for k, v in old.items() if re.match(r"show|after|status|next|compact|verify", k)
    )
    bases = [e for k, v in old.items() if k.startswith("show") for e in v[1]["events"] if e["kind"] == "guided_basis"]
    assert len(bases) == (len([k for k in old if k.startswith("show")]) if kind == "guided" else 0)
    assert all(v[1]["status"] == "verified" for k, v in old.items() if k.startswith("verify"))


# --- CP-04, CP-05, CP-06, CP-07, CP-08, CP-09, CP-14 -----------------------------------------------------------

ROWS = {
    # Every authorization is written by 0.9.0 (CP-08 / C-3).
    "volta-publica": ("guided", "arch-to-publish", ["0.9.0 publish 0 submitted", "0.9.0 track 0 committed", "nova step 0 goal_satisfied"]),
    "volta-fecha": ("guided", "dev-worker_completed", ["0.9.0 close 0 abandoned", "0.9.0 correct 2 denied", "0.9.0 supersede 0 submitted"]),
    "volta-recupera": ("guided", "dev-uncertain", ["0.9.0 correct 2 denied", "0.9.0 recover 0 submitted", "0.9.0 track 0 submitted", "nova step 0 blocked"]),
    "volta-falha": ("guided", "dev-failed-untracked", ["0.9.0 track 0 failed", "0.9.0 correct 2 denied", "0.9.0 supersede 0 submitted"]),
    "volta-segue": ("guided", "dev-committed", ["0.9.0 reassess 0 submitted", "nova step 0 blocked"]),
    "volta-prova": ("guided", "dev-delivered-untracked", ["0.9.0 track 0 committed", "nova step 0 proposed"]),
    "sobe-publica": ("plain", "arch-to-publish", ["nova publish 0 submitted", "nova track 0 committed", "nova p2 - -", "nova step 0 goal_satisfied"]),
    "sobe-fecha": ("plain", "dev-worker_completed", ["nova close 0 abandoned", "nova correct 2 denied", "nova supersede 0 submitted"]),
    "sobe-recupera": ("plain", "dev-uncertain", ["nova recover 0 submitted", "nova track 0 submitted"]),
    "sobe-escopada": ("plain", "dev-committed", ["nova scoped 0 submitted"]),
    "sobe-guiado": (
        "plain",
        "dev-committed",
        [
            "nova step 0 blocked:no_direct_capability",
            "nova p2 - -",
            "nova step 0 proposed",
            "nova wrong 2 denied:UNAUTHORIZED_TARGET",
            "nova step-wrong 2 denied:UNAUTHORIZED_TARGET",
            "nova step-reassess 0 submitted",
            "0.9.0 track 0 submitted",
        ],
    ),
}


@pytest.mark.parametrize("row", ROWS)
def test_cp04_to_cp09_cp14_cross_version_continuation_and_grants(compat_env, worlds, tmp_path, row):
    py, tree = compat_env
    kind, name, acts = ROWS[row]
    world = tmp_path / "w"
    shutil.copytree(worlds(kind, name), world)
    for act in acts:
        version, what, code, expected = act.split()
        status, _, reason = expected.partition(":")
        if what not in ("track", "step", "p2"):
            _run(py, tree, "0.9.0", "act.py", world, "grant", what)
        got = json.loads(_run(py, tree, version, "act.py", world, "do", what))
        if code == "-":
            continue
        assert (got["code"], got["status"] or got["operation"]) == (int(code), status), (act, got)
        if reason:
            reasons = got.get("reasons") or []
            codes = [r["code"] if isinstance(r, dict) else r for r in reasons]
            assert reason in codes, (act, got)
        if status in ("denied", "blocked", "proposed", "goal_satisfied"):
            assert got["wrote"] is False, (act, got)


# --- CP-11 (C-4) -----------------------------------------------------------------------------------------------

def test_cp11_identifiers_of_0_9_0_mean_the_same_in_candidate(compat_env):
    py, tree = compat_env
    old, new = (json.loads(_run(py, tree, v, "ids.py")) for v in ("0.9.0", "nova"))
    assert {k: new.get(k) for k in old} == old
    assert any(k.startswith("rules sawe_dev.") for k in old) and "catalog dev.review-cycle@1" in old
    # 1.x may add identifiers; the ones of 0.9.0 never change meaning.
    assert "catalog dev.review-cycle@2" in set(new) - set(old)


# --- CP-15 -----------------------------------------------------------------------------------------------------

def test_cp15_documents_domain_both_ways(compat_env, tmp_path):
    py, tree = compat_env
    says = lambda v, d, *acts: [json.loads(x) for x in _run(py, tree, v, "docs.py", d, *acts).splitlines()]  # noqa: E731
    for first, then in (("nova", "0.9.0"), ("0.9.0", "nova")):
        d = tmp_path / first
        d.mkdir()
        says(first, d, "init")
        begun = says(first, d, "guided" if first == "nova" else "extract_structure", "show")
        assert ("guided_basis" in begun[1]["kinds"]) is (first == "nova")
        on = says(then, d, "show", "next", "track", "validate_structure" if then == "0.9.0" else "guided", "track", "plan")
        assert on[0]["kinds"] == begun[1]["kinds"] and on[1]["next"] == "await_operation"
        assert [x["status"] for x in on[2:]] == ["committed", "submitted", "committed", "goal_satisfied"]
        assert says(first, d, "plan")[0]["status"] == "goal_satisfied"


# --- CP-16 (P-e) -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("case", ["bad_type", "no_capability"])
def test_cp16_profile_with_malformed_purpose_accepted_in_0_9_0_refused_in_candidate(compat_env, tmp_path, case):
    py, tree = compat_env
    old = json.loads(_run(py, tree, "0.9.0", "probe.py", "malformed-purpose", tmp_path / "old", case))
    new = json.loads(_run(py, tree, "nova", "probe.py", "malformed-purpose", tmp_path / "new", case))
    assert old["code"] == 0, old
    assert new["code"] == 1, new
    message = new["body"]["message"] if isinstance(new["body"], dict) else str(new["body"])
    assert new["transition"] in message and "purpose" in message, new


# --- CP-17 -----------------------------------------------------------------------------------------------------

def test_cp17_packages_come_from_site_packages_and_match_expected_versions(compat_env):
    py, tree = compat_env
    old = json.loads(_run(py, tree, "0.9.0", "probe.py", "packages"))
    new = json.loads(_run(py, tree, "nova", "probe.py", "packages"))
    for info in (old, new):
        for pkg, path in info["files"].items():
            assert "site-packages" in path, (pkg, path)
            assert str(ROOT / "src") not in path, (pkg, path)
    declared = tomllib.loads((Path(tree["nova"]) / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    assert old["version"] == "0.9.0" and old["has_guided"] is False
    assert new["version"] == declared != old["version"]
    assert new["has_guided"] is True


# --- CP-18 -----------------------------------------------------------------------------------------------------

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


# --- CP-19 (C0-05, M-3) ----------------------------------------------------------------------------------------

DUPLICATE = {"status": "denied", "reasons": ["DUPLICATE_OPERATION", "DUPLICATE_OR_UNCERTAIN"]}


@pytest.mark.parametrize("name", ["unsent", "reopened-not_committed", "reopened-failed"])
def test_cp19_v1_1_0_grants_nothing_more_on_what_only_the_candidate_records(compat_env, worlds, tmp_path, name):
    """A call that was not sent, and an operation that was reopened: v1.1.0 reads both, takes no other call and begins no
    other attempt, whatever it is asked and with a valid authorization for it."""
    py, tree = compat_env
    world = tmp_path / "w"
    shutil.copytree(worlds("held", name), world)
    assert json.loads(_run(py, tree, "1.1.0", "probe.py", "packages"))["version"] == "1.1.0"
    asked = ["begin_call", "publish", "step", "track", "reconcile", "publish", "begin_call"] if name == "unsent" else [
        "correct", "supersede", "step", "track", "reconcile"]
    got = json.loads(_run(py, tree, "1.1.0", "held.py", world, *asked))
    assert got["read_only"] is True and {k: v[0] for k, v in got["told"].items()} == {"status": 0, "dry_run": 0, "show": 0}
    assert got["told"]["show"][1]["state"] == got["state"]
    held, told = got["before"], got["asked"]
    assert got["after"] == held and held["posted"] == 0, got  # no attempt, no call, no start and no publication
    assert told["step"]["told"]["status"] == "blocked"
    if name == "unsent":
        assert held["attempts"] == ["submitted"] and len(held["calls"]) == 1
        assert told["begin_call"] == {"mine": False, "same": True}
        assert told["publish"]["code"] == 2 and "ALREADY_CALLED" in told["publish"]["told"]["reasons"]
        assert (told["track"]["code"], got["state_after"]) == (0, "worker_completed")  # it does not settle it either
    else:
        assert held == {"attempts": [name.partition("-")[2]], "calls": [], "started": 1, "posted": 0}
        for what in ("correct", "supersede"):
            assert told[what]["code"] == 2 and {k: told[what]["told"][k] for k in DUPLICATE} == DUPLICATE
        assert got["state"] == got["state_after"] == "intended"


def test_cp20_v1_1_0_publishes_with_the_authorization_that_the_candidate_writes(compat_env, worlds, tmp_path):
    """E4-16: ``grants publish`` writes the exact authorization there already was."""
    py, tree = compat_env
    world = tmp_path / "w"
    shutil.copytree(worlds("guided", "arch-to-publish"), world)
    made = json.loads(_run(py, tree, "nova", "exact.py", world, "authorize"))
    assert (made["code"], made["told"]["status"], made["posted"]) == (0, "written", 0), made
    got = json.loads(_run(py, tree, "1.1.0", "exact.py", world, "publish"))
    assert (got["code"], got["told"]["status"], got["posted"]) == (0, "submitted", 1), got


# --- CP-21 to CP-23 (RC-Q07 of 1.2.0): from 1.1.0 to the candidate, and back -----------------------------------------

@pytest.mark.parametrize("name", PLAIN)
def test_cp21_the_candidate_reads_and_continues_what_1_1_0_left(compat_env, worlds, tmp_path, name):
    """Reading changes nothing, and both take each operation to the same state."""
    py, tree = compat_env
    old, new = told(py, tree, worlds("before", name), tmp_path, "1.1.0")
    assert old["read_only"] is new["read_only"] is True
    assert old.keys() == new.keys()
    for key in old:
        assert old[key][0] == new[key][0] if isinstance(old[key], list) else True, key
        if key.startswith(("show", "after")):
            assert old[key] == new[key], key


def _kept(journal: Path, to: Path) -> None:
    """The copy that the README asks for: SQLite's ``.backup``, checked before it is trusted."""
    with sqlite3.connect(journal) as source, sqlite3.connect(to) as copy:
        source.backup(copy)
    source.close()
    assert copy.execute("pragma integrity_check").fetchone() == ("ok",) and copy.execute("pragma user_version").fetchone() == (1,)
    copy.close()


def _acts(py, tree, world, *acts):
    said = []
    for version, what in acts:
        if what not in ("track", "step", "p2", "p1"):
            _run(py, tree, "1.1.0", "act.py", world, "grant", what)
        got = json.loads(_run(py, tree, version, "act.py", world, "do", what))
        said.append((what, got["code"], got["status"] or got["operation"]))
    return said


def test_cp22_activated_on_a_journal_of_1_1_0_and_back_with_the_journal_as_it_is(compat_env, worlds, tmp_path):
    """D-120-20. The way back does not need the copy: 1.1.0 reads and settles what the candidate did, and repeats nothing."""
    py, tree = compat_env
    world = tmp_path / "w"
    shutil.copytree(worlds("before", "dev-committed"), world)
    _kept(world / "state/journal.db", tmp_path / "kept.db")
    assert _acts(py, tree, world, ("nova", "p2"), ("nova", "step"), ("nova", "step-reassess"))[1:] == [("step", 0, "proposed"), ("step-reassess", 0, "submitted")]
    _kept(world / "state/journal.db", tmp_path / "after.db")
    assert _acts(py, tree, world, ("1.1.0", "reassess"), ("1.1.0", "track")) == [("reassess", 2, "denied"), ("track", 0, "submitted")]
    with sqlite3.connect(tmp_path / "kept.db") as before, sqlite3.connect(world / "state/journal.db") as now:
        count = "select count(*) from operations"
        assert now.execute(count).fetchone()[0] == before.execute(count).fetchone()[0] + 1


def test_cp23_an_old_copy_is_no_way_back_after_an_effect(compat_env, worlds, tmp_path):
    """Why D-120-20 refuses it: the copy does not know the worker that the candidate started, and another one is accepted."""
    py, tree = compat_env
    world = tmp_path / "w"
    shutil.copytree(worlds("before", "dev-committed"), world)
    _kept(world / "state/journal.db", tmp_path / "kept.db")
    _acts(py, tree, world, ("nova", "p2"), ("nova", "step-reassess"))
    for name in ("journal.db", "journal.db-wal", "journal.db-shm"):
        (world / "state" / name).unlink(missing_ok=True)
    shutil.copy(tmp_path / "kept.db", world / "state/journal.db")
    assert _acts(py, tree, world, ("1.1.0", "reassess")) == [("reassess", 0, "submitted")]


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
