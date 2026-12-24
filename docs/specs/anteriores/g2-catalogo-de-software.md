# SAWE — G-2: catálogo `dev.review-cycle@2`, passo guiado no host de software e publicação separada

> **Registro histórico.** Implementada na [#96](https://github.com/A11yDevs/sawe/pull/96) e publicada na `v1.0.0`. O texto é o entregue ao Developer: branches, commits de base e "propostas" são os daquele dia. O estado vigente está em [current.md](../../architecture/current.md). Pastas `sawe-*/`, `prototipo/` e arquivos `sawe-*` citados não estão no repositório.

**Data:** 21/12/2026. **Autor:** agente Arquiteto. **Destinatário:** agente Developer.

**Issue:** [#90](https://github.com/A11yDevs/sawe/issues/90), subissue do épico [#88](https://github.com/A11yDevs/sawe/issues/88).

**Contrato:** [SEP-0001](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0001-escopo-1.0.0.md) §3 (o passo guiado), §4 (as três operações do piloto) e V1-D7 (o vínculo mora na transição).

**Metas:** V1-04, V1-03 e V1-02, no domínio de software.

**Base:** `main@7858095`, merge da [#95](https://github.com/A11yDevs/sawe/pull/95) (G-1). Branch nova, por exemplo `feat/g2-software-guided-step`, e PR nova.

**Protótipo:** `sawe-g2/prototipo/` (também em `prototipo.zip`). Os cenários P1 a P10, citados abaixo, rodam sobre `main@7858095`.

**Pare e reporte antes de editar se:**
- houver PR aberta que toque `src/sawe/`, `src/sawe_dev/` ou `src/sawe_orca/`; ou
- os dez cenários do protótipo não passarem sobre a `main` atual.

---

## 0. O que é G-2 e o que não é

G-2 leva o passo guiado de G-1 ao domínio de software, em fixtures: correção, reavaliação, publicação separada e `track`, até `goal_satisfied`.

**Não inclui:** o piloto real (#93), a página da superfície pública (#91), os testes de compatibilidade com as duas wheels (#92), nem mudança em política Rego, arquivo de autorização ou schema do journal.

## 1. O que o protótipo encontrou

- **P-a. A meta de `@1` nunca planeja a correção.** Com achados bloqueantes abertos, `owed_reviews_reported` já está satisfeita: nenhuma revisão é devida. O `plan` responde `goal_satisfied` e o `next` recomenda corrigir. Isso é decisão ratificada de `@1`, fixada em `test_a04_software_blocking_findings_diverge_on_the_goal_with_a_reason`. Se `@2` só acrescentar os vínculos, a operação 1 do piloto (SEP-0001 §4) não acontece. (P1)
- **P-b. Um `track` antes da publicação fecha a janela de publicar.** O `review_pilot` só publica com a operação em `submitted` (`operation_open`). Se alguém roda `operation track` ou `reconcile` depois do fim do worker e antes de publicar, a operação vai a `worker_completed`, e a publicação é negada com `OPERATION_NOT_OPEN`. Hoje, a resposta de bloqueio de G-1 sugere justamente esses dois comandos. (P3)
- **P-c. Um host que não repassa o fundamento despacha sem registro.** `PurposedDispatch.execute` não passa `basis` a `coordination.submit`. Se isso ficar assim, `sawe step --live` responde `submitted`, código 0, sem evento `guided_basis`. (P4)
- **P-d. Uma ação planejada pode não ter tradução.** `request_consolidation`, `request_revalidation` e `request_additional_review` não têm capacidade e passam pelas guardas de G-1. O runtime só pode levantar `ValueError`, que sai como erro (código 1), e não como bloqueio explicado (SEP-0001 §3.1). (P6)
- **P-e. O propósito fixo nem sempre serve à etapa.** Quando a correção vem antes da primeira consolidação, a etapa de `request_reassessment` é `architectural_review`, que espera `architectural-review`. O propósito `reassessment` publica `architectural-reassessment`, e a operação não resolveria a etapa. (P5)

## 2. Decisões (propostas pelo Arquiteto; ratificadas no merge)

- **D-G2-1. O vínculo na transição.** Uma transição pode declarar `purpose`: nome não vazio, só junto de `capability`; `validate_transitions` recusa o resto.
  - Com `"planning": "dev.review-cycle@2"` no perfil, as transições padrão ganham:

    | Transição | Capacidade | Propósito |
    | --- | --- | --- |
    | `request_correction` | `dispatch_developer` (já tinha) | `correction` |
    | `request_reassessment` | `dispatch_architect` | `reassessment` |

  - As outras transições continuam sem capacidade.
  - `purpose` entra no passo do plano, em `action_bindings` e em `binding_key` **só quando existe**. Sem ele, os bytes e os digests são os de hoje.
  - O catálogo continua sem precondições, capacidade ou propósito próprios.
  - Um perfil que declara as próprias `transitions` declara também o `purpose`; nada é acrescentado a elas.
- **D-G2-2. Uma meta a mais em `@2`, para a correção.** `@2` mantém `owed_reviews_reported` como meta padrão, com o mesmo significado, e acrescenta:

  ```
  "correction_awaiting_reassessment": {"reassessment_required": true}
  ```

  - O passo 1 usa `--goal correction_awaiting_reassessment`; o passo 2 e o fim usam a meta padrão.
  - Os efeitos esperados das ações são os de `@1`. O efeito de `request_correction` já é `reassessment_required: true`, então não há fato novo nem efeito otimista.
  - **Alternativa rejeitada:** uma meta única que cobrisse as duas ações. Ela exigiria um fato novo, ou supor o que a reavaliação vai concluir, e o catálogo declara isso desconhecido de propósito.
- **D-G2-3. `goal_satisfied` mostra a comparação.** A resposta `goal_satisfied` do `sawe step` passa a trazer `comparison`, como o `plan`. Assim, quem usa a meta padrão com achados abertos vê `goal_satisfied_but_propose_acts`. É campo aditivo no núcleo.
- **D-G2-4. Bloqueio do domínio.** `sawe.guided` ganha a exceção `Blocked(code, **detail)`. Quando `guided_parameters` a levanta, o núcleo responde `blocked` (código 0) sem `--live` e `refused` (código 2) com `--live`, com essa razão, sem proposta e sem gravar nada. Ela é avaliada depois das guardas 1 a 6 e antes da 7. A tabela G não muda. `ValueError` continua sendo erro.
- **D-G2-5. Tradução do passo no software.** Conferências em ordem fixa; a primeira que falha decide:

  | Ordem | Código | Falha quando |
  | --- | --- | --- |
  | 1 | `no_direct_capability` | O passo não tem capacidade. |
  | 2 | `purpose_undeclared` | Tem capacidade e não tem propósito (é o caso de `@1`). |
  | 3 | `purpose_mismatch` | O propósito, no perfil, é de outra capacidade. |
  | 4 | `purpose_not_of_stage` | Há relatórios que a etapa espera (`report_stages`), e o propósito não publica nenhum deles. |

  Os parâmetros da proposta são:

  ```
  {purpose, task_id, worktree, agent, model, head, base, findings, supersedes?}
  ```

  - `head` e `base` vêm do snapshot lido.
  - `findings` são **todos** os `blocking_open_findings` da mesma leitura, ordenados, na correção; vazio nas outras. A pessoa não os escolhe.
  - `task_id`, `worktree`, `agent`, `model` e `supersedes` vêm da linha de comando e entram no digest.
  - Um propósito que o perfil não configura continua sendo erro de configuração (`ValueError` de `purpose_of`).
- **D-G2-6. Quem guia é o host do piloto.** `dispatch_pilot.pilot_runtime` passa a devolver um runtime próprio (`GuidedRuntime`, subclasse de `OrcaRuntime`) com `supports_guided = True`, as opções de `step` e `guided_parameters`.
  - `OrcaRuntime` e a CLI padrão continuam respondendo "does not support step".
  - O núcleo passa `ctx.parameters("step")` a `guided_parameters` como argumentos nomeados. O documental não tem nenhum e não muda.
  - A entrada nova é `dispatch_pilot.guided_main`, com o mesmo rigor de `pilot_main`: aceita uma única forma, `target --task --worktree --agent --model [--goal] [--supersedes] [--confirm SHA256 --live]`. Configuração, journal, autorização, perfil e repositório vêm só do host.
  - `binding_registries` desse runtime diz `sawe_orca.purposed_dispatch@1` para as três capacidades. Quem as executa ali é `PurposedDispatch`, e não o `OrcaDomain` legado que `sawe_orca.dispatch_developer@1` nomeia, e o fundamento grava essa identidade.
- **D-G2-7. O fundamento chega à reserva.** `PurposedDispatch.execute` passa `basis=action.basis` a `coordination.submit`. O teste é obrigatório (G2-07).
- **D-G2-8. Publicação separada, sem mudar a regra dela.** O `review_pilot` e a política ficam como estão. A resposta de bloqueio passa a orientar certo: o runtime pode oferecer `guided_operations(journal, operations) -> operations`, que o núcleo chama sobre uma cópia do journal. Para uma operação de revisão com contrato e sem chamada de publicação gravada (`journal.calls`):

  | Estado | `commands` | `awaits` |
  | --- | --- | --- |
  | `submitted` | `[]` | `"publication"` |
  | `worker_completed` | `["operation close"]` | `"another_attempt"` |

  Nos outros casos, vale a resposta de G-1.
  - O caminho de volta de P-b é: `operation close` com a autorização `abandon_operation`, e novo passo com `--supersedes OP`, com proposta e grant novos.
  - **Alternativa não adotada:** deixar o `review_pilot` publicar também em `worker_completed`. Ela muda uma regra da R21 e exige decisão própria do mantenedor.
- **D-G2-9. Limites conhecidos, documentados e não corrigidos.** O fundamento é conservador (SEP-0001 §3.2.1). Mudam o digest e pedem nova confirmação:
  - um `sawe next` entre a proposta e a confirmação, porque ele grava `updated_at` da Work Unit, que está na revisão do journal (P10);
  - `mergeable` passando por `UNKNOWN` no GitHub.

  Tirar esses campos da revisão mudaria a resposta de `plan` em `@1` (C-4). Fica fora.

## 3. Escopo por camada

**Núcleo (`src/sawe`), sem palavras de domínio:**
- `transitions.py`: validação de `purpose`.
- `planning.py`: `Action.purpose`, no passo e em `binding_key` só quando existe.
- `planning_binding/__init__.py`: `purpose` na entrada, só quando existe. O `.clp` e as tabelas não mudam.
- `guided.py`: `Blocked`.
- `cli.py` (`_step`): D-G2-3, D-G2-4, os parâmetros de D-G2-6 e o gancho de D-G2-8.

**Domínio (`src/sawe_dev`), sem importar integração:**
- `lifecycle.default_transitions(..., bound=False)`.
- `planning.py`: o catálogo `@2` em `OFFERED`, a lista dos catálogos com vínculo e `shadow(..., include_qualified=False)`.

**Integração (`src/sawe_orca`):**
- `runtime.py`: `_default_transitions` liga `bound` pelo catálogo do perfil; `plan(..., include_qualified=False)` leva a leitura qualificada e os `blocking_open_findings` **só** quando pedido.
- `adapter.py`: D-G2-7.
- `dispatch_pilot.py`: D-G2-5, D-G2-6 e D-G2-8.

**Golden:** casos novos de `@2`, um por meta, escritos só por `regenerate.py`. Os arquivos dos três casos atuais e as entradas deles em `digests.json` não mudam. No protótipo, o PDDL da reavaliação em `@2` tem os prefixos `d6cd6ed7d53e` (domínio) e `04702f8b7515` (problema). Repita a validação A15 com o Fast Downward se ele estiver disponível; se não, declare isso no relatório.

**Documentação, na mesma PR:**
- **Parte 0, ratificação de G-1.** Em `current.md`, as decisões D-G1-1 a D-G1-7 passam de "propostas" a "ratificadas pelo mantenedor no merge da #95 (21/12/2026)", na tabela de recursos e na seção do passo guiado.
- `current.md`: a seção de G-2, com as D-G2 marcadas como propostas, a sequência das três operações, o aviso de **publicar antes de `track`** e os limites de D-G2-9.
- `f06-planning-shadow.md`: o catálogo `@2` e as duas metas.
- README (linha do `sawe step`) e `AGENTS.md`: o passo guiado de software existe em fixtures, no host do piloto. O teste FC-05 fixa o texto do `AGENTS.md` e muda junto.

As SEPs não mudam.

## 4. Matriz de aceite

"Nada gravado" quer dizer contagens de `operations`, `attempts` e `events` iguais antes e depois, e nenhum worker iniciado.

| ID | Cenário | Exigido |
| --- | --- | --- |
| G2-01 | Ciclo inteiro, em fixtures, por `guided_main` e `review_pilot.pilot_main` | Correção com a meta nova → `track` `committed` → reavaliação com a meta padrão, na nova revisão → publicação → `track` `committed`/`proven` → `goal_satisfied`. Três operações de escrita, três autorizações. |
| G2-02 | Reavaliação antes da publicação | A operação nunca aparece como `committed` nem `proven`; o plano seguinte se abstém. `worker_completed` nunca é apresentado como entrega. |
| G2-03 | Meta padrão com achados abertos | `goal_satisfied`, com `comparison` `diverge`/`goal_satisfied_but_propose_acts`. |
| G2-04 | Autorização de outra revisão, vencida, de outra capacidade ou de outro agente | `denied`, código 2, nada gravado. |
| G2-05 | `--confirm` diferente do recalculado, variando um por vez: `head`, `base`, achados, tarefa, worktree, agente, modelo, `supersedes`, meta | `proposal_changed`, código 2, nada gravado, mesmo com grant válido. |
| G2-06 | Divergência com `next` | `disagrees_with_propose`, nada gravado. |
| **G2-07** | **O host repassa o fundamento**, para `dispatch_developer` e para `dispatch_architect` | Cada operação guiada tem exatamente um `guided_basis`, na mesma transação do `intended`. O `proposal_sha256` do evento é o confirmado, e o `operation_id` da resposta é o da operação. Tirar `basis=action.basis` de `PurposedDispatch.execute` faz o teste falhar. |
| G2-08 | Referência da autorização no fundamento | Grant exato: `parameters_digest`. Grant escopado: `scope_digest`. `authority_id` igual ao da operação. |
| G2-09 | Tabela de D-G2-5 | Cada código, com e sem `--live`; precedência testada quando duas conferências falham; nada gravado. |
| G2-10 | Correção antes da consolidação | `purpose_not_of_stage`, com o que a etapa e o propósito esperam. |
| G2-11 | Achados da correção | Todos os bloqueantes abertos, ordenados, e nenhum outro. Um achado novo entre a proposta e o `--live` dá `proposal_changed`. |
| G2-12 | Retomada 1: interrupção entre a reserva e a chamada | O passo se abstém pela operação pendente; nenhuma chamada nova. |
| G2-13 | Retomada 2: interrupção entre a chamada e o recibo | `uncertain`; `operation recover` entre os comandos; nenhuma repetição, nem com `--live` de novo. |
| G2-14 | Retomada 3: depois do fim do worker e antes do julgamento | Correção: `track` julga. Reavaliação sem publicação: `awaits: publication`, `commands` vazio; depois de publicar, `operation track` volta à lista. |
| G2-15 | `track` antes de publicar | A publicação é negada (`OPERATION_NOT_OPEN`); a resposta orienta `operation close`; `close` e `--supersedes` levam a `committed`. Sem `--supersedes`, `denied`. |
| G2-16 | Retomada 4: depois do efeito provado e antes do próximo plano | Um processo novo, com o mesmo journal, propõe o mesmo passo com o mesmo digest. |
| G2-17 | Revisão que muda entre o plano e a reserva | Recusa do `_recheck` ou da política; nenhum worker iniciado. |
| G2-18 | CLI padrão (`sawe_orca.cli`) e perfil `@1` no host do piloto | "does not support step" na primeira; `purpose_undeclared` ou `no_direct_capability` no segundo. |
| G2-19 | `guided_main` | Recusa, antes de avaliar: opção desconhecida ou abreviada, `--`, outro repositório, `--confirm` sem `--live` e o inverso, digest malformado e as opções que o host fixa. |
| G2-20 | C-4: perfis `@1` | `next`, `check`, `plan` (com `--bindings`, `--ir` e `--pddl`) idênticos a `main@7858095`, comparados com respostas gravadas dela. Golden atual sem diff. |
| G2-21 | C-5: `plan` da 0.9.0 com `@2` | `unknown_catalog`, código 1, bytes do journal iguais. Verifique à mão com o código da tag e registre no relatório; o teste com a wheel é da #92. |
| G2-22 | Limites de D-G2-9 | Duas propostas seguidas dão o mesmo digest; com um `next` no meio, dão outro. |
| G2-23 | Independência | `test_packaging` verde; `sawe_dev` sem importar `sawe_orca`; documental sem mudança de código. |

**Mutações focais**, aplicadas de fato sobre o código, cada uma pega por pelo menos um teste:
1. tirar `basis=action.basis` de `PurposedDispatch.execute`;
2. ligar os vínculos também em `@1`;
3. tirar `purpose` de `binding_key` ou de `action_bindings`;
4. tirar cada conferência de D-G2-5 (quatro mutações);
5. mandar só o primeiro achado, ou os achados de outro estado;
6. tirar cada parâmetro de execução da proposta;
7. tratar `Blocked` como erro, ou responder código 0 com `--live`;
8. voltar a sugerir `operation track` antes da publicação;
9. pôr `supports_guided = True` em `OrcaRuntime`;
10. tirar a meta nova, ou torná-la a padrão;
11. declarar `sawe_orca.dispatch_developer@1` como implementação no host guiado.

## 5. Gates

```
SAWE_REQUIRE_OPA=1 PYTHONPATH=src:tests:examples/documents python -m pytest -q
opa check --strict tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies
opa test tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies -v
git diff --check
```

Além desses: CI 10/10, `PINNED` e golden atual sem diff, `tests/test_sep_docs.py` verde.

## 6. Fora de escopo

- Vincular `request_revalidation`, `request_consolidation` ou `request_additional_review`.
- Escolher o propósito pela etapa (o caso de P-e fica bloqueado e explicado).
- Publicar com a operação em `worker_completed`.
- Fazer o núcleo recusar um host que não repassa o fundamento. O teste G2-07 cobre os hosts que existem.
- Encadear passos, guardar o plano, ou planejar a publicação.

## 7. Depois de G-2

- **#92** recebe os testes C-1 a C-5 com as duas wheels.
- **#91** enumera os campos novos: `comparison` em `goal_satisfied`, `awaits` e os códigos de D-G2-5.
- **#93** (piloto) segue a ordem fixada aqui: publicar a reavaliação antes de qualquer `track` ou `reconcile` dela.
