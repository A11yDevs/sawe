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
| C1-01 | Um texto só vira valor se for JSON em UTF-8, sem chave repetida, `NaN`, infinito ou meio caractere. Limites: 1 MiB, 32 níveis de listas e objetos, 20 mil valores. **Tamanho, níveis e quantidade são conferidos no texto, antes de qualquer valor ser construído** |
| C1-02 | Um valor dado por um programa passa pelas mesmas regras. O que o JSON só aceitaria mudado (tupla, chave que não é texto, função) é recusado. Escrever `1.0` como `1` não é uma mudança |
| C1-03 | O perfil aceita só as palavras do §5.2 da SEP, e `type` como lista de dois nomes diferentes em que um é `null`. As palavras que limitam um valor só se aplicam quando ele não é `null`; `enum` e `const` valem para todos. Outra palavra, ou uma que não diz nada sobre o tipo, recusa o registro e diz onde. `title` e `description` são textos |
| C1-04 | Um booleano não é número. `false`, `0`, `null` e ausente são diferentes. **Um número sem fração é o inteiro:** `1.0`, `1e0` e `1` são lidos como `1`, e `-0.0` como `0`. O limite de 2⁵³−1 em módulo é conferido no texto. Uma fração é lida como o `double` mais próximo; se com isso ela virasse um inteiro, inclusive zero, é recusada |
| C1-05 | Um valor inválido dá o primeiro problema, com `path` em JSON Pointer até o valor mais interno que existe, e `property` quando algo falta ou sobra |
| C1-06 | O resultado é o mesmo de `jsonschema` em casos gerados, com pelo menos mil válidos e mil inválidos. O `jsonschema` é só de desenvolvimento |
| C1-07 | Digest: SHA-256 do JSON com chaves em ordem, sem espaços e em UTF-8. **Tudo o que tem digest só tem inteiros.** Por isso, no perfil 1, `minimum`, `maximum` e os números dentro de `const` e `enum` são inteiros, e uma fração ali recusa o registro. Os valores de um tipo `number` continuam a aceitar frações |

## 3. Registro

| ID | Requisito |
| --- | --- |
| C1-08 | IDs seguem `segmento(.segmento)+@N`, com segmento em `[a-z][a-z0-9_-]*` e `N` positivo sem zero à esquerda. Não há versão implícita |
| C1-09 | O registro é feito uma vez, a partir de providers dados em código, e não muda. Um provider é um nome, tipos e bindings |
| C1-10 | Um descritor tem `id`, `descriptorVersion` (`1`), `description` (texto), `inputType`, `outputType` e `effects`; e pode ter `detailsType`, `limits`, `examples` e `deprecated`. Os objetos dentro dele são fechados: `effects` tem `class` e pode ter `purity` (`"pure"`) e `deterministic` (booleano); `limits` só tem `timeoutMs`, inteiro positivo; `deprecated` tem `message` e pode ter `replacement`, um ID do catálogo. Qualquer outro campo é recusado, inclusive um schema |
| C1-11 | A classe de efeito é do binding, em código. Um descritor com outra é recusado. **Um binding neutro que não é `query` também** |
| C1-12 | O catálogo é recusado inteiro por ID ou tipo repetido, tipo ausente, exemplo que não vale para a entrada, ou binding sem implementação. A mensagem diz qual provider e por quê |
| C1-13 | Um binding `local` ou `sensitive` pode ser registrado e descrito, e não pode ser invocado na C1 |

## 4. Invocação

A ordem importa, e é o oráculo da fatia. A primeira linha que se aplica decide:

| # | Situação | `status` | Código | A implementação roda? |
| --- | --- | --- | --- | --- |
| 1 | O ID não existe, ou a capacidade não é visível nesta chamada | `error` | `UNKNOWN_CAPABILITY` | Não |
| 2 | A entrada não é dado | `error` | `NOT_DATA` | Não |
| 3 | A entrada não é do tipo | `error` | `INVALID_INPUT` | Não |
| 4 | Não é `query` | `refused` | `NOT_OFFERED` | Não |
| 5 | Não é neutra, e `decide` falha ou responde algo que não se entende | `denied` | `MEDIATION_UNAVAILABLE` | Não |
| 6 | Não é neutra, e `decide` disse não | `denied` | Os que a mediação deu | Não |
| 7 | A implementação falhou, ou deu uma resposta que não é do seu tipo ou da forma do envelope | `error` | `IMPLEMENTATION_FAILED` | Sim |
| 8 | A implementação deu um resultado | O que ela disse | O que ela disse | Sim |

**Quando uma capacidade é visível.** Uma neutra, sempre. Uma que não é neutra, só se o host deu um contexto, ligou uma mediação, e `visible` respondeu exatamente `True`. A falta ou a falha de qualquer um dos três a esconde, na invocação e na reflexão. É assim que a C1 cumpre "sem mediação, recusa" (SEP, §4.2): nada roda, e nem a existência da capacidade é revelada. A linha 5 é só para uma capacidade já visível.

O motivo verdadeiro da linha 1 vai para o port de diagnóstico do host (C1-20), e nunca para a resposta.

| ID | Requisito |
| --- | --- |
| C1-14 | A tabela acima é um teste, com uma linha por caso, e a contagem de execuções em cada um. A linha 1 é testada com cada uma das suas causas |
| C1-15 | O contexto é pedido ao host a cada chamada. Quem chama não o dá, nem por payload nem por opção. O núcleo não olha dentro dele |
| C1-16 | **Neutra** é uma propriedade do binding, em código: não diz nada do estado gerenciado. Só as neutras dispensam contexto |
| C1-17 | O envelope é fechado e tem uma só forma, a da tabela do §4.1, venha o resultado do serviço ou da implementação |
| C1-18 | `operation` é um objeto fechado com `owner`, `id` e `observe`, três textos não vazios; `observe` é um ID com versão. Um valor de outra forma equivale à falta dele. `pending` sem `operation` é uma falha da implementação. `uncertain` a leva quando a operação é conhecida, e continua `uncertain` sem ela. Nos outros resultados, `operation` é uma falha da implementação |
| C1-19 | Entrada, resultado e razões são cópias. Nada que a implementação guarde muda uma resposta já dada |
| C1-20 | A resposta não mostra a mensagem de uma exceção inesperada. Um host pode receber o erro por um port de diagnóstico, que não muda a resposta |
| C1-21 | A implementação é chamada com o valor e com um objeto imutável da chamada, que tem `context` e `timeout_ms`, este nulo se o descritor não o declara. O núcleo não interrompe ninguém: cumprir o tempo é da implementação, e a documentação diz isso |

### 4.1 O envelope

| Campo | Quando existe |
| --- | --- |
| `protocol` (`1`), `capability` e `status` | Sempre |
| `result` e `resultType` | Os dois, só em `ok` |
| `error` | Só em `error`, e sempre: um objeto com `code` e, se houver, `message`, `path` e `property` |
| `reasons` | Em todos os outros resultados, e sempre: uma lista de objetos com `code` e, se houver, `message`. Em `denied` e `refused` ela tem pelo menos uma razão; nos demais pode ser vazia |
| `details` e `detailsType` | Os dois, em um resultado que não é `ok`, se o descritor declara `detailsType` e a implementação os deu. O valor é conferido contra o tipo |
| `operation` | Só em `pending`, sempre, e em `uncertain`, quando conhecida (C1-18) |

- **Um `error` tem um só código.** Se a implementação tem mais a dizer, isso vai em `details`.
- **`details` sem `detailsType` declarado é uma falha da implementação,** como um `result` fora do tipo.
- Uma só função monta o envelope. Um teste confere os campos exatos da resposta de cada linha da tabela do §4 e de cada um dos nove resultados.
- Um cancelamento é um `error` com o código `CANCELLED`.

## 5. Reflexão

| ID | Requisito |
| --- | --- |
| C1-22 | `reflect.list@1`, `describe@1`, `validate@1` e `help@1` são capacidades neutras, invocadas como as outras |
| C1-23 | As quatro usam a mesma visibilidade da invocação, por uma só função. Sem contexto, sem mediação ou com `visible` em falha, mostram só as neutras. Uma capacidade escondida e uma que não existe dão respostas iguais, salvo o nome pedido |
| C1-24 | `list` filtra por classe e por namespace, que termina em um ponto: `text` não inclui `textbook.read@1`. A ordem é estável. `list` diz o digest do catálogo visível: o dos seus descritores, com os digests dos tipos e **sem `examples`**, que podem ter frações e não mudam o contrato |
| C1-25 | `describe` traz os tipos de entrada, de saída e de `details`, quando há, com schema e digest. `validate` não executa nada |
| C1-26 | `help` é texto derivado do registro. Uma capacidade nova aparece nela sem linha de código a mais |

## 6. CLI e SDK

| ID | Requisito |
| --- | --- |
| C1-27 | `NOME@VERSÃO [--value] [--format json\|human] [JSON]`, com as opções em qualquer ordem antes do JSON. Uma opção repetida é recusada. O objeto vem de um argumento ou da entrada padrão, e nunca dos dois. Sem nenhum, em um terminal, mostra o uso |
| C1-28 | A saída padrão só tem o envelope, ou o resultado com `--value`. Com `--value`, só um `ok` escreve ali. Qualquer outro, **inclusive `observed`**, deixa a saída padrão vazia, põe o envelope na saída de erro e termina com código diferente de zero |
| C1-29 | Códigos de saída: 0 para `ok`; 0 para `observed`, e 1 com `--value`; 2 para `denied` e `refused`; 3 para `pending`; 1 para o resto |
| C1-30 | `--help` e `NOME@VERSÃO --help` são projeções de `reflect.list` e `reflect.help`. A ajuda de um nome desconhecido diz isso na saída de erro e termina com 1 |
| C1-31 | A CLI é uma função que o host chama com o seu serviço. O pacote não instala um comando `ctk` |
| C1-32 | O cliente do SDK chama o mesmo serviço, e dá os mesmos envelopes. Um conjunto de vetores roda pelos dois |
| C1-33 | Importar `ctk` não carrega CLI, provider ou outro módulo fora do núcleo |
| C1-34 | `--format human` é pedido, e nunca adivinhado. Um só renderizador genérico mostra o resultado, as razões, os códigos e os detalhes de qualquer envelope, sem cor, e sem código por capacidade. O código de saída é o mesmo. Com `--value`, é recusado |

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
8. Trocar a ordem das linhas 3 e 1 da tabela, revelando que uma capacidade escondida existe.
9. Aceitar `true` como número.
10. Ficar com a última de duas chaves repetidas.
11. Ignorar uma palavra desconhecida no schema.
12. Aceitar `pending` sem `operation`.
13. Devolver a mensagem de uma exceção.
14. Escrever um envelope de erro na saída padrão com `--value`.
15. Tomar por visível o que não tem mediação, ou cujo `visible` falhou.
16. Aceitar um binding neutro com efeito.
17. Terminar com 0 um `observed` pedido com `--value`.
18. Aceitar uma fração em `minimum`, e mudar o digest entre `1` e `1.0`.
19. Tomar um prefixo por um namespace.
20. Aplicar `minLength` a um `null` permitido.

O roteiro roda antes os testes sem mutação, e para se eles não passam. Uma mutação só conta como achada se um teste falhou, e não se a coleta falhou.

## 9. Gates

- Python 3.11 a 3.14, em Linux. `pip install` da wheel em um ambiente vazio, e a CLI de exemplo rodando a partir dela.
- A wheel não tem dependência de runtime.
- Orçamentos: uma consulta pura com mediana de até 60 ms, pelo método das [medidas](medidas-e-distribuicao.md), e CI de até 3 min.
- Cada PR relata linhas de código e de teste.

## 10. Fora da fatia

Composição, builder, JSONL, pipes, tabelas e outros formatos além de `json` e `human`, efeitos, `maxInputBytes`, ContextProvider do SAWE, manifesto em arquivo, descoberta de providers, paginação, tipos gerados, MCP e PyPI.

**Pare e reporte** se um tipo real das três consultas não couber no perfil, se o núcleo precisar conhecer algo do SAWE, ou se a ordem do §4 não puder ser cumprida.
