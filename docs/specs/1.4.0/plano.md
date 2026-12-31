# 1.4.0: parecer, inventário e plano

**Data:** 30/12/2026. **Destinatário:** mantenedor. **Base:** `main@4e05609`, tag `v1.3.0` em `8d95060`, CTK 0.3.0.
**Estado:** em vigor desde 30/12/2026, com a ratificação da [SEP-0006](../../architecture/sep/sep-0006-delimitacao-de-responsabilidade.md) e da emenda da SEP-0005, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188).

## 1. Parecer

**Recomendo seguir com o corte.** A base está íntegra: depois da tag só entrou documentação, o CI de `main` está verde e não há PR aberta. O contrato por nome da 1.3.0 já é quase o que a 1.4.0 precisa. Faltam quatro coisas:

1. **Só um agente do OpenCode é reconhecido.** Qualquer outro cliente recebe `UNKNOWN_CAPABILITY`. É o que mais limita o uso, e a mudança é pequena.
2. **O exemplo sem Orca não registra trabalho feito por fora.** Ele só acompanha o que o próprio SAWE executou. Sem despacho, precisa de `register`.
3. **As razões se perdem no caminho.** Por nome, `workflow.context@1` chega sem o `why` de lacunas, fontes e achados, que a skill e o painel precisam mostrar.
4. **Uma operação que terminou sem prova prende o trabalho.** Hoje só `operation close` a solta. Sem ele, vale a regra da D-SEP6-10, já aprovada, com quatro condições (§4.1).

Um achado confirma o corte: no domínio de software, `workflow.check@1` só responde com uma autorização de despacho, que a interface por nome nunca recebe. Ele já nasceu sem uso.

## 2. O que foi provado

Protótipos descartáveis, com OPA real e com Orca e GitHub simulados. Nenhum efeito real.

| Pergunta | Resultado |
| --- | --- |
| Um consumidor sem OpenCode, com `sawe_orca` e `sawe_dev` bloqueados, consulta e registra? | Sim, no exemplo documental: trabalho feito por outro programa foi registrado, acompanhado e provado |
| Sem `--mode execute`, sem a capacidade, com nome desconhecido ou sem nome? | Recusado, e nenhum arquivo foi escrito |
| Repetir um registro, ou acompanhar a mesma operação em quatro processos ao mesmo tempo? | Um só registro; um processo conclui e três são recusados |
| O executor diz que terminou, mas não há o artefato? | Não conclui: `worker_completed`, objetivo `unmet` |
| O mesmo no domínio de software? | `register`, `associate`, `reconcile` e `track` passaram com consumidor declarado |
| A observação sobrevive sem os módulos operacionais? | Sim. Sem eles saem 5.065 de 19.968 linhas de `src/` (25%). Dos 101 módulos de teste, 48 ainda carregam: 2.254 testes passaram, 18 falharam e 4 deram erro. Na maior parte, são os do `operation close`, que sai |
| Uma tentativa sem prova impede registrar e acompanhar a seguinte? | Não. No exemplo documental, a segunda foi registrada, acompanhada e provada com a primeira aberta. No domínio de software, a leitura do código diz o mesmo; o teste é da E1-b |
| A superação por evidência solta o trabalho, e só quando deve? | Sim, no exemplo documental: um caso supera e 18 variações, com um fato mudado por vez, não superam. A primeira ficou como estava no journal. **Não ficou provado** que a ordem vem da execução, nem que a conformidade independente continua segurando: nisso o protótipo está errado (§4.1). No domínio de software, falta fazer |

O [protótipo do consumidor](prototipo-consumidor.patch) aplica sobre a base. O do corte não foi guardado aqui: serve só para a medida. A suíte inteira não foi rodada sobre nenhum dos dois.

**Dependência que o corte revelou:** a composição escolhe o domínio pelas capacidades **executáveis** que ele declara. Sem executor, nenhum perfil de software é atendido. O domínio precisa passar a ser escolhido pelo nome, o que muda o `domain.json` instalado.

## 3. Inventário do legado

Impacto geral: quem usa a 1.3.0 precisa trocar perfil, política, `domain.json`, regras do OpenCode e a skill. O journal não muda de formato.

| O que sai | Onde está | Quem depende | O que fica no lugar |
| --- | --- | --- | --- |
| `sawe-role` e o reconhecimento de sessão do OpenCode | `role.py`, `role_cli.py`, `caller.py`, entrada no `pyproject.toml`, `coordinator-sawe.json`, [papel-por-nome](https://github.com/A11yDevs/sawe/blob/v1.3.0/docs/architecture/papel-por-nome.md) | Regras do agente que coordena; a skill | Consumidor declarado no perfil |
| Despacho: `sawe dispatch`, `worker dispatch`, `step --live` | `dispatch_pilot.py`, `preflight.py`, executores do `adapter.py`, `guided.py` | A #103; os roteiros em `sep-0004/*.py` | O coordenador despacha pela plataforma e chama `workflow.register@1` |
| Permissões de worker | `permissions/`, com o hook | Worktrees com regras geradas | Regras da plataforma |
| Publicação de parecer | `publishing.py`, `review_transport.py`, `review_pilot.py` | Roteiros de parecer | O agente publica, e o SAWE verifica |
| Grants | `grants.py`, `authorization.py`, `effective.py`; as checagens `authorization` e `permissions` da conformidade | Só o que sai acima | Nada. O requisito do vínculo fica para o futuro (D-SEP5-14) |
| Encerrar e recuperar | `operation close` e `recover`; `recovery.py` e `unanswered.py` do host | Tentativas incertas do próprio SAWE, que deixam de existir | Superação por evidência; o resto fica fechado |
| Gramática de comandos | Parser de `cli.py`, [superfície 1.x](../../architecture/public-surface.md), `surface-1.json` | README, skill, muitos testes | `NOME@VERSÃO`, com ajuda e diagnóstico sem perfil |
| `workflow.check@1` e `workflow.propose@1` | `capabilities.py`, `guard.rego` | O primeiro julga despacho; o segundo prepara o `--live` e a `sawe` padrão nem o serve | `workflow.plan@1` e `workflow.context@1` |

**Fica:** journal e o seu modelo formal, máquinas, mediação, CLIPS, PDDL, a política do consumidor em Rego, contratos de efeito, qualificação, e a leitura de GitHub, ACP, Orca e transcrições. O protocolo de tentativas do kernel fica como biblioteca, porque o journal e o modelo TLA+ dependem dele; nenhuma entrada pública o usa.

**Testes.** Dos 53 módulos que importam o que sai, parte só testa o que sai (permissões, grants, publicação, roteiros). Outra parte guarda oráculos do domínio e só empresta ferramentas: `test_review_receipt`, `test_clips_*`, `test_pr20_*`, `test_reconciliation`, `test_exclusivity`, `test_boundaries*`. **Esses são portados, e não apagados.** Cada PR lista o destino de cada módulo que tocar.

**Consequência para a [#103](https://github.com/A11yDevs/sawe/issues/103).** O critério dela pede um ciclo guiado com despachos pelo SAWE. Depois do corte, isso só pode ser feito com a 1.3.0. Ela continua aberta, com os critérios como estão. Se você ainda quiser essa evidência, ela precisa vir antes de adotar a 1.4.0.

## 4. PRs

Uma de cada vez, nesta ordem, cada uma com especificação e prompt. Cada especificação é escrita quando chega a vez dela, com o que a anterior mostrou; as que existem estão ligadas na tabela.

| PR | Responsabilidade | Depende de | Pronta quando |
| --- | --- | --- | --- |
| E0 | SEP-0006, emenda, este plano, prova da API do Orca | — | Você mescla |
| E1-a | [Consumidor declarado](especificacao-consumidor.md): consulta e registro sem OpenCode; `sawe-role` sai; exemplo documental registra; razões voltam | E0 | Oráculos da especificação |
| E1-b | [Superação por evidência](especificacao-superacao.md), no kernel e nos dois domínios | E1-a | As tabelas do §4.1 nos dois domínios |
| E1-c | [Corte da execução](especificacao-corte.md): despacho, permissões, publicação, grants, recuperação; domínio escolhido pelo nome | E1-b | Nenhum caminho do pacote inicia worker ou escreve no GitHub; oráculos portados; `authorization` e `permissions` saem de perfis, políticas e `held`, e uma observação antiga que as tenha não segura nada por elas |
| E1-d | [Uma só gramática](especificacao-gramatica.md): comandos antigos saem; ajuda e diagnóstico; `surface-2`; skill, README e `current.md` | E1-c | Cada comando antigo responde erro com a ajuda nova, sem efeito |
| E2 | [Painel do Orca](especificacao-painel.md), em outro repositório. **Obrigatória** desde 31/12/2026 | E1-d e o repositório; a prova da API já passou, com ressalva | Requisitos PN da especificação, e o painel visto em um workspace real |
| E2-e | [Pacote e configuração inicial](especificacao-pacote.md): instalador e `sawe-setup`. Pedida pelo mantenedor em 31/12/2026, no aceite do painel | E1-d | IN-01 a IN-11, e a instalação vista em um Mac |
| E3 | Candidata, [caso real](piloto.md), relato, notas e release | E1-d, E2 e E2-e | R6-06 e R6-07 |

A E2 bloqueia a E3: a 1.4.0 não sai sem o painel, por decisão do mantenedor em 31/12/2026. O primeiro lote dela pode correr junto com a E1-d. Usar o SAWE continua sem exigir o painel. Entre a E1-a e a E1-d, `main` teve as duas gramáticas, e nenhuma release saiu nesse intervalo; desde a [#195](https://github.com/A11yDevs/sawe/pull/195), só há os nomes.

### 4.1 O recorte da E1-b

A [especificação](especificacao-superacao.md) detalha este recorte e vale mais que ele.

Uma função no kernel responde **se a falta de prova de uma operação foi superada, e por qual**. Ela entra só onde hoje se calcula `operation_outcome_unproven`. A operação superada **não sai** da lista: `held` continua a julgar a conformidade dela, e o contexto, o CLIPS e a base do plano a recebem com a resposta da superação. A função reaproveita `managed.admitted`, para o fim da primeira, e a observação que `track` já grava, para a prova da outra. Nada novo no journal, nenhum comando.

| Condição do mantenedor | Oráculo |
| --- | --- |
| 1. Sem bloqueio circular | Com uma tentativa sem prova, ou de fim desconhecido, `workflow.register@1` e `workflow.track@1` da seguinte respondem `ok`, nos dois domínios. A de fim desconhecido continua segurando (AJ-07) |
| 2. Evidência suficiente | Supera só com tudo junto: outra operação, posterior pela tabela abaixo, `committed`, `proven`, entrega confirmada, a revisão entregue igual à que valia; mesmo perfil, unidade, alvo e finalidade; contrato e versão comparáveis; todos os efeitos pedidos à primeira; e o domínio diz que o pedido a cobre. Em software, os achados da correção contêm os da primeira, e a associação entre issue e PR está verificada. Cada item, retirado ou desconhecido, derruba a superação (AJ-04, AJ-09) |
| 3. Sem reescrita | Linhas e eventos da primeira idênticos antes e depois. `workflow.context@1` a mostra inconclusiva, com as violações e com `superseded_by` |
| 4. Fim desconhecido | `submitted`, `intended`, `uncertain`, worker `unknown` ou `running`, fonte não lida, chamada não identificada ou resposta de outra coisa: nunca supera (AJ-07) |

**Posterior.** `created_at` diz quando a operação foi registrada, e não quando foi executada. Ele não ordena nada aqui. "A" é a tentativa sem prova; "B", a que provou.

| O que a evidência diz | Supera? |
| --- | --- |
| B entregou antes de A começar, mesmo que registrada depois | Não |
| O fim de A já estava gravado quando B começou | Sim, se o resto da condição 2 vale |
| As duas podem ter se sobreposto: B entregou depois de A começar, e a prova de B foi julgada com o fim de A já sabido e com a revisão entregue ainda vigente | Sim, se o resto vale |
| Sobreposição sem um desses fatos; datas ausentes, só declaradas, ou mais próximas que a margem entre os relógios | Não |

O início vem do executor, e a entrega, de onde foi publicada. Em software, os dois já são lidos: o despacho no Orca e a publicação no GitHub. No exemplo documental, o recibo da execução passou a ter as datas na E1-b, e sem elas não há superação (AJ-08).

**Conformidade independente.**

| Caso | Resultado |
| --- | --- |
| A foi superada e tem outra checagem violada ou desconhecida | A retenção dessa checagem fica, nas transições que a política diz (AJ-05) |
| A política declara que aquela checagem se resolve pela da substituta, e a de B está `satisfied` | Só essa retenção sai. A violação de A continua no histórico (AJ-06) |
| A política não diz nada, ou a checagem de B é desconhecida | Segura |
| A evidência de B é contradita depois: publicação editada, retirada ou contestada | A superação cai, e a falta de prova volta a segurar |

A declaração da segunda linha é nova na política de conformidade do perfil; a especificação da E1-b fixa a forma. Ela é necessária: hoje a política nunca aceita a violação de `profile`, e sem `operation close` essa retenção não teria saída, mesmo com a revisão refeita como devia.

Consulta, guardas, CLIPS e base do plano, sobre a mesma leitura, têm de dar a mesma resposta (AJ-10). O CLIPS ficou de fora: nenhuma regra dele calcula essa falta de prova, e não há resposta a comparar ([especificação, §5](especificacao-superacao.md#5-oráculo)). O journal é lido a mais só quando há uma tentativa sem prova, para não mudar as ordens que os testes do kernel enumeram. A E1-b confere o que `Kernel.tla` e `Mediation.tla` descrevem, mesmo sem mudar os arquivos; o modelo só cresce se o sentido mudar.

**Mutações da E1-b:** ordenar por `created_at` (AJ-08); não conferir a cobertura (AJ-09); tirar a operação superada de `held` (AJ-05); aceitar a checagem de B sem declaração (AJ-05); superar com fim desconhecido (AJ-07); usar a superação só na consulta (AJ-10).

**O protótipo não serve de base.** O [anexo](prototipo-consumidor.patch) ordena por `created_at` e tira a operação superada de todos os cálculos, inclusive de `held`. São os dois defeitos que esta seção proíbe. Ele provou só que a primeira tentativa não impede a segunda, e que a falta de prova pode ser solta sem reescrever o journal.

## 5. Critérios de saída

| ID | Onde se cumpre | Evidência |
| --- | --- | --- |
| R6-01 | E0 | Merge, índice, roadmap e #170 atualizados |
| R6-02 | E1-a, E1-c, E1-d | Inventário acima conferido contra a wheel; negativas dos caminhos retirados; notas com as quebras |
| R6-03 | E1-a | Cliente sem Orca nem OpenCode, em processo separado, sobre a wheel |
| R6-04 | E1-a a E1-c | Oráculos e mutações: retirar a validação, a revisão, a proteção contra repetição ou a distinção entre fim e efeito tem de ser detectado |
| R6-05 | E0 e E2 | [Resultado da prova](plugin-orca.md#resultado); [aceite do painel](especificacao-painel.md#7-aceite-no-orca) |
| R6-06 | E3 | Relato do caso real, com o que não foi observado dito como tal |
| R6-07 | E3 | Gates, wheel qualificada com SHA-256, CTK fixado, [aceite do painel](especificacao-painel.md#7-aceite-no-orca) refeito com essa wheel e com as versões registradas, corte abaixo seguido, com o destino de cada pendência (AJ-01 a AJ-03) |

Gates de cada PR: os do [AGENTS.md](../../../AGENTS.md#gates). TLC quando `Kernel.tla`, `Mediation.tla` ou o que eles descrevem mudar. Goldens não mudam sem decisão. Os IDs AJ são os oráculos da revisão da PR 188: AJ-01 a 03 no §6, AJ-04 a 10 no §4.1, AJ-11 a 16 na [especificação da E1-a](especificacao-consumidor.md#4-oráculo).

## 6. O corte na sua máquina

Só na E3, e feito por você. O roteiro pronto vem com a candidata; os passos são estes:

1. **Com a 1.3.0:** listar o que está pendente com `sawe status` e acompanhar cada operação. Encerrar ou recuperar o que for possível, com as autorizações de hoje. Anotar o que ficar incerto, sem inventar conclusão.
2. Retirar dos worktrees as regras que o SAWE gerou e deixar vencer ou guardar fora de uso as autorizações abertas. A 1.4.0 não lê nenhuma.
3. Guardar uma cópia consistente do journal e a wheel da 1.3.0, para consulta. A cópia não desfaz efeito externo.
4. Classificar cada pendência que sobrou: qual trabalho e quais recursos (worktree, branch, PR) o efeito dela ainda pode alcançar.
5. Instalar a 1.4.0 com perfil, domínio e política novos. O [`sawe-setup`](especificacao-pacote.md) faz isso, com cópia de segurança, e para se houver pendência, a não ser que você diga, de cada uma, que ela fica aberta. O domínio `acessilia-orca` passa a se chamar `software-development`, na pasta, no `domain.json` e no perfil; do perfil saem `requires`, `permission_sets`, `contracts`, `authorization` e `permissions`. Depois, conforme o caso:

| O que sobrou | O que fazer |
| --- | --- |
| Nada incerto | O mesmo journal continua |
| Algo incerto, com trabalho e recursos conhecidos | **O escopo afetado não adota a 1.4.0 até ser reconciliado** (AJ-01). Os outros trabalhos podem seguir com o mesmo journal, onde a pendência continua aberta e segura o dela (D-IN-10). Um journal novo, em outra pasta de estado, serve só a trabalhos e recursos comprovadamente independentes, e você anota quais são e quais ficam de fora (AJ-02) |
| Algo cuja abrangência não se conhece | Não presumir independência: adiar o corte do que ela pode alcançar, ou o corte todo (AJ-03) |

6. Usar uma só versão por journal dali em diante.

**Não haver registro no journal novo não prova que não há efeito antigo.** O journal antigo e as tentativas dele não são apagados nem reclassificados. A 1.4.0 não conhece o que ficou no antigo: quem respeita a restrição são você e o coordenador, com a anotação do passo 5. O piloto fica fora do escopo afetado.

## 7. Riscos

| Risco | Medida |
| --- | --- |
| Perder oráculos do domínio ao apagar testes do legado | Destino por módulo em cada PR; mutações focais rodadas na revisão |
| O journal novo esconder um impedimento antigo | O §6: adiar o que for afetado ou desconhecido. Ignorar uma pendência na classificação é o erro a procurar na revisão do roteiro da E3 |
| Uma violação metodológica antiga segurar para sempre | A política declara o que a resolve (§4.1). O que ela não declarar segura, e a decisão é sua |
| O consumidor declarado ser lido como prova de identidade | `assurance: declared` em cada resposta de `whoami` e no registro; nada sensível oferecido |
| A E2 atrasar a release, por depender do Orca | O primeiro lote mede no Orca real antes do resto. Se ela não puder terminar, o mantenedor decide de novo |
| Uma operação sem prova e sem substituta prender o caso real | O contexto continua legível; o piloto para, registra e você decide. É o primeiro candidato à C3b |
| A E1-d mexer em muitos testes que usam a gramática antiga | Só a entrada muda; um auxiliar de teste traduz o pedido, e as asserções ficam |
| `register` no domínio de software depender do Orca | Dito na skill. Um despacho que o Orca não conhece não é registrado; o contrato genérico é provado no exemplo documental |

## 8. Atualização prevista da #170

Depois do merge, e com o seu aval, o corpo da issue passa a dizer:

- **Andamento:** marcar C2, primeira parte da C3a, C3g e release 1.3.0 como concluídas, com as PRs. Trocar "com o isolamento dos agentes: retirada do `sawe-role` (RC-14) e C3b" por "retirada do `sawe-role` pela SEP-0006, na 1.4.0" e "C3b, sem release".
- **1.4.0:** a tabela do §4 como lista de tarefas, com link para este plano.
- **Fora:** C3b, C4, C5 e C6, cada uma à espera de um caso concreto.
