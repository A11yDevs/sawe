# Prompt para o agente Developer: SEP-0004, lote E2

Você é o Developer do SAWE (`A11yDevs/sawe`). Faça **só o lote E2**: o interpretador de máquinas e o primeiro uso dele, uma decisão que só lê. Nada muda para quem usa.

**Só comece** se a SEP-0003 estiver concluída e a SEP-0004 aceita em `main`, e se o mantenedor pedir este lote. **Base:** `main`.

**Leia antes, nesta ordem:** `AGENTS.md`; [`especificacao.md`](especificacao.md), os §§ 3, 5, 7, 8.1 e 9 (vale mais que este prompt); a [SEP-0004](../../architecture/sep/sep-0004-transicoes-declarativas.md), §§ 2 a 6; `src/sawe/guided.py`, `GuidedRuntime` em `src/sawe_orca/dispatch_pilot.py` e quem o chama em `src/sawe/cli.py`; `tests/test_g3_pilot_preparation.py`, `tests/test_packaging.py` e `tests/declared_tables.py`.

**Pare e reporte** nos casos de "Quando parar" (§8.1), ou se houver outra PR aberta nos mesmos arquivos.

**Título da PR:** `feat(kernel): declared transitions decide what may follow an operation`

**Do protótipo:** [`prototipo.patch`](prototipo.patch) aplica com `git apply` sobre `82d5a77`. Servem de ponto de partida `src/sawe/machine.py`, `tests/fixtures/sep4/follow.jsonc`, o esquema e os testes deles. **Não traga** `mediation.py`, `settlement.jsonc`, `role.rego` nem `Mediation.tla`: são do E3 ou só da prova. O protótipo é descartável, e a PR é sua. Distribua os testes por assunto.

**Ordem que ajuda:**

1. A medida da base: suíte, gate formal e tempos.
2. O interpretador, com os testes e as mutações dele (E2-01 a 03, 08).
3. A tabela do contrato e a comparação completa com o `guided_operations` de hoje, antes de mudar uma linha dele (E2-04, 07).
4. A troca da decisão e a saída das condicionais (E2-05, 06). A comparação roda de novo, contra a saída guardada do código antigo.
5. O exemplo documental (E2-09), o empacotamento (E2-10) e a documentação (E2-12).

**Pontos em que é fácil errar:**

- Fato ausente e `None` são a mesma coisa: desconhecido. `false` é um valor.
- Uma transição já excluída por um fato conhecido não conta os fatos que lhe faltam. Se todas estão excluídas, a resposta é recusa, mesmo com outros fatos desconhecidos.
- Em Python, `True == 1`. Compare também o tipo.
- Um campo opcional que está presente e vazio é erro. Pergunte se a chave existe, e não se o valor é verdadeiro.
- `guided_operations` só aparece na saída de `step`. A paridade é conferida nele, e não em `next`.
- Ambiguidade é recusada na leitura, para os pares de mesma origem e mesmo evento. Não escolha a primeira.
- `operation close` ser admissível não o autoriza. A lista é o que se mostra a uma pessoa.
- `test_the_kernel_has_no_words_of_a_domain` olha nomes e textos de `sawe`: `document` não passa.
- A Q2D-10 só abre para `machines/*.jsonc`. Não a apague.
- Copiar as condicionais de hoje para a tabela não é evidência independente. Escreva a tabela pelas D-G2-8, D-G3-1, D-120-1 e A-05, e depois compare.
- Não deixe os dois caminhos no código, nem uma opção para escolher.

**Critérios de aceite:** E2-01 a E2-12, cada um com o teste que falha sem ele.

**Gates:** §9. Rode a suíte inteira uma vez antes de abrir a PR; durante o trabalho, só o que falhou.

**Mutações:** as de E2 no §7, uma por vez, desfazendo cada uma. Uma mutação cujo texto não foi achado não foi detectada.

**Fora do lote:** mediação, papel no perfil, Rego, OpenCode, `sawe.managed`, journal, TLA+ novo e as correções do C0.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; fechar ou reclassificar issues; worker real, endpoint vivo, credencial em log; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto; mudar arquivos golden de planejamento.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito com o teste que o prova; quantas combinações foram comparadas e a saída da comparação; as mutações e o que falhou em cada uma; os tempos, antes e depois; as linhas que saíram e as que entraram; as diferenças em relação à especificação; o que ficou sem verificar. A descrição da PR tem de bater com o último commit.
