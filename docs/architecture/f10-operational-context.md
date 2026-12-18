# SAWE — F10: Operational Context Reconstruction

> **Encaminhamento.** Este documento foi consolidado. O conteúdo vigente está em [current.md — Observação e contexto (F10)](current.md#observacao-e-contexto-f10). O texto íntegro está no commit `e0cd222`: [f10-operational-context.md](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f10-operational-context.md).

**Identificação.** F10, Revisão 3, ratificada pelo mantenedor em 2026-12-15. Entregue na PR [#16](https://github.com/A11yDevs/sawe/pull/16) (`372f5da`), tag [`v0.3.0`](https://github.com/A11yDevs/sawe/tree/v0.3.0). O comando `sawe context` está na tag e em `main`.

**Preservado no texto histórico.**

| Item | Onde |
| --- | --- |
| Investigação e medidas (§2) | [Texto íntegro](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f10-operational-context.md#L18-L107) |
| Contrato: K01–K10, R01–R07, S01–S07 e a leitura do journal em WAL (§5) | [§5](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f10-operational-context.md#L160-L321) |
| Critérios de aceite C01–C28 | [§8](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f10-operational-context.md#L380-L415) |
| Decisões ratificadas (§10) | [§10](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f10-operational-context.md#L428-L443) |
| Lotes (§9) e piloto datado (§11) | [§9](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f10-operational-context.md#L417-L426), [§11](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f10-operational-context.md#L445-L449) |

O piloto da §11 é registro histórico de 2026-12-15 (a operação `op_ccd882549cbc43088e37112a034778ae` constava como `submitted` naquela data). Não descreve o estado atual.

**Pendências.** A semântica de `unmet` e `unproven` e a equivalência entre tipos de relatório foram remetidas ao F03 ([iniciativa #21](https://github.com/A11yDevs/sawe/issues/21)). Os débitos da §7 (atribuição de entregas do Claude Code, política de término, identidade de hosts, segurança das permissões) permanecem no texto histórico e, quando houver solução em escopo, em [roadmap.md](roadmap.md#execucao). "Somente leitura" do `context` é qualificado pelos arquivos auxiliares do SQLite (§5.8): ver [current.md](current.md#observacao-e-contexto-f10).
