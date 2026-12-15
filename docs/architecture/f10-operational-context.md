# SAWE — F10: Operational Context Reconstruction

**Status:** Revisão 2.1 — candidata, com aquisição focalizada (5.6). Direção aprovada preliminarmente pelo mantenedor; **não ratificada, e a implementação não está autorizada**. Os requisitos fecham depois do próximo ciclo do piloto #643/#1232 (seção 11).
**Baseline:** `v0.2.1` (`ef20671adb65fbb4cec5b8fe4def1c64758cca87`), sobre as fronteiras do F17 (`f17-domain-independence.md`).
**Versão proposta:** 0.3.0.
**Modo de operação:** Managed Observation. Sem execução autônoma.

## 1. Propósito

Uma sessão nova do Coordinator, ou uma sessão que perdeu o contexto, precisa saber onde um trabalho está antes de agir. Hoje ela relê a PR inteira, lista os workers e confia num handoff escrito à mão.

F10 responde a uma pergunta, em uma consulta somente leitura: **o que se sabe agora sobre esta Work Unit, de onde se sabe, a que revisão se refere e o que não se sabe.**

O contexto reconstruído é uma visão calculada das fontes existentes. Não é uma nova fonte, não é armazenado, não autoriza e não substitui `sawe next`, o workflow ou o ACP.

Os termos **DEVE** e **NÃO DEVE** passam a ser normativos para o F10 com a ratificação. Nomes de módulos, campos e assinaturas são propostas.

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

### 2.1 Medidas

Quatro medidas diferentes, que não se substituem:

- **Invocações:** comandos que o Coordinator executa.
- **Chamadas aos adaptadores:** processos que o SAWE inicia para ler cada fonte. Custam tempo e cota de API, não contexto do modelo.
- **Volume textual:** caracteres devolvidos ao modelo.
- **Tokens:** crescimento do contexto entre etapas, informado pelo provedor. Inclui o texto, o raciocínio e as chamadas escritos pelo próprio modelo. É um limite superior do que a leitura acrescentou, não o consumo das ferramentas.

| Medida, na #1232 | E1 | E2 | `next --compact` hoje |
|---|---|---|---|
| Invocações | 3 | 8 | 1 |
| Chamadas aos adaptadores | não medido | não medido | 9: 6 ao `gh` e 3 ao validador ACP |
| Volume textual | 20,7 mil | 19,7 mil | 0,8 mil |
| Crescimento do contexto, em tokens (limite superior) | 7,1 mil | 9,2 mil | 0,5 mil |
| Tempo | não medido | não medido | 4,7 s |

As 9 chamadas leem cerca de 287 mil caracteres que não chegam ao modelo. O `next` detalhado devolve 7,8 mil caracteres com as mesmas chamadas. Cada valor, incluídos os de E12, é uma única observação, de sessões e momentos diferentes. Serve de referência; não é média, e não permite calcular uma economia esperada.

### Reconciliação com o que já existe

| Necessidade | Já existe | Falta |
|---|---|---|
| Estado lógico e próximo passo da PR | `sawe next` | Nada; reutilizar o mesmo cálculo |
| Relatórios ACP validados, achados e snapshots | Lidos por `next`, só em parte projetados | Mostrar conclusão, autoria, revisão e aplicabilidade |
| Operações, quatro dimensões, reservas e eventos | Journal e `operation show`, um por vez | Consulta por Work Unit |
| Associação issue–PR e sua força | `unit_references` | Entrada pela issue |
| Falha de uma fonte | Erro que interrompe `next` | Resposta parcial com a lacuna declarada |

## 3. Escopo

**Dentro:** uma Work Unit por consulta, de qualquer domínio; com ou sem PR; aberta ou encerrada.

**Fora:**
- Visão de release, sprint ou run com várias unidades. O planejamento continua no GitHub Projects e nas AEPs.
- Gravar decisões, notas ou handoffs no SAWE. Uma decisão humana pertence ao GitHub ou à AEP.
- Nova tabela, arquivo, cache, daemon ou índice. O schema do journal NÃO DEVE mudar.
- Resumo por modelo de linguagem. A saída é determinística.
- Busca de conversas ou transcripts para completar lacunas.
- Despacho, retomada, reparo, mudança de liveness e cleanup.
- PDDL, MCP e HTTP.

## 4. Arquitetura

```text
sawe context TARGET --profile NAME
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
- **CLI:** comando universal, oferecido quando algum runtime tem o método `context`, como já ocorre com `next`.

O `next` de software hoje calcula e grava na mesma função. O F10 DEVE separar o cálculo da gravação. A saída e o efeito de `next` NÃO DEVEM mudar.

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
| Identidade | Work Unit, objetivo, perfil, referências com a força da associação | Journal e domínio |
| Agora | Snapshot atual, `next`, `next_kind`, impedimentos, checks exigidos que não passaram | O mesmo cálculo de `next` |
| Registros | Em ordem: cada relatório aceito, com tipo, papel, conclusão, revisão avaliada, se vale para o snapshot atual e endereço | ACP validado |
| Pendências | Achados não resolvidos, com estado, severidade e motivo curto | `derive_facts` |
| Operações | Abertas e encerradas: finalidade, quatro dimensões, executor, recurso e conflito de escrita | Journal |
| Fontes | Cada fonte: lida, parcial, indisponível ou não consultada, com o motivo | Kernel e domínio |
| Lacunas | O que não se sabe, por quê e quem pode resolver | Kernel e domínio |

Exemplo ilustrativo, com os dados reais da #1232:

```json
{"work_unit": "A11yDevs/acessilia#pr1232",
 "snapshot": {"head": "91b6aa2…", "base": "b2df5be…"},
 "now": {"next": "architectural_review", "next_kind": "action", "transition": "request_reassessment"},
 "records": [
  {"type": "technical-review", "role": "reviewer", "about": "c78bcfc…", "current": false, "ref": "pullrequestreview-6346236919"},
  {"type": "correction-report", "role": "developer", "about": "91b6aa2…", "current": true, "ref": "issuecomment-7734597655"}],
 "open": [{"finding": "RV-01", "state": "awaiting_reassessment", "severity": "P2", "quoted": "Required CI is red at this HEAD…"}],
 "operations": {"status": "none_recorded", "items": []},
 "sources": {"journal": "read", "github": "read", "acp_validator": "read", "orca": "not_read"},
 "gaps": [{"what": "unregistered_operations", "why": "not_searched", "needs": "dispatch id"}]}
```

### 5.2 Invariantes

- **K01 — Somente leitura.** NÃO DEVE escrever no journal, no GitHub, no Orca ou em arquivo, nem criar o journal quando ele não existe.
- **K02 — Proveniência.** Cada item nomeia a fonte. Uma declaração de agente ou pessoa continua declaração, mesmo publicada.
- **K03 — Revisão.** Cada item sobre um conteúdo diz a que revisão se refere e se ela é a atual: sim, não ou desconhecido. A revisão ausente não vale para a atual.
- **K04 — Lacuna explícita.** Fonte que falhou ou não foi consultada aparece como tal. Lista vazia só significa "nenhum" quando a fonte foi lida por inteiro.
- **K05 — Resposta parcial.** A falha de uma fonte NÃO DEVE esconder o que as outras disseram, nem permitir `next_kind=action` que dependa dela.
- **K06 — Sem autoridade.** O contexto não afirma que algo está autorizado. Mostra a autoridade gravada em cada operação e declara que decisões fora das fontes não foram vistas.
- **K07 — Um só cálculo.** O mesmo estado produz a mesma conclusão em `next` e em `context`.
- **K08 — Determinismo.** As mesmas fontes produzem a mesma saída, salvo o horário da leitura.
- **K09 — Texto de terceiros é dado.** Texto livre de relatórios só aparece em campo próprio, marcado como citação e com tamanho limitado. Corpo de issue, PR ou comentário não é reproduzido.
- **K10 — Tamanho nunca esconde o que é crítico.** A meta de tamanho cede ao conteúdo da seção 5.5. O que for omitido é contado e tem endereço.

### 5.3 Entrada pela issue

Para uma issue, a PR é procurada nesta ordem:

1. A associação gravada no journal, com a sua força.
2. A PR que, segundo o GitHub, fecha a issue.
3. As PRs que mencionam a issue, apenas como **candidatas**.

O contexto só segue para a PR nos casos 1 e 2, e quando há uma única. Nos demais, lista as candidatas com a base da ligação, não escolhe nenhuma, e o próximo passo fica desconhecido. A leitura nunca grava a associação; para isso existe `operation associate`.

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

Para cada ID, a resposta é `found`, `not_found` (o executor afirma que não conhece) ou `unavailable` (não respondeu). Só `not_found` é evidência de ausência, e apenas daquele ID.

Um dispatch informado e não registrado aparece separado das operações, como `unregistered`. A relação com a unidade é só a declarada por quem consultou: não é adotado, não prova entrega e não entra no cálculo do próximo passo, mas o contexto avisa que pode haver um escritor. Registrar continua sendo `operation register`.

Não há varredura automática do inventário nem do histórico.

### 5.5 Tamanho

A meta é de 5 mil caracteres. É uma meta de projeto, não um corte.

**Nunca omitido**, mesmo que a meta seja ultrapassada: identidade e snapshot; próximo passo e impedimentos; achados bloqueantes não resolvidos; operações abertas, incertas ou não conformes; conflitos de escrita; fontes indisponíveis ou parciais; lacunas.

**Pode ser reduzido**, nesta ordem, sempre com a contagem: citações; registros que não valem para o snapshot atual e já foram sucedidos; operações encerradas, comprovadas e conformes; achados resolvidos.

Um achado reduzido mantém identidade completa, estado, relatório de origem e revisão avaliada. A redução atinge só o texto citado.

### 5.6 Aquisição focalizada de recursos

O contexto parte do que já se conhece e pergunta por aquilo, em vez de listar tudo e filtrar.

- **R01 — Partir do conhecido.** As identidades vêm, nesta ordem: dos `ResourceRef` e associações da Work Unit; do recurso e da execução gravados nas operações; do que quem consulta informou.
- **R02 — Consulta direta.** Cada worktree, worker ou outro recurso conhecido é consultado pela identidade, uma chamada por recurso, quando a infraestrutura permite.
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

## 8. Critérios de aceitação

| ID | Critério | Evidência exigida |
|---|---|---|
| C01 | Todo fato sobre a #1232 que as reconstruções E1 e E2 tiraram do GitHub, do ACP ou do SAWE está no contexto ou declarado como lacuna | Fixture dos dois momentos da PR e comparação real |
| C02 | Invocações, chamadas aos adaptadores, caracteres e tokens relatados em separado, comparados à seção 2.1. Uma invocação; meta de 5 mil caracteres na #1232 | Medição real. Tokens só quando informados pelo provedor |
| C03 | Nada da lista "nunca omitido" desaparece, mesmo com muitos achados e operações | Teste com unidade grande, acima da meta |
| C04 | No máximo as chamadas de `next`, mais uma por dispatch ou recurso conhecido e as necessárias à entrada pela issue. Nenhuma listagem global, nem quando a consulta direta falha | Teste que conta as chamadas |
| C05 | Issue sem PR, com PR associada, com PR que a fecha, e com uma ou mais PRs que só a mencionam | Fixtures; #643 real |
| C06 | Nenhuma escrita: journal idêntico byte a byte e não criado quando ausente | Teste |
| C07 | Cada fonte falhando sozinha: resposta parcial, lacuna correta e nenhuma `action` indevida | Testes |
| C08 | Conclusão igual à de `next` em todos os cenários da suíte | Teste |
| C09 | Saída e gravação de `next` idênticas às da `v0.2.1` | Comparação em fixtures e leitura real |
| C10 | `examples/documents` usa o comando no ciclo completo: validação que deixa de valer após a correção, operação interrompida e arquivo ilegível; kernel sem vocabulário de software; `documents` sem importar integrações | Testes de arquitetura |
| C11 | Schema do journal inalterado | Teste de formato existente |
| C12 | Texto hostil em relatório aparece só como citação limitada | Teste |
| C13 | Worker encerrado sem entrega, operação incerta, conformidade desconhecida e conflito de escrita não são suavizados | Testes |
| C14 | `recorded`, `none_recorded`, `unknown`, `found`, `not_found` e `unavailable` distintos; dispatch não registrado nunca vira operação nem altera `next` | Testes |
| C15 | Suíte Python, OPA e CI aprovadas; nenhum worker iniciado | CI |
| C16 | Recurso conhecido consultado pela identidade, com as quatro respostas distintas; resposta de outro recurso, de outro repositório ou ambígua recusada | Testes; worktree e dispatch do piloto em leitura real |
| C17 | A mesma regra no `documents-demo`, sem o kernel conhecer o tipo de recurso | Teste |

O ganho no trabalho do Coordinator só pode ser afirmado depois de uso real. A implementação mede uma consulta, não uma sessão.

## 9. Entrega

| Lote | Resultado |
|---|---|
| A | Separar cálculo e gravação em `next`; leitura de operações por Work Unit |
| B | Forma comum no kernel, comando e domínio documental |
| C | Contexto de software, entrada pela issue e respostas parciais |
| D | Comparação com E1 e E2, skill, README e qualificação |

Uma única PR, que inclui esta especificação. Merge, tag, instalação, regra `sawe context *` nas permissões do Coordinator e atualização da skill instalada são etapas separadas, com autorização do mantenedor. Até lá o Coordinator continua na 0.2.1.

## 10. Decisões

| Tema | Situação |
|---|---|
| Uma Work Unit por consulta, sem gestão de release | Concordância do mantenedor |
| Comando universal `sawe context`, distinto de `next` e somente leitura | Concordância do mantenedor |
| Sem varredura global do Orca a cada consulta | Concordância do mantenedor |
| Motivo do achado limitado, com identidade e proveniência preservadas | Concordância do mantenedor |
| Distinção entre falta de informação e falta de operação; consulta por ID (5.4) | Redigida a pedido do mantenedor; a ratificar |
| Meta de tamanho e conteúdo nunca omitido (5.5) | Redigida a pedido do mantenedor; a ratificar |
| Aquisição focalizada de recursos (5.6) | Pedida pelo mantenedor; redação a ratificar |
| Especificação definitiva e início da implementação | **Pendentes** |

Após a ratificação, alterações no escopo, no schema ou nas invariantes voltam ao mantenedor. O restante é margem de implementação.

## 11. Evidências a consolidar antes de fechar os requisitos

O ciclo em curso do piloto é o primeiro com operação registrada. Em 2026-12-15, 14:15, o Coordinator registrou o despacho do Architect, `ctx_1e2b5d0ba282`, com a finalidade `reassessment`.

| Pergunta | O que pode mudar |
|---|---|
| O que o Coordinator leu fora do SAWE antes de despachar? | Seções 5.1 e 5.6. Observação parcial: a listagem de worktrees de E12 |
| O registro deu executor, worktree e autoridade suficientes? | Seções 5.4 e 6 |
| `track` reconheceu a entrega do Architect? | O que o contexto pode afirmar sobre a operação |
| Alguma sessão precisou de um dispatch não registrado? | Se a consulta por ID informado é necessária |
| O que faltou depois do parecer, para decidir a etapa seguinte? | Lista "nunca omitido" |
| Invocações, caracteres e tokens do ciclo | Referência da seção 2.1 |

A consolidação ocorre após o despacho, o registro, o acompanhamento, a publicação do parecer e a reconciliação pelo Coordinator. Uma evidência que contrarie esta candidata muda a candidata.
