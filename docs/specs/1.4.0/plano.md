# 1.4.0: parecer, inventário e plano

**Data:** 30/12/2026. **Destinatário:** mantenedor. **Base:** `main@4e05609`, tag `v1.3.0` em `8d95060`, CTK 0.3.0.
**Estado:** proposto. Vale com a ratificação da [SEP-0006](../../architecture/sep/sep-0006-delimitacao-de-responsabilidade.md) e da emenda da SEP-0005, no merge da PR que os traz. Antes disso, nenhuma refatoração começa.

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
| A superação por evidência solta o trabalho, e só quando deve? | Sim, no exemplo documental: um caso supera e 18 variações, com um fato mudado por vez, não superam. A primeira ficou como estava no journal. No domínio de software, falta fazer |

O [protótipo do consumidor](prototipo-consumidor.patch) aplica sobre a base. O do corte não foi guardado aqui: serve só para a medida. A suíte inteira não foi rodada sobre nenhum dos dois.

**Dependência que o corte revelou:** a composição escolhe o domínio pelas capacidades **executáveis** que ele declara. Sem executor, nenhum perfil de software é atendido. O domínio precisa passar a ser escolhido pelo nome, o que muda o `domain.json` instalado.

## 3. Inventário do legado

Impacto geral: quem usa a 1.3.0 precisa trocar perfil, política, `domain.json`, regras do OpenCode e a skill. O journal não muda de formato.

| O que sai | Onde está | Quem depende | O que fica no lugar |
| --- | --- | --- | --- |
| `sawe-role` e o reconhecimento de sessão do OpenCode | `role.py`, `role_cli.py`, `caller.py`, entrada no `pyproject.toml`, `coordinator-sawe.json`, [papel-por-nome](../../architecture/papel-por-nome.md) | Regras do agente que coordena; a skill | Consumidor declarado no perfil |
| Despacho: `sawe dispatch`, `worker dispatch`, `step --live` | `dispatch_pilot.py`, `preflight.py`, executores do `adapter.py`, `guided.py` | A #103; os roteiros em `sep-0004/*.py` | O coordenador despacha pela plataforma e chama `workflow.register@1` |
| Permissões de worker | `permissions/`, com o hook | Worktrees com regras geradas | Regras da plataforma |
| Publicação de parecer | `publishing.py`, `review_transport.py`, `review_pilot.py` | Roteiros de parecer | O agente publica, e o SAWE verifica |
| Grants | `grants.py`, `authorization.py`, `effective.py`; a checagem `authorization` da conformidade | Só o que sai acima | Nada. O requisito do vínculo fica para o futuro (D-SEP5-14) |
| Encerrar e recuperar | `operation close` e `recover`; `recovery.py` e `unanswered.py` do host | Tentativas incertas do próprio SAWE, que deixam de existir | Superação por evidência; o resto fica fechado |
| Gramática de comandos | Parser de `cli.py`, [superfície 1.x](../../architecture/public-surface.md), `surface-1.json` | README, skill, muitos testes | `NOME@VERSÃO`, com ajuda e diagnóstico sem perfil |
| `workflow.check@1` e `workflow.propose@1` | `capabilities.py`, `guard.rego` | O primeiro julga despacho; o segundo prepara o `--live` e a `sawe` padrão nem o serve | `workflow.plan@1` e `workflow.context@1` |

**Fica:** journal e o seu modelo formal, máquinas, mediação, CLIPS, PDDL, a política do consumidor em Rego, contratos de efeito, qualificação, e a leitura de GitHub, ACP, Orca e transcrições. O protocolo de tentativas do kernel fica como biblioteca, porque o journal e o modelo TLA+ dependem dele; nenhuma entrada pública o usa.

**Testes.** Dos 53 módulos que importam o que sai, parte só testa o que sai (permissões, grants, publicação, roteiros). Outra parte guarda oráculos do domínio e só empresta ferramentas: `test_review_receipt`, `test_clips_*`, `test_pr20_*`, `test_reconciliation`, `test_exclusivity`, `test_boundaries*`. **Esses são portados, e não apagados.** Cada PR lista o destino de cada módulo que tocar.

**Consequência para a [#103](https://github.com/A11yDevs/sawe/issues/103).** O critério dela pede um ciclo guiado com despachos pelo SAWE. Depois do corte, isso só pode ser feito com a 1.3.0. Ela continua aberta, com os critérios como estão. Se você ainda quiser essa evidência, ela precisa vir antes de adotar a 1.4.0.

## 4. PRs

Uma de cada vez, nesta ordem, cada uma com especificação e prompt. Só a primeira está especificada: as outras dependem do que ela mostrar.

| PR | Responsabilidade | Depende de | Pronta quando |
| --- | --- | --- | --- |
| E0 | SEP-0006, emenda, este plano, prova da API do Orca | — | Você mescla |
| E1-a | [Consumidor declarado](especificacao-consumidor.md): consulta e registro sem OpenCode; `sawe-role` sai; exemplo documental registra; razões voltam | E0 | Oráculos da especificação |
| E1-b | Superação por evidência, no kernel e nos dois domínios | E1-a | A tabela do §4.1 nos dois domínios |
| E1-c | Corte da execução: despacho, permissões, publicação, grants, recuperação; domínio escolhido pelo nome | E1-b | Nenhum caminho do pacote inicia worker ou escreve no GitHub; oráculos portados |
| E1-d | Uma só gramática: comandos antigos saem; ajuda e diagnóstico; `surface-2`; skill, README e `current.md` | E1-c | Cada comando antigo responde erro com a ajuda nova, sem efeito |
| E2 | Painel do Orca, em outro repositório | E1-a e o repositório; a prova já passou, com ressalva | [Plano do plugin](plugin-orca.md) |
| E3 | Candidata, [caso real](piloto.md), relato, notas e release | E1-d | R6-06 e R6-07 |

E2 não bloqueia nenhuma outra. Entre a E1-a e a E1-d, `main` tem as duas gramáticas; nenhuma release sai nesse intervalo.

### 4.1 O recorte da E1-b

Uma função pura no kernel, usada pelos dois domínios onde hoje se calcula `operation_outcome_unproven`. Ela reaproveita `managed.admitted`, para o fim da primeira, e a observação que `track` já grava, para a prova da outra. Nada novo no journal, nenhum comando. O protótipo está no [mesmo anexo](prototipo-consumidor.patch).

| Condição do mantenedor | Oráculo |
| --- | --- |
| 1. Sem bloqueio circular | Com uma tentativa sem prova, `workflow.register@1` e `workflow.track@1` da seguinte respondem `ok`, nos dois domínios. Com a primeira de fim desconhecido também, mas ela continua segurando |
| 2. Evidência suficiente | Supera só com tudo junto: posterior, `committed`, `proven`, entrega confirmada, a revisão entregue igual à que valia, mesmo perfil, unidade, alvo e finalidade, todos os efeitos pedidos à primeira, e o domínio diz que o pedido a cobre. Em software, os achados da correção contêm os da primeira. Cada item, retirado ou desconhecido, derruba a superação |
| 3. Sem reescrita | Linhas e eventos da primeira idênticos antes e depois. `workflow.context@1` a mostra com `superseded_by` |
| 4. Fim desconhecido | `submitted`, `intended`, `uncertain`, worker `unknown` ou `running`, fonte não lida, chamada não identificada ou resposta de outra coisa: nunca supera |

A regra precisa valer também para o `held` da conformidade, a base do plano em shadow e os fatos do CLIPS, com a mesma resposta em todos. O journal é lido uma vez a mais só quando há uma tentativa sem prova, para não mudar as ordens que os testes do kernel enumeram. TLC só se `Kernel.tla` ou `Mediation.tla` mudar, e a proposta não os muda.

## 5. Critérios de saída

| ID | Onde se cumpre | Evidência |
| --- | --- | --- |
| R6-01 | E0 | Merge, índice, roadmap e #170 atualizados |
| R6-02 | E1-a, E1-c, E1-d | Inventário acima conferido contra a wheel; negativas dos caminhos retirados; notas com as quebras |
| R6-03 | E1-a | Cliente sem Orca nem OpenCode, em processo separado, sobre a wheel |
| R6-04 | E1-a a E1-c | Oráculos e mutações: retirar a validação, a revisão, a proteção contra repetição ou a distinção entre fim e efeito tem de ser detectado |
| R6-05 | E0 e E2 | [Resultado da prova](plugin-orca.md#resultado); painel testado ou adiamento registrado |
| R6-06 | E3 | Relato do caso real, com o que não foi observado dito como tal |
| R6-07 | E3 | Gates, wheel qualificada com SHA-256, CTK fixado, corte abaixo seguido |

Gates de cada PR: os do [AGENTS.md](../../../AGENTS.md#gates). TLC quando `Kernel.tla`, `Mediation.tla` ou o que eles descrevem mudar. Goldens não mudam sem decisão.

## 6. O corte na sua máquina

Só na E3, e feito por você. O roteiro pronto vem com a candidata; os passos são estes:

1. **Com a 1.3.0:** listar o que está pendente com `sawe status` e acompanhar cada operação. Encerrar ou recuperar o que for possível, com as autorizações de hoje. Anotar o que ficar incerto, sem inventar conclusão.
2. Retirar dos worktrees as regras que o SAWE gerou e deixar vencer ou guardar fora de uso as autorizações abertas. A 1.4.0 não lê nenhuma.
3. Guardar uma cópia consistente do journal e a wheel da 1.3.0, para consulta. A cópia não desfaz efeito externo.
4. Instalar a 1.4.0 com perfil, domínio e política novos. Sem pendências, o mesmo journal pode continuar. Com pendências incertas, começar um journal limpo em outra pasta de estado, sem apagar o antigo.
5. Usar uma só versão por journal dali em diante.

## 7. Riscos

| Risco | Medida |
| --- | --- |
| Perder oráculos do domínio ao apagar testes do legado | Destino por módulo em cada PR; mutações focais rodadas na revisão |
| O consumidor declarado ser lido como prova de identidade | `assurance: declared` em cada resposta de `whoami` e no registro; nada sensível oferecido |
| Uma operação sem prova e sem substituta prender o caso real | O contexto continua legível; o piloto para, registra e você decide. É o primeiro candidato à C3b |
| A E1-d mexer em muitos testes que usam a gramática antiga | Só a entrada muda; um auxiliar de teste traduz o pedido, e as asserções ficam |
| `register` no domínio de software depender do Orca | Dito na skill. Um despacho que o Orca não conhece não é registrado; o contrato genérico é provado no exemplo documental |

## 8. Atualização prevista da #170

Depois do merge, e com o seu aval, o corpo da issue passa a dizer:

- **Andamento:** marcar C2, primeira parte da C3a, C3g e release 1.3.0 como concluídas, com as PRs. Trocar "com o isolamento dos agentes: retirada do `sawe-role` (RC-14) e C3b" por "retirada do `sawe-role` pela SEP-0006, na 1.4.0" e "C3b, sem release".
- **1.4.0:** a tabela do §4 como lista de tarefas, com link para este plano.
- **Fora:** C3b, C4, C5 e C6, cada uma à espera de um caso concreto.
