# E1-a: o consumidor declarado

**Estado:** proposta. Só começa depois do merge da [SEP-0006](../../architecture/sep/sep-0006-delimitacao-de-responsabilidade.md). **Base:** `main` depois dela. **Anexo:** o [protótipo](prototipo-consumidor.patch), descartável, sobre `4e05609`. [Prompt](prompt-consumidor.md).

## 1. O problema

Em `main`, `sawe NOME@VERSÃO` só reconhece um agente do OpenCode cuja sessão está rodando exatamente aquele comando. Um terminal, um script, um painel ou outro agente não consultam nem registram. O `sawe-role` existe como segunda entrada, com outra gramática. E o exemplo documental, que prova que o núcleo não depende de domínio, não sabe registrar um trabalho que outro programa fez.

## 2. Decisões propostas

| ID | Decisão |
| --- | --- |
| D-CG-1 | O perfil declara `operations.consumers.<nome>.capabilities`: uma lista de IDs com versão, como `"workflow.context@1"`. Os nomes antigos de ação deixam de valer. Um `roles.<nome>.actions` é erro de perfil, que diz onde a lista passou a ficar. `roles` continua só com papéis metodológicos |
| D-CG-2 | Quem pede diz `--consumer NOME`, antes do nome da capacidade. Não há padrão, variável de ambiente nem adivinhação. Sem ele, só as capacidades neutras e a ajuda |
| D-CG-3 | `host.whoami@1` responde `recognized`, `why`, `consumer`, `profile` e `assurance`, que é `declared` ou `unknown`. `role` e `corroborated` saem, com o port `who` e a leitura da sessão |
| D-CG-4 | Cada evento que um pedido por nome grava leva `by: {"consumer": …, "assurance": "declared"}` no detalhe. O formato do journal não muda |
| D-CG-5 | A política do domínio recebe `consumer` no lugar de `role` e `agent`. Ela continua podendo negar o que o perfil abriu, e nunca abre o que ele não listou |
| D-CG-6 | `why` volta à resposta quando é um código que o domínio enumera. Texto livre de uma falha continua fora, e a resposta diz que há uma razão retida |
| D-CG-7 | O exemplo documental ganha `register`: o recibo da execução prova que ela existiu; sem recibo, nada é registrado |
| D-CG-8 | `sawe-role`, `role.py`, `role_cli.py`, `caller.py`, `coordinator-sawe.json` e a receita [papel-por-nome](../../architecture/papel-por-nome.md) saem nesta PR. Os comandos antigos da `sawe` ficam até a E1-d |

Os contratos por nome são experimentais, e a mudança de `host.whoami@1` segue as [regras deles](../sep-0005/contratos-c3a-1.md): os cartões mudam no mesmo commit.

## 3. Requisitos

| ID | Requisito |
| --- | --- |
| CG-01 | Um consumidor vê, na reflexão, só o que o perfil lista. O resto responde `UNKNOWN_CAPABILITY`, como algo que não existe |
| CG-02 | Perfil com lista vazia, repetida, com ID desconhecido, sem versão ou sensível, ou com chave a mais: nenhum consumidor dele é reconhecido, e `host.whoami@1` diz por quê |
| CG-03 | Um registro pede a capacidade, `--mode execute`, a máquina, a política e a revisão julgada. Faltando qualquer um, zero escrita |
| CG-04 | Pedido recusado não cria pasta de estado nem journal. Hoje, registrar uma execução que não existe deixa um journal vazio |
| CG-05 | Repetir um registro responde o mesmo, com `created: false`. Pedir a mesma execução com outra finalidade é recusado e diz que nada foi gravado. Hoje isso sai como `uncertain` |
| CG-06 | Dois pedidos ao mesmo tempo sobre a mesma operação não duplicam evento nem estado |
| CG-07 | Fim do executor sem o efeito não conclui; efeito de outra execução ou de outra revisão não prova |
| CG-08 | O consumidor de um perfil não vê nem altera operação de outro perfil, como na 1.3.0 |
| CG-09 | O caminho inteiro roda no exemplo documental, em um processo que não consegue importar `sawe_orca` nem `sawe_dev`, chamado por um cliente que só usa `subprocess` e JSON |
| CG-10 | No domínio de software, `register`, `associate`, `track` e `reconcile` funcionam sem `OPENCODE_SESSION_ID`, com Orca e GitHub simulados. Com a variável, a resposta é a mesma |
| CG-11 | `sawe-role` não está na wheel, e nada em `src/` lê a sessão para saber quem pede. A leitura das transcrições, que serve à observação dos workers, fica |
| CG-12 | A skill e o README ensinam `--consumer`, dizem que o nome não prova identidade e trazem um perfil de exemplo com `coordinator` e `panel`, este só de consulta |
| CG-13 | Uma tentativa anterior sem prova, ou de fim desconhecido, não impede registrar nem acompanhar outra do mesmo trabalho |

## 4. Oráculo

`listada`: a capacidade está na lista do consumidor. Cada linha é um teste escrito à mão, com o journal comparado antes e depois.

| Consumidor | Listada | Classe | `execute` | Máquina e revisão | Resposta | Escreve |
| --- | --- | --- | --- | --- | --- | --- |
| ausente | — | qualquer | qualquer | — | `UNKNOWN_CAPABILITY` | não |
| desconhecido | — | qualquer | qualquer | — | `UNKNOWN_CAPABILITY` | não |
| declarado | não | qualquer | qualquer | — | `UNKNOWN_CAPABILITY` | não |
| declarado | sim | consulta | qualquer | — | `ok` | não |
| declarado | sim | registro | não | — | `EXECUTE_REQUIRED` | não |
| declarado | sim | registro | sim | estado não admite | `NOT_ADMITTED` | não |
| declarado | sim | registro | sim | fato desconhecido | `STATE_UNKNOWN` | não |
| declarado | sim | registro | sim | mudou duas vezes | `CHANGED_MEANWHILE` | não |
| declarado | sim | registro | sim | admite, revisão atual | `ok` | uma vez, com `by` |
| declarado | sim | registro | sim | política nega ou falha | negado | não |
| `maintainer`, sem estar no perfil | — | qualquer | sim | — | `UNKNOWN_CAPABILITY` | não |
| declarado | pede `workflow.dispatch@1` | — | sim | — | `UNKNOWN_CAPABILITY` | não |

## 5. Mutações focais

Cada uma tem de derrubar um teste: aceitar consumidor desconhecido; ignorar a lista; aceitar capacidade sensível no perfil; não exigir `execute`; gravar sem comparar a revisão; responder `created: true` na repetição; concluir pelo fim do executor; aceitar execução sem recibo; tirar `by` do evento; deixar passar o texto de uma falha em `why`; ler o journal de outro perfil.

## 6. Fora

Despacho, publicação, grants, a gramática antiga, `check` e `propose`, a superação por evidência, diagnóstico sem perfil, MCP, qualquer forma de provar identidade.

## 7. O que o protótipo não faz

Ele acrescenta o consumidor **ao lado** do papel, usa os nomes antigos de ação, não grava `by`, não devolve as razões e não resolve a CG-04 nem a CG-05. O `register` do exemplo não confere o tipo de `of`. Traz também a superação por evidência no exemplo documental, que é da E1-b. Seis testes de `test_capabilities.py` falham com ele: supõem que o exemplo não tem `register`.
