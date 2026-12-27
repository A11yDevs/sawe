#!/usr/bin/env python3
"""Piloto da SEP-0004, parte do parecer: a M-4 (E4) e o que falta provar da 1.2.0 (#114 a #119), com um parecer de verdade.

A parte do papel que coordena é o piloto-e3b.py, ao lado. Este arquivo o usa: deixe os dois na mesma pasta.
Rode com o Python da instalação do SAWE, na worktree do revisor, em um terminal do Run do Orca que tem a tarefa:

    python piloto-parecer.py preparo --pasta ~/piloto-sawe --repo DONO/REPO --profile PERFIL --alvo DONO/REPO#PR \\
        --purpose technical_review --agent AGENTE --model MODELO --worktree id:... --texto parecer.md
    python piloto-parecer.py seguir --pasta ~/piloto-sawe
    python piloto-parecer.py fora --pasta ~/piloto-sawe       (quando o "seguir" pedir, em um terminal fora do Orca)
    python piloto-parecer.py limpar --pasta ~/piloto-sawe     (se o piloto parar de vez antes do fim)
    python piloto-parecer.py relatorio --pasta ~/piloto-sawe

preparo    confere a máquina e guarda as opções em --pasta; mostra o texto que a tarefa do Orca precisa ter
seguir     faz o próximo passo. Quando é preciso esperar, ele diz o que e sai: rode-o de novo depois
fora       pede um despacho, sem executar, de onde não há Run: o SAWE tem de recusar
limpar     tira da worktree as permissões que o piloto gravou. No fim, o "seguir" já oferece isso
relatorio  mostra o que já se sabe

Antes de cada efeito o roteiro mostra qual é e espera a palavra "sim". Qualquer outra resposta para ali, e nada é feito.
Efeitos possíveis: gravar e tirar as permissões do agente na worktree, iniciar UM revisor, publicar UM parecer como comentário
na PR e, só se o Orca recusar o despacho, encerrar essa operação. Cada autorização é um AUTORIZO digitado por você, na tela do SAWE.
O piloto espera a primeira autorização vencer (1 h) para publicar com outra. Nenhuma falha é provocada: o que não acontecer fica
"SEM PROVA". O relatório não tem caminho, repositório, perfil, modelo nem texto do parecer.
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
sys.modules["piloto_e3b"] = e3b  # o dataclass dele procura o próprio módulo
_ao_lado.loader.exec_module(e3b)
Parar, autoriza, titulo = e3b.Parar, e3b.autoriza, e3b.titulo

PEDIDAS = ("repo", "profile", "alvo", "purpose", "agent", "model", "worktree", "texto")
SEM_MODELO = "modelo-que-nao-existe"


class Esperar(Exception):
    """O piloto continua depois, com o mesmo comando."""


# --- O que toca a máquina: os testes trocam esta classe --------------------------------------------------------------------

class Casa:
    """Os hosts do SAWE, com a configuração, o journal e a credencial de uso diário."""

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
        """Mostra a tela do SAWE e lê o AUTORIZO do próprio terminal: o roteiro não o vê nem o escreve."""
        from sawe_orca import grants
        estado = [] if args[0] == "review" else ["--state-dir", str(self.estado)]
        return grants.main([*args, "--profile", self.dado["profile"], "--config-dir", str(self.config), *estado])

    def sawe(self, args: list[str]) -> int:
        from sawe.cli import main
        return main(["--config-dir", str(self.config), "--state-dir", str(self.estado), *args], runtimes=[self.runtime()])

    def operacoes(self) -> list[dict[str, Any]]:
        """O que o journal tem, em uma cópia só de leitura."""
        from sawe.journal import JournalReading
        with closing(JournalReading(self.estado / "journal.db")) as journal:
            if not journal.available:
                raise Parar("O journal do SAWE não pôde ser lido.")
            return [dict(linha) for linha in journal.every()]


def agora() -> float:
    return time.time()


# --- O roteiro -----------------------------------------------------------------------------------------------------------------

def codigos(dito: dict[str, Any]) -> list[str]:
    """Só os motivos que são códigos do SAWE: um texto livre pode ter dado da máquina."""
    return [m for m in dito.get("reasons") or () if isinstance(m, str) and re.fullmatch(r"[A-Z_]+", m)]


class Piloto:
    def __init__(self, pasta: Path, dado: dict[str, Any]):
        self.pasta, self.dado, self.casa = pasta, dado, Casa(dado)

    # O progresso --------------------------------------------------------------------------------------------------------------

    @classmethod
    def lido(cls, pasta: Path) -> Piloto:
        try:
            dado = json.loads((pasta / "piloto.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise Parar('Não há piloto nesta pasta. Comece com "preparo".') from None
        return cls(pasta, dado)

    def reler(self) -> None:
        self.dado.update(self.lido(self.pasta).dado)

    def guardar(self, **mais: Any) -> None:
        self.dado.update(mais)
        novo = self.pasta / "piloto.json.novo"
        novo.write_text(json.dumps(self.dado, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(novo, self.pasta / "piloto.json")

    def relatar(self, chave: str, sinal: str, texto: str) -> None:
        """Uma linha por chave: repetir um passo não repete a linha."""
        self.guardar(relato={**self.dado.get("relato", {}), chave: f"{sinal:<9} {chave}: {texto}"})
        print(f"  {self.dado['relato'][chave]}")

    def conferir(self, chave: str, certo: bool, texto: str) -> None:
        self.relatar(chave, "OK" if certo else "DIFERENTE", texto)

    @staticmethod
    def resposta(chamada: Callable[..., int], *args: Any) -> tuple[int, dict[str, Any]]:
        dito = io.StringIO()
        with contextlib.redirect_stdout(dito):
            codigo = chamada(*args)
        achado = e3b.em_json(dito.getvalue())
        return codigo, achado if isinstance(achado, dict) else {}

    @staticmethod
    def recusa(dito: dict[str, Any]) -> str:
        """Para a tela, não para o relatório."""
        notas = [n.get("text") for n in dito.get("notes") or () if isinstance(n, dict)]  # num erro, "note" é o que o SAWE aconselha
        return "; ".join(str(x) for x in (dito.get("message"), *(dito.get("reasons") or ()), *notas, dito.get("note")) if x) or "sem resposta que se leia"

    # Preparo --------------------------------------------------------------------------------------------------------------------

    def preparo(self) -> None:
        titulo("Preparo (só leitura, fora a pasta do piloto)")
        _, dito = self.resposta(self.casa.sawe, ["doctor"])  # termina com erro também por outro perfil: valem as conferências daqui
        if "checks" not in dito:
            raise Parar(f"sawe doctor não respondeu: {self.recusa(dito)}")
        testes = {c.get("check"): c for c in dito["checks"]}
        for nome in ("opa", "journal", "orca", "gh-auth"):
            if not testes.get(nome, {}).get("ok"):
                raise Parar(f"sawe doctor diz que {nome} não está pronto: {testes.get(nome, {}).get('detail') or 'sem detalhe'}")
        tls = testes.get("github-tls")
        self.conferir("#115 conexão com o GitHub conferida pelo doctor", bool(tls and tls["ok"]), "github-tls " + ("responde" if tls and tls["ok"] else "falhou"))
        if not (tls and tls["ok"]):
            raise Parar(f"Sem essa conexão o parecer não sai: {(tls or {}).get('detail')}")
        codigo, dito = self.resposta(self.casa.permissoes, ["show", "--purpose", self.dado["purpose"], "--agent", self.dado["agent"]])
        if codigo:
            raise Parar(f"As permissões não puderam ser lidas: {self.recusa(dito)}")
        texto = dito.get("task_text")
        self.guardar(conjunto=dito.get("status") == "shown")
        if texto:
            self.relatar("#118 texto da tarefa", "OK", "o SAWE o dá")
            print("\nPonha este texto na tarefa do Orca, com o link da PR e o que o seu perfil exige do revisor:\n")
            print("\n".join(f"  | {linha}" for linha in texto.splitlines()))
        else:
            self.relatar("#118 texto da tarefa", "SEM PROVA", "o perfil não dá permissões a esta finalidade com este agente")
        self.guardar(preparado=True)
        print('\nO parecer tem de ficar no arquivo de --texto, na worktree, e o revisor não pode publicá-lo.\n'
              'Crie a tarefa no terminal do Run (orca orchestration task-create --help) e rode "seguir" nesse terminal.')

    # Os passos -----------------------------------------------------------------------------------------------------------------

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
        dita = e3b.perguntar("\nO id da tarefa do Orca: ")
        if not re.fullmatch(r"[A-Za-z0-9][\w-]*", dita, re.ASCII):
            raise Esperar("Crie a tarefa no Orca e volte com o id dela.")
        self.guardar(tarefa=dita)

    def autorizar(self) -> None:
        if self.dado.get("autorizacao") and (self.dado.get("dispatch") or self.vence(self.dado["autorizacao"]) > agora() + 60):
            return
        titulo("Autorizar o parecer, por 1 hora")
        saida = self.nova_saida("parecer")
        codigo, dito = self.resposta(self.casa.autorizar, ["review", self.dado["alvo"], "--purpose", self.dado["purpose"], "--agent", self.dado["agent"],
                                                           "--model", self.dado["model"], "--hours", "1", "--output", str(saida)])
        if codigo:
            raise Parar(f"Nada foi autorizado: {self.recusa(dito)}")
        self.guardar(autorizacao=str(saida), head=dito["head"], base=dito["base"])

    def recusado(self, chave: str, motivo: str, **troca: str) -> None:
        """Pede um despacho sem executar. Certo é a recusa por este motivo, sem nada no journal."""
        antes = len(self.casa.operacoes())
        _, dito = self.resposta(self.casa.despacho, self.argumentos(**troca), Path(self.dado["autorizacao"]))
        novas, vistos = len(self.casa.operacoes()) - antes, codigos(dito)
        if motivo not in vistos and any("not verified" in str(n) for n in dito.get("notes") or ()):
            print(f"  {self.recusa(dito)}")
            return self.relatar(chave, "SEM PROVA", "o SAWE não conseguiu conferir")
        self.conferir(chave, motivo in vistos and not novas and dito.get("status") == "denied",
                      f"{', '.join(vistos) or dito.get('status') or 'sem resposta'}; operações novas no journal: {novas}")

    def recusas(self) -> None:
        if self.dado.get("dispatch") or self.dado.get("recusas"):
            return
        titulo("#116: o que não pode funcionar é recusado antes (sem executar)")
        from sawe_orca.permissions import OPENCODE
        if self.dado["agent"] == OPENCODE:
            self.recusado("#116 modelo não listado", "MODEL_NOT_LISTED", model=SEM_MODELO)
        else:
            self.relatar("#116 modelo não listado", "SEM PROVA", "só o OpenCode tem lista completa de modelos")
        print(f"\nAgora, em um terminal FORA do Orca, na mesma worktree, rode:\n\n  {shlex.join([sys.executable, os.path.abspath(__file__), 'fora', '--pasta', str(self.pasta)])}")
        e3b.perguntar("\nQuando ele terminar, tecle Enter aqui: ")
        self.reler()
        if "#116 terminal fora do Run" not in self.dado["relato"]:
            self.relatar("#116 terminal fora do Run", "SEM PROVA", "não foi pedido")
        self.guardar(recusas=True)

    def fora(self) -> None:
        if not self.dado.get("autorizacao") or self.dado.get("dispatch"):
            raise Parar('Este passo vale só quando o "seguir" o pede.')
        if os.environ.get("ORCA_TERMINAL_HANDLE"):
            raise Parar("Este terminal é do Orca. Abra um terminal comum do sistema.")
        self.recusado("#116 terminal fora do Run", "TERMINAL_NOT_OF_RUN")
        print("\nPronto. Volte ao terminal do Orca.")

    def regras(self) -> None:
        """As permissões da finalidade, se o perfil as dá: sem elas aplicadas o despacho é recusado."""
        if not self.dado.get("conjunto") or self.dado.get("dispatch"):
            return
        onde = ["--purpose", self.dado["purpose"], "--agent", self.dado["agent"], "--worktree", self.dado["worktree"]]
        if self.resposta(self.casa.permissoes, ["check", *onde])[1].get("status") == "applied":  # também depois de uma interrupção: só vale o que está lá
            return
        titulo("As permissões do revisor na worktree")
        if not autoriza("gravar na worktree as permissões que o preparo leu", f"worker permissions apply {shlex.join(onde)}"):
            raise Parar("Sem as permissões o despacho seria recusado.")
        self.guardar(aplicadas=True)  # antes de gravar: se parar no meio, "limpar" ainda as tira
        codigo, dito = self.resposta(self.casa.permissoes, ["apply", *onde])
        if codigo or dito.get("status") != "applied":
            self.guardar(aplicadas=False)
            raise Parar(f"As permissões não foram aplicadas: {self.recusa(dito)}")

    def nova_operacao(self) -> dict[str, Any] | None:
        """A que este piloto criou. Também depois de uma interrupção, para nunca despachar duas vezes."""
        novas = [o for o in self.casa.operacoes() if o["operation_id"] not in self.dado["antes"] and o["target"].casefold() == self.dado["alvo"].casefold()
                 and str(o["capability"]).startswith("dispatch_") and o["profile"] == self.dado["profile"]]
        if len(novas) > 1:
            raise Parar("Há mais de uma operação nova desta PR no journal. Outra pessoa ou agente despachou? Confira com sawe status.")
        return novas[0] if novas else None

    def despachar(self) -> None:
        if self.dado.get("dispatch"):
            return
        titulo("Um revisor")
        autorizacao = Path(self.dado["autorizacao"])
        if self.dado.get("antes") is None:
            codigo, dito = self.resposta(self.casa.despacho, self.argumentos(), autorizacao)
            if codigo or dito.get("allowed") is not True:
                if "MODEL_NOT_LISTED" in codigos(dito) or "TERMINAL_NOT_OF_RUN" in codigos(dito):
                    print("Confira se este é o terminal do Run da tarefa, e o modelo.")
                raise Parar(f"O SAWE não despacharia agora, e nada foi feito: {self.recusa(dito)}")
            if not autoriza("iniciar UM revisor no Orca, com o seu modelo e a sua conta", f"worker dispatch {shlex.join(self.argumentos())} --live"):
                raise Parar("Nenhum revisor foi iniciado.")
            self.guardar(antes=[o["operation_id"] for o in self.casa.operacoes()])
            codigo, dito = self.resposta(self.casa.despacho, [*self.argumentos(), "--live"], autorizacao)
            if codigo:
                print(f"\nO despacho não foi aceito: {self.recusa(dito)}")
        feita = self.nova_operacao()
        if feita is None:
            self.guardar(antes=None)
            raise Parar("Nada foi reservado nem iniciado. Corrija o que foi dito acima e rode de novo.")
        if feita["state"] == "uncertain" and not feita["dispatch_id"]:
            self.encerrar(feita["operation_id"])
        elif feita["state"] == "not_committed":
            self.relatar("#114 despacho que não começou", "OK", "o próprio SAWE o fechou como not_committed")
            self.substituir(feita["operation_id"])
        elif not feita["dispatch_id"]:
            raise Parar(f"A operação está {feita['state']} e sem recibo. O roteiro não decide isso: veja sawe operation show {feita['operation_id']}")
        self.guardar(operacao=feita["operation_id"], dispatch=feita["dispatch_id"])
        if self.dado.get("substitui"):
            self.relatar("#114 o alvo aceita outro despacho", "OK", "a operação encerrada foi substituída")
        elif "#114 despacho recusado pelo Orca" not in self.dado["relato"]:
            self.relatar("#114 despacho recusado pelo Orca", "SEM PROVA", "o Orca não recusou nenhum, e o piloto não provoca falhas")
        print("  O revisor começou.")

    def substituir(self, operacao: str) -> None:
        self.guardar(substitui=operacao, antes=None)
        raise Esperar("Aquela operação está encerrada. Corrija a causa que o Orca disse, se houver, e siga: o próximo despacho a substitui.")

    def encerrar(self, operacao: str) -> None:
        """#114: um despacho que o Orca recusou de verdade, encerrado por uma autorização digitada."""
        titulo("#114: o Orca recusou o despacho, e a operação ficou incerta")
        codigo, dito = self.resposta(self.casa.autorizar, ["settle", operacao, "--output", str(self.nova_saida("encerrar"))])
        if codigo:
            raise Esperar(f"Ainda não dá para encerrar: {self.recusa(dito)}")
        if not autoriza("encerrar no journal a operação que não começou; nada sai da sua máquina", dito["command"]):
            raise Parar("A operação continua incerta.")
        palavras = shlex.split(dito["command"])
        codigo, dito = self.resposta(self.casa.sawe, palavras[palavras.index("--authorization"):])
        feito = codigo == 0 and dito.get("kind") in ("not_started", "abandoned")
        self.conferir("#114 despacho recusado pelo Orca", feito, f"encerrado por grants settle: {dito.get('kind') if feito else 'não'}")
        if not feito:
            raise Parar(f"A operação não foi encerrada: {self.recusa(dito)}")
        self.substituir(operacao)

    def acompanhar(self) -> dict[str, Any]:
        codigo, dito = self.resposta(self.casa.sawe, ["operation", "track", self.dado["operacao"], "--profile", self.dado["profile"]])
        if codigo:
            raise Esperar(f"O SAWE não acompanhou a operação: {self.recusa(dito)}")
        return dito

    def trabalho(self) -> None:
        """#117: olhar antes de publicar não fecha o parecer."""
        if self.dado.get("acompanhada"):
            return
        titulo("#117: acompanhar antes de publicar")
        dito = self.acompanhar()
        visto = dito.get("observation") or {}
        if (visto.get("worker") or {}).get("status") != "ended":
            raise Esperar("O revisor ainda não terminou para o Orca. Volte quando ele terminar. Se o parecer está pronto e ele não sai, "
                          f"libere-o você mesmo: orca orchestration worker-release --dispatch {self.dado['dispatch']}")
        self.conferir("#117 acompanhar antes de publicar não fecha o parecer", dito.get("state") == "worker_completed", f"estado {dito.get('state')}")
        if self.dado.get("conjunto"):
            em_vigor = visto.get("permissions_in_force")
            self.relatar("#119 permissões em vigor", {True: "OK", False: "DIFERENTE"}.get(em_vigor, "SEM PROVA"),
                         {True: "valeram em toda a sessão", False: "outro agente atuou"}.get(em_vigor, "a sessão não o diz"))
            codigo, log = self.resposta(self.casa.permissoes, ["log", "--operation", self.dado["operacao"]])
            contas = Counter(p["answer"] for p in log.get("requests") or () if re.fullmatch(r"[a-z_]+", str(p.get("answer"))))
            self.relatar("#119 log de permissões", "OK" if codigo == 0 and not log.get("unread") else "SEM PROVA",
                         ", ".join(f"{k} {v}" for k, v in sorted(contas.items())) or "nenhum pedido registrado")
        self.guardar(acompanhada=True)

    def publicar(self, autorizacao: str, *mais: str) -> tuple[int, dict[str, Any]]:
        return self.resposta(self.casa.publicacao, [self.dado["alvo"], "--operation", self.dado["operacao"], "--body-file", self.dado["texto"], *mais],
                             Path(autorizacao))

    def vencida(self) -> None:
        """M-4: a autorização tem de vencer de fato."""
        if self.dado.get("venceu"):
            return
        titulo("M-4: a primeira autorização venceu?")
        if not Path(self.dado["texto"]).is_file():
            raise Esperar("O arquivo do parecer não está na worktree.")
        if (falta := self.vence(self.dado["autorizacao"]) - agora()) > -5:
            hora = datetime.fromtimestamp(self.vence(self.dado["autorizacao"]) + 60)
            raise Esperar(f"Ela ainda vale {max(1, round(falta / 60))} min. Volte depois das {hora:%H:%M}. Enquanto isso, dá para rodar o piloto-e3b.py.")
        codigo, dito = self.publicar(self.dado["autorizacao"])
        vistos = codigos(dito)
        self.conferir("M-4 com a autorização vencida o parecer não sai", dito.get("status") == "denied" and "UNAUTHORIZED_PUBLICATION" in vistos,
                      ", ".join(vistos) or str(dito.get("status")))
        self.guardar(venceu=True)

    def outra(self) -> None:
        if self.dado.get("publicada") or (self.dado.get("outra") and self.vence(self.dado["outra"]) > agora() + 60):
            return
        titulo("M-4: autorizar de novo, só este texto")
        saida = self.nova_saida("publicar")
        codigo, dito = self.resposta(self.casa.autorizar, ["publish", self.dado["operacao"], "--body-file", self.dado["texto"], "--output", str(saida)])
        if codigo:
            raise Parar(f"Nada foi autorizado: {self.recusa(dito)}")
        self.guardar(outra=str(saida))

    def sair(self) -> None:
        if self.dado.get("publicada"):
            return
        titulo("Publicar o parecer")
        if not self.dado.get("publicando"):
            codigo, dito = self.publicar(self.dado["outra"])
            if codigo or dito.get("allowed") is not True:
                raise Parar(f"O SAWE não publicaria agora, e nada foi enviado: {self.recusa(dito)}")
            if not autoriza("publicar o texto que você autorizou, como comentário de revisão na PR", f"review publish {self.dado['alvo']} --live"):
                raise Parar("Nada foi publicado.")
            self.guardar(publicando=True)  # daqui em diante só se confere: a chamada nunca é repetida pelo roteiro
            codigo, dito = self.publicar(self.dado["outra"], "--live")
            respondida = codigo == 0 and (dito.get("receipt") or {}).get("outcome") == "answered"
            if not respondida:
                print(f"\nA publicação não respondeu como esperado: {self.recusa(dito)}")
        dito = self.acompanhar()
        entrega = ((dito.get("observation") or {}).get("delivery") or {}).get("status")
        fim = f"entrega {entrega}; a operação está {dito.get('state')}"  # ela só fica committed se o perfil aceita também como o revisor trabalhou
        self.conferir("M-4 o parecer sai sem autorização escrita à mão", entrega == "confirmed", fim)
        self.conferir("#117 o parecer ainda sai depois de acompanhado", entrega == "confirmed", fim)
        if entrega != "confirmed":
            raise Esperar("Veja na PR se o parecer está lá. O roteiro não tenta publicar outra vez; rodar de novo só confere.")
        self.guardar(publicada=True)

    def limpar(self) -> None:
        if not self.dado.get("aplicadas"):
            return print("\nNão há permissões deste piloto na worktree.")
        titulo("Limpeza")
        if self.dado.get("dispatch") and not self.dado.get("acompanhada"):
            print("O revisor pode ainda estar trabalhando. Sem as permissões, ele para de poder trabalhar.")
        onde = ["--agent", self.dado["agent"], "--worktree", self.dado["worktree"]]
        if not autoriza("tirar da worktree as permissões que este piloto gravou", f"worker permissions remove {shlex.join(onde)}"):
            return print('Elas continuam lá. Para tirá-las depois, rode "limpar".')
        codigo, dito = self.resposta(self.casa.permissoes, ["remove", *onde])
        if codigo:
            print(f"NÃO foram tiradas: {self.recusa(dito)}")
        else:
            self.guardar(aplicadas=False)
            print("As permissões foram tiradas.")

    def seguir(self) -> None:
        if not self.dado.get("preparado"):
            raise Parar('O preparo não terminou. Rode "preparo" de novo.')
        for passo in (self.tarefa, self.autorizar, self.regras, self.recusas, self.despachar, self.trabalho, self.vencida, self.outra, self.sair, self.limpar):
            passo()
        self.relatorio()

    def relatorio(self) -> None:
        print("\n---------------- relatório, para colar na #125 ----------------")
        print("\n".join(self.dado.get("relato", {}).values()) or "Nada ainda.")
        if not self.dado.get("publicada"):
            print("O piloto ainda não terminou.")
        print("---------------------------------------------------------------")


def comecar(dado: argparse.Namespace, pasta: Path) -> Piloto:
    faltam = [f"--{n}" for n in PEDIDAS if not getattr(dado, n)]
    if faltam:
        raise Parar(f"Faltam opções: {', '.join(faltam)}")
    for nome, forma in (("repo", r"[\w.-]+/[\w.-]+"), ("alvo", r"[\w.-]+/[\w.-]+#\d+"), ("profile", r"\w[\w.-]*"), ("purpose", r"\w+")):
        if not re.fullmatch(forma, getattr(dado, nome), re.ASCII):
            raise Parar(f"--{nome} não tem a forma esperada")
    if any((p / ".git").exists() for p in (pasta, *pasta.parents)):
        raise Parar("--pasta não pode ficar dentro de um repositório: o revisor leria as autorizações.")
    if (pasta / "piloto.json").exists() and Piloto.lido(pasta).dado.get("autorizacao"):
        raise Parar('Já há um piloto em andamento nesta pasta. Use "seguir", ou outra pasta.')
    pasta.mkdir(mode=0o700, parents=True, exist_ok=True)
    pasta.chmod(0o700)
    dados = {n: getattr(dado, n) for n in PEDIDAS}
    return Piloto(pasta, {**dados, "texto": str(Path(dado.texto).expanduser().absolute())})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("acao", choices=("preparo", "seguir", "fora", "limpar", "relatorio"))
    parser.add_argument("--pasta", type=Path, required=True, help="onde ficam o progresso e as autorizações, fora de qualquer repositório")
    for nome, ajuda in (("repo", "DONO/REPO do perfil"), ("profile", "o perfil do SAWE"), ("alvo", "uma PR aberta: DONO/REPO#NUMERO"),
                        ("purpose", "a finalidade do parecer, como no perfil"), ("agent", "o agente, como o Orca o chama"), ("model", "o modelo, com o nome exato"),
                        ("worktree", "o seletor do Orca da worktree do revisor: id:... ou identity:..."), ("texto", "o arquivo em que o revisor grava o parecer")):
        parser.add_argument(f"--{nome}", help=ajuda)
    dado = parser.parse_args(argv)
    pasta = dado.pasta.expanduser().resolve()
    piloto: Piloto | None = None  # criá-lo já importa o SAWE, que pode faltar
    try:
        if dado.acao == "preparo":
            comecar(dado, pasta).preparo()
        else:
            piloto = Piloto.lido(pasta)
            {"seguir": piloto.seguir, "fora": piloto.fora, "limpar": piloto.limpar, "relatorio": piloto.relatorio}[dado.acao]()
    except Esperar as motivo:
        print(f'\nPor enquanto é isto. {motivo}\nPara continuar: rode "seguir" de novo.')
        return 0
    except Parar as motivo:
        print(f"\nParei: {motivo}")
        if dado.acao == "seguir" and piloto and piloto.dado.get("aplicadas"):
            print('As permissões do revisor continuam na worktree. Se não for continuar, rode "limpar".')
        return 1
    except ImportError:
        print("\nParei: este Python não tem o SAWE com o E4. Rode com o Python da instalação dele.")
        return 1
    except KeyboardInterrupt:
        print('\nInterrompido. O progresso está guardado: rode "seguir" para continuar, ou "limpar" para desistir.')
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
