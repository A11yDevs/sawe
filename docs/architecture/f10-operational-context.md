# SAWE — F10: Operational Context Reconstruction

**Status:** Revisão 3, **ratificada pelo mantenedor em 2026-12-15**, com os esclarecimentos da seção 10. Implementação dos lotes A–D autorizada na branch `feat/context-reconstruction`. Revisão focal da PR #16 (P1-68 a P2-62, critérios C23–C28) autorizada na mesma data. Merge, tag, instalação e ativação são decisões posteriores.
**Baseline:** `v0.2.1` (`ef20671adb65fbb4cec5b8fe4def1c64758cca87`), sobre as fronteiras do F17 (`f17-domain-independence.md`).
**Versão alvo:** 0.3.0.
**Modo de operação:** Managed Observation. Sem execução autônoma.

## 1. Propósito

Uma sessão nova do Coordinator, ou uma sessão que perdeu o contexto, precisa saber onde um trabalho está antes de agir. Hoje ela relê a PR inteira, lista os workers e confia num handoff escrito à mão.

F10 responde a uma pergunta, em uma consulta somente leitura: **o que se sabe agora sobre esta Work Unit, de onde se sabe, a que revisão se refere e o que não se sabe.**

O contexto reconstruído é uma visão calculada das fontes existentes, refeita a cada consulta. Não é uma nova fonte e não é armazenado. Não substitui o workflow canônico v1.6.8, o ACP, as AEPs, o GitHub Projects, a autorização humana ou `sawe next`, e nunca promove observação ou declaração a autorização. Preserva o F17 e a qualificação 0.2.1 (Q01–Q06).

Os termos **DEVE** e **NÃO DEVE** são normativos para o F10. Nomes de módulos, campos e assinaturas são propostas.

## 2. Evidências

Todas são reais, lidas sem alterar nada, em 2026-12-15. Os tamanhos foram medidos no registro das sessões do OpenCode; a seção 2.1 separa as medidas.

| ID | Evidência | Consequência |
|---|---|---|
| E1 | No piloto #643/#1232, o Coordinator reconstruiu o estado da PR no meio do ciclo com 3 consultas e cerca de 20,7 mil caracteres; 17,9 mil vieram de um único `gh pr view` | Uma consulta deve bastar, com uma fração do tamanho |
| E2 | A sessão nova, depois da ativação da 0.2.1, precisou de 8 consultas e cerca de 19,7 mil caracteres para a mesma PR, sem contar skills. Cinco foram `gh pr view`, três delas só para extrair relatórios ACP com `jq` | O SAWE já lê e valida esses relatórios, mas `next --compact` mostra só tipo e referência |
| E3 | A primeira dessas sessões listou o que teve de buscar fora do SAWE: autorizações do piloto, perfis e modelos, milestone, disposição da #1066, detalhes das falhas de CI e caminhos das worktrees | É a lista de lacunas do F10; nem tudo tem fonte (seção 6) |
| E4 | `sawe next` na issue #643, antes de existir a PR, falhou: `Could not resolve to a PullRequest` | O contexto tem de aceitar a issue, inclusive sem PR |
| E5 | A PR #1232 diz `Refs #643`. Para o GitHub ela não fecha a issue, e o vínculo de fechamento da #643 está vazio; só a menção liga as duas | Uma menção encontra a PR, mas não prova que ela entrega a issue |
| E6 | Um handoff de 2026-12-14 dá a issue #902 como fechada. O GitHub a mostra aberta e não tem evento de fechamento. Os outros estados conferidos nos dois handoffs do dia estavam certos | Estado copiado para texto não é verificável por quem o recebe |
| E7 | Os handoffs misturam fatos, decisões do mantenedor, recomendações e regras copiadas do `AGENTS.md` | Separar o que foi observado do que alguém declarou |
| E8 | O parecer técnico vale para o HEAD `c78bcfc`; a correção, para `91b6aa2`. A sessão teve de deduzir isso comparando SHAs | Cada registro precisa dizer se vale para o snapshot atual |
| E9 | Os três primeiros despachos do piloto não estão no journal, por decisão do mantenedor. A sessão os achou listando workers do Orca | Nada registrado não significa que ninguém trabalhou |
| E10 | `sawe next` grava a Work Unit no journal. Uma consulta de reconciliação criou o registro da Toolbox #144 | Reconstruir não pode escrever |
| E11 | O inventário do Orca tem 836 registros em 9 páginas, lidos em cerca de 4 s; 328 são `unverifiable` | Não varrer o inventário a cada consulta |
| E12 | No ciclo seguinte, para achar uma worktree, o Coordinator listou todas. O contexto cresceu 14,1 mil tokens nessa etapa. A listagem devolve 46 mil caracteres; a consulta direta da mesma worktree, 4,2 mil | Consultar o recurso conhecido, não o inventário (5.6) |

E13 a E18 vêm do ciclo do Architect e foram relatadas pelo Coordinator. Conferi-as nos registros, somente leitura; as correções estão indicadas.

| ID | Evidência | Consequência |
|---|---|---|
| E13 | Primeira operação registrada: `op_ccd882549cbc43088e37112a034778ae`, dispatch `ctx_1e2b5d0ba282`, finalidade `reassessment`, no HEAD `91b6aa2` e base `b2df5be`. Modelo pedido e lançado: Claude Sonnet 5.5. O perfil que atuou não foi comprovado pelo SAWE | Distinguir pedido, lançamento e observação (S01) |
| E14 | Antes do despacho, o Coordinator usou `next` compacto e detalhado (o segundo para obter as chaves dos achados), `gh pr view`, listagem de worktrees e catálogo de agentes e modelos. O Git local foi negado | Chaves completas na saída compacta. Escolher modelo e despachar não são do F10 |
| E15 | Às 14:22, o worker se declarou `succeeded` e o Orca o via `live`. `track` manteve a operação `submitted`, entrega `none`, objetivo `pending` e compatibilidade `unverified`, porque não lê evidência do runtime Claude Code | As dimensões divergem e devem aparecer separadas |
| E16 | Parecer `pullrequestreview-6356454977`, no HEAD atual, com 22.461 caracteres: `MERGE_RECOMMENDED`, RV-01 a RV-03 `RESOLVED` e AR-01 (P3) aberto e não bloqueante. `next` o reconheceu; nada o liga ao dispatch | Parecer válido não é entrega atribuída (S02) |
| E17 | `next` respondeu `waiting` / `await_operation`, com `merge_ready=false` e `pending_operations`. O Coordinator relatou RV-01 como `awaiting_reassessment`. **Correção:** o SAWE não respondeu isso (2.3) | Omissão silenciosa é lida como estado antigo |
| E18 | Para ler o parecer, o relato cita três `gh pr view`. **Correção:** o registro mostra quatro, o primeiro sem resultado, e um `gh api` negado. Merge, abandono, cleanup e a proposta AR-01 seguem com o mantenedor | Mostrar conclusão e achados do parecer |
| E19 | A operação foi registrada esperando `architectural-reassessment`; o Architect publicou `architectural-review`. O `next` indicava a etapa `architectural_review`, pela transição `request_reassessment` | Mostrar o relatório esperado ao lado do publicado (S02) |
| E20 | Em leitura única às 14:31, o Orca via o worker `exited` e o terminal liberado. O journal seguia `submitted`, porque ninguém consultou de novo com `track` | A observação fresca não é o estado gravado (S04) |

### 2.1 Medidas

Quatro medidas diferentes, que não se substituem:

- **Invocações:** comandos que o Coordinator executa.
- **Chamadas aos adaptadores:** processos que o SAWE inicia para ler cada fonte. Custam tempo e cota de API, não contexto do modelo.
- **Volume textual:** caracteres devolvidos ao modelo.
- **Tokens:** crescimento do contexto entre etapas, informado pelo provedor. Inclui o texto, o raciocínio e as chamadas escritos pelo próprio modelo. É um limite superior do que a leitura acrescentou, não o consumo das ferramentas.

| Medida, na #1232 | E1 | E2 | Após o parecer (E15–E18) | `next --compact` |
|---|---|---|---|---|
| Invocações | 3 | 8 | 8, uma negada | 1 |
| Chamadas aos adaptadores | não medido | não medido | não medido | 9: 6 ao `gh` e 3 ao validador ACP |
| Volume textual | 20,7 mil | 19,7 mil | 7,1 mil | 0,8 mil |
| Crescimento do contexto, em tokens (limite superior) | 7,1 mil | 9,2 mil | 4,2 mil | 0,5 mil |
| Tempo | não medido | não medido | não medido | 4,7 s |

A coluna `next --compact` foi medida antes do parecer. As 9 chamadas leem cerca de 287 mil caracteres que não chegam ao modelo. O `next` detalhado devolve 7,8 mil caracteres com as mesmas chamadas. Cada valor, incluídos os de E12, é uma única observação, de sessões e momentos diferentes. As consultas após o parecer respondiam a outra pergunta que E1 e E2, então as colunas não são comparáveis entre si. Serve de referência; não é média, e não permite calcular uma economia esperada.

### 2.2 Reconciliação com o que já existe

| Necessidade | Já existe | Falta |
|---|---|---|
| Estado lógico e próximo passo da PR | `sawe next` | Nada; reutilizar o mesmo cálculo |
| Relatórios ACP validados, achados e snapshots | Lidos por `next`, só em parte projetados | Mostrar conclusão, autoria, revisão e aplicabilidade |
| Operações, quatro dimensões, reservas e eventos | Journal e `operation show`, um por vez | Consulta por Work Unit |
| Associação issue–PR e sua força | `unit_references` | Entrada pela issue |
| Falha de uma fonte | Erro que interrompe `next` | Resposta parcial com a lacuna declarada |

### 2.3 Investigação: RV-01 `RESOLVED` e `awaiting_reassessment`

Feita com a 0.2.1 instalada, as publicações reais e cópias do journal. Nada foi alterado.

**Conclusão: não há divergência de cálculo nem erro de normalização.** Com o parecer publicado, a 0.2.1 calcula RV-01, RV-02 e RV-03 como `resolved`, tanto com journal vazio quanto com a cópia do operacional.

| Verificação | Resultado |
|---|---|
| Envelope e validação ACP | Aceito, validador disponível, nenhum relatório rejeitado |
| Referências | `considers` ao parecer técnico, à implementação e à correção: ligam os RVs às chaves de origem |
| Snapshot | HEAD e base do parecer iguais aos atuais |
| Classificação de RV-01 | `resolved`, motivo `assessed_at_snapshot` |
| Prontidão sem operação no journal | `merge_ready=true`, `maintainer_review` |
| Prontidão com a operação registrada | `merge_ready=false`; único impedimento, `pending_operations` |

Cronologia: às 14:12:52 o `next` mostrou `awaiting_reassessment`, corretamente, porque o parecer ainda não existia. Às 14:21:40 o parecer foi publicado. Às 14:22:42 a saída compacta **não trouxe o campo `findings`**, pois só lista achados não resolvidos e não conta os demais. O Coordinator repetiu o valor antigo e supôs que ele mudaria quando a operação assentasse. O estado do achado não depende da operação.

A causa é de projeção. O F10 a evita com a contagem obrigatória da seção 5.5.

**Achado separado: a operação não será comprovada como está.** Simulações de `track` em cópias, com o worker já `exited`:

| Finalidade | Entrega | Objetivo | `next` |
|---|---|---|---|
| `reassessment`, a registrada | `none` | `unmet` | `reconciliation`, depende de uma pessoa |
| `architectural_review`, hipotética | `consistent` | `unproven` | `reconciliation`, depende de uma pessoa |

São duas causas independentes: o tipo de relatório esperado não é o publicado (E19) e o SAWE não lê o runtime Claude Code. O Architect escolheu o tipo de forma coerente com o ACP, que exige para a reavaliação um `supersedes` a um parecer anterior do Architect, e não havia nenhum. A operação **não está encerrada nem comprovada**; a simulação não é evidência sobre ela.

O tratamento de cada causa está na seção 7.

## 3. Escopo

**Dentro:** uma Work Unit por consulta, de qualquer domínio; com ou sem PR; aberta ou encerrada.

**Fora:**
- Visão de release, sprint ou run com várias unidades. O planejamento continua no GitHub Projects e nas AEPs.
- Gravar decisões, notas ou handoffs no SAWE. Uma decisão humana pertence ao GitHub ou à AEP.
- Nova tabela, arquivo, cache, daemon ou índice. O schema do journal NÃO DEVE mudar.
- Resumo por modelo de linguagem. A saída é determinística.
- Busca de conversas ou transcripts para completar lacunas.
- Escolha de modelo, adaptador de evidências do Claude Code e novas regras de liveness, atribuição ou autorização.
- Correção incidental da semântica de achados ou de operações.
- Despacho, retomada, reparo, mudança de liveness e cleanup.
- PDDL, MCP e HTTP.

## 4. Arquitetura

```text
sawe context TARGET --profile NAME [--compact]
        │
        ▼
kernel: parte do journal (unidade, referências, operações, reservas) e forma comum
        │
        ▼
runtime do domínio: parte das fontes externas e aplicabilidade ao snapshot
        │
        ▼
projeção única, com fontes e lacunas
```

- **Kernel (`sawe`):** define a forma comum do contexto, as palavras para fonte e lacuna, e monta a parte que vem do journal. NÃO DEVE conhecer PR, relatório, worktree ou dispatch do Orca. O journal ganha só uma leitura: as operações de uma Work Unit, pelas colunas `domain` e `unit_id` que já existem.
- **Domínio (`sawe_dev`):** decide o que é relevante e o que se aplica ao snapshot atual. Reutiliza `derive_facts` e `reconstruct`; NÃO DEVE ter um segundo cálculo de achados, gates ou próximo passo.
- **Integração (`sawe_orca`):** lê GitHub, ACP e Orca com os adaptadores atuais.
- **Reutilização:** a parte "Agora" e os achados vêm da reconstrução lógica que `next` já faz. `context` acrescenta proveniência, histórico, operações e lacunas; não decide nada que `next` não decida.
- **Interface:** `--compact`, como em `next`. A saída compacta é a da seção 5.5; a detalhada traz o que ela reduziu. As duas saem do mesmo resultado. A opção de ID externo pertence ao domínio. Opções só pelo nome inteiro, como na 0.2.1.
- **CLI:** comando universal, oferecido quando algum runtime tem o método `context`, como já ocorre com `next`.

O `next` de software hoje calcula e grava na mesma função. O F10 DEVE separar o cálculo da gravação. A saída e o efeito de `next` NÃO DEVEM mudar. `context` NÃO DEVE chamar `track`, `reconcile` ou `register`, nem qualquer função que grave. Uma observação fresca do executor aparece ao lado do estado gravado e nunca o substitui. As fontes são lidas uma após a outra: o contexto informa o momento de cada leitura e não se apresenta como retrato atômico.

`examples/documents` DEVE oferecer o mesmo comando, sem alteração específica no kernel e sem importar `sawe_dev`, `sawe_orca`, GitHub ou ACP. A tabela mostra que a forma é comum:

| Parte | Desenvolvimento de software | `documents-demo` |
|---|---|---|
| Identidade | Issue ou PR | Documento da biblioteca |
| Snapshot | HEAD e base | Revisões da fonte, da estrutura e da validação |
| Registros | Relatórios ACP | Relatório de validação e artefatos, com o produtor |
| Deixa de valer quando | O HEAD ou a base muda | A estrutura é corrigida |
| Pendências | Achados de revisão | Achados da validação |
| Operações | Despachos registrados | Extração, correção e exportação |
| Fontes | GitHub, ACP, Orca e journal | Arquivos locais e journal |

## 5. Contrato

### 5.1 Conteúdo

| Parte | Conteúdo | Origem |
|---|---|---|
| Identidade | Domínio, Work Unit, objetivo, perfil, referências com a força da associação | Journal e domínio |
| Agora | Snapshot atual, `next`, `next_kind`, transição, prontidão, impedimentos, checks exigidos que não passaram | O mesmo cálculo de `next` |
| Registros | Em ordem: cada relatório aceito, com tipo, papel, conclusão declarada, revisão avaliada, relação com correções, se vale para o snapshot atual e endereço | ACP validado |
| Achados | Chave canônica completa, origem, severidade, bloqueio, disposição declarada, estado normalizado e motivo curto | `derive_facts` |
| Operações | Abertas e encerradas: finalidade, relatório esperado, quatro dimensões, executor e evidências | Journal |
| Recursos | Identidade, branch e worktree quando houver, reservas e conflitos conhecidos, sem afirmar exclusividade externa | Journal e executor |
| Autoridade | O que está gravado nas operações e os limites conhecidos | Journal |
| Decisões humanas | As que a avaliação ou um registro sustenta: merge, abandono, cleanup e proposta de issue, cada uma separada | Domínio |
| Fontes | Cada fonte: lida, parcial, indisponível ou não consultada, com escopo, momento e motivo | Kernel e domínio |
| Lacunas | O que não se sabe, por quê e quem pode resolver | Kernel e domínio |

Exemplo ilustrativo, com valores reais da #1232 em 2026-12-15, 14:31 (SHAs abreviados aqui, não na saída):

```json
{"work_unit": "A11yDevs/acessilia#pr1232",
 "now": {"next": "await_operation", "next_kind": "waiting", "merge_ready": false, "impediments": {"pending_operations": "wait"}},
 "snapshot": {"head": "91b6aa2…", "base": "b2df5be…"},
 "records": [
  {"ref": "issuecomment-7734597655", "type": "correction-report", "role": "developer", "published_at": "2026-12-15T…", "about": "91b6aa2…", "current": true},
  {"ref": "pullrequestreview-6356454977", "type": "architectural-review", "role": "architect", "published_at": "2026-12-15T…", "about": "91b6aa2…", "current": true, "declares": "MERGE_RECOMMENDED"}],
 "findings": {"counts": {"open": 0, "awaiting_reassessment": 0, "revalidation_required": 0, "unknown": 0, "not_blocking": 1, "resolved": 3},
  "items": [{"key": "A11yDevs/acessilia:pr1232:cc2acaea-…:RV-01", "state": "resolved", "why": "assessed_at_snapshot", "origin": "pullrequestreview-6346236919", "by": "pullrequestreview-6356454977", "about": "91b6aa2…"}]},
 "operations": {"status": "recorded", "items": [
  {"id": "op_ccd882549cbc43088e37112a034778ae", "execution": "ctx_1e2b5d0ba282", "purpose": "reassessment",
   "expects": ["architectural-reassessment"], "published_since": [{"ref": "pullrequestreview-6356454977", "type": "architectural-review"}],
   "recorded_state": "submitted", "runtime": {"requested": "claude", "launched": "claude", "observed": null},
   "recorded": {"worker": "running", "claimed": "succeeded", "delivery": "none", "objective": "pending", "compliance": "unknown"},
   "observed_now": {"answer": "found", "claimed": "succeeded", "liveness": "exited"}}]},
 "decisions": [{"decision": "merge", "ready": false, "recommended_by": ["pullrequestreview-6356454977"]}],
 "sources": {"journal": {"status": "read", "scope": "all of it, at one moment", "at": "2026-12-15T18:48:04Z"},
  "github": {"status": "read", "scope": "the PR, its reports and checks", "at": "2026-12-15T18:48:04Z", "until": "2026-12-15T18:48:11Z"},
  "acp_validator": {"status": "read", "scope": "4 published reports", "at": "2026-12-15T18:48:06Z", "until": "2026-12-15T18:48:08Z"},
  "orca": {"status": "read", "scope": "known identities only", "at": "2026-12-15T18:48:11Z", "until": "2026-12-15T18:48:14Z"}},
 "gaps": [{"what": "delivery_attribution", "operation": "op_ccd882549cbc43088e37112a034778ae", "runtime": "claude", "why": "runtime_not_supported", "needs": "human"},
          {"what": "unregistered_operations", "why": "not_searched", "needs": "the id of the execution"}]}
```

Milestone é informação de planejamento, não autorização. Logs de CI, catálogo de modelos e a situação de outras PRs não são buscados. O exemplo não é regra especial para a #1232.

### 5.2 Invariantes

- **K01 — Somente leitura.** NÃO DEVE escrever no journal, no GitHub, no Orca ou em arquivo, nem criar o journal quando ele não existe. O banco é aberto em modo somente leitura, sem `immutable`, que ignora dados ainda no WAL. Se a leitura segura não for possível, o journal vira fonte indisponível. Arquivos auxiliares do SQLite: ver 5.8.
- **K02 — Proveniência e modalidade.** Cada item nomeia a fonte e diz se é observado, declarado, derivado ou desconhecido. Uma declaração de agente ou pessoa continua declaração, mesmo publicada.
- **K03 — Revisão.** Cada item sobre um conteúdo diz a que revisão se refere e se ela é a atual: sim, não ou desconhecido. A revisão ausente não vale para a atual.
- **K04 — Lacuna explícita.** Fonte que falhou ou não foi consultada aparece como tal. Lista vazia só significa "nenhum" quando a fonte foi lida por inteiro.
- **K05 — Resposta parcial.** A falha de uma fonte NÃO DEVE esconder o que as outras disseram, nem permitir `next_kind=action` que dependa dela. Uma fonte necessária que não foi lida, ou lida só em parte, retira o próximo passo, a transição e a prontidão (`unread`, `partly_read`); os fatos observados ficam. A parte que falta só é tolerada quando o domínio demonstra que a conclusão não depende dela; a resposta continua a trazer `partly_read`. A mesma regra vale para a prontidão mostrada nas decisões humanas: a recomendação de um parecer aparece como recomendação, nunca como prontidão.
- **K06 — Sem autoridade.** O contexto não afirma que algo está autorizado. Mostra a autoridade gravada em cada operação, que não vale como autorização atual sem avaliação própria, e declara que decisões fora das fontes não foram vistas.
- **K07 — Um só cálculo.** As mesmas entradas completas produzem a mesma conclusão em `next` e em `context`. Sem uma entrada necessária (K05), o cálculo aparece como indisponível em `context`; nenhuma transição é inventada.
- **K08 — Determinismo.** As mesmas fontes produzem a mesma saída, em ordem estável, salvo os horários de leitura das fontes (`at`, `until`).
- **K09 — Texto de terceiros é dado.** Texto livre de relatórios só aparece em campo próprio, marcado como citação e com tamanho limitado. Corpo de issue, PR ou comentário não é reproduzido, e instruções embutidas não são interpretadas.
- **K10 — Tamanho nunca esconde o que é crítico.** A meta de tamanho cede ao conteúdo da seção 5.5. O que for omitido é contado e tem endereço.

### 5.3 Entrada pela issue

Para uma issue, a PR é procurada nesta ordem:

1. A associação gravada no journal, com a sua força.
2. A PR que, segundo o GitHub, fecha a issue.
3. As PRs que mencionam a issue, apenas como **candidatas**.

O contexto só segue para a PR nos casos 1 e 2, e quando há uma única. Nos demais, lista as candidatas com a base da ligação, não escolhe nenhuma, e o próximo passo fica desconhecido. Uma associação `declared` continua `declared`. A leitura nunca grava a associação; para isso existe `operation associate`.

A ligação entre issue e PR mantida pelo Orca também é só uma candidata (R05). No piloto, a consulta pela #643 cai no caso 3: os despachos que partiram da issue não foram registrados, e o do Architect foi registrado na PR.

### 5.4 Operações e executor

Ausência de informação e ausência de operação são respostas diferentes:

| Resposta | Quando | O que permite concluir |
|---|---|---|
| `recorded` | O journal tem operações desta unidade | Essas existem. Pode haver outras |
| `none_recorded` | O journal foi lido e não tem nenhuma | Ninguém **registrou**. Não diz que ninguém trabalhou |
| `unknown` | O journal não pôde ser lido | Nada |

Nenhuma delas afirma que não há operação em curso. O contexto NÃO DEVE ter um valor com esse significado.

O executor só é consultado por ID conhecido, uma chamada por dispatch:

1. Os dispatches das operações abertas desta unidade.
2. Um dispatch informado por quem consulta, com uma opção do domínio, por exemplo `--dispatch ctx_…`.

Para cada ID, a resposta é `found`, `not_found` (o executor afirma que não conhece) ou `unavailable` (não respondeu). Só `not_found` é evidência de ausência, apenas daquele ID, e não prova término.

Um dispatch informado e não registrado aparece separado das operações, como `unregistered`. A relação com a unidade é só a declarada por quem consultou: não é adotado, não prova entrega e não entra no cálculo do próximo passo, mas o contexto avisa que pode haver um escritor. Registrar continua sendo `operation register`.

Não há varredura automática do inventário nem do histórico.

### 5.5 Tamanho

A meta é de 5 mil caracteres. É uma meta de projeto, não um corte.

**Nunca omitido**, mesmo que a meta seja ultrapassada: identidade e snapshot; próximo passo e impedimentos; achados bloqueantes não resolvidos, com a chave completa; a relação entre parecer e achado, mesmo histórica; operações abertas, incertas ou não conformes; conflitos de escrita; fontes indisponíveis ou parciais; lacunas; decisões humanas pendentes sustentadas por evidência.

**Sempre contado**, mesmo quando zero: achados por estado. Um achado que sai da lista precisa aparecer na contagem, para que ninguém complete a ausência com um valor antigo (2.3).

**Pode ser reduzido**, nesta ordem, sempre com a contagem: citações; registros que não valem para o snapshot atual e já foram sucedidos; operações encerradas, comprovadas e conformes; achados resolvidos.

Um achado reduzido mantém identidade completa, estado, motivo, relatório de origem, quem deu a última palavra e revisão avaliada. Um achado resolvido sobre o qual algo ainda em vigor declara outra coisa (`divergent`) **não é reduzido**, mesmo acima da meta: perde só a citação. O JSON nunca é cortado no meio.

### 5.6 Aquisição focalizada de recursos

O contexto parte do que já se conhece e pergunta por aquilo, em vez de listar tudo e filtrar.

- **R01 — Partir do conhecido.** As identidades vêm, nesta ordem: dos `ResourceRef` e associações da Work Unit; do recurso e da execução gravados nas operações; do que quem consulta informou.
- **R02 — Consulta direta.** Cada worktree, worker ou outro recurso conhecido é consultado pela identidade, uma chamada por recurso em cada invocação, quando a infraestrutura permite. O resultado é reutilizado na mesma invocação, sem cache entre elas.
- **R03 — Sem substituição silenciosa.** Se a infraestrutura não permite a consulta direta, ou se ela falha, o contexto declara a lacuna. NÃO DEVE recorrer a uma listagem global.
- **R04 — Conferir a resposta.** O recurso devolvido precisa ser o pedido, no mesmo escopo. Uma resposta ambígua ou diferente não é usada como identidade.
- **R05 — Ligação não é prova.** Uma ligação mantida pela infraestrutura é uma associação com essa origem. Pode indicar uma candidata; não prova entrega, escrita nem exclusividade.
- **R06 — Projeção mínima.** Só entram os campos necessários à decisão. A resposta inteira do recurso não é repassada.
- **R07 — Fronteira do F17.** O kernel fornece as referências e as palavras da resposta: `found`, `not_found`, `unavailable` e `not_supported`. Como consultar cada tipo de recurso pertence ao adaptador.

O que o Orca 1.4.310 permite, verificado em leitura real:

| Recurso | Consulta direta | Caracteres | Listagem equivalente |
|---|---|---|---|
| Worktree | `worktree show`, por identidade, caminho, branch ou issue | 4,2 mil | 46 mil (`worktree ps`) ou 33 mil (`worktree list`), com 14 worktrees |
| Dispatch | `worker-show`, por ID | 0,6 mil | 9 páginas, 836 registros |

São tamanhos lidos pelo adaptador, não os devolvidos ao modelo (R06).

A consulta por issue encontrou a worktree da #643, ligada também à PR #1232. O seletor de issue não leva o repositório, e dois repositórios podem ter o mesmo número: aplica-se R04, pelo repositório da worktree devolvida. O resultado com mais de uma correspondência ainda não foi observado.

No `documents-demo`, a regra é a mesma: abrir a pasta do documento conhecido, sem percorrer a biblioteca.

### 5.7 Separação de dimensões

- **S01 — Dimensões independentes.** Aparecem em campos próprios: o que o worker declarou, a liveness observada, o estado gravado da operação, a entrega e sua atribuição, o objetivo e a conformidade. Nenhuma é inferida de outra. Para perfil, modelo e runtime, pedido, lançamento e observação são distintos. A sessão é procurada onde o runtime lançado guarda as suas; encontrá-la diz qual leitor foi usado (`session_read_as`), não qual runtime executou. Nenhum leitor atual atesta o runtime, então `observed` fica vazio. Modelo e perfil vêm das mensagens da sessão.
- **S02 — Declarado e calculado.** Um parecer válido para o snapshot não é entrega atribuída a um dispatch. A disposição declarada pelo autor e o estado normalizado do achado são propriedades distintas. Se diferirem, o contexto mostra o motivo conhecido ou declara a lacuna, e nunca promove o estado calculado. O relatório que a operação esperava aparece ao lado do que foi publicado.
- **S03 — Prontidão explicada.** Quando há `MERGE_RECOMMENDED` e a prontidão é falsa, os impedimentos reais de `next` dizem por quê. Nada disso autoriza merge nem libera a operação.
- **S04 — Refeito sob demanda.** O contexto muda quando alguém consulta de novo. Sem polling, assinatura de eventos ou persistência. O conteúdo de um `worker_done` só aparece se houver fonte legível.
- **S05 — Decisões humanas separadas.** Merge, abandono, cleanup e issue proposta são decisões distintas. AR-01 é um achado, não uma issue criada. Prioridade, milestone e decisões não são extraídas de texto livre.
- **S06 — Limite do adaptador não é falta de evidência.** Quando o SAWE não sabe ler um runtime, como o Claude Code, a lacuna é `runtime_not_supported`, diferente de "procurado e não encontrado". A capacidade global não consultada é desconhecida.

- **S07 — Quando foi lido.** Cada fonte consultada traz escopo e horário de leitura, inclusive quando falhou; várias chamadas formam um intervalo (`at`, `until`), não um instante único. Uma fonte não consultada não tem horário. Publicação (`published_at`), gravação no journal (`recorded_at`) e revisão avaliada (`about`) são campos próprios. As fontes não formam um retrato único.

### 5.8 Leitura do journal em WAL

O journal usa WAL. Em bancos descartáveis, com o Python da instalação (SQLite 3.50.4):

| Abertura | Resultado |
|---|---|
| `mode=ro`, sem auxiliares | Lê certo. Cria `-shm` e `-wal`, que permanecem; o banco não muda |
| `mode=ro`, com escritor ativo | Lê certo. Altera só o `-shm` |
| `mode=ro`, diretório sem escrita e sem auxiliares | Falha |
| `immutable=1`, com dados no WAL | Não vê os dados confirmados |

Portanto, não há leitura correta em WAL que garanta nenhum arquivo auxiliar tocado.

**Decisão ratificada:**

- Abrir com `mode=ro` e `PRAGMA query_only=ON`. Nunca usar `immutable`.
- Aceitar que o SQLite crie ou atualize `-shm` e um `-wal` vazio, só quando o journal já existe.
- Não criar banco, não executar checkpoint, não alterar schema nem modo do journal, e não remover arquivos auxiliares.
- Ler tudo numa única transação, encerrada antes de qualquer consulta externa.

A implementação copia o journal para a memória dentro dessa transação e trabalha na cópia. O retrato do journal é de um só momento, e nenhum caminho do comando alcança o arquivo original para escrita.

## 6. O que continua fora das fontes

| Item de E3 | Disposição |
|---|---|
| Perfis e modelos usados | Aparecem quando a operação está registrada |
| Caminho da worktree | Operação registrada ou consulta direta (5.6) |
| Falhas de CI | Nome e endereço do check. O log não é lido |
| Milestone | Campo da PR ou da issue, mostrado como planejamento, sem efeito no próximo passo |
| Autorizações e escopo dados pelo mantenedor | Lacuna declarada. Só aparecem se gravadas na operação |
| Disposição de outra PR, como a #1066 | Lacuna. O contexto informa quantas publicações não classificadas existem na PR, com autor, data e endereço |

O handoff deixa de carregar estado. Continua útil para o que não tem fonte: intenção, recomendação e decisão ainda não publicada.

## 7. Alternativas descartadas

| Alternativa | Motivo |
|---|---|
| Ampliar `next --compact` | É consultado a cada transição e deve continuar pequeno; e `next` grava |
| Gravar cada contexto para mostrar diferenças | Cria um segundo estado, que envelhece como o handoff |
| Gerar o handoff em Markdown | Volta a congelar estado em texto |
| Comparar com uma leitura anterior | Sem evidência de necessidade nos pilotos; reavaliar depois do uso |

### Correções focais autorizadas com o F10

Cada uma tem o seu commit na mesma PR.

| Tema | Decisão |
|---|---|
| Finalidade e etapa (E19) | A skill candidata distingue etapa, transição, finalidade e efeito esperado. `operation register` responde com `purpose_mismatch`, um aviso que não bloqueia, quando a etapa recomendada espera outro relatório e o mesmo papel tem uma finalidade que o produz. Usa a leitura que `register` já faz. Operações históricas não mudam |
| `next --compact` (2.3) | Campo aditivo `finding_counts`, com todos os estados, inclusive zero. Não altera a elegibilidade de transições |

### Trabalho já em curso (P1-68)

Precisar de um trabalho e poder iniciá-lo são coisas distintas. O fato, como `reassessment_required`, continua verdadeiro; a transição deixa de ser elegível quando uma operação **conhecida** e aberta já faz, ou pode fazer, o mesmo trabalho. A regra está no cálculo comum a `next` e `context`, e o campo `engaged` diz qual operação e por quê.

| Evidência sobre a operação aberta | Resultado |
|---|---|
| Mesma Work Unit, mesmo snapshot, mesmo papel e o relatório que a etapa pede, ou o pedido de responder a todos os achados que motivam a necessidade | `operation_in_progress`: aguardar (`await_operation`) |
| Mesmo papel, mas outro snapshot, associação só declarada, outros achados ou outro relatório | `operation_overlap_unknown`, com o motivo: reconciliar |
| Outro papel ou outra capacidade | Nenhum impedimento novo |
| Encerrada sem comprovação | Reconciliação, pela regra que já existia |
| Comprovada e conforme | Novo cálculo |

Pedir resposta aos mesmos achados identifica o mesmo **pedido**. Não torna equivalentes os relatórios nem satisfaz o efeito esperado.

A regra só conhece operações registradas. Não é exclusividade global e não cobre o intervalo entre um despacho externo e o seu registro.

### Remetido ao F03 — Expected Effect Contracts

`unmet`, `unproven` e as regras de equivalência entre tipos de relatório **não mudam** neste incremento. O caso E19 mostra o que o F03 precisa qualificar: ausência comprovada de um efeito é diferente de evidência insuficiente sobre ele. Hoje, quando o papel esperado publica um relatório de outro tipo, o efeito é tratado como ausente (`unmet`), e não como indeterminado.

A verificação de conformidade `runtime` continua a aceitar a existência da sessão como satisfatória. `context` deixou de apresentar isso como observação (S01); mudar a regra de conformidade também fica para o F03.

### Débitos que continuam

Atribuição de entregas do Claude Code; os 328 workers `unverifiable` e a política de término; identidade de hosts; resolução explícita de domínio; segurança das permissões. Todos antecedem uma execução supervisionada, que o F10 não habilita. Nenhum limite é flexibilizado para liberar capacidade.

## 8. Critérios de aceitação

| ID | Critério | Evidência exigida |
|---|---|---|
| C01 | Todo fato sobre a #1232 que as reconstruções E1 e E2 tiraram do GitHub, do ACP ou do SAWE está no contexto ou declarado como lacuna | Fixture dos dois momentos da PR e comparação real |
| C02 | Invocações, chamadas aos adaptadores, caracteres, tempo e tokens relatados em separado, comparados à seção 2.1. Uma invocação; meta de 5 mil caracteres na #1232 | Medição real. Tokens só quando informados pelo provedor |
| C03 | Nada da lista "nunca omitido" desaparece, mesmo com muitos achados e operações; todo o reduzido é contado e tem referência | Teste com unidade grande, acima da meta |
| C04 | No máximo as chamadas de `next`, mais uma por dispatch ou recurso conhecido e as necessárias à entrada pela issue. Nenhuma listagem global, nem quando a consulta direta falha | Teste que conta as chamadas |
| C05 | Issue sem PR, com PR associada, com PR que a fecha, e com uma ou mais PRs que só a mencionam | Fixtures; #643 real |
| C06 | `context` não causa nenhuma modificação nos dados persistentes: banco e conteúdo do WAL idênticos, journal não criado quando ausente, nenhum executor acionado, inclusive em falha. Alterações legítimas de escritores concorrentes não violam o critério. Auxiliares conforme 5.8 | Testes com e sem escritor ativo |
| C07 | Cada fonte falhando sozinha: resposta parcial, lacuna correta e nenhuma `action` indevida | Testes |
| C08 | Conclusão igual à de `next` em todos os cenários da suíte | Teste |
| C09 | Saída e gravação de `next` idênticas às da `v0.2.1`, salvo os campos aditivos `finding_counts` (em `next --compact`) e `engaged`, e a transição que uma operação conhecida já atende ou pode atender (P1-68) | Comparação em fixtures e leitura real |
| C10 | `examples/documents` usa o comando no ciclo completo: validação que deixa de valer após a correção, operação interrompida e arquivo ilegível; kernel sem vocabulário de software; `documents` sem importar integrações | Testes de arquitetura |
| C11 | Schema do journal inalterado | Teste de formato existente |
| C12 | Texto hostil em relatório aparece só como citação limitada | Teste |
| C13 | Worker encerrado sem entrega, operação incerta, conformidade desconhecida e conflito de escrita não são suavizados | Testes |
| C14 | `recorded`, `none_recorded`, `unknown`, `found`, `not_found` e `unavailable` distintos; dispatch não registrado nunca vira operação nem altera `next` | Testes |
| C15 | Suíte Python, OPA e CI aprovadas; nenhum worker iniciado | CI |
| C16 | Recurso conhecido consultado pela identidade, com as quatro respostas distintas; resposta de outro recurso, de outro repositório ou ambígua recusada | Testes; worktree e dispatch do piloto em leitura real |
| C17 | A mesma regra no `documents-demo`, sem o kernel conhecer o tipo de recurso | Teste |
| C18 | E15–E17: `succeeded`, `live`, `submitted`, `pending`, `none`, `unverified`, parecer reconhecido e prontidão falsa ao mesmo tempo, sem promover nenhum estado | Fixture do caso real |
| C19 | Disposição declarada diferente da calculada: chaves completas, referências e snapshots preservados, causa conhecida ou lacuna. Relatório esperado diferente do publicado também é visível | Fixture **simulada** para o achado, porque o caso real não divergiu (2.3); fixture real para E19 |
| C20 | Evento conhecido e observação fresca distintos do journal; consulta antes, durante e depois sem escrita, polling ou atribuição inventada | Testes; E20 |
| C21 | Decisões humanas separadas; lacunas de autorização e de observabilidade explícitas; AR-01 não é tratado como issue | Teste |
| C22 | Relatório longo e histórico relevante: a projeção limitada preserva conclusão declarada, impedimentos, origem, relações e contagem por estado, sem inventário global | Fixture com o parecer de 22.461 caracteres |
| C23 | Operação correspondente conhecida impede a recomendação duplicada, e a necessidade continua visível; trabalho independente não é bloqueado | Testes dos cenários da seção 7, em `next` e `context`, inteiros e compactos |
| C24 | Fonte necessária incompleta não gera ação nem prontidão; a irrelevante não invalida o cálculo | Testes com cada fonte, incluindo as decisões humanas |
| C25 | Divergência de um achado sobrevive à compactação, abaixo e acima da meta | Fixture **simulada** |
| C26 | Leitura, publicação, gravação e snapshot distintos; intervalo quando há várias chamadas; nenhum horário inventado | Testes |
| C27 | Runtime observado só com evidência própria; pedido, lançado e observado podem divergir | Testes com cada runtime |
| C28 | C01–C22, F17 e Q01–Q06 preservados | Suíte Python, OPA, CI e comparação com a `v0.2.1` |

A #1232 seria qualificada em três momentos: antes do despacho, com a operação registrada, e após a publicação com o worker `live`. Quando a implementação foi autorizada, esses momentos já tinham passado: eles são fixtures, e a leitura real é a do estado atual, com o worker `exited` e a operação `submitted`. Isso não afirma que a operação assentou. Leitura real, fixture, simulação e medida ausente são relatadas separadamente. As fixtures são versionadas sem segredos.

O ganho no trabalho do Coordinator só pode ser afirmado depois de uso real. A implementação mede uma consulta, não uma sessão.

## 9. Entrega

| Lote | Resultado |
|---|---|
| A | Separar cálculo e gravação em `next`; leitura somente leitura das operações por Work Unit. A investigação focal está concluída (2.3) |
| B | Forma comum no kernel, comando e `documents-demo` |
| C | Contexto de software: entrada pela issue, recursos, dimensões e respostas parciais |
| D | Regressões, medidas, README, skill candidata e qualificação |

Uma única PR, que inclui esta especificação, aberta só depois da qualificação. Merge, tag, instalação, regra `sawe context *` nas permissões do Coordinator e atualização da skill instalada são etapas separadas, com autorização do mantenedor. Até lá o Coordinator continua na 0.2.1.

## 10. Decisões

| Tema | Situação |
|---|---|
| Uma Work Unit por consulta; comando universal somente leitura; sem varredura global; meta flexível com conteúdo crítico preservado; aquisição focalizada | Concordância do mantenedor |
| K01–K10, R01–R07, S01–S06 e C01–C22 | Ratificado em 2026-12-15, com C06 e C09 esclarecidos |
| Arquivos auxiliares do SQLite (5.8) | Ratificado, com as condições da seção 5.8 |
| `--compact` como em `next` (seção 4) | Ratificado |
| Versão 0.3.0 como alvo de desenvolvimento | Ratificado; a tag é decisão posterior |
| Finalidade da operação e contagem de achados (seção 7) | Autorizados, em commits separados na mesma PR |
| Revisão focal da PR #16: P1-68, P1-69, P2-60, P2-61, P2-62 e C23–C28 | Autorizada; C09 esclarecido e S07 acrescentado |
| Semântica de `unmet`, `unproven` e equivalência de relatórios | **Não autorizada**; remetida ao F03 |
| Implementação dos lotes A–D | Autorizada |
| Merge, tag, instalação, skill instalada e permissões do Coordinator | Decisões posteriores do mantenedor |

Após a ratificação, alterações no escopo, no schema ou nas invariantes voltam ao mantenedor. O restante é margem de implementação.

## 11. Estado do piloto

O ciclo demonstrou registro, acompanhamento, parecer publicado e reconciliação pelo Coordinator. Ele **não** demonstrou entrega atribuída nem operação assentada. O piloto não está concluído, e a operação `op_ccd882549cbc43088e37112a034778ae` continua `submitted` no journal.

A consolidação do F10 usa essa incerteza como evidência. Uma observação nova que mude a situação entra com fonte e snapshot, sem polling.
