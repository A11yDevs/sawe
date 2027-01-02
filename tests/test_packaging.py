"""Boundaries: what each package may know. Behaviour is in test_documents.py."""
import ast
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[1]
SRC = ROOT / "src"
# Who may import whom. Nothing else of this project may be imported.
LAYERS = {"sawe": {"sawe"}, "sawe_dev": {"sawe", "sawe_dev"}, "sawe_orca": {"sawe", "sawe_dev", "sawe_orca"}}
# The one kernel module that runs a program: the policy engine.
RUNS_PROGRAMS = {"opa.py"}


def test_no_application_specific_configuration_in_source():
    for file in SRC.rglob("*"):
        if file.is_file() and file.suffix in {".py", ".rego", ".json", ".toml", ".md"}:
            text = file.read_text(encoding="utf-8", errors="ignore").lower()
            assert "acessilia" not in text, f"application-specific name in {file}"
            assert "workflow v1." not in text, f"workflow-specific rule in {file}"


def test_no_embedded_policies_in_integration_package():
    assert not (SRC / "sawe_orca/policies").exists()


def _package(file: Path, level: int) -> str:
    """The top package a relative import of ``file`` stays in. One that climbs out of it names no package of this project."""
    base = file.parent
    for _ in range(level - 1):
        base = base.parent
    inside = base.relative_to(SRC).parts if base.is_relative_to(SRC) else ()
    return inside[0] if inside else base.name


def _imports(file: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            modules.add(node.module.split(".")[0] if node.module and not node.level else _package(file, node.level))
    return modules


def test_a_relative_import_is_of_the_package_it_is_in(tmp_path):
    nested = SRC / "sawe" / "effect_verification" / "evaluate.py"
    assert _package(nested, 1) == _package(nested, 2) == _package(SRC / "sawe" / "rules.py", 1) == "sawe"
    assert _package(SRC / "sawe_dev" / "effects.py", 1) == "sawe_dev"
    assert _package(nested, 3) == "src"  # out of every package: no layer allows it


def test_dependencies_point_to_the_kernel():
    for package, allowed in LAYERS.items():
        files = list((SRC / package).rglob("*.py"))
        assert files
        for file in files:
            extra = {m for m in _imports(file) if m not in sys.stdlib_module_names} - allowed
            if file == SRC / "sawe" / "rules.py":
                extra -= {"clips"}
            if file == SRC / "sawe" / "capabilities.py":
                extra -= {"ctk"}
            assert not extra, f"{file} imports {extra}"


def test_only_adapters_and_the_policy_engine_run_programs():
    for package in ("sawe", "sawe_dev"):
        for file in (SRC / package).rglob("*.py"):
            if file.name not in RUNS_PROGRAMS:
                assert not {"subprocess", "socket", "http"} & _imports(file), file
                assert "urllib.request" not in file.read_text(), file


def test_the_versions_of_python_are_the_ones_that_are_tested():
    """The engine of the rules has native code: where nobody tried it, it is not offered."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    tested = re.findall(r"'3\.(\d+)'", re.search(r"python: \[(.*)\]", (ROOT / ".github/workflows/ci.yml").read_text())[1])
    assert project["requires-python"] == f">=3.{tested[0]},<3.{int(tested[-1]) + 1}"
    assert any(d.startswith("clipspy") for d in project["dependencies"])


def test_nothing_is_imported_by_a_configured_name():
    for file in SRC.rglob("*.py"):
        assert not re.search(r"import_module|__import__|entry_points|\bexec\(|\beval\(", file.read_text()), file


RULES = [*SRC.rglob("*.clp"), *(ROOT / "examples").rglob("*.clp")]


def _code(file: Path) -> str:
    """Rules without their comments."""
    return re.sub(r";[^\n]*", "", re.sub(r'"(?:\\.|[^"\\])*"', lambda m: m[0].replace(";", ","), file.read_text(encoding="utf-8")))


def test_every_file_of_rules_is_named_in_the_source_next_to_it():
    """None is loaded from a place that is configured or read, and none is left out of the package.

    The rules of a module are in the folder ``rules`` next to it, and it names each one by a fixed path.
    """
    assert RULES
    for file in RULES:
        assert file.parent.name == "rules", file
        named = f'Path(__file__).parent / "rules" / "{file.name}"'
        assert any(named in p.read_text() for p in file.parent.parent.glob("*.py")), file
    for file in [*SRC.rglob("*.py"), *(ROOT / "examples").rglob("*.py")]:
        for call in re.findall(r"\bModule\((.*)", file.read_text()):
            assert re.match(r'"[\w.]+", \d+, Path\(__file__\)\.parent / "rules" / "\w+\.clp"\)', call), (file, call)


def test_the_rules_and_the_machines_go_in_the_package():
    """``rules/*.clp`` and ``machines/*.jsonc`` are package data of every package that has them; presets are package data of the host
    that offers them. Besides them only what ``sawe-setup`` copies and the list of what ``install.sh`` installs are."""
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]
    assert data == {"*": ["rules/*.clp", "machines/*.jsonc"],
                    "sawe_orca": ["domains/*/domain.json", "domains/*/policies/*.rego", "presets/*.jsonc", "profiles/*.json",
                                  "policies.json", "requirements.txt"]}
    for file in [*SRC.rglob("*.clp"), *SRC.rglob("*.jsonc")]:
        assert (file.parent.parent / "__init__.py").is_file(), file


def test_rules_only_conclude():
    """They reach nothing outside, set no order among themselves, always end, and take back nothing that was concluded."""
    banned = re.compile(r"\((?:open|close|printout|print|println|read(?:line|-number)?(?=\s*\)|\s+(?:t|stdin)\b)|format|system|load\*?|batch\*?|bload|save|bsave|remove|rename|eval|build|"
                        r"get-\w+|set-\w+|while|loop-for-count|retract|undefrule|clear|reset|run|halt|exit|random|seed|time|gensym\*?|defglobal)\b|salience")
    for file in RULES:
        assert not banned.search(_code(file)), (file, banned.search(_code(file)))
        for rule in re.findall(r"\(defrule\s+(\S+)(.*?)(?=\n\(def|\Z)", _code(file), re.S):
            assert "(logical" in rule[1], f"{file}: {rule[0]} concludes something that nothing supports"


def test_the_rules_of_the_kernel_have_no_words_of_a_domain():
    words = re.compile(r"\b(?:pull|pr|issue|merge|github|orca|acp|reviewer|developer|architect|finding|report|head|publication|document|export)s?\b", re.I)
    for file in (SRC / "sawe").rglob("*.clp"):
        assert not words.search(_code(file)), (file, words.search(_code(file)))


def test_the_second_domain_only_knows_the_kernel():
    extra = {m for m in _imports(ROOT / "examples/documents/documents_demo.py") if m not in sys.stdlib_module_names}
    assert extra == {"sawe"}


def test_the_kernel_has_no_words_of_a_domain():
    """Names and strings of the code; prose may give an example."""
    words = re.compile(r"(?:^|[^a-z])(pull|pr|issue|merge|worktree|github|orca|acp|reviewer|developer|architect|head_sha|"
                       r"document|export)(?:$|[^a-z])")
    for file in (SRC / "sawe").rglob("*.py"):
        tree = ast.parse(file.read_text(encoding="utf-8"))
        prose = {id(n.body[0].value) for n in ast.walk(tree)
                 if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef)) and n.body
                 and isinstance(n.body[0], ast.Expr)}
        for node in ast.walk(tree):
            text = (node.id if isinstance(node, ast.Name) else node.arg if isinstance(node, (ast.arg, ast.keyword)) else
                    node.attr if isinstance(node, ast.Attribute) else node.name if isinstance(node, ast.FunctionDef) else
                    node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in prose
                    else None)
            assert not (text and words.search(text.lower())), f"{file}:{node.lineno}: {text}"


def _named(file: Path) -> set[str]:
    """Every module that ``file`` may import, by its whole name: of ``from a import b``, both ``a`` and ``a.b``."""
    base = file.parent.relative_to(SRC).parts if file.is_relative_to(SRC) else ()
    named: set[str] = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            named.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            inside = base[:len(base) - node.level + 1] if node.level else ()
            module = ".".join([*inside, *([node.module] if node.module else [])])
            named.update([module, *(f"{module}.{alias.name}" for alias in node.names)])
    return named


def _uses_qualification(file: Path) -> bool:
    return any(name == "sawe.qualification" or name.startswith("sawe.qualification.") for name in _named(file))


def test_q1_11_nothing_that_runs_imports_the_qualification():
    own = SRC / "sawe" / "qualification"
    files = [f for f in [*SRC.rglob("*.py"), *(ROOT / "examples").rglob("*.py")] if not f.is_relative_to(own)]
    assert files and not [f for f in files if _uses_qualification(f)]


# How the owner of a machine names its file: a fixed one, in the folder ``machines`` next to the module (SEP-0004, E2-10).
MACHINE = re.compile(r'Machine\.load\(Path\(__file__\)\.parent / "machines" / "(\w+\.jsonc)"\)')
# How a host offers the presets next to it: the folder ``presets``, read only by ``sawe.presets``.
PRESET = re.compile(r'presets\.offered\(Path\(__file__\)\.parent / "presets"\)')


def test_q2d_10_nothing_that_runs_reads_a_table_in_jsonc_nor_needs_what_checks_one():
    """Only a machine is read from JSONC, by ``sawe.machine``; only a preset is read from JSONC, by ``sawe.presets``, which needs nothing
    that is installed for it. No other module reads JSONC."""
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    asked = {name: [d for d in needed if "jsonschema" in d] for name, needed in
             {"": project["dependencies"], **project["optional-dependencies"]}.items()}
    assert asked.pop("dev") == ["jsonschema>=4.18,<5"] and not any(asked.values())
    files = [f for d in (SRC, ROOT / "examples") for f in d.rglob("*") if f.is_file() and f.suffix != ".pyc"
             and not any(part.endswith(".egg-info") for part in f.parts)]  # what a build says of the files is none of them
    assert files and not [f for f in files if f.suffix == ".jsonc" and f.parent.name not in ("machines", "presets")]
    # Only the preset reader names ``.jsonc``; a host only calls ``presets.offered`` on the folder next to it.
    def named_in(file):
        text = PRESET.sub("", MACHINE.sub("", file.read_text(encoding="utf-8")))
        return b".jsonc" in text.encode()
    readers = [f for f in files if f.suffix == ".py" and named_in(f) and f != SRC / "sawe" / "presets.py"]
    assert readers == [] and named_in(SRC / "sawe" / "presets.py")
    assert not [f for f in files if f.suffix != ".py" and b".jsonc" in f.read_bytes()]
    assert not [f for f in files if f.suffix == ".py" and {n.split(".")[0] for n in _named(f)} & {"jsonschema", "declared_tables"}]


def test_e2_10_every_machine_is_named_in_the_source_next_to_it():
    machines = {f for d in (SRC, ROOT / "examples") for f in d.rglob("*.jsonc") if f.parent.name == "machines"}
    named = {file.parent / "machines" / name for d in (SRC, ROOT / "examples") for file in d.rglob("*.py")
             for name in MACHINE.findall(file.read_text(encoding="utf-8"))}
    assert machines and named == machines
    for file in [*SRC.rglob("*.py"), *(ROOT / "examples").rglob("*.py")]:  # none is read from anywhere else
        text = file.read_text(encoding="utf-8")
        assert len(MACHINE.findall(text)) == len(re.findall(r"\bMachine(?:\.load)?\(", text)), file


def test_e2_10_every_preset_is_offered_by_the_host_next_to_it():
    """Every preset file is in a ``presets`` folder of a package or example, and a host module next to it offers that folder."""
    presets = {f for d in (SRC, ROOT / "examples") for f in d.rglob("*.jsonc") if f.parent.name == "presets"}
    offered = {file.parent / "presets" for d in (SRC, ROOT / "examples") for file in d.rglob("*.py")
               if PRESET.search(file.read_text(encoding="utf-8"))}
    assert presets and offered == {f.parent for f in presets}
    for file in presets:
        assert (file.parent.parent / "__init__.py").is_file() or file.parent.parent == ROOT / "examples" / "documents", file
        assert any(PRESET.search(one.read_text(encoding="utf-8")) for one in file.parent.parent.glob("*.py")), file


def test_e2_11_a_machine_is_no_part_of_the_public_surface():
    """That the installed wheel reads its machine is asked of the wheel, in ``wheel_surface.py`` (CI, job ``package``)."""
    assert "follow.jsonc" in (ROOT / "tests/wheel_surface.py").read_text()
    for file in ("tests/fixtures/public_surface/surface-1.json", "docs/architecture/public-surface.md"):
        assert "machine" not in (ROOT / file).read_text(encoding="utf-8"), file


def test_q1_11_every_way_to_import_it_is_seen(tmp_path, monkeypatch):
    monkeypatch.setitem(globals(), "SRC", tmp_path)
    file = tmp_path / "sawe" / "sub" / "module.py"
    file.parent.mkdir(parents=True)
    for text in ("import sawe.qualification", "import sawe.qualification as q", "from sawe import qualification",
                 "from sawe.qualification import Table", "from .. import qualification", "from ..qualification import Table",
                 "def f():\n    from sawe import qualification"):
        file.write_text(text)
        assert _uses_qualification(file), text
    for text in ("import sawe", "from . import qualification", "from sawe.rules import Rules"):
        file.write_text(text)
        assert not _uses_qualification(file), text


def test_q1_11_the_qualification_goes_in_the_wheel_and_not_in_the_public_surface():
    """That the installed wheel has it is asked of the wheel, in ``wheel_surface.py`` (CI, job ``package``)."""
    setuptools = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["setuptools"]
    assert setuptools["packages"] == {"find": {"where": ["src"]}}
    assert (SRC / "sawe" / "qualification" / "__init__.py").is_file()
    assert "sawe.qualification" in (ROOT / "tests/wheel_surface.py").read_text()
    for file in ("tests/fixtures/public_surface/surface-1.json", "docs/architecture/public-surface.md"):
        assert "qualification" not in (ROOT / file).read_text(encoding="utf-8"), file
