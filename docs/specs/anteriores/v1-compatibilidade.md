# SAWE — #92: compatibilidade, upgrade e rollback 1.0.0 ↔ 0.9.0

> **Registro histórico.** Implementada na [#98](https://github.com/A11yDevs/sawe/pull/98) e publicada na `v1.0.0`. O texto é o entregue ao Developer: branches, commits de base e "propostas" são os daquele dia. O estado vigente está em [current.md](../../architecture/current.md). Pastas `sawe-*/`, `prototipo/` e arquivos `sawe-*` citados não estão no repositório.

**Data:** 22/12/2026. **Autor:** agente Arquiteto. **Destinatários:** agente Developer (Parte A) e operador (Parte B).

**Issue:** [#92](https://github.com/A11yDevs/sawe/issues/92), subissue do épico [#88](https://github.com/A11yDevs/sawe/issues/88). **Meta:** V1-06.

**Contrato:** [SEP-0001 §6.2](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0001-escopo-1.0.0.md#62-matriz-de-leitura-migração-e-rollback-v1-d4), com as verificações C-1 a C-5.

**Base:** `main@1823777`, merge da [#97](https://github.com/A11yDevs/sawe/pull/97).

**Protótipo:** `sawe-compat/prototipo/` (também em `prototipo.zip`).

---

## 0. Resposta à dúvida registrada

**A 0.9.0 lê um journal com o evento `guided_basis`, e o rollback não exige restaurar a cópia.** A dúvida ainda estava aberta: G-1 e G-2 só tinham testado a leitura pela própria versão nova, e a C-5 tinha sido conferida à mão. Testei com a wheel da `v0.9.0` e a da `main@1823777`:

- A 0.9.0 abre o journal, mostra o evento sem interpretá-lo e não muda nenhum byte ao ler.
- Ela também **continua** o que a versão nova começou: acompanha até `committed`, publica o parecer, recupera uma operação incerta, encerra e despacha de novo.
- Nos 12 estados guiados testados, as respostas das duas versões são iguais, fora duas diferenças esperadas (§1, P-b).

Nada em `src/` precisa mudar. A matriz da SEP-0001 se confirma como está escrita.

| Verificação | Resultado no protótipo |
| --- | --- |
| C-1 | Passou: 11 journals escritos pela 0.9.0, lidos e continuados pela candidata |
| C-2 | Passou: 12 journals guiados, lidos e continuados pela 0.9.0 |
| C-3 | Passou: grants escritos pela 0.9.0 valem na candidata (cinco capacidades exatas e um escopado); o de outra revisão é negado nela |
| C-4 | Passou: com perfil `@1`, as respostas são iguais; catálogo, contratos e regras da 0.9.0 não mudaram |
| C-5 | Passou: `plan` com `@2` dá código 1 na 0.9.0, sem mudar o journal |
| Ensaio sobre journal real | **Falta.** Só o operador tem o arquivo (Parte B) |

## 1. O que o ensaio encontrou

- **P-a. O SHA da wheel depende dos modos dos arquivos.** Extraída com permissões de grupo, a `v0.9.0` dá outro SHA-256 com o mesmo conteúdo. Com `umask 022` e `tar --no-same-permissions`, ela dá o de referência, `ea1039f9…3858e`, também no Linux.
- **P-b. Com o perfil em `@2`, a 0.9.0 perde só duas coisas.** `plan` é recusado; `next` e `context` respondem, mas mostram `capability: null` em `request_reassessment`. Com o perfil de volta em `@1`, tudo fica igual.
- **P-c. Subir para a 1.0.0 não liga o passo guiado de software.** Com o perfil em `@1`, `sawe step` responde `blocked`. É preciso passar o perfil para `@2`.
- **P-d. Copiar só o `journal.db` pode perder escritas.** Se um processo foi interrompido, parte delas ainda está no `journal.db-wal`. No teste, a cópia simples perdeu um evento, e o `.backup` do SQLite, não.
- **P-e. Há uma exceção pequena à linha "Perfil: sem mudança".** Um perfil com `transitions` próprias que traga uma chave `purpose` malformada, ou sem `capability`, era aceito pela 0.9.0, que ignorava a chave. A 1.0.0 o recusa. Nenhum perfil do repositório usa isso.
- **P-f. A 0.9.0 não avisa para publicar antes do `track`.** Voltar com uma reavaliação aberta funciona, mas sem o `awaits: "publication"` é fácil fechar a janela de publicação. É a razão prática para manter a regra da matriz: fechar as operações guiadas antes de voltar.

## 2. Decisões (propostas pelo Arquiteto; ratificadas no merge da Parte A)

- **D-CP-1. Rollback sem restauração.** A linha "Journal" da matriz fica como está. A cópia antes do upgrade continua obrigatória, como precaução, e não como etapa do rollback.
- **D-CP-2. Comparar as wheels, não o código.** Cada ato roda num processo com o Python do venv da sua versão. A 0.9.0 é construída do commit `27c7ec2`, porque não há wheel anexada à release.
- **D-CP-3. Obrigatório na CI, opcional no computador.** Sem as duas wheels, os testes são pulados. Com `SAWE_REQUIRE_COMPAT=1`, a falta delas é erro.
- **D-CP-4. O ensaio sobre journal real é do operador** e roda sobre a wheel candidata. O script fica fora do repositório, como os kits dos pilotos.
- **D-CP-5. P-e é documentada, não corrigida.** Aceitar a chave malformada enfraqueceria uma validação de G-2 por um caso que ninguém usa.

## 3. Parte A: escopo da PR

| Arquivo | Mudança |
| --- | --- |
| `tests/compat/` (novo) | Os scripts que cada versão executa e o que constrói as duas wheels |
| `tests/test_compatibility.py` (novo) | A matriz do §4 |
| `.github/workflows/compatibility.yml` (novo) | Um job, em `push` e `pull_request` (§3.1) |
| `README.md` | Só a entrada "1.0.0" em "Moving between versions" (§3.2) |
| `docs/architecture/current.md` | Uma seção própria, "Compatibilidade 1.0.0 ↔ 0.9.0", antes de "Política e regras" |

`src/`, `ci.yml`, `pyproject.toml`, SEPs, Rego, `.clp`, golden e `PINNED` ficam sem diff. **Se um teste só passar mudando `src/`, pare e reporte:** seria uma incompatibilidade que o protótipo não viu.

A seção do `current.md` traz o resultado de C-1 a C-5, as D-CP como propostas, P-b, P-e e o que falta (o ensaio). Ela não diz que V1-06 está cumprida.

### 3.1 CI
- `checkout` com `fetch-depth: 0`, porque o commit da `v0.9.0` precisa estar no clone.
- Python 3.13 e OPA 1.23.2, como no job `package`.
- A candidata é `git archive HEAD`; os testes rodam com `SAWE_REQUIRE_COMPAT=1`.
- O log mostra o SHA-256 das duas wheels. **Não o compare com o de referência:** ele muda com a versão do `setuptools`.
- A CI passa de 10 para 12 verificações.

### 3.2 Entrada "1.0.0" do README
Texto de partida, em inglês como as outras:

> - 1.0.0 (not released yet; this describes `main`; journal format unchanged): `user_version=1`, authorization files and `dev.review-cycle@1` profiles keep their meaning. Before upgrading, close or reconcile open operations and keep a copy of the journal made with SQLite's `.backup` (copying `journal.db` alone may lose what is still in `journal.db-wal`). Guided steps in software need a profile with `"planning": "dev.review-cycle@2"`; with `@1`, `sawe step` answers `blocked`. A profile with its own `transitions` is now refused if one has a malformed `purpose`, or one without a `capability`; 0.9.0 ignored that key. Going back to 0.9.0: with 1.0.0, publish the reviews still owed, then track or close the guided operations; set the profile back to `@1`; install 0.9.0. The journal does not need to be restored: 0.9.0 reads guided operations as dispatches with a purpose and shows `guided_basis` as it is. It has no `sawe step`, refuses `plan` with `@2` (exit code 1, nothing written), and with `@2` shows no capability for `request_reassessment`. Checked with both wheels in `tests/test_compatibility.py`.

A frase "not released yet" sai no registro da release.

### 3.3 Convivência com a #91
A divisão foi combinada com a especificação da #91, e nenhum arquivo é das duas, fora `README.md` e `current.md`, em seções diferentes. **Qualquer ordem de merge serve.** Quem for mesclado por último:
- atualiza com a `main` e roda a CI de novo;
- acrescenta à entrada "1.0.0" uma frase sobre o erro de uso passar de código 2 para 1, se essa mudança da #91 for aceita.

Os testes daqui não comparam erros de uso entre as versões, então essa mudança não os quebra.

## 4. Matriz de aceite

"Igual" compara as respostas inteiras, sem campos de horário. "Nada gravado" quer dizer o mesmo SHA-256 e o mesmo conteúdo do journal.

| ID | Cenário | Exigido |
| --- | --- | --- |
| CP-01 (C-1) | 11 journals da 0.9.0: despacho externo, `submitted`, falha não acompanhada, `failed`, `worker_completed`, `abandoned`, `committed`, `uncertain`, e reavaliação por publicar, publicada e `committed` | `status`, `operation show`, `recover` (lista), `reconcile`, `track`, `next`, `context` e `plan` iguais nas duas |
| CP-02 (C-2) | 12 journals guiados da candidata, nos estados equivalentes | O mesmo que CP-01; um `guided_basis` por operação; a IR gravada é `verified` pela 0.9.0 |
| CP-03 (C-1, C-2) | Leitura (`status`, `show`, `recover` sem `--dispatch`, `reconcile --dry-run`, `context`, `plan`) | Nada gravado, nas duas |
| CP-04 (C-2) | A 0.9.0 continua uma operação guiada: publica e acompanha; encerra e substitui; recupera e acompanha; acompanha uma falha e substitui; prova a correção | `committed`, `abandoned`, `submitted` ou `failed`, conforme o caso |
| CP-05 (C-2) | A 0.9.0 repete um despacho guiado sem `--supersedes` | `denied`, código 2, nada gravado |
| CP-06 (C-2) | A candidata reassume o journal depois da 0.9.0 | `goal_satisfied`, `proposed` ou `blocked`, conforme o estado |
| CP-07 (C-1) | A candidata continua operações da 0.9.0, nos mesmos atos | Como em CP-04 |
| CP-08 (C-3) | Grants escritos pela 0.9.0: `dispatch_developer`, `dispatch_architect` (exato e escopado), `publish_review`, `abandon_operation`, `recover_receipt` | Aceitos pela candidata |
| CP-09 (C-3) | Grant da 0.9.0 para outra revisão | `denied`, `UNAUTHORIZED_TARGET`, nada gravado, no despacho e no passo guiado |
| CP-10 (C-4) | Perfil `@1`: `plan --bindings --ir --pddl`, `next`, `next --compact`, `context` | Iguais |
| CP-11 (C-4) | Identificadores da 0.9.0: catálogo `@1`, transições padrão, contratos de review, SHA de cada `.clp`, esquema do journal, IR | Presentes e idênticos na candidata; outros podem ser acrescentados |
| CP-12 (C-5) | `plan` da 0.9.0 com `@2` | Código 1, `PlanningError`, `is not offered here`, nada gravado |
| CP-13 | `next` e `context` da 0.9.0 com `@2` | Iguais, fora a `capability` de `request_reassessment` |
| CP-14 | Perfil `@1` depois do upgrade | `sawe step` dá `blocked`, `no_direct_capability`; com `@2`, `proposed` |
| CP-15 | Domínio documental, nos dois sentidos, com o `documents_demo.py` de cada versão | O ciclo termina em `goal_satisfied` |
| CP-16 | Perfil com `purpose` malformado (P-e) | Aceito pela 0.9.0, recusado pela candidata com a transição nomeada |
| CP-17 | Os pacotes testados | Importados de `site-packages`; a base é `0.9.0` e não tem `sawe.guided`; a candidata tem |
| CP-18 | Documentação | A entrada "1.0.0" existe, diz que a versão não foi lançada e que o journal não precisa ser restaurado |

O protótipo cobre CP-01 a CP-15, com duas ressalvas: `next` em CP-13 rodei à parte, e em CP-09 só testei a recusa no despacho, não no passo guiado. CP-16 também foi conferida à parte. CP-17 está em parte no protótipo, e CP-18 é nova.

**Mutações focais**, aplicadas no pacote **instalado** da candidata, cada uma pega por pelo menos um teste. Todas foram pegas no protótipo:
1. `user_version` passa a 2;
2. coluna nova em `events`;
3. o digest do grant passa a incluir outro campo;
4. `check_binding` passa a exigir um campo novo no grant;
5. `@1` ganha os vínculos de `@2`;
6. `@1` ganha uma meta;
7. `sawe_dev.realization` passa à versão 2;
8. a operação guiada é gravada com outra `origin`;
9. a IR passa a `@2`.

**Gates:**

```
SAWE_REQUIRE_OPA=1 PYTHONPATH=src:tests:examples/documents python -m pytest -q
SAWE_REQUIRE_COMPAT=1 python -m pytest -q tests/test_compatibility.py   # com as duas wheels construídas
opa check --strict tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies
opa test tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies -v
git diff --check
```

## 5. Parte B: ensaio sobre journal real

**Quando:** depois da Parte A e da #91 em `main`, sobre a wheel da `1.0.0rc1` (D-G3-3 da especificação do G-3). A `1.0.0rc1` tem PR própria. Não há dependência circular: o ensaio usa o journal dos pilotos anteriores (#47, #53 e #55) e vem antes do piloto do G-3.

**Como:** `ensaio_upgrade.py`, com os venvs das duas wheels e o SAWE parado naquele journal. O script:
- copia o original com `-wal` e `-shm`, nunca o abre e confere no fim que ele não mudou;
- lê a cópia com a 0.9.0, depois com a candidata (upgrade) e de novo com a 0.9.0 (rollback);
- não usa rede nem credencial;
- imprime contagens, estados, contratos, SHAs e divergências, sem alvo, tarefa ou recibo.

**Aceite:** `result: "ok"` e `candidate_package: "1.0.0rc1"`. A lista `open` pode ter operações: elas são legíveis, mas têm de ser fechadas antes de um upgrade de verdade.

**Limite:** o ensaio lê com `status` e `operation show`. Ele não julga de novo, porque isso exigiria Orca e GitHub. O julgamento é coberto pela Parte A.

A #92 fecha com a Parte A integrada e o ensaio registrado. Por isso a PR usa `Refs`, não `Closes`. A C2 do G-3 ("#91 e #92 concluídas") passa a valer depois do ensaio.

## 6. Fora de escopo

- Mudar `src/`, a versão do pacote ou a SEP-0001.
- Ler versões anteriores à 0.9.0 em teste automático.
- Comparar uma 1.x futura com a 1.0.0. Quando a tag existir, ela entra como segunda base.
- Usar as duas versões ao mesmo tempo no mesmo journal, o que continua proibido.
- O piloto (#93), a superfície pública (#91) e a PR da `1.0.0rc1`.
