# P2: atualização e visão de vários trabalhos

**Estado:** em `main` do painel. As D-P2-1 a D-P2-7 e D-P2-13 a D-P2-15 foram ratificadas em 01/01/2027, no merge da [PR 12 do painel](https://github.com/A11yDevs/sawe-orca-plugin/pull/12). As D-P2-8 a D-P2-12 e as emendas à D-P2-1 (o 13º contexto) e à D-P2-14 (o pedido guardado de um acompanhado), no mesmo dia, no merge da P2-b, a [PR 13](https://github.com/A11yDevs/sawe-orca-plugin/pull/13). A [prova do Orca](roteiro-orca.md#resultados) já respondeu o que esta parte perguntava. A D-P2-16 foi ratificada em 01/01/2027, no merge da [#218](https://github.com/A11yDevs/sawe/pull/218).

## 1. O problema

- O painel não percebe um merge: mostra a leitura antiga até alguém pedir outra.
- Ao voltar a um workspace, ele fica vazio até a leitura nova chegar, porque guarda uma só.
- Quem coordena acompanha mais de um trabalho, e o painel mostra só o do workspace em foco.

Cada leitura de contexto em software faz 5 chamadas ao GitHub no [caso medido](plano.md#6-riscos). Por isso a atualização tem limite.

## 2. Decisões

| ID | Decisão |
| --- | --- |
| D-P2-1 | **Uma leitura por contexto, em memória, até 12; ou 13, com 12 acompanhados e outro em foco.** O que está à vista e os acompanhados não saem por causa do limite. Dos outros, sai o usado há mais tempo. Quem deixa de ser acompanhado passa a ser um dos outros. Ao voltar, a leitura guardada aparece na hora, com a idade, enquanto a nova não chega. Contexto é o conjunto de preferências, perfil e trabalho, sem o workspace: dois workspaces com o mesmo trabalho usam a mesma leitura. Nada vai para o disco ([§2.1](#21-o-que-muda-do-que-já-valia)) |
| D-P2-2 | **A idade está sempre à vista** e avança sem consulta: "lido há 3 min". Com mais de 5 minutos, a leitura é marcada como velha |
| D-P2-3 | **Consulta-se por sinal, nunca por intervalo.** São sinais: abrir; trocar de workspace; o estado de um agente (D-P2-14); e o botão. Um sinal só pede leitura se a guardada tem mais de 60 segundos. O botão não tem esse limite. Um agente que para dentro desses 60 segundos não é esquecido (D-P2-14) |
| D-P2-4 | **Sinais seguidos viram um.** O painel espera 2 segundos de silêncio, até 10 no máximo. Um sinal que chega durante uma consulta deixa no máximo mais uma na fila daquele contexto |
| D-P2-5 | **Uma consulta por contexto e duas ao todo,** contando operações abertas, opções e diagnóstico. O trabalho em foco passa à frente. Muda a PN-03 |
| D-P2-6 | **Depois de falhar, os sinais esperam:** 1, 2, 4, 8 e 15 minutos. O botão tenta na hora, e um sucesso zera a espera. Um sinal comum é atendido também por uma leitura que falha: sem outro sinal, o fim da espera não consulta nada. O de um agente, não (D-P2-14). O painel diz quando tentará de novo, ou que espera um sinal |
| D-P2-7 | **Nada de tempo real é prometido.** Um merge feito fora do Orca pode não dar sinal. O painel mostra a idade, e não diz "atualizado" |
| D-P2-8 | **Duas visões:** "Este workspace" e "Acompanhados". A pessoa põe e tira cada trabalho da segunda, até 12. Em disco vão só perfil e trabalho |
| D-P2-9 | **"Acompanhados" é um resumo do que o SAWE respondeu:** próximo passo com o tipo, número de impedimentos, operações em andamento, decisões de uma pessoa, fontes não lidas, e a idade. Nenhum total soma trabalhos como se todos tivessem sido lidos |
| D-P2-10 | **A cobertura vem primeiro:** "Lidos agora 8 de 12. Velhos: 3. Não lidos: 1." Um trabalho que falhou continua na lista, com o motivo. "Velho" é a leitura com mais de 5 minutos ou com uma falha depois dela. Uma parcial conta como lida, é dita à parte e impede "nada pendente", como também um impedimento ou um número que a resposta não diz |
| D-P2-11 | **A ordem é só apresentação,** pelo `next_kind` recebido e pelo que está em `decisions`: a resolver por uma pessoa; recomendação; etapa que falta; espera; não se sabe ou não lido; acabou. Um tipo novo fica junto dos que não se sabe. O filtro é pelas mesmas palavras |
| D-P2-12 | **Abrir "Acompanhados" lê os não lidos e os velhos,** nesta ordem, dois por vez, e a pessoa pode parar. Os que estão na espera da D-P2-6 são pulados, e a lista diz quando serão tentados; o botão os lê na hora. Um que falhou depois da última leitura espera e é lido então, mesmo que ela seja recente. Uma leitura interrompida por outro painel que se abriu volta à fila uma vez; na segunda, o item e o aviso dizem isso. Parar e fechar não repetem nada. Sinais não atualizam a lista inteira |
| D-P2-13 | **Um ambiente por vez.** Trocar a pasta de configuração ou de estado esvazia a memória. Trabalhos de journals diferentes nunca aparecem juntos |
| D-P2-14 | **Um agente que para é sinal:** a passagem dele para `done`, `blocked` ou `waiting` pede a leitura do trabalho associado ao workspace dele, se esse trabalho estiver à vista, no foco ou na lista aberta. De um acompanhado que não está à vista, o pedido fica guardado, um por trabalho, até ele voltar a estar. `working` não pede nada. Se a leitura guardada tem até 60 segundos, o pedido fica para quando ela passar disso, um só por trabalho, e só se o trabalho ainda estiver à vista: é justo quando o agente para que algo mudou. **Só o atende uma leitura do mesmo contexto que começou depois dele e deu certo.** A que já estava em curso, também em outro painel, pode ter lido antes, e deixa no máximo uma depois dela. Por isso se guarda o início de cada leitura, e não só o fim. Uma tentativa que falha deixa o pedido para o fim da espera da D-P2-6, um só por trabalho. Fechar o painel ou mudar uma preferência o cancela. O estado só diz quando perguntar: nunca aparece como prova de que algo terminou, e o título da sessão não é lido. Pede a permissão `agent:read`, que a pessoa aprova ao atualizar o plugin; as notas da versão dizem por quê |
| D-P2-15 | **"Este workspace" é o que o Orca informa,** e com duas janelas pode ser o da outra. O nome está sempre à vista (D-P1-8). "Acompanhados" não depende do workspace nem da janela, e é o caminho para quem usa mais de uma |
| D-P2-16 | **"Em andamento" é só o que pode estar rodando:** `intended` e `submitted`. Achado no aceite isolado de 01/01/2027: uma operação cujo agente já tinha terminado, e que outra superou, contava como em andamento. `uncertain` é dita à parte, como de resultado incerto, e `worker_completed`, como terminada sem prova. A que a resposta diz superada (`superseded_by`) não conta como pendente, porque a prova da outra vale por ela. "Nada pendente" exige as três contagens em zero. Um estado que o painel não conhece continua deixando a contagem como não sabida. Emenda a D-P2-9 |

### 2.1 O que muda do que já valia

| Regra | Como fica |
| --- | --- |
| Contexto ([1.4.0, §4](../1.4.0/especificacao-painel.md)) | O workspace sai do conjunto. Ele decide que trabalho está à vista, e não de quem é a leitura |
| D-PN-8 | Abrir pede leitura se não há nenhuma ou se a guardada tem mais de 60 segundos, e não 5 minutos. Depois de uma falha, abrir respeita a espera da D-P2-6. Os 5 minutos passam a ser só a marca de velha. "Nada roda em intervalo" continua |
| D-PN-9 | As leituras da D-P2-1, e não uma. Continuam só na memória |
| PN-03 | Uma consulta por contexto e duas ao todo (D-P2-5) |
| PN-04 | Trocar de workspace, de perfil ou de trabalho não cancela a leitura em andamento: a resposta entra só na memória do contexto dela, e só aparece se ele estiver à vista. Mudar uma preferência ou fechar o painel cancela tudo, e nada do que foi cancelado é guardado. As opções (P1-07) e o clique que associa (P1-08) continuam presos à geração |
| PN-05 | Uma mudança de contexto mostra a leitura guardada do contexto novo, com a idade, se houver. Sem ela, começa vazia. A de outro contexto nunca aparece. Uma mudança de preferência começa sem leitura nenhuma |

## 3. Requisitos

| ID | Requisito |
| --- | --- |
| P2-01 | A → B → A mostra a leitura guardada de A, com a idade certa, e nunca a de B. Uma resposta atrasada de B entra só na memória de B |
| P2-02 | O mesmo alvo em dois perfis, ou em dois ambientes, são contextos diferentes |
| P2-03 | Com 100 sinais em 5 segundos, no máximo duas consultas por contexto. Com 12 trabalhos velhos, nunca mais de dois processos ao mesmo tempo |
| P2-04 | Fechar o painel encerra as consultas, e nenhuma começa depois |
| P2-05 | Um trabalho que falha não atrasa nem esconde os outros, e a leitura antiga dele fica, marcada |
| P2-06 | Com qualquer trabalho velho, parcial ou não lido, o painel não diz "nada pendente" |
| P2-07 | `terminal` com a issue ainda aberta mostra as duas coisas |
| P2-08 | O worker que reinicia perde a memória, e o painel volta a "não lido", sem resposta do anterior |
| P2-09 | Da lista se chega ao trabalho inteiro e se volta, com o foco no mesmo item. Atualizar não move o foco nem reordena sob o cursor: a ordem nova vale na próxima abertura ou a pedido |
| P2-10 | Teste com relógio falso para idade, silêncio, espera e prazos |
| P2-11 | PN-01 a PN-15 e os requisitos do painel na P1 (P1-01 a P1-14 e P1-16 a P1-19) continuam valendo, salvo o que o §2.1 muda |
| P2-12 | Mudança de estado de um agente em um workspace sem associação, desconhecido ou de outra máquina não gera consulta. Um estado desconhecido também não. Dez agentes que param juntos no mesmo workspace geram uma leitura. Um que para 30 segundos depois de uma leitura gera outra, quando ela passa de 60, e nenhuma se o painel fechou ou se o botão já a fez com sucesso. Um que para durante uma leitura, deste painel ou de outro, gera exatamente uma que começa depois. Se ela falha, tenta-se de novo no fim da espera. O teste segura o processo da `sawe`, e não a resposta |
| P2-13 | Um trabalho com uma operação em cada estado conhecido, e com uma `worker_completed` superada e outra não: cada contagem da D-P2-16 está certa, e a superada não aparece em nenhuma. Com um estado desconhecido, a contagem é não sabida. "Nada pendente" não aparece com uma incerta nem com uma sem prova |

## 4. Medida antes de fixar

O número de consultas ao mesmo tempo, o de trabalhos e os 60 segundos são propostas. A PR mede, com os simuladores, quantas chamadas ao GitHub faz uma sessão de uma hora com 12 trabalhos e 40 sinais, e relata. Se passar de 500, os limites voltam para decisão.

## 5. O que a prova mudou

| Pergunta | Resposta | Aqui |
| --- | --- | --- |
| OR-1, troca e criação de workspace | Sim | Sinal (D-P2-3) |
| OR-2, estado de agente | Sim, só com opencode, e só `working` e `done`. `blocked` e `waiting` são conferidos no aceite | D-P2-14 |
| OR-8, worker reiniciado | Sim | P2-08 |
| OR-9, duas janelas | **Não:** as duas recebem o mesmo workspace | D-P2-15 |

## 6. Fora

Avisos, também dentro do painel (P6); plano, etapas e evidências (P4); consulta com o painel fechado; índice de estado em disco; ordenar por prioridade calculada pelo painel.
