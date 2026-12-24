# SAWE — Superfície pública da 1.0.0

> **Registro histórico.** Implementada na [#99](https://github.com/A11yDevs/sawe/pull/99) e publicada na `v1.0.0`. O texto é o entregue ao Developer: branches, commits de base e "propostas" são os daquele dia. O estado vigente está em [current.md](../../architecture/current.md). Pastas `sawe-*/`, `prototipo/` e arquivos `sawe-*` citados não estão no repositório.

**Data:** 22/12/2026. **Autor:** agente Arquiteto. **Destinatário:** agente Developer.

**Issue:** [#91](https://github.com/A11yDevs/sawe/issues/91), subissue do épico [#88](https://github.com/A11yDevs/sawe/issues/88). **Meta:** V1-01.

**Contrato:** [SEP-0001 §6.1](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0001-escopo-1.0.0.md#61-superfície-pública-v1-d1).

**Base:** `main@5c5464e`, merge da [#98](https://github.com/A11yDevs/sawe/pull/98) (Parte A da #92). Branch nova, por exemplo `feat/public-surface`, e PR nova.

**Protótipo:** `sawe-superficie/prototipo/` (também em `prototipo.zip`).

**Pare e reporte antes de editar se:**
- houver PR aberta que toque `src/sawe/cli.py` ou `src/sawe/composition.py`; ou
- os ensaios não derem o resultado do `LEIA.md`.

---

## 0. O que é e o que não é

A entrega é uma página que enumera o que a 1.0.0 torna estável, um teste que falha se algo enumerado sumir ou mudar de sentido, e a conferência dos comandos na wheel instalada.

**Não inclui:** versão nova no `pyproject.toml`, matriz de compatibilidade (#92), piloto (#93), comando novo, campo novo ou mudança nas SEPs.

## 1. O que o ensaio encontrou

Gravei as respostas da CLI durante a suíte da `main@1823777` (5.161 invocações) e conferi com a tabela proposta as 4.577 que são de comandos estáveis e de runtimes reais. A #98 não mudou `src/`. Os ensaios do protótipo foram repetidos sobre `main@5c5464e`, com o mesmo resultado. Com o patch, passaram a suíte inteira (3.141 testes) e os 40 testes de compatibilidade com as duas wheels.

- **P-a. O código `2` tem dois sentidos.** A SEP-0001 diz que `2` é "negado". Hoje, um erro de digitação também sai com `2`, sem JSON no stdout: é o padrão do `argparse`. Quem automatiza não distingue "falta autorização" de "opção errada". A 0.9.0, por exemplo, responde `2` a `sawe step`, que nela é comando desconhecido.
- **P-b. O `Protocol` `Runtime` não declara tudo o que o núcleo pede.** Faltam `plan`, `recover`, `guided_parameters`, `guided_operations`, `supports_bindings`, `supports_guided`, `supports_dry_run` e o `dry_run` de `reconcile`. Quem escrevesse um host pelo `Protocol` não chegaria ao passo guiado.
- **P-c. `sawe step` aparece no `--help` do `sawe` instalado, mas ali nunca funciona.** `OrcaRuntime` não declara `supports_guided`, e a resposta é erro, código 1. O README diz que a CLI padrão "não o oferece".
- **P-d. `sawe check` não tem teste de resposta.** Nenhum teste passa pela CLI até `observed` ou `denied`; os dois que existem param em erro.
- **P-e. A mesma chave tem formas diferentes.** Em `next`, `pr` é número, e em `next --compact` é texto; `required_checks` é objeto num e texto no outro. Em `context`, `goal` é texto no software e objeto no documental. Esses campos ficam fora.
- **P-f. `operation show` devolve a linha do journal.** `parameters` e `receipt` saem como JSON dentro de texto. Torná-los estáveis prenderia o schema do banco à CLI.

## 2. Decisões

D-SP-2 foi **decidida pelo mantenedor em 22/12/2026**. As outras são propostas pelo Arquiteto e ratificadas no merge.

- **D-SP-1. Uma tabela, uma página.** A fonte é `tests/fixtures/public_surface/surface-1.json`. A página `docs/architecture/public-surface.md` traz as tabelas geradas dela, e um teste exige que sejam iguais. Nada fora da página é estável.
- **D-SP-2 (decidida). Erro de uso passa a sair com `1`.** Assim `2` só quer dizer negado ou recusado, como a SEP define.
  - Toda invocação que não seja `--help` escreve um único JSON no stdout. No erro de uso: `{"status": "error", "type": "UsageError", "message", "note"}`. A ajuda e a mensagem do `argparse` continuam no stderr.
  - `main` continua levantando `SystemExit`, agora com `1`.
  - **É mudança de comportamento em relação à 0.9.0.** Cinco expectativas de teste mudam.
  - **Alternativa rejeitada:** manter `2` e documentar que, sem JSON no stdout, é erro de uso. Deixaria a ambiguidade permanente na 1.x.
- **D-SP-3. O que "estável" quer dizer na 1.x:**
  - um comando, opção, código ou campo enumerado não some, não muda de tipo nem de sentido;
  - campos, opções e comandos novos podem surgir, e quem consome ignora o que não conhece;
  - uma lista de valores enumerada é fechada. As razões (`reasons`) são abertas: podem surgir códigos novos, e os que existem não mudam de sentido;
  - não são estáveis: textos de `message`, `note`, `detail` e `--help`, a ordem das chaves e qualquer campo fora da tabela.
- **D-SP-4. As opções fazem parte do comando.** As do domínio de software ficam em coluna própria. As que o host do piloto acrescenta ao `step` (`--task`, `--worktree`, `--agent`, `--model`, `--supersedes`) são experimentais, como o host.
- **D-SP-5. Os campos são os do §3**, escolhidos por três usos: decidir o próximo passo, acompanhar uma operação e auditar. Dos candidatos da SEP para `plan`, entram todos, com um ajuste: os digests são os de `model` (a IR, versionada), e não os de `pddl`, cujo texto não tem promessa.
- **D-SP-6. `step` é estável; o host que o serve, não.** O comando, seus códigos e campos valem em qualquer composição que o sirva. `guided_main`, `pilot_main` e `pilot_runtime` continuam experimentais, como a SEP decidiu. A página diz que o `sawe` instalado responde a `step` com erro (P-c), e o README é corrigido.
- **D-SP-7. O contrato de composição é o do §4**, com os tipos que as assinaturas carregam. O `Protocol` passa a declarar o que falta (P-b), sem mudar comportamento.
- **D-SP-8. O conteúdo do domínio não é estável por esta página.** `receipt`, `facts`, `expectation` e o interior de `proposal` seguem os seus próprios identificadores (`sawe.guided-proposal@1`, contratos `id@versão`) ou ficam de fora.

## 3. A tabela

São 20 comandos. `operations[].x` quer dizer "em cada item da lista"; "(software)" quer dizer garantido só no domínio de software.

**Opções globais:** `--config-dir`, `--state-dir`, `--authorization` e o alias `--config`.

**Códigos de saída:**

| Código | Sentido |
| --- | --- |
| `0` | A pergunta foi respondida. Inclui `plan` que se abstém e `step` `blocked`: leia `status`. |
| `1` | Erro (`status: error`), erro de uso, `doctor` com alguma verificação `ok: false`, `model verify` diferente de `verified`, ou `operation recover` fora de `list`, `would_recover` e `recover`. |
| `2` | Negado pela política ou autorização (`status: denied`), ou passo guiado recusado com `--live` (`status: refused`). |

**Erro:** código `1`, com `status` (`error`), `type`, `message` e `note`, todos texto. Os valores de `type` não são estáveis.

**Razões do `step` (`reasons[].code`):**
- do núcleo: `not_planned`, `abstention`, `bindings_incomplete`, `disagrees_with_propose`, `human_only`, `predicted`, `proposal_changed`, `operation_exists`;
- do software: `no_direct_capability`, `purpose_undeclared`, `purpose_mismatch`, `purpose_not_of_stage`.

Em `denied`, `reasons` são os códigos da política do perfil, que não é do pacote.

`operations[].commands` traz sempre nomes de comandos desta tabela. **Quais** deles aparecem em cada situação não é estável.

### 3.1 Comandos e campos

| Comando | Argumento | Opções | Opções do domínio de software |
| --- | --- | --- | --- |
| `domain list` | — | — | — |
| `domain show` | `name` | — | — |
| `profile list` | — | — | — |
| `profile show` | `name` | — | — |
| `next` | `target` | `--profile`, `--compact` | — |
| `context` | `target` | `--profile`, `--compact` | `--dispatch` |
| `operation register` | `target` | `--profile`, `--dispatch`, `--purpose` | `--finding`, `--head`, `--base` |
| `operation track` | `operation` | `--profile` | — |
| `operation associate` | `operation` | `--profile` | `--pr` |
| `operation show` | `operation` | — | — |
| `operation close` | `operation` | `--profile`, `--reason` | — |
| `operation recover` | `operation` | `--profile`, `--dispatch`, `--reason`, `--dry-run` | — |
| `status` | — | — | — |
| `doctor` | — | — | — |
| `reconcile` | — | `--dry-run` | — |
| `check` | `target` | `--profile`, `--capability` | `--issue`, `--task`, `--worktree`, `--agent`, `--model` |
| `dispatch` | `target` | `--profile`, `--capability`, `--live` | `--issue`, `--task`, `--worktree`, `--agent`, `--model` |
| `plan` | `target` | `--profile`, `--goal`, `--max-depth`, `--max-states`, `--pddl`, `--ir`, `--bindings` | — |
| `model verify` | `file` | — | — |
| `step` | `target` | `--profile`, `--goal`, `--max-depth`, `--max-states`, `--confirm`, `--live` | — |


| Comando | Código | Quando | Campo | Valor |
| --- | --- | --- | --- | --- |
| `domain list` | `0` | sempre | `domains` | lista |
| `domain show` | `0` | sempre | `name` | texto |
| `domain show` | `0` | sempre | `version` | texto |
| `domain show` | `0` | sempre | `capabilities` | objeto |
| `profile list` | `0` | sempre | `profiles` | lista |
| `profile show` | `0` | sempre | `name` | texto |
| `profile show` | `0` | sempre | `domain` | texto |
| `profile show` | `0` | sempre | `config_keys` | lista |
| `next` | `0` | sempre | `work_unit` | texto |
| `next` | `0` | sempre | `next` | texto |
| `next` | `0` | sempre | `next_kind` | texto |
| `next` | `0` | sempre | `next_kind` (software) | `action`, `pending_stage`, `waiting`, `reconciliation`, `terminal` |
| `next` | `0` | sempre | `snapshot.head` (software) | texto ou `null` |
| `next` | `0` | sempre | `snapshot.base` (software) | texto ou `null` |
| `next` | `0` | sempre | `merge_ready` (software) | booleano |
| `next` | `0` | sempre | `impediments` (software) | objeto |
| `context` | `0` | sempre | `domain` | texto |
| `context` | `0` | sempre | `work_unit` | texto |
| `context` | `0` | sempre | `profile` | texto |
| `context` | `0` | sempre | `now.next` | texto ou `null` |
| `context` | `0` | sempre | `now.next_kind` | texto |
| `context` | `0` | sempre | `snapshot` | objeto |
| `context` | `0` | sempre | `sources` | objeto |
| `context` | `0` | sempre | `gaps` | lista |
| `operation register` | `0` | sempre | `created` | booleano |
| `operation register` | `0` | sempre | `operation_id` | texto |
| `operation register` | `0` | sempre | `state` | `intended`, `submitted`, `worker_completed`, `uncertain`, `committed`, `failed`, `not_committed`, `abandoned` |
| `operation register` | `0` | sempre | `target` | texto |
| `operation track` | `0` | sempre | `operation_id` | texto |
| `operation track` | `0` | sempre | `state` | `intended`, `submitted`, `worker_completed`, `uncertain`, `committed`, `failed`, `not_committed`, `abandoned` |
| `operation track` | `0` | sempre | `observation.worker.status` | `ended`, `running`, `unknown` |
| `operation track` | `0` | sempre | `observation.delivery.status` | `confirmed`, `associated`, `consistent`, `none` |
| `operation track` | `0` | sempre | `observation.objective.status` | `proven`, `unmet`, `unproven`, `pending` |
| `operation associate` | `0` | sempre | `unit_id` (software) | texto |
| `operation associate` | `0` | sempre | `issue` (software) | inteiro |
| `operation associate` | `0` | sempre | `pr` (software) | inteiro |
| `operation associate` | `0` | sempre | `pr_basis` (software) | texto |
| `operation show` | `0` | sempre | `operation_id` | texto |
| `operation show` | `0` | sempre | `state` | `intended`, `submitted`, `worker_completed`, `uncertain`, `committed`, `failed`, `not_committed`, `abandoned` |
| `operation show` | `0` | sempre | `capability` | texto |
| `operation show` | `0` | sempre | `target` | texto |
| `operation show` | `0` | sempre | `profile` | texto ou `null` |
| `operation show` | `0` | sempre | `domain` | texto |
| `operation show` | `0` | sempre | `unit_id` | texto |
| `operation show` | `0` | sempre | `dispatch_id` | texto ou `null` |
| `operation show` | `0` | sempre | `events[].at` | número |
| `operation show` | `0` | sempre | `events[].kind` | texto |
| `operation close` | `0` | sempre | `operation_id` | texto |
| `operation close` | `0` | sempre | `state` | `intended`, `submitted`, `worker_completed`, `uncertain`, `committed`, `failed`, `not_committed`, `abandoned` |
| `operation recover` | `0` | `kind`: `list`, `would_recover`, `recover` | `operation` | texto |
| `operation recover` | `0` | `kind`: `list`, `would_recover`, `recover` | `kind` | `list`, `would_recover`, `recover` |
| `operation recover` | `0` | `kind`: `list`, `would_recover`, `recover` | `candidates` | lista |
| `operation recover` | `1` | nos outros casos | `operation` | texto |
| `operation recover` | `1` | nos outros casos | `kind` | texto |
| `operation recover` | `1` | nos outros casos | `code` | texto |
| `status` | `0` | sempre | `journal` | objeto |
| `status` | `0` | sempre | `pending[].operation_id` | texto |
| `status` | `0` | sempre | `pending[].state` | `intended`, `submitted`, `worker_completed`, `uncertain` |
| `doctor` | `0` ou `1` | sempre | `checks[].check` | texto |
| `doctor` | `0` ou `1` | sempre | `checks[].ok` | booleano |
| `reconcile` | `0` | sempre | `observations` | lista |
| `reconcile` | `0` | sempre | `observations[].operation_id` (software) | texto |
| `reconcile` | `0` | sempre | `observations[].state` (software) | `intended`, `submitted`, `worker_completed`, `uncertain`, `committed`, `failed`, `not_committed`, `abandoned` |
| `reconcile` | `0` | sempre | `observations[].outcome` (software) | texto |
| `reconcile` | `0` | sempre | `observations[].written` (software) | booleano |
| `check` | `2` | `status`: `denied` | `status` | `denied` |
| `check` | `2` | `status`: `denied` | `reasons` | lista |
| `check` | `0` | `status`: `observed` | `status` | `observed` |
| `check` | `0` | `status`: `observed` | `allowed` | booleano |
| `dispatch` | `2` | `status`: `denied` | `status` | `denied` |
| `dispatch` | `2` | `status`: `denied` | `reasons` | lista |
| `dispatch` | `0` | `status`: `observed` | `status` | `observed` |
| `dispatch` | `0` | `status`: `observed` | `allowed` | booleano |
| `dispatch` | `0` | `status`: `submitted` | `status` | `submitted` |
| `dispatch` | `0` | `status`: `submitted` | `receipt` | objeto |
| `plan` | `0` | sempre | `shadow` | booleano |
| `plan` | `0` | sempre | `domain` | texto |
| `plan` | `0` | sempre | `work_unit` | texto ou `null` |
| `plan` | `0` | sempre | `profile` | texto |
| `plan` | `0` | sempre | `status` | `goal_satisfied`, `plan_found`, `search_limit`, `unsolvable_in_model`, `abstain`, `invalid_model` |
| `plan` | `0` | sempre | `reasons[].code` | texto |
| `plan` | `0` | sempre | `comparison.result` | `agree`, `diverge`, `abstain` |
| `plan` | `0` | sempre | `steps[].action` | texto |
| `plan` | `0` | sempre | `steps[].capability` | texto ou `null` |
| `plan` | `0` | sempre | `steps[].stage` | texto |
| `plan` | `0` | sempre | `steps[].human_only` | booleano |
| `plan` | `0` | sempre | `steps[].expected_only` | booleano |
| `plan` | `0` | sempre | `steps[].predicted_only` | booleano |
| `plan` | `0` | `status`: `plan_found`, `goal_satisfied`, `unsolvable_in_model`, `search_limit` | `model.ir` | texto |
| `plan` | `0` | `status`: `plan_found`, `goal_satisfied`, `unsolvable_in_model`, `search_limit` | `model.domain_sha256` | texto |
| `plan` | `0` | `status`: `plan_found`, `goal_satisfied`, `unsolvable_in_model`, `search_limit` | `model.problem_sha256` | texto |
| `plan` | `0` | `status`: `plan_found`, `goal_satisfied`, `unsolvable_in_model`, `search_limit`; com `--bindings` | `bindings_status` | `complete`, `broken` |
| `plan` | `0` | `status`: `plan_found`, `goal_satisfied`, `unsolvable_in_model`, `search_limit`; com `--bindings` | `action_bindings_sha256` | texto |
| `model verify` | `0` | `status`: `verified` | `status` | `verified` |
| `model verify` | `1` | nos outros casos | `status` | `invalid`, `mismatch`, `incomplete` |
| `model verify` | `1` | nos outros casos | `code` | texto |
| `step` | `0` | `status`: `proposed` | `guided` | booleano |
| `step` | `0` | `status`: `proposed` | `status` | `proposed` |
| `step` | `0` | `status`: `proposed` | `proposal` | objeto |
| `step` | `0` | `status`: `proposed` | `proposal.schema` | `sawe.guided-proposal@1` |
| `step` | `0` | `status`: `proposed` | `proposal_sha256` | texto |
| `step` | `0` | `status`: `proposed` | `reasons` | lista |
| `step` | `0` | `status`: `goal_satisfied` | `guided` | booleano |
| `step` | `0` | `status`: `goal_satisfied` | `status` | `goal_satisfied` |
| `step` | `0` | `status`: `goal_satisfied` | `work_unit.domain` | texto |
| `step` | `0` | `status`: `goal_satisfied` | `work_unit.id` | texto |
| `step` | `0` | `status`: `goal_satisfied` | `goal` | texto |
| `step` | `0` | `status`: `goal_satisfied` | `reasons` | lista |
| `step` | `0` | `status`: `goal_satisfied` | `comparison.result` | `agree`, `diverge`, `abstain` |
| `step` | `0` | `status`: `blocked` | `guided` | booleano |
| `step` | `0` | `status`: `blocked` | `status` | `blocked` |
| `step` | `0` | `status`: `blocked` | `reasons[].code` | texto |
| `step` | `0` | `status`: `blocked` | `proposal` | objeto ou `null` |
| `step` | `0` | `status`: `blocked` | `proposal_sha256` | texto ou `null` |
| `step` | `0` | `status`: `blocked` | `plan_status` | `goal_satisfied`, `plan_found`, `search_limit`, `unsolvable_in_model`, `abstain`, `invalid_model` |
| `step` | `0` | `status`: `submitted` | `guided` | booleano |
| `step` | `0` | `status`: `submitted` | `status` | `submitted` |
| `step` | `0` | `status`: `submitted` | `proposal` | objeto |
| `step` | `0` | `status`: `submitted` | `proposal.schema` | `sawe.guided-proposal@1` |
| `step` | `0` | `status`: `submitted` | `proposal_sha256` | texto |
| `step` | `0` | `status`: `submitted` | `operation_id` | texto |
| `step` | `0` | `status`: `submitted` | `receipt` | objeto |
| `step` | `2` | `status`: `denied` | `guided` | booleano |
| `step` | `2` | `status`: `denied` | `status` | `denied` |
| `step` | `2` | `status`: `denied` | `proposal` | objeto |
| `step` | `2` | `status`: `denied` | `proposal.schema` | `sawe.guided-proposal@1` |
| `step` | `2` | `status`: `denied` | `proposal_sha256` | texto |
| `step` | `2` | `status`: `denied` | `reasons` | lista |
| `step` | `2` | `status`: `refused` | `guided` | booleano |
| `step` | `2` | `status`: `refused` | `status` | `refused` |
| `step` | `2` | `status`: `refused` | `reasons[].code` | texto |
| `step` | `2` | `status`: `refused` | `proposal` | objeto ou `null` |
| `step` | `2` | `status`: `refused` | `proposal_sha256` | texto ou `null` |
| `step` | `0` ou `2` | traz `operations` | `operations[].operation_id` | texto |
| `step` | `0` ou `2` | traz `operations` | `operations[].state` | `intended`, `submitted`, `worker_completed`, `uncertain`, `committed`, `failed`, `not_committed`, `abandoned` |
| `step` | `0` ou `2` | traz `operations` | `operations[].commands` | lista |
| `step` | `0` ou `2` | traz `operations` | `operations[].awaits` (se houver) (software) | `publication`, `another_attempt` |
| `step` | `0` ou `2` | traz `operations` | `operations[].worker` (se houver) (software) | `running`, `succeeded`, `failed`, `cancelled`, `unknown` |

### 3.2 Fora da superfície

- **Experimental:** `demo`; `worker dispatch` e `review publish`; as entradas Python dos hosts piloto; o texto PDDL e os digests de `pddl`; o resto da API Python.
- **Interno:** `.clp`, tabelas oráculo, `row` e o resto dos traços de decisão.
- **Presentes e não prometidos:** todo campo que não está no §3.1, inclusive `pr`, `required_checks`, `goal` de `context` e `parameters` e `receipt` de `operation show` (P-e, P-f).

## 4. Contrato mínimo de composição em Python

| Nome | O que é estável |
| --- | --- |
| `sawe.cli.main(argv=None, *, runtimes=(), extensions=())` | Devolve o código de saída; levanta `SystemExit` em `--help` (`0`) e erro de uso (`1`), e `CompositionError` numa composição contraditória |
| `sawe.composition.Composition(runtimes, extensions, reserved)` | A construção e as recusas dela |
| `sawe.composition.Runtime` | Obrigatórios: `domain`, `capabilities`, `capability`. Opcionais: `attestations`, `options`, `parameters`, `record`, `next`, `compact`, `context`, `register`, `track`, `associate`, `close`, `recover`, `status`, `doctor`, `reconcile`, `plan`, `guided_parameters`, `guided_operations`, `supports_dry_run`, `supports_bindings`, `supports_guided` |
| `sawe.composition.Extension` | `namespace`, `help`, `domain`, `register_commands` |
| `sawe.cli.Context` | `perform(capability, target, parameters=None, *, live=False, basis=None)`, `args`, `profile` |
| Tipos das assinaturas | `sawe.engine.Capability(observe, execute)`; `sawe.engine.Action` (`name`, `target`, `parameters`, `basis`); `ProjectProfile` (`name`, `config`); `sawe.guided.Blocked(code, **detail)` |

`Journal`, `JournalReading`, `Limits` e `ConfigLayout` chegam ao runtime como argumentos, mas os métodos deles não são estáveis. Por isso a página avisa: um domínio completo como `examples/documents` usa também módulos experimentais (`sawe.coordination`, `sawe.planning`, `sawe.managed` e outros) e pode precisar de ajuste numa 1.x.

## 5. Escopo por arquivo

| Arquivo | Mudança |
| --- | --- |
| `docs/architecture/public-surface.md` (novo) | A página, em português: D-SP-3, §3 e §4. Diz que vale a partir da 1.0.0 |
| `tests/fixtures/public_surface/surface-1.json` (novo) | A tabela |
| `tests/public_surface.py` (novo) | Comparação e geração das tabelas (`surface.py` e `render.py` do protótipo) |
| `tests/test_public_surface.py` (novo) | §6 |
| `tests/wheel_surface.py` (novo) | A conferência na wheel |
| `src/sawe/cli.py` | Só D-SP-2, **nos dois parsers**: `_parser` e `_chosen` |
| `src/sawe/composition.py` | Só declarações no `Protocol` `Runtime` |
| `tests/test_composition.py`, `test_review_pilot_host.py`, `test_dispatch_contracts_and_pilot.py` | As cinco expectativas de `2` para `1` |
| `.github/workflows/ci.yml` | No job `package`: `setup-opa` (1.23.2) e `python -I tests/wheel_surface.py …` depois de instalar a wheel. Nenhum job novo |
| `README.md` | Em "Using the CLI": link para a página e a correção de P-c. Em "Moving between versions", na entrada "1.0.0", a frase do §5.1 |
| `docs/architecture/README.md` | Uma linha no índice |
| `docs/architecture/current.md` | Uma linha na tabela de recursos, com D-SP-2 como decidida e as outras D-SP como propostas, e uma em "Como verificar". Mais as ratificações do §5.2 |
| `tests/test_g3_pilot_preparation.py`, `tests/test_compatibility.py` | Só as duas asserções de texto do §5.2 |

### 5.1 Frase na entrada "1.0.0"

A #98 já criou a entrada. Acrescente a ela, sem mudar o resto (CP-18 confere partes do texto):

> A command line that cannot be read now exits with 1 and prints one JSON error on stdout; 0.9.0 exits with 2 and prints none. In 1.0.0, 2 only means denied or refused.

### 5.2 Ratificações a registrar

Como nas PRs anteriores, a PR seguinte registra no `current.md` o que o merge ratificou:

| Decisões | Texto novo | Asserção que muda junto |
| --- | --- | --- |
| D-G3-1 | ratificada pelo mantenedor no merge da #97 (22/12/2026), na tabela de recursos e na seção de G-2 | `test_g3_pilot_preparation.py`: `"D-G3-1 (proposta)" in current` |
| D-CP-1 a D-CP-5 | ratificadas pelo mantenedor no merge da #98 (22/12/2026), na seção de compatibilidade | `test_compatibility.py`, CP-18: o item `"propostas"` |

A meta V1-06 continua aberta: falta a Parte B da #92.

## 6. Matriz de aceite

| ID | Cenário | Exigido |
| --- | --- | --- |
| SP-01 | Página e tabela | As tabelas da página são as geradas do JSON; divergência em qualquer direção falha |
| SP-02 | Cada linha de resposta do §3.1 | Pelo menos uma invocação real por `main`, com o código e os campos da tabela. **O próprio teste falha se uma linha não for exercitada** |
| SP-03 | Listas de itens (`pending[]`, `steps[]`, `operations[]`, `events[]`, `checks[]`, `observations[]`) | Pelo menos um caso com item: lista vazia não prova campo |
| SP-04 | Listas de valores | `state` igual a `journal.STATES`; `status` do `plan` igual a `planning.STATUSES`. As outras: cada valor exercitado ou ligado à constante do código |
| SP-05 | Opções | Cada opção enumerada é aceita pelo parser da composição certa; as de software, com `OrcaRuntime` |
| SP-06 | `check` pela CLI | `observed` com `0` e `denied` com `2` (P-d) |
| SP-07 | Código `2` | Só com `status` `denied` ou `refused`. O sentido é preso ao cenário: sem autorização, digest trocado, guarda com `--live` |
| SP-08 | Erro de uso: opção desconhecida, abreviada, argumento ausente, `--profile` sem valor, comando desconhecido e comando de extensão | `1`, um JSON no stdout, mensagem no stderr, nada criado no `--state-dir`. Com um e com **dois** runtimes |
| SP-09 | `doctor` | `0` se e só se todo `ok` é `true`; `1` caso contrário |
| SP-10 | `model verify` e `operation recover` | `0` e `1` como no §3 |
| SP-11 | `step` | As seis respostas, no documental e em `GuidedRuntime`; em `OrcaRuntime`, erro com `1` |
| SP-12 | Razões do `step` | Cada código enumerado, produzido pelo seu cenário |
| SP-13 | `Protocol` | Tudo o que `cli.py` e `composition.py` pedem a um runtime está declarado; `OrcaRuntime`, `GuidedRuntime` e `DocumentsHost` aceitam as assinaturas |
| SP-14 | Host mínimo | Um runtime de teste escrito só com os nomes do §4 responde a `next`, `check` e `dispatch --live`, e uma extensão chega a `Context.perform` |
| SP-15 | Wheel em ambiente limpo | Os 20 comandos respondem a `--help` com as opções. 16 respondem de fato, sem Orca, `gh` nem rede. `operation register`, `associate`, `close` e `recover` precisam do Orca: ali só se confere o erro. O módulo importado vem de `site-packages` |

**Mutações focais**, aplicadas de fato, cada uma pega por pelo menos um teste:
1. `refused` sair com `0`, e `denied` com `1`;
2. renomear um campo de cada um de `step`, `status`, `plan` e `next`;
3. renomear uma opção;
4. `model verify` não verificado sair com `0`;
5. voltar o erro de uso a `2` só em `_chosen`;
6. acrescentar um valor a uma lista fechada sem mudar a tabela;
7. tirar um método do `Protocol`;
8. apagar uma linha da página;
9. apagar o cenário de uma linha da tabela (SP-02 tem de falhar).

## 7. Gates

```
SAWE_REQUIRE_OPA=1 PYTHONPATH=src:tests:examples/documents python -m pytest -q
opa check --strict tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies
opa test tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies -v
git diff --check
```

E a matriz de compatibilidade, com as duas wheels:

```
sh tests/compat/build_env.sh "$PWD" HEAD /tmp/compat > /tmp/compat.env   # /tmp/compat não pode existir
. /tmp/compat.env
SAWE_REQUIRE_COMPAT=1 "$SAWE_COMPAT_CANDIDATE_PYTHON" -m pytest -q -p no:cacheprovider tests/test_compatibility.py
```

O `build_env.sh` constrói a partir do commit: rode depois de commitar.

Além desses: wheel construída, instalada em venv limpo e conferida por `tests/wheel_surface.py`; CI 12/12 (o `Compatibility` da #98 entrou na conta); `src/sawe_dev/`, `src/sawe_orca/`, `.clp`, Rego, golden, `PINNED`, SEPs, `pyproject.toml` e `user_version=1` sem diff.

## 8. Depois da #91

- A **#93** (piloto) roda sobre a versão candidata, depois da #91 e da Parte B da #92. O roteiro dela usa só campos desta tabela, mais os scripts do kit, que ficam fora do repositório.
- Corrigir a sugestão de `reconcile` para worker falho (R97-01) continua possível depois da 1.0.0, porque a escolha dos comandos sugeridos não é estável (§3).
