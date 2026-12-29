# SEP-0005, fatia C0 — Parecer

**Data:** 29/12/2026. **Destinatário:** mantenedor. **Pacote:** P8 do [plano da C0](plano-c0.md).
**Evidência:** [inventário](inventario.md), [contratos da Toolbox](contratos-toolbox.md), [contexto e ameaça](contexto-e-ameaca.md), [protótipo](prototipo-c0.md), [medidas e distribuição](medidas-e-distribuicao.md).
**Próxima fatia:** [especificação da C1](especificacao-c1.md) e [prompt](prompt-c1.md).

## 1. Recomendação

**Fazer o CTK em repositório separado, começar pela C1, e reduzir o que a 1.3.0 promete sobre identidade.**

1. **CTK:** pela tabela do §6 do plano, o caso é "repositório separado".
2. **C1:** pode começar. Não depende de identidade nem de efeitos, e não entra em runtime no SAWE.
3. **C3a e C3b:** não cabem inteiras na 1.3.0 com a máquina como está. O `sawe-role` fica.

## 2. As condições do plano

| Condição para o repositório separado | Situação |
| --- | --- |
| C0-T1 a C0-T6 passam | Sim |
| O segundo domínio muda zero pontos genéricos | Sim |
| Os contratos síncronos da Toolbox cabem sem mudar o núcleo | Sim, para um contrato puro em JSON. Os outros pedem uma referência a artefato, no adaptador, e o "ou nulo", no perfil |
| Está dito o que falta para os assíncronos | Sim: uma referência de operação no envelope, e submeter e observar como capacidades comuns |
| O custo de duas releases está descrito | Sim |
| Esse custo é aceitável | **É a sua decisão.** A favor: quase nenhuma mudança da C1 e da C2 atravessa a fronteira |

**O argumento contrário mais forte:** há um só consumidor, e o CTK não economiza linhas. Se o objetivo fosse só a 1.3.0, o módulo isolado bastaria. A recomendação se apoia na direção que você já ratificou (D-SEP5-18), no reuso pela Toolbox e no fato de que voltar atrás é barato.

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
| **D-C0-7** | A gramática do ID aceita `_`. O perfil de schema aceita `type` com dois nomes, se um for `null`. Nada mais entra na versão 1 do perfil | São as duas faltas com casos reais |
| **D-C0-8** | O envelope ganha `details`, para o que não é `ok`, e `operation`, para `pending` e `uncertain`. O cancelamento é um `error` com código | O protótipo precisou dos dois |
| **D-C0-9** | Ratificar, para a C1, as D-SEP5-02, 06 e 13, com a emenda da D-C0-7, e a parte da D-SEP5-04 sobre chamadas individuais e erros. Lote e pipes ficam para a C2, com a D-SEP5-05 | É o que a C1 usa. As D-SEP5-09, 10, 12 e 14 continuam propostas |
| **D-C0-10** | Adotar os orçamentos do §3 das medidas. No RC-18, a meta passa a ser um contrato por comando e zero pontos genéricos. O custo em linhas é relatado, sem meta | Uma meta de linhas pediria algo que a medida desmente |
| **D-C0-11** | A C3a se divide. Na 1.3.0 entram o gate comum, as consultas e os registros de agentes reconhecidos. A retirada do `sawe-role` e o RC-14 completo esperam o isolamento | [Contexto e ameaça, §7](contexto-e-ameaca.md), saída A |
| **D-C0-12** | A D-SEP4-9 fica no `sawe-role`. No caminho novo, identidade desconhecida recusa todo registro | [Contexto e ameaça, §6](contexto-e-ameaca.md) |
| **D-C0-13** | A C3b sai da 1.3.0 e espera o isolamento. A C3g continua, porque protege também os grants de hoje | §3. **Muda o recorte da D-SEP5-11** |

**As D-C0-11 e D-C0-13 mudam uma decisão ratificada:** o recorte que conclui a SEP. Com elas, a 1.3.0 entrega C1, C2, a primeira parte da C3a e a C3g, e a SEP-0005 continua aberta. A alternativa é manter o recorte e adiar a 1.3.0 até haver isolamento. Se você preferir decidir isso depois, a C1 não espera.

**A autorização da C1 é um pedido à parte,** porque o merge de um documento não autoriza uma fatia. Basta dizer que a C1 pode começar.

## 5. Depois da sua decisão

1. Você cria o repositório, vazio e com a licença MIT, e o liga a este projeto.
2. O Architect abre nele a PR de base: `AGENTS.md`, CI e empacotamento.
3. O Developer recebe o [prompt da C1](prompt-c1.md), uma PR por vez.
4. Se a D-C0-13 for aceita, a emenda da SEP e da issue #170 vem em uma PR própria.

**Se a escolha for o módulo isolado,** a especificação da C1 vale sem mudança de conteúdo: a pasta passa a ser `src/ctk`, com o teste de imports, e a PR de base não existe.

## 6. O que não foi conferido

- As consultas do domínio de software, com Orca e GitHub, no caminho novo.
- Um agente do OpenCode aberto pelo Orca.
- O custo do isolamento por usuário do sistema.
- Se o nome `A11yDevs/ctk` está livre.
- Um consumidor escrito por outra pessoa. É a C6.
