# SEP-0005, fatia C3a, primeira parte — O gate comum da `sawe`

**Data:** 30/12/2026. **Destinatários:** mantenedor (revisão e ratificação) e, depois dela, o agente Developer.
**Estado:** ratificada pelo mantenedor em 30/12/2026, no merge da [#178](https://github.com/A11yDevs/sawe/pull/178), com as D-C3A-1 a 15. O texto dos §§ 1 a 15 é o que foi ratificado, e ainda fala da proposta; o que foi feito e lido depois está no §16. Foi revisada no mesmo dia com as recomendações R178-01 a 09 do mantenedor e, depois, com as precisões R178-F01 a F03 (§15). Ele autorizou a primeira parte da C3a em 30/12/2026, com cinco ressalvas (§2), e pediu só a especificação. **Nada é implementado antes do merge que a ratifica.**
**Base:** `main@03e81d3`, com o CTK 0.2.0 só nos testes. **Relação:** [SEP-0005](../../architecture/sep/sep-0005-reflective-composable-capabilities.pt-br.md), §4.1, §6.1 e §13.3; [inventário](inventario.md); [contexto e ameaça](contexto-e-ameaca.md); D-C0-6, 11 e 12. **Anexo:** as [fichas das 18 capacidades](contratos-c3a-1.md).

## 1. O que a fatia entrega

As consultas e os registros locais ganham nomes com versão na `sawe`, como `workflow.plan@1`, para um agente reconhecido. Eles passam pela mesma conferência de papel, estado e política que o `sawe-role` já usa.

```bash
sawe --profile demo workflow.plan@1 '{"target":"EXAMPLE/REPO#1"}'
sawe --profile demo --mode execute workflow.track@1 '{"operation":"op_1"}'
```

| Muda | Não muda |
| --- | --- |
| A `sawe` aceita `NOME@VERSÃO` | Os comandos atuais: opções, respostas e códigos |
| O CTK passa a ser dependência de execução | O formato do perfil, o contrato da política `role.rego`, a máquina, o journal e os grants |
| As regras do `coordinator-sawe.json` | O que o `sawe-role` faz e responde |

**O formato não muda, mas o conteúdo de alguns arquivos sim.** Quem já declara o papel e tem a política não toca neles. Quem usa o `coordinator-sawe.json` sem papel precisa acrescentar os dois e trocar as regras (§8).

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

Três situações, que não se confundem:

- **Já ratificado:** a autorização de 30/12/2026, com as ressalvas do §2, e as D-C0-6, 11, 12 e 13.
- **Proposto nesta PR:** as D-C3A-1 a 15. O merge as ratifica, salvo as que o mantenedor separar. As D-C3A-1, 3, 4, 5 e 7 detalham o que ele autorizou; as outras são novas. A revisão mudou as D-C3A-6, 9 e 10 e acrescentou as D-C3A-11 a 15.
- **Trabalho posterior,** com autorização própria: o que está no §14.

| ID | Decisão | Origem e porquê |
| --- | --- | --- |
| **D-C3A-1** | Quem não é reconhecido só tem ajuda, descoberta e consultas neutras: `reflect.*`, `compose.*`, `host.whoami@1` e `planning.verify@1` | Autorização. As neutras nada dizem do estado gerenciado |
| **D-C3A-2** | **Reconhecido** é o agente cuja chamada em andamento é este mesmo comando (`corroborated`) e que o perfil põe em um só papel que coordena. Vale também para as consultas. O papel não é pedido: vem do perfil | A sessão só declarada é escolhida por quem chama, e aceitá-la seria aceitar um papel declarado |
| **D-C3A-3** | A restrição a uma pessoa é transitória, com as condições de saída do §5 | Ressalva 1 |
| **D-C3A-4** | O `sawe-role` fica congelado e isolado para ser removido (§7) | Ressalva 2 |
| **D-C3A-5** | Uma só tabela, no SAWE, liga cada nome novo à ação de hoje. O perfil e a política continuam a usar só os nomes de hoje | Ressalva 3. O formato do perfil não muda, e voltar à versão anterior não pede nada |
| **D-C3A-6** | Papel, máquina, política e revisão têm uma só autoridade, o `Gate`, chamado de dentro de cada capacidade. Na mediação do CTK, `visible` projeta a visão e `decide` confere só se a chamada é admissível (§7.1). Um sim dos dois não autoriza nada | O `Gate` julga e grava sobre a mesma revisão, e julga de novo se ela mudou. Dividi-lo entre o CTK e a SAWE criaria duas autoridades |
| **D-C3A-7** | O `coordinator-sawe.json` passa a abrir só o caminho novo, com o perfil escrito, e a negar a `sawe` de hoje (§8) | Autorização e ressalva 5 |
| **D-C3A-8** | As regras geradas por `worker permissions apply --role` ganham as mesmas linhas, só para as ações do papel. A linha do `sawe-role` fica como está | Sem isso, quem já usa o papel não alcança o caminho novo. As duas listas saem de uma só função |
| **D-C3A-9** | O CTK 0.3.0 passa a poder invocar uma capacidade `local`, se o host a oferecer e quem chama pedir a execução (§7.3). `sensitive` continua sem invocação | O 0.2.0 só invoca consultas. A mudança é genérica |
| **D-C3A-10** | Os nomes novos entram como **experimentais** na superfície pública. Uma mudança incompatível pede um `@N` novo, ou uma ruptura escrita nas notas da release com a decisão do mantenedor | O piloto pode mudar tipos e respostas, mas não em silêncio |
| **D-C3A-11** | O caminho novo só fala do perfil reconhecido e do domínio dele (§5.3), mesmo onde o `sawe-role` e a `sawe` de hoje mostram mais | Escolher um perfil não é provar um vínculo com os outros |
| **D-C3A-12** | Uma falha inesperada de um registro local só é `error` se uma leitura mostrar que nada mudou, nem por um registro prévio. Em qualquer outro caso é `uncertain`. Uma recusa do `Gate` mantém o seu resultado, com `prepared` se for o caso (§7.4) | Hoje o CTK responderia `error`, e quem lê isso repete |
| **D-C3A-13** | A base suportada das regras do host é a que **nega** o que não está escrito (§8.1). Com qualquer outra, a instalação é tratada como não protegida | Uma regra só vê o texto do comando |
| **D-C3A-14** | A saída pública de erro traz um código e uma frase fixa, e nunca o texto de uma exceção (§7.5) | Esse texto pode ter caminho, sessão ou credencial |
| **D-C3A-15** | A entrada tem uma só gramática (§6.1). `--mode execute` é intenção, e não autorização; `--value` não vale com ela | Um registro não deve alimentar um pipe |

## 5. Quem pede

Um ContextProvider em `sawe_orca`, pela leitura do [contexto e ameaça, §5](contexto-e-ameaca.md). O núcleo só conhece o resultado. A primeira linha que se aplica decide:

| # | Situação | Reconhecido? | `why` |
| --- | --- | --- | --- |
| 1 | Sem `--profile` | Não | `NO_PROFILE` |
| 2 | Sem `OPENCODE_SESSION_ID` | Não | `NO_SESSION` |
| 3 | O JSON não veio no argumento | Não | `NOT_THIS_COMMAND` |
| 4 | O OpenCode não respondeu em 10 s, ou em uma forma desconhecida | Não | `UNREADABLE` |
| 5 | A última mensagem da sessão não tem, em andamento, este mesmo comando | Não | `NOT_THIS_COMMAND` |
| 6 | O perfil não existe, não pode ser lido, ou não põe este agente em um papel que coordena | Não | `NO_ROLE` |
| 7 | Põe em mais de um | Não | `SEVERAL_ROLES` |
| 8 | Põe em um só | **Sim** | — |

As três causas da linha 6 têm o mesmo código de propósito: separá-las diria a um agente quais perfis existem. Quem opera a máquina as distingue com `sawe doctor` e `sawe profile show`, que não mudam. As linhas 1 a 3 não leem sessão nenhuma.

**"Este mesmo comando"** é uma comparação de listas: a linha da sessão, lida por `sawe_orca.permissions.shell`, tem de ser um só comando, sem operador, redirecionamento, atribuição ou curinga, começar por `sawe` e ter exatamente os argumentos do processo. O JSON tem de vir no argumento: pela entrada padrão, a linha não diz o que foi pedido. `--help` depois do nome dispensa o JSON.

**Consequência para agentes.** `cd X && sawe …`, `sawe … | head` e `sawe … 2>&1` não são reconhecidos. Para encadear consultas, um agente usa `compose.run@1`. Os pipes com `--value` da D-SEP5-04 continuam para as neutras.

### 5.1 Uma pessoa, por enquanto

Uma pessoa no terminal cai na linha 1 ou na 2 e recebe só o que é neutro. **Isso é uma limitação da evidência, e não uma regra sobre pessoas.** Ela continua com todos os comandos atuais, que não mudam.

**A restrição termina** quando houver um mecanismo que estabeleça o contexto humano e que:

1. dê uma evidência que um processo de agente não consiga produzir, copiar nem reutilizar, conferida pelo host e não por quem chama;
2. ligue essa evidência a uma sessão, com prazo ou revogação;
3. passe em um teste no host real em que um agente tenta se passar por uma pessoa;
4. seja especificado e ratificado, com o que uma pessoa poderá ver e pedir. Ser reconhecida não será uma autorização geral.

**Enquanto ela valer:**

- nenhum comando atual é retirado nem marcado como obsoleto em favor de um nome novo;
- as notas de cada release a listam como limitação aberta;
- ela mora só no resultado do ContextProvider. A tabela de nomes, o `Gate`, as capacidades e o CTK não têm nenhuma condição sobre pessoas, e o mecanismo novo entra como outro provider.

### 5.2 O contexto de uma chamada

O adaptador do SAWE monta um valor imutável, uma vez por processo, e o CTK só o transporta. São cinco coisas diferentes, e nenhuma vale pela outra:

| Parte | De onde vem | O que não prova |
| --- | --- | --- |
| Garantia | `corroborated` ou `unknown`, pela tabela do §5 | Não é `host_bound`: o host não dá prova própria |
| Identidade | O nome do agente, na sessão. Não sai do adaptador | Dois projetos podem ter agentes de mesmo nome |
| Perfil | `--profile`: **uma escolha de quem chama, e não uma credencial** | Escolher não dá acesso: a linha 6 decide |
| Papel | O perfil, pelo nome do agente. Nunca é pedido | |
| Escopo | O perfil, o seu domínio e os alvos que ele aceita (§5.3) | |

- **Uma só resolução.** O perfil, o domínio, a política, a pasta de configuração e a de estado são resolvidos juntos, uma vez, e valem para a chamada inteira. Nenhum deles vem do JSON nem de uma opção além de `--profile`.
- **O nome do perfil** segue a regra que as regras do host já exigem, `[A-Za-z0-9_][A-Za-z0-9_.-]*`. Outro nome é erro de uso, antes de qualquer leitura. Sem isso, `../x` nomearia um arquivo fora da pasta dos perfis.
- **As pastas herdadas do ambiente** (`HOME`, `XDG_CONFIG_HOME`, `XDG_STATE_HOME`) são as que o host deu ao processo. Mudá-las na própria linha desfaz a corroboração. Mudá-las antes, em outro processo do mesmo usuário ou no arquivo de início do shell, **não é detectado**, e fica como risco aberto.
- **Em uma composição,** a identidade é lida uma vez. Cada passo confere a sua visibilidade, a sua mediação e o `Gate`, com o mesmo contexto. Se o papel ou a política mudarem no meio, o passo seguinte pode ser recusado. Nada amplia o que o contexto deu no início.
- **Validade:** a da chamada. O contexto não é guardado, não é passado a outro processo e não se renova. Evidência que se contradiz, como duas chamadas iguais em andamento, é `unknown`.

### 5.3 O que cada capacidade pode alcançar e mostrar

Os comandos de hoje mostram a instalação inteira, e o `sawe-role` mostra parte dela. **No caminho novo, o que é de outro perfil é igual ao que não existe.** Isso pede duas verificações, na ligação comum de cada capacidade (§7.1), e uma não substitui a outra:

1. **Antes do handler, o escopo.** O nome, a operação ou o alvo pedido tem de ser do contexto da chamada. Se não for, a resposta é a recusa da tabela, com **zero chamadas ao handler, zero avaliações da política e zero escritas no journal**. Um agente reconhecido, uma ação visível ou um sim de `decide` não tornam admissível o que está fora.
2. **Depois de uma consulta autorizada, a projeção.** A resposta é reduzida ao que a tabela permite. Só uma consulta sem efeitos pode ler a instalação inteira e ser reduzida depois: `status`, `doctor` e as duas listas. Um registro nunca depende da projeção para ficar no seu escopo.

| O que o pedido nomeia | Como o escopo é conferido, antes do handler |
| --- | --- |
| Perfil ou domínio | Comparado com o do contexto, sem abrir o arquivo do outro |
| Operação | Como `_answer` já faz hoje: lida em uma cópia do journal e comparada com o perfil e o domínio |
| Alvo, e um recurso em um campo do domínio | Pela guarda que o runtime já tem. Hoje ela está **dentro** dos handlers, como a do repositório em `register` e `next`. O lote 2 a separa em uma função do runtime, que só vê o perfil e o texto do pedido, e o handler e a ligação usam a mesma |
| Despacho, em `workflow.register@1` | Se o journal já o tem em outro perfil, é recusado com `REQUEST_FAILED`, o mesmo de um despacho que não existe |

Um runtime que não oferece a função do alvo não registra as capacidades que recebem um: a falta fecha, e não abre. Não é uma segunda autoridade: quem decide papel, estado e política continua a ser o `Gate`. Os comandos atuais não mudam.

| Capacidade | Alcance | Fica fora |
| --- | --- | --- |
| `profile.list@1`, `domain.list@1` | O perfil da chamada; o domínio dele | Os outros nomes, e quantos são |
| `profile.show@1`, `domain.show@1` | Só esse nome. Outro, existente ou não: `error`, `NOT_FOUND`, sem o nome na mensagem | Caminhos de pastas, do perfil e da política |
| `workflow.status@1` | As pendentes e as contagens do perfil, e **um número** com as pendentes dos outros | Contagens globais e a lista de workers do Orca, que são da máquina toda |
| `host.doctor@1` | O nome e o resultado de cada conferência: a do perfil, a do domínio e as da máquina | Outros perfis e domínios, caminhos, textos de erro e contagens |
| `workflow.operation@1`, `track`, `associate`, `reconcile`, `reconcile.preview` | Uma operação do perfil e do domínio. Outra, existente ou não: `error`, `UNKNOWN_OPERATION` | — |
| `workflow.next@1`, `context`, `plan`, `propose`, `check`, `register` | Um alvo que o domínio aceita para o perfil; em software, do seu repositório. Outro: `error`, `REQUEST_FAILED` | — |
| `planning.verify@1` | O valor recebido | Tudo |
| `host.whoami@1` | O que é de quem chama: `recognized`, `why`, `role`, `profile`, `assurance`. Sem reconhecimento, `role` e `profile` são nulos | Outras sessões e perfis, caminhos |

**Duas coisas de outro perfil continuam a aparecer, de propósito:**

- **O número em `workflow.status@1`.** Sem ele, um journal ocupado pareceria vazio.
- **As operações sobre o mesmo alvo,** com ID, estado e capacidade, em `next`, `context` e `plan`. Dois perfis podem trabalhar no mesmo repositório, e esconder a operação do outro faria propor um trabalho que já está em curso. O journal julga assim hoje. O ID que aparece não dá acesso: `workflow.operation@1` sobre ele responde `UNKNOWN_OPERATION`.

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
| `workflow.plan@1` | `plan` | `query` |
| `planning.verify@1` | `model verify` | `query` |
| `workflow.next@1` | `next` | `local` |
| `workflow.register@1` | `operation register` | `local` |
| `workflow.track@1` | `operation track` | `local` |
| `workflow.associate@1` | `operation associate` | `local` |
| `workflow.reconcile@1` | `reconcile` | `local` |
<!-- c3a:names:end -->

> **Desde a 1.4.0** ([E1-c](../1.4.0/especificacao-corte.md), D-CE-6), a tabela tem 16 nomes. Saíram `workflow.check@1` (`check`) e `workflow.propose@1` (`step`), com os comandos e as ações `dispatch`, `operation close` e `operation recover`. O texto a seguir é o que foi ratificado, com 18.

- **São todas as ações não sensíveis do núcleo,** uma para cada nome. As oito capacidades `sensitive` do inventário não são registradas, e pedi-las responde o mesmo que um nome inexistente.
- **A classe não está na tabela do código.** Vem de `ACTIONS`, que continua a única fonte. A coluna acima é o oráculo do teste.
- **`planning.verify@1` é a única neutra das 18.** Recebe a resposta de `plan` como valor, só refaz contas sobre ela, e não abre arquivo, rede, perfil nem journal. Uma referência dentro do valor é texto, e não é seguida. As outras neutras são as do CTK, que só mostram o que é visível, e `host.whoami@1`, que só fala de quem chama.
- **Um runtime que não tem o que uma capacidade pede não a registra.** Na `sawe` instalada, `workflow.propose@1` não existe, porque o domínio de software não oferece `step`.
- **O perfil não aceita os nomes novos** em `actions`: seriam duas grafias da mesma permissão. Uma nova versão, como `workflow.plan@2`, é uma linha a mais, com a mesma ação de hoje, e o perfil e a política não mudam por ela.
- **`role.rego` recebe os nomes de hoje,** como `role.operation.track`. Nenhuma política é escrita de novo.
- **O CTK não conhece a tabela.** Ele recebe descritores prontos.

### 6.1 A gramática

```text
sawe [--profile NOME] [--mode observe|execute] ID [--value] [--format json|human] [JSON]
sawe [--profile NOME] ID --help
```

Antes do `ID` vai o contexto, que é da `sawe`. Depois dele, a apresentação e o valor, como a [C1](especificacao-c1.md#6-cli-e-sdk) já define. Dentro de cada lado, a ordem das opções é livre. `--mode` vale `observe` se não for dito. O que não está na gramática é erro de uso: nada na saída padrão, código 1, nada lido nem executado.

| Escrita | Resultado |
| --- | --- |
| `sawe reflect.list@1 '{}'` | Válida, sem perfil: só o que é neutro |
| `sawe --mode execute --profile demo workflow.track@1 '{"operation":"op_1"}'` | Válida |
| `sawe --profile demo workflow.plan@1 --format human '{"target":"EXAMPLE/REPO#1"}'` | Válida |
| `sawe --profile demo workflow.plan@1 --help` | Válida: a ajuda, se a capacidade for visível |
| `sawe --profile demo workflow.track@1 '{"operation":"op_1"}'` | Válida, e recusada: `EXECUTE_REQUIRED` |
| `sawe --profile a --profile b ID '{}'`; `--mode` ou `--value` repetidos | Erro de uso |
| `sawe ID --profile demo '{}'`; `sawe --profile=demo ID '{}'` | Erro de uso: uma opção tem um só lugar e uma só forma |
| `sawe --config-dir X ID '{}'`, e as outras opções de pasta ou de autorização | Erro de uso |
| JSON no argumento e na entrada padrão | Erro de uso, como na C1 |
| Sem JSON, em um terminal | Erro de uso. Sem terminal, o JSON é lido da entrada padrão |
| `--mode execute` com `--value`; `--value` com `--format human` | Erro de uso |

| Recurso | Sem reconhecimento | Agente reconhecido |
| --- | --- | --- |
| JSON no argumento | Só neutras | A única forma que corrobora |
| Entrada padrão e pipe | Só neutras, com o conteúdo tratado como dado | Deixa de ser reconhecido (§5, linha 3) e só tem as neutras |
| `--value` | O resultado, só se for `ok`. Um `observed` ou uma falha deixa a saída padrão vazia | O mesmo, em um comando sozinho. Um pipe desfaz a corroboração |
| `--format human` | O mesmo resultado, com o status e os códigos à vista | O mesmo. É a apresentação de uma resposta já dada: nada roda de novo |
| `reflect.list`, `describe`, `validate` e `help@1` | Só as neutras | A visão do papel, a mesma da invocação |
| `compose.check@1` e `compose.run@1` | Só com folhas neutras | Tudo é conferido antes do primeiro passo, e cada folha é mediada |
| `--mode execute` | Não muda nada: não há registro visível | Só um registro, chamado sozinho. Em uma consulta, não tem efeito |

- **Os nomes da reflexão são os do CTK,** estes e nenhum outro. `host.whoami@1` é do SAWE, e fica no lugar do `reflect.whoami@1` ilustrativo da SEP.
- **No SDK,** a intenção é um argumento da chamada, `invoke(nome, valor, execute=True)`, e o resto é igual: os mesmos tipos, códigos e envelopes. Não há outro SDK nesta fatia.

## 7. Um só gate, e o `sawe-role` congelado

```text
 sawe NOME@VERSÃO ─ ContextProvider ─ CTK (visível? tipo? intenção?) ─┐
                                                                      ├─ Gate ─ handlers de hoje
 sawe-role ─ parser próprio, papel declarado ─────────────────────────┘
```

A mediação sai de `sawe/role.py` para um módulo próprio do núcleo: `ACTIONS`, `declared`, `offered`, `Gate` e o que lê e grava em nome de um papel. Em `role.py` ficam só o parser, `main` e as mensagens de uso.

### 7.1 O que o CTK pergunta e o que o `Gate` decide

| Etapa, nesta ordem | De quem | Responde | Um sim significa |
| --- | --- | --- | --- |
| 1. ContextProvider | Host | Quem pede, e com que garantia | Nada, sozinho |
| 2. `visible(contexto, descritor)` | SAWE, chamado pelo CTK | A ação do nome está em `actions` do papel reconhecido? É uma projeção: não abre journal, não chama OPA, não executa | A capacidade existe para esta chamada |
| 3. Tipos, classe oferecida e intenção | CTK | A chamada está bem formada? | Pode perguntar à mediação |
| 4. `decide(contexto, descritor, valor)` | SAWE, chamado pelo CTK | O contexto é o desta chamada, com perfil, domínio e papel resolvidos? A classe do descritor é a de `ACTIONS`? | **Que o `Gate` pode ser consultado.** Não autoriza o handler |
| 5. Escopo | SAWE, dentro da ligação | O que o pedido nomeia é do contexto (§5.3)? | O `Gate` é consultado |
| 6. `Gate.ask` | SAWE, dentro da ligação | Papel, operação, máquina, política e revisão | O handler roda, sobre a revisão julgada |
| 7. Envelope | CTK | O resultado é do seu tipo? Antes, a ligação já reduziu a resposta de uma consulta (§5.3) | — |

- **`decide` não repete o `Gate`.** Não olha máquina, operação nem política. Um não dele é `denied`, com `CONTEXT_INSUFFICIENT`.
- **Sem contexto, sem mediação, com falha ou com resposta que não se entende, a recusa é a do CTK,** que não muda: a capacidade não é visível, ou `MEDIATION_UNAVAILABLE`. O CTK não fica mais permissivo para nenhum host.
- **Uma só função monta as ligações não neutras,** e só ela alcança os handlers. Ao montar o serviço, a `sawe` recusa o catálogo inteiro se uma não neutra não vier dessa função.
- **Uma autoridade não é uma avaliação.** O `Gate` pode perguntar à política mais de uma vez, quando a revisão mudou ou um registro prévio foi preciso, sempre sobre fatos novos. Os limites são os de hoje:

| O que acontece em um pedido | Avaliações da política |
| --- | --- |
| Não é visível, entrada errada, sem intenção, fora do escopo, operação desconhecida, a máquina não admite | 0 |
| O caso comum | 1 |
| A revisão mudou uma vez, ou foi preciso gravar algo antes (`Prepared`) | 2 |
| As duas coisas | 3, o máximo |

Nada fora do `Gate` avalia a política do papel, e ele não a avalia duas vezes sobre a mesma leitura. O `workflow.check@1` consulta também a política dos **efeitos**, que é outra e é o que ele responde.

### 7.2 O `sawe-role` congelado

Ele:

- não ganha ação, opção, resposta nem nome novo, e recusa `NOME@VERSÃO`;
- mantém a D-SEP4-9, que não passa para o caminho novo (D-C0-12);
- só recebe correções de defeito, e uma correção no `Gate` serve aos dois;
- sai com `role.py`, `role_cli.py`, `role_options`, a sua linha nas regras e em `pyproject.toml`. Nada no caminho novo importa esses módulos, e um teste confere que ele funciona sem eles.

**Respostas do `Gate` no caminho novo.** Com `prepared`, `state`, `unmet` ou `missing`, eles vão em `details`:

| Razão | Resultado |
| --- | --- |
| Ação fora do papel, ou quem pede não é reconhecido | `error`, `UNKNOWN_CAPABILITY`: não é visível |
| `UNKNOWN_OPERATION`, `NOT_FOUND`, `REQUEST_FAILED` | `error` |
| `NOT_ADMITTED`, `NOT_MEDIATED` | `refused` |
| `STATE_UNKNOWN`, `CHANGED_MEANWHILE` | `unknown` |
| `POLICY_UNAVAILABLE` e as razões de `role.rego` | `denied` |

A primeira linha difere do [inventário, §3.3](inventario.md), que previa `refused` para uma ação fora do papel: com a visão por contexto, ela não é mostrada. Como a resposta não explica por quê, a `sawe` escreve na saída de erro uma frase fixa, igual para qualquer nome, que manda ver `host.whoami@1` e, a uma pessoa, usar os comandos atuais.

### 7.3 A invocação no CTK 0.3.0

Uma evolução genérica, no repositório do CTK. **O host** diz as classes que oferece, `offers`, só `query` se nada disser. Oferecer `sensitive` é um erro ao montar o serviço. **Quem chama** diz a intenção em cada chamada, só observar se nada disser. As duas são necessárias, e nenhuma autoriza.

A tabela da [C1, §4](especificacao-c1.md#4-invocação), na versão da 0.3.0. As linhas em negrito são novas; as outras mantêm situação, código e ordem:

| # | Situação | `status` | Código | Roda? |
| --- | --- | --- | --- | --- |
| 1 | Não existe ou não é visível | `error` | `UNKNOWN_CAPABILITY` | Não |
| 2 | A entrada não é dado | `error` | `NOT_DATA` | Não |
| 3 | A entrada não é do tipo | `error` | `INVALID_INPUT` | Não |
| 4 | O host não oferece a classe | `refused` | `NOT_OFFERED` | Não |
| **5** | **É `local`, e quem chama não pediu a execução** | `refused` | `EXECUTE_REQUIRED` | Não |
| 6 | Não é neutra, e `decide` falha ou não se entende | `denied` | `MEDIATION_UNAVAILABLE` | Não |
| 7 | Não é neutra, e `decide` disse não | `denied` | Os da mediação | Não |
| 8 | É `query`, e a implementação falhou ou deu uma resposta inválida | `error` | `IMPLEMENTATION_FAILED` | Sim |
| **9** | **É `local`, e a implementação falhou ou deu uma resposta inválida** | `uncertain` | `IMPLEMENTATION_FAILED` | Sim |
| 10 | A implementação deu um resultado | O que ela disse | O que ela disse | Sim |

- **O envelope não evolui.** `uncertain` já existe, com `operation` quando conhecida (C1-18). O protocolo continua `1`.
- **Uma composição só tem consultas,** avulsa, instalada ou aninhada, com ou sem intenção. A recusa é a de hoje, `HAS_EFFECT`, antes do primeiro passo.
- **Uma implementação `local` é chamada uma vez.** O CTK não a repete por erro, tempo ou resposta inválida.
- **Tempo:** continua cooperativo (C1-21). O CTK não cancela nem desfaz. Um registro que demorou e deu `ok` continua `ok`.
- **O CTK não sabe o que é um journal.** A linha 9 é o que ele pode dizer sozinho. Quem sabe mais é a ligação do host (§7.4).
- **Compatibilidade:** os vetores da 0.2.0 dão as mesmas respostas em um host que só oferece consultas, e o digest do catálogo dele não muda.

### 7.4 Quando algo falha depois de gravar

Hoje uma exceção ou uma resposta fora do tipo dá `error`, o que serve a uma consulta e engana em um registro: quem lê supõe que nada aconteceu e repete. No caminho novo, a ligação trata a falha antes que ela chegue ao CTK:

1. antes de cada execução do handler, guarda o que ela pode mudar: a revisão julgada da operação, a operação que já exista para aquele despacho, ou a unidade do alvo;
2. anota se um registro prévio foi feito (`Prepared`);
3. confere, com o tipo de saída, a própria resposta;
4. se o handler falhou ou a resposta não serve, **não chama nada de novo**: lê o journal outra vez e compara.

**Uma recusa do `Gate` não é uma falha.** Mantém o seu resultado e, se houve registro prévio, traz `prepared: true`. A tabela é para a falha inesperada, e a primeira linha que se aplica decide:

| O que se sabe | Resposta | `operation` | `details` |
| --- | --- | --- | --- |
| Não dá para ler o journal | `uncertain`, `AFTER_RECORD` | A que o pedido nomeou, se nomeou | `recorded: "unknown"` |
| Há registro novo **na operação do pedido** | `uncertain`, `AFTER_RECORD` | Essa | `recorded: "seen"` |
| Algo mudou, mas nada o liga ao pedido | `uncertain`, `AFTER_RECORD` | A que o pedido nomeou, se nomeou; nunca a que apareceu | `recorded: "unknown"` |
| Houve registro prévio, e nada mudou depois dele | `uncertain`, `AFTER_RECORD` | Essa | Só `prepared: true`, sem `recorded` |
| Nada mudou, e não houve registro prévio | `error`, `REQUEST_FAILED` | — | — |

Nas três primeiras, `prepared: true` também vai, se houve registro prévio.

- **A operação do pedido** é a que ele nomeou, em `track`, `associate` e `reconcile`; e, em `register`, a que passou a existir com o mesmo despacho, perfil, domínio e alvo. `workflow.next@1` não tem operação: nele, uma unidade mudada é a terceira linha.
- **Aparecer no mesmo alvo ou no mesmo intervalo não liga nada.** Uma operação achada assim não vai à resposta, nem o seu ID, e menos ainda se for de outro perfil.
- **`operation`** é `{"owner": "sawe", "id": …, "observe": "workflow.operation@1"}`, e só com um ID que passou pelo escopo do §5.3. Nunca é inventado. Se o papel não vê `workflow.operation@1`, quem observa é uma pessoa.
- **`seen` não diz quem gravou.** Outro processo pode ter gravado na mesma operação no mesmo instante. Por isso a resposta é `uncertain`, e não `ok`.
- **`error` não diz que repetir é seguro.** Diz só que a leitura não achou mudança. Antes de pedir de novo, observa-se de novo.
- **As novas tentativas do `Gate`** não são repetição depois de uma falha: `StaleError` prova que nada foi gravado, e `Prepared`, que só o registro prévio foi.
- **O que o SAWE já garante continua dele:** a transação, a revisão e a `operation_key`. Esta fatia não acrescenta transação, idempotência nem recuperação.

**O oráculo da execução local,** com autorização, validação e execução contadas à parte:

| Cenário | Handler | Journal | Resposta |
| --- | --- | --- | --- |
| Não visível, entrada inválida, classe não oferecida ou sem intenção | 0 | Igual | Linhas 1 a 5 do §7.3 |
| Mediação ausente, em falha, ou negando; `Gate` recusando | 0 | Igual | §7 |
| Alvo, operação, despacho ou nome fora do escopo, com tudo o mais certo | 0 | Igual | `NOT_FOUND`, `UNKNOWN_OPERATION` ou `REQUEST_FAILED`, como no §5.3 |
| Consulta, neutra ou não, reflexão ou composição | 1 por folha | Igual; se não existe, não é criado | `ok` ou o seu resultado |
| A revisão mudou uma vez | Até 2 | Um só registro, na revisão nova | `ok` |
| A revisão mudou duas vezes | 2, sem gravar | Sem registro deste pedido | `unknown`, `CHANGED_MEANWHILE` |
| Registro prévio, e depois uma recusa | 1 | Só o prévio | A recusa, com `prepared: true` |
| Falhou antes de gravar, e a leitura mostra tudo igual | 1 | Igual | `error`, `REQUEST_FAILED` |
| Registro prévio, e depois uma falha inesperada, sem outra mudança | 1 ou 2 | Só o prévio | `uncertain`, `prepared: true`, sem `recorded` |
| Gravou, e depois houve exceção ou resposta fora do tipo | 1 | O registro | `uncertain`, `seen`, com a operação |
| Falhou, e outro processo registrou no mesmo alvo outra operação | 1 | Só o do outro | `uncertain`, `unknown`, sem o ID da outra |
| Falhou, e o despacho apareceu registrado em outro perfil | 1 | Só o do outro | O mesmo, sem dizer de quem é |
| Não se sabe se gravou | 1 | Ilegível | `uncertain`, `unknown`, com a operação só se o pedido a nomeou |
| Um registro em composição avulsa, instalada ou aninhada, com `--mode execute` | 0, em todos os passos | Igual | `refused`, `HAS_EFFECT`; instalada, o catálogo é recusado |

### 7.5 O que a saída de erro pode dizer

A saída padrão só tem o envelope ou o valor. A de erro tem, no máximo, uma linha por código, de uma tabela fixa, com o próximo passo:

| Tipo | Códigos | O que a frase manda fazer |
| --- | --- | --- |
| Uso | — | Ver a gramática |
| Configuração | `POLICY_UNAVAILABLE`; os `why` de `host.whoami@1` | Conferir a política ou o papel, pela receita do §8.4 |
| Contrato | `UNKNOWN_CAPABILITY`, `INVALID_INPUT`, `EXECUTE_REQUIRED` | Ver `host.whoami@1`, `reflect.describe@1` ou `--mode execute` |
| Situação | `NOT_ADMITTED`, `STATE_UNKNOWN`, `CHANGED_MEANWHILE`, `REQUEST_FAILED` | Observar de novo antes de pedir |
| Recuperação | `AFTER_RECORD`, `IMPLEMENTATION_FAILED` em um registro | **Não repetir.** Observar a operação com `workflow.operation@1` ou, se o papel puder, a prévia com `workflow.reconcile.preview@1` |

- **O texto de uma exceção não sai,** nem o da causa dela: pode ter credencial, sessão, caminho ou dado de outro perfil. Sai o nome da classe, se for do SAWE ou do Python. A pilha não sai.
- **Não há canal novo.** O port `diagnose` do CTK fica ligado a uma função que só guarda a classe. Um registro detalhado em arquivo seria outra decisão.
- **O texto completo de uma consulta que falhou** pode ser visto por quem opera a máquina, com o comando atual equivalente. Vale só para o que `ACTIONS` classifica como `query`.
- **Depois da falha de um registro, o comando atual equivalente não é um diagnóstico.** `sawe next`, `operation register`, `operation track`, `operation associate` e `reconcile` gravam, e rodá-los para ver o erro seria repetir. Quem opera parte do que só lê: `sawe operation show`, `sawe context` e `sawe reconcile --dry-run`. O texto da exceção pode se perder, e isso é aceito.
- **Reconciliar gravando, ou pedir de novo,** é uma decisão de recuperação, tomada depois de observar e pelos mecanismos de hoje. Nenhuma frase fixa a sugere.
- **O caso não visível** tem a frase única do §7.2, e a causa não é dita.

## 8. A migração do `coordinator-sawe.json`

Hoje o arquivo abre a `sawe` direta, inclusive cinco registros, sem papel, máquina nem política. **Quem o usa precisa de mais do que trocar as regras:** ele serve a quem não declara o papel, e o caminho novo exige o papel e a política. A receita está no §8.4.

**A SAWE não encontra nem muda uma cópia já instalada.** Até a pessoa trocá-la, o desvio continua aberto naquela máquina, e as notas da release dizem isso.

### 8.1 As regras novas

Nesta ordem, depois da base e de qualquer regra própria do operador. No OpenCode, a última que casa decide.

| Parte | Efeito |
| --- | --- |
| **Base, do operador:** `*` para o shell | `deny` |
| `sawe`, `sawe *`, `*/sawe *`, `*python* -m sawe*`, `*python* -msawe*` | `deny` |
| `sawe --help` e `sawe -h` | `allow` |
| `sawe --profile PROFILE NOME@1 *`, para cada consulta e cada neutra | `allow` |
| `sawe --profile PROFILE --mode execute NOME@1 *`, para cada registro | `allow` |
| `sawe` com `>`, `<`, `$`, crase, `;`, `&`, `\|`, tabulação ou quebra de linha | `deny` |

Cada nome é escrito por inteiro: uma capacidade nova não se abre sozinha. `{` não é negado, porque o JSON precisa dele; uma expansão de chaves muda os argumentos, e a linha deixa de corroborar. As opções de pasta e de autorização são recusadas pela própria entrada, venham antes ou depois do nome. `PROFILE` e os nomes são conferidos antes de entrar no modelo, pela expressão do §5.2 e pela tabela do §6: nenhum traz curinga, espaço ou aspas. A mesma entrada dá sempre o mesmo arquivo.

**O que conta como protegido:**

| Instalação | Situação |
| --- | --- |
| Base que nega, regras novas no fim, e o OpenCode mostrando que as usa | Suportada |
| Base `ask` | **Não protegida:** `env sawe status` pergunta, e uma aprovação basta |
| Base `ask` com `--auto`, ou base `allow` | **Não protegida:** o host aprova sozinho |
| Cópia antiga do arquivo, inteira ou depois das regras novas | **Não protegida:** a regra antiga decide |
| Uma regra própria do operador depois destas | A conferir: ela decide |

Nem a suportada segura um agente que abre outro programa que a base libere, ou outro processo (§3).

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
| Perfil com `*`, espaço ou `../` no nome | O gerador recusa | Erro de uso |
| Perfil B, por um agente que só está no A | `deny` | `NO_ROLE`, igual a um perfil que não existe |
| Operação, perfil ou domínio de B no JSON, a partir de A | `allow`: a regra não vê o valor | Igual a um que não existe |
| Uma regra antiga, ou um `allow` amplo, depois das novas | A que vier por último | A conferência do §8.4 acusa |
| Um registro dentro de uma composição | `allow`, porque a regra só vê `compose.run@1` | `refused`, sem gravar |
| `reflect.describe@1`, `reflect.validate@1`, `compose.check@1` sobre o que não é visível | — | O mesmo que um nome inexistente |

**Continuam possíveis, e os testes os registram como abertos:** `env sawe status`, `uv run sawe status` e `"sawe" status` seguem o padrão do host. Com `ask`, o host pergunta, e com `--auto` aprova. Por isso o arquivo é para uma base que nega, como a que `tests/test_authority.py` já supõe.

### 8.3 Testes de regressão funcional

O mesmo trabalho, pelo comando de hoje e pelo nome novo, dá a mesma resposta, a mesma `operation_key` e o mesmo journal. As diferenças abaixo e as do §5.3 são as únicas aceitas. As da tabela, o `sawe-role` já tem:

| Hoje, com o arquivo | Depois |
| --- | --- |
| `sawe reconcile` olha todas as operações | `workflow.reconcile@1` pede uma, do perfil |
| `sawe operation show` mostra qualquer operação | Só as do perfil |
| `sawe status` lista as pendentes de todos os perfis | Lista as do perfil e conta as outras |
| Consultas podem criar o journal | Leem uma cópia, e não criam nada |
| Qualquer agente com as regras registra | Só o reconhecido, na máquina e na política |
| `sawe model verify ARQUIVO` não é liberado | `planning.verify@1`, com o valor |

### 8.4 A receita

É o texto que vai para a documentação, no lote 3. **Cada passo é feito por uma pessoa. Nenhum comando do SAWE escreve no perfil, na política ou nas regras sem ela pedir.**

**1. Guardar.** Copiar o perfil, a pasta `policies` do domínio e a configuração do OpenCode. Anotar as versões da wheel do SAWE. Rodar `sawe doctor`.

**2. Declarar o papel** no perfil, com o mínimo que o agente usa. É um acréscimo ao `operations` que já existir:

```json
{"operations": {"roles": {"coordinator": {
  "profiles": ["NOME-DO-AGENTE-NO-OPENCODE"],
  "actions": ["status", "context", "next", "operation show", "operation track"]
}}}}
```

**3. Ter a política** em `policies/role.rego`, do domínio que o perfil usa:

| Situação | O que fazer |
| --- | --- |
| Não existe | Partir da referência **do mesmo domínio**, lê-la e retirar o que o papel não precisa. Um domínio sem referência escreve a sua; a de outro serve só de leitura |
| Existe, e a conferência abaixo passa | Não mexer |
| Existe, mudada por quem a usa | Não substituir. Comparar com a referência, conferir os nomes `role.*` e o nome do papel, e decidir |

A conferência, com o OPA que o SAWE já usa. A resposta tem de ser `{"allow": true, "reasons": []}`, e, trocando o papel, uma recusa com razão:

```bash
opa check POLITICAS/role.rego
echo '{"action":{"name":"role.status","target":""},"facts":{"role":"coordinator","kind":"query","agent":null,"operation":false}}' |
  opa eval -f raw -d POLITICAS/role.rego --stdin-input data.sawe.role.decision
```

**4. Trocar as regras.** Ver a diferença entre a cópia instalada e o arquivo do pacote, com `PROFILE` preenchido, e só então instalar, sobre uma base que nega. Quem usa `worker permissions` no host piloto usa `show`, `apply` e `check --role`, que já fazem isso.

**5. Conferir o que o OpenCode usa,** e não só o arquivo: `opencode debug agents` tem de mostrar as regras novas como as últimas do agente. `worker permissions check --role` já faz essa comparação.

**6. Provar com o agente,** nesta ordem:

| Comando do agente | Esperado |
| --- | --- |
| `sawe --profile P host.whoami@1 '{}'` | `recognized: true`, com o papel |
| `sawe --profile P workflow.status@1 '{}'` | `ok`. `POLICY_UNAVAILABLE` manda voltar ao passo 3 |
| `sawe --profile P --mode execute workflow.track@1 '{"operation":"nao-existe"}'` | `error`, `UNKNOWN_OPERATION`, sem gravar |
| O mesmo, sem `--mode execute` | Negado pelo OpenCode, porque a regra só abre a forma completa |
| `sawe status` | Negado pelo OpenCode |

**7. Voltar,** se preciso: a wheel **e** as regras, juntas. As novas não abrem nada na versão antiga, e as antigas reabrem o desvio na nova. O papel e a política podem ficar: a 1.2.0 já os aceita. O journal tem o mesmo formato. Só o que a pessoa acrescentou nos passos 2 e 3 é retirado, à mão, e nunca restaurando por cima uma cópia que perderia ajustes posteriores.

**Sem ferramenta nova.** `sawe doctor` não confere o papel nem a `role.rego`, e o caminho novo não muda isso: quem opera usa a conferência do passo 3. Um instalador, ou uma conferência a mais no `doctor`, seria outra decisão. `host.doctor@1` não vira neutra para contornar a falta de papel.

O que a conferência local prova e o que não prova:

| Conferido sem o host real | Só no piloto |
| --- | --- |
| O arquivo gerado, a ordem e a última regra que casa, por um avaliador escrito a partir da documentação do OpenCode | Que o OpenCode real casa e ordena assim, na versão instalada |
| Que `opencode debug agents`, simulado, é lido certo | O que ele mostra de verdade, e se uma sessão já aberta passa a usar as regras |
| Que a entrada recusa sem regra nenhuma | Que a chamada em andamento aparece na sessão |

## 9. Requisitos

| ID | Requisito |
| --- | --- |
| C3A-01 | A tabela do §5 é um teste, com uma linha por caso e com as respostas do OpenCode simuladas. O provider nunca responde que é uma pessoa |
| C3A-02 | A comparação do §5 tem a sua tabela: aspas, espaços, atribuição, operador, redirecionamento, caminho, outro JSON e duas chamadas em andamento |
| C3A-03 | A sessão é lida no máximo uma vez por comando, e só se a resposta depender de quem pede. Sem a variável, nada é lido |
| C3A-04 | `host.whoami@1` diz `recognized`, `why`, `role`, `profile` e `assurance`. O nome do agente que pede e a sua sessão não vão a nenhuma resposta, diagnóstico ou journal. Não ter sessão nunca é descrito como ser uma pessoa |
| C3A-05 | A entrada só aceita `--profile` e `--mode` antes do nome. As pastas e os grants são os do host |
| C3A-06 | Sem `@` no lugar do comando, a `sawe` é a de hoje, byte a byte, inclusive nos erros de uso, e não importa o CTK |
| C3A-07 | A tabela de nomes é uma bijeção com as ações não sensíveis de `ACTIONS`. Um teste a compara com a do §6 e com a do inventário. O código não a repete |
| C3A-08 | Um domínio acrescenta campos à entrada de uma capacidade pelo seu runtime. Opções, tipos e textos do domínio de software não entram em `sawe` |
| C3A-09 | O CTK não tem nome, papel, política nem tipo do SAWE. O teste de imports dele e um teste sobre os seus textos conferem isso |
| C3A-10 | Toda capacidade não neutra é construída por uma só função, que chama o `Gate`; outra faz o catálogo ser recusado. Um teste percorre o catálogo e conta, à parte, as chamadas de `decide`, as avaliações da política, dentro dos limites do §7.1, e as execuções do handler |
| C3A-11 | Sem `role.rego`, com ela em erro ou com resposta inconsistente, nenhuma capacidade não neutra responde, e nada é gravado |
| C3A-12 | O ContextProvider ou a mediação ausentes, em falha, lentos ou com resposta inválida não dão acesso: só o que é neutro responde, e nenhum handler roda |
| C3A-13 | Um registro só grava na revisão julgada. Se algo ficou gravado antes (`prepared`), a resposta diz, tanto em uma recusa do `Gate`, com o resultado dela, como em uma falha inesperada, com `uncertain` |
| C3A-14 | As respostas seguem a tabela do §7 e a do [inventário, §3.1](inventario.md). O que hoje termina com erro nunca vira `ok` |
| C3A-15 | Os tipos de saída exigem os campos da superfície pública, com o tipo de cada um, e deixam o resto aberto, porque os domínios acrescentam campos hoje. Os de entrada são fechados, e nenhum tem campo de contexto ou de autoridade. A única entrada aberta é a de `planning.verify@1`, que é uma saída |
| C3A-16 | O texto de uma exceção não vai ao envelope, à saída de erro nem ao journal (§7.5). Um teste põe valores marcados em uma credencial, uma sessão, um caminho e um dado de outro perfil, em cada ponto que pode falhar, e os procura nas três. Outro percorre as frases fixas: nenhuma manda rodar uma ação `local` ou `sensitive`, e as de `AFTER_RECORD` e `IMPLEMENTATION_FAILED` em um registro dizem para não repetir |
| C3A-17 | O `sawe-role` tem as mesmas ações, opções, respostas e códigos da 1.2.0, por uma cópia congelada no teste |
| C3A-18 | O caminho novo funciona com `sawe.role` e `sawe_orca.role_cli` impossíveis de importar |
| C3A-19 | As regras do §8.1 e as da D-C3A-8 saem de uma só função, e o arquivo do pacote é igual ao que ela gera |
| C3A-20 | Os §§ 8.2 e 8.3 são testes, com uma linha por caso. Os casos abertos também, com esse nome |
| C3A-21 | O domínio documental usa o caminho novo sem mudança em `sawe` |
| C3A-22 | `current.md`, `public-surface.md`, `README.md`, `integration/SKILL.md` e as notas trazem a distinção do §3, a restrição do §5.1 e a receita do §8.4 |
| C3A-23 | O contexto é um valor imutável, resolvido uma vez por processo com o perfil, o domínio, a política e as pastas (§5.2). Uma composição de vários passos lê a sessão uma vez |
| C3A-24 | O §5.3 é um teste, com dois perfis, dois domínios e um agente que só está em um: cada capacidade, com cada campo que nomeia algo, sobre o que é de outro e sobre o que não existe. As duas respostas são iguais, salvo o que quem chama escreveu. As duas exceções também são testadas, com o que mostram e só isso. Em cada pedido fora do escopo o teste conta zero chamadas ao handler, zero avaliações da política e zero escritas, também em `next`, `register`, `track`, `associate` e `reconcile` com `--mode execute` |
| C3A-25 | `decide` não lê journal nem chama OPA. `visible` positivo com `Gate` recusando não executa nada |
| C3A-26 | Os §§ 7.3 e 7.4 são testes, com uma linha por caso e com falhas postas antes de gravar, entre o registro prévio e o pedido, depois de gravar e na leitura seguinte. Em cada ponto, um segundo ator grava na mesma operação, em outra do mesmo alvo e em outro perfil |
| C3A-27 | O §6.1 é um teste, com uma linha por escrita. A CLI e o SDK dão o mesmo envelope para os mesmos valores. `--format human` não chama o serviço outra vez |
| C3A-28 | As [fichas](contratos-c3a-1.md) são o oráculo dos descritores: classe, tipos, campos obrigatórios, exemplo e resultados. Os exemplos valem contra os tipos, e a entrada de um domínio é recusada em outro |
| C3A-29 | `planning.verify@1` roda sem perfil, journal, rede nem arquivo, e uma referência dentro do valor não é seguida. `workflow.plan@1` seguida dela é a composição do teste de tipos |
| C3A-30 | O gerador das regras recusa um nome fora da expressão do §5.2, e a conferência acusa uma regra posterior que reabra ou uma cópia antiga |
| C3A-31 | A receita do §8.4 é seguida por um teste nos dois domínios, a partir de um perfil sem papel. Ela acusa a política ausente, a inválida e a que nega tudo, e não muda um arquivo que já existe |

**O que se qualifica onde:**

| No CTK, com a release 0.3.0 | No SAWE |
| --- | --- |
| A tabela do §7.3, com um host de teste sem nada do SAWE | Contexto, escopo, `Gate`, §7.4, regras e receita |
| Chamadas da implementação contadas; falha antes e depois de um efeito simulado | Escritas do journal contadas |
| Vetores da 0.2.0 iguais em um host só de consultas | Comandos atuais e `sawe-role` iguais |
| Um registro recusado em composição avulsa, instalada e aninhada | O mesmo, com os nomes do SAWE, pela CLI e pelo SDK |

O SAWE só passa a depender do CTK 0.3.0 depois dessa qualificação, por versão e SHA-256 exatos.

## 10. O que já foi conferido

Um protótipo descartável, sobre `main@03e81d3`, com OPA 1.4.2 e o domínio documental:

| Pergunta | Resultado |
| --- | --- |
| A tabela do §6 cobre as ações não sensíveis, uma a uma? | Sim, 18 e 18 |
| O `Gate` atual serve ao caminho novo? | Sim, sem mudança: uma avaliação da política nos pedidos simples, e nenhuma sem papel |
| Quantas vezes o `Gate` avalia a política? | De 0 a 3, como no §7.1, em oito sequências de revisão mudada e registro prévio |
| O que o CTK responde se um registro falha depois de feito? | `error`, `IMPLEMENTATION_FAILED`, sem dizer que rodou, com exceção e com resposta inválida. É o que a D-C3A-12 corrige |
| A conferência da política do §8.4 funciona? | Sim, com a `role.rego` do domínio documental |
| O CTK 0.2.0 basta? | Não. A mudança da D-C3A-9 tomou cinco linhas |
| Sem `role.rego`, algo responde ou grava? | Não: `POLICY_UNAVAILABLE`, sem journal |
| A comparação de comandos aceita só o mesmo comando? | Sim, nas 14 formas de escrevê-lo que foram testadas |
| As regras fecham o que o arquivo abre hoje? | Sim, com base `ask` e `deny`; só a ajuda continua aberta |
| O desvio de hoje existe? | Sim: com um papel que só pode `status`, `sawe next` grava no journal |

**Tudo isto é simulação ou leitura de código. Nada rodou com o OpenCode ou o Orca reais,** e o que a C3A-23 em diante pede ainda não existe: são critérios, e não resultados.

## 11. Ordem de trabalho

| Lote | Conteúdo | Depende de |
| --- | --- | --- |
| Leitura | O [roteiro só de leitura](leitura-identidade.py) em um agente do OpenCode aberto pelo Orca, na máquina do mantenedor: se a chamada em andamento aparece, que pastas e variáveis o processo herda, e quanto a leitura demora. Se a chamada em andamento não aparecer, a especificação volta à revisão | Autorização dele |
| CTK | O §7.3, no repositório dele, com a sua qualificação e a release 0.3.0 | Merge desta PR |
| 1 | Separar a mediação do parser, sem mudar comportamento (C3A-17), com as contagens do §7.1 como oráculo do que já existe | Merge desta PR |
| 2 | Contexto e escopo, nomes, gramática, tipos, §7.4 e §7.5, na `sawe`, com o CTK 0.3.0 por versão e SHA-256 exatos | Leitura, CTK e lote 1 |
| 3 | O gerador das regras e a sua conferência, os testes do §8, a receita e a documentação | Lote 2 |
| Piloto | Supervisionado, no host real: um agente reconhecido, outro não, um terminal, a receita do §8.4 inteira, com a volta, e as medidas do §13.1 | Lote 3, wheel qualificada e autorização do mantenedor |

O prompt do Developer é escrito depois da ratificação, sobre o texto ratificado.

## 12. Mutações

Cada uma precisa ser achada por um teste.

1. Aceitar a sessão só declarada, em um registro ou em uma consulta.
2. Tomar por pessoa quem não tem sessão.
3. Comparar o comando por trecho, ou ignorar o JSON.
4. Ficar com o primeiro de dois papéis.
5. Ler o papel, o perfil ou o modo do JSON.
6. Aceitar uma opção de pasta ou de autorização.
7. Registrar uma capacidade não neutra sem o `Gate`; avaliar a política fora dele, ou duas vezes sobre a mesma leitura; tirar o limite das novas tentativas.
8. Permitir sem `role.rego`.
9. Trocar duas linhas da tabela de nomes, ou aceitar um nome novo no perfil.
10. Registrar uma capacidade `sensitive`.
11. Gravar sem `--mode execute`, ou em outra revisão.
12. Revelar uma capacidade escondida, por `describe`, `validate`, composição ou pela frase da saída de erro.
13. Dar ao `sawe-role` uma ação ou um nome novo.
14. Importar `sawe.role` no caminho novo.
15. Retirar cada linha de negação das regras; escrever `*` no lugar do perfil ou do nome.
16. Mostrar o nome do agente que pede ou a sua sessão.
17. Tomar o sim de `decide` por autorização, ou fazê-lo consultar a política.
18. Distinguir um perfil, um domínio ou uma operação de outro perfil do que não existe; mostrar uma contagem global; conferir o escopo só na resposta, ou dentro do handler; registrar uma capacidade com alvo de um runtime que não oferece a guarda.
19. Ler a sessão a cada passo de uma composição, ou reconhecer com o JSON na entrada padrão.
20. Responder `error` ou `ok` a um registro que falhou depois de gravar; chamar o handler de novo; inventar o ID da operação; atribuir ao pedido uma operação que só apareceu no mesmo alvo ou intervalo; dizer que nada foi gravado sem ter lido.
21. Perder o `prepared` de uma recusa ou de uma falha; responder `error` a uma falha depois de um registro prévio; trocar por `uncertain` uma recusa do `Gate`.
22. Deixar passar um registro em uma composição com `--mode execute`.
23. Escrever o texto de uma exceção na saída de erro; mandar, em uma frase, rodar uma ação que grava.
24. Aceitar `--value` com `--mode execute`, ou escrever na saída padrão um `observed` com `--value`.
25. Seguir uma referência em `planning.verify@1`, ou abrir a entrada de outra capacidade.
26. Aceitar um curinga no nome do perfil, ou não acusar uma regra antiga depois das novas.

## 13. Gates

- Os do `AGENTS.md`, com o job `formal`. O modelo da mediação não muda; se precisar mudar, pare e reporte.
- Comando migrado até 10% mais lento que o de hoje, **sem contar a leitura da sessão**, que é relatada à parte. Comandos atuais sem perda. `reflect.list@1` até 4 kB. CI até 30 s a mais no job mais lento.
- A wheel instalada em um ambiente limpo traz o CTK exato e responde a `sawe --help`, `sawe reflect.list@1 '{}'` e `sawe-role`.
- Cada PR relata linhas de código e de teste, o tamanho da wheel e o tempo de instalação.

**Volta:** a wheel e as regras, juntas, pelo passo 7 do §8.4. O formato do perfil, o contrato da política e o do journal não mudam.

### 13.1 O tempo que o agente espera

O orçamento acima deixa de fora a leitura da sessão. Ela é medida também, com o comando inteiro:

| Caso | Medidas |
| --- | --- |
| Três comandos de hoje, uma consulta de journal, uma que lê o GitHub e um registro | Antes e depois, no mesmo ambiente e com os mesmos dados |
| Os mesmos três pelo nome novo | Inteiro, e sem a leitura da sessão |
| O ContextProvider sozinho | Reconhecido, não reconhecido, sem sessão, e com o OpenCode parado |
| `reflect.list@1` sem perfil | Inteiro |
| `workflow.plan@1` seguido de `planning.verify@1`, em composição e em dois comandos | Inteiro, com as leituras da sessão: uma e uma |

- **Como:** o método das [medidas da C0](medidas-e-distribuicao.md), com 20 execuções por caso, mediana e p95, e o relato de máquina, versões, tempo limite e quantas execuções o atingiram. Com cada caso vão as leituras da sessão e as avaliações da política.
- **Os 10 s são um limite de espera, e não uma latência aceitável.** Um p95 perto deles no uso comum é um resultado ruim, mesmo sem recusas.
- **Não há meta para o tempo total** antes de uma medida no host real. Se o custo for ruim para o uso diário, o relatório traz a medida e uma proposta, e o mantenedor decide. A mediação não é relaxada para ganhar tempo.
- **Em simulação** medem-se todos os casos, menos o tempo real do OpenCode. A fatia só termina com a medida do piloto.

## 14. Fora da fatia

Retirada do `sawe-role`; isolamento; mecanismo de contexto humano; qualquer capacidade `sensitive`; `worker permissions` com nomes novos; outros agentes além do OpenCode, que não são reconhecidos; lote; MCP; mudança ou retirada de comandos atuais.

**Pare e reporte,** com a decisão que falta, se:

- um comando atual ou o `sawe-role` precisar mudar;
- o formato do perfil, o contrato da política ou o formato do journal precisar mudar;
- a política do papel precisar ser avaliada fora do `Gate`, ou o modelo formal da mediação precisar mudar;
- o envelope ou o protocolo do CTK precisar de um campo ou status novo, ou o CTK precisar conhecer algo do SAWE;
- uma garantia só puder ser dada com isolamento;
- for preciso uma ferramenta de instalação, um arquivo de diagnóstico ou uma infraestrutura de identidade.

## 15. As recomendações da revisão

As nove da revisão da [PR 178](https://github.com/A11yDevs/sawe/pull/178) sobre `b36de08`. **Incorporada** quer dizer escrita aqui como critério, e não implementada nem testada.

| ID | Estado | Onde | O que ficou |
| --- | --- | --- | --- |
| R178-01 | Incorporada | §7.1; D-C3A-6; C3A-10, 12, 25; mutações 7 e 17 | `decide` só confere se a chamada é admissível, e o `Gate` é a única autoridade, com 0 a 3 avaliações |
| R178-02 | Incorporada | §§ 5, 5.2 e 5.3; D-C3A-11; C3A-23, 24; mutações 18 e 19 | Alcance por capacidade. Duas informações de outro perfil continuam visíveis, com a razão |
| R178-03 | Incorporada | §§ 7.3 e 7.4; D-C3A-9, 12; C3A-13, 26; mutações 20 a 22 | `uncertain` depois de gravar, sem mudar o envelope |
| R178-04 | Incorporada; a conferência real fica no piloto | §§ 8.1, 8.2 e 8.4; D-C3A-13; C3A-19, 20, 30; mutações 15 e 26 | Base que nega, o que é não protegido, e a volta conjunta |
| R178-05 | Incorporada | §6.1; D-C3A-15; C3A-05, 27; mutação 24 | Uma gramática. `--value` não vale com `--mode execute` |
| R178-06 | Incorporada | [Fichas](contratos-c3a-1.md); §6; D-C3A-10; C3A-15, 28, 29; mutação 25 | Uma ficha por ID, e a regra de evolução |
| R178-07 | Incorporada; as medidas reais ficam no piloto | §13.1 | Mediana e p95 do comando inteiro, sem meta inventada |
| R178-08 | Alternativa, em um ponto | §7.5; D-C3A-14; C3A-04, 16; mutação 23 | Frases fixas. **Em vez de** um canal de diagnóstico para a pilha, o texto completo de uma consulta fica no comando atual, e o de um registro não é buscado repetindo-o, porque um canal novo seria um arquivo novo com dados sensíveis |
| R178-09 | Incorporada; ferramenta de instalação fora | §§ 1 e 8.4; C3A-22, 31 | Uma receita só, sem cópia cega de política |

**As três precisões finais,** sobre `2b2f1f0`. Também são critérios, e não testes feitos:

| ID | Estado | Onde | O que se garante |
| --- | --- | --- | --- |
| R178-F01 | Incorporada | §§ 5.3, 7.1 e 7.4; C3A-24; mutação 18 | O escopo é conferido antes do handler, com zero chamadas, avaliações e escritas. A projeção é só para consultas |
| R178-F02 | Incorporada | §7.4; D-C3A-12; C3A-13, 26; mutações 20 e 21 | `error` só sem mudança nenhuma. `prepared` nunca se perde, e um registro alheio não é atribuído ao pedido |
| R178-F03 | Incorporada | §7.5; C3A-16; mutação 23 | Nenhum diagnóstico manda rodar o que grava |

## 16. Depois da ratificação

| Lote do §11 | Estado |
| --- | --- |
| CTK | [ctk #5](https://github.com/A11yDevs/ctk/pull/5), na release [0.3.0](https://github.com/A11yDevs/ctk/releases/tag/v0.3.0) |
| 1 | [#179](https://github.com/A11yDevs/sawe/pull/179): `sawe.mediation`, sem mudar comportamento |
| Leitura | Feita em 30/12/2026, uma vez, com a autorização do mantenedor. **A premissa se confirmou** |
| 2 | [#180](https://github.com/A11yDevs/sawe/pull/180): os nomes na `sawe`, com a [descrição](../../architecture/current.md#consumidores) |
| 3 | [#181](https://github.com/A11yDevs/sawe/pull/181): as regras, os testes dos §§ 8.2 e 8.3 e a [receita](https://github.com/A11yDevs/sawe/blob/v1.3.0/docs/architecture/papel-por-nome.md) |
| Piloto | Feito em 30/12/2026, uma vez, pelo [roteiro](piloto-c3a-1.md) e com a autorização do mantenedor. **As 13 conferências passaram,** e o mantenedor aceitou o tempo medido |

**O que a leitura mostrou,** em um agente do OpenCode 2.6.7 aberto como sessão do Orca, em uma worktree ligada, no macOS:

| Pergunta | Resposta |
| --- | --- |
| A última mensagem da sessão tem a chamada em andamento? | Sim, uma só, com os argumentos exatos do processo. A mensagem diz o agente |
| Quanto a leitura demora? | Cinco leituras: 0,51, 0,14, 0,35, 0,13 e 0,13 s |
| Que pastas o processo herda? | A raiz da worktree e o `HOME` de sempre, sem nenhuma `XDG_*` |
| Que variáveis? | `OPENCODE_SESSION_ID`, `ORCA_AGENT_SESSION_ID` e `ORCA_STRUCTURED_SESSION`, entre outras. `ORCA_TERMINAL_HANDLE`, que um terminal do Orca tem, não |
| A `sawe` está no `PATH` do agente? | **Não.** A receita do lote 3 precisa resolver isso |

**Limites:** foi uma leitura, em uma máquina e em uma versão de cada programa. Um worker aberto em um terminal não foi lido. A leitura diz que a corroboração funciona ali, e não que ela prove identidade (§3).

A leitura também não anotou o tipo da parte que tem a chamada. O código exige `tool` (R180-03), como nas sessões simuladas dos testes. O piloto o confirmou.

**Escolhas do lote 2 que o texto ratificado não fixava:**

- `workflow.context@1` não aceita `dispatch`, embora `sawe context` aceite: a resposta distinguiria um despacho de outro perfil de um que não existe.
- A linha de erro de `workflow.register@1` não traz a classe da exceção, pela mesma razão.
- `workflow.context@1` não consulta o executor nem o Orca sobre uma operação de outro perfil, embora `sawe context` consulte: o domínio só recebe o ID, o estado e a capacidade dela (R180-01 e 02).
- Só a `sawe` instalada responde aos nomes. `sawe.cli.main`, que outros hosts usam, não mudou; um host que os queira chama `sawe.capabilities.main`.
- `workflow.propose@1` precisa de um runtime que guia. O da `sawe` instalada não guia, e por isso ela não oferece esse nome.

**Escolhas do lote 3:**

- A [receita](https://github.com/A11yDevs/sawe/blob/v1.3.0/docs/architecture/papel-por-nome.md) tem um passo a mais que o §8.4: pôr a `sawe` no `PATH` do agente, porque a leitura mostrou que ela pode não estar.
- As linhas de corte (`>`, `;` e as outras) valem para `sawe` seguida de espaço ou do próprio sinal, para não mudar a linha do `sawe-role`.
- A tabela de nomes passou a `sawe.mediation`, ao lado de `ACTIONS`, para que as regras a leiam sem importar o CTK.
- As [notas da 1.3.0](../../releases/1.3.0.md) dizem que a SAWE não encontra nem troca uma cópia antiga das regras.

**O que os testes de regressão do §8.3 acharam no lote 2,** corrigido no lote 3: `workflow.next@1` com `compact` mostrava a finalidade e a situação de uma operação de outro perfil, sob o ID dela; e o resultado de uma conferência chamada `profile` era omitido.

**O tempo, em simulação,** com o domínio documental, 20 execuções por caso, em um contêiner Linux com 4 núcleos e Python 3.13. É o comando inteiro, em ms, como mediana (p95), sem o tempo de ler a sessão, que é simulada. "Antes" é a `main` sem este lote.

| Caso | `sawe` antes | `sawe` depois | `sawe-role` antes | `sawe-role` depois | Pelo nome | Leituras da sessão | Avaliações da política |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Consulta do journal (`status`) | 129 (153) | 124 (168) | 166 (183) | 161 (189) | 172 (197) | 1 | 1 |
| Registro (`operation track`) | 138 (164) | 129 (164) | 159 (183) | 156 (184) | 170 (199) | 1 | 1 |
| Plano, com `--ir` | 147 (174) | 151 (170) | 160 (174) | 161 (179) | 168 (202) | 1 | 1 |
| Contexto | 147 (164) | 141 (170) | 164 (178) | 168 (183) | 174 (198) | 1 | 1 |
| Plano e a sua verificação, em composição | | | | | 184 (208) | 1 | 1 |
| Os mesmos, em dois comandos | | | | | 340 (380) | 1 | 1 |
| `reflect.list@1`, sem perfil | | | | | 147 (180) | 0 | 0 |

A comparação é com o `sawe-role`, que também avalia a política. Nesta rodada, feita depois das correções da revisão, o nome custou de 4% a 7% a mais. Em uma rodada anterior, com a máquina mais rápida, custou de 9% a 15% a mais (11 a 18 ms), e **passou o limite de 10% do §13 em dois dos quatro casos.** Cerca de 8 ms são o tempo de importar o CTK. O mantenedor aceitou isso em 30/12/2026, até a medida do piloto.

**O que o piloto mostrou,** com o OpenCode 2.6.7 em um terminal, no macOS, com Python 3.13, OPA 1.23.2 e a SAWE de `166e14d`, sobre a #181, só lida:

- O agente com papel foi reconhecido e consultou. O sem papel (`NO_ROLE`) e o terminal (`NO_SESSION`) não foram, e tiveram `UNKNOWN_CAPABILITY`. O tipo da parte que tem a chamada é, portanto, `tool` (R180-03).
- O OpenCode mostrou as regras novas como as últimas em uso, e negou, sem perguntar, os três comandos que tinha de negar: um registro sem `--mode execute`, `sawe status` e um nome com `| cat`. Nenhum chegou à `sawe`. A mensagem dele não diz qual regra negou.
- As duas conversas foram feitas com `opencode run --agent`, e não na tela interativa, sem `--auto`.

O comando inteiro, em ms, 20 execuções por caso, como mediana (p95):

| Caso | De hoje, no terminal | Pelo nome, no agente | Pelo nome, sem uma leitura da sessão | Diferença sem a leitura |
| --- | --- | --- | --- | --- |
| `status` | 1368 (1550) | 1170 (1649) | 1042 | −24% |
| `context`, que lê o GitHub | 2694 (3101) | 2770 (3371) | 2642 | −2% |
| `plan`, que lê o GitHub | 4646 (4880) | 5027 (5413) | 4899 | +5% |
| `next`, que lê o GitHub e grava | 2526 (2724) | 2627 (2804) | 2499 | −1% |
| `operation track`, na recusa | 301 (389) | 376 (409) | 248 | −18% |
| `host.whoami@1`, reconhecido | | 336 (423) | | |
| `host.whoami@1`, não reconhecido | 248 (289), sem sessão | 364 (408) | | |

A leitura da sessão, sozinha, custou 128 (145), em 40 leituras, todas respondidas. Nenhum caso chegou perto dos 10 s.

**Como ler estes números:** a coluna sem a leitura é a mediana menos 128 ms, e não uma medida. O nome faz mais trabalho que o comando, e por isso uma diferença negativa é variação da máquina e da rede, e não ganho. Os dois lados rodaram em momentos diferentes. Aqui nenhum caso passou de 10%, mas a medida não distingue uma diferença pequena. Contando a leitura, que o agente espera, um comando curto como `track` fica 25% mais lento, ou 75 ms.

**O mantenedor aceitou este tempo em 30/12/2026,** e a pendência está encerrada. O limite de 10% do §13, sem contar a leitura da sessão, continua a valer para mudanças futuras.

**Não foi medido no host real:** o OpenCode parado, a composição de dois passos, a `sawe-role`, um registro com sucesso em uma operação de verdade e um worker do Orca.

**`plan` muda o código de saída.** Para a mesma PR sem transição possível, `sawe plan` responde `abstain` com 0, e `workflow.plan@1` responde `unknown` com 1. Quem lê o código de saída vê a diferença.
