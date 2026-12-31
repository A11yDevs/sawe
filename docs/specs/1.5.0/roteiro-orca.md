# O que falta ver no Orca

**Estado:** roteiro proposto. **Nada aqui foi executado.** Roda só com a autorização do mantenedor, depois do aceite do painel da 1.4.0, para não mexer no que ela qualifica.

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

## Fora do roteiro

Workspace remoto continua não suportado. `workspace.open` não é testado, porque a permissão que ele exige também permite alterar workspaces.
