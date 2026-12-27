# Prompt para o agente Developer: SAWE 1.2.0

> **As PRs A e B estão em `main`. A PR C não é feita por este prompt** (27/12/2026, D-SEP3-24): veja a [especificação da SEP-0004](../sep-0004/especificacao.md).

Você é o Developer do SAWE (`A11yDevs/sawe`). A 1.2.0 tem **três PRs, uma por vez, na ordem A, B, C**. Faça só a que o mantenedor indicar; **sem indicação, a PR A**.

**Leia antes, nesta ordem:** `AGENTS.md`; [`especificacao.md`](especificacao.md), inteira (vale mais que este prompt); [`prototipo.patch`](prototipo.patch), que se aplica à base com `git apply`; `docs/architecture/README.md#manutencao`.

**Pare e reporte** se a PR anterior não estiver mesclada (B depende de A; C, de B), se a PR A começar e `src/` da `main` não for igual ao da base, ou se houver outra PR aberta nos mesmos arquivos.

| PR | Issues | Título |
| --- | --- | --- |
| A | #114, #115, #117 | `fix(orca): keep a finished review and a refused dispatch from getting stuck` |
| B | #116, #118 | `feat(orca): check the terminal, the model and the profile before a dispatch` |
| C | #119, #120 | `feat(permissions): refusals of OpenCode, and a set for the coordinator` |

**O protótipo é só da PR A**, e cobre as regras das três partes dela. B e C não têm protótipo. **Falta nele:** A-05 com o texto da resposta revisto, A-16 (texto para quem lê), A-17, A-18 em todos os pontos, A-26, **A-05 com a tabela, A-23 (o protótipo grava só a operação, não a tentativa) e A-27 a A-31 inteiras**, os testes que mudam (§5.4), a superfície pública e a documentação. `tests/test_v120_prototype.py` deve ser distribuído por assunto.

**Pontos em que é fácil errar, na PR A:**
- `worker_completed` não basta para publicar: o worker tem de ter terminado com sucesso, lido agora.
- A conexão é aberta **antes** de `begin_call`. Conferir e depois abrir outra não cumpre a D-120-2.
- Uma falha depois de aberta a conexão continua em dúvida. Não a trate como "não enviada".
- A credencial não aparece em mensagem, causa nem contexto de exceção. Os testes de hoje sobre isso continuam valendo.
- Uma lista de workers incompleta nunca prova ausência.
- Na A-27, quem decide são os campos, nunca o texto da falha. Ela termina em `abandoned`, nunca em `not_committed`, e a tentativa continua `uncertain`.
- A autorização não substitui a prova, nem a prova substitui a autorização: o encerramento exige as duas.
- `sawe` e `sawe_dev` não conhecem Orca nem GitHub: a prova fica em `sawe_orca`.

**Na PR B:** o que não pôde ser lido é "não conferido", nunca recusa; `effectsApplied` só vale se for o `false` do JSON; o agy avisa e não recusa.

**Na PR C:** sessão ilegível é desconhecida, nunca "sem recusas"; `run` não pode vencer as negações de `coordinate`.

**Documentação:** `current.md` (publicação, passo guiado, recuperação), `public-surface.md`, `README.md` e a linha da release anterior onde ela diz que `track` fecha a publicação, sempre com "desde a 1.2.0". Não mude as notas da 1.1.0 nem a versão do pacote.

**Gates e mutações:** §8, e as da sua PR (§5.5, §6.4 ou §7.3), uma mutação por vez, desfazendo cada uma.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; worker real, endpoint vivo, credencial em log; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito com o teste que o prova; as mutações; os testes que mudaram e por quê; as diferenças em relação à especificação; o que ficou sem verificar. A descrição da PR tem de bater com o último commit.
