# SAWE — Roadmap

Direções de alto nível. Cada tema diz o propósito, o próximo marco verificável e onde o trabalho acionável está. O que já está implementado fica em [current.md](current.md). Escopo detalhado, dependências, critérios de aceite e decisões pendentes ficam nas issues; datas e listas de tarefas não entram aqui.

Estado em `main` com `0.4.0` declarada (observacional, sem tag), tag mais recente `v0.3.0`. Rótulos: **parcial** (parte entregue), **proposta** (depende de decisão), **planejado** (sem recorte executável).

| Tema | Estado | Próximo marco verificável | Trabalho |
| --- | --- | --- | --- |
| [Contratos de efeito (F03)](#f03) | parcial | Decisão de R21 registrada (princípio, produtor e condições de um piloto real) e disposição da #29 decidida pelo mantenedor | [#21](https://github.com/A11yDevs/sawe/issues/21), [#29](https://github.com/A11yDevs/sawe/issues/29) |
| [Proteção concorrente e reconciliação comum](#m17) | parcial | Entregue em `main` (#27, `e27ba9f`): M17 e o equivalente documental passam como testes regulares; confirmados em fixtures no commit integrado `1d7a14e` pela qualificação (#24) | [#23](https://github.com/A11yDevs/sawe/issues/23) (fechada), [#24](https://github.com/A11yDevs/sawe/issues/24) |
| [Qualificação para ativação](#qualificacao) | parcial | Em fixtures, registrada na #24 para `1d7a14e`; faltam C18 sobre a cópia real autorizada, o registro do aceite de C20 e a decisão de ativação | [#24](https://github.com/A11yDevs/sawe/issues/24) |
| [Planejamento simbólico (PDDL)](#pddl) | planejado | Um recorte executável que justifique abrir issue | nenhuma ainda |
| [Execução supervisionada e autorização](#execucao) | planejado | Autorização, inventário e fronteiras de runtime implementados e testados antes de qualquer execução autônoma | nenhuma ainda |

Sequência indicativa: o recibo (#22, #20 e #26), a proteção concorrente (#23, #27), o julgamento de `report_published` em CLIPS (#31), a modularização (#33–#35) e o piloto em fixtures (#36) estão integrados; a qualificação em fixtures (#24) está registrada, com C18 real pendente; a ativação é decisão do mantenedor depois dela. PDDL e execução supervisionada dependem de que o F03 tenha fatos atribuíveis e guardas confiáveis.

<a id="f03"></a>
## Contratos de efeito (F03)

**Propósito.** Completar o acompanhamento de operações de software com evidência atribuível e reconciliação confiável, usando o avaliador de contratos já integrado: distinguir o objetivo do trabalho do efeito atribuído a uma operação, sem converter desconhecido em falso.

**Já entregue.** Núcleo de avaliação e caso documental ([#18](https://github.com/A11yDevs/sawe/pull/18)); aquisição canônica, cobertura e admissibilidade das publicações de software ([#19](https://github.com/A11yDevs/sawe/pull/19)); recibo estruturado do review técnico, opt-in, com publicador injetável e releitura ([#20](https://github.com/A11yDevs/sawe/pull/20)); atribuição desse review por regras CLIPS versionadas, com a tabela anterior para contratos já gravados ([#26](https://github.com/A11yDevs/sawe/pull/26)); proteção concorrente nos três `track` ([#27](https://github.com/A11yDevs/sawe/pull/27), `e27ba9f`); linha de base, realização, referência e aplicabilidade de `report_published` em CLIPS ([#30](https://github.com/A11yDevs/sawe/pull/30), [#31](https://github.com/A11yDevs/sawe/pull/31), `ebbdbe2`); caracterização de `findings_answered` ([#32](https://github.com/A11yDevs/sawe/pull/32), `6a435f2`); modularização em `effect_verification` e árvore `rules/` ([#33](https://github.com/A11yDevs/sawe/pull/33)–[#35](https://github.com/A11yDevs/sawe/pull/35), `1d7a14e`, [current.md](current.md#modularizacao-f03)); transporte REST só de comentário e política do piloto, em fixtures ([#36](https://github.com/A11yDevs/sawe/pull/36), `d32d3e2`). Está em `main`, declarado como `0.4.0` observacional, fora da tag `v0.3.0` e inativo por padrão. A [#17](https://github.com/A11yDevs/sawe/pull/17) foi fechada sem merge e fica como referência histórica do desenho.

**Em andamento.** Iniciativa [#21](https://github.com/A11yDevs/sawe/issues/21):
- ampliação do julgamento declarativo em CLIPS, [#29](https://github.com/A11yDevs/sawe/issues/29), aberta: a disposição proposta é manter `findings_answered` em Python, com o contrato adiado e as divergências D1–D4 registradas em `current.md`; falta a decisão do mantenedor;
- qualificação, [#24](https://github.com/A11yDevs/sawe/issues/24), aberta: em fixtures, com C10 parcial, C17 com limite de rollback, C18 pendente de recurso e C20 sem aceite registrado;
- host do piloto da R21: a superfície de invocação de `publish_review` pelo `sawe.cli.main` real e a fixação completa do ambiente do host ainda não existem; dependem de autorização para um PR próprio.

**Depende de decisão.** R21 é proposta, sem decisão registrada do Architect e do mantenedor; a pendência passa a ser acompanhada na #21. Merge, tag, instalação e ativação são decisões posteriores e independentes.

**Fonte.** [F03 integral](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f03-expected-effect-contracts.md): decisões D01–D07, requisitos R01–R30, critérios C01–C26, a série (§15) e M17.

<a id="m17"></a>
## Proteção concorrente e reconciliação comum

**Propósito.** Que uma leitura obsoleta nunca substitua a observação que assentou a operação, e que o mesmo caminho de gravação sirva ao acompanhamento de desenvolvimento e de documentos. Trabalho em [#23](https://github.com/A11yDevs/sawe/issues/23).

**Entregue em `main`** pela [#27](https://github.com/A11yDevs/sawe/pull/27) (`e27ba9f`; [#23](https://github.com/A11yDevs/sawe/issues/23) fechada). Os três `track` gravam só na revisão julgada, com uma nova observação em conflito (ver [current.md](current.md#contratos-de-efeito-f03)). M17 passa sem `xfail`, e `tests/test_reconciliation.py` cobre o equivalente documental, as escritas preparatórias, a troca de tentativa e o conflito persistente. Histórico, compatibilidade e rollback no commit integrado foram verificados em fixtures na [#24](https://github.com/A11yDevs/sawe/issues/24), com o limite de rollback registrado em [current.md](current.md#contratos-de-efeito-f03).

<a id="qualificacao"></a>
## Qualificação para ativação

**Propósito.** Demonstrar comportamento e compatibilidade do caminho integrado antes de uma decisão operacional. Inclui C01–C26, regressões de F10, F17 e Q01–Q06, P2/P3 da #26, M17 nos dois domínios, leitura de histórico, compatibilidade com contratos e digests já gravados (pré-CLIPS e da #26), recuperação de resposta incerta, rollback, a wheel com os módulos CLIPS e o custo da avaliação. Qualifica-se um SHA integrado que contenha a #23 e o recorte CLIPS escolhido; se o mantenedor qualificar antes da ampliação, o recorte menor é nomeado e a #29 fica aberta. Versão, instalação e ativação ficam identificadas segundo o que realmente ocorrer. Trabalho em [#24](https://github.com/A11yDevs/sawe/issues/24).

**Estado: parcial.** A qualificação em fixtures de `main@1d7a14e` está registrada na #24: C10 parcial, C17 com o limite de rollback, C20 com o comportamento demonstrado e a meta de tamanho excedida no caso grande, sem aceite registrado. Faltam C18 sobre uma cópia real autorizada, o aceite de C20 e a decisão de ativação.

<a id="pddl"></a>
## Planejamento simbólico (PDDL)

**Propósito.** Planejar com fatos observados e guardas de execução, em modo sombra, sem acoplar capacidades ao Rego. O F03 só prepara a representação: predicados identificáveis, parâmetros vinculados, referência de estado e evidência de satisfação, com desconhecido explícito. Um efeito esperado de um plano não é um fato observado, e desconhecido nunca vira falso por hipótese de mundo fechado. Não há tradução PDDL, compilador, esquema de ação nem replanejamento. Direção futura registrada em `AGENTS.md`; sem issue enquanto não houver recorte executável.

<a id="execucao"></a>
## Execução supervisionada e autorização

**Propósito.** Hoje o piloto é somente leitura por padrão e a execução é restrita ao operador humano. Estado persistente de workflow, despacho por bot e enforcement de autorização são incrementos futuros (`AGENTS.md`). A premissa de partida está em [current.md](current.md#operacao-e-guardas): habilitar execução autônoma exige configuração confiável, inventário, autorização e fronteiras de runtime implementados e testados.

**Riscos conhecidos que um recorte futuro deve tratar** (cada um permanece na seção correspondente de `current.md`, e só vira issue com solução em escopo):

- Atribuição de entregas para runtimes cujas transcrições não mostram perfil ou entregas (Claude Code); `gh pr review` não devolve identificador; ACP não tem campo que ligue relatório e operação.
- Operações que o próprio SAWE despacharia ainda não registram o objetivo esperado.
- O Acessília Core poderá importar a biblioteca e fornecer seu domínio e adaptadores.

## Como este documento é mantido

O roadmap muda quando um marco muda de estado, e cada mudança aponta para a issue ou PR correspondente. Um tema só ganha issue quando existe recorte executável. Ao integrar uma entrega, a PR de implementação atualiza antes de tudo [current.md](current.md); aqui se ajusta o estado do tema.
