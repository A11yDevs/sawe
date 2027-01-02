# Caso real da 1.5.0: roteiro

**Estado:** seguido em 01/01/2027, com a autorização do mantenedor. O [relato](caso-real.md) diz o que aconteceu. As regras são as da [candidata](candidata.md#4-caso-real) e do [piloto da 1.4.0](../1.4.0/piloto.md). É um relato exploratório de **um** caso.

## A issue

Uma que já seria feita, da Core ou da Toolbox, pequena o bastante para uma PR, com critérios de aceitação escritos e **ainda sem PR**. Nem ela nem o worktree dela estão no alcance de uma pendência do journal. Nenhum achado, bloqueio ou recusa é provocado, e nada é mesclado para cumprir o roteiro.

## O percurso

| Passo | Quem | O que se guarda |
| --- | --- | --- |
| 1. Associar o workspace à issue no painel, acompanhá-la e pedir `workflow.context@1` | Coordenador | O que apareceu primeiro no painel, e o que pediu a CLI |
| 2. Despachar pela plataforma e registrar com `workflow.register@1` | Coordenador | Comandos e correções. **P6:** a operação aparece em andamento, no lugar dela |
| 3. O desenvolvedor trabalha e termina | Desenvolvedor | **P3:** o painel lê de novo sem ninguém clicar. **P4 e P5,** se acontecerem: um agente que para em um bloqueio, ou que espera resposta |
| 4. A PR aparece. `track`, e associar a PR | Coordenador | **P18:** o que mudou desde a última vez, visto por quem volta ao painel |
| 5. Antes do passo seguinte, um dos dois papéis propõe uma sequência, e `workflow.plan.check@1` a avalia com a PR e a base atual | Planejador ou coordenador | A proposta, a resposta, e se ela mudou a decisão |
| 6. Cada papel faz ao menos uma consulta pelo seu consumidor, `planner` ou `coordinator`. O coordenador usa a resposta antes de despachar | Os dois | O que cada um consultou |
| 7. Revisão e correções, se houver, do mesmo modo | Agentes e coordenador | Impedimentos e o que os resolveu |
| 8. Decidir o merge | Mantenedor | A decisão, e se o SAWE concordava |

`workflow.plan@1` e `workflow.plan.check@1` só aceitam uma PR: antes do passo 4 não há plano a pedir. Uma sequência válida não autoriza o despacho. Se um planejador não fizer sentido na issue, ninguém inventa um, e a R7-03 fica demonstrada em parte (D-P7-6).

P3 a P6 e P18 são respondidas como no [aceite do painel](https://github.com/A11yDevs/sawe-orca-plugin/blob/main/docs/aceite.md). A que não acontecer fica "não demonstrada".

**Parar e relatar, sem contornar,** nos casos do piloto da 1.4.0 e em qualquer falha do painel ou da SAWE (D-P7-7).

## O relato

O do piloto da 1.4.0, mais o que a [candidata](candidata.md#4-caso-real) pede. Sem caminhos, contas, tokens, identificadores nem conteúdo do journal.
