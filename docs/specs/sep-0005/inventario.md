# SEP-0005, fatia C0 — Inventário da superfície e mapa dos caminhos

**Pacotes:** P1 e P2 do [plano da C0](plano-c0.md#3-pacotes-de-trabalho). **Base lida:** `main@b8ce5a9`, com a 1.2.0 publicada.
**Relação:** [SEP-0005](../../architecture/sep/sep-0005-reflective-composable-capabilities.pt-br.md), §4.1, §6.2, §7.3 e §11.

É um retrato para decidir, e não um contrato. Os IDs e os nomes de tipos são candidatos, e a C1 e a C3a os fixam. `tests/test_sep5_inventory.py` compara as tabelas do §2, do §3.1 e as razões do §3.3 com a superfície pública e com o código, para que um comando novo não fique de fora. O resto foi lido no código.

**Desde a 1.4.0** ([E1-c](../1.4.0/especificacao-corte.md)), o SAWE não executa, e o retrato fica como era. Saíram `check`, `dispatch`, `step`, `operation close` e `operation recover`, com todas as suas formas, a opção `--bindings` de `plan` e o que o §2.2 lista de `worker`, `review` e `grants`. O teste confere que saíram estas formas, e só elas, e que as outras continuam no código com a mesma classe. A [E1-d](../1.4.0/especificacao-gramatica.md) retirou os comandos que restavam: as capacidades respondem só pelo nome. Com `sawe status` saiu `Runtime.status`: `workflow.status@1` não resume mais o executor.

## 1. O que se conclui

1. **Os 20 comandos estáveis têm destino.** São 27 formas de uso, que cabem em 26 capacidades. Nenhum comando precisa ficar só no legado. Fora da superfície estável, `demo`, os `grants` e os hosts dos pilotos não viram capacidade (§2.2).
2. **A classe de hoje é do comando, e a do descritor é do ID.** Em quatro comandos (`step`, `reconcile`, `dispatch` e `operation recover`) a forma muda o que é feito. Dar um ID a cada forma mantém uma só classe por ID (§2.3).
3. **"Só observar" ainda cria estado.** Pela CLI de uma pessoa, `status`, `operation show`, `check` e `dispatch` sem `--live` abrem o journal de uso, e o criam se não existe. Pelo `sawe-role`, as mesmas consultas leem uma cópia (§4.2).
4. **Não há hoje um gate comum.** `close` e `recover` conferem um grant, mas não passam por política Rego nenhuma. `register`, `track`, `associate`, `next` e `reconcile` de uma pessoa também não. A C3a cria esse caminho, e não só troca o parser (§4.1).
5. **Há um segundo caminho para um agente que coordena** (o que segue é de antes da C3a, que [trocou as regras](https://github.com/A11yDevs/sawe/blob/v1.3.0/docs/architecture/papel-por-nome.md)). As regras de `integration/opencode/coordinator-sawe.json` liberam a `sawe` direta, inclusive os registros, sem papel, máquina nem `role.rego`. Remover o `sawe-role` sem tratar esse arquivo deixaria o caminho aberto (§4.3).
6. **A incerteza de um efeito não está na resposta, e sim em outro lugar.** Num despacho, ela é um atributo da exceção; numa publicação, um campo do recibo, com `status: submitted`; e há um caso em que só o journal sabe (§3.2). O binding novo precisa ler o estado da operação, e não o `status`.

## 2. Comandos, capacidades e classes

### 2.1 Superfície estável

`Hoje` é a classe em `sawe.role.ACTIONS`; `ID` é a do descritor candidato. `Runtime.` é o método do domínio. Perfil, pastas, autorização, modo e confirmação são contexto, e por isso não estão na entrada.

<!-- c0:forms:start -->
| Forma atual | ID candidato | Hoje | ID | Binding interno | Entrada | Tipo da saída |
| --- | --- | --- | --- | --- | --- | --- |
| `domain list` | `domain.list@1` | `query` | `query` | `_domain` | vazia | lista de nomes |
| `domain show` | `domain.show@1` | `query` | `query` | `_domain` | `name` | definição do domínio, com as capacidades que ele declara |
| `profile list` | `profile.list@1` | `query` | `query` | `_profile` | vazia | lista de nomes |
| `profile show` | `profile.show@1` | `query` | `query` | `_profile` | `name` | perfil, com as chaves de `config` e sem os valores |
| `next` | `workflow.next@1` | `local` | `local` | `_next`, `Runtime.next` | `target`, `compact` | decisão do ciclo |
| `context` | `workflow.context@1` | `query` | `query` | `_context`, `Runtime.context` | `target`, `compact`, `dispatch` do domínio | contexto, com fontes e lacunas |
| `operation register` | `workflow.register@1` | `local` | `local` | `_register`, `Runtime.register` | `target`, `dispatch`, `purpose`, e `finding`, `head`, `base` do domínio | operação registrada |
| `operation track` | `workflow.track@1` | `local` | `local` | `_followed`, `Runtime.track` | `operation` | operação observada |
| `operation associate` | `workflow.associate@1` | `local` | `local` | `_followed`, `Runtime.associate` | `operation`, `pr` do domínio | unidade e o que foi associado |
| `operation show` | `workflow.operation@1` | `query` | `query` | `_show` | `operation` | registro e eventos |
| `operation close` | `workflow.close@1` | `sensitive` | `sensitive` | `_close`, `Runtime.close` | `operation`, `reason` | operação encerrada |
| `operation close --undelivered` | `workflow.close.undelivered@1` | `sensitive` | `sensitive` | `_close`, `Runtime.undelivered` | `operation`, `dispatch`, `reason` | encerramento, com o risco assumido |
| `operation close --unanswered` | `workflow.close.unanswered@1` | `sensitive` | `sensitive` | `_close`, `Runtime.unanswered` | `operation`, `call`, `reason` | encerramento, com o risco assumido |
| `operation recover` | `workflow.recover.candidates@1` | `sensitive` | `sensitive` | `_recover`, `Runtime.recover` | `operation` | candidatos ao recibo |
| `operation recover --dispatch` | `workflow.recover@1` | `sensitive` | `sensitive` | `_recover`, `Runtime.recover` | `operation`, `dispatch`, `reason` | recibo recuperado |
| `operation recover --not-started` | `workflow.recover.not-started@1` | `sensitive` | `sensitive` | `_recover`, `Runtime.not_started` | `operation`, `reason` | tentativa encerrada |
| `status` | `workflow.status@1` | `query` | `query` | `_status`, `Runtime.status` | vazia | resumo do journal e do executor |
| `doctor` | `host.doctor@1` | `query` | `query` | `_doctor`, `Runtime.doctor` | vazia | conferências do ambiente |
| `reconcile` | `workflow.reconcile@1` | `local` | `local` | `_reconcile`, `Runtime.reconcile` | vazia; de um papel, `operation` | observações |
| `reconcile --dry-run` | `workflow.reconcile.preview@1` | `query` | `query` | `_reconcile`, `Runtime.reconcile` | vazia; de um papel, `operation` | observações, e o que seria gravado |
| `check` | `workflow.check@1` | `query` | `query` | `_perform` | `target`, `capability` e os parâmetros do domínio | decisão da política |
| `dispatch` | `workflow.check@1` | `sensitive` | `query` | `_perform` | a mesma do `check` | a mesma do `check` |
| `dispatch --live` | `workflow.dispatch@1` | `sensitive` | `sensitive` | `_perform` | a mesma do `check` | recibo do efeito |
| `plan` | `workflow.plan@1` | `query` | `query` | `_plan`, `Runtime.plan` | `target`, `goal`, `max_depth`, `max_states`, e `pddl`, `ir`, `bindings` | plano em sombra |
| `model verify` | `planning.verify@1` | `query` | `query` | `_verify_model` | hoje um arquivo; no contrato novo, a própria resposta de `plan` | veredito sobre o modelo |
| `step` | `workflow.propose@1` | `query` | `query` | `_step`, `Runtime.guided_parameters` | `target`, `goal`, limites e os parâmetros do domínio | proposta e o seu digest |
| `step --live` | `workflow.step@1` | `sensitive` | `sensitive` | `_step`, `Runtime.guided_parameters` | a mesma da proposta | recibo do efeito, com a proposta |
<!-- c0:forms:end -->

- `dispatch --live` e `step --live` não são ações de um papel: `--live` está em `sawe.role.FORBIDDEN`. A tabela as mostra como `sensitive`, que é o que são.
- `step` existe em toda composição, mas a `sawe` instalada responde que o domínio não o tem. Hoje só o host piloto o oferece, com `GuidedRuntime`.
- `operation recover --dry-run` não é outra capacidade: é o modo `observe` das duas últimas formas de `recover`.
- As opções `--pddl`, `--ir`, `--bindings` e `--compact` mudam quais campos vêm na saída. Um tipo fechado precisa declará-los todos, com os opcionais ditos como tais.

### 2.2 Fora da superfície estável

| Hoje | Classe hoje | Destino proposto |
| --- | --- | --- |
| `worker permissions show`, `check` e `log` | `query`, em `role_actions` | Capacidades de um provider da integração, depois das estáveis |
| `worker permissions apply` e `remove` | `sensitive`; escrevem na worktree, sem grant | O mesmo, na C3b ou depois |
| `worker dispatch` | `sensitive` | `workflow.dispatch@1` com finalidade. É a mesma `Context.perform` |
| `review publish` | **nenhuma**: não há `role_actions`, e por isso responde `UNKNOWN_ACTION` a um papel | `dev.review.publish@1`, `sensitive`, na C3b ou depois. Precisa de uma classe antes |
| `python -m sawe_orca.grants review`, `publish` e `settle` | fora de `ACTIONS` | **Não vira capacidade.** Uma autorização é digitada por uma pessoa em um terminal |
| `python -m sawe_orca.permissions.hook` | não se aplica | **Não vira capacidade.** É outra fronteira: julga as ferramentas de um agente, e não um pedido ao SAWE |
| `pilot_main`, `guided_main` e `permissions_main` | não se aplica | Hosts dos pilotos. Ficam como estão enquanto houver piloto |
| `sawe-role` | experimental | Retirado no fim da C3a, se o RC-14 for atendido |
| `demo` | nenhuma; está em `NOT_OFFERED` | Sem equivalente. Fica no legado, ou sai com uma decisão própria |

### 2.3 O que a especificação da C1 precisa resolver

- **Um ID por classe.** `step` que só propõe é `query`, e com `--live` é `sensitive`. Com um só ID, ou o papel perde a proposta que tem hoje, ou uma folha `sensitive` parece componível. A tabela propõe `workflow.propose@1` para a proposta e `workflow.step@1` para o passo, que uma pessoa também pode pedir em `observe`, como no exemplo da SEP.
- **`dispatch` sem `--live` é o `check`.** O handler é o mesmo, e a resposta também. O ID do efeito não precisa de uma versão que só observa para um papel, que já tem o `check`.
- **`recover` sem nome só lista.** Poderia ser `query`, mas hoje é reservado a uma pessoa. Mudar isso amplia o que um papel alcança, e seria uma decisão do mantenedor. A tabela não muda.
- **`check` aceita parâmetros abertos.** O domínio acrescenta opções ao parser, e o perfil completa o resto. Sob schemas fechados, cada capacidade do domínio tem a sua entrada, e um `check` genérico não tem um tipo. O protótipo deve experimentar isso.
- **Conjunto de opções que se excluem.** `close` e `recover` viram três IDs cada um, porque o perfil fechado de schema não tem combinadores para dizer "uma destas".

## 3. Respostas

### 3.1 Resultado de cada resposta atual

Completa a tabela do §6.2 da SEP para todos os comandos estáveis. Um comando que não está aqui não tem `status` nem `kind` na sua resposta: terminar sem erro é `ok`, e o que ele diz fica em campos próprios.

<!-- c0:outcomes:start -->
| Comando | Resposta atual | Código | Resultado |
| --- | --- | --- | --- |
| `check` | `observed` | 0 | `observed` |
| `check` | `denied` | 2 | `denied` |
| `dispatch` | `observed` | 0 | `observed` |
| `dispatch` | `denied` | 2 | `denied` |
| `dispatch` | `submitted` | 0 | `pending` |
| `plan` | `plan_found` | 0 | `ok` |
| `plan` | `goal_satisfied` | 0 | `ok` |
| `plan` | `unsolvable_in_model` | 0 | `blocked` |
| `plan` | `search_limit` | 0 | `unknown` |
| `plan` | `abstain` | 0 | `unknown` |
| `plan` | `invalid_model` | 0 | `error` |
| `step` | `proposed` | 0 | `observed` |
| `step` | `goal_satisfied` | 0 | `ok` |
| `step` | `blocked` | 0 | `blocked` |
| `step` | `submitted` | 0 | `pending` |
| `step` | `denied` | 2 | `denied` |
| `step` | `refused` | 2 | `refused` |
| `model verify` | `verified` | 0 | `ok` |
| `model verify` | `invalid` | 1 | `refused` |
| `model verify` | `mismatch` | 1 | `refused` |
| `model verify` | `incomplete` | 1 | `unknown` |
| `operation close` | `abandoned` | 0 | `ok` |
| `operation close` | `abstain` | 1 | `unknown` |
| `operation close` | `refused` | 1 | `refused` |
| `operation recover` | `list` | 0 | `ok` |
| `operation recover` | `would_recover` | 0 | `observed` |
| `operation recover` | `recover` | 0 | `ok` |
| `operation recover` | `would_settle` | 0 | `observed` |
| `operation recover` | `not_started` | 0 | `ok` |
| `operation recover` | `abstain` | 1 | `unknown` |
| `operation recover` | `refused` | 1 | `refused` |
| `operation recover` | `not_recoverable` | 1 | `refused` |
<!-- c0:outcomes:end -->

- **Regra conferida pelo teste:** o que hoje termina com código diferente de zero nunca vira `ok`. Um script que para hoje não pode passar a seguir em frente.
- **`step` com `operations`** não é outra resposta. A superfície a descreve à parte, com códigos 0 e 2, mas é um `blocked` ou um `refused` que lista também as operações pendentes e os comandos que cabem a cada uma. O resultado é o da linha do seu `status`, e a lista vai em um campo do tipo.
- **`step` com `blocked`** é `unknown` quando a razão é falta de conhecimento (`abstention`, `not_planned` por `abstain` ou `search_limit`), como a SEP já diz.
- **`close` e `recover`** precisam também do `code`. Com `authorization_required`, o resultado é `denied`, porque o que falta é um grant: hoje ele vem com `abstain` ou com `refused`, conforme a forma. Com `abstain`, quando o código diz um fato determinado (`terminal`, `other_active`, `uncertain_with_receipt`, `nothing_started`, `nothing_unanswered`, `several_unanswered`, `another_call`, `another_execution`, `not_worker_completed`, `worker_not_ended`, `no_contract`, `brief_not_delivered` e `too_early`), é `refused`. Os outros são `unknown`, e um código que ninguém previu também.
- **`doctor`** termina com 1 quando uma conferência falha. Pela regra acima, o resultado é `blocked`, com todas as conferências na resposta, e `ok` só quando todas passam.
- **`next`** é `ok` com `next_kind` em um campo do tipo. `reconciliation`, `unavailable` ou uma lacuna não são "nada a fazer", e quem consome precisa ler o campo.
- **`status`** é `ok` mesmo sem o Orca, com o erro dentro de `workers`. O tipo da saída precisa dizer que essa parte é desconhecida.

**Uma lacuna da SEP.** `ok` é definido como "o cálculo ou a consulta terminou". Um registro local que foi feito, como `register`, `track` ou `close`, não tem um resultado próprio. A tabela usa `ok`, com o estado da operação em um campo separado, e a C1 precisa escrever isso na definição.

### 3.2 Exceções

| O que acontece | Resposta atual | Resultado | O que o binding precisa ler |
| --- | --- | --- | --- |
| O executor pode ter começado | `error`, código 1; o aviso está no texto de `note` | `uncertain` | `exc.uncertain`, posto por `coordination.attempt` |
| O executor começou, e a expectativa não pôde ser ligada ao recibo | `error`, código 1, **sem** `exc.uncertain` | `uncertain` | O estado da operação: o journal diz `uncertain` |
| O executor provou que nada começou | `error`, código 1 | `error` | `exc.not_committed` |
| Uma precondição mudou antes do início | `error`, código 1 | `refused` | `exc.not_committed`, com o texto das precondições |
| A mesma operação já existe | `error` em `dispatch`; `refused` com `operation_exists` em `step` | `refused` | `OperationExistsError`, com `operation_id` e `state` |
| Uma publicação foi enviada e não respondida | `submitted`, código 0, com `receipt.outcome: unresolved` | `uncertain` | `receipt.outcome` |
| Argumento, perfil, domínio ou operação que não existe | `error`, código 1 | `error` | O tipo da exceção |

A segunda e a sexta linhas são as que um mapeamento só pelo `status` erraria. A segunda não é um defeito da 1.2.0: a operação fica `uncertain` no journal, e nada a repete.

### 3.3 Recusas de um papel

| Razão atual | Resultado |
| --- | --- |
| `UNKNOWN_ACTION`, `UNKNOWN_OPERATION` e, desde a 1.4.0, `UNKNOWN_CAPABILITY` | `error` |
| `HUMAN_ONLY`, `NOT_OF_ROLE`, `ANOTHER_AGENT`, `NOT_MEDIATED`, `NOT_ADMITTED` | `refused` |
| `STATE_UNKNOWN`, `CHANGED_MEANWHILE` | `unknown` |
| `RECORDED_OTHERWISE` (1.4.0): a execução já está registrada de outro modo | `refused` |
| `POLICY_UNAVAILABLE`, e as razões de `role.rego` | `denied` |

Na 1.4.0 o `sawe-role` saiu ([D-CG-8](../1.4.0/especificacao-consumidor.md)), e com ele `UNKNOWN_ACTION`, `HUMAN_ONLY`, `NOT_OF_ROLE` e `ANOTHER_AGENT`: no lugar dos quatro, `UNKNOWN_CAPABILITY`. A política é `consumer.rego`.

`POLICY_UNAVAILABLE` fica com `denied` por coerência com `Engine`, que hoje nega com `OBSERVATION_OR_POLICY_UNAVAILABLE`. Com `prepared: true`, algo foi gravado antes da recusa, e a resposta nova tem de continuar a dizer isso.

## 4. Caminhos

### 4.1 Quem confere o quê

**Papel** é a classe, a lista `actions`, a máquina e `role.rego`, em `sawe.role.Gate`. **Política** é a do domínio, por `Context.perform`. **Grant** é a autorização conferida em Python. **Último ponto** é a conferência de novo, antes do efeito ou da gravação.

| Caminho | Papel | Política | Grant | Último ponto | O que alcança |
| --- | --- | --- | --- | --- | --- |
| `sawe`: consultas | Não | Só `check` e `dispatch` | Não | — | Leituras do Orca, do GitHub e dos agentes |
| `sawe next`, `operation register`, `track`, `associate`, `reconcile` | Não | Não | Não | Revisão, em `track` e `reconcile` | Registro local |
| `sawe operation close`, `recover` | Não | **Não** | Sim | Revisão, no journal | Registro local, com autoridade de uma pessoa |
| `sawe dispatch --live`, `step --live` | Não | Sim | Sim | `recheck` | Início de um worker |
| `sawe-role`: consultas | Sim | `role.rego`; e a do domínio em `check` | Não | — | As mesmas leituras, sobre uma cópia do journal |
| `sawe-role`: registros | Sim, com a máquina quando há uma operação | `role.rego` | Não | Revisão julgada | Registro local |
| `worker dispatch`, no host piloto | Não | Sim | Sim | `recheck` | Início de um worker |
| `review publish`, no host piloto | Não | Sim | Sim | Conferência antes do envio | Um parecer no GitHub |
| `worker permissions apply`, `remove` | Não | Não | Não | — | Um arquivo na worktree |
| `python -m sawe_orca.grants` | Não | Só confere o que vai autorizar | Escreve um | `AUTHORIZE` digitado | Um arquivo novo |
| `python -m sawe_orca.permissions.hook` | Não | O conjunto da operação | O que foi autorizado nela | — | A resposta ao agente, e uma linha de log |
| Python direto: `Context.perform`, os métodos do runtime, `Journal` | **Não** | Só `perform` | Só o que cada um confere | O de cada um | Tudo o que está acima |

`Context.perform` é o único caminho da CLI até um efeito externo, e isso continua verdade. O que falta é um lugar comum antes dele, por onde passem também as consultas e os registros. `sawe.role.Gate` é o que mais se parece com isso, e hoje só recebe um papel.

### 4.2 Journal de uso ou cópia

Medido com o domínio de exemplo e uma pasta de estado vazia: se `journal.db` existe depois do comando.

| Comando, pela CLI de uma pessoa | Cria o journal | Pelo `sawe-role` |
| --- | --- | --- |
| `domain`, `profile`, `doctor`, `context`, `plan`, `step`, `model verify` | Não | Cópia, ou nem lê |
| `reconcile --dry-run` | Não, por leitura do código: o exemplo não tem `reconcile` | Cópia |
| `status`, `operation show`, `check`, `dispatch` sem `--live` | **Sim** | Cópia; `dispatch` responde `HUMAN_ONLY` |
| `next`, `operation track` e os outros registros | Sim, como esperado | Sim |

Nenhuma dessas consultas grava uma operação. Mas a `query` da SEP não grava nada do estado gerenciado, e em `observe` nada pode ser criado. O binding novo usa `JournalReading`, como `sawe.role._Query` já faz, e o comando legado fica como está.

### 4.3 O que pode escapar do gate

| Caminho | Situação hoje | O que a C3a precisa |
| --- | --- | --- |
| `coordinator-sawe.json` libera `sawe status`, `doctor`, `reconcile`, `next`, `check`, `domain *`, `profile *`, `operation register`, `track`, `associate` e `show`, além de `--help` e `-h` | Os que gravam no journal são `next`, `reconcile` e os três registros; os outros só leem, com a ressalva do §4.2. Vale para quem não declara o papel no perfil. A regra é de texto, sem papel, máquina nem política | Decidir o destino do arquivo: passar para o caminho mediado, ou sair do pacote. Sem isso, o RC-14 não é atendido |
| Um agente com shell chama `sawe` direto, por outro programa ou por um script | As regras geradas para um papel negam o que veem; o resto está fora | O contexto verificado recusa. É a pergunta do P3 |
| `python -c` ou `python -m sawe_orca.cli` | O mesmo | O mesmo |
| Quem escreve no arquivo do journal, no perfil, na política ou em um grant | Fora do alcance do SAWE | Continua fora, e o modelo de ameaça precisa dizer isso |
| O payload chega pelo stdin | Ainda não existe. As regras de texto não o veriam | Nenhum `sawe *` aberto a um agente antes do gate |

## 5. Quem usa o `sawe-role`

Lido por busca no repositório. Os documentos de versões publicadas, os prompts, as especificações e os patches das SEPs são história e não mudam.

| Consumidor | O que usa | Destino na C3a |
| --- | --- | --- |
| `src/sawe/role.py` | Classes, `Gate`, máquina, `declared`, e também o parser e `main` | **Dividir:** a mediação fica no núcleo; o parser e `main` saem |
| `src/sawe_orca/role_cli.py`, `pyproject.toml` | O comando e `who_asks` | Sai o comando. A leitura da sessão vai para o ContextProvider, se o P3 a mantiver como evidência |
| `src/sawe_orca/dispatch_pilot.py` | `role_actions`, `role.declared` e `role.offered` | Fica, apontando para onde a mediação estiver |
| `src/sawe_orca/runtime.py` | `role_machine`, `role_options`, `role_facts` | `role_options` sai com o parser; os outros ficam |
| `src/sawe_orca/permissions/rules.py` | Gera `sawe-role --role R --profile P *` como o único comando aberto | Gerar a regra do caminho novo. Um perfil já aplicado fica com a regra antiga, e precisa de `permissions check` e `apply` |
| `examples/documents` | `role_machine`, `role_facts`, `role.rego` | Fica. É a prova de um segundo domínio |
| `policies/role.rego` de cada domínio | `data.sawe.role.decision` | Fica. Os domínios instalados fora do repositório têm o seu, e o nome da ação faz parte do contrato |
| `operations.roles.<papel>.actions`, no perfil | Os nomes dos comandos, como `reconcile --dry-run` | Precisa de uma tradução para os IDs, ou de uma mudança que a pessoa faz no seu perfil. É decisão da C3a |
| `integration/SKILL.md` | Diz ao agente que use o comando | Reescrever junto com a retirada |
| `docs/specs/sep-0004/piloto-e3b.py` | Todo o roteiro do papel | Não muda. É de um piloto da 1.2.0, com a sua wheel |
| `docs/specs/sep-0004/piloto-parecer.py` e os outros roteiros | Usam o `piloto-e3b.py`, que confere se o comando instalado é o da wheel | Não mudam, pela mesma razão |
| `docs/architecture/current.md`, `public-surface.md`, `README.md` | Descrevem o comando | Atualizar na PR que o retira |
| `tests/test_role.py`, `test_role_software.py`, `test_role_profile.py` e `test_mediation_formal.py` | Mediação, por meio do parser | Manter os casos da mediação; os do parser saem com ele |
| `tests/test_pilot_script.py`, `test_pilot_review_script.py`, `test_public_surface.py`, `wheel_surface.py` e `surface-1.json` | O comando experimental | Ajustar na mesma PR. Os roteiros de piloto precisam de um destino, porque o teste usa o código atual |

**Rollback.** O comando é experimental, e a tabela mostra que a retirada mexe em três coisas fora do repositório: as regras já escritas nas worktrees, os perfis e as políticas dos domínios instalados. Voltar à versão anterior precisa encontrá-las ainda válidas.

## 6. Limites deste inventário

- Nenhum comando foi executado contra um Orca, um GitHub ou um journal real. O que é da integração foi lido no código.
- As entradas e saídas são descritas, e não especificadas: os schemas são da C1.
- As configurações da máquina do mantenedor não foram vistas. O roteiro do P3 pergunta por elas, sem mostrar conteúdo.
