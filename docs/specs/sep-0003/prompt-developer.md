# Prompt para o agente Developer: SEP-0003, lote Q2-C

Você é o Developer do SAWE (`A11yDevs/sawe`). Faça **só o lote Q2-C**: retirar o explorador e o modelo de transição em Python, que o TLC substituiu no Q2-B, sem perder nenhuma garantia.

**Leia antes, nesta ordem:** `AGENTS.md`; [`especificacao.md`](especificacao.md), os §§ 2, 4, 4A, 4B, 7 e 8 (vale mais que este prompt); a [SEP-0003](../../architecture/sep/sep-0003-qualificacao-simbolica.md), §§ 3, 4 e a D-SEP3-13; `src/sawe/qualification/__init__.py`; `tests/kernel_model.py`, `test_kernel_model.py`, `test_exploration.py`, `test_kernel_formal.py`, `test_kernel_steps.py` e `test_kernel_orders.py`.

**Pare e reporte** se esta especificação não estiver em `main`, se houver outra PR aberta nos mesmos arquivos ou em qualquer caso de "Quando parar" (§4B).

**Título da PR:** `refactor(qualification): the model of the kernel is only in TLA+`

**Do protótipo:** [`prototipo-q2c.patch`](prototipo-q2c.patch) aplica em `62c77c0` e passa na suíte e no gate. Ele não traz a tabela de destino dos testes, o novo nome de `test_exploration.py` nem `current.md`. Confira cada linha: ele é descartável, e a PR é sua.

**Ordem que ajuda:**

1. Num commit antes de retirar, as provas que dependem do código antigo: o conjunto de `reached()` igual ao de `explore` (Q2C-03).
2. As conferências novas do grafo e dos invariantes, com as mutações 1, 4 e 6 já detectadas (Q2C-04 e 05).
3. As duas correções do `interleave`, com o teste falhando antes (Q2C-06).
4. A retirada (Q2C-01 e 02), a tabela de destinos (Q2C-07) e os documentos (Q2C-08).

**Pontos em que é fácil errar:**

- Sem o segundo modelo, só as contagens fixas acusam alguns erros de `Kernel.tla`. Não as troque por uma desigualdade nem as leia de um arquivo gerado.
- `test_exploration.py` mistura testes de `explore` e de `interleave` na mesma função. Tire só a parte de `explore`: os limites, os tipos recusados e "ninguém fica esperando" continuam para `interleave`.
- `INVARIANTS` continua sendo usado pelas cenas. Sem um caso que viole cada um, uma conferência sempre verdadeira passaria. O de IQ-07 só tem esse caso no contraexemplo de `receipt`, que não é feito no journal.
- `kernel_steps.json` não pode mudar um byte. Se mudar, algo no modelo ou na projeção mudou.
- A espera no fim de uma ordem pode passar do tempo total. O motivo "more than … seconds" só vale se o tempo já tinha acabado antes dela.
- Um teste retirado sem linha na tabela de destinos conta como garantia perdida.
- Uma mutação cujo texto não foi achado não foi detectada. Nas de modelo, grave os passos de novo antes de rodar.

**Gates e mutações:** §8 e as oito do §4B, uma por vez, com os arquivos do último commit. Os jobs `formal`, `package` e Compatibility têm de estar verdes nele.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; worker real, endpoint vivo, credencial em log; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto. Nada do piloto JSONC (Q2-D) entra nesta PR.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito Q2C-01 a Q2C-09 com o que o prova; a tabela de destinos; as oito mutações e o que falhou em cada uma; o tempo do job `formal` e da suíte, antes e depois; linhas de `sawe.qualification`; os limites; as diferenças em relação à especificação; o que ficou sem verificar. A descrição da PR tem de bater com o último commit.
