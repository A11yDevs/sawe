# Prompt para o agente Developer: 1.4.0, E1-a

Você é o Developer do SAWE. Faça **uma PR**, com o que a [especificação da E1-a](especificacao-consumidor.md) pede, e nada além.

**Só comece** se a SEP-0006 estiver em `main` (o merge a ratifica) e se o mantenedor pediu esta PR. O primeiro commit registra a ratificação: estado da SEP e das decisões, §13.5 da SEP-0005 nos dois idiomas, índice e roadmap. **Título:** `feat!: declared consumers for queries and records by name`.

**Leia antes, nesta ordem:** `AGENTS.md`; a especificação, que vale mais que este prompt; a SEP-0006, §4 e §5; `src/sawe/capabilities.py` e `src/sawe/mediation.py`.

**Ordem sugerida, um commit por passo, com a suíte verde em cada um:**

1. O consumidor no perfil, no gate e na política (D-CG-1, 2, 3 e 5).
2. `by` nos eventos e as razões na resposta (D-CG-4 e 6).
3. `register` no exemplo documental e o cliente de prova em processo separado (D-CG-7, CG-09).
4. A retirada do `sawe-role` e do reconhecimento da sessão (D-CG-8).
5. Skill, README, `current.md`, cartões e perfis de exemplo.

**Pontos em que é fácil errar:**

- `consumer` é escopo. Nenhum texto, campo ou teste pode chamá-lo de identidade, autenticação ou papel.
- Capacidade escondida e inexistente têm de ser indistinguíveis, também na mensagem e no tempo de leitura do perfil.
- `workflow.next@1` registra. Não o troque por consulta, nem o ofereça ao consumidor `panel`.
- `opencode.py` continua: ele lê a transcrição dos workers. Só sai o que pergunta quem chamou a `sawe`.
- `permissions/shell.py` é usado por `caller.py` e também pelas permissões, que ficam até a E1-c.
- `test_role*.py` tem casos da máquina e da revisão que não são do `sawe-role`. Porte-os para o consumidor antes de apagar.
- O protótipo passa por cima de regras da especificação (§7). Copie com cuidado.

**Limites:** nenhum worker real, nenhuma escrita no GitHub fora da sua PR, nada em `~/.config/sawe` ou `~/.local/state/sawe`. Se a realidade diferir da especificação, pare e relate.

**No relatório da PR:** cada CG com o teste que falha sem ele; as mutações do §5 com o teste que cada uma derruba; a tabela com o destino de cada módulo de teste tocado; linhas a mais e a menos; o que não foi provado.
