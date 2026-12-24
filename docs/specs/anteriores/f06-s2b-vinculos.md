# SAWE — S-2b: implementações, verificadores e observadores versionados no vínculo das ações

> **Registro histórico.** Implementada na [#81](https://github.com/A11yDevs/sawe/pull/81) e publicada na `v0.9.0`. O texto é o entregue ao Developer: branches, commits de base e "propostas" são os daquele dia. O estado vigente está em [current.md](../../architecture/current.md). Pastas `sawe-*/`, `prototipo/` e arquivos `sawe-*` citados não estão no repositório.

**Data:** 21/12/2026. **Autor:** agente Arquiteto. **Destinatário:** agente Developer.
**Base:** `main@4c552cc` (merge da [#80](https://github.com/A11yDevs/sawe/pull/80), S-1b2, em 21/12/2026). Branch nova a partir dela, por exemplo `feat/s2b-binding-chain`, e uma PR nova.
**Origem:** o roadmap (`docs/architecture/roadmap.md`, F06: "S-2b (parâmetros, implementações e observadores versionados)"), os achados R79-09 e R79-10 da revisão da PR #79, adiados para a S-2b, e o método da S-1b2 (tabela, módulo CLIPS e paridade exaustiva).
**Protótipo:** `prototipo/` nesta pasta: `table.py` (tabelas V e Q), `binding.clp` e `parity.py`. Ele roda com `PYTHONPATH=src python parity.py` sobre `main@4c552cc` e dá paridade nas 216 combinações, uma a uma e todas juntas num catálogo só. As cinco mutações dele são detectadas. O protótipo não é código do repositório. É o oráculo da tabela e o ponto de partida do `.clp`.

Confira o estado vivo antes de começar. Se `main` não estiver em `4c552cc`, ou se houver outra PR aberta que toque `planning_binding`, `planning.py` ou os hosts, pare e reporte antes de editar.

---

## 0. Por que a S-2b agora, e não a S-1b3

O roadmap deixa três incrementos pendentes no F06: S-1b3 (recuperação de recibo), S-2b e S-3 (IR/PDDL versionado), "cada um com decisão própria". Proponho a S-2b como o próximo por três motivos:

1. **Não escreve nada.** A S-1b3 gravaria uma identidade (`record_receipt`) a partir de uma observação. A S-1b2 acabou de mostrar o quanto isso custa: RC-1, cinco correções R80 e uma decisão sobre `v0.8.1`. A S-1b3 merece uma rodada própria de cenários, depois que a S-1b2 tiver rodado num piloto real.
2. **Paga duas dívidas reconhecidas.** O R79-09 (estágio e digest dos vínculos) e o R79-10 (transições padrão montadas em três lugares e a guarda `bindings_changed` sem `requires`) estão adiados para a S-2b. A doc já registra isso.
3. **Prepara a S-3.** Um pacote PDDL versionado precisa saber quais implementação, verificador e observador sustentam cada ação. Sem a S-2b, a S-3 teria de inventar isso.

Se o mantenedor preferir a S-1b3, esta especificação fica guardada e eu escrevo a outra.

---

## 1. Problema

Desde a S-2a, `sawe plan --bindings` confere cada ação do catálogo contra a transição, a capability, o adapter declarado, o par `(adapter, capability)` instalado e o contrato nomeado. A cadeia para aí. Quatro perguntas continuam sem resposta:

- **P1 · Qual implementação?** Um par instalado diz que há código registrado com aquele nome, não qual versão dele roda. Duas instalações com o mesmo par e código diferente dão o mesmo `bound`, e o mesmo `action_bindings_sha256`.
- **P2 · O contrato pode ser julgado?** O contrato é conferido como nomeado e coerente com a capability (S-2a, R79-06). Ninguém pergunta se o F03 instalado consegue julgá-lo: efeitos e versões conhecidos do catálogo de efeitos, e regras que o domínio não tomou do núcleo. Hoje essa pergunta só aparece depois da execução, como `effect_not_supported` ou `rules_not_supported` em `unsupported`, quando a operação já está gravada e não pode mais ser concluída.
- **P3 · A execução pode ser observada?** Desde a S-1b1, um host pode ter um observador de execuções. O plano não diz, por ação, se uma execução dela poderá ser acompanhada de fora do journal. Uma ação que nenhum observador acompanha fica sem quem a assente depois (o mesmo raciocínio da D-R3).
- **P4 · Dívidas R79-09/R79-10.**
  - O `definition.sha256` de cada vínculo inclui `stage`. No software, os estágios padrão podem ser renomeados pela leitura, que vem depois do vínculo. O mesmo catálogo pode então ter digests diferentes sem que nada do vínculo tenha mudado.
  - `planning._bound` compara `(name, capability, human_only, contract)`, mas não `requires`. Uma transição lida com outros requisitos do que a conferida passa pela guarda `bindings_changed`.
  - `runtime.py` monta as transições padrão em três lugares (`_declared_transitions`, `_names`, e o trecho perto da linha 1009). Os três podem divergir.

**Parâmetros tipados** também estão no rótulo do roadmap. Proponho levá-los para a S-3 (D-S2b-1).

---

## 2. Decisões (propostas, pendentes de ratificação pelo mantenedor)

Implemente a opção proposta em cada uma. Marque cada decisão na doc e na PR como "proposta pelo Arquiteto, pendente de ratificação pelo mantenedor".

| ID | Proposta | Alternativa descartada, e por quê |
| --- | --- | --- |
| **D-S2b-1** | **A S-2b fica proposicional.** Parâmetros tipados de ação (objetos e tipos PDDL, `:parameters`) vão para a S-3, com o pacote PDDL versionado. | Fazer na S-2b. Isso muda o PDDL exportado, os três digests estáveis, o `domain.json` v1 (uma capability só tem `adapter` e `config`) e a busca. Seriam quatro superfícies num incremento que hoje não toca nenhuma delas. |
| **D-S2b-2** | **O julgamento de cada vínculo vira um módulo CLIPS** (`sawe.binding`, versão 1). As tabelas V e Q (seção 4) são o oráculo, com paridade exaustiva nos testes, como na S-1b2. Python calcula os fatos e o CLIPS conclui `status` e `observable`, sempre com a linha que concluiu. | Deixar os `if` em Python. Com 8 status e 6 dimensões, a precedência fica implícita na ordem do código. Foi isso que a S-1b2 mostrou ser a origem do ciclo de correções. |
| **D-S2b-3** | **O host declara em código** três registros novos, além de `declared` e `installed`: <br>• `implementations`: `{(adapter, capability): "id@versão"}`; <br>• `verifiers`: `{"contrato@versão": None \| código}`, calculado por uma função do núcleo sobre a definição do contrato; <br>• `observers`: `{(adapter, capability): "id@versão"}`. <br>Nada disso vai para `domain.json`. | Declarar no `domain.json`. Isso exigiria um `domain.json` v2, e a implementação instalada é fato do host, não do domínio. |
| **D-S2b-4** | **A observabilidade é uma dimensão separada** (`observable`, tabela Q). Ela nunca muda `status` nem `bindings_status`. O resumo ganha `observability_status`: `complete` ou `partial`. | Fazer `observer_missing` virar divergência. Isso deixaria `broken` todo host sem observador, e o observador é opt-in desde a S-1b1. |
| **D-S2b-5** | **Uma única chave de vínculo** (R79-09 e R79-10). Uma função pública do núcleo, `planning.binding_key(action, transition)`, devolve `(name, capability, human_only, contract, requires)`. <br>• A guarda `bindings_changed` compara essa chave. <br>• O `definition.sha256` é o hash dela. <br>• `stage` sai do digest e fica na entrada só como "estágio declarado". | Manter `stage` no digest. Isso mantém o R79-09: digest instável para um vínculo que não mudou. |

---

## 3. Escopo

**Entra:**

- **Parte 0 · Doc pós-#80.** `roadmap.md`, `f06-planning-shadow.md` (linhas 125 e 188) e `current.md`: a S-1b2 está "em `main` desde [#80](https://github.com/A11yDevs/sawe/pull/80), fora da tag `v0.8.0`". O D-R1 a D-R4 já constam como ratificados.
- **Parte A · Dívidas R79-09/R79-10** (D-S2b-5): `binding_key`, guarda e digest, e um único helper de transições padrão em `runtime.py`.
- **Parte B · Cadeia estendida**:
  - os registros da D-S2b-3;
  - a função de suporte do contrato;
  - o módulo `sawe.binding` com as tabelas V e Q;
  - os dois hosts declarando seus registros;
  - a resposta estendida;
  - a doc da S-2b.

**Não entra:**

- parâmetros tipados, PDDL exportado, busca, catálogos (D-S2b-1);
- `domain.json` v1, journal v1, `next`, `dispatch`, `context`, `reconcile`, `track`;
- F03/CLIPS de efeito (`contracts.clp`, `witnesses.clp`, módulos de `sawe_dev`), OPA/Rego, as tabelas e os `.clp` da S-1b2;
- recuperação de recibo (S-1b3);
- execução guiada pelo plano, ou qualquer efeito de `bound` sobre autorização ou decisão;
- tornar `--bindings` padrão. A flag continua opt-in;
- instanciar, chamar ou testar uma implementação, um verificador ou um observador para responder ao vínculo. Tudo é lido de registros que o host compôs em código.

**Invariantes que não mudam:**

- O PDDL dos três casos estáveis fica byte a byte igual ao de `main`:
  - documents validated: `721209acbdce`/`6ad1464c7300`;
  - documents export: `721209acbdce`/`6bc8b1daa82f`;
  - software: `675d50fd2bb0`/`a022d696cffd`.
- `status`, `steps`, `pddl`, `comparison` e `reasons` de uma consulta com `--bindings` continuam iguais aos da consulta sem a flag (opção A da S-2a, B17).
- Os vínculos continuam conferidos antes de qualquer leitura (B13 e B14).
- `planning.py` não importa `planning_binding` (B15).
- O núcleo não conhece domínio (B12).

---

## 4. Tabelas V e Q

Uma linha por ação. Cada dimensão é um fato que Python calcula a partir dos registros do host, antes do julgamento.

| Dimensão | Valores | Como se calcula |
| --- | --- | --- |
| `capability` | `none`, `undeclared`, `declared` | `none`: a transição não tem capability. `undeclared`: o domínio não declara adapter para ela. `declared`: caso contrário. |
| `installed` | `exact`, `other_adapter`, `absent` | O par declarado está em `installed`; ou a capability está instalada sob outro adapter; ou nenhum dos dois. |
| `implementation` | `versioned`, `unversioned` | `implementations` tem uma versão válida para o par exato. |
| `contract` | `none`, `named` | A ação nomeia um contrato. |
| `verifier` | `supported`, `unsupported`, `absent` | A chave do contrato está em `verifiers` com `None`, com um código, ou não está lá. |
| `observer` | `installed`, `absent` | `observers` tem uma versão válida para o par exato. |

**Tabela V (status).** As linhas são mutuamente exclusivas pela construção dos padrões, não por saliência. A precedência é a ordem das linhas.

| Linha | Condição | `status` | Campos extras |
| --- | --- | --- | --- |
| V01 | capability `none` | `no_direct_capability` | — |
| V02 | capability `undeclared` | `capability_undeclared` | `expected`, `found` |
| V03 | declarada, instalada `absent` | `capability_not_installed` | `expected`, `found` |
| V04 | declarada, `other_adapter` | `adapter_mismatch` | `expected`, `found` |
| V05 | declarada, `exact`, `unversioned` | `implementation_unversioned` | `expected` |
| V06 | `exact`, `versioned`, contrato `named`, verificador `absent` | `contract_verifier_missing` | `implementation`, `contract` |
| V07 | `exact`, `versioned`, `named`, `unsupported` | `contract_not_supported` | `implementation`, `contract`, `why` |
| V08 | `exact`, `versioned`, `named`, `supported` | `bound` | `implementation`, `contract` |
| V09 | `exact`, `versioned`, contrato `none` | `bound` | `implementation` |

Distribuição nas 216 combinações: V01 72, V02 72, V03 24, V04 24, V05 12, V06 2, V07 2, V08 2, V09 6.

**Tabela Q (observabilidade).** É independente de V.

| Linha | Condição | `observable` |
| --- | --- | --- |
| Q01 | capability `none` | `null` (nada é executado diretamente) |
| Q02 | capability `undeclared` ou `declared`, observador `installed` | `true` |
| Q03 | capability `undeclared` ou `declared`, observador `absent` | `false` |

**Compatibilidade com a S-2a.** Com toda implementação `versioned` e nenhum contrato não suportado, V se reduz exatamente à S-2a. Os testes B01 a B20 só mudam no que a seção 5 lista.

**Fronteira.**

- `bindings_status` é `complete` se toda ação está em V01, V08 ou V09, e `broken` caso contrário.
- `observability_status` é `complete` se nenhuma ação está em Q03, e `partial` caso contrário.
- Uma ação em V01 que nomeia contrato continua V01. O campo `verification` (seção 5) ainda é preenchido, mas não muda o status.

---

## 5. Especificação

### Parte 0 · Doc pós-#80

1. `roadmap.md` (F06, "Em `main`"): a S-1b2 passa para "em `main` desde [#80](https://github.com/A11yDevs/sawe/pull/80), fora da tag `v0.8.0`". "Depois" passa a listar S-2b em revisão no seu próprio PR, S-1b3 e S-3.
2. `f06-planning-shadow.md`:
   - linha 125: "em revisão no seu próprio PR" vira "em `main` desde #80";
   - linha 188: "Em revisão no seu próprio PR, fora da tag `v0.8.0`" vira "Em `main` desde #80, fora da tag `v0.8.0`; chega na próxima tag".
3. `current.md`: se a S-1b2 aparecer como pendente, alinhe. Não crie seção nova.

### Parte A · R79-09 e R79-10 (D-S2b-5)

1. **`planning.binding_key(action, transition) -> tuple`**, pública, em `planning.py`. Ela devolve `(name, capability, human_only, contract, requires)`, com `requires` como tupla ordenada de pares.
   - `_bound(built)` passa a ser `[binding_key(a, t) for a, t in zip(built.actions, built.transitions)]`.
   - O comentário diz que `stage` fica de fora porque a leitura pode renomeá-lo.
2. **`planning_binding._definition`** passa a ser o sha256 de `binding_key`, serializado como JSON com chaves ordenadas. A entrada continua com `stage`, documentado como "estágio declarado, fora do digest da definição".
   - O `action_bindings_sha256` continua cobrindo a entrada inteira, `stage` incluído. Isso é intencional: é o digest do que foi dito, não da definição.
3. **`runtime.py`**: um único método estático, por exemplo `_default_transitions(profile) -> list[dict]` (validado), usado nos três lugares:
   - `_declared_transitions`;
   - `_names`;
   - o trecho perto da linha 1009.

   Cada um continua com o seu comportamento observável. O teste B25 confere isso.

### Parte B · Cadeia estendida

**B.1 · Suporte de uma definição de contrato** (P2). Nova função pública em `sawe.effect_verification.contracts`:

```python
def definition_unsupported(definition: Any, catalog: Catalog, rules: Mapping[str, int] | None = None) -> str | None
```

- Ela devolve por que um contrato **ainda não vinculado** não pode ser julgado pelo F03 instalado, ou `None` se pode.
- Os códigos são os de `unsupported`, no mesmo sentido:
  - `contract_form_not_supported`: a forma não é `{id, version, requires}`, ou o id e a versão são inválidos;
  - `effect_not_supported`: `_expression` recusa;
  - `rules_not_supported`: `_taken(rules)` não vazio.
- Ela reusa `_expression` e `_taken` sem duplicar lógica.
- Ela não substitui `unsupported`, que continua julgando o contrato vinculado na hora da verificação. Um teste (B31) confere que, para toda definição que `definition_unsupported` aceita, `bind(...)` seguido de `unsupported(...)` com as mesmas regras devolve `None`.
- Ela é reexportada por `sawe.contracts`, como as outras.

**B.2 · Registros e validação** (D-S2b-3). Em `planning_binding.check(...)`, três parâmetros keyword novos e obrigatórios: `implementations`, `verifiers` e `observers`. Os dois hosts e os testes passam a informá-los.

- `implementations` e `observers`: um mapeamento de par para `"id@versão"`.
  - O id casa `^[a-z][a-z0-9_.-]*$`.
  - A versão é um inteiro positivo sem zero à esquerda.
  - Uma entrada malformada é `PlanningError("type", "bindings.implementations[<adapter>/<capability>]", ...)`, e o mesmo com `observers`.
  - Uma entrada para um par não instalado é ignorada. O host pode ter uma tabela fixa, e a instalação depende de flags como `allow_dispatch`. B18 continua.
- `verifiers`: um mapeamento de `"contrato@versão"` para `None` ou um código.
  - Os códigos aceitos são os de B.1.
  - Outro valor é `PlanningError("type", "bindings.verifiers[<chave>]", ...)`.
- A validação é feita antes de qualquer leitura, como em B14. A ordem dos registros não muda nada, como em B10.

**B.3 · Módulo `sawe.binding`** (D-S2b-2).

- `planning_binding.py` vira o pacote `src/sawe/planning_binding/` (`__init__.py`, com o mesmo conteúdo público, mais `rules/binding.clp`).
- O `package-data` atual (`"*" = ["rules/*.clp"]`) já cobre o pacote. Os imports não mudam.
- O `.clp` parte de `prototipo/binding.clp`. Ajustes de nome e estilo são livres, desde que as linhas e as conclusões continuem as das tabelas.
- `bindings(...)` calcula as seis dimensões em Python, e um único `Rules(...).conclude` julga o catálogo inteiro, com os fatos `binding` e `observability` por ação.
  - É erro de programação (exceção, não resposta) se sair zero ou mais de um `binding`, ou zero ou mais de um `observability`, para uma ação.
- O resumo ganha `binding_rules: {"sawe.binding": 1}` e o digest do `.clp`, no mesmo formato do trace da S-1b2.
- As tabelas vão para `tests/fixtures/binding/tables.json`, gerado a partir de `prototipo/table.py`. O teste de paridade (B32) roda as 216 combinações uma a uma e as 216 num catálogo só.

**B.4 · Entrada de cada ação.** Os campos atuais continuam. Entram:

- `row`: a linha V que concluiu.
- `implementation`: `"id@versão"` ou `null`.
- `verification`: `null` sem contrato. Com contrato, `{"contract": "<id@v>", "status": "supported" | "unsupported" | "absent"}`, e mais `why` quando `unsupported`.
- `observable` (`true`, `false` ou `null`), `observer` (`"id@versão"` ou `null`) e `observable_row`.

O `status` é o da tabela V. `DIVERGENCES` ganha `implementation_unversioned`, `contract_verifier_missing` e `contract_not_supported`.

O resumo (`Checked.summary`) ganha:

- `observability_status`;
- `binding_rules`;
- `action_bindings_sha256`, que passa a cobrir os campos novos.

**B.5 · Hosts.**

- **Software (`sawe_orca`).** Constante `IMPLEMENTATIONS` em `runtime.py`:
  - `("orca", "dispatch_developer"): "sawe_orca.dispatch_developer@1"`;
  - `("github", "publish_review"): "sawe_orca.publish_review@1"`.

  Mais:
  - `observers`: `{("orca", "dispatch_developer"): "sawe_orca.reconciliation.observer@1"}` quando `execution_observer` não é `None`, e `{}` caso contrário;
  - `verifiers = {}`, porque o catálogo `dev.review-cycle@1` não nomeia contrato (`contracts=None`).
- **Documentos (`examples/documents`).** `IMPLEMENTATIONS = {("local", name): f"documents.{name}@1" for name in PRODUCES}`, filtrado pelo que está instalado.
  - `verifiers = {label: definition_unsupported(defn, EFFECTS, rules=RULES.versions)}` para cada contrato de `CONTRACTS`. Para `documents.export@1`, deve dar `None`.
  - `observers`: o par de cada capability que o observador de fixture declara. Se o `DocumentsHost` não tiver observador, `{}`.
- Os dois hosts montam esses registros num único lugar, perto de `self.capabilities`, e não no CLI. É o mesmo princípio do R79-04.

**B.6 · Doc.** Nova seção `<a id="s2b"></a>` em `f06-planning-shadow.md`, no formato das seções S-2a e S-1b2:

- o que é;
- tabelas V e Q;
- decisões D-S2b-1 a D-S2b-5, como propostas;
- o que não é: estar vinculado não autoriza nem decide, e observável não quer dizer acompanhado;
- limites: os registros são declarados pelo host e não verificados por execução; implementação versionada não prova comportamento.

Mais:

- a linha da S-2b no `roadmap.md` passa para "em revisão no seu próprio PR";
- uma linha em `current.md`, na tabela de recursos, só depois do merge. Neste PR, só a seção do F06 e o roadmap.

---

## 6. Matriz de aceite (continua a série B)

| ID | Parte | Exigido |
| --- | --- | --- |
| B21 | 0 | `roadmap.md` e `f06-planning-shadow.md` não dizem mais que a S-1b2 está em revisão (teste de texto, como os da doc da S-1b2). |
| B22 | A | `binding_key` é a única fonte da guarda e do digest. Por AST ou por identidade, `_bound` e `_definition` chamam `binding_key`. |
| B23 | A | **R79-10:** uma transição lida com um `requires` diferente do conferido, e o mesmo nome, capability, `human_only` e contrato, dá `bindings_changed`. Em `main@4c552cc`, o mesmo teste não daria. |
| B24 | A | **R79-09:** o mesmo catálogo com estágios declarados diferentes tem o mesmo `definition.sha256` em todas as ações. `stage` continua na entrada, e `action_bindings_sha256` muda. |
| B25 | A | Software com `transitions` ausente no perfil: `_declared_transitions`, `_names` e o caminho do `next` usam o mesmo helper e dão a mesma lista que em `main` para os perfis de fixture. |
| B26 | B | **Software, host completo** (`allow_dispatch=True`, publicação, observador de fixture): todas as ações V01 ou V09. `request_correction` com `implementation: "sawe_orca.dispatch_developer@1"`, `observable: true`. `bindings_status: complete`, `observability_status: complete`. |
| B27 | B | **Software sem observador:** os mesmos status de B26, `request_correction` com `observable: false` e Q03, `observability_status: partial`. `bindings_status` continua `complete`, e plano e comparação são iguais. |
| B28 | B | **Implementação ausente:** um par instalado sem entrada em `implementations` dá V05 `implementation_unversioned`, `bindings_status: broken`, e plano igual ao da consulta sem a flag. |
| B29 | B | **Documentos:** `export_document` com `contract: "documents.export@1"`, `verification.status: "supported"`, V08 `bound`. As demais ações com capability ficam em V09. |
| B30 | B | **Contrato não julgável:** documentos com uma definição de contrato cujo efeito é desconhecido do catálogo (fixture de teste) dão V07 `contract_not_supported` com `why: "effect_not_supported"`. Sem a chave em `verifiers`, V06 `contract_verifier_missing`. |
| B31 | B | Para os contratos de fixture que `definition_unsupported` aceita, `unsupported(bind(...))`, com as mesmas regras, é `None`. Para cada código de recusa de `definition_unsupported`, há um caso. |
| B32 | B | **Paridade:** `binding.clp` contra `tests/fixtures/binding/tables.json`, nas 216 combinações uma a uma e as 216 num catálogo só. Exatamente um `binding` e um `observability` por ação, com a linha e o valor da tabela. |
| B33 | B | **Registros malformados** (versão `0`, `"x@01"`, id com maiúscula, par que não é tupla, código de verificador desconhecido) dão `invalid_model` com o `path` da seção B.2, sem nenhuma leitura (fakes que falham se chamados, como em B14). |
| B34 | B | Uma implementação ou um observador declarado para um par não instalado é ignorado: B18 continua igual. |
| B35 | B | A ordem dos três registros novos não muda `action_bindings_sha256`, como em B10. |
| B36 | B | `action_bindings_sha256` muda quando só a versão de uma implementação muda, ou quando só a do observador muda. |
| B37 | B | O resumo traz `binding_rules` com o nome, a versão e o digest de `binding.clp`. O digest muda se o `.clp` muda (teste com cópia alterada). |
| B38 | B | O núcleo continua sem domínio: `planning_binding` não importa `sawe_dev`, `sawe_orca` nem `examples` (B12 estendido ao pacote), e `planning.py` não importa `planning_binding` (B15). |
| B39 | B | **Nada é instanciado nem chamado:** com fakes que falham se chamados no lugar do dispatcher, do publicador e do observador, `plan --bindings` responde B26 sem chamar nenhum deles para o vínculo. O observador só é chamado depois, pela S-1b1, como antes. |
| B40 | regressão | B01 a B20, S-1a, S-1b1 e S-1b2 passam. Só as expectativas de B01, B16 e B17 sobre a forma da entrada e o digest podem mudar, pelos campos novos. Cada mudança é listada no relatório. Os digests PDDL ficam iguais. |

**Mutações focais (a suíte deve detectar todas):**

1. V05 removida: um par sem implementação fica `bound` (B28, B32).
2. V09 sem o padrão `contract "none"`: um contrato não julgável fica `bound` (B30, B32).
3. V07 concluindo `bound` (B30, B32).
4. V04 casando também `absent` (B32, B02 e B03).
5. Q02 sem a restrição de capability: uma ação V01 fica observável (B32).
6. `observable` entrando no cálculo de `bindings_status` (B27).
7. `binding_key` sem `requires` (B23).
8. `stage` de volta ao `definition.sha256` (B24).
9. Uma implementação para par não instalado vira erro (B34, B18).
10. `definition_unsupported` sem a verificação de regras tomadas (B31).
11. Os campos novos fora do `action_bindings_sha256` (B36).
12. Um dos três lugares de `runtime.py` voltando a montar as transições por conta própria (B22 ou B25, por AST).

---

## 7. Gates

- `SAWE_REQUIRE_OPA=1 python -m pytest -q`: tudo verde. Referência: a contagem de `main@4c552cc` mais os testes novos.
- `opa check --strict` e `opa test -v` nos três diretórios de políticas (comandos em `AGENTS.md`).
- `git diff --check` limpo.
- Digests PDDL dos três casos estáveis iguais aos da seção 3.
- As tabelas e os dois `.clp` da S-1b2 sem diff em relação a `main@4c552cc`.
- `tests/fixtures/binding/tables.json` igual ao gerado por `prototipo/table.py`. Se a tabela precisar mudar, pare e reporte antes de mudar o oráculo.
- CI 10/10 na PR.

---

## 8. Entrega

- Branch nova a partir de `main@4c552cc` e uma PR nova, em rascunho ou pronta, a critério do Developer. Push normal, sem force-push.
- A descrição da PR traz:
  - o problema P1 a P4;
  - as decisões D-S2b-1 a D-S2b-5, marcadas como propostas;
  - as tabelas V e Q;
  - a matriz B21 a B40, com o resultado;
  - as mutações 1 a 12, todas detectadas;
  - os gates;
  - o que fica fora: parâmetros tipados, S-1b3 e S-3.
- Não comente em PRs ou issues, não peça review e não faça merge. Merge, tag e release são do mantenedor.
- O relatório final ao mantenedor traz:
  - a PR e o HEAD;
  - o resultado de cada gate e a contagem de testes;
  - cada desvio desta especificação, com a justificativa;
  - cada teste existente cuja expectativa mudou, com o motivo.
