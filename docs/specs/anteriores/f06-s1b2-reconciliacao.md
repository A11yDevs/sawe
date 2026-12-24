# SAWE — S-1b2: especificação da reconciliação com escrita

> **Registro histórico.** Implementada na [#80](https://github.com/A11yDevs/sawe/pull/80) e publicada na `v0.9.0`. O texto é o entregue ao Developer: branches, commits de base e "propostas" são os daquele dia. O estado vigente está em [current.md](../../architecture/current.md). Pastas `sawe-*/`, `prototipo/` e arquivos `sawe-*` citados não estão no repositório.

**Data:** 20/12/2026. **Autor:** agente Arquiteto. **Destinatário:** agente Developer.
**Base:** `main@472b101` (merge da [#79](https://github.com/A11yDevs/sawe/pull/79), S-2a). Última tag: `v0.8.0` (`da236f7` sobre `0718818`).
**Iniciativa:** [#73](https://github.com/A11yDevs/sawe/issues/73) (`v0.9.0`, Trilha C / F06). Esta é a segunda e última parte da S-1b. A S-1b1 ([#78](https://github.com/A11yDevs/sawe/pull/78)) só lê o estado externo de uma execução registrada. A S-1b2 grava no journal, a partir dessa leitura, a **única** transição que ela sustenta.
**Complemento normativo:** `sawe-s1b2-matriz-e-tabelas-situacao-2026-12-20.md`, com o vocabulário, as tabelas S, H, O e W, a projeção P, a guarda X01 e os cenários C01 a C22, e a pasta `prototipo/`, com o JSON das tabelas, o verificador de cobertura, os dois módulos CLIPS e a paridade exaustiva. Onde esta especificação e as tabelas divergirem, valem as tabelas.
**Forma de entrega:** uma PR nova, a partir de `main@472b101`, branch `feat/s1b2-reconciliation`. Merge, tag e release continuam com o mantenedor.

Confira o estado vivo antes de começar. Se `main` não for mais `472b101`, pare e reporte antes de editar.

---

## 0. Por que este é o próximo incremento

O handoff recomendou fechar a S-1b antes da S-2b, e eu concordo. Ao conferir o código, encontrei um motivo a mais: o `sawe reconcile` que já existe, publicado na `v0.8.0` e sem mudança desde então, tem dois defeitos que o contrato da S-1b1 já sabe evitar. Eu os reproduzi em `main@472b101` com um teste descartável:

| ID | Defeito em `sawe_orca.adapter.reconcile_operations` (`src/sawe_orca/adapter.py:608`) | Consequência |
| --- | --- | --- |
| **RC-1** | Pergunta ao Orca pelo `dispatch_id` que a operação guarda, sem conferir se ele pertence à tentativa atual. Cenário: tentativa 1 com recibo `d1`, depois `failed`, `reopen`, e a tentativa 2 cai em timeout depois do início (`record_failure`, sem recibo). O Orca diz que `d1` terminou com `succeeded`/`exited`, e a operação **passa de `uncertain` para `worker_completed`**. | A incerteza da tentativa 2 some. A barreira de `reserve` por alvo (`state='uncertain'`), a vaga (`SLOT_STATES`) e o recurso exclusivo são liberados, mas o worker da tentativa 2 pode estar rodando. Isso viola a invariante de `current.md` ("operação possivelmente ativa ou incerta não é repetida nem libera o recurso sem reconciliação"). É a mesma classe de erro do R78-01. |
| **RC-2** | Uma operação `intended` depois de `reopen`, que ainda guarda o `dispatch_id` antigo, leva a `journal.mark(intended → worker_completed)`. | `JournalError` sem tratamento: o comando inteiro aborta, e as operações seguintes do mesmo journal não são reconciliadas. |
| **RC-3** | `journal.mark` não tem guarda de revisão. | Um `track` simultâneo pode ser sobrescrito sem `StaleError`. É uma inferência pela leitura do código; não reproduzi. |
| **RC-4** | Uma operação já em `worker_completed` que o Orca ainda lista como `exited`/`succeeded` recebe `mark(worker_completed)` de novo a cada execução, porque `mark` aceita a mesma transição e grava um evento. Encontrado ao montar a tabela. | Cada evento muda a revisão da operação e pode fazer um `track` simultâneo dar `StaleError`. Gravidade baixa, inferido pela leitura do código. |

Por isso a S-1b2 não cria um segundo caminho de reconciliação. Ela reescreve o `sawe reconcile` existente sobre o contrato da S-1b1 e corrige os quatro defeitos no caminho. Como o RC-1 está na `v0.8.0`, o mantenedor pode querer também um patch `v0.8.1`. Isso é decisão dele e fica fora desta PR, porque a correção aqui depende de `stateful_observation`, que não existe na `v0.8.0`.

---

## 1. Decisões (todas são proposta do Arquiteto, pendentes de ratificação)

Implemente a opção recomendada de cada uma, salvo se o despacho trouxer outra escolha do mantenedor. Na PR e na nova seção da doc, marque D-R1 a D-R4 como "proposta, pendente de ratificação". A D-R5 já foi decidida pelo mantenedor.

| ID | Pergunta | Opções | Recomendação |
| --- | --- | --- | --- |
| **D-R1 · o que se escreve** | Quais transições a reconciliação pode gravar a partir de uma observação externa? | **A.** Só `submitted → worker_completed` e `uncertain → worker_completed`, e só quando a tentativa atual tem recibo próprio (ou a operação é registrada, D-R2). Nunca `committed`, `failed`, `not_committed` nem `abandoned` pelo núcleo. Nenhum `record_receipt`. **B.** A, mais recuperação de recibo (`record_receipt`) de uma tentativa interrompida, quando o observador acha a execução pelo `attempt_id`. | **A.** Recuperar um recibo exige uma nova classe de identidade: uma chave de correlação que o executor recebeu antes da chamada. Isso muda o contrato da S-1b1 ("nada se escolhe sem identidade gravada") e merece um recorte próprio (S-1b3), com contrato e ensaio. O exemplo documental já recupera o recibo dentro do próprio `track`, pelo log da tentativa, e isso não muda. |
| **D-R2 · operação registrada** | Uma operação registrada por `operation register` (`adopt`: `origin='external'`, `attempt=0`, sem linha em `attempts`) tem identidade? Hoje `stateful_observation.identity` responde "falta `attempt`", mas o `reconcile` legado a reconcilia pelo `dispatch_id` (os pilotos #53 e #55 usaram esse caminho). | **A.** Uma única função de identidade, em `stateful_observation`, passa a aceitar o caso registrado: sem tentativas, `attempt == 0`, `origin == 'external'` e estado diferente de `intended`. A identidade é o `dispatch_id` gravado por `adopt`, e a leitura tem de trazer `attempt_id` e `attempt_number` nulos (uma tentativa nomeada é conflito). **B.** O `reconcile` mantém uma regra própria para operações registradas, e a S-1b1 continua respondendo `execution_identity_unknown` para elas. | **A.** Duas regras de identidade para a mesma operação acabariam divergindo. Consequência declarada: a resposta de `sawe plan` com observador muda para operações registradas, que deixam de ser `identity_unknown` e passam a ser observadas. Teste próprio (S1B2-07). |
| **D-R3 · regra legada `failed`** | O legado grava `failed` quando uma operação **não acompanhada** (`is_followed` falso) tem worker `failed`/`cancelled` e `exited`. Isso infere falha pelo que o provedor diz. | **A.** Remover: tudo vira `worker_completed`. **B.** Manter a regra, como decisão do host `sawe_orca` e não do núcleo, sob a mesma identidade e a mesma guarda de revisão. | **B.** Uma operação não acompanhada não tem `track` por contrato para assentá-la depois. Sem `failed`, ela ficaria em `worker_completed` até um `close` humano, o que é uma mudança operacional grande para um recorte de segurança. A divergência fica registrada na doc como legado do host, e pode ser revista depois. |
| **D-R5 · representação** | Como representar e executar o julgamento? | Decidido pelo mantenedor em 20/12/2026, antes do despacho: matriz de cenários, tabelas de situação normativas e CLIPS. | **Decidido, não é proposta.** O julgamento fica em dois módulos CLIPS: `sawe.reconciliation` (tabelas S e O) e `sawe_orca.reconciliation` (tabela H). As tabelas são o oráculo de paridade. Python faz só a projeção P, a guarda X01 e a escrita. |
| **D-R4 · ensaio sem escrita** | Como ensaiar a reconciliação sobre um journal real sem gravar nada? | **A.** `sawe reconcile --dry-run`: mesma decisão, sobre `JournalReading` (cópia em memória), saída com `would_reconcile`. **B.** Sem flag; o ensaio usa uma cópia do arquivo. | **A.** É barato e torna o ensaio E2 (seção 6) possível sem copiar arquivos à mão. O padrão continua sendo o comportamento atual: sem a flag, `reconcile` grava. |

---

## 2. Escopo

**Entra:**
- **Parte 0, registro pós-merge da #79** (só documentação; seção 3).
- **Parte A**, correções RC-1 a RC-4 no `sawe reconcile` (seção 4; o RC-4 é resolvido pela linha O03 das tabelas).
- **Parte B**, o contrato da reconciliação com escrita no núcleo (`sawe.reconciliation`, com o julgamento em CLIPS segundo as tabelas S e O), a regra do host em CLIPS (tabela H), as tabelas versionadas no repositório como oráculo de testes, o observador Orca somente leitura (tabela W), a relação com `reconcile`, `track`, `plan` e `close`, e `--dry-run` (seção 5).
- **Ensaio E1** em fixtures, obrigatório; **E2** como procedimento documentado para o mantenedor (seção 6).

**Não entra:**
- Recuperação de recibo, ou `record_receipt` a partir de observação (D-R1, fica para a S-1b3).
- Reconciliação disparada por `sawe plan`, `sawe next` ou `sawe context`. Os três continuam sem escrever no journal da operação.
- Nova tentativa, `reopen`, `begin_attempt`, `close`, despacho, publicação ou qualquer chamada com efeito externo.
- Mudança de schema: `user_version` continua 1, sem tabela ou coluna nova. Mudam só a API de `Journal` (parâmetros opcionais) e o conteúdo JSON dos eventos.
- Mudanças em `domain.json` v1, `next`, `dispatch`, F03/CLIPS, OPA/Rego, catálogos de planejamento, busca e PDDL exportado.
- S-2b. Os achados **R79-09** (estágio e digest dos vínculos vêm das transições declaradas) e **R79-10** (transições padrão montadas em três lugares de `runtime.py`, e a guarda `bindings_changed` não compara `requires`) ficam explicitamente para a S-2b. O limite do R79-09 já está escrito na seção S-2a.
- Adaptador real da Toolbox ou do Core, ETag ou outra redução da aquisição dupla, tag ou bump de versão.
- Worker real, endpoint vivo, ou acesso a `~/.local/state/sawe/` e `~/.config/sawe/`.

**Invariantes que continuam valendo:**
- O fim do worker não prova entrega, e a entrega não prova o objetivo. `worker_completed` libera o escritor e a vaga, e não diz que algo foi feito.
- Um efeito incerto nunca é repetido. A reconciliação não tenta de novo nem o próprio registro: se o journal mudou, ela informa e para.
- O núcleo `sawe` não nomeia domínio, Orca, GitHub nem executor.
- O PDDL dos três casos estáveis continua byte a byte igual ao de `main` (documents validated `721209acbdce`/`6ad1464c7300`, documents export `721209acbdce`/`6bc8b1daa82f`, software `675d50fd2bb0`/`a022d696cffd`).
- A OPA nunca é consultada por `sawe plan` nem por `sawe reconcile`.

---

## 3. Parte 0 · registro pós-merge da #79 (só documentação, primeiro commit)

A #79 entrou em `main` (`472b101`), mas as páginas ainda dizem "em revisão no seu próprio PR". Corrija sem mudar código:

1. **`f06-planning-shadow.md`, seção S-2a:**
   - Troque o estado por "**Em `main` desde [#79](https://github.com/A11yDevs/sawe/pull/79) (`472b101`), fora da tag `v0.8.0`.**".
   - Opção A do R79-02: troque "proposta do Arquiteto, pendente de ratificação do mantenedor" por "ratificada pelo mantenedor no merge da #79".
   - **R79-08:** acrescente, no item "Divergência: dimensão própria", que `bindings_changed` é a única situação em que `--bindings` muda o `status` do plano (para `invalid_model`), porque nela a transição lida vincula a ação de outro modo que a declarada.
   - **Mudança de comportamento (B18):** acrescente, no item "Declarado e instalado", que desde a #79 um runtime sem `dispatch_developer` instalado responde à consulta sem `--bindings` como qualquer outro (por exemplo, `plan_found`). Antes, a resposta era `invalid_model` com `unknown_capability`, porque o catálogo recebia os nomes instalados. Teste: `test_b18_*`.
   - Na lista "Fases", o item S-2a passa a dizer que está em `main`.
2. **`current.md`:**
   - Na linha "Planejamento simbólico (PDDL)" da tabela de recursos, troque "o vínculo das ações planejáveis (S-2a) está em revisão no seu próprio PR" por "está em `main` desde [#79](https://github.com/A11yDevs/sawe/pull/79)", com a mesma nota do B18 em uma frase.
   - Não reescreva o resto da linha nem as linhas de versão.
3. **`docs/architecture/README.md`**, linha F06 e linha das issues: "S-2a no seu próprio PR" passa a "S-2a em `main` ([#79](https://github.com/A11yDevs/sawe/pull/79))".
4. Não edite o corpo da issue #73.

---

## 4. Parte A · correções RC-1 a RC-3

### RC-1 e RC-2 · só se pergunta pela execução que o journal identificou

**Exigido.**
1. O `sawe reconcile` do Orca usa a **mesma** função de identidade de `sawe.stateful_observation` (`identity`, `src/sawe/stateful_observation.py:102`), ampliada pela D-R2. Sem identidade, o observador não é chamado, nada é gravado, e a saída traz `reasons: [{"code": "execution_identity_unknown", "missing": [...]}]`.
2. Uma operação `intended` nunca é observada nem gravada, tenha ou não um `dispatch_id` antigo.
3. Um erro numa operação (`JournalError`, `StaleError`, erro do observador) é registrado na saída daquela operação e **não interrompe** o laço. As demais operações seguem.

### RC-3 · revisão conferida dentro da transação da escrita

**Exigido.**
1. `Journal.mark` ganha dois parâmetros opcionais, compatíveis com quem já chama: `revision: int | None = None`, conferido com `_unchanged` dentro da mesma transação, que levanta `StaleError` se algo foi gravado da operação desde a leitura; e `evidence: Mapping | None = None`, gravado no evento como `{"detail": <detail>, "evidence": <evidence>}` (sem `evidence`, o evento fica como hoje).
2. Toda escrita da reconciliação passa a revisão lida por `journal.current(...)` **antes** da primeira leitura do observador.
3. `StaleError` na escrita não é tentado de novo na mesma execução. A operação aparece com `reasons: [{"code": "journal_changed"}]` e fica como está. Quem chamar de novo reconcilia sobre o estado novo.

### Caracterização obrigatória do `track` (hipótese, não reproduzida)

Lendo `OrcaRuntime._track` (`src/sawe_orca/runtime.py:625`), suspeito que o `track` também atribui à tentativa atual o fim do worker da tentativa anterior. O cenário é o do RC-1 numa operação acompanhada com contrato: o `expectation` ainda é o que foi vinculado ao recibo da tentativa 1, então `same_execution` concorda, e o caminho `("worker_completed", state)` sai de `uncertain`.

**Exigido.** Escreva primeiro o teste que caracteriza isso (S1B2-04).
- Se a hipótese se confirmar, aplique no `_track` do Orca o mesmo portão de identidade. Sem identidade, o worker não é atribuído: `identity = "unknown"` e `ended = None`, e nenhuma transição de estado acontece. O resto da observação continua sendo gravado como hoje.
- Se não se confirmar, o teste fica como regressão e a PR diz por quê.
- O `track` documental já usa o log da própria tentativa e não muda.

---

## 5. Parte B · contrato da reconciliação com escrita

### 5.1 Núcleo: `sawe.reconciliation` (pacote novo, julgamento em CLIPS)

O núcleo é genérico e não nomeia domínio. Ele reaproveita o contrato do observador da S-1b1 (`Observer`, `FIELDS`, validação de `execution`), sem duplicar validação nem identidade. O comportamento é o das **tabelas S e O** do complemento: cada conclusão nomeia a linha de onde vem.

1. **Pacote `src/sawe/reconciliation/`** com `__init__.py` e `rules/reconciliation.clp` (módulo `sawe.reconciliation`, versão 1). O `package-data` atual (`"*" = ["rules/*.clp"]`) já inclui o arquivo; ajuste o teste de empacotamento que lista os `.clp` da wheel. Parta do protótipo `prototipo/reconciliation.clp`: ele já passa na paridade exaustiva, e mudanças nele exigem que a paridade continue passando.
2. **Projeção (Python), `project(journal, row, first, second, *, unit) -> facts`.** Calcula cada fato pela regra única da projeção P (P01 a P09). Em P02 e P07 usa a mesma `stateful_observation.identity`, ampliada pela D-R2. A parte por operação de `stateful_observation.assess` é refatorada para que a S-1b1 e a projeção calculem identidade, completude e frescor da mesma forma. Os códigos de razão continuam os mesmos.
3. **`judge(facts, host_facts=(), *, rules) -> list[Verdict]`** chama `Rules.conclude` uma vez para todas as operações da execução, com o lote, e devolve, por operação:
   - `operation_id`;
   - `row` (linha da tabela O, ou `S04` quando uma leitura é impossível);
   - `outcome`, que é o `kind` da tabela: `not_active`, `identity_unknown`, `already_ended`, `journal_changed`, `abstain`, `wait`, `end_observed` ou `impossible`;
   - `code`;
   - as razões por fonte (linhas S);
   - o estado a gravar (do fato `settle`, se houver);
   - `revision`;
   - o `trace` das regras (versões e digest).

   Um `RuleError` não grava nada em nenhuma operação daquela execução e é relatado. Uma operação sem exatamente um `outcome`, ou com mais de um `settle`, é defeito e levanta erro (teste de paridade).
4. **`settle(journal, verdict, *, dry_run=False) -> row | None`** grava, e só quando há `settle`:
   - Chama `journal.mark(op, <estado do settle>, revision=verdict.revision, detail="execution ended (reconciled); effect not proven", evidence={...})`. A evidência traz `attempt_id`, `external_execution_id`, as fontes com revisão, os `evidence_refs`, a linha (`O13`, ou `O14` com `H03`) e `rules` (versões e digest).
   - O núcleo só aceita gravar `worker_completed`, ou `failed` quando a linha é `O14`. Qualquer outra combinação é recusada em Python também, como defesa em profundidade.
   - Nunca toca `operations.observation` (é do `track`), `receipt`, `expectation` nem a tabela `attempts`.
   - `StaleError` vira `journal_changed` (X01), sem nova tentativa.
   - Com `dry_run=True`, não grava e devolve o que gravaria.
5. **`reconcile(journal, rows, observer, *, unit_of, host=None, dry_run=False) -> list[Result]`** organiza o fluxo:
   1. para cada operação, lê a revisão;
   2. chama o observador duas vezes, só se P01 a P04 a deixam observável: estado `submitted` ou `uncertain` e identidade conhecida;
   3. relê a revisão;
   4. projeta;
   5. chama `judge` uma vez para todas;
   6. chama `settle` operação por operação.

   `host` é opcional e fornece os módulos e fatos do host (no Orca, `orca-end` e o módulo H). O observador é o único chamável externo. A função não chama `begin_attempt`, `reopen`, `record_receipt`, `record_call`, `record_failure` nem `abandon`, e um erro numa operação não interrompe as outras.
6. **Tabelas no repositório.** `tests/fixtures/reconciliation/tables.json` é cópia do JSON do protótipo. Acompanha um teste que confere cobertura e exclusividade (porte de `prototipo/table.py`) e serve de oráculo para a paridade. A doc aponta para esse arquivo por SHA e não o copia, conforme a regra de manutenção.

### 5.2 Observador Orca (somente leitura): `sawe_orca`

Um observador no formato da S-1b1, construído sobre `orca.seen(dispatch)` (o mesmo que o legado já usa):
- **Identidade.** O Orca conhece o `dispatchId`, e também `run`/`task` quando o recibo os gravou. O observador confere esses campos ele mesmo (`identified`, e `same_execution` quando o `expectation` tem `execution`) e **ecoa** do journal os campos que o Orca não conhece (`operation_id`, `attempt_id`, `attempt_number`, `scope`). Escreva isso na docstring e na doc: no Orca, a identidade da fonte é o dispatch, e o vínculo entre tentativa e dispatch é garantido pelo journal (`record_receipt` grava os dois numa transação).
- **`revision`.** SHA-256 do JSON canônico da projeção normalizada (`dispatchId`, `taskId`, `run`, `state`, `liveness`).
- **`complete`.** `true` quando o Orca respondeu um único registro válido.
- **Mapeamento de `worker_status` e `claim`:** tabela W do complemento.
  - `exited` com estado `succeeded`, `failed` ou `cancelled` dá `ended`;
  - `live` ou `running` dá `running`;
  - qualquer outro caso dá `unknown`, inclusive `exited` com estado não terminal (o legado também não gravava nesse caso).
- `OrcaError`, ou dispatch não encontrado, faz o observador responder `[]` e dá `execution_unobserved`. Um registro de outro dispatch, run ou task é conflito de identidade.
- **D-R3 (B), em CLIPS.** O módulo `sawe_orca.reconciliation`, versão 1 (`src/sawe_orca/rules/reconciliation.clp`, a partir de `prototipo/orca_reconciliation.clp`), implementa a tabela H. Ele recebe o fato `orca-end` (`followed`, `claim`) da projeção P10 e, numa operação não acompanhada com `claim` `failed`/`cancelled`, pede `failed` pelo `host-settles` do núcleo (linha O14). A gravação passa pelo mesmo `settle`, com revisão e evidência. Essa regra fica em `sawe_orca`, nunca em `sawe.reconciliation`.

### 5.3 Relação com os comandos existentes

| Comando | Papel depois da S-1b2 |
| --- | --- |
| `sawe reconcile` | O **único** caminho que grava a partir da observação de uma execução. Ele grava o fim do worker (D-R1), e o resultado do efeito não. É composto quando algum runtime oferece `reconcile`. No Orca, passa a ser `sawe.reconciliation.reconcile` com o observador Orca. |
| `sawe operation track` | Continua sendo o **único** que julga o efeito (F03/CLIPS ou legado) e grava `committed`/`failed` por evidência. Ele parte de `worker_completed` quando o `reconcile` chegou antes, e as duas escritas se excluem pela revisão. |
| `sawe operation close` | Continua sendo o único abandono, humano e com autorização. Inalterado. |
| `sawe plan` | Continua sem escrever. Depois de um `reconcile`, a operação em `worker_completed` ainda não está provada, e a consulta continua se abstendo (S-1a). A razão `reconciliation_required` da S-1b1 deixa de aparecer para essa operação, porque o fim já está gravado. |
| `sawe next`, `sawe context` | Inalterados. |

### 5.4 Saída de `sawe reconcile`

Compatível com a atual: `{"observations": [...]}`, cada item com `operation_id`, `state` (o estado lido), `dispatch_id` e `orca` (como hoje: objeto com `state`/`liveness`, `"not_found"` ou `"unavailable"`, mais `detail`). A chave `reconciled` só aparece quando algo foi gravado. Acrescente:
- `attempt` (número ou `null`);
- `outcome`;
- `row` (a linha das tabelas que decidiu);
- `reasons`;
- `written` (booleano);
- com `--dry-run`, `would_reconcile` no lugar de `reconciled`, e `dry_run: true` no topo.

### 5.5 Exemplo documental

O núcleo é exercitado pelos testes também com o observador de fixture do exemplo documental, por chamada de biblioteca. Nenhum comando novo aparece na composição documental: `DocumentsHost` não ganha `reconcile` nesta PR, e a superfície do CLI documental fica igual (`test_composition` não muda). `examples/documents` continua sem importar `sawe_dev` nem `sawe_orca`.

---

## 6. Ensaios

**E1 · em fixtures (obrigatório, na CI).** `tests/test_reconciliation_write.py`, ponta a ponta com fakes:
1. Software, tentativa com recibo: o despacho do fixture dá `submitted`; o Orca fake diz `exited`/`succeeded`; `reconcile` grava `worker_completed`; `plan` se abstém (não provada); `track` por contrato chega a `committed`/`proven`.
2. Software, o cenário do RC-1: `reconcile` não grava; a barreira de `reserve` para outra chave no mesmo alvo continua recusando.
3. Documentos: uma operação `submitted` com observador de fixture, `reconcile` por biblioteca e depois `track`, sem nenhuma regressão no fluxo documental.

**E2 · operacional, opcional, fora da PR (só o mantenedor).** Procedimento a descrever na PR, não a executar:
1. Com a versão desta branch instalada num ambiente à parte, rode `sawe reconcile --dry-run --state-dir <cópia>` sobre uma **cópia** do journal operacional.
2. Leia o Orca real só para leitura e não grave nada.
3. Compare `would_reconcile` com o que o legado faria e registre as diferenças por operação.
4. O Developer não roda o E2 nem acessa o journal real.

---

## 7. Matriz de aceite (série S1B2)

Todos em `tests/test_reconciliation_write.py`, salvo indicação.

| ID | Origem | Exigido |
| --- | --- | --- |
| S1B2-01 | RC-1 | Tentativa 1 com recibo `d1`, `failed`, `reopen`, tentativa 2 `uncertain` sem recibo, e Orca dizendo que `d1` terminou com `succeeded`/`exited`: nada é gravado, o estado continua `uncertain`, a razão é `execution_identity_unknown` (`missing` contém `receipt`), o observador não é chamado, e `reserve` de outra chave no mesmo alvo continua recusado. |
| S1B2-02 | RC-2 | Journal com duas operações: a primeira `intended` depois de `reopen`, com `dispatch_id` antigo; a segunda `submitted` normal com worker encerrado. Nenhuma exceção escapa: a primeira não é tocada, e a segunda vai para `worker_completed`. |
| S1B2-03 | RC-3 | O journal muda entre a leitura e a escrita (o fake do observador grava um evento da operação na segunda chamada). Resultado: `journal_changed`, nada gravado, observador chamado exatamente duas vezes e nenhuma segunda tentativa de escrita. Segunda variante: o journal muda depois de `judge` e antes de `settle` (gancho do teste); `mark` levanta `StaleError` dentro da transação e o resultado é o mesmo. Esta variante é a que detecta a mutação 2. |
| S1B2-04 | `track` | Caracterização da hipótese da seção 4 numa operação acompanhada por contrato. Se confirmada: depois do portão, o `track` não muda o estado. Se não: regressão, com a explicação na PR. |
| S1B2-05 | 5.1 | `submitted`, identidade da tentativa atual, todas as fontes `ended` e correntes: o estado vai para `worker_completed`, e o evento traz `evidence` (tentativa, id externo, fontes com revisão, refs). `observation`, `receipt`, `expectation` e `attempts` ficam byte a byte iguais. |
| S1B2-06 | 5.1 | `uncertain` com recibo da tentativa atual (o cenário de `test_recovery_after_interruption`): grava `worker_completed`. |
| S1B2-07 | D-R2 | Operação registrada (`adopt`) com worker encerrado: grava `worker_completed`. Os testes legados de `reconcile` sobre operações registradas continuam passando. `sawe plan` com observador passa a observar a operação registrada (antes, `identity_unknown`), num teste novo em `tests/test_stateful_observation.py`. Uma leitura que nomeia uma tentativa para uma operação registrada é conflito. |
| S1B2-08 | 5.1 | `queued`/`running`: `outcome == "wait"`, nada gravado. |
| S1B2-09 | 5.1 | Parametrizado: fonte parcial, revisão diferente na segunda leitura, sem revisão, conflito de identidade, duas fontes em desacordo, uma fonte `ended` e outra obsoleta, observador que levanta exceção. Todos dão `abstain` com o código da S-1b1, sem escrita. |
| S1B2-10 | D-R1 | Propriedade: para qualquer combinação de leituras do fixture, o núcleo só deixa o estado como estava ou o leva a `worker_completed`. `result_status: "known"` não muda nada. O núcleo nunca grava `committed`, `failed`, `not_committed` nem `abandoned`. |
| S1B2-11 | 5.1 | Espiões no journal e no Orca: durante `reconcile`, nenhuma chamada a `begin_attempt`, `reopen`, `record_receipt`, `record_call`, `record_failure`, `abandon` ou `worker-start`. |
| S1B2-12 | D-R3 | Não acompanhada, com Orca `failed`/`cancelled` e `exited`: `failed`, com revisão e evidência. Acompanhada, no mesmo caso: `worker_completed`. Com journal alterado no meio: `journal_changed`. |
| S1B2-13 | 5.2 | Mapeamento do observador Orca: `exited` com estado terminal dá `ended`; vivo dá `running`; `exited` com estado não terminal dá `unknown`, sem escrita; outro dispatch dá conflito, sem escrita, com `orca` como hoje. A revisão é estável para a mesma projeção e muda quando `state` ou `liveness` mudam. |
| S1B2-14 | 5.4 | Saída compatível: as chaves atuais estão presentes com o mesmo sentido; `reconciled` aparece só quando há escrita; as chaves novas existem em todo item. |
| S1B2-15 | D-R4 | `--dry-run`: mesmas decisões do caminho com escrita, bytes do `journal.db` e `user_version` inalterados, `would_reconcile` presente e `reconciled` ausente. |
| S1B2-16 | 5.5 | Núcleo com o observador documental grava `worker_completed` numa operação documental. Por AST: `sawe/reconciliation.py` não importa `sawe_dev`, `sawe_orca` nem `examples`, e não contém os nomes `orca`, `github` ou `dispatch_developer`. `examples/documents` não importa `sawe_dev`/`sawe_orca`. |
| S1B2-17 | 5.3 | Depois de `reconcile`, `sawe plan` não escreve e se abstém pela operação não provada. As respostas da S-1b1 de todos os testes existentes ficam iguais, salvo o caso registrado da D-R2. |
| S1B2-18 | 5.3 | Ensaio E1.1, ponta a ponta até `committed`/`proven` depois de `reconcile`. |
| S1B2-19 | RC-3 | Dois `reconcile` concorrentes (threads com `Barrier`) sobre a mesma operação: exatamente um evento `worker_completed`. O outro responde `journal_changed` ou `already_reconciled`. |
| S1B2-20 | 5.1 | Idempotência: um segundo `reconcile` não grava nada novo (`already_reconciled`, nenhum evento novo). |
| S1B2-21 | regressão | Digests PDDL dos três casos estáveis iguais aos de `main`. Testes F06, S-1a, S-1b1 e S-2a passam sem ajuste, salvo os declarados pela D-R2. |
| S1B2-23 | D-R5 | Cobertura e exclusividade das tabelas S, H e O no repositório, com 72, 8 e 2160 combinações e cada uma em exatamente uma linha. Uma dimensão ou valor desconhecido numa linha é recusado. |
| S1B2-24 | D-R5 | Paridade exaustiva dos dois módulos CLIPS contra as tabelas, como em `prototipo/parity.py`: 72 leituras isoladas e todas as combinações de operação com leituras únicas e pares possíveis, com e sem fatos do host, em lotes. Mais o host adversário (pede `committed`, resultado `impossible`, sem `settle`). Precisa caber na suíte regular; se passar de 30 s na CI, reporte antes de reduzir. |
| S1B2-25 | complemento §4 | Um teste por cenário (C01 a C22), que confere a linha concluída, a escrita e os eventos. |
| S1B2-26 | complemento §3 | Um teste por regra da projeção (P01 a P10), sem CLIPS, incluindo a prova de que a projeção não produz as combinações `impossible` (S04, O09). |
| S1B2-27 | D-R5 | O evento gravado traz a linha, `rules` (versões `sawe.reconciliation: 1` e, no Orca, `sawe_orca.reconciliation: 1`) e o digest. `RuleError` (por exemplo, um limite forçado) não grava nada em nenhuma operação da execução. |
| S1B2-28 | RC-4 | Operação em `worker_completed` com o Orca dizendo `exited`/`succeeded`: nenhum evento novo e nenhuma chamada ao observador (linha O03). |
| S1B2-22 | Parte 0 | Os documentos dizem que a S-2a está em `main`, que a opção A foi ratificada, a exceção do R79-08 e a mudança do B18. Conferido na revisão, sem teste automático. |

**Mutações focais (a suíte deve detectar todas):**
1. Identidade pelo `dispatch_id` da operação, sem exigir o recibo da tentativa atual (o RC-1 volta).
2. `mark` da reconciliação sem `revision`.
3. Nova tentativa de escrita depois de `StaleError` na mesma execução.
4. Gravar com uma fonte atribuída enquanto outra está obsoleta ou parcial (sem unanimidade).
5. O núcleo gravando `failed` para uma operação acompanhada quando o provedor diz `failed`.
6. Exceção numa operação abortando o laço (o RC-2 volta).
7. Caso registrado removido da identidade (operações registradas deixam de ser reconciliadas).
8. `--dry-run` gravando.
9. Observador Orca tratando `exited` com estado não terminal como `ended`.
10. `sawe.reconciliation` importando `sawe_orca` ou `sawe_dev`.
11. `settle` tocando `operations.observation`.
12. (Se a hipótese do `track` se confirmar) portão de identidade removido do `_track`.
13. Regra O13 sem excluir `host-settles` (dois `settle`).
14. Unanimidade removida do CLIPS (a regra `no-reason` passa a aceitar fonte com razão).
15. S07 aceitando `current` desconhecido.
16. Núcleo admitindo qualquer estado pedido por `host-settles`.
17. Projeção P07 tratando nulo como `match` numa operação não registrada.
18. `settle` gravando sem que o CLIPS tenha concluído `settle` (decisão em Python contornando as regras).

As mutações 13 a 16 já foram conferidas no protótipo: a paridade detectou todas.

---

## 8. Gates

- `SAWE_REQUIRE_OPA=1 python -m pytest -q`: tudo verde. A referência é a contagem da CI da #79, mais os testes novos. Neste ambiente de leitura, sem o binário `opa`, `main@472b101` dá 2385 aprovados, 5 falhas (só por falta do `opa`) e 392 pulados.
- `opa check --strict` e `opa test -v` nos três diretórios de políticas (comandos em `AGENTS.md`).
- `git diff --check` limpo.
- Digests PDDL dos três casos estáveis iguais aos da seção 2.
- O ensaio externo de PDDL não precisa ser repetido, porque o PDDL não muda. Se mudar, pare e reporte.
- CI 10/10 na PR.

## 9. Documentação exigida na PR

- **`f06-planning-shadow.md`:** nova seção `<a id="s1b2"></a>` "Reconciliação com escrita (S-1b2)", no padrão das anteriores: estado ("em revisão no seu próprio PR"), as tabelas S, H, O e W (com link por SHA para `tests/fixtures/reconciliation/tables.json`, sem copiar), os módulos CLIPS e suas versões, o que se grava e o que não, identidade (com o caso registrado), unanimidade, revisão, observador Orca e o eco de identidade, relação com `reconcile`/`track`/`plan`/`close`, `--dry-run`, D-R1 a D-R4 marcadas como proposta, custo (duas leituras do Orca por operação ativa identificada; o legado fazia uma) e limites. Na lista "Fases", acrescente o item S-1b2 e diga que a S-1b3 (recuperação de recibo) fica pendente.
- **`current.md`:**
  - No item do journal sobre `sawe reconcile` (seção "Modelo e journal"), diga que ele só pergunta pela execução identificada da tentativa atual (ou da operação registrada), confere a revisão na escrita e não interrompe o laço por um erro, com a nota "em revisão" até o merge. O estado vigente só muda no merge.
  - Mantenha a regra de manutenção: `current.md` registra o que `main` sustenta. Enquanto a PR estiver aberta, a nova seção da F06 diz "em revisão", e a mudança em `current.md` entra na mesma PR, com essa ressalva.
- **Descrição da PR:** o motivo (RC-1 a RC-4, com o cenário reproduzível), a D-R5 como decidida, as decisões D-R1 a D-R4 como proposta, a tabela S1B2-01 a S1B2-28 com o resultado, as mutações 1 a 18, o resultado da caracterização do `track`, os gates, o procedimento E2 e as limitações.

## 10. Entrega

- Commits curtos e na ordem da especificação: Parte 0 (docs), tabelas no repositório com o teste de cobertura, RC-3 (journal), RC-1/RC-2 e identidade (D-R2), projeção P, módulos CLIPS com a paridade, `settle`/`reconcile`, observador Orca (W) e módulo H, `--dry-run`, cenários C01–C22, docs da S-1b2. Push normal, sem force-push.
- Não comente em PRs ou issues, não peça review e não faça merge.
- No relatório final ao mantenedor:
  - o HEAD e a URL da PR;
  - o resultado de cada gate e a contagem de testes;
  - o resultado da caracterização do `track`;
  - cada desvio desta especificação, com a justificativa;
  - qualquer teste existente cuja expectativa mudou, um por um, com o motivo.
