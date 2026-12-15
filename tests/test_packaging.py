from pathlib import Path

ROOT = Path(__file__).parents[1]
SRC = ROOT / "src"


def test_no_application_specific_configuration_in_source():
    for file in SRC.rglob("*"):
        if file.is_file() and file.suffix in {".py", ".rego", ".json", ".toml", ".md"}:
            text = file.read_text(encoding="utf-8", errors="ignore").lower()
            assert "acessilia" not in text, f"application-specific name in {file}"
            assert "workflow v1." not in text, f"workflow-specific rule in {file}"


def test_no_embedded_policies_in_integration_package():
    assert not (SRC / "sawe_orca/policies").exists()


def _imports(file: Path) -> set[str]:
    import ast
    tree = ast.parse(file.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module.split(".")[0])
    return modules


def test_kernel_does_not_import_integration_or_external_domains():
    for file in (SRC / "sawe").glob("*.py"):
        modules = _imports(file)
        assert "sawe_orca" not in modules, file
        if file.name != "opa.py":
            assert "subprocess" not in modules, file
