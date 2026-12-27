# SEP-0003: experimentos com TLC e Z3

São dois momentos: o [protótipo do Q2-B](#protótipo-do-q2-b-o-núcleo-inteiro-no-tlc), de 27/12/2026, no fim desta página, e os do Q0, a seguir.

Os do Q0 foram feitos em 26/12/2026 sobre `main@92912f3` com o [protótipo](../prototipo.patch). Nada aqui entra na instalação, na CI nem na execução do SAWE. O que se conclui está no [§1A da especificação](../especificacao.md).

**São evidências parciais de viabilidade,** não uma qualificação do produto. Valem para estes modelos e tabelas, nessa base. Os modelos do Q2 e do Q3 terão as suas.

| Ferramenta | Versão | Origem |
| --- | --- | --- |
| TLC | 2026.12.24.201134, no `tla2tools.jar` da release v1.8.0 do TLA+ | [Release](https://github.com/tlaplus/tlaplus/releases/tag/v1.8.0); SHA-256 `9b36e67cd0e1200c7c9cb7cb33ee3b23ace9df55d15e90a9a939f04a5a771ea1` |
| Z3 | 5.5.0, pacote `z3-solver` | PyPI |

A release v1.8.0 do TLA+ recebe um arquivo novo com o mesmo nome; por isso, vale o SHA-256. **Em 27/12/2026, o arquivo publicado já era outro** (`cb415ca1d408c5201e7c039921969700e7829451ebc53605b3e500b866e7b04d`): o do Q0 não pode mais ser baixado dali. O protótipo do Q2-B usa a 1.7.4, que é uma versão final.

## Repetir

Numa cópia descartável de `92912f3`, com o patch aplicado, o SAWE e o `pytest` instalados num ambiente e o `z3-solver` nele ou em outro:

```sh
V=<checkout desta especificação>/docs/specs/sep-0003/verificacao
python $V/tlc.py tla2tools.jar /tmp/tlc.json
SAWE_TLC=/tmp/tlc.json python -m pytest -q tests/test_qualification_conformity.py
PYTHONPATH=src python $V/smt.py tests/fixtures /tmp/z3.json
```

Os dois scripts saem com 0 só se cada resultado for o esperado, inclusive os que têm de ser violação ou inconclusivos. Numa violação, a propriedade quebrada também tem de ser a esperada, com a sequência.

Os dois arquivos dizem de que são: base, ferramenta e versão, limites e, para cada pergunta, o que a ferramenta respondeu. O do TLC traz ainda os digests do `.jar`, do modelo e de cada configuração, e a hipótese; o do Z3, o digest de cada tabela e o exemplo devolvido. Os testes recusam uma sequência de outro modelo, de outra configuração ou de outra propriedade (MQ-18). O digest identifica o que rodou; não prova o resultado.

## TLC: quem começa, fecha e reabre

[`Generation.tla`](Generation.tla), com dois atores e três gerações. As guardas são constantes: cada mutação desliga uma. Sem redução de simetria nem restrição de estados. A checagem de impasse fica ligada, e só dois repousos são declarados legítimos: recibo gravado, ou gerações esgotadas.

| Pergunta | Veredito | Estados distintos | O que o TLC mostrou |
| --- | --- | --- | --- |
| IQ-02, IQ-03, IQ-04 e tipos, com todas as guardas | `approved` | 1.012, profundidade 14 | Busca completa, fila vazia |
| Sem a guarda de geração no início (MQ-16) | `violated` | 40 até achar | `Reserve(A)`, `Close(B)`, `Reopen(B)`, `Begin(A)`: IQ-03 |
| Sem a guarda de geração no fechamento | `violated` | 60 até achar | IQ-03, no fechamento |
| Sem a guarda de tentativa no fechamento | `violated` | 55 até achar | IQ-04 |
| "A geração atual nunca começa" | `violated`, como devia | 5 | Ela começa: o modelo não aprova por não fazer nada |
| "Nunca se começa depois de reabrir" | `violated`, como devia | 41 | Começa, na geração nova |
| "Nunca há recibo" | `violated`, como devia | 15 | Há |
| Quem foi conferido recebe resposta, se o processo continua | `approved` | 1.012 | Progresso, com justiça fraca sobre a resposta de cada ator. A resposta pode ser uma recusa: não prova que a tentativa é aceita nem que o trabalho termina |
| O mesmo, sem essa hipótese | `violated` | 1.012 | O ator que para nunca responde |
| Configuração com um invariante que não existe | `inconclusive` | — | Erro do TLC |
| 0,2 s de limite, Java ausente e `.jar` ausente | `inconclusive` | — | Não terminou, ou nem começou (MQ-17) |

De 0,5 a 0,9 s cada. À parte, tirar o repouso declarado do modelo faz o TLC acusar impasse: ele não está desligado.

**No journal real,** com cada evento na sua própria conexão e o início simulado: as três sequências são recusadas no último passo, sem mudar nada, e feitas quando a mesma guarda é retirada do código. Na da geração, a reserva nova fica intacta, e o dono a começa uma única vez. As duas sequências admissíveis são feitas.

**Limites.** O modelo não tem revisão, chamada de publicação, recurso ocupado nem queda no meio de uma transação. A igualdade de 1.012 estados com o Python é uma conferência, não uma exigência: os dois têm a mesma abstração. Nenhum resultado vale para mais atores ou gerações.

## Z3: as tabelas respondem a tudo, uma vez só?

[`smt.py`](smt.py) declara cada dimensão como um tipo finito, a partir das dimensões do JSON, e pergunta:

| Pergunta | Resposta boa |
| --- | --- |
| Há algum caso no universo? | `sat` |
| Há um caso sem linha? | `unsat` |
| Há um caso em duas linhas? (só em tabela exclusiva) | `unsat` |
| Cada linha tem um caso? Com precedência: um que nenhuma anterior pega? | `sat` |

| Tabela | Z3 | Perguntas | Z3 | Enumeração |
| --- | --- | --- | --- | --- |
| S, 72 | `approved` | 30 | 0,511 s | 0,002 s |
| O, 2.160 | `approved` | 107 | 0,033 s | 0,100 s |
| H, 8 | `approved` | 8 | 0,005 s | menos de 0,001 s |
| M, 36, por precedência | `approved` | 8 | 0,008 s | 0,001 s |
| C, 144, caso a caso | `approved` | 10.442 | 1,151 s | 0,015 s |
| S sem a última linha | lacuna | 23 | 0,011 s | 0,002 s |
| S com uma linha repetida, e com uma sobreposta (MQ-15) | sobreposição | 38 cada | até 0,016 s | até 0,003 s |
| M com uma linha sombreada (MQ-15) | linha sem caso | 9 | 0,008 s | 0,001 s |
| M lida como exclusiva | sobreposição | 23 | 0,016 s | 0,001 s |
| `false`, `0`, nulo e `unknown` na mesma dimensão | `approved` | 12 | 0,005 s | menos de 0,001 s |
| O mesmo sem a linha do `0` (MQ-14) | lacuna em `0` | 8 | 0,004 s | menos de 0,001 s |

Os achados são os mesmos da enumeração nas doze, e cada exemplo devolvido pelo Z3 foi conferido contra as linhas. Com um universo vazio, o resultado é `violated`. Os tempos são de uma execução só e variam (o da S inclui a partida do Z3): não servem para escolher entre os dois.

**Limites.** O `unknown` foi testado com um solver simulado que nunca decide: o Z3 decidiu tudo. As tabelas V/Q, K e G não foram perguntadas ao Z3. Na G, escrita caso a caso, seriam cerca de 840 mil pares. O Z3 não dá as contagens por linha que a Q1-07 exige, e nada diz sobre as regras CLIPS nem sobre sequências. IDs repetidos e valores não declarados também não são perguntados a ele: são da matriz. O script se recusa a comparar com uma enumeração que não terminou.

## Protótipo do Q2-B: o núcleo inteiro no TLC

Feito em 27/12/2026 sobre `main@1e42d5b`, com Java 21 e Python 3.13. Não está na CI. [`Kernel.tla`](Kernel.tla) é o modelo do Q2-A escrito em TLA+: geração, tentativa, revisão, recurso, chamada e recibo, com dois atores e um concorrente. [`kernel.py`](kernel.py) o põe ao lado do modelo em Python e do journal real.

| Ferramenta | Versão | Origem |
| --- | --- | --- |
| TLC | 2.19, de 08/08/2024, no `tla2tools.jar` da release v1.7.4 | [Release](https://github.com/tlaplus/tlaplus/releases/tag/v1.7.4); SHA-256 `936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88` |

```sh
PYTHONPATH=src:tests python docs/specs/sep-0003/verificacao/kernel.py tla2tools.jar
```

Leva cerca de 4 min em quatro núcleos, porque pergunta cada invariante de cada mutação em separado. Sai com 0 só se tudo for como esperado.

| Pergunta | Resposta |
| --- | --- |
| As transições são as mesmas do Python, uma por uma? | Sim: 4.144 estados e 22.966 transições com três gerações; 1.574 e 8.767 com duas. Também sem cada uma das treze guardas e sem os dois pares |
| O journal real faz cada passo do grafo do TLC? | Sim: 4.490 passos em 4,5 s e 3.668, com dois históricos, em 4,0 s, sem divergência |
| Invariantes e repousos, com todas as guardas | Nenhuma violação. Os repousos são: trabalho terminado, operação abandonada, recurso ocupado por outra e gerações esgotadas |
| Quem foi conferido recebe resposta? | Sim, se o processo continua; sem essa hipótese, não |
| O que é admissível acontece? | Sim: começar e ter recibo na última geração, outra chamada depois de uma não enviada, e recuperar um recibo |
| Cada guarda retirada é achada? | Dez, pela propriedade esperada e com a sequência mais curta que o Q2-A já exigia. As outras três não quebram invariante, como no Q2-A |
| O journal repete a sequência de cada guarda? | Sim, nas nove que existem nele. Com a guarda, o último passo é recusado pelo motivo esperado, e nada é gravado. Sem ela, sete são feitos e quebram a propriedade; na reserva e na reabertura, o índice único ainda recusa |

Para tirar uma guarda, `kernel.py` recompila só o método, numa subclasse, com o texto da guarda achado exatamente uma vez. `src/` não muda.

À parte, os testes de `test_kernel_steps.py` passaram com o grafo do TLC no lugar do modelo em Python: os 12, com as mutações de código e a retirada de cada campo da projeção.

**Custo.** De 0,4 a 3,5 s por pergunta; 1,9 s para o grafo inteiro; até 683 MB por processo. O `.jar` tem 2,3 MB.

**Execuções simultâneas.** O TLC extrai os módulos padrão para `java.io.tmpdir` com nome fixo. Com quatro ao mesmo tempo em `/tmp`, algumas falharam com erro de leitura do modelo. O script dá uma pasta a cada uma e para se o TLC não der resposta.

**O TLC sai com 0 e diz que não há erro** em quatro casos em que nada foi provado: sem nenhum invariante, com o universo vazio, com o nome de uma guarda errado, e com uma pergunta que lê o rótulo sob `VIEW`. O `ASSUME` do modelo fecha o terceiro; os outros são do runner do Q2-B.

**Limites.** `receipt` não tem guarda no journal, e os dois pares não foram repetidos nele. Os dois modelos são do mesmo autor, com a mesma abstração. Nada é dito de três atores, autorização, queda no meio de uma transação ou defeito do SQLite.

## Z3, de novo

`smt.py` foi repetido sobre `1e42d5b`, com o Z3 5.5.0: os mesmos achados da enumeração nas doze tabelas, e os dois casos de universo vazio e de solver que não decide. À parte, com uma pergunta só para "um caso em duas linhas", V/Q, K e G também coincidem, íntegras e com um caso trocado:

| Tabela | Casos | Z3 | Enumeração |
| --- | --- | --- | --- |
| V/Q | 216 | até 0,10 s | 0,02 s |
| K | 288 | até 0,11 s | 0,04 s |
| G | 1.296 | até 1,15 s | 0,63 s |

Com isso, as oito tabelas foram perguntadas. O Z3 não achou nada a mais em nenhuma, e a enumeração dá as contagens. Os tempos são de uma execução só. Por isso, ele não é adotado (D-SEP3-15).
