# SAWE — S-3a: representação intermediária (IR) versionada do planejamento, com o PDDL renderizado só a partir dela

> **Registro histórico.** Implementada na [#83](https://github.com/A11yDevs/sawe/pull/83) e publicada na `v0.9.0`. O texto é o entregue ao Developer: branches, commits de base e "propostas" são os daquele dia. O estado vigente está em [current.md](../../architecture/current.md). Pastas `sawe-*/`, `prototipo/` e arquivos `sawe-*` citados não estão no repositório.

**Data:** 21/12/2026. **Autor:** agente Arquiteto. **Destinatário:** agente Developer.

**Base:** `main@58d36dc`, o merge da [#82](https://github.com/A11yDevs/sawe/pull/82) (S-1b3), que ratificou D-S1b3-1 a D-S1b3-6. O trabalho vai numa branch nova a partir dela, por exemplo `feat/s3a-planning-ir`, e numa PR nova.

**Origem:**
- O roadmap lista em F06 a "S-3 (IR/PDDL versionado)".
- A D-S2b-1, ratificada, empurrou os parâmetros tipados para a S-3.
- A seção "Interação com agentes externos" de `f06-planning-shadow.md`: um agente externo proporá objetivos tipados, e o SAWE compõe o problema.

**Protótipo:** a pasta `prototipo/`, também em `prototipo.zip`, tem três arquivos:
- `ir.py`: a IR v1, os dois renderizadores e o `validate`;
- `parity.py`: envolve `planning._render_domain` e `_render_problem` e roda as suítes de planejamento;
- `validate_cases.py`: uma recusa do `validate` por código.

**O que o protótipo mostra.** Em `main@58d36dc`, `PYTHONPATH=src:tests:examples/documents python prototipo/parity.py` dá:
- 214 domínios e 214 problemas renderizados pela suíte;
- 42 pares de IR distintos;
- **0 divergências de bytes** entre o PDDL de hoje e o PDDL renderizado da IR;
- todos os pares aprovados pelo `validate`.

O protótipo não é código do repositório. Ele prova que a IR reproduz o PDDL atual byte a byte.

Antes de começar, confira o estado vivo. Pare e reporte antes de editar se:
- `main` não estiver em `58d36dc`; ou
- houver PR aberta que toque `src/sawe/planning.py`, `planning_basis.py` ou `planning_binding/`.

---

## 0. Por que a S-3 em duas partes

A S-3 completa tem dois pedaços:
- uma forma versionada do modelo que o SAWE planeja;
- os parâmetros tipados de ação.

O segundo muda o PDDL exportado, os três digests estáveis, a busca e, provavelmente, o `domain.json`. Fazer os dois juntos tiraria o único oráculo forte que temos hoje: os bytes do PDDL.

A proposta é fazer primeiro a **S-3a**. Ela introduz a IR v1, que é proposicional, e passa a renderizar o PDDL só a partir dela. Os bytes não podem mudar, e isso transforma toda a suíte atual em teste de regressão da IR. A **S-3b** vem depois: parâmetros tipados, IR v2 e PDDL novo, com o ensaio externo (A15) repetido.

---

## 1. Problema

- **P1 · Não há modelo versionado.** O PDDL é escrito direto a partir do catálogo, dos requisitos e do vocabulário (`_render_domain`, `_render_problem`). Não existe uma forma intermediária que um consumidor externo, um teste ou a S-3b possam ler, validar e versionar. O digest do texto PDDL identifica o arquivo, mas não diz de que modelo ele saiu.
- **P2 · A solidez do PDDL é garantida por testes, não por código.** O A15 registra que o tradutor do Fast Downward aceita átomos não declarados no `:init`. Quem garante que todo átomo é declarado, que `known-true` e `known-false` de um fato nunca aparecem juntos e que os símbolos são bijetivos é um teste estrutural. Nenhuma checagem roda a cada renderização.
- **P3 · Os digests estáveis não estão fixados em teste.** Os três pares (`721209acbdce`/`6ad1464c7300`, `721209acbdce`/`6bc8b1daa82f`, `675d50fd2bb0`/`a022d696cffd`) são conferidos por cada Developer, à mão, a cada PR. Nenhum teste falha se eles mudarem.

Os três casos estáveis são estes, identificados pelo protótipo:

| Par | Catálogo | Meta | Teste de origem |
| --- | --- | --- | --- |
| `721209acbdce`/`6ad1464c7300` | `documents.planning@1` | `validated` | `test_a05_a13_documents_extract_then_validate_is_predicted_and_noth…` |
| `721209acbdce`/`6bc8b1daa82f` | `documents.planning@1` | `accessible_export` | `test_a06_a07_validation_findings_are_unknown_until_read_and_export…` |
| `675d50fd2bb0`/`a022d696cffd` | `dev.review-cycle@1` | `owed_reviews_reported` | `test_a04_a13_software_reassessment_agrees_with_next_and_writes_not…` |

---

## 2. Decisões (propostas, pendentes de ratificação pelo mantenedor)

Implemente a opção proposta em cada decisão e marque-a, na doc e na PR, como "proposta pelo Arquiteto, pendente de ratificação pelo mantenedor".

| ID | Proposta | Alternativa descartada, e por quê |
| --- | --- | --- |
| **D-S3a-1** | **Fatiar a S-3:** S-3a (IR v1 proposicional, PDDL igual byte a byte) e S-3b (parâmetros tipados, IR v2, PDDL novo, A15 repetido). | Fazer a S-3 inteira: o PDDL mudaria ao mesmo tempo que a forma que o gera, e nenhum teste atual distinguiria um erro da IR de uma mudança intencional. |
| **D-S3a-2** | **A IR é dado simples e canônico.** Duas partes, `domain` e `problem`, cada uma com `{"ir": "sawe.planning-ir", "version": 1, "part": ...}`. A serialização canônica é JSON com chaves ordenadas, sem espaços, em UTF-8, `allow_nan=False`, e o SHA-256 vem dela. O PDDL é renderizado **só** a partir da IR, por um único renderizador. A busca continua sobre o catálogo e não lê a IR. | Uma classe Python com `__eq__`: não seria serializável para um consumidor externo nem teria digest estável. |
| **D-S3a-3** | **`validate(domain, problem)` roda em toda renderização.** Ele é fail-closed, com códigos estáveis (seção 4). Uma IR que não passa é `invalid_model`, com `code` e `path`. Isso tira dos testes estruturais (P2) a garantia de solidez e a põe no código. | Validar só nos testes: um catálogo novo de um domínio novo poderia produzir PDDL inválido sem ninguém ver. |
| **D-S3a-4** | **A resposta ganha `model`**, no nível de cima: `{"ir": "sawe.planning-ir@1", "domain_sha256", "problem_sha256"}`, com os digests da IR. Com `--ir`, a resposta traz também `model.domain` e `model.problem`, as duas partes inteiras. O bloco `pddl` **não muda**, nem na forma nem nas chaves. | Pôr os digests da IR dentro de `pddl`: mudaria o conjunto de chaves que o teste da linha 416 de `test_planning.py` confere e misturaria o modelo com o arquivo. |
| **D-S3a-5** | **Golden fixtures** dos três casos estáveis em `tests/fixtures/planning/golden/`: `domain.pddl`, `problem.pddl`, `domain.ir.json` e `problem.ir.json` de cada caso, mais um `digests.json`. Um teste compara os bytes. Os arquivos só são regenerados por um script explícito (`tests/fixtures/planning/golden/regenerate.py`), nunca pelo teste. | Continuar conferindo à mão, que é exatamente o P3. |

---

## 3. Escopo

**Entra:**
- **Parte 0, documentação depois da #82.**
  - Em `roadmap.md` e em `f06-planning-shadow.md`, a S-1b3 fica "em `main` desde [#82](https://github.com/A11yDevs/sawe/pull/82), fora da tag `v0.8.0`".
  - D-S1b3-1 a D-S1b3-6 ficam "ratificadas pelo mantenedor no merge da #82 (21/12/2026)".
  - O item da Fase 1 que lista o que está em `main` passa a incluir S-2b e S-1b3.
- **Parte A, a IR.**
  - Novo módulo `sawe.planning_ir`, com `domain_ir`, `problem_ir`, `render_domain`, `render_problem`, `validate`, `canonical`, `digest` e `IRError`.
  - `planning._render_domain` e `planning._render_problem` deixam de escrever PDDL. `plan()` monta a IR, valida e renderiza.
  - O helper `_proof` continua sendo um só.
- **Parte B, a resposta e o CLI.** O bloco `model` e a flag `--ir` em `sawe plan`. A flag é tratada em `sawe/cli.py`, no mesmo ponto em que `--pddl` já é tratada (perto da linha 180). Sem `--ir`, a resposta mostra só os digests.
- **Parte C, golden fixtures e o script de regeneração** (D-S3a-5).
- **Parte D, documentação.** A seção `#s3a`.

**Não entra:**
- parâmetros tipados, objetos, tipos ou custos; isso é a S-3b;
- mudar um byte do PDDL de qualquer caso;
- a busca, `compare`, `catalog()`, os catálogos dos dois domínios, `--bindings` e S-2;
- `domain.json`, o journal, `next`, `dispatch`, `context`, `reconcile` e `recover`;
- F03 e CLIPS, OPA e Rego, e as tabelas e `.clp` das fatias anteriores;
- importar PDDL ou IR de fora. A IR é só de saída nesta fatia;
- agente externo e objetivos tipados.

**Invariantes:**
- O PDDL de **todo** caso da suíte fica byte a byte igual ao de `main`. A paridade do protótipo cobre 214 renderizações; o teste do repositório (S3A-03) cobre o mesmo conjunto.
- Toda resposta de `plan` é igual à de `main`, a menos da chave nova `model`. Com `bare()` sem `model`, nenhum teste existente muda.
- `planning_ir` não importa `planning_binding`, `planning_basis`, `sawe_dev`, `sawe_orca` nem `examples`, e não tem palavra de domínio (os testes de `test_packaging` se aplicam).

---

## 4. IR v1

**`domain`:**

```json
{"ir": "sawe.planning-ir", "version": 1, "part": "domain", "name": "<simbolo>-v<versao>",
 "catalog": {"id": "...", "version": 1}, "requirements": [":strips"],
 "facts": [{"id": "<fato>", "symbol": "<simbolo>"}],
 "actions": [{"id": "<acao>", "symbol": "<simbolo>", "parameters": [],
              "requires": [{"fact": "<fato>", "value": true}],
              "effects": [{"fact": "<fato>", "value": true}]}]}
```

- `facts` vem na ordem do vocabulário, que hoje já é ordenado.
- `actions` vem na ordem do catálogo.
- `requires` vem ordenado por fato.
- `effects` vem na ordem do catálogo. Um efeito pode ter `value: null`, que significa "torna desconhecido".

**`problem`:**

```json
{"ir": "sawe.planning-ir", "version": 1, "part": "problem", "domain": "<nome do domain>",
 "name": "<domain>-<meta>", "goal": {"id": "<meta>", "facts": [{"fact": "...", "value": true}]},
 "init": [{"fact": "<fato>", "value": true}], "allowed": ["<acao>"]}
```

- `init` traz só fatos provados, ordenados.
- `allowed` vem na ordem do catálogo.

**Recusas de `validate`.** Os códigos e os caminhos são estáveis:

| Código | Quando |
| --- | --- |
| `ir_version` | `ir`, `version` ou `part` diferente do esperado |
| `symbol_not_bijective` | dois fatos ou duas ações com o mesmo id ou o mesmo símbolo |
| `parameters_unsupported` | `parameters` não vazio na v1 |
| `undeclared_fact` | um fato de `requires`, `effects`, `init` ou `goal` que não está em `facts` |
| `fact_value` | `requires` com valor não booleano |
| `domain_mismatch` | `problem.domain` diferente de `domain.name` |
| `init_not_exclusive` | um fato duas vezes no `init`, ou com valor não booleano |
| `undeclared_action` | `allowed` com ação que o domínio não tem |

Uma recusa em `plan()` vira `invalid_model`, com a razão `{"code", "path", "message"}`. Ela é montada pelo construtor único da R79-05. Pelos caminhos atuais, `catalog()` e `plan()` já recusam antes tudo o que a IR recusaria. Por isso nenhuma resposta atual muda; as recusas são exercitadas pelo teste direto do `validate`.

---

## 5. Matriz de aceite

| ID | Parte | Exigido |
| --- | --- | --- |
| S3A-01 | 0 | A doc diz que a S-1b3 está em `main` e que D-S1b3 foi ratificada (teste de texto). |
| S3A-02 | A | Por AST, `plan()` renderiza o PDDL só por `planning_ir.render_domain` e `render_problem`. `planning.py` não tem mais nenhuma string `"(define (domain"` nem `"(define (problem"`. |
| S3A-03 | A | **Paridade com `main`:** o PDDL de cada renderização das suítes de planejamento é igual ao de `main@58d36dc`. Na prática, os golden de S3A-08 mais uma varredura, com fixture, dos casos de `test_planning*.py` e `test_binding_chain.py`, comparando com o texto que o renderizador antigo produziria. O renderizador antigo fica copiado só no teste, como oráculo congelado, com um comentário que explica isso. |
| S3A-04 | A | `validate` recusa, com o código da seção 4, cada uma das oito mutações de `prototipo/validate_cases.py`, aplicadas a um par real. |
| S3A-05 | A | Toda renderização passa por `validate`. Um monkeypatch que torna o `validate` sempre falho faz `plan` responder `invalid_model` com o código dado, em qualquer catálogo. |
| S3A-06 | B | `model` tem `ir`, `domain_sha256` e `problem_sha256`, e os digests são o SHA-256 da forma canônica. Com `--ir`, `model.domain` e `model.problem` reproduzem esses digests. Sem `--ir`, as partes não aparecem. |
| S3A-07 | B | O bloco `pddl` tem as mesmas chaves de `main`, com e sem `--pddl`. `bare(result)` sem `model` é igual à resposta de `main`, conferido nos três casos estáveis. |
| S3A-08 | C | Golden: os três casos estáveis comparam bytes de PDDL e de IR, e os digests de `digests.json` incluem os prefixos da seção 1. O teste não escreve nos arquivos, e o script de regeneração é o único que escreve. |
| S3A-09 | A | A IR é determinística: a mesma consulta duas vezes dá a mesma forma canônica, e a ordem dos registros dos hosts não muda nada (como em B10 e B35). |
| S3A-10 | A | `planning_ir` não importa domínio nem as fatias S-1/S-2, e os testes de palavras de domínio de `test_packaging` passam sem exceção. |
| S3A-11 | regressão | S-1a, S-1b1, S-1b2, S-1b3, S-2a e S-2b passam sem mudança de expectativa. As tabelas e os `.clp` não têm diff. O teste A15 do Fast Downward, quando habilitado, continua igual. |

**Mutações focais (a suíte deve detectar todas):**
1. `render_domain` com um espaço a mais em qualquer linha (S3A-03, S3A-08).
2. `effects` reordenados por fato em vez da ordem do catálogo (S3A-03).
3. `validate` sem a checagem de `init_not_exclusive` (S3A-04).
4. `validate` não chamado em `plan()` (S3A-05).
5. `canonical` sem `sort_keys` (S3A-06 e S3A-09: o digest muda com a ordem de construção).
6. `model` dentro de `pddl` (S3A-07).
7. Um golden regenerado pelo próprio teste: o teste tem de falhar se escrever. Confira com um diretório sem permissão de escrita (S3A-08).

---

## 6. Gates

- `SAWE_REQUIRE_OPA=1 python -m pytest -q`, tudo verde. A referência é a contagem de `main@58d36dc` mais os testes novos.
- `opa check --strict` e `opa test -v` nos três diretórios de políticas.
- `git diff --check`.
- Os três golden iguais e o `prototipo/parity.py` rodando com 0 divergências sobre a branch. Como o renderizador antigo some, o `parity.py` roda sobre `main` como referência e o S3A-03 cobre a branch.
- As tabelas e os `.clp` de S-1b2, S-2b e S-1b3 sem diff.
- CI 10/10.

---

## 7. Entrega

- Branch nova a partir de `main@58d36dc`, PR nova e push normal, sem force-push.
- A descrição da PR traz:
  - P1 a P3;
  - as decisões D-S3a-1 a D-S3a-5, marcadas como propostas;
  - a IR v1 e as recusas;
  - a matriz S3A-01 a S3A-11, com o resultado;
  - as mutações 1 a 7 e o teste que pegou cada uma;
  - os gates;
  - o que fica para a S-3b.
- Não comente em PRs ou issues, não peça review e não faça merge. Merge, tag e release são do mantenedor.
- O relatório final traz:
  - a PR e o HEAD;
  - os gates e a contagem de testes;
  - cada desvio, com a justificativa;
  - cada teste existente cuja expectativa mudou, com o motivo.
