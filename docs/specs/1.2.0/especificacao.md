# SAWE 1.2.0: menos trabalho perdido quando algo falha

**Data:** 25/12/2026. **Autor:** agente Arquiteto. **Destinatários:** agente Developer (implementação) e mantenedor (decisões, teste no Mac, merge).

**Base:** `main@70f6d0f`, igual à `v1.1.0` em `src/`. **Protótipo da PR A:** [`prototipo.patch`](prototipo.patch), sobre essa base.

**Origem:** o piloto da 1.1.0 ([notas](../../releases/1.1.0.md)), issues [#114](https://github.com/A11yDevs/sawe/issues/114) a [#120](https://github.com/A11yDevs/sawe/issues/120).

## 1. O que muda para quem usa

| Hoje, na 1.1.0 | Na 1.2.0 | PR |
| --- | --- | --- |
| `track` antes de publicar fecha a publicação, e o parecer pronto se perde | O parecer continua publicável enquanto valer | A |
| Uma falha de certificado ao publicar gasta a única chamada | A conexão é aberta antes de reservar a chamada; se falhar, nada se gasta | A |
| Um despacho que o Orca recusou fica `uncertain`, e só um script o encerra | `operation recover --not-started` o encerra, se o Orca provar que nada iniciou | A |
| Modelo ou terminal errado só aparece depois da autorização, sem a causa | O que dá para saber é conferido antes, e a recusa traz a causa | B |
| Falta no perfil, link de skill e tarefa incompleta só aparecem com o agente rodando | Avisos antes do despacho | B |
| No OpenCode, não se sabe se o agente certo iniciou nem o que foi recusado | O acompanhamento diz as duas coisas | C |
| A sessão que coordena pede uma autorização por comando | As regras dela saem do perfil | C |

## 2. O que foi verificado

- **O efeito de `track` antes de publicar** vem de uma regra só: `operation_open` exige `submitted`, em `publishing.py` e em `Journal.begin_call`. A transição de `worker_completed` para `committed` já existe, e um worker que terminou bem já podia publicar (P072-R1). Com a regra ampliada, o parecer publicado depois do `track` chega a `committed`.
- **A conexão.** Contra um servidor HTTPS local com certificado não confiável, a falha acontece no aperto de mão, antes de qualquer byte do pedido. A mesma conexão, já aberta, serve para o envio.
- **"Não iniciou" é demonstrável** com o que o SAWE já lê: a lista completa de workers, com a prova estrutural `not_materialized` (Q03-R2, [#60](https://github.com/A11yDevs/sawe/issues/60)), e `dispatch-show --task`. No piloto, com `consumer_fenced`, este último respondeu `dispatch: null` no Orca 1.4.322.
- **Protótipo da PR A** (Linux, Python 3.13, OPA 1.23.2): 19 testes novos passam. A suíte da base falha em 17 casos, todos porque afirmam o comportamento antigo (§5).

- **O caso do modelo indisponível, lido no Orca real (1.4.322).** O dispatch **existe**: `status: "failed"`, worker `failed` e `exited`, `stage: "dispatch_input"`, `brief_fetched_at` e `last_heartbeat_at` nulos, terminal ainda registrado (`owned`). A causa está em `last_failure`, do dispatch, e em `lastError`, do worker: a tarefa não foi entregue ao agente porque o modelo não existe. Não é `not_materialized`, então precisa de uma regra própria (A-27).
- **Listas de modelos.** `opencode models` imprime um identificador por linha, no mesmo formato do pedido, e o modelo que falhou no piloto não está nela. O agy 1.6.2 tem `agy models`; a forma da resposta ainda não foi lida.

## 3. Entregas

| PR | Issues | Estado desta especificação |
| --- | --- | --- |
| **A** | #114, #115, #117 | Pronta para implementar |
| **B** | #116, #118 | Rascunho (§6). Depende de uma leitura do Orca e do agy reais |
| **C** | #119, #120 | Rascunho (§7). Depende de uma leitura do OpenCode real |

Uma PR por vez, na ordem A, B, C. A release é outra PR.

## 4. Decisões propostas

O merge de cada PR ratifica as que ela descreve.

| ID | Decisão | Por quê |
| --- | --- | --- |
| **D-120-1** | Um parecer é publicável também em `worker_completed`, se o worker terminou com sucesso. Muda a regra da R21 que o G-2 deixou para o mantenedor | É a mudança menor: não cria estado nem adia o fim da operação. A issue sugeria manter a operação aberta; o efeito para quem usa é o mesmo |
| **D-120-2** | A conexão com o GitHub é aberta antes da reserva, e o envio usa essa mesma conexão | Uma conferência separada deixaria um intervalo entre conferir e enviar. A regra de não repetir um efeito incerto não muda |
| **D-120-3** | `--not-started` pede um motivo, mas não um arquivo de autorização | Quem decide é a prova, lida do Orca. A autorização não protegeria nada: outro despacho continua exigindo a sua |
| **D-120-4** | `--not-started` só vale depois da janela da tentativa (S-1b3): 210 s depois da falha | Um `worker-start` que estourou o tempo pode ainda estar a caminho |
| **D-120-5** | Um dispatch que falhou ao receber a tarefa também conta como não iniciado, mas só se a pessoa o nomear | O Orca prova que o worker acabou e que a falha foi na entrega. Que o agente não leu nada é quase certo, não demonstrado: por isso a pessoa confirma qual é |

## 5. PR A

### 5.1 Publicar depois do `track` (#117)

| ID | Exigido |
| --- | --- |
| A-01 | `operation_open` é verdadeiro em `submitted`, e em `worker_completed` quando o Orca diz `exited` e `succeeded` do mesmo worker. Em qualquer outro caso, é falso |
| A-02 | `Journal.begin_call` aceita `submitted` e `worker_completed`. Continua a ser uma chamada por execução e efeito |
| A-03 | Todos os outros fatos continuam exigidos: autorização, execução, revisões atuais, relatório admissível, nenhuma chamada anterior |
| A-04 | Depois de publicado, `track` leva a operação de `worker_completed` a `committed` |
| A-05 | O passo guiado, em `worker_completed` sem chamada gravada, consulta o Orca: com `succeeded`, `awaits: "publication"`; senão, `awaits: "another_attempt"`. `operation close` aparece nos dois |
| A-06 | Nenhum estado novo, e `user_version` continua 1. Um journal com uma chamada feita em `worker_completed` é lido pela `v1.1.0` |

| Estado | Worker no Orca | `operation_open` |
| --- | --- | --- |
| `submitted` | qualquer | verdadeiro, como hoje |
| `worker_completed` | `exited`, `succeeded` | **verdadeiro** |
| `worker_completed` | `exited`, `failed` ou `cancelled` | falso |
| `worker_completed` | `live`, `unverifiable` ou sem resposta | falso |
| `uncertain`, `committed`, `failed`, `abandoned`, `not_committed`, `intended` | qualquer | falso |

### 5.2 Conectar antes de reservar (#115)

| ID | Exigido |
| --- | --- |
| A-10 | `review_transport.connect` abre a conexão TLS com `api.github.com`, com o certificado verificado, e não envia nenhum byte de HTTP nem usa a credencial. A falha diz só o tipo (`SSLCertVerificationError`) |
| A-11 | `Publishing` abre a conexão antes de `begin_call`. Se falhar, nada é reservado, e a mensagem diz isso |
| A-12 | O envio usa essa conexão. Uma conexão perdida não é refeita sozinha: `http.client` não pode reabri-la |
| A-13 | A conexão é fechada em todos os caminhos, também quando `begin_call` recusa ou outro processo já fez a chamada |
| A-14 | Fato novo `publisher_reachable`, falso só quando a conexão foi tentada e falhou. Razão nova na política de referência: `GITHUB_NOT_REACHABLE`. Uma política da 1.1.0 não o conhece, e a A-11 recusa do mesmo modo |
| A-15 | Uma falha depois de aberta a conexão continua em dúvida, sem nova chamada. O transporte continua sem seguir redirecionamento |
| A-16 | `sawe doctor` traz a checagem `github-tls`. O texto da falha diz que o certificado não é confiável para este Python |
| A-17 | `sawe_orca.grants review` faz a mesma conferência antes de pedir `AUTORIZO`: sem conexão, recusa e não grava nada |
| A-18 | Nenhum teste acessa a rede: a conexão é injetável em `OrcaRuntime`, no publicador e no comando de autorização |

### 5.3 Encerrar o que não iniciou (#114)

| ID | Exigido |
| --- | --- |
| A-20 | `sawe operation recover OP --not-started --reason TEXTO [--dry-run]`. Sem motivo, é erro. Junto de `--dispatch ID`, vale a A-27. Com `--dry-run`, mostra o que faria e não grava |
| A-21 | Só para uma operação `uncertain` cuja última tentativa não tem recibo |
| A-22 | Grava `not_committed` só se a tabela abaixo disser "encerra" em **duas leituras iguais** |
| A-23 | O evento guarda o motivo, a falha original, a tarefa, o dispatch lido e quantos workers foram lidos. Se algo foi gravado na operação enquanto ela era julgada, nada é gravado |
| A-24 | Depois, o mesmo trabalho aceita um despacho com `--supersedes OP`, e a worktree fica livre |
| A-25 | Uma abstenção termina com código 1 e diz o motivo num código fixo. Em `too_early`, diz quantos segundos faltam |
| A-26 | A resposta de um despacho que ficou `uncertain` cita este comando |
| A-27 | Com `--dispatch ID`, encerra também quando esse é o **único** dispatch da tarefa posterior à chamada e o Orca diz, nas duas leituras, tudo isto: worker `failed`, `exited` e `stage: "dispatch_input"`; dispatch com `status: "failed"`, e com `brief_fetched_at` e `last_heartbeat_at` presentes e nulos. Um campo ausente não é nulo. O texto da falha é mostrado e guardado, cortado, mas nunca decide |
| A-28 | Sem `--dispatch`, nesse mesmo caso, a resposta é `brief_not_delivered`, com o dispatch, a causa e o comando completo para repetir |

A regra vale sobre os dispatches da tarefa que **não** estavam listados antes da chamada (`precall`). Sem `precall` gravado, vale sobre todos.

| Lista de workers | Dispatches da tarefa | `dispatch-show` | Resultado |
| --- | --- | --- | --- |
| completa | nenhum | `null`, ou um que já existia | **encerra** |
| completa | todos `not_materialized` | `null`, um deles, ou um que já existia | **encerra** |
| completa | algum que não é `not_materialized` | qualquer | `may_have_started`: use `--dispatch` |
| completa | um só, nas condições da A-27, nomeado pela pessoa | ele | **encerra** |
| completa | um só, nas condições da A-27, não nomeado | ele | `brief_not_delivered` |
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

## 6. PR B, em rascunho (#116 e #118)

Falta ler, na máquina do mantenedor, a forma de `agy models`, `run-current` e `task-list`.

- **Terminal.** Recusar antes da reserva um despacho de um terminal que não está ligado ao Run da tarefa. A definir: como o Orca diz isso sem efeito.
- **Modelo.** Conferir com a lista que o próprio agente dá: `opencode models` e `agy models`. Uma lista que não pôde ser lida é "não conferido", nunca "existe".
- **Causa.** Na falha do `worker-start`, trazer o `last_failure` do dispatch, cortado, sem caminhos nem segredos.
- **Perfil.** Dizer, antes da autorização, que a finalidade não tem contrato ou que a política e o `domain.json` não têm a capacidade.
- **Skill.** `apply` e `check` avisam quando a pasta real de uma skill em `read` não está em `read`, e dizem o caminho a incluir.
- **Tarefa.** Aviso, nunca recusa, quando a tarefa de parecer não menciona o envelope.

## 7. PR C, em rascunho (#119 e #120)

- **Agente iniciado.** A sessão do OpenCode já traz o perfil de cada mensagem. Se for outro, o acompanhamento diz que as regras do conjunto não valeram; sem sessão, é desconhecido.
- **Recusas.** `worker permissions log` lista as do OpenCode, lidas da sessão, com a origem indicada.
- **Coordinator.** Um comando gera as regras do Coordinator a partir do perfil: leitura e acompanhamento liberados; `--live`, `operation close`, `recover` e a escrita de autorizações negados. As regras restringem um agente, não um processo.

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
