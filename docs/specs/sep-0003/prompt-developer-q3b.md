# Prompt para o agente Developer: SEP-0003, lote Q3-B

Você é o Developer do SAWE (`A11yDevs/sawe`). Faça **só o lote Q3-B**: o exemplo documental com tabelas próprias, a página de uso e a tabela de saída. É o último lote da SEP, de testes e documentação.

**Base:** as PRs estão empilhadas. Se a PR do Q3-A já estiver em `main`, parta de `main` e abra a sua PR com base em `main`. Se não, parta do último commit do ramo dela, depois do parecer do Arquiteto, e abra a sua PR com base nesse ramo. Se este prompt não estiver nele, traga por merge o ramo da [#136](https://github.com/A11yDevs/sawe/pull/136). Se a base mudar por causa da revisão, traga-a por merge, sem reescrever a história.

**Leia antes, nesta ordem:** `AGENTS.md`; [`especificacao.md`](especificacao.md), os §§ 2, 5A, 6, 7 e 8 (vale mais que este prompt); a [SEP-0003](../../architecture/sep/sep-0003-qualificacao-simbolica.md), §§ 5 a 8; `src/sawe/qualification/__init__.py`; `look` e `EFFECTS` em `examples/documents/documents_demo.py`; `tests/test_documents.py`, `test_kernel_orders.py`, `test_kernel_formal.py` e `tests/formal/tlc.py`; a seção de qualificação de `docs/architecture/current.md`.

**Pare e reporte** nos casos de "Quando parar" (§5A), ou se houver outra PR aberta nos mesmos arquivos fora da pilha.

**Título da PR:** `test(documents): the example judges its exports by tables of its own`

**Do protótipo:** [`prototipo-q3b.patch`](prototipo-q3b.patch) passa sobre `4b99a60` e traz o Q3B-01 a 03. Não traz a página, `current.md`, a tabela de saída nem as medidas. Confira cada linha: ele é descartável, e a PR é sua.

**Ordem que ajuda:**

1. A medida da base.
2. As tabelas e a paridade (Q3B-01 a 03), com as mutações.
3. A página de uso, com cada comando executado (Q3B-05 e 06), e `current.md` (Q3B-07).
4. A tabela de saída (Q3B-08), as medidas e o diff do Q3B-04.

**Pontos em que é fácil errar:**

- Ler `documents.clp` para escrever a tabela faz o teste repetir a regra. A tabela sai do contrato e do que os testes C22 e PR18-01 exigem.
- "Não pôde ser lido" não é "não existe", e "não se sabe" não é "falso".
- "Agora" são duas revisões, a da fonte e a da estrutura. Uma tabela que só varia a estrutura não acusa a regra que ignora a fonte.
- O texto só é comparado com a estrutura de que o artefato foi feito. Contra outra, a resposta é desconhecida.
- Na tabela de saída, um requisito é ligado ao teste que falha sem ele, e não ao arquivo que fala dele. Confira que cada teste citado existe.
- A SEP não está concluída por esta PR. Escreva o que tem evidência, e não que terminou.
- Sem `SAWE_REQUIRE_TLC=1`, as perguntas ao TLC são puladas, e isso não é aprovação. A página tem de dizer isso.
- Uma mutação cujo texto não foi achado não foi detectada.

**Gates e mutações:** §8 e as do §5A, uma por vez, com os arquivos do último commit. Os jobs `formal`, `package` e Compatibility têm de estar verdes nele.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; fechar ou reclassificar issues; worker real, endpoint vivo, credencial em log; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto. Nada da PR C nem das M-1 a M-5 entra nesta PR.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito Q3B-01 a Q3B-09 com o que o prova; a saída de cada comando da página; as mutações e o que falhou em cada uma; as medidas, antes e depois; os requisitos da SEP sem evidência, se houver; as diferenças em relação à especificação; o que ficou sem verificar. A descrição da PR tem de bater com o último commit.
