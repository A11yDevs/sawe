# SEP-0003: especificação dos lotes

**Data:** 26/12/2026, revista em 27/12/2026. **Autor:** agente Arquiteto. **Destinatários:** mantenedor (decisões, merge) e agente Developer (implementação).

**Base:** `main@92912f3` nos §§ 1, 1A e 3; `main@f4df25f`, com o Q1 integrado, no § 4; `main@1e42d5b`, com o Q2-A, no § 4A; `main@62c77c0`, com o Q2-B, no § 4B; `main@4372572`, com o Q2-C, no § 4C; `main@61e86b0`, com os mesmos arquivos de código, no § 5; `4b99a60`, com os mesmos arquivos de código de `main@4c6a577`, que tem o Q2-D, no § 5A. **Protótipos:** [`prototipo.patch`](prototipo.patch), sobre a primeira, e [`prototipo-q2.patch`](prototipo-q2.patch), sobre a segunda; [`verificacao/kernel.py`](verificacao/kernel.py), sobre a terceira, e [`prototipo-q2c.patch`](prototipo-q2c.patch), sobre a quarta; [`prototipo-q2d.patch`](prototipo-q2d.patch), sobre a quinta; [`prototipo-q3a.patch`](prototipo-q3a.patch), sobre `main@61e86b0`; [`prototipo-q3b.patch`](prototipo-q3b.patch), sobre `4b99a60`. São descartáveis: onde diferirem, vale esta especificação.

**Arquitetura, invariantes (IQ), cenários (CQ), requisitos (QS) e mutações (MQ):** na [SEP-0003](../../architecture/sep/sep-0003-qualificacao-simbolica.md). Aqui está só o que cada lote entrega.

## 1. O que o protótipo provou

69 testes novos, cerca de 25 s com quatro processos. O mecanismo tem 300 linhas, das quais 151 são a parte do Q1, e nenhum módulo existente mudou. A suíte inteira passou com ele (§7).

São evidências de viabilidade sobre `92912f3`. Não qualificam o produto nem os modelos que o Q2 e o Q3 ainda vão escrever.

| Pergunta | Resposta |
| --- | --- |
| Uma peça só confere todas as tabelas normativas? | Sim. S, O, H, V/Q, C, K, M e G: 4.220 combinações, com as mesmas contagens de hoje |
| Ela acha o que os testes atuais não acham? | Sim. Trocar um caso da tabela G por uma repetição de outro passa hoje em `test_g1_01`; a matriz acusa a lacuna e a repetição |
| Tabela e CLIPS são confrontados sem um copiar o outro? | Sim, na tabela S: 72 casos iguais. Trocar o código de uma regra, ou tratar "atualidade desconhecida" como atual, é detectado |
| O modelo acha a corrida da geração? | Sim. Sem a guarda, em quatro eventos: `A.reserve`, `B.close`, `B.reopen`, `A.begin`. Com todas as guardas, 1.012 estados e 2.502 transições, sem violação |
| O journal real faz o que o modelo diz? | Sim, em todas as ordens entre transações de dois atores: 52, em quatro cenários. Nenhum estado fora dos que o modelo alcança |
| E se a guarda sai do código real? | Achado, com a ordem: guarda de geração retirada; comparação feita fora da transação; última tentativa lida fora da transação do fechamento |
| O mesmo serve ao exemplo documental? | Sim. A repetição do `DocumentsHost`, contra quem fecha e reabre: 10 ordens, sem violação. Sem repassar a geração, a violação aparece |
| E ao julgamento de software? | Sim, num recorte do F03: 1.944 casos de um parecer publicado, contra duas tabelas escritas a partir do contrato |

**Como a intercalação funciona.** Todo acesso do `Journal` ao arquivo abre a conexão em `_connect`. Uma subclasse, só nos testes, para ali cada ator até a sua vez. Assim, cada transação e cada leitura avulsa é um passo, e uma leitura feita fora da transação aparece como um passo a mais. Não há `sleep` nem mudança no produto.

**Passo a passo.** O modelo tem 2.502 arestas entre 1.012 estados. Cada uma foi conferida a partir de uma cópia do arquivo do estado anterior, e em todas o journal termina onde o modelo diz. Elas não são todas transações:

| Arestas | O que se fez no journal real |
| --- | --- |
| 1.050 | Uma escrita |
| 816 | Um pedido recusado. O motivo foi conferido em 408 (geração, 252; estado, 130; tentativa, 26). Nos outros 408, `release` só diz que não fechou |
| 78 | Uma leitura da geração (`take`) |
| 558 | Nada: é a recusa da rechecagem (`refuse`), que ainda não chega ao journal. Quem a exercita é a intercalação, com `submit` |

Tirando cada guarda do código, as divergências aparecem só na recusa correspondente: 252 no início, 72 e 26 no fechamento.

### O que ele não prova

- **É um recorte.** Dois atores, três gerações. Não cobre três atores, queda do processo no meio de uma transação nem defeito do SQLite.
- **O modelo não tem** revisão, chamada de publicação nem recurso ocupado. Isso é do Q2.
- **Uma guarda não é exercitada.** `reopen` recusa uma tentativa `started`, mas nenhuma sequência chega a precisar disso enquanto as outras guardas existem. No modelo, a mutação que a retira é equivalente. Só um journal que já sofreu a corrida antiga chega ali (M-5 da #125).
- **De cada estado do modelo há um só arquivo,** o do primeiro caminho que chegou a ele. Outros históricos que terminam no mesmo estado não são tentados. A projeção compara estado, geração e tentativas; não compara revisão, recibo nem eventos. Isso não prova que todo histórico se comporta igual.
- **As fronteiras do Orca e da publicação** não foram prototipadas. São do Q3.
- **O exemplo documental** entrou pela intercalação. Ele ainda não tem tabela própria.

### Decisão tirada do protótipo

A SEP previa três peças e um harness. O harness genérico, que roda todas as ordens, serviu sem mudança ao núcleo e ao documental. Por isso ele é a quarta peça, **intercalação** (D-SEP3-2).

### Defeitos do protótipo, corrigidos

`Table` conferia os valores com o tipo, mas escolhia a linha com a igualdade do Python, em que `False` é `0`. Numa tabela sintética sem a linha do `0`, ela aprovava uma lacuna. O Z3, com a mesma tabela, a acusou. Nenhuma tabela atual mistura os dois valores. O patch já traz a correção e o limite de combinações; ambos são da Q1-14.

A revisão da PR achou mais seis modos de aprovar sem ter conferido. O patch os corrige, com um teste para cada um:

| Achado | O que acontecia | Lote que o exige |
| --- | --- | --- |
| R126-01 | Alterar uma tabela já avaliada dava digest novo com a decisão antiga | Q1-06 |
| R126-02 | Uma conclusão do CLIPS em dobro, ou de um caso não pedido, sumia antes da comparação | Q1-05, Q1-08, Q1-09 |
| R126-03 | A exploração tomava `(False,)` e `(0,)` pelo mesmo estado e não visitava o segundo | Q2 |
| R126-04 | Um passo divergente servia de origem aos seguintes, e a recusa era aceita por qualquer motivo | Q2 |
| R126-05 | Uma mutação que quebrasse outra propriedade contava como achada, e um resultado antigo do TLC era aceito | Q2 e Q3 |
| R126-06 | Um harness sem atores aprovava, e um erro do harness virava violação | Q2 |

## 1A. TLC e Z3

Os modelos, os scripts e os resultados estão em [verificacao/](verificacao/README.md). As ferramentas foram baixadas só para o experimento.

| | TLC, no modelo da geração | Z3, nas tabelas S, O, H, M e C |
| --- | --- | --- |
| Concorda com o Python? | Sim: 1.012 estados nos dois. São dois textos do mesmo autor, com a mesma abstração: a coincidência confere a escrita, não a intenção | Sim: os mesmos achados em 12 tabelas, íntegras e alteradas |
| Mutações | As três guardas retiradas são achadas. A da geração, com os mesmos quatro eventos | Linha tirada, repetida, sobreposta e sombreada |
| No código real | As três sequências do TLC são recusadas com a guarda e feitas sem ela | Não se aplica |
| O que acrescenta | Progresso com hipótese declarada, e acusar um impasse não previsto. O explorador não faz nenhum dos dois. O progresso provado é só que quem foi conferido recebe resposta, inclusive uma recusa; não que o trabalho termina | Uma segunda leitura, independente, que confirmou o defeito acima. Um exemplo de caso para cada achado |
| Custo | Menos de 1 s por propriedade; Java e um segundo modelo a manter | Tempo irrelevante nos dois: O, 0,03 s contra 0,10 s da enumeração; C, 1,2 s contra 0,02 s. Não dá as contagens por linha, e é mais uma codificação a manter |

**Decisão (QS-20), revista em 27/12/2026.** A recomendação do Q0 era usar o TLC só na revisão do Arquiteto e decidir no Q3. Foi substituída pela [emenda da SEP](../../architecture/sep/sep-0003-qualificacao-simbolica.md#10-emenda-de-27122026):

- **TLC: verificador oficial** dos modelos de transição, com gate próprio, depois do Q2-B (D-SEP3-12 e D-SEP3-14).
- **Z3: não adotado** (D-SEP3-15). Refeito sobre `1e42d5b`: os mesmos achados da enumeração, agora também em V/Q, K e G, em até 1,2 s contra 0,6 s dela.

## 2. Lotes

Uma PR por vez, na ordem. O prompt do seguinte era escrito só depois do merge do anterior. Desde 27/12/2026, por decisão do mantenedor, os próximos lotes vão em PRs empilhadas, e ele as revisa antes do merge. O Q1 está em `main`, pela PR [#127](https://github.com/A11yDevs/sawe/pull/127).

| Lote | Entrega | Cenários e mutações | Estado |
| --- | --- | --- | --- |
| **Q0** | Protótipos, SEP e experimentos com TLC e Z3 | MQ-15 e MQ-16, no modelo da geração | Integrado, PR [#126](https://github.com/A11yDevs/sawe/pull/126) |
| **Q1** | Matriz e comparação; cobertura de todas as tabelas; paridade de S, O, H, C e K | MQ-03, 09, 10, 12 e 14 | Integrado, PR [#127](https://github.com/A11yDevs/sawe/pull/127) |
| **Q2-A** (§4) | Exploração em Python e intercalação; modelo do núcleo; journal real com duas conexões | CQ-01 a 07, 17, 19, 21 e 22; MQ-01, 02, 06, 07, 11, 13 e, no digest da exploração, 18 | Integrado, PR [#129](https://github.com/A11yDevs/sawe/pull/129), em `1e42d5b` |
| **Q2-B** (§4A) | Modelo do núcleo em TLA+; TLC com runner, manifesto e gate; passos e contraexemplos do TLC no journal real | Os mesmos CQ, a partir do modelo formal; MQ-01, 02, 06, 07, 11, 13, 16, 17 e 18 | Integrado, PR [#131](https://github.com/A11yDevs/sawe/pull/131), em `62c77c0` |
| **Q2-C** (§4B) | Retirar `explore` e a função de transição em Python | Nenhum cenário novo; as mutações do Q2-A continuam detectadas | Integrado, PR [#133](https://github.com/A11yDevs/sawe/pull/133), em `4372572` |
| **Q2-D** (§4C) | Piloto: as tabelas S e H em JSONC, com JSON Schema | MQ-19 a 22 | Integrado, PR [#135](https://github.com/A11yDevs/sawe/pull/135), em `4c6a577` |
| **Q3-A** (§5) | Fronteiras do Orca e da publicação; recorte do F03; paridade de V/Q, M e G | CQ-08 a 18 e 20; MQ-03, 04, 05 e 08 | Integrado, PR [#137](https://github.com/A11yDevs/sawe/pull/137), em `c6d036d` |
| **Q3-B** (§5A) | Exemplo documental por último; página de uso; wheel; reconciliação de saída da #125 | QS-09, 14 e 16; o CQ-22 já está no Q2-A | Integrado, PR [#139](https://github.com/A11yDevs/sawe/pull/139), em `451dc01`, com a [tabela de saída](#tabela-de-saída) |

**Por que o Q2-C existe.** O protótipo do Q2-B mostrou que o grafo do TLC substitui o do Python sem perder nenhum passo. Retirar o Python na mesma PR que traz o TLC tiraria a comparação que prova isso. Por isso são duas PRs, e o Q3 começa sem o explorador, para não ganhar mais consumidores.

**Se um critério do Q2-C não for atendido,** `explore` fica congelado, com o motivo escrito, e a sequência segue do mesmo jeito. **Se o que falhar for um critério do Q2-D,** o piloto é retirado, as tabelas ficam como estão, e o mantenedor decide se o Q3-A começa. Se o que falhar for um critério do Q2-B, o Q3 não começa, e o mantenedor decide.

**Fora de todos:** a PR C, M-1 a M-5, a #103, mudar um módulo existente de `src/` fora de `sawe.qualification`, versão, release, tornar TLC ou Z3 necessários para instalar, usar ou rodar a suíte base, e a linguagem declarativa da SEP-0004.

## 3. Lote Q1: requisitos

**Título da PR:** `feat(qualification): one check for every decision table`

| ID | Exigido |
| --- | --- |
| Q1-01 | Subpacote `sawe.qualification`, só com a matriz, a comparação e o resultado. Nada de exploração nem intercalação ainda |
| Q1-02 | `Table(dims, rows, first=False)`: cada combinação é de exatamente uma linha ou, com `first`, da primeira que a aceita. Uma dimensão ou condição que não é lista, uma linha sem `id` de texto ou sem `when`, e um `first` que não é booleano são erro. |
| Q1-03 | `check` acusa, cada um com teste: lacuna, sobreposição, linha que nada alcança, ID repetido, dimensão vazia ou com valor repetido, e linha que cita dimensão ou valor não declarado |
| Q1-04 | Pedir a linha de um caso fora das dimensões é erro. Um caso sem linha única também |
| Q1-05 | `compare(esperado, observado)` recebe pares (caso, resposta) e os junta pelo caso. O esperado traz cada caso obrigatório uma vez. É violação: resposta diferente, ausente, repetida, de um caso não pedido, e caso repetido no esperado. `false`, `0` e nulo são diferentes, também dentro de listas. Nenhum caso é `inconclusive`. Ela aprova só os casos recebidos; que são todos, quem prova é a cobertura da tabela (Q1-07). Um registro que não é lista ou tupla de dois valores, ou um objeto no lugar da sequência de pares, é erro. |
| Q1-06 | O resultado traz estado (`approved`, `violated` ou `inconclusive`), contagens, violações, motivo e, na matriz, o digest da tabela. O digest muda se mudar uma dimensão, uma linha ou a precedência. A tabela copia o que recebe, por inteiro, e a cópia não muda: a decisão e o digest saem dela. O que o chamador altera depois não a afeta, e o que ela ou um resultado expõem não pode ser alterado. O que não é JSON estrito é erro, em qualquer profundidade: `NaN`, infinito, chave que não é texto e texto que não cabe em UTF-8. |
| Q1-07 | Um teste cobre S, O, H, V/Q, C, K, M e G com `Table`, lendo os JSON de hoje. As contagens são 72, 2160, 8, 216, 144, 288, 36 e 1296. A G não declara dimensões: elas são declaradas no teste, à mão, com o sentido de cada uma. Deduzi-las dos casos esconderia um valor que falta em todos |
| Q1-08 | S, O e H usam `Table` e `compare` na paridade com o CLIPS. Continuam os 77.852 casos e as contagens por linha gravadas no JSON. Toda conclusão do CLIPS entra no observado, sem dicionário que guarde só a última: exatamente um `source-verdict` por leitura e um `outcome` por operação. O `settle` é comparado à parte, com os casos em que se espera um: um a mais é um caso não pedido. Cada caso é identificado também pela chamada: a resposta de uma não vale para outra. |
| Q1-09 | C e K também, com os 144 e 288 casos, juntos e um a um, como hoje, com a mesma exigência de uma resposta por caso. Cada caso é identificado também pela chamada: a resposta de uma não vale para outra. |
| Q1-10 | `tests/reconciliation_tables.py` perde `matches` e `check`. A agregação de leituras fica: é do assunto, não do mecanismo |
| Q1-11 | Nenhum módulo de `sawe`, `sawe_dev`, `sawe_orca` ou `examples` importa `sawe.qualification`. Um teste confere, e outro confere que a wheel a contém e que ela não aparece na superfície pública |
| Q1-12 | `current.md` ganha um parágrafo: o que é, que é experimental e que nada em execução a usa |
| Q1-13 | Registra o que o merge desta especificação ratificou: estado da SEP-0003 e das decisões dela, no arquivo e no índice, e as notas "proposta" na SEP-0002 e no roadmap |
| Q1-14 | A escolha da linha distingue `false`, `0` e nulo, como a comparação e a conferência, também dentro de listas. `check` tem um limite de combinações, 100.000 por omissão: acima dele, o resultado é `inconclusive`, sem perder o que já se sabe errado nas linhas. Nada de TLC, Z3, formato de consulta ou ponto de extensão. Uma linha com condição vazia é acusada mesmo acima do limite. O limite é um inteiro; outro valor é erro. |

**Um detalhe da tabela S.** Na linha S04, impossível, o campo `code` do JSON guarda a explicação, e a regra CLIPS não emite código. O teste traduz isso (o protótipo mostra como). O JSON não muda.

**Não mudam:** os JSON das tabelas (`test_planning_ir.py` fixa o digest deles), os `.clp`, os IDs das linhas e os casos. Um teste antigo só sai quando o novo detecta as mesmas mutações.

### Mutações do Q1

Uma por vez, desfazendo cada uma.

| # | Mutação | Tem de falhar |
| --- | --- | --- |
| 1 | Tirar uma linha da S (MQ-09) | Cobertura |
| 2 | Repetir uma linha da S com outro ID (MQ-09) | Cobertura |
| 3 | Trocar um caso da G por uma repetição de outro (MQ-09) | Cobertura |
| 4 | O mesmo em C e em K (MQ-09) | Cobertura |
| 5 | Trocar o código da regra S06 no `.clp` (MQ-10) | Paridade |
| 6 | A regra S05 concluir `attributed`: atualidade desconhecida tratada como atual (MQ-03) | Paridade |
| 7 | A regra O12 tratar `unknown` como `ended` (MQ-03) | Paridade |
| 8 | Trocar a conclusão de uma regra de C e de uma de K (MQ-10) | Paridade |
| 9 | O teste de paridade usar o observado como esperado (MQ-12) | A contraprova, que é um teste permanente com uma regra alterada |
| 10 | `sawe.qualification` importar `sawe_dev` (MQ-12) | `test_packaging` |
| 11 | `compare` usar só `==` | O teste de `false` e `0` |
| 12 | `check` ignorar a linha que nada alcança | O teste dela |
| 13 | Escolher a linha com `in`, sem o tipo (MQ-14) | O teste de uma tabela com `false` e `0` |
| 14 | Passar do limite de combinações dar `approved` | O teste do limite |
| 15 | A tabela guardar a referência em vez da cópia (MQ-18) | O teste que altera valor, condição, dimensão e linha depois da primeira avaliação |
| 16 | Uma regra a mais que conclui duas vezes, com a resposta certa por último | Paridade |
| 17 | Tirar um caso do observado, e trocar um por outro repetido | Paridade |
| 18 | Uma conclusão de uma operação que não existe | Paridade |
| 19 | Tirar a chamada da chave, em C e K e nos lotes da reconciliação | As contraprovas de R127-01 |
| 20 | Aceitar um texto no lugar da lista de valores, e `NaN` | Os testes de entrada inválida |
| 21 | Acusar a condição vazia só depois do limite | O teste de R127-03 |
| 22 | `compare` desempacotar o registro sem conferir a forma, ou aceitar um objeto no lugar da sequência | Os testes de R127-04 |
| 23 | `check` aceitar um limite que não é inteiro | O teste do limite |

### Quando parar

- O mecanismo do Q1 passa de 250 linhas: ficou maior do que os consumidores pedem.
- Uma tabela não cabe em `Table` sem mudar o JSON.
- Um módulo existente de `src/` precisa mudar (D-SEP3-7).
- Tabela e regra divergem de verdade: é um defeito, e é relatado, não ajustado.

## 4. Lote Q2-A: requisitos

Integrado. Os IDs Q2-01 a Q2-15 ficam como estão. Q2-01 a Q2-07A, no que tratam de `explore`, são requisitos do mecanismo transitório, e saem com ele no Q2-C.

**Título da PR:** `feat(qualification): every order of what may happen to an operation`

**Base:** `main@f4df25f`, com o Q1. **Protótipo do modelo:** [`prototipo-q2.patch`](prototipo-q2.patch), só com testes, sobre essa base. **Protótipo do mecanismo:** `explore`, `Stage` e `interleave`, em [`prototipo.patch`](prototipo.patch). Os dois são descartáveis: onde diferirem, vale o que está aqui.

### O que o protótipo do Q2 mostrou

O modelo do §1 ganhou revisão, recurso, chamada e recuperação de recibo, num modelo só. Limites: dois atores, um concorrente pelo recurso, três gerações e duas chamadas por operação.

| Pergunta | Resposta |
| --- | --- |
| O modelo único cabe? | Sim: 4.144 estados e 22.966 transições, em cerca de 0,1 s, sem violação |
| O journal real faz cada passo? | Sim. São 4.490 passos distintos, em 16 s, sem divergência. Com duas gerações e dois históricos por estado: 3.668, em 14 s |
| Cada guarda retirada do modelo é achada? | Das treze, dez quebram um invariante. As outras três precisam de teste próprio: ver Q2-08 |
| E no código? | A revisão, a geração e o recurso, retirados do código, são achados. Sem a conferência do recurso, o índice único do SQLite ainda recusa a reserva e a reabertura, mas não o início contra uma operação adotada |
| As cenas novas cabem na intercalação? | Sim: duas pessoas e uma observação, 30 ordens; duas publicações, 7; dois pedidos pelo mesmo recurso, 6. Experimento à parte, fora do patch |

**Passo distinto.** O journal responde pelo que tem no arquivo e pelo que lhe pedem. Ele não sabe em que ponto está cada ator do modelo. Por isso, basta fazer uma vez cada trio: o que o arquivo tem, o que se pede e o que o ator sabe. O pedido é o mesmo quando é feito e quando é recusado: `begin` e `begin_refused` são um pedido só. É o que reduz 22.966 transições a 4.490 passos sem deixar nenhuma de fora. Isso só vale se a projeção tiver tudo o que decide a resposta, e é o que a Q2-10 confere, com históricos diferentes. Quem leu antes de uma mudança é representado por uma revisão anterior, não por todas.

**Um erro meu, que serve de aviso.** A primeira cena de revisão conferia que só uma das duas pessoas gravava. Ela aprovou com a guarda de revisão retirada, porque o estado já recusava a segunda. A propriedade certa é a da IQ-05: nada foi gravado entre a leitura e a decisão. Cada cena tem de falhar quando a sua guarda sai.

### Requisitos

**Mecanismo**, em `src/sawe/qualification/`:

| ID | Exigido |
| --- | --- |
| Q2-01 | `explore(inicial, transições, invariantes, limites)` visita cada estado uma vez, em largura e em ordem fixa. Devolve o resultado e os estados vistos. Para cada invariante quebrado, uma das sequências mais curtas |
| Q2-02 | Dois estados são o mesmo só com todos os valores iguais, com o tipo. Entram só texto que cabe em UTF-8, inteiro, booleano, nulo, tupla (também `NamedTuple`) e `frozenset`; outro tipo é erro. Duas classes de tupla com os mesmos valores são estados diferentes. Testes com `False`, `0` e nulo, também dentro de tupla e de `frozenset`, e com a sequência reconstruída de cada um |
| Q2-03 | `interleave(cena, limites)` executa cada ordem dos passos uma vez, desde o começo, sem `sleep`. Um teste próprio prova: atores de 3 e 4 passos dão 35 ordens distintas |
| Q2-04 | Limites por omissão. De `explore`: 100.000 estados, 1.000.000 de transições, 50 eventos numa sequência e 120 s no total. De `interleave`: 5.000 ordens, 30 s por passo e 120 s no total. Atingir um deles é `inconclusive`, com o motivo. Uma violação achada antes é mantida: o resultado é `violated`, e o motivo do corte também é dito |
| Q2-05 | Sem invariantes, sem atores, sem conferência depois do passo, com um ator que não deu passo, com um prefixo que não se repete ou com um ator que não terminou, o resultado é `inconclusive`. No `interleave`, a exceção da propriedade é `AssertionError`, venha da conferência depois do passo ou de dentro de um ator: é violação, com a ordem. Qualquer outra exceção é erro do harness: `inconclusive`, nunca violação. O que a conferência e o ator devolvem tem de ser nulo: outra resposta, também `True`, uma corrotina ou um gerador, é erro do harness, e o motivo diz quem respondeu e o tipo. No `explore`, os invariantes respondem `True` ou `False`, e qualquer exceção da transição ou do invariante, também `AssertionError`, sobe como erro |
| Q2-06 | Entrada malformada é erro, como no Q1: limite de contagem que não é inteiro positivo; tempo que não é número finito e positivo; transição que não é um par de texto e estado; invariante que não responde `True` ou `False`; objeto ou texto no lugar da sequência de transições; nome de ator ou de invariante que não é texto |
| Q2-07 | No fim de cada ordem, inclusive da que falhou, quem ainda espera é solto antes de abrir uma conexão, e confere-se que ninguém ficou. O resultado diz quantas ordens e passos fez e os limites. O `explore` dá também, em `identity`, um digest do grafo: estado inicial, transições na ordem fixa, nomes dos invariantes e os limites de estados, transições e eventos. O limite de tempo não entra. O digest só existe quando a busca terminou; se foi cortada, `identity` é nulo. Ele identifica o grafo, não o código dos invariantes |
| Q2-07A | **Representação do estado.** `Report` e `digest` só aceitam JSON estrito (Q1-06), e isso não muda. O `explore` escreve o estado em JSON antes de entregá-lo a eles: tupla vira `{"tuple": [...]}`; `NamedTuple`, `{"tuple": [...], "class": "State"}`; `frozenset`, `{"set": [...]}`, com os itens na ordem do seu texto canônico; os outros valores ficam como são. O mesmo texto serve ao digest e ao `state` de cada violação. Os estados devolvidos à parte são os originais. Testes: uma violação num estado com `frozenset` e `NamedTuple`; o mesmo digest em dois processos com `PYTHONHASHSEED` diferente; digests diferentes para `False` e `0` e para tupla e `frozenset` |

**Modelo e journal real**, em `tests/`:

| ID | Exigido |
| --- | --- |
| Q2-08 | Um modelo do núcleo com geração, tentativa, revisão, recurso, chamada e recuperação de recibo, escrito a partir das IQ. Invariantes: IQ-01 a IQ-05, IQ-07 e IQ-08. Cada guarda é retirada, uma por vez, e a sequência é achada. Três não quebram invariante sozinhas e têm teste próprio. `last_attempt` é segunda guarda: sem ela e sem a revisão, decide-se sobre outra tentativa (IQ-01). `reopen_attempt` também: sem ela e sem `release_attempt`, o resultado de uma tentativa é gravado noutra reserva (IQ-03). Nos dois pares, tirar só a primeira não quebra esse invariante. `another_if_unsent` só impede o que é admissível, e quem a confere é a Q2-09 |
| Q2-09 | O que tem de ser possível também é conferido, por estados alcançados: começar e receber recibo na última geração; outra chamada depois de uma não enviada; recuperar o recibo de uma tentativa incerta. Um modelo que recusa tudo não pode aprovar |
| Q2-10 | Cada passo distinto do modelo é feito no `Journal` real, a partir de uma cópia do arquivo do estado anterior. Confere-se onde termina e o motivo da recusa. Um passo que diverge é relatado, e nada parte dele. Com três gerações, um arquivo por estado. Com duas, dois arquivos cujos eventos gravados são outros, conferidos pela lista de eventos, não supostos. Uma observação muda o histórico sem mudar a projeção, e esse arquivo também serve de origem. O teste falha se faltar um passo distinto ou um histórico |
| Q2-10A | Se dois passos do modelo são o mesmo passo distinto, terminam na mesma projeção e pelo mesmo motivo. Se não, falta algo na projeção, e o teste falha: nunca fica com o primeiro em silêncio. Um teste tira cada campo da projeção, um por vez, e isso é achado |
| Q2-11 | Uma tabela no próprio teste diz, para cada evento, a chamada ao `Journal`, ou que não há nenhuma e quem o exercita. O resultado separa escritas, leituras, recusas e passos sem pedido. `release` não diz o motivo: confere-se que recusou e que nada mudou |
| Q2-12 | As cenas abaixo rodam em todas as ordens, com cada ator na sua instância do `Journal`, no mesmo arquivo. Uma leitura fora da transação aparece como um passo. Nas cenas que o modelo descreve, todo estado visto está entre os que ele alcança |
| Q2-13 | Cada cena tem uma mutação que a faz falhar no código real, com a ordem, e pelo menos uma ordem em que o trabalho é feito |
| Q2-14 | Uma regra de domínio que relaxa um invariante do núcleo é achada: um evento a mais no modelo, que repete uma tentativa incerta, quebra a IQ-02 (MQ-13, IQ-10) |
| Q2-15 | `current.md` diz o que o subpacote passou a fazer. Nada em execução o importa (Q1-11), e a superfície pública não muda |

**Cenas da Q2-12:**

| Cena | Cenários | Mutação no código |
| --- | --- | --- |
| Quem pediu contra quem fecha, reabre e tenta na sua geração; a rechecagem de quem pediu aceita ou recusa; a reserva já teve tentativa ou não | CQ-01 a 05, 21 | Geração fora do início; última tentativa lida fora da transação do fechamento |
| A repetição do exemplo documental, contra quem fecha e reabre | CQ-22 | Não repassar a geração |
| Duas pessoas decidem sobre uma tentativa incerta, uma encerra e outra recupera, e uma observação chega no meio | CQ-07 e 19. O CQ-06 é dos passos: uma observação não impede o início | Revisão fora da decisão |
| Duas publicações da mesma execução. A primeira fica como não enviada, ou em dúvida | CQ-17 | Outra chamada depois de uma em dúvida |
| Dois pedidos pelo mesmo recurso, e uma operação externa registrada antes do início | CQ-07 | Recurso fora do início |

O envio, a credencial e o executor são funções do teste. CQ-16 e o efeito da autorização são do Q3.

### Rastreio dos invariantes

| Invariante | Onde |
| --- | --- |
| IQ-01 a IQ-05, IQ-08 | Q2-08, no modelo; Q2-10 e Q2-12, no journal real |
| IQ-07 | Q2-08: não há sucesso sem uma tentativa com recibo, e uma falha ambígua é `uncertain`, que não é reaberta. Q2-10: a projeção confere que o recibo está gravado. Quem prova que nada foi iniciado é o executor: CQ-12 e CQ-13, no Q3 |
| IQ-10 | Q2-14 |
| IQ-06 e IQ-09 | Q3 |

**Identidade, na CQ-19 e na MQ-07.** A cena confere a revisão. Que a tentativa é a última da operação, conferem o modelo (`last_attempt`) e, no journal, a mutação da revisão na Q2-10, em que a recusa passa a ser pela tentativa. A tentativa de outra operação, o despacho já ligado a outra e o recibo que já existe continuam em `test_s1b3_05_recover_receipt_refuses_and_writes_nothing`.

### Não mudam

Módulos existentes de `src/`, os JSON, os `.clp`, `Table`, `compare`, a versão, a superfície pública e o formato do journal. O modelo e as cenas não entram em `src/`.

### Mutações do Q2

Uma por vez, desfazendo cada uma. As de código são feitas numa cópia.

| # | Mutação | Tem de falhar |
| --- | --- | --- |
| 1 | `explore` comparar estados com a igualdade do Python | Q2-02 |
| 2 | Tirar da sequência reconstruída o último evento | Q2-01 |
| 3 | Um limite atingido dar `approved`, em `explore` e em `interleave` (MQ-11) | Q2-04 |
| 4 | Perder a violação quando um limite é atingido | Q2-04 |
| 5 | `interleave` não tentar uma das escolhas de um passo | As 35 ordens |
| 6 | Aprovar sem invariantes, sem atores ou com um ator parado | Q2-05 |
| 7 | Tratar um erro técnico como violação, e como aprovação | Q2-05 |
| 8 | Aceitar `NaN` ou booleano como limite, e um invariante que responde nulo | Q2-06 |
| 9 | Deixar um ator esperando no fim | Q2-07 |
| 10 | O digest não mudar quando muda uma transição (MQ-18), e existir numa busca cortada | Q2-07 |
| 11 | Tirar do modelo cada uma das dez guardas que quebram um invariante, e os dois pares (MQ-01, 02, 06, 07) | Q2-08 |
| 12 | Proibir outra chamada depois de uma não enviada | Q2-09 |
| 13 | Tirar do código a geração, a revisão e o recurso | Q2-10 |
| 14 | A conferência passo a passo aceitar qualquer motivo de recusa | O teste da mutação do recurso. Sem `_hold`, `reserve_refused` e `reopen_refused` continuam recusados, mas pelo índice e não pelo recurso. O teste exige esses dois motivos exatos; só "algo divergiu" não basta, porque as outras mutações viram sucesso e falham de qualquer modo |
| 15 | Deixar um passo distinto ou um histórico sem fazer; aceitar em silêncio dois passos que diferem | Q2-10 e Q2-10A |
| 16 | As mutações da tabela de cenas | Q2-13 |
| 17 | Um domínio repetir uma tentativa incerta (MQ-13) | Q2-14 |
| 18 | Entregar o estado a `Report` ou a `digest` sem a representação, ou trocar `frozenset` por tupla nela | Q2-07A |
| 19 | Ignorar o que a conferência depois do passo devolve | Q2-05 |
| 20 | Ignorar o que o ator devolve | Q2-05 |

### Tempo

Até 60 s somados de testes novos, medidos um a um, sem contar o paralelismo. O protótipo usa cerca de 53 s, dos quais 20 s em três mutações de código. Se passar, diminui-se a repetição, nunca a cobertura dos passos distintos, e a PR diz o que mudou.

### Quando parar

- O mecanismo inteiro, com o Q1, passa de 450 linhas.
- Um módulo existente de `src/` precisa mudar, mesmo que só para o teste (D-SEP3-7).
- O journal real diverge do modelo sem mutação. Pode ser defeito do produto ou do modelo: relate a sequência, sem ajustar o modelo para passar.
- A projeção precisa de algo que o journal não mostra.

### Limites a declarar na PR

- Dois atores, um concorrente e os limites acima. Nada é dito de três atores, de queda no meio de uma transação nem de defeito do SQLite.
- Dois históricos por estado não provam que todos se comportam igual.
- O modelo tem um só efeito e uma só execução por operação. Não tem capacidade, `executor`, autorização, `failed` nem `abandoned` a partir de um worker que terminou, e não confere se um despacho já pertence a outra operação. Os testes que existem continuam a cobrir isso.
- Um passo que um ator dá em outra thread não é visto pela intercalação.
- A escrita do ator que começou é um passo do modelo. O efeito entre o início e o registro é simulado.

## 4A. Lote Q2-B: o TLC como verificador do núcleo

**Título da PR:** `test(qualification): the kernel model checked by TLC, and done by the journal`

**Base:** `main` com esta revisão integrada. **Depende de:** Q2-A. **Protótipo:** [`Kernel.tla`](verificacao/Kernel.tla) e [`kernel.py`](verificacao/kernel.py), descartáveis, com as medidas em [verificacao/](verificacao/README.md). Onde diferirem, vale o que está aqui.

### O que o protótipo mostrou, sobre `1e42d5b`

| Pergunta | Resposta |
| --- | --- |
| O modelo em TLA+ é o mesmo do Q2-A? | Sim, transição por transição, com o nome do evento e o estado inteiro: 22.966 com três gerações e 8.767 com duas. Também sem cada uma das treze guardas e sem os dois pares |
| O TLC entrega o grafo, e não só um contraexemplo? | Sim, com uma restrição de ação que imprime cada transição e não descarta nenhuma: 1,9 s |
| Esse grafo basta para o journal real? | Sim. Os 4.490 passos e os 3.668, com dois históricos, foram feitos sem divergência, sem o modelo em Python dizer o que vem depois. As mutações de código e a retirada de cada campo da projeção continuaram detectadas |
| O journal repete os contraexemplos? | Sim, os das nove guardas que existem nele. Com a guarda, o último passo é recusado pelo motivo esperado, e nada é gravado. Sem ela, sete são feitos e quebram a propriedade. Nos outros dois, a reserva e a reabertura sem a conferência do recurso, o índice único ainda recusa |
| Que versão se pode fixar? | A 1.7.4. A v1.8.0, usada no Q0, é reconstruída sob o mesmo nome: o arquivo daquele dia já não está lá |
| O código de saída basta? | Não. O TLC sai com 0 e diz "No error has been found" sem nenhum invariante, com universo vazio, com o nome de uma guarda errado e com uma testemunha escondida por `VIEW` |
| Quanto custa? | De 0,4 a 3,5 s por pergunta e até 683 MB por processo |

**Não foi feito no protótipo:** o manifesto, a leitura completa do veredito, o arquivo de passos e o job da CI.

### Arquivos

| Arquivo | O quê |
| --- | --- |
| `tests/formal/Kernel.tla` | O modelo |
| `tests/formal/tlc.py` | O runner: configuração, execução, leitura e manifesto. Até 250 linhas |
| `tests/fixtures/qualification/kernel_steps.json` | Os passos distintos, gerados pelo TLC |
| `tests/test_tlc.py` | A leitura do resultado, sem Java |
| `tests/test_kernel_formal.py` | O que precisa do TLC |
| `tests/test_kernel_steps.py` | Passa a ler os passos do arquivo |
| `.github/workflows/ci.yml` | O job `formal` |
| `docs/architecture/current.md`, `AGENTS.md` | O parágrafo, a linha de verificação e o gate |

Nada muda em `src/`.

### Requisitos

| ID | Exigido |
| --- | --- |
| Q2B-01 | **Modelo.** Uma operação, dois atores e um concorrente: geração, tentativa, revisão, recurso, chamada e recibo, escrito a partir das IQ. Separa o que o journal guarda, o que cada ator sabe e o concorrente. Uma ação é uma transação ou uma leitura. As treze guardas são nomes num conjunto constante `Out`, e um `ASSUME` recusa um nome que não é guarda e um conjunto de atores vazio. O cabeçalho diz o que ficou de fora |
| Q2B-02 | **Rótulo.** Uma variável diz o evento, o ator e, numa recusa, o motivo. Nenhuma guarda, invariante de segurança, repouso ou propriedade de progresso a lê; só uma testemunha pode ler (a de recuperar um recibo lê). Ela sai da identidade do estado por `VIEW`. Essa testemunha e a pergunta de progresso rodam sem `VIEW`: com ele, o TLC deixa de ver estados que só diferem no rótulo |
| Q2B-03 | **Propriedades,** cada uma com nome e ID: IQ-01 a 05, 07 e 08, como no Q2-A. **Repouso:** `observe` é sempre possível, então o impasse do TLC nunca dispara. Um invariante diz que, se nenhum ator pode fazer mais que observar, o estado é um dos repousos declarados. **Progresso:** quem foi conferido recebe resposta, sob justiça fraca, e a mesma pergunta sem a hipótese é violada. Nada promete que uma operação incerta termine |
| Q2B-04 | **Testemunhas.** Perguntas que têm de ser violadas: começar na última geração, ter recibo nela, outra chamada depois de uma não enviada, e recuperar um recibo |
| Q2B-05 | **Domínio (IQ-10, MQ-13).** Um segundo módulo estende o modelo com um evento que repete uma tentativa incerta. A IQ-02 é violada, com a sequência, sem mudar `Kernel.tla` |
| Q2B-06 | **Runner.** Recebe o caminho do `.jar`, confere o digest antes de executar e não baixa nada. Escreve a configuração a partir da pergunta. Cada execução tem a sua pasta, também como `java.io.tmpdir`: o TLC extrai os módulos padrão com nome fixo, e duas ao mesmo tempo em `/tmp` se estragam. Um trabalhador, 60 s e 1 GB por pergunta. Uma pergunta de progresso pede exatamente uma propriedade temporal e nenhum invariante: a 1.7.4 diz só "Temporal properties were violated", sem o nome. É genérico: não conhece o núcleo |
| Q2B-07 | **Veredito.** `approved` só se: a pergunta tem ao menos uma propriedade; o TLC diz que terminou; a fila está vazia; há ao menos um estado; e o código de saída é 0. `violated`, para um invariante, só se ele nomeia o que foi pedido e dá a sequência; se violou outro, diz qual, e não conta para a mutação. Para uma propriedade temporal, `violated` se foi a única coisa pedida (Q2B-06), ele diz que propriedades temporais foram violadas e dá a sequência: a violação é dela. A mesma frase numa pergunta com mais de uma propriedade é `inconclusive`. O resto é `inconclusive`, com o motivo |
| Q2B-08 | **Controle positivo.** Uma propriedade só é aceita se, na mesma execução do gate, uma mutação a viola. É a prova de que ela foi mesmo conferida |
| Q2B-09 | **Manifesto,** um por pergunta: commit, ferramenta com versão e digest, versão do Java, digest do modelo e de cada módulo, configuração, propriedade, hipóteses, limites, comando, duração, estados e transições, a chance de colisão que o TLC informa, o que o TLC disse e o veredito. Os digests são da cópia que foi executada. Sem caminho da máquina nem segredo. O job o publica como artefato |
| Q2B-10 | **Correspondência com o Q2-A.** Os dois grafos são iguais, como conjuntos de (estado inteiro, evento, estado inteiro), com duas e três gerações, sem cada guarda e sem os dois pares. Contagem igual não basta. Um teste tira uma transição, troca outra e apaga um campo do estado, e cada um é acusado. Repetição da mesma transição não é diferença |
| Q2B-11 | **Passos.** `kernel_steps.json` tem cada passo distinto (o que o arquivo tem, o que se pede, o que o ator sabe; e o evento, o motivo da recusa e o que o arquivo tem depois), com duas e três gerações, e os digests do modelo e da ferramenta. **Forma canônica:** o texto não depende da ordem em que o TLC imprime. O evento é escrito sem o nome do ator, porque `A.reserve` e `B.reserve` são o mesmo passo; os do concorrente mantêm o `R.`. Os estados projetados e os atores ficam em duas listas ordenadas, sem repetição, e cada passo os cita pelo índice. Os passos são ordenados, um por linha, em JSON compacto. Medido assim: 302 KB para os 6.324. Dois testes: as transições embaralhadas, e A trocado com B, dão o mesmo texto. Dois passos que colidem na projeção e diferem são erro na geração (Q2-10A). Até 500 KB. O gate formal o gera de novo e exige igualdade byte a byte. A suíte base confere o digest do modelo: mudar o `.tla` sem gerar de novo falha, mesmo sem Java |
| Q2B-12 | **Journal.** `test_kernel_steps.py` faz esses passos, com os mesmos números, motivos e históricos da Q2-10: 4.490 e 3.668. Roda na suíte base, em todas as versões do Python. As mutações de código e a dos campos da projeção continuam |
| Q2B-13 | **Contraexemplos.** A sequência que o TLC devolve para cada guarda é feita no journal real. São nove, na tabela abaixo. Com a guarda, o último passo é recusado, pelo motivo da tabela, e nenhuma linha do arquivo muda. Sem ela, vale a última coluna. "Quebra": o passo é feito, o arquivo termina na projeção que o modelo sem a guarda prevê, e esse estado viola a propriedade-alvo. **Como tirar a guarda sem mudar `src/`:** o teste lê o texto do método, troca a guarda, que tem de aparecer exatamente uma vez, compila só esse método e o põe numa subclasse do `Journal`. Se o texto mudar, o teste falha em vez de deixar de testar. Não se troca `_calls`, `_begun` nem a conexão. `receipt` não tem guarda no journal: ele grava a dúvida como dúvida, e o contraexemplo é só do modelo. Os dois pares da Q2-08 também ficam só no modelo |
| Q2B-14 | **Gate.** Job `formal` no workflow `CI`: Linux, um Python, Java 21, o `.jar` da 1.7.4 baixado da release oficial e conferido por SHA-256. Roda em todo push e PR, sem filtro de caminhos. Só o `.jar` pode vir de cache, conferido de novo. Limite de 10 min. `SAWE_REQUIRE_TLC=1` liga os testes de `test_kernel_formal.py`, e `SAWE_TLC_JAR` diz onde está o `.jar`. Sem a primeira, eles são sempre pulados, mesmo com Java e `.jar` na máquina, e o motivo diz que nada foi provado: é diferente do OPA, que roda quando está instalado. Com ela, `.jar` ou Java ausente falha. O job `package` passa a depender dele |
| Q2B-15 | **Falhas do gate,** cada uma com teste, a maior parte sem Java e com saídas gravadas: Java ausente, `.jar` ausente ou com outro digest, tempo esgotado, saída cortada ou desconhecida, propriedade que não existe, pergunta sem propriedade, universo vazio, fila não vazia, outra propriedade violada, guarda com nome errado, manifesto de outro modelo ou de outra configuração, e arquivo de passos antigo (MQ-17 e MQ-18) |
| Q2B-16 | **Compatibilidade.** Nada em `src/`, na wheel ou na suíte base usa Java, TLC ou Z3. Um teste confere que a wheel não traz `.tla`, e outro, que a suíte base passa sem Java |
| Q2B-17 | **Medidas na PR:** tempo do job a frio e com o `.jar` em cache, tempo e memória por pergunta, estados, transições, e o tempo da repetição no journal separado do TLC. Com isso, o mantenedor fixa o orçamento |

**Contraexemplos da Q2B-13:**

| Guarda | Método | Motivo com a guarda | Sem a guarda |
| --- | --- | --- | --- |
| Geração no início | `begin_attempt` | geração | Quebra IQ-03 |
| Tentativa no início | `begin_attempt` | tentativa | Quebra IQ-02 |
| Recurso no início | `begin_attempt` | recurso | Quebra IQ-04 |
| Geração no fechamento | `release` | Só diz que não fechou (Q2-11) | Quebra IQ-03 |
| Tentativa no fechamento | `release` | Só diz que não fechou (Q2-11) | Quebra IQ-04 |
| Recurso na reserva | `reserve` | recurso | O índice único recusa; nada é gravado |
| Recurso na reabertura | `reopen` | recurso | O índice único recusa; nada é gravado |
| Revisão | `settle` | revisão | Quebra IQ-05 |
| Chamada única | `begin_call` | já conhecida | Quebra IQ-08 |

**Rastreio:** IQ-01 a 05, 07, 08 e 10; CQ-01 a 07, 17, 19, 21 e 22; QS-05, 06, 07, 10, 11, 13, 15, 17, 19 e 20; MQ-01, 02, 06, 07, 11, 13, 16, 17 e 18.

**Não objetivos:** mudar ou retirar `explore`, `kernel_model.py` ou as cenas de `test_kernel_orders.py`; Z3; autorização, Orca ou publicação; redução de simetria; traduzir código para TLA+.

### Mutações do Q2-B

Uma por vez, em cópia descartável. As do modelo são configurações do próprio gate.

| # | Mutação | Tem de falhar |
| --- | --- | --- |
| 1 | Tirar cada guarda do modelo (MQ-01, 02, 06, 07 e 16) | Dez violam a propriedade-alvo; `last_attempt` e `reopen_attempt`, só em par. As três que não violam sozinhas têm a justificativa da Q2-08 |
| 2 | Tirar `another_if_unsent` | A testemunha da outra chamada |
| 3 | Tirar de `journal.py`, na cópia, cada uma das nove guardas da tabela de contraexemplos | Q2B-12 e Q2B-13 |
| 4 | Um evento de domínio repetir uma tentativa incerta | Q2B-05 |
| 5 | Tirar um repouso da lista declarada | O invariante de repouso |
| 6 | O runner aceitar só o código de saída | Universo vazio e pergunta sem propriedade |
| 7 | Tratar tempo esgotado, ferramenta ausente ou saída cortada como `approved`, e como `violated` | Q2B-15 |
| 8 | Contar outra propriedade violada como a pedida; aceitar uma violação temporal numa pergunta com mais de uma propriedade; dar `inconclusive` à violação da única pedida | Q2B-07 |
| 9 | Rodar uma testemunha com `VIEW` | O teste de uma testemunha que só o rótulo distingue |
| 10 | Mudar o `.tla` sem gerar os passos | A suíte base |
| 11 | Tirar, trocar e repetir um passo do arquivo; gravar o evento com o nome do ator | A igualdade no gate; tirado ou trocado, também Q2B-12. O nome do ator, o teste que troca A com B |
| 12 | Comparar os grafos só pela contagem | Q2B-10 |
| 13 | Tirar o `ASSUME` | O teste da guarda com nome errado |
| 14 | O job aceitar um `.jar` com outro digest | Q2B-15 |
| 15 | O manifesto não mudar com o modelo ou a configuração | Q2B-15 |

### Quando parar

- O journal diverge de um passo do TLC, sem mutação: relate a sequência. Não ajuste o modelo. Um defeito do produto vai em PR própria.
- Os dois grafos diferem e a diferença não se explica pelo contrato.
- O job passa de 10 min ou de 2 GB, ou a release da 1.7.4 deixa de ter o digest esperado.
- O runner passa de 250 linhas, ou um módulo de `src/` precisa mudar.

### Condição de saída

Os dezessete requisitos com evidência no commit integrado, as mutações detectadas pelo Arquiteto por conta própria e o gate verde. No merge, a D-SEP3-12 passa a valer por inteiro.

### Limites a declarar na PR

Os do §4 continuam. O modelo em TLA+ e o de Python são do mesmo autor e têm a mesma abstração: a igualdade confere a escrita. O TLC identifica estados por uma impressão digital de 64 bits; a chance de colisão que ele informa vai no manifesto (Q2B-09).

## 4B. Lote Q2-C: retirar o que ficou em dobro

**Título da PR:** `refactor(qualification): the model of the kernel is only in TLA+`

**Base:** `main@62c77c0` ou posterior, com esta revisão. **Protótipo:** [`prototipo-q2c.patch`](prototipo-q2c.patch), descartável. Onde diferirem, vale o que está aqui.

### O que o protótipo mostrou, sobre `62c77c0`

| Pergunta | Resposta |
| --- | --- |
| Algum consumidor de `explore` fica sem substituto? | Não. As cenas usavam só os 284 estados projetados que o modelo alcança. O conjunto que sai dos passos do TLC é o mesmo |
| O que se perde com a comparação dos dois grafos? | Era ela que acusava uma restrição `Edge` que cortasse ou calasse uma transição. O TLC conta as que gera: impressas mais uma, a do estado inicial, é o número dele. Vale nas cinco configurações testadas (inteiro com duas e três gerações, duas guardas e um par). Cortar ou calar uma quebra a conta |
| E um erro no próprio modelo? | Oito erros plantados em `Kernel.tla`, com os passos gravados de novo, foram todos achados. Sete, pelos passos no journal e pelas contagens fixas. Um, o de quem recusa e não passa a fechar, **só pelas contagens**: por isso elas não podem sair |
| Os invariantes em Python continuam conferidos? | Só com uma conferência nova. O de IQ-07 deixaria de ter um caso que o viola |
| Quanto muda? | `sawe.qualification` cai de 427 para 348 linhas. O gate cai de 139 para 122 testes, e de 3 min 15 s para 1 min 6 s aqui |

A suíte passou, com 5.076 aprovados antes dos dois testes novos do `interleave`, e o gate também, com 122.

### Requisitos

| ID | Exigido |
| --- | --- |
| Q2C-01 | **Sai de `sawe.qualification`:** `explore`, `_key`, `_written`, o que só eles usam e as menções na docstring e em `__all__`. **Fica, sem mudança de comportamento:** `Table`, `compare`, `Report`, `digest`, `Stage` e `interleave`, salvo a Q2C-06 |
| Q2C-02 | **Sai dos testes:** `moves`, `_actor` e `GUARDS` de `tests/kernel_model.py`, `tests/test_kernel_model.py`, `native`, `exact` e `compared` de `tests/test_kernel_formal.py`, e os testes que só tratam de `explore`. Nenhuma função de transição em Python fica. **Fica em `kernel_model.py`:** `State`, `Actor`, a projeção, `BEGUN`, `HOLDS`, os nomes dos invariantes e a conferência deles |
| Q2C-03 | **Estados aceitos pelas cenas.** `reached()` sai dos passos de `kernel_steps.json` com três gerações (o antes e o depois de cada um). A PR mostra, no commit anterior à retirada, que o conjunto é igual ao de `explore`: 284 estados |
| Q2C-04 | **O grafo é inteiro, sem o segundo modelo.** Toda vez que o grafo é lido, as transições impressas mais uma são as que o TLC diz ter gerado, e os estados de origem são os distintos que ele conta. Com duas e três gerações, sem mutação, ficam fixos: 1.574 e 4.144 estados, 8.767 e 22.966 transições diferentes |
| Q2C-05 | **Os invariantes em Python.** São eles que julgam o que o journal mostrou nas cenas. Cada um é falso no último estado do contraexemplo do TLC para a sua guarda ou o seu par, também `receipt` e os dois pares, e verdadeiro em todos os estados do grafo inteiro, também no inicial. Os nomes das guardas passam a ser lidos de `Kernel.tla`, para que uma guarda nova sem teste continue sendo acusada |
| Q2C-06 | **Duas correções em `interleave`,** da revisão da #129. O motivo de tempo total é o de antes da espera por quem não saiu: essa espera não o acrescenta. Uma corrotina devolvida por quem confere ou por um ator é fechada. O veredito não muda em nenhum dos dois casos. Cada uma com um teste que falha no código de hoje |
| Q2C-07 | **Destino de cada teste retirado,** numa tabela na PR: requisito, teste antigo, teste que o substitui ou por que deixa de se aplicar. Os do Q2-08, Q2-09 e Q2-14 têm substituto em `test_kernel_formal.py`; a tabela diz qual |
| Q2C-08 | **Documentos.** `current.md` deixa de descrever `explore` e a comparação dos dois grafos. O nome e a docstring de `test_exploration.py` passam a dizer o que ele testa, que é só a intercalação |
| Q2C-09 | **Não mudam:** `Kernel.tla`, `Domain.tla`, `tlc.py`, `kernel_steps.json` (byte a byte), os passos no journal, as cenas, o job da CI, `sawe.journal` e a superfície pública |

**Rastreio:** D-SEP3-13; QS-05, 10, 12, 13, 17 e 19; Q2-01, Q2-02 e Q2-07A deixam de se aplicar, e Q2-04 a Q2-07 ficam só para `interleave`.

### Mutações do Q2-C

Uma por vez, em cópia descartável. As de modelo gravam os passos de novo antes de rodar, como faria quem se enganasse.

| # | Mutação | Tem de falhar |
| --- | --- | --- |
| 1 | `Edge` calar uma transição; `Edge` cortar uma | Q2C-04 |
| 2 | No modelo: quem recusa volta a estar livre em vez de fechar | As contagens fixas |
| 3 | No modelo: a escrita não envelhece o que outro leu; `observe` também não; `take` com outra geração; sem a recusa do concorrente; sem `observe` | O journal e as contagens |
| 4 | Trocar por `True` cada conferência de `INVARIANTS` | Q2C-05 |
| 5 | Tirar estados de `reached()` | As cenas |
| 6 | Acrescentar uma guarda a `Kernel.tla` sem teste | O teste das guardas |
| 7 | Desfazer cada correção do `interleave` | Q2C-06 |
| 8 | De `journal.py`: geração, revisão e recurso, e as mutações das cenas (13 e as da Q2-12, no §4) | Os passos e as cenas, como hoje |

### Quando parar

- Um consumidor de `explore` não tem substituto: ele fica congelado, com motivo, recorte e data de revisão.
- Uma mutação do Q2-A que não é do mecanismo retirado deixa de ser detectada.
- `Kernel.tla`, `tlc.py`, os passos ou um módulo fora de `sawe.qualification` precisam mudar.

### Limites a declarar na PR

Não há mais um segundo texto do modelo. A igualdade dos dois grafos foi provada em `62c77c0` e vale para aquele `Kernel.tla`. Uma mudança futura nele é conferida pelos invariantes, testemunhas, contagens e journal, e quem muda as contagens fixas tem de explicar por quê.

## 4C. Lote Q2-D: piloto de tabelas em JSONC

**Depende de:** Q2-C integrado (`4372572`). **Decisões:** D-SEP3-16 a D-SEP3-20.

**Entrega:** as tabelas S e H da reconciliação escritas em JSONC, um leitor pequeno nos testes e dois esquemas. Nada em `src/`, no journal, nas regras ou na superfície pública.

### O que foi conferido, sobre `4372572`

Os documentos e os esquemas saíram da proposta do mantenedor. O leitor, de 87 linhas, os testes e a migração são do Arquiteto e estão em [`prototipo-q2d.patch`](prototipo-q2d.patch). O código da proposta foi só lido, não executado.

| Pergunta | Resposta |
| --- | --- |
| S e H cabem sem mudar nada? | Sim: 72 e 8 casos comparados um a um com o JSON antigo, na mesma ordem, com contagens por linha e identidades iguais |
| Alimentam os testes de verdade? | Sim. S e H saíram de `tables.json`, e a suíte inteira passa: 5.170 passaram e 124 puladas. Só mudou o digest fixado desse arquivo |
| Quanto custa? | 0,04 s para ler e validar as duas, mais 0,08 s para importar `jsonschema`; testes novos, 1,2 s; suíte, mediana de três, 98,0 s sem o piloto e 99,7 s com ele (+1,8%). `jsonschema` traz mais quatro pacotes (cinco antes do Python 3.13), um deles com código nativo (`rpds-py`), só no ambiente de desenvolvimento |

**O que a proposta precisa corrigir:**

| Achado | Correção |
| --- | --- |
| Os padrões dos esquemas terminam em `$`. Em Python, ele aceita uma quebra de linha no fim: um `id` `"S\n"` passa | Terminar com `(?![\s\S])`, que vale igual em Python e em JavaScript |
| Um documento muito aninhado não tem limite de profundidade: o leitor de JSON do Python levanta `RecursionError`, que não é um erro de documento | Limite de profundidade conferido antes da leitura |
| Meio par substituto (`"\ud800"`) passa na leitura e só falha depois, na `Table` | Recusar na leitura |
| O leitor não sabe que tabela pediu: um documento válido de H no lugar do de S só é notado mais adiante | Quem lê diz o `id` que espera |
| Trocar o código de uma linha passa no esquema e na cobertura | É esperado. Quem acusa são a identidade fixada e a paridade com o CLIPS, e os dois são obrigatórios |
| Ordenar as dimensões por nome muda a ordem dos casos sem necessidade | Manter a ordem do documento. A identidade já não depende dela |

**O que o protótipo achou depois,** com documentos dentro de 256 KiB:

| Achado | Correção |
| --- | --- |
| Conferir cada chave contra todas as outras: 24 mil chaves num objeto levam 6 s | Procurar a repetida no objeto que se monta |
| Uma string que não fecha, cheia de aspas com escape, é procurada de novo a partir de cada aspa: 60 KiB levam 12 s | Reconhecer a string aberta como um pedaço só, até o fim |
| `uniqueItems` compara todos os valores entre si quando os tipos se misturam, mesmo acima do limite de 256: 6 mil valores levam 3,5 s | Pedir `uniqueItems` só com até 256 valores (`if`/`then`). Acima disso, o limite já recusa |
| O limite de 10.000 linhas nunca é atingido: a menor linha possível tem 36 bytes, e 256 KiB acabam antes | Tirar o limite de linhas. O de bytes já o contém |
| O teste da forma, feito só com o esquema genérico, passa mesmo se quem lê esquecer esse esquema | Um caso que só o genérico recusa, lido pelo caminho de S e H |
| Um arquivo de esquema que falta virava erro do documento, porque era aberto dentro do mesmo `try` (achado na revisão da [#134](https://github.com/A11yDevs/sawe/pull/134)) | Carregar os esquemas antes. O `OSError` só é do documento quando é ele que não abre |

### Requisitos

| ID | Exigido |
| --- | --- |
| Q2D-01 | **Leitor,** no suporte de testes, até 120 linhas. UTF-8 sem BOM, JSON com `//` e `/* */`. Os comentários são reconhecidos fora das strings e trocados por espaços, com as quebras de linha preservadas, para que o erro diga a linha certa. Recusa: chave repetida, também escrita com escape; vírgula final; comentário aberto; texto depois do fim; `NaN`, infinito, número com fração ou expoente, `-0` e inteiro fora de ±(2^53−1); meio par substituto |
| Q2D-02 | **Limites:** 256 KiB, 32 níveis, 16 dimensões e 256 valores por dimensão; os dois primeiros no leitor, os outros no esquema. Passar de um é o mesmo erro dos outros. Dentro de 256 KiB, a leitura termina num tempo proporcional ao tamanho |
| Q2D-03 | **Um tipo de erro só,** com o documento, o lugar e o motivo. Arquivo que não abre é o mesmo erro. Nenhum outro escapa ao ler um documento, e ninguém o transforma em aprovação nem volta ao JSON antigo |
| Q2D-04 | **Esquemas** no draft 2020-12, conferidos pela meta-schema, sem rede: um genérico, da forma, e um do dono, com as dimensões e o vocabulário de S e de H. Um documento passa pelos dois. Um esquema errado é defeito do repositório: o erro dele aparece como é, também se o arquivo dele faltar. As dimensões aparecem nos dois lugares de propósito: um valor que faltasse no documento inteiro não seria notado pela cobertura |
| Q2D-05 | **Compilação** para a `Table` que já existe, sem outra representação nem linguagem de expressões. `id` e `when` não podem estar em `says`. A ordem das linhas é a do documento |
| Q2D-06 | **Paridade.** As identidades de hoje ficam fixadas no teste, por inteiro: S `399a6b2ce738529a7044a3ef74012c3e9694f2dbfd304368681909d728735212` e H `71bbc5341fb1c24758c75779f4432036d1084c586a89a58e98a0e7ad87c2512c`. Os 80 casos são comparados com o JSON antigo num commit anterior à migração, e a paridade com o CLIPS continua verde |
| Q2D-07 | **Uma fonte só.** `source` e `host` saem de `tables.json`. `operation` e `coverage` ficam: as contagens continuam escritas fora do documento que julgam. O digest de `tables.json` fixado em `test_planning_ir.py` muda uma vez, por esta decisão, e a PR diz isso |
| Q2D-08 | **Tipos.** `false`, `0`, nulo, `"false"` e `"unknown"` ficam diferentes da leitura até a decisão |
| Q2D-09 | **Identidade.** Comentário e ordem das chaves mudam só o hash do arquivo. Trocar uma decisão ou a ordem das linhas muda a da tabela |
| Q2D-10 | **Dependência.** `jsonschema>=4.18,<5` só no extra `dev`. A wheel instalada funciona sem ele, e um teste confere que nada em `src/` ou `examples/` o importa nem lê JSONC |
| Q2D-11 | **Uso.** Um trecho curto: editar uma linha, conferir o documento e reproduzir uma lacuna. O esquema é ligado ao editor pela configuração dele, não por uma chave no documento |
| Q2D-12 | **Medidas,** em três execuções de cada: leitura e validação, abaixo de 1 s; testes novos, abaixo de 2 s; suíte, com até 5% a mais na mediana, ou a explicação |

**Mutações:** MQ-19 a MQ-22, e uma para cada correção das duas tabelas acima, menos a do limite de linhas.

**Parar se** S ou H não couber sem mudar uma decisão, se a migração deixar duas cópias editáveis, ou se for preciso mudar `src/`.

**Fora:** as outras seis tabelas, `first`, G sem dimensões declaradas (candidata seguinte), perguntas ao TLC, políticas Rego, PDDL, regras CLIPS e qualquer execução a partir de JSONC.

## 5. Lote Q3-A: as fronteiras com o Orca e com o GitHub

**Depende de:** Q2-D integrado (`4c6a577`). **Decisões:** D-SEP3-7, 12, 16 e 21, esta proposta aqui e ratificada no merge da [#136](https://github.com/A11yDevs/sawe/pull/136). **Cobre:** CQ-08 a 16, 18 e 20; a parte de integração do CQ-17; IQ-06 e 09; MQ-03, 04, 05 e 08; QS-07 e 08.

**Entrega:** só testes. As fronteiras do despacho e da publicação ganham tabelas e uma conferência em cada ponto em que o código real espera por alguém. Nada em `src/` muda.

### A ideia: um ponto é uma pergunta a alguém

A autorização pode vencer, e uma chamada pode falhar, sempre que o SAWE pergunta algo a quem está fora: Orca, GitHub, agente, credencial, conexão ou arquivo do journal. O harness embrulha esses transportes, conta as perguntas do código real e repete a execução uma vez para cada uma. Numa série, a autorização vence no fim da pergunta *n*. Na outra, a pergunta *n* falha. Uma pergunta nova no código vira um caso novo, sem ninguém o escrever.

### O que o protótipo mostrou, sobre `61e86b0`

[`prototipo-q3a.patch`](prototipo-q3a.patch): 16 testes, 15 s num processo só, sem mudança em `src/`. **Nenhum defeito do produto foi achado.**

| Pergunta | Resposta |
| --- | --- |
| O que se confere antes do despacho | Terminal, 9 casos; modelo, 18. Iguais às tabelas |
| O que uma recusa do `worker-start` prova | 216 casos, com o programa saindo com 0 e com 1. Só `ok` e `effectsApplied` iguais ao `false` do JSON, no lugar certo, dão `not_committed` |
| A autorização vence em cada ponto do despacho | 16 pontos sem propósito, 43 com propósito. Nunca inicia depois de vencer |
| E da publicação | 21 pontos. Antes da conexão, nada é reservado. Depois da reserva, a chamada fica como não enviada. Depois do envio, a resposta ou a dúvida é gravada |
| Cada pergunta falha, com um texto marcado | Nenhum segundo início ou envio num pedido posterior, salvo se está provado que o primeiro não saiu. O texto não chega ao arquivo do journal |
| Dois publicam ao mesmo tempo | 42 ordens. No máximo um envio. Se a autorização de um vence depois da reserva, o outro ainda publica |
| V/Q, M e G | 216, 36 e 1.296 casos, por `compare` |
| Recorte do F03 | 1.944 casos de um parecer publicado, contra duas tabelas escritas a partir do contrato |

Das 25 mutações, 23 foram acusadas. As duas que sobraram têm uma segunda guarda, que faz o mesmo:

- **Pedir de novo depois de uma dúvida, em `Publishing._call`:** `begin_call` ainda recusa. Essa guarda é do núcleo e já tem a sua mutação no Q2-B.
- **Tratar edição desconhecida também como não editada, no F03:** a regra do desconhecido ainda conclui. Trocando as duas regras, é acusada.

### Decisão proposta: sem modelo novo em TLA+ neste lote

**D-SEP3-21.** O plano previa que a autorização que vence e a resposta que se perde fossem candidatas a um modelo de integração. O protótipo mostra que não é preciso:

- **Uma requisição é uma sequência só,** sem laço nem escolha. O que varia é em que ponto o tempo vence ou alguém falha, e o código real passa por todos eles.
- **O que é concorrente já está no modelo do núcleo:** a chamada única, a dúvida que não se repete e a não enviada que admite outra (`Kernel.tla`, CQ-17).
- Um modelo novo descreveria o mesmo roteiro com outras palavras e precisaria ser mantido igual ao código.

O TLC continua o verificador oficial dos modelos de transição, e o gate não muda. A decisão reabre se uma fronteira passar a repetir pedidos, a ter dois atores que dividem estado fora do journal, ou a prometer progresso.

### Requisitos

| ID | Exigido |
| --- | --- |
| Q3A-01 | **Tabelas das fronteiras,** uma para cada pergunta: terminal e Run (CQ-09 e 10), modelo listado (CQ-10 e 11) e resposta do `worker-start` (CQ-12 e 13). São escritas a partir dos requisitos B-02 a B-07 da 1.2.0, no teste, em Python. O JSONC só chega a outras tabelas se o mantenedor aprovar o piloto |
| Q3A-02 | **Resposta do `worker-start`** pelos dois caminhos do código: o programa que sai com 0 e o que sai com outro código. O estado conferido é o que ficou no journal, da operação e da tentativa |
| Q3A-03 | **Pontos.** Todo transporte externo e toda abertura do journal são contados. Uma pergunta feita dentro de outra é da mesma. O teste confere que cada tipo de pergunta aparece na sequência, para que um transporte não embrulhado não passe despercebido |
| Q3A-04 | **Autorização que vence em cada ponto** (CQ-08, 14 e 15; IQ-06), no despacho sem propósito, no despacho com propósito e na publicação, com resposta e com resposta perdida. Nada é iniciado nem enviado depois. O fim de cada ponto é conferido, não só o conjunto deles: antes da última conexão, nada reservado; depois da reserva, não enviada; e a credencial não é pedida se já venceu na reserva |
| Q3A-05 | **Falha em cada ponto** (CQ-16, 18 e 20; IQ-02, 08 e 09), nos mesmos três casos. O que não se leu nunca vira fato positivo. Um pedido posterior só inicia ou envia se está provado que o primeiro não saiu |
| Q3A-06 | **Texto externo.** Cada falha traz uma marca que não parece credencial, porque o que parece já é apagado por outra regra. A marca não está em nenhum arquivo do journal, nem no `-wal`, e o motivo aparece na resposta. O texto em observações é a M-1, da PR C, e fica fora |
| Q3A-07 | **Dois publicadores** (CQ-17), pela intercalação, com o `Publishing` real: no máximo um envio em qualquer ordem, com a autorização de um valendo e vencendo. Há testemunhas: cada um publica em alguma ordem, e o segundo publica depois de uma chamada não enviada |
| Q3A-08 | **Paridade** de V/Q, M e G por `compare`, com cada caso identificado também pela chamada, como na Q1-08. Os testes antigos só saem se os novos acusarem as mesmas mutações |
| Q3A-09 | **Recorte do F03:** realização, referência e aplicabilidade de um parecer publicado, com as dimensões declaradas e as tabelas escritas a partir do [contrato](../../architecture/f03-expected-effect-contracts.md), sem copiar as regras CLIPS |
| Q3A-10 | **Rastreio:** uma tabela curta liga cada CQ de 08 a 18 e o 20 ao teste que o confere, novo ou já existente. Os testes atuais desses cenários ficam |
| Q3A-11 | **Nada real:** nenhum worker, GitHub, credencial ou espera. O tempo é o que o teste diz |
| Q3A-12 | **Medidas** em três execuções: testes novos, até 20 s num processo; suíte, com até 10% a mais na mediana, ou a explicação |

### Mutações do Q3-A

| Onde | Mutação | Quem acusa |
| --- | --- | --- |
| `preflight.start` | Não olhar a validade antes do início | Q3A-04 |
| `_recheck`, nos dois despachos | Não olhar a validade na rechecagem | Q3A-04, pelo fim esperado |
| `Publishing._execute` | Não olhar depois de conectar; e, em outra, depois de reservar | Q3A-04, pelo fim de cada ponto |
| `ReviewTransport` | Não perguntar `proceed` por último | Q3A-04 |
| `_untouched` | `ok` ou `effectsApplied` comparados com `==`; nulo aceito | Q3A-02 |
| `terminal` e `model` | Não lido como recusa, ou como certo; agy tratado como lista completa | Q3A-01 |
| `coordination.attempt` | Gravar o texto da falha do início ou da rechecagem; gravar como não iniciado o que falhou | Q3A-05 e 06 |
| `Publishing` | Gravar o texto do envio; não gravar a dúvida | Q3A-05 e 06 |
| V/Q, M e G | Trocar o resultado de uma linha | Q3A-08 |
| Regras do F03 | Não verificado como realizado; edição desconhecida como não editada, trocando as duas regras | Q3A-09 |

### Quando parar

- Se um ponto mostrar um defeito real, ele vai para uma PR própria, com o caso que o mostra. Nada em `src/` muda aqui.
- Se a sequência de perguntas mudar de uma execução para outra, sem mudança no código.

### O que o Q3-A não prova

- **O intervalo entre a última conferência e o envio** não tem pergunta nenhuma. A autorização pode vencer ali, e nenhum teste local o fecha.
- **O que o Orca e o GitHub fazem de verdade.** O que se confere é o que o SAWE faz com cada resposta.
- **Duas falhas na mesma requisição,** salvo a autorização que vence com a resposta perdida.
- **A PR mudar entre a última leitura e o envio.** O parecer sai preso ao commit que julgou.
- **As outras fronteiras:** registro, reconciliação e recuperação têm as suas tabelas, já cobertas no Q1.

## 5A. Lote Q3-B: outro domínio, página de uso e saída

**Depende do** Q3-A, integrado (`c6d036d`). **Cobre:** QS-09, QS-14 e QS-16 (saída). O CQ-22 já é exercitado em `tests/test_kernel_orders.py` desde o Q2-A, e fica.

**Entrega:** um teste novo do exemplo documental, com tabelas próprias, e uma página de uso. Nada em `src/`, em `examples/`, em `Kernel.tla` nem no runner do TLC muda. Se for preciso mudar o mecanismo para o documental entrar, o QS-09 falhou, e isso é o achado.

### O que o protótipo mostrou, sobre `4b99a60`

[`prototipo-q3b.patch`](prototipo-q3b.patch): 7 testes, 12 s num processo só. **O documental entrou sem mudar o mecanismo, e nenhum defeito do produto foi achado.** O `look` real do exemplo, com as regras CLIPS dele, é comparado a cinco tabelas:

| Tabela | Pergunta | Casos |
| --- | --- | --- |
| `MADE` | Quem fez o artefato: execução registrada, produtor declarado e recibo | 30 |
| `DONE` | O que foi feito: efeito pedido, inteireza e texto da estrutura | 16 |
| `OF` | É da revisão que foi pedida? | 9 |
| `STILL` | As duas revisões, a da fonte e a da estrutura, ainda são as de agora? | 9 |
| `LOOKED` | O que se procurou: existe, não existe ou não pôde ser lido | 3 |

As três primeiras são combinadas em 4.320 casos, por `compare`, com a fonte de agora igual à pedida: a estrutura de agora já varia com o texto de `DONE`. À parte, cada caso de `OF` é combinado com cada um de `STILL`, em 81 casos, e é ali que a fonte de agora muda ou deixa de ser conhecida. Assim o tempo não triplica. As 22 mutações tentadas, 18 nas regras do exemplo e 4 na projeção dos fatos, foram acusadas.

A wheel de `4b99a60` foi construída duas vezes, com um só SHA-256, e passou nas cinco checagens. Isso mostra que o caminho da saída funciona. Não substitui a wheel do commit integrado.

### Requisitos

| ID | Exigido |
| --- | --- |
| Q3B-01 | **Tabelas próprias do documental,** as cinco acima, no teste e em Python. São escritas a partir de `EFFECTS`, do C22 e do PR18-01, sem copiar `documents.clp`. Cada uma passa por `Table.check`, com o número de casos fixado |
| Q3B-02 | **Paridade** por `compare` com o `look` real: atribuição, realização, referência e aplicabilidade nos 4.320 casos de `MADE`, `DONE` e `OF`; referência e aplicabilidade nos 81 de `OF` com `STILL`, em que a fonte e a estrutura de agora variam, cada uma, entre igual, outra e desconhecida. O que não pôde ser lido nunca vira ausência |
| Q3B-03 | **Um artefato que não diz de que revisão é,** em cada um dos dois campos, tem referência desconhecida, e não falsa |
| Q3B-04 | **O mecanismo não muda** (QS-09). O diff contra a base do lote não toca `src/`, `examples/`, `tests/formal/` nem os testes do mecanismo. Os testes do CQ-22 e os do documental ficam |
| Q3B-05 | **Página de uso** (QS-14), em `docs/architecture/qualificacao.md`, com até 120 linhas: acrescentar um caso a uma tabela; acrescentar uma cena concorrente; mudar o modelo e regravar os passos; repetir um contraexemplo de tabela, de cena e do TLC; e o que cada resultado (`approved`, `violated`, `inconclusive`) permite dizer. Exemplos curtos, sobre arquivos que existem |
| Q3B-06 | **Cada comando da página é executado** antes da entrega, e o relatório traz a saída. O contraexemplo é produzido de propósito, em cópia descartável. O que `current.md` já explica é ligado, e não repetido |
| Q3B-07 | **`current.md`** diz o que a qualificação cobre agora e o que não cobre, com as fronteiras do Q3-A e o documental, e aponta para a página. A frase que deixa as fronteiras para o Q3 sai |
| Q3B-08 | **Tabela de saída** neste documento: cada QS, IQ, CQ e MQ com o teste ou a evidência que o prova, conferido na base do lote. O que não tiver evidência aparece como tal |
| Q3B-09 | **Medidas** em três execuções: testes novos, até 15 s num processo; suíte, com até 10% a mais na mediana, ou a explicação |

### Mutações do Q3-B

| Onde | Mutação | Quem acusa |
| --- | --- | --- |
| `documents.clp`, recibo | Aceitar recibo de outra mão, de outro artefato ou de outros bytes; associado como confirmado | Q3B-02 |
| `documents.clp`, conteúdo | Não olhar a inteireza; texto desconhecido como igual ou como diferente; `written` pedir o texto; `faithful` não pedir | Q3B-02 |
| `documents.clp`, revisão | Na pedida e na de agora, conferir só a fonte ou só a estrutura; trocar a revisão pedida pela de agora, e o contrário; desconhecida como atual ou como histórica | Q3B-02, sem depender do Q3B-03 |
| `documents.clp`, leitura | Não lido como ausente | Q3B-02, pela tabela `LOOKED` |
| `look` | Comparar com outra estrutura; dar às regras a fonte pedida como se fosse a de agora; tirar a execução do que o artefato diz; aceitar o recibo sem olhar o que ele diz | Q3B-02 |
| Tabelas | Trocar o resultado de uma linha | Q3B-02 |

### Quando parar

- Se for preciso mudar `src/`, `examples/`, o modelo ou o runner.
- Se um caso mostrar um defeito real do exemplo ou do núcleo. Ele vai para uma PR própria.
- Se um requisito da SEP ficar sem evidência na tabela de saída. Quem decide o que fazer é o mantenedor.

### O que o Q3-B não prova

- **Que qualquer domínio cabe no mecanismo.** São dois domínios, e o segundo é um exemplo.
- **Tudo combinado com tudo.** A fonte de agora só varia nos 81 casos. Quem fez o artefato e o que foi feito não são cruzados com ela.
- **A leitura da pasta.** As tabelas partem do que já foi lido. A leitura é dos testes de `test_documents.py`.

### Tabela de saída

Conferida em `73c9aa3`, a base do lote, com os arquivos desta PR (Q3B-08). Em negrito, o arquivo em `tests/`, sem o `test_` do começo. **Conferido com** diz a mutação que fez falhar um dos testes citados, uma por vez, em cópia descartável: 53 mutações distintas. "O próprio teste" é uma contraprova permanente, que já traz a mutação. Os mesmos testes passam no commit integrado, `451dc01` ([§5B](#5b-saída-da-sep)).

A evidência do QS-16 é a saída, no [§5B](#5b-saída-da-sep). A do QS-11 é lida com as D-SEP3-22 e 23.

| Requisito | Evidência | Conferido com | Tem evidência? |
| --- | --- | --- | --- |
| QS-01 | §7 e [comentário de entrada na #125](https://github.com/A11yDevs/sawe/issues/125#issuecomment-8097713129) | — | sim |
| QS-02 | **packaging** `test_q1_11_nothing_that_runs_imports_the_qualification`, `test_the_kernel_has_no_words_of_a_domain` | `coordination` importa a qualificação | sim |
| QS-03 | **qualification** `test_q1_03_what_is_wrong_with_a_table_is_told`, `test_q1_14_more_combinations_than_the_limit_are_no_approval` | acima do limite aprova | sim |
| QS-04 | **packaging** `test_rules_only_conclude`, `test_dependencies_point_to_the_kernel` | outro módulo do núcleo importa `clips` | sim |
| QS-05 | **kernel_formal** `test_q2b_03_the_model_keeps_its_properties_and_each_one_is_broken_by_some_mutation`, `test_q2c_04_the_graph_is_whole`. Só com `SAWE_REQUIRE_TLC=1`: job `formal` | — | sim |
| QS-06 | **qualification** `test_q1_05_each_case_is_answered_once_and_no_other_is` | um caso não pedido é aceito | sim |
| QS-07 | As linhas IQ e CQ abaixo, e **boundaries** `test_q3a_10_each_scenario_has_a_test_that_is_there`. Duas conexões: **kernel_orders** e **kernel_steps** | — | sim |
| QS-08 | **decision_tables** `test_q1_07_there_are_eight`, **boundaries_tables** `test_q3a_09_the_judgement_of_a_review_is_the_one_of_its_tables` | — | sim |
| QS-09 | Software: **reconciliation_parity**, **recovery**; fronteira do Orca: **boundaries**; documental: **documents_table**, sem mudar `src/` (Q3B-04) | — | sim |
| QS-10 | Projeção: **kernel_steps** `test_q2_10a_a_projection_that_lacks_something_is_found`; paridade: **reconciliation_parity**; transição: **kernel_steps**; concorrência: **kernel_orders**; integração: **boundaries**. Mutações: esta tabela e as das PRs | — | sim |
| QS-11 | **qualification** `test_q1_06_the_identity_is_of_the_dimensions_the_rows_and_the_precedence`, **tlc** `test_q2b_09_the_manifest_says_of_what_the_answer_is`, `test_q2b_09_nothing_of_the_machine_is_kept`. Sem segredo nem saída externa real: **boundaries** `test_q3a_05_whatever_is_not_answered_is_no_start`, `test_q3a_05_whatever_is_not_answered_is_no_publication`, `test_q3a_06_what_orca_says_as_it_refuses_a_start_is_told_and_not_kept` | gravar a mensagem da falha, no início e no envio | sim, com as D-SEP3-22 e 23: a matriz e o TLC levam a identidade; `compare` e `interleave` não precisam dela |
| QS-12 | **public_surface** `test_sp01_page_tables_match_json`, **planning_ir** `test_s3a_11_the_rules_and_tables_of_the_earlier_slices_are_main_s`, `test_s3a_08_the_three_stable_cases_are_their_golden_bytes`, **journal** `test_another_structure_is_refused_whatever_its_version`; workflow Compatibility | uma regra de reconciliação muda | sim |
| QS-13 | §7 e as medidas de cada PR; limites de `interleave`, de `Table.check` e de cada pergunta ao TLC; na CI, `formal` em 10 min (**tlc** `test_q2b_14_the_job_asks_it_of_every_push_with_the_jar_that_is_pinned`) e `tests` em 15 min, fixado depois da baseline: em 12 execuções verdes, a mais longa levou 445 s | — | sim |
| QS-14 | [qualificacao.md](../../architecture/qualificacao.md), com cada comando executado (Q3B-06) | — | sim |
| QS-15 | **tlc** `test_q2b_14_the_job_asks_it_of_every_push_with_the_jar_that_is_pinned`, `test_q2b_14_the_gate_is_skipped_only_when_it_is_not_required` | o job não exige o TLC | sim |
| QS-16 | Entrada: [comentário na #125](https://github.com/A11yDevs/sawe/issues/125#issuecomment-8097713129). Saída: [§5B](#5b-saída-da-sep) | — | sim |
| QS-17 | **kernel_formal** `test_q2b_03_the_model_keeps_its_properties_and_each_one_is_broken_by_some_mutation`, `test_q2b_04_what_is_admissible_does_happen`, **kernel_steps** `test_q2_10_the_real_one_ends_each_step_where_the_model_does`, **kernel_formal** `test_q2b_13_the_journal_refuses_the_counterexample_of_each_guard_and_does_it_without_it` | — | sim |
| QS-18 | [verificacao/](verificacao/README.md), com os scripts e os resultados. Não roda na CI | — | sim |
| QS-19 | **tlc** `test_q2b_16_the_wheel_has_no_model_and_nothing_that_runs_knows_the_tools`, `test_q2b_16_the_base_suite_needs_no_java` | um módulo de `src/` cita o TLC | sim |
| QS-20 | §1A; D-SEP3-12 e D-SEP3-15 na [SEP](../../architecture/sep/sep-0003-qualificacao-simbolica.md#9-decisões) | — | sim |
| QS-21 | **declared_tables** `test_q2d_01_what_is_no_document_is_refused`, `test_q2d_10_a_schema_is_checked_and_nothing_is_fetched`, `test_q2d_04_both_schemas_are_asked` | — | sim |
| QS-22 | **declared_tables** `test_q2d_06_the_tables_are_the_ones_that_there_were`, **reconciliation_parity** `test_s1b2_24_each_single_reading_is_its_row_of_table_s`, `test_s1b2_24_every_operation_is_its_row_of_tables_o_and_h` | — | sim |
| QS-23 | **packaging** `test_q2d_10_nothing_that_runs_reads_a_table_in_jsonc_nor_needs_what_checks_one`; custo na PR [#135](https://github.com/A11yDevs/sawe/pull/135) | `jsonschema` em execução | sim |
| QS-24 | **declared_tables** `test_q2d_06_the_tables_are_the_ones_that_there_were`, `test_q2d_09_a_comment_and_the_order_of_the_keys_are_of_the_file_and_not_of_the_table`, `test_mq_21_another_answer_is_another_table_and_the_form_does_not_see_it` | a identidade sem as linhas | sim |

| Invariante | Teste que falha sem ele | Conferido com |
| --- | --- | --- |
| IQ-01 | **kernel_formal** `test_q2b_03_the_model_keeps_its_properties_and_each_one_is_broken_by_some_mutation`, **kernel_orders** `test_q2_12_two_people_decide_on_an_uncertain_attempt`, **recovery** `test_s1b3_05_recover_receipt_refuses_and_writes_nothing`, **reconciliation_parity** `test_s1b2_24_every_operation_is_its_row_of_tables_o_and_h` | sem a guarda de revisão; execução desconhecida tida como encerrada |
| IQ-02 | **kernel_formal** `test_q2b_03_the_model_keeps_its_properties_and_each_one_is_broken_by_some_mutation`, **kernel_steps** `test_q2_10_the_real_one_ends_each_step_where_the_model_does` | sem a guarda da tentativa anterior |
| IQ-03 | **kernel_formal** `test_q2b_03_the_model_keeps_its_properties_and_each_one_is_broken_by_some_mutation`, **kernel_orders** `test_q2_12_who_asked_and_who_closes_and_reopens`, **kernel_steps** `test_q2_10_the_real_one_ends_each_step_where_the_model_does` | sem a geração no início; sem a geração no fechamento |
| IQ-04 | **kernel_formal** `test_q2b_03_the_model_keeps_its_properties_and_each_one_is_broken_by_some_mutation`, **kernel_steps** `test_q2_10_the_real_one_ends_each_step_where_the_model_does`, **before_dispatch** `test_R124_12_an_uncertain_attempt_that_is_reopened_ends_as_it_was_proven` | fechar sem olhar a tentativa; reabrir uma incerta |
| IQ-05 | **kernel_formal** `test_q2b_03_the_model_keeps_its_properties_and_each_one_is_broken_by_some_mutation`, **kernel_orders** `test_q2_12_two_people_decide_on_an_uncertain_attempt`, **kernel_steps** `test_q2_10_the_real_one_ends_each_step_where_the_model_does` | sem a guarda de revisão; uma observação conta como geração nova |
| IQ-06 | **boundaries** `test_q3a_04_wherever_it_expires_nothing_is_started_after_it`, `test_q3a_04_wherever_it_expires_nothing_is_sent_after_it` | sem conferir a validade ao iniciar; nem depois de reservar a chamada |
| IQ-07 | **kernel_formal** `test_q2b_03_the_model_keeps_its_properties_and_each_one_is_broken_by_some_mutation`, **boundaries** `test_q3a_02_what_a_start_that_failed_leaves` | 0 como `false` |
| IQ-08 | **kernel_formal** `test_q2b_03_the_model_keeps_its_properties_and_each_one_is_broken_by_some_mutation`, **kernel_orders** `test_q2_12_two_calls_for_one_effect`, **boundaries** `test_q3a_07_of_two_that_publish_in_any_order_one_is_sent` | outra chamada depois de uma em dúvida |
| IQ-09 | **boundaries** `test_q3a_05_whatever_is_not_answered_is_no_start`, `test_q3a_05_whatever_is_not_answered_is_no_publication` | gravar a mensagem da falha, no despacho; e na publicação |
| IQ-10 | **kernel_formal** `test_q2b_05_a_domain_that_repeats_an_uncertain_attempt_is_found` | o próprio teste: um domínio repete uma tentativa incerta |

| Cenário | Teste que falha sem ele | Conferido com |
| --- | --- | --- |
| CQ-01 | **kernel_orders** `test_q2_12_who_asked_and_who_closes_and_reopens` | iniciar duas vezes |
| CQ-02 | **kernel_orders** `test_q2_12_who_asked_and_who_closes_and_reopens`, `test_q2_13_without_its_guard_a_reservation_is_taken_from_whoever_has_it` | sem a geração no início |
| CQ-03 | **kernel_steps** `test_q2_10_the_real_one_ends_each_step_where_the_model_does`, **kernel_orders** `test_q2_13_without_its_guard_a_reservation_is_taken_from_whoever_has_it` | fechar sem olhar a tentativa |
| CQ-04 | **kernel_orders** `test_q2_12_who_asked_and_who_closes_and_reopens`, **kernel_steps** `test_q2_10_the_real_one_ends_each_step_where_the_model_does` | iniciar o que já foi fechado |
| CQ-05 | **kernel_orders** `test_q2_12_who_asked_and_who_closes_and_reopens`, **kernel_steps** `test_q2_10_the_real_one_ends_each_step_where_the_model_does` | sem a geração no fechamento |
| CQ-06 | **kernel_steps** `test_q2_10_the_real_one_ends_each_step_where_the_model_does` | uma observação conta como geração nova |
| CQ-07 | **kernel_steps** `test_q2_10_the_real_one_ends_each_step_where_the_model_does`, **kernel_orders** `test_q2_12_two_people_decide_on_an_uncertain_attempt`, **before_dispatch** `test_R124_12_an_uncertain_attempt_that_is_reopened_ends_as_it_was_proven` | reabrir uma incerta |
| CQ-08 | **boundaries** `test_q3a_04_wherever_it_expires_nothing_is_started_after_it` | sem conferir a validade ao iniciar |
| CQ-09 | **boundaries** `test_q3a_01_whether_the_terminal_is_of_the_run_of_the_task`, **before_dispatch** `test_B02_a_terminal_of_another_run_dispatches_nothing_and_nothing_is_recorded` | a tarefa sempre é do Run |
| CQ-10 | **boundaries** `test_q3a_01_whether_the_terminal_is_of_the_run_of_the_task`, `test_q3a_01_whether_the_agent_lists_the_model`, `test_q3a_05_whatever_is_not_answered_is_no_start` | Run não lido recusa; lista de modelos não lida recusa |
| CQ-11 | **boundaries** `test_q3a_01_whether_the_agent_lists_the_model` | a lista do agy como completa |
| CQ-12 | **boundaries** `test_q3a_02_what_a_start_that_failed_leaves` | a recusa provada como dúvida |
| CQ-13 | **boundaries** `test_q3a_02_what_a_start_that_failed_leaves`, `test_q3a_02_what_is_no_refusal_proves_nothing` | 0 como `false` |
| CQ-14 | **boundaries** `test_q3a_04_wherever_it_expires_nothing_is_sent_after_it` | sem conferir a validade depois de conectar |
| CQ-15 | **boundaries** `test_q3a_04_wherever_it_expires_nothing_is_sent_after_it` | sem conferir a validade depois de reservar |
| CQ-16 | **boundaries** `test_q3a_04_wherever_it_expires_nothing_is_sent_after_it`, `test_q3a_05_whatever_is_not_answered_is_no_publication` | resposta perdida como não enviada |
| CQ-17 | **kernel_orders** `test_q2_12_two_calls_for_one_effect`, **boundaries** `test_q3a_07_of_two_that_publish_in_any_order_one_is_sent` | nenhuma outra depois de uma não enviada |
| CQ-18 | **boundaries** `test_q3a_05_whatever_is_not_answered_is_no_start`, `test_q3a_05_whatever_is_not_answered_is_no_publication` | gravar a mensagem da falha, no despacho; e na publicação |
| CQ-19 | **kernel_orders** `test_q2_12_two_people_decide_on_an_uncertain_attempt`, **recovery** `test_s1b3_05_recover_receipt_refuses_and_writes_nothing` | sem a guarda de revisão |
| CQ-20 | **boundaries** `test_q3a_05_whatever_is_not_answered_is_no_start`, `test_q3a_05_whatever_is_not_answered_is_no_publication`, **boundaries_tables** `test_q3a_09_the_judgement_of_a_review_is_the_one_of_its_tables` | Run não lido recusa; fato não lido não impede publicar; edição desconhecida como não editada |
| CQ-21 | **kernel_orders** `test_q2_12_who_asked_and_who_closes_and_reopens`, `test_q2_13_without_its_guard_a_reservation_is_taken_from_whoever_has_it` | sem a geração no início |
| CQ-22 | **kernel_orders** `test_q2_12_the_retry_of_the_documents`, **documents** `test_R124_15_a_retry_is_of_what_it_reopened` | a repetição não diz a sua geração |

| Mutação | Teste que falha sem ele | Conferido com |
| --- | --- | --- |
| MQ-01 | **kernel_orders** `test_q2_12_who_asked_and_who_closes_and_reopens`, `test_q2_12_the_retry_of_the_documents`, **kernel_formal** `test_q2b_13_the_journal_refuses_the_counterexample_of_each_guard_and_does_it_without_it` | ela mesma |
| MQ-02 | **kernel_orders** `test_q2_13_without_its_guard_a_reservation_is_taken_from_whoever_has_it` | o próprio teste troca `release` pela leitura fora da transação |
| MQ-03 | **reconciliation_parity** `test_s1b2_24_each_single_reading_is_its_row_of_table_s`, `test_s1b2_24_every_operation_is_its_row_of_tables_o_and_h`, **boundaries** `test_q3a_05_whatever_is_not_answered_is_no_start` | ela mesma, na tabela O; ela mesma, na S |
| MQ-04 | **boundaries** `test_q3a_04_wherever_it_expires_nothing_is_sent_after_it` | depois da reserva; depois de conectar |
| MQ-05 | **boundaries** `test_q3a_02_what_a_start_that_failed_leaves` | ela mesma |
| MQ-06 | **kernel_orders** `test_q2_12_two_calls_for_one_effect` | ela mesma |
| MQ-07 | **kernel_orders** `test_q2_12_two_people_decide_on_an_uncertain_attempt`, **recovery** `test_s1b3_05_recover_receipt_refuses_and_writes_nothing`, **kernel_steps** `test_q2_10_without_a_guard_the_real_one_does_otherwise` | sem a guarda de revisão; sem a da tentativa |
| MQ-08 | **boundaries** `test_q3a_05_whatever_is_not_answered_is_no_start`, `test_q3a_06_what_orca_says_as_it_refuses_a_start_is_told_and_not_kept` | ela mesma |
| MQ-09 | **qualification** `test_q1_03_what_is_wrong_with_a_table_is_told`, **decision_tables** `test_q1_07_every_combination_is_of_one_row` | a matriz não acusa a lacuna; uma linha a menos na tabela S |
| MQ-10 | **reconciliation_parity** `test_s1b2_24_each_single_reading_is_its_row_of_table_s`, `test_q1_08_a_rule_that_says_something_else_of_a_reading_is_found`, **recovery** `test_q1_09_a_rule_that_says_something_else_is_found`, **boundaries_tables** `test_q3a_08_a_rule_that_says_something_else_of_an_action_is_found` | ela mesma, na regra S06 |
| MQ-11 | **interleaving** `test_q2_04_a_limit_of_the_orders_is_no_approval`, **tlc** `test_q2b_07_a_search_that_is_not_whole_is_no_approval` | na intercalação; na leitura do TLC |
| MQ-12 | **packaging** `test_dependencies_point_to_the_kernel`, **reconciliation_parity** `test_q1_08_a_rule_that_says_something_else_of_a_reading_is_found` | o núcleo importa um domínio |
| MQ-13 | **kernel_formal** `test_q2b_05_a_domain_that_repeats_an_uncertain_attempt_is_found` | o próprio teste |
| MQ-14 | **qualification** `test_q1_14_a_row_of_false_is_not_the_one_of_0` | ela mesma |
| MQ-15 | **qualification** `test_q1_03_what_is_wrong_with_a_table_is_told` | a linha sombreada não é acusada |
| MQ-16 | **kernel_formal** `test_q2b_03_without_a_guard_its_property_is_broken`, `test_q2b_13_the_journal_refuses_the_counterexample_of_each_guard_and_does_it_without_it` | o journal sem a guarda |
| MQ-17 | **tlc** `test_q2b_07_what_tlc_said_is_read_for_what_it_proves`, `test_q2b_15_no_java_no_time_and_no_answer_are_inconclusive`, `test_q2b_15_another_jar_or_none_is_not_run` | tempo esgotado aprova; universo vazio aprova |
| MQ-18 | **qualification** `test_q1_06_the_identity_is_of_the_dimensions_the_rows_and_the_precedence`, **tlc** `test_q2b_15_a_manifest_of_another_model_or_configuration_is_told`, **kernel_steps** `test_q2b_11_the_steps_are_of_the_model_as_it_is` | a identidade sem as linhas; o modelo muda, e os passos não |
| MQ-19 | **declared_tables** `test_mq_19_what_is_wrong_in_the_rows_is_for_the_table_to_say`, `test_mq_19_a_row_in_the_shade_of_another_is_unreachable` | a matriz não acusa a lacuna; nem a linha sombreada |
| MQ-20 | **declared_tables** `test_mq_20_the_sorts_are_kept_from_the_document_to_the_answer` | `false` lido como 0 |
| MQ-21 | **declared_tables** `test_q2d_06_the_tables_are_the_ones_that_there_were`, `test_mq_21_the_document_of_another_table_is_refused` | outra decisão em S01; o leitor não confere o nome |
| MQ-22 | **declared_tables** `test_q2d_04_both_schemas_are_asked`, `test_q2d_04_what_has_not_the_form_is_refused_by_the_schema_of_every_table` | sem esquema nenhum |

Os testes de **kernel_formal** só rodam com `SAWE_REQUIRE_TLC=1`. Neles, cada propriedade só é aceita se, na mesma execução, uma mutação do modelo a viola.

**Uma observação da conferência.** O modelo nunca pede a reabertura de uma operação incerta, porque ela não é admissível. Por isso, retirar essa recusa do `Journal` não é acusado pelos passos nem pelas cenas, e sim por **before_dispatch** `test_R124_12_an_uncertain_attempt_that_is_reopened_ends_as_it_was_proven`, citado na IQ-04 e no CQ-07.

### A saída da SEP, depois do lote

É do Arquiteto e do mantenedor, e não do Developer. Só começa com a pilha inteira em `main`:

1. A wheel do commit integrado, pelos [scripts de release](../README.md#qualificação-da-wheel), sem publicar.
2. CI, gate formal e Compatibility verdes nesse commit.
3. Os itens da [#125](https://github.com/A11yDevs/sawe/issues/125), reclassificados contra a [entrada](https://github.com/A11yDevs/sawe/issues/125#issuecomment-8097713129). A issue continua aberta, e nenhuma outra é fechada por esta SEP.
4. O mantenedor decide se a SEP está concluída. A PR C só recomeça depois disso.

## 5B. Saída da SEP

Conferida pelo Arquiteto em `main@451dc01`, o merge da [#139](https://github.com/A11yDevs/sawe/pull/139), com todos os lotes integrados. O merge da PR que traz esta seção é a aceitação do mantenedor, pedida no §7 da SEP.

| Evidência | Resultado em `451dc01` |
| --- | --- |
| Suíte, com OPA obrigatório | 5.242 passaram e 124 puladas, em 101 s com quatro processos. As puladas são as perguntas ao TLC, feitas à parte |
| Gate formal, com o TLC 1.7.4 | 130 passaram |
| Políticas | `opa check --strict` limpo; 58 de 58 testes |
| CI e Compatibility | Verdes: `tests` em quatro versões do Python, `formal`, `package` e `compatibility` |
| Wheel | Dois builds, um só SHA-256: `b185c12538bf8e1a2eab347d1492793960c8d1923559900f0aa68c3832405530`. As cinco checagens passaram. Instala só `clipspy` e as dependências dele. É de qualificação: leva a versão 1.1.0 e **não é para publicar** |
| Código em execução | De `92912f3` até aqui, `src/` só ganhou `sawe/qualification/`. Nenhuma regra CLIPS mudou, e o journal segue em `user_version=1` |

Dos vinte e quatro requisitos, todos têm evidência na [tabela de saída](#tabela-de-saída). O QS-16 é a tabela abaixo.

### Itens da #125, na saída

Contra a [classificação da entrada](https://github.com/A11yDevs/sawe/issues/125#issuecomment-8097713129). Esta SEP não fecha nenhuma issue.

| Item | Na saída | Por quê |
| --- | --- | --- |
| #114, #115, #116, #117 e #118 | mantido | Em `main` desde as PRs A e B. Faltam release e uso real. Os testes delas passam, e o código delas não mudou nesta SEP |
| #119 e #120 | mantido, suspenso | São a PR C, não iniciada. Nada do que ela mexe mudou de lugar |
| M-1 | mantido, primeiro item da PR C | Pela leitura, `track` ainda pode gravar o texto de uma falha do `gh` ou do Orca. A [#138](https://github.com/A11yDevs/sawe/pull/138) tira as credenciais reconhecíveis do texto do `gh`, e não impede a gravação |
| M-2 (a) | **atendido** | Sem repassar a geração de `submit` a `attempt`, nove testes falham, em `test_kernel_orders.py`, `test_boundaries.py` e `test_before_dispatch.py` |
| M-2 (b) | mantido, na PR C | `grants settle` sem filtrar credenciais: a suíte inteira ainda passa com essa mutação |
| M-3 | mantido, na PR C | O formato do journal não mudou, então nada entrou no gate desta SEP |
| M-4 | a rever com o mantenedor | Comando novo de autorização, fora da SEP |
| M-5 | a rever com o mantenedor | A mensagem de `reopen` continua a mesma. O modelo do núcleo não cria recuperação para esse estado |

A [#103](https://github.com/A11yDevs/sawe/issues/103) segue separada.

### Depois da conclusão

A PR C só recomeça quando o mantenedor pedir a retomada, pelos passos do §7 da [#125](https://github.com/A11yDevs/sawe/issues/125). Versão, teste real e publicação da 1.2.0 continuam decisões dele.

## 6. Rastreio

| Requisitos da SEP | Lote |
| --- | --- |
| QS-01, QS-16 (entrada) | Q0: §7 e [comentário na #125](https://github.com/A11yDevs/sawe/issues/125#issuecomment-8097713129) |
| QS-02, QS-03, QS-04, QS-06 (matriz e comparação), QS-08 (cobertura) | Q1 |
| QS-05, QS-06 (sequências), QS-07 (núcleo) | Q2-A, com o explorador em Python. No Q2-B, com o TLC |
| QS-15 (gate formal), QS-17, QS-20 | Q2-B. A viabilidade é do Q0 (§1A) |
| QS-18 | Q0, refeito nesta revisão: [verificacao/](verificacao/README.md) |
| QS-07 (integração), QS-08 (F03 e o resto da paridade) | Q3-A |
| QS-09, QS-14, QS-16 (saída) | Q3-B |
| QS-21 a QS-24 | Q2-D |
| QS-10, QS-11, QS-12, QS-13, QS-15 (gate base), QS-19 | Em todos |

| Invariantes, cenários e mutações | Antes desta revisão | Depois |
| --- | --- | --- |
| IQ-01 a 05, 07, 08 e 10 | Modelo em Python e journal | Modelo em TLA+ e journal (Q2-B) |
| IQ-06 e 09 | Q3 | Q3-A |
| CQ-01 a 07, 17 (no núcleo), 19, 21 e 22 | Q2 | Q2-A, e de novo a partir do TLC no Q2-B |
| CQ-08 a 16, 18 e 20, e a parte de integração do CQ-17 | Q3 | Q3-A |
| MQ-01, 02, 06, 07, 11 e 13 | Q2 | Q2-A. As de modelo e de código, de novo no Q2-B; a MQ-11 vale também para o TLC |
| MQ-03 | Q1 e Q3 | Q1, nas tabelas; Q3-A, nas fronteiras |
| MQ-04, 05 e 08 | Q3 | Q3-A |
| MQ-15 | Q0 | Q0. Sem Z3 no gate, quem a detecta é a enumeração (Q1) |
| MQ-16 | Revisão do Arquiteto | Q2-B, no gate |
| MQ-17 e 18, no resultado externo | Q3, se houvesse | Q2-B, no gate |
| MQ-19 a 22 | Não havia | Q2-D |

## 7. Baseline

Linux, Python 3.13.18, OPA 1.23.2, quatro núcleos. Cobertura aqui é estática: combinações das tabelas, não estados alcançáveis.

| Medida | `main@92912f3` | Com o protótipo |
| --- | --- | --- |
| Suíte, com OPA obrigatório | 4759 passaram, 52 puladas, 85 s | 4819 passaram, 61 puladas, 113 s. As nove a mais dependem do resultado do TLC; passam com `SAWE_TLC` |
| `opa check --strict` e `opa test` | limpo, 58/58 | limpo, 58/58 |
| CI e Compatibility | verdes no merge | não se aplica |

**Para o Q2**, em `b3f7aef`, que tem os mesmos arquivos de `main@f4df25f`: 4.906 passaram e 52 puladas, de 109 a 124 s; Rego 58/58.

**Para o Q2-B**, em `0f6be62`, que tem os mesmos arquivos de `main@1e42d5b`: 5.093 passaram e 52 puladas, em 93 s com quatro processos; Rego 58/58; CI e Compatibility verdes.

**Para o Q2-C**, em `dcdb9a4`, que tem os mesmos arquivos de `main@62c77c0`: 5.152 passaram e 133 puladas; gate formal com 139, em 3 min 15 s num processo só; Rego 58/58; CI e Compatibility verdes.

**Para o Q2-D**, em `4372572`: 5.082 passaram e 124 puladas, em 98 s (mediana de três) com quatro processos; gate formal com 130; Rego 58/58; CI e Compatibility verdes.

**Para o Q3-A**, em `6b4f155`, que tem os mesmos arquivos de código de `main@4c6a577`: 5.180 passaram e 124 puladas, em 97 s (mediana de três) com quatro processos; gate formal com 130; Rego 58/58; CI e Compatibility verdes.

**Para o Q3-B**, em `73c9aa3`, na PR do Q3-A: 5.228 passaram e 124 puladas, em 102 s (mediana de três) com quatro processos; Rego 58/58; CI e Compatibility verdes.

A suíte da base foi rodada em `ccb6fa8`, que tem os mesmos arquivos do merge.

## 8. Gates de cada PR

Os do `AGENTS.md`: a suíte com `SAWE_REQUIRE_OPA=1`, `opa check --strict`, `opa test` e `git diff --check`, com CI e Compatibility verdes. Além deles:

- `git diff --stat main -- src` só mostra `src/sawe/qualification/` (D-SEP3-7);
- as mutações do lote, com o teste que detectou cada uma;
- o tempo da suíte, comparado ao do §7 para o lote;
- a partir do Q2-B, o gate formal verde no commit exato (§4A);
- depois do Q3-B, na saída (§5A), a wheel do commit integrado, pelos [scripts de release](../README.md#qualificação-da-wheel).

## 9. Decisões

As da SEP. D-SEP3-1 a D-SEP3-11 foram ratificadas no merge da [#126](https://github.com/A11yDevs/sawe/pull/126). D-SEP3-12 a D-SEP3-15, no da [#130](https://github.com/A11yDevs/sawe/pull/130). D-SEP3-16 a D-SEP3-20, da segunda emenda, no da [#132](https://github.com/A11yDevs/sawe/pull/132). A D-SEP3-21, no da [#136](https://github.com/A11yDevs/sawe/pull/136). A D-SEP3-22, no da [#139](https://github.com/A11yDevs/sawe/pull/139). A D-SEP3-23 é proposta na saída (§5B), e o merge da PR que a traz a ratifica.

**Aplicar o protótipo do Q3-B:** em `4b99a60`, `git apply docs/specs/sep-0003/prototipo-q3b.patch` e `python -m pytest -q tests/test_documents_table.py`.

**Aplicar o protótipo do Q3-A:** em `61e86b0`, `git apply docs/specs/sep-0003/prototipo-q3a.patch` e `python -m pytest -q tests/test_boundaries.py tests/test_boundaries_tables.py`.

**Aplicar o protótipo do Q2-D:** em `4372572`, `git apply docs/specs/sep-0003/prototipo-q2d.patch`, `python -m pip install '.[dev]'` e a suíte.

**Aplicar o protótipo do Q2-C:** em `62c77c0`, `git apply docs/specs/sep-0003/prototipo-q2c.patch`, a suíte e o gate formal.

**Aplicar o protótipo do Q2:** em `f4df25f`, `git apply docs/specs/sep-0003/prototipo-q2.patch` e `python -m pytest -q tests/test_q2_prototype.py`.

**Aplicar o primeiro protótipo:** em `92912f3`, `git apply docs/specs/sep-0003/prototipo.patch` e `python -m pytest -q tests/test_qualification_prototype.py tests/test_qualification_conformity.py`.
