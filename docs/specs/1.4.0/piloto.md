# Caso real da 1.4.0

**Estado:** seguido em 31/12/2026, com a autorização do mantenedor. O [relato](caso-real.md) diz o que aconteceu e o que falta. É um relato exploratório de **um** caso: não compara, não mede ganho e não generaliza.

## O caso

Uma issue aberta do Acessília Core ou da Toolbox, que já seria feita de qualquer forma, pequena o bastante para uma PR, com critérios de aceitação escritos e **ainda sem PR**. Nem ela nem o worktree dela podem estar no alcance de uma pendência incerta do journal antigo. Você escolhe. Nenhum achado é provocado, e nada é mesclado para cumprir o roteiro.

## O percurso

| Passo | Quem | O que se guarda |
| --- | --- | --- |
| 1. Seguir o [corte](plano.md#6-o-corte-na-sua-máquina) e conferir `host.doctor@1` | Você | Versão e SHA-256 da wheel; se o journal é novo |
| 2. Pedir o contexto da issue | Coordenador, pela skill | A próxima ação sugerida e se foi seguida |
| 3. Despachar pela plataforma e registrar com `workflow.register@1` | Coordenador | Quantos comandos e quantas correções de digitação |
| 4. Acompanhar com `track` nos momentos do ciclo, e associar a PR | Coordenador | Onde o SAWE disse desconhecido, e se era |
| 5. Revisão e correções, se houver, do mesmo modo | Agentes e coordenador | Impedimentos apontados e o que os resolveu |
| 6. Decidir o merge | Você | A decisão, e se o SAWE concordava |

O [painel](especificacao-painel.md) é usado nos passos 2, 4 e 5, e o que nele falhar ou for contornado pela CLI é registrado. Se houver interrupção, a retomada é descrita como aconteceu.

**Parar e relatar, sem contornar,** se um registro sair `uncertain`, se uma operação sem prova prender o trabalho sem substituta, se for preciso uma operação sensível, ou se o SAWE e o GitHub discordarem sobre um fato. O trabalho pode seguir pelo fluxo normal; o caso é que fica incompleto.

## O relato

Uma página: versão e commit do SAWE com o SHA-256 da wheel, pin do CTK, versão e commit do plugin, versão do Orca, modelo e plataforma, escopo, etapas, resultados verificados e lacunas. E as respostas a:

- A tarefa atingiu os critérios? Que condições ficaram desconhecidas?
- O SAWE ajudou a escolher a próxima ação, ver um impedimento ou recuperar o contexto? Onde atrapalhou?
- Quantos comandos e intervenções foram necessários? O que o painel dispensou de mudar de janela, e o que ele não mostrou?
- Tempo, tokens e latência, só se forem lidos de uma fonte. Senão, "não disponível".

Sem caminhos, contas, tokens nem conteúdo do journal: o repositório é público. A [#103](https://github.com/A11yDevs/sawe/issues/103) não é fechada por este caso. Se nenhum caso puder terminar, isso é dito, e você decide entre adiar a release ou lançá-la com a ressalva escrita.
