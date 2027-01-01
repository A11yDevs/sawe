# P6: o que mudou, no painel

**Estado:** em `main` do painel. As D-P6-1 a D-P6-13 foram ratificadas em 01/01/2027, no merge da [PR 16 do painel](https://github.com/A11yDevs/sawe-orca-plugin/pull/16), com a regra da D-P6-3 sobre as lacunas. **Base:** os contratos da [P2](especificacao-painel-atualizacao.md) e da [P4](especificacao-painel-fluxo.md). **Anexo:** o [prompt](prompt-painel-avisos.md).

## 1. O problema

O painel passa a se atualizar sozinho (P2). Quem volta a ele vê o estado novo, mas não o que mudou, e com até 12 trabalhos não sabe qual olhar (UX-08). Um aviso só ajuda se não se repete e se não sai de uma leitura velha ou parcial (UI-06).

## 2. Decisões

| ID | Decisão |
| --- | --- |
| D-P6-1 | **O aviso é uma comparação,** entre a referência, que é a última leitura que a pessoa marcou como vista, e a mais nova do mesmo contexto. Não há fila nem histórico. O que mudou e voltou ao que era deixa de ser aviso, e a mesma mudança nunca aparece duas vezes |
| D-P6-2 | **Só se usa leitura apta:** respondeu `ok`, e o próximo passo não foi retido (`next_kind` diferente de `unavailable`). Quem decide se a falta de uma fonte muda a conclusão é o SAWE, ao reter ou não, e não o painel. `not_consulted` e as lacunas que todo contexto traz não desqualificam. Além disso, cada mudança pede a sua própria evidência, nas duas leituras ([§2.1](#21-o-que-se-compara)) |
| D-P6-3 | **A primeira leitura apta é a referência** e não avisa nada. Só outra leitura apta, já mostrada, a substitui, por "Marcar como visto". Abrir, trocar de workspace e atualizar não marcam. **Só com lacunas,** sem nada que tenha mudado, "Marcar como visto" aparece se a leitura nova, como referência, resolve ao menos uma delas: uma lacuna que ela também tem ficaria, e o que a referência sabia se perderia. Se ela resolve uma e traz outra, o botão aparece, e marcar ganha uma e perde a outra: é raro, e o painel diz o que não pôde comparar |
| D-P6-4 | **O que é avisado** está no §2.1, na ordem de lá. Cada aviso traz o antes e o depois, com a tradução e o código |
| D-P6-5 | **A comparação é pelos campos do contrato,** achados pela chave e operações pelo ID, e nunca pelo texto. Sem evidência em uma das duas, não há aviso nem "não mudou": o painel diz o que não pôde comparar. Vale também para uma chave repetida na mesma leitura |
| D-P6-6 | **O painel não conclui nada do que mudou.** Não diz que um achado "impede": o contrato traz `blocking`, que é o que um parecer declarou, e não um impedimento calculado. Não diz que uma operação "terminou" nem que deu certo: diz de que estado gravado ela foi a qual |
| D-P6-7 | **Onde aparece:** no alto do trabalho em foco, e como um número ao lado de cada um em "Acompanhados", com "ver" e "marcar como visto". Um filtro mostra só os que mudaram. A ordem da D-P2-11 não muda |
| D-P6-8 | **Uma preferência desliga os avisos.** Ligados por omissão. Desligados, nada é comparado |
| D-P6-9 | **Tudo na memória.** Por contexto ficam a referência e a última leitura apta. Vivem e saem com o contexto, pela regra da D-P2-1, sem limite próprio, e também quando o worker reinicia ou uma preferência muda. Depois disso, vale de novo a D-P6-3, e o painel diz desde quando compara |
| D-P6-10 | **Nenhuma consulta a mais,** nenhum sinal novo e nenhuma permissão nova. O leitor de tela ouve um resumo só quando o conjunto de avisos muda, e o foco não se move |
| D-P6-11 | **Sem aviso do sistema operacional na 1.5.** Ele exigiria outra permissão, pode ir ao celular pareado, e com o painel fechado nada é consultado, então não avisaria quando mais faria falta. A [prova](roteiro-orca.md#resultados) mostrou que é possível (OR-6, OR-7); adotá-lo é decisão do mantenedor |
| D-P6-12 | **Uma leitura que falha ou não é apta não muda os avisos.** Ficam os da última comparação, com a hora dela, e a frase "a leitura das 14:40 não serviu para comparar" com o motivo. "Marcar como visto" marca a leitura apta a que os avisos se referem, e nunca a que não serviu |
| D-P6-13 | **Cada leitura apta tem uma identidade,** dada pelo worker: a instância dele, o contexto e um número que só cresce. A hora não serve: duas leituras podem ter a mesma. O clique leva essa identidade. Se ela não é mais a da última leitura apta daquele contexto, nada é marcado, e o painel mostra o que há de novo |

### 2.1 O que se compara

Nas duas leituras, que são aptas:

| Aviso, nesta ordem | Campos | Evidência pedida nas duas |
| --- | --- | --- |
| O trabalho acabou, ou deixou de estar acabado | `now.next_kind` passou a `terminal`, ou saiu dele | Nenhuma outra |
| O próximo passo é outro, e se agora é de uma pessoa | `now.next` e `now.next_kind` | Nenhuma outra. Um aviso só, também quando o passo é de uma pessoa. Se o trabalho acabou, vale só o de cima |
| Uma decisão ficou pronta, ou deixou de estar | `ready` da mesma decisão em `decisions`, entre `true` e `false` | `ready` booleano. `null` é não saber |
| Um achado mudou de estado | `state` da mesma `key` em `findings.items` | O achado está nas duas, com `state`, e `now` não traz `partly_read` |
| Um achado que não estava na lista | `key` só na mais nova, com o `state` recebido | O mesmo, e a anterior com `findings.complete: true`. Sem isso, pode ser antigo e só agora visto: não há aviso |
| Uma operação mudou de estado gravado | `recorded_state` do mesmo ID em `operations.items` | A operação está nas duas, e `sources.journal.status` é `read` |
| O HEAD ou a base mudou | `snapshot` | `snapshot.known: true` |

- **Sumir não é mudança.** Um achado ou uma operação que não está na mais nova não gera aviso, conste ou não de `reduced`.
- **O que a resposta reduzida tira não atrapalha:** de um achado assentado ela conserva `key` e `state`, e `blocking` não é usado.
- **Um domínio que não traz um campo** fica sem aquele aviso, e só. O painel não sabe de que domínio é.

## 3. Requisitos

| ID | Requisito |
| --- | --- |
| P6-01 | Cada linha do §2.1, sozinha e em pares, e a mesma leitura duas vezes: o aviso certo, na ordem certa, e nenhum |
| P6-02 | A → B → A não deixa aviso. Três leituras com a mesma mudança deixam um |
| P6-03 | **Aptidão:** PR aberta e depois mesclada, sem operação e com o Orca `not_consulted`; documento sem operação aberta que acaba. As duas avisam. Orca `unavailable` com o próximo passo dito: avisa o que tem evidência. GitHub parcial que retém o passo: não gera nem apaga nada |
| P6-04 | **Achados:** inventário anterior incompleto; estado desconhecido; divergente; só a declaração `blocking` mudou; reduzido; domínio sem `blocking` e sem `complete`. Nenhum vira "impede", "resolvido" ou "novo" sem evidência |
| P6-05 | Dois perfis, dois ambientes e dois trabalhos nunca são comparados entre si |
| P6-06 | **Referência:** não apta → apta → mudança avisa só a mudança. Apta → mudança → não apta → marcar: marca a mudança vista, e a frase da D-P6-12 continua |
| P6-07 | **Clique atrasado:** duas leituras no mesmo instante do relógio; uma que chega durante o clique; depois de trocar de perfil, de ambiente, de reinício do worker, e de o contexto sair da memória e voltar. Nada errado é marcado. Marcar um não marca os outros |
| P6-08 | Um tipo ou estado que o painel não conhece aparece com o código, e não some. `uncertain` e `worker_completed` nunca viram sucesso nem fim |
| P6-09 | O texto de terceiro continua como citação, e não entra no resumo lido em voz alta |
| P6-10 | O número de consultas é o mesmo com e sem avisos. Um conjunto igual não é anunciado de novo. Teclado, 200%, menor largura e os dois temas |
| P6-11 | PN-01 a PN-15 e o que a P1, a P2 e a P4 pedem do painel continuam valendo |
| P6-12 | **A referência dura o que o contexto dura** (D-P6-9): com 12 acompanhados, cada um com a sua referência, e outro trabalho em foco, trocar de foco várias vezes não perde nenhuma delas. Um que deixa de ser acompanhado e sai da memória começa de novo ao voltar, e o painel diz desde quando compara |

## 4. Fora

Aviso do sistema e item na barra de estado; som; histórico; avisar com o painel fechado; regras escritas pela pessoa; gravar qualquer coisa pelo painel.
