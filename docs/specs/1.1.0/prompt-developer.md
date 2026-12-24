# Prompt para o agente Developer: SAWE 1.1.0

Você é o Developer do SAWE (`A11yDevs/sawe`). Implemente a 1.1.0 em **quatro PRs, uma por vez, na ordem A, B, C, D**. Nesta execução, faça só a PR que o mantenedor indicar; **sem indicação, a PR A**.

**Leia antes, nesta ordem:**
1. [`especificacao.md`](especificacao.md), inteira. Se este prompt divergir dela, vale a especificação.
2. [`prototipo.patch`](prototipo.patch), que se aplica à `v1.0.0` com `git apply`.
3. `AGENTS.md` e `docs/architecture/README.md#manutencao`.
4. Só para a PR D: [`permissoes-kit.py`](permissoes-kit.py), do kit do piloto. É só referência: importa um módulo do kit que não está aqui e não roda sozinho.

Os arquivos estão em `docs/specs/1.1.0/`. A issue da sua PR diz o estado dela.

**Antes de editar, confira o estado vivo.** Pare e reporte se:
- a PR A começar e `main` não contiver `d7694f2`, ou houver mudança posterior em `src/sawe_orca/`;
- a PR anterior de que a sua depende não estiver integrada (C depende de B; D depende de C); ou
- houver outra PR aberta que mexa nos mesmos arquivos.

**Branches e títulos:**

| PR | Branch | Título |
| --- | --- | --- |
| A | `feat/v110-orca-listing` | `fix(orca): list the workers of every Run from any terminal` |
| B | `feat/v110-review-grant` | `feat(grants): one authorization dispatches and publishes a review` |
| C | `feat/v110-permissions` | `feat(permissions): authorize what a dispatched reviewer may do` |
| D | `feat/v110-permissions-opencode` | `feat(permissions): permission sets for the developer on OpenCode` |

**O protótipo é um ponto de partida, não o código final.** O que ele cobre:
- **A:** completo. Revise e distribua os testes.
- **B:** as regras B-01 a B-03. Falta o comando `sawe_orca.grants` e o teste de lista vazia ou inválida.
- **C:** referência, verificação, hook e juiz. Faltam `groups`, `must`, os comandos `worker permissions`, C-04, C-09 e C-10. O juiz (`judge.py`) veio do kit do piloto: tem listas fixas, um caminho do projeto (`docker/verapdf-validate.Dockerfile`) e mensagens em português. Tire o que é de um projeto só, passe as listas para os grupos e escreva em inglês, como o resto do pacote.
- **D:** nada.

Cada PR leva só a sua parte do patch, com testes, documentação e a linha da política que lhe cabe.

**Pontos em que é fácil errar:**
- **Não remova todas as `ORCA_*`.** Algumas escolhem qual Orca responde (§2). A lista do A-01 é fechada.
- **`scope.source == "all"` nunca é dispensado.** A segunda tentativa muda como se pergunta, não o que se aceita.
- **`allow` do agy não aprova;** `auto_approve` aprova. Trocar um pelo outro libera tudo.
- **O hook decide pelo que está na expectativa da operação,** não pelo perfil atual.
- **Um reviewer não prende worktree** (`resource` é nulo). Procure pela expectativa.
- **Sem `permission_sets`, os digests não podem mudar.** Tenha um teste com o digest fixo.
- **`sawe` e `sawe_dev` não conhecem Orca, agy nem OpenCode.** Tudo isso fica em `sawe_orca`.
- **Não afirme que o modo de permissão do agente foi verificado.** O SAWE não o vê.

**Gates:** os do §8 da especificação e as mutações da sua PR, uma por vez, desfazendo cada uma. Não crie job de macOS no GitHub nem trate os existentes como prioridade.

**Se o mundo real divergir da especificação** (campo do Orca, resposta do agy, chave do OpenCode), pare nesse ponto, reporte o que observou e não improvise uma regra mais permissiva.

**Proibições:**
- merge, tag, release, force-push, review ou comentário em issue;
- worker real, endpoint vivo, credencial em log ou saída;
- acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto;
- mudar a configuração global do agy, do OpenCode ou do Claude Code.

**Relatório final:**
- link da PR, HEAD, gates e contagens;
- tabela dos requisitos da PR (A-xx, B-xx, C-xx ou D-xx), cada um com o teste que o prova;
- tabela das mutações;
- cada diferença em relação ao protótipo ou à especificação, com o motivo;
- o que ficou sem verificar por depender da máquina do mantenedor.

A descrição da PR tem de bater com o último commit.
