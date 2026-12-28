#!/usr/bin/env python3
"""From an issue to a delivered PR with SAWE: one developer, dispatched and followed. It comes before pilots A and B of 1.2.0.

It is COMPLEMENTARY evidence (D-120-22): it counts for no criterion of pilot A (#125) or pilot B (#103), and it does not make the PR eligible.
It uses piloto-guiado.py, piloto-parecer.py and piloto-e3b.py, beside this file: keep the four in the same folder.
Run it with the Python of the qualified wheel, in a terminal of the Orca Run that has the task:

    python piloto-implementacao.py prepare --folder ~/sawe-issue --repo OWNER/REPO --profile PROFILE --target OWNER/REPO#ISSUE \\
        --agent AGENT --model MODEL --worktree id:... --wheel-sha256 SHA256
    python piloto-implementacao.py continue --folder ~/sawe-issue
    python piloto-implementacao.py clean --folder ~/sawe-issue          (if it stops for good before its end)
    python piloto-implementacao.py report --folder ~/sawe-issue

prepare    checks the machine and the issue, and shows the text that the task of Orca needs; keeps the options in --folder
continue   takes the next step. When it has to wait, it says for what and leaves: run it again later
clean      takes out of the worktree the permissions that this script wrote, and only those, when its worker is known to have ended.
           At the end, "continue" already offers it
report     shows what is already known

Before each effect the script shows what it is and waits for the word "yes". Any other answer stops there, and nothing is done.
Possible effects: writing and taking out the permissions of the developer in the worktree, starting ONE developer, and, only if SAWE did
not see which PR it opened, recording in the journal the one that you say. You type the AUTHORIZE yourself. The developer pushes a branch,
opens the PR and publishes its report. A dispatch that may have been made is never repeated. Nothing here reviews or merges.
The report has no path, repository, profile, model or text of the work.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from pathlib import Path
from typing import Any

_ao_lado = importlib.util.spec_from_file_location("piloto_guiado", Path(__file__).with_name("piloto-guiado.py"))
guiado = importlib.util.module_from_spec(_ao_lado)
_ao_lado.loader.exec_module(guiado)
parecer = guiado.parecer
e3b, Parar, Esperar, autoriza, titulo = parecer.e3b, parecer.Parar, parecer.Esperar, parecer.autoriza, parecer.titulo

PEDIDAS = ("repo", "profile", "alvo", "agent", "model", "worktree", "sha")
PURPOSE = "implementation"
CAPACIDADE = "dispatch_developer"
PROVADA = "4. implementation ended with its objective proven"
# How SAWE knows the PR. Only the first is proof that this operation opened it.
LIGACOES = {"created_by_operation": ("OK", "opened by this operation, as its session shows"),
            "closes_issue": ("STATED", "GitHub links it to the issue; the session did not prove who opened it"),
            "closes_issue_body": ("STATED", "its text says that it closes the issue; the session did not prove who opened it"),
            "declared": ("STATED", "said by the maintainer; the session did not prove who opened it")}


class Implementacao(parecer.Piloto):
    ONDE = "#125, as complementary evidence"
    PURPOSE, PROVADA, DESPACHADA = PURPOSE, PROVADA, "2. developer dispatched from the issue"
    ALVO, FAZ = "issue", "pushes a branch and opens a PR"  # what it is dispatched on, and what the developer does
    SEGUINTES = ("technical_review",)
    OBRIGATORIAS = ("1. issue without a PR", DESPACHADA, "3. PR of the issue", PROVADA,
                    "5. next stage told by SAWE")

    @staticmethod
    def hospedeiro(dado: dict[str, Any]) -> Any:
        return guiado.Casa(dado)

    def contexto(self, alvo: str) -> dict[str, Any]:
        """Read-only: it records nothing, as ``next`` would."""
        codigo, dito = self.resposta(self.casa.sawe, ["context", alvo, "--profile", self.dado["profile"]])
        if codigo:
            raise Parar(f"SAWE could not read {alvo}: {self.recusa(dito)}")
        return dito

    def livre(self) -> None:
        """The issue is open, and no PR is known for it. The dispatch checks again that it is open."""
        trabalho = self.contexto(self.dado["alvo"]).get("work") or {}
        if (trabalho.get("issue") or {}).get("state") != "OPEN":
            raise Parar("--target has to be an open issue.")
        if trabalho.get("pr"):
            raise Parar("SAWE already knows a PR of this issue. This script begins before there is one.")

    # Preparation ---------------------------------------------------------------------------------------------------------------

    def preparo(self) -> None:
        titulo("Preparation (read-only, except for the folder of this script)")
        self.maquina()
        self.livre()
        codigo, dito = self.resposta(self.casa.permissoes, ["show", "--purpose", self.PURPOSE, "--agent", self.dado["agent"]])
        if codigo:
            raise Parar(f"The permissions could not be read: {self.recusa(dito)}")
        self.guardar(conjunto=dito.get("status") == "shown")
        if texto := dito.get("task_text"):
            print(f"\nPut this text in the task of Orca, with the link of the {self.ALVO} and what your profile demands of the developer:\n")
            print("\n".join(f"  | {linha}" for linha in texto.splitlines()))
        print("\nDo not tell the developer about the pilots, and ask for no defect and no review.\n"
              "\nState it only if it is true: the project needs this work anyway, it is not in the critical path of a release, and nobody else is\n"
              "writing on it.")
        if e3b.perguntar('Type "yes" to state it: ').lower() != "yes":
            raise Parar("Without that, this work does not begin here.")
        self.relatar("0. work the project needed", "STATED", "by the maintainer; the script cannot check it")
        self.preparado()
        self.guardar(preparado=True)
        print('\nCreate the task in the terminal of the Run and run "continue" in that terminal.')

    def preparado(self) -> None:
        self.relatar("1. issue without a PR", "OK", "open, and no PR is known for it")

    def ainda_livre(self) -> None:
        """Before anything is written or authorized: the issue may have been closed, or have a PR, since the last run."""
        if not self.dado.get("dispatch") and self.dado.get("esperada") is None:
            self.livre()

    # The developer -------------------------------------------------------------------------------------------------------------

    def pedido(self) -> dict[str, Any]:
        d = self.dado
        return {"purpose": self.PURPOSE, "task_id": d["tarefa"], "worktree": d["worktree"], "agent": d["agent"], "model": d["model"], "findings": [],
                **({"supersedes": d["substitui"]} if d.get("substitui") else {})}

    def argumentos(self, **troca: str) -> list[str]:
        d = {**self.dado, **troca}
        return [d["alvo"], "--purpose", self.PURPOSE, "--task", d["tarefa"], "--worktree", d["worktree"], "--agent", d["agent"], "--model", d["model"],
                *(["--supersedes", d["substitui"]] if d.get("substitui") else [])]

    def regras(self) -> None:
        if self.dado["conjunto"] and not self.dado.get("dispatch"):
            self.permitir(self.PURPOSE, self.dado["agent"], self.dado["worktree"], "regras", "The permissions of the developer in the worktree")

    def autorizar(self) -> None:
        if self.dado.get("esperada") or self.dado.get("dispatch"):
            return
        if self.dado.get("autorizacao") and self.dado.get("autorizado") == self.pedido() and self.vence(self.dado["autorizacao"]) > parecer.agora() + 60:
            return
        titulo(f"Authorize the {self.PURPOSE}")
        saida = self.nova_saida(self.PURPOSE)
        self.casa.exata({"target": self.dado["alvo"], "capability": CAPACIDADE, "parameters": self.pedido()}, saida, self.ALVO)
        self.guardar(autorizacao=str(saida), autorizado=self.pedido())

    def despachar(self) -> None:
        if self.dado.get("dispatch"):
            return
        titulo("A developer")
        autorizacao, dita = Path(self.dado["autorizacao"]), None
        if self.dado.get("esperada") is None:
            self.livre()  # and once more, because the person took time to answer
            codigo, dito = self.resposta(self.casa.despacho, self.argumentos(), autorizacao)
            if codigo or dito.get("allowed") is not True:
                raise Parar(f"SAWE would not dispatch now, and nothing was done: {self.recusa(dito)}")
            if not autoriza(f"start ONE developer in Orca, with your model and your account. It {self.FAZ}",
                            f"worker dispatch {parecer.shlex.join(self.argumentos())} --live"):
                raise Parar("No developer was started.")
            self.guardar(esperada=self.esperar_operacao(autorizacao, CAPACIDADE, self.pedido()))
            codigo, dita = self.resposta(self.casa.despacho, [*self.argumentos(), "--live"], autorizacao)
            if codigo:
                print(f"\nThe dispatch was not accepted: {self.recusa(dita)}")
        feita = self.nova_operacao(self.dado["esperada"], dita)
        if feita is None:
            self.guardar(esperada=None)
            raise Parar("Nothing was reserved or started. Fix what was said above and run it again.")
        if feita["state"] in guiado.ENCERRADAS:
            self.outra_tentativa(feita["operation_id"], feita["state"])
        if not feita["dispatch_id"]:
            self.relatar(self.DESPACHADA, "DIFFERENT", f"the operation is {feita['state']}, without a receipt")
            raise Esperar(f"The developer may have started, and it is not started again. See: sawe operation show {feita['operation_id']}\n"
                          "Recover its receipt, or prove that it did not start (python -m sawe_orca.grants settle), and come back.")
        self.guardar(operacao=feita["operation_id"], dispatch=feita["dispatch_id"])
        self.relatar(self.DESPACHADA, "OK", "one operation, with the authorization of this script")

    def outra_tentativa(self, operacao: str, estado: str) -> None:
        self.guardar(substitui=operacao, esperada=None, dispatch=None, operacao=None, autorizacao=None, tarefa=None)
        raise Esperar(f"The {self.PURPOSE} ended {estado}. Find out why. If you go on, another attempt supersedes it, with another authorization.")

    # What it delivered ---------------------------------------------------------------------------------------------------------

    def entregue(self) -> None:
        if self.dado.get("provada"):
            return
        titulo("Is the implementation delivered?")
        estado = next((o["state"] for o in self.casa.operacoes() if o["operation_id"] == self.dado["operacao"]), None)
        if estado in guiado.ENCERRADAS:  # a person may have closed it meanwhile
            self.relatar(PROVADA, "DIFFERENT", f"the operation is {estado}")
            self.outra_tentativa(self.dado["operacao"], estado)
        dito = self.acompanhar()
        visto = dito.get("observation") or {}
        if dito.get("state") in guiado.ENCERRADAS:
            self.relatar(PROVADA, "DIFFERENT", f"the operation is {dito['state']}; its objective is {(visto.get('objective') or {}).get('status')}")
            self.outra_tentativa(self.dado["operacao"], dito["state"])
        if (visto.get("worker") or {}).get("status") != "ended":
            raise Esperar("For Orca, the developer has not ended yet. Come back when it does.")
        if not visto.get("pr"):
            dito, visto = self.associar()
        sinal, porque = LIGACOES.get(visto.get("association"), ("NO PROOF", "SAWE does not say how this PR is linked to the issue"))
        self.relatar("3. PR of the issue", sinal, porque)
        self.guardar(pr=visto["pr"])
        estado, objetivo = dito.get("state"), (visto.get("objective") or {}).get("status")
        certo = (estado, objetivo) == ("committed", "proven")
        self.relatar(PROVADA, "OK" if certo else "DIFFERENT" if objetivo == "unmet" else "NO PROOF",
                     f"the operation is {estado}; its objective is {objetivo}")
        if not certo:
            raise Esperar(f"The delivery is not proven, and no review begins from it. See: sawe operation show {self.dado['operacao']}")
        self.guardar(provada=True)

    def associar(self) -> tuple[dict[str, Any], dict[str, Any]]:
        """The session did not show which PR the developer opened: a person says it, and it stays recorded as said."""
        numero = e3b.perguntar("\nSAWE did not see which PR the developer opened. Its number, or Enter if there is none: ")
        if not re.fullmatch(r"[1-9]\d*", numero, re.ASCII):
            raise Esperar("There is no PR yet. See the task in Orca.")
        pedido = ["operation", "associate", self.dado["operacao"], "--profile", self.dado["profile"], "--pr", numero]
        if not autoriza("record in the journal that this is the PR of the issue; nothing leaves your machine", f"sawe {parecer.shlex.join(pedido)}"):
            raise Esperar("Without its PR, the delivery cannot be verified.")
        codigo, dito = self.resposta(self.casa.sawe, pedido)
        if codigo:
            raise Esperar(f"The PR was not recorded: {self.recusa(dito)}")
        dito = self.acompanhar()
        visto = dito.get("observation") or {}
        if not visto.get("pr"):
            raise Esperar("SAWE still does not know the PR of this operation.")
        return dito, visto

    def seguinte(self) -> None:
        """What SAWE says that comes next, and the stages of this PR: the eligibility for pilot A is decided on it, by people."""
        if self.dado.get("seguinte"):
            return
        titulo("What comes next")
        alvo = f"{self.dado['repo']}#{self.dado['pr']}"
        dito = self.contexto(alvo)
        agora, foto = dito.get("now") or {}, dito.get("snapshot") or {}
        proxima = str(agora.get("next"))
        print(f"  PR:             {alvo}, into {foto.get('base_ref')}\n  next:           {proxima}\n  class of work:  {parecer.json.dumps(agora.get('class'))}\n"
              f"  checks:         {agora.get('required_checks')}")
        self.conferir("5. next stage told by SAWE", proxima in self.SEGUINTES, re.sub(r"\W+", " ", proxima))
        self.guardar(seguinte=True)
        print("\nBefore any review is asked for, show this PR to the Architect of SAWE: its eligibility for pilot A is decided now.")

    def limpar(self) -> None:
        titulo("Cleaning")
        self.retirar(self.PURPOSE, self.dado["agent"], self.dado["worktree"], "regras") if self.dado.get("regras") else print(
            "There are no permissions of this script in the worktree.")

    def seguir(self) -> None:
        if not self.dado.get("preparado"):
            raise Parar('The preparation did not end. Run "prepare" again.')
        self.identificar()
        for passo in (self.ainda_livre, self.tarefa, self.regras, self.autorizar, self.despachar, self.entregue, self.seguinte, self.limpar):
            passo()
        self.relatorio()

    def relatorio(self) -> None:
        super().relatorio()
        print("Complementary evidence: it counts for no criterion of pilots A and B.")

    def terminou(self) -> bool:
        return bool(self.dado.get("provada") and self.dado.get("seguinte"))


def main(argv: list[str] | None = None, *, feito: type[Implementacao] = Implementacao, descricao: str | None = __doc__,
         alvo: str = "an open issue: OWNER/REPO#NUMBER") -> int:
    parser = argparse.ArgumentParser(description=descricao, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("action", choices=("prepare", "continue", "clean", "report"))
    parser.add_argument("--folder", dest="pasta", metavar="FOLDER", type=Path, required=True, help="where the progress and the authorization are kept, outside any repository")
    ajudas = {"repo": "OWNER/REPO of the profile", "profile": "the profile of SAWE", "alvo": alvo, "agent": "the agent, as Orca calls it",
              "model": "the model, by its exact name", "worktree": "the selector Orca has for the worktree of the developer: id:... or identity:...",
              "sha": "the SHA-256 of the qualified wheel, as build_wheel.sh said it"}
    for nome in PEDIDAS:
        flag = parecer.FLAGS.get(nome, nome)
        parser.add_argument(f"--{flag}", dest=nome, metavar=flag.upper(), help=ajudas[nome])
    dado = parser.parse_args(argv)
    pasta = dado.pasta.expanduser().resolve()
    piloto: Any = None
    try:
        if dado.action == "prepare":
            dado.texto = ""  # this work has no text to publish
            parecer.comecar(dado, pasta, PEDIDAS, feito).preparo()
        else:
            piloto = feito.lido(pasta)
            if set(PEDIDAS) - set(piloto.dado) or "purpose" in piloto.dado or ("findings" in piloto.dado) != (feito.PURPOSE == "correction"):
                raise Parar("This folder is of another pilot.")
            {"continue": piloto.seguir, "clean": lambda: piloto.sozinho(piloto.limpar), "report": lambda: piloto.sozinho(piloto.relatorio)}[dado.action]()
    except Esperar as motivo:
        print(f'\nThat is all for now. {motivo}\nTo go on: run "continue" again.')
        return 0
    except Parar as motivo:
        print(f"\nStopped: {motivo}")
        if piloto and (piloto.dado.get("regras") or {}).get("state") in ("applying", "applied"):
            print('The permissions of the developer are still in the worktree. If you will not go on, run "clean".')
        return 1
    except ImportError:
        print("\nStopped: this Python does not have SAWE. Run it with the Python where the qualified wheel is installed.")
        return 1
    except KeyboardInterrupt:
        print('\nInterrupted. The progress is kept: run "continue" to go on, or "clean" to give up.')
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
