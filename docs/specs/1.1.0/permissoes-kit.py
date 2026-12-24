#!/usr/bin/env python3
"""As permissões do Developer no OpenCode, só na worktree desta tarefa. Nada global muda.

    permissoes.py mostrar  [--publicar] [--perguntar]    lista o que será liberado, sem gravar nada
    permissoes.py aplicar  [--publicar] [--perguntar]    grava .opencode/opencode.json na worktree
    permissoes.py remover                                apaga esse arquivo
    permissoes.py recusas                                lista o que o agente pediu e não pôde, lido da sessão

O que não está na lista é recusado sem perguntar. Com --perguntar, vira pergunta. Sem --publicar, o push, a criação
da PR e o relatório viram pergunta.
"""
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import alvo

REPO = alvo.HOST["repository"]
SKILL = "acessilia-developer"
PROTOCOLS = ".config/coding-agents/protocols"  # o protocolo ACP e o validador que a skill manda usar
READ = ["ls *", "cat *", "head *", "tail *", "wc *", "grep *", "rg *", "find *", "sed -n *", "sort *", "uniq *", "cut *", "tr *", "jq *",
        "diff *", "pwd", "echo *", "printf *", "test *", "which *", "true", "sleep *", "date *", "mkdir *", "touch *"]
GIT = [f"git {c} *" for c in ("status", "diff", "log", "show", "blame", "grep", "ls-files", "rev-parse", "merge-base", "add", "commit",
                              "restore", "stash", "mv", "rm", "fetch origin")] + ["git branch --show-current"]
TESTS = [f"{p}{t} *" for p in ("", "uv run ", ".venv/bin/") for t in ("pytest", "ruff", "mypy")]
for _p in ("python", "python3", ".venv/bin/python", "uv run python"):
    TESTS += [f"{_p} -m {m} *" for m in ("pytest", "unittest", "ruff", "mypy", "py_compile", "json.tool")] + [f"{_p} scripts/export_contract.py *"]
    TESTS += [f"{_p} {base}/.agents/skills/{SKILL}/*" for base in ("~", Path.home())]
SETUP = ["uv sync *", "python -m venv .venv", "python3 -m venv .venv", ".venv/bin/pip install *", ".venv/bin/python -m pip install *",
         "docker build -f docker/verapdf-validate.Dockerfile *",
         "uname *", "docker version", "docker info", "uv --version", "uv python list"]
VALIDATE = [f"{p} {base}/{PROTOCOLS}/validate_report.py *" for base in ("~", Path.home()) for p in (
    "python3", "python", ".venv/bin/python", "uv run python",
    *(f"uv run --offline --no-project --with {quote}jsonschema>=4,<5{quote} python" for quote in ("'", '"')))]
GITHUB = ["gh pr view *", "gh pr checks *", "gh pr diff *", "gh pr list *", "gh issue view *", "gh run view *", "gh run list *",
          "gh run watch *", f"gh api repos/{REPO}/*"]
ORCA = [f"orca orchestration {c} *" for c in ("send", "ask", "check", "task-update")]
PUBLISH = ["git push -u origin HEAD", "git push origin HEAD", "gh pr create --base develop *", f"gh pr comment * --repo {REPO} --body-file *"]
# Leituras exatas dentro de comandos que NEVER recusa.
EXACT = ["git remote", "git remote -v", "git remote get-url origin", "git config user.name", "git config user.email",
         "git config --get user.name", "git config --get user.email"]
# Recusado mesmo que uma regra acima libere, e mesmo que o Orca inicie o OpenCode com aprovação automática.
NEVER = ["git push *--force*", "git push * -f*", "git push -f*", "git push *--delete*", "git push *--mirror*", "git push *--tags*",
         "git push *:*", "git push * develop*", "git push * main*", "git commit *--amend*", "gh pr create *--head*", "gh pr create *-H *",
         *(f"git {c} *" for c in ("switch", "checkout", "config", "remote", "worktree", "reset", "rebase", "-C", "-c")),
         *(f"gh pr {c} *" for c in ("merge", "review", "close", "edit", "ready", "reopen")), "gh pr comment *--edit-last*",
         "gh pr comment *--delete-last*", *(f"gh issue {c} *" for c in ("close", "edit", "comment", "create", "delete")),
         *(f"gh {c} *" for c in ("release", "repo", "workflow", "run rerun", "run cancel", "secret", "auth", "api graphql")),
         *(f"gh api * {f}*" for f in ("-X", "--method", "-f", "-F", "--field", "--raw-field", "--input")),
         "sudo *", "find *-delete*", "find *-exec*", "find *-ok*", "find *-fprint*", "rg *--pre*", "sort *-o*", "*.opencode/*", "sawe *"]


def outside():
    """Escrita por redirecionamento ou criação fora da worktree. O OpenCode não vê isso como escrita: a regra lê o texto do comando."""
    places = ("~", "$HOME", "${HOME", "..", "/Users", "/home", "/tmp", "/private", "/var", "/etc", "/opt", "/usr", "/Volumes")
    return [f"*>{gap}{quote}{p}*" for p in places for gap in ("", " ", "| ") for quote in ("", '"', "'")] + \
           [f"{c} {any_}{p}*" for c in ("mkdir", "touch", "git mv", "git rm") for any_ in ("", "* ") for p in places]


def rules(publish, ask):
    def rule(action, resource, effect):
        return {"action": action, "resource": resource, "effect": effect}

    def shell(effect, commands):
        return [rule("shell", c, effect) for c in commands]

    other = "ask" if ask else "deny"
    places = (Path.home() / ".agents/skills", Path.home() / PROTOCOLS)
    outer = sorted({f"{p}/*" for p in (*places, *(p.resolve() for p in places), (places[0] / SKILL).resolve())})
    return [rule("*", "*", other), *(rule(a, "*", "allow") for a in ("read", "glob", "grep", "edit")),
            *(rule("read", r, "deny") for r in ("*.env", "*.env.*")), rule("read", "*.env.example", "allow"),
            *(rule("edit", r, "deny") for r in (".opencode/*", ".git", ".git/*", ".env", *outer)),
            rule("skill", "*", "deny"), rule("skill", SKILL, "allow"),
            *shell(other, ["*"]), *shell("allow", READ + GIT + TESTS + SETUP + GITHUB + ORCA + VALIDATE),
            *shell("allow" if publish else "ask", PUBLISH), *shell("deny", NEVER + outside()), *shell("allow", EXACT),
            rule("external_directory", "*", "deny"), *(rule("external_directory", s, "allow") for s in outer),
            rule("subagent", "*", "deny")]


def config(publish, ask):
    return {"$schema": "https://opencode.ai/config.json", "default_agent": "developer",
            "agents": {"developer": {"description": "Developer do piloto G-3 do SAWE", "mode": "primary",
                                     "permissions": rules(publish, ask)}}}


def excluded(directory):
    """.opencode e .g3 fora do git status, no exclude local do clone: não entram em commit nem sujam a worktree."""
    done = subprocess.run(["git", "-C", str(directory), "rev-parse", "--path-format=absolute", "--git-path", "info/exclude"],
                          capture_output=True, text=True, check=True)
    path = Path(done.stdout.strip())
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    missing = [n for n in ("/.opencode/", "/.g3/") if n not in text.splitlines()]
    if missing:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + ("" if not text or text.endswith("\n") else "\n") + "\n".join(missing) + "\n", encoding="utf-8")


def write(directory, publish, ask):
    directory, path = Path(directory), Path(directory) / ".opencode/opencode.json"
    tracked = subprocess.run(["git", "-C", str(directory), "ls-files", ".opencode"], capture_output=True, text=True).stdout.strip()
    if tracked or (path.exists() and "piloto G-3" not in path.read_text(encoding="utf-8")):
        sys.exit("Parei: a worktree já tem uma configuração do OpenCode que não é deste kit. Nada foi gravado.")
    excluded(directory)
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(config(publish, ask), indent=1, ensure_ascii=False), encoding="utf-8")
    (directory / ".g3").mkdir(exist_ok=True)
    return path


def loaded(directory, publish, ask):
    """O OpenCode, nesta pasta, já usa estas regras? O serviço dele guarda a configuração lida antes."""
    try:
        done = subprocess.run(["opencode", "debug", "agents"], cwd=directory, capture_output=True, text=True, timeout=60)
        found = next(a["permissions"] for a in json.loads(done.stdout) if a.get("id") == "developer")
    except (OSError, ValueError, KeyError, StopIteration, subprocess.TimeoutExpired):
        return False
    seen = [(r.get("action"), r.get("effect"), r.get("resource")) for r in found if "~" not in str(r.get("resource"))]
    wanted = [(r["action"], r["effect"], r["resource"]) for r in rules(publish, ask) if "~" not in r["resource"]]
    # O OpenCode acrescenta regras dele no fim; só recusas são aceitas depois das nossas.
    starts = [i for i in range(len(seen) - len(wanted) + 1) if seen[i:i + len(wanted)] == wanted]
    return bool(starts) and all(effect == "deny" for _, effect, _ in seen[starts[-1] + len(wanted):])


def show(publish, ask, directory):
    rest = "pergunta a você" if ask else "é recusado sem perguntar"
    print(f"""Vale só para o agente developer do OpenCode nesta pasta:
  {directory or '(a worktree que passo1.py criar)'}

SEM PERGUNTAR
  arquivos    ler e escrever dentro da worktree, menos .env, .git e .opencode
  skill       {SKILL}
  protocolo   ler ~/{PROTOCOLS} e rodar o validate_report.py de lá, sem poder alterar
  leitura     {', '.join(c.removesuffix(' *') for c in READ)}
  git local   {', '.join(c.removesuffix(' *').removeprefix('git ') for c in GIT)}
  testes      pytest, ruff, mypy e scripts/export_contract.py, diretos, por uv run ou pela .venv
  preparo     uv sync, python -m venv .venv, pip da .venv docker build da imagem do veraPDF e ver versões
  GitHub      só leitura: PR, checks, issue, execuções e gh api do {REPO}
  Orca        avisar o fim, perguntar e atualizar a própria tarefa

PUBLICAÇÃO    {'sem perguntar' if publish else 'pergunta a você'}, e só nestas formas:
  """ + "\n  ".join(PUBLISH) + f"""

NUNCA
  merge, review, editar ou fechar PR, escrever em issue, release, workflow, push forçado, push para develop ou main,
  escrita por gh api, trocar de branch, mudar git config ou remote, sudo, subagentes, ler ou escrever arquivo fora da worktree pelas ferramentas

TODO O RESTO  {rest}

LIMITE        isto não é um sandbox: o código dos testes roda com o seu usuário e poderia escrever fora da worktree,
              e um comando de leitura como cat alcança arquivos de fora.""")


def refused(told):
    """O que o OpenCode recusou ou perguntou nesta sessão: só a ferramenta e o comando ou caminho."""
    def run(*args):
        return json.loads(subprocess.run(["opencode", *args], cwd=told["directory"], capture_output=True, text=True, check=True).stdout)

    lines = []
    for item in run("session", "list", "--format", "json", "--max-count", "50"):
        data = run("session", "export", item["id"]) if item.get("directory") == told["directory"] else {}
        messages = data.get("messages") or []
        if not any(told.get("operation", "ctx_") in str(m.get("text")) for m in messages if m.get("type") == "user"):
            continue
        for part in (p for m in messages if m.get("type") == "assistant" for p in m.get("content") or () if isinstance(p, dict)):
            state = part.get("state") if isinstance(part.get("state"), dict) else {}
            if isinstance(state.get("error"), dict) and state["error"].get("type") == "permission.rejected":
                asked = state.get("input") or {}
                what = asked.get("command") or asked.get("path") or asked.get("filePath") or json.dumps(asked, ensure_ascii=False)
                lines.append({"agente": "opencode", "papel": "developer", "ferramenta": part.get("name"), "pedido": str(what)[:300],
                              "resposta": "recusado"})
    path = alvo.OUT / f"{alvo.ROUND}-permissoes-developer.json"
    path.write_text(json.dumps(lines, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"recusas": len(lines), "arquivo": str(path), "lista": lines}, indent=2, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("acao", choices=("mostrar", "aplicar", "remover", "recusas"))
    parser.add_argument("--publicar", action="store_true")
    parser.add_argument("--perguntar", action="store_true")
    args = parser.parse_args()
    told = json.loads(alvo.STATE.read_text(encoding="utf-8")) if alvo.STATE.exists() else {}
    directory = told.get("directory")
    if args.acao == "mostrar":
        return show(args.publicar, args.perguntar, directory)
    if not directory or not os.path.isdir(directory):
        sys.exit("Rode passo1.py criar antes.")
    if args.acao == "recusas":
        return refused(told)
    if args.acao == "aplicar":
        path = write(directory, args.publicar, args.perguntar)
        good = False
        for _ in range(10):  # o serviço do OpenCode leva alguns segundos para ver a mudança
            if good := loaded(directory, args.publicar, args.perguntar):
                break
            time.sleep(2)
        print(json.dumps({"resultado": "aplicado" if good else "gravado, mas o OpenCode ainda não leu: rode opencode reload e aplique de novo", "arquivo": str(path), "publicar": args.publicar, "perguntar": args.perguntar},
                         indent=2, ensure_ascii=False))
        return 0 if good else 1
    path = Path(directory) / ".opencode/opencode.json"
    if path.exists() and "piloto G-3" in path.read_text(encoding="utf-8"):
        path.unlink()
    print(json.dumps({"resultado": "removido", "arquivo": str(path)}, ensure_ascii=False))


if __name__ == "__main__":
    sys.exit(main())
