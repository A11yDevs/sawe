# Especificações

Cada incremento do SAWE é especificado antes de ser implementado ([ciclo](../../AGENTS.md#the-cycle-of-an-increment)). Esta pasta guarda o que o Developer recebe. Ela não descreve o estado do código, que está em [current.md](../architecture/current.md), nem o andamento, que está nas [issues](https://github.com/A11yDevs/sawe/issues).

## Publicada: 1.4.0 (SEP-0006)

As [notas](../releases/1.4.0.md) dizem o que foi demonstrado e o que não foi. A [release](https://github.com/A11yDevs/sawe/releases/tag/v1.4.0) saiu em 31/12/2026, com a wheel `92e7dae1…59de1d90`, do commit `0b61578`: CI, formal e Compatibility verdes no merge, e a wheel baixada dela tem esse SHA-256.

Delimitação de responsabilidade, contrato genérico e retirada do legado ([SEP-0006](../architecture/sep/sep-0006-delimitacao-de-responsabilidade.md)). Ratificada em 30/12/2026, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188). A E1-a está em `main` ([#189](https://github.com/A11yDevs/sawe/pull/189)); a E1-b também ([#190](https://github.com/A11yDevs/sawe/pull/190)), e o merge ratificou as decisões D-SE; a E1-c também ([#193](https://github.com/A11yDevs/sawe/pull/193)), e o merge ratificou as D-CE; a E1-d também ([#195](https://github.com/A11yDevs/sawe/pull/195)), e o merge ratificou as D-UG. Na E2, o merge da [#194](https://github.com/A11yDevs/sawe/pull/194) ratificou as D-PN, e o da [#198](https://github.com/A11yDevs/sawe/pull/198), as D-IN. A E3 terminou com a publicação.

| Arquivo | O que é |
| --- | --- |
| [plano.md](1.4.0/plano.md) | Parecer da base, o que os protótipos provaram, inventário do legado, PRs, critérios de saída, o corte e a atualização prevista da #170 |
| [especificacao-consumidor.md](1.4.0/especificacao-consumidor.md) | E1-a, a primeira PR de código: o consumidor declarado. [Prompt](1.4.0/prompt-consumidor.md) e [protótipo](1.4.0/prototipo-consumidor.patch), descartável |
| [especificacao-superacao.md](1.4.0/especificacao-superacao.md) | E1-b: a tentativa sem prova é superada por evidência. [Prompt](1.4.0/prompt-superacao.md) e [protótipo](1.4.0/prototipo-superacao.patch), descartável |
| [especificacao-corte.md](1.4.0/especificacao-corte.md) | E1-c: o SAWE deixa de executar, e o domínio é escolhido pelo nome. [Prompt](1.4.0/prompt-corte.md) |
| [especificacao-gramatica.md](1.4.0/especificacao-gramatica.md) | E1-d: os comandos saem, e fica só a interface por nome; o diagnóstico sem perfil e a `surface-2` |
| [plugin-orca.md](1.4.0/plugin-orca.md) | A prova da API do Orca, com o [script](1.4.0/poc-orca.py), e o recorte do painel só de leitura |
| [especificacao-painel.md](1.4.0/especificacao-painel.md) | E2, obrigatória: o painel só de leitura, em outro repositório. [Prompt](1.4.0/prompt-painel.md) |
| [especificacao-pacote.md](1.4.0/especificacao-pacote.md) | E2-e: o instalador e o `sawe-setup`, que cria ou converte a configuração |
| [piloto.md](1.4.0/piloto.md) | O roteiro do caso real |
| [caso-real.md](1.4.0/caso-real.md) | O relato do caso real |
| [candidata.md](1.4.0/candidata.md) | E3: a candidata, como é qualificada e instalada, e a ordem até a release |

## Proposta: 1.6.0 (SEP-0008)

Extensibilidade declarativa e experiência de configuração ([SEP-0008](../architecture/sep/sep-0008-extensibilidade-declarativa.md)), com a emenda da [SEP-0002](../architecture/sep/sep-0002-extensibilidade.md#10-emenda-de-02012027). Nada foi ratificado nem implementado.

| Arquivo | O que é |
| --- | --- |
| [parecer-p0.md](1.6.0/parecer-p0.md) | A base, o que já existe, o que o protótipo mostrou, o que não ficou provado e a recomendação |
| [plano.md](1.6.0/plano.md) | Lotes, caminho crítico, qualificação, orçamento, rastreio e riscos |
| [especificacao-p1.md](1.6.0/especificacao-p1.md) | P1, o primeiro incremento: presets registrados e perfil derivado. [Prompt](1.6.0/prompt-p1.md) e [protótipo](1.6.0/prototipo-presets.patch), descartável |
| [epico.md](1.6.0/epico.md) | O texto proposto para o épico e para a issue da P1 |

## Publicada: 1.5.0 (SEP-0007)

As [notas](../releases/1.5.0.md) dizem o que foi demonstrado e o que não foi. A [release](https://github.com/A11yDevs/sawe/releases/tag/v1.5.0) saiu em 01/01/2027, com a wheel `2805be1f…e93e9e`, do commit `b6b916d`, e a wheel baixada dela tem esse SHA-256. Com ela saiu o [painel 0.2.0](https://github.com/A11yDevs/sawe-orca-plugin/releases/tag/v0.2.0).

Integração simbólica, deliberação agêntica e experiência do usuário ([SEP-0007](../architecture/sep/sep-0007-integracao-simbolica-deliberacao-experiencia.md)). Ratificada em 31/12/2026. Todos os lotes do [plano](1.5.0/plano.md) estão na release.

| Arquivo | O que é |
| --- | --- |
| [parecer-p0.md](1.5.0/parecer-p0.md) | O que já existe da C5, as lacunas reais, a prova, as medidas, o MCP e a #103 |
| [plano.md](1.5.0/plano.md) | Lotes, ordem, isolamento da 1.4, critérios e riscos |
| [especificacao-painel-configuracao.md](1.5.0/especificacao-painel-configuracao.md) | P1: diagnóstico sem perfil e escolha do trabalho no painel. Em `main`, no painel e no SAWE; falta o aceite no Orca. Prompts da [P1-a](1.5.0/prompt-painel-configuracao.md), no painel, e da [P1-b](1.5.0/prompt-diagnostico-sawe.md), no SAWE, e da [P1-c](1.5.0/prompt-painel-lugar.md), no painel |
| [especificacao-painel-atualizacao.md](1.5.0/especificacao-painel-atualizacao.md) | P2: atualização por sinal e visão de vários trabalhos. Em `main` do painel. [Prompt](1.5.0/prompt-painel-atualizacao.md) |
| [especificacao-verificacao-de-plano.md](1.5.0/especificacao-verificacao-de-plano.md) | P3-a, o primeiro incremento: `workflow.plan.check@1` e a base. Mesclada na [#202](https://github.com/A11yDevs/sawe/pull/202), que ratificou as D-VP-1 a D-VP-9. [Prompt](1.5.0/prompt-verificacao-de-plano.md) e [protótipo](1.5.0/prototipo-verificacao-de-plano.patch), descartável |
| [roteiro-orca.md](1.5.0/roteiro-orca.md) | O que se perguntou a um Orca aberto antes de especificar o painel, os resultados e o que cada um mudou |
| [especificacao-instalacao-existente.md](1.5.0/especificacao-instalacao-existente.md) | P3-b: o `sawe-setup` leva o planejamento a quem já instalou, com perfis e skill. Mesclada na [#207](https://github.com/A11yDevs/sawe/pull/207), que ratificou as D-IE-1 a D-IE-13. [Prompt](1.5.0/prompt-instalacao-existente.md) e [protótipo](1.5.0/prototipo-instalacao-existente.patch), descartável |
| [especificacao-etapas.md](1.5.0/especificacao-etapas.md) | P3-c: `workflow.context@1` diz o estado das etapas a quem pede. Em `main`, na #211. [Prompt](1.5.0/prompt-etapas.md) e [protótipo](1.5.0/prototipo-etapas.patch), descartável |
| [especificacao-painel-fluxo.md](1.5.0/especificacao-painel-fluxo.md) | P4: fluxo, plano, evidências e navegação no painel. Em `main`. Prompts da [P4-a](1.5.0/prompt-enderecos.md), no SAWE, e da [P4-b e P4-c](1.5.0/prompt-painel-fluxo.md), no painel |
| [especificacao-painel-avisos.md](1.5.0/especificacao-painel-avisos.md) | P6: o que mudou em cada trabalho, no painel. Em `main`. [Prompt](1.5.0/prompt-painel-avisos.md) |
| [candidata.md](1.5.0/candidata.md) | P7: qualificação do par SAWE e painel, aceite, caso real, notas e ordem até a release. Concluída. Prompts da [candidata](1.5.0/prompt-candidata.md), no SAWE, da [0.2.0](1.5.0/prompt-painel-020.md) e das [correções do aceite](1.5.0/prompt-painel-correcao.md), no painel |
| [roteiro-caso-real.md](1.5.0/roteiro-caso-real.md) | O caso real da 1.5.0: a issue, o percurso e o que se guarda. Seguido em 01/01/2027 |
| [caso-real.md](1.5.0/caso-real.md) | O relato do caso real: o que o plano, o SAWE e o painel fizeram em um trabalho, e o que fica para decidir depois |

## Publicada: 1.3.0 (SEP-0005)

As [notas](../releases/1.3.0.md) dizem o que foi demonstrado e o que não foi. A [release](https://github.com/A11yDevs/sawe/releases/tag/v1.3.0) saiu em 30/12/2026, com a wheel `e48319f2…312f5118a`, do commit `8d95060`: CI, formal e Compatibility verdes nele, e a wheel baixada dela tem esse SHA-256.

Capacidades reflexivas e o Capability Toolkit ([SEP-0005](../architecture/sep/sep-0005-reflective-composable-capabilities.pt-br.md)). A C0, a C1 e a C2 terminaram: o código está no repositório [ctk](https://github.com/A11yDevs/ctk), e a prova, com três consultas do SAWE e uma composição delas, em [test_ctk.py](../../tests/test_ctk.py). A primeira parte da C3a foi autorizada em 30/12/2026 e está concluída ([andamento](sep-0005/especificacao-c3a-1.md#16-depois-da-ratificação)). A C3g foi autorizada no mesmo dia, a sua especificação foi ratificada no merge da [#184](https://github.com/A11yDevs/sawe/pull/184), e ela está concluída na [#185](https://github.com/A11yDevs/sawe/pull/185) ([andamento](sep-0005/especificacao-c3g.md#11-depois-da-ratificação)). As outras fatias não estão autorizadas. O planejamento da release está na [#170](https://github.com/A11yDevs/sawe/issues/170).

| Arquivo | O que é |
| --- | --- |
| [plano-c0.md](sep-0005/plano-c0.md) | O que a C0 responde, a base medida, os oito pacotes, o protótipo e o que decide a recomendação |
| [inventario.md](sep-0005/inventario.md) | C0, P1 e P2: cada comando com a sua capacidade candidata, classe e resultado; os caminhos até o journal e os efeitos; e quem usa o `sawe-role` |
| [contratos-toolbox.md](sep-0005/contratos-toolbox.md) | C0, P4: o que os contratos da Acessilia Toolbox têm, o que cabe no modelo e o que a C1 precisa decidir |
| [contexto-e-ameaca.md](sep-0005/contexto-e-ameaca.md) | C0, P3: o que o Orca, o OpenCode e o terminal provam sobre quem age, o modelo de ameaça, o menor contexto e as saídas para a C3a; com o [roteiro só de leitura](sep-0005/leitura-identidade.py) |
| [prototipo-c0.md](sep-0005/prototipo-c0.md) | C0, P5: o protótipo descartável da fronteira do CTK, as seis perguntas, o que não coube no perfil de schema e o que a C1 precisa resolver; com o [patch](sep-0005/prototipo-c0.patch) |
| [medidas-e-distribuicao.md](sep-0005/medidas-e-distribuicao.md) | C0, P6 e P7: custo de exposição, desempenho, orçamentos propostos, nomes, licença e a comparação entre repositório separado e módulo |
| [parecer-c0.md](sep-0005/parecer-c0.md) | C0, P8: a recomendação, as decisões D-C0-5 a D-C0-13 propostas e o que falta conferir |
| [especificacao-c1.md](sep-0005/especificacao-c1.md) | C1: registro, tipos, reflexão e invocação, em três PRs no repositório do CTK. [Prompt](sep-0005/prompt-c1.md) |
| [especificacao-c2.md](sep-0005/especificacao-c2.md) | C2: composição de consultas, como dado e por um builder; o que a distingue dos pipes do shell; e o lote JSONL adiado |
| [especificacao-c3a-1.md](sep-0005/especificacao-c3a-1.md) | C3a, primeira parte: o gate comum da `sawe`, quem é reconhecido, os nomes, o `sawe-role` congelado e a migração do `coordinator-sawe.json` |
| [papel-por-nome.md](https://github.com/A11yDevs/sawe/blob/v1.3.0/docs/architecture/papel-por-nome.md) | C3a, primeira parte: a receita para trocar as regras do agente que coordena, provar e voltar |
| [piloto-c3a-1.md](sep-0005/piloto-c3a-1.md) | C3a, primeira parte: o roteiro do piloto supervisionado, com o script que o prepara e relata |
| [especificacao-c3g.md](sep-0005/especificacao-c3g.md) | C3g: a autorização ligada à configuração em vigor, o que é material e o que acontece quando ela muda; com o [protótipo](sep-0005/prototipo-c3g.patch) |
| [contratos-c3a-1.md](sep-0005/contratos-c3a-1.md) | C3a, primeira parte: a ficha de cada uma das 18 capacidades e como um contrato experimental muda |

## Concluída: SEP-0003

Um mecanismo comum para qualificar tabelas de decisão, sequências e concorrência ([SEP-0003](../architecture/sep/sep-0003-qualificacao-simbolica.md), concluída). Vem antes da PR C da 1.2.0. A versão em que sai não foi decidida; por isso, a pasta não tem número de versão.

| Arquivo | O que é |
| --- | --- |
| [especificacao.md](sep-0003/especificacao.md) | O que o protótipo provou, lotes Q1 a Q3-B, requisitos, mutações, gates e a [tabela de saída](sep-0003/especificacao.md#tabela-de-saída) |
| [prompt-developer.md](sep-0003/prompt-developer.md) | O que foi entregue ao Developer do Q3-A ([#137](https://github.com/A11yDevs/sawe/pull/137)). Os lotes anteriores estão em `main` ([#127](https://github.com/A11yDevs/sawe/pull/127), [#129](https://github.com/A11yDevs/sawe/pull/129), [#131](https://github.com/A11yDevs/sawe/pull/131), [#133](https://github.com/A11yDevs/sawe/pull/133), [#135](https://github.com/A11yDevs/sawe/pull/135)) |
| [prompt-developer-q3b.md](sep-0003/prompt-developer-q3b.md) | O que foi entregue ao Developer do Q3-B ([#139](https://github.com/A11yDevs/sawe/pull/139)) |
| [prototipo.patch](sep-0003/prototipo.patch) | Protótipo do mecanismo sobre `main@92912f3`; descartável |
| [prototipo-q2.patch](sep-0003/prototipo-q2.patch) | Protótipo do modelo do Q2 e da conferência no journal real, sobre `main@f4df25f`; descartável |
| [prototipo-q2c.patch](sep-0003/prototipo-q2c.patch) | Protótipo da retirada do modelo em Python, sobre `main@62c77c0`; descartável |
| [prototipo-q2d.patch](sep-0003/prototipo-q2d.patch) | Protótipo das tabelas S e H em JSONC, sobre `main@4372572`; descartável |
| [prototipo-q3a.patch](sep-0003/prototipo-q3a.patch) | Protótipo das fronteiras do Orca e da publicação, sobre `main@61e86b0`; descartável |
| [prototipo-q3b.patch](sep-0003/prototipo-q3b.patch) | Protótipo das tabelas do exemplo documental, sobre `4b99a60`; descartável |
| [verificacao/](sep-0003/verificacao/README.md) | Experimentos com TLC e Z3, e o protótipo do Q2-B: modelos, scripts e resultados |

## Aceita: SEP-0004

Transições declaradas como dado e coordenação por papel ([SEP-0004](../architecture/sep/sep-0004-transicoes-declarativas.md)). Sai na 1.2.0.

| Arquivo | O que é |
| --- | --- |
| [parecer.md](sep-0004/parecer.md) | O resultado em uma página: o que mudou, riscos, recomendação e o que depende do mantenedor |
| [especificacao.md](sep-0004/especificacao.md) | Destino dos itens da #125, inventário, alternativas, protótipo, a #120 redesenhada, qualificação e lotes |
| [especificacao-e3a.md](sep-0004/especificacao-e3a.md) | O lote E3a: a entrada do papel e a mediação da #120, com as decisões ratificadas na [#146](https://github.com/A11yDevs/sawe/pull/146), requisitos e mutações |
| [prompt-e3a.md](sep-0004/prompt-e3a.md) | O que foi entregue ao Developer do E3a ([#147](https://github.com/A11yDevs/sawe/pull/147)) |
| [especificacao-e3b.md](sep-0004/especificacao-e3b.md) | O lote E3b: o papel no perfil, o comando `sawe-role` e as regras do OpenCode, com as decisões ratificadas na [#148](https://github.com/A11yDevs/sawe/pull/148), requisitos e mutações |
| [prompt-e3b.md](sep-0004/prompt-e3b.md) | O que foi entregue ao Developer do E3b ([#149](https://github.com/A11yDevs/sawe/pull/149)) |
| [especificacao-e4.md](sep-0004/especificacao-e4.md) | O lote E4: autorizar de novo um parecer pronto, com as decisões ratificadas na [#150](https://github.com/A11yDevs/sawe/pull/150), requisitos e mutações, e o que não será feito |
| [prompt-e4.md](sep-0004/prompt-e4.md) | O que foi entregue ao Developer do E4 ([#152](https://github.com/A11yDevs/sawe/pull/152)) |
| [piloto-e3b.py](sep-0004/piloto-e3b.py) | O piloto, parte do papel: o OpenCode com as regras geradas e a `sawe-role` (#120) |
| [piloto-parecer.py](sep-0004/piloto-parecer.py) | O piloto, parte do parecer: a M-4 e o que falta provar da 1.2.0 (#114 a #119), com um revisor e uma publicação |
| [parecer-fluxo.py](sep-0004/parecer-fluxo.py) | Um parecer do fluxo normal, técnico ou arquitetural, depois do piloto A: um despacho e uma publicação, sem as recusas nem a espera do piloto |
| [piloto-guiado.py](sep-0004/piloto-guiado.py) | O piloto B, a V1-05b (#103): o ciclo guiado numa PR que um parecer arquitetural bloqueou. Usa os outros dois, na mesma pasta |
| [piloto-implementacao.py](sep-0004/piloto-implementacao.py) | Antes dos pilotos: de uma issue à PR entregue, com um desenvolvedor despachado pelo SAWE. É evidência complementar (D-120-22). Usa os outros três, na mesma pasta |
| [piloto-correcao.py](sep-0004/piloto-correcao.py) | Os achados não bloqueantes de um parecer, corrigidos por um desenvolvedor despachado pelo SAWE na própria PR. É evidência complementar (D-120-22) e não substitui o ciclo guiado do piloto B. Usa os outros quatro roteiros, na mesma pasta |
| [prompt-developer.md](sep-0004/prompt-developer.md) | O que foi entregue ao Developer do primeiro lote de código da SEP (E2, [#144](https://github.com/A11yDevs/sawe/pull/144)) |
| [prompt-correcoes.md](sep-0004/prompt-correcoes.md) | O que foi entregue ao Developer das correções que não esperam a SEP (C0, [#143](https://github.com/A11yDevs/sawe/pull/143)) |
| [prototipo.patch](sep-0004/prototipo.patch) | Protótipo da máquina e da mediação sobre `main@82d5a77`; descartável |
| [prototipo-e3a.patch](sep-0004/prototipo-e3a.patch) | Protótipo da entrada do papel sobre `main@4a77308`; descartável |
| [prototipo-e3b.patch](sep-0004/prototipo-e3b.patch) | Protótipo do papel no perfil e das regras sobre `main@c77463a`; descartável |
| [prototipo-e4.patch](sep-0004/prototipo-e4.patch) | Protótipo do comando sobre `main@6cfcf06`; descartável |

O piloto usa a candidata da 1.2.0, e a [qualificação operacional](1.2.0/qualificacao-operacional.md) diz quando ele começa, em que PR e com que critérios. Os três roteiros pedem o SHA-256 da wheel qualificada (`--wheel-sha256`) e param se a instalação for outra. Também pedem `--folder`, fora de qualquer repositório: é onde guardam o andamento e o que escreveram na worktree, para depois retirar só isso. O piloto da SEP-0004 é um só ([D-E4-8](sep-0004/especificacao-e4.md#2-decisões)), em dois roteiros que ficam na mesma pasta, falam em inglês e pedem "yes" antes de cada efeito. A ordem que espera menos:

1. `piloto-parecer.py prepare` e `continue`, na worktree do revisor, em um terminal do Run da tarefa. Ele inicia o revisor e autoriza o parecer por 1 h.
2. Enquanto essa autorização não vence, `piloto-e3b.py prepare` e `run`, em outra worktree, a de onde o papel coordena.
3. `piloto-parecer.py continue` de novo: publica com outra autorização e mostra o relatório.

A PR é escolhida pela [elegibilidade](1.2.0/qualificacao-operacional.md#71-elegibilidade) e não recebe commits nesse tempo. Com o OpenCode como revisor, o piloto também prova a recusa de um modelo não listado (#116). `--help` de cada roteiro traz os comandos completos.

## Publicada: 1.2.0

As [notas](../releases/1.2.0.md) dizem o que foi demonstrado e o que não foi. A [qualificação operacional](1.2.0/qualificacao-operacional.md) traz os pilotos, feitos com quatro candidatas, e a decisão de lançar com a [#103](https://github.com/A11yDevs/sawe/issues/103) aberta (§19). **Os pilotos usam a wheel qualificada, nunca uma instalação da `main`.**

As PRs A e B estão em `main`. A release tinha sido adiada pela D-SEP3-24, e a PR C foi dividida: a #119 segue em PR própria, e a #120, na SEP-0004. O acompanhamento é a [#125](https://github.com/A11yDevs/sawe/issues/125).

O que o piloto da 1.1.0 mostrou: trabalho pronto que se perdia ou exigia script quando algo falhava.

| Arquivo | O que é |
| --- | --- |
| [especificacao.md](1.2.0/especificacao.md) | Requisitos, decisões D-120-1 a D-120-12, testes e limites |
| [qualificacao-operacional.md](1.2.0/qualificacao-operacional.md) | A candidata, os dois pilotos no Acessilia Toolbox, a janela, os critérios e quando a versão pode sair; decisões D-120-13 a D-120-20, ratificadas na [#156](https://github.com/A11yDevs/sawe/pull/156), e D-120-21 a D-120-23, do mantenedor |
| [prompt-developer.md](1.2.0/prompt-developer.md) | O que entregar ao Developer, com a PR a fazer |
| [prototipo.patch](1.2.0/prototipo.patch) | Protótipo da PR A sobre `main@70f6d0f` |

| PR | Conteúdo | Issues |
| --- | --- | --- |
| A | Publicar depois do `track`, conectar antes de reservar, encerrar o que não iniciou | [#114](https://github.com/A11yDevs/sawe/issues/114), [#115](https://github.com/A11yDevs/sawe/issues/115), [#117](https://github.com/A11yDevs/sawe/issues/117) |
| B | Conferir modelo, terminal, perfil e skills antes do despacho, e dar o trecho da tarefa | [#116](https://github.com/A11yDevs/sawe/issues/116), [#118](https://github.com/A11yDevs/sawe/issues/118) |
| C (não será feita assim) | Agente e recusas do OpenCode; permissões do Coordinator | [#119](https://github.com/A11yDevs/sawe/issues/119), [#120](https://github.com/A11yDevs/sawe/issues/120) |

## Publicada: 1.1.0

Menos interrupções no fluxo com agentes. As quatro PRs estão em `main`, e os testes M1 a M4 passaram em 25/12/2026, o M2 e o M4 na segunda tentativa e o M2 com ressalva. A release [`v1.1.0`](https://github.com/A11yDevs/sawe/releases/tag/v1.1.0) saiu no mesmo dia ([notas](../releases/1.1.0.md)).

| Arquivo | O que é |
| --- | --- |
| [especificacao.md](1.1.0/especificacao.md) | Requisitos, decisões D-110-1 a D-110-5, testes e limites |
| [prompt-developer.md](1.1.0/prompt-developer.md) | O que entregar ao Developer |
| [prototipo.patch](1.1.0/prototipo.patch) | Protótipo sobre a `v1.0.0`; cobre A inteira e as regras de B e C |
| [permissoes-kit.py](1.1.0/permissoes-kit.py) | Listas de permissões do OpenCode usadas no piloto. Referência para a PR D; não roda sozinho |

| PR | Conteúdo | Depende de | Issue | Integrada em |
| --- | --- | --- | --- | --- |
| A | Lista de workers de qualquer terminal | — | [#105](https://github.com/A11yDevs/sawe/issues/105) | [#109](https://github.com/A11yDevs/sawe/pull/109) |
| B | Um `sim` por parecer | — | [#106](https://github.com/A11yDevs/sawe/issues/106) | [#110](https://github.com/A11yDevs/sawe/pull/110) |
| C | Permissões por finalidade, com agy | B | [#107](https://github.com/A11yDevs/sawe/issues/107) | [#111](https://github.com/A11yDevs/sawe/pull/111) |
| D | Permissões do Developer no OpenCode | C | [#108](https://github.com/A11yDevs/sawe/issues/108) | [#112](https://github.com/A11yDevs/sawe/pull/112) |

**Depois das quatro:** o mantenedor roda os testes M1 a M4 (§8) na máquina dele, com o roteiro do Arquiteto. Feito em 25/12/2026: o resultado e os limites achados estão nas [notas](../releases/1.1.0.md).

A [#103](https://github.com/A11yDevs/sawe/issues/103) (V1-05b, piloto guiado em trabalho em andamento) era independente da 1.1.0 e foi encerrada como não realizada em 01/01/2027 (D-SEP7-10). O plano dela está na [qualificação operacional da 1.2.0](1.2.0/qualificacao-operacional.md).

## Lições do piloto da 1.0.0

Valem para a #103. O registro completo está na [#93](https://github.com/A11yDevs/sawe/issues/93#issuecomment-7977276061).

- **Skill travada.** As skills `acessilia-*` têm `disable-model-invocation`. O Claude Code recusa invocá-las sozinho, e o worker fica parado até a pessoa invocar. O OpenCode 2.6.7 as carrega mesmo assim. O agy 1.6.2 as esconde do modelo, mas lê o arquivo quando a tarefa manda.
- **Worker que não encerra.** A entrega pode estar provada com o worker ainda `running` no Orca. O `track` só chega a `committed` depois que ele encerra; `orca orchestration worker-release --dispatch <id>` resolve.
- **Permissão do validador.** Sem o `validate_report.py` liberado, o worker termina sem publicar o relatório, e a operação não é aceita.
- **Nome do modelo.** O pedido e o iniciado têm de ser idênticos. Um sufixo a mais, como `-high`, obrigou a abandonar e refazer um despacho.
- **Run do Orca.** `task-create` exige um Run ligado ao terminal; sem ele, responde `run_required`.

## Qualificação da wheel

Os scripts usados desde a `1.0.0rc1`. Na 1.4.0, o `wheel_checks.py` trocou o passo guiado, que saiu, por um registro por nome, e confere também a configuração que vai na wheel. A ordem e os critérios estão na [preparação da 1.0.0](anteriores/v1-preparacao-release.md), §5.

| Script | Uso |
| --- | --- |
| [build_wheel.sh](release/build_wheel.sh) | `sh build_wheel.sh REPO COMMIT SAIDA_NOVA`: dois builds, um só SHA-256 |
| [same_code.py](release/same_code.py) | `python same_code.py WHEEL_A WHEEL_B`: os pacotes são idênticos? Serve para comparar uma candidata com a release |
| [wheel_checks.py](release/wheel_checks.py) | `<venv>/bin/python -I wheel_checks.py CHECKOUT VERSAO`: cinco checagens sobre a wheel instalada |

## Anteriores

Já implementadas. Explicam o porquê das regras e dão o sentido dos IDs citados nos testes.

| Especificação | IDs | PR |
| --- | --- | --- |
| [Reconciliação com escrita (S-1b2)](anteriores/f06-s1b2-reconciliacao.md) e [suas tabelas](anteriores/f06-s1b2-tabelas.md) | S1B2-, D-R | [#80](https://github.com/A11yDevs/sawe/pull/80) |
| [Implementações, verificadores e observadores (S-2b)](anteriores/f06-s2b-vinculos.md) | B21 a B40, D-S2b- | [#81](https://github.com/A11yDevs/sawe/pull/81) |
| [Recuperação de recibo (S-1b3)](anteriores/f06-s1b3-recuperacao-de-recibo.md) | D-S1b3- | [#82](https://github.com/A11yDevs/sawe/pull/82) |
| [IR versionada (S-3a)](anteriores/f06-s3a-ir-versionada.md) | S3A-, D-S3a- | [#83](https://github.com/A11yDevs/sawe/pull/83) |
| [Forma e verificação do modelo (S-3b)](anteriores/f06-s3b-verificacao-do-modelo.md) | S3B-, D-S3b- | [#84](https://github.com/A11yDevs/sawe/pull/84) |
| [Passo guiado (G-1)](anteriores/g1-passo-guiado.md) | G1-, D-G1- | [#95](https://github.com/A11yDevs/sawe/pull/95) |
| [Catálogo de software (G-2)](anteriores/g2-catalogo-de-software.md) | G2-, D-G2- | [#96](https://github.com/A11yDevs/sawe/pull/96) |
| [Compatibilidade com a 0.9.0](anteriores/v1-compatibilidade.md) | CP-, D-CP- | [#98](https://github.com/A11yDevs/sawe/pull/98) |
| [Superfície pública](anteriores/v1-superficie-publica.md) | SP-, D-SP- | [#99](https://github.com/A11yDevs/sawe/pull/99) |
| [Preparação da 1.0.0rc1](anteriores/v1-preparacao-rc1.md) | D-RC- | [#100](https://github.com/A11yDevs/sawe/pull/100) |
| [Preparação da 1.0.0](anteriores/v1-preparacao-release.md) | D-100- | [#102](https://github.com/A11yDevs/sawe/pull/102) |
