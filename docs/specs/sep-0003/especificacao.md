# SEP-0003: especificação dos lotes

**Data:** 26/12/2026. **Autor:** agente Arquiteto. **Destinatários:** mantenedor (decisões, merge) e agente Developer (implementação).

**Base:** `main@92912f3`. **Protótipo:** [`prototipo.patch`](prototipo.patch), sobre essa base. É descartável: onde diferir, vale esta especificação.

**Arquitetura, invariantes (IQ), cenários (CQ), requisitos (QS) e mutações (MQ):** na [SEP-0003](../../architecture/sep/sep-0003-qualificacao-simbolica.md). Aqui está só o que cada lote entrega.

## 1. O que o protótipo provou

50 testes novos, cerca de 30 s com três processos. O mecanismo tem 223 linhas, e nenhum módulo existente mudou. A suíte inteira passou com ele (§7).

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

**Transição por transição.** Cada uma das 2.502 transições do modelo foi feita no journal real, a partir de uma cópia do arquivo do estado anterior: todas terminam onde o modelo diz. Sem a guarda de geração, 72 divergem, todas em `begin_refused`. É mais forte do que só pertencer aos estados alcançáveis, e leva 14 s.

### O que ele não prova

- **É um recorte.** Dois atores, três gerações. Não cobre três atores, queda do processo no meio de uma transação nem defeito do SQLite.
- **O modelo não tem** revisão, chamada de publicação nem recurso ocupado. Isso é do Q2.
- **Uma guarda não é exercitada.** `reopen` recusa uma tentativa `started`, mas nenhuma sequência chega a precisar disso enquanto as outras guardas existem. No modelo, a mutação que a retira é equivalente. Só um journal que já sofreu a corrida antiga chega ali (M-5 da #125).
- **As fronteiras do Orca e da publicação** não foram prototipadas. São do Q3.
- **O exemplo documental** entrou pela intercalação. Ele ainda não tem tabela própria.

### Decisão tirada do protótipo

A SEP previa três peças e um harness. O harness genérico, que roda todas as ordens, serviu sem mudança ao núcleo e ao documental. Por isso ele é a quarta peça, **intercalação** (D-SEP3-2).

### Um defeito do protótipo, corrigido

`Table` conferia os valores com o tipo, mas escolhia a linha com a igualdade do Python, em que `False` é `0`. Numa tabela sintética sem a linha do `0`, ela aprovava uma lacuna. O Z3, com a mesma tabela, a acusou. Nenhuma tabela atual mistura os dois valores. O patch já traz a correção e o limite de combinações; ambos são da Q1-14.

## 1A. TLC e Z3

Os modelos, os scripts e os resultados estão em [verificacao/](verificacao/README.md). As ferramentas foram baixadas só para o experimento.

| | TLC, no modelo da geração | Z3, nas tabelas S, O, H, M e C |
| --- | --- | --- |
| Concorda com o Python? | Sim: 1.012 estados nos dois. São dois textos do mesmo autor, com a mesma abstração: a coincidência confere a escrita, não a intenção | Sim: os mesmos achados em 12 tabelas, íntegras e alteradas |
| Mutações | As três guardas retiradas são achadas. A da geração, com os mesmos quatro eventos | Linha tirada, repetida, sobreposta e sombreada |
| No código real | A sequência do TLC é recusada com a guarda e feita sem ela | Não se aplica |
| O que acrescenta | Progresso com hipótese declarada, e acusar um impasse não previsto. O explorador não faz nenhum dos dois | Uma segunda leitura, independente, que confirmou o defeito acima. Um exemplo de caso para cada achado |
| Custo | Menos de 1 s por propriedade; Java e um segundo modelo a manter | Tempo irrelevante nos dois: S, 0,012 s contra 0,002 s da enumeração; O, 0,020 s contra 0,114 s; C, 0,7 s contra 0,02 s. Não dá as contagens por linha, e é mais uma codificação a manter |

**Recomendação (QS-20, a rever no Q3):**

- **TLC: usar no Q2, sem ser gate.** O Arquiteto o roda na revisão, sobre o modelo versionado. O gate da CI continua sendo o explorador em Python.
- **Z3: não adotar agora.** A maior tabela tem 2.160 combinações, e a enumeração responde em cerca de 0,1 s, dá as contagens e não pede outra ferramenta. Reabrir se aparecer uma tabela que passe do limite da Q1-14 ou uma restrição sobre números.

## 2. Lotes

Uma PR por vez, na ordem. O prompt do seguinte só é escrito depois do merge do anterior.

| Lote | Entrega | Cenários e mutações |
| --- | --- | --- |
| **Q1** | Matriz e comparação; cobertura de todas as tabelas; paridade de S, O, H, C e K | MQ-03, 09, 10, 12 e 14 |
| **Q2** | Exploração e intercalação; modelo do núcleo com reserva, geração, tentativa, revisão, recurso e chamada; journal real com duas conexões | CQ-01 a 07, 17, 19, 21 e 22; MQ-01, 02, 06, 07, 11, 13, 16, 17 e 18 |
| **Q3** | Fronteiras do Orca e da publicação; recorte do F03; paridade de V/Q, M e G; exemplo documental por último; página de uso; reconciliação de saída da #125 | CQ-08 a 16, 18 e 20; MQ-04, 05 e 08 |

**Fora dos três:** a PR C, M-1 a M-5, a #103, mudar um módulo existente de `src/`, versão, release, e tornar TLC ou Z3 obrigatórios.

## 3. Lote Q1: requisitos

**Título da PR:** `feat(qualification): one check for every decision table`

| ID | Exigido |
| --- | --- |
| Q1-01 | Subpacote `sawe.qualification`, só com a matriz, a comparação e o resultado. Nada de exploração nem intercalação ainda |
| Q1-02 | `Table(dims, rows, first=False)`: cada combinação é de exatamente uma linha ou, com `first`, da primeira que a aceita |
| Q1-03 | `check` acusa, cada um com teste: lacuna, sobreposição, linha que nada alcança, ID repetido, dimensão vazia ou com valor repetido, e linha que cita dimensão ou valor não declarado |
| Q1-04 | Pedir a linha de um caso fora das dimensões é erro. Um caso sem linha única também |
| Q1-05 | `compare` recebe (caso, esperado, observado) e devolve cada divergência com os três. `false`, `0` e nulo são diferentes, também dentro de listas. Nenhum caso é `inconclusive` |
| Q1-06 | O resultado traz estado (`approved`, `violated` ou `inconclusive`), contagens, violações, motivo e, na matriz, o digest da tabela. O digest muda se mudar uma dimensão, uma linha ou a precedência |
| Q1-07 | Um teste cobre S, O, H, V/Q, C, K, M e G com `Table`, lendo os JSON de hoje. As contagens são 72, 2160, 8, 216, 144, 288, 36 e 1296. A G não declara dimensões: elas são declaradas no teste, à mão, com o sentido de cada uma. Deduzi-las dos casos esconderia um valor que falta em todos |
| Q1-08 | S, O e H usam `Table` e `compare` na paridade com o CLIPS. Continuam os 77.852 casos e as contagens por linha gravadas no JSON |
| Q1-09 | C e K também, com os 144 e 288 casos, juntos e um a um, como hoje |
| Q1-10 | `tests/reconciliation_tables.py` perde `matches` e `check`. A agregação de leituras fica: é do assunto, não do mecanismo |
| Q1-11 | Nenhum módulo de `sawe`, `sawe_dev`, `sawe_orca` ou `examples` importa `sawe.qualification`. Um teste confere, e outro confere que a wheel a contém e que ela não aparece na superfície pública |
| Q1-12 | `current.md` ganha um parágrafo: o que é, que é experimental e que nada em execução a usa |
| Q1-13 | Registra o que o merge desta especificação ratificou: estado da SEP-0003 e das decisões dela, no arquivo e no índice, e as notas "proposta" na SEP-0002 e no roadmap |
| Q1-14 | A escolha da linha distingue `false`, `0` e nulo, como a comparação e a conferência, também dentro de listas. `check` tem um limite de combinações, 100.000 por omissão: acima dele, o resultado é `inconclusive`, sem perder o que já se sabe errado nas linhas. Nada de TLC, Z3, formato de consulta ou ponto de extensão |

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

### Quando parar

- O mecanismo do Q1 passa de 250 linhas: ficou maior do que os consumidores pedem.
- Uma tabela não cabe em `Table` sem mudar o JSON.
- Um módulo existente de `src/` precisa mudar (D-SEP3-7).
- Tabela e regra divergem de verdade: é um defeito, e é relatado, não ajustado.

## 4. Lote Q2: o que já se sabe

- **Modelo.** Parte do protótipo e ganha a revisão (CQ-06, CQ-19), a chamada (CQ-17), o recurso ocupado e a recuperação de recibo. Cada evento é uma transação. As transições são escritas a partir das IQ, não lidas do `Journal`.
- **Ligação entre os dois.** Todo estado visto no journal real tem de estar entre os alcançáveis do modelo. O contrário não é exigido, e o que o real não alcançou é contado e dito.
- **Intercalação.** Um teste próprio prova que ela executa cada ordem uma vez: dois atores de 3 e 4 passos são 35 ordens.
- **Transições.** A conferência transição por transição (§1) entra no lote: o evento, o estado antes e depois, a geração de quem age e o número de inícios.
- **Limites.** 100.000 estados, 50 eventos e 5.000 ordens por cenário, mais um limite de transições e um de tempo total, que o protótipo não tem. Uma violação achada antes de um limite é mantida.
- **Encerrar o harness.** Quando uma ordem viola ou estoura o tempo, o protótipo deixa parados os outros atores, em threads. O Q2 os solta e confere que nenhum ficou.
- **TLC.** O modelo do Q2 é confrontado com um em TLA+, fora da CI, e as sequências dele são repetidas no journal real. Se isso não puder ser feito, fica dito, e o lote não depende disso.
- **Tempo.** É medido, e o orçamento de CI é fixado na PR (QS-13).
- **Compatibilidade (M-3).** Só entra se o formato do journal mudar. Não está previsto.

## 5. Lote Q3: o que já se sabe

- **Cada fronteira tem a sua matriz.** Autorização no instante do efeito, terminal e Run, lista de modelos, resposta do `worker-start` e chamada de publicação não entram numa tabela só.
- **Relógio, credencial, transporte e executor** são simulados. Nenhum worker, GitHub ou credencial real.
- **CQ-18** respeita o contrato de cada canal. O texto em observações continua sendo a M-1, da PR C.
- **O documental entra por último**, com uma tabela própria e a intercalação. O diff não pode tocar `sawe.qualification` (QS-09).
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
| Suíte, com OPA obrigatório | 4759 passaram, 52 puladas, 85 s | 4804 passaram, 57 puladas, 114 s. As cinco a mais são as que repetem as sequências do TLC; passam com `SAWE_TLC` |
| `opa check --strict` e `opa test` | limpo, 58/58 | limpo, 58/58 |
| CI e Compatibility | verdes no merge | não se aplica |

A suíte da base foi rodada em `ccb6fa8`, que tem os mesmos arquivos do merge.

## 8. Gates de cada PR

Os do `AGENTS.md`: a suíte com `SAWE_REQUIRE_OPA=1`, `opa check --strict`, `opa test` e `git diff --check`, com CI e Compatibility verdes. Além deles:

- `git diff --stat main -- src` só mostra `src/sawe/qualification/` (D-SEP3-7);
- as mutações do lote, com o teste que detectou cada uma;
- o tempo da suíte, comparado ao do §7;
- no Q3, a wheel do commit integrado, pelos [scripts de release](../README.md#qualificação-da-wheel).

## 9. Decisões

As da SEP (D-SEP3-1 a D-SEP3-11) são ratificadas pelo mantenedor no merge da PR que traz esta especificação. A D-SEP3-10 e a D-SEP3-11 ratificam a possibilidade, não a ferramenta: a recomendação do §1A é acompanhada no Q2 e decidida no Q3.

**Aplicar o protótipo:** em `92912f3`, `git apply docs/specs/sep-0003/prototipo.patch` e `python -m pytest -q tests/test_qualification_prototype.py tests/test_qualification_conformity.py`.
