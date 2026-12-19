# SAWE — Roadmap

Direções de alto nível. Cada tema diz o propósito, o próximo marco verificável e onde o trabalho acionável está. O que já está implementado fica em [current.md](current.md). Escopo detalhado, dependências, critérios de aceite e decisões pendentes ficam nas issues; datas e listas de tarefas não entram aqui.

Estado em `main` (`a486491`), tag mais recente `v0.5.0` (`cf2af5f` sobre `a486491`), com `v0.4.1` (`e61152d`) e baseline observacional `v0.4.0` (`a816046`). Rótulos: **parcial** (parte entregue), **proposta** (depende de decisão), **planejado** (sem recorte executável).

| Tema | Estado | Próximo marco verificável | Trabalho |
| --- | --- | --- | --- |
| [Contratos de efeito (F03)](#f03) | parcial | Os três contratos de review estão em `main` ([#44](https://github.com/A11yDevs/sawe/pull/44), `f47738d`; #21 e #42 fechadas como concluídas) e publicados na tag `v0.5.0` (`cf2af5f` sobre `a486491`, [#45](https://github.com/A11yDevs/sawe/pull/45)); próximo marco: adoção operacional controlada em `A11yDevs/acessilia-toolbox` ou `A11yDevs/acessilia`, ou os próximos recortes deste roadmap | [#21](https://github.com/A11yDevs/sawe/issues/21) (fechada), [#42](https://github.com/A11yDevs/sawe/issues/42) (fechada) |
| [Proteção concorrente e reconciliação comum](#m17) | parcial | Entregue em `main` (#27, `e27ba9f`): M17 e o equivalente documental passam como testes regulares; confirmados em fixtures no commit integrado `1d7a14e` pela qualificação (#24, fechada) | [#23](https://github.com/A11yDevs/sawe/issues/23) (fechada), [#24](https://github.com/A11yDevs/sawe/issues/24) (fechada) |
| [Qualificação para ativação](#qualificacao) | parcial | Qualificação técnica da `v0.4.0` concluída (#24 fechada: C18 real atendido, C20 aceito quanto ao comportamento, C10 parcial e C17 com limite de rollback documentados); tag `v0.4.1` publicada e primeiro piloto real em sandbox concluído na #21; faltam a instalação e a ativação observacionais e a decisão sobre eventual adoção operacional | [#24](https://github.com/A11yDevs/sawe/issues/24) (fechada), [#21](https://github.com/A11yDevs/sawe/issues/21) (fechada) |
| [Planejamento simbólico (PDDL)](#pddl) | planejado | Um recorte executável que justifique abrir issue | nenhuma ainda |
| [Execução supervisionada e autorização](#execucao) | planejado | Autorização, inventário e fronteiras de runtime implementados e testados antes de qualquer execução autônoma | nenhuma ainda |

Sequência indicativa: o recibo (#22, #20 e #26), a proteção concorrente (#23, #27), o julgamento de `report_published` em CLIPS (#31), a modularização (#33–#35) e o piloto em fixtures (#36) e seu host (#38) estão integrados; a qualificação técnica (#24) foi concluída, com o C18 real; a instalação e a ativação são decisões do mantenedor. PDDL e execução supervisionada dependem de que o F03 tenha fatos atribuíveis e guardas confiáveis.

<a id="f03"></a>
## Contratos de efeito (F03)

**Propósito.** Completar o acompanhamento de operações de software com evidência atribuível e reconciliação confiável, usando o avaliador de contratos já integrado: distinguir o objetivo do trabalho do efeito atribuído a uma operação, sem converter desconhecido em falso.

**Já entregue.** Núcleo de avaliação e caso documental ([#18](https://github.com/A11yDevs/sawe/pull/18)); aquisição canônica, cobertura e admissibilidade das publicações de software ([#19](https://github.com/A11yDevs/sawe/pull/19)); recibo estruturado do review técnico, opt-in, com publicador injetável e releitura ([#20](https://github.com/A11yDevs/sawe/pull/20)); atribuição desse review por regras CLIPS versionadas, com a tabela anterior para contratos já gravados ([#26](https://github.com/A11yDevs/sawe/pull/26)); proteção concorrente nos três `track` ([#27](https://github.com/A11yDevs/sawe/pull/27), `e27ba9f`); linha de base, realização, referência e aplicabilidade de `report_published` em CLIPS ([#30](https://github.com/A11yDevs/sawe/pull/30), [#31](https://github.com/A11yDevs/sawe/pull/31), `ebbdbe2`); caracterização de `findings_answered` ([#32](https://github.com/A11yDevs/sawe/pull/32), `6a435f2`); modularização em `effect_verification` e árvore `rules/` ([#33](https://github.com/A11yDevs/sawe/pull/33)–[#35](https://github.com/A11yDevs/sawe/pull/35), `1d7a14e`, [current.md](current.md#modularizacao-f03)); transporte REST só de comentário e política do piloto, em fixtures ([#36](https://github.com/A11yDevs/sawe/pull/36), `d32d3e2`). Tudo isso está na tag `v0.4.0` (`a816046`), observacional e inativo por padrão. Depois dela: o host do piloto pela CLI real, em fixtures (`sawe_orca.review_pilot`, [#38](https://github.com/A11yDevs/sawe/pull/38), `1c979c0`). Na tag `v0.4.1` (`c1ca2f8`, merge da [#40](https://github.com/A11yDevs/sawe/pull/40), `e61152d`): esse host empacotado; com ele, o primeiro piloto real da R21 em sandbox controlado (`marceloakira/sawe-r21-sandbox#1`, registrado na [#21](https://github.com/A11yDevs/sawe/issues/21#issuecomment-7857550228)). A [#29](https://github.com/A11yDevs/sawe/issues/29) foi fechada: `findings_answered` fica em Python, com D1–D4 registradas. Depois da `v0.4.1`: documentação ([#41](https://github.com/A11yDevs/sawe/pull/41), `71cac04`; [#43](https://github.com/A11yDevs/sawe/pull/43), `42f3b2f`) e os contratos `dev.architectural-review@1` e `dev.reassessment@1`, com o catálogo de `report_published` 1 ampliado e T1–T10 ([#44](https://github.com/A11yDevs/sawe/pull/44), `f47738d`; [#42](https://github.com/A11yDevs/sawe/issues/42), fechada). Na tag `v0.5.0` (`cf2af5f`, merge da [#45](https://github.com/A11yDevs/sawe/pull/45), `a486491`, registro em [#42](https://github.com/A11yDevs/sawe/issues/42#issuecomment-7865870559)): esses três contratos de review e `sawe_orca.review_pilot`. A [#17](https://github.com/A11yDevs/sawe/pull/17) foi fechada sem merge e fica como referência histórica do desenho.

**Em andamento.** As iniciativas [#21](https://github.com/A11yDevs/sawe/issues/21) e [#42](https://github.com/A11yDevs/sawe/issues/42) foram fechadas como `COMPLETED` em 18/12/2026, e a tag `v0.5.0` foi publicada em 19/12/2026. Ficam com o mantenedor:
- piloto da R21: o primeiro ensaio real em sandbox controlado (`marceloakira/sawe-r21-sandbox#1`, `v0.4.1`) foi concluído em `committed`/`proven` ([#21](https://github.com/A11yDevs/sawe/issues/21#issuecomment-7857550228)); um eventual piloto em repositório operacional (`A11yDevs/acessilia`) é decisão futura do mantenedor;
- extensão da R21 e dos contratos a `architectural_review` (`dev.architectural-review@1`) e `reassessment` (`dev.reassessment@1`): D1–D5 ratificadas e implementadas em `main` ([#44](https://github.com/A11yDevs/sawe/pull/44), `f47738d`; T1–T9 em `tests/test_review_contracts_all.py`, T10 em `current.md`), sem mudança em `src/sawe/*` nem nos `.clp`, publicadas na `v0.5.0`; fica pendente a adoção operacional controlada em `A11yDevs/acessilia-toolbox` ou `A11yDevs/acessilia`.

**Depende de decisão.** O princípio da R21 está ratificado ([#21](https://github.com/A11yDevs/sawe/issues/21#issuecomment-7855655083)) para `technical_review`, e sua extensão a `architectural_review` e `reassessment` foi ratificada e implementada na [#42](https://github.com/A11yDevs/sawe/issues/42), fechada; as escolhas P1–P6 e o piloto em sandbox estão registrados na #21, fechada. A `v0.5.0` está publicada. A eventual adoção operacional controlada em `A11yDevs/acessilia-toolbox` ou `A11yDevs/acessilia`, a instalação e a ativação no ambiente de trabalho e os próximos recortes deste roadmap são decisões e execuções posteriores e independentes do mantenedor; este repositório não presume qual versão está instalada ou ativada no ambiente do operador.

**Fonte.** [F03 integral](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f03-expected-effect-contracts.md): decisões D01–D07, requisitos R01–R30, critérios C01–C26, a série (§15) e M17.

<a id="m17"></a>
## Proteção concorrente e reconciliação comum

**Propósito.** Que uma leitura obsoleta nunca substitua a observação que assentou a operação, e que o mesmo caminho de gravação sirva ao acompanhamento de desenvolvimento e de documentos. Trabalho em [#23](https://github.com/A11yDevs/sawe/issues/23).

**Entregue em `main`** pela [#27](https://github.com/A11yDevs/sawe/pull/27) (`e27ba9f`; [#23](https://github.com/A11yDevs/sawe/issues/23) fechada). Os três `track` gravam só na revisão julgada, com uma nova observação em conflito (ver [current.md](current.md#contratos-de-efeito-f03)). M17 passa sem `xfail`, e `tests/test_reconciliation.py` cobre o equivalente documental, as escritas preparatórias, a troca de tentativa e o conflito persistente. Histórico, compatibilidade e rollback no commit integrado foram verificados em fixtures na [#24](https://github.com/A11yDevs/sawe/issues/24), com o limite de rollback registrado em [current.md](current.md#contratos-de-efeito-f03).

<a id="qualificacao"></a>
## Qualificação para ativação

**Propósito.** Demonstrar comportamento e compatibilidade do caminho integrado antes de uma decisão operacional. Inclui C01–C26, regressões de F10, F17 e Q01–Q06, P2/P3 da #26, M17 nos dois domínios, leitura de histórico, compatibilidade com contratos e digests já gravados (pré-CLIPS e da #26), recuperação de resposta incerta, rollback, a wheel com os módulos CLIPS e o custo da avaliação. Qualifica-se um SHA integrado que contenha a #23 e o recorte CLIPS escolhido; se o mantenedor qualificar antes da ampliação, o recorte menor é nomeado e a #29 fica aberta. Versão, instalação e ativação ficam identificadas segundo o que realmente ocorrer. Trabalho em [#24](https://github.com/A11yDevs/sawe/issues/24).

**Estado: parcial.** A qualificação técnica da `v0.4.0` está concluída, e a #24 foi fechada em 18/12/2026. A qualificação em fixtures de `main@1d7a14e` está registrada nela, com C10 parcial, C17 com o limite de rollback e C20 aceito quanto ao comportamento, com a meta de tamanho excedida no caso grande. A wheel `0.4.0` de `a816046` foi conferida, e a tag `v0.4.0` publicada. O C18 real foi atendido sobre uma cópia somente leitura autorizada da operação abandonada da #1232 (`v0.3.0`, wheel `v0.4.0` e `main@1c979c0` com igualdade histórica, sem escrita e sem chamada ao worker). A tag `v0.4.1` (`c1ca2f8`) empacota o host (#38), e o primeiro piloto real em sandbox (`marceloakira/sawe-r21-sandbox#1`) foi concluído na #21. Faltam a instalação e a ativação observacionais e a decisão sobre eventual adoção operacional.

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
