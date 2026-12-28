"""wheel_checks.py CHECKOUT VERSAO : checagens sobre a wheel INSTALADA. Rode com `<venv>/bin/python -I`.

1. versão declarada; 2. pacotes em site-packages, idênticos aos de src/ do checkout; 3. módulos .clp e máquinas .jsonc presentes;
4. o fundamento de um passo guiado real, no domínio documental, grava essa versão; 5. o journal segue em user_version=1.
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
                     for p in (base / k).rglob("*") if p.suffix in (".py", ".clp", ".jsonc")}
installed, source = tree(site), tree(root / "src")
check(2, site.name == "site-packages" and installed == source, f"{len(installed)} arquivos em {site}")
rules, machines = ([n for n in installed if n.endswith(kind)] for kind in (".clp", ".jsonc"))
check(3, rules and machines, f"{len(rules)} arquivos .clp, {len(machines)} .jsonc")
with tempfile.TemporaryDirectory() as tmp:
    d = Path(tmp, "documents"); shutil.copytree(root / "examples/documents", d, ignore=shutil.ignore_patterns("__pycache__"))
    profile = d / "profiles/documents.json"; told = json.loads(profile.read_text()); told["config"]["planning"] = "documents.planning@1"
    profile.write_text(json.dumps(told))
    def step(*more):
        got = subprocess.run([sys.executable, str(d / "documents_demo.py"), "--config-dir", str(d), "--state-dir", f"{tmp}/state", "step",
                              "report", "--profile", "documents", "--goal", "validated", *more], capture_output=True, text=True, cwd=tmp)
        return got.returncode, json.loads(got.stdout or "{}")
    asked = step()[1]; code, done = step("--confirm", asked.get("proposal_sha256") or "0", "--live")
    db = sqlite3.connect(f"{tmp}/state/journal.db")
    basis = [json.loads(r[0]) for r in db.execute("select detail from events where kind='guided_basis'")]
    check(4, code == 0 and [b["package_version"] for b in basis] == [version], f"step {done.get('status')}; package_version {[b['package_version'] for b in basis]}")
    check(5, db.execute("pragma user_version").fetchone()[0] == 1, "user_version=1"); db.close()
print("todas ok" if all(ok) else "FALHOU"); sys.exit(not all(ok))
