# SAWE — O que se pode pedir por nome

**Desde a 1.4.0, experimental.** Há uma só forma de pedir algo à `sawe`: um nome com versão e um JSON ([SEP-0006](sep/sep-0006-delimitacao-de-responsabilidade.md), D-SEP6-05; [especificação da E1-d](../specs/1.4.0/especificacao-gramatica.md)). Esta página diz o que cada nome recebe e responde.

A promessa de estabilidade da 1.x, com os seus comandos, opções e campos, **termina na 1.3.0**. Ela está na [versão desta página na tag `v1.3.0`](https://github.com/A11yDevs/sawe/blob/v1.3.0/docs/architecture/public-surface.md). Nenhum daqueles comandos existe mais, nem com outro nome.

**Isto não é uma promessa nova.** Os contratos por nome mudam entre releases, com aviso nas notas. Uma promessa de estabilidade pede decisão própria.

A fonte das tabelas é `tests/fixtures/public_surface/surface-2.json`. `tests/test_public_surface.py` a compara com o que os dois domínios respondem, e `tests/wheel_surface.py`, com a wheel instalada. Para mudar a página, mude o arquivo e copie o que `python tests/public_surface.py tests/fixtures/public_surface/surface-2.json` escreve.

## A forma

```sh
sawe [--profile NOME] [--consumer NOME] [--mode observe|execute] NOME@VERSÃO [--value] [--format json|human] [JSON]
```

- **`--profile` e `--consumer`** dizem para quem se pede. O consumidor é um escopo que o perfil declara: não prova quem pede. É mediação, e não isolamento ([detalhes e limites](current.md#consumidores)).
- **`--mode execute`** é exigido pelo que grava no journal (classe `local`). O padrão é `observe`.
- **Neutra** é a que responde sem perfil nem consumidor. As outras respondem `UNKNOWN_CAPABILITY` a quem não as tem na lista.
- **As pastas** são as de `XDG_CONFIG_HOME` e `XDG_STATE_HOME`. Não há opção para elas.
- **Ajuda:** `sawe --help`, sem perfil; com `--profile` e `--consumer`, o que aquele consumidor pode pedir; e `NOME@VERSÃO --help`, sobre um nome.
- **`reflect.*` e `compose.*`** vêm do [CTK](https://github.com/A11yDevs/ctk), que as descreve. `reflect.describe@1` dá os tipos completos de um nome, que valem mais que esta página.

## Resultados e códigos de saída

| Código | `status` |
| --- | --- |
| `0` | `ok` |
| `1` | `error`, `unknown`, `blocked`, `uncertain` |
| `2` | `denied`, `refused` |

A resposta é um JSON no stdout: `result` em `ok`; nos outros, `error` ou `reasons` com um código, e às vezes `details`. O texto de uma falha não sai por nome.

**Erro de uso.** Uma linha que não tem a forma acima, como um comando de antes da 1.4.0, sai com código `1`. O stdout fica vazio, e o stderr diz o que escrever. Nada é lido, gravado ou executado.

**Quando a configuração é recusada,** `sawe host.diagnose@1 '{}'` diz qual arquivo e por quê. Ela não precisa de perfil, que pode ser o que está errado, e não chama programa algum. `host.doctor@1`, que precisa, confere também o Orca, o `gh` e o OPA.

## Presets e perfil derivado (1.6.0, P1)

O formato do perfil não é um nome da superfície, mas a sua versão 2 muda o que a `sawe` lê:

```jsonc
{
  "schema_version": 2, "name": "sawe", "domain": "software-development",
  "preset": "dev.full-review@1",
  "config": { "repository": "A11yDevs/sawe" }
}
```

- **Preset.** Dado de um pacote, em JSONC estrito (comentários aceitos; chave repetida, número fora do inteiro de até nove dígitos, mais de 64 KiB e mais de 16 níveis recusados), com `schema: "sawe.preset@1"`, `id`, `version`, `domain`, `description`, `config`, `open` e `required`. O host o oferece no campo opcional `presets` de `sawe.composition.Runtime`, por `id@versão`; um host sem o campo não oferece nenhum. Os distribuídos são `dev.full-review@1`, `dev.review-by-impact@1` e `documents.checked-export@1`; um preset publicado não muda de conteúdo com o mesmo `id@versão`.
- **Pontos abertos.** `open` são caminhos de chaves separados por pontos a partir de `config`, sem um dentro de outro; `required` é um subconjunto dos abertos. O valor do perfil em um ponto aberto substitui o ponto inteiro (lista, objeto ou `null`, sem mistura); um valor que só leva a um ponto aberto tem de ser objeto; o resto é recusado, também com o valor igual. Exigidos nos de software: `repository`; no documental: `library`. Abertos nos de software: `repository`, `issue`, `integration_branches`, `required_checks`, `acp_validator`, `acp_validator_python`, `acp_role_types`, `report_links`, `finding_links` e `operations.consumers`; no segundo, também `variants.conditions`; no documental: `library` e `operations.consumers`.
- **Perfil.** `schema_version: 2` exige `preset` (`id@versão`) e aceita comentários; é lido pelo leitor estrito. A versão 1 continua lida pelo leitor JSON comum, como antes, e nada muda para ela. `approved` e `expires_at` continuam recusados. Depois da resolução, o perfil tem a configuração inteira em `config`, e o código do consumidor continua julgado depois da resolução (`CONSUMERS_INVALID`, `ROLE_ACTIONS`).
- **Códigos.** `PRESET_UNKNOWN` (preset não oferecido, ou outra versão; o texto lista os oferecidos do domínio), `PRESET_DOMAIN` (preset de outro domínio), `PRESET_INVALID` (arquivo de preset fora da forma ou `id@versão` em dois arquivos; só atinge quem nomeia um preset), `OVERRIDE_NOT_OPEN` (valor fora dos abertos, com o caminho) e `PARAMETER_MISSING` (falta ponto exigido). `host.whoami@1` diz o código; `host.diagnose@1` diz o texto, com o lugar. Um perfil fora da forma é `PROFILE_UNREADABLE`.
- **Volta para a 1.5.0.** Ela não lê um perfil da versão 2: responde `PROFILE_UNREADABLE`, sem efeito. Guarde a cópia do perfil da versão 1 para voltar; o journal não precisa ser restaurado.

## Nomes

`?` marca o que pode faltar. As tabelas trazem o que é exigido em toda resposta `ok`, salvo o que tem `?`; uma resposta pode ter mais campos, e quem consome ignora os que não conhece.

**`workflow.plan.check@1`** existe desde a 1.5.0. Avalia de nenhum a 64 passos, e só `valid` é `ok`: as outras respostas estão em `details.status` ([quais são](current.md#plano-proposto)). O `based_on` dela é o `base.sha256` de `workflow.plan@1`, que também o traz desde a 1.5.0. Lá, `base` é opcional no tipo, porque `planning.verify@1` recebe planos guardados de antes; na resposta ela vem sempre, e é `null` se nada foi avaliado.

**`host.diagnose@1`** tem dois campos desde a 1.5.0, que uma resposta da 1.4.0 não tem. `version` é a versão do pacote instalado, e falta se ele não tem metadados. `present`, só na verificação `journal`, diz se o arquivo existe, também quando `ok` é `false`. Falta se não dá para saber, por exemplo sem permissão na pasta: não saber não é `false`. Um journal ausente continua com `ok: true`, e a consulta não o cria. Se há outra coisa no lugar dele ou da pasta, como uma pasta ou um arquivo, `ok` é `false` e `present` também. O mesmo vale para um link quebrado no caminho, se ele impede criar o journal; `detail` diz qual é. Os dois vêm também em `details`, quando algo está errado.

**`workflow.status@1`** garante desde a 1.5.0, em cada operação pendente, `target` e `resource`, que a 1.4.0 já trazia. `resource` é `null` quando a operação não ocupa nenhum recurso.

**`workflow.context@1`** tem desde a 1.5.0 a entrada `stages`, que a 1.4.0 recusa com `INVALID_INPUT`. `reflect.describe@1` diz se ela existe. Só quem a pede recebe `now.stages`, com ou sem `compact`. Nenhum outro campo muda, e ele não conta para o tamanho que `compact` mira. O nome `now.stages` é reservado ao núcleo.

| `now.stages` | Quando |
| --- | --- |
| Ausente | Ninguém pediu, ou o domínio não informa etapas |
| `null` | O próximo passo foi retido, nenhuma PR foi lida, ou a PR está aberta e o HEAD ou a base são desconhecidos. O motivo está em `sources`, `gaps` ou `snapshot`. Também se o domínio respondeu fora da forma, e aí `gaps` traz `stages` com a razão `invalid` |
| Objeto | Nos outros casos. Com o trabalho acabado, `actions` é vazia |

- **`path`** são os relatos de que este trabalho precisa, na ordem do fluxo, ou `null` se ninguém declarou ordem. `report` diz de que revisão é o relato: `current`, a atual; `other`, só de outra, sem dizer qual veio antes; `none`, não há; `unknown`, não se sabe. `missing` diz se o fluxo ainda espera a etapa, e é `null` se o trabalho acabou ou se a classe dele não diz se aquela etapa é precisa. Um não se deduz do outro, e nenhum diz que o trabalho está certo.
- **`actions`** são as transições declaradas, na ordem declarada. `admitted` é `null` quando nada contrário se conhece e falta saber. `unmet` traz os fatos, com `found: null` se desconhecido; `because`, as razões que não são fatos, com `certain: false` se só há dúvida.
- **Admitida não é recomendada nem autorizada.** O próximo passo continua em `now.next`.

<!-- surface-2:start -->
| Nome | Classe | Entrada | Só no domínio |
| --- | --- | --- | --- |
| `host.whoami@1` | `query`, neutra | vazia | — |
| `host.diagnose@1` | `query`, neutra | vazia | — |
| `domain.list@1` | `query` | vazia | — |
| `domain.show@1` | `query` | `name` | — |
| `profile.list@1` | `query` | vazia | — |
| `profile.show@1` | `query` | `name` | — |
| `workflow.context@1` | `query` | `target`, `compact?`, `stages?` | — |
| `workflow.operation@1` | `query` | `operation` | — |
| `workflow.status@1` | `query` | vazia | — |
| `host.doctor@1` | `query` | vazia | — |
| `workflow.reconcile.preview@1` | `query` | `operation` | `software-development` |
| `workflow.plan@1` | `query` | `target`, `goal?`, `max_depth?`, `max_states?`, `pddl?`, `ir?` | — |
| `workflow.plan.check@1` | `query` | `target`, `steps[].action`, `steps[].capability?`, `steps[].purpose?`, `goal?`, `catalog?`, `based_on?` | — |
| `planning.verify@1` | `query`, neutra | `workflow.plan.output@1` | — |
| `workflow.next@1` | `local` | `target`, `compact?` | — |
| `workflow.register@1` | `local` | `target`, `dispatch`, `purpose`, `finding?` (software-development), `head?` (software-development), `base?` (software-development) | — |
| `workflow.track@1` | `local` | `operation` | — |
| `workflow.associate@1` | `local` | `operation`, `pr` (software-development) | `software-development` |
| `workflow.reconcile@1` | `local` | `operation` | `software-development` |

| Nome | Campo exigido em `ok` | Valor |
| --- | --- | --- |
| `host.whoami@1` | `recognized` | booleano |
| `host.whoami@1` | `why` | texto ou `null` |
| `host.whoami@1` | `consumer` | texto ou `null` |
| `host.whoami@1` | `profile` | texto ou `null` |
| `host.whoami@1` | `assurance` | texto |
| `host.diagnose@1` | `version?` | texto |
| `host.diagnose@1` | `checks[].check` | texto |
| `host.diagnose@1` | `checks[].ok` | booleano |
| `host.diagnose@1` | `checks[].present?` | booleano |
| `domain.list@1` | `domains` | lista |
| `domain.show@1` | `name` | texto |
| `domain.show@1` | `version` | texto |
| `domain.show@1` | `capabilities` | lista |
| `profile.list@1` | `profiles` | lista |
| `profile.show@1` | `name` | texto |
| `profile.show@1` | `domain` | texto |
| `profile.show@1` | `config_keys` | lista |
| `workflow.context@1` | `domain` | texto |
| `workflow.context@1` | `work_unit` | texto |
| `workflow.context@1` | `profile` | texto |
| `workflow.context@1` | `now.next` | texto ou `null` |
| `workflow.context@1` | `now.next_kind` | texto |
| `workflow.context@1` | `now.stages?` | objeto ou `null` |
| `workflow.context@1` | `now.stages?.path` | lista ou `null` |
| `workflow.context@1` | `now.stages?.path[].stage` | texto |
| `workflow.context@1` | `now.stages?.path[].report` | texto |
| `workflow.context@1` | `now.stages?.path[].missing` | booleano ou `null` |
| `workflow.context@1` | `now.stages?.actions[].action` | texto |
| `workflow.context@1` | `now.stages?.actions[].stage` | texto |
| `workflow.context@1` | `now.stages?.actions[].capability` | texto ou `null` |
| `workflow.context@1` | `now.stages?.actions[].human_only` | booleano |
| `workflow.context@1` | `now.stages?.actions[].admitted` | booleano ou `null` |
| `workflow.context@1` | `now.stages?.actions[].unmet[].fact` | texto |
| `workflow.context@1` | `now.stages?.actions[].unmet[].expected` | booleano |
| `workflow.context@1` | `now.stages?.actions[].unmet[].found` | booleano ou `null` |
| `workflow.context@1` | `now.stages?.actions[].because[].reason` | texto |
| `workflow.context@1` | `now.stages?.actions[].because[].certain` | booleano |
| `workflow.context@1` | `snapshot` | objeto |
| `workflow.context@1` | `sources` | objeto |
| `workflow.context@1` | `gaps` | lista |
| `workflow.operation@1` | `operation_id` | texto |
| `workflow.operation@1` | `state` | texto |
| `workflow.operation@1` | `capability` | texto |
| `workflow.operation@1` | `target` | texto |
| `workflow.operation@1` | `profile` | texto ou `null` |
| `workflow.operation@1` | `domain` | texto |
| `workflow.operation@1` | `unit_id` | texto |
| `workflow.operation@1` | `dispatch_id` | texto ou `null` |
| `workflow.operation@1` | `events[].at` | número |
| `workflow.operation@1` | `events[].kind` | texto |
| `workflow.operation@1` | `events[].by` | objeto ou `null` |
| `workflow.status@1` | `journal` | objeto |
| `workflow.status@1` | `pending[].operation_id` | texto |
| `workflow.status@1` | `pending[].state` | texto |
| `workflow.status@1` | `pending[].target` | texto |
| `workflow.status@1` | `pending[].resource` | texto ou `null` |
| `workflow.status@1` | `pending_elsewhere` | inteiro |
| `host.doctor@1` | `checks[].check` | texto |
| `host.doctor@1` | `checks[].ok` | booleano |
| `workflow.reconcile.preview@1` | `observations` | lista |
| `workflow.plan@1` | `shadow` | booleano |
| `workflow.plan@1` | `domain` | texto |
| `workflow.plan@1` | `work_unit` | texto ou `null` |
| `workflow.plan@1` | `profile` | texto |
| `workflow.plan@1` | `status` | texto |
| `workflow.plan@1` | `reasons[].code` | texto |
| `workflow.plan@1` | `comparison.result` | texto |
| `workflow.plan@1` | `steps[].action` | texto |
| `workflow.plan@1` | `steps[].capability` | texto ou `null` |
| `workflow.plan@1` | `steps[].stage` | texto |
| `workflow.plan@1` | `steps[].human_only` | booleano |
| `workflow.plan@1` | `steps[].expected_only` | booleano |
| `workflow.plan@1` | `steps[].predicted_only` | booleano |
| `workflow.plan@1` | `base?` | objeto ou `null` |
| `workflow.plan@1` | `base?.sha256` | texto |
| `workflow.plan.check@1` | `shadow` | booleano |
| `workflow.plan.check@1` | `domain` | texto |
| `workflow.plan.check@1` | `work_unit` | texto ou `null` |
| `workflow.plan.check@1` | `profile` | texto |
| `workflow.plan.check@1` | `status` | texto |
| `workflow.plan.check@1` | `reasons[].code` | texto |
| `workflow.plan.check@1` | `steps[].action` | texto |
| `workflow.plan.check@1` | `steps[].capability` | texto ou `null` |
| `workflow.plan.check@1` | `steps[].stage` | texto |
| `workflow.plan.check@1` | `steps[].human_only` | booleano |
| `workflow.plan.check@1` | `steps[].expected_only` | booleano |
| `workflow.plan.check@1` | `steps[].predicted_only` | booleano |
| `workflow.plan.check@1` | `steps[].admitted` | booleano |
| `workflow.plan.check@1` | `base.sha256` | texto |
| `planning.verify@1` | `status` | texto |
| `workflow.next@1` | `work_unit` | texto |
| `workflow.next@1` | `next` | texto |
| `workflow.next@1` | `next_kind` | texto |
| `workflow.register@1` | `created` | booleano |
| `workflow.register@1` | `operation_id` | texto |
| `workflow.register@1` | `state` | texto |
| `workflow.register@1` | `target` | texto |
| `workflow.track@1` | `operation_id` | texto |
| `workflow.track@1` | `state` | texto |
| `workflow.track@1` | `observation.worker.status` | texto |
| `workflow.track@1` | `observation.delivery.status` | texto |
| `workflow.track@1` | `observation.objective.status` | texto |
| `workflow.reconcile@1` | `observations` | lista |
<!-- surface-2:end -->

## Contrato de composição em Python

Também experimental. Um domínio é servido por um host, que entrega objetos já construídos:

| Nome | O que é |
| --- | --- |
| `sawe.capabilities.main(argv, *, runtimes, config_dir=None, state_dir=None)` | Atende uma linha e devolve o código de saída. As pastas são do host; sem elas, valem as do XDG. Levanta `CompositionError` se dois runtimes servem o mesmo domínio |
| `sawe.composition.Runtime` | O que um domínio pode ter. Só `domain` é obrigatório; `presets` é opcional e, sem ele, o host não oferece nenhum. O que falta não é oferecido |

`examples/documents/documents_demo.py` é um host inteiro.
