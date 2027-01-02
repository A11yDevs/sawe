# SAWE — Arquitetura vigente

Descreve o que está implementado na base integrada e o que os testes sustentam. Direções e trabalho pendente estão em [roadmap.md](roadmap.md). Decisões, baselines e matrizes de aceite de cada época estão nas referências históricas listadas em [README.md](README.md#historico).

Rótulos usados: **em `main`** (código e testes integrados), **na tag** (presente em `v0.3.0`; o que está em `main` até `a816046` está também em `v0.4.0`), **parcial**, **proposta** (decisão não ratificada) e **planejado**. Uma PR aberta, um resultado de CI ou uma decisão arquitetural, isoladamente, não tornam algo vigente.

<a id="versao-e-maturidade"></a>
## Versão e maturidade

| Referência | Identificação | Observação |
| --- | --- | --- |
| Última release antes da `1.0.0` | `v0.9.0`, tag anotada `d85555f` sobre `27c7ec2` (merge da [#86](https://github.com/A11yDevs/sawe/pull/86)), minor sobre a `v0.8.0` que empacota a F06 — planejamento simbólico em modo shadow e fatias S-1a a S-3b ([#73](https://github.com/A11yDevs/sawe/issues/73), [#74](https://github.com/A11yDevs/sawe/pull/74)–[#85](https://github.com/A11yDevs/sawe/pull/85), fechamento em `570634e`); registro da tag em [#73#issuecomment-7927796968](https://github.com/A11yDevs/sawe/issues/73#issuecomment-7927796968) | Anterior: `v0.8.0`, tag anotada `da236f7` sobre `0718818` (merge da [#71](https://github.com/A11yDevs/sawe/pull/71)), minor sobre a `v0.7.2` que empacota V08-R1..V08-R4 ([#68](https://github.com/A11yDevs/sawe/issues/68), fechada como `COMPLETED`, encerramento em [#68#issuecomment-7877598298](https://github.com/A11yDevs/sawe/issues/68#issuecomment-7877598298); [#70](https://github.com/A11yDevs/sawe/pull/70), `af4b478`); registro da tag em [#68#issuecomment-7877287309](https://github.com/A11yDevs/sawe/issues/68#issuecomment-7877287309). Antes dela: `v0.7.2`, tag anotada `b407051` sobre `e990163` (merge da [#66](https://github.com/A11yDevs/sawe/pull/66)), patch sobre a `v0.7.1` que empacota as correções operacionais P072-R1..R4 ([#64](https://github.com/A11yDevs/sawe/issues/64), fechada como `COMPLETED`; [#65](https://github.com/A11yDevs/sawe/pull/65), `7da5186`); registro em [#55](https://github.com/A11yDevs/sawe/issues/55#issuecomment-7875392905). Antes dela, `v0.7.1`, tag anotada `b02164c` sobre `93a4bf5` (merge da [#62](https://github.com/A11yDevs/sawe/pull/62)), patch sobre a `v0.7.0` que empacota a revisão cirúrgica Q03-A ([#60](https://github.com/A11yDevs/sawe/issues/60), fechada como `COMPLETED`; [#61](https://github.com/A11yDevs/sawe/pull/61), `38b023b`); registro em [#55](https://github.com/A11yDevs/sawe/issues/55#issuecomment-7872524494). Antes: `v0.7.0`, tag anotada `f9ca426` sobre `93119c1` (merge da [#58](https://github.com/A11yDevs/sawe/pull/58)), minor que empacota a ampliação da Trilha D+ — `dispatch_architect` (`architectural_review` e `reassessment`) em `PurposedDispatch` e `sawe_orca.dispatch_pilot`, em fixtures ([#57](https://github.com/A11yDevs/sawe/pull/57), `87d7f3b`; [#55](https://github.com/A11yDevs/sawe/issues/55), fechada como `COMPLETED` em 19/12/2026 após o piloto ponta a ponta em `A11yDevs/acessilia-toolbox#252` / PR `#333`, registro em [#55#issuecomment-7875863466](https://github.com/A11yDevs/sawe/issues/55#issuecomment-7875863466)); registro em [#55](https://github.com/A11yDevs/sawe/issues/55#issuecomment-7871307191). Antes dela, `v0.6.0`, tag anotada `ca43b56` sobre `93795ec` (merge da [#52](https://github.com/A11yDevs/sawe/pull/52)), minor que empacota a Trilha D — despacho supervisionado com finalidade, objetivo esperado, contrato vinculado ao recibo e host dedicado `sawe_orca.dispatch_pilot`, em fixtures ([#51](https://github.com/A11yDevs/sawe/pull/51), `9c82188`; [#49](https://github.com/A11yDevs/sawe/issues/49), fechada como `COMPLETED` em 19/12/2026) — além dos três contratos de review e `sawe_orca.review_pilot` da `v0.5.0`; registro em [#49](https://github.com/A11yDevs/sawe/issues/49#issuecomment-7868484062). Antes desta, `v0.5.0`, tag anotada `cf2af5f` sobre `a486491` (merge da [#45](https://github.com/A11yDevs/sawe/pull/45)), minor que empacota os três contratos de review e `sawe_orca.review_pilot`; registro em [#42](https://github.com/A11yDevs/sawe/issues/42#issuecomment-7865870559). Antes disso, `v0.4.1`, tag anotada `c1ca2f8` sobre `e61152d` (merge da [#40](https://github.com/A11yDevs/sawe/pull/40)), patch que empacota `sawe_orca.review_pilot`. Baseline observacional: `v0.4.0` (`8cc43f7` sobre `a816046`, merge da [#37](https://github.com/A11yDevs/sawe/pull/37)). Também existem `v0.3.0` (`372f5da`, [#16](https://github.com/A11yDevs/sawe/pull/16), F10), `v0.2.0` ([#14](https://github.com/A11yDevs/sawe/pull/14), F17) e `v0.2.1` ([#15](https://github.com/A11yDevs/sawe/pull/15)). A tag não autoriza instalação, ativação nem publicação real. |
| `main` | Pacote `1.5.0`, publicado em 01/01/2027 na tag `v1.5.0` (sobre `b6b916d`; [notas](../releases/1.5.0.md); [qualificação](../specs/1.5.0/candidata.md)). Sobre a `v1.4.0`: a [avaliação de um plano proposto de fora](#plano-proposto) (P3-a, [#202](https://github.com/A11yDevs/sawe/pull/202)); o `sawe-setup --planning`, que a leva a quem já instalou (P3-b, [#207](https://github.com/A11yDevs/sawe/pull/207)); a versão e a presença do journal em `host.diagnose@1` (P1-b, [#209](https://github.com/A11yDevs/sawe/pull/209)); as [etapas](#observacao-e-contexto-f10) de um trabalho (P3-c, [#211](https://github.com/A11yDevs/sawe/pull/211)) e os endereços da issue e da PR (P4-a, [#213](https://github.com/A11yDevs/sawe/pull/213)), em `workflow.context@1`. O `install.sh` da `main` instala essa wheel. Antes dela, o pacote `1.4.0`, publicado em 31/12/2026 na tag anotada `v1.4.0` (`34e5b7b` sobre `0b61578`, merge da [#203](https://github.com/A11yDevs/sawe/pull/203); [notas](../releases/1.4.0.md)): sobre a `v1.3.0`, o recorte da [SEP-0006](sep/sep-0006-delimitacao-de-responsabilidade.md): [o que executava saiu](#o-que-saiu-na-1-4-0), consumidores declarados, superação por evidência, uma só gramática e o instalador ([#188](https://github.com/A11yDevs/sawe/pull/188) a [#198](https://github.com/A11yDevs/sawe/pull/198)). Antes dela, o pacote `1.3.0`, publicado em 30/12/2026 na tag anotada `v1.3.0` (`4dc96c2` sobre `8d95060`, merge da [#186](https://github.com/A11yDevs/sawe/pull/186); [notas](../releases/1.3.0.md)): sobre a `v1.2.0`, o recorte da [SEP-0005](sep/sep-0005-reflective-composable-capabilities.pt-br.md) para esta release: os [nomes com versão](#consumidores) na `sawe`, com o CTK 0.3.0 como dependência (C1, C2 e a primeira parte da C3a, [#175](https://github.com/A11yDevs/sawe/pull/175) a [#183](https://github.com/A11yDevs/sawe/pull/183)), e a [autorização ligada à configuração em vigor](#configuracao-da-autorizacao) (C3g, [#185](https://github.com/A11yDevs/sawe/pull/185), `a1de67c`). Antes dela, o pacote `1.2.0`, publicado em 29/12/2026 na tag anotada `v1.2.0` (`c80522b` sobre `901959d`, merge da [#166](https://github.com/A11yDevs/sawe/pull/166); [notas](../releases/1.2.0.md)): sobre a candidata `1.2.0rc4` (merge da [#165](https://github.com/A11yDevs/sawe/pull/165), `a1e1819`), só versão, documentação, roteiros de piloto e testes deles. Traz o que entrou em `main` desde a `v1.1.0` (#114 a #120, SEP-0003 e SEP-0004). A [#103](https://github.com/A11yDevs/sawe/issues/103) segue aberta ([qualificação operacional, §19](../specs/1.2.0/qualificacao-operacional.md#19-a-120)). Antes dela, o pacote `1.1.0`, publicado em 25/12/2026 na tag anotada `v1.1.0` (`940ae50` sobre `03fb488`, merge da [#113](https://github.com/A11yDevs/sawe/pull/113); [notas](../releases/1.1.0.md)): sobre a `v1.0.0` (merge da [#102](https://github.com/A11yDevs/sawe/pull/102), `d7694f2`), as [#109](https://github.com/A11yDevs/sawe/pull/109) (`8856fb3`), [#110](https://github.com/A11yDevs/sawe/pull/110) (`f5125d5`), [#111](https://github.com/A11yDevs/sawe/pull/111) (`78c02be`) e [#112](https://github.com/A11yDevs/sawe/pull/112) (`d92b8a4`). A `1.0.0`: sobre a candidata `1.0.0rc1` (`f21146e`, merge da [#100](https://github.com/A11yDevs/sawe/pull/100)), só versão, documentação e testes de documentação; a [#101](https://github.com/A11yDevs/sawe/pull/101) emendou a SEP-0001 (V1-D9). Traz `c758bc4`, merge da [#99](https://github.com/A11yDevs/sawe/pull/99) (superfície pública, [#91](https://github.com/A11yDevs/sawe/issues/91)), antecedido pelas [#98](https://github.com/A11yDevs/sawe/pull/98) (compatibilidade, [#92](https://github.com/A11yDevs/sawe/issues/92), Parte A), [#97](https://github.com/A11yDevs/sawe/pull/97) (preparação do piloto, [#93](https://github.com/A11yDevs/sawe/issues/93), Parte A), [#96](https://github.com/A11yDevs/sawe/pull/96) (G-2, [#90](https://github.com/A11yDevs/sawe/issues/90)), [#95](https://github.com/A11yDevs/sawe/pull/95) (G-1, [#89](https://github.com/A11yDevs/sawe/issues/89)) e [#94](https://github.com/A11yDevs/sawe/pull/94) (registro da tag `v0.9.0`), todas fora da tag `v0.9.0`. Antes delas, `27c7ec2`, merge da [#86](https://github.com/A11yDevs/sawe/pull/86) (igual à tag `v0.9.0`, registro em [#73#issuecomment-7927796968](https://github.com/A11yDevs/sawe/issues/73#issuecomment-7927796968)), antecedido pela [#87](https://github.com/A11yDevs/sawe/pull/87) (SEP-0001 e SEP-0002, só documentação; a 1.0.0 é acompanhada pelo épico [#88](https://github.com/A11yDevs/sawe/issues/88)) e pela [#85](https://github.com/A11yDevs/sawe/pull/85) (`570634e`, fechamento documental da F06 após a S-3b; a [#73](https://github.com/A11yDevs/sawe/issues/73) foi fechada como `COMPLETED` em 21/12/2026), antecedida pelas [#84](https://github.com/A11yDevs/sawe/pull/84) (`c3e76f7`, S-3b), [#83](https://github.com/A11yDevs/sawe/pull/83) (S-3a), [#82](https://github.com/A11yDevs/sawe/pull/82) (S-1b3), [#81](https://github.com/A11yDevs/sawe/pull/81) (S-2b), [#80](https://github.com/A11yDevs/sawe/pull/80) (S-1b2), [#79](https://github.com/A11yDevs/sawe/pull/79) (S-2a), [#78](https://github.com/A11yDevs/sawe/pull/78) (S-1b1), [#77](https://github.com/A11yDevs/sawe/pull/77) (S-1a), [#76](https://github.com/A11yDevs/sawe/pull/76) (Fase 2 da F06), [#75](https://github.com/A11yDevs/sawe/pull/75) e [#74](https://github.com/A11yDevs/sawe/pull/74) (abertura e desenho D1–D6 da F06), sobre `293f996`, merge da [#72](https://github.com/A11yDevs/sawe/pull/72) (registro pós-tag `v0.8.0`), antecedida pela [#71](https://github.com/A11yDevs/sawe/pull/71) (`0718818`, igual à tag `v0.8.0`, registro em [#68#issuecomment-7877287309](https://github.com/A11yDevs/sawe/issues/68#issuecomment-7877287309)), pela [#70](https://github.com/A11yDevs/sawe/pull/70) (`af4b478`, Fase 2 da [#68](https://github.com/A11yDevs/sawe/issues/68), V08-R1..V08-R4, em fixtures, fora da `v0.7.2` e anteriores), pela [#69](https://github.com/A11yDevs/sawe/pull/69) (`9f29a04`, Fase 1 documental da #68), pela [#67](https://github.com/A11yDevs/sawe/pull/67) (`81cf8af`, registro pós-tag `v0.7.2`) e pela [#66](https://github.com/A11yDevs/sawe/pull/66) (`e990163`, igual à tag `v0.7.2`); a [#55](https://github.com/A11yDevs/sawe/issues/55) foi fechada como `COMPLETED` em 19/12/2026 após o piloto operacional controlado ponta a ponta em `A11yDevs/acessilia-toolbox#252` / PR `#333`: `op_3581c446` (Developer) → `op_a8d583ff` (Reviewer, review `6426710021`, `committed`/`proven`) → `op_829fd048` (Architect, review `6426770605`, `committed`/`proven`), merge `5776e6e8` em `develop`, `sawe next == "merged"` e `0` segredos no `journal.db`; registro em [#55#issuecomment-7875863466](https://github.com/A11yDevs/sawe/issues/55#issuecomment-7875863466); a [#68](https://github.com/A11yDevs/sawe/issues/68) (`v0.8.0` Frente A: V08-R1..V08-R4, implementadas pela Fase 2, em fixtures, em `main` e na tag `v0.8.0` (`da236f7` sobre `0718818`, [#71](https://github.com/A11yDevs/sawe/pull/71); #68, #70, `af4b478`, fora da `v0.7.2` e anteriores)) foi fechada como `COMPLETED` (encerramento em [#68#issuecomment-7877598298](https://github.com/A11yDevs/sawe/issues/68#issuecomment-7877598298)), assim como a [#73](https://github.com/A11yDevs/sawe/issues/73) (`v0.9.0` Trilha C / F06: planejamento simbólico PDDL em modo shadow — desenho D1–D6, Fase 2 ([#76](https://github.com/A11yDevs/sawe/pull/76)), fatias S-1a a S-3b ([#77](https://github.com/A11yDevs/sawe/pull/77)–[#84](https://github.com/A11yDevs/sawe/pull/84)) e fechamento ([#85](https://github.com/A11yDevs/sawe/pull/85), `570634e`) em `main` e na tag `v0.9.0` (`d85555f` sobre `27c7ec2`, [#86](https://github.com/A11yDevs/sawe/pull/86)), fora da `v0.8.0`); antes delas, `7da5186`, merge da [#65](https://github.com/A11yDevs/sawe/pull/65) (P072-R1..R4, [#64](https://github.com/A11yDevs/sawe/issues/64) fechada como `COMPLETED` em 19/12/2026), antecedida pela [#63](https://github.com/A11yDevs/sawe/pull/63) (`d19b122`, registro pós-tag `v0.7.1`) e pela [#62](https://github.com/A11yDevs/sawe/pull/62) (`93a4bf5`, igual à tag `v0.7.1`); antes delas, `38b023b`, merge da [#61](https://github.com/A11yDevs/sawe/pull/61) (revisão cirúrgica Q03-A, [#60](https://github.com/A11yDevs/sawe/issues/60) fechada como `COMPLETED` em 19/12/2026), antecedida pela [#59](https://github.com/A11yDevs/sawe/pull/59) (`44b07d6`, registro da tag `v0.7.0`) e pela [#58](https://github.com/A11yDevs/sawe/pull/58) (`93119c1`, igual à tag `v0.7.0`); antes delas, `87d7f3b`, merge da [#57](https://github.com/A11yDevs/sawe/pull/57) (Fase 2 da #55, `dispatch_architect`), antecedida pela [#56](https://github.com/A11yDevs/sawe/pull/56) (`e3dd5da`, Fase 1 da #55) e pela [#54](https://github.com/A11yDevs/sawe/pull/54) (`fcbea43`), que registrou a tag `v0.6.0`; a Fase 2 da #55 está em `main` e publicada na tag `v0.7.0`; antes delas, `93795ec`, merge da [#52](https://github.com/A11yDevs/sawe/pull/52), igual à tag `v0.6.0`, e [#51](https://github.com/A11yDevs/sawe/pull/51) (`9c82188`, Fase 2 da Trilha D), [#50](https://github.com/A11yDevs/sawe/pull/50) (`ead21e7`, Fase 1) e [#48](https://github.com/A11yDevs/sawe/pull/48) (`01907f5`), que registrou a conclusão da #47; antes delas, `5a0da12`, merge da [#46](https://github.com/A11yDevs/sawe/pull/46), que registrou a tag `v0.5.0`, e `a486491`, merge da [#45](https://github.com/A11yDevs/sawe/pull/45), igual à tag `v0.5.0`; antes desta, [#44](https://github.com/A11yDevs/sawe/pull/44) (`f47738d`), antecedida pela [#41](https://github.com/A11yDevs/sawe/pull/41) (`71cac04`) e pela [#43](https://github.com/A11yDevs/sawe/pull/43) (`42f3b2f`): sobre a `v0.4.1` (`e61152d`), os três contratos de review e `sawe_orca.review_pilot`, sem composição padrão. A `v0.4.1` traz o host do piloto da R21 (`sawe_orca.review_pilot`, [#38](https://github.com/A11yDevs/sawe/pull/38), `1c979c0`). Documentação do fechamento da #24 pela [#39](https://github.com/A11yDevs/sawe/pull/39) (`583dc0e`). Escolhas P1–P6 do piloto definidas na [#21](https://github.com/A11yDevs/sawe/issues/21#issuecomment-7856733995); o primeiro piloto real em sandbox controlado (`marceloakira/sawe-r21-sandbox#1`) foi concluído e registrado na [#21](https://github.com/A11yDevs/sawe/issues/21#issuecomment-7857550228). A iniciativa [#47](https://github.com/A11yDevs/sawe/issues/47) (adoção operacional controlada de `technical_review` em `A11yDevs/acessilia-toolbox#331`, review `6423382250`, registro em [#47#issuecomment-7866664333](https://github.com/A11yDevs/sawe/issues/47#issuecomment-7866664333)) foi fechada como `COMPLETED` em 19/12/2026, sem composição padrão em `OrcaRuntime()`/`sawe_orca.cli`, sem piloto ativo em `A11yDevs/acessilia` e sem ensaio operacional real de `architectural_review` ou `reassessment`. A iniciativa [#49](https://github.com/A11yDevs/sawe/issues/49) (Trilha D, TD1–TD7) foi fechada como `COMPLETED` em 19/12/2026 ([registro](https://github.com/A11yDevs/sawe/issues/49#issuecomment-7868110466)); a Fase 2 (despacho com finalidade e host dedicado `sawe_orca.dispatch_pilot`, testados em fixtures) está integrada em `main` pela #51 e publicada na tag `v0.6.0`, fora da `v0.5.0` e anteriores, e o `OrcaDomain` legado segue sem objetivo esperado. O piloto operacional controlado de `technical_review`, `architectural_review` e `reassessment` em `A11yDevs/acessilia-toolbox#332` foi concluído na [#53](https://github.com/A11yDevs/sawe/issues/53), com as três operações `committed`/`proven` ([registro](https://github.com/A11yDevs/sawe/issues/53#issuecomment-7870113135)), e a #53 foi fechada como `COMPLETED` em 19/12/2026. A [#55](https://github.com/A11yDevs/sawe/issues/55) (Trilha D+) foi fechada como `COMPLETED` em 19/12/2026: a Fase 2, `dispatch_architect` (`architectural_review`, `reassessment`) em `sawe_orca.dispatch_pilot`, está integrada em `main` ([#57](https://github.com/A11yDevs/sawe/pull/57), `87d7f3b`), fora da `v0.6.0` e anteriores, e publicada desde a tag `v0.7.0`; o piloto operacional controlado da extensão em `A11yDevs/acessilia-toolbox#252` / PR `#333`, com `implementation-report` via `gh` no Estágio 1, foi concluído com a `v0.7.2` (reviews `6426710021` e `6426770605`, `committed`/`proven`; registro em [#55#issuecomment-7875863466](https://github.com/A11yDevs/sawe/issues/55#issuecomment-7875863466)). A [#68](https://github.com/A11yDevs/sawe/issues/68) (`v0.8.0` Frente A), fechada como `COMPLETED` (encerramento em [#68#issuecomment-7877598298](https://github.com/A11yDevs/sawe/issues/68#issuecomment-7877598298)): V08-R1..V08-R4, autorização escopada por snapshot de PR e achados 3b, 4 e 5 do piloto, ratificadas e implementadas pela Fase 2, em fixtures, em `main` e na tag `v0.8.0` (`da236f7` sobre `0718818`, [#71](https://github.com/A11yDevs/sawe/pull/71); #68, #70, `af4b478`, fora da `v0.7.2` e anteriores). A [#73](https://github.com/A11yDevs/sawe/issues/73) (`v0.9.0` Trilha C / F06: planejamento simbólico PDDL em modo shadow) foi fechada como `COMPLETED` em 21/12/2026, com Fase 2 ([#76](https://github.com/A11yDevs/sawe/pull/76)), fatias S-1a a S-3b ([#77](https://github.com/A11yDevs/sawe/pull/77)–[#84](https://github.com/A11yDevs/sawe/pull/84)) e fechamento ([#85](https://github.com/A11yDevs/sawe/pull/85), `570634e`) em `main` e na tag `v0.9.0` (`d85555f` sobre `27c7ec2`, [#86](https://github.com/A11yDevs/sawe/pull/86)), fora da `v0.8.0`. A iniciativa #21 foi fechada como `COMPLETED` em 18/12/2026; a extensão do princípio da R21 a `architectural_review` e `reassessment` (payload fechado, só `COMMENT`, sem comentários inline) foi ratificada e implementada na [#42](https://github.com/A11yDevs/sawe/issues/42) ([#44](https://github.com/A11yDevs/sawe/pull/44), `f47738d`), fechada como `COMPLETED` em 18/12/2026 | Contém, do F03 e posteriores a `v0.3.0`: [#18](https://github.com/A11yDevs/sawe/pull/18) (`5c67a07`), [#19](https://github.com/A11yDevs/sawe/pull/19) (`e0cd222`), [#20](https://github.com/A11yDevs/sawe/pull/20) (`0beddc7`), [#26](https://github.com/A11yDevs/sawe/pull/26) (`e42bec4`), [#27](https://github.com/A11yDevs/sawe/pull/27) (`e27ba9f`), [#31](https://github.com/A11yDevs/sawe/pull/31) (`ebbdbe2`), [#32](https://github.com/A11yDevs/sawe/pull/32) (`6a435f2`), a modularização [#33](https://github.com/A11yDevs/sawe/pull/33)–[#35](https://github.com/A11yDevs/sawe/pull/35) (`1d7a14e`) e o piloto em fixtures [#36](https://github.com/A11yDevs/sawe/pull/36) (`d32d3e2`), todos em `v0.4.0`. A publicação de review não é composta por padrão; seus usos reais foram o piloto em sandbox controlado da #21 e o piloto operacional controlado de `technical_review` em `A11yDevs/acessilia-toolbox#331` na #47, sem piloto ativo em `A11yDevs/acessilia`. A qualificação técnica do conjunto integrado, a [#24](https://github.com/A11yDevs/sawe/issues/24), foi fechada em 18/12/2026, depois da verificação do C18 real. A [#25](https://github.com/A11yDevs/sawe/pull/25) (`39e4525`) consolidou esta documentação. |
| [#17](https://github.com/A11yDevs/sawe/pull/17) | fechada sem merge (2026-12-18), último HEAD `2f5e5b3` | Implementação anterior do F03 (0.4.0 candidata). Referência histórica secundária do desenho; o código vigente é o das #18–#20 e #26. |

Instalação, ativação e uso em piloto são fatos distintos de integração. Este repositório registra o código; qual versão está instalada, ativada ou em uso é decisão do mantenedor e não é deduzida daqui.

| Recurso | `v0.3.0` | `main` | Estado |
| --- | --- | --- | --- |
| Núcleo independente de domínio, composição por `runtimes` e `extensions` (F17) | sim | sim | em `main` e na tag |
| Contexto de um trabalho e leitura focalizada (F10; `workflow.context@1` desde a 1.4.0) | sim | sim | em `main` e na tag |
| Avaliação de contratos de efeito versionados (núcleo e export documental) | não | sim, [#18](https://github.com/A11yDevs/sawe/pull/18) | em `main`, fora da tag |
| Aquisição canônica e admissibilidade das publicações de software | não | sim, [#19](https://github.com/A11yDevs/sawe/pull/19) | em `main`, fora da tag |
| Atribuição do review por regras CLIPS (`sawe_dev.attribution` 1) | não | contratos de review gravados com ela: `technical_review` na [#26](https://github.com/A11yDevs/sawe/pull/26), ampliado a `architectural_review` e `reassessment` na [#44](https://github.com/A11yDevs/sawe/pull/44) ([#42](https://github.com/A11yDevs/sawe/issues/42)); os gravados antes seguem a tabela em Python | em `main` e desde `v0.5.0` (incluindo `v0.6.0`, `v0.7.0`, `v0.7.1`, `v0.7.2`, `v0.8.0` e `v0.9.0`); em `v0.4.0` e `v0.4.1` só `technical_review` |
| Realização, referência e aplicabilidade do review por regras CLIPS (`sawe_dev.realization` 1) | não | contratos novos de review, na mesma execução da atribuição: `technical_review` na [#31](https://github.com/A11yDevs/sawe/pull/31) ([#29](https://github.com/A11yDevs/sawe/issues/29)), ampliado a `architectural_review` e `reassessment` na [#44](https://github.com/A11yDevs/sawe/pull/44) ([#42](https://github.com/A11yDevs/sawe/issues/42)); os gravados antes seguem a tabela em Python | em `main` e desde `v0.5.0` (incluindo `v0.6.0`, `v0.7.0`, `v0.7.1`, `v0.7.2`, `v0.8.0` e `v0.9.0`); em `v0.4.0` e `v0.4.1` só `technical_review` |
| Contrato de efeito no acompanhamento de software (`track`) | não | opt-in para `technical_review`, `architectural_review` e `reassessment` (`report_published` 1: `dev.technical-review@1`, [#20](https://github.com/A11yDevs/sawe/pull/20); `dev.architectural-review@1` e `dev.reassessment@1`, [#42](https://github.com/A11yDevs/sawe/issues/42)); as demais finalidades usam o caminho legado (transcript). `v0.4.0` e `v0.4.1` só têm `technical_review` | **parcial** (F03) |
| Recibo estruturado do review | não | publicador injetável, [#20](https://github.com/A11yDevs/sawe/pull/20); transporte REST só de comentário e política de piloto, testados em fixtures, [#36](https://github.com/A11yDevs/sawe/pull/36); host do piloto pela CLI real, em fixtures (`review_pilot`); primeiro ensaio real controlado em sandbox (`v0.4.1`, `marceloakira/sawe-r21-sandbox#1`, review `6420297740`), `committed`/`proven` por releitura independente, sem leitor de transcript no runtime ([#21](https://github.com/A11yDevs/sawe/issues/21#issuecomment-7857550228)); primeiro piloto operacional controlado de `technical_review` em `A11yDevs/acessilia-toolbox#331` (`6e3fdcc` → `develop@e19b5df`, review `6423382250` por `sawe-r21-acessilia-toolbox[bot]`), `committed`/`proven` por releitura independente, controles negativos e `ALREADY_CALLED` recusados sem POST, zero segredos no journal ([#47](https://github.com/A11yDevs/sawe/issues/47#issuecomment-7866664333), fechada como `COMPLETED` em 19/12/2026) | **saiu na 1.4.0** ([o que ficou no lugar](#o-que-saiu-na-1-4-0)); até a 1.3.0: sem composição padrão; primeiro piloto operacional apenas de `technical_review` em `A11yDevs/acessilia-toolbox` (#47), sem piloto ativo em `A11yDevs/acessilia`; o piloto operacional controlado de `technical_review`, `architectural_review` e `reassessment` em `A11yDevs/acessilia-toolbox#332` foi concluído na [#53](https://github.com/A11yDevs/sawe/issues/53), fechada como `COMPLETED` em 19/12/2026; princípio da R21 ratificado para `technical_review` (#21, fechada como `COMPLETED` em 18/12/2026); extensão a `architectural_review` e `reassessment` ratificada e implementada na [#42](https://github.com/A11yDevs/sawe/issues/42) ([#44](https://github.com/A11yDevs/sawe/pull/44), `f47738d`; fechada como `COMPLETED` em 18/12/2026; payload fechado, só `COMMENT`, sem comentários inline; cada review só pelo seu par `(report_type, role)`) |
| Despacho com objetivo esperado (Trilha D, #49, fechada) | não | developer e reviewer com finalidade, objetivo e contrato gravados com o recibo, compostos só por `sawe_orca.dispatch_pilot`, em fixtures, [#51](https://github.com/A11yDevs/sawe/pull/51) (`9c82188`); architect (`dispatch_architect`: `architectural_review`, `reassessment`) do mesmo modo, [#57](https://github.com/A11yDevs/sawe/pull/57) (`87d7f3b`, [#55](https://github.com/A11yDevs/sawe/issues/55)) | **saiu na 1.4.0** ([o que ficou no lugar](#o-que-saiu-na-1-4-0)); até a 1.3.0: developer e reviewer em `main` e desde `v0.6.0` (incluindo `v0.7.0`, `v0.7.1`, `v0.7.2`, `v0.8.0` e `v0.9.0`), fora da `v0.5.0` e anteriores; architect em `main` e desde `v0.7.0` (incluindo `v0.7.1`, `v0.7.2`, `v0.8.0` e `v0.9.0`), fora da `v0.6.0` e anteriores; os três exercidos com a `v0.7.2` no piloto operacional controlado da #55 (fechada) em `A11yDevs/acessilia-toolbox#333`; `OrcaRuntime()` segue só com o `dispatch_developer` legado |
| Proteção contra leitura obsoleta (M17) | não | os três `track` (legado, por contrato e documental) só gravam na revisão julgada, [#27](https://github.com/A11yDevs/sawe/pull/27) (`e27ba9f`, [#23](https://github.com/A11yDevs/sawe/issues/23)) | em `main`, fora da tag; qualificação na [#24](https://github.com/A11yDevs/sawe/issues/24) |
| Planejamento simbólico (PDDL) | sim, em modo shadow (`sawe.planning`) | consulta `plan` opt-in para uma Work Unit (`dev.review-cycle@1` em software, `documents.planning@1` no exemplo documental), sobre cópia do journal, sem escrita nem execução, [#76](https://github.com/A11yDevs/sawe/pull/76) ([#73](https://github.com/A11yDevs/sawe/issues/73), [desenho](f06-planning-shadow.md#implementacao)) | em `main` e na tag `v0.9.0`; exportação PDDL validada pelo Fast Downward 23.06 e pelo parser `pddl` 0.6.1 em 6 casos representativos (um do catálogo de software), fora da CI obrigatória. A observação qualificada (S-1a, fonte, revisão e escopo de cada fato) está em `main` desde [#77](https://github.com/A11yDevs/sawe/pull/77) ([desenho](f06-planning-shadow.md#s1a)); a observação de execuções registradas (S-1b1) está em `main` desde [#78](https://github.com/A11yDevs/sawe/pull/78) ([desenho](f06-planning-shadow.md#s1b1)); o vínculo das ações planejáveis (S-2a) está em `main` desde [#79](https://github.com/A11yDevs/sawe/pull/79) ([desenho](f06-planning-shadow.md#s2a)); desde então, sem `--bindings`, um runtime sem `dispatch_developer` instalado responde como qualquer outro, e não mais `invalid_model` com `unknown_capability`; desde a [#81](https://github.com/A11yDevs/sawe/pull/81), o vínculo inclui a versão da implementação, o verificador do contrato e o observador de cada ação (S-2b, [desenho](f06-planning-shadow.md#s2b)); desde a [#82](https://github.com/A11yDevs/sawe/pull/82), `sawe operation recover` recupera o recibo de uma tentativa `uncertain` sem recibo, só para o dispatch que um humano nomeia (S-1b3, [desenho](f06-planning-shadow.md#s1b3)); desde a [#83](https://github.com/A11yDevs/sawe/pull/83), o PDDL é renderizado só a partir da IR v1 versionada (`sawe.planning-ir@1`), validada antes de toda renderização, e `sawe plan --ir` mostra o modelo (S-3a, [desenho](f06-planning-shadow.md#s3a)); desde a [#84](https://github.com/A11yDevs/sawe/pull/84), a forma da IR é conferida antes do conteúdo e `sawe model verify` verifica um modelo emitido (S-3b, [desenho](f06-planning-shadow.md#s3b)); as fatias S-1b2 a S-3b estão em `main`, na tag `v0.9.0`. Os comandos citados existiram até a 1.3.0: hoje são `workflow.plan@1`, com `ir`, e `planning.verify@1` |
| Passo guiado supervisionado (G-1, [#89](https://github.com/A11yDevs/sawe/issues/89)) | não | `sawe.guided` (puro, sem domínio) e `sawe step`, opt-in por `supports_guided`, provados no domínio documental (`examples/documents`) | **saiu na 1.4.0** ([o que ficou no lugar](#o-que-saiu-na-1-4-0)); até a 1.3.0: **em `main`** desde [#95](https://github.com/A11yDevs/sawe/pull/95), fora da tag `v0.9.0`; decisões D-G1-1 a D-G1-7 **ratificadas pelo mantenedor no merge da #95 (21/12/2026)** ([abaixo](#passo-guiado-g1)) |
| Passo guiado em software (G-2, [#90](https://github.com/A11yDevs/sawe/issues/90); preparação G-3 Parte A, [#93](https://github.com/A11yDevs/sawe/issues/93)) | não | catálogo `dev.review-cycle@2` (`sawe_dev.planning`, metas `owed_reviews_reported` e `correction_awaiting_reassessment`), transições vinculadas (`request_correction` e `request_reassessment`), `GuidedRuntime` e `guided_main` em `sawe_orca.dispatch_pilot` (exige `dispatch_developer` e `dispatch_architect`), publicação separada via `review_pilot`, orientação por estado do worker em `submitted` (D-G3-1), em fixtures; `OrcaRuntime` e CLI padrão seguem sem `step` | **saiu na 1.4.0** ([o que ficou no lugar](#o-que-saiu-na-1-4-0)); até a 1.3.0: **em `main`** desde [#96](https://github.com/A11yDevs/sawe/pull/96) e [#97](https://github.com/A11yDevs/sawe/pull/97), fora da tag `v0.9.0`; decisões D-G2-1 a D-G2-9 **ratificadas pelo mantenedor no merge da #96 (22/12/2026)**; D-G3-1 **ratificada pelo mantenedor no merge da #97 (22/12/2026)** ([abaixo](#passo-guiado-software-g2)) |
| Superfície pública | não | até a 1.3.0, a dos comandos da 1.0.0 ([#91](https://github.com/A11yDevs/sawe/issues/91), V1-01; [página da `v1.3.0`](https://github.com/A11yDevs/sawe/blob/v1.3.0/docs/architecture/public-surface.md)); desde a 1.4.0, os nomes com versão ([public-surface.md](public-surface.md)), gerada de `tests/fixtures/public_surface/surface-2.json` e conferida na wheel (`tests/wheel_surface.py`, no job `package` da CI) | **em `main`**, experimental: a promessa da 1.x termina na 1.3.0 (D-SEP6-05) |

<a id="o-que-saiu-na-1-4-0"></a>
## O que saiu na 1.4.0

A [SEP-0006](sep/sep-0006-delimitacao-de-responsabilidade.md) limita o SAWE a observar, registrar e verificar. A 1.4.0 retira o resto ([especificação da E1-c](../specs/1.4.0/especificacao-corte.md)). **Nenhum caminho do pacote inicia um worker ou escreve no GitHub, e nenhuma entrada lê uma autorização.** Despachar, publicar, dar permissão e mesclar são de quem coordena e da plataforma.

| Saiu | No lugar |
| --- | --- |
| Todos os comandos ([E1-d](../specs/1.4.0/especificacao-gramatica.md)), sem alias | [Um nome com versão e um JSON](#consumidores), como na tabela abaixo |
| `sawe dispatch`, `check` e `step`; o host `sawe_orca.dispatch_pilot`; as capacidades de efeito do Orca | Quem coordena despacha pela plataforma e registra com `workflow.register@1` |
| A publicação de pareceres (`sawe_orca.publishing`, `review_transport`, `review_pilot`) | O worker publica o seu parecer, e `workflow.track@1` o prova pela publicação |
| As autorizações: `pilot.json`, `--authorization` (e o alias `--config`), `python -m sawe_orca.grants`, os fatos e as políticas de despacho | Nada. Um arquivo que ainda exista não é lido |
| As permissões por finalidade: `worker permissions`, `operations.permission_sets`, `permissions` numa finalidade, `requires` num papel | A configuração da plataforma do agente |
| `sawe operation close` e `sawe operation recover`, com todas as opções | A [superação por evidência](#observacao-gerenciada). O que ficou pendente de antes é encerrado com a 1.3.0, antes de subir |
| `operations.contracts` e o contrato que `register` gravava | Nada. O contrato já gravado numa operação continua a ser avaliado |
| `workflow.check@1`, `workflow.propose@1` e `plan --bindings` | `workflow.plan@1` |

**De um comando para um nome.** O comando antigo sai com código `1`, o stdout vazio e, no stderr, o que escrever. Nada é lido nem gravado.

| Até a 1.3.0 | Na 1.4.0 |
| --- | --- |
| `sawe next`, `context`, `plan` | `workflow.next@1`, `workflow.context@1`, `workflow.plan@1` |
| `sawe operation register`, `track`, `associate`, `show` | `workflow.register@1`, `workflow.track@1`, `workflow.associate@1`, `workflow.operation@1` |
| `sawe status` | `workflow.status@1`, só das operações do perfil no journal. A lista de workers do Orca não é mostrada por nome algum: pergunte ao Orca |
| `sawe reconcile`, `reconcile --dry-run`, de todas | `workflow.reconcile@1` e `workflow.reconcile.preview@1`, de uma operação por vez |
| `sawe doctor` | `host.diagnose@1`, sem perfil, para a configuração; `host.doctor@1`, com perfil, para os programas também |
| `sawe domain` e `profile`, `list` e `show` | `domain.list@1`, `domain.show@1`, `profile.list@1`, `profile.show@1` |
| `sawe model verify` | `planning.verify@1`, que recebe o plano, e não um arquivo |
| `--config-dir` e `--state-dir` | `XDG_CONFIG_HOME` e `XDG_STATE_HOME` |
| `context --dispatch`; `sawe demo`; `document inspect`, no exemplo; as `extensions` de um host | Nada |

- **Configuração antiga é recusada**, e `host.diagnose@1` diz o que tirar: as chaves acima; `authorization` ou `permissions` em `compliance`; `approved` ou `expires_at` no perfil; `domain.json` com `schema_version: 1`.
- **Checagens de conformidade:** `profile`, `runtime` e `model`; no exemplo documental, `executor`. O que uma observação antiga diz de outra fica gravado e não segura nada.
- **Journal:** o formato não mudou. A candidata lê os da 0.9.0, da 1.1.0 e da 1.3.0 sem mudar um byte (`tests/test_compatibility.py`).
- **Protocolo de tentativas** (`coordination.submit`, `Journal.begin_attempt`, `begin_call` e os que os acompanham): continua no núcleo como biblioteca, para um domínio de quem o usar. Nada do pacote o chama.
- **Como funcionava** está na [versão desta página na tag `v1.3.0`](https://github.com/A11yDevs/sawe/blob/v1.3.0/docs/architecture/current.md).

<a id="fronteiras-e-composicao"></a>
## Fronteiras e composição

Quatro pacotes, com dependências apontando para o núcleo. Os testes de arquitetura (`tests/test_packaging.py`, `tests/test_composition.py`) verificam a direção.

| Pacote | Responsabilidade | Não conhece |
| --- | --- | --- |
| `sawe` | Work Units, recursos, snapshots, operações e tentativas, journal, transições, avaliação de resultados e de contratos, OPA e a interface por nome | Domínio, Orca, GitHub, ACP, LLMs |
| `sawe_dev` | O que issues, PRs, reviews, achados, gates de merge, variantes de ciclo de vida e efeitos significam | Qualquer integração concreta |
| `sawe_orca` | Operações e formatos concretos: Orca, GitHub, ACP, runtimes de agentes, e a composição com `sawe_dev` sob o comando `sawe` | — |
| `examples/documents` | Segundo domínio, local e sintético: extrair, validar, corrigir e exportar um documento. Usa só `sawe` | `sawe_dev`, `sawe_orca`, GitHub, ACP |

Um novo domínio não pode exigir alteração em `sawe`; `examples/documents` é o teste disso (`AGENTS.md`).

**Composição.** O host entrega o que é particular por `sawe.capabilities.main(argv, runtimes=[...])`, com objetos já construídos (`sawe.composition`). Nada é importado por um nome configurado.

- Um `Runtime` é um domínio: o que um alvo significa, o que ele acrescenta à entrada de cada nome e seus observadores. Dois do mesmo domínio são recusados na montagem.
- O perfil escolhe o domínio pelo nome: o runtime com o nome da definição do domínio. Nenhum é erro, que diz os nomes que há; não há padrão. O que a definição declara em `capabilities` só dá nome ao que um plano pode citar. Por isso todo pedido com `--profile` exige a definição de domínio instalada. Uma operação acompanhada só aceita perfil do próprio domínio.

**Perfis suportados.**

| Composição | Domínio | O que oferece |
| --- | --- | --- |
| `sawe` instalado | Software (`sawe_orca` + `sawe_dev`) | todos os nomes da [página](public-surface.md) |
| `python examples/documents/documents_demo.py` (host de exemplo) | `documents-demo` | os que não são só de software |

A `sawe` instalada não contém o segundo domínio; ele só existe no host de exemplo.

<a id="capacidades"></a>
## Capacidades (F01–F17)

Os IDs F* identificam o planejamento, não pacotes. Uma capacidade só ganha subpacote quando tem uma fronteira coesa. Só F03, F10 e F17 têm documento próprio ([F03](f03-expected-effect-contracts.md), [F10](f10-operational-context.md), [F17](f17-domain-independence.md)); a F06 tem uma página de desenho ([F06](f06-planning-shadow.md)), sem implementação. Para as demais, o nome é o vocabulário candidato do despacho do Architect (18/12/2026), e o mapeamento canônico do ID fica **a confirmar**. O estado vem do código de `main`: `integrada`, `parcial`, `proposta` ou `a confirmar`.

| ID | Capacidade | Estado | Onde está hoje | Nome de código candidato | Fonte |
| --- | --- | --- | --- | --- | --- |
| F01 | Motor de workflow | parcial; ID a confirmar | `sawe.transitions` (transições declaradas sobre fatos), `sawe.engine`, `sawe.managed.next_state` | `workflow_engine`, só se surgir um limite operacional verificável; não é o pacote `sawe` inteiro | código |
| F02 | Catálogo de capacidades | parcial; ID a confirmar | `sawe.domain` (definição do domínio, capacidades declaradas), `sawe.composition` (registro explícito por adaptador e nome) | `capabilities` | código |
| F03 | Verificação e reconciliação de efeitos | parcial | `sawe.effect_verification` (com `sawe.contracts` reexportando), `sawe.rules` e as regras `contracts.clp`/`witnesses.clp`; `sawe_dev.effect_verification` (com `sawe_dev.effects` reexportando) e `attribution.clp`/`realization.clp`; `sawe_dev.operations.effects` (caminho legado); `sawe_orca.runtime` (I/O) | `effect_verification`, no núcleo e no domínio de software ([abaixo](#modularizacao-f03)) | [F03](#contratos-de-efeito-f03) |
| F04 | Eventos do workflow | parcial; ID a confirmar | eventos e transições gravados por `sawe.journal` (`record_observation`, histórico de operações) | `workflow_events` | código |
| F05 | Coordenação de unidades de trabalho | parcial; ID a confirmar | `sawe.coordination` (reservar, conferir de novo, tentar, registrar), `sawe.work_unit`, exclusividade no journal | `work_coordination` | código |
| F06 | Planejamento simbólico | modo shadow de uma Work Unit ([#76](https://github.com/A11yDevs/sawe/pull/76), [#73](https://github.com/A11yDevs/sawe/issues/73)); depois da #76, em `main` e na tag `v0.9.0`: observação qualificada e de execuções, reconciliação com escrita e recuperação de recibo (S-1a a S-1b3), vínculo das ações (S-2a, S-2b), a IR v1 com `--ir` (S-3a), a forma conferida e a verificação de um modelo, hoje `planning.verify@1` (S-3b); a [avaliação de um plano proposto de fora](#plano-proposto) (P3-a da 1.5.0); sem execução guiada por plano | `sawe.planning` (núcleo), `sawe_dev.planning` (catálogo de software), `PLANNING` em `examples/documents` | `planning` | [roadmap](roadmap.md#planejamento-simbólico-pddl), [desenho](f06-planning-shadow.md) |
| F07 | Execução e replanejamento | fora do SAWE desde a 1.4.0 (SEP-0006) | só o acompanhamento de operações externas | `execution_loop` | código, [SEP-0001](sep/sep-0001-escopo-1.0.0.md#3-o-passo-guiado), [roadmap](roadmap.md#execução-supervisionada-e-autorização) |
| F08 | Transferência de contexto entre agentes | a confirmar | nada próprio; a mais próxima é a reconstrução de contexto da F10 | `handoff` | — |
| F09 | Métricas e observabilidade | proposta; ID a confirmar | nenhum módulo; só os traços `derivation.runs` dos contratos | `telemetry` | — |
| F10 | Reconstrução de contexto operacional | integrada | `sawe.context`, `sawe_dev.context`, `sawe_dev.projection` | `context` (já é o nome) | [F10](#observacao-e-contexto-f10) |
| F11 | Governança de releases | a confirmar | nada no código; tags e qualificação seguem o processo da [#24](https://github.com/A11yDevs/sawe/issues/24) | `release_governance` | — |
| F12 | Adoção e registro de trabalho | parcial; ID a confirmar | `workflow.register@1` e a adoção única e exclusiva em `sawe.journal` | `work_adoption` | código |
| F13 | Autorização de operações | fora do SAWE desde a 1.4.0 (SEP-0006) | `sawe.opa` e a política do consumidor (`consumer.rego`), que só decide o que se pode pedir por nome | `authorization` (já é o nome) | código, [política](#política-e-regras) |
| F14 | Atestação de execução e atribuição | parcial; ID a confirmar | `sawe_orca.transcript`, `opencode`, `pi`; `sawe_orca.managed.evidence` | `runtime_attestation` | código |
| F15 | Supersessão de trabalho | parcial; ID a confirmar | `supersedes` e `considers` entre relatórios (`sawe_orca.acp`, `sawe_dev.findings`); `sawe.supersession` entre tentativas | `supersession` | código |
| F16 | Vínculo entre issue e PR | parcial; ID a confirmar | `sawe_dev.units` (`associate`), `issue_association` em `runtime` | `issue_pr_linking` | código |
| F17 | Independência de domínio | integrada | princípio transversal: direção das dependências, `sawe.composition`, `examples/documents` | nenhum; não pede pasta | [F17](#fronteiras-e-composição) |

**Sobreposições.**
- *F14 e F03:* a F14 diz de onde vem a evidência de uma execução (transcript, sessão, recibo do publicador). A F03 usa essa evidência para julgar se um efeito aconteceu e é desta tentativa. Por exemplo, `managed.evidence` (F14) alimenta `_produced` e `effects()` (F03 legado), e o recibo de `publishing` (F14) alimenta `sawe_dev.effects.locate` (F03 por contrato).
- *F15 e F03:* `supersedes` ordena relatórios (F15) e também sustenta a continuação de uma correção (`findings_answered`).
- *F12, F05 e F16:* `register` adota uma operação (F12), a exclusividade a coordena (F05), e a associação liga a issue ao PR (F16).
- *F13 e F03:* OPA decide o que um consumidor pode pedir (F13). Nunca prova efeito (F03).
- *F01 e F07:* as transições decidem a elegibilidade (F01). Quem executa é outro.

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
- `pyproject.toml` empacota `rules/*.clp` de cada pacote, `machines/*.jsonc` e, desde a P1 da 1.6.0, os `presets/*.jsonc` do pacote que os oferece. `tests/test_packaging.py` confere que toda regra está numa pasta `rules/` de um pacote e é nomeada pelo módulo ao lado, e que todo preset está numa pasta `presets/` oferecida pelo host ao lado e só é lido por `sawe.presets`. A lista de regras e as guardas de vocabulário do núcleo percorrem as subpastas.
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

**Journal.** SQLite único em `~/.local/state/sawe/journal.db` (`XDG_STATE_HOME`), fora do diretório de configuração.

- Registro de operações com chave semântica (independente de modelo e agente), tentativas e estados `intended → submitted → worker_completed → committed/failed`. `uncertain` fica protegido contra repetição automática. `workflow.reconcile@1` pergunta ao Orca pelo dispatch da operação, pelo seu id, e nunca transforma o término do worker em sucesso da tarefa; o que não pôde ser lido é `unavailable` e mantém a reserva. **Desde a S-1b2 ([#80](https://github.com/A11yDevs/sawe/pull/80), [desenho](f06-planning-shadow.md#s1b2), na tag `v0.9.0`):** só pergunta pela execução identificada da tentativa atual (ou pelo `dispatch_id` de uma operação registrada), confere a revisão da operação na escrita e não interrompe o laço por um erro numa operação.
- O formato é versão e estrutura (`user_version`). Um arquivo de outro formato, como os das versões anteriores à 0.2.0, é recusado sem alteração e não há importação. Versões anteriores também falham ao abrir o formato novo, mas isso é só uma guarda: cada versão usa o seu diretório de estado e nunca duas versões usam o mesmo.
- Um recurso exclusivo tem um escritor, despachado pelo SAWE ou registrado a partir do Coordinator. No Orca é um diretório de um host, qualquer que seja o seletor: duas workspaces no mesmo diretório são o mesmo recurso. Despacho cuja worktree o Orca não identifica é recusado, e também qualquer despacho enquanto um escritor registrado estiver em worktree desconhecida. O **registro** nunca é recusado por isso (o trabalho já começou): `resource_conflict` lista quem mais pode estar escrevendo. A garantia cobre o que está no journal, não o que ninguém registrou, e não é lock distribuído.
- F10 e F03 não alteraram o schema (decisões D05/R23); registros de operação evoluem de forma aditiva em JSON.

**Compatibilidade.** `0.2.0` é a fronteira incompatível com os formatos experimentais anteriores. O procedimento histórico de transição está em [F17 §8.4](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f17-domain-independence.md#L213-L222) e só se aplica com autorização do mantenedor. Entre `0.2.1` e `0.3.0` o journal não muda. Esta documentação não deduz o estado de sessões ou workers de versões antigas.

<a id="operacao-e-guardas"></a>
## Operação e guardas

**Autoridade.** Recomendação, autorização, estado do worker, efeito observado, atribuição e objetivo são coisas separadas.

- `workflow.next@1` nunca escreve no GitHub nem despacha; `request_merge_decision` só significa que um humano pode ser consultado. Mas ela **grava** no journal a Work Unit que viu.
- O SAWE não lê autorização. Campos de uma (`approved`, `expires_at`) são recusados no perfil. O journal e a configuração **não são fronteira de segurança**: um processo do mesmo usuário com acesso a shell e arquivos pode contorná-los ou chamar o Orca diretamente.
- Opções só valem pelo nome inteiro: uma abreviação passaria por uma regra de permissão que procura o nome (Q01).

**Só há observação e registro.** Cada nome lê o Orca, o GitHub ou os agentes, e só o journal local é escrito, pelos que pedem `--mode execute`. [O que executava saiu](#o-que-saiu-na-1-4-0).

Quem coordena pede [por nome](#consumidores), para um consumidor que o perfil declara. As regras com que um agente fica preso à `sawe` são do operador do host, e o SAWE não as gera. Isso restringe um agente, não um processo. Nenhum teste ou CI lança worker real, e a integração com o Orca real não é exercitada no empacotamento.

**Inventário (Q03).** Só `host.doctor@1` lê o inventário: todas as páginas da lista de workers do Orca, qualquer que seja o estado. Conta como ativo todo worker que não seja `exited`; com o inventário completo, também não conta um `unverifiable` cujo registro prova, pela estrutura, que não ocupa recurso: transferido ao sucessor (Q03-R1) ou nunca materializado (Q03-R2). O texto livre de `liveness.detail` nunca prova nada. Página que falha, repete ou contradiz outra, ou um Orca que listou um único Run, tornam o inventário incompleto: prova quem está lá, nunca que ninguém mais está. Por nome, a checagem `orca-workers` diz só se a lista pôde ser lida inteira (`ok`). `workflow.status@1` responde do journal e não pergunta nada ao Orca, e a lacuna `global_capacity` do contexto não aponta consulta alguma, porque nenhuma diz quantos workers há.

A leitura não depende do terminal de onde é chamada ([#105](https://github.com/A11yDevs/sawe/issues/105)): `Orca._run` executa o `worker-list` na raiz do sistema e sem as variáveis que dizem quem chama. Se a resposta ainda não é de todos os Runs, a primeira página é pedida mais uma vez, com `ORCA_STRUCTURED_SESSION=1`, um detalhe interno do Orca; uma que ainda é de um Run só levanta `OrcaScope`. As páginas são lidas em sequência, portanto não são um retrato de um instante. Os outros não leem o inventário: o acompanhamento de um dispatch conhecido usa a consulta direta por id.

**O texto de uma falha de outro programa é mostrado, nunca gravado (desde a 1.2.0, D-120-12).** `last_failure`, `lastError` e a mensagem de erro do Orca aparecem na resposta e na tela em uma linha de até 300 caracteres, com a pasta pessoal trocada por `~` e o que parece credencial por `***`. Isso reduz o risco, não o elimina: por isso o journal guarda só o tipo do erro, o comando, o código de saída, o código de erro se for um dos conhecidos (senão, `not known`) e o ID do dispatch, no evento `dispatch_seen`. O que versões anteriores gravaram fica como está.

**O mesmo vale para `track` (desde a `1.2.0`, C0-01 a C0-03 da [SEP-0004](../specs/sep-0004/especificacao.md#lote-de-correções-c0)).** Quando o `gh`, o Orca ou o runtime de um agente falha, a resposta de `workflow.track@1` mostra o que ele disse, pela regra acima, em `notes`, `unread` e `integrity`. A observação gravada em `operations` e em `events` traz no mesmo lugar a fonte e o que se conhece da falha: `OrcaError: orchestration worker-show exited 1 (busy)`, `GitHubError: api graphql exited 4` ou, sem código, `RuntimeEvidenceError: not known`. De uma resposta sobre outra PR, outro Run ou outra tarefa, é gravado que era outra, sem o nome que ela deu. A lacuna continua gravada e nada é decidido de outro modo. Uma nota escrita só pelo SAWE é igual nos dois lugares. `operation show`, `context` e `status` leem o que foi gravado: o texto só aparece na resposta de quem perguntou. No código, a exceção diz se a mensagem é toda do adaptador (`ours`) ou o que dela pode ser gravado (`recorded`); sem nenhum dos dois, só o tipo é gravado.

**Uma reserva é fechada numa transação só (desde a 1.2.0, R124-12; protocolo do núcleo, que nenhum comando usa desde a 1.4.0).** O que falha antes do início fecha a operação como `not_committed` por `Journal.release`, só se ela ainda está `intended`, na mesma geração em que foi reservada ou reaberta, e nenhum processo começou uma tentativa. `mark` recusa a mesma passagem com uma tentativa que começou, e `reopen` recusa com uma `started`: a mensagem diz que nada gravado conta como ela terminou e que nada resolve esse estado, porque `reconcile` não trata uma operação já encerrada (C0-06). Uma tentativa `uncertain` reaberta passa ao estado provado da operação, `failed` ou `not_committed`. Uma tentativa só começa na reserva para a qual foi conferida: se outro processo reabriu a operação nesse meio-tempo, `begin_attempt` recusa com `StaleError`, sem gravar nada (R124-15).

Está em `main` desde a [#124](https://github.com/A11yDevs/sawe/pull/124) (`92912f3`). O merge dela, em 26/12/2026 (UTC), ratificou as decisões D-120-6 a D-120-9 e D-120-12.

<a id="antes-do-despacho"></a><a id="uma-autorizacao-por-parecer"></a><a id="autorizar-de-novo"></a><a id="configuracao-da-autorizacao"></a><a id="permissoes-por-finalidade"></a><a id="permissoes-no-opencode"></a><a id="sessao-do-opencode"></a>
**O que era conferido antes de um despacho, as autorizações e as permissões por finalidade** [saíram na 1.4.0](#o-que-saiu-na-1-4-0). Da sessão do OpenCode, `track` continua a ler o agente, o modelo, as entregas e quantos comandos foram recusados (`session.refusals`).

**Liveness (Q04).** Um worker visto encerrado é tratado como encerrado enquanto o Orca não responde, a menos que tenha sido visto de outro modo desde então: ele pode ter retomado, e só um novo término o assenta. Término não é deduzido por sumir da primeira página nem pela alegação do executor.

**Qualificação 0.2.1 (Q01–Q06).** Os critérios, o procedimento por versão e os registros específicos da época continuam na [fonte histórica](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/v0.2.1-operational-qualification.md). Esta documentação não cria nova campanha de ativação.

<a id="fluxo-de-software-next"></a>
## Fluxo de software: `workflow.next@1`

`workflow.next@1`, com `target` `OWNER/REPO#PR`, lê uma PR e seus relatórios ACP publicados e responde com uma decisão.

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
sawe --profile P --consumer C --mode execute workflow.register@1 '{"target":"OWNER/REPO#N","dispatch":"ctx_…","purpose":"correction","finding":["KEY"]}'
sawe --profile P --consumer C --mode execute workflow.track@1 '{"operation":"ctx_…"}'
sawe --profile P --consumer C --mode execute workflow.associate@1 '{"operation":"ctx_…","pr":N}'
sawe --profile P --consumer C workflow.operation@1 '{"operation":"ctx_…"}'
```

- `N` é a PR, ou a issue enquanto não há PR. A Work Unit da issue mantém a identidade quando a PR aparece. A associação guarda como se sabe e só evidência nova a fortalece: `declared`, `closes_issue`, `created_by_operation`. Uma Work Unit tem uma PR; a segunda é recusada.
- `register` tira o snapshot inicial (HEAD e base); um dispatch é uma operação, e registrar de novo devolve o primeiro registro (recusa se alvo, finalidade, achados ou snapshot diferem). Papel que escreve prende sua worktree. Se o registro falha, registre de novo: nunca repita o despacho.
- `config.operations` do perfil diz o que cada finalidade significa (`roles`, `purposes`, efeitos `head_advanced`, `report_published`, `findings_answered`).
- `track` mantém as respostas separadas: `compatibility`, `configuration`, `divergences`, `worker`, `delivery` (`confirmed`, `associated`, `consistent`), `snapshots` (`initial`, `delivered`, `current`), `objective` (`proven` exige toda a evidência vinda desta operação, com entrega confirmada) e `compliance` (`compliant` exige todas as verificações `satisfied`).
- **Fim do worker e objetivo comprovado.** `worker_completed` quer dizer que o worker acabou: libera o escritor, não diz que algo foi entregue ou resolvido. Uma operação comprovada e aceita em todo lugar fica `committed` e continua assim quando o HEAD avança (é histórico, não prontidão). No acompanhamento legado de software, uma operação aberta passa a `failed` quando o término foi reconhecido, há ao menos um efeito esperado e todos foram avaliados como `false`, a entrega é `none` e o estado declarado pelo worker é diferente de `succeeded`, inclusive quando esse estado está indisponível (`sawe.managed.next_state`; operações com contrato versionado não usam esta condição). Uma lacuna material, como uma lista lida em parte, pode deixar um efeito indeterminado (`null`). Como indeterminado não é `false`, a condição não se cumpre: com o worker encerrado, a operação fica em `worker_completed`, sujeita à reconciliação. Ali, o que não está `committed` nem `failed` segura as transições: `operation_outcome_unproven` ou `operation_not_accepted`. A entrega pode estar provada com a conformidade desconhecida: as duas nunca se fundem, e aceitar `unknown` (`operations.compliance` do perfil) deixa o trabalho seguir, mas o registro continua `unknown`.
- **Superação por evidência (SEP-0006, D-SEP6-10; desde a 1.4.0).** Uma tentativa que terminou sem prova deixa de segurar o trabalho quando outra, posterior, provou o mesmo objetivo. `sawe.supersession` decide, a cada leitura, com a mesma resposta para `next`, `context`, `plan` e as guardas; nada é gravado e não há comando. O kernel confere estado, veredito, contrato, efeitos e ordem; o domínio só diz se é o mesmo trabalho, se um pedido cobre o outro, se a revisão entregue valia quando foi julgada e se a evidência está de pé agora. Só um "sim" serve.
  - *Ordem:* vem de quando cada uma executou e entregou, nunca de quando foi registrada. O fim da primeira é o que o executor data (o recibo, no exemplo documental; `completedAt`, se o Orca o enviar); sem data, é quando o journal o soube, e ele não pode ser posterior à prova. Entre os relógios do Orca e do GitHub há 60 segundos de folga.
  - *O que solta:* `operation_outcome_unproven` e, se nenhuma checagem dela ainda segura, o `operation_pending` do plano. Uma checagem de conformidade só sai se o perfil a declarar em `operations.resolved_by_substitute` (`profile`, `runtime`, `model`; no exemplo, `resolved_by_substitute`, com `executor`) e a da substituta estiver `satisfied`. A superada continua no journal como estava e em todos os outros cálculos.
  - *O que mostra:* `superseded_by` e `releases`, ou `not_superseded_by`, com um código para cada candidata ([o que fazer com cada um](../../integration/SKILL.md)). Evidência editada, retirada ou contestada (uma review dispensada no GitHub) derruba a superação, sem mudar a conclusão da substituta; revisão nova, não. `held` só olha as checagens que o domínio faz hoje: outra, que esteja numa observação antiga, não segura nada. O plano só a aceita se a substituta está na mesma leitura, uma só vez e `committed`; no exemplo, os registros de execução usados para decidir são fontes do plano, lidas de novo no fim.
  - *Limites:* operação com contrato não é comparada em software (`contract_not_compared`). Se o Orca não datar o fim, uma tentativa acompanhada só depois da que a substitui continua segurando, até outra provar o objetivo. Um observador de execuções instalado no plano ainda pede a conciliação dela.
- Uma operação `abandoned` foi encerrada por uma pessoa até a 1.3.0. Abandono não é sucesso nem falha. Nada na 1.4.0 o faz.
- **Prova de entrega** (`evidence`): identificador da publicação, respondido enquanto o GitHub a data, a um comando que o runtime registrou como `succeeded`, que `published` nesta PR e não perguntou mais nada ao GitHub (`exclusive`); conteúdo `unedited` desde então; e, para reviews, o commit do relatório (`snapshot`). É o que o runtime registrou, não uma assinatura: um agente que forja a saída dos próprios comandos não é detectado. A confirmação vale para uma publicação e o texto que ela tinha (`proofs`); edição ou republicação exige nova prova; enquanto a publicação não está, não foi lida ou não é admissível, a prova fica como histórico (`lapsed`).
- O que cada runtime mostra: OpenCode (perfil carimbado pelo harness, modelo, entregas e recusas por ferramenta); Pi (sem perfis nomeados; modelo e entregas); Claude Code (perfil ausente das transcrições de workers iniciados pelo Orca; modelo e entregas; as entregas da sessão são lidas pelo leitor somente leitura `ClaudeCode`, V08-R4, em `main` e na tag `v0.8.0`, fora da `v0.7.2` e anteriores).
- Limites conhecidos: ACP não tem campo que ligue um relatório à operação, então esse vínculo não é afirmado; `gh pr review` não imprime identificador, então um review publicado com ele fica no máximo `associated`; uma PR nomeada por variável, ou um script que publica, não é reconhecida; um commit só conta quando `git commit` ou `git push` o imprimiu (ou um `git commit` silencioso estava em curso à data e o mesmo comando o listou); a sessão é procurada no diretório do worker, então acompanhe antes de remover a worktree; transcrições são lidas em memória e o journal só guarda perfis, modelos e a contagem de recusas por ferramenta.
- **Operação que o próprio SAWE despachou, até a 1.3.0.** É mostrada, acompanhada, conciliada e contada como a registrada (`tests/test_native_operations.py`). Se tem contrato, é julgada pelo que está gravado: sem a chamada da publicação, fica sem prova, e a publicação sozinha não a prova.

Chaves opcionais de `config` do perfil: `acp_validator`/`acp_validator_python`, `report_links`, `finding_links`, `variants`, `required_checks`, `human_stages` (padrão `["merge"]`) e `transitions` (substitui as transições padrão; precondições explícitas são obrigatórias). Os perfis de referência estão em `integration/profiles/`.

<a id="presets"></a>
## Presets e perfil derivado (1.6.0, P1)

Um **preset** é uma receita versionada, em dados de um pacote, que um host oferece no campo opcional `presets` de `sawe.composition.Runtime`, por `id@versão`. O arquivo fica em `presets/` ao lado do módulo do host e é JSONC estrito (`sawe.machine.parse`): comentários são aceitos, chave repetida, número fora do inteiro de até nove dígitos, mais de 64 KiB e mais de 16 níveis são recusados. A forma é:

```jsonc
{
  "schema": "sawe.preset@1",
  "id": "dev.full-review", "version": 1,
  "domain": "software-development",
  "description": "Toda mudança passa pelas duas revisões.",
  "config": { /* o que um perfil do domínio aceita em config */ },
  "open": ["repository", "operations.consumers"],
  "required": ["repository"]
}
```

- `open` são os **pontos** abertos: caminhos de chaves separados por pontos a partir de `config`, sem repetição e sem um ponto dentro de outro. `required` é um subconjunto dos abertos.
- O JSON Schema de teste em `tests/fixtures/presets/preset.schema.json` garante a forma estrutural do arquivo (as oito chaves, `schema`, padrões de `id` e de ponto, `version` no intervalo, `config` objeto e `minLength: 1` de `domain` e `description`). As recusas semânticas ficam só com o leitor `sawe.presets`: `required` fora de `open`, ponto aberto dentro de outro, caminho aberto através de valor que não é objeto, `domain` ou `description` só com espaços e a gramática de números estritos em `config` (inteiros não negativos de até nove dígitos, sem fracionários). Chave repetida, tamanho máximo e profundidade também só o leitor vê.
- Um preset fora da forma, ou dois arquivos com o mesmo `id@versão`, são `PRESET_INVALID` e só atingem quem nomeia um preset. Um preset é lido e conferido quando pedido; um arquivo errado não derruba perfis sem preset.
- Os presets distribuídos são `dev.full-review@1` (de `new.json`), `dev.review-by-impact@1` (dos perfis da Acessília, sem as condições daqueles repositórios: as genéricas são `security`, com `SECURITY*`, e `breaking_change`) e `documents.checked-export@1` (do exemplo documental). Nos de software são abertos `repository`, `issue`, `integration_branches`, `required_checks`, `acp_validator`, `acp_validator_python`, `acp_role_types`, `report_links`, `finding_links` e `operations.consumers`; no segundo, também `variants.conditions`; no documental, `library` e `operations.consumers`. Exigidos: `repository` nos de software e `library` no documental. Trocar `variants.conditions` troca a lista inteira. Os digests dos presets publicados ficam em `tests/fixtures/presets/digests.json` e são conferidos em teste.
- Um **perfil da versão 2** (`"schema_version": 2`) tem `name`, `domain`, `preset` obrigatório com `id@versão` e `config`; aceita comentários e é lido pelo leitor estrito, com as mesmas recusas de forma de um valor do preset. `approved` e `expires_at` continuam recusados, como na versão 1. Um perfil da versão 1 continua lido pelo leitor JSON comum, exatamente como antes, e aceita o que o estrito recusa.
- A resolução fica em um só lugar (`sawe.presets.resolved`), por onde passam `composition.resolve`, `_described`, `doctor_profile` e a conferência do `sawe-setup`. O valor do perfil em um ponto aberto **substitui o ponto inteiro**, inclusive se for lista, objeto ou `null`; não há mistura. Um valor do perfil que só leva a um ponto aberto tem de ser objeto. O que está fora dos abertos é recusado, também com o valor igual ao do preset. O resultado é a configuração inteira em `config`, como antes, e o perfil sabe de qual preset veio (`preset` e os pontos dados).
- Depois da resolução, os consumidores declarados são julgados como na versão 1 (`CONSUMERS_INVALID`, `ROLE_ACTIONS`). Um preset não altera plano, operação nem journal; identidade, base do plano e `sawe-setup` com presets são de lotes seguintes.

| Código | Quando | Onde o texto aparece |
| --- | --- | --- |
| `PRESET_UNKNOWN` | O perfil nomeia um preset que o host não oferece, ou outra versão dele; o texto lista os oferecidos do domínio | `host.whoami@1` diz o código; `host.diagnose@1`, `preset: ...` |
| `PRESET_DOMAIN` | O preset oferecido é de outro domínio que não o nome resolvido do perfil | `preset: ...` |
| `PRESET_INVALID` | O arquivo do preset está fora da forma, ou dois têm o mesmo `id@versão` | `host.diagnose@1`, com o nome do arquivo ou o `id@versão` |
| `OVERRIDE_NOT_OPEN` | O perfil traz um valor fora dos pontos abertos, ou um não objeto no caminho de um ponto | `config.CAMINHO: ...` |
| `PARAMETER_MISSING` | Falta um ponto exigido | `config.PONTO: ...` |

Um perfil fora da forma continua `PROFILE_UNREADABLE`. Um perfil que só é olhado, de um domínio que a composição não serve, sem host não tem preset e é recusado (`PRESET_UNKNOWN`), não um erro interno. O `sawe-setup` confere um perfil da versão 2 já resolvido e nunca o muda; criar e migrar um perfil com preset é da P4.

**A 1.5.0 não lê um perfil da versão 2:** `schema_version: 2` é recusado por ela como `PROFILE_UNREADABLE`, sem efeito. Para voltar a ela, ponha de volta a cópia do perfil da versão 1; o journal serve às duas.

<a id="observacao-e-contexto-f10"></a>
## Observação e contexto (F10)

`workflow.context@1`, com `target` e, se quiser menos, `compact`, responde, numa consulta, o que se sabe agora sobre uma Work Unit, de onde, a que revisão e o que não se sabe. É calculado a cada consulta, não é armazenado e não autoriza nada. O domínio o oferece por um método `context`; `sawe.context` dá a forma e a parte vinda do journal; `examples/documents` é o segundo domínio que o implementa. Está **em `main` e na tag `v0.3.0`**.

- **Sem escrita.** O journal é copiado para a memória numa transação somente leitura e não é criado se não existe. O SQLite pode deixar o `-shm` e um `-wal` vazio ao lado dele (decisão ratificada: `mode=ro`, `query_only`, nunca `immutable`, sem checkpoint). `next`, ao contrário, grava a Work Unit que viu.
- `now` é a resposta de `workflow.next@1`: o mesmo cálculo. Se algo de que ele precisa (journal, GitHub ou validador ACP) não foi lido, `next_kind` é `unavailable`, sem transição nem prontidão (`unread`, `partly_read`); o observado permanece. `partly_read` ao lado de uma resposta quer dizer que o que falta não a altera.
- `stages`, desde a 1.5.0 e só a pedido, traz em `now.stages` os relatos de que o trabalho precisa e o que impede cada transição, separando o contrário do desconhecido ([campos](public-surface.md#nomes)). É a mesma avaliação do próximo passo, sem outra leitura: `sawe.transitions.examine` guarda a origem de cada impedimento, e `evaluate` é o resumo dela. O domínio entrega as etapas no tipo `sawe.context.Stages`.
- `sources` diz sobre o que cada fonte foi perguntada e quando (`at`; `until` se foram várias chamadas). Não é um retrato único. `published_at`, `recorded_at` e `about` são quando o relatório foi publicado, quando o journal foi escrito e a revisão.
- Cada operação mostra o que o journal gravou (`recorded`) ao lado do que o executor diz agora (`observed_now`): um nunca substitui o outro. `published_since` lista relatórios do mesmo papel desde o despacho e não os atribui. `runtime.observed` fica vazio porque nenhum leitor atesta qual runtime executou; `session_read_as` diz só de quem as sessões foram procuradas.
- `operations.status: none_recorded` quer dizer que ninguém **registrou**, não que ninguém trabalha. Um dispatch que ninguém registrou não aparece, e não há como perguntar por ele.
- Um achado mostra o que cada relatório declarou (`declared`) e o `state` calculado. `counts` cobre todos os estados, zeros incluídos. Um achado assentado marcado `divergent`, porque algo ainda em vigor declara outra coisa, nunca é encurtado.
- Para uma issue, a PR é a gravada no journal ou a única que o GitHub diz que a fecha; uma PR que só a menciona é candidata e não é seguida.
- `work.issue.url` e `work.pr.url`, desde a 1.5.0, são os endereços que o GitHub respondeu, sem outra leitura. Ausente quer dizer não informado: o que não foi lido, ou não é desta issue ou PR, não tem endereço, e o SAWE não monta nenhum. Eles não contam na meta de tamanho do `compact`.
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
| Software, review arquitetural e reavaliação (`"architectural_review"`, `"reassessment"`) | **em `main` e desde `v0.5.0` (incluindo `v0.6.0`, `v0.7.0`, `v0.7.1`, `v0.7.2`, `v0.8.0` e `v0.9.0`)**, opt-in ([#42](https://github.com/A11yDevs/sawe/issues/42)): `dev.architectural-review` 1 e `dev.reassessment` 1, sobre o mesmo `report_published` 1, com as mesmas regras CLIPS; fora de `v0.4.0` e `v0.4.1` | recibo do publicador e releitura do review |
| Software, demais finalidades (`track`, `next`, `context`) | **não**: caminho legado | transcript do runtime (ver Observação gerenciada) |

**O que o núcleo faz** (`sawe.effect_verification`, reexportado por `sawe.contracts`; `effect_verification/rules/contracts.clp` e `witnesses.clp`).

- Um contrato é dado: `all_of` e `any_of` sobre efeitos registrados por um domínio, cada um com versão e parâmetros. É ligado (`bind`) a uma operação e guarda a definição inteira; nada que mude depois o redefine. O digest distingue um contrato de outro; não autoriza nem autentica evidência. Contrato vazio, efeito desconhecido ou versão indisponível é recusado (erro de configuração não é efeito falso).
- Cada efeito é respondido por testemunhas, cada uma por si: o que uma não tem não é tirado de outra. Realização, atribuição (`confirmed`, `associated`, `consistent`, `none`), aplicabilidade e satisfação são dimensões independentes. Os valores são `true`, `false` e `null` (desconhecido). Só vira `false` onde o domínio olhou tudo o que havia a ver, ou há prova contrária; fonte parcial, indisponível ou não suportada nunca equivale a `false`. Com atribuição `confirmed` exigida, `associated`, `consistent` ou `none` sem prova contrária dá desconhecido.
- O objetivo agrega a expressão: `proven` se verdadeira; antes do fim comprovado do worker, o não positivo continua `pending`; depois, `false` é `unmet` e desconhecido é `unproven`. A alegação do worker nunca prova a expressão, e `proven` não implica `committed`.

**O que a #19 entregou para software** (`sawe_dev.published`, `sawe_orca.github`/`acp`/`evidence`): leitura paginada com identidade e cobertura, reviews submetidos e versionados, arestas de precedência admissíveis, as mesmas entradas para `next`, `context` e `track`. Uma publicação admissível já lida pode sustentar um fato mesmo quando a lista está incompleta. As conclusões que dependem da parte não lida, como a de que não havia parecer anterior, ficam indeterminadas (M01 e M02 em `tests/test_acquisition_matrix.py`). Para atribuir a entrega a uma tentativa, aplicam-se as exigências de identidade e versão da publicação e de vínculo com a execução.

**Contratos de review, até a 1.3.0.** Desde a 1.4.0 nada publica nem cria um contrato desses. O que segue vale para julgar o que já está gravado; o publicador, o transporte e o host do piloto, descritos aqui, [saíram](#o-que-saiu-na-1-4-0).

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
  - **Conectar antes de reservar (desde a 1.2.0, [#115](https://github.com/A11yDevs/sawe/issues/115), A-10 a A-18).** `review_transport.connect` abre a conexão TLS com `api.github.com`, com o certificado verificado, sem enviar nada de HTTP nem pedir a credencial. `Publishing` a abre antes de `begin_call`, e o envio usa essa mesma conexão: se ela não abre, nada é reservado nem gasto, e a mensagem diz isso e o tipo da falha. Uma conexão perdida não é refeita sozinha, e toda conexão aberta é fechada. Uma falha depois de aberta a conexão continua em dúvida, sem nova chamada, salvo se nada foi enviado.
    - **Chamada não enviada (A-19, R124-13).** A validade da autorização é conferida depois de conectar, depois de `begin_call` e no transporte, logo antes do envio. Se ela venceu, ou se não há credencial, a chamada é gravada como `call_not_sent`, a resposta diz `outcome: "not_sent"` com código 1, e a operação não fica em dúvida. Publicar pede outro pedido, com autorização válida, que recebe outra chamada.
    - O fato `publisher_reachable` só é falso quando a conexão foi tentada e falhou; a política de fixture responde `GITHUB_NOT_REACHABLE`. Uma política da 1.1.0 não o conhece, e a publicação é recusada do mesmo modo, antes da reserva. Observar (sem `--live`) também abre e fecha uma conexão.
    - `host.doctor@1` traz a checagem `github-tls`. Se o certificado não é confiável para o Python em uso, o texto diz isso e o que fazer.
    - `python -m sawe_orca.grants review` faz a mesma conferência antes de pedir `AUTHORIZE`: sem conexão, recusa e não grava nada.
    - A conexão é direta, como o envio sempre foi: `HTTPS_PROXY` não é usado.
  - `review_transport.publisher(repo, credential)` monta o publicador com escopo. `publisher_in_scope` entra nos fatos da política, e um repositório alheio é recusado antes de qualquer reserva.
  - A política do perfil piloto de fixture (`tests/fixtures/domains/orca-pilot`) recusa `publish_review` por padrão. Exige cada fato positivo, inclusive o escopo, e `already_called == false`. Fato ausente, nulo ou falso recusa.
  - A autorização humana continua vinculada por `check_binding`/`valid_at`: texto, execução, alvo, revisões, perfil e autoridade.
  - Até um POST por chamada, zero quando recusada. Uma resposta perdida fica `call_unresolved`, sem reenvio, e um review semelhante não a confirma.
  - A composição padrão (`sawe_orca.cli`) continua observacional. Não há App, credencial nem perfil real.
  - Os testes estão em `tests/test_review_pilot.py` e nos testes Rego da fixture.
  - **Publicar depois do `track` (desde a 1.2.0, [#117](https://github.com/A11yDevs/sawe/issues/117), D-120-1).** `operation_open` é verdadeiro em `submitted` e também em `worker_completed`, neste caso só se o Orca diz, agora, que o worker da mesma execução está `exited` e `succeeded`. `Journal.begin_call` aceita os dois estados, sempre uma chamada por execução e efeito. Todos os outros fatos continuam exigidos. Publicar não muda o estado: o `track` seguinte leva a operação a `committed`. Não há estado novo, e `user_version` continua 1.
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
  - **C10** parcial na `v0.4.0` e na `v0.4.1`: o catálogo de software delas admite só `technical-review`; em `main` e desde `v0.5.0` (incluindo `v0.6.0`, `v0.7.0`, `v0.7.1`, `v0.7.2`, `v0.8.0` e `v0.9.0`), a [#42](https://github.com/A11yDevs/sawe/issues/42) ([#44](https://github.com/A11yDevs/sawe/pull/44)) o amplia aos três reviews do fluxo;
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

**Despacho e contrato, até a 1.3.0 (#49, #55).** Um reviewer despachado com `technical_review` num perfil que contrata essa finalidade recebe o contrato `dev.technical-review@1`, e um architect despachado com `architectural_review` ou `reassessment` recebe `dev.architectural-review@1` ou `dev.reassessment@1` (#55, [#57](https://github.com/A11yDevs/sawe/pull/57), em `main` e desde `v0.7.0` (incluindo `v0.7.1`, `v0.7.2`, `v0.8.0` e `v0.9.0`), fora da `v0.6.0` e anteriores), vinculado à operação e à execução (`orca:<dispatch>`), na mesma gravação do recibo; o contrato é verificado antes da reserva, e sem regras suportadas o despacho é negado (`CONTRACT_UNSUPPORTED`). O review publicado depois por `sawe_orca.review_pilot` e acompanhado por `track` é julgado por esse contrato, como o de uma operação registrada: o fluxo inteiro chega a `committed`/`proven` em fixtures, com os mesmos digests das regras, e chegou a `committed`/`proven` no piloto operacional controlado com a `v0.7.2` em `A11yDevs/acessilia-toolbox#333` (reviews `6426710021` e `6426770605`, [#55#issuecomment-7875863466](https://github.com/A11yDevs/sawe/issues/55#issuecomment-7875863466)); em `main` e na tag `v0.8.0` (`da236f7` sobre `0718818`, [#71](https://github.com/A11yDevs/sawe/pull/71); #68, #70, `af4b478`, fora da `v0.7.2` e anteriores), a [#68](https://github.com/A11yDevs/sawe/issues/68) acrescenta uma autorização escopada à PR que cobre o despacho e a publicação do reviewer e do architect, e trata os achados 3b, 4 e 5 (V08-R1..V08-R4).

**Distinções que a redação vigente mantém.** O efeito observado (por exemplo, um review publicado) não é a atribuição à tentativa; a atribuição não é o objetivo comprovado; o objetivo comprovado não é a execução encerrada. Um review admissível sem atribuição comprovada pode informar o estado da PR, mas o efeito da tentativa fica indeterminado. Abandono humano não é sucesso e preserva a avaliação. As variantes legadas continuam reconhecíveis: operações sem contrato versionado são legadas, com as limitações já descritas (o `unmet` histórico do piloto não é reclassificado). Em documentos, o log anterior ao recibo não prova escrita, e um contrato `documents.effects` 1 ainda aberto recebe `rules_not_supported`.

<a id="plano-proposto"></a>
## Plano proposto de fora (P3-a da 1.5.0)

`workflow.plan.check@1` responde se o modelo admite, sobre o que há agora, os passos que outra pessoa ou agente propõe ([especificação](../specs/1.5.0/especificacao-verificacao-de-plano.md), D-VP-1 a D-VP-9). É uma consulta: não registra a proposta, não despacha e **não autoriza**.

- **A base.** `workflow.plan@1` e a avaliação trazem `base`: o `snapshot` e um SHA-256 do trabalho (domínio, unidade e perfil), das fontes lidas e da revisão de cada uma, do `snapshot`, do modelo, dos fatos conhecidos e do que era permitido. O trabalho e as fontes vêm da leitura qualificada (`sawe.planning_basis.observed`), e o perfil, do host. A mesma leitura tem a mesma base para qualquer objetivo. Evidência nova muda a base, mesmo com os mesmos fatos. O que o host observa das execuções não entra nela. É `null` quando nenhuma transição foi avaliada, como numa PR mesclada. Na saída de `workflow.plan@1` ela é declarada, mas opcional, porque `planning.verify@1` recebe esse tipo e aceita planos guardados de antes dela.
- **O pedido** traz `steps`, cada um com `action` e, se quiser, `capability` e `purpose` (sem o campo, nada é conferido; `null` diz que a ação não declara nenhum, e é conferido); e, opcionais, `goal`, `catalog` (`id@versão`) e `based_on`, o `base.sha256` sobre o qual se pensou. Mais de 64 passos (`MAX_DEPTH`) é `limit`, qualquer que seja o `max_depth` com que o plano foi pedido. Sem passos, a pergunta é se o objetivo já está alcançado.
- **A resposta** é a primeira que servir. Só `valid` sai com código `0`:

| `status` | Envelope | Quando |
| --- | --- | --- |
| `invalid_proposal` | `refused` | Catálogo, objetivo, ação ou vínculo que não é o declarado |
| `limit` | `refused` | Passos demais |
| `stale` | `unknown` | A base mudou: leia de novo |
| `unknown` | `unknown` | A leitura não sustenta um plano, ou um fato exigido não se sabe |
| `inadmissible` | `blocked` | Um fato está provado ao contrário, a ação estava retida na leitura, ou o objetivo não é alcançado |
| `valid` | `ok` | O modelo admite todos os passos, e eles chegam ao objetivo |

- **Cada passo** diz se foi admitido (`admitted`) e se depende de algo só previsto (`relies_on_predicted`). Um fato tocado por um passo anterior é previsto, mesmo com o valor que foi lido. `workflow.plan@1` diz o mesmo, pela mesma regra.
- **As regras** são as do planejador (`sawe.planning.plan`, com `proposed`). Um domínio a oferece se o `plan` do seu runtime aceita `proposed`.
- **Quem já instalou** só a tem depois de o nome entrar na política do domínio instalado e na lista do consumidor. O `sawe-setup` cuida disso (P3-b, [especificação](../specs/1.5.0/especificacao-instalacao-existente.md), D-IE-1 a D-IE-13):
  - **A política** que a pessoa não mudou, pelo SHA-256 (`src/sawe_orca/policies.json`), é trocada pela desta versão, com cópia e pergunta. Outra fica como está. Quem muda a política distribuída acrescenta ali o SHA-256 dela.
  - **`sawe-setup --planning`** liga os perfis de software que já existem: `planning`, se faltar, com `dev.review-cycle@2`; o consumidor `planner`; e as consultas que faltam em `planner`, `coordinator` e `panel`. Só acrescenta. Antes, confere o catálogo com as transições de cada perfil e pergunta à política, pelo OPA; se um dos dois não serve, nada é escrito. Um perfil novo já nasce assim, e, se a política recusa ou o catálogo não serve, o `sawe-setup` avisa. Um perfil atual sem consumidores só ganha o `planner`; `coordinator` e `panel` só entram na conversão de um de antes da 1.4.0.
  - **Links:** nada do domínio é escrito nem apagado através de um link abaixo da raiz da configuração.
  - **Entre ler e escrever:** se algo da configuração mudou, ou do domínio de fora que um perfil nomeia por caminho, ele para e pede para rodar de novo.
  - **Uma escrita que falha** é desfeita. Se não der, ele diz que ficou pela metade, e os comandos para devolver tudo. Uma queda de energia não está coberta.
  - **Voltar para a 1.4.0** pede a cópia da configuração, ou, se há links nela, os comandos que o `sawe-setup` mostra: ela recusa todos os consumidores de um perfil que lista `workflow.plan.check@1`. O journal serve às duas.

<a id="passo-guiado-g1"></a>
## Passo guiado (G-1, [#89](https://github.com/A11yDevs/sawe/issues/89))

Saiu na 1.4.0 ([o que ficou no lugar](#o-que-saiu-na-1-4-0)). `workflow.plan@1` continua a mostrar o plano, em modo shadow. O evento `guided_basis` de um passo antigo continua legível em `workflow.operation@1`. A descrição está na [página da `v1.3.0`](https://github.com/A11yDevs/sawe/blob/v1.3.0/docs/architecture/current.md#passo-guiado-g1).

<a id="passo-guiado-software-g2"></a>
## Passo guiado em software (G-2, [#90](https://github.com/A11yDevs/sawe/issues/90); preparação G-3 Parte A, [#93](https://github.com/A11yDevs/sawe/issues/93))

Saiu na 1.4.0 ([o que ficou no lugar](#o-que-saiu-na-1-4-0)). O catálogo `dev.review-cycle@2` continua a ser oferecido a `workflow.plan@1`. O evento `guided_basis` de um passo antigo continua legível em `workflow.operation@1`. A descrição está na [página da `v1.3.0`](https://github.com/A11yDevs/sawe/blob/v1.3.0/docs/architecture/current.md#passo-guiado-software-g2).

<a id="compatibilidade-1-0-0"></a>
## Compatibilidade 1.0.0 ↔ 0.9.0

**Desde a 1.4.0, o workflow `Compatibility` prova só a leitura:** as wheels da `v0.9.0`, da `v1.1.0` e da `v1.3.0` escrevem os seus journals, e a candidata os lê com a mesma resposta de quem os escreveu, sem mudar um byte (D-CE-13). O que segue, de ida e volta entre versões, foi provado até a 1.3.0 e é o registro disso.

Verifica a matriz de leitura, migração e rollback entre a `v0.9.0` e a `1.0.0` ([SEP-0001 §6.2](sep/sep-0001-escopo-1.0.0.md#62-matriz-de-leitura-migração-e-rollback-v1-d4), [#92](https://github.com/A11yDevs/sawe/issues/92), épico [#88](https://github.com/A11yDevs/sawe/issues/88)). Esta seção cobre a Parte A (testes em fixtures com as duas wheels em `tests/test_compatibility.py` e no workflow `.github/workflows/compatibility.yml`). A **Parte B**, o ensaio do operador sobre cópia de journal real, foi feita na wheel `1.0.0rc1` em 22/12/2026, com resultado `ok` ([registro](https://github.com/A11yDevs/sawe/issues/92#issuecomment-7955629704)), e vale para a `1.0.0` pela D-RC-6.

**Verificações C-1 a C-5 (Parte A, com a wheel da `v0.9.0` em `27c7ec2` e a wheel candidata, instaladas em `site-packages` de venvs separados):**

| Verificação | Resultado em fixtures (`tests/test_compatibility.py`) |
| --- | --- |
| **C-1** | 11 journals escritos pela `v0.9.0` (externo, `submitted`, falha não acompanhada, `failed`, `worker_completed`, `abandoned`, `committed`, `uncertain`, e reavaliação por publicar, publicada e `committed`) são lidos e continuados pela candidata com respostas idênticas e sem escrita nas leituras. |
| **C-2** | 12 journals guiados escritos pela candidata são abertos pela `v0.9.0` sem alterar bytes ao ler; a `v0.9.0` exibe `guided_basis` sem interpretá-lo, valida a IR v1 gravada (`model verify` → `verified`) e continua o fluxo (publicar/acompanhar, encerrar/substituir, recuperar/acompanhar, acompanhar falha/substituir, provar correção) sem exigir restauração do journal; o domínio documental também atravessa as duas versões nos dois sentidos até `goal_satisfied`. |
| **C-3** | Grants escritos pela `v0.9.0` (`dispatch_developer`, `dispatch_architect` exato e escopado, `publish_review`, `abandon_operation`, `recover_receipt`) são aceitos pela candidata; grant de outra revisão é negado (`denied`, `UNAUTHORIZED_TARGET`, nada gravado) tanto no despacho quanto em `sawe step --live`. |
| **C-4** | Com perfil `dev.review-cycle@1`, `plan --bindings --ir --pddl`, `next`, `next --compact` e `context` dão respostas idênticas nas duas versões; catálogo `@1`, transições padrão, contratos de review, SHAs dos `.clp`, schema do journal (`user_version=1`) e `sawe.planning-ir@1` permanecem idênticos. |
| **C-5** | `plan` da `v0.9.0` com `dev.review-cycle@2` é recusado com código `1` (`PlanningError`, `'dev.review-cycle@2' is not offered here`), sem alterar o journal. |

**Volta à `1.1.0` (CP-19, C0-05 da SEP-0004).** A mesma suíte instala também a wheel da `v1.1.0` (`03fb488`). Ela lê, sem escrever, um journal desta versão com uma chamada não enviada (`call_not_sent`) e com uma operação reaberta depois de uma tentativa `uncertain`. Não concede nada a mais: mesmo com autorização válida, não toma outra chamada, não publica e não começa outra tentativa. A chamada não enviada aparece nela como chamada em dúvida, que é a leitura conservadora. Ela também publica, uma vez, com a autorização que `grants publish` desta versão escreve (CP-20).

**Da `1.1.0` à candidata e de volta (CP-21 a CP-23, D-120-20).** A candidata lê sem escrever os 11 journals escritos pela `v1.1.0` e leva cada operação ao mesmo estado (CP-21). Ativada sobre um deles, inicia um passo; de volta, a `v1.1.0` usa o journal atual, reconhece esse worker e recusa outro (CP-22). Com a cópia feita antes da ativação, ela aceitaria um segundo worker: por isso a cópia antiga não é um caminho de volta depois de um efeito (CP-23). Tudo com journals de teste.

**Comportamentos observados e limites:**
- **P-b (`@2` na `v0.9.0`):** com perfil em `dev.review-cycle@2`, a `v0.9.0` recusa `plan` (C-5) e, em `next` e `context`, responde igualmente fora a `capability` de `request_reassessment` (`null` na `v0.9.0`, `dispatch_architect` na candidata); voltando o perfil a `@1`, tudo coincide.
- **P-c (ativação do passo guiado):** subir para a candidata com perfil em `@1` não ativa o passo guiado de software (`sawe step` responde `blocked` com `no_direct_capability`); é preciso mudar o perfil para `dev.review-cycle@2`.
- **P-d (cópia do journal antes do upgrade):** copiar apenas `journal.db` pode perder escritas ainda presentes em `journal.db-wal`; a cópia preventiva deve ser feita com `.backup` do SQLite.
- **P-e (perfil com `purpose` malformado):** exceção à linha "Perfil: sem mudança" da SEP-0001 §6.2 — um perfil com `transitions` próprias que traga `purpose` malformado ou sem `capability` era aceito pela `v0.9.0` (que ignorava a chave) e é recusado pela candidata nomeando a transição; nenhum perfil do repositório usa isso.
- **P-f (ordem no rollback):** a `v0.9.0` não exibe `awaits: "publication"`, de modo que voltar com uma reavaliação aberta facilita fechar a janela de publicação, que nela, como até a `1.1.0`, o `track` fecha (desde a 1.2.0, não fecha); por isso mantém-se a regra de publicar, acompanhar ou encerrar operações guiadas abertas com a `1.0.0` antes de voltar.

**Decisões da #92 (D-CP-1 a D-CP-5 ratificadas pelo mantenedor no merge da #98 (22/12/2026)):**
- **D-CP-1:** rollback `1.0.0 → 0.9.0` sem restauração do journal (a cópia prévia via `.backup` segue obrigatória como precaução, não como etapa de rollback).
- **D-CP-2:** a compatibilidade compara as wheels instaladas (cada ato no Python do venv da sua versão; base construída de `27c7ec2`).
- **D-CP-3:** obrigatório na CI (`SAWE_REQUIRE_COMPAT=1` em `.github/workflows/compatibility.yml`), opcional localmente (pulado quando as variáveis das duas wheels não estão definidas).
- **D-CP-4:** o ensaio sobre journal real (Parte B) é conduzido pelo operador sobre a wheel candidata, com script fora do repositório.
- **D-CP-5:** P-e é documentada e testada, não flexibilizada em `src/`.

**Versão candidata `1.0.0rc1` (D-RC-1 a D-RC-6 ratificadas pelo mantenedor no merge da #100 (22/12/2026), e D-RC-7, no merge da #101 (23/12/2026)):** o ensaio (Parte B da #92) e a V1-05a (#93) rodaram sobre a mesma wheel, construída e qualificada uma vez do commit integrado da candidata, nesta ordem.
- **D-RC-1:** a candidata não é release, e a estabilidade de [public-surface.md](public-surface.md) começa na `1.0.0`.
- **D-RC-2:** do merge da candidata ao fim do piloto, `src/`, `examples/` e `pyproject.toml` não mudam em `main`. Uma mudança em `src/` produz a `1.0.0rc2`, e qualificação, ensaio e piloto se repetem.
- **D-RC-3:** a tag anotada `v1.0.0rc1` é decisão do mantenedor, depois da qualificação, sem GitHub Release.
- **D-RC-4:** uma só wheel, identificada pelo SHA-256 da qualificação, é a instalada no ensaio e no piloto; ela não é reconstruída em cada host.
- **D-RC-5:** CP-11 exige os identificadores da `v0.9.0` idênticos e `dev.review-cycle@2` presente, e admite identificadores acrescentados.
- **D-RC-6:** a `1.0.0` muda, sobre a candidata pilotada, só versão, documentação e testes de documentação. A evidência do ensaio e do piloto vale para ela quando os arquivos dos pacotes nas duas wheels são idênticos byte a byte.
- **D-RC-7:** com a V1-D9 da [SEP-0001](sep/sep-0001-escopo-1.0.0.md), o "piloto" de D-RC-2, D-RC-4 e D-RC-6 é a V1-05a. O congelamento de D-RC-2 vale até o mantenedor declarar a `1.0.0`. O ciclo guiado em ensaio (§7.1, itens 4 e 5) são os módulos `tests/test_software_guided_step.py` e `tests/test_g3_pilot_preparation.py`, rodados contra a wheel instalada: `SAWE_REQUIRE_OPA=1 python -m pytest -q -o pythonpath= tests/test_software_guided_step.py tests/test_g3_pilot_preparation.py`.

<a id="politica-e-regras"></a>
## Política e regras

- **OPA/Rego** decide o que um [consumidor](#consumidores) pode pedir por nome (`consumer.rego`). As políticas de referência estão em `tests/fixtures/domains/software-development/policies` e `examples/documents/domains/documents-demo/policies`, com testes Rego. Não decide mais efeito algum, e não produz fatos de realização ou de atribuição.
- **CLIPS** (`clipspy`) avalia os contratos de efeito: `contracts.clp` e `witnesses.clp` (núcleo, `sawe/effect_verification/rules/`), `attribution.clp` e `realization.clp` (software, `sawe_dev/effect_verification/rules/`) e `documents.clp` (exemplo documental, `examples/documents/rules/`). O ciclo de vida de software (achados, gates, variantes, transições) é Python em `sawe_dev`, não CLIPS. Regras de um módulo são código de um pacote, nomeadas no fonte, nunca por configuração ou dado lido: nenhum texto é interpretado como regra. Uma regra que não chega a concluir (fato errado, erro, limite) não conclui nada.
- A elegibilidade lógica (fatos → transição) é separada da autoridade, que não é do SAWE: uma recomendação não é autorização, e a política pode restringir mas não promover um fato desconhecido.
- Efeitos são verificados por evidência de domínio; nenhum fato de domínio é inferido por LLM e um recibo nunca é tomado por efeito.

<a id="transicoes-declaradas"></a>
## Transições declaradas (SEP-0004, lotes E2 e E3a)

`sawe.machine` responde a uma pergunta: neste estado, com estes fatos, este evento é admissível? Uma máquina é um documento JSONC estrito, com estados, fatos de valores finitos, eventos e transições. A guarda de uma transição é uma conjunção: cada fato citado tem um dos valores listados. O interpretador não tem dependência nova, não executa nada do documento, não autoriza, não grava e não guarda o estado, que continua a ser do journal.

| Resposta | Quando | O que traz |
| --- | --- | --- |
| `admitted` | uma transição do evento, a partir do estado, tem a guarda satisfeita | a transição, o destino e os efeitos que ela declara |
| `refused` | não há transição, ou todas estão excluídas por um fato conhecido | os fatos que não servem (`unmet`) |
| `unknown` | alguma transição ainda depende de um fato que ninguém sabe, ou o estado é desconhecido | os fatos que faltam (`missing`) |

- **Desconhecido:** um fato ausente ou `None` não satisfaz nem viola uma guarda. `false` é um valor, e não é `0`.
- **Determinismo:** duas transições do mesmo evento e da mesma origem têm de se excluir por algum fato. O documento que não garante isso é recusado inteiro na leitura. Não há precedência, e a ordem do arquivo não muda a resposta.
- **Erro não é resposta:** documento inválido ou acima dos limites, e estado, evento, fato ou valor não declarado, são `MachineError`.
- **Arquivos:** cada máquina está na pasta `machines/` ao lado do módulo do dono, que a nomeia por um caminho fixo. Nenhum perfil aponta para uma. O formato é interno e está fora da [superfície pública](public-surface.md).

**Quem decide com ela.** O que um [consumidor](#consumidores) pode registrar.

| Domínio | Máquina | Quem lê os fatos e pergunta | O que ela decide |
| --- | --- | --- | --- |
| Software | `src/sawe_orca/machines/follow.jsonc` (`dev.follow@3`) | `OrcaRuntime.record_facts` | Por nome, `track`, `reconcile` e `associate`, só pelo estado |
| Exemplo documental | `examples/documents/machines/track.jsonc` (`documents.track@1`) | `DocumentsHost.record_facts` | O que `workflow.track@1` pode registrar: só com o registro da última execução concluído e a fonte igual à da operação (D-E3A-5) |

As transições do journal não vêm de uma máquina.

O JSON Schema em `tests/fixtures/machines/machine.schema.json` descreve a mesma forma, para o editor e para a CI, e um teste confere que ele e o leitor concordam.

<a id="consumidores"></a>
## Consumidores e capacidades por nome (SEP-0006, 1.4.0; SEP-0004, E3a; SEP-0005, C3a)

**Experimental, e a única forma de pedir.** A `sawe` aceita um nome com versão e um JSON. Quem pede diz para qual **consumidor** do perfil:

```bash
sawe --profile demo --consumer panel workflow.context@1 '{"target":"EXAMPLE/REPO#1"}'
sawe --profile demo --consumer coordinator --mode execute workflow.track@1 '{"operation":"op_1"}'
sawe reflect.list@1 '{}'
```

**O consumidor é um escopo.** O nome limita o que se pede. Não autentica, não é um papel metodológico e não dá autoridade: qualquer processo com acesso à máquina pode escrevê-lo. O perfil diz o que cada um pode pedir:

```json
"operations": {
  "consumers": {
    "coordinator": {"capabilities": ["workflow.context@1", "workflow.status@1", "workflow.operation@1", "workflow.next@1",
                                     "workflow.register@1", "workflow.associate@1", "workflow.track@1", "workflow.reconcile@1"]},
    "panel": {"capabilities": ["workflow.context@1", "workflow.status@1", "workflow.operation@1", "host.doctor@1"]}
  }
}
```

- **A lista** tem nomes com versão, sem repetição. Vazia, com um nome desconhecido, sem versão ou sensível, ou com outra chave ao lado, ela invalida **todos** os consumidores do perfil (`CONSUMERS_INVALID`), e `host.diagnose@1` diz por quê.
- **`operations.roles`** continua só com os papéis das finalidades de despacho. `actions` num papel, que valeu até a 1.3.0, é um erro que diz para onde a lista foi (`ROLE_ACTIONS`).
- **Sem `--consumer`,** só respondem as neutras: `reflect.*`, `compose.*`, `host.whoami@1`, `host.diagnose@1` e `planning.verify@1`. Não há padrão, variável de ambiente nem adivinhação. `host.whoami@1` diz por quê.
- **Quando a configuração é recusada,** um pedido por nome responde só um código. `host.diagnose@1` diz qual definição de domínio ou qual perfil está errado, e o que mudar. Não precisa de perfil, que pode ser o que está errado; não chama programa algum e não escreve. Desde a 1.5.0, diz também a versão do pacote e se o journal existe, e um journal que não se consegue ler é uma verificação com `ok: false`, sem impedir as outras ([campos](public-surface.md#nomes)). Ela mostra o que está configurado a quem usa a máquina, que já pode ler esses arquivos.
- **O que não está na lista** responde como o que não existe: `UNKNOWN_CAPABILITY`, com a mesma frase.

São 17 nomes, um para cada consulta e cada registro local ([o que recebem e respondem](public-surface.md); [fichas](../specs/sep-0005/contratos-c3a-1.md) dos 16 da 1.4.0), com `host.whoami@1` e `host.diagnose@1` a mais. O código está em `sawe.capabilities`, sobre o [CTK](https://github.com/A11yDevs/ctk) 0.3.0. As listas e as classes estão em `sawe.consumers`.

| Classe | Capacidades | Journal |
| --- | --- | --- |
| Consulta | `workflow.context@1`, `status`, `operation`, `plan`, `plan.check` e `reconcile.preview`; `domain.*`, `profile.*`, `host.doctor@1`, `planning.verify@1` | Uma cópia. Se o arquivo existe e não pode ser lido, é erro, e não um journal vazio |
| Registro local, sem operação | `workflow.next@1`, `workflow.register@1` | Aberto só para gravar |
| Registro local, com operação | `workflow.track@1`, `associate`, `reconcile` | Aberto só no fim, e gravado só sobre a revisão julgada |
| Sensível | `workflow.dispatch@1`, `close`, `recover` | Não existem mais, e um perfil não as pode listar |

**A ordem de um pedido:** gramática; consumidor e lista (`UNKNOWN_CAPABILITY`); tipo do valor (`INVALID_INPUT`); intenção (`EXECUTE_REQUIRED`); escopo do perfil (`UNKNOWN_OPERATION`, `NOT_FOUND`, `REQUEST_FAILED`); máquina (`NOT_ADMITTED`, `STATE_UNKNOWN`); política (as razões dela, ou `POLICY_UNAVAILABLE`); e revisão. Cada um tem de dizer sim. Quem julga é `sawe.mediation`: o que o CTK mostra ou deixa passar não autoriza nada.

- **Revisão:** se algo foi gravado depois do julgamento, tudo é observado e julgado de novo, uma vez. Na segunda, a resposta é `CHANGED_MEANWHILE`. Quando é preciso gravar algo antes, como o recibo ou a PR que a operação criou, só isso é gravado, e o pedido é julgado de novo. Se então for recusado, `prepared: true` diz que algo ficou gravado, e `details.operation` qual operação observar.
- **`register`:** não há revisão a comparar. A execução, a finalidade, os achados e o que já está registrado são conferidos antes de gravar. A unidade de trabalho, se ainda não está guardada, é a preparação; depois tudo é conferido e julgado de novo, e a execução é adotada em uma transação. O mesmo pedido outra vez responde `created: false`, sem evento. Outra finalidade, outro alvo ou outros achados para a mesma execução são `RECORDED_OTHERWISE`, e nada muda. Um pedido recusado antes da preparação não cria nem a pasta de estado. Cada gravação confere, na própria transação, o que foi lido antes: a preparação não toca na unidade se a execução já foi registrada, e a adoção só vale se a unidade ainda é do perfil de quem pede. Se algo mudou, nada é gravado e tudo é lido de novo. No exemplo documental, o recibo é validado como recibo, com o ID da execução, qualquer que seja o nome dela.
- **Atribuição:** cada transação de um pedido por nome grava também, para cada operação que tocou, um evento `requested`, com o consumidor declarado, a capacidade e os tipos dos eventos que ela causou. `workflow.operation@1` mostra em `events[].by`; `null` é o que veio de dentro do SAWE ou de um comando de antes da 1.4.0. `workflow.next@1` guarda só a unidade de trabalho, que não tem histórico, e por isso não tem atribuição. O consumidor é o declarado (`assurance: "declared"`): não prova quem pediu.
- **Política:** `policies/consumer.rego`, no domínio, com a decisão em `data.sawe.consumer.decision`. Recebe `consumer`, `kind`, `operation` e, de uma operação, o que a máquina disse. Não é a que decide os efeitos. Pode negar, e não abre o que o perfil não listou. Sem o arquivo, tudo que chega a ela é recusado. Cada domínio tem a sua, no mesmo pacote Rego, e por isso `opa check` e `opa test` rodam um domínio por vez.
- **Runtime:** diz a máquina em `record_machine`, os fatos em `record_facts`, o alvo do perfil em `own_target`, as entradas do domínio em `inputs` e, desde a P1 da 1.6.0, os presets que oferece em `presets` (opcional; sem ele, nenhum). Só com um `register` que aceita `mediated` a execução de outro é registrada por nome. Sem isso continua válido, e as capacidades que precisam disso não existem nele.
- **Perfil:** alvo, operação, despacho, perfil e domínio são conferidos antes da política. O que é de outro perfil responde como o que não existe. De outro perfil só se diz quantas operações pendentes há e, de uma que disputa o mesmo alvo, o ID, o estado e a capacidade. `context`, `plan` e `plan.check` continuam a considerar toda operação.
- **Registro:** pede `--mode execute`, e não entra em uma composição. Se falha, o journal é lido de novo: só há `error` se nada mudou; senão é `uncertain`, com o que se sabe. Nada é repetido.
- **Saída de erro:** uma frase fixa por código. O texto de uma exceção não sai. Um `why` só sai se é um código que o domínio declara (`reasons`, no runtime); se não é, `why_withheld: true` diz que há uma razão que não é mostrada. Nada na `sawe` a mostra.

**O que é mediado, e o que não é:**

| Caminho | Situação |
| --- | --- |
| Pedido por nome | Mediado |
| `orca` ou `gh` direto, na sessão que coordena | **Fora.** Só as regras do host, que são do operador |
| Um nome de consumidor escrito por outro processo | Mediado como o do nome. Não se sabe quem o escreveu |
| Um script, outro processo ou outro shell | **Fora** |
| Perfil, política ou pacote alterados por quem tem acesso à máquina | **Fora** |
| Mudança da política, ou do que foi observado fora do journal, entre o julgamento e a gravação local | Intervalo declarado |

**Isto é mediação, e não isolamento.** Vale contra um engano. Um agente que rode um comando comum, o Python direto ou outro programa passa ao largo ([especificação, §3](../specs/sep-0005/especificacao-c3a-1.md#3-mediação-não-é-isolamento)). O isolamento é condição da C3b, e não mais do RC-14 ([SEP-0005, §13.5](sep/sep-0005-reflective-composable-capabilities.pt-br.md#135-o-corte-da-140)). Com a E1-d, os caminhos legados saíram, e a `sawe` só atende por nome: o RC-14 se confere na candidata (E3).

**O que a 1.4.0 retirou:** o comando `sawe-role`; o reconhecimento de quem pede pela sessão do OpenCode; `worker permissions … --role`; as regras geradas para um agente que coordena, com `integration/opencode/coordinator-sawe.json` e a receita delas. A E1-c retirou [o resto do que executava](#o-que-saiu-na-1-4-0).

O modelo `tests/formal/Mediation.tla` descreve um pedido enquanto outros gravam, a política muda e o mundo muda. O TLC o verifica no job `formal`: oito propriedades, cada uma quebrada quando se retira uma guarda, e os dois intervalos acima, que ele mostra abertos. O modelo é escrito à mão a partir da especificação. Quem confere o código são os testes, também com dois atores em todas as ordens.

<a id="qualificacao"></a>
## Qualificação de tabelas, sequências e concorrência (SEP-0003, experimental)

`sawe.qualification` confere decisões nos testes. `Table` diz a linha de cada combinação de dimensões finitas e acusa lacuna, sobreposição, linha que nada alcança e valor não declarado. `compare` põe o esperado ao lado de tudo o que foi observado e exige uma resposta por caso. O resultado é `approved`, `violated` ou `inconclusive`, e só o primeiro aprova. As quatro tabelas de decisão versionadas que ficaram (S, O, H e M) passam por `Table`. `compare` as confronta com quem decide de verdade: S, O e H, com as regras CLIPS; M, com a função que a implementa. O subpacote é **experimental**: está na wheel, fica fora da [superfície pública](public-surface.md), e nada em execução o importa nem é autorizado por ele.

`interleave` executa atores reais em todas as ordens dos seus passos, sem espera por relógio, até a primeira ordem que viola. Um limite atingido, a falta de atores e um erro do harness são `inconclusive`. Nos testes, cinco grupos de cenas concorrentes rodam em todas as ordens das suas transações e leituras. São dois atores do modelo, um concorrente pelo recurso e até três gerações: nada é dito de mais atores, de queda no meio de uma transação nem de defeito do SQLite.

O recorte do julgamento de um parecer (F03), com 1.944 casos, está em `tests/test_boundaries_tables.py`. A conferência de cada ponto de um despacho e de uma publicação saiu com eles, na 1.4.0.

O exemplo documental é julgado por cinco tabelas próprias (`tests/test_documents_table.py`): quem fez o artefato, o que foi feito, de que revisão é, se as duas revisões, a da fonte e a da estrutura, ainda são as de agora, e o que se achou ao procurar. As três primeiras são combinadas em 4.320 casos, contra o `look` real e as regras CLIPS dele, com a fonte de agora igual à do artefato. À parte, em 81 casos, cada revisão pedida é combinada com cada mudança de agora, na fonte e na estrutura. Ele entrou sem mudar o mecanismo.

**O que não está coberto:** o Orca e o GitHub de verdade; uma falha do journal no meio de uma transação; a leitura da pasta do exemplo documental, que é dos testes de `tests/test_documents.py`; e, nele, quem fez o artefato e o que foi feito cruzados com uma fonte que mudou. Dois domínios não provam que qualquer domínio cabe no mecanismo.

Como acrescentar um caso ou uma cena, mudar o modelo e repetir um contraexemplo está em [Usar a qualificação](qualificacao.md). Os requisitos e a evidência de cada um estão na [SEP-0003](sep/sep-0003-qualificacao-simbolica.md) e na [especificação](../specs/sep-0003/especificacao.md).

O modelo da operação do núcleo (geração, tentativa, revisão, recurso, chamada e recibo) está escrito só em TLA+ (`tests/formal/Kernel.tla`), e o TLC o verifica no job `formal` da CI: os invariantes IQ-01 a IQ-05, IQ-07 e IQ-08, os repousos declarados, uma propriedade de progresso sob justiça fraca e o que tem de ser possível. Uma propriedade só é aceita se, na mesma execução, uma mutação a viola. O grafo que o TLC imprime é inteiro: as transições impressas são as que ele diz ter gerado, e os números de estados e de transições são fixos no teste. Quem os muda explica por quê, porque não há outro texto do modelo com que comparar. Cada passo distinto dele, gravado em `tests/fixtures/qualification/kernel_steps.json`, é feito no `Journal` real pela suíte base, sem Java, e o contraexemplo de cada guarda que existe no journal é repetido nele, com a guarda e sem ela. O que não é resposta conhecida do TLC é `inconclusive`. Cada pergunta deixa um manifesto, publicado como artefato do job. Instalar e usar o SAWE, e rodar a suíte base, não exige Java nem TLC. Sem `SAWE_REQUIRE_TLC=1`, as perguntas ao TLC são puladas, o que não é aprovação.

As tabelas S e H são escritas em JSONC, num piloto só do suporte de testes: [`source.jsonc`](../../tests/fixtures/reconciliation/source.jsonc) e [`host.jsonc`](../../tests/fixtures/reconciliation/host.jsonc). `tests/declared_tables.py` as lê com limites, confere cada uma por dois JSON Schemas, sem rede, e as entrega como a `Table` de sempre. O que não vale é recusado, com o documento, o lugar e o motivo. O esquema só diz que a forma vale: que nada falta é de `Table.check`, e que a decisão está certa, da identidade fixada no teste e da paridade com o CLIPS. O formato não é público, `jsonschema` só vem no extra `dev`, e nada em execução lê essas tabelas: o único JSONC lido em execução é o das [máquinas](#transicoes-declaradas).

Para mudar uma linha, edite o `.jsonc` e rode:

```sh
python -m pip install '.[dev]'
python -m pytest -q tests/test_declared_tables.py tests/test_reconciliation_tables.py tests/test_reconciliation_parity.py
```

Se a decisão mudou, a identidade fixada e a paridade falham, e isso é o esperado: ela só muda por uma decisão, junto com a regra. Para ver uma lacuna, apague a linha S07 de `source.jsonc` (e a vírgula que sobra na S06) e rode o que segue. A resposta é `violated`, com os quatro casos que ficaram sem linha.

```sh
PYTHONPATH=src:tests python - <<'EOF'
from reconciliation_tables import S
found = S.check()
print(found.status, *(dict(v["case"]) for v in found.violations), sep="\n")
EOF
```

O esquema é ligado ao editor na configuração dele, e não por uma chave no documento, que seria recusada. No VS Code, em `.vscode/settings.json`:

```json
{"json.schemas": [
  {"fileMatch": ["tests/fixtures/reconciliation/*.jsonc"], "url": "./tests/fixtures/qualification/table.schema.json"},
  {"fileMatch": ["tests/fixtures/reconciliation/*.jsonc"], "url": "./tests/fixtures/reconciliation/tables.schema.json"},
  {"fileMatch": ["**/machines/*.jsonc"], "url": "./tests/fixtures/machines/machine.schema.json"}
]}
```

<a id="verificacao"></a>
## Como verificar

Os comandos de `AGENTS.md` são o critério de entrega: `python -m pytest -q`, `opa check --strict` e `opa test` sobre cada uma das duas pastas de políticas.

| Assunto | Onde |
| --- | --- |
| Fronteiras, dependências, empacotamento | `tests/test_packaging.py`, `tests/test_composition.py` |
| Qualificação de tabelas (SEP-0003, Q1-01 a Q1-14) | `tests/test_qualification.py`, `tests/test_decision_tables.py`, `tests/test_reconciliation_parity.py` |
| Tabelas S e H em JSONC (SEP-0003, Q2D-01 a Q2D-12) | `tests/declared_tables.py`, `tests/test_declared_tables.py`, `tests/fixtures/qualification/table.schema.json`, `tests/fixtures/reconciliation/` |
| Qualificação de sequências e concorrência (SEP-0003, Q2-01 a Q2-15) | `tests/test_interleaving.py`, `tests/kernel_model.py`, `tests/test_kernel_steps.py`, `tests/test_kernel_orders.py` |
| Modelo do núcleo verificado pelo TLC (SEP-0003, Q2B-01 a Q2B-17, Q2C-01 a Q2C-09) | `tests/formal/`, `tests/test_tlc.py`, `tests/test_kernel_formal.py`, `tests/test_kernel_steps.py`, `tests/fixtures/qualification/`; job `formal` do workflow `CI` |
| Fronteiras com o Orca e com o GitHub, e recorte do F03 (SEP-0003, Q3A-01 a Q3A-12) | `tests/test_boundaries_tables.py` |
| Tabelas do exemplo documental (SEP-0003, Q3B-01 a Q3B-03) | `tests/test_documents_table.py` |
| Transições declaradas (SEP-0004, E2-01 a E2-12) | `tests/test_machine.py`, `tests/fixtures/machines/machine.schema.json`, `tests/test_packaging.py`, `tests/wheel_surface.py` |
| Consumidores, mediação e capacidades por nome (SEP-0006, CG-01 a CG-13; SEP-0004, E3A; SEP-0005, C3A) | `tests/test_consumers.py`, `tests/test_consumers_software.py`, `tests/test_register.py`, `tests/test_requested.py`, `tests/consumer_client.py`, `tests/test_mediation.py`, `tests/test_capabilities.py`, `tests/test_capabilities_software.py`, `tests/test_by_name.py`, `tests/test_ctk.py`, `tests/wheel_surface.py`, `consumer_test.rego` de cada domínio; `tests/test_mediation_formal.py` e `tests/formal/Mediation.tla`, no job `formal` do workflow `CI` |
| Superação por evidência (SEP-0006, D-SEP6-10; SE-01 a SE-11, AJ-04 a AJ-10) | `tests/test_supersession.py`, no kernel; `tests/test_superseded.py`, nos dois domínios |
| O corte da 1.4.0 (SEP-0006, CE-01 a CE-13) | `tests/test_cut.py`; CE-04 e CE-13 também em `tests/test_native_operations.py` e `tests/test_compatibility.py`; CE-05 em `tests/test_superseded.py`; CE-12 em `tests/test_public_surface.py` e `tests/wheel_surface.py` |
| Protocolo de tentativas do núcleo, sem quem o chame no pacote (D-CE-11) | `tests/test_attempts.py`, `tests/test_kernel_orders.py`, `tests/test_kernel_steps.py` |
| Operações que o SAWE despachou até a 1.3.0 | `tests/test_native_operations.py`, sobre `tests/before_140.py` |
| Contexto (F10 C01–C28) | `tests/test_context.py` |
| Contratos e avaliação | `tests/test_contracts.py`, `tests/test_effect_verification.py` (pacotes, reexportações, terceiro domínio) |
| Aquisição, admissibilidade e matriz | `tests/test_acquisition.py`, `tests/test_acquisition_matrix.py` |
| Segundo domínio | `tests/test_documents.py` |
| Superfície pública da 1.0.0 (V1-01, SP-01..SP-15 e wheel) | `tests/test_public_surface.py`, `tests/fixtures/public_surface/surface-1.json`, `tests/wheel_surface.py` |
| Autorizar de novo um parecer pronto (SEP-0004, E4-01 a E4-16) | `tests/test_grants_publish.py`; E4-15 era das regras de um agente que coordena, retiradas na 1.4.0; E4-16 em `tests/test_compatibility.py` (CP-20) |
| Operações, exclusividade, inventário | `tests/test_managed.py`, `tests/test_exclusivity.py`, `tests/test_inventory.py` |
| Ciclo de vida, variantes, achados | `tests/test_lifecycle.py`, `tests/test_variants.py`, `tests/test_findings.py`, `tests/test_observation.py` |

Toda PR que altera comportamento, interface, garantia ou limite documentado atualiza a seção correspondente desta página e, quando necessário, o README. As regras de manutenção estão em [README.md](README.md#manutencao).
