# Prompt para o agente Developer: 1.5.0, P6

Você é o Developer do painel. Faça **uma PR** em `A11yDevs/sawe-orca-plugin`, com a [especificação da P6](especificacao-painel-avisos.md), e nada além. **Título:** `feat: the panel tells what changed since you last looked`. Parta da P4-c aprovada, em `main` ou no ramo dela ([pilha](plano.md#21-a-pilha)).

**Leia antes:** `AGENTS.md` do painel; a especificação, que vale mais que este prompt; a D-P2-1, a D-P2-9 e a D-P2-11 da P2; `src/flow.js`, `src/worker.mjs` e `src/told.js`.

**Pontos em que é fácil errar:** a comparação é uma função pura, de duas leituras, sem relógio nem página; a referência é a leitura vista, e não a anterior; "marcar como visto" leva a identidade da leitura, e não a hora; a aptidão é a da D-P6-2, e não "todas as fontes lidas"; `blocking` não é usado; ausente não é vazio; o que sumiu não terminou nem foi resolvido.

**Mutações, cada uma derruba um teste:** comparar com a leitura anterior em vez da vista; aceitar uma leitura com o passo retido; recusar uma por `not_consulted`; primeira leitura não apta como referência; falha que apaga os avisos; achado como novo com a lista anterior incompleta; `ready: null` como `false`; marcar pela hora; achado omitido como resolvido; operação que sumiu como terminada; abrir marcar como visto; marcar a mais nova em vez da mostrada; comparar contextos diferentes; comparar por texto; consultar para avisar.

**Limites:** nada roda no Mac do mantenedor; sem dependência, permissão, tag ou release. Nenhuma leitura vai para o disco. Se a realidade diferir da especificação, pare e relate.

**No relatório da PR:** cada requisito com o teste que falha sem ele; cada mutação com o teste que derruba; capturas na menor largura, nos dois temas, com dados fictícios; as D-P6 que o merge ratifica; o que não foi provado.
