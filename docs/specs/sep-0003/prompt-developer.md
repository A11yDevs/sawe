# Prompt para o agente Developer: SEP-0003, lote Q3-A

Você é o Developer do SAWE (`A11yDevs/sawe`). Faça **só o lote Q3-A**: conferir as fronteiras do despacho e da publicação com tabelas e em cada ponto em que o código real pergunta algo a alguém. É um lote só de testes.

**Base:** o mantenedor decidiu que os próximos lotes vão em PRs empilhadas. Se a [#136](https://github.com/A11yDevs/sawe/pull/136), que traz este prompt, já estiver em `main`, parta de `main` e abra a sua PR com base em `main`. Se não, parta do último commit do ramo dela, e abra a PR com base nesse ramo. Se a base mudar por causa da revisão, traga-a por merge, sem reescrever a história.

**Leia antes, nesta ordem:** `AGENTS.md`; [`especificacao.md`](especificacao.md), os §§ 2, 5, 7 e 8 (vale mais que este prompt); a [SEP-0003](../../architecture/sep/sep-0003-qualificacao-simbolica.md), §§ 3, 5, 6 e a D-SEP3-21; `src/sawe_orca/preflight.py`, `publishing.py`, `review_transport.py`, o `execute` e o `_recheck` dos dois despachos em `adapter.py`, e `src/sawe/coordination.py`; `tests/test_before_dispatch.py`, `test_review_pilot.py`, `test_review_receipt.py`, `test_kernel_orders.py` e `decision_tables.py`.

**Pare e reporte** nos casos de "Quando parar" (§5), se houver outra PR aberta nos mesmos arquivos fora da pilha, ou se for preciso mudar `src/`.

**Título da PR:** `test(orca): every place where an authorization may expire or a call may fail`

**Do protótipo:** [`prototipo-q3a.patch`](prototipo-q3a.patch) passa sobre `61e86b0`. Ele não traz a falha em cada ponto do despacho com propósito, a conferência de que cada tipo de pergunta aparece, a de que o motivo da falha chega à resposta, nem o rastreio dos CQ. Também importa ajudantes de outros testes, que podem ir para um arquivo de apoio. Confira cada linha: ele é descartável, e a PR é sua.

**Ordem que ajuda:**

1. As tabelas das fronteiras (Q3A-01 e 02).
2. O contador de pontos e a autorização que vence (Q3A-03 e 04).
3. A falha em cada ponto e o texto externo (Q3A-05 e 06).
4. Os dois publicadores (Q3A-07).
5. A paridade e o recorte do F03 (Q3A-08 e 09).
6. O rastreio e as medidas (Q3A-10 e 12).

**Pontos em que é fácil errar:**

- Conferir só "não enviou" deixa passar duas guardas retiradas, porque a guarda seguinte ainda segura. O que as distingue é o fim de cada ponto: se havia chamada reservada e se a credencial foi pedida.
- Uma marca com cara de credencial é apagada antes de gravar, e o teste passaria mesmo com o texto indo para o journal. Use também uma palavra qualquer.
- O journal grava em modo WAL: procure a marca em todos os arquivos dele.
- Há dois caminhos para a resposta do `worker-start`. Com o programa simulado por uma função, só um é exercitado.
- Uma falha na leitura do terminal, do modelo ou das notas não recusa o despacho (D-120-8). É o comportamento esperado, não um defeito.
- A recusa do `worker-start` só prova que nada iniciou se for dele: a de outro comando não diz nada.
- Uma lista de pontos escrita à mão envelhece. Ela sai da execução sem falha.
- Uma ordem sem envio é legítima entre dois publicadores: um pode ver a reserva do outro, que depois vence. Por isso há testemunhas.
- Uma mutação cujo texto não foi achado não foi detectada.

**Gates e mutações:** §8 e as do §5, uma por vez, com os arquivos do último commit. Os jobs `formal`, `package` e Compatibility têm de estar verdes nele.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; worker real, endpoint vivo, credencial em log; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto. Nada da PR C, das M-1 a M-5 ou do Q3-B entra nesta PR.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito Q3A-01 a Q3A-12 com o que o prova; quantos pontos há em cada fronteira e o fim de cada um; as mutações e o que falhou em cada uma; as medidas, antes e depois; os limites; as diferenças em relação à especificação; o que ficou sem verificar. A descrição da PR tem de bater com o último commit.
