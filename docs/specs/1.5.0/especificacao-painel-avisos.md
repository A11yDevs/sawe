# P6: o que mudou, no painel

**Estado:** proposta. As D-P6 se ratificam no merge do código. **Base:** os contratos da [P2](especificacao-painel-atualizacao.md) e da [P4](especificacao-painel-fluxo.md). **Anexo:** o [prompt](prompt-painel-avisos.md).

## 1. O problema

O painel passa a se atualizar sozinho (P2). Quem volta a ele vê o estado novo, mas não o que mudou, e com até 12 trabalhos não sabe qual olhar (UX-08). Um aviso só ajuda se não se repete e se não sai de uma leitura velha ou parcial (UI-06).

## 2. Decisões

| ID | Decisão |
| --- | --- |
| D-P6-1 | **O aviso é uma comparação,** entre a última leitura que a pessoa marcou como vista e a mais nova do mesmo contexto. Não há fila nem histórico de avisos. O que mudou e voltou ao que era deixa de ser aviso, e a mesma mudança nunca aparece duas vezes |
| D-P6-2 | **Só se comparam leituras inteiras.** Uma parcial, velha por falha ou com fonte não lida não gera nem apaga aviso. O painel diz a hora das duas: "Desde as 14:02, lido às 14:31" |
| D-P6-3 | **A primeira leitura é a referência** e não avisa nada. "Marcar como visto" põe a mais nova no lugar. Abrir, trocar de workspace e atualizar não marcam |
| D-P6-4 | **O que é avisado,** nesta ordem: o trabalho acabou; uma decisão passou a ser de uma pessoa; há achado novo que impede, ou um que passou a impedir; uma operação deixou de estar em andamento; o HEAD mudou; o próximo passo é outro. Cada um com a tradução e o código, e o antes e o depois |
| D-P6-5 | **A comparação é pelos campos do contrato,** achados pela chave e operações pelo ID, e nunca pelo texto. Um campo que falta em uma das duas é "não dá para comparar", e não mudança. Um achado que saiu da lista por tamanho, dito em `reduced`, não é "resolvido" |
| D-P6-6 | **Uma operação que deixou de estar em andamento não é sucesso.** O aviso diz o estado em que ela está. Sumir da resposta não é terminar |
| D-P6-7 | **Onde aparece:** no alto do trabalho em foco, e como um número ao lado de cada um em "Acompanhados", com "ver" e "marcar como visto". Um filtro mostra só os que mudaram. A ordem da D-P2-11 não muda |
| D-P6-8 | **Uma preferência desliga os avisos.** Ligados por omissão. Desligados, nada é comparado |
| D-P6-9 | **Tudo na memória.** O worker que reinicia, ou uma preferência que muda, recomeça pela D-P6-3, e o painel diz desde quando compara. Nada vai para o disco. As referências saem com o contexto, no limite de 12 da D-P2-1 |
| D-P6-10 | **Nenhuma consulta a mais,** nenhum sinal novo e nenhuma permissão nova. O leitor de tela ouve um resumo por leitura, e o foco não se move |
| D-P6-11 | **Sem aviso do sistema operacional na 1.5.** Ele exigiria outra permissão, pode ir ao celular pareado, e com o painel fechado nada é consultado, então não avisaria quando mais faria falta. A [prova](roteiro-orca.md#resultados) mostrou que é possível (OR-6, OR-7); adotá-lo é decisão do mantenedor |

## 3. Requisitos

| ID | Requisito |
| --- | --- |
| P6-01 | Tabela com cada mudança da D-P6-4, sozinha e em pares, e a mesma leitura duas vezes: o aviso certo, na ordem certa, e nenhum |
| P6-02 | A → B → A não deixa aviso. Três leituras com a mesma mudança deixam um |
| P6-03 | Inteira → parcial → inteira: a do meio não gera nem apaga nada |
| P6-04 | Uma operação e um achado que saem por tamanho não geram aviso |
| P6-05 | Dois perfis, dois ambientes e dois trabalhos nunca são comparados entre si |
| P6-06 | Reinício do worker e mudança de preferência: sem aviso, com a hora da nova referência |
| P6-07 | Marcar um trabalho como visto não marca os outros, e uma leitura que chega durante o clique não é marcada sem ter sido mostrada |
| P6-08 | Um tipo ou estado que o painel não conhece aparece com o código, e não some |
| P6-09 | O texto de terceiro continua como citação, e não entra no resumo lido em voz alta |
| P6-10 | O número de consultas é o mesmo com e sem avisos. Teclado, 200%, menor largura e os dois temas |
| P6-11 | PN-01 a PN-15 e o que a P1, a P2 e a P4 pedem do painel continuam valendo |

## 4. Fora

Aviso do sistema e item na barra de estado; som; histórico; avisar com o painel fechado; regras escritas pela pessoa; gravar qualquer coisa pelo painel.
