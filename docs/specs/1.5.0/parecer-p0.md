# 1.5.0: parecer P0

**Data:** 31/12/2026. **Destinatário:** mantenedor. **Base:** SAWE `main@db607e7` (a candidata 1.4.0 saiu deste commit; a 1.4.0 ainda não foi publicada), CTK `0.3.0` (`main@3ee883e`), painel `v0.1.0` (`17a2876`; `main@3603d57`).
**Como foi feito:** leitura do código e da documentação, e protótipos em pastas isoladas, com OPA real e GitHub e Orca simulados. Nenhum efeito real, nada na máquina do mantenedor, nenhum Orca aberto.

## 1. Parecer

**Recomendo seguir com a 1.5.0, começando pela avaliação de um plano proposto de fora.** Metade da C5 já existe: o SAWE gera e explica um plano em shadow nos dois domínios. Falta a outra metade: não há como entregar uma sequência ao SAWE e saber se ela cabe no estado de agora. O protótipo fez isso com 88 linhas a mais, sem planejador, IR ou dependência nova.

- **MCP (C4):** manter adiado. Nenhum consumidor concreto foi achado.
- **#103:** encerrar como não realizada, com a história preservada. O ciclo que ela pede não existe mais.
- **Painel:** quase tudo é viável com o que o Orca documenta, mas nada disso foi visto em um Orca aberto. O [roteiro](roteiro-orca.md) vem antes da especificação do painel.

## 2. O que existe da C5

| Peça | Onde | Estado |
| --- | --- | --- |
| Catálogo de ações planejáveis, ligado a transição, capacidade, finalidade e contrato | `sawe.planning.catalog`; `sawe_dev/planning.py` (`dev.review-cycle@1` e `@2`); exemplo documental (`documents.planning@1`) | Pronto |
| IR limitada e PDDL gerado só dela | `sawe.planning_ir` | Pronto; proposicional |
| Leitura qualificada: fontes, revisão, frescor, lacunas | `sawe.planning_basis` | Pronto |
| Geração, explicação e comparação com a recomendação | `workflow.plan@1` | Pronto, em shadow |
| Conferência de um modelo guardado | `planning.verify@1` | Pronto, mas **só confere forma, digests e PDDL**. Não lê o trabalho e não diz se um plano é admissível |
| EFSM | `sawe.machine` | Julga registros sobre operações; não participa do plano |
| Rego | `consumer.rego` | Julga se o consumidor pode perguntar; não participa do plano |
| CLIPS | Contratos de efeito | Julga evidência; o resultado chega ao plano como fato |

### Lacunas reais

| # | Lacuna | O que a demonstra | Onde se resolve |
| --- | --- | --- | --- |
| L-1 | Ninguém consegue submeter uma sequência | Não há entrada para isso em nenhuma capacidade | P3-a |
| L-2 | Um plano não diz sobre que base foi feito | Os digests da IR não incluem a revisão: os mesmos fatos em outro HEAD dão o mesmo digest; e o do problema muda com o objetivo | P3-a |
| L-3 | Ninguém usa o planejamento | Nenhum perfil de `integration/profiles`, nem o modelo do `sawe-setup`, liga um catálogo ou lista `workflow.plan@1`; a skill não o cita | P3-b |
| L-4 | **Capacidade nova não chega a quem já instalou** | A política do domínio instalado tem uma lista fechada. No protótipo, a capacidade nova respondeu `UNSUPPORTED_CAPABILITY` até o nome entrar nela; e o `sawe-setup` não mexe em uma política que já existe | P3-b |
| L-5 | O painel não recebe o estado de cada etapa | O `workflow.context@1` com `compact`, que o painel usa, tira `now.detail.transitions` | P3-c |

### Um ponto da especificação que muda

A SY-03 pede que "mudança de guarda EFSM ou política Rego" invalide o plano. No código, nenhum dos dois alimenta o plano. Proponho lê-la assim: mudou um fato ou uma guarda **do domínio**, a base muda e a proposta fica desatualizada; mudou a política, a própria consulta é recusada. Ligar EFSM ou Rego ao planejador criaria um acoplamento sem caso.

## 3. A prova

O [protótipo](prototipo-verificacao-de-plano.patch) acrescenta `workflow.plan.check@1` e a base. Aplica sobre `db607e7`, é descartável e não entra em `main`.

| Domínio | Proposta | Resposta |
| --- | --- | --- |
| Software | O próprio plano, `request_reassessment`, com a base | Válida |
| Software | `request_correction` com uma reavaliação devida | **Inadmissível:** `reassessment_required` está provado, e a ação o exige falso |
| Software | Reavaliar e depois corrigir | Desconhecida: o que a reavaliação vai concluir não se sabe |
| Software | A mesma, com um HEAD novo e a base antiga | Desatualizada |
| Software | A mesma, com um HEAD novo e sem base | Inadmissível: não há mais reavaliação devida |
| Software | A mesma, com uma operação aberta | Desatualizada com a base; desconhecida sem ela, com a operação citada |
| Software | Ação fora do catálogo, ou com outra capacidade | Malformada, com o passo |
| Software | Texto livre no lugar de um passo | Recusado pelo schema |
| Documental | `validate`, com a base, para o objetivo `validated` | Válida |
| Documental | `validate` e `decide_export` | Desconhecida: `findings_open` só se sabe depois da validação |
| Documental | `decide_export` direto | **Inadmissível:** `validated` está provado falso |
| Documental | `validate`, com a base antiga, depois de já validado | Desatualizada |

No primeiro caso de software, sem journal, nenhuma consulta criou um.

**O que não ficou provado:** a suíte inteira não foi rodada sobre o protótipo. Em 14 módulos, 650 testes passaram e 10 falharam: oito percorrem a lista de capacidades e ainda não conhecem a nova, e dois comparam a resposta de `workflow.plan@1` inteira, que ganhou `base`. A especificação corrige os defeitos conhecidos do protótipo ([§8](especificacao-verificacao-de-plano.md#8-defeitos-conhecidos-do-protótipo)).

## 4. Quem consulta o quê

Nenhum papel precisa de capacidade própria. Um papel é um consumidor com uma lista.

| Papel | Pergunta típica | Lista mínima |
| --- | --- | --- |
| **Planejador** | "Que plano há? O meu cabe?" | `workflow.context@1`, `workflow.plan@1`, `workflow.plan.check@1` |
| **Coordenador** | "O que faço agora? O que está aberto?" | A de hoje, mais `workflow.plan@1` e `workflow.plan.check@1` |
| Desenvolvedor | "Que achados respondo?" | `workflow.context@1` |
| Revisor | "Em que revisão, e com que evidência?" | `workflow.context@1`, `workflow.operation@1` |
| Arquiteto | "O que falta e o que se contradiz?" | `workflow.context@1`, `workflow.operation@1`, `workflow.plan@1` |

**Exemplo do planejador.** Lê o plano, propõe outra sequência sobre a mesma base e leva a resposta ao coordenador:

```sh
sawe --profile P --consumer planner workflow.plan@1 '{"target":"DONO/REPO#N"}'
sawe --profile P --consumer planner workflow.plan.check@1 '{"target":"DONO/REPO#N","based_on":"SHA","steps":[{"action":"request_correction"}]}'
```

**Exemplo do coordenador.** Antes de despachar pela plataforma, avalia o plano recebido com a mesma base. Se vier desatualizada, pede outro. Depois registra com `workflow.register@1`, como hoje. Uma avaliação válida não autoriza o despacho.

Só o coordenador tem registros. A lista escolhe um escopo; não prova quem pediu.

## 5. O painel

Lido no código do painel e no repositório público do Orca, tag `v1.4.326` (API de host 1.10, `pluginApi` 1). A coluna "Orca" diz o que a documentação e o código oferecem, **ainda não visto em um Orca aberto**.

| Requisito | Hoje | Orca | O que falta |
| --- | --- | --- | --- |
| UX-01 configuração | Quatro preferências digitadas; diagnóstico só com perfil | — | `host.diagnose@1`, que não pede perfil e lista os perfis e o erro de cada um. Ela responde `ok` para journal ausente; quem o distingue é o contexto |
| UX-02 associação | Manual, com sugestão de pendências do perfil | `workspace.list` dá caminho e máquina, e **não** dá issue nem PR | Uma operação pendente traz o worktree dela. Mesma máquina e mesmo caminho dão uma sugestão qualificada, sem capacidade nova. Sem operação pendente, a escolha continua manual |
| UX-03 atualização | Ao abrir e a pedido | Eventos de workspace e de mudança de estado de agente (este pede `agent:read`) | Agrupar sinais, limitar e esperar depois de falha |
| UX-04 visão consolidada | Não há | — | Composta de consultas limitadas, por perfil escolhido. `workflow.status@1` só lista o que está pendente: o resto é cobertura parcial, e é dito |
| UX-05 fluxo e plano | Não há | — | `workflow.plan@1` na lista do painel, e o estado das etapas (L-5) |
| UX-06 evidência | Boa parte pronta | — | Navegar de um achado para a operação e a fonte |
| UX-07 navegação | Não há | Abrir endereço externo, com clique e confirmação do Orca; área de transferência negada ao painel | Copiar por seleção de texto, com alternativa manual. `workspace.open` pede `workspace:write`, que dá muito mais do que abrir: **não usar** |
| UX-08 avisos | Não há | Notificação nativa e item na barra de estado, que mantém o worker vivo | Primeiro dentro do painel. O nativo depende do roteiro |
| UX-09 qualidade | PN-01 a PN-15, com aceite em 31/12/2026 | — | Repetir com vários trabalhos |

## 6. CTK e MCP

O CTK tem 1.222 linhas, só com a biblioteca padrão: registro, schema, reflexão, serviço, composição, SDK e CLI. Não tem adaptador MCP. A avaliação de plano coube nele sem mudança.

**Não achei consumidor concreto de MCP.** O painel chama a `sawe` como processo, e os agentes atuais têm terminal. Faltaria um cliente que só fale MCP e que alguém queira usar com o SAWE. Por isso não fixei revisão do protocolo nem estimei custo. Um segundo cliente do SAWE, por MCP ou não, não é a C6.

## 7. Medidas

**Latência,** exemplo documental, processo novo a cada consulta, OPA 1.23.3, Python 3.13, contêiner Linux de 4 CPUs, 30 amostras depois de uma de aquecimento:

| Consulta | p50 | p95 | Máximo |
| --- | --- | --- | --- |
| `host.whoami@1` | 123 ms | 126 ms | 127 ms |
| `workflow.status@1` | 138 ms | 140 ms | 142 ms |
| `workflow.context@1` | 139 ms | 144 ms | 144 ms |
| `workflow.plan@1` | 143 ms | 147 ms | 151 ms |
| `workflow.plan.check@1` (protótipo) | 142 ms | 144 ms | 146 ms |

Quase todo o tempo é o de iniciar o processo. **Em software, o custo é o da rede.** Com GitHub e Orca simulados, no caso de teste:

| Consulta | Chamadas ao `gh` | Chamadas ao `orca` |
| --- | --- | --- |
| `workflow.context@1` | 5 | 1 |
| `workflow.plan@1` | 10 | 0 |

O plano lê tudo duas vezes, para saber se algo mudou no meio. No Mac do mantenedor, o aceite do painel mediu de 2,3 a 2,7 s por contexto de issue (3 amostras). É de esperar que o plano custe mais; não foi medido.

**Testes:** na CI de `db607e7`, o job de testes mais lento levou 3 min 27 s, e a CI inteira, 4 min 5 s.

**Não medido:** plano com GitHub real, p95 em Mac, memória, comandos por ciclo, trocas de janela, tempo para configurar e tempo para achar um impedimento. Os quatro últimos podem ser observados no caso real da 1.4.0 e comparados, sem falar em causa, com o da 1.5.0.

### Metas propostas

| Medida | Meta |
| --- | --- |
| `workflow.plan.check@1` | As mesmas chamadas externas que `workflow.plan@1`; p95 até 1,25 vez o dele, na mesma máquina |
| Consultas que já existem | p95 até 1,10 vez o da 1.4.0, mesma máquina e mesma fonte |
| Painel | Uma consulta por contexto e duas no total ao mesmo tempo; nenhuma sem abertura, pedido ou evento |
| CI | Job mais lento até 10% acima do de hoje |

Passar da meta não reprova sozinho: pede explicação na PR.

## 8. A #103

**Decidido em 01/01/2027:** o mantenedor escolheu a primeira opção, e a issue foi encerrada.

A #103 pede um ciclo guiado, com despacho pelo próprio SAWE, e os oito critérios da [SEP-0001, §7.2](../../architecture/sep/sep-0001-escopo-1.0.0.md#72-v1-05b-posterior). A 1.4.0 retirou esse passo. Com o SAWE atual, a issue não pode ser cumprida.

| Destino | Consequência |
| --- | --- |
| **Encerrar como não realizada (recomendado)** | Um comentário diz que não foi comprovada, que a SEP-0006 retirou o que ela testava e onde ficam os critérios. A R7-07 qualifica a coordenação nova, sem citar a #103 como cumprida |
| Manter aberta | Só poderia ser feita com a 1.3.0, que ninguém deve voltar a instalar |
| Trocar os critérios dela | Mistura duas provas e apaga a diferença entre elas |

Quem decide é o mantenedor. Nada foi alterado na issue.
