# SAWE — Superfície pública da 1.0.0

**Válida a partir da 1.0.0.** Define a superfície pública estável exigida pela [SEP-0001 §6.1](sep/sep-0001-escopo-1.0.0.md#61-superfície-pública-v1-d1) ([#91](https://github.com/A11yDevs/sawe/issues/91), épico [#88](https://github.com/A11yDevs/sawe/issues/88), meta V1-01).

A fonte canônica das tabelas abaixo é `tests/fixtures/public_surface/surface-1.json` (verificada contra esta página por `tests/test_public_surface.py`; o que resta dela, contra invocações reais e contra a wheel instalada, por `tests/wheel_surface.py`). Nada fora desta página é estável (D-SP-1). A decisão D-SP-2 foi **decidida pelo mantenedor em 22/12/2026**; as demais (D-SP-1 e D-SP-3 a D-SP-8) foram **ratificadas pelo mantenedor no merge da #99 (22/12/2026)**.

> **Decidido para a 1.4.0.** Pela [SEP-0006](sep/sep-0006-delimitacao-de-responsabilidade.md) (D-SEP6-05), ratificada em 30/12/2026, a promessa desta página termina na 1.3.0: a gramática de comandos sai, sem alias, e fica só a interface por nome, `NOME@VERSÃO`. Até a PR que faz a troca, esta página diz o que está em `main`. Os contratos por nome continuam experimentais na 1.4.0: mudam entre releases só com aviso nas notas, e uma promessa nova de estabilidade pede decisão própria.

<!-- public-surface:went:start -->
> **O que já saiu (1.4.0, em desenvolvimento, [E1-c](../specs/1.4.0/especificacao-corte.md)).** O SAWE não executa mais. Saíram os comandos `check`, `dispatch`, `step`, `operation close` e `operation recover`, e as opções `--authorization`, `--config` e `--bindings`: cada um responde erro de uso, com código `1`. Em `domain show`, `capabilities` é uma lista de nomes. Saíram também `worker`, `review publish` e `python -m sawe_orca.grants`, que eram experimentais, e o que o contrato em Python tinha para executar: de `Runtime`, `capabilities`, `capability`, `attestations`, `close`, `recover`, `settling`, `not_started`, `undelivered`, `unanswered`, `guided_parameters`, `guided_operations`, `supports_bindings` e `supports_guided`; `Context.perform`; e `sawe.guided`. O resto desta página ainda responde como está aqui, até a E1-d. O texto e as tabelas abaixo são o registro da 1.x.
<!-- public-surface:went:end -->

## O que "estável" significa na 1.x (D-SP-3)

- Um comando, opção, código de saída ou campo enumerado nesta página não some, não muda de tipo nem muda de sentido na série 1.x.
- Campos, opções e comandos novos podem surgir em versões 1.x; quem consome deve ignorar chaves que não conhece.
- Uma lista de valores enumerada na coluna **Valor** é **fechada**. A lista `reasons` é **aberta**: códigos novos podem surgir, e os códigos existentes não mudam de sentido.
- **Não são estáveis:** textos livres de `message`, `note`, `detail` e `--help`, a ordem das chaves JSON e qualquer campo que não esteja enumerado nas tabelas abaixo.
- Conteúdo de domínio (`receipt`, `facts`, `expectation` e o interior de `proposal`) segue os seus próprios identificadores versionados (`sawe.guided-proposal@1`, contratos `id@versão`) ou fica fora da garantia desta página (D-SP-8).

## CLI: opções globais, códigos de saída e erro

**Opções globais:** `--config-dir`, `--state-dir`, `--authorization` e o alias `--config`. Opções são aceitas apenas pelo nome inteiro (`allow_abbrev=False`).

**Códigos de saída:**

| Código | Sentido |
| --- | --- |
| `0` | A pergunta foi respondida. Inclui `plan` que se abstém e `step` `blocked`: leia `status`. |
| `1` | Erro (`status: error`), erro de uso (`type: UsageError`, D-SP-2), `doctor` com alguma verificação `ok: false`, `model verify` diferente de `verified`, ou `operation recover` fora de `list`, `would_recover` e `recover`, ou, com `--not-started`, fora de `would_settle` e `not_started`, ou `operation close` com `--undelivered` ou `--unanswered` que não encerrou. |
| `2` | Negado pela política ou autorização (`status: denied`), ou passo guiado recusado com `--live` (`status: refused`). |

**Erro e erro de uso (D-SP-2):** toda invocação que não seja `--help` escreve um único JSON no stdout. Em erro ou erro de uso, sai com código `1` e traz `status` (`"error"`), `type`, `message` e `note`, todos texto. Os valores de `type` não são estáveis. No erro de uso, a ajuda resumida e a mensagem do parser seguem no stderr e nenhum arquivo é criado em `--state-dir`.

**Nota sobre `step` (D-SP-6):** o comando `step`, seus códigos e campos são estáveis em qualquer composição que sirva um runtime com `supports_guided = True`. Na CLI `sawe` instalada por padrão, `step` aparece em `sawe --help`, mas `OrcaRuntime` não declara `supports_guided`, de modo que a invocação ali responde com erro (código `1`). Os hosts piloto (`guided_main`, `pilot_main`, `pilot_runtime`) continuam experimentais.

**Razões do `step` (`reasons[].code`):**
- do núcleo: `not_planned`, `abstention`, `bindings_incomplete`, `disagrees_with_propose`, `human_only`, `predicted`, `proposal_changed`, `operation_exists`;
- do domínio de software: `no_direct_capability`, `purpose_undeclared`, `purpose_mismatch`, `purpose_not_of_stage`.

Em `denied`, `reasons` traz os códigos retornados pela política do perfil, que não faz parte do pacote.

Em `step`, `operations[].commands` traz sempre nomes de comandos desta tabela; **quais** deles aparecem em cada situação não é estável.

## Comandos e campos

São 20 comandos. `lista[].campo` significa "em cada item da lista"; `(software)` significa garantido apenas no domínio de software; `(se houver)` indica chave opcional por item.

### Comandos e opções

<!-- public-surface:commands:start -->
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
| `operation close` | `operation` | `--profile`, `--reason`, `--unanswered`, `--undelivered` | — |
| `operation recover` | `operation` | `--profile`, `--dispatch`, `--not-started`, `--reason`, `--dry-run` | — |
| `status` | — | — | — |
| `doctor` | — | — | — |
| `reconcile` | — | `--dry-run` | — |
| `check` | `target` | `--profile`, `--capability` | `--issue`, `--task`, `--worktree`, `--agent`, `--model` |
| `dispatch` | `target` | `--profile`, `--capability`, `--live` | `--issue`, `--task`, `--worktree`, `--agent`, `--model` |
| `plan` | `target` | `--profile`, `--goal`, `--max-depth`, `--max-states`, `--pddl`, `--ir`, `--bindings` | — |
| `model verify` | `file` | — | — |
| `step` | `target` | `--profile`, `--goal`, `--max-depth`, `--max-states`, `--confirm`, `--live` | — |
<!-- public-surface:commands:end -->

**`operation recover --not-started` (desde a 1.2.0, [#114](https://github.com/A11yDevs/sawe/issues/114)):** a opção nova só acrescenta. Sem ela, o comando responde como na 1.0.0, com a mesma lista fechada de `kind`; com ela, `kind` é `would_settle` ou `not_started`, também uma lista fechada, ou o comando sai com código `1` e um `code`. Os valores de `code` não são enumerados aqui.

**`operation close --undelivered DISPATCH` (desde a 1.2.0, [#114](https://github.com/A11yDevs/sawe/issues/114)):** também só acrescenta. Quando encerra, responde com código `0` e os campos de sempre, com `state` igual a `abandoned`. Quando não encerra, sai com código `1`, `kind` e `code`.

**`operation close --unanswered CHAMADA` (desde a 1.2.0):** só acrescenta, e responde como `--undelivered`. As duas opções não vão juntas.

### Respostas e campos JSON

<!-- public-surface:fields:start -->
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
| `operation close` | `0` | traz `operation_id` | `operation_id` | texto |
| `operation close` | `0` | traz `operation_id` | `state` | `intended`, `submitted`, `worker_completed`, `uncertain`, `committed`, `failed`, `not_committed`, `abandoned` |
| `operation close` | `1` | nos outros casos | `operation` | texto |
| `operation close` | `1` | nos outros casos | `kind` | texto |
| `operation close` | `1` | nos outros casos | `code` | texto |
| `operation recover` | `0` | `kind`: `list`, `would_recover`, `recover` | `operation` | texto |
| `operation recover` | `0` | `kind`: `list`, `would_recover`, `recover` | `kind` | `list`, `would_recover`, `recover` |
| `operation recover` | `0` | `kind`: `list`, `would_recover`, `recover` | `candidates` | lista |
| `operation recover` | `0` | `kind`: `would_settle`, `not_started`; com `--not-started` | `operation` | texto |
| `operation recover` | `0` | `kind`: `would_settle`, `not_started`; com `--not-started` | `kind` | `would_settle`, `not_started` |
| `operation recover` | `0` | `kind`: `would_settle`, `not_started`; com `--not-started` | `candidates` | lista |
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
| `step` | `0` ou `2` | traz `operations` | `operations[].publication` (se houver) (software) | objeto |
<!-- public-surface:fields:end -->

## Fora da superfície

- **Experimental:** `demo`; os nomes com versão que a `sawe` aceita no lugar de um comando, como `workflow.plan@1` (desde a 1.3.0; SEP-0005, C3a), com `--mode`, `--consumer` (desde a 1.4.0; [SEP-0006](sep/sep-0006-delimitacao-de-responsabilidade.md)), os seus tipos, as respostas, as frases da saída de erro e o campo `operations.consumers.<nome>.capabilities` do perfil, que são mediação, e não isolamento: o nome de um consumidor limita o que se pede, e não prova quem pede; `worker dispatch` e `review publish`; `python -m sawe_orca.grants configuration` (desde a 1.3.0; SEP-0005, C3g; opções `--profile`, `--capability` e `--config-dir`, enumerados do mesmo modo que os dos próximos); `python -m sawe_orca.grants publish` (SEP-0004, lote E4; argumento `operation` e opções `--profile`, `--body-file`, `--state-dir`, `--output`, `--hours` e `--config-dir`, enumerados do mesmo modo que os dos próximos); `python -m sawe_orca.grants settle` (desde a 1.2.0, [#114](https://github.com/A11yDevs/sawe/issues/114); argumento `operation` e opções `--profile`, `--state-dir`, `--output`, `--hours` e `--config-dir`, enumerados do mesmo modo que os do próximo); `python -m sawe_orca.grants review` (desde a 1.1.0, [#106](https://github.com/A11yDevs/sawe/issues/106); argumento `target` e opções `--profile`, `--purpose`, `--agent`, `--model`, `--output`, `--hours` e `--config-dir`, enumerados em `experimental` no `surface-1.json`, sem garantia de estabilidade); no host piloto, `worker permissions show`, `worker permissions apply`, `worker permissions check`, `worker permissions log` e `worker permissions remove` (desde a 1.1.0, [#107](https://github.com/A11yDevs/sawe/issues/107) e, para o OpenCode, [#108](https://github.com/A11yDevs/sawe/issues/108); opções `--profile`, `--purpose`, `--agent`, `--worktree`, `--operation` e `--refused`, enumeradas do mesmo modo); os campos `notes`, `dispatch` e `cause` da resposta de um despacho, também quando ela é de erro, `outcome: "not_sent"`, `reason` e `call_id` do erro de `review publish` quando nada foi enviado (desde a 1.2.0), `task_text` de `worker permissions show` e `warnings` de `apply` e `check` (desde a 1.2.0, [#116](https://github.com/A11yDevs/sawe/issues/116) e [#118](https://github.com/A11yDevs/sawe/issues/118)); `permissions_in_force` na observação de `operation track`, e `source` e `unread` em `worker permissions log` (desde a 1.2.0, [#119](https://github.com/A11yDevs/sawe/issues/119)); as opções que o host piloto acrescenta ao `step` (`--task`, `--worktree`, `--agent`, `--model`, `--supersedes`); as entradas Python dos hosts piloto (`guided_main`, `permissions_main`, `pilot_main`, `pilot_runtime`); o texto PDDL e os digests de `pddl`; o resto da API Python.
- **Interno:** arquivos `.clp`, tabelas oráculo, `row` e o resto dos traços de decisão. Apenas as versões nos traços são públicas.
- **Presentes e não prometidos:** todo campo que não está nas tabelas acima, inclusive `pr` e `required_checks` em `next`, `goal` em `context`, e `parameters` e `receipt` em `operation show`.

## Contrato mínimo de composição em Python (D-SP-7)

| Nome | O que é estável |
| --- | --- |
| `sawe.cli.main(argv=None, *, runtimes=(), extensions=())` | Devolve o código de saída; levanta `SystemExit` em `--help` (`0`) e erro de uso (`1`), e `CompositionError` numa composição contraditória |
| `sawe.composition.Composition(runtimes, extensions, reserved)` | A construção e as recusas dela |
| `sawe.composition.Runtime` | Obrigatórios: `domain`, `capabilities`, `capability`. Opcionais: `attestations`, `options`, `parameters`, `record`, `next`, `compact`, `context`, `register`, `track`, `associate`, `close`, `recover`, `settling`, `not_started`, `undelivered` e `unanswered` (os quatro desde a 1.2.0), `status`, `doctor`, `reconcile`, `plan`, `guided_parameters`, `guided_operations`, `supports_dry_run`, `supports_bindings`, `supports_guided` |
| `sawe.composition.Extension` | `namespace`, `help`, `domain`, `register_commands` |
| `sawe.cli.Context` | `perform(capability, target, parameters=None, *, live=False, basis=None)`, `args`, `profile` |
| Tipos das assinaturas | `sawe.engine.Capability(observe, execute)` (desde a 1.2.0, com um terceiro campo opcional e experimental, `notes`, que devolve `{"stage", "text"}`); `sawe.engine.Action` (`name`, `target`, `parameters`, `basis`); `ProjectProfile` (`name`, `config`); `sawe.guided.Blocked(code, **detail)` |

`Journal`, `JournalReading`, `Limits` e `ConfigLayout` chegam ao runtime como argumentos, mas os métodos deles não são estáveis. Um domínio completo como `examples/documents` usa também módulos experimentais (`sawe.coordination`, `sawe.planning`, `sawe.managed` e outros) e pode precisar de ajuste numa 1.x.

## Decisões

| ID | Estado | Decisão |
| --- | --- | --- |
| **D-SP-1** | ratificada no merge da #99 (22/12/2026) | Fonte única em `tests/fixtures/public_surface/surface-1.json`; as tabelas desta página são geradas dela e verificadas em teste. Nada fora desta página é estável. |
| **D-SP-2** | **decidida pelo mantenedor em 22/12/2026** | Erro de uso sai com código `1` (nos dois parsers: `_parser` e `_chosen`), escrevendo `{"status": "error", "type": "UsageError", "message", "note"}` no stdout e ajuda/mensagem no stderr; `2` fica exclusivo para negado ou recusado. |
| **D-SP-3** | ratificada no merge da #99 (22/12/2026) | Definição de estabilidade na 1.x descrita na primeira seção desta página. |
| **D-SP-4** | ratificada no merge da #99 (22/12/2026) | As opções enumeradas fazem parte do comando; opções de software em coluna própria; opções acrescentadas pelo host piloto ao `step` permanecem experimentais. |
| **D-SP-5** | ratificada no merge da #99 (22/12/2026) | Campos escolhidos para decidir o próximo passo, acompanhar operação e auditar; em `plan`, digests estáveis são os de `model` (IR versionada), não os de `pddl`. |
| **D-SP-6** | ratificada no merge da #99 (22/12/2026) | `step` é estável em composições que o servem; os hosts piloto continuam experimentais; a CLI padrão lista `step` no `--help` e responde erro (`1`). |
| **D-SP-7** | ratificada no merge da #99 (22/12/2026) | Contrato mínimo de composição em Python listado acima, com `Protocol` `Runtime` declarando tudo o que `cli.py` e `composition.py` pedem. |
| **D-SP-8** | ratificada no merge da #99 (22/12/2026) | Conteúdo de domínio (`receipt`, `facts`, `expectation`, interior de `proposal`) segue seus próprios identificadores versionados ou fica fora desta página. |
