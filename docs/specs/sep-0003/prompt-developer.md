# Prompt para o agente Developer: SEP-0003, lote Q2

Você é o Developer do SAWE (`A11yDevs/sawe`). Faça **só o lote Q2**: as duas peças que faltam, exploração e intercalação, e o uso delas numa operação do núcleo, no modelo e no journal real.

**Leia antes, nesta ordem:** `AGENTS.md`; [`especificacao.md`](especificacao.md), os §§ 1, 2, 4, 7 e 8 (vale mais que este prompt); a [SEP-0003](../../architecture/sep/sep-0003-qualificacao-simbolica.md), §§ 3 a 6 e 8; [`prototipo-q2.patch`](prototipo-q2.patch) e, em [`prototipo.patch`](prototipo.patch), `explore`, `Stage`, `interleave` e `tests/qualification_kernel.py`; `src/sawe/journal.py` e `src/sawe/coordination.py`.

**Pare e reporte** se esta especificação não estiver em `main`, se houver outra PR aberta nos mesmos arquivos ou em qualquer caso de "Quando parar" (§4).

**Título da PR:** `feat(qualification): every order of what may happen to an operation`

**Onde mexer:**

| Arquivo | O quê |
| --- | --- |
| `src/sawe/qualification/` | `explore`, `interleave` e o que usam. `Table`, `compare`, `Report` e `digest` ficam como estão: o estado é escrito em JSON antes de chegar a eles (Q2-07A) |
| `tests/test_qualification.py`, ou um teste novo do mecanismo | Q2-01 a Q2-07A |
| Um módulo novo em `tests/` com o modelo | Q2-08, Q2-09 e Q2-14 |
| Um teste novo com o journal real | Q2-10 a Q2-13 |
| `docs/architecture/current.md` | O parágrafo da qualificação (Q2-15) e a linha de verificação |

**Dos protótipos:** o modelo e a conferência passo a passo do Q2 já foram medidos, e servem de ponto de partida. O `explore` e o `interleave` do primeiro atendem só em parte a Q2-04 a Q2-07: faltam limites de transições e de tempo total, a recusa de entrada malformada e o digest. O patch do Q2 traz a sua própria busca, `explored`, só para não depender do mecanismo: use `explore` no lugar dela. Não traga `test_qualification_prototype.py` nem nada do TLC ou do Z3.

**Pontos em que é fácil errar:**

- As revisões do Q1 acharam, uma a uma, entradas malformadas que o mecanismo aprovava. Antes de abrir a PR, tente cada parâmetro público com `NaN`, booleano, nulo, texto, objeto e sequência vazia. Nenhum pode dar `approved`.
- No `interleave`, só `AssertionError` é da propriedade, da conferência ou de um ator (Q2-05). `JournalError` é a recusa esperada, e quem a trata é a cena, não o mecanismo.
- Uma cena que aprova pode não estar conferindo nada. Tire a guarda do código e veja-a falhar, antes de confiar nela.
- "Só um dos dois gravou" não prova a guarda de revisão: o estado já recusa o segundo. A propriedade é que nada foi gravado entre a leitura e a decisão.
- O modelo sai das IQ. Se o journal divergir, não mude o modelo até concordar: relate a sequência.
- A chamada, a tentativa e a geração de cada ator são as dele, não as últimas do arquivo.
- Depois de uma divergência, não continue a partir daquele arquivo.
- Um `setdefault` ou um conjunto esconde o segundo passo que cai na mesma chave. Compare os dois antes de descartar um (Q2-10A).
- Na mutação do recurso, confira os motivos exatos: `("reserve_refused", "resource", "index")` e `("reopen_refused", "resource", "index")`. É o que prova que o motivo é lido.
- A ordem de um `frozenset` muda de um processo para outro. Ordene pelo texto canônico antes do digest.
- Uma mutação que muda o texto do código tem de falhar se o texto não for achado. Uma mutação que não se aplicou não foi detectada.
- Solte os atores no fim também quando a ordem falha, e fora de uma transação.
- `sleep` e sorteio não entram. O limite de tempo é só para não travar a CI.
- O núcleo não conhece domínio nem fornecedor. As cenas do exemplo documental ficam em `tests/`.

**Gates e mutações:** §8 e as dezoito do §4, uma por vez, desfazendo cada uma. Rode-as com os arquivos do último commit.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; worker real, endpoint vivo, credencial em log; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto. Use só journals temporários.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito Q2-01 a Q2-15, com Q2-07A e Q2-10A, com o teste que o prova; estados, transições, passos distintos e ordens de cada cena; as dezoito mutações e o que falhou em cada uma; linhas do mecanismo e tempo dos testes novos; os limites do §4; as diferenças em relação à especificação; o que ficou sem verificar. A descrição da PR tem de bater com o último commit.
