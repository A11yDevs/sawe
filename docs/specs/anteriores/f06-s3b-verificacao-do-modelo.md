# SAWE — S-3b: IR v1 fail-closed na forma (R83-01) e verificação de um modelo emitido

> **Registro histórico.** Implementada na [#84](https://github.com/A11yDevs/sawe/pull/84) e publicada na `v0.9.0`. O texto é o entregue ao Developer: branches, commits de base e "propostas" são os daquele dia. O estado vigente está em [current.md](../../architecture/current.md). Pastas `sawe-*/`, `prototipo/` e arquivos `sawe-*` citados não estão no repositório.

**Data:** 21/12/2026. **Autor:** agente Arquiteto. **Destinatário:** agente Developer.

**Base:** `main@781302c`, o merge da [#83](https://github.com/A11yDevs/sawe/pull/83) (S-3a). Esse merge ratificou D-S3a-1 a D-S3a-5. O trabalho vai numa branch nova a partir dela, por exemplo `feat/s3b-model-verification`, e numa PR nova.

**Origem:**
- O achado R83-01 da revisão da #83, de severidade baixa, adiado para a S-3b. O `planning_ir.validate` não é fail-closed na forma:
  - uma IR sem `facts` sai como `KeyError`, não como `IRError`;
  - um efeito com `value: "x"` é aceito.
- A D-S3a-1 (ratificada) previa uma S-3b com parâmetros tipados, IR v2, PDDL novo e o ensaio A15 repetido. A seção 0 explica por que esta especificação propõe outro recorte. O recorte está na D-S3b-1, que **altera uma decisão ratificada e por isso depende do mantenedor**.
- A SEP v1 de extensibilidade (`sawe-sep-extensibilidade-v1-2026-12-21.md`) foi usada **só como guia**: ela não foi ratificada e nada aqui é exigido por ela. Três ideias dela orientaram o recorte:
  - §9: um estágio só avança com caso de uso real e oráculo;
  - §5.5: a IR é o modelo e o PDDL é uma renderização dela;
  - §8: reprodutibilidade por digest.

**Protótipo:** a pasta `prototipo/`, também em `prototipo.zip`, tem quatro arquivos:
- `form.py`: o `check_form`, o `checked` (forma, depois conteúdo), a tabela M e o `verify`;
- `check.py`: verifica os três golden, adultera cada um, aplica 14 malformações e cobre as 36 combinações de M e as oito recusas da S3A-04;
- `parity.py`: roda a suíte inteira de `main` com o `validate` trocado por forma mais conteúdo;
- `sawe-s3b-tabela-m-2026-12-21.json`: a tabela M com as 36 combinações.

**O que o protótipo mostra em `main@781302c`.** `PYTHONPATH=src python prototipo/check.py` dá o seguinte:
- **Golden:** os três golden dão `verified` (M06). PDDL adulterado dá M04, IR adulterada dá M03, `model.ir` `@2` dá M02 `ir_version`, e um arquivo sem `pddl` dá M06 com `pddl: absent`.
- **Malformações:** as 14 dão `IRError` com código e caminho. Nenhuma dá outra exceção.
- **Tabela M:** as 36 combinações têm exatamente uma linha cada. A distribuição é M01 18, M02 9, M03 3, M04 2, M05 2 e M06 2.
- **S3A-04:** as oito recusas mantêm o código.

`PATH=<opa>:$PATH SAWE_REQUIRE_OPA=1 PYTHONPATH=src:tests:examples/documents python prototipo/parity.py` deu **2973 passed, 11 skipped**, a mesma contagem de `main`. A forma foi conferida em 308 pares de IR, e nada que um catálogo real constrói foi recusado.

O protótipo não é código do repositório.

Antes de começar, confira o estado vivo. Pare e reporte antes de editar se:
- `main` não estiver em `781302c`;
- houver PR aberta que toque `src/sawe/planning_ir.py`, `planning.py` ou `cli.py`; ou
- o mantenedor tiver escolhido, para a D-S3b-1, outra opção que não a S-3b enxuta. Nesse caso, espere uma especificação nova.

---

## 0. Por que não os parâmetros tipados agora

A D-S3a-1 apontou os parâmetros tipados para a S-3b. Ao preparar a S-3b sobre `main@781302c`, o Arquiteto não encontrou caso de uso real nem oráculo para eles:

- **Os dois catálogos são proposicionais.**
  - `dev.review-cycle@1` planeja uma Work Unit por consulta.
  - `documents.export@1` também.
  - Nenhuma ação deles age sobre "um de vários objetos".
  - Parametrizar exigiria reescrever transições, fatos e as citações da S-1a só para que a IR tivesse o que dizer.
- **Sem caso real, não há oráculo.** Hoje o oráculo forte são os bytes do PDDL e o plano da busca em Python, conferido pelo Fast Downward no A15. Um PDDL tipado sem catálogo que precise dele trocaria esse oráculo por um que nós mesmos escreveríamos.
- **A f06 diz que um agente externo propõe objetivos tipados, nunca fragmentos de IR ou de PDDL.** Isso é composição de problema. Não é ação parametrizada.

O que a S-3a deixou de fato pendente é outra coisa:
- o R83-01: a IR não é fail-closed na forma;
- a utilidade da IR para quem a recebe. Um consumidor pode guardar a resposta de `sawe plan --ir --pddl`, mas não tem como provar depois que aquele modelo é bem-formado e que aquele PDDL é o dele.

A proposta é que a S-3b feche essas duas coisas sem mudar um byte do que o SAWE já emite. Os parâmetros tipados, a IR v2 e o PDDL novo ficam para uma fatia posterior, chamada aqui de S-3c, aberta quando um catálogo precisar deles.

---

## 1. Problema

- **P1 (R83-01).** Uma IR malformada escapa do `validate` de dois jeitos:
  - como exceção de Python, por exemplo `KeyError: 'facts'` ou `TypeError` num `value` que não pode ser comparado;
  - ou passa sem recusa: efeito com `value: "x"`, `symbol` que não é `symbol(id)`, `requirements` com `:typing`, `problem.name` de outro par.

  Pelos caminhos de hoje isso não acontece, porque o `plan()` só valida o que ele mesmo constrói. Mas o `validate` é a fronteira declarada da IR, e com a P2 ele passa a receber IR vinda de um arquivo.
- **P2.** Não há como verificar um modelo emitido. Os digests de `model` e de `pddl` estão na resposta, mas ninguém os recalcula. Um arquivo adulterado, ou um PDDL de outra IR, passa por bom.
- **P3.** A doc ainda diz que a S-3a está "em revisão" e que D-S3a-1 a D-S3a-5 estão "pendentes de ratificação". O roadmap anuncia a S-3b como "parâmetros tipados, IR v2 e PDDL novo".

---

## 2. Decisões (propostas pelo Arquiteto, pendentes de ratificação pelo mantenedor)

- **D-S3b-1. Recorte da S-3b.** Proposta pelo Arquiteto, pendente de ratificação pelo mantenedor. **Altera a D-S3a-1, já ratificada.**
  - A S-3b fecha a forma da IR v1 (R83-01) e verifica um modelo emitido.
  - Os parâmetros tipados, a IR v2, o PDDL novo e o A15 repetido passam a uma S-3c, aberta só quando um catálogo tiver um caso real e um oráculo para eles.
  - O mantenedor decide no cartão desta entrega.
- **D-S3b-2. `validate` fail-closed na forma.** Proposta pelo Arquiteto, pendente de ratificação pelo mantenedor.
  - O `planning_ir.validate` confere a forma antes do conteúdo, na mesma função, e todo chamador fica coberto.
  - A ordem das checagens é:
    1. a versão (`ir_version`);
    2. a forma (seção 4);
    3. as checagens de conteúdo da S-3a, sem mudança.
  - Há três códigos novos: `ir_form`, `effect_value` e `symbol_mismatch`.
  - Os oito códigos da S-3a continuam valendo para as mesmas entradas da S3A-04. Duas entradas que hoje caem em outro código passam a `fact_value`:
    - um `init` com valor não booleano, que hoje é `init_not_exclusive`;
    - uma meta com valor não booleano, que hoje é `undeclared_fact`.
  - Isso é uma mudança de código para duas malformações que nenhum caminho do `plan()` produz e nenhum teste de `main` exercita (`parity.py`).
- **D-S3b-3. `planning_ir.verify`.** Proposta pelo Arquiteto, pendente de ratificação pelo mantenedor.
  - É uma função pura. Ela recebe a resposta de `sawe plan --ir`, com ou sem `--pddl`, e conclui pela tabela M.
  - Ela revalida o modelo, recalcula os digests da IR, renderiza o PDDL da IR e compara com o que foi guardado. O que foi guardado pode ser texto, digest ou os dois.
  - Ela nunca planeja, nunca lê o catálogo e nunca confia num digest guardado sem recalculá-lo.
- **D-S3b-4. `sawe model verify FILE`.** Proposta pelo Arquiteto, pendente de ratificação pelo mantenedor.
  - É um comando do núcleo, presente em toda composição.
  - `model` entra em `COMMANDS`, ficando reservado contra namespaces de extensão.
  - O comando:
    - lê só o arquivo;
    - não pede `--profile`;
    - não abre o journal, não lê `pilot.json`, não lê perfis e não escreve nada.
  - Sai com código 0 só em `verified` e 1 em qualquer outro caso.
- **D-S3b-5. A tabela M é o oráculo, em Python.** Proposta pelo Arquiteto, pendente de ratificação pelo mantenedor.
  - A tabela fica em `tests/fixtures/planning/model_verification.json`, com as dimensões, as linhas e as 36 combinações.
  - Há paridade entre o `verify` e a tabela.
  - Não há módulo CLIPS. A tabela tem quatro dimensões e precedência linear, sem regra que dependa de outra. Um módulo novo traria versão e trace ao núcleo sem ganho de clareza. Se a tabela crescer e passar a ter interação entre dimensões, isso se revê.

---

## 3. Escopo

**Parte 0: doc depois da #83.**
- `docs/architecture/f06-planning-shadow.md`:
  - S-3a "em `main` desde [#83]";
  - D-S3a-1 a D-S3a-5 "ratificadas pelo mantenedor no merge da #83 (21/12/2026)";
  - a D-S3a-1 ganha uma nota de que o recorte da S-3b foi revisto pela D-S3b-1.
- `docs/architecture/roadmap.md`: a S-3a passa a "Em `main`", e a S-3b é descrita como nesta especificação.
- A tag continua sendo `v0.8.0`. S-1b2, S-2a, S-2b, S-1b3 e S-3a estão fora dela.

**Parte A: forma (R83-01).**
- Em `src/sawe/planning_ir.py`, uma função `check_form(domain, problem)` com as regras da seção 4. Ela é pública, para que o `verify` e os testes a citem.
- O `validate` a chama antes do conteúdo.
- O `plan()` não muda: ele já chama `validate`.

**Parte B: verificação.**
- `planning_ir.verify(saved) -> dict`, pura, com a saída da seção 5.
- Em `src/sawe/cli.py`:
  - o comando `model verify FILE` (subparser `model`, com `verify` sob ele) e o handler `_verify_model`;
  - `"model"` em `COMMANDS`;
  - o código de saída da seção 5.
- A tabela M fica em `tests/fixtures/planning/model_verification.json`, a partir de `prototipo/sawe-s3b-tabela-m-2026-12-21.json`.

**O que não muda:**
- a IR v1 (nome, versão, chaves, forma canônica e digests);
- o PDDL e os três golden;
- a resposta de `sawe plan`, com ou sem `--ir` e `--pddl`;
- a busca;
- os catálogos;
- as tabelas e os `.clp` de S-1b2, S-2b e S-1b3.

---

## 4. Forma da IR v1 (`check_form`)

Código `ir_form`, salvo onde se indica outro. O caminho usa índice (`domain.actions[2].effects[0].value`).

| Onde | Exigido |
| --- | --- |
| cada parte | Objeto. Primeiro `ir`, `version` e `part` iguais aos de `sawe.planning-ir@1` (senão `ir_version`, como hoje). Depois, exatamente as chaves da parte: `domain` = `ir, version, part, name, catalog, requirements, facts, actions`; `problem` = `ir, version, part, domain, name, goal, init, allowed`. |
| `domain.name`, `problem.domain`, `problem.name` | Texto `[a-z][a-z0-9-]*`. |
| ids (fatos, ações, meta, `allowed`, `catalog.id`) | Texto `[a-z][a-z0-9_.-]{0,63}`. |
| `domain.catalog` | Exatamente `id` e `version`. A versão é `int`, nunca `bool`, e vale ≥ 1. |
| `domain.requirements` | Exatamente `[":strips"]`. |
| `domain.facts[i]` | Exatamente `id` e `symbol`. `symbol == symbol(id)`, senão `symbol_mismatch`. |
| `domain.actions[i]` | Exatamente `id, symbol, parameters, requires, effects`. `symbol == symbol(id)`, senão `symbol_mismatch`. `parameters` é lista; uma lista não vazia continua `parameters_unsupported`, no conteúdo. |
| `requires[j]`, `init[j]`, `goal.facts[j]` | Exatamente `fact` e `value`, com `value` `true` ou `false` (senão `fact_value`). |
| `effects[j]` | Exatamente `fact` e `value`, com `value` `true`, `false` ou `null` (senão `effect_value`). |
| `problem.goal` | Exatamente `id` e `facts`. |
| `problem.name` | Igual a `domain.name + "-" + symbol(goal.id)`. O nome vem da **parte `domain`**, não de `problem.domain`, para que um problema de outro domínio continue `domain_mismatch` (S3A-04). |
| `problem.allowed` | Lista de ids. |

Comparação de valores: por identidade (`is True`, `is False`, `is None`). `1` e `0` não são booleanos.

---

## 5. Verificação (`verify` e `sawe model verify`)

**Entrada.**
- A resposta de `sawe plan` como foi emitida, um objeto com `model` e, se houver, `pddl`.
- `model` precisa de:
  - `ir`;
  - `domain_sha256` e `problem_sha256`;
  - as partes `domain` e `problem`, que só vêm com `--ir`.
- `pddl` pode ter `domain` e `problem`, os textos que vêm com `--pddl`, e os digests, que vêm sempre.
- Outras chaves da resposta são ignoradas. O `verify` não confere o plano nem o `status`.

**Dimensões e tabela M.** As linhas estão em ordem de precedência; vale a primeira que casa.

| Dimensão | Valores |
| --- | --- |
| `model` | `present`: `model` é objeto com `domain` e `problem`. `absent`: qualquer outra coisa. |
| `form` | `ok`; `refused`: `model.ir` não é `sawe.planning-ir@1` (`ir_version`, caminho `model.ir`), ou `validate` recusa. |
| `ir_digests` | `equal` ou `differ`, os dois digests guardados contra os recalculados; `absent`, se faltar algum guardado. |
| `pddl` | `equal` ou `differ`: cada texto e cada digest guardado contra a renderização; `absent`, se nada foi guardado. |

| Linha | Quando | `status` | `code` |
| --- | --- | --- | --- |
| M01 | `model` `absent` | `invalid` | `model_missing` |
| M02 | `form` `refused` | `invalid` | o código do `IRError` (com `path`) |
| M03 | `ir_digests` `differ` | `mismatch` | `ir_digest` |
| M04 | `pddl` `differ` | `mismatch` | `pddl` |
| M05 | `ir_digests` `absent` | `incomplete` | `ir_digest_absent` |
| M06 | demais | `verified` | — |

Com `model` `absent` ou `form` `refused`, as dimensões `ir_digests` e `pddl` ficam `absent`, porque nada é recalculado sobre uma IR recusada.

**Saída.** É um objeto com estas chaves:
- `status` e `row`;
- `code`, exceto em M06;
- `path`, só em M02;
- `facts`, com as quatro dimensões;
- `computed`, quando a forma passou: `{"model": {domain_sha256, problem_sha256}, "pddl": {domain_sha256, problem_sha256}}`, recalculados.

A saída nunca repete as partes da IR nem os textos do PDDL.

**Comando.** `sawe model verify FILE`.
- Lê `FILE` em UTF-8 como JSON, recusando `NaN` e `Infinity` (`parse_constant`).
- Um arquivo ilegível, um JSON inválido ou um JSON que não é objeto dá `status: error` pelo `_failed`, com saída 1 e sem traceback.
- Saída 0 só em `verified`. `invalid`, `mismatch` e `incomplete` saem com 1.
- Funciona sem `--profile`, sem `--config-dir` existente e sem `--state-dir` existente.
- Não cria nem abre o journal.

**Leitura das linhas.**
- M05 é `incomplete`, não `verified`. Uma IR sem os digests guardados pode ser bem-formada, mas não prova que é a que foi emitida.
- M06 com `pddl` `absent` é `verified`. O que se verificou foi o modelo, e `facts.pddl` diz que o PDDL não foi comparado. A resposta de `sawe plan` sempre traz os digests do PDDL, então isso só acontece com um arquivo editado à mão.

---

## 6. Resposta de quatro linhas (guia SEP §12, não requisito)

- **Fronteira:** núcleo `sawe`, só em `planning_ir.py` e `cli.py`. Nenhum domínio, host ou extensão muda.
- **Contrato:** a IR v1 não muda. São três códigos de recusa novos e um comando que só lê, com a tabela M como contrato da resposta.
- **Configuração e operações existentes:** nenhuma muda. As respostas de `sawe plan` ficam iguais byte a byte, e `model` passa a ser nome reservado de comando.
- **Teste:** golden, a varredura de malformações, a paridade da tabela M e a suíte de `main` rodando com a forma conferida (`parity.py`).

---

## 7. Matriz de aceite

| ID | Parte | Exigido |
| --- | --- | --- |
| S3B-01 | 0 | Teste de texto: a doc diz que a S-3a está em `main` desde #83 e que D-S3a-1 a D-S3a-5 foram ratificadas no merge da #83. O roadmap não descreve mais a S-3b como "parâmetros tipados". |
| S3B-02 | A | Cada uma das 14 malformações de `prototipo/check.py`, aplicadas a um par real, dá `IRError` com o código **e o caminho** mostrados pelo protótipo. |
| S3B-03 | A | **Varredura fail-closed.** Num par real, para cada caminho de chave e de índice, há dois testes: apagar a chave e trocar o valor por cada um de `None, 0, 1, True, "x", [], {}`. Toda troca que muda a IR dá `IRError` ou passa no `validate` e renderiza. Nunca dá outra exceção. A varredura é determinística e vem num só teste parametrizado por parte. |
| S3B-04 | A | Os testes da S3A-04 passam **sem mudar uma linha**, incluindo o de `domain_mismatch`, que só muda `problem.domain`. As duas mudanças de código da D-S3b-2 (`init` e meta não booleanos passam a `fact_value`) têm um teste cada. |
| S3B-05 | A | O `plan()` não muda: os três golden ficam iguais byte a byte, e a varredura da S-3a continua igual. Por AST, o `validate` chama `check_form` antes de qualquer acesso a `domain["facts"]`. |
| S3B-06 | B | Os três golden, montados como resposta de `sawe plan --ir --pddl`, dão `verified` (M06). `computed` é igual a `digests.json`. |
| S3B-07 | B | **Paridade da tabela M:** as 36 combinações de `model_verification.json` levam à linha da tabela. Para cada linha M01 a M06, um arquivo real confere `status`, `row`, `code`, `path` (em M02) e as quatro `facts`, não só linha e código. Entre eles: PDDL adulterado num caractere (M04), `allowed` sem a última ação (M03), `model.ir` `@2` (M02, `ir_version`, `model.ir`), digests da IR apagados (M05), resposta sem `--ir` (M01) e `invalid_model` (M01). |
| S3B-08 | B | **CLI:** `sawe model verify` está presente em toda composição de teste (núcleo, software e documentos) e `"model"` está em `COMMANDS`. Num `HOME` temporário com `--config-dir` e `--state-dir` inexistentes, o comando sai com 0 em M06 e com 1 em M01 a M05. Depois da execução, nenhum dos dois diretórios existe e nenhum arquivo foi criado. Ida e volta: a saída de `sawe plan --ir --pddl` de um caso documental gravada em arquivo dá 0, e a mesma com `--ir` sem `--pddl` também dá 0 (PDDL comparado por digest). |
| S3B-09 | B | JSON inválido, `NaN`, lista no topo e bytes não UTF-8 dão `status: error`, saída 1, sem traceback. A mensagem não repete o conteúdo do arquivo. |
| S3B-10 | A, B | `planning_ir` não importa domínio, host nem as fatias S-1 e S-2. Os testes de palavras de domínio de `test_packaging` passam sem exceção. |
| S3B-11 | regressão | S-1a, S-1b1, S-1b2, S-1b3, S-2a, S-2b e S-3a passam sem mudança de expectativa, salvo as duas da S3B-04. As tabelas e os `.clp` não têm diff. O A15, quando habilitado, continua igual. |

**Mutações focais (a suíte deve detectar todas):**
1. O `validate` sem chamar `check_form` (S3B-02, S3B-03).
2. `effects` aceitando qualquer valor (S3B-02: `effect_value`).
3. O `problem.name` conferido contra `problem.domain` em vez de `domain.name` (S3B-04: o `domain_mismatch` vira `ir_form`).
4. O `verify` confiando no digest do PDDL guardado sem renderizar (S3B-07: o PDDL adulterado com digest original passaria).
5. O `verify` comparando os digests da IR guardados com eles mesmos (S3B-07: M03).
6. M05 saindo com 0 (S3B-08).
7. `sawe model verify` acessando `ctx.journal` ou `ctx.layout.profile` (S3B-08: o diretório de estado passa a existir).
8. O `verify` aceitando `model.ir` diferente de `sawe.planning-ir@1` (S3B-07: M02).

---

## 8. Gates

- `SAWE_REQUIRE_OPA=1 python -m pytest -q`, tudo verde. A referência é `main@781302c`, com 2973 passed, mais os testes novos.
- `opa check --strict` e `opa test -v` nos três diretórios de políticas.
- `git diff --check`.
- Os três golden sem diff, e `git diff main -- tests/fixtures/planning/golden/` vazio.
- `prototipo/check.py` rodando sobre a branch com os mesmos resultados. A ideia é trocar `form.checked` por `planning_ir.validate`, e isso pode ir no relatório.
- As tabelas e os `.clp` de S-1b2, S-2b e S-1b3 sem diff.
- CI 10/10.

---

## 9. Fora de escopo

- Parâmetros tipados, tipos, objetos, IR v2, PDDL novo e o A15 repetido: vão para a S-3c, se D-S3b-1 for ratificada.
- Importar IR ou PDDL de fora para **planejar**. O `verify` só lê e compara, e o resultado dele nunca alimenta `plan`, `next` nem `dispatch`.
- O digest composto da SEP §8 (catálogo, perfil, versões de regras e IR). A S-3b verifica um modelo, não a proveniência completa de uma consulta.
- Gravar verificações no journal, assinar modelos e comparar um modelo com o catálogo instalado.
- Agentes externos propondo objetivos.
- Módulo CLIPS para a tabela M (D-S3b-5).
- Tag ou release. A recomendação do Arquiteto segue sendo `v0.9.0` com S-1b2, S-2a, S-2b, S-1b3, S-3a e S-3b, mas a decisão é do mantenedor.

---

## 10. Entrega

- Branch nova a partir de `main@781302c`, PR nova e push normal, sem force-push.
- A descrição da PR traz:
  - P1 a P3;
  - as decisões D-S3b-1 a D-S3b-5, marcadas como propostas, com a D-S3b-1 dizendo que altera a D-S3a-1;
  - a seção 4;
  - a tabela M;
  - a matriz S3B-01 a S3B-11, com o resultado;
  - as mutações 1 a 8 e o teste que pegou cada uma;
  - os gates.
- Não comente em PRs ou issues, não peça review e não faça merge. Merge, tag e release são do mantenedor.
- O relatório final traz:
  - a PR e o HEAD;
  - os gates e a contagem de testes;
  - cada desvio, com a justificativa;
  - cada teste existente cuja expectativa mudou, com o motivo. Só se esperam as duas da S3B-04, e elas nascem como testes novos.
