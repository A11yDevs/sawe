# P3-c: o estado das etapas

**Estado:** em `main`. As D-ET-1 a D-ET-15 foram ratificadas em 01/01/2027, no merge da [#211](https://github.com/A11yDevs/sawe/pull/211). **Base:** `main@ef0b11f`. **Anexos:** [prompt](prompt-etapas.md) e [protótipo](prototipo-etapas.patch), descartável.

**Mudou com a revisão da [#210](https://github.com/A11yDevs/sawe/pull/210):** como se descobre o suporte (R210-01), os casos de ausente, nulo e vazio (R210-02), a origem de cada impedimento (R210-03), a ordem entre relatos (R210-04) e `missing` na reconciliação (R210-05). O protótipo foi refeito com os cinco. O Developer já tinha achado parte deles ao começar o código, e também o que por nome não sai (§1 e D-ET-11).

## 1. O problema

O painel precisa desenhar o fluxo (UX-05): que etapas já têm relato, o que é admitido agora, o que está barrado e por quê. Hoje ele não consegue (L-5 do [parecer](parecer-p0.md)):

- As transições estão em `now.detail`, que não sai em nenhuma consulta por nome, com ou sem `compact`.
- Mesmo ali, `unmet` lista nomes de fatos sem dizer se cada um é **o contrário do que se pede** ou **desconhecido**. São coisas diferentes: o primeiro barra, o segundo pede uma leitura ou um relato.
- As etapas já relatadas vêm em duas listas, sem a ordem do fluxo nem as que faltam.
- O exemplo documental não diz nada disso.

`workflow.plan@1` separa o contrário do desconhecido, mas responde outra pergunta, a sequência até um objetivo, e faz 10 chamadas ao GitHub, contra 5 do contexto.

### O que se provou

Sobre a base, com GitHub e Orca simulados, nos dois domínios:

| Pergunta | Resultado |
| --- | --- |
| Dá para dizer as etapas sem outra leitura? | Sim. O contexto já calcula tudo; só não conta |
| O que muda para quem não pede? | Nada nos casos provados, tirada a hora das leituras |
| Quanto pesa? | De 2,0 a 2,7 mil caracteres em software, 0,9 mil no documental. Sempre presente, faria a resposta reduzida passar do alvo de 5 mil e perder outras coisas. Por isso é a pedido |
| O domínio documental responde sem `sawe_dev` nem `sawe_orca`? | Sim, com uma função do núcleo |
| O painel descobre se há suporte? | Sim: `reflect.describe@1` mostra `stages` na entrada, lido do programa e não da versão. Não pede lugar na lista do consumidor |
| O que a `sawe` responde a uma entrada que não conhece? | `INVALID_INPUT`, com `property` igual ao nome dela, antes de ler o trabalho |

A suíte inteira, sobre o protótipo refeito: 3 falhas, que comparam a superfície publicada com o que o programa oferece e acusam a entrada nova, como devem. O protótipo não tem testes próprios.

## 2. Decisões

| ID | Decisão |
| --- | --- |
| D-ET-1 | **Uma entrada opcional em `workflow.context@1`: `stages`,** booleana, falsa por omissão. Não há capacidade nova, e por isso nenhuma política nem lista de consumidor muda |
| D-ET-2 | **A resposta vem em `now.stages`,** com `path` e `actions`, com ou sem `compact`. Ela não conta para o alvo de tamanho, e pedi-la não tira nem muda nenhum outro campo, salvo a lacuna da D-ET-13 |
| D-ET-3 | **`path` são os relatos de que este trabalho precisa,** na ordem do fluxo, com os que já existem e os que faltam. Não é histórico de etapas concluídas nem o grafo do fluxo. Ficam fora as etapas que a classe do trabalho dispensa e as que uma pessoa decide, sem relato. Por isso uma ação pode citar uma etapa que não está em `path`. Um domínio ou perfil que não declara ordem responde `null`; se declara e nenhum relato é preciso, a lista é vazia |
| D-ET-4 | **`report` diz de que revisão é o relato,** e vale o primeiro que servir: `current`, há um verificado do HEAD e da base atuais; `unknown`, há um que não se pôde verificar ou ligar a uma revisão, ou nem todas as publicações foram lidas; `other`, só há de outra revisão, com HEAD ou base diferente, **sem dizer qual veio antes**; `none`, tudo foi lido e não há. Não há "concluída": um relato não prova que o trabalho está certo |
| D-ET-5 | **`missing` diz se o fluxo ainda espera a etapa:** `true`, `false` ou `null`. É `null` só se o trabalho acabou ou se a classe dele não diz se **aquela** etapa é precisa; as outras continuam ditas. Reconciliar, esperar ou reter uma ação não o apaga. Não se deduz de `report`: a entrega de outro HEAD tem relato e ainda falta, e um relato do HEAD atual que não prova a entrega é `current` com `missing: true` |
| D-ET-6 | **`actions` é cada transição declarada, na ordem declarada:** `action`, `stage`, `capability` ou `null`, `human_only`, `admitted`, `unmet` e `because` |
| D-ET-7 | **`admitted`, nesta ordem:** `true` se a transição é elegível em `next`; `false` se há uma condição com o valor contrário ou uma razão certa; `null` se o que impede é só desconhecido ou uma razão incerta. Um desconhecido nunca vira `false` |
| D-ET-8 | **Cada impedimento traz a sua origem.** `unmet` são fatos: `fact`, `expected` e `found`, com `null` se desconhecido. `because` são razões que não são fatos, como uma operação em andamento: `reason`, o código, e `certain`. É o domínio que diz quais razões são só dúvida; o núcleo não conhece os códigos dele. Um fato e uma razão podem ter o mesmo nome e não se confundem. Valem as regras de `next`: a razão contra uma ação só é considerada se nada mais a impede, e nenhuma é inventada aqui |
| D-ET-9 | **Admitida não é recomendada, nem autorizada.** Mais de uma pode ser admitida, e o próximo passo continua em `now.next`. O painel mostra os dois e não escolhe. Uma etapa que falta pode vir antes de qualquer ação |
| D-ET-10 | **Nada de futuro aparece aqui.** O que poderia ser admitido depois vem só de `workflow.plan@1`, marcado como previsão. `stages` e o plano são leituras de momentos diferentes, e o painel mostra a hora e a revisão de cada um |
| D-ET-11 | **Sem base, não há resposta pela metade:** `stages` inteiro é `null` se o próximo passo foi retido, se nenhuma PR é conhecida ou foi lida, ou se o HEAD ou a base são desconhecidos e o trabalho não acabou. `actions` nunca é `null`. O motivo se lê em `sources`, `gaps` ou `snapshot.known`, porque `now.unread` não sai por nome. Com o trabalho acabado, `actions` é vazia em todo domínio, pelo núcleo, e `path` continua |
| D-ET-12 | **Uma avaliação só.** O núcleo passa a ter uma função que avalia e guarda a origem de cada impedimento. O formato de hoje, de `evaluate`, e `actions` são duas projeções dela. Não há segunda regra, nem segunda leitura, nem chamada a mais ao GitHub ou ao Orca |
| D-ET-13 | **O domínio entrega as etapas em um tipo próprio do núcleo,** e não em um dicionário com um nome combinado. O que um domínio de terceiro já dizia em `now.detail` não é tomado por isso. Sem o tipo, o campo não vem, mesmo a quem pede. Se o conteúdo não tem a forma da D-ET-3 à D-ET-8, `stages` é `null`, `gaps` ganha `stages` com a razão `invalid`, e o resto da resposta vale. O nome `now.stages` fica reservado ao núcleo, e as notas da 1.5.0 o dizem |
| D-ET-14 | **Os nomes são códigos do domínio.** O painel os desenha sem conhecer nenhum: mostra a tradução, se tiver uma, e sempre o código. Nenhum nome de etapa decide forma, ordem, cor ou necessidade |
| D-ET-15 | **O painel descobre o suporte pelo contrato, e não pela versão:** pergunta `reflect.describe@1` de `workflow.context@1` e vê se `stages` está na entrada. O que fazer em cada caso está no §2.2. Nada muda no SAWE para isso; a consulta entra na lista fixa do painel na P4 |

### 2.1 Os casos

| Situação | `now.stages` |
| --- | --- |
| Ninguém pediu, ou `stages: false` | Ausente, e a resposta é a de hoje |
| Pediu, e o domínio não diz etapas | Ausente |
| Pediu, e falta a base da D-ET-11 | `null` |
| Pediu, e o domínio respondeu fora da forma | `null`, com a lacuna `invalid` |
| Trabalho em curso, domínio ou perfil sem ordem de relatos | `{"path": null, "actions": [...]}` |
| Trabalho em curso, com ordem | `{"path": [...], "actions": [...]}` |
| Trabalho acabado | `path` como for, com `missing: null`; `"actions": []` |

O tipo da resposta declara `now.stages` opcional e aceitando `null`, `path` aceitando `null`, e `actions` sempre lista.

```json
{"path": [{"stage": "implementation", "report": "other", "missing": false},
          {"stage": "architectural_review", "report": "none", "missing": true}],
 "actions": [{"action": "request_reassessment", "stage": "architectural_review", "capability": null,
              "human_only": false, "admitted": null, "unmet": [],
              "because": [{"reason": "operation_overlap_unknown", "certain": false}]},
             {"action": "request_merge_decision", "stage": "maintainer_review", "capability": null,
              "human_only": true, "admitted": false, "because": [],
              "unmet": [{"fact": "reassessment_required", "expected": false, "found": true},
                        {"fact": "merge_recommended", "expected": true, "found": null}]}]}
```

### 2.2 O que o painel faz

| `reflect.describe@1` de `workflow.context@1` | O painel |
| --- | --- |
| Mostra `stages` na entrada, seja qual for a versão: `main` ainda em 1.4.0, candidata ou release | Pede com `stages: true` |
| Não mostra, como na 1.4.0 publicada | Pede como hoje e diz que esta `sawe` não informa as etapas |
| Falhou, ou não se entende | Pede como hoje e diz que não deu para saber se ela informa. Não supõe suporte |

A resposta vale enquanto o programa e as preferências forem os mesmos e o painel não for reaberto. Se, mesmo assim, o contexto responder `INVALID_INPUT` com `property: "stages"`, o programa foi trocado no meio: o painel pergunta de novo uma vez, sem `stages`, e descarta o que sabia. **Nenhum outro erro** leva a isso: uma falha de leitura, de perfil ou de permissão aparece como o que é.

## 3. Requisitos

| ID | Requisito |
| --- | --- |
| ET-01 | Em cada caso de teste do contexto, com e sem `compact`, a resposta com `stages`, tirado esse campo, é igual à sem ele. Sem pedir, ou com `stages: false`, o campo não aparece |
| ET-02 | Nenhum golden de quem não pede muda. O arquivo da superfície, a página e o que `reflect.describe@1` mostra ganham a entrada e o campo, com o que é opcional e o que aceita `null` em cada nível |
| ET-03 | Para cada transição, `admitted: true` é exatamente `eligible: true` de `next`, com a mesma leitura, e `evaluate` responde o mesmo que antes |
| ET-04 | Matriz: fato certo, contrário e desconhecido; retenção; razão certa, incerta e as duas; condição humana e dispensada; guarda do núcleo e a mesma guarda declarada pela transição; e um fato com o mesmo nome de uma razão |
| ET-05 | `report`: atual e de outra revisão juntos é `current`; de outra revisão com um não verificável da mesma etapa é `unknown`; outra base com o mesmo HEAD é `other`; relato atual que não prova a entrega é `current` com `missing: true` |
| ET-06 | PR acabada com parte das publicações não lida: `current` fica, `other` e `none` viram `unknown`. Com tudo lido, ficam |
| ET-07 | GitHub, validador ou journal não lidos, um de cada vez, e HEAD ou base desconhecidos: `stages` é `null`, e o resto é o de hoje. Checagens não lidas que não mudam o próximo passo deixam `stages`, com o fato delas em `found: null` |
| ET-08 | O exemplo documental responde, em curso e acabado, e o teste prova que nem `sawe_dev` nem `sawe_orca` foram importados (SY-08) |
| ET-09 | O número de chamadas ao GitHub e ao Orca é o mesmo com e sem `stages`, e o journal não muda |
| ET-10 | Runtime de terceiro: sem etapas, com um `now.detail.stages` próprio, e com etapas fora da forma. Nos três, quem não pede recebe a resposta de hoje, e quem pede recebe o que o §2.1 diz |
| ET-11 | Nenhum texto de terceiro entra em `stages`: só nomes que o perfil ou o domínio declaram, códigos e booleanos |
| ET-12 | Reconciliação com a classe conhecida: as etapas relatadas e as que faltam continuam ditas. Com a classe por resolver, só as que dependem dela têm `missing: null` |
| ET-13 | A PR relata o tamanho e o tempo com e sem `stages`, também com 64 transições, e a resposta sai inteira |

## 4. Duas lacunas vizinhas

**A operação omitida por tamanho.** O painel mostra só "Mais 1 terminada". A resposta já traz o ID em `reduced.operations`, e `workflow.operation@1` diz o que ela é, lendo só o journal. Basta o painel perguntar quando a pessoa abrir o item. **Nada muda no contrato**, e isso fica com a P4.

**O motivo de uma tentativa que falhou.** Não entra aqui. O Orca informa um motivo quando a tarefa não chega ao agente (`last_failure` e `lastError`, lidos na [1.2.0](../1.2.0/especificacao.md)). **Não se sabe** se informa quando o provedor do modelo falha com o agente já rodando, como no HTTP 410 do caso real. O texto também não pode ser gravado (D-120-12), e portanto só poderia vir de uma consulta ao Orca na hora. Falta ver o que ele responde de uma tentativa assim, no Mac e com a autorização do mantenedor. Até lá, o painel diz "motivo não informado", e isso não impede a P4.

## 5. Fora

Mudar `next`, `propose` ou o catálogo; mudar `workflow.plan@1`; desenhar (P4); o motivo da falha; dar nomes traduzidos no contrato; etapas de mais de um trabalho; qualquer mudança no CTK.
