# SAWE — G-1: passo guiado genérico no núcleo, com prova no domínio documental

> **Registro histórico.** Implementada na [#95](https://github.com/A11yDevs/sawe/pull/95) e publicada na `v1.0.0`. O texto é o entregue ao Developer: branches, commits de base e "propostas" são os daquele dia. O estado vigente está em [current.md](../../architecture/current.md). Pastas `sawe-*/`, `prototipo/` e arquivos `sawe-*` citados não estão no repositório.

**Data:** 21/12/2026. **Autor:** agente Arquiteto. **Destinatário:** agente Developer.

**Issue:** [#89](https://github.com/A11yDevs/sawe/issues/89), subissue do épico [#88](https://github.com/A11yDevs/sawe/issues/88).

**Contrato:** SEP-0001 §3 (o passo guiado) e §3.4 (o fundamento gravado), na PR [#87](https://github.com/A11yDevs/sawe/pull/87). Se a #87 ainda não estiver mesclada, leia `docs/architecture/sep/sep-0001-escopo-1.0.0.md` na branch dela.

**Metas:** V1-04, e V1-02 e V1-03 no caminho guiado.

**Base:** `main` depois do merge da #87 e da #86 (preparação da 0.9.0). Se a `v0.9.0` já estiver cortada, parta dela. O trabalho vai numa branch nova, por exemplo `feat/g1-guided-step`, e numa PR nova.

**Contexto obrigatório:** `sawe-fechamento/sawe-handoff-proximo-desenvolvedor-2026-12-21.md` (camadas, método, gates e armadilhas).

**Protótipo:** a pasta `prototipo/`, também em `prototipo.zip`.
- `premissa.sh` prova sobre `main@570634e` que o ciclo documental de dois passos já fecha com os comandos de hoje, conduzido à mão.
- `LEIA.md` traz a saída obtida.
- `table.py` gera a tabela G (`sawe-g1-tabela-g-2026-12-21.json`, 1296 combinações): o oráculo das guardas.

**Pare e reporte antes de editar se:**
- houver PR aberta que toque `src/sawe/cli.py`, `engine.py`, `coordination.py`, `journal.py` ou `examples/documents/documents_demo.py`; ou
- a #87 tiver sido mesclada com um §3 diferente do que está descrito aqui.

---

## 0. O que é G-1 e o que não é

G-1 entrega o **mecanismo** do passo guiado no núcleo e o prova no domínio documental, em fixtures e na CI.

**Ele não inclui:**
- o domínio de software, o catálogo `@2`, a publicação separada (tudo isso é G-2, #90);
- o piloto (G-3, #93);
- a página da superfície pública (#91);
- a matriz C-1 a C-5 (#92). G-1 só prepara o fundamento para ela.

**Premissa (protótipo).** Em `main`, `plan` → `dispatch --live` → `operation track` → `plan` → `dispatch --live` → `operation track` → `plan` leva `report` de `plan_found` (`['extract', 'validate']`, `agree`) a `goal_satisfied` na meta `validated`. Entre os passos, `plan` se abstém com `operation_pending`. G-1 não inventa o ciclo. Ele acrescenta guardas, proposta confirmada, reconferência e fundamento gravado.

## 1. Problemas

- **P1.** Nada liga a primeira ação de um plano a um despacho. Quem despacha escolhe a capacidade à mão, e nada confere que é a mesma do plano.
- **P2.** Entre o que a pessoa viu e o efeito, a leitura pode mudar. Hoje a reconferência do host (`_recheck` no documental) compara com o snapshot lido **na execução**, não com o que o plano leu.
- **P3.** O journal não guarda por que um despacho foi feito: catálogo, IR, vínculos, regras, leituras e proposta.

## 2. Decisões (propostas pelo Arquiteto; ratificadas no merge, como de costume)

- **D-G1-1. Comando `sawe step TARGET --profile NAME [--goal G] [--confirm SHA256 --live]`.**
  - É um comando universal do núcleo, oferecido só por runtimes com `supports_guided = True`. Para os outros, a recusa vem antes de ler qualquer coisa: "does not support step".
  - Sem `--live`, apresenta e não escreve nada; trabalha sobre `JournalReading`, como o `plan`.
  - `--live` exige `--confirm`.
- **D-G1-2. A proposta é a própria do núcleo (`sawe.guided-proposal@1`, SEP-0001 §3.2.1).**

  ```
  proposal = {schema, work_unit: {domain, id}, goal, catalog, action_bindings_sha256,
              action, capability, purpose | null, target, parameters,
              basis: {facts: {name: [{value, origin, evidence: [{source, revision}]}]},
                      sources: [{id, kind, revision, scope}], snapshot}}
  ```

  - `proposal_sha256` é o SHA-256 do JSON canônico (`sort_keys`, separadores compactos, `ensure_ascii=False`).
  - Os `parameters` são os que o runtime devolve em `guided_parameters` (D-G1-4); no documental, `{"snapshot": ...}`.
  - O `basis` sai de `observation_basis` da resposta de `plan`, sem horários e sem o `current` das fontes (uma fonte não corrente já é abstenção).
  - A projeção é a leitura qualificada inteira da Work Unit (conservadora).
  - `purpose` é `null` no documental.
  - O modelo (IR e digests) não entra no digest: ele deriva do fundamento e do catálogo e é gravado no fundamento (D-G1-7).
- **D-G1-3. Guardas, em ordem fixa; a primeira que falha dá o código.**

  | Ordem | Código | Falha quando |
  | --- | --- | --- |
  | 1 | `not_planned` | `status != plan_found`. `goal_satisfied` não é falha: a resposta é `status: goal_satisfied`, sem proposta. |
  | 2 | `abstention` | `reasons` não está vazio. |
  | 3 | `bindings_incomplete` | `bindings_status != complete`. Neste comando, os vínculos são sempre pedidos. |
  | 4 | `disagrees_with_propose` | `comparison.result != agree`. |
  | 5 | `human_only` | O primeiro passo é `human_only`. |
  | 6 | `predicted` | O primeiro passo tem `predicted_only: true`. |
  | 7 | `proposal_changed` | Só com `--live`: o `proposal_sha256` recalculado difere de `--confirm`. |

  O resultado de uma recusa é:

  ```
  {"guided": true, "status": "refused", "reasons": [{code, ...}], "proposal": <a recalculada, se as guardas 1–6 passam>, "proposal_sha256"}
  ```

  O código de saída é **2**, o mesmo de `denied`. Um bloqueio sem `--live` (guardas 1–6) responde `status: blocked`, com o mesmo formato e código **0**, porque nada foi pedido além de ver.
- **D-G1-4. O domínio traduz o passo; o núcleo não conhece parâmetros.** O runtime oferece:

  ```
  guided_parameters(step, answer, profile, target) -> (capability, parameters)
  ```

  Ele recusa (`ValueError`) uma capacidade diferente da do passo. O documental devolve `(step["capability"], {"snapshot": answer["snapshot"]})`.
- **D-G1-5. O snapshot da proposta é material e conferido na reserva.**
  - Um host guiado recusa a reserva se o snapshot lido em `execute` difere de `parameters["snapshot"]`. O erro é `JournalError("another revision")`, antes de `begin_attempt`, e não deixa operação (P2).
  - Isso fica no host porque o snapshot é do domínio. O núcleo confere que o runtime declara `supports_guided`, e o teste de paridade confere o comportamento.
- **D-G1-6. O fundamento entra na mesma transação da reserva, como evento `guided_basis`.**
  - `Action` ganha `basis: Mapping | None = None`, e `Context.perform(..., basis=None)` o repassa.
  - `coordination.submit(..., basis=None)` o passa a `Journal.reserve(..., basis=None)`, que grava o evento `guided_basis` junto do `intended`.
  - Se `reserve` devolver uma operação já existente (`created == False`), o passo é recusado com `operation_exists`, e nenhum fundamento é anexado a operação alheia.
  - O schema não muda: `user_version=1`, e a tabela `events` já existe.
- **D-G1-7. Conteúdo do fundamento (`sawe.guided-basis@1`, SEP-0001 §3.4).**

  ```
  {"schema": "sawe.guided-basis@1", "package_version", "proposal": <a proposta confirmada inteira>, "proposal_sha256",
   "model": <o documento IR v1 completo, como `plan --ir` o emite>, "action_bindings", "binding_rules",
   "authorization": {"authority_id", "parameters_digest" | "scope_digest"} | null}
  ```

  - A proposta inteira já traz os fatos qualificados, as fontes, as revisões e o snapshot normalizados. A IR vai inteira porque não se reconstrói depois.
  - Código, catálogo e regras se verificam pela `package_version` e pelos digests.
  - Não entram documentos, respostas brutas, transcrições nem credenciais.
  - **Limite:** o fundamento é recusado acima de 256 KiB (a IR documental tem cerca de 9 KB); a recusa vem antes da reserva.

## 3. Escopo

**Núcleo (`src/sawe`), sem palavras de domínio (`test_packaging`).**
- `sawe/guided.py` (novo): `guards(answer, *, confirm=None) -> list[reason]`, `proposal(answer, capability, parameters) -> dict`, `proposal_sha256(proposal) -> str` e `basis(...) -> dict`. Tudo puro, sem I/O.
- `sawe/cli.py`: o comando `step`, que:
  1. resolve e recusa sem `supports_guided`;
  2. com `JournalReading`, chama o `plan` do runtime com `bindings=True` e o `declared` de sempre, e `--ir` interno para ter o modelo;
  3. aplica as guardas 1–6;
  4. chama `guided_parameters`;
  5. monta a proposta;
  6. sem `--live`, responde;
  7. com `--live`, aplica a guarda 7 e chama `ctx.perform(capability, target, parameters, live=True, basis=...)`.

  A resposta junta o resultado de `perform` e o `operation_id` reservado.
- `sawe/engine.py`: `Action.basis`.
- `sawe/coordination.py`: `submit(..., basis=None)`.
- `sawe/journal.py`: `reserve(..., basis=None)` grava `guided_basis`. `events()` continua listando todos os tipos.

**Domínio documental (`examples/documents/documents_demo.py`).**
- `supports_guided = True`.
- `guided_parameters`.
- Em `execute`, repassar `action.basis` a `submit` e recusar a reserva com o snapshot diferente (D-G1-5) quando `parameters` trouxer `snapshot`. Sem `snapshot`, o despacho não guiado segue igual.

**Documentação:** `current.md` (seção do passo guiado), a tabela de comandos do README, o `AGENTS.md` (a frase "Plan-guided execution ... future increments" passa a dizer que o passo guiado supervisionado existe e o resto continua futuro) e o teste FC-05, ajustado junto.

## 4. Matriz de aceite

| ID | Cenário | Exigido |
| --- | --- | --- |
| G1-01 | Tabela G: todas as combinações de `status` (6) × `reasons` (vazio ou não) × `bindings_status` (complete, broken, ausente) × `comparison` (agree, diverge, abstain) × `human_only` × `predicted_only` × confirmação (ausente, igual, diferente) | `guided.guards` (mais a decisão `proposed`/`dispatch`/`goal_satisfied`) dá o código de `prototipo/sawe-g1-tabela-g-2026-12-21.json` em todas as 1296 combinações; a tabela entra como fixture em `tests/fixtures/guided/`. |
| G1-02 | Cada guarda negada, com `--live`, no documental | `status: refused`, código 2, **nenhuma operação nem tentativa nova** no journal (contagem de `operations` e `attempts` igual antes e depois). |
| G1-03 | Dois passos documentais | `step` → `step --confirm X --live` → `operation track` → `step` (mostra `validate`) → `step --confirm Y --live` → `operation track` → `step` dá `goal_satisfied`. Cada operação tem um único evento `guided_basis`, com a IR completa, e o `proposal_sha256` confirmado. |
| G1-04 | Leitura muda entre a proposta e o `--live` (o `source.txt` muda) | `proposal_changed`, com a nova proposta; nada reservado. |
| G1-05 | Leitura muda entre o plano e a reserva (simulado entre `guided_parameters` e `execute`) | A reserva recusa `another revision`; nenhuma operação. |
| G1-06 | Operação do passo anterior pendente | `abstention` (`operation_pending`); nada reservado. |
| G1-07 | Retomada 1: interrupção entre a reserva e a chamada | Depois do reinício, `step` se abstém pela operação pendente; nenhuma tentativa nova. |
| G1-08 | Retomada 2: interrupção entre a chamada e o recibo (`record_receipt` falha) | A operação fica `uncertain` (ou como o núcleo já a deixa); `step` se abstém; nenhuma repetição, nem por `--live` de novo. |
| G1-09 | Retomada 3: depois do fim do worker e antes do `track` | `step` se abstém até o `track`; o `track` julga por releitura. |
| G1-10 | Retomada 4: depois de efeito provado e antes do próximo plano | Um processo novo, com o mesmo journal, propõe `validate` com o mesmo `proposal_sha256` que o processo anterior calcularia. |
| G1-11 | `reserve` devolve operação existente | `operation_exists`; nenhum evento novo na operação existente. |
| G1-12 | Runtime sem `supports_guided` | "does not support step", antes de ler qualquer coisa (como o R79 do `--bindings`). |
| G1-13 | Sem `--live` | Nada escrito: `journal.db`, `user_version` e arquivos do documento iguais (bytes). |
| G1-14 | Independência do núcleo | `test_packaging` verde; o documental não importa `sawe_dev`; `src/sawe/guided.py` sem palavras de domínio. |
| G1-15 | Nada mais muda | Golden da F06 e tabelas e `.clp` das fatias anteriores sem diff (`PINNED`); respostas de `plan` iguais. |
| G1-16 | Compatibilidade preparada | Uma operação com `guided_basis` é mostrada por `operation show` com o evento, e `status`, `track` e `reconcile` a tratam como qualquer outra. O teste registra a forma do evento para o C-2 da #92. |
| G1-17 | Oráculo 1 da confirmação: mesma ação e mesmos parâmetros, outro objetivo (`--goal`) ou outra Work Unit | `proposal_changed`, sem tentativa gravada. |
| G1-18 | Oráculo 2: mesma ação e mesmos parâmetros, revisão de uma fonte do fundamento alterada (por exemplo, o `validation` ou o journal da unidade), com o grant ainda válido | `proposal_changed`, sem tentativa gravada. |
| G1-19 | Oráculo 3: todos os campos cobertos iguais | A confirmação vale; o despacho segue para a política e o grant. |

**Mutações focais**, cada uma pega por pelo menos um teste:
1. tirar cada guarda (seis mutações);
2. aceitar `--confirm` diferente; tirar a Work Unit, o objetivo ou o `basis` do digest;
3. gravar o fundamento fora da transação da reserva;
4. tirar a conferência de snapshot do host;
5. permitir `human_only`;
6. omitir a IR do fundamento;
7. anexar o fundamento a uma operação existente;
8. fazer o `step` sem `--live` escrever no journal.

## 5. Gates

```
SAWE_REQUIRE_OPA=1 PYTHONPATH=src:tests:examples/documents python -m pytest -q
opa check --strict tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies
opa test tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies -v
git diff --check
```

Além desses: CI 10/10, golden sem diff, `PINNED` sem diff e `tests/test_sep_docs.py` verde.

## 6. Fora de escopo

- Software, catálogo `@2`, publicação (#90).
- Encadear passos sem confirmação; guardar o plano; multi-Work Unit.
- Recuperação de recibo no documental (o `operation recover` continua do software).
- Mudança no arquivo de autorização ou na política Rego.

## 7. Depois de G-1

- **G-2 (#90)** reaproveita `sawe step`. O `dispatch_pilot` declara `supports_guided`, e `guided_parameters` traduz `request_correction` e `request_reassessment` no catálogo `@2` em propósito, alvo e revisões (`PURPOSED_MATERIAL`). A publicação fica no `review_pilot`. Os critérios estão na #90.
- **G-3 (#93)** depende de #90, #91 e #92.
