# SAWE — F03: Expected Effect Contracts

> **Encaminhamento.** Este documento foi consolidado. O conteúdo vigente está em [current.md — Contratos de efeito (F03)](current.md#contratos-de-efeito-f03); o trabalho pendente, em [roadmap.md](roadmap.md#f03) e na iniciativa [#21](https://github.com/A11yDevs/sawe/issues/21). O texto íntegro, com decisões, requisitos, critérios e a série de implementação, está no commit `e0cd222`: [f03-expected-effect-contracts.md](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f03-expected-effect-contracts.md).

**Identificação.** F03, versão alvo 0.4.0, sobre a baseline `v0.3.0` (`372f5da`). **Parcial**: o núcleo de avaliação e o caso documental estão em `main` ([#18](https://github.com/A11yDevs/sawe/pull/18)), assim como a aquisição canônica de software ([#19](https://github.com/A11yDevs/sawe/pull/19)). Publicação e ativação de 0.4.0 não foram decididas.

**Preservado no texto histórico.**

| Item | Onde |
| --- | --- |
| Decisões ratificadas D01–D07 | [§1.1](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f03-expected-effect-contracts.md#L15-L25) |
| Evidências, caso de referência e limitações L01–L08 | [§2](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f03-expected-effect-contracts.md#L27-L57) |
| Requisitos R01–R30 (R19 e o papel de HEAD/base; **R21 é proposta**) | [§§5–9](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f03-expected-effect-contracts.md#L73-L204) |
| Preparação simbólica | [§11](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f03-expected-effect-contracts.md#L210-L212) |
| Lotes A–E e critérios C01–C26 com cenários de qualificação | [§§12–13](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f03-expected-effect-contracts.md#L214-L274) |
| Série de implementação, etapas e **M17** | [§15](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f03-expected-effect-contracts.md#L286-L301) |

**Pendências e trabalho ativo.**

| Item | Onde |
| --- | --- |
| Recibo estruturado do review técnico; R21 | [#22](https://github.com/A11yDevs/sawe/issues/22), implementação na PR [#20](https://github.com/A11yDevs/sawe/pull/20) (rascunho aberto) |
| M17 e reconciliação comum | [#23](https://github.com/A11yDevs/sawe/issues/23) |
| Qualificação C01–C26 antes da ativação | [#24](https://github.com/A11yDevs/sawe/issues/24) |
| Implementação anterior, usada como referência de desenho | PR [#17](https://github.com/A11yDevs/sawe/pull/17) (aberta) |

A PR [#20](https://github.com/A11yDevs/sawe/pull/20) altera este caminho antes da consolidação. Se for integrada depois dela, o delta de conteúdo deve ser transportado para [current.md](current.md#contratos-de-efeito-f03) e este arquivo permanece um encaminhamento.
