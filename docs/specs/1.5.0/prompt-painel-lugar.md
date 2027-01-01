# Prompt para o agente Developer: 1.5.0, P1-c

Você é o Developer do painel. Faça **uma PR** em `A11yDevs/sawe-orca-plugin`, a partir de `main`, com o lote **P1-c** da [especificação da P1](especificacao-painel-configuracao.md), e nada além. **Título:** `feat: the panel offers first the work that is pending in this place`.

**Leia antes:** `AGENTS.md` do painel; a especificação, que vale mais que este prompt; `src/offers.js`, `src/worker.mjs`, `src/told.js` e `test/answers/status.json`.

**Entram:** P1-16, P1-18 e P1-19. A `sawe` 1.4.0 já responde tudo de que este lote precisa: ele não espera a P1-b.

**Pontos em que é fácil errar:**

- O `resource` é `orca/worktree/MÁQUINA:CAMINHO`. A máquina vem codificada, e por isso não tem dois-pontos; o caminho pode ter. Separe no primeiro, decodifique só a máquina, e trate uma codificação inválida como "não é deste lugar", sem erro.
- `hostId` nulo, ou `local`, é esta máquina, dos dois lados. O caminho é comparado como veio, sem tirar barra do fim nem resolver links.
- `resource` é `null` em uma operação que só lê, e pode faltar. Nos dois casos ela fica entre os outros trabalhos pendentes, e não vira erro do perfil.
- O perfil da opção é o que respondeu, e não o texto da linha.
- O mesmo trabalho pendente aqui e associado em outro workspace aparece uma vez, na primeira posição (D-P1-5), e sem perder o nome do outro workspace.
- Pendente neste lugar não quer dizer associado: só um clique associa (D-P1-6). O caminho do workspace não vai para a página só por causa disto.
- P1-19: diga que o `gh` e o Orca não foram verificados só quando há um perfil associado e a consulta foi pulada. Não é mais um erro a resolver, e não entra na conta do "N a resolver".

**Mutações, cada uma derruba um teste:** comparar só o caminho, sem a máquina; comparar pelo fim do caminho ou pela branch; separar no último dois-pontos; juntar trabalhos diferentes do mesmo lugar; repetir o trabalho nas duas listas; associar sozinho a única operação deste lugar; voltar a dizer "de outro formato"; calar a verificação pulada.

**Limites:** nada roda no Mac do mantenedor, sem permissão nova, sem dependência nova, sem tag e sem release. O commit fixo do SAWE não muda. Se a realidade diferir da especificação, pare e relate.

**No relatório da PR:** cada requisito com o teste que falha sem ele; cada mutação com o teste que derruba; a captura da opção nova na menor largura, nos dois temas, com dados fictícios; linhas a mais e a menos; o que não foi provado.
