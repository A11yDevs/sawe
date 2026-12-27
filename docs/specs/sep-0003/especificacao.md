# SEP-0003: especificação dos lotes

**Data:** 26/12/2026. **Autor:** agente Arquiteto. **Destinatários:** mantenedor (decisões, merge) e agente Developer (implementação).

**Base:** `main@92912f3` nos §§ 1, 1A e 3; `main@f4df25f`, com o Q1 integrado, no § 4. **Protótipos:** [`prototipo.patch`](prototipo.patch), sobre a primeira, e [`prototipo-q2.patch`](prototipo-q2.patch), sobre a segunda. São descartáveis: onde diferirem, vale esta especificação.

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

**Recomendação (QS-20, a rever no Q3):**

- **TLC: usar no Q2, sem ser gate.** O Arquiteto o roda na revisão, sobre o modelo versionado. O gate da CI continua sendo o explorador em Python.
- **Z3: não adotar agora.** A maior tabela tem 2.160 combinações, e a enumeração responde em cerca de 0,1 s, dá as contagens e não pede outra ferramenta. Reabrir se aparecer uma tabela que passe do limite da Q1-14 ou uma restrição sobre números.

## 2. Lotes

Uma PR por vez, na ordem. O prompt do seguinte só é escrito depois do merge do anterior. O Q1 está em `main`, pela PR [#127](https://github.com/A11yDevs/sawe/pull/127).

| Lote | Entrega | Cenários e mutações |
| --- | --- | --- |
| **Q1** | Matriz e comparação; cobertura de todas as tabelas; paridade de S, O, H, C e K | MQ-03, 09, 10, 12 e 14 |
| **Q2** | Exploração e intercalação; modelo do núcleo com reserva, geração, tentativa, revisão, recurso e chamada; journal real com duas conexões | CQ-01 a 07, 17, 19, 21 e 22; MQ-01, 02, 06, 07, 11, 13 e, no digest da exploração, 18 |
| **Q3** | Fronteiras do Orca e da publicação; recorte do F03; paridade de V/Q, M e G; exemplo documental por último; página de uso; reconciliação de saída da #125 | CQ-08 a 16, 18 e 20; MQ-04, 05, 08 e 17 e, no resultado externo, 18 |

**MQ-15 e MQ-16** foram feitas no Q0 (§1A). O Arquiteto repete a MQ-16 no modelo do Q2, na revisão, fora da CI. A **MQ-17** é a leitura de um resultado externo, com `unknown`, tempo esgotado, ferramenta ausente e saída ilegível. No Q0, foi testada só à mão. Os testes automáticos dela são do Q3, se um resultado externo for usado como aceite (§5); se nenhum for, o Q3 registra que não se aplica.

**Fora dos três:** a PR C, M-1 a M-5, a #103, mudar um módulo existente de `src/`, versão, release, e tornar TLC ou Z3 obrigatórios.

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

## 4. Lote Q2: requisitos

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

## 5. Lote Q3: o que já se sabe

- **Cada fronteira tem a sua matriz.** Autorização no instante do efeito, terminal e Run, lista de modelos, resposta do `worker-start` e chamada de publicação não entram numa tabela só.
- **Relógio, credencial, transporte e executor** são simulados. Nenhum worker, GitHub ou credencial real.
- **CQ-18** respeita o contrato de cada canal. O texto em observações continua sendo a M-1, da PR C.
- **O documental entra por último**, com uma tabela própria e a intercalação. O diff não pode tocar `sawe.qualification` (QS-09).
- **Resultado externo usado como aceite, no Q2 ou no Q3 (R126-05).** Leva um manifesto: propriedade ou pergunta, ferramenta com versão e digest, modelo ou tabela, configuração, base do código, comando, recorte, hipóteses, limites, o que a ferramenta disse e o veredito. Quem o reaproveita confere essa identidade. Há testes com ferramenta ausente, saída ilegível, tempo esgotado e resultado de outro modelo (MQ-17 e MQ-18). A comparação com a enumeração exige que ela tenha terminado. A falta de uma ferramenta opcional não reprova a CI, e o que ela provaria fica como não provado.
- **TLC ou Z3 numa fronteira** só onde houver uma propriedade que a matriz e a intercalação não confiram. O lote registra a decisão final sobre as duas (QS-20).

## 6. Rastreio

| Requisitos da SEP | Lote |
| --- | --- |
| QS-01, QS-16 (entrada) | Q0: §7 e [comentário na #125](https://github.com/A11yDevs/sawe/issues/125#issuecomment-8097713129) |
| QS-02, QS-03, QS-04, QS-06 (matriz e comparação), QS-08 (cobertura) | Q1 |
| QS-05, QS-06 (sequências), QS-07 (núcleo) | Q2 |
| QS-17, QS-18 | Q0: §1A |
| QS-07 (integração), QS-08 (F03 e o resto da paridade), QS-09, QS-14, QS-16 (saída), QS-20 (decisão final) | Q3 |
| QS-10, QS-11, QS-12, QS-13, QS-15, QS-19 | Em todos |

## 7. Baseline

Linux, Python 3.13.18, OPA 1.23.2, quatro núcleos. Cobertura aqui é estática: combinações das tabelas, não estados alcançáveis.

| Medida | `main@92912f3` | Com o protótipo |
| --- | --- | --- |
| Suíte, com OPA obrigatório | 4759 passaram, 52 puladas, 85 s | 4819 passaram, 61 puladas, 113 s. As nove a mais dependem do resultado do TLC; passam com `SAWE_TLC` |
| `opa check --strict` e `opa test` | limpo, 58/58 | limpo, 58/58 |
| CI e Compatibility | verdes no merge | não se aplica |

**Para o Q2**, em `b3f7aef`, que tem os mesmos arquivos de `main@f4df25f`: 4.906 passaram e 52 puladas, de 109 a 124 s; Rego 58/58.

A suíte da base foi rodada em `ccb6fa8`, que tem os mesmos arquivos do merge.

## 8. Gates de cada PR

Os do `AGENTS.md`: a suíte com `SAWE_REQUIRE_OPA=1`, `opa check --strict`, `opa test` e `git diff --check`, com CI e Compatibility verdes. Além deles:

- `git diff --stat main -- src` só mostra `src/sawe/qualification/` (D-SEP3-7);
- as mutações do lote, com o teste que detectou cada uma;
- o tempo da suíte, comparado ao do §7 para o lote;
- no Q3, a wheel do commit integrado, pelos [scripts de release](../README.md#qualificação-da-wheel).

## 9. Decisões

As da SEP (D-SEP3-1 a D-SEP3-11) são ratificadas pelo mantenedor no merge da PR que traz esta especificação. A D-SEP3-10 e a D-SEP3-11 ratificam a possibilidade, não a ferramenta: a recomendação do §1A é acompanhada no Q2 e decidida no Q3.

**Aplicar o protótipo do Q2:** em `f4df25f`, `git apply docs/specs/sep-0003/prototipo-q2.patch` e `python -m pytest -q tests/test_q2_prototype.py`.

**Aplicar o primeiro protótipo:** em `92912f3`, `git apply docs/specs/sep-0003/prototipo.patch` e `python -m pytest -q tests/test_qualification_prototype.py tests/test_qualification_conformity.py`.
