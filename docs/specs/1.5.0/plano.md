# 1.5.0: plano

**Data:** 31/12/2026. **Destinatário:** mantenedor. **Estado:** concluído, com a 1.5.0 publicada em 01/01/2027 ([o resultado](candidata.md#7-critérios-de-saída)). Em vigor desde 31/12/2026, com a ratificação da [SEP-0007](../../architecture/sep/sep-0007-integracao-simbolica-deliberacao-experiencia.md). A base e as medidas estão no [parecer P0](parecer-p0.md). O andamento fica no épico, a [#200](https://github.com/A11yDevs/sawe/issues/200).

## 1. Ordem recomendada

1. **Feito em 31/12/2026:** a SEP-0007 foi ratificada. O merge desta documentação espera a publicação da 1.4.0.
2. **Em paralelo com a E3 da 1.4.0:** P3-a no SAWE, em rascunho; e o plugin de prova do [roteiro](roteiro-orca.md), no repositório do painel.
3. **Depois da publicação da 1.4.0:** a P3-a é atualizada sobre `main`, requalificada e mesclada. O roteiro roda no Mac, se o mantenedor autorizar.
4. **Com o resultado do roteiro:** especificar P1 e P2. Antes dele, os prompts do painel seriam suposição.

## 2. Lotes

| Lote | Onde | Entrega | Depende de | Pronto quando |
| --- | --- | --- | --- | --- |
| **P0** | SAWE | SEP, parecer, este plano e a primeira especificação | — | Ratificado em 31/12/2026 |
| **P3-a** | SAWE | `workflow.plan.check@1` e a base ([especificação](especificacao-verificacao-de-plano.md)) | P0; merge depois da 1.4.0 | VP-01 a VP-13. **Mesclada** na [#202](https://github.com/A11yDevs/sawe/pull/202) |
| **P3-b** | SAWE | Chegar a quem usa: `sawe-setup`, perfis, consumidor `planner`, skill e exemplos por papel | P3-a | Uma instalação da 1.4.0 passa a planejar com um comando, sem perder o que a pessoa mudou. **Em `main`:** `sawe-setup --planning`, pela #207 ([especificação](especificacao-instalacao-existente.md)) |
| **P3-c** | SAWE | O estado das etapas para o painel, no menor acréscimo ao contrato | Em `main` ([#211](https://github.com/A11yDevs/sawe/pull/211)) ([especificação](especificacao-etapas.md), [prompt](prompt-etapas.md)) | ET-01 a ET-13, com os dois domínios respondendo pelo contrato. O desenho é aceite da P4 |
| **P1-0** | Painel | Plugin de prova do roteiro | P0 | OR-1 a OR-9 respondidas. **Feito** em 01/01/2027 ([resultados](roteiro-orca.md#resultados)) |
| **P1** | Painel | Configuração, diagnóstico e associação (UX-01, UX-02) ([especificação](especificacao-painel-configuracao.md)) | P1-a: em `main`; P1-b ([#209](https://github.com/A11yDevs/sawe/pull/209)) e P1-c ([#11](https://github.com/A11yDevs/sawe-orca-plugin/pull/11)): em `main` | Aceite em instalação nova e existente |
| **P2** | Painel | Atualização por sinal e visão consolidada (UX-03, UX-04) ([especificação](especificacao-painel-atualizacao.md)) | Em `main` ([#12](https://github.com/A11yDevs/sawe-orca-plugin/pull/12), [#13](https://github.com/A11yDevs/sawe-orca-plugin/pull/13)) | Dois perfis com journals diferentes não se misturam |
| **P4** | Painel | Fluxo, plano, evidência e navegação (UX-05 a UX-07) | P2 e P3-c ([especificação](especificacao-painel-fluxo.md)); P4-a, no SAWE ([prompt](prompt-enderecos.md)); P4-b e P4-c, no painel ([prompt](prompt-painel-fluxo.md)). Tudo em `main` ([#213](https://github.com/A11yDevs/sawe/pull/213), [#14](https://github.com/A11yDevs/sawe-orca-plugin/pull/14), [#15](https://github.com/A11yDevs/sawe-orca-plugin/pull/15)) | O painel desenha os dois domínios do contrato, sem conhecer nenhum, com alternativa em texto. O suporte a `stages` é descoberto como no [§2.2 da P3-c](especificacao-etapas.md#22-o-que-o-painel-faz) |
| **P6** | Painel | O que mudou ([especificação](especificacao-painel-avisos.md), [prompt](prompt-painel-avisos.md)) e refinamento (UX-08, UX-09) | P2 e P4. Em `main` ([#16](https://github.com/A11yDevs/sawe-orca-plugin/pull/16)) | PN-01 a PN-15 e os oráculos UI |
| **P7** | Todos | Candidata, release do painel, caso real, relato e notas ([especificação](candidata.md)) | Todos os de cima; 1.4.0 publicada | R7-01 a R7-08 |
| P5 | CTK e SAWE | MCP | Um consumidor concreto e decisão própria | Fora da release, pela D-SEP7-07 |

**Paralelo:** a trilha P3 e a trilha P1 e P2 não têm arquivo em comum. Elas se encontram na P4. Dentro de cada repositório, uma PR por vez nos mesmos arquivos.

### O que a P3-b resolve

Na 1.4.0, o `sawe-setup` não altera uma política que já existe, para não apagar o que a pessoa escreveu. Por isso, uma capacidade nova fica recusada depois de atualizar. Agora, se o arquivo instalado é, pelo SHA-256, o que a 1.4.0 distribuiu, ele é trocado, com cópia de segurança. Se foi mudado, o `sawe-setup` não o toca e diz a linha a acrescentar. O catálogo e as listas do perfil só mudam a pedido, sempre mostrados antes de gravar. O detalhe está na [especificação da P3-b](especificacao-instalacao-existente.md).

### 2.1 A pilha

Em 01/01/2027 o mantenedor pediu PRs empilhadas e mais autonomia, sem que ninguém as mescle por ele. Cada lote parte do ramo da PR anterior já aprovada pelo Architect, com a base da PR nesse ramo. Onde um prompt diz "em `main`", vale também a PR aprovada.

| Repositório | Ordem da pilha |
| --- | --- |
| SAWE | Todo o código previsto está em `main`. Resta a PR da candidata ([#216](https://github.com/A11yDevs/sawe/pull/216)) |
| Painel | Todos os lotes estão em `main` (PRs 10 a 16). Restam o roteiro do aceite isolado e a `0.2.0` ([prompt](prompt-painel-020.md)) |

O merge é na ordem da pilha e é ele que ratifica. Uma correção em uma PR de baixo desce para as de cima por merge, sem reescrever histórico.

**Entre os repositórios:** as respostas gravadas do painel dizem o commit do SAWE de que vieram. Se a PR de onde vieram mudar depois de aprovada, a do painel troca o commit, grava de novo e repete os testes que dependem delas. Cada parte também é testada com uma resposta sem o campo novo, como a da 1.4.0. A P7 qualifica o par que é de fato distribuído.

 Uma dúvida de especificação que se pode desfazer é decidida pelo Architect e anotada na PR.

## 3. A 1.4.0 não é tocada

| Risco | O que o evita |
| --- | --- |
| Código da 1.5 na candidata | Nenhum merge de código da 1.5 antes da tag e da publicação. PRs em rascunho |
| Documentação da 1.5 em `main` durante a E3 | A PR da SEP fica em rascunho até a publicação, embora a SEP já esteja ratificada |
| Dois trabalhos nos mesmos arquivos | A 1.5 não edita `docs/specs/1.4.0`, a #170, a versão, as notas ou o pin do CTK. Os índices que as duas editam são acertados na 1.5 |
| Mudar o painel que está em aceite | Trabalho novo em ramo próprio e com outra versão. A tag `v0.1.0` não se move |
| Duas versões no mesmo journal | Testes em pastas isoladas. Nada da 1.5 roda na máquina do mantenedor sem pedido dele |

O relato do caso real da 1.4.0 pode mudar a prioridade dentro da P1, da P2 e da P4. A falta dele não segura a P3-a.

## 4. Oráculos por lote

Os da especificação recebida, com a leitura do [parecer](parecer-p0.md#um-ponto-da-especificação-que-muda) para a SY-03.

| Oráculo | O que confere | Lote |
| --- | --- | --- |
| SY-01, SY-02, SY-04, SY-06 | Desconhecido, vínculo errado, previsão tomada por fato, proposta malformada | P3-a |
| SY-03, SY-05, SY-07 | O mundo ou a guarda mudou; mesma base, mesma conclusão | P3-a |
| SY-08 | O exemplo documental sem `sawe_dev` nem `sawe_orca` | P3-a e P3-c |
| UI-01, UI-03, UI-04 | Resposta de outro contexto, pedidos em rajada, alvo ambíguo | P1 e P2 |
| UI-02, UI-05 | Fonte parcial, texto de terceiros, pedido fora da lista | P2 e P4 |
| UI-06 | Aviso repetido ou de leitura velha | P6 |
| CT-01 | Equivalência entre transportes | Só com a C4 |

## 5. Decisões

**Já dadas pelo mantenedor:** o foco da 1.5.0; o painel obrigatório para a release e opcional no uso; a 1.4.0 sem interrupção.

**Ratificadas em 31/12/2026, antes do merge:** D-SEP7-01 a D-SEP7-09, com as emendas do [§6 da SEP](../../architecture/sep/sep-0007-integracao-simbolica-deliberacao-experiencia.md#6-relação-com-decisões-vigentes). As D-VP-1 a D-VP-9 foram ratificadas no merge da P3-a, a [#202](https://github.com/A11yDevs/sawe/pull/202), no mesmo dia, depois da publicação da 1.4.0. As D-IE-1 a D-IE-13, no merge da P3-b, a [#207](https://github.com/A11yDevs/sawe/pull/207), em 01/01/2027. As D-P1-1 a D-P1-8, a D-P1-10 e a D-P1-11, no merge da P1-a, a [PR 10 do painel](https://github.com/A11yDevs/sawe-orca-plugin/pull/10), no mesmo dia. As D-ET-1 a D-ET-15, no merge da P3-c, a [#211](https://github.com/A11yDevs/sawe/pull/211), no mesmo dia. As D-P2-1 a D-P2-7 e D-P2-13 a D-P2-15, no merge da P2-a, a [PR 12 do painel](https://github.com/A11yDevs/sawe-orca-plugin/pull/12), no mesmo dia. A D-P4-12, no merge da P4-a, a [#213](https://github.com/A11yDevs/sawe/pull/213), e as D-P7-1 a D-P7-7, no da [#214](https://github.com/A11yDevs/sawe/pull/214), no mesmo dia. As D-P2-8 a D-P2-12, as D-P4-1 a D-P4-11 e D-P4-13 a D-P4-19 e as D-P6-1 a D-P6-13, nos merges das PRs 13 a 16 do painel, no mesmo dia. A D-SEP7-10, na escolha do mantenedor sobre a #103.

**À parte:** a #103 foi encerrada como não realizada em 01/01/2027, por decisão do mantenedor (D-SEP7-10).

**Desvios em relação à especificação recebida:**

| O que ela dizia | O que se propõe | Por quê |
| --- | --- | --- |
| SY-03: mudança de EFSM ou Rego invalida o plano | Mudança de fato ou guarda do domínio; a de política recusa a consulta | Nenhum dos dois participa do plano |
| UX-02: sugerir a partir do contexto do host | Só por operação pendente no mesmo caminho e máquina | O Orca não diz a issue ou a PR ao plugin |
| UX-07: abrir pelo Orca | Só endereço externo, com clique, ou cópia | `workspace.open` exige permissão de alterar workspaces |

## 6. Riscos

| Risco | Mitigação |
| --- | --- |
| Alguém ler "válida" como autorização | Só `valid` responde `ok`, o texto diz que não autoriza, e só o primeiro passo fala de agora |
| O plano pesar no GitHub: 10 chamadas contra 5 do contexto, no caso de teste | Pedido só ao abrir a visão do plano, ou por ação da pessoa. Nunca na visão consolidada |
| O roteiro mostrar uma API diferente da documentada | Cada linha dele já tem a alternativa |
| O painel virar um segundo motor | Lista fixa de consultas e teste com os dois domínios |
| A visão consolidada parecer completa | Cobertura e falha ditas por trabalho e por perfil |
| Escopo crescer | P5 e escrita pelo painel ficam fora. Um lote novo pede decisão |

## 7. O caso real

Segue o molde do [piloto da 1.4.0](../1.4.0/piloto.md): uma issue que já seria feita, autorizada pelo mantenedor, com a candidata e o painel qualificados. Observa também: quantas propostas foram avaliadas e com que resposta; se alguma recusa mudou uma decisão; comandos, trocas de janela e tempo até achar um impedimento. Se nenhuma recusa ocorrer, o relato diz isso. Nada é provocado.

## 8. O que o caso real da 1.4.0 já mostrou

Observado em 31/12/2026, em um trabalho com duas tentativas, levado até o merge, a primeira falha no provedor do modelo, comparando o painel 0.1.0 com a CLI. O caso já terminou; o relato final da 1.4.0 vale mais que este resumo. Painel e CLI concordaram. **Nada disto muda a 1.4.0.**

| O que se viu | O que falta | Onde entra |
| --- | --- | --- |
| O painel diz só "terminou, sem prova"; a CLI diz que a tentativa parou sem entregar | Mostrar o que a resposta já traz | P4, UX-06 |
| Só a CLI mostra modelo e agente de cada tentativa, a operação de cada lacuna de autoria e a PR candidata | O mesmo | P4, UX-06 |
| Só a CLI mostra worktree, branch e título da issue | O mesmo. O título é texto de terceiro: aparece como texto | P1, UX-02, para a pessoa reconhecer o trabalho |
| `not_proven`, `not_tracked_yet` e os nomes dos eventos aparecem em inglês | Traduzir, com o código ao lado (D-PN-10). Um teste compara os códigos que o SAWE declara com os que o painel traduz | P1, porque é pequeno e independente |
| **Nem o painel nem o contexto dizem por que a tentativa falhou** (HTTP 410 do provedor) | Falta no contrato, e não só no painel. Conferir se a plataforma informa o motivo ao SAWE. Se informa, levá-lo como relato dela, e não como causa provada; se não, dizer "motivo não informado" | Fora da P3-c ([§4](especificacao-etapas.md#4-duas-lacunas-vizinhas)): falta ver o que o Orca responde de uma tentativa assim. Até lá, "motivo não informado" |
| Associar com um clique o trabalho pendente do perfil funcionou bem | Conservar | P1, UX-02 |
| O OpenCode do coordenador negava a `sawe` e a skill, e isso só apareceu na hora de usar | O SAWE não lê nem gera permissões da plataforma (SEP-0006), e o painel não o detectaria: ele chama a `sawe` por outro caminho. O que cabe é um passo de conferência: o próprio agente chama `host.whoami@1` ao começar, antes de precisar | P1, no roteiro de configuração da UX-01 |
| **Ao passar do workspace do coordenador para o do worker, o painel pareceu ter perdido o acompanhamento.** Ele estava certo: a associação é por workspace | Em um workspace sem associação, dizer isso, e que as outras continuam guardadas, com o nome do trabalho anterior e um caminho até ele. Se uma operação pendente traz o worktree deste workspace, sugerir o trabalho dela, com confirmação | P1, UX-02. É o primeiro caso de aceite: coordenador, worker e volta |
| Quem acompanha um trabalho passa por mais de um workspace | Os trabalhos escolhidos continuam à vista, qualquer que seja o workspace em foco | P2, UX-03 e UX-04 |
| Ao voltar ao primeiro workspace, o painel fica vazio até a leitura nova chegar, porque guarda só a última leitura do workspace atual | Guardar em memória a última leitura de cada contexto, com limite de quantidade, e mostrá-la com a hora enquanto a nova não chega. Continua sem gravar em disco (D-PN-9) e sem mostrar a leitura de outro contexto | P2, UX-03 |
| O painel pergunta ao Orca por um só workspace ativo. A prova confirmou: com duas janelas em workspaces diferentes, as duas recebem o da primeira ([OR-9](roteiro-orca.md#resultados)) | Mostrar sempre o nome do workspace lido e declarar o limite. Quem usa duas janelas acompanha pela visão de vários trabalhos | P1, D-P1-8; P2, D-P2-15 |
| Um workspace sem associação não oferece os trabalhos já associados em outros | Oferecê-los na escolha, marcados com o workspace de origem. A pessoa confirma | P1, UX-02 |
| A segunda tentativa provou o efeito, mas não valia pela primeira. O contexto traz `not_superseded_by`; o painel pede só "uma pessoa" | Dizer que a outra tentativa provou o efeito e por que ela não supera esta, com o código ao lado (D-PN-10). O painel não decide a superação: só mostra o que o SAWE concluiu | P4, UX-06 |
| O painel não mostra a PR que entrega a issue, a etapa pendente, `required_checks` nem o HEAD avaliado | Mostrá-los, com o HEAD ao lado das checagens a que se refere. O que não foi lido aparece como desconhecido | P4, UX-06 |
| O painel não percebe o merge sozinho: mostra a leitura antiga até alguém escolher Atualizar ou trocar de workspace | Atualizar por sinal, e sempre dizer a hora da leitura. Um merge feito fora do Orca pode não dar sinal nenhum: a especificação diz o que acontece nesse caso, sem prometer tempo real | P2, UX-03 |
| Depois do merge em `develop`, a CLI diz que a issue continua aberta, e o painel não | Mostrar, junto de "acabou", que a issue continua aberta, e por quê | P4, UX-06 |
| A operação que sai da resposta por tamanho aparece só como "Mais 1 terminada", sem dizer que é a revisão | Dizer a etapa de cada operação omitida, ou dar o caminho para ler a operação inteira. A resposta traz o ID, e `workflow.operation@1` diz o resto sem ir ao GitHub: nada falta no contrato | P4, UX-06 |
| `sawe CAPACIDADE` sem o JSON espera a entrada padrão em silêncio, e parece travada | Em um terminal, ela já recusa na hora e diz o que falta (CTK 0.3.0). O silêncio vem de uma entrada que não é terminal e fica aberta sem dados, como a do shell de um agente. A skill passa a dizer: o JSON sempre como argumento, com `</dev/null`. Um aviso em `stderr` depois de alguns segundos caberia ao CTK, fora do escopo | P3-b, na skill |

**Defeito achado na candidata da 1.4.0.** Se o worker faz outro commit depois do `implementation-report`, a segunda tentativa não supera a primeira. A correção é da 1.4.0, e não da 1.5. Foi corrigido na [#203](https://github.com/A11yDevs/sawe/pull/203), com uma nova candidata. Os casos de aceite da P4 sobre superação são escritos sobre o comportamento corrigido.

**Defeito achado na 1.4.0 publicada.** Se a pasta `domains` da configuração é um link e há nela um domínio de antes da 1.4.0, o `sawe-setup` apaga a pasta desse domínio no lugar para onde o link aponta, com o que houver nela. A cópia de segurança é feita antes. Foi reproduzido com a wheel publicada, em pasta temporária. Por decisão do mantenedor, em 31/12/2026, a correção sai com a 1.5.0, sem uma 1.4.1. Ela está na P3-b (D-IE-10), [#207](https://github.com/A11yDevs/sawe/pull/207). As notas da 1.5.0 precisam dizê-la; as da 1.4.0 não mudam.

**O que mais as notas da 1.5.0 precisam dizer:** como voltar para a 1.4.0 depois de ligar o planejamento (D-IE-9).

A ordem dos lotes não muda. As linhas da P1 e da P4 entram como casos de aceite nas especificações delas.
