# Prompt para o agente Developer: 1.4.0, E1-b

Você é o Developer do SAWE. Faça **uma PR**, com o que a [especificação da E1-b](especificacao-superacao.md) pede, e nada além. **Título:** `feat: an attempt without proof is superseded by evidence`.

**Leia antes, nesta ordem:** `AGENTS.md`; a especificação, que vale mais que este prompt; a SEP-0006, §6; `src/sawe/managed.py`, `src/sawe/coordination.py` e `planning_basis.qualify`; `_state`, `plan` e `context` dos dois domínios.

**Ordem sugerida, com a suíte verde em cada commit:**

1. A função do kernel e a tabela dela, sem domínio (§3.1, §3.3).
2. O exemplo documental: datas no recibo, respostas do domínio, `next`, plano e contexto.
3. O domínio de software: o mesmo, com `witness` sobre a leitura de agora e `completedAt`.
4. A declaração da D-SE-6, com validação.
5. Skill, `current.md`, `plano.md` (§4.1 e estado) e índice das especificações.

**Pontos em que é fácil errar:**

- A superada não sai de lista nenhuma. Só duas retenções mudam (§3.4).
- "Não sei" não é "sim", e também não é "não" para o código que se mostra.
- `sawe` não pode ganhar palavra de domínio: `test_packaging` recusa.
- `Journal.settled` e `events` só são lidos quando há A que possa ser superada: `test_kernel_orders` enumera as leituras.
- O plano se abstém por `operation_pending`, e não só pela guarda.
- O golden de planejamento e a base de `test_software_guided_step.py` não mudam.
- O domínio não decide a ordem: entrega datas, e o kernel compara.
- Um recibo sem data continua válido. Só a superação fica desconhecida.
- Não copie o protótipo sem ler o §9 da especificação.

**Limites:** nenhum worker real, nenhuma escrita no GitHub fora da sua PR, nada em `~/.config/sawe` ou `~/.local/state/sawe`. Não retire `operation close` nem nada da E1-c. Se a realidade diferir da especificação, pare e relate.

**No relatório da PR:** cada SE e cada AJ de 04 a 10 com o teste que falha sem ele; as mutações do §6 com o teste que cada uma derruba; as decisões D-SE que o merge ratifica; o que se confirmou de TLA+ e CLIPS; linhas a mais e a menos; o que não foi provado.
