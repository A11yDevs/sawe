#!/usr/bin/env python3
"""Pilot of SEP-0004, the part of the review: M-4 (E4) and what is still to prove of 1.2.0 (#114 to #119), with a real review.

The part of the role that coordinates is piloto-e3b.py, beside this file, which uses it: keep both in the same folder.
Run it with the Python where SAWE is installed, in the worktree of the reviewer, in a terminal of the Orca Run that has the task:

    python piloto-parecer.py prepare --folder ~/sawe-pilot --repo OWNER/REPO --profile PROFILE --target OWNER/REPO#PR \\
        --purpose technical_review --agent AGENT --model MODEL --worktree id:... --body-file parecer.md --wheel-sha256 SHA256
    python piloto-parecer.py continue --folder ~/sawe-pilot
    python piloto-parecer.py outside --folder ~/sawe-pilot       (when "continue" asks for it, in a terminal outside Orca)
    python piloto-parecer.py clean --folder ~/sawe-pilot         (if the pilot stops for good before its end)
    python piloto-parecer.py report --folder ~/sawe-pilot

prepare    checks the machine and keeps the options in --folder; shows the text that the task of Orca needs
continue   takes the next step. When it has to wait, it says for what and leaves: run it again later
outside    asks for a dispatch, without executing it, from where there is no Run: SAWE has to refuse
clean      takes out of the worktree the permissions that the pilot wrote. At the end, "continue" already offers it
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


def agora() -> float:
    return time.time()


# --- The script -----------------------------------------------------------------------------------------------------------------

def codigos(dito: dict[str, Any]) -> list[str]:
    """Only the reasons that are codes of SAWE: a free text may have data of the machine."""
    return [m for m in dito.get("reasons") or () if isinstance(m, str) and re.fullmatch(r"[A-Z_]+", m)]


class Piloto:
    ONDE = "#125"  # where the report goes
    PUBLICADA = ("M-4 the review is published without an authorization written by hand", "#117 the review is still published after it was tracked")
    PROVADA = "M-4 the operation ended with its objective proven"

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
        self.guardar(relato={**self.dado.get("relato", {}), chave: f"{sinal:<9} {chave}: {texto}"})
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
        return datetime.fromisoformat(json.loads(Path(arquivo).read_text(encoding="utf-8"))["expires_at"]).timestamp()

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
        if self.dado.get("autorizacao") and (self.dado.get("dispatch") or self.vence(self.dado["autorizacao"]) > agora() + 60):
            return
        titulo("Authorize the review, for 1 hour")
        saida = self.nova_saida("review")
        codigo, dito = self.resposta(self.casa.autorizar, ["review", self.dado["alvo"], "--purpose", self.dado["purpose"], "--agent", self.dado["agent"],
                                                           "--model", self.dado["model"], "--hours", "1", "--output", str(saida)])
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
        print(f"\nNow, in a terminal OUTSIDE Orca, in the same worktree, run:\n\n  {shlex.join([sys.executable, os.path.abspath(__file__), 'outside', '--folder', str(self.pasta)])}")
        e3b.perguntar("\nWhen it ends, press Enter here: ")
        self.reler()
        if "#116 terminal outside the Run" not in self.dado["relato"]:
            self.relatar("#116 terminal outside the Run", "NO PROOF", "it was not asked for")
        self.guardar(recusas=True)

    def fora(self) -> None:
        if not self.dado.get("autorizacao") or self.dado.get("dispatch"):
            raise Parar('This step is only for when "continue" asks for it.')
        if os.environ.get("ORCA_TERMINAL_HANDLE"):
            raise Parar("This terminal is of Orca. Open an ordinary terminal of the system.")
        self.recusado("#116 terminal outside the Run", "TERMINAL_NOT_OF_RUN")
        print("\nDone. Go back to the terminal of Orca.")

    def regras(self) -> None:
        """The permissions of the purpose, if the profile gives them: unless they are applied, the dispatch is refused."""
        if not self.dado.get("conjunto") or self.dado.get("dispatch"):
            return
        onde = ["--purpose", self.dado["purpose"], "--agent", self.dado["agent"], "--worktree", self.dado["worktree"]]
        if self.resposta(self.casa.permissoes, ["check", *onde])[1].get("status") == "applied":  # also after an interruption: only what is there counts
            return
        titulo("The permissions of the reviewer in the worktree")
        if not autoriza("write in the worktree the permissions that the preparation read", f"worker permissions apply {shlex.join(onde)}"):
            raise Parar("Without the permissions the dispatch would be refused.")
        self.guardar(aplicadas=True)  # before writing: if it stops in the middle, "clean" still takes them out
        codigo, dito = self.resposta(self.casa.permissoes, ["apply", *onde])
        if codigo or dito.get("status") != "applied":
            self.guardar(aplicadas=False)
            raise Parar(f"The permissions were not applied: {self.recusa(dito)}")

    def nova_operacao(self) -> dict[str, Any] | None:
        """The one this pilot created. Also after an interruption, so as never to dispatch twice."""
        novas = [o for o in self.casa.operacoes() if o["operation_id"] not in self.dado["antes"] and o["target"].casefold() == self.dado["alvo"].casefold()
                 and str(o["capability"]).startswith("dispatch_") and o["profile"] == self.dado["profile"]]
        if len(novas) > 1:
            raise Parar("The journal has more than one new operation of this PR. Did another person or agent dispatch? Check with sawe status.")
        return novas[0] if novas else None

    def despachar(self) -> None:
        if self.dado.get("dispatch"):
            return
        titulo("A reviewer")
        autorizacao = Path(self.dado["autorizacao"])
        if self.dado.get("antes") is None:
            codigo, dito = self.resposta(self.casa.despacho, self.argumentos(), autorizacao)
            if codigo or dito.get("allowed") is not True:
                if "MODEL_NOT_LISTED" in codigos(dito) or "TERMINAL_NOT_OF_RUN" in codigos(dito):
                    print("Check that this is the terminal of the Run of the task, and the model.")
                raise Parar(f"SAWE would not dispatch now, and nothing was done: {self.recusa(dito)}")
            if not autoriza("start ONE reviewer in Orca, with your model and your account", f"worker dispatch {shlex.join(self.argumentos())} --live"):
                raise Parar("No reviewer was started.")
            self.guardar(antes=[o["operation_id"] for o in self.casa.operacoes()])
            codigo, dito = self.resposta(self.casa.despacho, [*self.argumentos(), "--live"], autorizacao)
            if codigo:
                print(f"\nThe dispatch was not accepted: {self.recusa(dito)}")
        feita = self.nova_operacao()
        if feita is None:
            self.guardar(antes=None)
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
        self.guardar(substitui=operacao, antes=None)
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

    def sair(self) -> None:
        if self.dado.get("publicada"):
            return
        titulo("Publish the review")
        if not self.dado.get("publicando"):
            codigo, dito = self.publicar(self.dado["outra"])
            if codigo or dito.get("allowed") is not True:
                raise Parar(f"SAWE would not publish now, and nothing was sent: {self.recusa(dito)}")
            if not autoriza("publish the text you authorized, as a review comment on the PR", f"review publish {self.dado['alvo']} --live"):
                raise Parar("Nothing was published.")
            self.guardar(publicando=True)  # from here on it only checks: the script never repeats the call
            codigo, dito = self.publicar(self.dado["outra"], "--live")
            respondida = codigo == 0 and (dito.get("receipt") or {}).get("outcome") == "answered"
            if not respondida:
                print(f"\nThe publication did not answer as expected: {self.recusa(dito)}")
        dito = self.acompanhar()
        entrega = ((dito.get("observation") or {}).get("delivery") or {}).get("status")
        for chave in self.PUBLICADA:
            self.conferir(chave, entrega == "confirmed", f"delivery {entrega}")
        if entrega != "confirmed":
            raise Esperar("See on the PR whether the review is there. The script does not try to publish again; running it again only checks.")
        self.guardar(publicada=True)
        self.provar(dito)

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
        if not self.dado.get("aplicadas"):
            return print("\nThere are no permissions of this pilot in the worktree.")
        titulo("Cleaning")
        if self.dado.get("dispatch") and not self.dado.get("acompanhada"):
            print("The reviewer may still be working. Without the permissions, it can no longer work.")
        onde = ["--agent", self.dado["agent"], "--worktree", self.dado["worktree"]]
        if not autoriza("take out of the worktree the permissions that this pilot wrote", f"worker permissions remove {shlex.join(onde)}"):
            return print('They are still there. To take them out later, run "clean".')
        codigo, dito = self.resposta(self.casa.permissoes, ["remove", *onde])
        if codigo:
            print(f"They were NOT taken out: {self.recusa(dito)}")
        else:
            self.guardar(aplicadas=False)
            print("The permissions were taken out.")

    def seguir(self) -> None:
        if not self.dado.get("preparado"):
            raise Parar('The preparation did not end. Run "prepare" again.')
        self.identificar()
        for passo in (self.tarefa, self.autorizar, self.regras, self.recusas, self.despachar, self.trabalho, self.vencida, self.outra, self.sair, self.provar, self.limpar):
            passo()
        self.relatorio()

    def relatorio(self) -> None:
        linhas = list(self.dado.get("relato", {}).values())
        print(f"\n------------------- report, to paste in {self.ONDE} -------------------")
        print("\n".join(f"{nome}: {visto}" for nome, visto in (*self.dado.get("identidade", ()), *self.dado.get("ferramentas", ()))))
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
    if (pasta / "piloto.json").exists() and {"autorizacao", "correction"} & set(Piloto.lido(pasta).dado):
        raise Parar('There is already a pilot in progress in this folder. Use "continue", or another folder.')
    pasta.mkdir(mode=0o700, parents=True, exist_ok=True)
    pasta.chmod(0o700)
    dados = {n: getattr(dado, n) for n in pedidas}
    return feito(pasta, {**dados, "texto": str(Path(dado.texto).expanduser().absolute())})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("action", choices=("prepare", "continue", "outside", "clean", "report"))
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
            comecar(dado, pasta).preparo()
        else:
            piloto = Piloto.lido(pasta)
            {"continue": piloto.seguir, "outside": piloto.fora, "clean": piloto.limpar, "report": piloto.relatorio}[dado.action]()
    except Esperar as motivo:
        print(f'\nThat is all for now. {motivo}\nTo go on: run "continue" again.')
        return 0
    except Parar as motivo:
        print(f"\nStopped: {motivo}")
        if dado.action == "continue" and piloto and piloto.dado.get("aplicadas"):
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
