# SEP-0005, fatia C3a, primeira parte — Fichas das capacidades

**Data:** 30/12/2026. **Estado:** ratificada em 30/12/2026, no merge da [#178](https://github.com/A11yDevs/sawe/pull/178), anexa à [especificação](especificacao-c3a-1.md), §6 (R178-06).
**De onde vem cada coluna,** sem uma segunda fonte: a ação e a entrada, do [inventário, §2.1](inventario.md#21-superfície-estável); a classe, de `sawe.mediation.ACTIONS`; os campos de saída, da superfície pública (`tests/fixtures/public_surface/surface-1.json`); os resultados, do [inventário, §3.1](inventario.md#31-resultado-de-cada-resposta-atual). O teste da C3A-28 compara esta página com elas.

## 1. Regras comuns

- **Tipos.** Cada capacidade tem `NOME.input@1` e `NOME.output@1`, e `NOME.details@1` se a tabela disser. Para `workflow.plan@1` são `workflow.plan.input@1` e assim por diante. O tipo é nominal: dois tipos de mesma forma não se ligam em uma composição.
- **A única ligação entre as 18** é `workflow.plan@1` → `planning.verify@1`, cuja entrada é `workflow.plan.output@1`. As outras ficam para quando alguém precisar.
- **Entrada:** fechada. Perfil, papel, modo, pastas, autorização e confirmação não são campos.
- **Campos do domínio:** o runtime os acrescenta, e o tipo leva o nome do domínio na frente, como `documents-demo.workflow.register.input@1`. Assim, a entrada de um domínio não serve em outro nem por acaso. O catálogo é montado para o domínio do perfil.
- **Saída:** exige os campos da tabela, com o seu tipo, e deixa o resto aberto, porque os domínios já acrescentam campos às respostas. Um campo a mais não é contrato até entrar na superfície pública.
- **`details`** só existe em um resultado que não é `ok`. Nas cinco `local` é sempre `sawe.recording@1`, fechado e com tudo opcional: `prepared` (só `true`), `recorded` (`seen` ou `unknown`), `state`, `unmet`, `missing` e `operation` (o ID e a consulta com que observá-la, quando o pedido é recusado depois de gravar algo, ou porque a execução já está registrada de outro modo). `prepared` sem `recorded`, em uma falha, quer dizer que a leitura não achou nada além do registro prévio. `seen` é um registro novo na operação do pedido; `unknown`, que não se sabe ([especificação, §7.4](especificacao-c3a-1.md#74-quando-algo-falha-depois-de-gravar)).
- **`observed` não é um valor.** Uma proposta e uma decisão de política vão em `details`: não alimentam uma composição nem saem com `--value`.

**Resultados que qualquer uma pode dar,** e que as fichas não repetem: os do CTK ([especificação, §7.3](especificacao-c3a-1.md#73-a-invocação-no-ctk-030)); e, nas 17 não neutras, `denied` com `POLICY_UNAVAILABLE` ou as razões de `consumer.rego`, e `error` com `REQUEST_FAILED`. Nas cinco `local`, também `uncertain` com `AFTER_RECORD`. Nas que recebem `operation`, também `error` com `UNKNOWN_OPERATION`.

## 2. As fichas

`?` marca o que é opcional. Só `pending_elsewhere` não está na superfície pública: é o campo que o `sawe-role`, retirado na 1.4.0, já usava.

<!-- c3a:cards:start -->
| Capacidade | Classe | Entrada | Campos exigidos em `ok` | Outros resultados próprios |
| --- | --- | --- | --- | --- |
| `domain.list@1` | `query` | vazia | `domains` | — |
| `domain.show@1` | `query` | `name` | `name`, `version`, `capabilities` | `error`, `NOT_FOUND` |
| `profile.list@1` | `query` | vazia | `profiles` | — |
| `profile.show@1` | `query` | `name` | `name`, `domain`, `config_keys` | `error`, `NOT_FOUND` |
| `workflow.context@1` | `query` | `target`, `compact?` e os do domínio | `domain`, `work_unit`, `profile`, `now.next`, `now.next_kind`, `snapshot`, `sources`, `gaps` | — |
| `workflow.operation@1` | `query` | `operation` | `operation_id`, `state`, `capability`, `target`, `profile`, `domain`, `unit_id`, `dispatch_id`, `events[].at`, `events[].kind`, `events[].by` | — |
| `workflow.status@1` | `query` | vazia | `journal`, `pending[].operation_id`, `pending[].state`, `pending_elsewhere` | — |
| `host.doctor@1` | `query` | vazia | `checks[].check`, `checks[].ok` | `blocked`, se uma conferência falha, com `checks` em `details` |
| `workflow.reconcile.preview@1` | `query` | `operation` | `observations` | `refused`, `NOT_MEDIATED` |
| `workflow.check@1` | `query` | `target`, `capability?` e os do domínio | nunca é `ok` | `observed`, com `allowed` em `details`; `denied`, com as razões da política dos efeitos |
| `workflow.plan@1` | `query` | `target`, `goal?`, `max_depth?`, `max_states?`, `pddl?`, `ir?`, `bindings?` | `shadow`, `domain`, `work_unit`, `profile`, `status`, `reasons[].code`, `comparison.result`, `steps[].action`, `steps[].capability`, `steps[].stage`, `steps[].human_only`, `steps[].expected_only`, `steps[].predicted_only` | `blocked` (`unsolvable_in_model`), `unknown` (`search_limit`, `abstain`), `error` (`invalid_model`), com a resposta em `details` |
| `planning.verify@1` | `query`, neutra | `workflow.plan.output@1` | `status` | `refused` (`invalid`, `mismatch`), `unknown` (`incomplete`), com `status` e `code` em `details` |
| `workflow.propose@1` | `query` | `target`, `goal?`, `max_depth?`, `max_states?` e os do domínio | `guided`, `status`, `work_unit.domain`, `work_unit.id`, `goal`, `reasons`, `comparison.result` | `observed` (`proposed`), com `proposal` e `proposal_sha256` em `details`; `blocked` ou `unknown`, pela razão |
| `workflow.next@1` | `local` | `target`, `compact?` | `work_unit`, `next`, `next_kind` | — |
| `workflow.register@1` | `local` | `target`, `dispatch`, `purpose` e os do domínio | `created`, `operation_id`, `state`, `target` | `refused`, `RECORDED_OTHERWISE`, se a execução já está registrada com outra finalidade, outro alvo ou outros achados; nada muda. Repetir o mesmo é `ok`, com `created: false` |
| `workflow.track@1` | `local` | `operation` | `operation_id`, `state`, `observation.worker.status`, `observation.delivery.status`, `observation.objective.status` | `refused`, `NOT_ADMITTED` ou `NOT_MEDIATED`; `unknown`, `STATE_UNKNOWN` ou `CHANGED_MEANWHILE` |
| `workflow.associate@1` | `local` | `operation` e os do domínio | os do domínio | os de `workflow.track@1` |
| `workflow.reconcile@1` | `local` | `operation` | `observations` | os de `workflow.track@1` |
<!-- c3a:cards:end -->

- **`workflow.next@1` com `ok`** não quer dizer que há algo a fazer: `next_kind` diz `waiting`, `reconciliation` ou o que for, e quem consome precisa ler.
- **`workflow.next@1` não tem atribuição.** Ele guarda a unidade de trabalho, que não tem histórico; os registros de uma operação dizem por quem foram pedidos, em `events[].by`.
- **`workflow.register@1` confere tudo antes de gravar.** Se a unidade de trabalho ainda não está guardada, ela é a preparação: é gravada, e o pedido é julgado de novo antes de a execução ser adotada. Um runtime cujo `register` não aceita `mediated` não a oferece.
- **`denied` tem duas origens em `workflow.check@1`.** Com `details`, a resposta é a decisão sobre o efeito, que é o que se perguntou. Sem, a política do papel não deixou perguntar.
- **`workflow.propose@1` com `unknown`** segue o inventário: `abstention`, e `not_planned` por `abstain` ou `search_limit`. A confirmação e a execução da proposta continuam só no comando atual, por uma pessoa.
- **Um código que ninguém previu** é `unknown`, e nunca `ok`.

### 2.1 Exemplos de entrada

Cada um vale contra o tipo da capacidade, sem os campos do domínio, e vai em `examples` do descritor.

| Capacidade | Exemplo |
| --- | --- |
| `domain.list@1`, `profile.list@1`, `workflow.status@1`, `host.doctor@1` | `{}` |
| `domain.show@1`, `profile.show@1` | `{"name":"demo"}` |
| `workflow.context@1`, `workflow.next@1` | `{"target":"EXAMPLE/REPO#1","compact":true}` |
| `workflow.check@1`, `workflow.propose@1` | `{"target":"EXAMPLE/REPO#1"}` |
| `workflow.plan@1` | `{"target":"EXAMPLE/REPO#1","ir":true}` |
| `workflow.register@1` | `{"target":"EXAMPLE/REPO#1","dispatch":"ctx_1","purpose":"implementation"}` |
| `workflow.operation@1`, `workflow.track@1`, `workflow.associate@1`, `workflow.reconcile@1`, `workflow.reconcile.preview@1` | `{"operation":"op_1"}` |
| `planning.verify@1` | A resposta de `workflow.plan@1` com `ir`, guardada como fixture |

## 3. Por que cada neutra é neutra

| Capacidade | O que lê | Por que não diz nada do estado gerenciado |
| --- | --- | --- |
| `planning.verify@1` | Só o valor recebido | `sawe.planning_ir.verify` já é pura: não planeja nem abre catálogo, perfil ou journal. O comando atual abre um arquivo, e a capacidade não |
| `host.whoami@1` | O contexto da chamada | Só fala de quem chama, e só do que o perfil lhe deu |
| `reflect.list@1`, `reflect.describe@1`, `reflect.validate@1`, `reflect.help@1` | O catálogo visível | Mostram a mesma visão da invocação |
| `compose.check@1`, `compose.run@1` | A definição e o catálogo visível | Cada folha tem a sua mediação |

`host.doctor@1`, `profile.list@1` e `domain.list@1` **não** são neutras: dizem o que a instalação tem.

## 4. Como um contrato experimental muda

| Mudança | O que pede |
| --- | --- |
| Texto, descrição ou exemplo | Nada. O digest do catálogo já deixa o exemplo de fora |
| Campo opcional novo na entrada, ou campo novo na saída | Linha nas notas da release. O digest muda |
| Campo exigido novo na entrada; campo de saída retirado ou de outro tipo; outro resultado para a mesma situação; outra classe | Um `@N` novo, com o anterior mantido por uma release. **Ou** uma ruptura experimental: decisão do mantenedor, escrita nas notas com o que quebra e o que fazer, e qualificada como qualquer mudança |
| Outra ação de hoje para o mesmo nome | Nunca. É outro nome |

Os nomes no perfil e na política não mudam em nenhum caso. Quando deixarem de ser experimentais, os nomes entram na superfície estável por decisão própria.
