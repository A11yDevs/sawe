# Prompt para o agente Developer: SEP-0004, lote E3a

Você é o Developer do SAWE (`A11yDevs/sawe`). Faça **só o lote E3a**: a entrada de um papel que coordena e a mediação dos pedidos dele. Nada muda na CLI, e o comando instalado não é deste lote.

**Só comece** com a [especificação do E3a](especificacao-e3a.md) em `main`, com a [#145](https://github.com/A11yDevs/sawe/pull/145) mesclada ou fechada e a pedido do mantenedor. **Base:** `main`.

**Leia antes, nesta ordem:** `AGENTS.md`; [`especificacao-e3a.md`](especificacao-e3a.md), que vale mais que este prompt; a [especificação da SEP](especificacao.md), §§ 6, 7 e 9; a [SEP-0004](../../architecture/sep/sep-0004-transicoes-declarativas.md), §§ 2 a 5; `src/sawe/cli.py`, `src/sawe/machine.py` e `JournalReading` em `src/sawe/journal.py`; `track`, `associate` e `reconcile` em `src/sawe_orca/runtime.py`; `GuidedRuntime` em `src/sawe_orca/dispatch_pilot.py`; `track` em `examples/documents/documents_demo.py`.

**Pare e reporte** nos casos do §9, ou se houver outra PR aberta nos mesmos arquivos.

**Título da PR:** `feat(kernel): a role that coordinates asks through one mediated entry`

**Do protótipo:** [`prototipo-e3a.patch`](prototipo-e3a.patch) aplica com `git apply` sobre `4a77308`. Servem de ponto de partida `role.py`, `role.rego`, `track.jsonc` e `Mediation.tla`. Ele não tem o recorte por perfil (D-E3A-9), cobre poucos comandos, nenhuma opção e só o exemplo documental. É descartável, e a PR é sua. Distribua os testes por assunto.

**Ordem que ajuda:**

1. A medida da base: suíte, gate formal e tempos.
2. A revisão esperada em `track`, `associate` e `reconcile`, com a CLI igual (E3A-07, 08).
3. A mediação, com os testes de cada passo do §5 (E3A-06, 09, 10, 15).
4. A entrada, as classes e as consultas sobre a cópia (E3A-02 a 05, 16).
5. O exemplo documental e as políticas (E3A-13, 14); depois, software (E3A-11, 12).
6. O modelo, a intercalação e as mutações (E3A-18, 19).
7. A documentação (E3A-21).

**Pontos em que é fácil errar:**

- `JournalReading` de um arquivo ilegível responde como vazio. Confira `available` antes de dizer que nada está pendente.
- `track` tenta de novo sozinho quando a revisão muda. Com a revisão esperada, quem julga de novo é a mediação.
- Depois de gravar o recibo ou a PR, `track` lê a operação outra vez. Essa leitura não passou pela máquina nem pela política.
- `reconcile` também grava sobre a revisão que ele leu, e não sobre a que foi julgada.
- `next` grava, e `register` chama `next`.
- `check` passa por `Context.perform`, que abre o journal para escrita.
- `argparse` aceita `--` e trata o resto como posição. Negue antes de ler.
- A ordem do §5 é parte do contrato: papel, operação, runtime, máquina, política. O journal só é aberto para escrita no fim.
- Um fato que não se pôde ler é nulo. `false` é um valor.
- A política recusa por si; a entrada não deve supor que ela vai conferir a classe.
- `test_the_kernel_has_no_words_of_a_domain` olha nomes e textos de `sawe`.
- Mudar `follow.jsonc` muda o digest dela. `step` não pode mostrar `associate`.
- `Mediation.tla` é escrito a partir da especificação, e não de `role.py`.

**Critérios de aceite:** E3A-01 a E3A-22, cada um com o teste que falha sem ele. **Mutações:** as do §7. Uma mutação cujo texto não foi achado não foi detectada.

**Gates:** §8. Rode a suíte inteira uma vez antes de abrir a PR; durante o trabalho, só o que falhou.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; fechar ou reclassificar issues; worker real, endpoint vivo, credencial em log; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto; mudar arquivos golden de planejamento.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito com o teste que o prova; as mutações e o que falhou em cada uma; os tempos; as diferenças em relação à especificação; o que ficou sem verificar. A descrição da PR tem de bater com o último commit.
