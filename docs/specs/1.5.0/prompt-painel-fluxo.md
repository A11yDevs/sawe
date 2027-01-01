# Prompt para o agente Developer: 1.5.0, P4-b e P4-c

Você é o Developer do painel. Faça **duas PRs** em `A11yDevs/sawe-orca-plugin`, uma depois da outra, com a [especificação da P4](especificacao-painel-fluxo.md), e nada além. Parta da P2-b aprovada, em `main` ou no ramo dela ([pilha](plano.md#21-a-pilha)). As respostas gravadas usam o commit aprovado do SAWE: a P3-c para a P4-b, e a P4-a para a P4-c.

**Leia antes:** `AGENTS.md` do painel; a especificação, que vale mais que este prompt; os §2.1 e §2.2 da [P3-c](especificacao-etapas.md); `src/told.js`, `src/flow.js`, `src/sawe.mjs`, `src/panel.js` e as respostas gravadas.

| PR | Título | Entra |
| --- | --- | --- |
| **P4-b** | `feat: the panel shows the stages, and a plan when asked` | D-P4-1 a D-P4-9, D-P4-19; P4-01 a P4-06; o que P4-08, P4-13 e P4-14 pedem do fluxo e do plano |
| **P4-c** | `feat: the panel opens what it shows, and copies how to ask` | D-P4-10, D-P4-11 e D-P4-13 a D-P4-18; P4-07 a P4-14 e P4-16 |

**Pontos em que é fácil errar:**

- Nenhum nome de etapa, ação ou fato pode decidir algo no código. A tradução é só texto.
- `stages` ausente, `null`, `path: null` e lista vazia são quatro frases.
- Só `INVALID_INPUT` com `property: "stages"` leva a pedir sem etapas. Qualquer outro erro aparece como erro.
- O plano é de outra leitura. Não use `actions` para dizer que um passo dele já foi feito, nem o plano para dizer o que é admitido agora.
- Uma resposta que não é `ok` também traz o plano, em `details`.
- Alegação, entrega, objetivo e conformidade são quatro linhas, e nenhuma some quando falta.
- O endereço é validado no worker e no painel. O Orca confirma, mas não é ele quem valida.
- O shell lê o comando copiado: proteja cada valor, também o JSON inteiro.

**Mutações, cada uma derruba um teste:** desconhecido mostrado como barrado; "concluída" em uma etapa com relato; ordem por nome de etapa; plano pedido por um sinal; passo previsto como admitido; plano velho sem marca; erro de permissão tratado como `sawe` antiga; alegação como prova; motivo inventado para uma falha; `published_since` como autoria; endereço `http` aceito; link tirado de uma citação; valor sem proteção no comando; título copiado; checagem aprovada mostrada como ausente; superação inventada em uma operação omitida; `reflect.describe@1` de outro nome.

**Limites:** nada roda no Mac do mantenedor, sem dependência nova, sem permissão nova do Orca, sem tag e sem release. Nenhuma leitura vai para o disco. Se a realidade diferir da especificação, pare e relate.

**No relatório de cada PR:** cada requisito com o teste que falha sem ele; cada mutação com o teste que derruba; capturas na menor largura, nos dois temas, com dados fictícios dos dois domínios; as D-P4 que o merge ratifica; linhas a mais e a menos; o que não foi provado.
