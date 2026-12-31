# E1-b: a superação por evidência

**Estado:** autorizada pelo mantenedor em 30/12/2026, depois do merge da [#189](https://github.com/A11yDevs/sawe/pull/189). A regra é a [D-SEP6-10](../../architecture/sep/sep-0006-delimitacao-de-responsabilidade.md#6-operação-que-terminou-sem-prova), já ratificada, com as quatro condições. Implementada na [#190](https://github.com/A11yDevs/sawe/pull/190), cujo merge, em 31/12/2026, ratificou as decisões D-SE abaixo. A [E1-c](especificacao-corte.md) trata a evidência contestada e encerra a D-SE-7. **Base:** `main@a4380dd`. **Anexos:** [prompt](prompt-superacao.md) e [protótipo](prototipo-superacao.patch), descartável.

## 1. O problema

Uma tentativa que terminou sem prova segura toda recomendação do trabalho, mesmo depois de outra provar o mesmo objetivo. Só `operation close` a solta, e ele sai na E1-c.

"A" é a operação que terminou; "B", a que pode superá-la.

**O que o protótipo mostrou, nos dois domínios:**

| Pergunta | Resultado |
| --- | --- |
| A sem prova, B provada depois | `next` solta, e os eventos de A ficam iguais |
| Publicação ou artefato de B editado | Volta a segurar; desfeita a edição, solta de novo |
| Revisão nova depois de B | Continua superada; o que falta é dito pelo estado do trabalho |
| B antiga, registrada antes ou depois de A | Não supera |
| Perfil errado em A, refeito por B | Segura; com a declaração da D-SE-6, solta |
| Basta corrigir `operation_outcome_unproven`? | **Não.** `workflow.plan@1` se abstém por outro caminho, `operation_pending`, em `planning_basis.qualify` |
| A só é acompanhada depois que B concluiu | Em software, **não supera**: o fim de A foi conhecido depois da prova. No exemplo, a data do recibo resolve (D-SE-4) |

A suíte existente passou com o protótipo, menos um teste: a saída de `next` é comparada inteira. Por isso os campos novos só aparecem quando há o que dizer (SE-08).

## 2. Decisões

| ID | Decisão |
| --- | --- |
| D-SE-1 | Uma função pura do kernel, em `sawe.supersession`, recebe as operações terminadas, as concluídas do mesmo trabalho, as respostas do domínio e os eventos, e devolve, para cada A, quem a superou ou por que cada candidata não serve. Não grava, não lê o journal sozinha e não conhece domínio |
| D-SE-2 | O kernel confere o que não depende de domínio (§3.1). O domínio só responde às perguntas do §3.2, cada uma com sim, não ou não sei. Só "sim" serve, e resposta ausente é "não sei" |
| D-SE-3 | A ordem vem da execução e do efeito (§3.3), e nunca de `created_at` |
| D-SE-4 | O fim de A é o que o executor data, se ele data; senão, quando o journal soube. O exemplo documental passa a gravar `started_at` e `ended_at` no recibo. Em software, `track` guarda `worker.ended_at` **se** o registro do Orca que ele já lê trouxer `completedAt`. Sem o campo, nada falha. Nenhuma chamada nova ao Orca |
| D-SE-5 | A relação vale para toda A terminada, também a que provou o objetivo e não foi aceita pela conformidade. O que ela solta é dito à parte, em `releases` |
| D-SE-6 | O perfil pode declarar quais checagens de conformidade de A se resolvem pela de B: `operations.resolved_by_substitute`, em software, e `resolved_by_substitute`, no exemplo. É uma lista sem repetição de checagens do domínio. Ausente quer dizer nenhuma. `authorization` e `permissions` não entram: saem na E1-c |
| D-SE-7 | Em software, operação com contrato não supera nem é superada nesta PR. Um parecer com contrato só é provado pela chamada com que o próprio SAWE o publica, e ela sai na E1-c. Isso é dito com `contract_not_compared` |

Nada disso cria comando, capacidade, evento, tabela, grant ou despacho.

## 3. A regra

### 3.1 O que o kernel confere

**De A:** `worker_completed`, com observação gravada, e `managed.admitted("abandon", …)` a aceita. Essa função já recusa worker que não terminou, fonte não lida, chamada não identificada, resposta de outra coisa e regras que falharam. A tem domínio, unidade e perfil.

**De B:** outra operação; mesmo domínio, unidade, perfil e capacidade; `committed`; worker `ended`; objetivo `proven`; entrega `confirmed`.

**Das duas:** as duas sem contrato, ou com contrato de mesmo `id` e `version`; e cada efeito pedido a A está em B com valor verdadeiro. A sem nenhum efeito não é superada.

### 3.2 O que o domínio responde

| Pergunta | Software | Exemplo documental |
| --- | --- | --- |
| `same_work` | Mesma finalidade, e mesmo alvo; ou um é a issue e o outro a PR da mesma unidade, com associação verificada (`units.VERIFIED`) | Mesmo documento |
| `covers` | Os achados de B contêm os de A | Sim: a capacidade é a finalidade |
| `current_then` | `snapshots.applies_to_current` gravado em B é verdadeiro. Se ficou desconhecido só porque B enviou outro commit depois do relatório, a base é a que os relatórios que a provaram declaram ([D-CA-6](candidata.md#5-a-segunda-candidata)) | O que B entregou é da revisão vista quando foi julgada |
| `stands` | Cada publicação confirmada de B ainda testemunha, por `witness`, sobre a leitura **de agora**. Se as publicações não foram todas lidas, não sei | O artefato de B está lá como ela o deixou, ou o que está lá é de outra execução, cujo registro tem o recibo deste mesmo conteúdo: artefato, produtor e hash. Editado, retirado, sem registro ou com recibo de outra coisa: não. Ilegível, ou de uma execução que não falhou e ainda não disse o que escreveu: não sei |

`stands` é o que faz a superação cair quando a evidência é contradita. Revisão nova não a derruba.

### 3.3 A ordem

B é posterior se valem as duas linhas:

1. B **começou** depois de A começar, pelo mesmo executor; ou **entregou** depois de A começar, com folga de 60 segundos quando os relógios são de sistemas diferentes. No exemplo, o relógio é um só, e a folga é zero.
2. O fim de A, pela D-SE-4, não é posterior ao momento em que o journal gravou `committed` em B.

Data ausente, malformada ou com fim antes do início é desconhecida, e não supera. Pelo journal, o fim de A é o primeiro `observed` da **última** sequência sem interrupção em que o worker está `ended`: se ele foi visto rodando depois, conta o fim novo.

Isso cumpre a tabela do [plano, §4.1](plano.md#41-o-recorte-da-e1-b): quando o fim de A é anterior ao começo de B, as duas linhas já valem.

### 3.4 O que ela solta

| Retenção | Sai quando |
| --- | --- |
| `operation_outcome_unproven` | A é superada |
| O `operation_pending` do plano | A é superada, e nenhuma checagem dela segura em transição alguma |
| Uma checagem de conformidade que a política não aceita | A é superada, o perfil declara a checagem (D-SE-6) e a de B está `satisfied` |
| Qualquer outra | Nunca por aqui |

A continua em `held` e em todos os outros cálculos.

## 4. Requisitos

| ID | Requisito |
| --- | --- |
| SE-01 | Com A sem prova, ou de fim desconhecido, `workflow.register@1` e `workflow.track@1` de B respondem `ok` |
| SE-02 | A regra do §3 decide, inteira, nos dois domínios |
| SE-03 | Linhas, tentativas e eventos de A são idênticos antes e depois. Consultar não grava |
| SE-04 | Uma só resposta por leitura: `next`, `workflow.context@1`, guardas, `held` e `workflow.plan@1` usam a mesma. Ela é calculada uma vez por leitura do domínio |
| SE-05 | `workflow.context@1` mostra, em A, `superseded_by` com o ID de B e `releases` com o que soltou. Se há candidata que não serve, mostra `not_superseded_by`, com o ID e um código. O estado, o objetivo e as violações de A continuam à vista |
| SE-06 | Os códigos são enumerados e saem por nome (`reasons`): `another_contract`, `contract_not_compared`, `effects_not_proven`, `another_work`, `not_covered`, `not_current_then`, `evidence_contradicted`, `evidence_not_read`, `order_unknown`, `not_after`, `end_known_after_the_proof`. Só entram em `not_superseded_by` as candidatas que passaram o §3.1 "de B" |
| SE-07 | Nada de outro perfil aparece, nem como candidata |
| SE-08 | Sem operação terminada retendo algo, nenhum campo novo aparece, e o journal não é lido a mais |
| SE-09 | Uma declaração inválida da D-SE-6 é erro de perfil |
| SE-10 | `workflow.context@1` não sugere a decisão `abandon_operation` para uma A superada |
| SE-11 | A skill diz: acompanhe a tentativa que terminou **antes** da que a substitui, e o que cada código pede |

Com várias candidatas que servem, vale a concluída há mais tempo entre as que têm `satisfied` em toda checagem que segura A e que o perfil declara (D-SE-6); se nenhuma tem, a concluída há mais tempo. A resposta não depende da ordem de registro.

## 5. Oráculo

Cada linha é um teste escrito à mão, nos dois domínios quando se aplica. A partir de um caso que supera, muda-se **um** fato.

| ID | Caso | A segura? |
| --- | --- | --- |
| AJ-04 | Tudo do §3 vale | Não |
| AJ-04 | B não concluída, sem prova, ou com entrega só `associated` | Sim |
| AJ-04 | B de outra unidade, perfil, capacidade, finalidade ou alvo | Sim |
| AJ-04 | B entregou numa revisão que já não valia quando foi julgada | Sim |
| AJ-04 | Associação entre issue e PR só declarada | Sim |
| AJ-05 | A superada, com checagem violada ou desconhecida que a política não aceita e sem declaração | Sim, por ela, e não pela falta de prova |
| AJ-06 | A mesma, declarada, com a de B `satisfied` | Não; a violação de A continua no contexto |
| AJ-06 | Declarada, com a de B desconhecida ou condicional | Sim |
| AJ-07 | A em `intended`, `submitted` ou `uncertain`; worker rodando ou desconhecido; fonte não lida; chamada não identificada; resposta de outra coisa | Sim |
| AJ-08 | B antiga, registrada depois de A | Sim |
| AJ-08 | A e B sobrepostas, com o fim de A conhecido antes da prova de B | Não |
| AJ-08 | Sobrepostas, com o fim de A conhecido só depois | Sim |
| AJ-08 | A acompanhada depois de B, mas com data de fim do executor anterior à prova | Não |
| AJ-08 | Datas ausentes, malformadas, fora da faixa ou dentro da folga | Sim |
| AJ-08 | O worker de A foi visto rodando depois de `ended` | Conta o fim novo |
| AJ-09 | B corrigiu parte dos achados de A | Sim |
| AJ-09 | B provou só parte dos efeitos pedidos a A | Sim |
| AJ-10 | Cada linha acima, por `next`, `workflow.context@1` e `workflow.plan@1` | A mesma resposta |
| SE-A | Publicação de B editada, retirada ou inadmissível; artefato mudado ou ausente | Sim; volta a soltar se a evidência volta |
| SE-A | O artefato diz ser de outra execução, e o registro dela não tem o recibo deste conteúdo (R190-03) | Sim |
| SE-A | Outra execução escreveu o artefato, com o recibo, registrada no SAWE ou não | Não |
| SE-A | Revisão nova depois de B | Não |
| SE-04 | O plano recebe `superseded_by` de uma operação que não está na mesma leitura, uma só vez e `committed` (R190-04) | Sim |
| SE-04 | No exemplo, um registro de execução usado na superação muda durante o plano (R190-05) | O plano se abstém, por `source_stale` ou `freshness_unknown` |

**Sobre o CLIPS.** O plano pedia que ele desse a mesma resposta. As regras de hoje julgam uma operação por vez e nenhuma calcula `operation_outcome_unproven`: não há resposta a comparar, e nenhum arquivo `.clp` muda.

**Sobre o TLA+.** `Kernel.tla` descreve uma operação e o que grava nela; `Mediation.tla`, um pedido que grava. A superação só lê. Os modelos não mudam, e o relatório da PR confirma isso.

## 6. Mutações focais

Cada uma tem de derrubar um teste: ordenar por `created_at`; não conferir a cobertura; não conferir os efeitos; tirar A de `held`; soltar a checagem sem declaração; soltar com a de B desconhecida; não usar `admitted`; aceitar o fim de A conhecido depois da prova; ignorar que o worker voltou a rodar; não olhar a evidência de agora; derrubar a superação por revisão nova; tratar "não sei" como sim; aceitar B de outro perfil; soltar só o fato e não o plano; usar a superação só na consulta; aceitar associação só declarada.

## 7. Limites

- **Em software, acompanhar B antes de A pode prender o trabalho**, se o Orca não datar o fim. Não sei se ele envia `completedAt` em `worker-show`: `dispatch-show` traz `completed_at`, e nada além disso foi visto. O contexto diz `end_known_after_the_proof`, e a skill previne. Se acontecer, outra tentativa que prove o objetivo solta.
- Uma transcrição que não pôde ser lida não conta como fonte não lida, como hoje em `operation close`.
- `sawe step` continua a ver A como pendente. Ele sai na E1-c.

## 8. Fora

A retirada de `operation close`, de grants e de despacho (E1-c), a gramática antiga (E1-d), qualquer comando ou capacidade de superar, gravar a relação, regra nova no CLIPS, e superação entre finalidades ou unidades diferentes.

## 9. O que o protótipo não faz

Ele não enumera os códigos, não valida a D-SE-6 nem as datas, não lê `completedAt`, não trata contrato em software, não leva os campos a `workflow.context@1`, acrescenta um campo vazio a `next`, calcula a relação mais de uma vez por leitura no exemplo e solta o `operation_pending` mesmo com checagem que ainda segura.
