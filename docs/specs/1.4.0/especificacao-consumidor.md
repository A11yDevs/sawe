# E1-a: o consumidor declarado

**Estado:** autorizada pelo mantenedor em 30/12/2026, depois do merge da [#188](https://github.com/A11yDevs/sawe/pull/188), que ratificou a [SEP-0006](../../architecture/sep/sep-0006-delimitacao-de-responsabilidade.md). **Base:** `main` depois dela. **Anexo:** o [protótipo](prototipo-consumidor.patch), descartável, sobre `4e05609`. [Prompt](prompt-consumidor.md).

## 1. O problema

Em `main`, `sawe NOME@VERSÃO` só reconhece um agente do OpenCode cuja sessão está rodando exatamente aquele comando. Um terminal, um script, um painel ou outro agente não consultam nem registram. O `sawe-role` existe como segunda entrada, com outra gramática. E o exemplo documental, que prova que o núcleo não depende de domínio, não sabe registrar um trabalho que outro programa fez.

## 2. Decisões propostas

| ID | Decisão |
| --- | --- |
| D-CG-1 | O perfil declara `operations.consumers.<nome>.capabilities`: uma lista de IDs com versão, como `"workflow.context@1"`. Os nomes antigos de ação deixam de valer. Um `roles.<nome>.actions` é erro de perfil, que diz onde a lista passou a ficar. `roles` continua só com papéis metodológicos |
| D-CG-2 | Quem pede diz `--consumer NOME`, antes do nome da capacidade. Não há padrão, variável de ambiente nem adivinhação. Sem ele, só as capacidades neutras e a ajuda |
| D-CG-3 | `host.whoami@1` responde `recognized`, `why`, `consumer`, `profile` e `assurance`, que é `declared` ou `unknown`. `role` e `corroborated` saem, com o port `who` e a leitura da sessão |
| D-CG-4 | O pedido por nome que grava eventos de uma operação grava também, **na mesma transação**, um evento `requested`, com `{"by": {"consumer": …, "assurance": "declared"}, "capability": …, "of": [tipos dos eventos que ele causou, em ordem]}`. Os outros eventos ficam como são: o detalhe deles pode ser objeto, texto ou nulo, e nenhum muda de sentido. O formato do journal não muda (§3.1) |
| D-CG-5 | A política do domínio recebe `consumer` no lugar de `role` e `agent`. Ela continua podendo negar o que o perfil abriu, e nunca abre o que ele não listou |
| D-CG-6 | `why` volta à resposta quando é um código que o domínio enumera. Texto livre de uma falha continua fora, e a resposta diz que há uma razão retida |
| D-CG-7 | O exemplo documental ganha `register`: o recibo da execução prova que ela existiu; sem recibo, nada é registrado |
| D-CG-8 | `sawe-role`, `role.py`, `role_cli.py`, `caller.py`, `coordinator-sawe.json` e a receita [papel-por-nome](https://github.com/A11yDevs/sawe/blob/v1.3.0/docs/architecture/papel-por-nome.md) saem nesta PR. Os comandos antigos da `sawe` ficam até a E1-d |

Os contratos por nome são experimentais, e a mudança de `host.whoami@1` segue as [regras deles](../sep-0005/contratos-c3a-1.md): os cartões mudam no mesmo commit.

## 3. Requisitos

| ID | Requisito |
| --- | --- |
| CG-01 | Um consumidor vê, na reflexão, só o que o perfil lista. O resto responde `UNKNOWN_CAPABILITY`, como algo que não existe |
| CG-02 | Perfil com lista vazia, repetida, com ID desconhecido, sem versão ou sensível, ou com chave a mais: nenhum consumidor dele é reconhecido, e `host.whoami@1` diz por quê |
| CG-03 | Um registro pede a capacidade na lista, `--mode execute` e a política. O de uma **operação que existe** (`track`, `associate`, `reconcile`) pede também a máquina e a revisão julgada. O **primeiro registro** (`register`) não tem revisão a comparar, e não se inventa uma: valem as precondições dele e a transação idempotente. Cada etapa que grava cumpre todas as condições dela, também a que só prepara (§3.2) |
| CG-04 | Pedido recusado **antes de uma preparação válida** não muda nenhum registro, e não cria pasta de estado nem journal. Hoje há dois desvios: no exemplo documental do protótipo, registrar uma execução que não existe deixa um journal vazio; no domínio de software, `register` de uma PR grava a unidade de trabalho antes de conferir os achados pedidos |
| CG-05 | Repetir um registro igual responde o mesmo, com `created: false`, e não grava evento. Pedir a mesma execução com outra finalidade, alvo ou achados é recusado com o código `RECORDED_OTHERWISE`, e nada muda. Hoje isso sai como `uncertain`. Um resultado `uncertain` nunca é repetido pela `sawe` |
| CG-06 | Dois pedidos ao mesmo tempo sobre a mesma operação não duplicam evento nem estado |
| CG-07 | Fim do executor sem o efeito não conclui; efeito de outra execução ou de outra revisão não prova |
| CG-08 | O consumidor de um perfil não vê nem altera operação de outro perfil, como na 1.3.0 |
| CG-09 | O caminho inteiro roda no exemplo documental, em um processo que não consegue importar `sawe_orca` nem `sawe_dev`, chamado por um cliente que só usa `subprocess` e JSON |
| CG-10 | No domínio de software, `register`, `associate`, `track` e `reconcile` funcionam sem `OPENCODE_SESSION_ID`, com Orca e GitHub simulados. Com a variável, a resposta é a mesma |
| CG-11 | `sawe-role` não está na wheel, e nada em `src/` lê a sessão para saber quem pede. A leitura das transcrições, que serve à observação dos workers, fica |
| CG-12 | A skill e o README ensinam `--consumer`, dizem que o nome não prova identidade e trazem um perfil de exemplo com `coordinator` e `panel`, este só de consulta |
| CG-13 | Uma tentativa anterior sem prova, ou de fim desconhecido, não impede registrar nem acompanhar outra do mesmo trabalho |

### 3.1 A atribuição e o histórico

- `by` diz qual consumidor **foi declarado no pedido**. Não diz quem executou o trabalho, não é papel metodológico e não prova identidade nem autoridade. Quem executou continua vindo da evidência.
- O evento é gravado por quem já grava os outros, dentro da transação deles. Ou todos ficam, ou nenhum.
- Um evento antigo, ou interno, sem `requested`, não tem consumidor conhecido. `workflow.operation@1` diz `by: null`, e nunca supõe um.
- Nenhum evento antigo é reescrito, e nenhum leitor de hoje muda: eles filtram pelo tipo do evento, e o novo tem tipo próprio.
- Só uma operação tem eventos. O que `workflow.next@1` grava é a unidade de trabalho, sem evento, e por isso sem atribuição. Isso é dito no cartão dele, e não se cria tabela para resolver.

### 3.2 Recusa, preparação e conclusão

Vale o mecanismo que já existe na mediação (`Prepared`), sem outro.

| Momento | O que fica | O que a resposta diz |
| --- | --- | --- |
| Recusa antes de qualquer preparação | Nada. Ler um journal que existe não conta como mudança | O código da recusa |
| Preparação válida, como recuperar o recibo de uma tentativa ou associar a PR que a operação criou | Só ela, em transação própria, sobre a revisão julgada | Nada ainda: observa e julga tudo de novo |
| A etapa seguinte é recusada | A preparação | O código da recusa, com `details.prepared: true` e a operação a observar. Nunca "nada foi gravado", nem que concluiu |
| A etapa seguinte falha sem se saber o que ficou | Desconhecido | `uncertain`, `AFTER_RECORD`, como hoje |

Em `register`, tudo o que pode recusar é conferido antes de gravar, sobre uma leitura: a execução existe, a finalidade existe, os achados existem, e a execução não está registrada de outro modo. A unidade de trabalho é a preparação dele, e a adoção vem depois.

## 4. Oráculo

`listada`: a capacidade está na lista do consumidor. Cada linha é um teste escrito à mão, com os registros do journal comparados antes e depois.

| Consumidor | Listada | Classe | `execute` | Situação | Resposta | Grava |
| --- | --- | --- | --- | --- | --- | --- |
| ausente ou desconhecido | — | qualquer | qualquer | — | `UNKNOWN_CAPABILITY` | não |
| declarado | não | qualquer | qualquer | — | `UNKNOWN_CAPABILITY` | não |
| `maintainer`, sem estar no perfil | — | qualquer | sim | — | `UNKNOWN_CAPABILITY` | não |
| declarado | pede `workflow.dispatch@1` | — | sim | — | `UNKNOWN_CAPABILITY` | não |
| declarado | sim | consulta | qualquer | — | `ok` | não |
| declarado | sim | registro | não | — | `EXECUTE_REQUIRED` | não |
| declarado | sim | registro | sim | política nega ou falha | negado | não |
| declarado | sim | registro | sim | operação de outro perfil | `UNKNOWN_OPERATION` | não |
| declarado | sim | de operação que existe | sim | estado não admite | `NOT_ADMITTED` | não |
| declarado | sim | de operação que existe | sim | fato desconhecido | `STATE_UNKNOWN` | não |
| declarado | sim | de operação que existe | sim | mudou duas vezes | `CHANGED_MEANWHILE` | não |
| declarado | sim | de operação que existe | sim | preparou, e a etapa final é recusada | o código da recusa, com `prepared` | só a preparação |
| declarado | sim | de operação que existe | sim | admite, revisão atual | `ok` | uma vez, com `requested` |
| declarado | sim | `register` | sim | execução, finalidade ou achado inexistente | `REQUEST_FAILED` | não, nem o journal |
| declarado | sim | `register` | sim | nova | `ok`, `created: true` | uma vez, com `requested` |
| declarado | sim | `register` | sim | igual à já registrada, também por outro consumidor | `ok`, `created: false` | não; a atribuição original fica |
| declarado | sim | `register` | sim | já registrada de outro modo | `RECORDED_OTHERWISE` | não |

| ID | Onde se testa |
| --- | --- |
| AJ-11 | Cada linha com "não", com e sem journal existente, nos dois domínios |
| AJ-12 | A linha da preparação: uma tentativa sem recibo cuja observação seguinte não admite concluir |
| AJ-13 | Preparação e conclusão com revisão velha, operação de outro perfil e política que nega: nada inválido é gravado, e a mediação reavalia uma vez, como hoje |
| AJ-14 | Dois processos, com consumidores diferentes, registram a mesma execução: uma adoção, e a atribuição de quem a gravou. Repetir não acrescenta evento |
| AJ-15 | Um journal da 1.3.0 com detalhes em objeto, texto e nulo: leitura igual byte a byte, `by: null`. Ao lado, um evento novo com `by` |
| AJ-16 | Uma falha provocada em teste entre o evento e a atribuição: nenhum dos dois fica |

## 5. Mutações focais

Cada uma tem de derrubar um teste: aceitar consumidor desconhecido; ignorar a lista; aceitar capacidade sensível no perfil; não exigir `execute`; gravar sem comparar a revisão; responder `created: true` na repetição; concluir pelo fim do executor; aceitar execução sem recibo; concluir depois de uma preparação sem julgar de novo; gravar a unidade antes de conferir o pedido; não gravar `requested`, ou gravá-lo em outra transação; dar consumidor a evento antigo; reatribuir na repetição; deixar passar o texto de uma falha em `why`; ler o journal de outro perfil.

## 6. Fora

Despacho, publicação, grants, a gramática antiga, `check` e `propose`, a superação por evidência, diagnóstico sem perfil, MCP, qualquer forma de provar identidade.

## 7. O que o protótipo não faz

Ele acrescenta o consumidor **ao lado** do papel, usa os nomes antigos de ação, não grava a atribuição, não devolve as razões e não resolve a CG-04 nem a CG-05. O `register` do exemplo não confere o tipo de `of`. Traz também uma superação por evidência no exemplo documental, que é da E1-b e **está errada em dois pontos**: ordena pelo registro (`created_at`) e tira a operação superada também dos cálculos de conformidade ([plano, §4.1](plano.md#41-o-recorte-da-e1-b)). Seis testes de `test_capabilities.py` falham com ele: supõem que o exemplo não tem `register`.
