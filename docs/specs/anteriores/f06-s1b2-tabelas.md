# SAWE — S-1b2: matriz de cenários e tabelas de situação (normativas)

> **Registro histórico.** Implementada na [#80](https://github.com/A11yDevs/sawe/pull/80) e publicada na `v0.9.0`. O texto é o entregue ao Developer: branches, commits de base e "propostas" são os daquele dia. O estado vigente está em [current.md](../../architecture/current.md). Pastas `sawe-*/`, `prototipo/` e arquivos `sawe-*` citados não estão no repositório.

**Data:** 20/12/2026. **Autor:** agente Arquiteto. **Complementa:** `sawe-s1b2-especificacao-reconciliacao-com-escrita-2026-12-20.md` (seção 5).
**Arquivos de referência:**
- `prototipo/sawe-s1b2-tabelas-2026-12-20.json`, legível por máquina, é o oráculo;
- `prototipo/table.py` confere cobertura e exclusividade;
- `prototipo/reconciliation.clp` e `prototipo/orca_reconciliation.clp` são os módulos CLIPS;
- `prototipo/parity.py` faz a paridade exaustiva.

O mantenedor escolheu este caminho em 20/12/2026: matriz, tabela simbólica e CLIPS antes do despacho.

## 1. Como as peças se encaixam

```
journal + leituras do observador
        │  (Python) projeção P: cada dimensão calculada por uma regra única
        ▼
fatos tipados: operation, reading, orca-end
        │  (CLIPS) sawe.reconciliation (tabelas S e O) + sawe_orca.reconciliation (tabela H)
        ▼
conclusões: source-verdict, outcome, settle — cada uma com o ID da linha da tabela
        │  (Python) settle: journal.mark(..., revision=...) dentro de uma transação
        ▼
journal (worker_completed, ou failed pela H03), evento com linha, versões e digest das regras
```

O que **não** vai para o CLIPS fica fora porque depende de leitura ou de transação: a leitura das fontes, a identidade calculada a partir do journal, a conferência de revisão na transação e a escrita. Isso é o mesmo que o F03 já faz: Python normaliza, o CLIPS conclui e Python grava.

## 2. Vocabulário e tabelas

Toda combinação de valores de cada tabela cai em **exatamente uma** linha. Isso foi conferido mecanicamente por `table.py`: S tem 72 combinações, H tem 8 e O tem 2160. As linhas `impossible` existem para que a cobertura seja total: elas marcam combinações que a projeção não pode produzir. Se o CLIPS concluir uma delas, nada é gravado, e o caso é um defeito da projeção, com teste próprio.

### Tabela S · leitura de uma fonte

Dimensões: `identity` ∈ {match, conflict, unknown}; `complete` ∈ {true, false}; `current` ∈ {true, false, unknown}; `worker` ∈ {queued, running, ended, unknown}

| Linha | Quando | verdict | code | Combinações |
| --- | --- | --- | --- | --- |
| S01 | `identity` = conflict | `reason` | `execution_identity_conflict` | 24 |
| S02 | `identity` = unknown | `reason` | `execution_identity_unknown` | 24 |
| S03 | `identity` = match; `complete` = false; `current` = unknown | `reason` | `execution_incomplete` | 4 |
| S04 | `identity` = match; `complete` = false; `current` ∈ {true, false} | `impossible` | `current is computed only of a complete reading` | 8 |
| S05 | `identity` = match; `complete` = true; `current` = unknown | `reason` | `freshness_unknown` | 4 |
| S06 | `identity` = match; `complete` = true; `current` = false | `reason` | `source_stale` | 4 |
| S07 | `identity` = match; `complete` = true; `current` = true | `attributed` | — | 4 |

Total: 72 combinações, cada uma em exatamente uma linha.

### Tabela H · regra do host Orca (D-R3)

Dimensões: `followed` ∈ {true, false}; `claim` ∈ {succeeded, failed, cancelled, other}

| Linha | Quando | override | Combinações |
| --- | --- | --- | --- |
| H01 | `followed` = true | `none` | 4 |
| H02 | `followed` = false; `claim` ∈ {succeeded, other} | `none` | 2 |
| H03 | `followed` = false; `claim` ∈ {failed, cancelled} | `failed` | 2 |

Total: 8 combinações, cada uma em exatamente uma linha.

### Tabela O · operação

Dimensões: `state` ∈ {intended, submitted, uncertain, worker_completed, terminal}; `identity` ∈ {attempt_receipt, registered, none}; `revision_changed` ∈ {false, true}; `observer` ∈ {readings, unobserved, invalid}; `reasons` ∈ {false, true}; `said` ∈ {none, queued, running, ended, unknown, mixed}; `host_override` ∈ {none, failed}

| Linha | Quando | outcome | code | writes | Combinações |
| --- | --- | --- | --- | --- | --- |
| O01 | `state` = terminal | `not_active` | — | — | 432 |
| O02 | `state` = intended | `identity_unknown` | `execution_identity_unknown` | — | 432 |
| O03 | `state` = worker_completed | `already_ended` | — | — | 432 |
| O04 | `state` ∈ {submitted, uncertain}; `identity` = none | `identity_unknown` | `execution_identity_unknown` | — | 288 |
| O05 | `state` ∈ {submitted, uncertain}; `identity` ∈ {attempt_receipt, registered}; `revision_changed` = true | `journal_changed` | `journal_changed` | — | 288 |
| O06 | `state` ∈ {submitted, uncertain}; `identity` ∈ {attempt_receipt, registered}; `revision_changed` = false; `observer` = unobserved | `abstain` | `execution_unobserved` | — | 96 |
| O07 | `state` ∈ {submitted, uncertain}; `identity` ∈ {attempt_receipt, registered}; `revision_changed` = false; `observer` = invalid | `abstain` | `invalid_reading` | — | 96 |
| O08 | `state` ∈ {submitted, uncertain}; `identity` ∈ {attempt_receipt, registered}; `revision_changed` = false; `observer` = readings; `reasons` = true | `abstain` | `source_reasons` | — | 48 |
| O09 | `state` ∈ {submitted, uncertain}; `identity` ∈ {attempt_receipt, registered}; `revision_changed` = false; `observer` = readings; `reasons` = false; `said` = none | `impossible` | `readings without a reason have an attributed source` | — | 8 |
| O10 | `state` ∈ {submitted, uncertain}; `identity` ∈ {attempt_receipt, registered}; `revision_changed` = false; `observer` = readings; `reasons` = false; `said` = mixed | `abstain` | `executions_disagree` | — | 8 |
| O11 | `state` ∈ {submitted, uncertain}; `identity` ∈ {attempt_receipt, registered}; `revision_changed` = false; `observer` = readings; `reasons` = false; `said` ∈ {queued, running} | `wait` | `execution_running` | — | 16 |
| O12 | `state` ∈ {submitted, uncertain}; `identity` ∈ {attempt_receipt, registered}; `revision_changed` = false; `observer` = readings; `reasons` = false; `said` = unknown | `abstain` | `execution_unknown` | — | 8 |
| O13 | `state` ∈ {submitted, uncertain}; `identity` ∈ {attempt_receipt, registered}; `revision_changed` = false; `observer` = readings; `reasons` = false; `said` = ended; `host_override` = none | `end_observed` | — | `worker_completed` | 4 |
| O14 | `state` ∈ {submitted, uncertain}; `identity` ∈ {attempt_receipt, registered}; `revision_changed` = false; `observer` = readings; `reasons` = false; `said` = ended; `host_override` = failed | `end_observed` | `host_override` | `failed` | 4 |

Total: 2160 combinações, cada uma em exatamente uma linha.
### Tabela W · mapeamento do observador Orca (Python, `sawe_orca`)

Não vai ao CLIPS: é normalização da fonte, como as outras de `sawe_orca.orca`.

| Linha | `liveness` | `state` do Orca | `worker_status` | `claim` (fato da H) |
| --- | --- | --- | --- | --- |
| W01 | `exited` | `succeeded`, `failed` ou `cancelled` | `ended` | o próprio `state` |
| W02 | `live` ou `running` | qualquer um | `running` | `other` |
| W03 | qualquer outro (`unverifiable`, ausente, `exited` com estado não terminal) | qualquer um | `unknown` | `other` |

## 3. Projeção P: de onde vem cada fato (Python)

Cada dimensão tem uma regra única. Os testes P01 a P10 conferem cada uma isoladamente, sem CLIPS.

| ID | Fato | Regra |
| --- | --- | --- |
| P01 | `operation.state` | O estado do journal, relido por `journal.current`. `committed`, `failed`, `not_committed` e `abandoned` viram `terminal`. |
| P02 | `operation.identity` = `attempt_receipt` | `stateful_observation.identity` encontra a tentativa atual: existe, não há tentativa posterior, tem recibo, o estado não é `intended` e há `dispatch_id`. |
| P03 | `operation.identity` = `registered` (D-R2) | Sem linhas em `attempts`, `attempt == 0`, `origin == "external"`, `dispatch_id` presente e estado diferente de `intended`. |
| P04 | `operation.identity` = `none` | Qualquer outro caso. O observador não é chamado. |
| P05 | `operation.revision-changed` | A revisão de `journal.current` lida antes da primeira chamada ao observador é diferente da lida depois da segunda. A janela entre essa releitura e a escrita é coberta pela transação (X01). |
| P06 | `operation.observer` | `unobserved`: a primeira chamada devolveu `None`, `[]` ou levantou exceção. `invalid`: alguma das duas leituras foi recusada pela validação da S-1b1 (`type`, `contradiction`, `duplicate_source`). `readings`: os demais casos. |
| P07 | `reading.identity` | Comparação de `IDENTITY` da S-1b1 com o esperado. `conflict` se algum campo não nulo difere; `unknown` se algum campo é nulo; `match` se nenhum dos dois. **Na operação registrada**, o esperado de `attempt_id` e `attempt_number` é nulo: nulo ali é `match`, e um valor é `conflict`. |
| P08 | `reading.complete` | `complete` da primeira leitura. |
| P09 | `reading.current` | `unknown` se a revisão é nula, se a leitura não é completa ou se a fonte não está na segunda leitura (ou se a segunda não pôde ser usada). `true` se a segunda tem a mesma revisão e é completa. `false` nos outros casos. É a fórmula de `assess` da S-1b1. |
| P10 | `orca-end.followed` / `.claim` | `sawe_dev.operations.is_followed(record)` e a coluna `claim` da tabela W, da primeira leitura. Só o host Orca cria esse fato. |

**X01 · guarda transacional (fora das tabelas).** `settle` chama `journal.mark(..., revision=<P05, a primeira>)`. Se algo foi gravado da operação desde então, `StaleError` vira `journal_changed` e não há nova tentativa. É a única decisão que não está no CLIPS, porque só a transação pode tomá-la.

## 4. Matriz de cenários

Cada cenário é uma história concreta de journal e fontes, e diz o caminho de linhas esperado. Cada um vira um teste (`test_c01_*` a `test_c22_*`) que confere a linha concluída, a escrita e os eventos.

| ID | Cenário (história) | Fatos projetados | Linhas | Escrita |
| --- | --- | --- | --- | --- |
| C01 | Despacho normal, recibo `d1`, worker vivo | `submitted`, `attempt_receipt`, W02 | S07 → O11 | nenhuma (`wait`) |
| C02 | Despacho acompanhado, `exited`/`succeeded` | W01, `followed` | S07 → O13 (H01) | `worker_completed` |
| C03 | Legado não acompanhado, `exited`/`failed` | W01, não acompanhado, `failed` | S07 → H03 → O14 | `failed` |
| C04 | Legado não acompanhado, `exited`/`succeeded` | W01, `succeeded` | S07 → O13 (H02) | `worker_completed` |
| C05 | Acompanhado, `exited`/`cancelled` | W01, `followed` | S07 → O13 (H01) | `worker_completed` |
| C06 | **RC-1:** tentativa 1 `d1`, `failed`, `reopen`, tentativa 2 com timeout depois do início | `uncertain`, `none` | O04 | nenhuma; observador não chamado; barreira mantida |
| C07 | **RC-2:** `intended` depois de `reopen`, `dispatch_id` antigo | `intended` | O02 | nenhuma; o laço continua |
| C08 | Recibo gravado, depois `uncertain` (interrupção ou `bind_expectation` falhou), `exited` | `uncertain`, `attempt_receipt` | S07 → O13 | `worker_completed` |
| C09 | Operação registrada (`operation register`), `exited` | `submitted`, `registered` | S07 → O13 | `worker_completed` |
| C10 | Operação registrada; a leitura nomeia uma tentativa | P07 `conflict` | S01 → O08 | nenhuma |
| C11 | O Orca responde outro dispatch, run ou task | `conflict` | S01 → O08 | nenhuma (`orca` como hoje) |
| C12 | `OrcaError` ou dispatch não encontrado | `unobserved` | O06 | nenhuma |
| C13 | `exited` com estado não terminal | W03 | S07 → O12 | nenhuma |
| C14 | `track` grava entre as duas leituras | `revision-changed` | O05 | nenhuma |
| C15 | `track` grava entre o julgamento e a escrita | O13 e depois X01 | O13 → X01 | nenhuma (`journal_changed`) |
| C16 | Segundo `reconcile` depois do C02 | `worker_completed` | O03 | nenhuma; observador não chamado; nenhum evento |
| C17 | Orca muda de `live` para `exited` entre as duas leituras | P09 `false` | S06 → O08 | nenhuma |
| C18 | Operação terminal | `terminal` | O01 | nenhuma |
| C19 | Duas fontes (fixture documental): `ended`/`ended`; `ended`/obsoleta; `ended`/`running` | — | O13; S06 → O08; O10 | só o primeiro grava |
| C20 | Observador devolve leitura malformada | `invalid` | O07 | nenhuma |
| C21 | `--dry-run` do C02 | igual ao C02 | O13 | nenhuma; `would_reconcile` |
| C22 | Dois `reconcile` concorrentes no C02 | — | O13 e (O05, X01 ou O03) | exatamente uma |

**Cobertura exigida:** cada linha de S, H e O que não é `impossible` aparece em pelo menos um cenário ou num teste de tabela. S02, S03 e S05 não precisam de cenário de Orca e são cobertas pelo teste de paridade e por leituras de fixture. As linhas `impossible` (S04, O09 e a recusa de estado do host) são cobertas pela paridade, e cada uma tem um teste que mostra que a projeção não a produz.

## 5. Módulos CLIPS

- **`sawe.reconciliation` versão 1** (`src/sawe/reconciliation/rules/reconciliation.clp`). Tabelas S e O.
  - Entra: `operation`, `reading` e o ponto de extensão `host-settles`.
  - Sai: `source-verdict`, `outcome` e `settle`, cada um com `row`.
  - Só admite `failed` vindo de um host. Qualquer outro estado pedido dá `impossible`, sem `settle`.
  - Não nomeia domínio nem executor.
- **`sawe_orca.reconciliation` versão 1** (`src/sawe_orca/rules/reconciliation.clp`). Tabela H.
  - Entra `orca-end`, e o módulo usa `end-observed` do núcleo.
  - Carregado depois do núcleo.
- **Paridade.** `prototipo/parity.py` roda a tabela inteira contra os dois módulos. São as 72 leituras isoladas e as 2160 combinações de operação, com todas as leituras únicas e todos os pares de leituras possíveis onde a operação é lida, e com e sem fatos do host: 77.852 casos, em lotes de 400 operações por execução (o lote mostra que nada de uma operação vaza para outra). Mais o host adversário, que pede `committed` e não leva a nada. Neste ambiente, cerca de 14 s no total e 2,3 ms por execução com uma operação.
- **Mutações conferidas no protótipo** (a paridade detectou todas):
  - O13 sem excluir o host (duas conclusões);
  - unanimidade removida;
  - O04 sem `uncertain`;
  - S07 aceitando frescor desconhecido;
  - host autorizado a pedir qualquer estado.
- **Rastreio.** O evento gravado por `settle` traz a linha (`O13`/`O14` e `H03` quando houver), `trace.rules` (versões) e `trace.digest` de `Conclusions`, além da evidência já prevista. Assim se sabe que regra, em que versão, autorizou cada escrita.
- **Defeito a mais encontrado ao montar a tabela (RC-4, inferido do código, gravidade baixa).** O legado também chama `mark(worker_completed)` para uma operação que já está em `worker_completed` quando o Orca ainda a lista como `exited`/`succeeded`. `mark` aceita a mesma transição e grava um evento, a cada execução. Cada evento muda a revisão e pode fazer um `track` simultâneo dar `StaleError`. A linha O03 remove isso: uma operação em `worker_completed` não é observada nem gravada.
