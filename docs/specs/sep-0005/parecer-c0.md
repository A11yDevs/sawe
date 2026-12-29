# SEP-0005, fatia C0 — Parecer

**Data:** 29/12/2026. **Destinatário:** mantenedor. **Pacote:** P8 do [plano da C0](plano-c0.md).
**Evidência:** [inventário](inventario.md), [contratos da Toolbox](contratos-toolbox.md), [contexto e ameaça](contexto-e-ameaca.md), [protótipo](prototipo-c0.md), [medidas e distribuição](medidas-e-distribuicao.md).
**Próxima fatia:** [especificação da C1](especificacao-c1.md) e [prompt](prompt-c1.md).

## 1. Recomendação

**Fazer o CTK em repositório separado, começar pela C1, e reduzir o que a 1.3.0 promete sobre identidade.**

1. **CTK:** das saídas do §6 do plano, "repositório separado" é a mais próxima, com duas condições atendidas só em parte (§2). A recomendação é uma escolha, e não um resultado da tabela.
2. **C1:** pode começar. Não depende de identidade nem de efeitos, e não entra em runtime no SAWE.
3. **C3a e C3b:** não cabem inteiras na 1.3.0 com a máquina como está. O `sawe-role` fica.

## 2. As condições do plano

| Condição para o repositório separado | Situação |
| --- | --- |
| C0-T1 a C0-T6 passam | Sim |
| O segundo domínio muda zero pontos genéricos | Sim |
| Os contratos síncronos da Toolbox cabem sem mudar o núcleo | **Em parte.** O núcleo não muda. O perfil de schema aceita 12 dos 72 schemas como estão, e 26 com o que esta PR propõe (§2.1) |
| Está dito o que falta para os assíncronos | Sim: uma referência de operação no envelope, e submeter e observar como capacidades comuns |
| O custo de duas releases está descrito | Sim |
| A exposição não custa o mesmo que hoje, senão o plano manda parar | **Depende da medida.** Em linhas de Python, custa o mesmo ou um pouco mais. Em lugares escritos à mão, cai de 5 para 1, e em pontos genéricos, a zero |
| Esse custo é aceitável | **É a sua decisão.** A favor: quase nenhuma mudança da C1 e da C2 atravessa a fronteira |

**O argumento contrário mais forte:** há um só consumidor, o CTK não economiza linhas, e a maior parte dos contratos da Toolbox ainda não cabe no perfil. Se o objetivo fosse só a 1.3.0, o módulo isolado bastaria. A recomendação se apoia na direção que você já ratificou (D-SEP5-18), no reuso pela Toolbox e no fato de que voltar atrás é barato.

### 2.1 O que fica de fora da Toolbox

Dos 72 schemas da `release/0.3.0`, 26 caberiam no perfil 1 se um adaptador, antes do registro, resolvesse os `$ref`, tirasse as anotações e escrevesse "ou nulo" como `type`. Os outros 46 param primeiro em:

| O que falta | Schemas | Situação |
| --- | ---: | --- |
| `pattern` | 20 | Fora do perfil 1. É o primeiro candidato a uma versão 2, com o custo de escolher uma linguagem de expressões e limitar o seu tempo |
| `oneOf` | 13 | Fora. Pede um tipo por caso, ou um campo que diga qual é o caso |
| `anyOf` que é uma união de verdade | 4 | Fora, pelo mesmo motivo |
| `exclusiveMinimum` | 4 | Fora do perfil 1. Com inteiros, `minimum` diz o mesmo |
| Outros: `additionalProperties` com schema, `allOf`, `patternProperties` | 5 | Fora |

Além dos schemas:

- **Nenhum dos 56 manifestos publica o schema dos seus parâmetros.** É a maior lacuna, e só a Toolbox pode resolvê-la.
- **O conteúdo binário** pede uma referência a artefato, no adaptador.
- **Um schema usa uma fração em `enum`** (`0.5`), que a D-C0-7 recusa. Ele já ficava fora por outra razão.

**Por que isso não muda a recomendação:** o que falta está no perfil, que tem versão e pode crescer sem mover a fronteira, e nos manifestos da Toolbox. Mas o reuso por ela não vem com a C1. Ele depende da C6, de um caso concreto e de trabalho nos dois lados.

## 3. O que a C0 mudou no entendimento

| Antes | Agora |
| --- | --- |
| O CTK reduziria o custo de cada capacidade | Ele reduz lugares e pontos genéricos, e não linhas |
| O host talvez provasse quem é pessoa e quem é agente | Só o agente pode ser reconhecido, e não há proteção contra um que insista |
| Os contratos da Toolbox eram todos síncronos | Há operações duráveis e assíncronas na 0.3.0, ainda candidatas |
| O perfil de schema bastaria | Falta o "ou nulo", nos dois projetos |
| Retirar o `sawe-role` era trabalho de migração | Depende de isolamento, que é outro projeto |

**A C3b também é afetada.** Uma operação sensível pede a autoridade de uma pessoa, e o caminho novo não tem como reconhecê-la. Um grant pode ser escrito por quem tem acesso à conta. Ou a C3b espera o isolamento, ou aceita a mesma garantia que a CLI de hoje dá, dita por escrito. Isso não estava claro no documento de contexto e ameaça.

## 4. Decisões

Propostas. O merge desta PR as ratifica, salvo as que você separar.

| ID | Decisão | Por quê |
| --- | --- | --- |
| **D-C0-5** | O CTK nasce em repositório próprio, com o módulo `ctk`, a distribuição `a11ydevs-ctk` e a licença MIT. Quem cria o repositório é o mantenedor | §2, e o §4 das [medidas](medidas-e-distribuicao.md) |
| **D-C0-6** | Até a C3a, o CTK é dependência só de desenvolvimento do SAWE. A partir dela, versão exata com SHA-256 | Uma falha do CTK não alcança uma release |
| **D-C0-7** | A gramática do ID aceita `_`. O perfil de schema aceita `type` com dois nomes, se um for `null`. Os números escritos em um schema são inteiros. Nada mais entra na versão 1 do perfil | O "ou nulo" falta nos dois projetos, e `_` está em 9 IDs da Toolbox e nos nomes atuais do SAWE. Só com inteiros, o digest não depende de como cada linguagem escreve uma fração |
| **D-C0-8** | O envelope é fechado e tem uma só forma: `error` só em `error`, `reasons` nos outros que não são `ok`, `details` com tipo declarado, e `operation` para `pending` e `uncertain`. O cancelamento é um `error` com código. Na CLI, `pending` termina com 3, e com `--value` só um `ok` termina com 0 | O protótipo precisou de `details` e `operation`, e respondia `error` de duas formas |
| **D-C0-9** | Ratificar, para a C1, as D-SEP5-02, 06 e 13, com a emenda da D-C0-7, e a parte da D-SEP5-04 sobre chamadas individuais e erros. Lote e pipes ficam para a C2, com a D-SEP5-05 | É o que a C1 usa. As D-SEP5-09, 10, 12 e 14 continuam propostas |
| **D-C0-10** | Adotar os orçamentos do §3 das medidas. No RC-18, a meta passa a ser um contrato por comando e zero pontos genéricos. O custo em linhas é relatado, sem meta | Uma meta de linhas pediria algo que a medida desmente |
| **D-C0-11** | A C3a se divide. Na 1.3.0 entram o gate comum, as consultas e os registros de agentes reconhecidos. A retirada do `sawe-role` e o RC-14 completo esperam o isolamento | [Contexto e ameaça, §7](contexto-e-ameaca.md), saída A |
| **D-C0-12** | A D-SEP4-9 fica no `sawe-role`. No caminho novo, identidade desconhecida recusa todo registro | [Contexto e ameaça, §6](contexto-e-ameaca.md) |
| **D-C0-13** | A C3b sai da 1.3.0 e espera o isolamento. A C3g continua, porque protege também os grants de hoje | §3. **Muda o recorte da D-SEP5-11** |

**As D-C0-11 e D-C0-13 mudam decisões ratificadas:** o recorte que conclui a SEP (D-SEP5-11) e a remoção do `sawe-role` no fim da C3a (D-SEP5-15). Com elas, a 1.3.0 entrega C1, C2, a primeira parte da C3a e a C3g, e a SEP-0005 continua aberta. A alternativa é manter o recorte e adiar a 1.3.0 até haver isolamento. Se você preferir decidir isso depois, a C1 não espera.

**O que muda na SEP.** As decisões aceitas pedem uma emenda, em uma PR própria:

| Decisão | O que ela muda |
| --- | --- |
| D-C0-5, 6 | §10.1: nome, licença e forma da dependência |
| D-C0-7 | §5.1, a gramática do ID; §5.2 e D-SEP5-13, o perfil |
| D-C0-8 | §6.2: a forma do envelope e os códigos de saída |
| D-C0-9 | Estado das D-SEP5-02, 04, 06 e 13 |
| D-C0-10 | RC-18, a meta; RC-11, os orçamentos |
| D-C0-11 | D-SEP5-11, o recorte; **D-SEP5-15**, porque o `sawe-role` não sai no fim da C3a; RC-14 |
| D-C0-12 | D-SEP4-9 da SEP-0004, restrita ao `sawe-role` |
| D-C0-13 | D-SEP5-11, o recorte; a ordem do §11 |

**A autorização da C1 é um pedido à parte,** porque o merge de um documento não autoriza uma fatia. Basta dizer que a C1 pode começar.

## 5. Depois da sua decisão

1. O repositório `A11yDevs/ctk` já foi criado pelo mantenedor, em 29/12/2026. Falta ligá-lo a este projeto e conferir a licença.
2. O Architect abre nele a PR de base: `AGENTS.md`, CI e empacotamento.
3. O Developer recebe o [prompt da C1](prompt-c1.md), uma PR por vez.
4. O Architect abre a PR que emenda a SEP e a issue #170 com todas as decisões aceitas (§4). As da C1 (D-C0-5 a D-C0-10) entram antes de o Developer começar.

**Se a escolha for o módulo isolado,** a especificação da C1 vale sem mudança de conteúdo: a pasta passa a ser `src/ctk`, com o teste de imports, e a PR de base não existe.

## 6. O que não foi conferido

- As consultas do domínio de software, com Orca e GitHub, no caminho novo.
- Um agente do OpenCode aberto pelo Orca.
- O custo do isolamento por usuário do sistema.
- Um consumidor escrito por outra pessoa. É a C6.
