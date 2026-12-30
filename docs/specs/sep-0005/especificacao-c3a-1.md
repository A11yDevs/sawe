# SEP-0005, fatia C3a, primeira parte — O gate comum da `sawe`

**Data:** 30/12/2026. **Destinatários:** mantenedor (revisão e ratificação) e, depois dela, o agente Developer.
**Estado:** proposta. O mantenedor autorizou a primeira parte da C3a em 30/12/2026, com cinco ressalvas (§2), e pediu só a especificação. **Nada é implementado antes do merge que a ratifica.**
**Base:** `main@03e81d3`, com o CTK 0.2.0 só nos testes. **Relação:** [SEP-0005](../../architecture/sep/sep-0005-reflective-composable-capabilities.pt-br.md), §4.1, §6.1 e §13.3; [inventário](inventario.md); [contexto e ameaça](contexto-e-ameaca.md); D-C0-6, 11 e 12.

## 1. O que a fatia entrega

As consultas e os registros locais ganham nomes com versão na `sawe`, como `workflow.plan@1`, para um agente reconhecido. Eles passam pela mesma conferência de papel, estado e política que o `sawe-role` já usa.

```bash
sawe --profile demo workflow.plan@1 '{"target":"EXAMPLE/REPO#1"}'
sawe --profile demo --mode execute workflow.track@1 '{"operation":"op_1"}'
```

| Muda | Não muda |
| --- | --- |
| A `sawe` aceita `NOME@VERSÃO` | Os comandos atuais: opções, respostas e códigos |
| O CTK passa a ser dependência de execução | O perfil, a política `role.rego`, a máquina, o journal e os grants |
| As regras do `coordinator-sawe.json` | O que o `sawe-role` faz e responde |

**Não entra efeito externo nenhum,** e nada que hoje é reservado a uma pessoa passa a ser oferecido a um agente.

## 2. As ressalvas do mantenedor

| # | Ressalva | Onde é cumprida |
| --- | --- | --- |
| 1 | A restrição a uma pessoa não reconhecida é transitória | §5, D-C3A-3 |
| 2 | O `sawe-role` é só transitório, sem expansão, e a remoção futura é preservada | §7, D-C3A-4 |
| 3 | A tradução dos nomes é centralizada, explícita e testável, sem política duplicada nem SAWE no CTK | §6, D-C3A-5 |
| 4 | Mediação contextual não é isolamento, e o RC-14 não é dado por atendido | §3 |
| 5 | A migração do `coordinator-sawe.json` tem testes contra desvios e regressões | §8, D-C3A-7 |

## 3. Mediação não é isolamento

**Mediação contextual** é o que esta fatia entrega: a SAWE confere quem pede, com a evidência que o host dá, e julga o que passa por ela. **Isolamento efetivo** é o sistema operacional impedir que um processo alcance o que não é seu. A SAWE não o dá, e esta fatia não o aproxima.

| Situação | Com esta fatia |
| --- | --- |
| Um agente erra e pede o que não é do seu papel | A mediação recusa |
| Um agente declara a sessão de outro, trocando uma variável | A mediação recusa, porque o comando não está em andamento naquela sessão. A exceção é a outra sessão rodar o mesmo texto no mesmo instante |
| Um agente chama um comando atual por outro programa ou abre um terminal | **Passa.** Só as regras do host podem segurar, e elas não veem tudo |
| Um agente chama o Python direto, ou escreve no journal, no perfil, na política ou em um grant | **Passa** |

**O RC-14 continua aberto:**

| O que o RC-14 pede | Depois desta fatia |
| --- | --- |
| Uma só CLI, com visões por contexto | Em parte: o `sawe-role` ainda existe |
| Contexto ausente, papel declarado, perfil ou pasta trocados não dão autoridade | Atendido no caminho novo |
| Contexto forjado não dá autoridade | **Não.** Só a troca de variável é detectada |
| Nenhum caminho escapa do gate | **Não.** Os comandos atuais, o `sawe-role` e o Python direto continuam |
| Teste no host real | No piloto, para o que é possível (§11) |
| Sem `sawe-role` | **Não.** É a segunda parte da C3a, com o isolamento |

Nenhum texto, nome ou resposta desta fatia chama a mediação de isolamento, barreira ou prova de identidade, nem diz que o RC-14 foi atendido (C3A-22).

## 4. Decisões

Propostas. O merge desta PR as ratifica, salvo as que o mantenedor separar. As D-C3A-1, 3, 4, 5 e 7 detalham o que ele autorizou. As D-C3A-2, 6, 8, 9 e 10 são propostas novas.

| ID | Decisão | Origem e porquê |
| --- | --- | --- |
| **D-C3A-1** | Quem não é reconhecido só tem ajuda, descoberta e consultas neutras: `reflect.*`, `compose.*`, `host.whoami@1` e `planning.verify@1` | Autorização. As neutras nada dizem do estado gerenciado |
| **D-C3A-2** | **Reconhecido** é o agente cuja chamada em andamento é este mesmo comando (`corroborated`) e que o perfil põe em um só papel que coordena. Vale também para as consultas. O papel não é pedido: vem do perfil | A sessão só declarada é escolhida por quem chama, e aceitá-la seria aceitar um papel declarado |
| **D-C3A-3** | A restrição a uma pessoa é transitória, com as condições de saída do §5 | Ressalva 1 |
| **D-C3A-4** | O `sawe-role` fica congelado e isolado para ser removido (§7) | Ressalva 2 |
| **D-C3A-5** | Uma só tabela, no SAWE, liga cada nome novo à ação de hoje. O perfil e a política continuam a usar só os nomes de hoje | Ressalva 3. O perfil não muda, e voltar à versão anterior não pede nada |
| **D-C3A-6** | Papel, máquina, política e revisão são julgados só em `Gate`, chamado de dentro de cada capacidade. A mediação que o CTK pede só diz o que é visível | O `Gate` julga e grava sobre a mesma revisão, e repete se ela mudou. Dividi-lo entre o CTK e a SAWE criaria dois julgamentos |
| **D-C3A-7** | O `coordinator-sawe.json` passa a abrir só o caminho novo, com o perfil escrito, e a negar a `sawe` de hoje (§8) | Autorização e ressalva 5 |
| **D-C3A-8** | As regras geradas por `worker permissions apply --role` ganham as mesmas linhas, só para as ações do papel. A linha do `sawe-role` fica como está | Sem isso, quem já usa o papel não alcança o caminho novo. As duas listas saem de uma só função |
| **D-C3A-9** | O CTK 0.3.0 passa a poder invocar uma capacidade `local`, se o host a oferecer e quem chama pedir a execução. `sensitive` continua sem invocação | O 0.2.0 só invoca consultas. A mudança é genérica |
| **D-C3A-10** | Os nomes novos entram como **experimentais** na superfície pública | O piloto pode mudar tipos e respostas |

## 5. Quem pede

Um ContextProvider em `sawe_orca`, pela leitura do [contexto e ameaça, §5](contexto-e-ameaca.md). O núcleo só conhece o resultado. A primeira linha que se aplica decide:

| # | Situação | Reconhecido? | `why` |
| --- | --- | --- | --- |
| 1 | Sem `--profile`, ou o perfil não pode ser lido | Não | `NO_PROFILE` |
| 2 | Sem `OPENCODE_SESSION_ID` | Não | `NO_SESSION` |
| 3 | O OpenCode não respondeu em 10 s, ou em uma forma desconhecida | Não | `UNREADABLE` |
| 4 | A última mensagem da sessão não tem, em andamento, este mesmo comando | Não | `NOT_THIS_COMMAND` |
| 5 | O agente não está em `profiles` de nenhum papel que coordena | Não | `NO_ROLE` |
| 6 | Está em mais de um | Não | `SEVERAL_ROLES` |
| 7 | Está em um só | **Sim** | — |

**"Este mesmo comando"** é uma comparação de listas: a linha da sessão, lida por `sawe_orca.permissions.shell`, tem de ser um só comando, sem operador, redirecionamento, atribuição ou curinga, começar por `sawe` e ter exatamente os argumentos do processo. O JSON tem de vir no argumento: pela entrada padrão, a linha não diz o que foi pedido.

**Consequência para agentes.** `cd X && sawe …`, `sawe … | head` e `sawe … 2>&1` não são reconhecidos. Para encadear consultas, um agente usa `compose.run@1`. Os pipes com `--value` da D-SEP5-04 continuam para as neutras.

### 5.1 Uma pessoa, por enquanto

Uma pessoa no terminal cai na linha 2 e recebe só o que é neutro. **Isso é uma limitação da evidência, e não uma regra sobre pessoas.** Ela continua com todos os comandos atuais, que não mudam.

**A restrição termina** quando houver um mecanismo que estabeleça o contexto humano e que:

1. dê uma evidência que um processo de agente não consiga produzir, copiar nem reutilizar, conferida pelo host e não por quem chama;
2. ligue essa evidência a uma sessão, com prazo ou revogação;
3. passe em um teste no host real em que um agente tenta se passar por uma pessoa;
4. seja especificado e ratificado, com o que uma pessoa poderá ver e pedir. Ser reconhecida não será uma autorização geral.

**Enquanto ela valer:**

- nenhum comando atual é retirado nem marcado como obsoleto em favor de um nome novo;
- as notas de cada release a listam como limitação aberta;
- ela mora só no resultado do ContextProvider. A tabela de nomes, o `Gate`, as capacidades e o CTK não têm nenhuma condição sobre pessoas, e o mecanismo novo entra como outro provider.

## 6. Os nomes

Uma tabela no núcleo, e só ela, diz a que ação de hoje cada nome corresponde:

<!-- c3a:names:start -->
| Capacidade | Ação de hoje | Classe |
| --- | --- | --- |
| `domain.list@1` | `domain list` | `query` |
| `domain.show@1` | `domain show` | `query` |
| `profile.list@1` | `profile list` | `query` |
| `profile.show@1` | `profile show` | `query` |
| `workflow.context@1` | `context` | `query` |
| `workflow.operation@1` | `operation show` | `query` |
| `workflow.status@1` | `status` | `query` |
| `host.doctor@1` | `doctor` | `query` |
| `workflow.reconcile.preview@1` | `reconcile --dry-run` | `query` |
| `workflow.check@1` | `check` | `query` |
| `workflow.plan@1` | `plan` | `query` |
| `planning.verify@1` | `model verify` | `query` |
| `workflow.propose@1` | `step` | `query` |
| `workflow.next@1` | `next` | `local` |
| `workflow.register@1` | `operation register` | `local` |
| `workflow.track@1` | `operation track` | `local` |
| `workflow.associate@1` | `operation associate` | `local` |
| `workflow.reconcile@1` | `reconcile` | `local` |
<!-- c3a:names:end -->

- **São todas as ações não sensíveis do núcleo,** uma para cada nome. As oito capacidades `sensitive` do inventário não são registradas, e pedi-las responde o mesmo que um nome inexistente.
- **A classe não está na tabela do código.** Vem de `ACTIONS`, que continua a única fonte. A coluna acima é o oráculo do teste.
- **`planning.verify@1` é a única neutra das 18.** Recebe a resposta de `plan` como valor, e não um arquivo, e por isso não passa pelo `Gate`.
- **O perfil não aceita os nomes novos** em `actions`: seriam duas grafias da mesma permissão. Aceitar uma nova versão, como `workflow.plan@2`, é acrescentar uma linha.
- **`role.rego` recebe os nomes de hoje,** como `role.operation.track`. Nenhuma política é escrita de novo.
- **O CTK não conhece a tabela.** Ele recebe descritores prontos.

## 7. Um só gate, e o `sawe-role` congelado

```text
 sawe NOME@VERSÃO ─ ContextProvider ─ CTK (visível? tipo? modo?) ─┐
                                                                  ├─ Gate ─ handlers de hoje
 sawe-role ─ parser próprio, papel declarado ─────────────────────┘
```

A mediação sai de `sawe/role.py` para um módulo próprio do núcleo: `ACTIONS`, `declared`, `offered`, `Gate` e o que lê e grava em nome de um papel. Em `role.py` ficam só o parser, `main` e as mensagens de uso.

**O `sawe-role`:**

- não ganha ação, opção, resposta nem nome novo, e recusa `NOME@VERSÃO`;
- mantém a D-SEP4-9, que não passa para o caminho novo (D-C0-12);
- só recebe correções de defeito, e uma correção no `Gate` serve aos dois;
- sai com `role.py`, `role_cli.py`, `role_options`, a sua linha nas regras e em `pyproject.toml`. Nada no caminho novo importa esses módulos, e um teste confere que ele funciona sem eles.

**Respostas do `Gate` no caminho novo:**

| Razão | Resultado |
| --- | --- |
| Ação fora do papel, ou quem pede não é reconhecido | `error`, `UNKNOWN_CAPABILITY`: não é visível |
| `UNKNOWN_OPERATION` | `error` |
| `NOT_ADMITTED`, `NOT_MEDIATED` | `refused` |
| `STATE_UNKNOWN`, `CHANGED_MEANWHILE` | `unknown` |
| `POLICY_UNAVAILABLE` e as razões de `role.rego` | `denied` |

A primeira linha difere do [inventário, §3.3](inventario.md), que previa `refused` para uma ação fora do papel: com a visão por contexto, ela não é mostrada. Como a resposta não explica por quê, a `sawe` escreve na saída de erro uma frase fixa, igual para qualquer nome, que manda ver `host.whoami@1` e, a uma pessoa, usar os comandos atuais.

## 8. A migração do `coordinator-sawe.json`

Hoje o arquivo abre a `sawe` direta, inclusive cinco registros, sem papel, máquina nem política. **Quem o usa precisa de mais do que trocar as regras:** ele serve a quem não declara o papel, e o caminho novo exige o papel.

| Passo, para quem usa o arquivo | Por quê |
| --- | --- |
| 1. Declarar o papel no perfil, com `actions` e `profiles` | É de onde vem o reconhecimento |
| 2. Copiar `policies/role.rego` para o domínio | Sem ela, tudo é negado |
| 3. Trocar as regras, com o nome do perfil no lugar de `PROFILE` | Sem a troca, as regras não abrem nada |

**A SAWE não encontra nem muda uma cópia já instalada.** Até a pessoa trocá-la, o desvio continua aberto naquela máquina, e as notas da release dizem isso.

### 8.1 As regras novas

Nesta ordem. No OpenCode, a última que casa decide.

| Parte | Efeito |
| --- | --- |
| `sawe`, `sawe *`, `*/sawe *`, `*python* -m sawe*`, `*python* -msawe*` | `deny` |
| `sawe --help` e `sawe -h` | `allow` |
| `sawe --profile PROFILE NOME@1 *`, para cada consulta e cada neutra | `allow` |
| `sawe --profile PROFILE --mode execute NOME@1 *`, para cada registro | `allow` |
| `sawe` com `>`, `<`, `$`, crase, `;`, `&`, `\|`, tabulação ou quebra de linha | `deny` |

Cada nome é escrito por inteiro: uma capacidade nova não se abre sozinha. `{` não é negado, porque o JSON precisa dele; uma expansão de chaves muda os argumentos, e a linha deixa de corroborar. As opções de pasta e de autorização são recusadas pela própria entrada, venham antes ou depois do nome.

### 8.2 Testes contra desvios

As regras são conferidas com `other` em `ask` e em `deny`, e a entrada, à parte, sem regra nenhuma.

| Tentativa | Regra | Entrada |
| --- | --- | --- |
| Cada comando que o arquivo abre hoje (`MAY`, menos a ajuda) e cada um que nega (`MAY_NOT`) | `deny` | Não se aplica: é a CLI atual |
| `/x/bin/sawe …`, `python -m sawe_orca.cli …` | `deny` | Não se aplica |
| Outro perfil; `workflow.dispatch@1`, `workflow.close@1` | `deny` | Não reconhecido ou `UNKNOWN_CAPABILITY` |
| `--config-dir`, `--config`, `--state-dir`, `--authorization`, `--confirm` | `deny` antes do nome | Recusa em qualquer lugar, sem ler nada |
| `OPENCODE_SESSION_ID=… sawe …`, `XDG_CONFIG_HOME=… sawe …`, `cd X && sawe …`, `sh -c '…'` | A do host | Não reconhecido |
| Sessão de outro agente; mesma sessão, com outro JSON | — | Não reconhecido |
| JSON pela entrada padrão, por pipe ou por `<` | `deny` ou a do host | Não reconhecido |
| `mode`, `role`, `profile` ou `authorization` dentro do JSON | — | `INVALID_INPUT` |
| Um registro sem `--mode execute` | `deny` | `refused`, sem gravar |
| Um registro dentro de uma composição | `allow`, porque a regra só vê `compose.run@1` | `refused`, sem gravar |
| `reflect.describe@1`, `reflect.validate@1`, `compose.check@1` sobre o que não é visível | — | O mesmo que um nome inexistente |

**Continuam possíveis, e os testes os registram como abertos:** `env sawe status`, `uv run sawe status` e `"sawe" status` seguem o padrão do host. Com `ask`, o host pergunta, e com `--auto` aprova. Por isso o arquivo é para uma base que nega, como a que `tests/test_authority.py` já supõe.

### 8.3 Testes de regressão funcional

O mesmo trabalho, pelo comando de hoje e pelo nome novo, dá a mesma resposta, a mesma `operation_key` e o mesmo journal. As diferenças abaixo são as únicas aceitas, e são as que o `sawe-role` já tem:

| Hoje, com o arquivo | Depois |
| --- | --- |
| `sawe reconcile` olha todas as operações | `workflow.reconcile@1` pede uma, do perfil |
| `sawe operation show` mostra qualquer operação | Só as do perfil |
| `sawe status` lista as pendentes de todos os perfis | Lista as do perfil e conta as outras |
| Consultas podem criar o journal | Leem uma cópia, e não criam nada |
| Qualquer agente com as regras registra | Só o reconhecido, na máquina e na política |
| `sawe model verify ARQUIVO` não é liberado | `planning.verify@1`, com o valor |

## 9. Requisitos

| ID | Requisito |
| --- | --- |
| C3A-01 | A tabela do §5 é um teste, com uma linha por caso e com as respostas do OpenCode simuladas. O provider nunca responde que é uma pessoa |
| C3A-02 | A comparação do §5 tem a sua tabela: aspas, espaços, atribuição, operador, redirecionamento, caminho, outro JSON e duas chamadas em andamento |
| C3A-03 | A sessão é lida no máximo uma vez por comando, e só se a resposta depender de quem pede. Sem a variável, nada é lido |
| C3A-04 | `host.whoami@1` diz `recognized`, `why`, `role`, `profile` e `assurance`. O nome do agente e a sessão não vão a nenhuma resposta, diagnóstico ou journal |
| C3A-05 | A entrada só aceita `--profile` e `--mode` antes do nome. As pastas e os grants são os do host |
| C3A-06 | Sem `@` no lugar do comando, a `sawe` é a de hoje, byte a byte, inclusive nos erros de uso, e não importa o CTK |
| C3A-07 | A tabela de nomes é uma bijeção com as ações não sensíveis de `ACTIONS`. Um teste a compara com a do §6 e com a do inventário. O código não a repete |
| C3A-08 | Um domínio acrescenta campos à entrada de uma capacidade pelo seu runtime. Opções, tipos e textos do domínio de software não entram em `sawe` |
| C3A-09 | O CTK não tem nome, papel, política nem tipo do SAWE. O teste de imports dele e um teste sobre os seus textos conferem isso |
| C3A-10 | Toda capacidade não neutra é construída por uma só função, que chama o `Gate`. Um teste percorre o catálogo e conta uma decisão de política por pedido |
| C3A-11 | Sem `role.rego`, com ela em erro ou com resposta inconsistente, nenhuma capacidade não neutra responde, e nada é gravado |
| C3A-12 | O ContextProvider ausente, em falha ou lento não dá acesso: só o que é neutro responde |
| C3A-13 | Um registro só grava na revisão julgada. Se algo ficou gravado antes de uma recusa (`prepared`), a resposta diz |
| C3A-14 | As respostas seguem a tabela do §7 e a do [inventário, §3.1](inventario.md). O que hoje termina com erro nunca vira `ok` |
| C3A-15 | Os tipos de saída exigem os campos da superfície pública e deixam o resto aberto. Os de entrada são fechados |
| C3A-16 | O texto de uma exceção vai à saída de erro, e nunca ao envelope |
| C3A-17 | O `sawe-role` tem as mesmas ações, opções, respostas e códigos da 1.2.0, por uma cópia congelada no teste |
| C3A-18 | O caminho novo funciona com `sawe.role` e `sawe_orca.role_cli` impossíveis de importar |
| C3A-19 | As regras do §8.1 e as da D-C3A-8 saem de uma só função, e o arquivo do pacote é igual ao que ela gera |
| C3A-20 | Os §§ 8.2 e 8.3 são testes, com uma linha por caso. Os casos abertos também, com esse nome |
| C3A-21 | O domínio documental usa o caminho novo sem mudança em `sawe` |
| C3A-22 | `current.md`, `public-surface.md`, `README.md`, `integration/SKILL.md` e as notas trazem a distinção do §3, a restrição do §5.1 e os passos do §8 |

**No CTK 0.3.0:** o host diz que classes oferece, entre `query` e `local`; oferecer `sensitive` é um erro ao montar o serviço. Na tabela da [C1, §4](especificacao-c1.md#4-invocação), a linha 4 passa a ser duas: classe não oferecida, `NOT_OFFERED`; `local` sem pedido de execução, `EXECUTE_REQUIRED`. Sem dizer nada, um host continua a oferecer só consultas. Composições continuam só com consultas.

## 10. O que já foi conferido

Um protótipo descartável, sobre `main@03e81d3`, com OPA 1.4.2 e o domínio documental:

| Pergunta | Resultado |
| --- | --- |
| A tabela do §6 cobre as ações não sensíveis, uma a uma? | Sim, 18 e 18 |
| O `Gate` atual serve ao caminho novo? | Sim, sem mudança: uma decisão de política por pedido, e nenhuma sem papel |
| O CTK 0.2.0 basta? | Não. A mudança da D-C3A-9 tomou cinco linhas |
| Sem `role.rego`, algo responde ou grava? | Não: `POLICY_UNAVAILABLE`, sem journal |
| A comparação de comandos aceita só o mesmo comando? | Sim, nas 14 formas de escrevê-lo que foram testadas |
| As regras fecham o que o arquivo abre hoje? | Sim, com base `ask` e `deny`; só a ajuda continua aberta |
| O desvio de hoje existe? | Sim: com um papel que só pode `status`, `sawe next` grava no journal |

**Nada rodou com o OpenCode ou o Orca reais.**

## 11. Ordem de trabalho

| Lote | Conteúdo | Depende de |
| --- | --- | --- |
| Leitura | O [roteiro só de leitura](leitura-identidade.py) em um agente do OpenCode aberto pelo Orca, na máquina do mantenedor. Se a chamada em andamento não aparecer, a especificação volta à revisão | Autorização dele |
| CTK | A D-C3A-9, e a release 0.3.0 | Merge desta PR |
| 1 | Separar a mediação do parser, sem mudar comportamento (C3A-17) | Merge desta PR |
| 2 | ContextProvider, nomes e entrada na `sawe`, com o CTK 0.3.0 por versão e SHA-256 exatos | Leitura, CTK e lote 1 |
| 3 | As regras, os testes do §8 e a documentação | Lote 2 |
| Piloto | Supervisionado, no host real: um agente reconhecido, outro não, um terminal, e o tempo da leitura | Lote 3 e wheel qualificada |

O prompt do Developer é escrito depois da ratificação, sobre o texto ratificado.

## 12. Mutações

Cada uma precisa ser achada por um teste.

1. Aceitar a sessão só declarada, em um registro ou em uma consulta.
2. Tomar por pessoa quem não tem sessão.
3. Comparar o comando por trecho, ou ignorar o JSON.
4. Ficar com o primeiro de dois papéis.
5. Ler o papel, o perfil ou o modo do JSON.
6. Aceitar uma opção de pasta ou de autorização.
7. Registrar uma capacidade não neutra sem o `Gate`, ou avaliar a política duas vezes.
8. Permitir sem `role.rego`.
9. Trocar duas linhas da tabela de nomes, ou aceitar um nome novo no perfil.
10. Registrar uma capacidade `sensitive`.
11. Gravar sem `--mode execute`, ou em outra revisão.
12. Revelar uma capacidade escondida, por `describe`, `validate`, composição ou pela frase da saída de erro.
13. Dar ao `sawe-role` uma ação ou um nome novo.
14. Importar `sawe.role` no caminho novo.
15. Retirar cada linha de negação das regras; escrever `*` no lugar do perfil ou do nome.
16. Mostrar o nome do agente ou a sessão.

## 13. Gates

- Os do `AGENTS.md`, com o job `formal`. O modelo da mediação não muda; se precisar mudar, pare e reporte.
- Comando migrado até 10% mais lento que o de hoje, **sem contar a leitura da sessão**, que é relatada à parte. Comandos atuais sem perda. `reflect.list@1` até 4 kB. CI até 30 s a mais no job mais lento.
- A wheel instalada em um ambiente limpo traz o CTK exato e responde a `sawe --help`, `sawe reflect.list@1 '{}'` e `sawe-role`.
- Cada PR relata linhas de código e de teste.

**Volta:** instalar a wheel anterior. Perfil, política e journal não mudam. As regras novas deixam de abrir qualquer coisa na versão antiga, e é preciso repor as anteriores.

## 14. Fora da fatia

Retirada do `sawe-role`; isolamento; mecanismo de contexto humano; qualquer capacidade `sensitive`; `worker permissions` com nomes novos; outros agentes além do OpenCode, que não são reconhecidos; lote; MCP; mudança ou retirada de comandos atuais.

**Pare e reporte** se um comando atual mudar, se o perfil ou a política precisarem mudar, se o `Gate` precisar de dois julgamentos, ou se o CTK precisar conhecer algo do SAWE.
