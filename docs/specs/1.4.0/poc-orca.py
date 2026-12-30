#!/usr/bin/env python3
"""SEP-0006, E0: a PoC da API pública de plugins do Orca, para o painel somente leitura. Descartável.

    python3 poc-orca.py            mostra o plugin e o que será executado; não chama o Orca
    python3 poc-orca.py --testar   pergunta antes, carrega o plugin de desenvolvimento, testa e o descarrega

O que faz com ``--testar``: ``orca --version``, ``orca plugin validate``, ``orca plugin dev load`` (que mostra o que o plugin pede;
só segue se você aprovar), ``orca plugin dev request``, ``orca plugin open`` e, no fim, ``orca plugin dev unload``. O plugin
fica em uma pasta temporária, que é apagada no fim.

O que o plugin faz: lê os workspaces do Orca e roda dois programas locais, com argumentos fixos: um leitor de respostas de
exemplo, que vem com ele, e ``sawe host.whoami@1 '{}'``, que é neutro e não abre perfil nem journal. Ele não registra nada, não
despacha, não escreve em terminal, não usa a rede e não toca o GitHub. O Orca pede aprovação de acesso total porque todo worker roda
com os privilégios da sua conta: é a limitação que a PoC confirma, e não um isolamento.

O relatório só tem sim e não, contagens, códigos e versões: nenhum caminho, conta, repositório, branch ou token. Leia antes de colar.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import termios
from pathlib import Path
from typing import Any

KEY, ENGINE = "local.sawe-poc", "1.4.291"
MANIFEST = {
    "manifestVersion": 2, "execution": "trusted-worker", "id": "sawe-poc", "name": "SAWE (PoC)", "version": "0.0.1",
    "description": "PoC descartável: um painel que só lê.", "engines": {"orca": f">={ENGINE}"}, "pluginApi": 1, "main": "worker.mjs",
    "contributes": {"panels": [{"id": "sawe", "title": "SAWE (PoC)", "icon": "activity", "entry": "panel.html"}]},
    "capabilities": [{"kind": "workspace:read"}]}
EXAMPLES: dict[str, Any] = {
    "ok": {"protocol": 1, "capability": "workflow.context@1", "status": "ok", "result": {
        "domain": "software-development", "work_unit": "EXAMPLE/REPO#1", "profile": "exemplo", "sources": {"github": {"status": "read"}},
        "now": {"next": "technical_review", "next_kind": "pending_stage"}, "gaps": [{"code": "exemplo"}], "snapshot": {}}},
    "error": {"protocol": 1, "capability": "workflow.context@1", "status": "error", "error": {"code": "UNKNOWN_CAPABILITY"}}}
WORKER = r"""
import { execFile } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const file = (name) => fileURLToPath(new URL(name, import.meta.url))
// Um programa fixo e uma lista de argumentos: nada passa por um shell que interprete texto.
const run = (program, args, timeout = 10000) => new Promise((resolve) => {
  execFile(program, args, { timeout, maxBuffer: 1 << 20 }, (error, stdout) => {
    let answer = null
    try { answer = JSON.parse(stdout) } catch { /* não é uma resposta */ }
    resolve({ ended: !error?.killed, missing: error?.code === 'ENOENT', exit: error ? (Number.isInteger(error.code) ? error.code : null) : 0, answer })
  })
})
const CASES = {
  ok: () => run('/bin/cat', [file('./ok.json')]),
  error: () => run('/bin/cat', [file('./error.json')]),
  absent: () => run(file('./nao-existe'), []),
  slow: () => run('/bin/sleep', ['5'], 300),
}

export default function activate(orca) {
  orca.panels.handle('read', async ({ name }) => {
    if (!Object.hasOwn(CASES, name)) throw Object.assign(new Error('unknown example'), { code: 'invalid_params' })
    return { at: new Date().toISOString(), ...(await CASES[name]()) }
  })
  orca.panels.handle('sawe', async () => {
    const found = await run('sawe', ['host.whoami@1', '{}'], 20000)
    return { missing: found.missing, exit: found.exit, status: found.answer?.status ?? null, recognized: found.answer?.result?.recognized ?? null }
  })
  orca.panels.handle('workspace', async () => {
    const focused = await orca.host.call('workspace.readContext', {})
    const { workspaces } = await orca.host.call('workspace.list', {})
    const mine = workspaces.find((one) => one.id === focused?.workspaceId)
    return { api: orca.api, focused: focused !== null, matched: mine !== undefined, workspaces: workspaces.length,
      withPath: workspaces.filter((one) => one.path).length, remote: workspaces.filter((one) => one.hostId && one.hostId !== 'local').length }
  })
}
"""
PANEL = """<!doctype html>
<html lang="pt-BR"><meta charset="utf-8"><title>SAWE (PoC)</title>
<style>body { color: var(--orca-foreground); background: var(--orca-background) }</style>
<body><h1>SAWE (PoC)</h1><button id="again">Atualizar</button><dl id="told" aria-live="polite"></dl><script src="./panel.js"></script></body></html>
"""
SCRIPT = r"""
const told = document.getElementById('told')
const say = (term, text) => {
  for (const [tag, value] of [['dt', term], ['dd', text]]) told.append(Object.assign(document.createElement(tag), { textContent: value }))
}
async function read() {
  told.replaceChildren()
  for (const name of ['ok', 'error', 'absent', 'slow']) {
    try {
      const { at, ended, missing, answer } = await orca.plugin.request('read', { name })
      say(name, missing ? 'indisponível' : !ended ? 'sem resposta a tempo' : answer.status === 'ok'
        ? `próximo: ${answer.result.now.next} (${answer.result.now.next_kind}); lacunas: ${answer.result.gaps.length}; lido em ${at}`
        : `erro: ${answer.error.code}`)
    } catch (error) { say(name, `falhou: ${error.code}`) }
  }
}
document.getElementById('again').onclick = read
read()
"""


def write(folder: Path) -> None:
    files = {"orca-plugin.json": json.dumps(MANIFEST, indent=2), "worker.mjs": WORKER, "panel.html": PANEL, "panel.js": SCRIPT,
             **{f"{name}.json": json.dumps(given) for name, given in EXAMPLES.items()}}
    for name, text in files.items():
        (folder / name).write_text(text.strip() + "\n", encoding="utf-8")


def orca(*args: str, timeout: int = 60) -> tuple[int, str]:
    try:
        done = subprocess.run(["orca", *args], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 127, type(exc).__name__
    return done.returncode, done.stdout + done.stderr


def asked(folder: Path, name: str, value: dict[str, Any]) -> dict[str, Any]:
    """O que o worker respondeu, pelo mesmo caminho que o painel usa."""
    code, text = orca("plugin", "dev", "request", str(folder), name, "--data", json.dumps(value), "--json")
    try:
        found = json.loads(text)
    except ValueError:
        return {}
    for _ in range(3):  # com --json, a CLI pode pôr a resposta dentro de um envelope
        if isinstance(found, dict) and found.get("name") != name and isinstance(found.get("result"), dict):
            found = found["result"]
    return found["result"] if code == 0 and isinstance(found, dict) and isinstance(found.get("result"), dict) else {}


def yes(question: str) -> bool:
    """Só vale o que for digitado depois da pergunta: uma linha em branco colada junto do comando não é resposta."""
    while True:
        with contextlib.suppress(termios.error, OSError, ValueError):  # não é um terminal
            termios.tcflush(sys.stdin, termios.TCIFLUSH)
        try:
            said = input(f"{question} [sim/não] ").strip().lower()
        except EOFError:
            print("\nSem um terminal para responder.")
            return False
        if said in ("sim", "s", "não", "nao", "n"):
            return said in ("sim", "s")
        print("Responda sim ou não.")


def test(folder: Path) -> dict[str, Any]:
    told: dict[str, Any] = {}
    version = re.search(r"\d+\.\d+\.\d+", orca("--version")[1])
    told["versão do Orca"] = version[0] if version else None
    told["manifesto válido"] = orca("plugin", "validate", str(folder))[0] == 0
    if not told["manifesto válido"]:
        return told
    code, text = orca("plugin", "dev", "load", str(folder))
    if code != 0:
        print(text.replace(str(folder), "PASTA"))
        mark = re.search(r"--approve[ =]([\w:.+/=-]+)", text)
        if mark is None or not yes("O Orca mostrou acima o que o plugin pede. Aprovar este plugin de teste?"):
            return {**told, "carregado": False, "aprovação pedida": mark is not None}
        code, text = orca("plugin", "dev", "load", str(folder), "--approve", mark[1])
    told["carregado"] = code == 0
    if code != 0:
        return told
    space = asked(folder, "workspace", {})
    told |= {"API do host": space.get("api"), "workspace em foco": space.get("focused"), "foco achado na lista": space.get("matched"),
             "workspaces": space.get("workspaces"), "com caminho": space.get("withPath"), "em outra máquina": space.get("remote")}
    ok, error, absent, slow = (asked(folder, "read", {"name": name}) for name in ("ok", "error", "absent", "slow"))
    told["resposta tipada chega"] = ok.get("answer") == EXAMPLES["ok"]
    told["erro tipado chega"] = error.get("answer") == EXAMPLES["error"]
    told["programa ausente é dito"] = absent.get("missing")
    told["demora é cortada"] = slow.get("ended") is False
    told["sawe pelo worker"] = {k: v for k, v in asked(folder, "sawe", {}).items() if k != "at"} or None
    told["painel aberto pela CLI"] = orca("plugin", "open", KEY, "--panel", "sawe")[0] == 0
    print("\nOlhe a barra lateral direita do Orca: o painel SAWE (PoC) tem quatro linhas.")
    told["painel mostra as quatro"] = yes("ok com próximo passo e hora, error com um código, absent indisponível e slow sem resposta?")
    told["botão atualiza a hora"] = yes("O botão Atualizar muda a hora da primeira linha?")
    return told


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--testar", action="store_true", help="carregar o plugin no Orca, depois de perguntar")
    if not parser.parse_args().testar:
        print(__doc__)
        print(f"--- orca-plugin.json\n{json.dumps(MANIFEST, indent=2)}\n--- worker.mjs{WORKER}--- panel.js{SCRIPT}\nNada foi executado. Para testar: --testar")
        return 0
    if shutil.which("orca") is None:
        print("A CLI do Orca não está no PATH. Nada foi feito.")
        return 1
    if not yes("Carregar um plugin de teste no Orca desta máquina, só para esta prova, e descarregá-lo no fim?"):
        print("Nada foi feito.")
        return 1
    folder, told = Path(tempfile.mkdtemp(prefix="sawe-poc-")), {}
    try:
        write(folder)
        told = test(folder)
    finally:
        # Também se foi interrompido. Se nunca carregou, o Orca só diz que não há o que tirar.
        code = orca("plugin", "dev", "unload", str(folder))[0]
        if told.get("carregado"):
            told["descarregado"] = code == 0
        shutil.rmtree(folder)
    print("\n=== Relatório: cole daqui para baixo ===")
    for what, value in told.items():
        print(f"{what}: {({True: 'sim', False: 'não', None: 'não lido'}[value] if value is None or isinstance(value, bool) else json.dumps(value))}")
    if told.get("carregado") and not told["descarregado"]:
        print(f"ATENÇÃO: retire o plugin {KEY} à mão, em Settings > Plugins > Development folders.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
