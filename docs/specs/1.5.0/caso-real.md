# Relato do caso real da 1.5.0

**Estado:** concluído em 01/01/2027, no horário do mantenedor, com o merge decidido por ele ([roteiro](roteiro-caso-real.md)). É **um** caso: não compara, não mede ganho e não generaliza. Identificadores e conteúdo do journal ficam fora daqui, porque o repositório é público.

## O que rodou

| O quê | Qual |
| --- | --- |
| Data e plataforma | 01/01/2027, um Mac, Orca 1.4.326 |
| SAWE, CTK e painel | O [par qualificado](candidata.md#24-o-par-qualificado): a wheel `2805be1f…`, CTK 0.3.0 e o painel 0.2.0 no commit `42005b1`. Não mudou durante o caso |
| Trabalho | A issue [#391](https://github.com/A11yDevs/acessilia-toolbox/issues/391) da Acessília Toolbox, escolhida pelo mantenedor entre três sugestões, com cinco critérios escritos e sem PR. A própria issue a dizia opcional. O journal era o que estava em uso, com três pendências de outros trabalhos |
| Coordenador | Um agente, com a skill do SAWE e o consumidor `coordinator`. Fez também as consultas pelo `planner`: **não houve agente planejador** |
| Workers | Developer no Pi e Reviewer no OpenCode, com `opencode-go/deepseek-v4.1-flash`, escolhido pelo mantenedor |

## O que aconteceu

1. **Despacho.** Registrado com um comando, na primeira tentativa. A operação apareceu no painel, no lugar dela.
2. **Pausa.** O mantenedor pediu para parar, e o Mac foi reiniciado. Na volta, a sessão do Developer era a mesma, e a operação continuava como despachada, sem incerteza e sem nada a corrigir.
3. **Entrega.** A [PR 407](https://github.com/A11yDevs/acessilia-toolbox/pull/407) abriu. O SAWE a ligou à issue e deu a entrega como provada.
4. **Primeira avaliação de plano.** Veio `stale`, porque uma checagem da CI terminou no meio. O coordenador esperou a CI, avaliou de novo, recebeu `valid` e só então despachou a revisão.
5. **Primeira revisão.** Sem bloqueio, com um achado P3: nenhum teste falharia se a serialização repetida voltasse. O SAWE disse que o impacto arquitetural não era conhecido; o mantenedor decidiu que não havia, e a descrição da PR passou a dizê-lo. Com isso, o SAWE deu a PR como pronta, com o achado aberto.
6. **Correção.** O mantenedor pediu o teste. A proposta de corrigir foi avaliada e veio `inadmissible`: o catálogo só tem correção de achado que bloqueia. **A recusa não mudou a decisão,** que era do mantenedor.
7. **Segunda revisão.** Sem bloqueio, achado resolvido e nenhum novo. A publicação foi recusada duas vezes por uma regra do perfil do Reviewer, porque o pedido do coordenador indicava uma forma proibida. O SAWE marcou a operação como falhada, e o GitHub confirmava: o parecer não estava lá. Publicado na forma permitida, ele foi reconhecido pela evidência. A operação continuou como falhada e não prendeu nada.
8. **O SAWE discordou do merge.** Passou a pedir uma conclusão do arquiteto. É a regra de quando uma correção responde a um achado em uma classe de mudança sem revisão arquitetural, igual na 1.4.0. Corrigir um achado que não bloqueava tirou a PR de pronta.
9. **Merge.** O mantenedor mesclou a PR em `develop`, sabendo da discordância. O SAWE passou a mostrar a PR e a issue como encerradas, sem impedimentos, e a operação falhada não prende nada. O painel não leu sozinho, porque um merge não é sinal de agente: continuou com a leitura de antes, marcada como velha. A tela não foi comparada com a CLI depois do merge. O mantenedor fechou a issue.

## O plano e os dois papéis

| Proposta | Resposta | Mudou a decisão? |
| --- | --- | --- |
| Nenhum passo do catálogo antes da primeira revisão | `stale` | Sim: esperou a CI |
| A mesma, com a CI terminada | `valid` | Não |
| Corrigir o achado P3 | `inadmissible` | Não |
| Nenhum passo do catálogo antes da segunda revisão | `valid` | Não |

`workflow.plan@1` foi pedido sete vezes por cada consumidor, `planner` e `coordinator`. **Não propôs um passo em nenhuma.** O catálogo `dev.review-cycle@2` não tem a primeira revisão, e o que faltava veio sempre de `workflow.next@1` ou do contexto. Três das quatro propostas eram sequências vazias. O contrato foi usado nos dois papéis; que um planejador separado ajude não foi mostrado.

## O painel

| Conferência | Resultado |
| --- | --- |
| P3, ver um agente terminar | Sim, mais de uma vez, sem ninguém clicar |
| P6, ver uma operação real no lugar dela | Sim |
| P18, ver o que mudou | Sim: a parte do agente, e a do mantenedor com o VoiceOver |
| P4 e P5, um agente parado em um bloqueio ou à espera de resposta | **Não demonstradas.** O Reviewer chegou a perguntar algo, mas ninguém olhava o painel nessa hora |

Uma leitura veio incompleta do GitHub: ele avisou, marcou a hora da nova tentativa e a fez sozinho.

**Onde atrapalhou:**

- ao associar, a lista de pendências carregou acima do campo no momento do clique, e outro trabalho foi associado. Desfeito na hora, só no painel;
- não sugeriu a issue, embora o Orca já ligasse o workspace a ela;
- com a PR aberta, dizia não conhecer uma PR para a issue, até o `track`;
- depois de reiniciar o Orca, perdeu a leitura que servia de base para "O que mudou". É o que a especificação diz: ela fica só na memória.

## As respostas

**A tarefa atingiu os critérios?** O Reviewer deu os cinco como atendidos, a CI passou, e ele relata ter visto o teste novo falhar com as duas formas de serializar de novo. O SAWE deixou como desconhecido o perfil do Developer, que o Pi não informa.

**Onde o SAWE ajudou:** fez esperar a CI antes da revisão; apontou o impacto não declarado; não aceitou como feita uma revisão que não tinha sido publicada; e retomou o trabalho depois do reinício sem nada a corrigir.

**Onde atrapalhou:** a exigência do arquiteto por causa de um teste a mais; a correção pedida pelo mantenedor, que o catálogo não admite; e uma operação que fica falhada, embora o parecer tenha saído depois.

**Comandos e intervenções.** Um pedido ao SAWE com o campo errado, e um `track` recusado, na operação já falhada. Quatro operações registradas. Três pedidos de continuação não foram registrados. O mantenedor interveio para escolher a issue e o modelo, pausar e retomar, decidir o impacto, pedir a correção, autorizar a publicação, conferir a P18 e mesclar.

**Tempo,** do despacho à publicação: primeira revisão, 4 min; correção, 2 min 41 s; segunda revisão, 9 min 52 s, com as recusas e as esperas. O desenvolvimento não tem medida limpa, por causa da pausa. Tokens, custo e latência: não disponível.

## Para decidir depois da 1.5.0

1. Se a conclusão do arquiteto deve ser exigida quando a correção responde só a achados que não bloqueiam.
2. Se o catálogo deve ter a primeira revisão e a correção pedida pelo mantenedor.
3. No painel: não deixar a lista que chega tarde mudar o lugar do que se clica, e sugerir a issue que o Orca já liga ao workspace.
