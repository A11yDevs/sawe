"""Boundaries: what each package may know. Behaviour is in test_documents.py."""
import ast
import re
import sys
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


def _imports(file: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            modules.add(node.module.split(".")[0] if node.module and not node.level else file.parent.name)
    return modules


def test_dependencies_point_to_the_kernel():
    for package, allowed in LAYERS.items():
        files = list((SRC / package).rglob("*.py"))
        assert files
        for file in files:
            extra = {m for m in _imports(file) if m not in sys.stdlib_module_names} - allowed
            assert not extra, f"{file} imports {extra}"


def test_only_adapters_and_the_policy_engine_run_programs():
    for package in ("sawe", "sawe_dev"):
        for file in (SRC / package).rglob("*.py"):
            if file.name not in RUNS_PROGRAMS:
                assert not {"subprocess", "socket", "http"} & _imports(file), file
                assert "urllib.request" not in file.read_text(), file


def test_nothing_is_imported_by_a_configured_name():
    for file in SRC.rglob("*.py"):
        assert not re.search(r"import_module|__import__|entry_points|\bexec\(|\beval\(", file.read_text()), file
