# Prompt para o agente Developer: 1.5.0, P3-a

Você é o Developer do SAWE. Faça **uma PR**, com o que a [especificação da P3-a](especificacao-verificacao-de-plano.md) pede, e nada além. **Título:** `feat: a plan proposed from outside is judged over what is there now`.

**Antes de começar, confira se a 1.4.0 já foi publicada.** Se não foi, a PR fica em **rascunho** e ninguém a mescla. A SEP-0007 já está ratificada.

**De onde partir:** se a [#201](https://github.com/A11yDevs/sawe/pull/201) já foi mesclada, de `main`. Se não, do ramo dela, `claude/project-thread-lvbrz6`, que traz a especificação e este prompt; a sua PR aponta então para esse ramo, e passa para `main` quando a #201 for mesclada. Não envie nada para o ramo da #201.

Não toque em nada que a candidata use: versão, notas, pin do CTK, `docs/specs/1.4.0`.

**Leia antes, nesta ordem:** `AGENTS.md`; a especificação, que vale mais que este prompt; a SEP-0007, §3; `src/sawe/planning.py`, `planning_basis.py` e `planning_ir.py`; `plan` em `requests.py`, `capabilities.py` e nos dois domínios.

**Ordem sugerida, com a suíte verde em cada commit:**

1. A base, em `workflow.plan@1`, com a VP-03.
2. A avaliação no kernel e a tabela do §5, com o avaliador independente escrito primeiro.
3. A capacidade, os envelopes, as políticas distribuídas e o exemplo documental.
4. O domínio de software e os cenários.
5. `surface-2`, `current.md`, `plano.md` e o índice das especificações.

**Pontos em que é fácil errar:**

- O avaliador do teste não importa `sawe.planning`. Se importar, não prova nada.
- "Não sei" não é "não". Um fato contrário no mesmo passo ganha.
- A ordem do §3 importa: malformada, limite, desatualizada, leitura, passos, objetivo.
- Só `valid` é `ok`.
- `workflow.plan@1` ganha `base`, e passa a dizer "previsto" como a avaliação diz. `tests/test_planning_ir.py` compara a resposta inteira com a de um `main` antigo: ajuste a comparação, e não o golden.
- `base` é opcional no schema da saída, porque `planning.verify@1` recebe esse mesmo tipo. `contratos-c3a-1.md` é da 1.4.0 e não muda: o teste que o compara com as fichas diz, à parte, o que a 1.5.0 acrescentou.
- As fontes e a identidade vêm da leitura qualificada (`planning_basis.observed`), e o perfil vem do domínio. `sawe.planning` só as recebe. `test_planning_basis.py` compara um plano com e sem leitura: a base passa a ser a única diferença.
- A política existe em mais de um lugar: a do pacote, a do exemplo e a de `tests/fixtures`. Rode `opa check` e `opa test` nas duas pastas do `AGENTS.md`.
- `sawe` não pode ganhar palavra de domínio: `test_packaging` recusa.
- Não copie o protótipo sem ler o §8 da especificação.

**Limites:** nenhum worker real, nenhuma escrita no GitHub fora da sua PR, nada em `~/.config/sawe` ou `~/.local/state/sawe`. Não mude o CTK nem o painel. Se a realidade diferir da especificação, pare e relate.

**No relatório da PR:** cada VP com o teste que falha sem ele; as catorze mutações com o teste que cada uma derruba; as decisões D-VP que o merge ratifica; as medidas do §7; linhas a mais e a menos; o que não foi provado.
