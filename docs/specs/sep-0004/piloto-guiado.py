#!/usr/bin/env python3
"""Pilot B of 1.2.0 (V1-05b, #103): the guided cycle on a PR that an architectural review really blocked.

It uses piloto-parecer.py and piloto-e3b.py, beside this file: keep the three in the same folder.
Run it with the Python of the qualified wheel, in a terminal of the Orca Run that has the tasks:

    python piloto-guiado.py prepare --folder ~/sawe-guided --repo OWNER/REPO --profile PROFILE --target OWNER/REPO#PR \\
        --developer-agent AGENT --developer-model MODEL --developer-worktree id:... \\
        --architect-agent AGENT --architect-model MODEL --architect-worktree id:... --body-file reassessment.md --wheel-sha256 SHA256
    python piloto-guiado.py continue --folder ~/sawe-guided
    python piloto-guiado.py clean --folder ~/sawe-guided          (if the pilot stops for good before its end)
    python piloto-guiado.py report --folder ~/sawe-guided

prepare    checks the machine and that the plan of this PR asks for a correction; keeps the options in --folder
continue   takes the next step. When it has to wait, it says for what and leaves: run it again later
clean      takes out of the two worktrees the permissions that the pilot wrote. At the end, "continue" already offers it
report     shows what is already known

The PR has to be one the project needed anyway, and the finding one that nobody asked for: the script asks you to state it, and cannot
check it. It begins with a refusal on purpose, which records nothing. Then there are three effects, each with its own authorization:
starting ONE developer for the correction, starting ONE architect for the reassessment, and publishing ONE reassessment as a comment.
Before each effect the script shows what it is and waits for the word "yes"; you type each AUTHORIZE yourself. It also writes and takes
out the permissions of the agents in the worktrees. A call that may have been made is never repeated. The merge is your decision: the
script does not merge, and only asks what you decided. Do not run piloto-e3b.py or "sawe next" between a proposal and its "yes": SAWE
refuses the confirmation, and another proposal is needed. The report has no path, repository, profile, model or text of a review.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import shlex
import sys
from contextlib import closing
from pathlib import Path
from typing import Any

_ao_lado = importlib.util.spec_from_file_location("piloto_parecer", Path(__file__).with_name("piloto-parecer.py"))
parecer = importlib.util.module_from_spec(_ao_lado)
_ao_lado.loader.exec_module(parecer)
e3b, Parar, Esperar, autoriza, titulo = parecer.e3b, parecer.Parar, parecer.Esperar, parecer.autoriza, parecer.titulo

QUEM = ("developer_agent", "developer_model", "developer_worktree", "architect_agent", "architect_model", "architect_worktree")
PEDIDAS = ("repo", "profile", "alvo", *QUEM, "texto", "sha")
parecer.FLAGS.update({nome: nome.replace("_", "-") for nome in QUEM})
# For each step: who works, the goal that is asked for, the action that the plan has to say, and what it is called in the report.
ETAPAS = {"correction": ("developer", ("--goal", "correction_awaiting_reassessment"), "request_correction"),
          "reassessment": ("architect", (), "request_reassessment")}
ENCERRADAS = ("not_committed", "failed", "abandoned")  # another attempt may supersede these, and no other


class Casa(parecer.Casa):
    def passo(self, args: list[str], autorizacao: Path) -> int:
        from sawe_orca.dispatch_pilot import guided_main
        return guided_main(args, **self.fixo, authorization=autorizacao, runtime=self.runtime())

    def eventos(self, operacao: str) -> list[str]:
        from sawe.journal import JournalReading
        with closing(JournalReading(self.estado / "journal.db")) as journal:
            return [e["kind"] for e in journal.events(operacao)]

    def exata(self, proposta: dict[str, Any], saida: Path) -> dict[str, Any]:
        """The authorization of exactly this proposal, typed on the terminal as those of ``sawe_orca.grants`` are, and by its own code."""
        import uuid

        from sawe.authorization import parameters_digest
        from sawe.layout import ConfigLayout
        from sawe.profile import load_profile
        from sawe_orca import grants, permissions
        perfil = load_profile(ConfigLayout(self.config).profile(self.dado["profile"]), grants.ATTESTATIONS)
        pedido = {k: v for k, v in proposta["parameters"].items() if k != "findings" or v}
        conjunto, _ = permissions.of(perfil.config, pedido["purpose"], pedido["agent"])
        numero = int(proposta["target"].rpartition("#")[2])
        material = {"repository": perfil.config["repository"], "pr": numero, **pedido, **({"permissions": conjunto["ref"]} if conjunto else {})}
        ate = grants._until(2)
        pode = [f"    {linha}" for linha in permissions.described(conjunto, pedido["agent"])] if conjunto else ["    the profile gives it no set of permissions"]
        print("\n".join(["", "One authorization to start one worker, for this and nothing else.", "", f"  PR:          {proposta['target']}",
                         *(f"  {k + ':':<12} {', '.join(v) if isinstance(v, list) else v}" for k, v in pedido.items()),
                         f"  valid:       2 h, until {ate.isoformat()}", "  the agent may, without asking:", *pode, "", "With it you state that:",
                         *(f"  - {frase};" for frase in grants._ATTESTED.values()), ""]), file=sys.stderr, flush=True)
        if not (sys.stdin.isatty() and sys.stderr.isatty()):
            raise Parar("An authorization is typed by a person on a terminal, and there is none.")
        try:
            grants._typed(sys.stdin, sys.stderr)
            grants._write_new(saida, {
                "approved": True, "authority_id": f"guided-{uuid.uuid4().hex}", "expires_at": ate.isoformat(), "profile": perfil.name,
                "target": proposta["target"], "capabilities": [proposta["capability"]], "parameters_digest": parameters_digest(material),
                **dict.fromkeys(grants.ATTESTATIONS, True)})
        except grants.Refused as exc:
            raise Parar(f"Nothing was authorized: {exc}") from None
        return material


def razoes(dito: dict[str, Any]) -> str:
    """Only codes: a free text may have data of the machine."""
    ditas = [r.get("code") if isinstance(r, dict) else r for r in dito.get("reasons") or ()]
    return ", ".join(r for r in ditas if isinstance(r, str) and re.fullmatch(r"\w+", r)) or "no reason that can be shown"


class Guiado(parecer.Piloto):
    ONDE = "#103"
    PUBLICADA = ("3. reassessment published",)
    PROVADA = "3. reassessment ended with its objective proven"

    @staticmethod
    def hospedeiro(dado: dict[str, Any]) -> Any:
        return Casa(dado)

    # Preparation ---------------------------------------------------------------------------------------------------------------

    def preparo(self) -> None:
        titulo("Preparation (read-only, except for the folder of the pilot)")
        if self.dado["developer_worktree"] == self.dado["architect_worktree"]:
            raise Parar("The developer and the architect need different worktrees: the permissions of one are not those of the other.")
        self.maquina()
        conjuntos = {}
        for etapa, (quem, *_resto) in ETAPAS.items():
            codigo, dito = self.resposta(self.casa.permissoes, ["show", "--purpose", etapa, "--agent", self.dado[f"{quem}_agent"]])
            if codigo:
                raise Parar(f"The permissions of the {etapa} could not be read: {self.recusa(dito)}")
            conjuntos[etapa] = dito.get("status") == "shown"
            if texto := dito.get("task_text"):
                print(f"\nPut this text in the task of the {etapa}, with the link of the PR and what your profile demands:\n")
                print("\n".join(f"  | {linha}" for linha in texto.splitlines()))
        self.guardar(conjuntos=conjuntos)
        meta = ETAPAS["correction"][1]
        _, plano = self.resposta(self.casa.sawe, ["plan", self.dado["alvo"], "--profile", self.dado["profile"], *meta])
        passos = plano.get("steps") or [{}]
        if plano.get("status") != "plan_found" or passos[0].get("action") != "request_correction":
            raise Parar(f"The plan of this PR does not ask for a correction now ({plano.get('status') or self.recusa(plano)}; {razoes(plano)}). "
                        "There is no occasion here: do not make one.")
        print("\nState it only if it is true: this PR was needed anyway, no defect was put in it or left for the reviewer to find, and\n"
              "neither this pilot nor the finding was told to the architect. No other person or agent will write to its branch.")
        if e3b.perguntar('Type "yes" to state it: ').lower() != "yes":
            raise Parar("Without that, this PR does not count for #103.")
        self.relatar("0. legitimate occasion", "STATED", "by the maintainer; the script cannot check it")
        self.guardar(preparado=True)
        print('\nCreate the task of the correction in the terminal of the Run and run "continue" in that terminal.')

    # One guided step ---------------------------------------------------------------------------------------------------------------

    def etapa(self, nome: str) -> dict[str, Any]:
        return self.dado.get(nome) or {}

    def anotar(self, nome: str, **mais: Any) -> None:
        self.guardar(**{nome: {**self.etapa(nome), **mais}})

    def passo(self, nome: str, *mais: str) -> tuple[int, dict[str, Any]]:
        """The guided host, always with the same request. Without an authorization of its own, it is given one that allows nothing."""
        quem, meta, _ = ETAPAS[nome]
        feito, nada = self.etapa(nome), self.pasta / "nothing.json"
        nada.write_text("{}\n", encoding="utf-8")
        pedido = [self.dado["alvo"], "--task", feito["tarefa"], "--worktree", self.dado[f"{quem}_worktree"], "--agent", self.dado[f"{quem}_agent"],
                  "--model", self.dado[f"{quem}_model"], *meta, *(["--supersedes", feito["substitui"]] if feito.get("substitui") else [])]
        return self.resposta(self.casa.passo, [*pedido, *mais], Path(feito["autorizacao"]) if feito.get("autorizacao") else nada)

    def proposta(self, nome: str) -> dict[str, Any]:
        codigo, dito = self.passo(nome)
        proposta = dito.get("proposal")
        if codigo or dito.get("status") != "proposed" or not isinstance(proposta, dict) or proposta.get("action") != ETAPAS[nome][2]:
            raise Esperar(f"SAWE does not propose the {nome} now ({dito.get('status') or self.recusa(dito)}; {razoes(dito)}). Nothing was done.")
        return dito

    def tarefa_de(self, nome: str) -> None:
        if self.etapa(nome).get("tarefa"):
            return
        dita = e3b.perguntar(f"\nThe id of the task of Orca for the {nome}: ")
        if not re.fullmatch(r"task_[\w-]+", dita, re.ASCII):
            raise Esperar(f"Create the task of the {nome} in Orca and come back with its id.")
        self.anotar(nome, tarefa=dita)

    def permitir(self, nome: str) -> None:
        if not self.dado["conjuntos"][nome]:
            return
        quem = ETAPAS[nome][0]
        onde = ["--purpose", nome, "--agent", self.dado[f"{quem}_agent"], "--worktree", self.dado[f"{quem}_worktree"]]
        if self.resposta(self.casa.permissoes, ["check", *onde])[1].get("status") == "applied":
            return
        titulo(f"The permissions of the {quem} in the worktree")
        if not autoriza("write in the worktree the permissions of this purpose", f"worker permissions apply {shlex.join(onde)}"):
            raise Parar("Without the permissions the dispatch would be refused.")
        self.anotar(nome, aplicadas=True)  # before writing: if it stops in the middle, "clean" still takes them out
        codigo, dito = self.resposta(self.casa.permissoes, ["apply", *onde])
        if codigo or dito.get("status") != "applied":
            raise Parar(f"The permissions were not applied: {self.recusa(dito)}")

    def recusa_proposital(self) -> None:
        """Criterion 5: a confirmation of another proposal, with an authorization that allows nothing. It has to stop before any record."""
        if self.dado.get("recusada"):
            return
        titulo("A refusal on purpose, before any effect")
        certa = self.proposta("correction")["proposal_sha256"]
        antes = len(self.casa.operacoes())
        codigo, dito = self.passo("correction", "--confirm", ("0" if certa[0] != "0" else "1") + certa[1:], "--live")
        novas = len(self.casa.operacoes()) - antes
        certo = codigo == 2 and dito.get("status") == "refused" and "proposal_changed" in razoes(dito) and not novas
        self.conferir("0. confirmation of another proposal refused", certo, f"{razoes(dito)}; new operations in the journal: {novas}")
        if not certo:
            raise Parar("The refusal was not the expected one. Nothing else is tried: paste this output in the conversation.")
        self.guardar(recusada=True)

    def autorizar_etapa(self, nome: str, dito: dict[str, Any]) -> None:
        """Another one only if there is none for what is proposed now, or it is about to expire."""
        feito, proposta = self.etapa(nome), dito["proposal"]
        if feito.get("autorizacao") and feito["autorizado"] == proposta["parameters"] and self.vence(feito["autorizacao"]) > parecer.agora() + 60:
            return
        titulo(f"Authorize the {nome}")
        saida = self.nova_saida(nome)
        self.casa.exata(proposta, saida)
        self.anotar(nome, autorizacao=str(saida), autorizado=proposta["parameters"])

    def ensaiar(self, nome: str, dito: dict[str, Any]) -> None:
        """The same request to the host that dispatches, without executing: every guard answers before anybody says yes."""
        p = dito["proposal"]["parameters"]
        pedido = [self.dado["alvo"], "--purpose", nome, "--task", p["task_id"], "--worktree", p["worktree"], "--agent", p["agent"], "--model", p["model"],
                  *(x for f in p.get("findings") or () for x in ("--finding", f)), "--head", p["head"], "--base", p["base"],
                  *(["--supersedes", p["supersedes"]] if p.get("supersedes") else [])]
        codigo, resposta = self.resposta(self.casa.despacho, pedido, Path(self.etapa(nome)["autorizacao"]))
        if codigo or resposta.get("allowed") is not True:
            raise Parar(f"SAWE would not start it now, and nothing was done: {self.recusa(resposta)}")

    def iniciar(self, nome: str, numero: int) -> None:
        if self.etapa(nome).get("dispatch"):
            operacao = self.etapa(nome)["operacao"]
            estado = next((o["state"] for o in self.casa.operacoes() if o["operation_id"] == operacao), None)
            if estado in ENCERRADAS and not self.dado.get("publicando"):  # also when a person closed it meanwhile
                self.outra_tentativa(nome, operacao, estado)
            return
        self.tarefa_de(nome)
        if self.etapa(nome).get("antes") is None:
            self.permitir(nome)
            if nome == "correction":
                self.recusa_proposital()
            self.autorizar_etapa(nome, self.proposta(nome))
            dito = self.proposta(nome)
            if dito["proposal"]["parameters"] != self.etapa(nome)["autorizado"]:
                raise Esperar("The PR changed while you were authorizing. Nothing was done.")
            self.ensaiar(nome, dito)
            titulo(f"The guided {nome}")
            print("\n".join(f"  {k}: {', '.join(v) if isinstance(v, list) else v}" for k, v in dito["proposal"]["parameters"].items() if v))
            if not autoriza(f"start ONE {ETAPAS[nome][0]} in Orca, with your model and your account", f"step --confirm {dito['proposal_sha256']} --live"):
                raise Parar("No worker was started.")
            self.anotar(nome, antes=[o["operation_id"] for o in self.casa.operacoes()])  # from here on, what is in the journal decides
            codigo, resposta = self.passo(nome, "--confirm", dito["proposal_sha256"], "--live")
            if codigo:
                print(f"\nThe step was not accepted ({razoes(resposta)}). {resposta.get('message') or ''}")
        self.guardar(antes=self.etapa(nome)["antes"])
        feita = self.nova_operacao()
        if feita is None:
            self.anotar(nome, antes=None)
            raise Esperar("Nothing was reserved or started. If the plan changed, the next run shows another proposal.")
        operacao = feita["operation_id"]
        if feita["state"] in ENCERRADAS:
            return self.outra_tentativa(nome, operacao, feita["state"])
        if not feita["dispatch_id"]:
            self.relatar(f"{numero}. {nome} dispatched", "DIFFERENT", f"the operation is {feita['state']}, without a receipt")
            raise Esperar(f"The {nome} may have started, and it is not started again. See: sawe operation show {operacao}\n"
                          "Recover its receipt, or prove that it did not start (python -m sawe_orca.grants settle), and come back.")
        fundada = "guided_basis" in self.casa.eventos(operacao)
        self.conferir(f"{numero}. {nome} dispatched", fundada, "by a confirmed proposal, with its basis recorded" if fundada else "without its basis in the journal")
        self.anotar(nome, operacao=operacao, dispatch=feita["dispatch_id"], conjunto=self.dado["conjuntos"][nome])

    def outra_tentativa(self, nome: str, operacao: str, estado: str) -> None:
        self.anotar(nome, substitui=operacao, antes=None, dispatch=None, autorizacao=None)
        raise Esperar(f"The {nome} ended {estado}. Find out why. If you go on, another attempt supersedes it, with another authorization.")

    def corrigida(self) -> None:
        if self.dado.get("corrigida"):
            return
        titulo("Is the correction done?")
        feito = self.etapa("correction")
        self.guardar(operacao=feito["operacao"])
        dito = self.acompanhar()
        visto = dito.get("observation") or {}
        if (visto.get("worker") or {}).get("status") != "ended":
            raise Esperar("For Orca, the developer has not ended yet. Come back when it does.")
        estado, objetivo = dito.get("state"), (visto.get("objective") or {}).get("status")
        certo = (estado, objetivo) == ("committed", "proven")
        self.relatar("1. correction ended with its objective proven", "OK" if certo else "DIFFERENT" if estado in ENCERRADAS or objetivo == "unmet" else "NO PROOF",
                     f"the operation is {estado}; its objective is {objetivo}")
        if estado in ENCERRADAS:
            self.outra_tentativa("correction", feito["operacao"], estado)
        if not certo:
            raise Esperar(f"The correction is not proven, and the reassessment does not begin. See: sawe operation show {feito['operacao']}")
        self.guardar(corrigida=True)

    def reavaliada(self) -> None:
        """The architect ended and left its text. Looking does not track: it is published first, which is the shortest way."""
        if self.dado.get("publicada") or self.dado.get("publicando"):
            return
        titulo("Is the reassessment ready?")
        feito = self.etapa("reassessment")
        _, dito = self.passo("reassessment")
        operacao = next((o for o in dito.get("operations") or () if o.get("operation_id") == feito["operacao"]), {})
        if operacao.get("worker") in ("failed", "cancelled"):
            self.guardar(operacao=feito["operacao"])
            estado = self.acompanhar().get("state")
            if estado in ENCERRADAS:
                self.outra_tentativa("reassessment", feito["operacao"], estado)
            raise Esperar(f"The architect ended without success, and the operation is {estado}. See: sawe operation show {feito['operacao']}")
        if operacao.get("awaits") != "publication" or operacao.get("worker") != "succeeded":
            raise Esperar(f"There is nothing to publish yet (worker: {operacao.get('worker') or 'not read'}). Come back when the architect ends.")
        if not Path(self.dado["texto"]).is_file():
            raise Esperar("The file of the reassessment is not in the worktree.")
        self.guardar(operacao=feito["operacao"])

    def recalculado(self) -> None:
        if self.dado.get("recalculada"):
            return
        titulo("The plan, calculated again")
        _, dito = self.passo("reassessment")
        certo = dito.get("status") == "goal_satisfied"
        aberto = (dito.get("comparison") or {}).get("result") == "diverge"
        self.conferir("4. plan calculated again", certo, f"{dito.get('status')}" + ("; the reassessment still has blocking findings" if aberto else ""))
        self.guardar(recalculada=certo)

    def decidida(self) -> None:
        if self.dado.get("decidida"):
            return
        dita = e3b.perguntar("\nYour decision on the PR, which is free. Type merged or not-merged, or press Enter if there is none yet: ").lower()
        certa = dita in ("merged", "not-merged")
        self.relatar("5. human decision on the merge", "STATED" if certa else "NO PROOF", dita if certa else "not taken yet")
        self.guardar(decidida=certa)

    def limpar(self) -> None:
        for nome, (quem, *_resto) in ETAPAS.items():
            if not self.etapa(nome).get("aplicadas"):
                continue
            titulo(f"Cleaning, the {quem}")
            print("If it is still working, it can no longer work without the permissions.")
            onde = ["--agent", self.dado[f"{quem}_agent"], "--worktree", self.dado[f"{quem}_worktree"]]
            if not autoriza("take out of the worktree the permissions that this pilot wrote", f"worker permissions remove {shlex.join(onde)}"):
                print('They are still there. To take them out later, run "clean".')
                continue
            codigo, dito = self.resposta(self.casa.permissoes, ["remove", *onde])
            if codigo:
                print(f"They were NOT taken out: {self.recusa(dito)}")
            else:
                self.anotar(nome, aplicadas=False)

    def seguir(self) -> None:
        if not self.dado.get("preparado"):
            raise Parar('The preparation did not end. Run "prepare" again.')
        self.identificar()
        self.iniciar("correction", 1)
        self.corrigida()
        self.iniciar("reassessment", 2)
        for passo in (self.reavaliada, self.outra, self.sair, self.provar, self.recalculado, self.decidida, self.limpar):
            passo()
        self.relatorio()

    def terminou(self) -> bool:
        return all(self.dado.get(x) for x in ("corrigida", "publicada", "provada", "recalculada", "decidida"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("action", choices=("prepare", "continue", "clean", "report"))
    parser.add_argument("--folder", dest="pasta", metavar="FOLDER", type=Path, required=True, help="where the progress and the authorizations are kept, outside any repository")
    ajudas = {"repo": "OWNER/REPO of the profile", "profile": "the profile of SAWE, with the planning dev.review-cycle@2", "alvo": "the blocked PR: OWNER/REPO#NUMBER",
              **{f"{q}_{o}": f"the {o} of the {q}" for q in ("developer", "architect") for o in ("agent", "model", "worktree")},
              "texto": "the file where the architect writes the reassessment", "sha": "the SHA-256 of the qualified wheel, as build_wheel.sh said it"}
    for nome in PEDIDAS:
        flag = parecer.FLAGS.get(nome, nome)
        parser.add_argument(f"--{flag}", dest=nome, metavar=flag.upper(), help=ajudas[nome])
    dado = parser.parse_args(argv)
    pasta = dado.pasta.expanduser().resolve()
    piloto: Any = None
    try:
        if dado.action == "prepare":
            parecer.comecar(dado, pasta, PEDIDAS, Guiado).preparo()
        else:
            piloto = Guiado.lido(pasta)
            if "developer_agent" not in piloto.dado:
                raise Parar("This folder is of another pilot.")
            {"continue": piloto.seguir, "clean": piloto.limpar, "report": piloto.relatorio}[dado.action]()
    except Esperar as motivo:
        print(f'\nThat is all for now. {motivo}\nTo go on: run "continue" again.')
        return 0
    except Parar as motivo:
        print(f"\nStopped: {motivo}")
        if piloto and any(piloto.etapa(nome).get("aplicadas") for nome in ETAPAS):
            print('Permissions of this pilot are still in a worktree. If you will not go on, run "clean".')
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
