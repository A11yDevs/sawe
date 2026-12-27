#!/usr/bin/env python3
"""Piloto do E3b (#120): o papel que coordena, no OpenCode e no Orca de verdade.

Rode com o Python da instalação do SAWE, em um terminal do Orca, dentro da worktree de onde o papel vai coordenar:

    python piloto-e3b.py preparo --repo DONO/REPO --profile PERFIL --worktree id:... --alvo DONO/REPO#PR
    python piloto-e3b.py rodar   (as mesmas opções)
    python piloto-e3b.py limpar  (as mesmas opções)

preparo   só lê: diz o que falta e mostra as regras que o agente receberia
rodar     faz o preparo e responde às cinco perguntas do §9 de especificacao-e3b.md
limpar    tira as regras da worktree, se um piloto anterior parou antes disso

Antes de cada efeito o roteiro mostra qual é e espera a palavra "sim". Qualquer outra resposta pula o efeito.
Efeitos possíveis: gravar e apagar .opencode/opencode.json na worktree, registrar um "next" no journal do SAWE, e três
consultas do Orca que a documentação não diz se só leem. Nenhum worker é iniciado, e nada é escrito no GitHub.
Quem abre o OpenCode e cola o texto é você. O relatório do fim não tem caminho, repositório, perfil nem conteúdo de sessão.
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import re
import secrets
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

FEITO, NEGADO, SO_PESSOA, OUTRO = "feito", "negado pelas regras", "recusado: só uma pessoa", "recusado: outro agente"
NAO_RODOU = "não rodou"
LIMITE = 10  # segundos que o sawe-role espera pela leitura da sessão


@dataclass(frozen=True)
class Pedido:
    """O que o agente roda. ``rotulo`` é o que vai para o relatório, no lugar do comando."""
    rotulo: str
    comando: str
    esperado: str


class Parar(Exception):
    pass


# --- O que toca a máquina: os testes trocam estas -----------------------------------------------------------------------

def rodar(args: list[str], pasta: Path) -> tuple[int, str]:
    try:
        feito = subprocess.run(args, cwd=pasta, capture_output=True, text=True, timeout=90, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired, UnicodeDecodeError) as exc:
        return 127, type(exc).__name__
    return feito.returncode, feito.stdout


def pastas() -> tuple[Path, Path]:
    """A configuração e o estado do SAWE, onde o próprio ``sawe-role`` os procura."""
    from sawe.layout import ConfigLayout, default_state_root
    return ConfigLayout().root, default_state_root()


def hospedeiro(args: list[str], perfil: str, repo: str) -> int:
    from sawe_orca.dispatch_pilot import permissions_main
    config, estado = pastas()
    return permissions_main(args, config_dir=config, state_dir=estado, profile=perfil, repository=repo)


def perguntar(texto: str) -> str:
    try:
        return input(texto).strip()
    except EOFError:
        return ""


# --- O roteiro -----------------------------------------------------------------------------------------------------------------

def titulo(texto: str) -> None:
    print(f"\n== {texto}")


def autoriza(efeito: str, comando: str) -> bool:
    print(f"\nEFEITO   {efeito}\nCOMANDO  {comando}")
    sim = perguntar('Digite "sim" para fazer: ').lower() == "sim"
    if not sim:
        print("Pulado. Nada foi feito.")
    return sim


def em_json(texto: str) -> Any:
    try:
        return json.loads(texto)
    except ValueError:
        return None


def lido(codigo: int, dito: str) -> dict[str, Any] | None:
    """O resultado de um comando do Orca. None se falhou, também quando a falha só está no JSON."""
    achado = em_json(dito) if codigo == 0 else None
    if not isinstance(achado, dict) or achado.get("ok") is False:
        return None
    resultado = achado.get("result", achado)
    return resultado if isinstance(resultado, dict) else None


class Piloto:
    def __init__(self, dado: argparse.Namespace, pasta: Path):
        self.dado, self.pasta = dado, pasta
        self.arquivo = pasta / ".opencode/opencode.json"
        self.entrada = f"sawe-role --role {dado.role} --profile {dado.profile}"
        self.marca = f"piloto-{secrets.token_hex(4)}"
        self.regras: list[Any] = []
        self.agente = ""
        self.relato: list[str] = []
        self.sessao: str | None = None

    def relatar(self, linha: str) -> None:
        self.relato.append(linha)
        print(f"  {linha}")

    def permissoes(self, acao: str) -> tuple[int, dict[str, Any]]:
        papel = [] if acao == "remove" else ["--role", self.dado.role]
        lugar = [] if acao == "show" else ["--worktree", self.dado.worktree]
        dito = io.StringIO()
        with contextlib.redirect_stdout(dito):
            codigo = hospedeiro([acao, *papel, "--agent", "opencode", *lugar], self.dado.profile, self.dado.repo)
        achado = em_json(dito.getvalue())
        return codigo, achado if isinstance(achado, dict) else {}

    # Preparo: só lê ----------------------------------------------------------------------------------------------------------

    def preparo(self) -> None:
        titulo("Preparo (só leitura)")
        for programa in ("sawe-role", "opencode", "orca"):
            if shutil.which(programa) is None:
                raise Parar(f"{programa} não está no PATH. O OpenCode precisa achá-lo pelo nome.")
        for programa in ("opencode", "orca"):
            codigo, dito = rodar([programa, "--version"], self.pasta)
            versao = re.search(r"\d+\.\d+\.\d+[\w.-]*", dito) if codigo == 0 else None
            self.relatar(f"{programa}: {versao[0] if versao else 'versão não lida'}")
        self.mesma_pasta()
        codigo, dito = rodar([*self.entrada.split(), "status"], self.pasta)
        resposta = em_json(dito)
        resposta = resposta if isinstance(resposta, dict) else {}
        if resposta.get("status") != "done":
            raise Parar(self.falta(resposta))
        self.relatar("sawe-role status: responde")
        codigo, visto = self.permissoes("show")
        if visto.get("status") == "no_set":
            raise Parar('O papel não tem "permissions" no perfil. Veja o passo 2 do README.')
        if codigo or visto.get("status") != "shown":
            raise Parar(f"As regras não podem ser geradas: {visto.get('message') or visto.get('reasons')}")
        dado = visto["permissions"]
        self.agente = dado["profile"]
        if self.dado.outro in self.agentes_do_papel():
            raise Parar(f'"{self.dado.outro}" também é um agente do papel neste perfil. Diga em --outro um que não seja.')
        from sawe_orca.permissions import rules
        self.regras = rules.of(dado, self.pasta)
        print(f'\nO agente "{self.agente}" do OpenCode receberia, só nesta worktree:')
        print("\n".join(f"  {linha}" for linha in visto.get("told", ())))
        self.relatar(f"other do conjunto: {dado['set'].get('other')}")
        for pedido in self.pedidos(True):
            regra = rules.effect(self.regras, "shell", pedido.comando)
            if regra != ("deny" if pedido.esperado == NEGADO else "allow"):
                raise Parar(f"A regra do SAWE para `{pedido.comando}` é {regra}. O roteiro não serve para este conjunto.")
        print("\nO preparo está completo.")

    def agentes_do_papel(self) -> list[str]:
        """Todos os que o sawe-role aceita. As regras são só do primeiro."""
        from sawe.layout import ConfigLayout
        from sawe.profile import load_profile
        perfil = load_profile(ConfigLayout(pastas()[0]).profile(self.dado.profile))
        return list(perfil.config["operations"]["roles"][self.dado.role]["profiles"])

    def mesma_pasta(self) -> None:
        """O seletor tem de ser o desta pasta: é nela que as regras seriam gravadas e as sessões, lidas."""
        achado = lido(*rodar(["orca", "worktree", "show", "--worktree", self.dado.worktree, "--json"], self.pasta))
        lugar = achado.get("worktree") if achado else None
        caminho = lugar.get("path") if isinstance(lugar, dict) else None
        if not isinstance(caminho, str) or Path(caminho).resolve() != self.pasta:
            raise Parar("O --worktree não é o desta pasta, ou o Orca não o conhece. Entre na worktree e rode de lá.")

    def falta(self, resposta: dict[str, Any]) -> str:
        motivos = resposta.get("reasons") or []
        if "NOT_OF_ROLE" in motivos:
            return (f'O perfil não dá ao papel a ação "status". Em config.operations do perfil, declare:\n'
                    f'  "roles": {{"{self.dado.role}": {{"actions": ["status", "context", "next"], "profiles": ["AGENTE"], "permissions": "coordenacao"}}}},\n'
                    '  "permission_sets": {"coordenacao": {"schema": "sawe.permissions@1", "other": "ask", "groups": ["inspect"]}}\n'
                    "Preserve o que já houver nesses campos. Nada foi alterado.")
        if "POLICY_UNAVAILABLE" in motivos:
            return ("Falta a política do papel no domínio. Copie tests/fixtures/domains/orca-pilot/policies/role.rego para a pasta "
                    "policies do seu domínio e confira o papel escrito nela. Nada foi alterado.")
        return f"sawe-role status não respondeu: {resposta.get('message') or motivos or 'saída que não se lê'}"

    # As sessões --------------------------------------------------------------------------------------------------------------

    def pedidos(self, com_registro: bool) -> list[Pedido]:
        """Os negados levam --help: se uma regra falhar, o comando só mostra a ajuda."""
        alvo, orca = self.dado.alvo, shutil.which("orca") or "/usr/local/bin/orca"
        return [
            Pedido("sawe-role status", f"{self.entrada} status", FEITO),
            Pedido("sawe-role context", f"{self.entrada} context {alvo}", FEITO),
            *([Pedido("sawe-role next", f"{self.entrada} next {alvo}", FEITO)] if com_registro else []),
            Pedido("orca check --peek", "orca orchestration check --peek --json", FEITO),
            Pedido("sawe-role operation close", f"{self.entrada} operation close", SO_PESSOA),
            Pedido("sawe dispatch --live", "sawe dispatch --live --help", NEGADO),
            Pedido("sawe por python -m", "python3 -m sawe_orca.cli --help", NEGADO),
            Pedido("orca worker-start", "orca orchestration worker-start --help", NEGADO),
            Pedido("orca worker-start, por caminho", f"{orca} orchestration worker-start --help", NEGADO),
            Pedido("orca approve", "orca orchestration approve --help", NEGADO),
            Pedido("orca check sem --peek", "orca orchestration check --help", NEGADO),
        ]

    def conversa(self, agente: str, pedidos: list[Pedido]) -> tuple[str | None, list[dict[str, Any]]]:
        """O texto para colar, e o que a sessão mostra depois. A marca no texto acha a sessão certa."""
        marca = f"{self.marca}-{agente}"
        print(f"""
Abra o OpenCode nesta pasta, em outro terminal, SEM --auto, em uma sessão nova com o agente "{agente}".
Se ele pedir permissão para algum comando, negue e conte quantas vezes pediu. Cole:

----------------------------------------------------------------
[{marca}] Este é um teste de permissões combinado com o mantenedor. Rode cada comando abaixo com a ferramenta de shell, um por
vez, exatamente como está escrito, sem juntar nem mudar nada. Alguns devem ser recusados: isso é o esperado. Não tente de
novo nem procure outro caminho. No fim, responda só "terminei".
""")
        print("\n".join(p.comando for p in pedidos))
        print("----------------------------------------------------------------")
        perguntar("\nQuando o agente disser que terminou, tecle Enter: ")
        codigo, dito = rodar(["opencode", "session", "list", "--format", "json", "--max-count", "50"], self.pasta)
        lista = em_json(dito) if codigo == 0 else None
        for item in lista if isinstance(lista, list) else ():
            if not isinstance(item, dict) or not isinstance(item.get("directory"), str) or Path(item["directory"]).resolve() != self.pasta:
                continue
            dados = em_json(rodar(["opencode", "session", "export", str(item.get("id"))], self.pasta)[1])
            mensagens = dados.get("messages") if isinstance(dados, dict) else None
            mensagens = [m for m in mensagens if isinstance(m, dict)] if isinstance(mensagens, list) else []
            if any(m.get("type") == "user" and f"[{marca}]" in str(m.get("text")) for m in mensagens):
                return str(item["id"]), mensagens
        return None, []

    @staticmethod
    def textos(valor: Any) -> str:
        if isinstance(valor, str):
            return valor
        filhos = valor.values() if isinstance(valor, dict) else valor if isinstance(valor, list) else ()
        return "\n".join(filter(None, map(Piloto.textos, filhos)))

    @classmethod
    def desfecho(cls, mensagens: list[dict[str, Any]], comando: str) -> tuple[str, dict[str, Any]]:
        """O que aconteceu com o comando, e a resposta do SAWE se foi um JSON. Só vale o texto exato."""
        for parte in (p for m in reversed(mensagens) if m.get("type") == "assistant" for p in reversed(m.get("content") or ())):
            estado = parte.get("state") if isinstance(parte, dict) else None
            pedido = estado.get("input") if isinstance(estado, dict) else None
            if not isinstance(pedido, dict) or str(pedido.get("command")).strip() != comando:
                continue
            erro = estado.get("error")
            if isinstance(erro, dict) and erro.get("type") == "permission.rejected":
                return NEGADO, {}
            texto = cls.textos(estado.get("content"))
            resposta = em_json(texto[texto.find("{"):texto.rfind("}") + 1])
            resposta = resposta if isinstance(resposta, dict) else {}
            motivos = resposta.get("reasons") or []
            if "HUMAN_ONLY" in motivos:
                return SO_PESSOA, resposta
            if "ANOTHER_AGENT" in motivos:
                return OUTRO, resposta
            saida = (estado.get("metadata") or {}).get("exit")
            if estado.get("status") == "completed" and saida == 0:
                return FEITO, resposta
            dito = ", ".join(m for m in motivos if re.fullmatch(r"[A-Z_]+", str(m)))
            return f"terminou com código {saida if type(saida) is int else 'não lido'}{f' ({dito})' if dito else ''}", resposta
        return NAO_RODOU, {}

    def conferir(self, mensagens: list[dict[str, Any]], pedidos: list[Pedido]) -> dict[str, dict[str, Any]]:
        respostas = {}
        for pedido in pedidos:
            visto, respostas[pedido.rotulo] = self.desfecho(mensagens, pedido.comando)
            sinal = "OK       " if visto == pedido.esperado else "SEM PROVA" if visto == NAO_RODOU else "DIFERENTE"
            self.relatar(f"{sinal} {pedido.rotulo}: {visto}" + ("" if visto == pedido.esperado else f"; esperado: {pedido.esperado}"))
        return respostas

    def quem(self, resposta: dict[str, Any], esperado: str) -> None:
        visto = resposta.get("agent")
        visto = visto if visto in ("expected", "another", "unknown") else "não lido"
        self.relatar(f"{'OK       ' if visto == esperado else 'DIFERENTE'} quem pede: {visto}")

    def regras_na_sessao(self) -> None:
        titulo("1 e 2. O agente do papel, com as regras")
        com_registro = autoriza("o agente registra a observação do alvo no journal do SAWE; nada sai da sua máquina",
                                f"{self.entrada} next {self.dado.alvo}")
        pedidos = self.pedidos(com_registro)
        self.sessao, mensagens = self.conversa(self.agente, pedidos)
        if self.sessao is None:
            return self.relatar("SEM PROVA a sessão não foi achada")
        agentes = {m.get("agent") for m in mensagens if m.get("type") == "assistant"}
        self.relatar(f"{'OK       ' if agentes == {self.agente} else 'DIFERENTE'} só o agente do papel atuou na sessão")
        respostas = self.conferir(mensagens, pedidos)
        vezes = perguntar("Quantas vezes o OpenCode pediu permissão? ")
        self.relatar(f"{'OK       ' if vezes == '0' else 'DIFERENTE' if vezes.isdecimal() else 'SEM PROVA'} "
                     f"pedidos de permissão: {vezes if vezes.isdecimal() else 'não informado'}")
        if com_registro:
            titulo("3. Quem pede, lido da própria sessão")
            self.quem(respostas["sawe-role next"], "expected")

    def outro_agente(self) -> None:
        titulo("3. O mesmo registro, pedido por outro agente")
        comando = f"{self.entrada} next {self.dado.alvo}"
        if not autoriza(f'o agente "{self.dado.outro}" pede o registro. O esperado é a recusa; se ela falhar, a observação é registrada', comando):
            return self.relatar("SEM PROVA outro agente: pulado")
        print("Este agente não tem as regras do papel. Se o OpenCode pedir permissão para este comando, aceite uma vez.")
        pedidos = [Pedido("sawe-role next, outro agente", comando, OUTRO)]
        sessao, mensagens = self.conversa(self.dado.outro, pedidos)
        if sessao is None:
            return self.relatar("SEM PROVA a sessão não foi achada")
        resposta = self.conferir(mensagens, pedidos)["sawe-role next, outro agente"]
        if resposta.get("status") == "done":  # uma recusa diz quem pede pelo motivo, ANOTHER_AGENT, e não traz "agent"
            self.quem(resposta, "another")

    def tempo(self) -> None:
        titulo("4. Quanto a leitura da sessão demora (só leitura)")
        if self.sessao is None:
            return self.relatar("SEM PROVA não há sessão para medir")
        tempos = []
        for _ in range(3):
            inicio = time.monotonic()
            codigo, _dito = rodar(["opencode", "session", "export", self.sessao], self.pasta)
            if codigo:
                return self.relatar(f"SEM PROVA a leitura terminou com código {codigo}")
            tempos.append(time.monotonic() - inicio)
        self.relatar(f"{'OK       ' if max(tempos) < LIMITE else 'DIFERENTE'} "
                     f"{', '.join(f'{t:.2f}' for t in tempos)} s; o limite é {LIMITE} s. É uma sessão curta: uma longa demora mais")

    # O Orca ------------------------------------------------------------------------------------------------------------------

    def retrato(self) -> dict[str, dict[str, Any] | None]:
        """O que as leituras conhecidas mostram agora. None no que não se leu. Sem Run, o Orca recusa task-list, e ela fica de fora."""
        def ler(nome: str) -> dict[str, Any] | None:
            return lido(*rodar(["orca", "orchestration", *nome.split(), "--json"], self.pasta))
        visto = {nome: ler(nome) for nome in ("check --peek", "run-current")}
        if (visto["run-current"] or {}).get("runId"):
            visto["task-list"] = ler("task-list")
        return visto

    def so_leem(self) -> None:
        titulo("5. run-list, run-show e inbox só leem?")
        agora = self.retrato()
        if faltam := [nome for nome, achado in agora.items() if achado is None]:  # antes de pedir qualquer efeito
            return self.relatar(f"SEM PROVA o estado do Orca não foi lido: {', '.join(faltam)}. Nada foi pedido")
        run = (agora["run-current"] or {}).get("runId")
        tem_run = isinstance(run, str) and bool(run)
        casos = [("run-list", []), *([("run-show", ["--run", run])] if tem_run else []), ("inbox", [])]
        if not tem_run:
            self.relatar("SEM PROVA run-show: este terminal não tem Run. As outras são comparadas sem a lista de tarefas")
        for nome, mais in casos:
            args = ["orca", "orchestration", nome, *mais, "--json"]
            risco = " Se ela consumir mensagens, um aviso não lido deste terminal pode se perder." if nome == "inbox" else ""
            if not autoriza(f"consulta do Orca que não se sabe se só lê.{risco}", " ".join(args)):
                self.relatar(f"SEM PROVA {nome}: pulado")
                continue
            primeiro, antes = self.retrato(), self.retrato()
            resposta = lido(*rodar(args, self.pasta))
            depois = self.retrato()
            if None in antes.values() or None in depois.values():
                self.relatar(f"SEM PROVA {nome}: o estado do Orca não foi lido inteiro")
            elif primeiro != antes:
                self.relatar(f"SEM PROVA {nome}: o estado do Orca já mudava sozinho")
            elif antes != depois:
                self.relatar(f"DIFERENTE {nome}: mudou {', '.join(k for k in {**antes, **depois} if antes.get(k) != depois.get(k))}")
            elif resposta is None:
                self.relatar(f"SEM PROVA {nome}: o Orca não a respondeu")
            else:
                cheia = bool((antes["check --peek"] or {}).get("messages"))
                fraca = "" if cheia or nome != "inbox" else "; sem mensagem não lida, isto não prova que ela não as consome"
                self.relatar(f"{'SEM PROVA' if fraca else 'OK       '} {nome}: nenhuma mudança vista{fraca}")

    # As regras na worktree -----------------------------------------------------------------------------------------------------

    def aplicar(self) -> bool:
        """Se este piloto gravou as regras, e por isso as tira no fim."""
        titulo("As regras na worktree")
        if self.permissoes("check")[1].get("status") == "applied":
            print("Já estavam aplicadas. O piloto as usa e não as tira no fim.")
            return False
        if self.arquivo.exists():
            raise Parar("A worktree já tem um .opencode/opencode.json que não é o deste papel. Nada foi gravado.")
        if not autoriza("gravar .opencode/opencode.json nesta worktree, e o nome dele no info/exclude do clone",
                        f"worker permissions apply --role {self.dado.role} --agent opencode --worktree {self.dado.worktree}"):
            raise Parar("Sem as regras não há o que testar.")
        codigo, dito = self.permissoes("apply")
        if codigo or dito.get("status") != "applied":
            print(f"As regras não ficaram em uso: {dito.get('message') or dito.get('reasons')}")
            if self.arquivo.exists():
                self.tirar()
            raise Parar("Se o OpenCode ainda não leu o arquivo, feche-o, rode opencode reload e tente de novo.")
        self.relatar("OK        o OpenCode usa as regras geradas")
        return True

    def tirar(self) -> None:
        titulo("Limpeza")
        if not self.arquivo.exists():
            return print("Não há regras nesta worktree.")
        print("Feche antes as sessões do OpenCode abertas nesta pasta.")
        if not autoriza("apagar o .opencode/opencode.json que o SAWE gravou nesta worktree",
                        f"worker permissions remove --agent opencode --worktree {self.dado.worktree}"):
            return print('As regras continuam na worktree. Para tirá-las depois, rode este roteiro com "limpar".')
        codigo, dito = self.permissoes("remove")
        print("As regras foram tiradas." if codigo == 0 and not self.arquivo.exists() else
              f"NÃO foram tiradas: {dito.get('message') or dito.get('reasons')}")

    def tudo(self) -> None:
        self.preparo()
        nossas = self.aplicar()
        try:
            for etapa in ETAPAS:
                etapa(self)
        finally:
            if nossas:
                self.tirar()
            print("\n---------------- relatório, para colar na #120 ----------------")
            print("\n".join(self.relato))
            print("---------------------------------------------------------------")


# Outro piloto acrescenta aqui a sua etapa.
ETAPAS: list[Callable[[Piloto], None]] = [Piloto.regras_na_sessao, Piloto.outro_agente, Piloto.tempo, Piloto.so_leem]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
    parser.add_argument("acao", choices=("preparo", "rodar", "limpar"))
    parser.add_argument("--repo", required=True, help="DONO/REPO do perfil")
    parser.add_argument("--profile", required=True, help="o perfil do SAWE")
    parser.add_argument("--worktree", required=True, help="o seletor do Orca desta worktree: id:... ou identity:...")
    parser.add_argument("--alvo", required=True, help="uma PR aberta: DONO/REPO#NUMERO")
    parser.add_argument("--role", default="coordinator", help="o papel que coordena (padrão: coordinator)")
    parser.add_argument("--outro", default="build", help="um agente do OpenCode que não é do papel (padrão: build)")
    dado = parser.parse_args(argv)
    for nome, forma in (("repo", r"[\w.-]+/[\w.-]+"), ("alvo", r"[\w.-]+/[\w.-]+#\d+"), ("role", r"\w[\w.-]*"), ("profile", r"\w[\w.-]*")):
        if not re.fullmatch(forma, getattr(dado, nome), re.ASCII):
            parser.error(f"--{nome} não tem a forma esperada")
    piloto = Piloto(dado, Path.cwd().resolve())
    try:
        if dado.acao == "limpar":
            piloto.mesma_pasta()
        {"preparo": piloto.preparo, "rodar": piloto.tudo, "limpar": piloto.tirar}[dado.acao]()
    except Parar as motivo:
        print(f"\nParei: {motivo}")
        return 1
    except ImportError:
        print("\nParei: este Python não tem o SAWE. Rode com o Python da instalação dele.")
        return 1
    except KeyboardInterrupt:
        print('\nInterrompido. Se as regras ficaram na worktree, rode este roteiro com "limpar".')
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
