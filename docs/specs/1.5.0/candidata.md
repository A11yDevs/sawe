# P7: a candidata da 1.5.0

**Estado:** concluída. A [`v1.5.0`](https://github.com/A11yDevs/sawe/releases/tag/v1.5.0) e a [`v0.2.0`](https://github.com/A11yDevs/sawe-orca-plugin/releases/tag/v0.2.0) do painel foram publicadas em 01/01/2027, no horário do mantenedor ([§7.2](#72-a-publicação)). As D-P7-1 a D-P7-7 foram ratificadas em 01/01/2027, no merge da [#214](https://github.com/A11yDevs/sawe/pull/214). Os passos 1 a 10 do [§5](#5-ordem-até-a-release) estão feitos, cada um com a autorização que pedia, e o passo 11 é a PR que traz este texto. As regras da [candidata da 1.4.0](../1.4.0/candidata.md) valem de novo, com o que muda abaixo.

## 1. Decisões

| ID | Decisão |
| --- | --- |
| D-P7-1 | **Valem a D-CA-1 a D-CA-5:** o número é o final desde a candidata; mudou algo que vai na wheel, é outra candidata; ela não vai para o GitHub como release; a lista das dependências vai na wheel; e a tag fica no commit de que a wheel saiu. A exceção da D-CA-7 era só daquela mudança, e não vale aqui |
| D-P7-2 | **O que se qualifica é um par:** uma wheel, pelo SHA-256, e um commit do painel. O painel sai como `0.2.0`, com a tag `v0.2.0`. Mudou a wheel, o aceite é refeito. Mudou o que o painel executa, também: `orca-plugin.json`, com as permissões, `package.json` e `src/`. Mudança só de documento ou de teste não refaz, e o commit novo é registrado |
| D-P7-3 | **As respostas gravadas do painel são refeitas com a wheel candidata,** já qualificada em Q1 e Q2, e não com um commit do meio da pilha. A PR do painel diz o SHA-256 dela. Os testes do painel passam com elas e com as da 1.4.0. Outra wheel, e elas são refeitas |
| D-P7-4 | **O aceite no Orca tem duas partes.** A primeira é isolada, como diz o [§2.1](#21-o-ambiente-isolado), e não muda nada da instalação em uso. Só se ela passar inteira é pedida a instalação de verdade. As duas versões nunca usam o journal em uso ao mesmo tempo |
| D-P7-5 | **A instalação de verdade começa pela volta.** Antes dela ficam guardadas, no Mac, a cópia da configuração, a do journal e a wheel publicada da 1.4.0. A troca e a volta seguem o [§2.2](#22-a-troca-e-a-volta). O planejamento é ligado pelo `sawe-setup --planning`, com a pergunta dele respondida pelo mantenedor |
| D-P7-6 | **O caso real usa o plano, e os dois papéis usam o contrato** (R7-03). Qualquer um dos dois propõe a sequência, e `workflow.plan.check@1` a avalia antes do passo seguinte. Basta uma proposta. Cada papel faz ao menos uma consulta pelo seu consumidor, e o coordenador usa a resposta antes de decidir o próximo despacho, pela plataforma. Se um planejador não fizer sentido na issue, ninguém inventa um: a R7-03 fica demonstrada em parte, e o mantenedor decide. O nome do consumidor não prova quem pediu. Se nenhuma recusa ocorrer, o relato diz isso. Nenhuma sequência ruim é proposta só para ver a recusa: a recusa significativa da R7-02 é provada nos testes dos dois domínios |
| D-P7-7 | **Um defeito achado no aceite ou no caso real para o passo.** Ele é relatado como apareceu, a correção vai em PR própria, e a candidata seguinte repete a qualificação do §2 e o aceite. **O caso real não recomeça do zero:** nenhum efeito externo nem registro é refeito só para cumprir o roteiro. Ele continua se as pendências permitem e o mantenedor autoriza. O relato separa o que veio do par antigo, o que foi conferido de novo com o novo e o que ficou sem demonstração, e não apresenta um caso repartido como um ciclo inteiro do par final. Se faltar algo à R7-07, o mantenedor decide |

## 2. Qualificação

Sobre o commit do merge da PR que mudou o pacote por último, e o commit do painel que vai na tag.

| ID | Checagem | Exigido |
| --- | --- | --- |
| Q1 a Q5, Q7 | As da [1.4.0](../1.4.0/candidata.md#2-qualificação), com `1.5.0` | O mesmo. O pin do CTK é lido da lista que vai na wheel, com a versão e o SHA-256, e registrado |
| Q6 | `install.sh` com `SAWE_WHEEL`, e com um hash errado, em máquina limpa, sobre uma 1.4.0, e no ambiente do §2.1 ao lado de uma 1.4.0 | Instala; recusa sem mudar nada; ao lado, a 1.4.0 fica igual, com os links e as versões dela |
| Q8 | Da 1.4.0 para a 1.5.0 e de volta, em pasta temporária, com a wheel publicada da 1.4.0: os casos do [§2.3](#23-os-casos-da-q8) | Cada caso, com o resultado dele |
| Q9 | Plano gerado, avaliado, explicado e recusado, no domínio de desenvolvimento e no documental, pela wheel | As seis respostas possíveis, cada uma vista em pelo menos um domínio. **Em cada domínio:** uma recusa por um fato, com o passo e o fato certos, e não por sintaxe; uma proposta desatualizada, com as duas bases; um desconhecido que não vira falso; e um efeito `predicted_only` que não aparece como observado. O journal não muda |
| Q10 | O painel no commit da tag, com a wheel candidata e com a 1.4.0 publicada | Testes verdes sem nenhum pulado com a candidata; com a 1.4.0, o que falta é dito como "não sei", sem erro |
| Q11 | O que o painel pode chamar | A lista fixa, e só ela; nenhum caminho de escrita, nem por texto vindo de terceiros |
| Q12 | Custo, com o caso, a amostra e o commit ao lado de cada número | Contexto sem etapas, contra a 1.4.0: nenhuma chamada a mais. Contexto com etapas: as mesmas chamadas ao GitHub e ao Orca que sem elas. Plano, contra a 1.4.0. Avaliação de plano e visão consolidada não existiam: só o custo da 1.5, sem comparação. A sessão da P2, de uma hora com 12 trabalhos e 40 sinais, fica em até 500 chamadas. Invocações do `gh` e requisições HTTP são contadas à parte, porque a paginação as separa. O que for estimado é dito assim |
| Q13 | O que a SAWE não faz (R7-08), pelos testes que já existem, contra a wheel: `test_cut.py`, `test_mediation.py`, `test_consumers.py`, os VP-06 de `test_plan_check.py` e `wheel_surface.py` | 0 falhas, com `SAWE_REQUIRE_OPA=1`. Nenhum caminho de despacho, publicação, merge ou limpeza; nenhuma consulta escreve; nenhum pedido evita a política; cada papel é recusado fora da sua lista |

Um teste pulado é dito, com o motivo, e não serve de prova de nenhum critério.

### 2.1 O ambiente isolado

Mudar só a configuração e o estado não basta: o `install.sh` escolhe a pasta da instalação e a dos comandos por outras variáveis, troca os links e apaga as versões anteriores dessa instalação. O roteiro do aceite faz, nesta ordem:

1. **Cria uma pasta só do teste** e dá a cada uma destas um caminho completo dentro dela, todos diferentes: `XDG_DATA_HOME`, `SAWE_BIN`, `XDG_CONFIG_HOME` e `XDG_STATE_HOME`. Para se um deles, resolvido, sair da pasta.
2. **Anota o que não pode mudar:** para onde levam `sawe` e `sawe-setup` em uso, o SHA-256 de cada arquivo da configuração e de cada domínio que ela alcança, os links, e os registros do journal.
3. **Copia a configuração sem deixar saída.** Um link, absoluto ou relativo, passa a apontar para uma cópia do destino dentro da pasta do teste. Um domínio que um perfil nomeia por caminho também é copiado, e o caminho, trocado na cópia. No fim, nenhum caminho da cópia, resolvido, sai da pasta. Se sobrar um, o roteiro para.
4. **Copia o journal** como diz o §2.2.
5. **Instala** com as quatro variáveis, `SAWE_WHEEL`, `SAWE_WHEEL_SHA256` e `SAWE_NO_SETUP=1`. O `sawe-setup --planning` roda depois, à parte, pelo caminho completo da candidata e com as mesmas variáveis.
6. **Aponta o painel** para a `sawe`, a configuração e o estado do teste, em workspaces de teste. Antes, anota as preferências do plugin, as associações de todos os workspaces, porque o Orca as apaga ao remover o plugin, e a lista "Acompanhados", que são do Orca e não da pasta. No fim, devolve-as. Desligar e remover o plugin são conferidos por último, avisados, e a versão em uso é reposta.
7. **Compara com o passo 2.** Nada mudou, salvo o que outro agente fez no journal nesse meio-tempo, que é dito: um registro a mais, ou uma operação que avançou. Um registro que some, um evento reescrito ou outra forma do journal é falha.

O `gh` e o Orca são os de verdade, e a SAWE só os lê. O roteiro é um script que mostra o que fará e pergunta antes. Ele é testado antes em pasta temporária, com um perfil que é link absoluto para fora.

### 2.2 A troca e a volta

- **A cópia do journal é um retrato inteiro:** feita pela função de cópia do SQLite (`backup`), em uma leitura só. Copiar o arquivo com `cp` pode perder o que já foi confirmado e ainda está no `-wal`. A cópia passa por `pragma integrity_check`, e o número de operações, tentativas e eventos é o mesmo visto na mesma leitura da origem.
- **Antes da troca de verdade,** os agentes que usam a SAWE param e o painel é desligado. As pendências são anotadas, e nenhuma é encerrada para facilitar. O caminho do estado é conferido antes de religar.
- **A volta de rotina** reinstala a wheel publicada da 1.4.0, pelo SHA-256, e devolve a configuração e os links (D-IE-9), depois de conferir o que mudou neles desde a cópia. **O journal em uso fica,** com tudo o que foi registrado depois.
- **A cópia do journal é para um arquivo perdido ou corrompido.** Repô-la apaga a memória do que foi registrado depois, e o GitHub e o Orca continuam com os efeitos. Ela pede outra decisão do mantenedor, com a lista do que se perde e a reconciliação.

### 2.3 Os casos da Q8

Todos os destinos ficam em uma árvore de teste, com um arquivo-sentinela em cada pasta de fora. Cada caso compara o que mudou com a lista do que podia mudar.

| Caso | Resultado esperado |
| --- | --- |
| a. 1.4.0 sem links, `sawe-setup` e depois `sawe-setup --planning` | Cada execução muda só o que a pergunta mostrou, e faz a sua cópia. A da **primeira** devolve a configuração original byte a byte; a da última, não |
| b. Domínio atual atrás de um link, com uma política que já aceita o plano, e um perfil que é link, com as duas execuções do caso a, se a primeira mudar algo | O perfil muda no arquivo real, como foi mostrado (D-IE-11). Nada muda no domínio. A volta, com os comandos da última execução e depois os da primeira, devolve os bytes e os links |
| c. Domínio de antes da 1.4.0 atrás da pasta `domains` que é link; e, à parte, um arquivo do domínio que falta ali | Para e diz o caminho. Nada é escrito nem apagado, e a configuração de antes continua a ser lida (D-IE-10) |
| d. Uma política que recusa uma consulta acrescentada | Para e diz qual. Nada é escrito (D-IE-7) |
| e. Perfil sem `coordinator` ou `panel`; sem `consumers`; com `planning: null` | Sem a opção, nada muda. Com ela, quem foi retirado não volta. Entram só o `planner`, se não houver, e o catálogo, se nenhum foi escolhido: `null` é não ter escolhido (D-IE-4) |
| f. Uma operação e um evento registrados pela 1.5.0, e depois a volta do §2.2 | A 1.4.0 lê os registros de antes e os novos |
| g. Um registro confirmado que ainda está no `-wal` quando a cópia é feita | Está na cópia |

Enquanto só se consulta, os registros do journal ficam iguais. Os arquivos `-wal` e `-shm` são do SQLite e podem mudar sem que nada tenha sido escrito.

### 2.4 O par qualificado

| O que | Valor |
| --- | --- |
| Commit da wheel | `b6b916d3475e82664d7d993ae239377c0d8cc86f`, o do merge da #216 |
| SHA-256 da wheel | `2805be1f7a2f1a84ec78a0b9084d2dfc10bb6d49bd1d2d7236f2c9d810e93e9e` |
| CTK, pela lista que vai na wheel | `a11ydevs-ctk` 0.3.0, SHA-256 `52ed0565cb0c119a14bdd0125c664a881507809c3d5c5831e71bfdbce66723d1` |
| Commit do painel | `f9a6cbce7f4c94db98d9d0d571c2287306ed30b6`, a `main` com a [PR 18](https://github.com/A11yDevs/sawe-orca-plugin/pull/18), versão 0.2.0. O que o painel executa (`src/`, `orca-plugin.json` e `package.json`) é igual ao de `845010a`, em que foi conferido |

**O painel desse par não segue.** O aceite isolado, em 01/01/2027, no macOS, achou que "Ver o plano" falha sempre em um trabalho associado pela issue (D-P4-20), e que "Acompanhados" conta como em andamento uma operação que terminou (D-P2-16). O mantenedor parou o teste ali. A correção tem [prompt](prompt-painel-correcao.md) e está na [PR 19 do painel](https://github.com/A11yDevs/sawe-orca-plugin/pull/19). A wheel continua a mesma, e o aceite é refeito no commit novo (D-P7-2).

**A rodada, em `f9a6cbc`: não aceito.** Das 42 conferências, 25 passaram, uma falhou, a P14, pelo plano da issue, e 16 não foram testadas: as que pedem o mantenedor, deixadas para o painel corrigido; as que dependem de um fato que não aconteceu (P3 a P6 e P18); a P16, sem ver a página aberta; e religar o plugin, que pede outra aprovação no Orca. A instalação em uso ficou igual: comandos, configuração e journal. Ninguém além do agente respondeu às conferências. Visto também: **retirar o plugin apaga no Orca as associações dele,** que foram refeitas pelo que estava anotado.

**Conferido em `69613dd`, o topo da PR 19, com a mesma wheel.** Q10: 207 testes do painel, nenhum pulado; os 7 de contrato com a 1.4.0 publicada; a página; e as respostas gravadas, refeitas, são as do repositório. Q11 e Q12: o arquivo com a lista de consultas, o dos endereços e comandos e o dos sinais não mudaram desde `845010a`, e os resultados da tabela valem. **O commit da nova rodada é `42005b112f818277bbaeb1b17b6954f2bc208355`,** a `main` do painel com as PRs [19](https://github.com/A11yDevs/sawe-orca-plugin/pull/19) e [20](https://github.com/A11yDevs/sawe-orca-plugin/pull/20). De `69613dd` até ele só mudaram o roteiro do aceite e uma frase do `isolated.py`, e a conferência continua valendo.

**A segunda rodada, em `42005b1`: incompleto, sem nenhuma falha.** Das 42 conferências, 37 passaram e 5 não foram testadas. O plano respondeu em um trabalho associado pela issue e em outro pela PR. O mantenedor conferiu teclado, zoom, temas, VoiceOver, cópia, endereço e a perda da rede; o script e o agente, o resto. A instalação em uso ficou igual: comandos, configuração e journal. O relato, com quem conferiu cada passo, está no [aceite do painel](https://github.com/A11yDevs/sawe-orca-plugin/blob/main/docs/aceite.md).

**As cinco que faltam** são P3 a P6 e P18: um agente que termina, um que para em um bloqueio, um à espera de resposta, uma operação em andamento e uma mudança desde a última vez. Elas pedem trabalho de verdade, e o ambiente isolado não o tem. Como a D-P7-4 só pede a instalação depois de uma parte isolada inteira, seguir com elas para o caso real é decisão do mantenedor. **Ele decidiu em 01/01/2027: instalar e vê-las no caso real.** Até lá, a parte da R7-04 que depende delas não está demonstrada no Orca real.

**Instalado de verdade (passo 7), em 01/01/2027,** com o mesmo par e a autorização do mantenedor. Antes foram guardados a configuração, um retrato íntegro do journal e a wheel da 1.4.0. Depois da SAWE e do painel, a configuração e o journal estavam iguais; o mantenedor viu a lista do `sawe-setup --planning` e a aprovou, e mudaram só os perfis e a linha da política que aceita `workflow.plan.check@1`. `host.diagnose@1` e `host.doctor@1` passaram. No painel, com os dados em uso, passaram I3, I4, N2, 1 a 4, P7, P13 e P14, conferidas pelo agente.

**O caso real (passo 8)** terminou no mesmo dia, com este par e sem defeito que o parasse ([relato](caso-real.md)). Nele passaram P3, P6 e P18. P4 e P5 continuam não demonstradas no Orca real.

Conferido em 01/01/2027, em Linux x86_64 com Python 3.13:

| ID | Resultado |
| --- | --- |
| Q1 | Três builds, um SHA-256, com `setuptools` 84.2.1 |
| Q2 | 5 de 5 |
| Q3 | Código 0: 19 nomes pedidos, 34 comandos recusados, nenhum errado |
| Q4 | 4.325 passaram, nenhuma falha, 162 pulados. Os pulados não provam nada aqui: os 61 da compatibilidade são a Q5, os do TLC rodam no `formal` da Q7, os do planejador externo (`SAWE_FAST_DOWNWARD`) ficam fora da CI exigida, um pede o validador do ACP instalado, e um não vale para quem é root |
| Q5 | 64 de 64, com esta wheel e a da 1.4.0 publicada, conferida pelo SHA-256 |
| Q6 | Em pasta temporária: instala em conta limpa e sobre a 1.4.0; com o hash errado, para e nenhum arquivo muda; ao lado de uma 1.4.0, nenhum arquivo nem link dela muda |
| Q7 | Verde no commit: testes em 3.11 a 3.14, pacote, `formal` e Compatibility |
| Q8 | Os sete casos do §2.3, com a wheel da 1.4.0 publicada: a. a primeira cópia devolve os bytes, e a 1.4.0 volta a responder; b. só o perfil muda, no arquivo real, e os comandos devolvem bytes e links; c. para, diz o caminho e nada muda, também com um arquivo que falta; d. para, diz a consulta e nada muda; e. nas três formas, nada muda sem a opção, e com ela `coordinator` e `panel` não voltam; f. a 1.4.0 diz os registros de antes como dizia e os da 1.5.0 como ela os diz, nos dois domínios; g. a cópia tem o registro que só estava no `-wal`, e a do arquivo sozinho não tem. Limite: em f, o Orca e o GitHub são simulados |
| Q9 | Pelos testes da suíte, contra a wheel, nos dois domínios: recusa por um fato, com o passo e o fato; base desatualizada, com a informada e a atual; desconhecido que não vira falso; e `predicted_only`. As seis respostas aparecem, e o journal não muda |
| Q13 | 252 passaram e nenhum foi pulado, com `SAWE_REQUIRE_OPA=1`, contra a wheel; e a Q3 |
| Q10 | No painel em `845010a`: com a wheel candidata, 202 passaram e nenhum foi pulado; com a 1.4.0 publicada, os 7 testes de contrato, e o que falta é dito como "não sei"; a página passa; as respostas gravadas, refeitas com a wheel, são as do repositório |
| Q11 | A lista fixa tem oito consultas, e um nome fora dela é recusado antes de qualquer processo: `workflow.register@1`, `workflow.track@1` e `workflow.plan.check@1` foram tentados. Os testes conferem a lista, o texto de terceiros e os endereços |
| Q12 | No caso de uma PR à espera de reavaliação, com o GitHub simulado, uma amostra por linha, na wheel e na 1.4.0. Chamadas ao `gh`: contexto, 5 e 5; contexto com etapas, as mesmas 5; plano, 10 e 10; avaliação de plano, 10, sem comparação. Nenhuma ao Orca. Uma em cada 5 chamadas usa paginação, e o número de requisições HTTP depende do tamanho da PR: não foi medido. A sessão de uma hora da P2, com 12 trabalhos, no pior caso simulado faz 64 leituras e 320 chamadas, estimadas em 5 por leitura, para um limite de 500 |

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

**Limites conhecidos,** ditos no relato e nas notas: com duas janelas, o Orca informa às duas o mesmo workspace (OR-9); workspaces em outra máquina estão fora da 1.5; e, se o perfil não planeja, o painel não sabe dizer que é por isso (D-P4-9). Em um workspace sem associação, o painel pode dizer "Há uma operação pendente neste lugar" de uma operação que terminou sem prova e que outra já substituiu: `workflow.status@1` a lista assim, e só `workflow.context@1` diz da substituição. É igual na 1.4.0.

**O que não se fizer é "não testado",** e não é limite nem aprovação. Os estados `blocked` e `waiting` de um agente são conferidos aqui, como a P2 diz. Se não aparecerem, a parte da R7-04 que depende deles fica "não demonstrada" no Orca real, ao lado da prova com o Orca simulado, e publicar assim é decisão do mantenedor.

## 4. Caso real

O [roteiro](roteiro-caso-real.md) segue o [da 1.4.0](../1.4.0/piloto.md) e o [§7 do plano](plano.md#7-o-caso-real): uma issue que já seria feita, escolhida pelo mantenedor, sem achado provocado. O relato acrescenta:

- cada sequência proposta, quem propôs, a resposta e se ela mudou uma decisão;
- o que o planejador e o coordenador consultaram, cada um pelo seu consumidor (D-P7-6);
- o que foi visto primeiro no painel e o que pediu a CLI;
- comandos, intervenções e tempo até achar um impedimento, só quando medidos;
- o que o SAWE deixou como desconhecido.

Números, identificadores e conteúdo do journal ficam fora: o repositório é público.

## 5. Ordem até a release

| Passo | Quem |
| --- | --- |
| 1. Mesclar as pilhas do SAWE e do painel | Mantenedor |
| 2. No SAWE, a PR da candidata: a versão `1.5.0`, o rascunho das notas e o que mais for no pacote | Developer; Architect revisa; mantenedor mescla |
| 3. Construir a wheel do commit desse merge, com Q1 e Q2, e registrar o SHA-256 | Architect |
| 4. No painel, a PR da `0.2.0`, com as respostas refeitas por essa wheel (D-P7-3) | Developer; Architect revisa; mantenedor mescla |
| 5. Qualificar o par, com o resto do §2, e registrar aqui os dois commits e o resultado de cada Q | Architect |
| 6. Aceite isolado (§2.1) | Mantenedor autoriza; agente no que puder, mantenedor no resto |
| 7. Instalar no Mac (§2.2), conferir com `host.diagnose@1` e `host.doctor@1`, e repetir o aceite que depende da configuração em uso | Mantenedor autoriza |
| 8. Caso real | Coordenador e mantenedor |
| 9. PR com o relato, as notas finais e o quadro das R7 | Architect; mantenedor mescla |
| 10. Publicar a `v1.5.0` e a `v0.2.0`, nos commits qualificados, com a wheel aceita, conferida pelo SHA-256 e não construída de novo | Mantenedor autoriza |
| 11. PR que faz o `install.sh` instalar a wheel publicada, e a do README do painel | Architect; mantenedor mescla |

Os passos 2 a 5 não tocam no Mac. A PR do passo 2 pode ser preparada na pilha, mas a wheel que vale é construída depois do merge dela.

## 6. O que as notas têm de dizer

- O que é novo: avaliar um plano de fora, as etapas, os endereços, o diagnóstico sem perfil e o painel 0.2.0. Uma sequência válida não é autorização, e um efeito previsto não é fato.
- O planejamento não liga sozinho em quem já instalou: `sawe-setup --planning`. Uma política que a pessoa mudou não é trocada.
- Voltar para a 1.4.0 pede a cópia da configuração feita pela primeira execução da 1.5.0, e, com links, os comandos que cada execução do `sawe-setup` mostrou, da última para a primeira (D-IE-9). O que a 1.4.0 recusa é o nome `workflow.plan.check@1`, e não o planejamento. O journal serve às duas, e a volta não o troca pela cópia (§2.2).
- **O painel pede uma permissão nova,** `agent:read`, que a pessoa aprova ao atualizar. Serve só para saber em que workspace um agente parou, e assim quando ler de novo. Ela permite mais do que o painel usa: o título e o texto da sessão não são lidos. Sem ela, ou em um Orca que não a ofereça, o painel perde esse sinal e diz isso na Ajuda, se o aceite o confirmar.
- O SAWE funciona sem o painel.
- **`workflow.plan@1` e `workflow.plan.check@1` só aceitam a PR,** como na 1.4.0. Com o número de uma issue, a resposta é `REQUEST_FAILED`, que não diz isso.
- **Defeito da 1.4.0 corrigido aqui:** com a pasta `domains` como link, e um domínio de antes da 1.4.0 nela, o `sawe-setup` apagava a pasta desse domínio no lugar para onde o link aponta, depois de fazer a cópia de segurança. Não houve 1.4.1.
- O nome `now.stages` é do núcleo. Um domínio de terceiro que já o use deve mudar o dele (D-ET-13).
- O MCP continua fora, com o motivo (D-SEP7-07), e o painel não escreve (D-SEP7-06).
- O que foi demonstrado, o que não foi e os limites do §3.

## 7. Critérios de saída

A tabela diz a prova exigida. O passo 9 a repete com o resultado de cada uma, o repositório, o commit, o artefato e o caso ou teste, e um destes estados: **demonstrado**, **não demonstrado**, **não aplicável** ou **dispensado pelo mantenedor**, este só com a decisão registrada. "Não testado" e "pulado" são "não demonstrado".

| Critério | Prova exigida |
| --- | --- |
| R7-01 | [Plano, §5](plano.md#5-decisões), e a tag `v1.4.0` sem código da 1.5 |
| R7-02 | Q9 |
| R7-03 | Caso real, com o uso do contrato pelos dois papéis (D-P7-6); os [exemplos por papel](parecer-p0.md#4-quem-consulta-o-quê) com a lista mínima; e a recusa fora da lista, em Q13 |
| R7-04 | Q10, Q11 e cada item do §3 no Orca real |
| R7-05 | D-SEP7-07 |
| R7-06 | Q1 a Q8; **as mutações focais** de cada lote, pelo relatório da PR dele, e de novo as do que mudar depois na candidata; os dois commits, os SHA-256 da wheel e do CTK; e o §6 |
| R7-07 | §4, com a ressalva da D-P7-7 se o par mudou no meio |
| R7-08 | Q13; Q9, para a avaliação de plano sem efeito; Q11, para o painel; e Q8, para o journal |

Um critério sem prova fica aberto, e só o mantenedor decide publicar com ressalva.

### 7.1 O resultado

O par é o do [§2.4](#24-o-par-qualificado): a SAWE em `b6b916d` e o painel em `42005b1`.

| Critério | Estado | Onde está a prova, e o que falta |
| --- | --- | --- |
| R7-01 | Demonstrado | SEP-0007 ratificada, decisões de cada lote ratificadas nos merges, e a `v1.4.0` publicada de `0b61578`, sem código da 1.5 |
| R7-02 | Demonstrado | Q9, nos dois domínios |
| R7-03 | **Demonstrado em parte** | Os dois consumidores usaram o contrato no [caso real](caso-real.md), e uma resposta mudou um despacho. Mas o coordenador fez as consultas dos dois: não houve agente planejador. Os exemplos por papel e a recusa fora da lista estão no parecer e em Q13 |
| R7-04 | **Demonstrado em parte** | Q10, Q11 e 40 das 42 conferências no Orca real. Não demonstrado ali: um agente `blocked` (P4) e um `waiting` (P5), provados só com o Orca simulado |
| R7-05 | Demonstrado | D-SEP7-07 |
| R7-06 | Demonstrado | Q1 a Q8, as mutações focais na PR de cada lote, os dois commits, os SHA-256 e as [notas](../../releases/1.5.0.md) |
| R7-07 | Demonstrado | O [relato](caso-real.md), com o mesmo par do começo ao fim |
| R7-08 | Demonstrado | Q13, Q9, Q11 e Q8; e, no aceite, o journal em uso ficou igual |

### 7.2 A publicação

**O mantenedor aceitou publicar com as duas partes não demonstradas,** da R7-03 e da R7-04, em 01/01/2027. Elas continuam não demonstradas, e as notas dizem quais são.

| O quê | Valor |
| --- | --- |
| SAWE | `v1.5.0`, sobre `b6b916d`, com a wheel aceita e o arquivo do SHA-256 dela. A wheel baixada da release tem `2805be1f7a2f1a84ec78a0b9084d2dfc10bb6d49bd1d2d7236f2c9d810e93e9e` |
| Painel | `v0.2.0`, sobre `85613ba`: o plugin é o de `42005b1`, e depois dele só mudaram o README e o registro do aceite |
| Instalador | O `install.sh` com o endereço e o SHA-256 da release, rodado em Linux em uma pasta vazia: baixou, instalou, respondeu `1.5.0` e foi retirado |
