# 1.6.0: plano

**Data:** 02/01/2027. **Destinatário:** mantenedor. **Estado:** proposto. Base e medidas no [parecer P0](parecer-p0.md); decisões na [SEP-0008](../../architecture/sep/sep-0008-extensibilidade-declarativa.md). O andamento ficará no épico, cujo texto está em [epico.md](epico.md).

O desenvolvimento é conduzido pelo mantenedor, com Orca e SAWE, por agentes que não participaram desta proposta (§2). Cada lote é uma PR, com especificação e prompt próprios, escritos pelo Architect do lote quando o anterior terminar. Só a P1 está especificada: as outras dependem do que ela mostrar.

## 1. Lotes

| Lote | Onde | Entrega | Depende de | Pronto quando |
| --- | --- | --- | --- | --- |
| **P0** | SAWE | Esta documentação | — | Ratificada |
| **P1** | SAWE | Preset registrado, perfil que deriva dele, resolução em um só lugar, três presets ([especificação](especificacao-p1.md), [prompt](prompt-p1.md)) | P0 | PR-01 a PR-14 |
| **P2** | SAWE | Identidade em quatro partes; base do plano; operação com a identidade e as regras do registro; conferência antes de gravar | P1 | Os dois defeitos do [parecer](parecer-p0.md#dois-defeitos-de-hoje-que-a-160-precisa-fechar) viram teste e deixam de ocorrer, e a [condição de promoção](#condição-de-promoção-da-p2) é cumprida |
| **P3** | SAWE | Definição do workflow; vínculos conferidos; `profile.show@1` com a configuração; consulta neutra de presets; código e lugar no diagnóstico | P2 | Os dois domínios respondem pelo contrato, e uma tabela cobre os vínculos errados |
| **P4** | SAWE | `sawe-setup`: criar com preset, migrar, recusar com operação aberta; `SKILL.md` e perfis distribuídos | P2; a parte do consumidor do painel, P3 | Instalação limpa e uma 1.5.0 alterada, em pasta isolada, com volta |
| **UX-1** | Painel | Viabilidade e especificação visual; catálogo e configuração em vigor | P3 em `main` | UX-01, UX-03, UX-07 a UX-09 |
| **UX-2** | Painel | Definição, diagnóstico com orientação, mudança de configuração junto da execução | UX-1 | UX-02, UX-04, UX-05, UX-10, UX-11 |
| **UX-3** | Painel | Acessibilidade, contrato contra a candidata, roteiro do aceite isolado | UX-2 e P4 | UX-06 e regressões da 0.2.0 |
| **P5** | Todos | Candidata, aceite no Orca, caso real, notas, publicação | Todos | R8-01 a R8-10 |

**Caminho crítico:** P1, P2, P3, UX-1, UX-2, UX-3, P5.

**Em paralelo:** só a P4 com a UX-1 e a UX-2, porque estão em repositórios diferentes. A P4 mexe em `setup.py`; a P2 e a P3, em `capabilities.py`, `planning_basis.py` e nos dois runtimes: não se sobrepõem entre si sem conflito. Uma PR por vez nos mesmos arquivos.

**Se for preciso cortar,** corte dentro da UX-2, e não a P2. Dispensar o painel é decisão sua, registrada.

### O que cada especificação futura precisa responder

- **P2:** protótipo descartável da D-SEP8-07 primeiro, com troca de perfil e de pacote e com o journal reaberto. Depois:
  - a matriz da base do plano: entrada material, quem a usa, digest que já existe, lacuna e teste;
  - onde as regras do registro ficam no `expectation`, sem formato paralelo, e como a resposta diz "configuração mudou";
  - a saída de cada tipo de retenção. Outra tentativa solta a falta de prova do objetivo; **não suponha que `resolved_by_substitute` baste** para uma violação de método;
  - as operações antigas: quantas passam a prender, e se uma configuração vista pela 1.6.0 pode servir de referência datada, sem ser atribuída ao registro;
  - a conferência imediatamente antes de gravar, a janela que sobra, também por edição externa de arquivo, e o que acontece nela;
  - o que a 1.5.0 faz com esse journal: ler e operar são perguntas separadas.
- **P3:** a forma da definição, do núcleo, com as dispensas por nome; o que de um valor pode sair a um consumidor, como caminhos do validador; o nome da consulta neutra. Um vínculo por linha na tabela: ação sem propósito no perfil, propósito de papel ausente, contrato sem regra, capacidade fora do domínio ou da política.
- **P4:** a opção nova do `sawe-setup`; como editar um perfil com comentários sem os apagar, ou recusar; a comparação por identidade antes e depois; a recusa com operação aberta ou antiga, e o aviso com operação terminada e presa; os limites da volta, com a cópia do perfil e sem apresentar um journal antigo como o estado real.
- **UX-1:** quando pedir a configuração, sem consulta a mais por sinal; como dizer "associar não é ativar"; o pin novo do SAWE e as respostas gravadas.

## 2. Execução com Orca e SAWE

### Quem conduz

O Architect que escreveu esta proposta termina a contribuição dele com esta documentação. Daqui em diante, o mantenedor e os agentes que ele escolher conduzem tudo no Orca. **A fonte de verdade é o que está versionado no GitHub:** nada depende de uma sessão, de memória, de conversa, de um modelo ou de um arquivo temporário do autor.

| Papel | Faz |
| --- | --- |
| Mantenedor | Autoriza cada lote, decide merge, dispensa e publicação |
| Coordinator | Organiza e despacha pelo Orca, com o SAWE mostrando o estado e as recomendações |
| Planner | Participa quando o workflow pede |
| Architect | Especifica o lote, com a evidência do anterior, e confere as decisões de arquitetura |
| Developer | Implementa uma PR especificada |
| Reviewer | Revisa com independência e relata achados. Não é quem especificou nem quem implementou aquele lote |

São papéis do processo, e não do produto: o SAWE não os despacha nem lhes dá permissão. O [AGENTS.md](../../../AGENTS.md#roles) dá a revisão de cada PR ao Architect; neste épico ela é também de um Reviewer independente, com mutações próprias.

### Como um lote passa de mão

Um agente novo lê, nesta ordem: o AGENTS.md, a issue do lote, a SEP-0008, a especificação na versão que a issue fixa, e a PR com a sua evidência. Isso tem de bastar.

- **A issue do lote** traz: link da especificação por commit, objetivo, escopo, pré-requisitos, critérios com id, gates, evidência esperada, restrições e próximo passo.
- **A PR** traz: HEAD, o que foi verificado e o que não foi, desvios, limites e próximo passo.
- **A especificação de um lote futuro** é escrita no Orca, depois do anterior. Só a P1 está pronta.
- **Uma retomada é demonstrada uma vez,** de preferência na P1: um agente que não participou do trabalho diz, só por esses artefatos, onde o lote está, com que evidência e qual é o próximo passo. O resultado fica na PR. Não se repete em cada lote.

Uma issue por lote; para a P1, o texto está no [épico](epico.md#issue-da-p1). O merge é do mantenedor e ratifica as decisões do lote.

### Duas trilhas

| | Estável | Experimental |
| --- | --- | --- |
| O que é | SAWE 1.5.0 e painel 0.2.0, ou as versões estáveis instaladas e conferidas | O HEAD de um lote e, depois, o painel compatível |
| Para quê | Coordenar o épico, do começo ao fim | Experimentar cada incremento |
| Configuração, perfis, políticas, journal, artefatos, caches, workspace | Os de uso | Próprios, com dados de teste |

- **Nunca se instala uma candidata sobre a estável antes do aceite isolado da P5.** As duas não compartilham um journal gravável. Um journal copiado serve só para leitura e teste.
- **Isolar o SAWE não isola o GitHub.** Antes de qualquer registro ou operação, confira o repositório e o alvo: têm de ser de teste. Um perfil à parte não impede um efeito em um repositório real.
- **Primeiro a viabilidade no Orca.** Antes do primeiro experimento com o painel, um agente verifica como o Orca instalado resolve plugin, CLI, ambiente e workspace. Não se supõe que ele aceite duas instalações ao mesmo tempo. O que já existe é serial: o [aceite isolado](https://github.com/A11yDevs/sawe-orca-plugin/blob/main/docs/aceite.md#o-aceite-isolado) do painel usa cópias e fecha o Orca, e remover o plugin apaga as associações dele.
- **Se não houver isolamento simultâneo,** o teste é serial ou em ambiente separado, em uma pausa da coordenação e com a estável reposta e conferida: versões, configuração, preferências e associações. Se nem isso der, pare e leve ao mantenedor.
- **Cada sessão experimental registra:** HEAD e versão do SAWE, pin do CTK, commit do painel, versão do Orca, perfil, identidade do journal de teste, resultado esperado e observado. Sem segredo, caminho pessoal ou conteúdo de journal real.
- **Quem autoriza** o que mexe no Orca do mantenedor é ele.

### O que experimentar em cada lote

Ao terminar um incremento utilizável, a PR traz um roteiro curto, que se possa repetir. Ele **não é gate:** se não foi executado, a PR diz "não executado". Não se espera uma tela para aceitar a P1, a P2 ou a P3.

| Lote | Experimento | Evidência, se executado |
| --- | --- | --- |
| P1 | Pela CLI: resolver presets, comparar com o perfil equivalente, recusar um valor em ponto fechado | Comando, entrada sem dado privado, resultado e versão |
| P2 | Em fixture: trocar a configuração, reavaliar um plano, ver retenções novas e antigas, mudar a configuração no meio de um registro | Resultado das tabelas do §3, sem efeito externo |
| P3 | Pela CLI: definição, presets, configuração e diagnóstico | Um caso positivo, uma recusa e um desconhecido |
| P4 | Criar e migrar um perfil, recusar, interromper, repetir e voltar | Antes e depois, a cópia e os limites da volta |
| UX-1 | No Orca isolado: navegar o catálogo e reconhecer a configuração em vigor | Roteiro e observações, com associar distinto de ativar |
| UX-2 | No Orca isolado: definição, diagnóstico, mudança e execução; trocar de contexto | CLI e painel iguais; vazio, erro e desconhecido distintos |
| UX-3 | Teclado, VoiceOver, zoom de 200%, temas, painel estreito e regressões | Lista de conferência, com o que não rodou |
| P5 | A candidata exata: instalar, atualizar, voltar e o caso real | R8-01 a R8-10 |

O painel segue o §7 da SEP-0008: só leitura, sem ativar preset, sem consulta por intervalo e sem grafo.

**Nada disso substitui a P5.** O aceite da candidata, a R8-07 e a R8-09 continuam obrigatórios, e só o mantenedor os dispensa, por escrito. O desenvolvimento da 1.6.0 não é o caso real da R8-09: aquele usa a candidata, em outra issue.

## 3. Qualificação

Cada lote traz requisitos com id, tabela escrita à parte do código, mutações focais, testes negativos e a medida do que mudou.

| Situação | Resultado exigido | Lote |
| --- | --- | --- |
| Preset ausente, repetido, de outro domínio, fora da forma ou grande demais | Recusa com código | P1 |
| Ponto fechado, chave desconhecida, módulo, comando, tipo errado, parâmetro ausente | Recusa, sem chamada externa | P1 |
| Só comentário, espaço ou ordem | Mesma identidade | P2 |
| Uma parte muda | Muda essa parte e o conjunto, e nenhuma outra | P2 |
| Plano e operação diante de uma mudança | As duas tabelas abaixo | P2 |
| Perfil trocado durante a consulta | Resposta da configuração lida | P2 |
| Vínculo errado entre ação, propósito, papel, contrato, capacidade e política | Inconsistência com código e lugar | P3 |
| Previsão, leitura ausente ou busca limitada | Nunca fato, falso ou impossível | P3, UX-2 |
| `sawe-setup` interrompido, repetido, com personalização ou com operação aberta | Estado anterior, nada a mudar, aviso ou recusa | P4 |
| Lista mostrada como dependência; previsão como feita; plano satisfeito como workflow terminado | O teste do painel cai | UX-2 |
| Painel com chamada que grava, leitura de journal, HTML da resposta ou comando montado com ela | O teste cai | UX-1 |
| SAWE antigo, capacidade ausente, leitura parcial, contexto trocado, base velha | Cada um com o seu estado, nunca vazio como êxito | UX-2 |

### Base do plano (P2)

Uma alteração por vez. Cada linha tem oráculo à parte do código e uma mutação que retira a dependência.

| ID | Alteração | Resultado |
| --- | --- | --- |
| BAS-a | Comentário, espaço, ordem de chaves, ou preset de origem com a mesma configuração efetiva | Identidade e base iguais |
| BAS-b | Regra de etapa, dispensa ou objetivo que muda o planejamento | Base diferente; plano anterior `stale` |
| BAS-c | Catálogo, transição ou outro componente material, com o perfil igual | Base diferente; plano anterior `stale` |
| BAS-d | Só política ou consumidores, sem efeito no modelo | Muda só essa parte; base igual; a política de agora decide a consulta |
| BAS-e | Configuração mudada entre o julgamento e a gravação | Nada gravado; diagnóstico e nova consulta |

### Operações e retenções (P2; a parte do `sawe-setup`, P4)

| ID | Situação | Resultado |
| --- | --- | --- |
| RET-a | Registro sob regra estrita; regra de agora permissiva | Continua presa |
| RET-b | Registro sob regra permissiva; regra de agora estrita e não satisfeita | Presa pela regra de agora |
| RET-c | Outra tentativa, posterior e qualificada, do mesmo pedido, com o objetivo e todos os efeitos provados | Solta só a falta de prova do objetivo |
| RET-d | A mesma, e a primeira tem violação de método | A violação continua visível e prendendo pela sua regra |
| RET-e | Evidência da outra insuficiente, retirada ou contestada, vínculo errado ou ordem desconhecida | Não supera; se já superava, a retenção volta |
| RET-f | Executor talvez rodando, ou efeito incerto | Prende; nada é repetido |
| RET-g | Registrar ou acompanhar outra tentativa com a primeira presa | Possível, sem bloqueio circular nem autorização a mais |
| RET-h | Condição da superação afrouxada depois, inclusive `resolved_by_substitute` acrescentado ao perfil | Não solta |
| RET-i | Journal copiado, arquivo restaurado, pacote trocado ou journal reaberto | Nada é liberado; registros iguais byte a byte |
| LEG-a | Operação sem identidade, presa por regra estrita; regra permissiva depois | Continua presa, com o motivo dito |
| LEG-b | O mesmo, por edição à mão, outro perfil ou outro componente | Continua presa |
| LEG-c | Operação sem identidade, provada e com os requisitos satisfeitos | Não prende; nenhum bloqueio geral |
| LEG-d | Origem, executor ou efeito desconhecido | Nunca vira conclusão, liberação ou licença para repetir |
| LEG-e | Migração equivalente | Identidade efetiva igual à do perfil de antes, calculada agora; histórico intacto; nenhuma prova nova |

#### Condição de promoção da P2

O merge da P2 pede tudo isto:

1. o protótipo demonstrado, com troca de pacote e perfil e journal reaberto;
2. as duas tabelas como oráculo, com os testes negativos e as mutações focais;
3. o alcance sobre as operações antigas, medido e escrito, com as que ficam presas;
4. as consequências de voltar para a 1.5.0, com leitura do journal e operação testadas à parte.

Se uma retenção não tiver saída demonstrada, isso é escrito como impedimento, com alternativas, e o mantenedor decide antes do merge.

**Gates:** os do [AGENTS.md](../../../AGENTS.md#gates) de cada repositório. `CI` e `Compatibility` verdes; macOS só informa. O job formal roda sempre, e um modelo só muda se a P2 mudar quando um registro é admitido; se mudar, TLC é obrigatório. Teste pulado é relatado como pulado.

**Candidata (P5):** a wheel exata, o CTK fixado e o commit do painel; instalação limpa e uma cópia de instalação 1.5.0 com perfil e política alterados; volta para a 1.5.0; segunda execução; comparação da CLI com o painel; aceite no Orca com roteiro autorizado, incluindo P4 e P5, que a 0.2.0 deixou sem demonstrar, se aparecerem sem provocação.

### Orçamento

| Medida | Limite |
| --- | --- |
| Consultas que já existem | p95 até 1,10 vez o da 1.5.0, mesma máquina |
| Configuração e lista de presets | Nenhuma chamada a GitHub ou Orca; p95 até 1,25 vez o de `workflow.status@1` |
| Resposta com a configuração e a definição | Até 16 mil bytes por preset distribuído. O protótipo deu cerca de 4 mil de definição |
| Job de testes mais lento da CI | Até 10% acima de 4 min 16 s |
| Wheel | Medir e explicar |
| Painel | Duas consultas ao mesmo tempo e até 500 chamadas ao GitHub por hora, como hoje. A configuração é pedida ao abrir ou por clique |
| Preset novo | Um arquivo de dados e o teste dele; zero linhas genéricas |

Passar de um limite pede explicação na PR. Nenhum teste ou guarda sai para caber.

## 4. Rastreio

Os ids são os da especificação recebida.

| Requisito | Lote |
| --- | --- |
| EXT-01 | P0, [§3 do parecer](parecer-p0.md#3-o-que-já-existe) |
| EXT-02 a EXT-07 | P1. Os vínculos da EXT-02 terminam na P3 |
| CFG-01 | P2 calcula; P3 mostra |
| CFG-02 a CFG-06 | P2 |
| CFG-07 | P4 |
| CFG-08 | P3 |
| WF-01, WF-02 | P1 |
| WF-03 | P1, com plano e recusa por preset; P2, com a base |
| WF-04 | P3 e UX-2 |
| WF-05 | Nenhuma transição nova (D-SEP8-13) |
| QUAL-01, QUAL-02, QUAL-05 | P3 |
| QUAL-03 | Nada novo: o protótipo não mostrou utilidade além do que o plano já responde |
| QUAL-04 | Todos |
| UX-01, UX-03, UX-07 a UX-09 | UX-1 |
| UX-02, UX-04, UX-05, UX-10, UX-11 | UX-2 |
| UX-06 | UX-3 |
| UX-C1, UX-C2 | Fora |

| Critério | Onde se demonstra |
| --- | --- |
| R8-01 | P0 e P5 |
| R8-02 | P1 |
| R8-03 | P2 e P3 |
| R8-04 | P2, e P4 no `sawe-setup` |
| R8-05 | P1 a P3 |
| R8-06 | P4 e P5 |
| R8-07 | UX-3 e P5 |
| R8-08 | Todos, e de novo na P5 |
| R8-09 | P5 |
| R8-10 | Todos, e de novo na P5 |

## 5. Riscos

| Risco | O que o reduz |
| --- | --- |
| A D-SEP8-07 deixar um trabalho preso sem saída, sobretudo por violação de método ou em operação antiga | Protótipo antes da especificação da P2; a condição de promoção, com decisão do mantenedor se não houver saída |
| Um componente mudar sem vencer o plano | A matriz da base e a BAS-c |
| O experimento contaminar a instalação que coordena | Duas trilhas, journals separados, viabilidade antes, e a estável conferida depois |
| Um experimento agir em um repositório real | Alvo conferido antes de cada registro |
| O Orca não aceitar duas instalações | Teste serial ou ambiente separado; senão, decisão do mantenedor |
| Um agente novo não ter o contexto | Issue, especificação por commit e PR suficientes; uma retomada demonstrada |
| Um leitor de perfil esquecido atender sem resolver o preset | Um só lugar de resolução, e um teste que procura os outros |
| Preset publicado mudar de conteúdo | Lista de digests por versão, conferida em teste, como a das políticas |
| A dispensa de revisão ser lida como menos rigor | A definição diz quando vale; sem prova positiva, vale o caminho estrito |
| Plano satisfeito lido como fim do trabalho | O painel mostra as etapas que faltam ao lado |
| Escopo crescer com o catálogo de software | D-SEP8-13 |
| O trabalho parar no meio de um lote | Um lote por PR, cada um útil sozinho, com o estado na issue e na PR |

## 6. Publicação

A ordem é a da 1.5.0: PR de versão e notas, wheel do commit de merge qualificada, aceite isolado, caso real, e então tag e publicação pelo mantenedor, com o painel junto. As notas dizem: o formato novo de perfil, como voltar, o que muda para uma operação presa, e que um plano da 1.5.0 vence ao atualizar.
