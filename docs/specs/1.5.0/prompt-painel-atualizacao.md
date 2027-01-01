# Prompt para o agente Developer: 1.5.0, P2

Você é o Developer do painel. Faça **duas PRs** em `A11yDevs/sawe-orca-plugin`, uma depois da outra, com a [especificação da P2](especificacao-painel-atualizacao.md), e nada além. A P1-c já está em `main`. A P2-b parte da P2-a aprovada, em `main` ou no ramo dela ([pilha](plano.md#21-a-pilha)).

**Leia antes:** `AGENTS.md` do painel; a especificação, que vale mais que este prompt, com atenção ao §2.1, que diz o que muda das regras de antes; `src/worker.mjs`, `src/flow.js`, `src/panel.js` e os testes de geração.

| PR | Título | Entra |
| --- | --- | --- |
| **P2-a** | `feat: the panel keeps what it read of each work, and reads again on a signal` | D-P2-1 a D-P2-7, D-P2-13 a D-P2-15; P2-01 a P2-05, P2-07, P2-08 e P2-10 a P2-12; a medida do §4 |
| **P2-b** | `feat: the works that a person follows, in one view` | D-P2-8 a D-P2-12; P2-06 e P2-09; o que P2-03 e P2-05 pedem da lista |

**Pontos em que é fácil errar:**

- A leitura é guardada pelo contexto em que foi **pedida**, e não pelo que está à vista quando chega.
- Trocar de workspace não cancela mais a leitura; mudar uma preferência ou fechar o painel cancela. As opções e o clique que associa continuam presos à geração.
- A idade conta da hora da leitura. Avançar na tela não consulta nada.
- O limite de duas consultas é do worker inteiro: conta também operações abertas, opções e diagnóstico.
- Um sinal que chega durante uma consulta deixa uma na fila, e não uma por sinal. Fechar o painel esvazia a fila.
- `agent:read` traz mais do que se usa. Leia só o workspace e o estado; o título da sessão não é lido, guardado nem registrado.
- Sem a permissão, ou em um Orca que não a tenha, o painel continua a funcionar sem esse sinal, e diz isso na Ajuda.
- Um estado de agente nunca vira frase sobre o trabalho.

**Mutações, cada uma derruba um teste:** guardar a resposta de B na memória de A; mostrar leitura velha sem marca; consultar em intervalo; três consultas ao mesmo tempo; uma consulta por sinal; consultar com o painel fechado; zerar a espera sem sucesso; manter a memória ao trocar a pasta de estado; pular os não lidos ao abrir "Acompanhados"; "nada pendente" com um não lido; reordenar sob o foco; `working` gerar consulta; usar o estado do agente como prova.

**Limites:** nada roda no Mac do mantenedor, sem dependência nova, sem tag e sem release. Nenhuma leitura vai para o disco. `agent:read` é a única permissão nova. Se a medida passar de 500 chamadas, ou se a realidade diferir da especificação, pare e relate.

**Aceite no Orca, uma vez só,** depois da P2-b e antes do painel 0.2.0, com autorização própria do mantenedor. Ele junta o que a P1-c deixou para o Orca aberto com o que a P2 acrescenta: um agente em `blocked` e um em `waiting`, e a comparação do caminho do worktree de uma **operação real já em andamento** com o do workspace. Não se despacha nada para isso: se não houver operação, o resultado é "não testado", e o caso real da 1.5 confere. Escreva o roteiro no README da P2-b; não o rode.

**No relatório de cada PR:** cada requisito com o teste que falha sem ele; cada mutação com o teste que derruba; a medida do §4, na P2-a; capturas na menor largura, nos dois temas, com dados fictícios; as D-P2 que o merge ratifica; linhas a mais e a menos; o que não foi provado.
