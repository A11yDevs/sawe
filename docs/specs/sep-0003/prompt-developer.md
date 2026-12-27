# Prompt para o agente Developer: SEP-0003, lote Q2-B

Você é o Developer do SAWE (`A11yDevs/sawe`). Faça **só o lote Q2-B**: o modelo do núcleo em TLA+, verificado pelo TLC num gate próprio da CI, e os passos dele feitos no journal real.

**Leia antes, nesta ordem:** `AGENTS.md`; [`especificacao.md`](especificacao.md), os §§ 2, 4, 4A, 7 e 8 (vale mais que este prompt); a [SEP-0003](../../architecture/sep/sep-0003-qualificacao-simbolica.md), §§ 3 a 5, 8, 9 e 10; [`verificacao/`](verificacao/README.md), com `Kernel.tla` e `kernel.py`; `tests/kernel_model.py`, `tests/test_kernel_model.py`, `tests/test_kernel_steps.py` e `tests/test_kernel_orders.py`; `src/sawe/journal.py`.

**Pare e reporte** se esta especificação não estiver em `main`, se houver outra PR aberta nos mesmos arquivos ou em qualquer caso de "Quando parar" (§4A).

**Título da PR:** `test(qualification): the kernel model checked by TLC, and done by the journal`

**Onde mexer:** a tabela "Arquivos" do §4A. Nada em `src/`. `explore`, `tests/kernel_model.py` e as cenas ficam como estão: eles são a comparação, e só saem no Q2-C.

**Do protótipo:** `Kernel.tla` e `kernel.py` já rodaram sobre `1e42d5b` e servem de ponto de partida. `kernel.py` já repete os contraexemplos no journal, com a guarda e sem ela (`without` e `CODE`). Faltam o motivo da recusa no rótulo, o manifesto, a leitura completa do veredito, o arquivo de passos e o job.

**Ordem que ajuda:**

1. O runner e a leitura do resultado, com as saídas gravadas e sem Java (Q2B-06 a 09 e 15).
2. O modelo e as propriedades (Q2B-01 a 05).
3. A igualdade dos grafos (Q2B-10).
4. O arquivo de passos e a troca em `test_kernel_steps.py` (Q2B-11 e 12).
5. Os contraexemplos no journal (Q2B-13).
6. O job, os documentos e as medidas (Q2B-14, 16 e 17).

**Pontos em que é fácil errar:**

- Duas execuções do TLC ao mesmo tempo com o mesmo `java.io.tmpdir` falham de vez em quando, com erro de leitura do modelo. Dê uma pasta a cada uma.
- O TLC sai com 0 e diz "No error has been found" sem nenhum invariante, com universo vazio e com uma guarda de nome errado. Só a Q2B-07 decide.
- `VIEW` esconde o rótulo. Uma testemunha que o lê, rodada com `VIEW`, aprova em silêncio. Progresso também roda sem `VIEW`.
- `observe` é sempre possível. "Sem impasse" não quer dizer nada neste modelo; o invariante de repouso quer.
- A 1.7.4 não nomeia a propriedade temporal violada: uma por execução, sem invariantes, e a violação é dela (Q2B-07). `IsAnswered` sem a hipótese tem de dar `violated`, não `inconclusive`.
- A release v1.8.0 é reconstruída sob o mesmo nome. Use a 1.7.4, com o SHA-256 `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88`, e pare se ele não bater.
- Uma ação com duas alternativas verdadeiras aparece duas vezes no grafo. Compare conjuntos, e o conteúdo, não as contagens.
- O modelo sai das IQ. Se o journal divergir, relate a sequência; não mude o modelo até concordar.
- Um contraexemplo repetido só prova a guarda pelos dois lados da tabela da Q2B-13. `release` não diz o motivo. Na reserva e na reabertura, sem a guarda, quem recusa é o índice: a propriedade não se quebra, e o teste exige `index`.
- A guarda sai recompilando o método numa subclasse, com o texto achado exatamente uma vez. `begin_attempt` tem a conferência da tentativa em linha, e `begin_call` chama `_calls` duas vezes: trocar um auxiliar não serve.
- O arquivo de passos não pode depender da ordem de saída do TLC nem de qual ator veio primeiro.
- Sem `SAWE_REQUIRE_TLC`, os testes do TLC são sempre pulados, e isso não é aprovação. O motivo do pulo diz isso.
- O manifesto e as saídas gravadas não podem trazer caminho nem nome da máquina. O TLC os imprime.
- O job não usa filtro de caminhos nem resultado guardado.
- `false`, `0` e nulo são diferentes também na leitura dos valores do TLA+.
- Uma mutação cujo texto não foi achado não foi detectada.

**Gates e mutações:** §8 e as quinze do §4A, uma por vez, com os arquivos do último commit. O job `formal` tem de estar verde nele.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; worker real, endpoint vivo, credencial em log; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto. Use só journals temporários.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito Q2B-01 a Q2B-17 com o teste que o prova; a tabela de propriedades, com veredito, estados, tempo e memória; as quinze mutações e o que falhou em cada uma; quais contraexemplos foram feitos no journal e por que algum não foi; o tempo do job a frio e com cache; linhas do runner e tamanho do arquivo de passos; os limites; as diferenças em relação à especificação; o que ficou sem verificar. A descrição da PR tem de bater com o último commit.
