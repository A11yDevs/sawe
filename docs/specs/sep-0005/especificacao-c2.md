# SEP-0005, fatia C2 — Composição de consultas

**Data:** 29/12/2026. **Estado:** concluída com a release [0.2.0](https://github.com/A11yDevs/ctk/releases/tag/v0.2.0) do CTK e a prova no SAWE, na [#177](https://github.com/A11yDevs/sawe/pull/177). O mantenedor autorizou a fatia em 29/12/2026, com a D-SEP5-05 e os pipes da D-SEP5-04 (SEP, §13.2).
**Base:** CTK 0.1.0 e a [especificação da C1](especificacao-c1.md), que continua a valer. **Código:** repositório [ctk](https://github.com/A11yDevs/ctk), versão 0.2.0.

## 1. O que a fatia entrega

Uma sequência de consultas, declarada como dado, conferida inteira antes do primeiro passo e executada pelo mesmo serviço. Uma pessoa a escreve, um programa a constrói, e um host pode instalá-la como capacidade.

| PR | Conteúdo | Critérios |
| --- | --- | --- |
| CTK, [#4](https://github.com/A11yDevs/ctk/pull/4) | Composição, builder, composição instalada, segundo domínio, pipes documentados e testados | RC-04, 05, 08, 16 e 18 |
| SAWE, [#176](https://github.com/A11yDevs/sawe/pull/176) | A SEP, esta especificação e os achados da revisão da #175 | — |
| SAWE, [#177](https://github.com/A11yDevs/sawe/pull/177) | A versão nova e uma composição com consultas do SAWE, só em testes (§8) | RC-05 e 08 |

**Dois mecanismos separados.** Encadear no shell com `--value` já existia na 0.1.0: passa um valor sem o nome do tipo, e cada comando só confere a forma do que recebe. A composição do CTK confere os tipos nominais de todos os passos antes de rodar. A C2 documenta e testa os dois, sem tratar um como o outro.

## 2. Decisões

Ratificadas pelo mantenedor no merge da [#176](https://github.com/A11yDevs/sawe/pull/176).

| ID | Decisão | Por quê |
| --- | --- | --- |
| D-C2-1 | O envelope ganha `step`, uma lista de IDs do passo de fora ao de dentro, só em uma composição que não terminou `ok`, e sempre que a causa é de um passo. Um erro da composição inteira não o tem: a definição de outra forma, a entrada inválida e as linhas 6 a 8 do §4 | Sem ele, não se sabe quem recusou. Nenhuma implementação pode dá-lo |
| D-C2-2 | Uma composição instalada só é visível para quem vê todos os passos dela | Senão ela revelaria, ou daria, o que está escondido. Era a questão aberta no protótipo da C0 |
| D-C2-3 | `maxCalls` conta as chamadas de todos os níveis, inclusive as das composições aninhadas, até 64; cada definição tem até 16 passos | Um só limite segura o trabalho e a profundidade |
| D-C2-4 | Um passo que não é o último e só observou dá `blocked` | `observed` termina com código 0, e o resto não foi feito |
| D-C2-5 | O tempo é visto depois de cada passo. Com o limite atingido, um `ok` vira `unknown`, com `TIME_LIMIT`; qualquer outra resposta do passo prevalece (§5). Cada passo recebe o tempo que resta | O núcleo não interrompe ninguém (C1-21), e trocar um `pending` ou um `uncertain` por `unknown` perderia a operação |
| D-C2-6 | `compose.run@1` não pode ser um passo | Os passos dele viriam de um valor, e ninguém os teria conferido |

## 3. A definição

| ID | Requisito |
| --- | --- |
| C2-01 | A definição é um tipo registrado e fechado, `compose.definition@1`, com a forma do §7.1 da SEP. Os dois limites são obrigatórios. Outra forma é `INVALID_INPUT` |
| C2-02 | Um passo recebe o resultado inteiro do anterior. Não há projeção, expressão, desvio nem laço |
| C2-03 | `compose.check@1` recebe a definição, e `compose.run@1`, `{"composition", "input"}`. As duas são neutras; os passos têm a sua própria mediação |

## 4. A conferência

O primeiro passo errado decide, na ordem das linhas 1 a 5; depois, as linhas 6 a 8. É o oráculo da conferência:

| # | Situação | Código |
| --- | --- | --- |
| 1 | Um ID repetido, ou `from` que não é o passo anterior | `NOT_A_SEQUENCE` |
| 2 | A capacidade não existe, ou não é visível | `UNKNOWN_CAPABILITY` |
| 3 | Não é `query` | `HAS_EFFECT` |
| 4 | É `compose.run@1` | `NOT_COMPOSABLE` |
| 5 | O tipo de entrada não é, pelo nome, o que o passo recebe | `TYPE_MISMATCH` |
| 6 | `output` não é o último passo | `NOT_A_SEQUENCE` |
| 7 | `outputType` não é o tipo do último passo | `TYPE_MISMATCH` |
| 8 | Mais chamadas do que `maxCalls` | `TOO_MANY_CALLS` |

| ID | Requisito |
| --- | --- |
| C2-04 | `check` responde `valid: false`, com código, mensagem e, nas linhas 1 a 5, `step`, o ID do passo. `run` responde `refused` com o mesmo código e mensagem, e com o `step` do envelope, uma lista, nos mesmos casos. Nada roda, e a mediação não decide nada |
| C2-05 | Uma capacidade escondida e uma que não existe dão respostas iguais |
| C2-06 | `check` não autoriza: `run` confere tudo de novo |

## 5. A execução

| O passo respondeu | A composição responde |
| --- | --- |
| `ok`, e há outro passo | Continua, com o resultado |
| `ok`, no último | `ok`, com o resultado e o tipo da definição |
| `observed`, no último | `observed` |
| `observed`, em outro | `blocked`, com `NO_RESULT` antes das razões do passo |
| Qualquer outro | O mesmo, com as razões, os `details` e a `operation` do passo |

Quando o passo termina com o limite de tempo já atingido:

| O passo respondeu | A composição responde |
| --- | --- |
| `ok`, em qualquer passo | `unknown`, com `TIME_LIMIT`. O resultado não é entregue |
| Qualquer outro, inclusive `observed` | O mesmo da tabela de cima, como se estivesse no prazo |

| ID | Requisito |
| --- | --- |
| C2-07 | O `resultType` é o da definição. É a única capacidade cujo resultado não é do tipo do seu descritor |
| C2-08 | A entrada é conferida depois da definição e antes do primeiro passo, com `path` a partir de `/input` |
| C2-09 | O contexto é pedido uma vez por chamada. Cada passo é uma chamada inteira, com visibilidade, mediação e tipos |
| C2-10 | O que não é `ok` não alimenta nada. Quando a resposta vem de um passo, inclusive por tempo, ela tem `step` |
| C2-11 | Vale o menor entre o tempo da definição, o do descritor e o que resta da composição de fora |
| C2-12 | Valores intermediários são cópias |

## 6. Composição instalada

| ID | Requisito |
| --- | --- |
| C2-13 | `Binding` tem uma função ou uma definição, e nunca as duas. Quem chama não vê diferença; `describe` e a ajuda mostram os passos, e o digest do catálogo muda com a definição |
| C2-14 | Uma recusa de dentro diz o caminho inteiro, e as chamadas contam em todos os níveis |
| C2-15 | A visibilidade é a da D-C2-2, na invocação, na reflexão e em `check`. O motivo só vai ao diagnóstico do host |
| C2-16 | O catálogo é recusado inteiro por ciclo, passo ausente ou com efeito, tipos diferentes dos do descritor, ou excesso de chamadas |
| C2-17 | A ordem dos providers não importa |
| C2-18 | Uma composição neutra só tem passos neutros, e não promete pureza ou determinismo que um passo não promete |

## 7. Builder, segundo domínio e pipes

| ID | Requisito |
| --- | --- |
| C2-19 | `compose` e `step` dão a mesma definição, com o mesmo digest, que uma pessoa escreve. Construir não consulta o registro |
| C2-20 | Uma função no lugar de um nome, e uma definição de outra forma, são recusadas já ao construir. O que foi construído não muda. A mesma definição, avulsa ou instalada, dá o mesmo resultado |
| C2-21 | Um segundo domínio entra como provider e compõe com o primeiro, sem mudança no núcleo, na CLI ou no compositor |
| C2-22 | Um pipe com `--value` leva valores entre consultas. Uma falha não escreve valor e chega ao fim com `pipefail`. Um teste mostra um par que o pipe aceita, pela forma, e a composição recusa, pelo tipo |

## 8. A prova no SAWE

A versão e o SHA-256 exatos do CTK 0.2.0, só de desenvolvimento, e uma composição registrada com consultas do SAWE. Nada em `src/` importa o `ctk`.

`workflow.replan@1` vai de uma operação registrada ao plano, em shadow, da sua unidade de trabalho:

| Passo | Capacidade | O que faz |
| --- | --- | --- |
| `operation` | `workflow.operation@1` | Lê a operação, como o `operation show` |
| `unit` | `workflow.unit-of@1` | Tira dela a unidade a planejar. É um passo porque a composição não projeta campos (C2-02). Uma operação de outro perfil, ou sem perfil, é `blocked` |
| `plan` | `workflow.plan@1` | Planeja, como o `plan`, com o objetivo do catálogo |

Os [testes](../../../tests/test_ctk.py) comparam a resposta com a dos dois comandos de hoje. Mostram também o passo que parou cada caso (operação desconhecida, outro perfil, sem plano, negado pela mediação), que `check` recusa ligar a operação direto ao plano, e que esconder um passo esconde a composição.

O tempo que uma pessoa ou um agente leva para escrever uma capacidade nova, que a [C0](medidas-e-distribuicao.md) pediu à C2, não foi medido.

## 9. Mutações

O roteiro do CTK tem uma ou mais para cada item, e cada uma precisa ser achada por um teste:

1. `check` executa. 2. Aceitar um efeito. 3. Não comparar tipos, ou comparar só a forma. 4. Alimentar o passo seguinte com o que não é `ok`. 5. `observed` no meio parecer completo. 6. Revelar um passo escondido. 7. Uma instalada mostrar mais do que os passos. 8. `run` confiar em `check`. 9. Não mediar os passos. 10. Contar só um nível. 11. Compor `compose.run@1`. 12. Neutra sobre o que não é. 13. Ignorar o tempo, dar o tempo inteiro a cada passo, ou perder o de fora. 14. Não conferir a entrada. 15. Perder o caminho de dentro. 16. Aceitar uma função como passo. 17. Aceitar um ciclo. 18. Aceitar pureza declarada. 19. Aceitar um passo de qualquer origem, ou um ID repetido. 20. Entregar a definição que o registro guarda.

## 10. Gates

Os da C1, §9: Python 3.11 a 3.14, wheel sem dependência em um ambiente vazio, consulta com mediana de até 60 ms e CI de até 3 min.

## 11. Fora da fatia

- **Lote JSONL.** É uma evolução futura, e não uma pendência da C2. Só volta com um caso concreto de uso que nem uma chamada, nem um pipe, nem uma composição atenda, e com decisão própria.
- `map`, `parallel`, `branch`, `reduce` e `iterate`; projeção de campos; efeitos; retomada; cache; uso do CTK em `src/`; MCP.
