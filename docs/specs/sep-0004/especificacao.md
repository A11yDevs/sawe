# SEP-0004: transições declarativas e coordenação contextual

**Data:** 27/12/2026. **Autor:** agente Arquiteto. **Destinatários:** mantenedor (decisões e merge) e agente Developer (um lote por vez).

**Base:** `main@82d5a77`. **Decisões e requisitos:** [SEP-0004](../../architecture/sep/sep-0004-transicoes-declarativas.md), aceita. **Protótipo:** [`prototipo.patch`](prototipo.patch), sobre essa base; descartável, e não é código para produção. **Resumo:** [parecer](parecer.md).

## 1. Baseline

Linux, Python 3.13.18, OPA 1.23.2, quatro núcleos.

| Medida | `main@82d5a77` |
| --- | --- |
| Suíte, com OPA obrigatório | 5.247 passaram e 124 puladas, em cerca de 144 s com quatro processos. As puladas são as perguntas ao TLC, feitas à parte. Na primeira execução, 35 falharam porque o pacote não estava instalado no ambiente; repetidas com ele, passaram |
| Gate formal, com o TLC 1.7.4 | 130 passaram, em 95 s |
| Políticas | `opa check --strict` limpo; 58 de 58 testes |
| CI, `formal`, `package` e Compatibility | verdes no GitHub |

A saída da SEP-0003, com a wheel e os vinte e quatro QS, está no [§5B da especificação dela](../sep-0003/especificacao.md#5b-saída-da-sep), conferida em `451dc01`. Entre aquele commit e esta base só entrou a [#138](https://github.com/A11yDevs/sawe/pull/138). A wheel desta base não foi refeita.

## 2. Destino dos itens da #125

Parte do §5B da SEP-0003, que diz o estado na saída. Esta tabela diz para onde cada item vai com a D-SEP3-24. Nenhuma issue é fechada aqui.

| Item | Estado conferido | Destino | Depende de |
| --- | --- | --- | --- |
| [#114](https://github.com/A11yDevs/sawe/issues/114), [#115](https://github.com/A11yDevs/sawe/issues/115), [#117](https://github.com/A11yDevs/sawe/issues/117) | Em `main` (PR A), com testes. Sem uso real | Próxima release | Piloto do E5 |
| [#116](https://github.com/A11yDevs/sawe/issues/116), [#118](https://github.com/A11yDevs/sawe/issues/118) | Em `main` (PR B), fechadas. Sem uso real | Próxima release; conferir de novo na candidata | Piloto do E5 |
| [#119](https://github.com/A11yDevs/sawe/issues/119), C-01 a C-05 | Não iniciada | **PR própria, antes do E3.** Requisitos como estão no [§7.2 da 1.2.0](../1.2.0/especificacao.md#72-requisitos). Não depende da EFSM, e a EFSM não depende dela | — |
| [#120](https://github.com/A11yDevs/sawe/issues/120), C-06 a C-12 | Não iniciada | Redesenhada no §6; lote E3 | E2 e #119 |
| M-1 | **Reproduzida.** Com um texto marcado na falha do `gh` ou do Orca, `track` o grava em `operations` e em `events`. A #138 filtra credenciais reconhecíveis do texto do `gh`, e não impede a gravação. Contraria o que `current.md` diz da D-120-12 | Lote de correções, já | — |
| M-2 (a) | Atendida: nove testes falham com a mutação (§5B) | Nenhum trabalho | — |
| M-2 (b) | Aberta: a suíte passa sem o filtro em `grants settle` | Lote de correções | — |
| M-3 | Conferida à mão: a `v1.1.0` lê um journal escrito por esta base. Uma chamada não enviada aparece nela como chamada em dúvida, que é a leitura conservadora. Falta teste automático | Lote de correções, no job de Compatibility | Antes de qualquer mudança de formato |
| M-4 | Implementada no E4 | `grants publish`: uma autorização humana exata, que nunca se renova sozinha ([D-E4-1 a 5](especificacao-e4.md#2-decisões)) | Piloto |
| M-5 | A mensagem, corrigida no C0 ([#143](https://github.com/A11yDevs/sawe/pull/143)) | A recuperação desse estado não será feita sem um caso real ([D-E4-7](especificacao-e4.md#2-decisões)) | — |
| [#103](https://github.com/A11yDevs/sawe/issues/103) | Aberta | Separada. Nenhuma simulação a atende | PR real com achado bloqueante |

### Lote de correções (C0)

Uma PR pequena, independente da SEP-0004.

| ID | Exigido |
| --- | --- |
| C0-01 | O texto de uma falha do `gh`, do Orca ou de um runtime não entra em `operations`, `events` nem `attempts` por `track`. Vale para `notes`, `unread` e `integrity`. O registro guarda a fonte e um código conhecido, com o código de saída se houver; senão, `not known` |
| C0-02 | A resposta de `track` ainda mostra o texto, pela regra da D-120-12: uma linha, até 300 caracteres, pasta pessoal e credenciais trocadas |
| C0-03 | A decisão não muda: o que não foi lido continua desconhecido, e a lacuna continua gravada. Uma nota escrita pelo próprio SAWE, sem texto externo, continua como está |
| C0-04 | Um teste falha se `grants settle` mostrar uma credencial de uma falha antiga (M-2 b) |
| C0-05 | No job de Compatibility, a `v1.1.0` instalada lê um journal desta versão com uma chamada não enviada e com uma operação reaberta. Ela não concede nada a mais: não toma outra chamada nem começa outra tentativa (M-3) |
| C0-06 | A mensagem de `reopen` para uma tentativa que começou não manda reconciliar quando `reconcile` não trata o caso. Diz o que há e que não existe comando para ele (M-5) |

Mutações: gravar o texto cru em `notes`; em `unread`; em `integrity`; trocar a lacuna por "nada a ler"; tirar o filtro de `grants settle`. O que versões anteriores gravaram fica como está.

## 3. Inventário: onde o SAWE decide transições

| # | Onde | O que decide | Dono do estado | Grava? | Destino |
| --- | --- | --- | --- | --- | --- |
| T1 | `journal.py`: `_TRANSITIONS` e as guardas de cada transação | Que passagem de estado pode ser gravada, com geração, tentativa e revisão | Journal | Sim | **Fica.** Qualificado por `Kernel.tla`. Não é gerado de máquina (D-SEP4-5) |
| T2 | `journal.py`: tentativas | Início e fim de cada tentativa | Journal | Sim | Fica |
| T3 | `journal.py`: chamadas, derivadas dos eventos | Se outra chamada pode ser tomada | Journal | Sim | Fica |
| T4 | `managed.py`: `next_state` e `admitted` | Para onde uma observação ou um encerramento leva a operação | Journal | Quem chama | **Fica** ([D-E4-6](especificacao-e4.md#2-decisões)). O protótipo tem paridade, sem ganho claro (§5) |
| T5 | `reconciliation` (CLIPS, tabelas S e O) | Se o fim de uma execução pode ser gravado | Journal | Sim, na revisão | Fica. É julgamento de evidência |
| T6 | `recovery` nos dois pacotes (CLIPS C e K, e Python) | Se um recibo ou um não início está provado | Journal | Sim, com autorização humana | Fica |
| T7 | `transitions.py` e o perfil | Próximo passo da Work Unit | Fatos observados | Não | Fica. É configuração pública. Ela junta "falso" e "desconhecido" em `unmet`, e por isso não serve de interpretador |
| T8 | `guided.py`: `guards`, `decide` (tabela G) | Se o passo guiado pode ser confirmado | Fatos e journal | Não | Fica |
| **T9** | `guided.operation_commands` e `GuidedRuntime.guided_operations` | **Que comandos oferecer para uma operação aberta** | Journal e worker lido agora | Não | **Lote E2**: só a parte de `guided_operations`. É a pergunta da #120 |
| T10 | `coordination.py`, `engine.py`, `cli.Context.perform` | Observar, pedir à política, conferir de novo e agir | Journal | Sim | Fica. É o caminho do efeito |
| T11 | `sawe_orca/adapter.py`: `observe` e `_recheck` | As condições do despacho, em Rego e de novo em Python | Fontes externas | Sim | Fica: a repetição é a conferência do último ponto |
| T12 | `sawe_orca/publishing.py`: `_examined`, `_execute` | As condições de publicar, em Rego e de novo em Python | Fontes externas | Sim | Fica, pela mesma razão |
| T13 | `sawe_orca/grants.py` | O que uma pessoa autoriza, digitando `AUTORIZO` | Arquivo de autorização | Sim | Fica. Nunca é chamado por um papel |
| T14 | Catálogo PDDL, das transições do perfil | O que planejar | Fatos | Não | Fica. PDDL golden não muda |

**Duplicações.** T11 e T12 repetem de propósito e continuam. T9 repete, em condicionais, o que T4 e a publicação sabem do estado, e é a que cresce a cada caso novo. É a única que esta SEP retira agora.

**Contratos que não mudam:** a CLI e o JSON dela, os perfis, os digests, a IR, o PDDL golden, `user_version=1` do journal e as regras do arquivo `coordinator-sawe.json`.

## 4. Alternativas

Versões e licenças conferidas no PyPI em 27/12/2026. O comportamento foi testado com casos mínimos, não deduzido da documentação.

| | Duas guardas verdadeiras | Guarda desconhecida (`None`) | Guarda em texto | Onde fica o estado | Pergunta | Veredito |
| --- | --- | --- | --- | --- | --- | --- |
| [`transitions`](https://pypi.org/project/transitions/) 0.9.3, MIT, depende de `six` | A primeira vence, sem aviso | Vira recusa | Nome com ponto é importado | Em um objeto | 4 µs | Rejeitada |
| [`python-statemachine`](https://pypi.org/project/python-statemachine/) 3.2.2, MIT, sem dependências | A primeira vence, sem aviso | Vira recusa; com `not g`, **vira permissão** | Expressão com nomes | Em um objeto | 155 a 180 µs, criando a máquina | Rejeitada |
| [`sismic`](https://pypi.org/project/sismic/) 1.7.0, LGPL-3.0, três dependências | Erro | Vira recusa | **Executa Python** | No interpretador | não medido | Rejeitada |
| CLIPS, por `sawe.rules`, que já é dependência | As duas concluem; conferir é de quem usa | Nada concluído, igual a recusa, salvo regra a mais | Não | Não guarda | 1,9 ms | Possível, e pior no que importa: "falta o quê" exigiria outras regras, e o conflito só aparece na execução |
| Estender `sawe.transitions` | Lista as elegíveis | Junta com falso | Não | Não guarda | não medido | Rejeitada: muda configuração pública |
| **Interpretador nativo**, 176 linhas no protótipo | **Recusado na leitura** | **Resposta própria, com o que falta** | Não existe | Não guarda | 22 µs | **Recomendada** |

As três bibliotecas são maduras e servem ao que se propõem. O problema é de contrato: tratam desconhecido como booleano e guardam o estado, que aqui é do journal. Envolvê-las exigiria escrever o mesmo código e ainda confiar nelas.

**Custo de manter o próprio:** cerca de 170 linhas, sem dependência, com fragmento fechado. O risco é ele crescer. A D-SEP4-2 o limita: pedir hierarquia, paralelismo ou tempo reabre a escolha em vez de ampliar o interpretador.

**JSONC.** O leitor do piloto do Q2-D vive nos testes e usa `jsonschema`, que traz quatro pacotes, um deles nativo. Na execução, a conferência de forma é nativa. O esquema serve ao editor e à CI, com um teste de concordância. A guarda Q2D-10, que hoje proíbe todo `.jsonc` em `src/`, passa a permitir só `machines/*.jsonc`; `jsonschema` continua proibido na execução.

## 5. O que o protótipo mostrou

Sobre `82d5a77`: 157 casos passam, incluindo o TLC. Nenhum efeito externo, worker ou journal real.

| O que foi perguntado | Resultado |
| --- | --- |
| A máquina de encerramento responde como `managed.admitted`? | Sim, em todas as 4.608 combinações montadas |
| A máquina de acompanhamento oferece o que `guided_operations` oferece? | Sim, nas 120 combinações de estado, publicação devida, worker e validade do parecer, com os quatro comandos |
| Admissível, recusado e desconhecido | Três respostas, com a transição, os fatos que não servem ou os que faltam |
| Rego permite e a máquina não, e o contrário | Recusado nos dois |
| Falha da política, ação que ela não conhece, ação fora do papel | Recusado, sem gravar |
| A revisão muda entre julgar e gravar | Uma vez: julga de novo e grava. Duas: recusa |
| Dois atores no mesmo arquivo | Seis ordens, 32 passos: cada gravação está sobre a revisão que julgou. Sem passar a revisão, o teste acha o erro |
| Ação sensível liberada por engano no papel e na política | Recusada antes de observar |
| Outro domínio | O exemplo documental usa a mesma mediação, com máquina própria e o `track` real dele |
| Journal | Sem mudança de formato |
| Modelo da mediação no TLC | 3.284 estados, sem violação. Seis guardas retiradas, cada uma acusada pela propriedade dela. Três testemunhas de que algo é feito |
| Mutações no código e nas máquinas | 23 de 23 detectadas |

**Suíte com o protótipo.** Numa execução completa, 5.401 passaram, 125 foram puladas e 2 falharam, ambas em `test_packaging.py`, por guardas do repositório. Uma era a palavra `document` em um nome do núcleo, trocado. A outra é a Q2D-10, tratada no §4. Depois do ajuste, `test_packaging.py` e o protótipo passam juntos, 174 testes. A suíte inteira não foi repetida depois dele.

### Tempos

| Medida | Resultado | Orçamento proposto |
| --- | --- | --- |
| Uma pergunta à máquina | 22 µs | 200 µs |
| Uma pergunta à maior máquina aceita (128 transições) | 0,18 ms | 1 ms |
| Ler e conferir uma máquina | 0,45 ms | 5 ms |
| Ler a maior | 27 ms | 100 ms |
| Mediação de um registro local, sem política | 2,1 a 2,7 ms, quase tudo do journal | 10 ms |
| A mesma, com OPA em processo | 20 a 23 ms | 100 ms, sem contar rede |
| Modelo da mediação, 12 perguntas ao TLC | 14 a 17 s | 45 s a mais no job `formal` |
| Testes novos na suíte | cerca de 1 s | 10 s por lote |

São medidas de uma máquina, não garantias. `managed.admitted`, em Python direto, responde em 0,8 µs: **a máquina não é ganho de desempenho.**

### Limites, e o que isso mudou no plano

- **T4 não justifica o interpretador.** São oito transições e um módulo para trocar cerca de 35 linhas claras, e as mensagens de hoje trazem detalhes que a máquina não tem. Ela serviu de prova de paridade. Por isso o primeiro lote é T9, que só lê, e T4 fica para o E4.
- **O `track` real observa de novo e usa a própria revisão.** No caso documental, a mediação julgou uma revisão e o `track` gravou sobre outra leitura. No E3, `track` precisa aceitar a revisão esperada.
- **A política não está sob a revisão.** O TLC acha o caso em que ela muda entre a decisão e a gravação, e o caso em que o mundo externo muda. São os dois intervalos declarados no §4 da SEP.
- **A identidade do próprio Coordinator não foi observada.** A leitura da #119 acha a sessão de um worker pelo dispatch. A sessão que coordena não tem um. Até haver uma fonte, a resposta é desconhecida.
- **As regras do host foram julgadas pela função do repositório** que imita a comparação do OpenCode, e não pelo OpenCode.
- **Paridade não prova que a regra de hoje está certa.** Prova que é a mesma.

## 6. A #120 redesenhada

### 6.1 Por que haverá menos perguntas sem mais acesso

Hoje o host decide pelo texto do comando. O que não está na lista pede confirmação, e o que está passa em qualquer estado. No redesenho, o host libera **uma entrada só**, que não tem opção para efeito sensível, e nega o resto. Dentro dela, o SAWE decide pela ação já interpretada, pelo estado e pela política. A entrada não aceita `--live`, `--authorization`, `--config-dir` nem `--state-dir`: o texto não tem como pedi-los.

### 6.2 Classe de cada comando

Conferida pelo que o código faz, e não pelo nome.

| Classe | Comandos | Regra |
| --- | --- | --- |
| **Consulta** | `context`, `plan`, `step` sem `--live`, `reconcile --dry-run`, `domain`, `profile`, `doctor`, `model verify`, `status`, `check`, `operation show`, `worker permissions show`, `worker permissions check`, `worker permissions log` | Papel e política. Sem confirmação. `status`, `sawe check` e `operation show` hoje abrem o journal para escrita e criam o arquivo se ele falta: na entrada nova, usam a leitura que não cria |
| **Registro local** | `next`, `operation register`, `operation track`, `operation associate`, `reconcile` | Papel, máquina quando há operação, política e revisão. `next` entra aqui porque registra a Work Unit e as referências dela |
| **Sensível** | `dispatch`, `step --live --confirm`, `operation close`, `operation recover`, publicação, `grants`, `worker permissions apply`, `worker permissions remove`, qualquer `--live` ou `--authorization`, e mudança de perfil, política ou pasta de estado | Nunca de um papel que coordena. A resposta traz o comando para a pessoa |
| **Do Orca, só leitura** | `run-current`, `run-list`, `run-show`, `task-list`, `worker-list`, `worker-show`, `worker-read`, `dispatch-show`, `inbox`, e `check` **só com `--peek`** | Regra estática do adaptador, fora da mediação. Cada um precisa ser conferido na versão em uso antes de entrar |

**Correção à C-06:** `orca orchestration check` não é consulta. Sem `--peek`, ele entrega a mensagem mais antiga e a marca como tratada ([documentação do Orca](https://orca.dev/docs/cli/orchestration)). Liberá-lo como leitura poderia consumir o aviso de um worker.

**`reconcile`** alcança as operações pendentes de todos os perfis. Na entrada nova, ele é restrito ao perfil do papel ou recusado.

### 6.3 Destino de C-06 a C-12

| Antes | Destino | CO | Evidência exigida |
| --- | --- | --- | --- |
| C-06, grupo `coordinate` com lista de comandos | **Substituído** pelas classes do §6.2 e pelo papel no perfil | 02, 04, 05 | Tabela comando por classe, com teste de que cada consulta não muda nenhum byte do journal nem cria o arquivo |
| C-07, negações por texto | **Dividido.** No SAWE, a entrada não tem as opções, e a classe sensível é código. No host, uma regra libera a entrada, com negação de redirecionamento, encadeamento e substituição, e o resto do `sawe`, do `gh` e do Orca que grava é negado | 05, 06 | Argumentos inválidos recusados antes de ler o perfil; regras julgadas com aspas, barra e espaço dobrado; o que uma regra não vê, documentado |
| C-08, `roles.<papel>.permissions` e `--role` | **Mantido com outro conteúdo:** o papel lista ações, sem nome de host. `--role` continua sem criar autorização nem operação | 01, 02 | Perfil com ação sensível ou desconhecida é erro; um perfil sem papéis continua igual |
| C-09, `coordinate` com `commit`, `publish` ou `write` | **Mantido.** O adaptador não gera um conjunto de papel que coordena com esses grupos | 02, 05 | Erro na configuração, com teste |
| C-10, comando de host próprio em `run` | **Mudado.** Um host próprio registra a ação com a classe dela. `run` continua como regra de texto do host, fora da mediação, e não a amplia | 04, 06, 10 | Host de teste com ação própria; ação sem classe é recusada |
| C-11, arquivo de hoje continua | **Mantido.** Nada que ele nega é liberado | 09 | O teste comparativo da C-11 original |
| C-12, limites documentados | **Ampliado** com a lista do §6.5 | 06, 09 | Seção na documentação |

A D-120-10 (grupo `coordinate`) é substituída pelas D-SEP4-7 e D-SEP4-8. A D-120-11 (recusas lidas na hora, sem cópia) fica como está e vale também para a mediação: a recusa é devolvida a quem pediu e não vai ao journal.

### 6.4 Rastreio de CO-01 a CO-10

| ID | Como é atendido | Lote |
| --- | --- | --- |
| CO-01 | Papel declarado, perfil e identidade observada são campos separados. Outra identidade não grava | #119 e E3 |
| CO-02 | `operations.roles.<papel>` no perfil; o adaptador do OpenCode gera as regras. Restrição que o host não expressa é "não suportada", e nada é gerado | E3 |
| CO-03 | A máquina e o Rego recebem o mesmo estado, fatos e revisão | E3 |
| CO-04 | §6.2 | E3 |
| CO-05 | Consulta sem confirmação; sensível nunca | E3 |
| CO-06 | §6.5 | E3 |
| CO-07 | Revisão na gravação e um novo julgamento. Política e máquina são lidas a cada pedido, sem guardar decisão | E3 |
| CO-08 | Transição, identidade da máquina, fatos que não servem e que faltam. Sem texto externo | E2 e E3 |
| CO-09 | C-11 | E3 |
| CO-10 | Exemplo documental, com fatos próprios (critério de saída abaixo), e um host de teste que não expressa uma restrição | E3 |

**Critério de saída do E3 (decisão do mantenedor, 27/12/2026, na [#144](https://github.com/A11yDevs/sawe/pull/144)).** No E2, a máquina do exemplo documental decide só pelo estado, sem fatos, porque usar fatos mudaria a saída de `step`. Isso atende a E2-09 e prova o encaixe em um segundo domínio, mas não basta para o item 1 do [§7 da SEP](../../architecture/sep/sep-0004-transicoes-declarativas.md#7-conclusão), que pede dois consumidores reais. No E3, a mediação do `track` documental usa uma máquina com fatos reais do domínio, como no protótipo do §5, com guardas e casos `refused` e `unknown` próprios.

### 6.5 O que é mediado, e o que não é

| Caminho | Situação |
| --- | --- |
| Pedido pela entrada do papel | Mediado |
| Efeito sensível pela CLI de uma pessoa | Não passa pela mediação. Continua com a autorização, a política e a conferência do último ponto de hoje |
| `sawe`, `orca` ou `gh` direto, na sessão que coordena | Só as regras do host. Não é garantia |
| Um script, outro processo ou outro shell | **Fora.** Nenhuma regra os vê |
| Perfil, política ou pacote alterados por quem tem acesso à máquina | **Fora** |
| Mudança da política entre a decisão e a gravação local | Intervalo declarado |
| Mudança externa entre a última conferência e o envio | Intervalo declarado, já existente. Mitigado por conferência no último ponto, chamada única e estado incerto sem reenvio |

### 6.6 Cenários

| # | Cenário | Decisão | Evidência |
| --- | --- | --- | --- |
| 1 | Consulta permitida | Responde, sem confirmação e sem gravar | E3 |
| 2 | Registro local que o estado admite | Grava na revisão julgada | Protótipo, E3 |
| 3 | O plano sugere uma ação que o estado não admite | `NOT_ADMITTED`, com os fatos | Protótipo, E3 |
| 4 | Rego permite, máquina não | Recusa | Protótipo, E3 |
| 5 | Máquina admite, Rego não | Recusa | Protótipo, E3 |
| 6 | Estado ou fato desconhecido | `STATE_UNKNOWN`, com o que falta | Protótipo, E3 |
| 7 | Política indisponível | Recusa | Protótipo, E3 |
| 8 | Outro agente observado | Registro recusado | Protótipo, com a leitura da #119 no E3 |
| 9 | Identidade desconhecida | Sensível, nunca. Registro local, como hoje, dizendo que não se sabe | Protótipo e D-SEP4-9 |
| 10 | Autorização vence antes do envio | Não envia. Contrato atual, sem mudança | Testes de hoje, refeitos no E3 |
| 11 | Revisão ou geração muda no intervalo | Julga de novo uma vez; depois, recusa | Protótipo, TLC, E3 |
| 12 | Dois atores | Um só grava sobre cada revisão | Protótipo e intercalação no E3 |
| 13 | Envio possível, resposta perdida | `uncertain`; nada é reenviado | Kernel.tla e testes de hoje |
| 14 | Parecer pronto, autorização vencida | Nova autorização humana exata. Fora do E3 (M-4) | E4 |
| 15 | Coordinator pede `--live`, grant ou publicação | A entrada não reconhece; pelo nome da ação, `HUMAN_ONLY` | Protótipo, E3 |
| 16 | O host não expressa uma restrição | Nada é gerado; motivo dito | E3 |
| 17 | Texto externo com marcador | Fora do journal; mostrado filtrado | C0 e E3 |

## 7. Qualificação

Três evidências que não se geram uma da outra:

1. **Contrato em tabela**, escrito a partir desta especificação e dos testes existentes, com `Table` e `compare`. Para uma decisão que sai do Python, a paridade completa com o código antigo roda no lote, antes de ele sair.
2. **Modelo em TLA+** da mediação, escrito à mão a partir do §4 da SEP. Não é traduzido da máquina nem gerado pelo interpretador. Entra no job `formal` no E3, com propriedades, testemunhas e o modelo sem cada guarda.
3. **Código real:** interpretador, journal em arquivo temporário, `interleave` com dois atores, OPA real e adaptador.

O modelo não cobre: a leitura correta das fontes, defeito do SQLite, processo que morre no meio, o host e a política em si. O determinismo é provado na leitura de cada documento, por inspeção de pares de transições.

### Mutações mínimas

| # | Mutação | Lote |
| --- | --- | --- |
| 1 | Desconhecido vira verdadeiro | E2 |
| 2 | Desconhecido vira recusa | E2 |
| 3 | Documento ambíguo aceito | E2 |
| 4 | `false` igual a `0` | E2 |
| 5 | Terminal com saída | E2 |
| 6 | Digest que muda com a ordem das chaves, ou que ignora uma guarda | E2 |
| 7 | Uma transição do documento trocada; `effects` vazio ou falso aceito; `id` qualquer; valor repetido em `when`; esquema com `$` ou sem o limite de efeitos | E2 |
| 8 | Resposta da máquina ignorada | E2, E3 |
| 9 | Política ignorada, ou erro dela vira permissão | E3 |
| 10 | Gravação sem a revisão; sem novo julgamento; sem limite de repetição | E3 |
| 11 | Ação sensível liberada pelo perfil | E3 |
| 12 | Papel ignorado; outro agente aceito; desconhecido chamado de esperado | E3 |
| 13 | `next` ou `track` classificado como consulta | E3 |
| 14 | `check` do Orca sem `--peek` | E3 |
| 15 | Evidência de uma versão da máquina aceita para outra | E3 |
| 16 | Texto externo na resposta gravada | C0, E3 |

Repetir efeito incerto e usar autorização vencida já têm mutações nos contratos atuais; o E3 as refaz sem mudar o código.

## 8. Lotes

O tamanho é relativo, pelo risco.

| Lote | Conteúdo | Muda comportamento? | Tamanho | Depende de |
| --- | --- | --- | --- | --- |
| **C0** | Correções M-1, M-2 (b), M-3 e mensagem da M-5 (§2) | O que é gravado de uma falha externa, e uma mensagem | P | — |
| **#119** | C-01 a C-05, como na 1.2.0 | Campos novos em `track` e em `permissions log` | M | — |
| **E2** | Interpretador e a decisão T9 (§8.1) | Não | M | SEP-0003 concluída e SEP-0004 aceita |
| **E3a** ([especificação](especificacao-e3a.md)) | Classes, leitura que não cria o journal, `track` com revisão esperada, mediação e modelo | Uma entrada nova, sem mudar a CLI | G | E2 |
| **E3b** ([especificação](especificacao-e3b.md)) | Papel no perfil, comando `sawe-role`, regras do OpenCode, host de teste e documentação | Campo novo e opcional no perfil | M | E3a, #119 |
| **E4** ([especificação](especificacao-e4.md)) | Um comando para autorizar de novo um parecer pronto (M-4). T4 e a recuperação da M-5 não são feitas | Um comando novo, experimental | P | E3b |
| **E5** | Versão, wheel, piloto com o mantenedor e release | — | — | O escopo aceito |

C0 e E2 não tocam os mesmos arquivos. #119 e E3b tocam, e não correm juntos.

**Ajuste ao E0–E5 do despacho.** O E2 é a decisão que só lê, e não uma transição que grava. A prova com o journal foi feita no protótipo e volta no E3a, onde há gravação. Assim, o interpretador entra no ponto de menor risco.

### 8.1 Lote E2

| ID | Exigido |
| --- | --- |
| E2-01 | `sawe.machine`: leitor de JSONC estrito, conferência nativa e a pergunta, pela semântica do §3 da SEP. Sem nome de domínio, sem estado, sem arquivo escolhido por configuração, sem dependência nova |
| E2-02 | Limites: 64 KiB, 16 níveis, 32 estados, 32 eventos, 32 fatos, 16 valores por fato, 128 transições, 8 efeitos por transição. Acima deles, erro |
| E2-03 | Todo documento inválido é `MachineError`, nunca uma resposta. O erro diz o lugar e não repete um conteúdo longo |
| E2-04 | `src/sawe_orca/machines/follow.jsonc`: a decisão de `guided_operations` sobre `track`, `reconcile`, `recover` e `close`. O arquivo é nomeado no código |
| E2-05 | `guided_operations` pergunta à máquina que comandos oferecer, e as condicionais dessa decisão saem. A leitura do worker e da publicação, e os campos `awaits`, `worker` e `publication`, ficam |
| E2-06 | Desconhecido não oferece o comando, como hoje. Só entram comandos que a composição oferece; `operation close` continua a aparecer onde aparece hoje |
| E2-07 | A lista `operations` da saída JSON de `step`, quando ele está bloqueado ou é recusado, é igual byte a byte à de antes em todas as combinações da tabela. `step` é o único comando que chama `guided_operations`; conferir `next` não provaria nada. Pelo menos um caso de cada classe passa pela CLI, e não só pelo método. A comparação com o código antigo roda no lote e fica registrada na PR; no repositório fica a tabela do contrato |
| E2-08 | JSON Schema em `tests/fixtures/`, com teste de que esquema e leitor concordam na forma, em documentos válidos e inválidos, mudando uma coisa por vez. Em especial: `effects` presente tem de 1 a 8 nomes, e `[]`, `null`, `false`, `0` e `""` são erro; todo `id` segue `[A-Za-z][A-Za-z0-9._-]{0,63}`; nenhum valor se repete em `when`; o fim de um padrão no esquema é `(?![\s\S])`, porque `$` aceita uma quebra de linha |
| E2-09 | Um segundo domínio: o exemplo documental decide com uma máquina própria se oferece `operation track`, sem mudar `sawe`. Se isso exigir mudar o contrato do exemplo, parar e dizer |
| E2-10 | A Q2D-10 passa a permitir só `machines/*.jsonc`; o empacotamento os inclui; a wheel instalada lê a máquina. `jsonschema` continua fora da execução |
| E2-11 | O journal, os perfis, a superfície pública, o PDDL golden e as políticas não mudam. `sawe.machine` não entra na superfície pública |
| E2-12 | `current.md` descreve o interpretador e o dono da decisão. Os tempos do §5 são medidos de novo |

**Migração:** nenhum dado muda. **Volta:** desfazer a PR. **Quando parar:** uma combinação em que a saída antiga não cabe na máquina; necessidade de precedência, negação ou número; qualquer mudança de saída.

**Fora do E2:** mediação, Rego, papel no perfil, OpenCode, T4, journal, TLA+ novo, correções do C0.

## 9. Gates

Os do `AGENTS.md`, mais:

- `CI`, com `formal` e `package`, e Compatibility verdes no commit exato, no Linux. O macOS é informativo;
- perguntas ao TLC feitas de fato, com versão e digest fixos. Pulada não é aprovada;
- cada mutação do lote com o teste que a detectou;
- os orçamentos do §5;
- na saída da SEP, a wheel do commit integrado pelos [scripts de release](../README.md#qualificação-da-wheel) e o piloto do mantenedor.

## 10. Fora de escopo

Formato público de máquina, máquina em perfil, migração do journal, renovação de autorização, despacho por bot, suporte real a outro host, Z3, sandbox, e a versão da próxima release.
