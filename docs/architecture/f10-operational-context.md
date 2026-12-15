# SAWE — F10: Operational Context Reconstruction

**Status:** Revisão 1 — proposta para ratificação pelo mantenedor. Nenhum código escrito.
**Baseline:** `v0.2.1` (`ef20671adb65fbb4cec5b8fe4def1c64758cca87`), sobre as fronteiras do F17 (`f17-domain-independence.md`).
**Versão proposta:** 0.3.0.
**Modo de operação:** Managed Observation. Sem execução autônoma.

## 1. Propósito

Uma sessão nova do Coordinator, ou uma sessão que perdeu o contexto, precisa saber onde um trabalho está antes de agir. Hoje ela relê a PR inteira, lista os workers e confia num handoff escrito à mão.

F10 responde a uma pergunta, em uma consulta somente leitura: **o que se sabe agora sobre esta Work Unit, de onde se sabe, a que revisão se refere e o que não se sabe.**

O contexto reconstruído é uma visão calculada das fontes existentes. Não é uma nova fonte, não é armazenado, não autoriza e não substitui `sawe next`, o workflow ou o ACP.

Os termos **DEVE** e **NÃO DEVE** passam a ser normativos para o F10 com a ratificação. Nomes de módulos, campos e assinaturas são propostas.

## 2. Evidências

Todas são reais, lidas sem alterar nada, em 2026-12-15. Os tamanhos são os caracteres devolvidos ao modelo, medidos no registro das sessões do OpenCode.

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
| E9 | Os três despachos do piloto não estão no journal, por decisão do mantenedor. A sessão os achou listando workers do Orca | A ausência no journal não prova que ninguém trabalhou |
| E10 | `sawe next` grava a Work Unit no journal. Uma consulta de reconciliação criou o registro da Toolbox #144 | Reconstruir não pode escrever |
| E11 | O inventário do Orca tem 836 registros em 9 páginas, lidos em cerca de 4 s; 328 são `unverifiable` | Não varrer o inventário a cada consulta |

Não há medição de tokens, só de caracteres. O consumo de uma sessão inteira não é atribuível a uma consulta.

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
- **CLI:** comando universal, oferecido quando algum runtime tem o método `context`, como já ocorre com `next`.

O `next` de software hoje calcula e grava na mesma função. O F10 DEVE separar o cálculo da gravação. A saída e o efeito de `next` NÃO DEVEM mudar.

`examples/documents` DEVE oferecer o mesmo comando sem alteração específica no kernel. É a prova de que a forma é comum.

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
 "operations": [],
 "sources": {"journal": "read", "github": "read", "acp_validator": "read", "orca": "not_read"},
 "gaps": [{"what": "unregistered_dispatches", "why": "not_searched", "needs": "executor"}]}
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
- **K10 — Tamanho limitado.** Quando algo é omitido por tamanho, a saída diz quanto foi omitido e onde ver.

### 5.3 Entrada pela issue

Para uma issue, a PR é procurada nesta ordem:

1. A associação gravada no journal, com a sua força.
2. A PR que, segundo o GitHub, fecha a issue.
3. As PRs que mencionam a issue, apenas como **candidatas**.

O contexto só segue para a PR nos casos 1 e 2, e quando há uma única. Nos demais, lista as candidatas com a base da ligação, não escolhe nenhuma, e o próximo passo fica desconhecido. A leitura nunca grava a associação; para isso existe `operation associate`.

No piloto, a consulta pela #643 cairia no caso 3, porque seus despachos não foram registrados. Com o registro dos próximos despachos, cai no caso 1.

### 5.4 Orca

Só são consultados os dispatches das operações abertas da unidade, cada um pelo ID. O inventário não é varrido. Despachos não registrados aparecem sempre como lacuna `not_searched`.

## 6. O que continua fora das fontes

| Item de E3 | Disposição |
|---|---|
| Perfis e modelos usados | Aparecem quando a operação está registrada |
| Caminho da worktree | Idem |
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
| C02 | Uma consulta, com no máximo 5 mil caracteres na #1232 | Medição real, comparada a E1 e E2 |
| C03 | Issue sem PR, com PR associada, com PR que a fecha, e com uma ou mais PRs que só a mencionam | Fixtures; #643 real |
| C04 | Nenhuma escrita: journal idêntico byte a byte e não criado quando ausente | Teste |
| C05 | Cada fonte falhando sozinha: resposta parcial, lacuna correta e nenhuma `action` indevida | Testes |
| C06 | Conclusão igual à de `next` em todos os cenários da suíte | Teste |
| C07 | Saída e gravação de `next` idênticas às da `v0.2.1` | Comparação em fixtures e leitura real |
| C08 | `examples/documents` usa o comando; kernel sem vocabulário de software; `documents` sem importar integrações | Testes de arquitetura |
| C09 | Schema do journal inalterado | Teste de formato existente |
| C10 | Texto hostil em relatório aparece só como citação limitada | Teste |
| C11 | Worker encerrado sem entrega, operação incerta, conformidade desconhecida e conflito de escrita não são suavizados | Testes |
| C12 | Suíte Python, OPA e CI aprovadas; nenhum worker iniciado | CI |

O ganho no trabalho do Coordinator só pode ser afirmado depois de uso real. A implementação mede uma consulta, não uma sessão.

## 9. Entrega

| Lote | Resultado |
|---|---|
| A | Separar cálculo e gravação em `next`; leitura de operações por Work Unit |
| B | Forma comum no kernel, comando e domínio documental |
| C | Contexto de software, entrada pela issue e respostas parciais |
| D | Comparação com E1 e E2, skill, README e qualificação |

Uma única PR, que inclui esta especificação. Merge, tag, instalação, regra `sawe context *` nas permissões do Coordinator e atualização da skill instalada são etapas separadas, com autorização do mantenedor. Até lá o Coordinator continua na 0.2.1.

## 10. Decisões para ratificação

1. **Uma Work Unit por consulta**, sem visão de release. Os handoffs cobrem várias unidades, mas o plano já tem fonte no GitHub Projects.
2. **Comando novo, `sawe context`**, em vez de ampliar `next`. Exige uma regra nova de permissão na ativação.
3. **Despachos não registrados não são procurados**, só declarados como lacuna. A alternativa é varrer o inventário do Orca a cada consulta.
4. **Motivo do achado citado, com limite de tamanho.** Sem ele, o Coordinator volta a abrir o relatório inteiro.

Alterações em qualquer dessas decisões, no schema ou nas invariantes K01 a K07 voltam ao mantenedor. O restante é margem de implementação.
