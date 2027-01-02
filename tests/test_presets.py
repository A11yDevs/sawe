"""Presets of 1.6.0 (P1): reading, resolving, the tables T1 and T2, and the kernel guards."""
from __future__ import annotations

import ast
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from jsonschema import Draft202012Validator

import preset_oracle as oracle
from sawe import capabilities, presets, requests
from sawe.composition import Composition
from sawe.profile import ProfileError, ProjectProfile

ROOT = Path(__file__).resolve().parents[1]
SOFTWARE = "software-development"


def domain(root: Path, name: str = SOFTWARE, *capabilities: str) -> None:
    folder = root / "domains" / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "domain.json").write_text(json.dumps({
        "schema_version": 2, "name": name, "capabilities": list(capabilities or ("d",))}), encoding="utf-8")


def profile_file(root: Path, data, name: str = "p") -> Path:
    (root / "profiles").mkdir(parents=True, exist_ok=True)
    path = root / "profiles" / f"{name}.json"
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")
    return path


def v2(config, preset: str = "dev.x@1", **more):
    return {"schema_version": 2, "name": "p", "domain": SOFTWARE, "preset": preset, "config": config, **more}


def make_preset() -> presets.Preset:
    return presets.Preset("dev.x", 1, SOFTWARE, "a preset", {"k": 1}, ("v",), ("v",))


class Offered:
    domain = SOFTWARE

    def __init__(self, offered=None, fail=False):
        self._presets, self.fail, self.reads = offered or {}, fail, 0

    @property
    def presets(self):
        self.reads += 1
        if self.fail:
            raise AssertionError("the host presets were read")
        return self._presets


class Folder(Offered):
    def __init__(self, folder: Path):
        super().__init__()
        self.folder = folder

    @property
    def presets(self):
        self.reads += 1
        return presets.offered(self.folder)


# --- PR-01 · the table T1, one row per case --------------------------------------------------------------------------------------------

def _t1_row(n: int, tmp_path: Path) -> None:
    tmp_path.mkdir(parents=True, exist_ok=True)
    domain(tmp_path)
    one = make_preset()
    offered = {one.ref: one}
    if n == 1:
        p = profile_file(tmp_path, {"schema_version": 1, "name": "p", "domain": SOFTWARE, "config": {"k": 1}})
        runtime = Offered(fail=True)
        profile, _, _ = Composition([runtime]).resolve(p, tmp_path / "domains")
        assert profile.config == {"k": 1} and profile.preset is None and runtime.reads == 0
    elif n == 2:
        p = profile_file(tmp_path, {"schema_version": 1, "name": "p", "domain": SOFTWARE, "config": {}, "preset": "dev.x@1"})
        with pytest.raises(ProfileError, match="unknown keys: preset"):
            Composition([Offered(fail=True)]).resolve(p, tmp_path / "domains")
    elif n == 3:
        for preset in (None, "no-version", "no@id", "dev.x@", "@1", "dev.x@0", "dev.x@01", "dev.x@1@2"):
            data = v2({"v": 2})
            if preset is None:
                del data["preset"]
            else:
                data["preset"] = preset
            p = profile_file(tmp_path, data)
            with pytest.raises(ProfileError) as told:
                Composition([Offered(offered)]).resolve(p, tmp_path / "domains")
            assert told.value.code is None
    elif n == 4:
        cases = [
            '{"schema_version": 2, "name": "p", "domain": "software-development", "preset": "dev.x@1", "config": {}, "config": {}}',
            json.dumps(v2({"v": 2}, extra=1)),
            json.dumps(v2({"v": 10000000000})),
            json.dumps(v2({"v": 2})) + " " * (64 * 1024),
            json.dumps({"schema_version": 2, "name": "p", "domain": SOFTWARE, "preset": "dev.x@1",
                        "config": {"v": [[[[[[[[[[[[[[[[[]]]]]]]]]]]]]]]]]}}),
        ]
        for text in cases:
            p = profile_file(tmp_path, text)
            with pytest.raises(ProfileError) as told:
                Composition([Offered(offered)]).resolve(p, tmp_path / "domains")
            assert told.value.code is None
    elif n == 5:
        text = "// a comment\n" + json.dumps(v2({"v": 2})) + " /* another */\n"
        p = profile_file(tmp_path, text)
        profile, _, _ = Composition([Offered(offered)]).resolve(p, tmp_path / "domains")
        assert profile.config == {"k": 1, "v": 2}
    elif n == 6:
        p = profile_file(tmp_path, v2({"v": 2}, preset="dev.nope@1"))
        with pytest.raises(presets.PresetError) as told:
            Composition([Offered(offered)]).resolve(p, tmp_path / "domains")
        assert (told.value.code, told.value.at) == ("PRESET_UNKNOWN", "preset") and "dev.x@1" in str(told.value)
        other = presets.Preset("dev.x", 2, SOFTWARE, "other version", {"k": 1}, ("v",), ())
        p = profile_file(tmp_path, v2({"v": 2}, preset="dev.x@1"))
        with pytest.raises(presets.PresetError) as told:
            Composition([Offered({other.ref: other})]).resolve(p, tmp_path / "domains")
        assert told.value.code == "PRESET_UNKNOWN"
    elif n == 7:
        wrong = presets.Preset("dev.x", 1, "another-domain", "other domain", {"k": 1}, ("v",), ())
        p = profile_file(tmp_path, v2({"v": 2}))
        with pytest.raises(presets.PresetError) as told:
            Composition([Offered({wrong.ref: wrong})]).resolve(p, tmp_path / "domains")
        assert (told.value.code, told.value.at) == ("PRESET_DOMAIN", "preset")
    elif n == 8:
        good = (ROOT / "src/sawe_orca/presets/full-review.jsonc").read_text(encoding="utf-8")
        cases = [
            good.replace('"version": 1,', '"version": 1, "import": "os",'),
            good.replace('"version": 1,', '"version": 1, "version": 1,'),
            good.replace('"required": [\n    "repository"\n  ]', '"required": [\n    "not_open"\n  ]'),
            good.replace('    "repository",\n', '    "repository",\n    "repository.x",\n', 1),
        ]
        for index, text in enumerate(cases):
            folder = tmp_path / f"bad{index}"
            folder.mkdir()
            (folder / "one.jsonc").write_text(text, encoding="utf-8")
            p = profile_file(tmp_path, v2({"repository": "a/b"}, preset="dev.full-review@1"))
            with pytest.raises(presets.PresetError) as told:
                Composition([Folder(folder)]).resolve(p, tmp_path / "domains")
            assert told.value.code == "PRESET_INVALID", text[:80]
        twice = tmp_path / "twice"
        twice.mkdir()
        (twice / "one.jsonc").write_text(good, encoding="utf-8")
        (twice / "two.jsonc").write_text(good, encoding="utf-8")
        p = profile_file(tmp_path, v2({"repository": "a/b"}, preset="dev.full-review@1"))
        with pytest.raises(presets.PresetError) as told:
            Composition([Folder(twice)]).resolve(p, tmp_path / "domains")
        assert told.value.code == "PRESET_INVALID"
    elif n == 9:
        for key in ("approved", "expires_at"):
            p = profile_file(tmp_path, v2({"v": 2, key: True}))
            with pytest.raises(ProfileError, match="SAWE takes no authorization"):
                Composition([Offered(offered)]).resolve(p, tmp_path / "domains")
    elif n == 10:
        for data in ({"schema_version": 3, "name": "p", "domain": SOFTWARE, "preset": "dev.x@1", "config": {}},
                     {"schema_version": True, "name": "p", "domain": SOFTWARE, "preset": "dev.x@1", "config": {}}):
            p = profile_file(tmp_path, json.dumps(data))
            with pytest.raises(ProfileError, match="schema_version|unsupported"):
                Composition([Offered(offered)]).resolve(p, tmp_path / "domains")
        p = profile_file(tmp_path, "true")
        with pytest.raises(ProfileError):
            Composition([Offered(offered)]).resolve(p, tmp_path / "domains")
    else:
        raise AssertionError(n)


@pytest.mark.parametrize("row", range(1, 11), ids=[f"T1-{n}" for n in range(1, 11)])
def test_t1_what_is_read(row, tmp_path):
    _t1_row(row, tmp_path)


def test_t1_refusals_reach_whoami_and_diagnose(tmp_path, monkeypatch, capsys):
    domain(tmp_path)
    one = make_preset()
    runtime = Offered({one.ref: one})
    cases = [
        (v2({"extra": 1}), "OVERRIDE_NOT_OPEN", "config.extra"),
        (v2({}), "PARAMETER_MISSING", "config.v"),
        (v2({"v": 2}, preset="dev.nope@1"), "PRESET_UNKNOWN", "preset"),
    ]
    for data, code, at in cases:
        profile_file(tmp_path, data)
        capabilities.main(["--profile", "p", "--consumer", "c", "host.whoami@1", "{}"], runtimes=[runtime],
                          config_dir=tmp_path, state_dir=tmp_path / "state")
        out, _ = capsys.readouterr()
        told = json.loads(out)
        assert told["result"]["recognized"] is False and told["result"]["why"] == code
        capabilities.main(["host.diagnose@1", "{}"], runtimes=[runtime], config_dir=tmp_path, state_dir=tmp_path / "state")
        out, _ = capsys.readouterr()
        checks = {c["check"]: c for c in json.loads(out)["details"]["checks"]}
        assert not checks["profile:p"]["ok"] and at in checks["profile:p"]["detail"]
        assert not (tmp_path / "state").exists()
    # A wrong preset file is only noticed by who names a preset.
    folder = tmp_path / "bad"
    folder.mkdir()
    (folder / "one.jsonc").write_text('{}', encoding="utf-8")
    profile_file(tmp_path, {"schema_version": 1, "name": "p", "domain": SOFTWARE, "config": {}})
    capabilities.main(["host.diagnose@1", "{}"], runtimes=[Folder(folder)], config_dir=tmp_path, state_dir=tmp_path / "state")
    told = json.loads(capsys.readouterr().out)
    checks = {c["check"]: c for c in told.get("result", told.get("details"))["checks"]}
    assert checks["profile:p"]["ok"]


# --- PR-02 · the table T2, against an oracle that imports nothing of SAWE ---------------------------------------------------------------

def test_the_t2_oracle_imports_nothing_of_sawe():
    tree = ast.parse((ROOT / "tests/preset_oracle.py").read_text(encoding="utf-8"))
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert imported == {"__future__"}


def _test_preset() -> presets.Preset:
    return presets.Preset("t", 1, SOFTWARE, "test preset", json.loads(json.dumps(oracle.PRESET_CONFIG)),
                          oracle.OPEN, oracle.REQUIRED)


def _resolve_t2(tmp_path, config):
    p = profile_file(tmp_path, v2(config, preset="t@1"))
    raw = presets.read(p)
    assert raw.config == config
    return presets.resolved(raw, {"t@1": _test_preset()}, SOFTWARE)


def test_t2_what_is_resolved(tmp_path):
    for row, config, expected in oracle.T2:
        if expected[0] == "ok":
            got = _resolve_t2(tmp_path, config)
            assert got.config == expected[1], row
            assert got.preset == "t@1"
        else:
            with pytest.raises(presets.PresetError) as told:
                _resolve_t2(tmp_path, config)
            assert (told.value.code, told.value.at) == expected[1:], row


def test_t2_two_profiles_one_after_the_other_do_not_see_each_other(tmp_path):
    preset = _test_preset()
    first = profile_file(tmp_path, v2({"b": 2, "m": {"x": [3]}}, preset="t@1"), name="one")
    second = profile_file(tmp_path, v2({"b": 9}, preset="t@1"), name="two")
    one = presets.resolved(presets.read(first), {"t@1": preset}, SOFTWARE)
    two = presets.resolved(presets.read(second), {"t@1": preset}, SOFTWARE)
    assert one.config == {"a": 1, "m": {"x": [3], "y": {"k": 1}}, "b": 2}
    assert two.config == {"a": 1, "m": {"x": [1, 2], "y": {"k": 1}}, "b": 9}
    assert preset.config == oracle.PRESET_CONFIG
    one.config["m"]["x"].append(4)
    assert preset.config == oracle.PRESET_CONFIG and two.config["m"]["x"] == [1, 2]


def test_pr09_a_refusal_reads_no_journal_runs_nothing_and_creates_no_file(tmp_path, monkeypatch):
    monkeypatch.setattr("subprocess.run", lambda *a, **k: pytest.fail("it ran a program"))
    monkeypatch.setattr("subprocess.Popen", lambda *a, **k: pytest.fail("it ran a program"))
    domain(tmp_path)
    monkeypatch.setattr("sawe.journal.Journal", lambda *a, **k: pytest.fail("it read the journal"))
    one = make_preset()
    before = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    for data in (v2({"v": 2, "bad": 1}), v2({}), v2({"v": 2}, preset="unknown@1")):
        profile_file(tmp_path, data)
        before = {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
        with pytest.raises(ProfileError):
            Composition([Offered({one.ref: one})]).resolve(tmp_path / "profiles/p.json", tmp_path / "domains")
        assert {p.relative_to(tmp_path): p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == before
        assert not (tmp_path / "state").exists()


# --- PR-03 · profiles of version 1 keep the same answer and the same refusal ---------------------------------------------------------------

V1_FILES = [
    ROOT / "integration/profiles/acessilia-observe.json",
    ROOT / "integration/profiles/acessilia-toolbox-observe.json",
    ROOT / "examples/documents/profiles/documents.json",
    ROOT / "examples/profiles/demo-a.json",
    ROOT / "examples/profiles/demo-b.json",
]


def test_pr03_every_shipped_v1_profile_is_read_as_before():
    for path in V1_FILES:
        raw = json.loads(path.read_text(encoding="utf-8"))
        profile = presets.read(path)
        assert profile.config == raw["config"] and profile.preset is None and profile.given == ()
        assert profile.name == raw["name"] and profile.domain == raw["domain"] and profile.file == path


def test_pr03_v1_cases_keep_their_refusals_and_the_same_text(tmp_path):
    with pytest.raises(ProfileError, match=r"^missing profile: "):
        presets.read(tmp_path / "absent.json")
    p = profile_file(tmp_path, {"schema_version": 1, "name": "p", "domain": SOFTWARE, "config": {"approved": True}})
    with pytest.raises(ProfileError, match=r"^profile: SAWE takes no authorization: approved$"):
        presets.read(p)
    p = profile_file(tmp_path, {"schema_version": 1, "name": "p", "domain": SOFTWARE, "config": {}, "extra": 1})
    with pytest.raises(ProfileError, match=r"^profile: unknown keys: extra$"):
        presets.read(p)
    for wrong in (3, True):
        p = profile_file(tmp_path, {"schema_version": wrong, "name": "p", "domain": SOFTWARE, "config": {}})
        with pytest.raises(ProfileError) as told:
            presets.read(p)
        assert str(told.value) == "unsupported schema_version (expected 1)"
    p = profile_file(tmp_path, {"name": "p", "domain": SOFTWARE, "config": {}})
    with pytest.raises(ProfileError) as told:
        presets.read(p)
    assert str(told.value) == "unsupported schema_version (expected 1)"
    p = profile_file(tmp_path, "[]")
    with pytest.raises(ProfileError, match=r"^profile must be an object$"):
        presets.read(p)


def test_pr03_v1_keeps_accepting_what_the_strict_reader_refuses(tmp_path):
    # A repeated key: the common reader keeps the last one, as it always did.
    text = ('{"schema_version": 1, "name": "first", "name": "second", "domain": "software-development", '
            '"config": {"k": 1}}')
    p = profile_file(tmp_path, text)
    profile = presets.read(p)
    assert profile.name == "second" and profile.preset is None
    # A v2 with a repeated key does not fall to the common reader.
    v2_text = ('{"schema_version": 2, "name": "first", "name": "second", "domain": "software-development", '
               '"preset": "dev.x@1", "config": {"v": 2}}')
    p = profile_file(tmp_path, v2_text)
    with pytest.raises(ProfileError):
        presets.read(p)
    # A v1 with a comment is refused, as before.
    p = profile_file(tmp_path, "// no\n" + text)
    with pytest.raises(ProfileError, match=r"^invalid JSON in "):
        presets.read(p)


# --- PR-04 · resolution in one place, and resolved profiles reach the readers ---------------------------------------------------------------

def test_pr04_only_the_presets_reader_loads_a_profile():
    callers = []
    for file in (ROOT / "src").rglob("*.py"):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        if any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "load_profile"
               for n in ast.walk(tree)):
            callers.append(file.relative_to(ROOT).as_posix())
    assert callers == ["src/sawe/presets.py"]
    for name in ("src/sawe/composition.py", "src/sawe/requests.py", "src/sawe_orca/runtime.py", "src/sawe_orca/setup.py"):
        assert "load_profile" not in (ROOT / name).read_text(encoding="utf-8")


def test_pr04_readers_receive_the_resolved_profile(tmp_path):
    domain(tmp_path)
    offered = presets.offered(ROOT / "src/sawe_orca/presets")
    profile_file(tmp_path, v2({"repository": "a/b"}, preset="dev.full-review@1"))

    class Seen(Offered):
        def __init__(self):
            super().__init__(offered)
            self.checked, self.doctored = [], []

        def check_profile(self, profile):
            self.checked.append(profile)

        def doctor(self, layout):
            return []

        def doctor_profile(self, layout, profile):
            self.doctored.append(profile)
            return []

    runtime = Seen()
    from sawe.composition import Composition as C
    composition = C([runtime])
    seen, definition, _ = composition.resolve(tmp_path / "profiles/p.json", tmp_path / "domains")
    assert seen.config["repository"] == "a/b" and seen.config["lifecycle"] and seen.preset == "dev.full-review@1"
    ctx = requests.Context(SimpleNamespace(config_dir=str(tmp_path), state_dir=str(tmp_path / "state"), profile="p", name="p"), composition)
    checks = requests.doctor(ctx)["checks"]
    assert any(c["check"] == "profile:p" and c["ok"] for c in checks)
    assert runtime.checked and runtime.checked[-1].config["repository"] == "a/b" and runtime.checked[-1].config["lifecycle"]
    assert runtime.doctored and runtime.doctored[-1].config["repository"] == "a/b" and runtime.doctored[-1].config["lifecycle"]
    # _described returns the resolved profile too, and profile.show shows the resolved keys.
    found, _, none = requests._described(composition, ctx.layout, "p")
    assert found.config["repository"] == "a/b" and found.config["lifecycle"] and none is runtime
    shown = requests.profile(ctx)
    assert "lifecycle" in shown["config_keys"] and "repository" in shown["config_keys"]


def test_rv03_doctor_profile_of_another_domain_returns_nothing_without_software_rules(tmp_path):
    from sawe.layout import ConfigLayout
    from sawe_orca.runtime import OrcaRuntime

    domain(tmp_path, "documents-demo", "extract")
    layout = ConfigLayout(tmp_path)
    profile = ProjectProfile(name="d", file=tmp_path / "profiles/d.json", domain="documents-demo",
                             config={"operations": [{"x": 1}]})
    assert OrcaRuntime.doctor_profile(layout, profile) == []
    # Even an old software declaration is of another domain, and is not judged by the rules of software.
    old = ProjectProfile(name="d", file=profile.file, domain="documents-demo",
                         config={"operations": {"compliance": {"*": {"authorization": ["unknown"]}}}})
    assert OrcaRuntime.doctor_profile(layout, old) == []
    # The same when the domain is given by a path.
    by_path = ProjectProfile(name="d", file=profile.file, domain="../domains/documents-demo",
                             config={"operations": {"compliance": {"*": {"authorization": ["unknown"]}}}})
    assert OrcaRuntime.doctor_profile(layout, by_path) == []


def test_rv03_core_doctor_calls_doctor_profile_only_on_the_runtime_of_the_profile_domain(tmp_path):
    domain(tmp_path, "documents-demo", "extract")
    profile_file(tmp_path, {"schema_version": 1, "name": "p", "domain": "documents-demo", "config": {}})

    class Runtime(Offered):
        def __init__(self, name):
            super().__init__()
            self.domain, self.doctored = name, []

        def check_profile(self, profile):
            pass

        def doctor(self, layout):
            return [{"check": f"doctor:{self.domain}", "ok": True}]

        def doctor_profile(self, layout, profile):
            self.doctored.append(profile.name)
            return [{"check": f"profile:{profile.name}:acp-validator", "ok": True}]

    software, documents = Runtime(SOFTWARE), Runtime("documents-demo")
    ctx = requests.Context(SimpleNamespace(config_dir=str(tmp_path), state_dir=str(tmp_path / "state"), profile="p", name="p"),
                           Composition([software, documents]))
    checks = requests.doctor(ctx)["checks"]
    assert software.doctored == [] and documents.doctored == ["p"]
    assert any(c["check"] == "profile:p:acp-validator" for c in checks)


def test_consumers_are_judged_after_resolution_not_before(tmp_path):
    domain(tmp_path)
    offered = presets.offered(ROOT / "src/sawe_orca/presets")
    # An invalid consumer in the profile, and a missing required point: resolution refuses first, with the preset code.
    profile_file(tmp_path, v2({"operations": {"consumers": {"c": {"capabilities": ["no.such@1"]}}}}, preset="dev.full-review@1"))
    with pytest.raises(presets.PresetError) as told:
        Composition([Offered(offered)]).resolve(tmp_path / "profiles/p.json", tmp_path / "domains")
    assert told.value.code == "PARAMETER_MISSING"
    # The preset supplies an invalid consumer, and the profile gives nothing: it is judged after resolution, and the code is told.
    bad = presets.Preset("dev.bad", 1, SOFTWARE, "bad consumers", {
        "operations": {"consumers": {"c": {"capabilities": []}}}}, (), ())
    profile_file(tmp_path, v2({}, preset="dev.bad@1"))
    with pytest.raises(ProfileError) as told:
        Composition([Offered({bad.ref: bad})]).resolve(tmp_path / "profiles/p.json", tmp_path / "domains")
    assert told.value.code == "CONSUMERS_INVALID"


# --- PR-12 · the JSON Schema in tests refuses what the reader refuses -----------------------------------------------------------------------

SCHEMA = json.loads((ROOT / "tests/fixtures/presets/preset.schema.json").read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)


def test_pr12_the_schema_takes_the_three_distributed_presets():
    from sawe_orca.runtime import OrcaRuntime
    from sawe_orca import setup as _setup  # noqa: F401
    files = [*sorted((ROOT / "src/sawe_orca/presets").glob("*.jsonc")),
             ROOT / "examples/documents/presets/checked-export.jsonc"]
    assert len(files) == 3
    for file in files:
        data = json.loads(file.read_text(encoding="utf-8"))
        assert list(VALIDATOR.iter_errors(data)) == []
        presets.load(file)


def test_pr12_the_schema_and_the_reader_refuse_the_same_bad_presets(tmp_path):
    """Structural failures that the schema expresses are refused by both; reader-only limits are tested here and below."""
    good = json.loads((ROOT / "src/sawe_orca/presets/full-review.jsonc").read_text(encoding="utf-8"))
    bad = [
        {**good, "extra": 1},
        {k: v for k, v in good.items() if k != "open"},
        {**good, "schema": "other@1"},
        {**good, "id": "1bad"},
        {**good, "version": 0},
        {**good, "version": True},
        {**good, "domain": ""},
        {**good, "description": ""},
        {**good, "config": []},
        {**good, "open": ["bad point"]},
        {**good, "open": ["a", "a"]},
        {**good, "required": ["bad point"]},
        {**good, "required": ["a", "a"]},
    ]
    for index, data in enumerate(bad):
        assert list(VALIDATOR.iter_errors(data)), index
        path = tmp_path / f"bad{index}.jsonc"
        path.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(presets.PresetError) as told:
            presets.load(path)
        assert told.value.code == "PRESET_INVALID", index
    # What only the reader sees: a repeated key, size and depth.
    text = (ROOT / "src/sawe_orca/presets/full-review.jsonc").read_text(encoding="utf-8")
    for index, raw in enumerate((
        text.replace('"version": 1,', '"version": 1, "version": 1,'),
        json.dumps(good) + " " * (64 * 1024),
        json.dumps(good).replace('"config": {', '"config": {"deep": ' + "[" * 17 + "]" * 17 + ", "),
    )):
        path = tmp_path / f"reader{index}.jsonc"
        path.write_text(raw, encoding="utf-8")
        with pytest.raises(presets.PresetError) as told:
            presets.load(path)
        assert told.value.code == "PRESET_INVALID"


def test_pr12_semantic_preset_errors_are_refused_by_the_reader(tmp_path):
    """The schema in tests/ guarantees the structural form; these semantic limits are the reader's alone."""
    good = json.loads((ROOT / "src/sawe_orca/presets/full-review.jsonc").read_text(encoding="utf-8"))
    semantic = (
        {**good, "required": ["not-open"]},
        {**good, "open": ["repository", "repository.x"]},
        {**good, "domain": "   "},
        {**good, "description": "   "},
        {**good, "config": {**good["config"], "limit": 1.5}},
        {**good, "config": {**good["config"], "limit": 10000000000}},
    )
    for index, data in enumerate(semantic):
        assert list(VALIDATOR.iter_errors(data)) == [], index  # the schema accepts what only the reader refuses
        path = tmp_path / f"semantic{index}.jsonc"
        path.write_text(json.dumps(data), encoding="utf-8")
        with pytest.raises(presets.PresetError) as told:
            presets.load(path)
        assert told.value.code == "PRESET_INVALID", index


# --- PR-13 · presets are read from the package, and their digests are pinned -----------------------------------------------------------------

def test_pr13_presets_are_offered_from_the_package_and_their_digests_match_the_table():
    from sawe_orca.runtime import OrcaRuntime
    table = json.loads((ROOT / "tests/fixtures/presets/digests.json").read_text(encoding="utf-8"))
    software = OrcaRuntime().presets
    from test_documents import demo
    documents = demo.DocumentsHost().presets
    found = {**software, **documents}
    assert set(found) == set(table) == {"dev.full-review@1", "dev.review-by-impact@1", "documents.checked-export@1"}
    for ref, preset in found.items():
        assert preset.digest == table[ref], ref
    # A comment or another order says the same; a changed description or value does not.
    one = presets.load(ROOT / "src/sawe_orca/presets/full-review.jsonc")
    text = (ROOT / "src/sawe_orca/presets/full-review.jsonc").read_text(encoding="utf-8")
    path = ROOT / "tests"
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        turned = Path(folder) / "turned.jsonc"
        turned.write_text("// a comment\n" + text, encoding="utf-8")
        assert presets.load(turned).digest == one.digest
        changed = json.loads(text)
        changed["description"] += " Outra."
        turned.write_text(json.dumps(changed), encoding="utf-8")
        assert presets.load(turned).digest != one.digest


# --- PR-14 · the documents say the format, the points, the codes and that the 1.5.0 does not read version 2 -------------------------------

def test_pr14_current_and_public_surface_document_the_new_profile_format():
    for name in ("docs/architecture/current.md", "docs/architecture/public-surface.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        for needle in ("sawe.preset@1", "PRESET_UNKNOWN", "PRESET_DOMAIN", "PRESET_INVALID", "OVERRIDE_NOT_OPEN",
                       "PARAMETER_MISSING", "variants.conditions", "library", "1.5.0", "PROFILE_UNREADABLE"):
            assert needle in text, (name, needle)
