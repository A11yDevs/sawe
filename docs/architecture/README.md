# SAWE — Arquitetura

| Página | Conteúdo |
| --- | --- |
| [current.md](current.md) | O que está implementado na base integrada: fronteiras, modelo, journal, operações e guardas, `next`, observação gerenciada, contexto (F10), contratos de efeito (F03), política e como verificar |
| [roadmap.md](roadmap.md) | Direções, próximo marco de cada tema e links para o trabalho acionável |
| [f06-planning-shadow.md](f06-planning-shadow.md) | Desenho do planejamento simbólico (PDDL) em modo shadow da [#73](https://github.com/A11yDevs/sawe/issues/73): D1–D6 ratificadas, modelo, resultados, interação com agentes e critérios de aceite; a Fase 2, a S-1a e a S-1b1 estão em `main`, fora da `v0.8.0`, e a S-2a em `main` ([#79](https://github.com/A11yDevs/sawe/pull/79)) |
| [Issues](https://github.com/A11yDevs/sawe/issues) | Escopo, dependências, decisões pendentes e critérios de aceite do trabalho em andamento. A [#21](https://github.com/A11yDevs/sawe/issues/21), a [#42](https://github.com/A11yDevs/sawe/issues/42), a [#47](https://github.com/A11yDevs/sawe/issues/47), a [#49](https://github.com/A11yDevs/sawe/issues/49) (Trilha D: despacho supervisionado com contrato de efeito esperado e host dedicado), a [#53](https://github.com/A11yDevs/sawe/issues/53) (piloto operacional R21 de `technical_review`, `architectural_review` e `reassessment` em `A11yDevs/acessilia-toolbox#332`), a [#60](https://github.com/A11yDevs/sawe/issues/60) (Q03-A, [#61](https://github.com/A11yDevs/sawe/pull/61), `38b023b`, publicada na tag `v0.7.1` (`b02164c` sobre `93a4bf5`, [#62](https://github.com/A11yDevs/sawe/pull/62))), a [#64](https://github.com/A11yDevs/sawe/issues/64) (P072-R1..R4, [#65](https://github.com/A11yDevs/sawe/pull/65), `7da5186`, publicada na tag `v0.7.2` (`b407051` sobre `e990163`, [#66](https://github.com/A11yDevs/sawe/pull/66))), a [#55](https://github.com/A11yDevs/sawe/issues/55) (Trilha D+: `dispatch_architect` em `dispatch_pilot`, [#57](https://github.com/A11yDevs/sawe/pull/57), `87d7f3b`, desde a `v0.7.0`; piloto operacional controlado ponta a ponta em `A11yDevs/acessilia-toolbox#252` / PR `#333` concluído, registro em [#55#issuecomment-7875863466](https://github.com/A11yDevs/sawe/issues/55#issuecomment-7875863466)) e a [#68](https://github.com/A11yDevs/sawe/issues/68) (`v0.8.0` Frente A: V08-R1..V08-R4, autorização escopada por snapshot de PR e achados 3b, 4 e 5; Fase 1 documental, Fase 2 integrada em `main` pela [#70](https://github.com/A11yDevs/sawe/pull/70), `af4b478`; publicada na tag `v0.8.0` (`da236f7` sobre `0718818`, [#71](https://github.com/A11yDevs/sawe/pull/71)); encerramento em [#68#issuecomment-7877598298](https://github.com/A11yDevs/sawe/issues/68#issuecomment-7877598298)) foram fechadas como concluídas; a iniciativa aberta é a [#73](https://github.com/A11yDevs/sawe/issues/73) (`v0.9.0` Trilha C / F06: planejamento simbólico PDDL em modo shadow — D1–D6 ratificadas para o desenho da Fase 1, em [f06-planning-shadow.md](f06-planning-shadow.md); Fase 2, S-1a e S-1b1 em `main` ([#76](https://github.com/A11yDevs/sawe/pull/76), [#77](https://github.com/A11yDevs/sawe/pull/77), [#78](https://github.com/A11yDevs/sawe/pull/78)), fora da `v0.8.0`; S-2a em `main` ([#79](https://github.com/A11yDevs/sawe/pull/79))) |

Quem chega pelo [README](../../README.md) do repositório encontra a instalação e o uso da CLI; esta pasta explica como o SAWE funciona e para onde vai.

<a id="manutencao"></a>
## Regra de manutenção

- Toda PR de implementação que altera comportamento, interface, garantia ou limite documentado inclui o delta em [current.md](current.md) e, quando necessário, no README. A issue aponta para a PR e para a seção atualizada.
- O roadmap muda quando o marco muda de estado. Decisão pendente continua identificada como **proposta** até ser ratificada.
- `current.md` descreve o que está em `main` e o que os testes sustentam, com tag, checkout, modo e domínio onde isso muda a leitura. Uma PR aberta, um resultado de CI ou uma decisão, isoladamente, não é estado vigente.
- Planos, matrizes de aceite, medições e procedimentos por versão ficam no Git: usar links por SHA ou tag, preservando IDs e proveniência. Não copiar para cá.
- Trabalho acionável vai para issue ou sub-issue, não para estes arquivos.

<a id="historico"></a>
## Histórico

Os quatro documentos que existiam aqui foram consolidados nas páginas acima. Os caminhos antigos continuam, como encaminhamentos curtos, e o texto íntegro permanece versionado no commit `e0cd222`.

| Caminho legado | Vigente | Texto íntegro (`e0cd222`) | Origem |
| --- | --- | --- | --- |
| [f17-domain-independence.md](f17-domain-independence.md) | [Fronteiras e composição](current.md#fronteiras-e-composicao) | [F17](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f17-domain-independence.md) | [#14](https://github.com/A11yDevs/sawe/pull/14), tag [v0.2.0](https://github.com/A11yDevs/sawe/tree/v0.2.0) |
| [v0.2.1-operational-qualification.md](v0.2.1-operational-qualification.md) | [Operação e guardas](current.md#operacao-e-guardas) | [Qualificação 0.2.1](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/v0.2.1-operational-qualification.md) | [#15](https://github.com/A11yDevs/sawe/pull/15), tag [v0.2.1](https://github.com/A11yDevs/sawe/tree/v0.2.1) |
| [f10-operational-context.md](f10-operational-context.md) | [Observação e contexto](current.md#observacao-e-contexto-f10) | [F10](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f10-operational-context.md) | [#16](https://github.com/A11yDevs/sawe/pull/16), tag [v0.3.0](https://github.com/A11yDevs/sawe/tree/v0.3.0) |
| [f03-expected-effect-contracts.md](f03-expected-effect-contracts.md) | [Contratos de efeito](current.md#contratos-de-efeito-f03) e [roadmap](roadmap.md#f03) | [F03](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f03-expected-effect-contracts.md) | [#18](https://github.com/A11yDevs/sawe/pull/18), [#19](https://github.com/A11yDevs/sawe/pull/19), [#20](https://github.com/A11yDevs/sawe/pull/20) (aberta); [#17](https://github.com/A11yDevs/sawe/pull/17) (aberta, referência de desenho) |

Merges relevantes: [#13](https://github.com/A11yDevs/sawe/pull/13) `696c125`, [#14](https://github.com/A11yDevs/sawe/pull/14) `89c8f6d`, [#15](https://github.com/A11yDevs/sawe/pull/15) `ef20671`, [#16](https://github.com/A11yDevs/sawe/pull/16) `372f5da`, [#18](https://github.com/A11yDevs/sawe/pull/18) `5c67a07`, [#19](https://github.com/A11yDevs/sawe/pull/19) `e0cd222`. O README anterior à consolidação, com os procedimentos "Moving to 0.2.0/0.2.1" e o bootstrap de repositório, também está em [`e0cd222`](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/README.md).

O perfil de referência do Acessília ([`integration/profiles/acessilia-observe.json`](../../integration/profiles/acessilia-observe.json)) classifica `docs/architecture/*` para a revisão arquitetural; manter esses caminhos é intencional.

<a id="seps"></a>
## Propostas de evolução (SEPs)

Requisitos e decisões que valem para mais de uma fatia ficam em [SEPs](sep/README.md): a [SEP-0001](sep/sep-0001-escopo-1.0.0.md) define o escopo e os critérios de conclusão da 1.0.0, e a [SEP-0002](sep/sep-0002-extensibilidade.md), as fronteiras de extensão e o horizonte posterior. Uma SEP aceita não descreve o estado implementado, que continua em [current.md](current.md).
