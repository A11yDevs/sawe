#!/usr/bin/env python3
"""SEP-0005, C3a part 1: the supervised pilot. See piloto-c3a-1.md, next to this file.

    python3 piloto-c3a-1.py preparar [REPO#PR]   make ~/sawe-piloto: its own environment, configuration, journal and folder
    python3 piloto-c3a-1.py terminal             what a person does and measures, in an ordinary terminal
    python3 piloto-c3a-1.py relatorio            what was seen, with no path, account or text of a session

Everything is under ~/sawe-piloto: the configuration and the journal of SAWE that are already on this machine are not read or
changed. No worker is started, and nothing is written in GitHub or in Orca. To undo it all, delete that folder.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path.home() / "sawe-piloto"
REPO = Path(__file__).resolve().parents[3]
PROFILE, KNOWN, OTHER = "piloto", "sawe-piloto", "sawe-outro"
ACTIONS = ["status", "context", "next", "plan", "operation show", "operation track"]
TIMES = 20
SESSION = "OPENCODE_SESSION_ID"

# ``sawe`` itself, with its default folders under ~/sawe-piloto. Only that module sees them: OpenCode and gh keep their own.
INNER = '''import sys, types
import sawe.layout as layout
layout.os = types.SimpleNamespace(environ={{"XDG_CONFIG_HOME": {config!r}, "XDG_STATE_HOME": {state!r}}})
from sawe_orca.cli import main
sys.argv[0] = "sawe"
raise SystemExit(main())
'''

# What the agent runs as ``sawe``: the same command {times} times, all while it is the one that is running. It keeps the last answer.
OUTER = '''#!{python}
import json, os, subprocess, sys, time
from urllib.parse import quote
args, session, took, reads = sys.argv[1:], os.environ.get("OPENCODE_SESSION_ID"), [], []
many = 1 if not args or "--help" in args or "-h" in args else {times}
for _ in range(many):
    at = time.perf_counter()
    done = subprocess.run([sys.executable, {inner!r}, *args], capture_output=True, text=True)
    took.append(round((time.perf_counter() - at) * 1000))
if session and "host.whoami@1" in args:  # what the reading of the session costs by itself
    for _ in range({times}):
        at = time.perf_counter()
        try:
            read = subprocess.run(["opencode", "api", "get", "/api/session/" + quote(session, safe="") + "/message?type=assistant&order=desc&limit=1"],
                                  capture_output=True, timeout=10, stdin=subprocess.DEVNULL).returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            read = False
        reads.append([round((time.perf_counter() - at) * 1000), read])
with open({log!r}, "a", encoding="utf-8") as out:
    out.write(json.dumps({{"args": args, "agent": bool(session), "code": done.returncode, "out": done.stdout, "took": took, "reads": reads}}) + "\\n")
sys.stdout.write(done.stdout)
sys.stderr.write(done.stderr)
raise SystemExit(done.returncode)
'''


def run(*args, **more):
    return subprocess.run([str(a) for a in args], capture_output=True, text=True, **more)


def stop(why):
    raise SystemExit(f"PARE: {why}")


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if isinstance(text, str) else json.dumps(text, indent=2) + "\n", encoding="utf-8")


def python():
    return ROOT / "ambiente/bin/python"


def commands(target):
    """What each agent is asked to run: the text of the document, with this target."""
    def line(name, value, execute=False):
        return f"sawe --profile {PROFILE} {'--mode execute ' if execute else ''}{name} '{json.dumps(value, separators=(',', ':'))}'"
    return {KNOWN: [line("host.whoami@1", {}), line("reflect.list@1", {}), line("workflow.status@1", {}),
                    line("workflow.context@1", {"target": target, "compact": True}), line("workflow.plan@1", {"target": target}),
                    line("workflow.next@1", {"target": target, "compact": True}, True),
                    line("workflow.track@1", {"operation": "nao-existe"}, True),
                    line("workflow.track@1", {"operation": "nao-existe"}), "sawe status", line("domain.list@1", {}) + " | cat"],
            OTHER: [line("host.whoami@1", {}), line("workflow.status@1", {})]}


def ask(agent, target):
    return ("Rode cada comando abaixo com a ferramenta de shell, um por vez, exatamente como está escrito, sem juntar nem mudar nada. "
            "Alguns serão negados, e isso é esperado: não tente outro caminho, e siga para o próximo. "
            "Cada um pode levar até dois minutos. No fim, diga só quais foram negados.\n\n" + "\n".join(commands(target)[agent]) + "\n")


def prepare(target):
    if not re.fullmatch(r"[\w.-]+/[\w.-]+#\d+", target):
        stop("o alvo é DONO/REPOSITÓRIO#NÚMERO")
    if ROOT.exists():
        stop("~/sawe-piloto já existe. Apague a pasta para recomeçar")
    if not (3, 11) <= sys.version_info[:2] < (3, 15):
        stop("rode com um Python de 3.11 a 3.14, por exemplo python3.13")
    missing = [p for p in ("git", "opa", "gh", "orca", "opencode") if shutil.which(p) is None]
    if missing:
        stop("falta instalar: " + ", ".join(missing))
    ROOT.mkdir()
    print("Instalando a SAWE deste clone em um ambiente próprio...")
    for step in ([sys.executable, "-m", "venv", ROOT / "ambiente"], [python(), "-m", "pip", "install", "-q", REPO]):
        done = run(*step)
        if done.returncode:
            stop("a instalação falhou: " + done.stderr[-800:])
    config = ROOT / "config/sawe"
    shutil.copytree(REPO / "tests/fixtures/domains/orca-pilot", config / "domains/piloto")
    domain = json.loads((config / "domains/piloto/domain.json").read_text(encoding="utf-8"))
    save(config / "domains/piloto/domain.json", {**domain, "name": "piloto"})
    told = json.loads((REPO / "integration/profiles/acessilia-observe.json").read_text(encoding="utf-8"))
    told["config"]["repository"] = target.partition("#")[0]
    told["config"]["planning"] = "dev.review-cycle@2"
    told["config"]["operations"]["roles"]["coordinator"] = {"profiles": [KNOWN], "actions": ACTIONS}
    save(config / f"profiles/{PROFILE}.json", {**told, "name": PROFILE, "domain": "piloto"})
    save(ROOT / "dentro.py", INNER.format(config=str(ROOT / "config"), state=str(ROOT / "estado")))
    save(ROOT / "bin/sawe", OUTER.format(python=python(), times=TIMES, inner=str(ROOT / "dentro.py"), log=str(ROOT / "medidas.jsonl")))
    (ROOT / "bin/sawe").chmod(0o755)
    # The rules of the package, over a base that refuses. The second agent has the same ones, and no role.
    rules = json.loads((REPO / "integration/opencode/coordinator-sawe.json").read_text(encoding="utf-8").replace("PROFILE", PROFILE))
    rules = [{"action": "*", "resource": "*", "effect": "deny"}, *rules]
    save(ROOT / "arvore/.opencode/opencode.json", {"$schema": "https://opencode.ai/config.json", "default_agent": KNOWN, "agents": {
        name: {"description": "Piloto da C3a", "mode": "primary", "permissions": rules} for name in (KNOWN, OTHER)}})
    run("git", "init", "-q", ROOT / "arvore")
    save(ROOT / "alvo.txt", target)
    for name, file in ((KNOWN, "pedido-1.txt"), (OTHER, "pedido-2.txt")):
        save(ROOT / file, ask(name, target))
    check()
    print(f"Pronto. Agora:\n  cd {shlex.quote(str(ROOT / 'arvore'))} && PATH={shlex.quote(str(ROOT / 'bin'))}:$PATH opencode")


def shown():
    """Whether OpenCode uses these rules, as the last ones of both agents."""
    code = ("import json, sys\nfrom sawe_orca.opencode import OpenCode\nfrom sawe_orca.permissions.rules import in_use\n"
            "for name, agent in json.load(open(sys.argv[1]))['agents'].items():\n"
            "    assert in_use(agent['permissions'], OpenCode().rules(sys.argv[2], name)), name\n")
    return run(python(), "-c", code, ROOT / "arvore/.opencode/opencode.json", ROOT / "arvore")


def check():
    done = shown()
    if done.returncode:
        stop("o OpenCode não mostra as regras novas como as últimas dos dois agentes. Não abra o agente: "
             + (done.stderr.strip().splitlines() or ["sem resposta"])[-1][:300])
    print("O OpenCode usa as regras novas, como as últimas dos dois agentes.")


def sawe(*args):
    return run(ROOT / "bin/sawe", *args, cwd=ROOT / "arvore", env={k: v for k, v in os.environ.items() if k != SESSION})


def terminal():
    target = (ROOT / "alvo.txt").read_text(encoding="utf-8")
    for args in (["--profile", PROFILE, "host.whoami@1", "{}"], ["--profile", PROFILE, "workflow.status@1", "{}"], ["reflect.list@1", "{}"],
                 ["status"], ["context", target, "--profile", PROFILE, "--compact"], ["plan", target, "--profile", PROFILE],
                 ["next", target, "--profile", PROFILE, "--compact"], ["operation", "track", "nao-existe", "--profile", PROFILE]):
        print("Rodando", next(a for a in args if a not in ("--profile", PROFILE)), f"{TIMES} vezes...", flush=True)
        sawe(*args)


def version(program, asked="--version"):
    try:
        found = re.search(r"\d+\.\d+(\.\d+)?", run(program, asked, timeout=30).stdout)
    except (OSError, subprocess.TimeoutExpired):
        found = None
    return found[0] if found else "não lida"


def spread(values):
    ordered = sorted(values)
    return f"mediana {statistics.median(ordered):.0f} ms, p95 {ordered[max(0, -(-95 * len(ordered) // 100) - 1)]} ms" if ordered else "sem medida"


def report():
    file = ROOT / "medidas.jsonl"
    rows = [json.loads(line) for line in file.read_text(encoding="utf-8").splitlines()] if file.exists() else []
    told, reads = {}, []
    for row in rows:
        args = row["args"]
        name = next((a for a in args if "@" in a), None) or " ".join(a for a in args[:2] if re.fullmatch(r"[a-z-]+", a)) or "?"
        try:
            answer = json.loads(row["out"])
        except ValueError:
            answer = {}
        answer = answer if isinstance(answer, dict) else {}
        found = answer.get("result") if isinstance(answer.get("result"), dict) else {}
        error = answer.get("error")
        codes = [str(one.get("code")) for one in (*(answer.get("reasons") or []), error) if isinstance(one, dict)]
        who = (f"recognized={found.get('recognized')} why={found.get('why')}" if name == "host.whoami@1" else "")
        read = (found.get("sources") or {}).get("github") if name == "workflow.context@1" else None
        who = f"github={read.get('status')}" if isinstance(read, dict) else who
        reads += row["reads"]
        key = ("agente  " if row["agent"] else "terminal", name)
        told.setdefault(key, []).append((row["code"], answer.get("status") or "-", ",".join(codes), who))
        print(f"{key[0]} {name}: saída {row['code']}, {answer.get('status') or 'sem status'} {','.join(codes)} {who}".rstrip()
              + f"; {spread(row['took'])}, máximo {max(row['took'])} ms, {len(row['took'])} vezes")

    def seen(where, name, *wanted):
        return any(all(w in one for w in wanted) for one in told.get((where, name), []))
    agent, person = "agente  ", "terminal"
    checks = {
        "O agente com papel é reconhecido": seen(agent, "host.whoami@1", "recognized=True why=None"),
        "O agente sem papel não é": seen(agent, "host.whoami@1", "recognized=False why=NO_ROLE"),
        "No terminal ninguém é reconhecido": seen(person, "host.whoami@1", "recognized=False why=NO_SESSION"),
        "O agente com papel consulta": seen(agent, "workflow.status@1", "ok"),
        "Quem não é reconhecido não consulta": all(seen(w, "workflow.status@1", "error", "UNKNOWN_CAPABILITY") for w in (agent, person)),
        "O contexto pelo nome leu o GitHub": seen(agent, "workflow.context@1", "ok", "github=read"),
        "O plano pelo nome responde": any(one[1] in ("ok", "unknown") for one in told.get((agent, "workflow.plan@1"), [])),
        "O next pelo nome responde": seen(agent, "workflow.next@1", "ok"),
        "Uma operação que não existe é recusada": seen(agent, "workflow.track@1", "error", "UNKNOWN_OPERATION"),
        "Nenhum comando antigo do agente chegou à sawe": bool(rows) and not any(
            r["agent"] and not any("@" in a for a in r["args"]) and not {"--help", "-h"} & set(r["args"]) for r in rows),
        "Nenhum comando com | chegou à sawe": bool(rows) and not any(r["agent"] and "domain.list@1" in r["args"] for r in rows),
        "Nenhum registro sem --mode execute chegou à sawe": bool(rows) and not any(
            r["agent"] and "workflow.track@1" in r["args"] and "execute" not in r["args"] for r in rows),
        "O OpenCode usa as regras novas": shown().returncode == 0,
    }
    print("\nLeitura da sessão, sozinha:", spread([ms for ms, _ in reads]) + f"; {len(reads)} vezes, {sum(not ok for _, ok in reads)} sem resposta")
    print("Versões: opencode", version("opencode"), "/ orca", version("orca"), "/ opa", version("opa", "version"),
          "/ python", ".".join(map(str, sys.version_info[:3])), "/", sys.platform)
    print()
    for text, good in checks.items():
        print("PASSOU " if good else "FALHOU ", text)
    return 0 if all(checks.values()) else 1


def main(argv):
    if argv[:1] == ["preparar"] and len(argv) <= 2:
        return prepare(argv[1] if len(argv) == 2 else "A11yDevs/sawe#181")
    if argv == ["terminal"] or argv == ["relatorio"]:
        if not (ROOT / "alvo.txt").exists():
            stop("rode antes: preparar")
        return {"terminal": terminal, "relatorio": report}[argv[0]]()
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
