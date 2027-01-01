# P3-c: o estado das etapas

**Estado:** proposta. As D-ET se ratificam no merge do código. **Base:** `main@ef0b11f`. **Anexos:** [prompt](prompt-etapas.md) e [protótipo](prototipo-etapas.patch), descartável.

## 1. O problema

O painel precisa desenhar o fluxo (UX-05): que etapas já têm relato, o que é admitido agora, o que está barrado e por quê. Hoje ele não consegue (L-5 do [parecer](parecer-p0.md)):

- Com `compact`, que o painel usa, `workflow.context@1` tira as transições da resposta.
- Sem `compact`, elas vêm, mas `unmet` lista nomes de fatos sem dizer se cada um é **o contrário do que se pede** ou **desconhecido**. São coisas diferentes: o primeiro barra, o segundo pede uma leitura ou um relato.
- As etapas já relatadas vêm em duas listas, sem a ordem do fluxo nem as que faltam.
- O exemplo documental não diz nada disso.

`workflow.plan@1` separa o contrário do desconhecido, mas responde outra pergunta, a sequência até um objetivo, e faz 10 chamadas ao GitHub, contra 5 do contexto.

### O que se provou

Sobre a base, com GitHub e Orca simulados, nos dois domínios:

| Pergunta | Resultado |
| --- | --- |
| Dá para dizer as etapas sem outra leitura? | Sim. O contexto já calcula tudo; só não conta |
| O que muda para quem não pede? | Nada: a resposta com `stages`, sem esse campo, é igual à sem ele, nos 11 casos provados |
| Quanto pesa? | De 1,9 a 2,7 mil caracteres em software, 0,9 mil no documental. Sempre presente, faria a resposta reduzida passar do alvo de 5 mil e perder outras coisas. Por isso é a pedido |
| O domínio documental responde sem `sawe_dev` nem `sawe_orca`? | Sim, com uma função do núcleo |
| E quando uma fonte necessária não foi lida? | `stages` é `null`, como o próximo passo |
| Quanto código? | Cerca de 65 linhas a mais, em 8 arquivos |

A suíte inteira, sobre o protótipo, antes do último ajuste (a dúvida da ET-04), que só teve testes focados: 4165 passam, 154 são puladas e 3 falham. As três comparam a superfície publicada com o que o programa oferece, e acusam a entrada nova, como devem.

## 2. Decisões

| ID | Decisão |
| --- | --- |
| D-ET-1 | **Uma entrada opcional em `workflow.context@1`: `stages`,** booleana, falsa por omissão. Não há capacidade nova, e por isso nenhuma política nem lista de consumidor muda |
| D-ET-2 | **A resposta vem em `now.stages`,** com `path` e `actions`, e com ou sem `compact`. Ela não conta para o alvo de tamanho, e pedi-la não tira nem muda nenhum outro campo |
| D-ET-3 | **`path` é o que já foi relatado,** na ordem do fluxo deste trabalho, sem as etapas que a classe dele dispensa. Cada item tem `stage`, `report` e `missing`. Um domínio sem sequência de etapas responde `null`, e não uma lista vazia |
| D-ET-4 | **`report` diz de que revisão é o relato:** `current`, da atual; `earlier`, só de uma anterior; `none`, não há; `unknown`, não se sabe. Não há "concluída": um relato não prova que o trabalho está certo. É `unknown` se há um relato que não se pôde ligar a uma revisão ou verificar, ou se nem todas as publicações foram lidas |
| D-ET-5 | **`missing` diz se o fluxo ainda espera a etapa:** `true`, `false`, ou `null` quando não se aplica ou não se sabe: o trabalho acabou, ou a classe dele não está resolvida. Não se deduz de `report`: a entrega de um HEAD anterior tem relato, `earlier`, e ainda falta |
| D-ET-6 | **`actions` é cada transição declarada, na ordem declarada:** `action`, `stage`, `capability` ou `null`, `human_only`, `admitted`, `unmet` e `because` |
| D-ET-7 | **`admitted` tem três valores.** `true`: todas as condições estão provadas. `false`: ao menos uma tem o valor contrário, ou há uma razão em `because`. `null`: nada é contrário, e falta saber. Um desconhecido nunca vira `false` |
| D-ET-8 | **`unmet` traz cada condição não atendida:** `fact`, `expected` e `found`, com `null` se desconhecido. **`because`** traz as razões que não são fatos, como uma operação em andamento ou uma conformidade não aceita, pelo código. Como em `next`, uma operação em andamento só aparece ali se os fatos da ação estão atendidos |
| D-ET-9 | **Admitida não é recomendada, nem autorizada.** Mais de uma pode ser admitida, e o próximo passo continua em `now.next`. O painel mostra os dois e não escolhe. Uma etapa que falta pode vir antes de qualquer ação |
| D-ET-10 | **Nada de futuro aparece aqui.** O que poderia ser admitido depois vem só de `workflow.plan@1`, marcado como previsão. `stages` e o plano são leituras de momentos diferentes, e o painel mostra a hora e a revisão de cada um |
| D-ET-11 | **Sem base, não há resposta pela metade.** Se o próximo passo foi retido, ou nenhuma PR foi lida, `stages` é `null`, e o motivo está onde já está: `now.unread`, `now.partly_read` ou `now.why`. Com o trabalho acabado, `actions` é uma lista vazia, e `path` continua, como histórico |
| D-ET-12 | **Quem calcula é o núcleo, com a mesma avaliação de `next`.** O domínio entrega os fatos e as transições que já usou. Não há segunda regra, nem segunda leitura, nem chamada a mais ao GitHub ou ao Orca |
| D-ET-13 | **Um domínio que não diz etapas continua válido.** O campo não vem, e não vem como `null`: "este domínio não diz" é diferente de "não deu para saber agora" |
| D-ET-14 | **Os nomes são códigos do domínio.** O painel os desenha sem conhecer nenhum: mostra a tradução, se tiver uma, e sempre o código. Nenhum nome de etapa decide forma, ordem ou cor |

### Forma

```json
{"path": [{"stage": "implementation", "report": "earlier", "missing": false},
          {"stage": "architectural_review", "report": "none", "missing": true}],
 "actions": [{"action": "request_reassessment", "stage": "architectural_review", "capability": null,
              "human_only": false, "admitted": true, "unmet": [], "because": []},
             {"action": "request_merge_decision", "stage": "maintainer_review", "capability": null,
              "human_only": true, "admitted": false, "because": [],
              "unmet": [{"fact": "reassessment_required", "expected": false, "found": true},
                        {"fact": "merge_recommended", "expected": true, "found": null}]}]}
```

### Com uma `sawe` mais antiga

A 1.4.0 recusa uma entrada que não conhece, antes de ler o trabalho. O painel só pede `stages` se `host.diagnose@1` trouxe `version` (P1-b) e ela é a 1.5.0 ou mais nova. Senão, pede o contexto como hoje e diz que esta versão não informa as etapas.

## 3. Requisitos

| ID | Requisito |
| --- | --- |
| ET-01 | Em cada caso de teste do contexto, com e sem `compact`, a resposta com `stages`, tirado esse campo, é igual à sem ele. Sem pedir, nada com esse nome aparece, nem em `detail` |
| ET-02 | Nenhum golden de quem não pede muda. O arquivo da superfície e a página ganham a entrada e o campo, opcional e com a versão em que começa |
| ET-03 | Para cada transição, `admitted: true` é exatamente `eligible: true` da avaliação de `next`, com a mesma leitura |
| ET-04 | Um fato desconhecido sozinho dá `null`; um contrário dá `false`, também junto de desconhecidos; uma razão em `because` dá `false`. Uma sobreposição que não se sabe se existe (`OVERLAP_UNKNOWN`) **não** é contrária: dá `null`, se nada mais barra |
| ET-05 | O relato de um HEAD anterior nunca aparece como `current`. Com o HEAD desconhecido, nenhum aparece como `none` |
| ET-06 | Com uma parte das publicações não lida, em uma PR já mesclada, `none` vira `unknown` |
| ET-07 | GitHub, validador ou journal não lidos, um de cada vez: `stages` é `null`, e o resto da resposta é o de hoje. Checagens não lidas que não mudam o próximo passo deixam `stages`, com o fato delas em `found: null` |
| ET-08 | O exemplo documental responde, e o teste prova que nem `sawe_dev` nem `sawe_orca` foram importados (SY-08) |
| ET-09 | O número de chamadas ao GitHub e ao Orca é o mesmo com e sem `stages`, e o journal não muda |
| ET-10 | Um runtime de terceiro que não diz etapas, e um que responde fora do tipo, dão a mesma resposta que dão hoje, com e sem a entrada |
| ET-11 | Nenhum texto de terceiro entra em `stages`: só nomes que o perfil ou o domínio declaram, códigos e booleanos |

Na ET-04, o domínio diz ao núcleo quais razões são só dúvida. O núcleo não conhece os códigos dele.

## 4. Duas lacunas vizinhas

**A operação omitida por tamanho.** O painel mostra só "Mais 1 terminada". A resposta já traz o ID em `reduced.operations`, e `workflow.operation@1` diz o que ela é, lendo só o journal. Basta o painel perguntar quando a pessoa abrir o item. **Nada muda no contrato**, e isso fica com a P4.

**O motivo de uma tentativa que falhou.** Não entra aqui. O Orca informa um motivo quando a tarefa não chega ao agente (`last_failure` e `lastError`, lidos na [1.2.0](../1.2.0/especificacao.md)). **Não se sabe** se informa quando o provedor do modelo falha com o agente já rodando, como no HTTP 410 do caso real. O texto também não pode ser gravado (D-120-12), e portanto só poderia vir de uma consulta ao Orca na hora. Falta ver o que ele responde de uma tentativa assim, no Mac e com a autorização do mantenedor. Até lá, o painel diz "motivo não informado", e isso não impede a P4.

## 5. Fora

Mudar `next`, `propose` ou o catálogo; mudar `workflow.plan@1`; desenhar (P4); o motivo da falha; dar nomes traduzidos no contrato; etapas de mais de um trabalho; qualquer mudança no CTK.
