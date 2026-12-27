# SAWE 1.2.0: menos trabalho perdido quando algo falha

**Data:** 25/12/2026. **Autor:** agente Arquiteto. **Destinatários:** agente Developer (implementação) e mantenedor (decisões, teste no Mac, merge).

**Base:** `main@70f6d0f`, igual à `v1.1.0` em `src/`. **Protótipo da PR A:** [`prototipo.patch`](prototipo.patch), sobre essa base. Ele é anterior à revisão da PR #122: onde diferir, vale esta especificação (§5.6).

**Origem:** o piloto da 1.1.0 ([notas](../../releases/1.1.0.md)), issues [#114](https://github.com/A11yDevs/sawe/issues/114) a [#120](https://github.com/A11yDevs/sawe/issues/120).

## 1. O que muda para quem usa

| Hoje, na 1.1.0 | Na 1.2.0 | PR |
| --- | --- | --- |
| `track` antes de publicar fecha a publicação, e o parecer pronto se perde | O parecer continua publicável enquanto valer | A |
| Uma falha de certificado ao publicar gasta a única chamada | A conexão é aberta antes de reservar a chamada; se falhar, nada se gasta | A |
| Um despacho que o Orca recusou fica `uncertain`, e só um script o encerra | Uma pessoa o encerra pelo SAWE: como não iniciado, se o Orca provar; como abandonado, se a tarefa não chegou ao agente e ela assumir o risco | A |
| Modelo ou terminal errado só aparece depois da autorização, sem a causa | O que dá para saber é conferido antes, e a recusa traz a causa | B |
| Falta no perfil, link de skill e tarefa incompleta só aparecem com o agente rodando | As duas primeiras são ditas antes, e o SAWE dá o trecho a colar na tarefa | B |
| No OpenCode, não se sabe se o agente certo iniciou nem o que foi recusado | O acompanhamento diz as duas coisas | C |
| A sessão que coordena pede uma autorização por comando | As regras dela saem do perfil | C |

## 2. O que foi verificado

- **O efeito de `track` antes de publicar** vem de uma regra só: `operation_open` exige `submitted`, em `publishing.py` e em `Journal.begin_call`. A transição de `worker_completed` para `committed` já existe, e um worker que terminou bem já podia publicar (P072-R1). Com a regra ampliada, o parecer publicado depois do `track` chega a `committed`.
- **A conexão.** Contra um servidor HTTPS local com certificado não confiável, a falha acontece no aperto de mão, antes de qualquer byte do pedido. A mesma conexão, já aberta, serve para o envio.
- **"Não iniciou" é demonstrável** com o que o SAWE já lê: a lista completa de workers, com a prova estrutural `not_materialized` (Q03-R2, [#60](https://github.com/A11yDevs/sawe/issues/60)), e `dispatch-show --task`. No piloto, com `consumer_fenced`, este último respondeu `dispatch: null` no Orca 1.4.322.
- **Protótipo da PR A** (Linux, Python 3.13, OPA 1.23.2): 19 testes novos passam. A suíte da base falha em 17 casos, todos porque afirmam o comportamento antigo (§5).

- **O caso do modelo indisponível, lido no Orca real (1.4.322).** O dispatch **existe**: `status: "failed"`, worker `failed` e `exited`, `stage: "dispatch_input"`, `brief_fetched_at` e `last_heartbeat_at` nulos, terminal ainda registrado (`owned`). A causa está em `last_failure`, do dispatch, e em `lastError`, do worker: a tarefa não foi entregue ao agente porque o modelo não existe. Não é `not_materialized`, e o Orca não prova que o agente nada leu. Por isso nunca vira `not_committed`: é um abandono com risco assumido (A-27).
- **Listas de modelos.** `opencode models` imprime um identificador por linha, no mesmo formato do pedido, e o modelo que falhou no piloto não está nela. A do agy 1.6.2 está no §6.1.

## 3. Entregas

| PR | Issues | Estado desta especificação |
| --- | --- | --- |
| **A** | #114, #115, #117 | Pronta para implementar |
| **B** | #116, #118 | Pronta (§6). Começa depois do merge da A |
| **C** | #119, #120 | Pronta (§7). Começa depois do merge da B |

Uma PR por vez, na ordem A, B, C. A release é outra PR.

## 4. Decisões propostas da PR A

O merge de cada PR ratifica as que ela descreve. As da B e da C estão nos §§ 6 e 7.

| ID | Decisão | Por quê |
| --- | --- | --- |
| **D-120-1** | Um parecer é publicável também em `worker_completed`, se o worker terminou com sucesso. Muda a regra da R21 que o G-2 deixou para o mantenedor | É a mudança menor: não cria estado nem adia o fim da operação. A issue sugeria manter a operação aberta; o efeito para quem usa é o mesmo |
| **D-120-2** | A conexão com o GitHub é aberta antes da reserva, e o envio usa essa mesma conexão | Uma conferência separada deixaria um intervalo entre conferir e enviar. A regra de não repetir um efeito incerto não muda |
| **D-120-3** | Encerrar pede uma autorização exata, com `authority_id`, criada num terminal por quem digita `AUTORIZO` (A-30). Um `--reason` sozinho não basta | Qualquer processo que chame a CLI pode escrever um motivo e liberar a worktree. A prova do Orca diz que nada iniciou; a autorização diz que uma pessoa decidiu |
| **D-120-4** | `--not-started` só vale depois da janela da tentativa (S-1b3): 210 s depois da falha | Um `worker-start` que estourou o tempo pode ainda estar a caminho |
| **D-120-5** | Um dispatch que falhou ao receber a tarefa **não** conta como não iniciado. A pessoa pode abandoná-lo, assumindo o risco, e a operação termina `abandoned` | O Orca prova que o worker acabou e que a falha foi na entrega, não que o agente nada leu. O que não se sabe não pode ser gravado como não executado |

## 5. PR A

### 5.1 Publicar depois do `track` (#117)

| ID | Exigido |
| --- | --- |
| A-01 | `operation_open` é verdadeiro em `submitted`, e em `worker_completed` quando o Orca diz `exited` e `succeeded` do mesmo worker. Em qualquer outro caso, é falso |
| A-02 | `Journal.begin_call` aceita `submitted` e `worker_completed`. Continua a ser uma chamada por execução e efeito |
| A-03 | Todos os outros fatos continuam exigidos: autorização, execução, revisões atuais, relatório admissível, nenhuma chamada anterior |
| A-04 | Depois de publicado, `track` leva a operação de `worker_completed` a `committed` |
| A-05 | O passo guiado, num parecer sem chamada gravada e com o worker `exited` e `succeeded`, diz em `publication` se publicar ainda é possível, pela tabela abaixo. Vale em `submitted` e em `worker_completed`. Com outro worker, fica como na tabela da D-G3-1 e, em `worker_completed`, `awaits: "another_attempt"` |
| A-06 | Nenhum estado novo, e `user_version` continua 1. Um journal com uma chamada feita em `worker_completed` é lido pela `v1.1.0` |

| Estado | Worker no Orca | `operation_open` |
| --- | --- | --- |
| `submitted` | qualquer | verdadeiro, como hoje |
| `worker_completed` | `exited`, `succeeded` | **verdadeiro** |
| `worker_completed` | `exited`, `failed` ou `cancelled` | falso |
| `worker_completed` | `live`, `unverifiable` ou sem resposta | falso |
| `uncertain`, `committed`, `failed`, `abandoned`, `not_committed`, `intended` | qualquer | falso |

**O que o passo guiado diz (A-05)**, com o worker terminado com sucesso. As revisões são comparadas pela mesma função que `Publishing` usa:

| HEAD e base da PR, agora | `publication.possible` | `awaits` | `commands` |
| --- | --- | --- | --- |
| os do parecer | `true` | `publication` | `submitted`: nenhum. `worker_completed`: `operation close` |
| outros | `false`, com `reasons: ["SNAPSHOT_CHANGED"]` | `another_attempt` | `submitted`: `operation track`. `worker_completed`: `operation close` |
| não puderam ser lidos | `null`, com `reasons: ["GITHUB_UNAVAILABLE"]` | `publication` | como na primeira linha |

`publication.authorization` diz só o que o registro do despacho mostra: `in_time`, `expired` ou `unknown` (sem data gravada). Uma autorização vencida não torna a publicação impossível, porque a pessoa pode dar outra, exata: a resposta mantém `possible` e acrescenta a razão `AUTHORIZATION_EXPIRED`. O passo guiado não promete que a publicação será aceita: a A-03 é conferida ao publicar.

### 5.2 Conectar antes de reservar (#115)

| ID | Exigido |
| --- | --- |
| A-10 | `review_transport.connect` abre a conexão TLS com `api.github.com`, com o certificado verificado, e não envia nenhum byte de HTTP nem usa a credencial. A falha diz só o tipo (`SSLCertVerificationError`) |
| A-11 | `Publishing` abre a conexão antes de `begin_call`. Se falhar, nada é reservado, e a mensagem diz isso. Depois de abrir, e antes de `begin_call`, a validade da autorização é conferida de novo: vencida, nada é reservado nem enviado, e a conexão é fechada (R124-03). A validade é conferida mais duas vezes: depois de `begin_call`, e no transporte, com a credencial e o pedido já prontos, como última coisa antes do envio (A-19) |
| A-12 | O envio usa essa conexão. Uma conexão perdida não é refeita sozinha: `http.client` não pode reabri-la |
| A-13 | A conexão é fechada em todos os caminhos, também quando `begin_call` recusa, quando outro processo já fez a chamada ou quando ela não é enviada (A-19) |
| A-14 | Fato novo `publisher_reachable`, falso só quando a conexão foi tentada e falhou. Razão nova na política de referência: `GITHUB_NOT_REACHABLE`. Uma política da 1.1.0 não o conhece, e a A-11 recusa do mesmo modo |
| A-15 | Uma falha depois de aberta a conexão continua em dúvida, sem nova chamada. O transporte continua sem seguir redirecionamento |
| A-16 | `sawe doctor` traz a checagem `github-tls`. O texto da falha diz que o certificado não é confiável para este Python |
| A-17 | `sawe_orca.grants review` faz a mesma conferência antes de pedir `AUTORIZO`: sem conexão, recusa e não grava nada |
| A-18 | Nenhum teste acessa a rede: a conexão é injetável em `OrcaRuntime`, no publicador e no comando de autorização |
| A-19 | **Chamada não enviada (R124-13).** Uma chamada reservada que se sabe não enviada é gravada como `call_not_sent`, com um motivo fixo: `authorization_expired`, `no_credential` ou `refused_before_sending`. Só o tipo de recusa do transporte, levantado antes do envio, ou a conferência de `Publishing` a produz: qualquer outra exceção continua em dúvida (A-15). Ela não aceita depois resposta nem dúvida, e uma chamada com resposta ou dúvida não passa a não enviada. A resposta diz `outcome: "not_sent"`, `reason` e `call_id`, com código 1. Nada é tentado de novo sozinho. Um novo pedido, com autorização válida, recebe outra chamada, com ID próprio, só se todas as anteriores da mesma execução e efeito não foram enviadas, na mesma transação. `already_called`, o passo guiado e a verificação do efeito não a contam; `operation show` e `track` a mostram. A v1.1.0 lê esse journal e a vê como em dúvida, sem fazer outra |

### 5.3 Encerrar o que não iniciou (#114)

| ID | Exigido |
| --- | --- |
| A-20 | `sawe operation recover OP --not-started --reason TEXTO --authorization ARQUIVO [--dry-run]`. Sem motivo, ou junto de `--dispatch`, é erro. Com `--dry-run`, não pede autorização, mostra o que faria e não grava |
| A-21 | Só para uma operação `uncertain` cuja última tentativa não tem recibo |
| A-22 | Grava `not_committed` só se a tabela abaixo disser "encerra" em **duas leituras iguais** e a autorização cobrir `settle_not_started` desta operação (A-31) |
| A-23 | A operação **e a tentativa** passam a `not_committed` na mesma transação, num método próprio do `Journal`, que recusa outra tentativa que não a última, uma com recibo ou um estado que não seja `uncertain`. O evento guarda a autoridade, o motivo, o `attempt_id`, que leva à falha original, a tarefa, o dispatch lido e quantos workers foram lidos. Não copia o texto da falha nem o da causa (D-120-12). Se algo foi gravado na operação enquanto ela era julgada, nada é gravado |
| A-24 | Depois de qualquer dos dois encerramentos, o mesmo trabalho aceita um despacho com `--supersedes OP`, e a worktree fica livre |
| A-25 | Uma abstenção termina com código 1 e diz o motivo num código fixo. Em `too_early`, diz quantos segundos faltam |
| A-26 | A resposta de um despacho que ficou `uncertain` cita o comando da A-30 |
| A-27 | **Abandono com risco assumido:** `sawe operation close OP --undelivered ID --reason TEXTO --authorization ARQUIVO`. Só vale para uma operação da A-21, depois da janela da D-120-4, quando `ID` é o **único** dispatch da tarefa posterior à chamada e o Orca diz, em duas leituras iguais, tudo isto: worker `failed`, `exited` e `stage: "dispatch_input"`; dispatch com `status: "failed"`, e com `brief_fetched_at` e `last_heartbeat_at` presentes e nulos. Um campo ausente não é nulo. O texto da falha é mostrado, cortado e sem credenciais reconhecíveis; não é gravado (D-120-12) e nunca decide. A autorização cobre `abandon_operation` (A-31) |
| A-28 | Na A-27, a operação termina `abandoned` e a tentativa **continua `uncertain`**, porque o que ela fez não é sabido. O evento guarda a autoridade, o motivo, o dispatch e `risk: "execution_not_disproven"`. A causa aparece na resposta e não é gravada (D-120-12). Nenhuma resposta ou documento chama isso de "não iniciado" |
| A-29 | `--not-started`, nesse mesmo caso, responde `brief_not_delivered`, com o dispatch, a causa e o comando da A-30, e não grava nada |
| A-30 | `python -m sawe_orca.grants settle OP --profile P --output ARQUIVO [--state-dir PASTA] [--hours N]` cria a autorização. Lê o journal sem escrever nele, faz as leituras da A-22 e mostra operação, alvo, falha, o que o Orca respondeu e o que será gravado. Na A-27, a tela diz que **não está provado** que o agente nada leu e que a pessoa assume esse risco. Só depois de `AUTORIZO`, digitado num terminal, grava o arquivo, com as mesmas garantias de `grants review`, e imprime o comando completo a executar, com um `--reason` de texto fixo, sem a causa. Se nenhum dos dois encerramentos cabe, recusa e diz o motivo |
| A-31 | A autorização é exata, vence, e está ligada ao perfil, ao alvo, à operação, à tentativa e à capacidade; na A-27, também ao dispatch. Uma `scoped`, vencida, sem `authority_id`, de outra operação ou da outra capacidade não cobre. O encerramento repete as leituras: a autorização não substitui a prova |

A regra vale sobre os dispatches da tarefa que **não** estavam listados antes da chamada (`precall`). Sem `precall` gravado, vale sobre todos.

| Lista de workers | Dispatches da tarefa | `dispatch-show` | Resultado |
| --- | --- | --- | --- |
| completa | nenhum | `null`, ou um que já existia | **encerra** |
| completa | todos `not_materialized` | `null`, um deles, ou um que já existia | **encerra** |
| completa | algum que não é `not_materialized` | qualquer | `may_have_started`: use `recover --dispatch`, sem `--not-started` |
| completa | um só, nas condições da A-27 | ele | `brief_not_delivered`: só o abandono da A-27 |
| completa | nenhum | um que ninguém listou | `may_have_started` |
| incompleta, de um Run só, ou sem resposta | — | — | `inventory_incomplete` ou `orca_unavailable` |
| qualquer | qualquer | forma desconhecida ou erro | `orca_unavailable` |

### 5.4 Testes que mudam de propósito

`test_g2_15` e dois casos de `test_review_receipt.py` afirmavam que a publicação fecha; `test_g3_04` e `test_g3_06`, a resposta do passo guiado; os de `test_review_pilot.py`, o `urllib`; `test_sp04` e `test_sp13`, a superfície pública. Cada um passa a afirmar a regra nova, sem perder o que protegia. A tabela do relatório diz o que mudou em cada um.

### 5.5 Mutações

| # | Mutação | Tem de falhar |
| --- | --- | --- |
| 1 | `operation_open` verdadeiro em todo `worker_completed` | A-01 |
| 2 | `begin_call` aceita `uncertain` | A-02 |
| 3 | Conexão aberta depois de `begin_call` | A-11 |
| 4 | Certificado não verificado | A-10 |
| 5 | `auto_open` ligado no envio | A-12 |
| 6 | `--not-started` com uma leitura só | A-22 |
| 7 | Lista incompleta aceita | A-22 |
| 8 | Worker `failed` e `unverifiable`, sem `not_materialized`, aceito | A-22 |
| 9 | Sem a janela de 210 s | D-120-4 |
| 10 | `dispatch-show` ignorado | A-22 |
| 11 | `stage` ignorado, ou `brief_fetched_at` ausente aceito como nulo | A-27 |
| 12 | Encerrar pela A-27 com dois dispatches novos na tarefa | A-27 |
| 13 | Encerrar sem autorização, ou com a de outra operação | A-31 |
| 14 | `grants settle` aceita a palavra fora de um terminal | A-30 |
| 15 | A tentativa continua `uncertain` depois de `not_committed` | A-23 |
| 16 | A A-27 grava `not_committed`, ou muda a tentativa | A-28 |
| 17 | Revisões diferentes, e o passo guiado diz `publication` | A-05 |
| 18 | GitHub sem resposta, e o passo guiado diz `possible: false` | A-05 |

### 5.6 O que a revisão da PR #122 mudou

| Ponto da revisão | Mudança |
| --- | --- |
| "Não iniciado" sem prova de que nada executou | D-120-5, A-27 a A-29: vira abandono com risco assumido |
| A pessoa não é identificada nem autoriza | D-120-3, A-30 e A-31 |
| A tentativa continuava `uncertain` depois de encerrar | A-23. O protótipo tem esse defeito |
| O passo guiado podia anunciar uma publicação impossível | A-05, com a tabela |

**Limite.** A palavra digitada num terminal mostra que alguém estava nele; não autentica quem. É a mesma garantia de `grants review`, e o que fica no journal é o `authority_id`.

## 6. PR B: conferir antes de despachar (#116 e #118)

### 6.1 O que o Orca e o agy reais responderam

Orca 1.4.322 e agy 1.6.2, lidos em 25/12/2026; o terminal ligado a um Run, em 26/12/2026 (UTC):

| Pergunta | Resposta |
| --- | --- |
| `run-current --json`, num terminal sem Run | `result.runId: null`, com código 0 |
| `task-list --json`, no mesmo terminal | erro `run_required`, com `error.data.effectsApplied: false` |
| `run-current --json`, num terminal ligado a um Run | `result` com `runId` e `objective` |
| `task-list --json`, no mesmo terminal | `result` com `tasks` e `runId`, **sem `page`**; cada tarefa com `id`, `status` e `title`, inclusive as concluídas |
| `task-list --help` | `--status`, `--ready`, `--brief`, `--run`, `--from`, `--json` e `--full`; nenhum `--limit` nem `--cursor`, e nada sobre corte ou páginas |
| `agy models` | uma linha por modelo: identificador, tabulação e nome |

**A lista do agy não serve para recusar.** O piloto rodou com `gemini-helium`, e a lista só tem `gemini-helium-low`, `-medium`, `-high` e `-xhigh`. O agy aceita um nome que a própria lista não mostra. A do OpenCode serve: ela tem o modelo que funcionou e não tem o que falhou.

### 6.2 Decisões propostas

| ID | Decisão | Por quê |
| --- | --- | --- |
| **D-120-6** | Modelo fora da lista: recusa no OpenCode, aviso no agy | O que se viu em 6.1 |
| **D-120-7** | Uma recusa em que o Orca diz `effectsApplied: false` grava `not_committed` na hora | É o próprio Orca dizendo que nada mudou. Evita o `uncertain` e o comando da PR A |
| **D-120-8** | O que não pôde ser lido nunca vira recusa nova; vira "não conferido" | O Orca continua recusando no `worker-start`. Uma forma nova dele não pode parar todo despacho |
| **D-120-9** | O SAWE não analisa o texto da tarefa: ele fornece o trecho a colar | Procurar palavras num texto livre erra para os dois lados. O trecho certo evita os dois erros do piloto. Substitui o aviso pedido na #118 |
| **D-120-12** | Nenhum texto livre de outro programa é gravado por um despacho ou por um encerramento: ele é mostrado. Vale para `last_failure`, `lastError`, a mensagem, o stderr e o código do erro do Orca, e para o que o Orca e o GitHub dizem na última conferência | É texto livre de outro programa, e pode trazer uma credencial. Trocar o que parece credencial por `***` reduz o risco, não o elimina; o journal fica |

### 6.3 Requisitos

| ID | Exigido |
| --- | --- |
| B-01 | `Orca.current_run()` lê `run-current` com o ambiente e a pasta de quem chama, os mesmos do `worker-start` |
| B-02 | Fato `terminal_of_run`, falso só quando `runId` está presente e é nulo, ou quando a lista **completa** de tarefas do Run do terminal não tem a tarefa. Razão `TERMINAL_NOT_OF_RUN`. `_recheck` também recusa, para políticas que não conhecem o fato |
| B-03 | Uma lista de tarefas em forma desconhecida ou com erro é "não conferido" (D-120-8). `result.runId` tem de ser texto e igual ao que `run-current` acabou de dar, com ou sem `page`, antes de olhar qualquer tarefa; senão, é "não conferido", com ou sem a tarefa (R124-05). A linha é reconhecida só se tiver `id` de texto. A leitura é uma só, sem filtro. Uma tarefa ausente recusa só se a resposta não tem a chave `page`, que é a forma lida em 26/12/2026 (UTC): o comando não tem limite nem páginas (6.1). Com `page`, de qualquer valor, a ausência é "não conferido". Limite: o Orca não declara, na resposta, que a lista é completa |
| B-04 | `sawe.coordination` ganha uma exceção que o executor levanta quando sabe que nada iniciou. Ela grava `not_committed` na operação e na tentativa, numa transação. Do Orca, só `effectsApplied` igual a `false` do JSON, na resposta do `worker-start`, a produz. Ela leva uma evidência que o núcleo grava no evento sem interpretar: `{"source": "orca", "effects_applied": false, "code"}`. Se uma exceção interrompe a conferência depois da reserva, ou o registro da tentativa, nada foi chamado: a operação termina `not_committed`, só com o tipo da exceção, que segue (R124-06). As três saídas anteriores ao início (recusa, exceção e recurso ocupado) fecham a reserva por `Journal.release`, numa transação só: a operação ainda `intended`, na mesma geração (o último evento `intended` ou `reopened`), e a última tentativa nem `started` nem `uncertain`. Se não fecha, a exceção segue igual e nada diz `not_committed` (R124-12). `Journal.mark` recusa a mesma passagem com uma tentativa que começou. `Journal.reopen` recusa com uma tentativa `started`, que precisa ser reconciliada antes; uma `uncertain` passa ao estado provado da operação, `failed` ou `not_committed`. Uma tentativa só começa na reserva para a qual foi conferida: `reserve` e `reopen` devolvem a geração, quem tenta a repassa, e `begin_attempt` a compara na transação em que grava, antes do estado. Se outro processo reabriu a operação, recusa com `StaleError`, nada inicia nem é gravado, e a reserva do outro fica intacta. Uma observação no meio não impede (R124-15) |
| B-05 | De uma falha do `worker-start`, o journal guarda o tipo, o comando, o código de saída e o código de erro, se for um dos que o SAWE já leu do Orca; senão, `not known`. A mensagem aparece na resposta, sem o caminho do executável e filtrada como a causa, qualquer que seja o código de saída (R124-16). No núcleo, uma exceção diz em `recorded` o que dela pode ser gravado; sem isso, só o tipo. O mesmo vale para o que não pôde ser lido na última conferência (R124-14). Em outra falha do `worker-start`, gravada primeiro, a resposta traz `dispatch` e `cause`, o `last_failure` do dispatch da tarefa, se ele não estava listado antes. O texto é cortado em 300 caracteres, tem a pasta pessoal trocada por `~` e o que parece credencial por `***`. Ele não é gravado (D-120-12): o journal guarda só o ID do dispatch, num evento `dispatch_seen`. Não muda o estado nem a mensagem original, e uma falha nessa leitura não a esconde |
| B-06 | O leitor de cada agente pode dizer os modelos: `opencode models`, na pasta da worktree, e `agy models`, só a primeira coluna. Sem leitor, com erro, com saída que não é texto ou com lista vazia: não conferido, dito também no despacho |
| B-07 | Fato `model_listed`, falso só pela D-120-6. Razão `MODEL_NOT_LISTED`, e `_recheck` também recusa. A mensagem traz até cinco nomes parecidos. O que se diz do terminal e do modelo vai em `notes`, cada uma com `stage` (`observation` ou `start`) e `text`; depois de executar, com sucesso ou falha, valem as da última conferência. Uma falha ao lê-las não impede decisão nem efeito (R124-08) |
| B-08 | `grants review` faz a B-07 antes de pedir `AUTORIZO`. No agy, a tela diz "não está na lista" ou "não conferido", com os parecidos, e deixa seguir |
| B-09 | `grants review` recusa antes de `AUTORIZO` se o `domain.json` do perfil não declara a capacidade do despacho e `publish_review`, cada uma com o adaptador que o host registra, e diz o que encontrou e o que pôr (R124-07). A falta de contrato, já recusada hoje, passa a dizer a chave (`operations.contracts`) |
| B-10 | Quando `contract_supported` é falso porque o perfil não pede o contrato, a resposta do despacho diz a chave que falta |
| B-11 | `worker permissions apply` e `check` trazem em `warnings` cada link, dentro de uma pasta de `read`, cuja pasta real não está em `read` nem na worktree, com o caminho a incluir. Só o primeiro nível de cada pasta e de `skills/` é lido, com no máximo 20 avisos. No OpenCode o aviso não aparece, porque ele não resolve links |
| B-12 | `worker permissions show` traz `task_text`: o trecho a colar na tarefa, com o tipo de relatório e o envelope que o contrato da finalidade pede, a ordem de entrega e os comandos que o conjunto permite. Ele não promete nada que o conjunto recuse |
| B-13 | Nenhum teste chama Orca, agy ou OpenCode de verdade |
| B-14 | Terminal e modelo são lidos antes das outras guardas da última conferência, porque podem demorar. A validade da autorização é conferida mais uma vez dentro do início, imediatamente antes do `worker-start`: vencida, nada é chamado, e a tentativa e a operação terminam `not_committed`, com a evidência `{"source": "sawe", "reason": "authorization_expired"}` (R124-03). Vale nos dois despachos |

| Leitura | `terminal_of_run` |
| --- | --- |
| `runId` nulo | **falso** |
| `runId`, lista do mesmo Run com a tarefa | verdadeiro |
| `runId`, lista do mesmo Run, sem `page` e sem a tarefa | **falso** |
| `runId`, lista do mesmo Run, com `page` e sem a tarefa | verdadeiro, não conferido |
| `runId`, lista com `runId` ausente, de outra forma ou de outro Run | verdadeiro, não conferido |
| `runId`, lista em forma desconhecida | verdadeiro, não conferido |
| erro, ou resposta sem `runId` | verdadeiro, não conferido |

### 6.4 Mutações

| # | Mutação | Tem de falhar |
| --- | --- | --- |
| 1 | `runId` ausente tratado como nulo | B-02 |
| 2 | `run-current` lido sem as variáveis de quem chama | B-01 |
| 3 | Lista com `page` e sem a tarefa recusa | B-03 |
| 4 | `effectsApplied` ausente, ou `0`, tratado como `false` | B-04 |
| 5 | `effectsApplied: false` de outro comando grava `not_committed` | B-04 |
| 6 | `last_failure` de um dispatch antigo é mostrado | B-05 |
| 7 | Modelo fora da lista do agy recusa | D-120-6 |
| 8 | Lista vazia do OpenCode recusa | B-06 |
| 9 | Sem a B-07 em `_recheck` | B-07 |
| 10 | Sem a última conferência da validade, em cada um dos dois despachos e na publicação | B-14, A-11 |
| 11 | A causa volta para o que é gravado, no despacho ou nos encerramentos da PR A | D-120-12 |
| 12 | O Run da lista conferido só quando não há `page` | B-03 |
| 13 | A reserva não é fechada quando a conferência levanta uma exceção | B-04 |
| 14 | `grants review` confere só o nome da capacidade | B-09 |
| 15 | As notas da observação continuam depois da execução, ou uma exceção ao lê-las se propaga | B-07 |
| 16 | A reserva é fechada sem olhar a última tentativa, ou olhando-a em outra transação | B-04 |
| 17 | Sem a geração da reserva, ou com qualquer evento no lugar dela | B-04 |
| 18 | `mark` ou `reopen` aceitam uma tentativa `started`; `reopen` diz `not_committed` de uma que falhou | B-04 |
| 19 | Sem a conferência depois de `begin_call`, sem a do transporte, ou esta antes da credencial | A-19 |
| 20 | Uma chamada não enviada fica em dúvida, ou uma exceção qualquer vira não enviada | A-19 |
| 21 | A chamada não enviada conta em `begin_call`, em `already_called`, no passo guiado ou no efeito | A-19 |
| 22 | Uma chamada não enviada aceita resposta, uma em dúvida vira não enviada, ou o motivo é livre | A-19 |
| 23 | O texto do erro volta ao journal: pelo núcleo, por `_recheck`, pelo código ou pela evidência do encerramento | D-120-12 |
| 24 | O stderr, a mensagem ou o caminho do executável aparecem sem filtro na resposta | B-05 |
| 25 | `begin_attempt` sem comparar a geração, comparando-a fora da transação, ou comparando a revisão no lugar dela | B-04 |
| 26 | `submit`, `attempt` ou a repetição (`reopen` e `retry`) não repassam a geração, ou a leem de novo depois | B-04 |
| 27 | Uma recusa com código de saída 0 perde a mensagem do Orca, ou a mostra sem filtro | B-05 |

### 6.5 O que a revisão da PR #124 mudou

| Achado | Mudança |
| --- | --- |
| R124-01 | Teste da B-04: uma resposta que não é `ok: false` |
| R124-02 e R124-05 | B-03 e a tabela do 6.3: a forma real da lista, e o Run conferido antes de tudo |
| R124-03 | B-14 e A-11: a validade conferida por último |
| R124-04 | D-120-12, B-05, A-23, A-27, A-28 e A-30: a causa é mostrada, nunca gravada |
| R124-06 | B-04 e B-06: saída ilegível, e nenhuma reserva órfã |
| R124-07 | B-09: o par capacidade e adaptador |
| R124-08 | B-06 e B-07: notas da última conferência, com o estágio |
| R124-09 | Só teste, da D-120-12: a causa de um pedido não entregue, em `last_failure` ou em `lastError`, sai sem credenciais em `grants settle` e em `operation close --undelivered` |
| R124-10 | Só teste, da B-06 e da B-07: também sem finalidade, só valem as notas da última conferência |
| R124-11 | Só teste, da A-30: o `--reason` impresso é fixo; a falha original fica na tela |
| R124-12 | B-04: a reserva é fechada numa transação só, e `mark` e `reopen` não negam uma tentativa que começou |
| R124-13 | A-11 e A-19: a validade conferida até o envio, e a chamada que não foi enviada |
| R124-14 | D-120-12, B-05 e A-23: nenhum texto do erro é gravado |
| R124-15 | B-04: uma tentativa só começa na reserva para a qual foi conferida |
| R124-16 | B-05: a mensagem do Orca aparece também quando ele recusa com código de saída 0 |

## 7. PR C: OpenCode e Coordinator (#119 e #120)

> **Não implementar como está (27/12/2026, D-SEP3-24).** A release foi adiada, e esta PR foi dividida. C-01 a C-05 (#119) seguem como estão escritos, em PR própria. C-06 a C-12 (#120) foram redesenhados na [SEP-0004](../sep-0004/especificacao.md#6-a-120-redesenhada), que diz o destino de cada um e do que era a D-120-10. O texto abaixo fica como registro.

### 7.1 Decisões propostas

| ID | Decisão | Por quê |
| --- | --- | --- |
| **D-120-10** | As permissões do Coordinator são um conjunto do perfil, como as dos outros papéis, com um grupo novo, `coordinate`, só do OpenCode | Reaproveita `show`, `apply`, `check` e `remove`, já revisados na 1.1.0. Substitui o arquivo escrito à mão |
| **D-120-11** | As recusas do OpenCode são lidas da sessão na hora da pergunta, sem cópia no registro do SAWE | O SAWE não estava presente quando elas ocorreram. Copiá-las criaria um segundo registro, com outra garantia |

### 7.2 Requisitos

| ID | Exigido |
| --- | --- |
| C-01 | Numa operação cujo conjunto é do OpenCode, `operation track` diz `permissions_in_force`: `true` se todas as mensagens da sessão são do perfil do conjunto; `false` se alguma é de outro; `null` sem sessão legível ou sem perfil na sessão. Com `false`, a nota diz que as regras do conjunto não valeram e quais agentes atuaram |
| C-02 | A C-01 informa. A conformidade continua julgada pelas regras de hoje, que já tratam outro perfil como incompatível |
| C-03 | O leitor do OpenCode guarda, de cada parte com `error.type == "permission.rejected"`, o instante, a ferramenta e o comando ou caminho, cortado em 300 caracteres. O texto de arquivos gravados nunca é guardado nem mostrado |
| C-04 | `worker permissions log` inclui as recusas das operações do OpenCode, com `source: "opencode_session"`. As do agy ganham `source: "sawe"` só na resposta; o arquivo não muda |
| C-05 | Uma sessão que não pôde ser lida aparece em `unread`, com a operação e o motivo. Nunca some, nem vira "nenhuma recusa" |
| C-06 | Grupo `coordinate`: consultas do SAWE (`status`, `doctor`, `next`, `check`, `context`, `plan`, `domain`, `profile`, `operation show`, `register`, `track` e `associate`, `reconcile`, `worker permissions show`, `check` e `log`) e do Orca (`run-current`, `run-list`, `run-show`, `task-list`, `worker-list`, `worker-show`, `worker-read`, `dispatch-show`, `inbox`, `check`) |
| C-07 | Com `coordinate`, são negados depois de tudo, inclusive de `run`: `--live`, `--authorization`, `--config-dir`, `--state-dir`, `operation close`, `operation recover`, `sawe_orca.grants`, `worker permissions apply` e `remove`, e no Orca `worker-start`, `worker-stop`, `worker-abandon`, `worker-release`, `dispatch` e `reset`. A negação vale também com aspas, barra invertida ou espaço dobrado no meio, até onde a regra enxerga |
| C-08 | `operations.roles.<papel>.permissions` nomeia o conjunto de um papel sem finalidade. `show`, `apply` e `check` aceitam `--role` no lugar de `--purpose`; os dois juntos são erro. `apply --role` nunca cria autorização nem operação |
| C-09 | `coordinate` com `commit`, `publish` ou `write` é erro. Um conjunto com `coordinate` numa finalidade de despacho também é |
| C-10 | O comando de um host próprio entra em `run`, por extenso. A documentação diz que uma regra compara texto: um host que publique sem `--live` não é barrado |
| C-11 | `integration/opencode/coordinator-sawe.json` continua no pacote e passa a apontar para o comando. Um teste compara: nada do que o arquivo nega é liberado por `coordinate` |
| C-12 | A documentação diz que as regras restringem um agente, não um processo, e que valem até `remove` |

### 7.3 Mutações

| # | Mutação | Tem de falhar |
| --- | --- | --- |
| 1 | Sessão ilegível dá `permissions_in_force: true` | C-01 |
| 2 | Dois perfis na sessão, um deles certo, dá `true` | C-01 |
| 3 | Erro comum de ferramenta contado como recusa | C-03 |
| 4 | Conteúdo de arquivo gravado aparece em `log` | C-03 |
| 5 | Sessão ilegível some de `log` | C-05 |
| 6 | `run` libera `--live` com `coordinate` | C-07 |
| 7 | `coordinate` aceito com `publish` | C-09 |

## 8. Gates

```sh
SAWE_REQUIRE_OPA=1 python -m pytest -q
opa check --strict tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies
opa test tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies -v
git diff --check
```

`CI` e `Compatibility` verdes no Linux. O macOS do GitHub Actions não é gate. Nenhum teste inicia worker nem acessa a rede.

## 9. Fora de escopo

- Retomar uma chamada que ficou em dúvida em versões anteriores.
- Repetir um envio incerto, ou perguntar ao GitHub se ele aconteceu, além do que `track` já lê.
- Trocar o modelo ou o terminal por conta própria.
