# SEP-0005, fatia C1 — Registro, tipos, reflexão e invocação

**Data:** 29/12/2026. **Destinatários:** mantenedor e agente Developer. **Estado:** proposta. Depende das decisões do [parecer da C0](parecer-c0.md) e de autorização expressa.
**Base:** repositório do CTK, depois da PR de base. **Protótipo:** [prototipo-c0.patch](prototipo-c0.patch), descartável. **Prompt:** [prompt-c1.md](prompt-c1.md).

## 1. O que a fatia entrega

Um pacote Python sem dependências de runtime, em que um host registra tipos e capacidades, e uma pessoa ou um programa descobre, valida e invoca consultas pela CLI ou pelo SDK. Não há composição (C2), efeito, lote, nem uso pelo SAWE em runtime.

| PR | Conteúdo | Critérios |
| --- | --- | --- |
| **C1-a** | Dados JSON, perfil de schema, tipos e registro | RC-01, 03 e 17 |
| **C1-b** | Serviço de invocação, mediação e contexto, resultados e reflexão | RC-02, 03, 15 e 17 |
| **C1-c** | CLI, cliente do SDK, provider de texto e a release 0.1.0 | RC-09, 11 e 15 |

Depois da 0.1.0, uma PR no SAWE acrescenta o CTK como dependência de desenvolvimento e um teste com três consultas (§7).

## 2. Dados e schemas

| ID | Requisito |
| --- | --- |
| C1-01 | Um texto só vira valor se for JSON em UTF-8, sem chave repetida, `NaN`, infinito ou meio caractere. Limites, conferidos antes da interpretação do valor: 1 MiB, 32 níveis, 20 mil valores e números até 2⁵³−1 em módulo. Fora disso, recusa, sem arredondar |
| C1-02 | Um valor dado por um programa passa pelas mesmas regras. O que o JSON só aceitaria mudado (tupla, chave que não é texto, função) é recusado |
| C1-03 | O perfil aceita só as palavras do §5.2 da SEP, e `type` como lista de dois nomes diferentes em que um é `null`. Outra palavra, ou uma que não diz nada sobre o tipo, recusa o registro e diz onde |
| C1-04 | Um booleano não é número. `1` e `1.0` são o mesmo inteiro. `false`, `0`, `null` e ausente são diferentes |
| C1-05 | Um valor inválido dá o primeiro problema, com `path` em JSON Pointer até o valor mais interno que existe, e `property` quando algo falta ou sobra |
| C1-06 | O resultado é o mesmo de `jsonschema` em casos gerados, com pelo menos mil válidos e mil inválidos. O `jsonschema` é só de desenvolvimento |
| C1-07 | Digest: SHA-256 do JSON com chaves em ordem, sem espaços e em UTF-8. **Só números inteiros** entram em algo com digest; um número com fração é recusado ali |

## 3. Registro

| ID | Requisito |
| --- | --- |
| C1-08 | IDs seguem `segmento(.segmento)+@N`, com segmento em `[a-z][a-z0-9_-]*` e `N` positivo sem zero à esquerda. Não há versão implícita |
| C1-09 | O registro é feito uma vez, a partir de providers dados em código, e não muda. Um provider é um nome, tipos e bindings |
| C1-10 | Um descritor tem `id`, `descriptorVersion`, `description`, `inputType`, `outputType` e `effects`; e pode ter `detailsType`, `limits`, `examples` e `deprecated`. Qualquer outro campo é recusado, inclusive um schema |
| C1-11 | A classe de efeito é do binding, em código. Um descritor com outra é recusado |
| C1-12 | O catálogo é recusado inteiro por ID ou tipo repetido, tipo ausente, exemplo que não vale para a entrada, ou binding sem implementação. A mensagem diz qual provider e por quê |
| C1-13 | Um binding `local` ou `sensitive` pode ser registrado e descrito, e não pode ser invocado na C1 |

## 4. Invocação

A ordem importa, e é o oráculo da fatia. A primeira linha que se aplica decide:

| # | Situação | `status` | Código | A implementação roda? |
| --- | --- | --- | --- | --- |
| 1 | ID desconhecido, ou que o contexto não vê | `error` | `UNKNOWN_CAPABILITY` | Não |
| 2 | Não é neutra, e falta contexto ou o provider dele falhou | `error` | `UNKNOWN_CAPABILITY` | Não |
| 3 | A entrada não é dado | `error` | `NOT_DATA` | Não |
| 4 | A entrada não é do tipo | `error` | `INVALID_INPUT` | Não |
| 5 | Não é `query` | `refused` | `NOT_OFFERED` | Não |
| 6 | Não é neutra, e a mediação falta, falha ou responde algo que não se entende | `denied` | `MEDIATION_UNAVAILABLE` | Não |
| 7 | A mediação disse não | `denied` | `DENIED`, com as razões | Não |
| 8 | A implementação falhou, ou deu uma resposta que não é do seu tipo | `error` | `IMPLEMENTATION_FAILED` | Sim |
| 9 | A implementação deu um resultado | O que ela disse | O que ela disse | Sim |

| ID | Requisito |
| --- | --- |
| C1-14 | A tabela acima é um teste, com uma linha por caso, e a contagem de execuções em cada um |
| C1-15 | O contexto é pedido ao host a cada chamada. Quem chama não o dá, nem por payload nem por opção. O núcleo não olha dentro dele |
| C1-16 | **Neutra** é uma propriedade do binding, em código: não diz nada do estado gerenciado. Só as neutras dispensam contexto |
| C1-17 | Os resultados são os nove da SEP. Só `ok` tem `result` e `resultType`. Os outros podem ter `reasons`, com códigos, e `details`, conferido contra `detailsType` quando ele existe |
| C1-18 | `pending` exige `operation`, com `owner`, `id` e `observe`. `uncertain` a leva quando a operação é conhecida. Sem ela, `pending` é uma falha da implementação |
| C1-19 | Entrada, resultado e razões são cópias. Nada que a implementação guarde muda uma resposta já dada |
| C1-20 | A resposta não mostra a mensagem de uma exceção inesperada. Um host pode receber o erro por um port de diagnóstico, que não muda a resposta |
| C1-21 | O tempo limite do descritor é dado à implementação, e não imposto pelo núcleo. A documentação diz isso |

A linha 2 responde como a linha 1 para não revelar uma capacidade protegida. O diagnóstico para quem opera o host sai pelo port de C1-20.

## 5. Reflexão

| ID | Requisito |
| --- | --- |
| C1-22 | `reflect.list@1`, `describe@1`, `validate@1` e `help@1` são capacidades neutras, invocadas como as outras |
| C1-23 | As quatro usam a mesma visibilidade da invocação. Uma capacidade escondida e uma que não existe dão respostas iguais, salvo o nome pedido |
| C1-24 | `list` filtra por namespace e classe, em ordem estável, e diz o digest do catálogo visível |
| C1-25 | `describe` traz os tipos com schema e digest. `validate` não executa nada |
| C1-26 | `help` é texto derivado do registro. Uma capacidade nova aparece nela sem linha de código a mais |

## 6. CLI e SDK

| ID | Requisito |
| --- | --- |
| C1-27 | `NOME@VERSÃO [--value] [JSON]`. O objeto vem de um argumento ou da entrada padrão, e nunca dos dois. Sem nenhum, em um terminal, mostra o uso |
| C1-28 | A saída padrão só tem o envelope, ou o valor com `--value`. Com `--value`, uma falha não escreve nada ali. Diagnósticos vão para a saída de erro |
| C1-29 | Códigos de saída: 0 para `ok` e `observed`; 2 para `denied` e `refused`; 3 para `pending`; 1 para o resto |
| C1-30 | `--help` e `NOME@VERSÃO --help` são projeções de `reflect.list` e `reflect.help` |
| C1-31 | A CLI é uma função que o host chama com o seu serviço. O pacote não instala um comando `ctk` |
| C1-32 | O cliente do SDK chama o mesmo serviço, e dá os mesmos envelopes. Um conjunto de vetores roda pelos dois |
| C1-33 | Importar `ctk` não carrega CLI, provider ou outro módulo fora do núcleo |

## 7. A prova no SAWE

Uma PR do SAWE, depois da 0.1.0, só com dependência de desenvolvimento e testes:

- As três consultas do protótipo, por binding em `tests/`, comparadas com os comandos de hoje no domínio de exemplo.
- `src/` não importa `ctk`, e um teste confere isso.
- A versão e o SHA-256 do CTK são exatos.

## 8. Mutações

Cada uma precisa ser achada por um teste. Uma mutação cujo texto não foi encontrado não conta.

1. Importar um provider no núcleo.
2. Aceitar um schema dentro do descritor.
3. Executar em `reflect.validate`.
4. Tomar a falta de contexto por uma pessoa.
5. Mostrar na ajuda o que o contexto não vê.
6. Permitir quando a mediação falha.
7. Confiar na classe do descritor.
8. Trocar a ordem das linhas 4 e 1 da tabela, revelando que uma capacidade escondida existe.
9. Aceitar `true` como número.
10. Ficar com a última de duas chaves repetidas.
11. Ignorar uma palavra desconhecida no schema.
12. Aceitar `pending` sem `operation`.
13. Devolver a mensagem de uma exceção.
14. Escrever um envelope de erro na saída padrão com `--value`.

## 9. Gates

- Python 3.11 a 3.14, em Linux. `pip install` da wheel em um ambiente vazio, e a CLI de exemplo rodando a partir dela.
- A wheel não tem dependência de runtime.
- Orçamentos: uma consulta pura com mediana de até 60 ms, pelo método das [medidas](medidas-e-distribuicao.md), e CI de até 3 min.
- Cada PR relata linhas de código e de teste.

## 10. Fora da fatia

Composição, builder, JSONL, pipes, formato humano além da ajuda, efeitos, ContextProvider do SAWE, manifesto em arquivo, descoberta de providers, paginação, tipos gerados, MCP e PyPI.

**Pare e reporte** se um tipo real das três consultas não couber no perfil, se o núcleo precisar conhecer algo do SAWE, ou se a ordem do §4 não puder ser cumprida.
