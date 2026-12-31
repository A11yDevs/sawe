"""wheel_checks.py CHECKOUT VERSAO : checagens sobre a wheel INSTALADA. Rode com `<venv>/bin/python -I`.

1. versão declarada; 2. pacotes em site-packages, idênticos aos de src/ do checkout; 3. módulos .clp e máquinas .jsonc presentes;
4. um registro por nome, no domínio documental, funciona; 5. o journal que ele cria segue em user_version=1. Precisa do OPA no PATH.
"""
import json, shutil, sqlite3, subprocess, sys, tempfile
from importlib import metadata
from pathlib import Path

import sawe, sawe_dev, sawe_orca

root, version, ok = Path(sys.argv[1]).resolve(), sys.argv[2], []


def check(n, good, what):
    ok.append(bool(good)); print(f"{n}. {'ok  ' if good else 'FAIL'} {what}")


check(1, metadata.version("sawe-engine") == version, metadata.version("sawe-engine"))
site = Path(sawe.__file__).parent.parent
tree = lambda base: {str(p.relative_to(base)): p.read_bytes() for k in ("sawe", "sawe_dev", "sawe_orca")  # noqa: E731
                     for p in (base / k).rglob("*") if p.suffix in (".py", ".clp", ".jsonc", ".json", ".rego", ".txt")}
installed, source = tree(site), tree(root / "src")
check(2, site.name == "site-packages" and installed == source, f"{len(installed)} arquivos em {site}")
rules, machines = ([n for n in installed if n.endswith(kind)] for kind in (".clp", ".jsonc"))
check(3, rules and machines, f"{len(rules)} arquivos .clp, {len(machines)} .jsonc")
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp, "documents"); shutil.copytree(root / "examples/documents", d, ignore=shutil.ignore_patterns("__pycache__", "state"))
    got = subprocess.run([sys.executable, "-I", str(d / "documents_demo.py"), "--profile", "documents", "--consumer", "coordinator", "--mode", "execute",
                          "workflow.next@1", '{"target":"report"}'], capture_output=True, text=True, cwd=d)
    told = json.loads(got.stdout or "{}")
    check(4, got.returncode == 0 and told.get("status") == "ok", f"workflow.next@1 {told.get('status')} {got.stderr[-200:]}")
    journals = list(d.rglob("journal.db")); versions = []
    for one in journals:
        db = sqlite3.connect(one); versions.append(db.execute("pragma user_version").fetchone()[0]); db.close()
    check(5, versions == [1], f"user_version {versions}")
print("todas ok" if all(ok) else "FALHOU"); sys.exit(not all(ok))
