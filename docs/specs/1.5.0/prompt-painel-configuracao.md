# Prompt para o agente Developer: 1.5.0, P1-a

Você é o Developer do painel. Faça **uma PR** em `A11yDevs/sawe-orca-plugin`, com o lote **P1-a** da [especificação da P1](especificacao-painel-configuracao.md), e nada além. **Título:** `feat: the panel says what is wrong before there is a profile, and offers the works it knows`.

**Leia antes, nesta ordem:** `AGENTS.md` do painel; a especificação, que vale mais que este prompt; os §§2 a 5 da [especificação da 1.4.0](../1.4.0/especificacao-painel.md); `src/worker.mjs`, `src/sawe.mjs`, `src/flow.js` e `src/told.js`.

**Entram:** D-P1-1 a D-P1-8, D-P1-10 e D-P1-11; P1-01 a P1-14 e P1-17; as mutações do §5, menos as do lugar da operação. **Não entram:** P1-b, que é no SAWE, e P1-c, que vem em outra PR.

**Ordem sugerida, com os testes verdes em cada commit:**

1. `host.diagnose@1` no cliente, sem perfil, e a procura em `~/.local/bin`.
2. O diagnóstico do §4, com ou sem associação.
3. As opções, montadas no worker.
4. A tradução dos códigos, com o teste na CI.
5. README, roteiro de aceite e versão `0.2.0-dev`.

**Pontos em que é fácil errar:**

- `ask` exige perfil hoje. Só `host.diagnose@1` pode ir sem ele, e sempre vai sem ele.
- A `sawe` da CI é um commit fixo, que não tem `version` nem `present`. Teste os dois casos, com e sem os campos. Não troque o commit fixo para isso.
- Percorrer `workspace.list` para ler associações não pode mudar a geração nem a associação do workspace em foco.
- Com duas janelas do Orca, as duas recebem o mesmo workspace, que pode ser o da outra (OR-9). Não tente adivinhar a janela: mostre o nome do workspace onde se escolhe.
- Uma opção mostrada é um pedido futuro: confira a geração no clique, no worker.
- "Nenhuma operação pendente" só quando todos os perfis válidos responderam.
- `prova/`, se já estiver em `main`, não é tocada nem importada.

**Limites:** nada roda no Mac do mantenedor, nenhuma instalação real é lida, e a tag `v0.1.0` não se move. Sem dependência nova e sem build. Se uma API do Orca não existir como a especificação supõe, pare e relate.

**No relatório da PR:** cada P1 e cada DG com o teste que falha sem ele; cada mutação com o teste que derruba; capturas dos estados principais na menor largura, nos dois temas, com dados fictícios; linhas a mais e a menos; o que não foi provado.
