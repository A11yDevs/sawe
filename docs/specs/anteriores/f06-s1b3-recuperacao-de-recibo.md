# SAWE — S-1b3: recuperação de recibo de uma tentativa `uncertain`, por atribuição humana verificada

> **Registro histórico.** Implementada na [#82](https://github.com/A11yDevs/sawe/pull/82) e publicada na `v0.9.0`. O texto é o entregue ao Developer: branches, commits de base e "propostas" são os daquele dia. O estado vigente está em [current.md](../../architecture/current.md). Pastas `sawe-*/`, `prototipo/` e arquivos `sawe-*` citados não estão no repositório.

**Data:** 21/12/2026. **Autor:** agente Arquiteto. **Destinatário:** agente Developer.
**Base:** `main@3946288`, o merge da [#81](https://github.com/A11yDevs/sawe/pull/81) (S-2b, com D-S2b-1 a D-S2b-5 ratificadas no merge). Crie uma branch nova a partir dela, por exemplo `feat/s1b3-receipt-recovery`, e abra uma PR nova.
**Origem:**
- o roadmap (F06: "S-1b3 (recuperação de recibo)");
- a D-R1 da S-1b2, que diz: "nenhum `record_receipt`: a recuperação de recibo fica para a S-1b3", e acrescenta que recuperar um recibo exige uma identidade gravada antes da chamada e um contrato próprio;
- o método da S-1b2 e da S-2b: tabela, módulo CLIPS e paridade exaustiva.

**Protótipo:** a pasta `prototipo/` contém `table.py` (tabelas C e K), `recovery.clp` (gerado uma vez por `gen.py` e depois tratado como fonte) e `parity.py`.
- Execução: `PYTHONPATH=src python parity.py` sobre `main@3946288`.
- Resultado: paridade nas 144 + 288 combinações, uma a uma e todas juntas, e as sete mutações detectadas.
- O protótipo não é código do repositório. Ele é o oráculo das tabelas e o ponto de partida do `.clp`.

**Revisão de 21/12/2026, 14h:** o `kind` de K05 passou de `report` para `list`, porque `report` é uma das palavras de domínio que `test_the_rules_of_the_kernel_have_no_words_of_a_domain` proíbe nos `.clp` do núcleo. A mudança vale para a tabela, para o `.clp`, para o oráculo e para a saída do comando. Nenhuma outra linha mudou, e a paridade continua fechando.

Confira o estado vivo antes de começar. Pare e reporte antes de editar se:
- `main` não estiver em `3946288`;
- houver PR aberta que toque `journal.py`, `coordination.py`, `sawe_orca/adapter.py`, `sawe_orca/runtime.py`, `sawe_orca/reconciliation.py` ou `sawe/reconciliation/`.

---

## 1. Problema

Uma tentativa entra em `uncertain` **sem recibo** quando `start` levanta exceção depois que o executor pode ter aceitado a chamada. Isso acontece, por exemplo, com timeout ou queda do `orca orchestration worker-start`, ou com uma resposta que não chegou (`coordination.attempt` → `journal.record_failure`). Hoje uma operação nesse estado **não tem saída**:

| Caminho | Por que não serve |
| --- | --- |
| `begin_attempt` | Recusa: "attempt … is uncertain: reconcile before a new attempt". |
| `reopen` | Recusa `uncertain`: "Never an uncertain one". |
| `track` / `sawe reconcile` (S-1b2) | Sem identidade, não pergunta nada: linha O04, `execution_identity_unknown`. |
| `close` | Exige `worker_completed` com worker `ended`. Sem identidade, isso nunca é observado. |

O resultado é que a operação segura o recurso para sempre, inclusive o worktree, e qualquer novo despacho na mesma Work Unit fica bloqueado. A única saída é editar o journal à mão, que é justamente o que o SAWE existe para evitar.

O que **não** se pode fazer é atribuir um dispatch à tentativa por coincidência de horário ou de tarefa. Isso violaria o princípio de que atribuir exige evidência, nunca coincidência (F17). O `worker-start` do Orca não aceita token do cliente: só recebe `--task`, `--worktree`, `--agent` e `--model`, e os dois primeiros são fixos por operação. Por isso não existe identidade gravada antes da chamada que o executor devolva.

---

## 2. Decisões (propostas, pendentes de ratificação pelo mantenedor)

Implemente a opção proposta em cada uma e marque-as, na doc e na PR, como "proposta pelo Arquiteto, pendente de ratificação pelo mantenedor".

| ID | Proposta | Alternativa descartada, e por quê |
| --- | --- | --- |
| **D-S1b3-1** | **Só um humano nomeia o dispatch.** O SAWE lista e julga candidatos, mas nunca escolhe, nem quando há um só. A gravação exige `--dispatch <id>`, um motivo e uma autorização humana `recover_receipt`. | Recuperar sozinho quando houver um candidato único. Seria atribuição por coincidência, porque um candidato único só é único dentro do que foi lido. |
| **D-S1b3-2** | **Inventário pré-chamada gravado na tentativa.** O conjunto de `dispatchId` do inventário completo lido antes da reserva entra no payload do evento `attempt`, já existente (`{"precall": {"executor", "dispatch_ids", "complete": true}}`). Não há mudança de schema, e `user_version` continua `1`. Tentativas antigas ficam com `precall: unknown`. | Nova coluna, que exigiria mudar o schema. Ou nada, e aí nunca se poderia refutar um dispatch que já existia antes da chamada. |
| **D-S1b3-3** | **Janela de início.** Um candidato tem de ter `started_at` em `[created_at da tentativa − 120 s, at do evento uncertain + 210 s]`. Os 210 s são o timeout padrão do `Orca` (90 s) somado à tolerância de relógio (120 s). Antes da janela é `started_before_attempt`, depois é `started_after_window`, e ilegível é `start_unknown`. As constantes ficam nomeadas no host. | Não ter janela. Com ela, um dispatch posterior da mesma tarefa, iniciado por outra pessoa no mesmo worktree, pode ser refutado sem depender só do humano. |
| **D-S1b3-4** | **Uma transição nova, local.** O `Journal` ganha `recover_receipt(...)`, que leva a operação de `uncertain` para `submitted` e a tentativa de `uncertain` para `submitted`, numa transação, com evento `receipt_recovered`. `_TRANSITIONS` **não** muda: `mark` continua incapaz de levar `uncertain` a `submitted`. | Adicionar `submitted` a `_TRANSITIONS["uncertain"]`. Isso abriria a transição para qualquer chamador de `mark`, sem evidência. |
| **D-S1b3-5** | **A expectativa recuperada sai só do que foi gravado na reserva e do registro do dispatch.** Nada lido da PR agora entra nela. A lógica do `bind` do `dispatch_pilot` vira uma função pura única, usada pelo caminho normal e pela recuperação. Ela recebe a expectativa preliminar, o registro (ou o recibo) e o dispatch. Se a expectativa preliminar não guardar o que o contrato precisa (por exemplo, o snapshot congelado da PR), a operação é `unbindable` (K07) e fica como está. | Reconstruir o contrato com o estado atual da PR. Isso ligaria a execução a um snapshot que ela não teve. |
| **D-S1b3-6** | **O julgamento vira o módulo CLIPS `sawe.recovery` 1**, com as tabelas C e K como oráculo e paridade exaustiva. Python calcula os fatos e o CLIPS conclui, sempre com a linha que concluiu. | Usar `if` em Python. O motivo é o mesmo da S-1b2 e da S-2b. |

---

## 3. Escopo

**Entra:**
- **Parte 0, doc pós-#81:**
  - S-2b em `main` desde #81 em `roadmap.md` e em `f06-planning-shadow.md`;
  - as decisões D-S2b-1 a D-S2b-5 passam de "proposta" para "ratificada pelo mantenedor no merge da #81";
  - a linha da S-2b na tabela de recursos de `current.md`, que a especificação da S-2b deixou para depois do merge.
- **Parte A, inventário pré-chamada (D-S1b3-2):** `begin_attempt(..., precall=None)` e `coordination.attempt/submit(..., precall=None)`. Os dois caminhos de despacho do Orca (`OrcaDomain.execute` e o `dispatch_pilot`) passam a mandar o conjunto de **todos** os `dispatchId` do inventário completo que eles já leem, ativos ou não.
- **Parte B, núcleo (`sawe.recovery`):**
  - o módulo CLIPS com as tabelas C e K;
  - `Journal.recover_receipt` (D-S1b3-4);
  - as funções puras `candidates(...)` e `decide(...)`, sem conhecer Orca.
- **Parte C, host Orca:**
  - o leitor de candidatos (inventário mais `worker-show --full`);
  - a identidade do candidato (tarefa e worktree);
  - a função pura de expectativa (D-S1b3-5);
  - a autorização `recover_receipt`;
  - o comando `sawe operation recover`.
- **Parte D:** a doc da S-1b3.

**Não entra:**
- mudanças de schema ou de `user_version`, `_TRANSITIONS`, `mark`, `reopen` ou `begin_attempt` além do parâmetro `precall`;
- as tabelas e os `.clp` da S-1b2 (o `sawe reconcile` continua dizendo O04 para essas operações) e da S-2b;
- recuperação automática de qualquer tipo, inclusive dentro do `sawe reconcile`, `plan`, `next` ou `context`;
- recuperar um `uncertain` **com** recibo (falha do `bind_expectation`), que já é tratado pela S-1b2;
- recuperar qualquer estado que não seja `uncertain`;
- OPA/Rego. A autorização é por concessão humana (`check_binding`), como a de `abandon_operation`;
- `DocumentsHost`, que não ganha `recover`. O núcleo é exercitado com um host de teste;
- PDDL, F03/CLIPS de efeito, catálogos e `--bindings`.

**Invariantes:**
- PDDL dos três casos estáveis byte a byte igual ao de `main`:
  - `721209acbdce`/`6ad1464c7300`;
  - `721209acbdce`/`6bc8b1daa82f`;
  - `675d50fd2bb0`/`a022d696cffd`.
- Nenhuma resposta da S-1a, S-1b1, S-1b2 ou S-2a/S-2b muda, salvo o texto do item de doc da Parte 0.
- Uma operação recuperada fica em `submitted` e segue pelo caminho normal: `track` e `sawe reconcile` da S-1b2. A recuperação nunca conclui `worker_completed`, `committed` nem `failed`.

---

## 4. Tabelas C e K

### Tabela C: um dispatch candidato à tentativa

Dimensões, todas calculadas pelo host antes do julgamento:

| Dimensão | Valores | Como se calcula |
| --- | --- | --- |
| `reading` | `complete`, `incomplete` | O inventário (`worker-list --full`, todas as páginas) é `complete`, e o registro do candidato foi lido duas vezes, igual em `dispatch`, `run`, `task`, `worktree` e `started_at`. |
| `bound` | `free`, `elsewhere` | Outra operação do journal, no escopo do executor, já tem esse `dispatch_id`. |
| `identity` | `match`, `differs`, `unknown` | Tarefa igual a `expectation.execution.task` e worktree igual ao recurso da operação. A comparação do worktree é `worktree_ref(host, directory(worktree))` contra `operation.resource`. Sem recurso, ele é comparado com o seletor gravado, resolvido como `_worktree()` resolve. `OrcaMismatch` ou campo ausente dão `unknown`. |
| `precall` | `absent`, `present`, `unknown` | O dispatch está no `precall.dispatch_ids` do evento `attempt` da tentativa atual. Sem `precall`, é `unknown`. |
| `started` | `in_window`, `before`, `late`, `unknown` | `started_at` do registro comparado com a janela da D-S1b3-3. |

Linhas, em ordem de precedência. As refutações vêm antes dos desconhecidos, porque uma refutação é definitiva.

| Linha | Condição | Veredito | Código |
| --- | --- | --- | --- |
| C01 | `reading` incompleta | `unverifiable` | `inventory_incomplete` |
| C02 | `bound` em outra operação | `refuted` | `dispatch_bound_elsewhere` |
| C03 | `identity` diferente | `refuted` | `execution_differs` |
| C04 | já estava no inventário pré-chamada | `refuted` | `existed_before_attempt` |
| C05 | iniciou antes da tentativa | `refuted` | `started_before_attempt` |
| C06 | iniciou depois da janela | `refuted` | `started_after_window` |
| C07 | `identity` desconhecida | `unverifiable` | `execution_unknown` |
| C08 | início desconhecido | `unverifiable` | `start_unknown` |
| C09 | `precall` desconhecido, o resto confere | `candidate` | `precall_unknown` (evidência mais fraca, dita na saída e no evento) |
| C10 | tudo confere | `candidate` | — |

Distribuição nas 144 combinações: C01 72, C02 36, C03 12, C04 8, C05 4, C06 4, C07 4, C08 2, C09 1, C10 1.

### Tabela K: a operação

| Dimensão | Valores |
| --- | --- |
| `state` | `uncertain_no_receipt` (operação `uncertain`, tentativa atual `uncertain` e sem recibo), `uncertain_with_receipt`, `other_active` (`intended`, `submitted`, `worker_completed`), `terminal` |
| `revision` | `unchanged`, `changed` (a revisão da operação mudou entre a primeira leitura e a decisão) |
| `named` | `none`, `candidate` (o dispatch nomeado é C09 ou C10), `not_candidate` (qualquer outro veredito, ou o Orca não conhece o dispatch) |
| `expectation` | `bound`, `not_needed` (operação sem `bind_expectation`, como o `dispatch_developer` legado), `unbindable` |
| `authorization` | `covered`, `not_covered` |
| `mode` | `dry_run`, `write` |

| Linha | Condição | Resultado | Código |
| --- | --- | --- | --- |
| K01 | `terminal` | `not_recoverable` | `not_active` |
| K02 | `other_active` | `not_recoverable` | `execution_identified` |
| K03 | `uncertain_with_receipt` | `not_recoverable` | `receipt_recorded` |
| K04 | revisão mudou | `abstain` | `journal_changed` |
| K05 | nenhum dispatch nomeado | `list` (lista os candidatos e os refutados, com linha e código) | — |
| K06 | o dispatch nomeado não é candidato | `refused` | `dispatch_not_candidate` |
| K07 | a expectativa não pode ser vinculada | `refused` | `expectation_not_bound` |
| K08 | `dry_run` | `would_recover` | — |
| K09 | sem autorização que cubra | `refused` | `authorization_required` |
| K10 | tudo confere | `recover` | — |

Distribuição nas 288 combinações: K01 a K03 72 cada, K04 36, K05 12, K06 12, K07 4, K08 4, K09 2, K10 2.

**Vários candidatos.** Se mais de um dispatch for C09 ou C10, o humano ainda pode nomear um deles. O evento grava os demais em `alternatives`, com linha e código, e a saída avisa. A contagem não é dimensão de K: ela é informação, não precondição.

---

## 5. Especificação

### Parte 0 · Doc pós-#81

1. `roadmap.md` e `f06-planning-shadow.md`: a S-2b fica "em `main` desde [#81](https://github.com/A11yDevs/sawe/pull/81), fora da tag `v0.8.0`". Na seção `#s2b`, D-S2b-1 a D-S2b-5 passam a "ratificadas pelo mantenedor no merge da #81 (21/12/2026)".
2. `current.md`: uma frase na linha "Planejamento simbólico (PDDL)" da tabela de recursos, dizendo que o vínculo inclui implementação, verificador e observador (S-2b), com link para `#s2b`.

### Parte A · Inventário pré-chamada (D-S1b3-2)

1. `Journal.begin_attempt(operation_id, *, precall=None)`:
   - quando `precall` vem, ele é validado (`executor` str, `dispatch_ids` lista de str não vazias e sem repetição, `complete is True`) e vai no evento `attempt` como `{"attempt_id", "number", "precall": {...}}`, com `dispatch_ids` ordenados;
   - um `precall` malformado é `JournalError` **antes** de qualquer escrita;
   - sem `precall`, o evento é o de hoje.
2. `coordination.attempt(..., precall=None)` e `submit(..., precall=None)` repassam o valor.
3. `OrcaDomain.execute` e o caminho do `dispatch_pilot` montam `precall` a partir do inventário que já leem: `{"executor": EXECUTOR, "dispatch_ids": [todos os workers do inventário], "complete": True}`. O inventário já é exigido completo nesses caminhos. Não há leitura nova do Orca.

### Parte B · Núcleo `sawe.recovery`

1. Pacote `src/sawe/recovery/` (`__init__.py`, `rules/recovery.clp`), com `MODULE = Module("sawe.recovery", 1, ...)`.
   - O `.clp` parte de `prototipo/recovery.clp`.
   - As tabelas vão para `tests/fixtures/recovery/tables.json`, geradas por `prototipo/table.py`.
2. `candidates(facts) -> list[dict]`: um único `conclude` julga todos os candidatos, e cada um recebe `{"dispatch", "row", "verdict", "code"?}`. Zero conclusões, ou mais de uma, para um candidato é exceção de programação.
3. `decide(operation_facts) -> dict` devolve `{"row", "kind", "code"?}` pela tabela K.
4. `Journal.recover_receipt(operation_id, attempt_id, receipt, *, dispatch_id, evidence, authority, revision, expectation=None)` (D-S1b3-4). Numa transação:
   - a operação precisa estar `uncertain`, e `attempt_id` precisa ser a tentativa de maior número, em `uncertain` e com `receipt` nulo. Caso contrário, `JournalError`;
   - a revisão tem de ser igual (`_unchanged`). Caso contrário, `StaleError`;
   - nenhuma outra operação, no escopo do executor, pode ter `dispatch_id`. Caso contrário, `JournalError("dispatch already bound to <op>")`;
   - a tentativa recebe `state='submitted'` e `receipt`;
   - a operação recebe `state='submitted'`, `receipt`, `dispatch_id`, `detail='receipt_recovered'` e `expectation=coalesce(?, expectation)`;
   - o evento `receipt_recovered` grava `{"attempt_id", "dispatch_id", "evidence", "authority"}`;
   - o recurso continua segurado como estava.
5. `evidence` tem:
   - a linha C e a linha K;
   - o veredito de cada candidato (`alternatives`);
   - `precall` (`recorded` ou `unknown`);
   - a janela usada;
   - as duas leituras do registro, com hash;
   - as versões e o digest das regras, no formato do trace da S-1b2;
   - o motivo dado pelo humano.

   Nenhuma credencial entra, e o registro do Orca é gravado como `observed()` o normaliza.

### Parte C · Host Orca

1. **Leitor** (`sawe_orca.recovery`, novo, ou `sawe_orca.reconciliation`, a critério do Developer, desde que num lugar só):
   - lê `orca.inventory()`;
   - filtra os workers com `taskId == expectation.execution.task`;
   - junta o dispatch nomeado, se houver;
   - para cada um, lê `orca.worker(dispatch)` (`--full`) **duas vezes**;
   - calcula as cinco dimensões de C.

   `dispatch_not_found` do Orca para o dispatch nomeado dá `named: not_candidate`. Nada é chamado além de `worker-list` e `worker-show`: nenhum `worker-start`, nenhuma escrita no Orca.
2. **Expectativa** (D-S1b3-5): extraia o corpo do `bind` de `dispatch_pilot.execute` para uma função pura de módulo, por exemplo `bound_expectation(preliminary, *, run, agent, model, started_at, dispatch, contract)`. Os dois caminhos a usam: o recibo do `worker-start` via `launched(receipt)`, e o registro do `worker-show --full` via `runtime.launched` e `model.launched`.
   - Se o contrato da operação depende de algo que a expectativa preliminar não guarda (por exemplo `self.frozen`), a recuperação dá `expectation: unbindable`.
   - **Pare e reporte** antes de mudar o que a reserva grava para resolver isso.
   - `dispatch_developer` legado (sem `bind_expectation`) é `not_needed`.
3. **Autorização** `recover_receipt`:
   - humana, por `check_binding`, como `abandon_operation`;
   - nunca coberta por concessão `scoped`;
   - o `effective` vem do registro nomeado: `task_id`, `worktree`, `agent` = `runtime.launched` e `model` = `model.launched`;
   - sem `authority_id`, é `not_covered`.
4. **Comando** `sawe operation recover <operation_id> [--dispatch <id> --reason <texto> --authorization <arquivo>] [--dry-run]`. Ele é oferecido pela composição (`composition.offers("recover")`), como o `close`.
   - Sem `--dispatch`: K05, só leitura, com a lista de candidatos.
   - Com `--dry-run`: K08 ou a recusa, sem escrita e sobre `JournalReading`.
   - Sem `--dry-run`: grava pela `recover_receipt`, com a revisão da primeira leitura.

   A saída JSON traz `{"operation", "row", "kind", "code"?, "candidates": [...], "named"?, "evidence"?}`. O código de saída é 0 para `list`, `would_recover` e `recover`, e 1 para `refused`, `abstain` e `not_recoverable`.

### Parte D · Doc

Crie a seção `<a id="s1b3"></a>` em `f06-planning-shadow.md`, no formato das seções S-1b2 e S-2b. Ela traz:
- o problema;
- as tabelas C e K;
- as decisões D-S1b3-1 a D-S1b3-6, como propostas;
- "o que não é": não escolhe um dispatch, não conclui fim nem efeito, não roda sozinha;
- os limites:
  - tentativas antigas sem `precall` são C09 no melhor caso;
  - `dispatch_pilot` com contrato sem snapshot gravado fica K07;
  - a janela depende do relógio do Orca.

Crie também a linha da S-1b3 no `roadmap.md`, como "em revisão no seu próprio PR", e uma linha no README, na tabela de comandos: `sawe operation recover` (**humano apenas**, exige `recover_receipt`).

---

## 6. Cenários (fixtures, sem Orca real)

| ID | Situação | Esperado |
| --- | --- | --- |
| R01 | O `worker-start` dá timeout. O Orca lista depois um dispatch novo, da mesma tarefa e do mesmo worktree, iniciado na janela, fora do `precall`. | Sem `--dispatch`: K05 com um candidato C10, e nada gravado. Com `--dispatch` e autorização: K10, a operação vai para `submitted` com `dispatch_id`, e o `track` seguinte a acompanha. |
| R02 | Como R01, mas o dispatch está no `precall`. | C04 `existed_before_attempt`. Nomeá-lo dá K06. |
| R03 | Mesma tarefa, outro worktree. | C03. |
| R04 | Dispatch já gravado em outra operação. | C02, e a `recover_receipt` também recusa. |
| R05 | `started_at` 10 min depois do `uncertain`. | C06. |
| R06 | Inventário incompleto. | C01 em todos os candidatos. Nomear dá K06. |
| R07 | Tentativa antiga sem `precall`. | C09 com `precall_unknown`, recuperável com autorização, e o evento grava `precall: unknown`. |
| R08 | Dois candidatos válidos. | K05 lista os dois. Nomear um dá K10, com o outro em `alternatives`. |
| R09 | O journal muda entre a leitura e a gravação. | K04, ou `StaleError` da `recover_receipt`, e nada gravado. |
| R10 | Operação `uncertain` com recibo. | K03. |
| R11 | Operação `submitted`. | K02. |
| R12 | `--dry-run` com tudo certo. | K08, e o arquivo do journal fica idêntico byte a byte. |
| R13 | Sem autorização, com uma autorização `scoped` ou sem `authority_id`. | K09. |
| R14 | `dispatch_pilot` com contrato e expectativa preliminar sem o que o contrato precisa. | K07. Com ela completa: a expectativa recuperada é igual à que o `bind` normal teria dado com o mesmo registro. |
| R15 | As duas leituras do registro diferem no `run`. | C01. |
| R16 | O dispatch nomeado não existe no Orca. | K06. |

---

## 7. Matriz de aceite

| ID | Parte | Exigido |
| --- | --- | --- |
| S1B3-01 | 0 | A doc diz S-2b em `main` e D-S2b ratificadas (teste de texto). |
| S1B3-02 | A | `begin_attempt` com `precall` grava o evento com `dispatch_ids` ordenados. Sem `precall`, o evento é igual ao de `main`. Um `precall` malformado não escreve nada. |
| S1B3-03 | A | `execute` e `dispatch_pilot` passam `precall` com todos os workers do inventário (fixture com um ativo e um `exited`), sem leitura nova do Orca: o número de chamadas `worker-list` é igual ao de `main`. |
| S1B3-04 | B | **Paridade:** `recovery.clp` contra `tests/fixtures/recovery/tables.json`, 144 + 288 combinações, uma a uma e todas juntas, com exatamente uma conclusão por fato. |
| S1B3-05 | B | `recover_receipt` recusa, sem escrever nada: estado diferente de `uncertain`; tentativa que não é a atual; tentativa com recibo; dispatch em outra operação; revisão mudada (`StaleError`). |
| S1B3-06 | B | `mark(op, "submitted")` sobre `uncertain` continua recusado. `_TRANSITIONS` é igual ao de `main` (por identidade de conteúdo). |
| S1B3-07 | B | O evento `receipt_recovered` traz a evidência da seção B.5 e nenhuma chave de credencial (varredura como nos testes da S-1b2). |
| S1B3-08 | C | R01 a R16, cada um nomeado pelo seu ID. |
| S1B3-09 | C | Nenhuma chamada `worker-start` nem escrita no Orca em nenhum cenário (fake que falha se chamado). |
| S1B3-10 | C | R14: a expectativa recuperada é igual à do `bind` normal. Por AST, há uma só função de expectativa, usada pelos dois caminhos. |
| S1B3-11 | C | O `recover_receipt` recusa uma concessão `scoped` e uma sem `authority_id`. |
| S1B3-12 | C | Depois de R01, um `sawe reconcile` com o worker `exited`/`succeeded` dá O13 (`worker_completed`) pela S-1b2, sem mudança nas tabelas dela. |
| S1B3-13 | regressão | S-1a, S-1b1, S-1b2, S-2a e S-2b passam. As tabelas e os `.clp` delas não têm diff. Os digests PDDL ficam iguais. |
| S1B3-14 | B | O núcleo `sawe.recovery` não importa `sawe_dev`, `sawe_orca` nem `examples`, e o `.clp` não nomeia Orca, GitHub, task nem worktree. As dimensões são genéricas (`identity`, `precall`, `started`). |

**Mutações focais (a suíte deve detectar todas):**
1. K05 recuperando sozinho um candidato único.
2. K09 ausente, ou seja, gravação sem autorização.
3. C04 ausente, ou seja, um dispatch do `precall` vira candidato.
4. C05 ou C06 aceitando um início fora da janela.
5. C09 sem o código `precall_unknown`.
6. `recover_receipt` sem a checagem de dispatch já ligado a outra operação.
7. `recover_receipt` sem `_unchanged`.
8. `uncertain → submitted` adicionado a `_TRANSITIONS`.
9. O leitor lendo o registro uma vez só (R15).
10. O `precall` com só os workers ativos (S1B3-03).
11. A expectativa recuperada lendo a PR atual (R14, com um fake de GitHub que falha se chamado).
12. Uma concessão `scoped` aceita (S1B3-11).

---

## 8. Gates

- `SAWE_REQUIRE_OPA=1 python -m pytest -q`, tudo verde. A referência é a contagem de `main@3946288` mais os testes novos.
- `opa check --strict` e `opa test -v` nos três diretórios de políticas (o OPA não muda, mas os gates rodam).
- `git diff --check`.
- Digests PDDL dos três casos estáveis.
- As tabelas e os `.clp` da S-1b2 e da S-2b sem diff em relação a `main@3946288`.
- `tests/fixtures/recovery/tables.json` igual ao gerado por `prototipo/table.py`. Se a tabela precisar mudar, pare e reporte antes de mudar o oráculo.
- CI 10/10.

---

## 9. Entrega

- Branch nova a partir de `main@3946288` e uma PR nova, com push normal, sem force-push.
- A descrição da PR traz:
  - o problema;
  - as decisões D-S1b3-1 a D-S1b3-6, marcadas como propostas;
  - as tabelas C e K;
  - os cenários R01 a R16;
  - a matriz S1B3-01 a S1B3-14 com o resultado;
  - as mutações 1 a 12, com o teste que detectou cada uma;
  - os gates;
  - o que fica de fora.
- Não comente em PRs ou issues, não peça review e não faça merge. Merge, tag e release são do mantenedor.
- O relatório final traz:
  - a PR e o HEAD;
  - o resultado de cada gate e a contagem de testes;
  - cada desvio, com a justificativa;
  - cada teste existente cuja expectativa mudou, com o motivo.
