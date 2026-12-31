# E1-c: o corte da execução

**Estado:** autorizada pelo mantenedor em 31/12/2026, depois do merge da [#190](https://github.com/A11yDevs/sawe/pull/190). As decisões D-CE abaixo são propostas, e o merge da PR que as implementa as ratifica. **Base:** `main@8f89949`. **Anexo:** [prompt](prompt-corte.md).

## 1. O problema

A [SEP-0006](../../architecture/sep/sep-0006-delimitacao-de-responsabilidade.md) limita o SAWE a observar, registrar e verificar. O pacote ainda despacha workers, gera permissões, publica pareceres, lê autorizações e encerra tentativas. Tudo isso sai aqui.

Duas lacunas da E1-b, achadas ao compará-la com a SEP, entram junto.

**O que se conferiu em `main@8f89949`, com Orca e GitHub simulados:**

| Pergunta | Resultado |
| --- | --- |
| Uma review **dispensada** no GitHub (`DISMISSED`) ainda sustenta a superação? | **Sim.** A SEP pede que não: evidência contestada a derruba |
| Depois do corte, uma operação de software com contrato pode ser provada? | **Não.** Só a chamada com que o próprio SAWE publica a prova. O mesmo parecer, publicado pelo worker, fica `worker_completed` e `unproven` para sempre |
| Tirar o contrato do perfil resolve as operações antigas que o têm? | Não. Elas continuam segurando, com `contract_not_compared` |
| Uma observação antiga com `authorization: violated` segura, se só as regras saírem? | Sim: `held` usa todas as checagens gravadas, e não só as que o domínio ainda faz |
| Sem executor, a composição acha o domínio? | Só pelo nome. A busca pelas capacidades executáveis deixa de achar qualquer um |

## 2. Decisões propostas

| ID | Decisão |
| --- | --- |
| D-CE-1 | **Evidência contestada.** Uma review `DISMISSED` não sustenta mais a superação: o domínio responde "não" a `stands`, com `evidence_contradicted`. A conclusão de B não muda, porque a publicação aconteceu. Se a review deixa de estar dispensada, a superação volta |
| D-CE-2 | **Contratos em software.** `workflow.register@1` não cria mais contrato, e um perfil com `operations.contracts` é erro, com o motivo. Um parecer passa a ser provado como os outros trabalhos: pela publicação atribuída ao despacho. Os contratos já gravados continuam avaliados pelo que o journal tem. Eles não são comparados na superação (`contract_not_compared`): quem os tem pendentes os resolve com a 1.3.0, antes do corte ([plano, §6](plano.md#6-o-corte-na-sua-máquina)). Isso encerra a D-SE-7 |
| D-CE-3 | **Checagens.** As de software passam a ser `profile`, `runtime` e `model`; a do exemplo documental, `executor`. `held` e a superação só olham as checagens que o domínio faz, também em observação antiga. Um perfil que ainda cite `authorization` ou `permissions` na conformidade é erro, com o motivo |
| D-CE-4 | **O requisito de skill sai junto.** A única verificação de skill está dentro de `permissions`, e diz que o agente *podia* carregá-la, e não que a carregou. `requires`, nos papéis do perfil, é erro, com o motivo. A SEP chama a skill de requisito metodológico; observá-la de verdade fica para uma decisão futura |
| D-CE-5 | **Domínio pelo nome.** A composição escolhe pelo nome do `domain.json`, e por mais nada. O de software é `software-development`; o do exemplo, `documents-demo`. O `domain.json` passa a `schema_version: 2`: sai `policy`, e `capabilities` vira uma lista de nomes. A versão 1 é erro, que diz o que trocar |
| D-CE-6 | **O que se pede por nome.** Saem `workflow.check@1` e `workflow.propose@1`, que julgavam e preparavam um despacho, e a opção `bindings` de `workflow.plan@1`, que comparava o plano com executores instalados. Um perfil que os liste é erro, com o motivo |
| D-CE-7 | **Comandos.** Saem já nesta PR os que têm efeito externo ou autorização: `dispatch`, `check`, `step`, `operation close`, `operation recover`, os grupos `worker` e `permissions`, o grupo do piloto e a opção `--authorization`. Os outros comandos antigos ficam até a E1-d |
| D-CE-8 | **Acompanhamento.** A máquina `dev.follow` passa à versão 3: sem `recover`, sem `close` e sem os fatos que só eles pediam. Operação antiga, com contrato e sem publicação conhecida, volta a poder ser acompanhada |
| D-CE-9 | **Conselhos.** O contexto não sugere mais `abandon_operation`, que nenhum comando faz. O que solta uma tentativa sem prova é outra que prove o mesmo |
| D-CE-10 | **Exemplo documental.** As ferramentas dele rodam fora do SAWE, e o trabalho é registrado e acompanhado por nome. A exportação deixa de pedir autorização |
| D-CE-11 | **O protocolo de tentativas do kernel fica**, como biblioteca sem entrada pública: o journal e `Kernel.tla` dependem dele. O formato do journal não muda, e tudo o que a 1.3.0 gravou continua legível |

**Sobre a D-CE-1.** Um repositório pode dispensar aprovações antigas a cada commit novo. Aí a causa é uma revisão nova, que a SEP diz não derrubar a superação. O SAWE não lê a causa, e por isso trata toda dispensa como contestação: o erro possível é segurar demais, e nunca soltar demais. A alternativa é ler por que ela foi dispensada, com uma consulta a mais ao GitHub. Recomendo esperar um caso real.

## 3. O que sai e o que fica

| Sai | Onde |
| --- | --- |
| Despacho e o caminho guiado | `sawe_orca/dispatch_pilot.py`, `preflight.py`, executores de `adapter.py`; `sawe/guided.py`, `sawe/planning_binding/`; `worker_start` e o que só ele usa em `orca.py` |
| Permissões de worker | `sawe_orca/permissions/` |
| Publicação | `sawe_orca/publishing.py`, `review_transport.py`, `review_pilot.py`, `antigravity.py`, se só ele a usa |
| Autorizações | `sawe_orca/grants.py`, `sawe/authorization.py`, `sawe/effective.py` |
| Encerrar e recuperar | `sawe_orca/recovery.py`, `unanswered.py`, `sawe/recovery/` |
| Políticas que julgavam a execução | `guard.rego` de cada domínio |

**Fica:** journal, máquinas, mediação, `consumer.rego`, CLIPS, PDDL, contratos de efeito já gravados, reconciliação, qualificação, a leitura de GitHub, ACP, Orca e transcrições, e a leitura dos despachos antigos.

## 4. Requisitos

| ID | Requisito |
| --- | --- |
| CE-01 | Nenhum caminho do pacote inicia worker ou escreve no GitHub. Os programas externos que restam são enumerados, com os argumentos que recebem, e todos só leem |
| CE-02 | Nenhuma entrada lê autorização, e um `pilot.json` presente não muda resposta alguma |
| CE-03 | Observação antiga com `authorization` ou `permissions` violada ou desconhecida não segura nada por elas, nos dois domínios. As outras checagens dela seguram como antes |
| CE-04 | Toda linha e todo evento que a 1.3.0 gravou continua legível, e consultar não os muda |
| CE-05 | A superação cai com a review dispensada e volta com ela, com a mesma resposta em `next`, contexto e plano |
| CE-06 | Um parecer publicado pelo worker é provado sem contrato, por `register` e `track` |
| CE-07 | Uma operação antiga com contrato é avaliada pelo que está gravado; sem a chamada, fica sem prova, e nunca é dada por provada pela publicação sozinha |
| CE-08 | Cada configuração antiga recusada (`operations.contracts`, `requires`, checagens, capacidades, `domain.json` versão 1) diz o que trocar |
| CE-09 | Domínio cujo nome ninguém serve é recusado, mesmo que declare capacidades conhecidas |
| CE-10 | Cada módulo de teste tocado tem o destino escrito na PR. Oráculo do domínio é portado, e não apagado |
| CE-11 | `sawe` continua sem palavra de domínio, e o golden de planejamento não muda |

## 5. Oráculo

| Caso | Resultado |
| --- | --- |
| Review de B `COMMENTED`, `APPROVED` ou `CHANGES_REQUESTED` | A solta |
| Review de B `DISMISSED` | A segura, `evidence_contradicted`; B continua `committed` |
| A mesma, com revisão nova | A segura |
| De novo num estado aceito | A solta |
| Review de B `PENDING` | A segura, `evidence_contradicted` |
| Review de B sem estado conhecido | A segura, `evidence_not_read` |
| Observação antiga: `authorization` ou `permissions` violada, o resto satisfeito | Não segura |
| A mesma, com `profile` violada | Segura, só por ela |
| Observação antiga sem uma checagem que o domínio faz | Ela é desconhecida |
| Operação antiga com contrato e chamada gravada, publicação no lugar | Provada |
| A mesma, sem chamada gravada | Sem prova |
| `domain.json` com nome que ninguém serve | Recusado, com os nomes que há |
| Cada comando da D-CE-7 | Erro de uso, código 1, sem abrir journal nem chamar programa |

## 6. Mutações focais

Cada uma tem de derrubar um teste: aceitar `DISMISSED` em `stands`; fazer `DISMISSED` desfazer a conclusão de B; olhar todas as checagens gravadas; tratar checagem ausente como satisfeita; criar contrato em `register`; dar operação com contrato por provada só pela publicação; comparar operações com contrato em software; escolher o domínio pelas capacidades; aceitar em silêncio cada configuração antiga; deixar um comando retirado no parser; dar ao Orca ou ao GitHub um argumento que escreve.

## 7. Limites

- O SAWE não sabe por que uma review foi dispensada (D-CE-1).
- Um comentário escondido no GitHub (*minimized*) não é lido: ainda conta como publicado.
- Quem adota a 1.4.0 com operação antiga pendente, com contrato e sem prova, não tem como soltá-la nela. É o caso que o plano manda resolver antes, com a 1.3.0.
- Sem `permissions`, nada diz se o agente podia escrever fora do worktree. Isso é da plataforma (D-SEP6-02).
- A [#103](https://github.com/A11yDevs/sawe/issues/103) só pode ser cumprida com a 1.3.0.

## 8. Fora

O resto da gramática antiga, `surface-2`, skill e README por inteiro (E1-d); candidata, caso real, notas e corte na máquina do mantenedor (E3); observar a skill de fato; ler a causa de uma dispensa.
