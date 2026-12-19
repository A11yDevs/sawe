# SAWE — Arquitetura vigente

Descreve o que está implementado na base integrada e o que os testes sustentam. Direções e trabalho pendente estão em [roadmap.md](roadmap.md). Decisões, baselines e matrizes de aceite de cada época estão nas referências históricas listadas em [README.md](README.md#historico).

Rótulos usados: **em `main`** (código e testes integrados), **na tag** (presente em `v0.3.0`; o que está em `main` até `a816046` está também em `v0.4.0`), **parcial**, **proposta** (decisão não ratificada) e **planejado**. Uma PR aberta, um resultado de CI ou uma decisão arquitetural, isoladamente, não tornam algo vigente.

<a id="versao-e-maturidade"></a>
## Versão e maturidade

| Referência | Identificação | Observação |
| --- | --- | --- |
| Última tag verificada | `v0.7.1`, tag anotada `b02164c` sobre `93a4bf5` (merge da [#62](https://github.com/A11yDevs/sawe/pull/62)), patch sobre a `v0.7.0` que empacota a revisão cirúrgica Q03-A ([#60](https://github.com/A11yDevs/sawe/issues/60), fechada como `COMPLETED`; [#61](https://github.com/A11yDevs/sawe/pull/61), `38b023b`); registro em [#55](https://github.com/A11yDevs/sawe/issues/55#issuecomment-7872524494) | Anterior: `v0.7.0`, tag anotada `f9ca426` sobre `93119c1` (merge da [#58](https://github.com/A11yDevs/sawe/pull/58)), minor que empacota a ampliação da Trilha D+ — `dispatch_architect` (`architectural_review` e `reassessment`) em `PurposedDispatch` e `sawe_orca.dispatch_pilot`, em fixtures ([#57](https://github.com/A11yDevs/sawe/pull/57), `87d7f3b`; [#55](https://github.com/A11yDevs/sawe/issues/55), aberta, aguardando o piloto operacional em `A11yDevs/acessilia-toolbox#252`); registro em [#55](https://github.com/A11yDevs/sawe/issues/55#issuecomment-7871307191). Antes: `v0.6.0`, tag anotada `ca43b56` sobre `93795ec` (merge da [#52](https://github.com/A11yDevs/sawe/pull/52)), minor que empacota a Trilha D — despacho supervisionado com finalidade, objetivo esperado, contrato vinculado ao recibo e host dedicado `sawe_orca.dispatch_pilot`, em fixtures ([#51](https://github.com/A11yDevs/sawe/pull/51), `9c82188`; [#49](https://github.com/A11yDevs/sawe/issues/49), fechada como `COMPLETED` em 19/12/2026) — além dos três contratos de review e `sawe_orca.review_pilot` da `v0.5.0`; registro em [#49](https://github.com/A11yDevs/sawe/issues/49#issuecomment-7868484062). Antes dela, `v0.5.0`, tag anotada `cf2af5f` sobre `a486491` (merge da [#45](https://github.com/A11yDevs/sawe/pull/45)), minor que empacota os três contratos de review e `sawe_orca.review_pilot`; registro em [#42](https://github.com/A11yDevs/sawe/issues/42#issuecomment-7865870559). Antes disso, `v0.4.1`, tag anotada `c1ca2f8` sobre `e61152d` (merge da [#40](https://github.com/A11yDevs/sawe/pull/40)), patch que empacota `sawe_orca.review_pilot`. Baseline observacional: `v0.4.0` (`8cc43f7` sobre `a816046`, merge da [#37](https://github.com/A11yDevs/sawe/pull/37)). Também existem `v0.3.0` (`372f5da`, [#16](https://github.com/A11yDevs/sawe/pull/16), F10), `v0.2.0` ([#14](https://github.com/A11yDevs/sawe/pull/14), F17) e `v0.2.1` ([#15](https://github.com/A11yDevs/sawe/pull/15)). A tag não autoriza instalação, ativação nem publicação real. |
| `main` | `93a4bf5`, merge da [#62](https://github.com/A11yDevs/sawe/pull/62), igual à tag `v0.7.1`; antes dela, `38b023b`, merge da [#61](https://github.com/A11yDevs/sawe/pull/61) (revisão cirúrgica Q03-A, [#60](https://github.com/A11yDevs/sawe/issues/60) fechada como `COMPLETED` em 19/12/2026), antecedida pela [#59](https://github.com/A11yDevs/sawe/pull/59) (`44b07d6`, registro da tag `v0.7.0`) e pela [#58](https://github.com/A11yDevs/sawe/pull/58) (`93119c1`, igual à tag `v0.7.0`); a #55 segue aberta, aguardando o piloto operacional controlado em `A11yDevs/acessilia-toolbox#252`; antes delas, `87d7f3b`, merge da [#57](https://github.com/A11yDevs/sawe/pull/57) (Fase 2 da #55, `dispatch_architect`), antecedida pela [#56](https://github.com/A11yDevs/sawe/pull/56) (`e3dd5da`, Fase 1 da #55) e pela [#54](https://github.com/A11yDevs/sawe/pull/54) (`fcbea43`), que registrou a tag `v0.6.0`; a Fase 2 da #55 está em `main` e publicada na tag `v0.7.0`, e a #55 segue aberta, aguardando o piloto operacional controlado em `A11yDevs/acessilia-toolbox#252`; antes delas, `93795ec`, merge da [#52](https://github.com/A11yDevs/sawe/pull/52), igual à tag `v0.6.0`, e [#51](https://github.com/A11yDevs/sawe/pull/51) (`9c82188`, Fase 2 da Trilha D), [#50](https://github.com/A11yDevs/sawe/pull/50) (`ead21e7`, Fase 1) e [#48](https://github.com/A11yDevs/sawe/pull/48) (`01907f5`), que registrou a conclusão da #47; antes delas, `5a0da12`, merge da [#46](https://github.com/A11yDevs/sawe/pull/46), que registrou a tag `v0.5.0`, e `a486491`, merge da [#45](https://github.com/A11yDevs/sawe/pull/45), igual à tag `v0.5.0`; antes desta, [#44](https://github.com/A11yDevs/sawe/pull/44) (`f47738d`), antecedida pela [#41](https://github.com/A11yDevs/sawe/pull/41) (`71cac04`) e pela [#43](https://github.com/A11yDevs/sawe/pull/43) (`42f3b2f`): sobre a `v0.4.1` (`e61152d`), os três contratos de review e `sawe_orca.review_pilot`, sem composição padrão. A `v0.4.1` traz o host do piloto da R21 (`sawe_orca.review_pilot`, [#38](https://github.com/A11yDevs/sawe/pull/38), `1c979c0`). Documentação do fechamento da #24 pela [#39](https://github.com/A11yDevs/sawe/pull/39) (`583dc0e`). Escolhas P1–P6 do piloto definidas na [#21](https://github.com/A11yDevs/sawe/issues/21#issuecomment-7856733995); o primeiro piloto real em sandbox controlado (`marceloakira/sawe-r21-sandbox#1`) foi concluído e registrado na [#21](https://github.com/A11yDevs/sawe/issues/21#issuecomment-7857550228). A iniciativa [#47](https://github.com/A11yDevs/sawe/issues/47) (adoção operacional controlada de `technical_review` em `A11yDevs/acessilia-toolbox#331`, review `6423382250`, registro em [#47#issuecomment-7866664333](https://github.com/A11yDevs/sawe/issues/47#issuecomment-7866664333)) foi fechada como `COMPLETED` em 19/12/2026, sem composição padrão em `OrcaRuntime()`/`sawe_orca.cli`, sem piloto ativo em `A11yDevs/acessilia` e sem ensaio operacional real de `architectural_review` ou `reassessment`. A iniciativa [#49](https://github.com/A11yDevs/sawe/issues/49) (Trilha D, TD1–TD7) foi fechada como `COMPLETED` em 19/12/2026 ([registro](https://github.com/A11yDevs/sawe/issues/49#issuecomment-7868110466)); a Fase 2 (despacho com finalidade e host dedicado `sawe_orca.dispatch_pilot`, testados em fixtures) está integrada em `main` pela #51 e publicada na tag `v0.6.0`, fora da `v0.5.0` e anteriores, e o `OrcaDomain` legado segue sem objetivo esperado. O piloto operacional controlado de `technical_review`, `architectural_review` e `reassessment` em `A11yDevs/acessilia-toolbox#332` foi concluído na [#53](https://github.com/A11yDevs/sawe/issues/53), com as três operações `committed`/`proven` ([registro](https://github.com/A11yDevs/sawe/issues/53#issuecomment-7870113135)), e a #53 foi fechada como `COMPLETED` em 19/12/2026. A iniciativa ativa é a [#55](https://github.com/A11yDevs/sawe/issues/55) (Trilha D+): a Fase 2, `dispatch_architect` (`architectural_review`, `reassessment`) em `sawe_orca.dispatch_pilot`, está integrada em `main` ([#57](https://github.com/A11yDevs/sawe/pull/57), `87d7f3b`), em fixtures, fora da `v0.6.0` e anteriores, e publicada na tag `v0.7.0`; o piloto operacional controlado da extensão em `A11yDevs/acessilia-toolbox#252`, com `implementation-report` via `gh` no Estágio 1, é o próximo passo da #55. A iniciativa #21 foi fechada como `COMPLETED` em 18/12/2026; a extensão do princípio da R21 a `architectural_review` e `reassessment` (payload fechado, só `COMMENT`, sem comentários inline) foi ratificada e implementada na [#42](https://github.com/A11yDevs/sawe/issues/42) ([#44](https://github.com/A11yDevs/sawe/pull/44), `f47738d`), fechada como `COMPLETED` em 18/12/2026 | Contém, do F03 e posteriores a `v0.3.0`: [#18](https://github.com/A11yDevs/sawe/pull/18) (`5c67a07`), [#19](https://github.com/A11yDevs/sawe/pull/19) (`e0cd222`), [#20](https://github.com/A11yDevs/sawe/pull/20) (`0beddc7`), [#26](https://github.com/A11yDevs/sawe/pull/26) (`e42bec4`), [#27](https://github.com/A11yDevs/sawe/pull/27) (`e27ba9f`), [#31](https://github.com/A11yDevs/sawe/pull/31) (`ebbdbe2`), [#32](https://github.com/A11yDevs/sawe/pull/32) (`6a435f2`), a modularização [#33](https://github.com/A11yDevs/sawe/pull/33)–[#35](https://github.com/A11yDevs/sawe/pull/35) (`1d7a14e`) e o piloto em fixtures [#36](https://github.com/A11yDevs/sawe/pull/36) (`d32d3e2`), todos em `v0.4.0`. A publicação de review não é composta por padrão; seus usos reais foram o piloto em sandbox controlado da #21 e o piloto operacional controlado de `technical_review` em `A11yDevs/acessilia-toolbox#331` na #47, sem piloto ativo em `A11yDevs/acessilia`. A qualificação técnica do conjunto integrado, a [#24](https://github.com/A11yDevs/sawe/issues/24), foi fechada em 18/12/2026, depois da verificação do C18 real. A [#25](https://github.com/A11yDevs/sawe/pull/25) (`39e4525`) consolidou esta documentação. |
| [#17](https://github.com/A11yDevs/sawe/pull/17) | fechada sem merge (2026-12-18), último HEAD `2f5e5b3` | Implementação anterior do F03 (0.4.0 candidata). Referência histórica secundária do desenho; o código vigente é o das #18–#20 e #26. |

Instalação, ativação e uso em piloto são fatos distintos de integração. Este repositório registra o código; qual versão está instalada, ativada ou em uso é decisão do mantenedor e não é deduzida daqui.

| Recurso | `v0.3.0` | `main` | Estado |
| --- | --- | --- | --- |
| Núcleo independente de domínio, composição por `runtimes` e `extensions` (F17) | sim | sim | em `main` e na tag |
| `sawe context` e leitura focalizada (F10) | sim | sim | em `main` e na tag |
| Avaliação de contratos de efeito versionados (núcleo e export documental) | não | sim, [#18](https://github.com/A11yDevs/sawe/pull/18) | em `main`, fora da tag |
| Aquisição canônica e admissibilidade das publicações de software | não | sim, [#19](https://github.com/A11yDevs/sawe/pull/19) | em `main`, fora da tag |
| Atribuição do review por regras CLIPS (`sawe_dev.attribution` 1) | não | contratos de review gravados com ela: `technical_review` na [#26](https://github.com/A11yDevs/sawe/pull/26), ampliado a `architectural_review` e `reassessment` na [#44](https://github.com/A11yDevs/sawe/pull/44) ([#42](https://github.com/A11yDevs/sawe/issues/42)); os gravados antes seguem a tabela em Python | em `main` e desde `v0.5.0` (incluindo `v0.6.0`, `v0.7.0` e `v0.7.1`); em `v0.4.0` e `v0.4.1` só `technical_review` |
| Realização, referência e aplicabilidade do review por regras CLIPS (`sawe_dev.realization` 1) | não | contratos novos de review, na mesma execução da atribuição: `technical_review` na [#31](https://github.com/A11yDevs/sawe/pull/31) ([#29](https://github.com/A11yDevs/sawe/issues/29)), ampliado a `architectural_review` e `reassessment` na [#44](https://github.com/A11yDevs/sawe/pull/44) ([#42](https://github.com/A11yDevs/sawe/issues/42)); os gravados antes seguem a tabela em Python | em `main` e desde `v0.5.0` (incluindo `v0.6.0`, `v0.7.0` e `v0.7.1`); em `v0.4.0` e `v0.4.1` só `technical_review` |
| Contrato de efeito no acompanhamento de software (`track`) | não | opt-in para `technical_review`, `architectural_review` e `reassessment` (`report_published` 1: `dev.technical-review@1`, [#20](https://github.com/A11yDevs/sawe/pull/20); `dev.architectural-review@1` e `dev.reassessment@1`, [#42](https://github.com/A11yDevs/sawe/issues/42)); as demais finalidades usam o caminho legado (transcript). `v0.4.0` e `v0.4.1` só têm `technical_review` | **parcial** (F03) |
| Recibo estruturado do review | não | publicador injetável, [#20](https://github.com/A11yDevs/sawe/pull/20); transporte REST só de comentário e política de piloto, testados em fixtures, [#36](https://github.com/A11yDevs/sawe/pull/36); host do piloto pela CLI real, em fixtures (`review_pilot`); primeiro ensaio real controlado em sandbox (`v0.4.1`, `marceloakira/sawe-r21-sandbox#1`, review `6420297740`), `committed`/`proven` por releitura independente, sem leitor de transcript no runtime ([#21](https://github.com/A11yDevs/sawe/issues/21#issuecomment-7857550228)); primeiro piloto operacional controlado de `technical_review` em `A11yDevs/acessilia-toolbox#331` (`6e3fdcc` → `develop@e19b5df`, review `6423382250` por `sawe-r21-acessilia-toolbox[bot]`), `committed`/`proven` por releitura independente, controles negativos e `ALREADY_CALLED` recusados sem POST, zero segredos no journal ([#47](https://github.com/A11yDevs/sawe/issues/47#issuecomment-7866664333), fechada como `COMPLETED` em 19/12/2026) | sem composição padrão; primeiro piloto operacional apenas de `technical_review` em `A11yDevs/acessilia-toolbox` (#47), sem piloto ativo em `A11yDevs/acessilia`; o piloto operacional controlado de `technical_review`, `architectural_review` e `reassessment` em `A11yDevs/acessilia-toolbox#332` foi concluído na [#53](https://github.com/A11yDevs/sawe/issues/53), fechada como `COMPLETED` em 19/12/2026; princípio da R21 ratificado para `technical_review` (#21, fechada como `COMPLETED` em 18/12/2026); extensão a `architectural_review` e `reassessment` ratificada e implementada na [#42](https://github.com/A11yDevs/sawe/issues/42) ([#44](https://github.com/A11yDevs/sawe/pull/44), `f47738d`; fechada como `COMPLETED` em 18/12/2026; payload fechado, só `COMMENT`, sem comentários inline; cada review só pelo seu par `(report_type, role)`) |
| Despacho com objetivo esperado (Trilha D, #49, fechada) | não | developer e reviewer com finalidade, objetivo e contrato gravados com o recibo, compostos só por `sawe_orca.dispatch_pilot`, em fixtures, [#51](https://github.com/A11yDevs/sawe/pull/51) (`9c82188`); architect (`dispatch_architect`: `architectural_review`, `reassessment`) do mesmo modo, [#57](https://github.com/A11yDevs/sawe/pull/57) (`87d7f3b`, [#55](https://github.com/A11yDevs/sawe/issues/55)) | developer e reviewer em `main` e desde `v0.6.0` (incluindo `v0.7.0` e `v0.7.1`), fora da `v0.5.0` e anteriores; architect em `main` e desde `v0.7.0` (incluindo `v0.7.1`), fora da `v0.6.0` e anteriores; `OrcaRuntime()` segue só com o `dispatch_developer` legado |
| Proteção contra leitura obsoleta (M17) | não | os três `track` (legado, por contrato e documental) só gravam na revisão julgada, [#27](https://github.com/A11yDevs/sawe/pull/27) (`e27ba9f`, [#23](https://github.com/A11yDevs/sawe/issues/23)) | em `main`, fora da tag; qualificação na [#24](https://github.com/A11yDevs/sawe/issues/24) |
| Planejamento simbólico (PDDL) | não | não | planejado |

<a id="fronteiras-e-composicao"></a>
## Fronteiras e composição

Quatro pacotes, com dependências apontando para o núcleo. Os testes de arquitetura (`tests/test_packaging.py`, `tests/test_composition.py`) verificam a direção.

| Pacote | Responsabilidade | Não conhece |
| --- | --- | --- |
| `sawe` | Work Units, recursos, snapshots, operações e tentativas, journal, transições, autorização, avaliação de resultados e de contratos, OPA e a CLI universal | Domínio, Orca, GitHub, ACP, LLMs |
| `sawe_dev` | O que issues, PRs, reviews, achados, gates de merge, variantes de ciclo de vida e efeitos significam | Qualquer integração concreta |
| `sawe_orca` | Operações e formatos concretos: Orca, GitHub, ACP, runtimes de agentes, e a composição com `sawe_dev` sob o comando `sawe` | — |
| `examples/documents` | Segundo domínio, local e sintético: extrair, validar, corrigir e exportar um documento. Usa só `sawe` | `sawe_dev`, `sawe_orca`, GitHub, ACP |

Um novo domínio não pode exigir alteração em `sawe`; `examples/documents` é o teste disso (`AGENTS.md`).

**Composição.** O host entrega o que é particular por `main(runtimes=[...], extensions=[...])` (`sawe.composition`), com objetos já construídos. Nada é importado por um nome configurado.

- Um `Runtime` é um domínio: o que um alvo significa, suas opções, observadores e capacidades executáveis, registradas explicitamente por adaptador e nome.
- Uma `Extension` é um namespace de comandos próprios. Namespace repetido ou reservado é recusado na montagem. Um efeito passa por `Context.perform`, o mesmo caminho de `sawe dispatch`.
- O perfil escolhe o domínio: o runtime com o nome da definição do domínio ou, na falta, o único capaz de executar algo que a definição declara. Nenhum ou vários é erro; não há padrão. Escolher não autoriza nada. Por isso todo comando com `--profile` exige a definição de domínio instalada, `sawe next` inclusive. Uma operação acompanhada só aceita perfil do próprio domínio.

**Perfis suportados.**

| Composição | Domínio | Comandos |
| --- | --- | --- |
| `sawe` instalado (CLI padrão) | Software (`sawe_orca` + `sawe_dev`) | `domain`, `profile`, `next`, `context`, `operation`, `status`, `doctor`, `reconcile`, `check`, `dispatch`, `demo` |
| `python examples/documents/documents_demo.py` (host de exemplo) | `documents-demo` | os universais aplicáveis e o namespace `document` (`sawe document inspect`) |

A CLI padrão não contém o segundo domínio; ele só existe no host de exemplo. `sawe demo` usa um domínio mínimo em memória, sem journal, Orca ou OPA.

<a id="capacidades"></a>
## Capacidades (F01–F17)

Os IDs F* identificam o planejamento, não pacotes. Uma capacidade só ganha subpacote quando tem uma fronteira coesa. Só F03, F10 e F17 têm documento próprio ([F03](f03-expected-effect-contracts.md), [F10](f10-operational-context.md), [F17](f17-domain-independence.md)). Para as demais, o nome é o vocabulário candidato do despacho do Architect (18/12/2026), e o mapeamento canônico do ID fica **a confirmar**. O estado vem do código de `main`: `integrada`, `parcial`, `proposta` ou `a confirmar`.

| ID | Capacidade | Estado | Onde está hoje | Nome de código candidato | Fonte |
| --- | --- | --- | --- | --- | --- |
| F01 | Motor de workflow | parcial; ID a confirmar | `sawe.transitions` (transições declaradas sobre fatos), `sawe.engine`, `sawe.managed.next_state` | `workflow_engine`, só se surgir um limite operacional verificável; não é o pacote `sawe` inteiro | código |
| F02 | Catálogo de capacidades | parcial; ID a confirmar | `sawe.domain` (definição do domínio, capacidades declaradas), `sawe.composition` (registro explícito por adaptador e nome) | `capabilities` | código |
| F03 | Verificação e reconciliação de efeitos | parcial | `sawe.effect_verification` (com `sawe.contracts` reexportando), `sawe.rules` e as regras `contracts.clp`/`witnesses.clp`; `sawe_dev.effect_verification` (com `sawe_dev.effects` reexportando) e `attribution.clp`/`realization.clp`; `sawe_dev.operations.effects` (caminho legado); `sawe_orca.publishing` e `runtime` (I/O) | `effect_verification`, no núcleo e no domínio de software ([abaixo](#modularizacao-f03)) | [F03](#contratos-de-efeito-f03) |
| F04 | Eventos do workflow | parcial; ID a confirmar | eventos e transições gravados por `sawe.journal` (`record_observation`, histórico de operações) | `workflow_events` | código |
| F05 | Coordenação de unidades de trabalho | parcial; ID a confirmar | `sawe.coordination` (reservar, conferir de novo, tentar, registrar), `sawe.work_unit`, exclusividade no journal | `work_coordination` | código |
| F06 | Planejamento simbólico | proposta | nenhum módulo; `sawe.opa` só prevê trocar o validador por PDDL | `planning` | [roadmap](roadmap.md#planejamento-simbólico-pddl) |
| F07 | Execução e replanejamento | parcial; ID a confirmar | `sawe dispatch` (`sawe.cli`, `Context.perform`) e o acompanhamento de operações externas; não há replanejamento | `execution_loop` | código, [roadmap](roadmap.md#execução-supervisionada-e-autorização) |
| F08 | Transferência de contexto entre agentes | a confirmar | nada próprio; a mais próxima é a reconstrução de contexto da F10 | `handoff` | — |
| F09 | Métricas e observabilidade | proposta; ID a confirmar | nenhum módulo; só os traços `derivation.runs` dos contratos | `telemetry` | — |
| F10 | Reconstrução de contexto operacional | integrada | `sawe.context`, `sawe_dev.context`, `sawe_dev.projection` | `context` (já é o nome) | [F10](#observacao-e-contexto-f10) |
| F11 | Governança de releases | a confirmar | nada no código; tags e qualificação seguem o processo da [#24](https://github.com/A11yDevs/sawe/issues/24) | `release_governance` | — |
| F12 | Adoção e registro de trabalho | parcial; ID a confirmar | `operation register` e a adoção única e exclusiva em `sawe.journal` | `work_adoption` | código |
| F13 | Autorização de operações | parcial; ID a confirmar | `sawe.authorization`, `sawe.opa` e as políticas Rego | `authorization` (já é o nome) | código, [política](#política-e-regras) |
| F14 | Atestação de execução e atribuição | parcial; ID a confirmar | `sawe_orca.transcript`, `opencode`, `pi`; `sawe_orca.managed.evidence`; o recibo do publicador (`sawe_orca.publishing`) | `runtime_attestation` | código |
| F15 | Supersessão de trabalho | parcial; ID a confirmar | `supersedes` e `considers` entre relatórios (`sawe_orca.acp`, `sawe_dev.findings`); `operation close --reason superseded` | `supersession` | código |
| F16 | Vínculo entre issue e PR | parcial; ID a confirmar | `sawe_dev.units` (`associate`), `issue_association` em `runtime` | `issue_pr_linking` | código |
| F17 | Independência de domínio | integrada | princípio transversal: direção das dependências, `sawe.composition`, `examples/documents` | nenhum; não pede pasta | [F17](#fronteiras-e-composição) |

**Sobreposições.**
- *F14 e F03:* a F14 diz de onde vem a evidência de uma execução (transcript, sessão, recibo do publicador). A F03 usa essa evidência para julgar se um efeito aconteceu e é desta tentativa. Por exemplo, `managed.evidence` (F14) alimenta `_produced` e `effects()` (F03 legado), e o recibo de `publishing` (F14) alimenta `sawe_dev.effects.locate` (F03 por contrato).
- *F15 e F03:* `supersedes` ordena relatórios (F15) e também sustenta a continuação de uma correção (`findings_answered`).
- *F12, F05 e F16:* `register` adota uma operação (F12), a exclusividade a coordena (F05), e a associação liga a issue ao PR (F16).
- *F13 e F03:* OPA autoriza (F13). Nunca prova efeito (F03).
- *F01 e F07:* as transições decidem a elegibilidade (F01), e `dispatch` executa (F07).

**Extensão por domínio.** Um domínio fornece o que é seu sem editar o núcleo. Entrega um `Runtime` a `main(runtimes=[...])` e, para contratos, um catálogo de efeitos, a sua função `look` e os callbacks de `evaluate` (`contested`, `refuted`, `admits`, `traces`). Também entrega, se quiser, módulos CLIPS próprios (`Module`), carregados depois de `sawe.witnesses`. `examples/documents` faz isso sem importar `sawe_dev` nem `sawe_orca`.

<a id="modularizacao-f03"></a>
### Modularização da F03 (em `main`, #33–#35, `1d7a14e`)

**Organização de código, não semântica:** nada aqui mudou resultados, manifestos ou digests. Veio em três PRs integrados: este documento ([#33](https://github.com/A11yDevs/sawe/pull/33), `3caa55a`), a extração funcional Python ([#34](https://github.com/A11yDevs/sawe/pull/34), `d8cc7cc`) e a árvore `rules/` ([#35](https://github.com/A11yDevs/sawe/pull/35), `1d7a14e`). O oráculo de resultados ficou idêntico antes e depois.

**Extração funcional (#34).**
- O código do núcleo está em `sawe.effect_verification.contracts` (vínculo, catálogo, forma, versões, digest, expressões) e `sawe.effect_verification.evaluate` (testemunhas, composição, avaliação, evidência anterior, `brief`). O de software está em `sawe_dev.effect_verification.reviews`.
- `sawe.contracts` e `sawe_dev.effects` não definem nada: reexportam explicitamente os mesmos objetos, com o mesmo `__all__`. `sawe_dev.effects` reexporta também os nomes privados que os testes comparam entre os avaliadores. Quem substitui um nome de módulo num teste (`JUDGMENT`, `_shown`, `RULES`) faz isso no módulo onde ele é lido.
- Na #34 as regras ficaram nos caminhos de antes, apontadas a partir do pacote pai; a #35 as moveu para `rules/`.
- `tests/test_effect_verification.py` confere a identidade das reexportações e que cada nome é definido num só lugar. Também exercita um terceiro domínio mínimo, de implantações, com catálogo, `look` e um módulo CLIPS próprios, sem nada novo no núcleo.

```mermaid
flowchart TD
    Orca["sawe_orca"]
    Software["sawe_dev.effect_verification"]
    Documentos["examples/documents"]
    Nucleo["sawe.effect_verification"]
    Motor["sawe.rules"]
    Orca --> Software
    Orca --> Nucleo
    Software --> Nucleo
    Documentos --> Nucleo
    Nucleo --> Motor
    Software --> Motor
    Documentos --> Motor
```

As setas apontam no sentido dos imports. Não há import inverso, e `examples/documents` não conhece `sawe_dev`.

| Arquivo antes da modularização | Responsabilidade | Onde está |
| --- | --- | --- |
| `src/sawe/contracts.py` | vínculo, catálogo, validação, versões, digest, expressões; testemunhas; composição e avaliação; `brief` | `sawe/effect_verification/contracts.py` (vínculo, catálogo, validação, versões, digest, expressões) e `evaluate.py` (testemunhas, composição, avaliação, evidência anterior, `brief`); `sawe.contracts` é a reexportação explícita |
| `src/sawe/rules.py` | o executor CLIPS único: ambiente por chamada, cópia privada, limites, digest | `sawe.rules`, usado pelo software e pelos documentos |
| `src/sawe/contracts.clp`, `witnesses.clp` | regras genéricas de composição e o vocabulário das testemunhas | `src/sawe/effect_verification/rules/`, com os mesmos bytes, nomes e versões (#35) |
| `src/sawe_dev/effects.py` | `technical_review`, catálogo de software, seleção por manifesto, `locate`, fatos de atribuição e realização, decodificação, refutação do review | `sawe_dev/effect_verification/reviews.py`; `sawe_dev.effects` é a reexportação explícita |
| `src/sawe_dev/attribution.clp`, `realization.clp` | atribuição e as três dimensões do review | `src/sawe_dev/effect_verification/rules/` (#35) |
| `examples/documents/documents.clp` | regras do exemplo documental | `examples/documents/rules/` (#35) |
| `src/sawe_dev/operations.py` (`effects()`) | `findings_answered`, `report_published` e `head_advanced` do caminho legado | no mesmo lugar; o contrato de `findings_answered` está adiado (abaixo) |
| `src/sawe/managed.py`, `journal.py` | guarda de terminais (`admitted`), transações, revisão (M17) | no mesmo lugar |
| `src/sawe_orca/runtime.py`, `publishing.py`, `github.py`, `acp.py` | I/O, aquisição, cobertura, ACP, publicação, aplicação com M17 | no mesmo lugar; o domínio recebe fatos normalizados |

**Por que `rules/` e não manter os `.clp` ao lado dos módulos.** Ao lado dos módulos, as regras funcionam e já são empacotadas por `*.clp`. Com a extração em subpacotes, isso deixaria os recursos do núcleo na raiz de `sawe` e a implementação em `sawe/effect_verification`. A pasta `rules/` põe cada regra no pacote que detém a sua semântica, sem mudar `defmodule`, nomes de manifesto, versões ou ordem de carga. A alternativa era adiar a mudança; a #35 demonstrou os mesmos digests e resultados.

**Árvore `rules/` (#35).**
- Cada `.clp` está na pasta `rules/` ao lado do módulo que o nomeia, com os mesmos bytes, `defmodule`, nomes de manifesto, versões e ordem de carga. Os digests das regras e os resultados não mudaram.
- O módulo nomeia cada arquivo por um caminho fixo, `Path(__file__).parent / "rules" / "<nome>.clp"`.
- `pyproject.toml` empacota `rules/*.clp` de cada pacote. `tests/test_packaging.py` confere que toda regra está numa pasta `rules/` de um pacote e é nomeada pelo módulo ao lado. A lista de regras e as guardas de vocabulário do núcleo percorrem as subpastas.
- `examples/documents/rules/documents.clp` é a regra do exemplo documental, carregada pelo `documents_demo.py` ao lado.

**Decisões deste recorte.**
- `findings_answered` continua no caminho legado em Python. O contrato fica adiado (ver [a caracterização](#findings-answered)). Disposição confirmada pelo mantenedor; a [#29](https://github.com/A11yDevs/sawe/issues/29) foi fechada em 18/12/2026.
- A modularização não muda versão de regra nem digest. Uma divergência inevitável vai ao Architect e ao mantenedor antes de qualquer versão ou migração.
- O princípio da R21 foi ratificado (ver abaixo).

<a id="modelo-e-journal"></a>
## Modelo e journal

**Modelo (F17).** Uma Work Unit é a identidade durável de um trabalho, sem sintaxe de issue ou PR; sua identidade não muda quando uma associação aparece. Recursos são `ResourceRef` (namespace, tipo, identificador opaco). Um snapshot reúne as revisões relevantes (`head`/`base` em software; fonte e estrutura no documental). Fatos são trivalentes (`true`, `false`, `null`): a ausência de um fato requerido impede a conclusão positiva. Uma operação é intenção material; a tentativa é a execução concreta, com identificadores externos.

**Quatro dimensões da operação, independentes.** Nenhuma é deduzida de outra.

| Dimensão | Valores |
| --- | --- |
| Worker | `running`, `ended`, `unknown` (e a alegação do próprio worker, mantida como alegação) |
| Entrega | `confirmed`, `associated`, `consistent`, `none` |
| Objetivo | `proven`, `unmet`, `unproven`, `pending` |
| Conformidade | `compliant`, `non_compliant`, `unknown`, com verificações `satisfied`, `violated`, `conditional`, `unknown` |

Invariantes preservadas (F17 I01–I10): o fim do worker não prova entrega, e a entrega não prova o objetivo; efeito esperado não é fato por previsão ou por sucesso do comando; atribuir uma entrega à tentativa exige evidência, nunca coincidência de horário; objetivo e conformidade são independentes (`proven` convive com `unknown`); violação observada não vira compatibilidade por política; operação possivelmente ativa ou incerta não é repetida nem libera o recurso sem reconciliação; abandono exige autoridade, evidência de término e motivo.

**Journal.** SQLite único em `~/.local/state/sawe/journal.db` (`XDG_STATE_HOME`; `--state-dir` substitui), fora do diretório de configuração.

- Registro de operações com chave semântica (independente de modelo e agente), tentativas e estados `intended → submitted → worker_completed → committed/failed`. `uncertain` fica protegido contra repetição automática. `sawe reconcile` pergunta ao Orca por cada dispatch pelo seu id e nunca transforma o término do worker em sucesso da tarefa; o que não pôde ser lido é `unavailable` e mantém a reserva.
- O formato é versão e estrutura (`user_version`). Um arquivo de outro formato, como os das versões anteriores à 0.2.0, é recusado sem alteração e não há importação. Versões anteriores também falham ao abrir o formato novo, mas isso é só uma guarda: cada versão usa o seu diretório de estado e nunca duas versões usam o mesmo.
- Um recurso exclusivo tem um escritor, despachado pelo SAWE ou registrado a partir do Coordinator. No Orca é um diretório de um host, qualquer que seja o seletor: duas workspaces no mesmo diretório são o mesmo recurso. Despacho cuja worktree o Orca não identifica é recusado, e também qualquer despacho enquanto um escritor registrado estiver em worktree desconhecida. O **registro** nunca é recusado por isso (o trabalho já começou): `resource_conflict` lista quem mais pode estar escrevendo. A garantia cobre o que está no journal, não o que ninguém registrou, e não é lock distribuído.
- F10 e F03 não alteraram o schema (decisões D05/R23); registros de operação evoluem de forma aditiva em JSON.

**Compatibilidade.** `0.2.0` é a fronteira incompatível com os formatos experimentais anteriores. O procedimento histórico de transição está em [F17 §8.4](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f17-domain-independence.md#L213-L222) e só se aplica com autorização do mantenedor. Entre `0.2.1` e `0.3.0` o journal não muda. Esta documentação não deduz o estado de sessões ou workers de versões antigas.

<a id="operacao-e-guardas"></a>
## Operação e guardas

**Autoridade.** Recomendação, autorização, estado do worker, efeito observado, atribuição e objetivo são coisas separadas.

- `sawe next` nunca escreve no GitHub nem despacha; `request_merge_decision` só significa que um humano pode ser consultado. Mas `next` **grava** no journal a Work Unit que viu.
- Perfil e domínio não carregam autorização. Campos de autorização (`approved`, `expires_at`, atestações) são recusados no perfil e vivem no arquivo de autorização, de responsabilidade humana (`pilot.json`; `--authorization`, com `--config` como alias). Uma autorização pode vincular-se a perfil, alvo, digest de parâmetros e limite de capacidade; autorização que não corresponde é recusada. Um arquivo de autorização registra uma decisão humana e **não é fronteira de segurança**: um processo do mesmo usuário com acesso a shell e arquivos pode contorná-lo ou chamar o Orca diretamente.
- Opções só valem pelo nome inteiro, em todos os comandos e extensões (`allow_abbrev=False`): uma abreviação passaria por uma regra de permissão que procura o nome (Q01).

**Modo de observação e superfície de execução supervisionada.** São separados.

| Superfície | Comandos | O que faz |
| --- | --- | --- |
| Observação | `next`, `context`, `status`, `doctor`, `reconcile`, `check`, `operation register/track/associate/show` | Lê Orca, GitHub e agentes; só o journal local é escrito. `check` avalia a política sem executar. |
| Execução supervisionada, só humana | `dispatch --live`; `operation close` | Só depois da política e de autorização vinculada. `dispatch` sem `--live` observa. Um agente (Coordinator) não recebe essas permissões. |

`integration/opencode/coordinator-sawe.json` traz as regras do Coordinator para o OpenCode: permite `register`, `track`, `associate` e `show`; nega `close` e todo `sawe dispatch` (uma regra vê o comando como foi escrito, e o shell ainda poderia transformar `--li""ve` em `--live`). Isso restringe um agente, não um processo. O piloto fica somente leitura por padrão, nenhum teste ou CI lança worker real, e a integração com o Orca real não é exercitada no empacotamento. Habilitar execução autônoma continua adiado até haver configuração confiável, inventário, autorização e fronteiras de runtime implementados e testados.

**Inventário e capacidade (Q03).** A capacidade conta todas as páginas da lista de workers do Orca, qualquer que seja o estado. Uma vaga é liberada por `exited` e, em `main` e na tag `v0.7.1` (`b02164c` sobre `93a4bf5`, [#62](https://github.com/A11yDevs/sawe/pull/62); [#60](https://github.com/A11yDevs/sawe/issues/60), [#61](https://github.com/A11yDevs/sawe/pull/61), `38b023b`, opção Q03-A, fora da `v0.7.0` e anteriores), só com inventário completo, por um `unverifiable` cujo registro prova pela estrutura que não ocupa recurso: transferido ao sucessor (`liveness.reason == "handed_on"` e `projection.resource.state == "transferred"`, Q03-R1) ou nunca materializado (`projection.resource.state == "absent"`, `projection.resource.reason == "not_materialized"` e `workerState` em `failed`, `cancelled` ou `stopped`, Q03-R2), nos dois casos com as chaves `terminalState` e `agentTerminalHandle` presentes e nulas. Qualquer outro `unverifiable` continua ocupando vaga, inclusive os de terminal `retained` (`owned` ou `external`), e o texto livre de `liveness.detail` nunca libera vaga. Página que falha, repete ou contradiz outra, inclusive o mesmo dispatch listado com outra classificação, ou um Orca que listou um único Run por ser chamado de um terminal ligado a ele, tornam o inventário incompleto: prova quem está lá, nunca que ninguém mais está, nada é despachado e nenhum `unverifiable` libera vaga. `sawe status` e `sawe doctor` mostram as páginas lidas, se foram todas e, com inventário completo, quantos não ocupam vaga e por quê (`non_occupying`). Como o Orca chamado de um terminal ligado a um Run lista só aquele Run, na `v0.7.1` o wrapper de `dispatch_pilot` é invocado fora de sessão vinculada a Run, sem `ORCA_AGENT_SESSION_ID` e `ORCA_AGENT_SESSION_SPAWN_TOKEN` (Q03-R5); em `main`, depois da [#64](https://github.com/A11yDevs/sawe/issues/64) (P072-R2, fora da `v0.7.1` e anteriores), `Orca._run` tira essas duas variáveis só do `orchestration worker-list` e mantém o ambiente de todos os outros comandos, inclusive o `worker-start`, que as exige. Em ambos, `scope.source == "all"` continua obrigatório. Q04 (`ended()` e a consulta por id) não mudou. As páginas são lidas em sequência, portanto não são um retrato de um instante. `next` e `operation` não leem o inventário; o acompanhamento de um dispatch conhecido usa a consulta direta por id.

**Correções do piloto `acessilia-toolbox#252` (P072).** Em `main`, pela [#64](https://github.com/A11yDevs/sawe/issues/64) (fora da `v0.7.1` e anteriores), quatro achados do piloto `--live` da `v0.7.1` foram corrigidos. P072-R1: `publish_review` ganha o fato `execution_publishable`, verdadeiro para um worker em execução ou visto `exited` com `state == "succeeded"`, sem depender de `liveness.source`; `execution_running` continua literal, a política `orca-pilot` exige `execution_publishable` (`EXECUTION_NOT_PUBLISHABLE`), e `Publishing._execute()` exige `execution_publishable` em vez de `execution_running`, de modo que uma política que ainda exija `execution_running` continua recusando um worker já encerrado; `execution_verified` e `operation_open` seguem obrigatórios. P072-R2: o ambiente de `worker-list`, acima. P072-R3: quando o Orca falha, a mensagem de `OrcaError` traz `error.code` e `error.message` do JSON em `stdout`, com `stderr` em primeiro, truncada em 300 caracteres, sem nada mais de `stdout`. P072-R4: `launched()` lê também `launch.effective` na raiz do recibo de `worker-start --full`; um campo em que este e `startOptions.launch.effective` divergem fica `None`, e `launch.requested` nunca é lido. Ficam como pendências conhecidas: o fato `unused` de `PurposedDispatch`, que continua fail-closed para operações `not_committed`, `failed` ou `abandoned` (achado 3b); o GitFlow com base `develop`, em que `closingIssuesReferences` vem vazio e `pr_basis` fica `declared` (achado 4); e uma `implementation` sem contrato em `claude`, que fica em `worker_completed`/`unproven` e mantém `sawe next` em reconciliação (achado 5).

**Liveness (Q04).** Um worker visto encerrado é tratado como encerrado enquanto o Orca não responde, a menos que tenha sido visto de outro modo desde então: ele pode ter retomado, e só um novo término o assenta. Término não é deduzido por sumir da primeira página nem pela alegação do executor.

**Qualificação 0.2.1 (Q01–Q06).** Os critérios, o procedimento por versão e os registros específicos da época continuam na [fonte histórica](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/v0.2.1-operational-qualification.md). Esta documentação não cria nova campanha de ativação.

<a id="fluxo-de-software-next"></a>
## Fluxo de software: `sawe next`

`sawe next OWNER/REPO#PR --profile NAME` lê uma PR e seus relatórios ACP publicados e responde com uma decisão.

1. **Evidência** (`sawe_orca.github`, `sawe_orca.evidence.collect_reports`, `sawe_dev.published`). Comentários e reviews são lidos página a página e `publications.coverage` diz quanto de cada lista foi lido. Uma lista é inteira só se toda resposta disser que é desta PR, no mesmo HEAD e base, e quantos itens existem, sempre igual. Isso é conferido onde a leitura entra, qualquer que seja o adaptador. Lista que pode não estar inteira deixa a lacuna `comments_not_read` ou `reviews_not_read`: o que foi lido conta, e o que dependeria do resto é desconhecido. Publicação contada de dois modos fica em nenhum (`conflicting_versions`). Review não submetido é `withheld`; um cujo estado, data ou commit o GitHub não informa, ou cujo commit não é o do relatório, e qualquer publicação cujo número é de outra, nada conclui: o relatório aparece como `unsustained`, ou a cópia em `inadmissible_copies` se outra o sustenta. `next`, `context` e `operation track` partem desta mesma leitura (#19). Recusado vai para `rejected_reports` e não sustenta fato; se é desta PR, mantém desconhecidas as afirmações de ausência até que um relatório do Architect que o referencie conclua.
2. **Identidade e relações** (`sawe_orca.acp`). Um achado é identificado pelo relatório que o originou. Id repetido é o mesmo achado só se as `references` ACP tipadas levam de volta àquele relatório. Só `supersedes` substitui um relatório, do mesmo papel e publicado antes; o que se nomeia é uma publicação, e se ela não se sustenta, outra cópia não lhe empresta id nem data (`reference_without_force`). `considers` leva um relatório em conta enquanto não for editado; a conclusão do Architect consolida os achados do Reviewer assim, nunca o contrário. `responds_to` é a resposta do Developer à publicação que nomeia e não resolve nada; se essa publicação não é encontrada ou não se sustenta, o achado fica onde estava e `findings_answered` é desconhecido. `report_links` do perfil pode confirmar uma relação que o mantenedor ratificou. Sem relação, relatórios nunca são ordenados por horário ou ordem de coleta.
3. **Fatos** (`sawe_dev.findings`). Cada achado é classificado pela observação que prevalece: `open`, `awaiting_reassessment`, `revalidation_required`, `resolved`, `not_blocking`, `unknown`. Uma precondição exige prova positiva.
4. **Decisão** (`sawe_dev.observation`). Fatos dos achados e gates da PR formam uma base; `next`, `merge_ready`, `blocked` e `transitions` saem da mesma avaliação, em ordem de precedência.

`next_kind` diz como ler `next`; só `action` é recomendação.

| `next_kind` | Significado |
| --- | --- |
| `action` | A primeira transição cujas precondições estão todas provadas |
| `pending_stage` | Nomeia o que ainda não foi reportado; nenhuma precondição foi avaliada |
| `waiting` | `await_operation` (uma operação pode estar em curso) ou `gates_pending` |
| `reconciliation` | Evidência ou operação que um humano precisa assentar |
| `terminal` | PR integrada ou fechada |

- **Entrega até o HEAD atual** (`sawe_dev.lifecycle.delivered`): para provar a etapa de entrega, um `implementation-report` publicado e admissível deve alcançar o HEAD atual, diretamente ou por uma cadeia de `correction-report` publicados e admissíveis ligados por `previous_head_sha`. Um relatório de HEAD anterior, sem essa cadeia, não basta. Se apenas a base avançar, essa etapa de entrega dispensa nova publicação; pareceres e gates têm regras próprias de aplicabilidade.
- Uma transição cujo trabalho uma operação aberta **conhecida** já faz não é elegível (`operation_in_progress`); se só pode estar fazendo, é `operation_overlap_unknown`. `engaged` diz a operação e o motivo. Cobre só operações registradas e não é lock.
- `impediments` repete `blocked` e diz o que remove cada um: `human`, `correction`, `report`, `wait`, `evidence`.
- **Variantes** (`sawe_dev.variants`, `variants` do perfil): a classe do trabalho é o prefixo Conventional Commits do título, conferido com os arquivos. Quando a classe não pode ser verificada o ciclo completo é mantido (`classification_unresolved`). Título e caminhos podem provar impacto arquitetural, nunca sua ausência: omitir as etapas exige a linha `Architectural impact: none` na PR e nenhuma condição contradizendo.
- **Checks exigidos**: lidos do GitHub a cada chamada, com a aplicação a que cada um está presa; `required_checks` do perfil só acrescenta. `required_checks.status` é `passed`, `not_required`, `failed`, `action_required`, `missing`, `pending` ou `unknown`; só os dois primeiros satisfazem o gate.
- **Validação normativa**: ACP é opcional no núcleo, não neste adaptador. Sem `acp_validator`, ou se ele não roda, os relatórios aparecem com `verified: false`, não completam etapa, não sustentam fato e levam a `reconciliation`.
- `--compact` é uma projeção determinística (`sawe_dev.projection`) da saída detalhada: a decisão, seus impedimentos e referências; `findings` lista os não assentados e `finding_counts` quantos há em cada estado.

<a id="observacao-gerenciada"></a>
## Observação gerenciada de operações

O Coordinator despacha; o SAWE registra e acompanha. Nada aqui inicia, interrompe ou autoriza worker: Orca, runtime e GitHub são lidos, e só o journal local é escrito.

```sh
sawe operation register OWNER/REPO#N --profile NAME --dispatch ctx_… --purpose correction --finding KEY
sawe operation track ctx_… --profile NAME
sawe operation associate ctx_… --profile NAME --pr N
sawe operation show ctx_…
sawe --authorization FILE operation close ctx_… --profile NAME --reason "…"   # HUMAN ONLY
```

- `N` é a PR, ou a issue enquanto não há PR. A Work Unit da issue mantém a identidade quando a PR aparece. A associação guarda como se sabe e só evidência nova a fortalece: `declared`, `closes_issue`, `created_by_operation`. Uma Work Unit tem uma PR; a segunda é recusada.
- `register` tira o snapshot inicial (HEAD e base) e guarda as permissões do perfil esperado com a data; um dispatch é uma operação, e registrar de novo devolve o primeiro registro (recusa se alvo, finalidade, achados, snapshot ou autorização diferem). Papel que escreve prende sua worktree. Se o registro falha, registre de novo: nunca repita o despacho.
- `config.operations` do perfil diz o que cada finalidade significa (`roles`, `purposes`, efeitos `head_advanced`, `report_published`, `findings_answered`).
- `track` mantém as respostas separadas: `compatibility`, `configuration`, `divergences`, `worker`, `delivery` (`confirmed`, `associated`, `consistent`), `snapshots` (`initial`, `delivered`, `current`), `objective` (`proven` exige toda a evidência vinda desta operação, com entrega confirmada) e `compliance` (`compliant` exige todas as verificações `satisfied`).
- **Fim do worker e objetivo comprovado.** `worker_completed` quer dizer que o worker acabou: libera o escritor, não diz que algo foi entregue ou resolvido. Uma operação comprovada e aceita em todo lugar fica `committed` e continua assim quando o HEAD avança (é histórico, não prontidão). No acompanhamento legado de software, uma operação aberta passa a `failed` quando o término foi reconhecido, há ao menos um efeito esperado e todos foram avaliados como `false`, a entrega é `none` e o estado declarado pelo worker é diferente de `succeeded`, inclusive quando esse estado está indisponível (`sawe.managed.next_state`; operações com contrato versionado não usam esta condição). Uma lacuna material, como uma lista lida em parte, pode deixar um efeito indeterminado (`null`). Como indeterminado não é `false`, a condição não se cumpre: com o worker encerrado, a operação fica em `worker_completed`, sujeita à reconciliação. Ali, o que não está `committed` nem `failed` segura as transições: `operation_outcome_unproven` ou `operation_not_accepted`. A entrega pode estar provada com a conformidade desconhecida: as duas nunca se fundem, e aceitar `unknown` (`operations.compliance` do perfil) deixa o trabalho seguir, mas o registro continua `unknown`.
- `close` observa de novo. Recusa operação cujo worker não é sabidamente encerrado, que está provada e aceita, ou cuja PR não foi lida inteira. Exige autorização com `authority_id` e a capacidade `abandon_operation`, vinculada à tarefa; o journal guarda autorização, motivo e a última observação. Abandono não é sucesso nem reescreve o histórico.
- **Prova de entrega** (`evidence`): identificador da publicação, respondido enquanto o GitHub a data, a um comando que o runtime registrou como `succeeded`, que `published` nesta PR e não perguntou mais nada ao GitHub (`exclusive`); conteúdo `unedited` desde então; e, para reviews, o commit do relatório (`snapshot`). É o que o runtime registrou, não uma assinatura: um agente que forja a saída dos próprios comandos não é detectado. A confirmação vale para uma publicação e o texto que ela tinha (`proofs`); edição ou republicação exige nova prova; enquanto a publicação não está, não foi lida ou não é admissível, a prova fica como histórico (`lapsed`).
- O que cada runtime mostra: OpenCode (perfil carimbado pelo harness, permissões e regras de sessão, modelo e entregas); Pi (sem perfis nomeados nem configuração de permissões; modelo e entregas); Claude Code (perfil ausente das transcrições de workers iniciados pelo Orca, só o modo de permissão, entregas não lidas).
- Limites conhecidos: ACP não tem campo que ligue um relatório à operação, então esse vínculo não é afirmado; `gh pr review` não imprime identificador, então um review publicado com ele fica no máximo `associated`; uma PR nomeada por variável, ou um script que publica, não é reconhecida; um commit só conta quando `git commit` ou `git push` o imprimiu (ou um `git commit` silencioso estava em curso à data e o mesmo comando o listou); a sessão é procurada no diretório do worker, então acompanhe antes de remover a worktree; transcrições são lidas em memória e o journal só guarda perfis, modelos, regras de sessão e a contagem de recusas por ferramenta; o arquivo de autorização é registro, não fronteira de segurança.
- **Despacho com objetivo esperado (#49, Fase 2, em fixtures).** Um `dispatch_developer` (`implementation`, `correction`), `dispatch_reviewer` (`technical_review`) ou, desde a #55 e fora da `v0.6.0`, `dispatch_architect` (`architectural_review` com `dev.architectural-review@1`, `reassessment` com `dev.reassessment@1`) com finalidade, composto só pelo host dedicado `sawe_orca.dispatch_pilot`, grava o objetivo esperado na reserva (com `started_at`, `run` e o que foi lançado ainda nulos) e o vincula à execução junto com o recibo, na mesma transação (`Journal.record_receipt(..., expectation=...)`), sem mudar o schema. `run` só vem do recibo, e é nulo se falta ou se o recibo se contradiz; o agente e o modelo lançados só vêm de `startOptions.launch.effective`, nunca do que foi pedido. Se esse vínculo falha, o recibo e o `dispatch_id` ficam gravados e a operação fica `uncertain`. Uma operação assim é acompanhada como uma registrada pelo Coordinator (`is_followed`: `origin` externo, ou objetivo com finalidade): `track`, `publish`, `context`, `_held` e `reconcile` a tratam igual, e uma sem `dispatch_id` é recusada. Um reviewer ou um architect não prende worktree, mas ela é verificada de novo logo antes do início; ambos só são despachados numa PR aberta, com HEAD e base congelados e sem achados, e o architect é decidido pelos mesmos 11 fatos do reviewer, numa regra própria da política (`architect_dispatch`). A chave da operação é a finalidade e, numa PR, HEAD, base e achados: quem executa não muda o trabalho. Olhar não grava nada; o despacho legado sem finalidade, do `OrcaRuntime()` padrão, continua sem objetivo esperado, e não é usado em execução real.

Chaves opcionais de `config` do perfil: `acp_validator`/`acp_validator_python`, `report_links`, `finding_links`, `variants`, `required_checks`, `human_stages` (padrão `["merge"]`) e `transitions` (substitui as transições padrão; precondições explícitas são obrigatórias). Os perfis de referência estão em `integration/profiles/`.

<a id="observacao-e-contexto-f10"></a>
## Observação e contexto (F10)

`sawe context TARGET --profile NAME [--compact] [--dispatch ctx_…]` responde, numa consulta, o que se sabe agora sobre uma Work Unit, de onde, a que revisão e o que não se sabe. É calculado a cada consulta, não é armazenado e não autoriza nada. O domínio o oferece por um método `context`; `sawe.context` dá a forma e a parte vinda do journal; `examples/documents` é o segundo domínio que o implementa. Está **em `main` e na tag `v0.3.0`**.

- **Sem escrita.** O journal é copiado para a memória numa transação somente leitura e não é criado se não existe. O SQLite pode deixar o `-shm` e um `-wal` vazio ao lado dele (decisão ratificada: `mode=ro`, `query_only`, nunca `immutable`, sem checkpoint). `next`, ao contrário, grava a Work Unit que viu.
- `now` é a resposta de `sawe next`: o mesmo cálculo. Se algo de que ele precisa (journal, GitHub ou validador ACP) não foi lido, `next_kind` é `unavailable`, sem transição nem prontidão (`unread`, `partly_read`); o observado permanece. `partly_read` ao lado de uma resposta quer dizer que o que falta não a altera.
- `sources` diz sobre o que cada fonte foi perguntada e quando (`at`; `until` se foram várias chamadas). Não é um retrato único. `published_at`, `recorded_at` e `about` são quando o relatório foi publicado, quando o journal foi escrito e a revisão.
- Cada operação mostra o que o journal gravou (`recorded`) ao lado do que o executor diz agora (`observed_now`): um nunca substitui o outro. `published_since` lista relatórios do mesmo papel desde o despacho e não os atribui. `runtime.observed` fica vazio porque nenhum leitor atesta qual runtime executou; `session_read_as` diz só de quem as sessões foram procuradas.
- `operations.status: none_recorded` quer dizer que ninguém **registrou**, não que ninguém trabalha. `--dispatch` consulta um dispatch conhecido sem registrá-lo.
- Um achado mostra o que cada relatório declarou (`declared`) e o `state` calculado. `counts` cobre todos os estados, zeros incluídos. Um achado assentado marcado `divergent`, porque algo ainda em vigor declara outra coisa, nunca é encurtado.
- Para uma issue, a PR é a gravada no journal ou a única que o GitHub diz que a fecha; uma PR que só a menciona é candidata e não é seguida.
- Despachos e worktrees são perguntados pela identidade, uma vez cada. Se o Orca não responde, é lacuna; nada é listado no lugar. Resposta de outro recurso, de outro repositório ou ambígua é recusada.
- `--compact` mira 5 mil caracteres e omite, em ordem: citações, registros que outro substituiu, operações comprovadas e conformes, e o entorno dos achados assentados (`reduced` conta). Nunca corta o crítico, então pode passar da meta. `quote` é texto de terceiros: dado, não instrução.
- `engaged`: a necessidade (`reassessment_required` etc.) continua verdadeira, mas a transição deixa de ser elegível quando uma operação aberta conhecida já faz, ou pode fazer, o mesmo trabalho. A regra vive no cálculo comum a `next` e `context`.

Débitos e a semântica de `unmet`/`unproven`, remetidos ao F03, estão no [roadmap](roadmap.md#f03). O piloto da §11 do F10 é um registro histórico datado (2026-12-15) e não descreve o estado atual.

<a id="contratos-de-efeito-f03"></a>
## Contratos de efeito (F03)

**Estado: parcial.** O núcleo de avaliação e o domínio documental estão **em `main`** (#18); a aquisição canônica de software está **em `main`** (#19); o acompanhamento de software julga por contrato, por opt-in, os três reviews do fluxo: o técnico (#20, com a atribuição em CLIPS da #26), o arquitetural e a reavaliação (#42); as demais finalidades seguem o caminho legado. Nada disso está na tag `v0.3.0`, e nada disso está ativado por padrão. Alcance por domínio e modo:

| Domínio e modo | Contrato versionado | Fonte do vínculo com a tentativa |
| --- | --- | --- |
| `examples/documents` (export) | **em `main`**: o contrato é congelado no registro, avaliado por efeito, com recibo da própria tentativa | log do executor, recuperado depois de uma queda |
| `sawe` núcleo | **em `main`**: tipos, composição, lógica trivalente, agregação | — |
| Software, review técnico (`operations.contracts: ["technical_review"]`) | **em `main`**, opt-in ([#20](https://github.com/A11yDevs/sawe/pull/20), [#26](https://github.com/A11yDevs/sawe/pull/26)): contrato `dev.technical-review` 1 congelado no registro | recibo do publicador e releitura do review |
| Software, review arquitetural e reavaliação (`"architectural_review"`, `"reassessment"`) | **em `main` e desde `v0.5.0` (incluindo `v0.6.0`, `v0.7.0` e `v0.7.1`)**, opt-in ([#42](https://github.com/A11yDevs/sawe/issues/42)): `dev.architectural-review` 1 e `dev.reassessment` 1, sobre o mesmo `report_published` 1, com as mesmas regras CLIPS; fora de `v0.4.0` e `v0.4.1` | recibo do publicador e releitura do review |
| Software, demais finalidades (`track`, `next`, `context`) | **não**: caminho legado | transcript do runtime (ver Observação gerenciada) |

**O que o núcleo faz** (`sawe.effect_verification`, reexportado por `sawe.contracts`; `effect_verification/rules/contracts.clp` e `witnesses.clp`).

- Um contrato é dado: `all_of` e `any_of` sobre efeitos registrados por um domínio, cada um com versão e parâmetros. É ligado (`bind`) a uma operação e guarda a definição inteira; nada que mude depois o redefine. O digest distingue um contrato de outro; não autoriza nem autentica evidência. Contrato vazio, efeito desconhecido ou versão indisponível é recusado (erro de configuração não é efeito falso).
- Cada efeito é respondido por testemunhas, cada uma por si: o que uma não tem não é tirado de outra. Realização, atribuição (`confirmed`, `associated`, `consistent`, `none`), aplicabilidade e satisfação são dimensões independentes. Os valores são `true`, `false` e `null` (desconhecido). Só vira `false` onde o domínio olhou tudo o que havia a ver, ou há prova contrária; fonte parcial, indisponível ou não suportada nunca equivale a `false`. Com atribuição `confirmed` exigida, `associated`, `consistent` ou `none` sem prova contrária dá desconhecido.
- O objetivo agrega a expressão: `proven` se verdadeira; antes do fim comprovado do worker, o não positivo continua `pending`; depois, `false` é `unmet` e desconhecido é `unproven`. A alegação do worker nunca prova a expressão, e `proven` não implica `committed`.

**O que a #19 entregou para software** (`sawe_dev.published`, `sawe_orca.github`/`acp`/`evidence`): leitura paginada com identidade e cobertura, reviews submetidos e versionados, arestas de precedência admissíveis, as mesmas entradas para `next`, `context` e `track`. Uma publicação admissível já lida pode sustentar um fato mesmo quando a lista está incompleta. As conclusões que dependem da parte não lida, como a de que não havia parecer anterior, ficam indeterminadas (M01 e M02 em `tests/test_acquisition_matrix.py`). Para atribuir a entrega a uma tentativa, aplicam-se as exigências de identidade e versão da publicação e de vínculo com a execução.

**O que as #20 e #26 entregaram para o review técnico** (`sawe_orca.publishing`, `sawe_dev.effect_verification.reviews`, reexportado por `sawe_dev.effects`, `sawe_dev/effect_verification/rules/attribution.clp`, `sawe.managed.admitted`; trabalho em [#22](https://github.com/A11yDevs/sawe/issues/22)). Está **em `main`**, fora da tag e inativo por padrão.

- *Opt-in.* O perfil lista em `operations.contracts` as finalidades julgadas por contrato. Têm contrato `technical_review`, `architectural_review` e `reassessment` ([#42](https://github.com/A11yDevs/sawe/issues/42)), e nenhum perfil o pede por padrão. Cada uma só é satisfeita pelo seu próprio par `(report_type, role)`: `technical-review` do `reviewer`, `architectural-review` e `architectural-reassessment` do `architect`; um review nunca vale por outro (D5). O domínio mede só `report_published`: relações e campos do protocolo (`supersedes`, `considers`, `verdict`) ficam com o validador ACP e com a projeção de estado (D1). Um pacote anterior (`v0.4.0`, `v0.4.1`) deixa sem julgamento as operações abertas dos dois novos contratos (`effect_not_supported`) e lê as terminais (C17). O alvo precisa ser um PR com HEAD e base conhecidos. `report_published` é provado pelo recibo do publicador e pela releitura do review, nunca pela sessão do agente. `observation.evaluation` diz a que se chegou, e `calls` o que foi pedido ao GitHub.
- *Publicador.* Não faz parte do comando `sawe`: um host o passa a `OrcaRuntime(publisher=…)`, e o domínio declara `publish_review` com uma política que o permita. Ele publica um review como comentário, sobre o HEAD congelado, só com o worker em execução e com autorização para aquele texto exato. A chamada é reservada no journal antes de ser feita e é feita uma vez. Se a resposta se perde, a chamada fica `unresolved`, ninguém chama de novo, e o efeito fica sem prova. Uma resposta que contradiz a chamada, ou traz um campo material nulo ou malformado, fica como `conflict` e não confirma nada.
- *Leitura na fronteira.* O adaptador entrega quatro resultados:
  - fato;
  - leitura parcial: o que não veio numa resposta com erros, ou uma página posterior que falhou;
  - indisponibilidade ou falha explícita;
  - integridade.

  Integridade é uma parte da resposta que veio em outra forma (envelope, `data`, `repository`, `pullRequest`, conexão, nome, número ou revisões), um nome ou número de outro PR, uma paginação incoerente, um envelope do Orca ilegível ou fora de forma, ou um review cujo localizador (lido por caminho, query e fragmento) aponta outro repositório, PR ou id. A mesma resposta tem a mesma classificação, quer o `gh` a devolva, quer termine com ela. A cobertura guarda a integridade mesmo quando descarta os itens de uma página de escopo não verificado. Os fatos das páginas verificadas continuam valendo.
- *Decisão terminal.* `track`, no caminho com contrato, e `close` passam pela mesma decisão antes de gravar:
  - integridade violada no ciclo impede `committed` e `failed`;
  - uma chamada pendente impede `failed` e o abandono;
  - o abandono exige também worker encerrado e leitura completa.

  A gravação só acontece na revisão julgada (`StaleError`). Uma releitura válida conclui com o mesmo recibo, sem novo POST.
- *Localização do recibo.* O review de uma chamada é localizado por alvo, número, node, estado de submissão reconhecido (`SUBMITTED_REVIEW_STATES`, o mesmo da admissibilidade ACP) e janela da execução. Uma data sem estado reconhecido deixa a chamada pendente.
- *Atribuição por regras* (`sawe_dev/effect_verification/rules/attribution.clp`, módulo `sawe_dev.attribution` 1). É a força com que o recibo da chamada liga um review à tentativa: `consistent`, `associated` ou `confirmed`, com os motivos.
  - A decisão fica no módulo. `effects.py` só converte em fatos o review, o recibo, a intenção, o vínculo e o resultado de `locate()`, e monta a testemunha. Todos os candidatos de uma avaliação vão numa só execução, e cada um tem uma única força.
  - O avaliador vem do campo `rules` do contrato gravado (`effects.made_with`), e a checagem preliminar e a avaliação recebem o mesmo conjunto:
    - um contrato gravado com a #26 (`sawe.witnesses` 1 e `sawe_dev.attribution` 1) continua com essa atribuição e com realização, referência e aplicabilidade em Python (`_shown`), e a execução fica em `derivation.runs`;
    - um contrato novo leva também `sawe_dev.realization` 1 (abaixo);
    - um contrato gravado antes, só com as regras do núcleo, continua julgado pela tabela anterior em Python (`_receipt`), com o mesmo digest;
    - outro conjunto de regras, ou uma versão que não seja um inteiro positivo (`true`, `1.0`, `"1"`), é `rules_not_supported` mesmo com o digest válido, porque `sawe.contracts.unsupported` valida o mapa antes de compará-lo com o instalado.
  - Se as regras não chegam a uma resposta, a avaliação fica `rules_failed`: sem nova prova nem terminal, e com a anterior preservada em `last` como histórico. `close` também recusa o abandono enquanto isso durar (`admitted`). O `track` seguinte, com as regras disponíveis, conclui com o mesmo recibo.
  - A localização do recibo continua compartilhada com `unresolved()`.
- *Realização, referência e aplicabilidade por regras* (`sawe_dev/effect_verification/rules/realization.clp`, módulo `sawe_dev.realization` 1, [#31](https://github.com/A11yDevs/sawe/pull/31), [#29](https://github.com/A11yDevs/sawe/issues/29)). Nos contratos novos, carrega no mesmo `Rules` da atribuição (`effects.JUDGMENT`), numa só execução por efeito com candidatas, e nenhuma quando não há candidatas.
  - `effects.py` traduz, para cada candidata, o que foi lido: data depois do início da tentativa ou desconhecida (`since()`), validação normativa, edição, motivo de inadmissibilidade e as revisões que o relatório afirma. Também traduz as revisões do PR agora. Desconhecido vai como `nil`, e um valor fora de forma é `RuleError`.
  - As regras concluem, por candidata: a realização (`TRUE`, ou `nil` com cada motivo que vale ao mesmo tempo); a referência (`FALSE` com divergência conhecida, mesmo que a outra revisão falte; `TRUE` com as duas conhecidas e iguais; senão `nil`, com `differs`); a aplicabilidade (`current`, `historical` ou `unknown`). Usam os templates e as funções trivalentes de `sawe.witnesses`.
  - Zero ou mais de uma resposta numa dimensão, ou um valor fora do domínio, é `RuleError`, e a avaliação fica `rules_failed`, com as mesmas guardas da #26.
  - Ficam em Python: a seleção de candidatas (tipo do relatório, canal e janela), a completude para ausência, `locate()`, `unresolved()` e a refutação de prova anterior (`refuted`).
  - Oráculos: os 19 casos da #30 rodam pelo módulo novo (`tests/test_clips_realization.py`), e a tabela em Python fica como controle.
- **Princípio da R21 ratificado** pelo Architect e pelo mantenedor em 18/12/2026 ([#21](https://github.com/A11yDevs/sawe/issues/21#issuecomment-7855655083)), restrito a `technical_review`: o review conta como publicado pela operação quando o recibo da chamada reservada (no máximo 1 POST, sem repetição sob resposta incerta) o vincula à operação, tentativa, repositório/PR, HEAD/base, digest do texto e identidade da publicação, e uma releitura independente encontra a mesma publicação, admissível e sem edição. Resposta perdida fica `call_unresolved`, sem recuperação por coincidência. O piloto real não está provisionado: faltam App e credencial, operador, repositório e perfil, política real, primeiro review, C18 real e a decisão de instalação e ativação. A composição padrão não publica.
- *Piloto da R21 (em fixtures; nada ativado).*
  - `sawe_orca.review_transport.ReviewTransport` é o `post` do `ReviewPublisher`. Ele envia uma única requisição REST, `POST repos/{repo}/pulls/{pr}/reviews`, só no repositório para o qual foi feito, só com `event=COMMENT`, um `commit_id` e um texto.
  - Qualquer outro pedido é recusado antes de enviar. O transporte não segue redirecionamento e não repete. Uma resposta que não diz o que foi feito é falha, e o publicador registra a dúvida.
  - Só fala com `https://api.github.com`: outra origem é recusada na construção, antes de pedir a credencial ou enviar. Outra instalação do GitHub é decisão à parte.
  - Um status que não é sucesso (inclusive 3xx, que não é seguido) vira `TransportFailed` com o código e um motivo fixo, por exemplo `HTTP 403 (permission refused)`. O corpo, os cabeçalhos e o destino da resposta não são copiados.
  - A credencial é pedida a quem compõe o host, a cada requisição. Ela nunca é gravada, registrada em log ou dita num erro, e não é a do worker.
  - Uma falha do provedor da credencial vira `TransportRefused("no usable credential")`, sem envio. Uma falha do envio vira `TransportFailed` com o tipo da falha. Nenhuma das duas leva a mensagem, a causa ou o contexto da exceção original.
  - A dúvida gravada pelo publicador é o tipo da exceção, acrescido do diagnóstico só quando ele está no vocabulário do transporte: um status com motivo fixo, um motivo fixo ou um tipo conhecido. Outros publicadores continuam gravando só o tipo.
  - Se a credencial falhar depois da reserva, a chamada fica em dúvida, sem POST. Para um piloto real, a credencial deve ser verificada antes de iniciar a operação.
  - `review_transport.publisher(repo, credential)` monta o publicador com escopo. `publisher_in_scope` entra nos fatos da política, e um repositório alheio é recusado antes de qualquer reserva.
  - A política do perfil piloto de fixture (`tests/fixtures/domains/orca-pilot`) recusa `publish_review` por padrão. Exige cada fato positivo, inclusive o escopo, e `already_called == false`. Fato ausente, nulo ou falso recusa.
  - A autorização humana continua vinculada por `check_binding`/`valid_at`: texto, execução, alvo, revisões, perfil e autoridade.
  - Até um POST por chamada, zero quando recusada. Uma resposta perdida fica `call_unresolved`, sem reenvio, e um review semelhante não a confirma.
  - A composição padrão (`sawe_orca.cli`) continua observacional. Não há App, credencial nem perfil real.
  - Os testes estão em `tests/test_review_pilot.py` e nos testes Rego da fixture.
  - **Host do piloto** (`sawe_orca.review_pilot`, nunca importado por `sawe_orca.cli`). `pilot_main` aceita só `TARGET --operation ID --body-file PATH [--live]`, com parser allowlist sem abreviações; recusa `--` e qualquer outra opção, inclusive as que o host fixa. Fixa configuração, journal (`--state-dir`), autorização, perfil e repositório, e valida a credencial antes de começar (`usable_credential`, o mesmo contrato do transporte, sem expor nada do provedor). Chama o `sawe.cli.main` real com `ReviewPilotExtension` (`review publish`, que lê o texto e resolve a operação por `operation_id` ou `dispatch_id` antes de `Context.perform`) e `pilot_runtime`, um `OrcaRuntime(allow_dispatch=False)` que só publica.
  - Testes em `tests/test_review_pilot_host.py`, pela CLI real, com OPA real e sem rede: observação sem reserva; publicação com 1 POST e `committed` no `track`; argumentos injetados, arquivos forjados no diretório do worker, texto inválido ou adulterado, credencial inutilizável e recusas da política, todos com 0 POST e 0 reserva; repetição com `ALREADY_CALLED`.
  - Que o worker não escreva onde o host guarda configuração, journal e autorização depende das permissões do sistema, não deste módulo.
  - **Requisitos operacionais de um host piloto (T10, aprendidos no sandbox da #21).** (1) O `domain.json` do perfil precisa se chamar `"software-development"`, para que `Composition.select` aceite `sawe operation register` e `track` com o `OrcaRuntime()` sem que o domínio declare `dispatch_developer`. (2) O validador ACP precisa de um schema adequado ao repositório do ensaio, e `acp_validator_python` precisa apontar para um Python com `jsonschema>=4,<5`. (3) Para runtimes sem leitor de transcript, o perfil precisa declarar `operations.compliance` explicitamente aceitando `unknown`; sem isso, a operação para em `worker_completed` (`operation_not_accepted`), como `tests/test_review_contracts_all.py` (T2) mostra.
- *Reconciliação concorrente (M17, [#23](https://github.com/A11yDevs/sawe/issues/23); **em `main`** pela [#27](https://github.com/A11yDevs/sawe/pull/27), `e27ba9f`).* Os três caminhos de `track` seguem o mesmo protocolo de leitura e gravação: o legado de software, os reviews por contrato e o export documental.
  - Leem a operação e a sua revisão juntas (`Journal.current()`). A observação, os eventos e as transições são gravados só se a revisão ainda for a mesma (`record_observation(..., revision=...)`), também quando nada transita (`states=()`) ou a observação é igual à anterior.
  - Uma operação assentada é devolvida como está, sem consultar o executor nem regravar a evidência.
  - Em `StaleError`, o `track` julga uma vez mais a partir do registro atual. Um segundo conflito é devolvido como `StaleError`, e o registro mais novo fica intacto.
  - A semântica de cada operação continua escolhida pela presença do contrato, não pela revisão.
  - As escritas do próprio `track` também dependem da revisão lida: a associação issue–PR (`units.associate` → `refer(..., revision=...)`) e a recuperação do recibo documental (`record_receipt(..., revision=...)`). Aceitas, o julgamento recomeça uma vez do registro fresco. Se essa releitura encontra outra tentativa a recuperar, o preparo perde a validade: `StaleError` antes de julgar, e a única nova leitura do `track` recomeça do registro atual, recupera o recibo dessa tentativa pelo log dela e não executa nada.
  - A referência `produced` do export vai no mesmo commit da observação (`record_observation(..., references=...)`): nenhuma das duas fica sem a outra.
  - Testes: `test_M17_*` em `tests/test_acquisition_matrix.py`, agora sem `xfail`, e `tests/test_reconciliation.py`.

**O que ainda não existe em `main`.**

- *Qualificação completa e ativação* ([#24](https://github.com/A11yDevs/sawe/issues/24), fechada em 18/12/2026). A qualificação em fixtures está registrada na #24 para `main@1d7a14e` (critérios C01–C26, F10, F17, Q01–Q06, P2/P3, M17, wheel, custo e histórico), e a wheel 0.4.0 foi verificada no SHA da tag. A qualificação técnica da `v0.4.0` está concluída, com estes limites documentados:
  - **C10** parcial na `v0.4.0` e na `v0.4.1`: o catálogo de software delas admite só `technical-review`; em `main` e desde `v0.5.0` (incluindo `v0.6.0`, `v0.7.0` e `v0.7.1`), a [#42](https://github.com/A11yDevs/sawe/issues/42) ([#44](https://github.com/A11yDevs/sawe/pull/44)) o amplia aos três reviews do fluxo;
  - **C17** demonstrada com um limite de rollback: um pacote anterior mantém legíveis as operações terminais, mas não julga as abertas cujo manifesto de regras não conhece (`rules_not_supported`), e a `v0.3.0` não lê contratos;
  - **C18** atendido ([comentário](https://github.com/A11yDevs/sawe/issues/24#issuecomment-7856210350)): sobre uma cópia consistente e somente leitura, autorizada, da operação abandonada real da #1232, `v0.3.0`, a wheel `v0.4.0` e `main@1c979c0` dão o mesmo registro, eventos, tentativas e referências (hashes canônicos iguais) e o mesmo bloco da operação no `context` inteiro e compacto, sem escrita e sem chamada ao worker;
  - **C20** aceito pelo mantenedor quanto ao comportamento (18/12/2026), com a limitação medida: 20763 caracteres no compacto com 40 achados abertos, acima da meta de 5 mil; razões críticas e chamadas preservadas. `compact()` não mudou.
  A ativação, a instalação e o uso de `publish_review` em operação real são decisões do mantenedor. O princípio da R21 está ratificado, as escolhas P1–P6 do piloto foram definidas na [#21](https://github.com/A11yDevs/sawe/issues/21#issuecomment-7856733995), e o primeiro ensaio real em sandbox foi concluído ([#21](https://github.com/A11yDevs/sawe/issues/21#issuecomment-7857550228)). O primeiro ensaio operacional controlado de `technical_review` ocorreu em `A11yDevs/acessilia-toolbox#331` (review `6423382250`, [#47](https://github.com/A11yDevs/sawe/issues/47#issuecomment-7866664333), fechada como `COMPLETED` em 19/12/2026), com `OrcaRuntime()` e `sawe_orca.cli` mantidos observacionais. Nenhum piloto está ativo em `A11yDevs/acessilia`, e o piloto controlado de `architectural_review` e `reassessment` em `A11yDevs/acessilia-toolbox#332` foi concluído na [#53](https://github.com/A11yDevs/sawe/issues/53) ([registro](https://github.com/A11yDevs/sawe/issues/53#issuecomment-7870113135)), fechada como `COMPLETED` em 19/12/2026; a eventual adoção em `A11yDevs/acessilia` continua decisão futura do mantenedor.
- *Julgamento declarativo além de `report_published`*: a seleção de candidatas, a completude e a refutação continuam em Python, e nenhum segundo efeito tem regras. A [#29](https://github.com/A11yDevs/sawe/issues/29), sub-issue da [#21](https://github.com/A11yDevs/sawe/issues/21), foi fechada em 18/12/2026: `findings_answered` fica em Python, e as divergências D1–D4 estão registradas abaixo.
- *Contrato de `findings_answered`*: não existe. A caracterização do caminho em uso está abaixo, com a recomendação de não migrar agora.

<a id="findings-answered"></a>
**`findings_answered` como está (caracterização da #29; testes em `tests/test_findings_answered_baseline.py`).** É um efeito do caminho legado, pedido pela finalidade `correction`, sem contrato versionado.
- *Intenção.* `register` congela as chaves canônicas dos achados (`repositório:prN:relatório de origem:id local`), que precisam estar entre os achados do alvo. Uma lista vazia é recusada. O snapshot inicial e o início da tentativa (`started_at`) também ficam congelados.
- *Fontes.* `acp.normalize` transforma um relatório de correção do Developer em `Correction`:
  - `fixed` vem de `FIX_REPORTED` e `disputed` de `DISPUTED`, só com `delivery.state` `PUBLISHED` e relatório sustentado;
  - cada item precisa apontar para um único achado canônico (`canonical`), o que depende de `responds_to`, `supersedes` ou `considers` com força. Um item que não aponta para nenhum vira a lacuna `correction_finding_not_linked`, e um id reciclado vira `ambiguous_finding`;
  - `unproven` marca uma correção, ou uma que ela continua, que nomeia o que não está publicado ou não se sustenta.
- *Atribuição* (`runtime._produced`), em três níveis. **Não há recibo:** o Developer publica por conta própria.
  - *Candidato (`consistent`):* um relatório verificado do tipo esperado, publicado desde o início da tentativa (`deliveries`).
  - *Associado:* a sessão do worker o menciona (`session.mentions`) ou mostra parte do que o publicou (`managed.evidence` com algum critério desconhecido ou contrário). Uma menção nunca passa de associação.
  - *Confirmado:* `managed.evidence` mostra, no transcript, que o worker publicou aquela cópia, com todos os critérios verdadeiros, e `witness` reencontra na leitura atual a mesma publicação (tipo, número, node e versão), sem edição e admissível. Uma prova cuja publicação foi editada, substituída ou deixou de ser lida fica como histórico (`lapsed`), deixa dúvida e não confirma mais nada.
- *Julgamento* (`operations.effects`, cerca de 5 decisões sobre fatos já normalizados), em ordem:
  1. `True` se a união das respostas dos relatórios comprovados cobre todos os achados pedidos;
  2. senão `None` se a união dos candidatos os cobre, se a leitura tem dúvida (`doubtful`) ou se uma correção candidata é `unproven`;
  3. senão `False`.

  A prova vale apesar de dúvida em outra evidência.
- *Resposta, resolução e término são coisas diferentes.*
  - A **resposta** é o efeito desta operação: `FIX_REPORTED` ou `DISPUTED` comprovados para cada achado pedido.
  - A **resolução** é do achado, e só uma reavaliação na mesma revisão que considera a correção a decide (`findings._classify`). Até lá, o achado fica `awaiting_reassessment`, e uma reavaliação que não considera a correção não a reavalia.
  - O **término** `committed` exige o objetivo comprovado, isto é, todos os efeitos pedidos (`report_published` e `findings_answered`), e as guardas de worker encerrado, entrega e compatibilidade (`managed.assess`). Não depende da resolução do achado.
- *Divergências observadas em relação a um contrato pretendido* (registradas como estão, sem mudança de comportamento; cada mudança tem aceite e oráculo próprios):
  - **D1:** `doubtful` vale para a PR inteira, não para os achados pedidos. O fluxo atual conserva essa dúvida ampla.
  - **D2:** a lacuna `correction_finding_not_linked` não deixa o efeito desconhecido. *Proposta:* `None` só quando a lacuna é de uma correção candidata **desta tentativa** e pode atingir um achado pedido. Uma lacuna de relatório alheio, ou um id inequivocamente diferente, não força indeterminação. A prova completa mantém a precedência, e um negativo conclusivo continua `False`. Isso mudaria o objetivo de `unmet` para `unproven` nesses casos e pede decisão do Architect e do mantenedor.
  - **D3:** nenhuma revisão da correção é comparada com o HEAD entregue ou com o atual. Uma proposta teria de separar a revisão da entrega da aplicabilidade ao HEAD/base atual, como na #31.
  - **D4:** a atribuição vem do transcript. Um contrato precisaria de evidência confiável de vínculo com a tentativa, como um recibo do publicador.
- *Custo* (fixtures, Python 3.12.13): o julgamento leva de 0,003 a 0,08 ms entre 1 e 500 achados. A leitura e a normalização levam de 1,2 a 68 ms. Como contexto, e não como medição deste efeito: uma execução das regras de `report_published` na #31 custou cerca de 5 ms com uma candidata, em outras fixtures. O custo de traduzir `findings_answered` para regras não foi medido.
- *Recomendação: manter em Python e adiar o contrato.* A lógica restante é uma verificação de cobertura sobre fatos já normalizados, que leva microssegundos, e uma execução por regras tem custo próprio de outra ordem (como na #31). Falta também uma fonte segura de atribuição: um recibo do publicador para a correção, como o da #20 para o review. Uma migração só deve ser reavaliada com essa fonte, com a decisão sobre as três divergências acima (Architect e mantenedor) e com oráculos de paridade como os desta caracterização.

**Despacho e contrato (#49, #55).** Um reviewer despachado com `technical_review` num perfil que contrata essa finalidade recebe o contrato `dev.technical-review@1`, e um architect despachado com `architectural_review` ou `reassessment` recebe `dev.architectural-review@1` ou `dev.reassessment@1` (#55, [#57](https://github.com/A11yDevs/sawe/pull/57), em `main` e desde `v0.7.0` (incluindo `v0.7.1`), fora da `v0.6.0` e anteriores), vinculado à operação e à execução (`orca:<dispatch>`), na mesma gravação do recibo; o contrato é verificado antes da reserva, e sem regras suportadas o despacho é negado (`CONTRACT_UNSUPPORTED`). O review publicado depois por `sawe_orca.review_pilot` e acompanhado por `track` é julgado por esse contrato, como o de uma operação registrada: o fluxo inteiro chega a `committed`/`proven` em fixtures, com os mesmos digests das regras.

**Distinções que a redação vigente mantém.** O efeito observado (por exemplo, um review publicado) não é a atribuição à tentativa; a atribuição não é o objetivo comprovado; o objetivo comprovado não é a execução encerrada. Um review admissível sem atribuição comprovada pode informar o estado da PR, mas o efeito da tentativa fica indeterminado. Abandono humano não é sucesso e preserva a avaliação. As variantes legadas continuam reconhecíveis: operações sem contrato versionado são legadas, com as limitações já descritas (o `unmet` histórico do piloto não é reclassificado). Em documentos, o log anterior ao recibo não prova escrita, e um contrato `documents.effects` 1 ainda aberto recebe `rules_not_supported`.

<a id="politica-e-regras"></a>
## Política e regras

- **OPA/Rego** decide política e autorização. As políticas de referência estão em `tests/fixtures/domains/orca-pilot/policies`, `examples/domains/files-demo/policies` e `examples/documents/domains/documents-demo/policies`, com testes Rego. A política estreita do piloto deriva do workflow Acessilia v1.6.8 §§2, 4.2, 6, 7.1 e 7.3; o enforcement completo do workflow está fora de escopo. OPA não produz fatos de realização ou de atribuição.
- **CLIPS** (`clipspy`) avalia os contratos de efeito: `contracts.clp` e `witnesses.clp` (núcleo, `sawe/effect_verification/rules/`), `attribution.clp` e `realization.clp` (software, `sawe_dev/effect_verification/rules/`) e `documents.clp` (exemplo documental, `examples/documents/rules/`). O ciclo de vida de software (achados, gates, variantes, transições) é Python em `sawe_dev`, não CLIPS. Regras de um módulo são código de um pacote, nomeadas no fonte, nunca por configuração ou dado lido: nenhum texto é interpretado como regra. Uma regra que não chega a concluir (fato errado, erro, limite) não conclui nada.
- A elegibilidade lógica (fatos → transição) é separada da autoridade (política → autorização → execução): uma recomendação não é autorização, e a política pode restringir mas não promover um fato desconhecido.
- Efeitos são verificados por evidência de domínio; nenhum fato de domínio é inferido por LLM e um recibo nunca é tomado por efeito.

<a id="verificacao"></a>
## Como verificar

Os comandos de `AGENTS.md` são o critério de entrega: `python -m pytest -q`, `opa check --strict` e `opa test` sobre as três pastas de políticas.

| Assunto | Onde |
| --- | --- |
| Fronteiras, dependências, empacotamento | `tests/test_packaging.py`, `tests/test_composition.py` |
| Contexto (F10 C01–C28) | `tests/test_context.py` |
| Contratos e avaliação | `tests/test_contracts.py`, `tests/test_effect_verification.py` (pacotes, reexportações, terceiro domínio) |
| Aquisição, admissibilidade e matriz | `tests/test_acquisition.py`, `tests/test_acquisition_matrix.py` |
| Segundo domínio | `tests/test_documents.py` |
| Operações, exclusividade, inventário | `tests/test_managed.py`, `tests/test_exclusivity.py`, `tests/test_inventory.py` |
| Ciclo de vida, variantes, achados | `tests/test_lifecycle.py`, `tests/test_variants.py`, `tests/test_findings.py`, `tests/test_observation.py` |

Toda PR que altera comportamento, interface, garantia ou limite documentado atualiza a seção correspondente desta página e, quando necessário, o README. As regras de manutenção estão em [README.md](README.md#manutencao).
