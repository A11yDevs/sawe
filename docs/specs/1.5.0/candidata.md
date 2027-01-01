# P7: a candidata da 1.5.0

**Estado:** proposta. Nada daqui começou. A instalação no Mac, o caso real e a publicação pedem, cada um, a autorização do mantenedor. As regras da [candidata da 1.4.0](../1.4.0/candidata.md) valem de novo, com o que muda abaixo.

## 1. Decisões

| ID | Decisão |
| --- | --- |
| D-P7-1 | **Valem a D-CA-1 a D-CA-5:** o número é o final desde a candidata; mudou algo que vai na wheel, é outra candidata; ela não vai para o GitHub como release; a lista das dependências vai na wheel; e a tag fica no commit de que a wheel saiu. A exceção da D-CA-7 era só daquela mudança, e não vale aqui |
| D-P7-2 | **O que se qualifica é um par:** uma wheel, pelo SHA-256, e um commit do painel. O painel sai como `0.2.0`, com a tag `v0.2.0`. Mudou a wheel, o aceite é refeito. Mudou o que o painel executa, também. Mudança só de documento ou de teste não refaz |
| D-P7-3 | **As respostas gravadas do painel são refeitas com a wheel candidata,** e não com um commit do meio da pilha. Os testes do painel passam com elas e com as da 1.4.0 |
| D-P7-4 | **O aceite no Orca tem duas partes.** A primeira, com cópias da configuração e do journal, em pastas próprias, e a `sawe` candidata fora da instalação em uso. Só se ela passar é pedida a instalação de verdade. As duas versões nunca usam o journal em uso ao mesmo tempo |
| D-P7-5 | **A instalação de verdade começa pela volta.** Antes dela ficam guardadas, no Mac, a cópia da configuração, a do journal e a wheel da 1.4.0, e quem for voltar tem os comandos da D-IE-9. O planejamento é ligado pelo `sawe-setup --planning`, com a pergunta dele respondida pelo mantenedor |
| D-P7-6 | **O caso real usa o plano.** O coordenador ou o planejador propõe uma sequência, e `workflow.plan.check@1` a avalia antes do passo seguinte. Se nenhuma recusa ocorrer, o relato diz isso. Nenhuma sequência ruim é proposta só para ver a recusa: a recusa significativa da R7-02 é provada nos testes dos dois domínios |
| D-P7-7 | **Um defeito achado no aceite ou no caso real para o passo.** Ele é relatado como apareceu, a correção vai em PR própria, e a candidata seguinte repete a qualificação do §2 |

## 2. Qualificação

Sobre o commit do merge da PR que mudou o pacote por último, e o commit do painel que vai na tag.

| ID | Checagem | Exigido |
| --- | --- | --- |
| Q1 a Q5, Q7 | As da [1.4.0](../1.4.0/candidata.md#2-qualificação), com `1.5.0` | O mesmo |
| Q6 | `install.sh` com `SAWE_WHEEL`, e com um hash errado, em máquina limpa e sobre uma 1.4.0 | Instala; recusa sem mudar nada |
| Q8 | **Da 1.4.0 para a 1.5.0 e de volta,** em pasta temporária, com a wheel publicada da 1.4.0: perfis antigos, journal com operações, planejamento ligado, e a volta pela cópia. Uma vez sem links e uma com a pasta `domains` e um arquivo de perfil como links | A 1.4.0 lê tudo de novo; nenhum arquivo fora do domínio muda; o journal fica igual byte a byte enquanto só se consulta |
| Q9 | Plano gerado, avaliado, explicado e recusado, no domínio de desenvolvimento e no documental, pela wheel | Seis respostas possíveis, cada uma vista em pelo menos um domínio; uma recusa significativa em cada um |
| Q10 | O painel no commit da tag, com a wheel candidata e com a 1.4.0 publicada | Testes verdes sem nenhum pulado com a candidata; com a 1.4.0, o que falta é dito como "não sei", sem erro |
| Q11 | O que o painel pode chamar | A lista fixa, e só ela; nenhum caminho de escrita, nem por texto vindo de terceiros |
| Q12 | Custo: chamadas ao GitHub e tempo, no contexto, no contexto com etapas, no plano e na visão consolidada, contra a 1.4.0 | Medido e escrito nas notas. O contexto sem etapas não faz chamada a mais |

## 3. Aceite do painel

O roteiro é o `docs/aceite.md` do painel, com as conferências novas de cada lote. Ele cobre, com a candidata:

- as conferências da 0.1.0, que continuam valendo;
- coordenador, worker e volta, com o nome do workspace sempre à vista;
- dois perfis e três trabalhos na visão consolidada, com um deles sem resposta;
- um agente que para logo depois de uma leitura, e a atualização sem ninguém clicar;
- o fluxo e o plano iguais aos da CLI, e o plano só lido a pedido;
- um endereço aberto com clique e um texto copiado;
- o que mudou desde a última vez que a pessoa olhou, sem aviso repetido;
- teclado, zoom de 200%, menor largura e VoiceOver;
- desligar, religar e remover o plugin, com perfis e journals iguais aos de antes.

O relato diz os limites, sem contá-los como falha: com duas janelas, o Orca informa às duas o mesmo workspace (OR-9); workspaces em outra máquina e os estados `blocked` e `waiting` não foram testados, se continuarem assim; e, se o perfil não planeja, o painel não sabe dizer que é por isso (D-P4-9). O que não se fizer é "não testado".

## 4. Caso real

Segue o [roteiro da 1.4.0](../1.4.0/piloto.md) e o [§7 do plano](plano.md#7-o-caso-real): uma issue que já seria feita, escolhida pelo mantenedor, sem achado provocado. O relato acrescenta:

- cada sequência proposta, quem propôs, a resposta e se ela mudou uma decisão;
- o que foi visto primeiro no painel e o que pediu a CLI;
- comandos, intervenções e tempo até achar um impedimento, só quando medidos;
- o que o SAWE deixou como desconhecido.

Números, identificadores e conteúdo do journal ficam fora: o repositório é público.

## 5. Ordem até a release

| Passo | Quem |
| --- | --- |
| 1. Mesclar as pilhas do SAWE e do painel | Mantenedor |
| 2. PR da candidata no SAWE: a versão `1.5.0`, o rascunho das notas e o que mais for no pacote. PR do painel: `0.2.0` e as respostas da D-P7-3 | Developer; Architect revisa; mantenedor mescla |
| 3. Qualificar o par e registrar os hashes aqui | Architect |
| 4. Aceite com cópias | Mantenedor autoriza; agente no que puder, mantenedor no resto |
| 5. Instalar no Mac, conferir com `host.diagnose@1` e `host.doctor@1`, e repetir o aceite que depende da configuração em uso | Mantenedor autoriza |
| 6. Caso real | Coordenador e mantenedor |
| 7. PR com o relato, as notas finais e o quadro das R7 | Architect; mantenedor mescla |
| 8. Publicar a `v1.5.0` e a `v0.2.0`, nos commits qualificados | Mantenedor autoriza |
| 9. PR que faz o `install.sh` instalar a wheel publicada, e a do README do painel | Architect; mantenedor mescla |

Os passos 2 e 3 não tocam no Mac. A PR do passo 2 pode ser preparada na pilha, mas a wheel que vale é construída depois do passo 1.

## 6. O que as notas têm de dizer

- O que é novo: avaliar um plano de fora, as etapas, os endereços, o diagnóstico sem perfil e o painel 0.2.0. Uma sequência válida não é autorização, e um efeito previsto não é fato.
- O planejamento não liga sozinho em quem já instalou: `sawe-setup --planning`. Uma política que a pessoa mudou não é trocada.
- Voltar para a 1.4.0 pede a cópia da configuração, e, com links, os comandos que o `sawe-setup` mostra (D-IE-9). O journal serve às duas.
- **Defeito da 1.4.0 corrigido aqui:** com a pasta `domains` como link, e um domínio de antes da 1.4.0 nela, o `sawe-setup` apagava a pasta desse domínio no lugar para onde o link aponta, depois de fazer a cópia de segurança. Não houve 1.4.1.
- O nome `now.stages` é do núcleo. Um domínio de terceiro que já o use deve mudar o dele (D-ET-13).
- O MCP continua fora, com o motivo (D-SEP7-07), e o painel não escreve (D-SEP7-06).
- O que foi demonstrado, o que não foi e os limites do §3.

## 7. Critérios de saída

| Critério | De onde vem a prova |
| --- | --- |
| R7-01 | [Plano, §5](plano.md#5-decisões), e a tag `v1.4.0` sem código da 1.5 |
| R7-02 | Q9 |
| R7-03 | Caso real, com a lista mínima de cada papel |
| R7-04 | Q10, Q11 e §3 |
| R7-05 | D-SEP7-07 |
| R7-06 | Q1 a Q8 e §6 |
| R7-07 | §4 |
| R7-08 | Q8, Q11 e os testes de mediação |

Um critério sem prova fica aberto, e só o mantenedor decide publicar com ressalva.
