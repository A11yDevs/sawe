# Parecer: viabilidade da SEP-0004 e reconciliação da #125

**Data:** 27/12/2026. **Autor:** agente Arquiteto. **Base:** `main@82d5a77`. Os detalhes estão na [especificação](especificacao.md).

## Resultado

**Viável, em lotes pequenos e com um fragmento pequeno.** A máquina responde se uma ação cabe no estado observado. Não autoriza, não executa e não guarda estado. Nenhuma garantia ratificada precisa mudar, e o formato do journal fica como está.

**Recomendação:** ratificar a emenda e a SEP-0004, corrigir já os defeitos que não dependem dela e começar pelo lote que só lê.

## O que mudou no plano

- **Ordem.** Conclusão da SEP-0003, SEP-0004 e, depois, a release. A conclusão da SEP-0003 depende do merge da [#140](https://github.com/A11yDevs/sawe/pull/140).
- **PR C dividida.** A #119 vira PR própria. A #120 é redesenhada. Nenhum item foi cancelado.
- **M-1 foi reproduzida.** Uma falha do `gh` ou do Orca durante o `track` ainda grava o texto externo no journal. A #138 filtra credenciais, e não impede isso. É privacidade, e não espera a SEP-0004.
- **M-3 passou à mão.** A 1.1.0 lê um journal novo sem conceder nada a mais. Falta o teste automático.

## O que a prova mostrou

- As decisões atuais cabem na máquina, com paridade em todas as combinações testadas.
- Desconhecido, recusado e ambíguo ficam separados. As três bibliotecas avaliadas falham em pelo menos um desses pontos, e uma delas transforma desconhecido em permissão. Por isso, a recomendação é um interpretador próprio, de cerca de 170 linhas.
- A mediação de um pedido custa cerca de 20 ms, quase tudo do OPA.
- **Não há ganho de desempenho nem, por enquanto, menos código.** O ganho está em a decisão ser legível, conferida e reutilizável pela #120 e por outro domínio. Se o segundo uso não vier, o interpretador sai.

## Duas correções ao plano antigo da #120

- `sawe next` grava, e estava na lista de consultas.
- `orca orchestration check` consome a mensagem que lê. Liberá-lo como consulta poderia esconder o aviso de um worker. Só entra com `--peek`.

## Riscos

| Risco | Tratamento |
| --- | --- |
| O interpretador crescer até virar linguagem | Fragmento fechado; pedir mais reabre a decisão |
| Parecer sandbox | Lista do que fica fora. Um script na mesma máquina não passa pela mediação |
| Identidade do próprio Coordinator não observada | Fica "desconhecida", e o que é sensível nunca é dele |
| Política ou mundo externo mudar depois da última conferência | Intervalo declarado, achado também pelo TLC |

## O que depende do mantenedor

| # | Decisão | Recomendação |
| --- | --- | --- |
| 1 | Emenda D-SEP3-24 e decisões D-SEP4-1 a 10 | Ratificar no merge da PR |
| 2 | Registros locais do Coordinator (`track`, `register`, `associate`, `reconcile`, `next`) sem confirmação, mesmo sem saber qual agente é (D-SEP4-9) | Sim. É o que o arquivo de regras de hoje já permite, e passa a exigir estado e política |
| 3 | Por onde começa o código | Correções (C0) primeiro; o E2 em seguida |

A forma da entrada do Coordinator e do campo no perfil, a M-4, a recuperação da M-5 e a versão da release são decididas depois, cada uma no lote dela.
