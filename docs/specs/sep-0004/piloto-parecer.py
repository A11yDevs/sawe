#!/usr/bin/env python3
"""Pilot of SEP-0004, the part of the review: M-4 (E4) and what is still to prove of 1.2.0 (#114 to #119), with a real review.

The part of the role that coordinates is piloto-e3b.py, beside this file, which uses it: keep both in the same folder.
Run it with the Python where SAWE is installed, in the worktree of the reviewer, in a terminal of the Orca Run that has the task:

    python piloto-parecer.py prepare --folder ~/sawe-pilot --repo OWNER/REPO --profile PROFILE --target OWNER/REPO#PR \\
        --purpose technical_review --agent AGENT --model MODEL --worktree id:... --body-file parecer.md --wheel-sha256 SHA256
    python piloto-parecer.py continue --folder ~/sawe-pilot
    python piloto-parecer.py outside --folder ~/sawe-pilot       (when "continue" asks for it, in a NEW terminal of Orca)
    python piloto-parecer.py adopt --folder ~/sawe-pilot --wheel-sha256 SHA256       (only if the candidate was replaced on the way)
    python piloto-parecer.py clean --folder ~/sawe-pilot         (if the pilot stops for good before its end)
    python piloto-parecer.py report --folder ~/sawe-pilot

prepare    checks the machine and keeps the options in --folder; shows the text that the task of Orca needs
continue   takes the next step. When it has to wait, it says for what and leaves: run it again later
outside    asks for a dispatch, without executing it, from a terminal of no Run: SAWE has to refuse
adopt      goes on with the review that is already dispatched, on the wheel of the candidate that replaced the other. The report
           says what was seen with each
clean      takes out of the worktree the permissions that the pilot wrote, and only those, when its worker is known to have ended.
           At the end, "continue" already offers it
report     shows what is already known

It only runs on the wheel with the SHA-256 that is given: the one of the qualified candidate.
Before each effect the script shows what it is and waits for the word "yes". Any other answer stops there, and nothing is done.
Possible effects: writing and taking out the permissions of the agent in the worktree, starting ONE reviewer, publishing ONE review
as a comment on the PR and, only if Orca refuses the dispatch, closing that operation. You type each AUTHORIZE yourself, on the
screen of SAWE. The pilot waits for the first authorization to expire (1 h) to publish with another. No failure is provoked: what
does not happen stays "NO PROOF". The report has no path, repository, profile, model or text of the review.
"""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import os
import re
import shlex
import subprocess
import sys
import time
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

_ao_lado = importlib.util.spec_from_file_location("piloto_e3b", Path(__file__).with_name("piloto-e3b.py"))
e3b = importlib.util.module_from_spec(_ao_lado)
sys.modules["piloto_e3b"] = e3b  # its dataclass looks for its own module
_ao_lado.loader.exec_module(e3b)
Parar, autoriza, titulo = e3b.Parar, e3b.autoriza, e3b.titulo

PEDIDAS = ("repo", "profile", "alvo", "purpose", "agent", "model", "worktree", "texto", "sha")
FLAGS = {"alvo": "target", "texto": "body-file", "sha": "wheel-sha256"}  # the others are options with the same name
EM_CURSO = {"tarefa", "autorizacao", "esperada", "operacao", "substitui", "correction", "reassessment"}  # what only a pilot that went on has
SEM_MODELO = "model-that-does-not-exist"


class Esperar(Exception):
    """The pilot goes on later, with the same command."""


# --- What touches the machine: the tests replace this class --------------------------------------------------------------------

class Casa:
    """The hosts of SAWE, with the configuration, the journal and the credential of daily use."""

    def __init__(self, dado: dict[str, Any]):
        self.dado = dado
        self.config, self.estado = e3b.pastas()

    def runtime(self) -> Any:
        from sawe_orca.dispatch_pilot import pilot_runtime
        return pilot_runtime(self.dado["repo"])

    @property
    def fixo(self) -> dict[str, Any]:
        return {"config_dir": self.config, "state_dir": self.estado, "profile": self.dado["profile"], "repository": self.dado["repo"]}

    def permissoes(self, args: list[str]) -> int:
        from sawe_orca.dispatch_pilot import permissions_main
        return permissions_main(args, **self.fixo, runtime=self.runtime())

    def despacho(self, args: list[str], autorizacao: Path) -> int:
        from sawe_orca.dispatch_pilot import pilot_main
        return pilot_main(args, **self.fixo, authorization=autorizacao, runtime=self.runtime())

    def publicacao(self, args: list[str], autorizacao: Path) -> int:
        from sawe_orca import review_pilot

        def credencial() -> str:
            return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()
        return review_pilot.pilot_main(args, **self.fixo, authorization=autorizacao, credential=credencial)

    def autorizar(self, args: list[str]) -> int:
        """Shows the screen of SAWE, which reads AUTHORIZE from the terminal itself: the script neither sees nor writes it."""
        from sawe_orca import grants
        estado = [] if args[0] == "review" else ["--state-dir", str(self.estado)]
        return grants.main([*args, "--profile", self.dado["profile"], "--config-dir", str(self.config), *estado])

    def sawe(self, args: list[str]) -> int:
        from sawe.cli import main
        return main(["--config-dir", str(self.config), "--state-dir", str(self.estado), *args], runtimes=[self.runtime()])

    def operacoes(self) -> list[dict[str, Any]]:
        """What the journal has, in a read-only copy."""
        from sawe.journal import JournalReading
        with closing(JournalReading(self.estado / "journal.db")) as journal:
            if not journal.available:
                raise Parar("The journal of SAWE could not be read.")
            return [dict(linha) for linha in journal.every()]

    def chamadas(self, operacao: str) -> list[dict[str, Any]]:
        """The calls that SAWE recorded for the operation. It records one before it sends anything (``Journal.begin_call``)."""
        from sawe.journal import JournalReading
        with closing(JournalReading(self.estado / "journal.db")) as journal:
            if not journal.available:
                raise Parar("The journal of SAWE could not be read.")
            return list(journal.calls(operacao))

    def arquivo(self, agente: str, worktree: str) -> Path:
        """Where SAWE writes the permissions of this agent in this worktree."""
        from sawe_orca.permissions import ADAPTERS
        return Path(self.runtime().orca.worktree_info(worktree)["directory"]) / ADAPTERS[agente]["file"]

    def terminado(self, dispatch: str) -> bool | None:
        """Whether Orca says, now, that this worker is no longer there. None if it does not say, or if it knows no such worker."""
        from sawe_orca.orca import OrcaError, ended
        try:
            visto = self.runtime().orca.seen(dispatch)
        except OrcaError:
            return None
        return ended(visto["liveness"]) if visto else None


def agora() -> float:
    return time.time()


# --- The script -----------------------------------------------------------------------------------------------------------------

def codigos(dito: dict[str, Any]) -> list[str]:
    """Only the reasons that are codes of SAWE: a free text may have data of the machine."""
    return [m for m in dito.get("reasons") or () if isinstance(m, str) and re.fullmatch(r"[A-Z_]+", m)]


def lida(arquivo: str | Path) -> dict[str, Any]:
    return json.loads(Path(arquivo).read_text(encoding="utf-8"))


class Piloto:
    ONDE = "#125"  # where the report goes
    HORAS = "1"  # of the first authorization: the pilot waits for it to expire
    PUBLICADA = ("M-4 the review is published without an authorization written by hand", "#117 the review is still published after it was tracked")
    PROVADA = "M-4 the operation ended with its objective proven"
    # RC-Q06: what has to have a line in the report. "#114" is contingent, and the maintainer decides on it.
    OBRIGATORIAS = ("#115 connection to GitHub checked by doctor", "#118 text of the task", "#116 model not listed", "#116 terminal outside the Run",
                    "#114 dispatch refused by Orca", "#117 tracking before publishing does not close the review", "#119 permissions in force",
                    "#119 log of permissions", "M-4 with the authorization expired the review is not published", *PUBLICADA, PROVADA)

    def __init__(self, pasta: Path, dado: dict[str, Any]):
        self.pasta, self.dado, self.casa = pasta, dado, self.hospedeiro(dado)

    @staticmethod
    def hospedeiro(dado: dict[str, Any]) -> Any:
        return Casa(dado)

    # The progress --------------------------------------------------------------------------------------------------------------

    @classmethod
    def lido(cls, pasta: Path) -> Piloto:
        try:
            dado = json.loads((pasta / "piloto.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise Parar('There is no pilot in this folder. Begin with "prepare".') from None
        return cls(pasta, dado)

    def reler(self) -> None:
        self.dado.update(self.lido(self.pasta).dado)

    def guardar(self, **mais: Any) -> None:
        self.dado.update(mais)
        novo = self.pasta / "piloto.json.new"
        novo.write_text(json.dumps(self.dado, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(novo, self.pasta / "piloto.json")

    def relatar(self, chave: str, sinal: str, texto: str) -> None:
        """One line for each key: a step that is repeated does not repeat its line."""
        self.guardar(relato={**self.dado.get("relato", {}), chave: e3b.linha(sinal, chave, texto)})
        if self.dado.get("anteriores"):  # seen again: it is of the candidate that is here now
            self.guardar(anteriores=[[qual, [c for c in chaves if c != chave]] for qual, chaves in self.dado["anteriores"]])
        print(f"  {self.dado['relato'][chave]}")

    def conferir(self, chave: str, certo: bool, texto: str) -> None:
        self.relatar(chave, "OK" if certo else "DIFFERENT", texto)

    @staticmethod
    def resposta(chamada: Callable[..., int], *args: Any) -> tuple[int, dict[str, Any]]:
        dito = io.StringIO()
        with contextlib.redirect_stdout(dito):
            codigo = chamada(*args)
        achado = e3b.em_json(dito.getvalue())
        return codigo, achado if isinstance(achado, dict) else {}

    @staticmethod
    def recusa(dito: dict[str, Any]) -> str:
        """For the screen, not for the report."""
        notas = [n.get("text") for n in dito.get("notes") or () if isinstance(n, dict)]  # in an error, "note" is what SAWE advises
        return "; ".join(str(x) for x in (dito.get("message"), *(dito.get("reasons") or ()), *notas, dito.get("note")) if x) or "no readable answer"

    # Preparation --------------------------------------------------------------------------------------------------------------------

    def identificar(self) -> None:
        """RC-Q04. Also when it goes on: another wheel, profile or rule would be another pilot."""
        visto = [list(x) for x in e3b.identidade(self.dado["sha"], self.dado["profile"])]
        if self.dado.get("identidade", visto) != visto:
            mudou = ", ".join(a[0] for a, b in zip(visto, self.dado["identidade"]) if a != b)
            raise Parar(f"This is no longer what the pilot began with: {mudou}. Put it back, or begin another pilot.")
        self.guardar(identidade=visto)

    def adotar(self, sha: str | None) -> None:
        """The candidate was replaced with a reviewer already at work: its review is not lost, and nothing seen before passes as of the new one."""
        if not re.fullmatch("[0-9a-f]{64}", sha or "", re.ASCII):
            raise Parar("--wheel-sha256 does not have the expected form")
        if not self.dado.get("dispatch") or self.dado.get("publicada"):
            raise Parar("This is only for a review that was dispatched and not published. Otherwise begin another pilot.")
        if sha == self.dado["sha"]:
            raise Parar("The pilot is already of this wheel.")
        antes, visto = dict(self.dado["identidade"]), [list(x) for x in e3b.identidade(sha, self.dado["profile"])]
        if mudou := [nome for nome, valor in visto if nome != "SAWE" and antes.get(nome) != valor]:
            raise Parar(f"More than the wheel changed: {', '.join(mudou)}. Put it back, or begin another pilot.")
        ja = {chave for _, chaves in self.dado.get("anteriores", ()) for chave in chaves}
        self.guardar(sha=sha, identidade=visto, anteriores=[*self.dado.get("anteriores", ()), [antes["SAWE"], [c for c in self.dado["relato"] if c not in ja]]])
        print(f'\nThe pilot goes on with SAWE {dict(visto)["SAWE"]}. Run "continue".')

    def maquina(self) -> None:
        self.identificar()
        self.guardar(ferramentas=[[p, e3b.versao_de(p, self.pasta)] for p in ("orca", "opencode", "gh", "opa")])
        _, dito = self.resposta(self.casa.sawe, ["doctor"])  # it also ends with an error because of another profile: what counts are the checks here
        if "checks" not in dito:
            raise Parar(f"sawe doctor did not answer: {self.recusa(dito)}")
        testes = {c.get("check"): c for c in dito["checks"]}
        for nome in ("opa", "journal", "orca", "gh-auth"):
            if not testes.get(nome, {}).get("ok"):
                raise Parar(f"sawe doctor says that {nome} is not ready: {testes.get(nome, {}).get('detail') or 'no detail'}")
        tls = testes.get("github-tls")
        self.conferir("#115 connection to GitHub checked by doctor", bool(tls and tls["ok"]), "github-tls " + ("answers" if tls and tls["ok"] else "failed"))
        if not (tls and tls["ok"]):
            raise Parar(f"Without this connection the review is not published: {(tls or {}).get('detail')}")

    def preparo(self) -> None:
        titulo("Preparation (read-only, except for the folder of the pilot)")
        self.maquina()
        codigo, dito = self.resposta(self.casa.permissoes, ["show", "--purpose", self.dado["purpose"], "--agent", self.dado["agent"]])
        if codigo:
            raise Parar(f"The permissions could not be read: {self.recusa(dito)}")
        texto = dito.get("task_text")
        self.guardar(conjunto=dito.get("status") == "shown")
        if texto:
            self.relatar("#118 text of the task", "OK", "SAWE gives it")
            print("\nPut this text in the task of Orca, with the link of the PR and what your profile demands of the reviewer:\n")
            print("\n".join(f"  | {linha}" for linha in texto.splitlines()))
        else:
            self.relatar("#118 text of the task", "NO PROOF", "the profile gives no permissions to this purpose with this agent")
        self.guardar(preparado=True)
        print('\nThe review has to be in the file of --body-file, in the worktree, and the reviewer must not publish it.\n'
              'Create the task in the terminal of the Run (orca orchestration task-create --help) and run "continue" in that terminal.')

    # The steps -----------------------------------------------------------------------------------------------------------------

    def nova_saida(self, nome: str) -> Path:
        return next(p for n in range(1, 1000) if not os.path.lexists(p := self.pasta / f"{nome}-{n}.json"))

    def vence(self, arquivo: str) -> float:
        return datetime.fromisoformat(lida(arquivo)["expires_at"]).timestamp()

    def argumentos(self, **troca: str) -> list[str]:
        d = {**self.dado, **troca}
        pedido = [d["alvo"], "--purpose", d["purpose"], "--task", d["tarefa"], "--worktree", d["worktree"], "--agent", d["agent"], "--model",
                  d["model"], "--head", d["head"], "--base", d["base"]]
        return [*pedido, *(["--supersedes", d["substitui"]] if d.get("substitui") else [])]

    def tarefa(self) -> None:
        if self.dado.get("tarefa"):
            return
        dita = e3b.perguntar("\nThe id of the task of Orca: ")
        if not re.fullmatch(r"[A-Za-z0-9][\w-]*", dita, re.ASCII):
            raise Esperar("Create the task in Orca and come back with its id.")
        self.guardar(tarefa=dita)

    def autorizar(self) -> None:
        if self.dado.get("esperada"):  # a dispatch was asked for with the one there is, and the journal has still to say what came of it
            return
        if self.dado.get("autorizacao") and (self.dado.get("dispatch") or self.vence(self.dado["autorizacao"]) > agora() + 60):
            return
        titulo(f"Authorize the review, for {self.HORAS} hour(s)")
        saida = self.nova_saida("review")
        codigo, dito = self.resposta(self.casa.autorizar, ["review", self.dado["alvo"], "--purpose", self.dado["purpose"], "--agent", self.dado["agent"],
                                                           "--model", self.dado["model"], "--hours", self.HORAS, "--output", str(saida)])
        if codigo:
            raise Parar(f"Nothing was authorized: {self.recusa(dito)}")
        self.guardar(autorizacao=str(saida), head=dito["head"], base=dito["base"])

    def recusado(self, chave: str, motivo: str, **troca: str) -> None:
        """Asks for a dispatch without executing it. Right is the refusal for this reason, with nothing in the journal."""
        antes = len(self.casa.operacoes())
        _, dito = self.resposta(self.casa.despacho, self.argumentos(**troca), Path(self.dado["autorizacao"]))
        novas, vistos = len(self.casa.operacoes()) - antes, codigos(dito)
        if motivo not in vistos and any("not verified" in str(n) for n in dito.get("notes") or ()):
            print(f"  {self.recusa(dito)}")
            return self.relatar(chave, "NO PROOF", "SAWE could not check it")
        self.conferir(chave, motivo in vistos and not novas and dito.get("status") == "denied",
                      f"{', '.join(vistos) or dito.get('status') or 'no answer'}; new operations in the journal: {novas}")

    def recusas(self) -> None:
        if self.dado.get("dispatch") or self.dado.get("recusas"):
            return
        titulo("#116: what cannot work is refused before (without executing)")
        from sawe_orca.permissions import OPENCODE
        if self.dado["agent"] == OPENCODE:
            self.recusado("#116 model not listed", "MODEL_NOT_LISTED", model=SEM_MODELO)
        else:
            self.relatar("#116 model not listed", "NO PROOF", "only OpenCode has a whole list of models")
        print(f"\nNow, in a NEW terminal of Orca, in the same worktree and without creating a Run, run:\n\n  {shlex.join([sys.executable, os.path.abspath(__file__), 'outside', '--folder', str(self.pasta)])}")
        e3b.perguntar("\nWhen it ends, press Enter here: ")
        self.reler()
        if "#116 terminal outside the Run" not in self.dado["relato"]:
            self.relatar("#116 terminal outside the Run", "NO PROOF", "it was not asked for")
        self.guardar(recusas=True)

    def fora(self) -> None:
        self.identificar()
        if not self.dado.get("autorizacao") or self.dado.get("publicada"):
            raise Parar('This step is only for when "continue" asks for it, or later and before the review is published.')
        if not os.environ.get("ORCA_TERMINAL_HANDLE"):  # of a terminal that Orca does not know, SAWE cannot say that it is of no Run
            raise Parar("This terminal is not of Orca. Open a new one there.")
        self.recusado("#116 terminal outside the Run", "TERMINAL_NOT_OF_RUN")
        print("\nDone. Go back to the terminal of the Run.")

    def regras(self) -> None:
        """The permissions of the purpose, if the profile gives them: unless they are applied, the dispatch is refused."""
        if not self.dado.get("conjunto") or self.dado.get("dispatch"):
            return
        self.permitir(self.dado["purpose"], self.dado["agent"], self.dado["worktree"], "regras", "The permissions of the reviewer in the worktree")

    def escrita(self, chave: str, agente: str, worktree: str, purpose: str) -> Any:
        """Whose the permissions of this worktree are. ``chave``: where it is kept in the progress."""
        onde = ["--purpose", purpose, "--agent", agente, "--worktree", worktree]
        return e3b.Escrita(self.casa.arquivo(agente, worktree), lambda: self.resposta(self.casa.permissoes, ["check", *onde])[1].get("status") == "applied",
                           lambda: self.dado.get(chave), lambda regras: self.guardar(**{chave: regras}))

    def permitir(self, purpose: str, agente: str, worktree: str, chave: str, nome: str) -> None:
        onde, escrita = ["--purpose", purpose, "--agent", agente, "--worktree", worktree], self.escrita(chave, agente, worktree, purpose)
        if escrita.pronta():  # also after an interruption: only what is there counts
            return
        titulo(nome)
        if not autoriza("write in the worktree the permissions of this purpose", f"worker permissions apply {shlex.join(onde)}"):
            raise Parar("Without the permissions the dispatch would be refused.")

        def chamada() -> tuple[bool, str]:
            codigo, dito = self.resposta(self.casa.permissoes, ["apply", *onde])
            return not codigo and dito.get("status") == "applied", self.recusa(dito)
        escrita.aplicar(chamada)

    def ocupada(self, worktree: str) -> str | None:
        lugar = self.casa.arquivo("opencode", worktree).parents[1].resolve()
        return e3b.ocupada(self.casa.operacoes(), lugar, worktree, self.casa.terminado, self.minhas())

    def minhas(self) -> set[str]:
        return {self.dado["operacao"]} if self.dado.get("operacao") else set()

    def retirar(self, purpose: str, agente: str, worktree: str, chave: str) -> None:
        escrita = self.escrita(chave, agente, worktree, purpose)
        nossa, porque = escrita.nossa()
        if not nossa:
            return print(porque)
        fica = 'They stay. To take them out later, run "clean".'
        print("Until this ends, send no worker to this worktree: SAWE cannot hold it while the permissions are taken out.")
        if ocupada := self.ocupada(worktree):
            return print(f"The permissions are not taken out: {ocupada}. {fica}")
        onde = ["--agent", agente, "--worktree", worktree]
        if not autoriza("take out of the worktree the permissions that this pilot wrote", f"worker permissions remove {shlex.join(onde)}"):
            return print(fica)
        # Everything may have changed while the person answered. The workers are the last thing that is looked at.
        nossa, porque = escrita.nossa()
        if not nossa:
            return print(porque)
        if ocupada := self.ocupada(worktree):
            return print(f"The permissions are not taken out: {ocupada}. {fica}")
        codigo, dito = self.resposta(self.casa.permissoes, ["remove", *onde])
        if codigo:
            return print(f"They were NOT taken out: {self.recusa(dito)}")
        escrita.guardar(None)
        print("The permissions were taken out.")

    # Which operation is of this pilot (R157-02) --------------------------------------------------------------------------------

    def esperar_operacao(self, autorizacao: str | Path, capacidade: str, parametros: dict[str, Any]) -> dict[str, Any]:
        """What the operation has to be, kept before the dispatch: from there on, only the journal says whether it was made."""
        return {"antes": [o["operation_id"] for o in self.casa.operacoes()], "autoridade": lida(autorizacao)["authority_id"], "capacidade": capacidade,
                "parametros": parametros}

    def nova_operacao(self, esperada: dict[str, Any], dita: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """The one that this authorization reserved, and that is what was asked for. Also after an interruption, so as never to dispatch twice.

        The target and the profile do not tell it from another: only the authorization does, which no other dispatch has. SAWE records it
        with the reservation, before it starts anything. ``dita``: what the dispatch answered, if it did: it has to be the same one."""
        novas = [o for o in self.casa.operacoes() if o["operation_id"] not in esperada["antes"]]
        nossas = [o for o in novas if o["authority_id"] == esperada["autoridade"] and str(o["capability"]).startswith("dispatch_")]
        if len(nossas) > 1:
            raise Parar("The journal has more than one new operation with this authorization. Nobody can say which one is of the pilot: see sawe status.")
        dita = dita or {}
        disse = (dita.get("operation_id"), (dita.get("receipt") or {}).get("dispatchId"))
        if not nossas:
            if any(disse):
                raise Parar("The dispatch answered with an operation that the journal does not have with this authorization. NO PROOF that it is of the pilot.")
            if any(o["target"].casefold() == self.dado["alvo"].casefold() for o in novas):
                print("\nThere is a new operation on this PR with another authorization. It is not of this pilot, and it is not used.")
            return None
        nossa = nossas[0]
        igual = {"the capability": nossa["capability"] == esperada["capacidade"], "the target": nossa["target"].casefold() == self.dado["alvo"].casefold(),
                 "the profile": nossa["profile"] == self.dado["profile"], "the parameters": json.loads(nossa["parameters"] or "{}") == esperada["parametros"],
                 "the operation that was answered": disse[0] in (None, nossa["operation_id"]), "the receipt": disse[1] in (None, nossa["dispatch_id"])}
        if outros := [nome for nome, certo in igual.items() if not certo]:
            raise Parar(f"The operation with this authorization is not the one that was asked for ({', '.join(outros)}). NO PROOF that it is of the pilot.")
        return nossa

    def despachar(self) -> None:
        if self.dado.get("dispatch"):
            return
        titulo("A reviewer")
        autorizacao = Path(self.dado["autorizacao"])
        dita = None
        if self.dado.get("esperada") is None:
            codigo, dito = self.resposta(self.casa.despacho, self.argumentos(), autorizacao)
            if codigo or dito.get("allowed") is not True:
                if "MODEL_NOT_LISTED" in codigos(dito) or "TERMINAL_NOT_OF_RUN" in codigos(dito):
                    print("Check that this is the terminal of the Run of the task, and the model.")
                raise Parar(f"SAWE would not dispatch now, and nothing was done: {self.recusa(dito)}")
            if not autoriza("start ONE reviewer in Orca, with your model and your account", f"worker dispatch {shlex.join(self.argumentos())} --live"):
                raise Parar("No reviewer was started.")
            d = self.dado
            capacidade = next(c for c in lida(autorizacao)["capabilities"] if c.startswith("dispatch_"))
            self.guardar(esperada=self.esperar_operacao(autorizacao, capacidade, {
                "purpose": d["purpose"], "task_id": d["tarefa"], "worktree": d["worktree"], "agent": d["agent"], "model": d["model"], "findings": [],
                "head": d["head"], "base": d["base"], **({"supersedes": d["substitui"]} if d.get("substitui") else {})}))
            codigo, dita = self.resposta(self.casa.despacho, [*self.argumentos(), "--live"], autorizacao)
            dito = dita
            if codigo:
                print(f"\nThe dispatch was not accepted: {self.recusa(dito)}")
        feita = self.nova_operacao(self.dado["esperada"], dita)
        if feita is None:
            self.guardar(esperada=None)
            raise Parar("Nothing was reserved or started. Fix what was said above and run it again.")
        if feita["state"] == "uncertain" and not feita["dispatch_id"]:
            self.encerrar(feita["operation_id"])
        elif feita["state"] == "not_committed":
            self.relatar("#114 dispatch that did not start", "OK", "SAWE itself closed it as not_committed")
            self.substituir(feita["operation_id"])
        elif not feita["dispatch_id"]:
            raise Parar(f"The operation is {feita['state']} and has no receipt. The script does not decide that: see sawe operation show {feita['operation_id']}")
        self.guardar(operacao=feita["operation_id"], dispatch=feita["dispatch_id"])
        if self.dado.get("substitui"):
            self.relatar("#114 the target accepts another dispatch", "OK", "the closed operation was superseded")
        elif "#114 dispatch refused by Orca" not in self.dado["relato"]:
            self.relatar("#114 dispatch refused by Orca", "NO PROOF", "Orca refused none, and the pilot provokes no failure")
        print("  The reviewer started.")

    def substituir(self, operacao: str) -> None:
        self.guardar(substitui=operacao, esperada=None)
        raise Esperar("That operation is closed. Fix the cause that Orca told, if any, and go on: the next dispatch supersedes it.")

    def encerrar(self, operacao: str) -> None:
        """#114: a dispatch that Orca really refused, closed by a typed authorization."""
        titulo("#114: Orca refused the dispatch, and the operation is uncertain")
        codigo, dito = self.resposta(self.casa.autorizar, ["settle", operacao, "--output", str(self.nova_saida("settle"))])
        if codigo:
            raise Esperar(f"It cannot be closed yet: {self.recusa(dito)}")
        if not autoriza("close in the journal the operation that did not start; nothing leaves your machine", dito["command"]):
            raise Parar("The operation is still uncertain.")
        palavras = shlex.split(dito["command"])
        codigo, dito = self.resposta(self.casa.sawe, palavras[palavras.index("--authorization"):])
        feito = codigo == 0 and dito.get("kind") in ("not_started", "abandoned")
        self.conferir("#114 dispatch refused by Orca", feito, f"closed by grants settle: {dito.get('kind') if feito else 'no'}")
        if not feito:
            raise Parar(f"The operation was not closed: {self.recusa(dito)}")
        self.substituir(operacao)

    def acompanhar(self) -> dict[str, Any]:
        codigo, dito = self.resposta(self.casa.sawe, ["operation", "track", self.dado["operacao"], "--profile", self.dado["profile"]])
        if codigo:
            raise Esperar(f"SAWE did not track the operation: {self.recusa(dito)}")
        return dito

    def trabalho(self) -> None:
        """#117: looking before publishing does not close the review."""
        if self.dado.get("acompanhada"):
            return
        titulo("#117: tracking before publishing")
        dito = self.acompanhar()
        visto = dito.get("observation") or {}
        if (visto.get("worker") or {}).get("status") != "ended":
            raise Esperar("For Orca, the reviewer has not ended yet. Come back when it does. If the review is ready and it does not leave, "
                          f"release it yourself: orca orchestration worker-release --dispatch {self.dado['dispatch']}")
        self.conferir("#117 tracking before publishing does not close the review", dito.get("state") == "worker_completed", f"state {dito.get('state')}")
        if self.dado.get("conjunto"):
            em_vigor = visto.get("permissions_in_force")
            self.relatar("#119 permissions in force", {True: "OK", False: "DIFFERENT"}.get(em_vigor, "NO PROOF"),
                         {True: "they held for the whole session", False: "another agent acted"}.get(em_vigor, "the session does not say"))
            codigo, log = self.resposta(self.casa.permissoes, ["log", "--operation", self.dado["operacao"]])
            contas = Counter(p["answer"] for p in log.get("requests") or () if re.fullmatch(r"[a-z_]+", str(p.get("answer"))))
            lido = codigo == 0 and isinstance(log.get("requests"), list) and not log.get("unread")
            self.relatar("#119 log of permissions", "OK" if lido else "NO PROOF",
                         ", ".join(f"{k} {v}" for k, v in sorted(contas.items())) or ("no request recorded" if lido else "it was not read whole"))
        self.guardar(acompanhada=True)

    def publicar(self, autorizacao: str, *mais: str) -> tuple[int, dict[str, Any]]:
        return self.resposta(self.casa.publicacao, [self.dado["alvo"], "--operation", self.dado["operacao"], "--body-file", self.dado["texto"], *mais],
                             Path(autorizacao))

    def vencida(self) -> None:
        """M-4: the authorization has to really expire."""
        if self.dado.get("venceu"):
            return
        titulo("M-4: has the first authorization expired?")
        if not Path(self.dado["texto"]).is_file():
            raise Esperar("The file of the review is not in the worktree.")
        if (falta := self.vence(self.dado["autorizacao"]) - agora()) > -5:
            hora = datetime.fromtimestamp(self.vence(self.dado["autorizacao"]) + 60)
            raise Esperar(f"It is still valid for {max(1, round(falta / 60))} min. Come back after {hora:%H:%M}. Meanwhile, piloto-e3b.py can be run.")
        codigo, dito = self.publicar(self.dado["autorizacao"])
        vistos = codigos(dito)
        self.conferir("M-4 with the authorization expired the review is not published", dito.get("status") == "denied" and "UNAUTHORIZED_PUBLICATION" in vistos,
                      ", ".join(vistos) or str(dito.get("status")))
        self.guardar(venceu=True)

    def outra(self) -> None:
        if self.dado.get("publicada") or (self.dado.get("outra") and self.vence(self.dado["outra"]) > agora() + 60):
            return
        titulo("M-4: authorize again, only this text")
        saida = self.nova_saida("publish")
        codigo, dito = self.resposta(self.casa.autorizar, ["publish", self.dado["operacao"], "--body-file", self.dado["texto"], "--output", str(saida)])
        if codigo:
            raise Parar(f"Nothing was authorized: {self.recusa(dito)}")
        self.guardar(outra=str(saida))

    def reconciliar(self) -> None:
        """R157-05: a publication that was asked for and whose end is not known here. Seen on the PR, it is done. If a call of it is in the
        journal, it may have been sent, and it is never repeated. SAWE records the call before it sends: without one, or with one that it
        recorded as not sent, nothing left, and it may be asked for again, with another "yes"."""
        if self.dado.get("publicada") or not self.dado.get("publicando"):
            return
        titulo("What came of the publication")
        dito = self.acompanhar()  # GitHub first, and then the journal: a call that begins meanwhile is seen
        entrega = ((dito.get("observation") or {}).get("delivery") or {}).get("status")
        talvez = [c for c in self.casa.chamadas(self.dado["operacao"]) if c["unsent"] is None]
        if entrega == "confirmed":
            for chave in self.PUBLICADA:
                self.conferir(chave, bool(talvez), "delivery confirmed" if talvez else "delivery confirmed, but by no call of SAWE")
            self.guardar(publicada=True)
            return self.provar(dito)
        if talvez:
            for chave in self.PUBLICADA:
                self.relatar(chave, "NO PROOF", f"a call may have been sent; delivery {entrega}")
            raise Esperar("See on the PR whether the review is there. The script does not try to publish again; running it again only checks.")
        self.guardar(publicando=False)
        print("Nothing was sent: the journal has no call that may have been. It can be asked for again.")

    def sair(self) -> None:
        if self.dado.get("publicada"):
            return
        titulo("Publish the review")
        codigo, dito = self.publicar(self.dado["outra"])
        if codigo or dito.get("allowed") is not True:
            raise Parar(f"SAWE would not publish now, and nothing was sent: {self.recusa(dito)}")
        if not autoriza("publish the text you authorized, as a review comment on the PR", f"review publish {self.dado['alvo']} --live"):
            raise Parar("Nothing was published.")
        self.guardar(publicando=True)  # from here on the journal and the PR say what came of it, also after an interruption
        codigo, dito = self.publicar(self.dado["outra"], "--live")
        if codigo or (dito.get("receipt") or {}).get("outcome") != "answered":
            duvidas = (dito.get("receipt") or {}).get("doubts") or ()  # of fixed words, and never what GitHub said
            print(f"\nThe publication did not answer as expected: {'; '.join(map(str, duvidas)) or self.recusa(dito)}")
        self.reconciliar()
        if not self.dado.get("publicada"):
            raise Esperar("The review was not published.")

    def provar(self, dito: dict[str, Any] | None = None) -> None:
        """RC-Q06: a delivery that was seen is not the objective of the contract. It is committed only if the profile also accepts how the
        worker worked. What was not proven is asked again each time."""
        if self.dado.get("provada"):
            return
        dito = dito or self.acompanhar()
        estado, objetivo = dito.get("state"), ((dito.get("observation") or {}).get("objective") or {}).get("status")
        provada = (estado, objetivo) == ("committed", "proven")
        self.relatar(self.PROVADA, "OK" if provada else "DIFFERENT" if objetivo == "unmet" or estado in ("failed", "abandoned") else "NO PROOF",
                     f"the operation is {estado}; its objective is {objetivo}")
        self.guardar(provada=provada)

    def limpar(self) -> None:
        titulo("Cleaning")
        self.retirar(self.dado["purpose"], self.dado["agent"], self.dado["worktree"], "regras") if self.dado.get("regras") else print(
            "There are no permissions of this pilot in the worktree.")

    def sozinho(self, passo: Callable[[], None]) -> None:
        """An action asked for by itself: "clean" has an effect, and "report" is evidence. Each is as sure of what it runs on as "continue"."""
        self.identificar()
        passo()

    def seguir(self) -> None:
        if not self.dado.get("preparado"):
            raise Parar('The preparation did not end. Run "prepare" again.')
        self.identificar()
        for passo in self.passos():
            passo()
        self.relatorio()

    def passos(self) -> tuple[Callable[[], None], ...]:
        return (self.tarefa, self.autorizar, self.regras, self.recusas, self.despachar, self.trabalho, self.vencida, self.reconciliar, self.outra, self.sair,
                self.provar, self.limpar)

    def relatorio(self) -> None:
        linhas = list(self.dado.get("relato", {}).values())
        if self.terminou():
            linhas += e3b.faltantes(linhas, self.OBRIGATORIAS)
        print(f"\n------------------- report, to paste in {self.ONDE} -------------------")
        print("\n".join(f"{nome}: {visto}" for nome, visto in (*self.dado.get("identidade", ()), *self.dado.get("ferramentas", ()))))
        for qual, chaves in self.dado.get("anteriores", ()):
            print(f"Seen with SAWE {qual}, before this one: {'; '.join(chaves) or 'nothing that is still here'}")
        print("\n".join(linhas) or "Nothing yet.")
        print(e3b.conclusao(linhas, self.terminou()))
        print("---------------------------------------------------------------")


    def terminou(self) -> bool:
        return bool(self.dado.get("publicada"))


def comecar(dado: argparse.Namespace, pasta: Path, pedidas: tuple[str, ...] = PEDIDAS, feito: Callable[..., Any] = Piloto) -> Any:
    faltam = [f"--{FLAGS.get(n, n)}" for n in pedidas if not getattr(dado, n)]
    if faltam:
        raise Parar(f"Missing options: {', '.join(faltam)}")
    for nome, forma in (("repo", r"[\w.-]+/[\w.-]+"), ("alvo", r"[\w.-]+/[\w.-]+#\d+"), ("profile", r"\w[\w.-]*"), ("purpose", r"\w+"), ("sha", r"[0-9a-f]{64}")):
        if nome in pedidas and not re.fullmatch(forma, getattr(dado, nome), re.ASCII):
            raise Parar(f"--{FLAGS.get(nome, nome)} does not have the expected form")
    if any((p / ".git").exists() for p in (pasta, *pasta.parents)):
        raise Parar("--folder cannot be inside a repository: the reviewer would read the authorizations.")
    # Beginning again would forget whose the permissions in the worktree are (R157-03), and what was already asked for.
    if (pasta / "piloto.json").exists() and any(n in EM_CURSO or n.startswith("regras") for n in Piloto.lido(pasta).dado):
        raise Parar('There is already a pilot in progress in this folder. Use "continue". To give up, run "clean" and use another folder.')
    pasta.mkdir(mode=0o700, parents=True, exist_ok=True)
    pasta.chmod(0o700)
    dados = {n: getattr(dado, n) for n in pedidas}
    return feito(pasta, {**dados, "texto": str(Path(dado.texto).expanduser().absolute())})


def main(argv: list[str] | None = None, *, feito: Callable[..., Any] = Piloto, descricao: str | None = __doc__) -> int:
    parser = argparse.ArgumentParser(description=descricao, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("action", choices=("prepare", "continue", "outside", "adopt", "clean", "report"))
    parser.add_argument("--folder", dest="pasta", metavar="FOLDER", type=Path, required=True, help="where the progress and the authorizations are kept, outside any repository")
    for nome, ajuda in (("repo", "OWNER/REPO of the profile"), ("profile", "the profile of SAWE"), ("alvo", "an open PR: OWNER/REPO#NUMBER"),
                        ("purpose", "the purpose of the review, as in the profile"), ("agent", "the agent, as Orca calls it"), ("model", "the model, by its exact name"),
                        ("worktree", "the selector Orca has for the worktree of the reviewer: id:... or identity:..."), ("texto", "the file where the reviewer writes the review"),
                        ("sha", "the SHA-256 of the qualified wheel, as build_wheel.sh said it")):
        flag = FLAGS.get(nome, nome)
        parser.add_argument(f"--{flag}", dest=nome, metavar=flag.upper(), help=ajuda)
    dado = parser.parse_args(argv)
    pasta = dado.pasta.expanduser().resolve()
    piloto: Piloto | None = None  # creating it already imports SAWE, which may be missing
    try:
        if dado.action == "prepare":
            comecar(dado, pasta, feito=feito).preparo()
        else:
            piloto = feito.lido(pasta)
            {"continue": piloto.seguir, "outside": piloto.fora, "adopt": lambda: piloto.adotar(dado.sha), "clean": lambda: piloto.sozinho(piloto.limpar), "report": lambda: piloto.sozinho(piloto.relatorio)}[dado.action]()
    except Esperar as motivo:
        print(f'\nThat is all for now. {motivo}\nTo go on: run "continue" again.')
        return 0
    except Parar as motivo:
        print(f"\nStopped: {motivo}")
        if dado.action == "continue" and piloto and (piloto.dado.get("regras") or {}).get("state") in ("applying", "applied"):
            print('The permissions of the reviewer are still in the worktree. If you will not go on, run "clean".')
        return 1
    except ImportError:
        print("\nStopped: this Python does not have SAWE with E4. Run it with the Python where it is installed.")
        return 1
    except KeyboardInterrupt:
        print('\nInterrupted. The progress is kept: run "continue" to go on, or "clean" to give up.')
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
