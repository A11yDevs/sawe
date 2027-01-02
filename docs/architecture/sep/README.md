# SAWE Enhancement Proposals (SEPs)

Uma SEP registra requisitos e decisões de arquitetura ou de escopo que valem para mais de uma fatia de trabalho. Ela não acompanha progresso: as entregas ficam em issues (uma issue épica, quando houver), e o estado implementado fica no [current.md](../current.md).

| SEP | Título | Estado |
| --- | --- | --- |
| [SEP-0001](sep-0001-escopo-1.0.0.md) | Escopo e critérios de conclusão da SAWE 1.0.0 | Concluída; a V1-05b, posterior, não foi realizada ([#103](https://github.com/A11yDevs/sawe/issues/103), encerrada em 01/01/2027) |
| [SEP-0002](sep-0002-extensibilidade.md) | Extensibilidade, pacotes, presets e perfis | Aceita como direção; etapas posteriores à 1.0.0. Emenda de 02/01/2027 proposta (§10) |
| [SEP-0003](sep-0003-qualificacao-simbolica.md) | Infraestrutura genérica de modelagem e qualificação simbólica | Concluída |
| [SEP-0004](sep-0004-transicoes-declarativas.md) | Transições declarativas e coordenação contextual | Aceita |
| [SEP-0005](sep-0005-reflective-composable-capabilities.md) ([pt-BR](sep-0005-reflective-composable-capabilities.pt-br.md)) | Arquitetura reflexiva, tipada e componível de capacidades | Aceita como direção, em parte, inclusive o Capability Toolkit (CTK); alvo da 1.3.0; C0, C1 e C2 concluídas; primeira parte da C3a e C3g concluídas; o resto da C3a e a C3b esperam o isolamento dos agentes ([#170](https://github.com/A11yDevs/sawe/issues/170)) |
| [SEP-0006](sep-0006-delimitacao-de-responsabilidade.md) | Delimitação de responsabilidade e contrato genérico | Aceita em 30/12/2026; 1.4.0 publicada em 31/12/2026; emenda a SEP-0005 (§13.5 dela) |
| [SEP-0007](sep-0007-integracao-simbolica-deliberacao-experiencia.md) | Integração simbólica, deliberação agêntica e experiência do usuário | Aceita em 31/12/2026; alvo da 1.5.0; promove a C5 da SEP-0005 |
| [SEP-0008](sep-0008-extensibilidade-declarativa.md) | Extensibilidade declarativa de workflows e experiência do usuário | Proposta; alvo da 1.6.0; concretiza a E1 e a E2 da SEP-0002 |

## Regras

- **Numeração.** `SEP-NNNN`, sequencial e nunca reutilizada. O arquivo é `sep-NNNN-<tema>.md`, nesta pasta.
- **Idioma.** Uma SEP cujo texto canônico é em inglês tem a tradução ao lado, em `sep-NNNN-<tema>.pt-br.md`, com o mesmo número, o mesmo estado e as mesmas decisões.
- **Estados.**
  - *Rascunho:* fora do repositório.
  - *Proposta:* em PR, decisões ainda pendentes.
  - *Aceita:* decisões tomadas pelo mantenedor e registradas no texto.
  - *Concluída:* o que ela pede está entregue e evidenciado.
  - *Substituída:* aponta para a que a substitui.

  Aceitar uma SEP de escopo não conclui a release que ela descreve.
- **Decisões.** Cada SEP tem uma tabela de decisões com id, texto e estado. Uma decisão só se diz ratificada quando o mantenedor a tomou.
- **Mudança.** Uma SEP aceita muda por PR, quando uma decisão ou um critério muda. Progresso, SHAs, CI e listas de PRs não entram nela.
- **Links.** Só links relativos a arquivos do repositório ou URLs absolutas; `tests/test_sep_docs.py` confere que os relativos resolvem.
