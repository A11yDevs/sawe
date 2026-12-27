# Prompt para o agente Developer: correções independentes da SEP-0004 (C0)

Você é o Developer do SAWE (`A11yDevs/sawe`). Faça **só o lote C0**: quatro correções pequenas que não esperam a SEP-0004. **Base:** `main`.

**Leia antes:** `AGENTS.md`; o [§2 da especificação](especificacao.md#lote-de-correções-c0), que vale mais que este prompt; em `docs/architecture/current.md`, o parágrafo sobre o texto de uma falha de outro programa; `track` em `src/sawe_orca/runtime.py`, `shown_text` em `src/sawe_orca/orca.py`, `settle` em `src/sawe_orca/grants.py`, `reopen` em `src/sawe/journal.py`; `tests/test_compatibility.py` e `tests/compat/`.

**Título da PR:** `fix(orca): what another program says of a failure is shown and not recorded`

**Comece pelo teste que falha:** um `gh` e um Orca falsos que falham com um texto marcado, um `track` e uma busca do marcador em todas as tabelas do journal. Hoje ele aparece em `operations` e em `events`.

**Pontos em que é fácil errar:**

- O texto chega por três campos da observação: `notes`, `unread` e `integrity`. Procure também em `detail`.
- Filtrar credenciais não basta: o texto não é gravado, nem filtrado.
- A lacuna continua gravada. "Não foi lido" nunca vira "não há nada".
- `managed.admitted` usa `unread` e `integrity` para recusar e para explicar. A recusa não pode mudar.
- Uma observação antiga com texto continua legível, e não é reescrita.
- `sawe` não conhece `gh` nem Orca. A tradução para código fica em `sawe_orca`.

**Aceite:** C0-01 a C0-06, cada um com o teste que falha sem ele, e as cinco mutações. **Gates:** os do `AGENTS.md`, com CI, `formal` e Compatibility verdes no último commit.

**Pare e reporte** se uma correção exigir mudar o formato do journal, uma decisão de estado ou a superfície pública.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; worker real, endpoint vivo, credencial em log; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito com o teste; as mutações; o que ficou sem verificar.
