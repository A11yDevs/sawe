# SEP-0005, fatia C0 — Plano de execução

**Estado:** a execução da C0 foi autorizada pelo mantenedor em 29/12/2026. As decisões D-C0-1 a D-C0-4, no §8, foram ratificadas por ele no merge da [#169](https://github.com/A11yDevs/sawe/pull/169), na mesma data.
**Base lida:** `main@8357ae1`, com a 1.2.0 publicada.
**Acompanhamento:** [#170](https://github.com/A11yDevs/sawe/issues/170). O andamento fica lá, e não aqui.
**Relação:** [SEP-0005](../../architecture/sep/sep-0005-reflective-composable-capabilities.pt-br.md), §11 (fatias e critérios), §4.1 (contexto), §4.2 (fronteira) e §10.1 (distribuição).

## 1. O que a C0 responde

A C0 não entrega funcionalidade. Ela responde a cinco perguntas, com evidência:

1. O que a superfície atual oferece, por quais caminhos, e o que cada resposta vira nos contratos da SEP?
2. Que evidência de identidade o Orca, o OpenCode e o shell local conseguem dar? Ela basta para o RC-14?
3. A fronteira do CTK se sustenta com dois domínios, sem mudar o núcleo?
4. Os contratos reais da Acessilia Toolbox cabem no mesmo modelo?
5. Quanto custa hoje expor uma capacidade, e quanto custaria com o CTK?

Com elas, o Arquiteto recomenda repositório separado, módulo isolado ou parada, e especifica a C1.

## 2. Ponto de partida, já medido

O que segue foi lido no código para escrever este plano. Os pacotes do §3 completam e conferem.

| Fato | Onde | O que significa para a C0 |
| --- | --- | --- |
| 20 comandos estáveis, com campos, códigos e valores em uma tabela legível por máquina | `tests/fixtures/public_surface/surface-1.json` | O inventário parte dela, e não de leitura manual |
| A classe `query`, `local` ou `sensitive` já existe em código para 21 ações: 13, 5 e 3 | `sawe.role.ACTIONS` | É a fonte única a preservar (D-SEP4-7). Hoje só vale para quem entra pelo `sawe-role` |
| A classe é por comando: `dispatch` é `sensitive` mesmo sem `--live`, que só observa | `sawe.role.ACTIONS`; SEP-0005 §6.2 | O mapeamento precisa dizer se a versão que só observa é outra capacidade |
| A CLI de uma pessoa não passa pela mediação do papel; vale a autorização, a política e a última conferência | `sawe.cli`, `sawe.role.Gate` | "Um só gate" é trabalho da C3a, e não só mudança de parser |
| Há cinco leitores de argumentos: `sawe`, `sawe-role`, `sawe_orca.grants` e os hosts `dispatch_pilot` e `review_pilot` | `ArgumentParser` em `src/` | Todos entram no mapa de caminhos |
| O nome de uma ação é o do comando com opções, como `reconcile --dry-run` | `sawe.role._action` | O texto do comando é hoje parte do contrato |
| A identidade observada vem de `OPENCODE_SESSION_ID`, e o código diz que não é prova | `sawe_orca.role_cli.who_asks` | É o maior risco: sem evidência melhor, a retirada do `sawe-role` espera |
| Quatro formas de serializar antes de um digest | `authorization`, `coordination`, `machine`, `planning_basis`, `reconciliation` e outros | Nenhuma muda (D-SEP5-08). O CTK define a sua, só para o que é novo |
| Leitor estrito de JSONC, sem chave repetida e com limites | `sawe.machine.parse` | Candidato a reaproveitar. Só aceita inteiros de até nove dígitos e responde com `MachineError` |
| Composição do host por objetos já construídos, com ports em `Protocol`, sem import por nome | `sawe.composition`, `tests/test_packaging.py` | O Composition Root e o teste de fronteira já têm um modelo. `Runtime` recebe `argparse`, o que o prende à CLI |
| Segundo domínio pronto | `examples/documents` | Serve de teste da extensão, além de um domínio de texto puro |
| O repositório não tem arquivo de licença | raiz | Precisa de decisão antes de publicar um CTK separado |

**Base de desempenho**, em contêiner Linux com 4 núcleos e Python 3.13, 20 execuções depois de uma de aquecimento. É ordem de grandeza: a C0 mede de novo, com o método do pacote P6.

| Medida | Mediana | p95 |
| --- | --- | --- |
| `python -c pass` | 13 ms | 18 ms |
| `import sawe.cli` | 94 ms | 134 ms |
| `sawe --help` | 204 ms | 239 ms |
| `sawe domain list` | 184 ms | 228 ms |
| `sawe status`, journal vazio | 194 ms | 216 ms |

**Base de custo.** As três últimas opções públicas, todas de encerramento, mudaram os mesmos três arquivos genéricos (`cli.py`, `composition.py` e `journal.py`), além dos da integração:

| Mudança | `src/` | Testes | Arquivos em `src/` |
| --- | --- | --- | --- |
| `--not-started` (`e674e31`) | +350 | +942 | 11 |
| `--undelivered` (`8b9478e`) | +394 | +389 | 8 |
| `--unanswered` (`3ad6f1e`) | +235 | +217 | 9 |

Esses números misturam lógica de domínio e exposição. O P6 separa as duas partes: só a segunda é o que o CTK pode reduzir.

## 3. Pacotes de trabalho

| Pacote | Entrega | Depende de | Precisa do mantenedor |
| --- | --- | --- | --- |
| **P1 — Inventário da superfície** | Tabela, gerada e conferida contra `surface-1.json`, com cada comando e forma: ID candidato, classe, binding interno, tipos de entrada e saída, resultado da SEP para cada `status` atual, e o que não tem equivalente | — | Não |
| **P2 — Caminhos e gate** | Todo caminho que chega a uma leitura, a um registro ou a um efeito; quais passam pela mediação; todo consumidor do `sawe-role` (código, regras do host, skill, roteiros, documentos) e o destino de cada um | — | Não |
| **P3 — Identidade e ameaça** | O que o Orca, o OpenCode e o shell provam, com que garantia; modelo de ameaça; o menor ContextProvider; recomendação sobre a D-SEP4-9 | P2 | Sim: um roteiro só de leitura, na máquina dele |
| **P4 — Contratos da Toolbox** | Inventário por leitura do repositório: nomes, síncrono e assíncrono, estados de jobs, idempotência, transporte, isolamento; o que cabe, o que não cabe e o que seria reaproveitável | — | Não |
| **P5 — Protótipo da fronteira** | Patch descartável, descrito no §4 | P1 | Não |
| **P6 — Medidas** | Método e números do RC-11 e do RC-18, antes e com o protótipo (§5) | P5 para a segunda metade | Não |
| **P7 — Distribuição** | Nomes, licença, empacotamento, versões, atualização e rollback; comparação entre repositório separado e módulo isolado | P4, P5, P6 | Não |
| **P8 — Parecer e C1** | Parecer com a recomendação do §6, decisões prontas para o mantenedor, e a especificação da C1 com o prompt do Developer | todos | Decide |

**Ordem:** P1, P2 e P4 começam juntos. P5 vem depois do P1. P3 é o caminho crítico para a C3a, e por isso começa logo depois do P2. P6, P7 e P8 fecham.

**Entrega em PRs, só de documentos:**

| PR | Conteúdo |
| --- | --- |
| C0-A | P1, P2 e P4: [`inventario.md`](inventario.md), o teste que o confere contra a superfície, e [`contratos-toolbox.md`](contratos-toolbox.md) |
| C0-B | P3: `contexto-e-ameaca.md` e o roteiro de leitura |
| C0-C | P5 a P8: `prototipo-c0.patch`, medidas, `parecer-c0.md` e a especificação da C1 |

## 4. O protótipo (P5)

**Escopo:** o suficiente para poder falhar.

- Registro, tipos nominais, o leitor do perfil fechado de schema, `reflect.list`, `describe`, `validate` e `help`, um serviço de invocação e os ports de contexto, mediação e execução.
- Uma CLI e um SDK mínimos sobre o mesmo serviço, e o builder de uma sequência de duas consultas.
- **Dois providers:** um de texto puro (`text.normalize@1` e `text.trim@1`) e um que lê do exemplo `examples/documents`.
- **Três consultas do SAWE por binding:** `domain list`, `operation show` e `plan`. Elas cobrem uma resposta simples, um erro por ausência e um resultado que se abstém.
- Uma mediação falsa, controlada pelo teste. Nenhum efeito, nem registro local.

**Fora:** composição com efeitos, MCP, HTTP, subprocesso, autocompletar, tabelas, stubs gerados, descoberta de providers instalados e qualquer mudança no `sawe-role`.

**O que ele precisa mostrar:**

| Id | Pergunta | Como se vê |
| --- | --- | --- |
| C0-T1 | O núcleo é independente? | Um teste de imports, no molde do `test_packaging`: o núcleo só importa a biblioteca padrão |
| C0-T2 | O segundo domínio entra sem mudar o núcleo? | O diff do segundo provider não toca núcleo, CLI nem compositor |
| C0-T3 | As três consultas mantêm o sentido? | Respostas antiga e nova comparadas por uma tabela escrita à mão, com recusas e abstenção |
| C0-T4 | SDK e dado são a mesma composição? | Mesma definição e mesmo digest; uma folha `local` é recusada antes da primeira chamada |
| C0-T5 | Sem mediação há recusa? | Sem o port, com ele em erro e com contexto ausente: recusa e zero execuções |
| C0-T6 | O leitor do schema basta? | Paridade com `jsonschema` sobre casos positivos e negativos; lista dos tipos reais que não couberam |

**Mutações que precisam ser achadas:** importar um provider no núcleo; repetir um schema no descritor; executar no `check`; conferir só a raiz do grafo; tomar contexto ausente por uma pessoa; mostrar na ajuda uma capacidade que o contexto não vê.

## 5. Medidas (P6)

| Medida | Como | Para quê |
| --- | --- | --- |
| Custo de exposição por capacidade | Linhas e arquivos de parser, projeção, ajuda, documentação e testes, sem a lógica de domínio, em três casos: uma consulta, um registro local e uma consulta do segundo domínio | RC-18 |
| Pontos genéricos modificados | Arquivos do núcleo, da CLI e do compositor tocados por uma capacidade nova | RC-18; objetivo: zero |
| Infraestrutura fixa | Linhas do protótipo, separadas em núcleo, adaptadores e testes | RC-18 |
| Contratos duplicados | Lugares em que o mesmo comando é descrito à mão: parser, `ACTIONS`, superfície, documentos | RC-15 |
| Latência fria | Mediana e p95 de 20 execuções, no mesmo ambiente, antes e depois | RC-11 |
| Memória e tamanho da descoberta | Pico do processo; bytes de `reflect.list` e de `describe` | RC-11 |
| Duração da CI | Tempo dos jobs atuais, e o que o protótipo acrescentaria | RC-11 |

Um aumento é relatado como um ganho seria. Linha de teste não é economia, e nenhuma guarda sai para melhorar um número.

## 6. Saída: o que decide a recomendação

| Recomendação | Quando |
| --- | --- |
| **Repositório separado** | C0-T1 a C0-T6 passam; o segundo domínio muda zero pontos genéricos; o P4 mostra que os contratos síncronos da Toolbox cabem sem mudar o núcleo e diz o que falta para os assíncronos; o custo de duas releases está descrito e é aceitável |
| **Módulo isolado, por enquanto** | A fronteira passa, mas os contratos da Toolbox não cabem, ou o custo da separação supera o ganho com um só consumidor. A regra de imports é a mesma |
| **Parar e trazer alternativa** | O núcleo precisa conhecer o SAWE para funcionar, uma das três consultas muda de sentido, ou a exposição custa o mesmo que hoje |

O RC-14 tem saída própria, independente das três: se o P3 não encontrar evidência de identidade suficiente, a C1 e a C2 continuam possíveis, e a retirada do `sawe-role` na C3a espera, como a SEP já diz.

## 7. Limites

- **Nada em `src/`, na CI, nas dependências, nas políticas ou nos goldens.** O protótipo é um patch, como os das SEPs anteriores.
- **A 1.2.0 e os pilotos não são tocados.** Os pilotos usam a wheel publicada, e a [#103](https://github.com/A11yDevs/sawe/issues/103) segue independente.
- **A Toolbox é só lida.** Nenhuma branch, issue ou PR lá.
- **O roteiro do P3 só lê, mostra o que vai fazer e pergunta antes.** Ele não envia nada e não imprime caminhos, contas, tokens ou texto de sessão. O mantenedor confere a saída antes de colá-la, porque o repositório é público.
- **Nenhum repositório novo, e nenhuma fatia depois da C0**, sem autorização expressa.

## 8. Decisões deste plano

| ID | Decisão | Estado |
| --- | --- | --- |
| D-C0-1 | O protótipo é um patch descartável em `docs/specs/sep-0005/`, sem código em `src/` durante a C0 | Ratificada na #169 |
| D-C0-2 | A recomendação sobre o repositório segue a tabela do §6 | Ratificada na #169 |
| D-C0-3 | O protótipo se limita a consultas: texto puro, exemplo documental e três do SAWE | Ratificada na #169 |
| D-C0-4 | A falta de evidência de identidade segura só a retirada do `sawe-role` e o que depende dela, e não a C1 nem a C2 | Ratificada na #169 |

## 9. Gates

Cada PR roda os [gates do AGENTS.md](../../../AGENTS.md#gates). O protótipo roda fora do repositório, sobre um clone, e o parecer diz a base, o ambiente e o que não foi conferido.
