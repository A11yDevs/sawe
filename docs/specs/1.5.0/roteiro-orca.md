# O que falta ver no Orca

**Estado:** executado em 01/01/2027, com autorização do mantenedor, no Orca 1.4.326 em macOS ([resultados](#resultados)). Rodar de novo pede outra autorização.

A documentação e o código do Orca `v1.4.326` dizem que as APIs abaixo existem. O que muda o projeto do painel é como elas se comportam em um Orca aberto.

## Condições

- Um **plugin de prova**, com outro nome e identificador, no molde do [`poc-orca.py`](../1.4.0/poc-orca.py): mostra o que vai fazer, pede confirmação, testa e se retira. Ele é a primeira entrega do lote P1 e será revisto antes de rodar.
- Ele não chama a `sawe`, não abre perfil, journal ou repositório, e não usa rede. O painel instalado não é tocado.
- O relatório traz só sim ou não, contagens, tempos, códigos e a versão do Orca. Sem caminhos, nomes de workspace ou contas.
- Parar e relatar se o Orca pedir uma permissão que não esteja na tabela.

## Perguntas

| # | O que se faz | Esperado | Se não for assim |
| --- | --- | --- | --- |
| OR-1 | Trocar de workspace três vezes, A, B e A; criar e remover um de teste | Um evento por mudança, com o id certo | Atualizar só ao abrir e a pedido |
| OR-2 | Deixar um agente de teste já aberto mudar de estado, com `agent:read` | Evento com o workspace e o estado novo | Tirar esse sinal e a permissão |
| OR-3 | Comparar `workspace.list` com o caminho e a máquina que o Orca dá ao worktree | O mesmo caminho e a mesma máquina, em todos | Não sugerir por caminho; manter a escolha manual |
| OR-4 | Pedir um endereço `https` com um clique, e outro sem clique | O primeiro pede confirmação e abre; o segundo é recusado | Só copiar o endereço |
| OR-5 | Copiar um texto com um clique | O texto chega à área de transferência | Mostrar o texto selecionável |
| OR-6 | Fechar o painel e esperar 10 minutos, com e sem item na barra de estado | Com o item, o worker continua; sem ele, pode ser encerrado. Se os dois continuam, não se sabe se foi o item: não testado | Não oferecer aviso com o painel fechado |
| OR-7 | Uma notificação nativa, com o Orca em foco e fora de foco | A API diz se entregou. Pede `notifications:show`, só com esta pergunta | Avisos só dentro do painel |
| OR-8 | Reiniciar o worker no meio de um pedido | O painel recebe erro, e não uma resposta antiga | Identificar o worker em cada resposta, como na PN-04 |
| OR-9 | Abrir duas janelas do Orca em workspaces diferentes, com o painel nas duas, e alternar o foco | Cada painel recebe o workspace da sua janela | Mostrar o workspace lido e não atualizar um painel com o foco da outra janela; se não der para distinguir, declarar o limite |

A OR-4 abre uma página pública escolhida por quem roda. As outras não saem do Orca.

## Resultados

Rodadas de 01/01/2027, com o plugin de prova no commit `2d81265` da [PR 9 do painel](https://github.com/A11yDevs/sawe-orca-plugin/pull/9), API 1.10 do Orca. A OR-1 foi feita pelo mantenedor; as outras, por um agente no Mac dele. No fim, nenhum plugin da prova ficou no Orca.

| # | Resultado | O que muda |
| --- | --- | --- |
| OR-1 | **Sim.** 3 de 3 trocas com um só evento e o id certo; um evento ao criar e um ao remover | A troca de workspace é sinal (P2, D-P2-3) |
| OR-2 | **Sim,** com um agente opencode: 5 eventos, com os estados `working` e `done`. `blocked`, `waiting` e outros agentes não foram vistos | O estado do agente é sinal, com `agent:read` (P2, D-P2-14) |
| OR-3 | **Sim, no que o painel precisa.** O relatório disse não por um defeito da prova: ela tirava os projetos que são pastas só da lista do plugin. Os 11 worktrees têm o mesmo caminho e a mesma máquina nas duas listas, e o que sobrava é uma pasta, que o plugin também lista no mesmo caminho | A sugestão por caminho pode ser feita (P1-16). Nenhum workspace estava em outra máquina: esse caso não foi testado |
| OR-8 | **Sim.** O painel recebeu `unavailable` | A P2-08 fica como está |
| OR-9 | **Não.** Com duas janelas lado a lado, em workspaces diferentes, os dois painéis mostraram sempre o workspace da primeira, também com o foco e cliques na segunda. Com uma janela só, o painel voltou a acompanhar | O painel não sabe de que janela é. Ele diz o nome do workspace em todo lugar onde se escolhe ou se lê, e declara o limite (P1-17) |
| OR-4 | **Sim.** Sem clique, `not_permitted`; com clique, o Orca pediu confirmação e abriu | O painel pode abrir um endereço validado (P4) |
| OR-5 | **Sim** | O painel pode copiar um texto (P4) |
| OR-6 | **Sim.** O worker sem item na barra parou entre 5 e 6 minutos; o com item seguiu até o fim. O painel foi visto fechado no início e no fim, e o mantenedor confirmou que não o abriu no meio | Aviso com o painel fechado é possível, e só com item na barra (P6) |
| OR-7 | **Em parte.** A API disse que entregou as duas notificações, e o mantenedor viu duas. O relatório diz não testado, porque não se garantiu que o Orca estivesse fora de foco na segunda | O aviso nativo é possível. "Entregue" não prova que alguém viu: o painel não pode dizer isso |

**Do código do Orca `v1.4.326`, lido e não testado:** ele guarda um só workspace em foco para todas as janelas, o que condiz com a OR-9; "entregue" quer dizer que o pedido foi feito ao sistema, e o aviso também pode ir ao celular pareado (OR-7); o worker para após 5 minutos sem uso, e o item na barra impede isso (OR-6).

## Fora do roteiro

Workspace remoto continua não suportado. `workspace.open` não é testado, porque a permissão que ele exige também permite alterar workspaces.
