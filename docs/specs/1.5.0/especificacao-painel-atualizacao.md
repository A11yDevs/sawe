# P2: atualização e visão de vários trabalhos

**Estado:** proposta. As D-P2 se ratificam no merge do código. O código começa depois de a [P1-a](especificacao-painel-configuracao.md) estar em `main`. A [prova do Orca](roteiro-orca.md#resultados) já respondeu o que esta parte perguntava.

## 1. O problema

- O painel não percebe um merge: mostra a leitura antiga até alguém pedir outra.
- Ao voltar a um workspace, ele fica vazio até a leitura nova chegar, porque guarda uma só.
- Quem coordena acompanha mais de um trabalho, e o painel mostra só o do workspace em foco.

Cada leitura de contexto em software faz 5 chamadas ao GitHub no [caso medido](plano.md#6-riscos). Por isso a atualização tem limite.

## 2. Decisões

| ID | Decisão |
| --- | --- |
| D-P2-1 | **Uma leitura por contexto, em memória, até 12.** A usada há mais tempo sai. Ao voltar, a leitura guardada aparece na hora, com a idade, enquanto a nova não chega. Contexto é o conjunto de preferências, perfil e trabalho; muda a D-PN-9 só na quantidade. Nada vai para o disco |
| D-P2-2 | **A idade está sempre à vista** e avança sem consulta: "lido há 3 min". Com mais de 5 minutos, a leitura é marcada como velha |
| D-P2-3 | **Consulta-se por sinal, nunca por intervalo.** São sinais: abrir; trocar de workspace; o estado de um agente (D-P2-14); e o botão. Um sinal só pede leitura se a guardada tem mais de 60 segundos. O botão não tem esse limite |
| D-P2-4 | **Sinais seguidos viram um.** O painel espera 2 segundos de silêncio, até 10 no máximo. Um sinal que chega durante uma consulta deixa no máximo mais uma na fila daquele contexto |
| D-P2-5 | **Uma consulta por contexto e duas ao todo.** O trabalho em foco passa à frente. Muda a PN-03 |
| D-P2-6 | **Depois de falhar, os sinais esperam:** 1, 2, 4, 8 e 15 minutos. O botão tenta na hora, e um sucesso zera a espera. O painel diz quando tentará de novo |
| D-P2-7 | **Nada de tempo real é prometido.** Um merge feito fora do Orca pode não dar sinal. O painel mostra a idade, e não diz "atualizado" |
| D-P2-8 | **Duas visões:** "Este workspace" e "Acompanhados". A pessoa põe e tira cada trabalho da segunda, até 12. Em disco vão só perfil e trabalho |
| D-P2-9 | **"Acompanhados" é um resumo do que o SAWE respondeu:** próximo passo com o tipo, número de impedimentos, operações em andamento, decisões de uma pessoa, fontes não lidas, e a idade. Nenhum total soma trabalhos como se todos tivessem sido lidos |
| D-P2-10 | **A cobertura vem primeiro:** "Lidos agora 8 de 12. Velhos: 3. Não lidos: 1." Um trabalho que falhou continua na lista, com o motivo |
| D-P2-11 | **A ordem é só apresentação,** pelo `next_kind` recebido e pelo que está em `decisions`: a resolver por uma pessoa; recomendação; etapa que falta; espera; não se sabe ou não lido; acabou. Um tipo novo fica junto dos que não se sabe. O filtro é pelas mesmas palavras |
| D-P2-12 | **Abrir "Acompanhados" lê só os velhos,** dois por vez, e a pessoa pode parar. Sinais não atualizam a lista inteira |
| D-P2-13 | **Um ambiente por vez.** Trocar a pasta de configuração ou de estado esvazia a memória. Trabalhos de journals diferentes nunca aparecem juntos |
| D-P2-14 | **Um agente que para é sinal:** a passagem dele para `done`, `blocked` ou `waiting` pede a leitura do trabalho associado ao workspace dele, se esse trabalho estiver à vista ou em "Acompanhados". `working` não pede nada. O estado só diz quando perguntar: nunca aparece como prova de que algo terminou, e o título da sessão não é lido. Pede a permissão `agent:read`, que a pessoa aprova ao atualizar o plugin; as notas da versão dizem por quê |
| D-P2-15 | **"Este workspace" é o que o Orca informa,** e com duas janelas pode ser o da outra. O nome está sempre à vista (D-P1-8). "Acompanhados" não depende do workspace nem da janela, e é o caminho para quem usa mais de uma |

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
| P2-12 | Mudança de estado de um agente em um workspace sem associação, desconhecido ou de outra máquina não gera consulta. Um estado desconhecido também não. Dez agentes que param juntos no mesmo workspace geram uma leitura |
| P2-11 | PN-01 a PN-15 e P1-01 a P1-14 continuam valendo, salvo o que a D-P2-1 e a D-P2-5 mudam |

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
