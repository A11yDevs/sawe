# SEP-0004, lote E3a: a entrada do papel e a mediação

**Data:** 27/12/2026. **Destinatários:** mantenedor (decisões e merge) e agente Developer.

**Base:** `main@4a77308`. **Origem:** [especificação da SEP-0004](especificacao.md), §§ 6 a 8, que continua valendo. Este documento fecha o que ela deixou para a PR da [#120](https://github.com/A11yDevs/sawe/issues/120) (D-SEP4-8). **Protótipo:** [`prototipo-e3a.patch`](prototipo-e3a.patch), sobre essa base; descartável. **Prompt:** [`prompt-e3a.md`](prompt-e3a.md).

## 1. O que o lote entrega

Uma entrada nova, em código, pela qual um papel que coordena consulta e registra. Cada pedido passa pela classe da ação, pelo papel, pela máquina e pela política, e só grava sobre o que foi julgado. A CLI `sawe` não muda.

**Ainda não chega a quem usa.** Neste lote a entrada é chamada por um host e pelos testes. O comando instalado vem no E3b, junto do campo do perfil que diz o que o papel pode fazer. Assim, não existe um papel provisório para depois retirar.

## 2. Decisões

O mantenedor as ratificou em 27/12/2026, no merge da PR que trouxe este documento ([#146](https://github.com/A11yDevs/sawe/pull/146)).

| ID | Decisão | Por quê |
| --- | --- | --- |
| **D-E3A-1** | A entrada é `sawe.role.main`, e o comando instalado, no E3b, se chama `sawe-role`. O papel e o perfil vêm antes do comando: `sawe-role --role coordinator --profile NOME operation track ID` | Um nome próprio cabe em uma só regra do host, e o texto não se confunde com o da CLI |
| **D-E3A-2** | No E3a, as ações de cada papel são um argumento que o host dá em código. O perfil não muda | O campo é do E3b. Uma lista fixa no pacote seria um segundo lugar para a mesma decisão |
| **D-E3A-3** | A política do papel é outro arquivo, no domínio: `policies/role.rego`, com a decisão em `data.sawe.role.decision`. O nome é fixo no código. Sem o arquivo, tudo é recusado | A política de hoje decide efeitos, e as suas razões não servem a uma consulta. `domain.json` não ganha campo, e o arquivo que já autoriza despachos não é editado |
| **D-E3A-4** | Em software, a mediação usa a máquina `dev.follow`, com um evento novo, `associate` | É a mesma pergunta do E2. Consequência: o papel não usa `track` nem `reconcile` para avançar um parecer que ainda deve a publicação, salvo nas exceções da tabela abaixo. A pessoa continua a poder pedi-los |
| **D-E3A-5** | O exemplo documental ganha uma segunda máquina, `documents.track`, com dois fatos: o registro da execução (`finished`, `open`) e se a fonte ainda é a mesma. A de `step` fica como está | É o critério de saída do §6.4, sem mudar a saída de `step` |
| **D-E3A-6** | Quando `track` precisa gravar algo antes de concluir (o recibo de uma tentativa interrompida, a PR que a operação criou), ele grava sobre a revisão julgada, e o pedido inteiro é observado e julgado de novo. Isso acontece no máximo uma vez por pedido, e não conta como mudança de outro | Hoje ele continua com uma revisão nova, que a máquina e a política não viram |
| **D-E3A-7** | Na entrada, `reconcile` e `reconcile --dry-run` recebem uma operação do perfil do papel. Sem operação, é erro de uso | Os de hoje alcançam todos os perfis e domínios, e uma revisão é de uma operação |
| **D-E3A-8** | Comandos de extensão (`worker permissions`) entram no E3b. Até lá, uma ação sem classe é recusada | A classe é de quem faz o comando, e a [#119](https://github.com/A11yDevs/sawe/issues/119) está mudando `log` |
| **D-E3A-9** | Uma operação só é vista e registrada pelo perfil do pedido. `operation show` e `reconcile --dry-run` de outro perfil ou domínio são `UNKNOWN_OPERATION`. `status` lista só as pendentes do perfil e diz, em `pending_elsewhere`, quantas ficaram de fora. As contagens do journal e os workers do Orca continuam globais | Quem julga é a política do domínio daquele perfil. O número das outras fica à vista porque elas ocupam as mesmas vagas, e omiti-lo faria parecer que nada está pendente |

**Alcance da D-E3A-4.** Para uma operação que deve a publicação do parecer (`owes_publication: true`), pela `dev.follow` de hoje:

| Estado | Worker | `track` | `reconcile` |
| --- | --- | --- | --- |
| `intended`, `uncertain` | qualquer | admitido | admitido |
| `submitted` | rodando | recusado | recusado |
| `submitted` | terminou bem, e o parecer ainda vale para a PR | recusado | recusado |
| `submitted` | terminou bem, e a PR mudou ou fechou | admitido | recusado |
| `submitted` | falhou ou foi cancelado | admitido | admitido |
| `worker_completed` | qualquer | recusado | recusado |

Em `submitted`, se o worker não pôde ser lido, ou se terminou bem e a PR não pôde ser lida, a resposta para `track` é `STATE_UNKNOWN`; para `reconcile`, só no primeiro caso. Sem publicação devida, os dois são admitidos em todo estado que não é terminal.

**Diferenças ratificadas no merge da [#147](https://github.com/A11yDevs/sawe/pull/147), 27/12/2026.** O código recusa o registro de outro agente antes da política. Uma opção proibida numa ação sensível é `UsageError`, e não `HUMAN_ONLY`. `role` e `action` são nulos quando não foram reconhecidos. `opa check` e `opa test` rodam um domínio por vez. O recorte da D-E3A-9 vale só para `status`, `operation show`, `reconcile` e os registros: `check`, `context`, `plan` e `step` veem todos os perfis, como na CLI.

## 3. O que o protótipo mostrou

Só o exemplo documental, sem efeito externo nem worker. Treze testes passam, um deles com o TLC 1.7.4.

| Pergunta | Resultado |
| --- | --- |
| A política de hoje aceitaria os nomes novos? | Não. A do exemplo e a do piloto respondem `UNSUPPORTED_ACTION` |
| Um segundo arquivo Rego convive com a política do domínio? | Sim. `opa check --strict` e os testes da pasta passam |
| `status`, `check` e `operation show` respondem o mesmo sobre uma cópia do journal? | Sim, onde ele é legível: a suíte inteira, com os três lendo a cópia, só falhou em 36 casos de `test_journal.py`, todos de um arquivo que não é um journal desta versão |
| E quando ele não é legível? | **A cópia parece vazia, e `status` diria que nada está pendente.** Daí a E3A-05 |
| `track` documental recusa, não sabe e grava? | Sim: fonte trocada ou registro aberto, `refused`; registro ilegível, `unknown`; concluído, `committed` |
| O recibo gravado antes é julgado de novo? | Sim. Com a fonte trocada nesse instante, o pedido é recusado, e a resposta diz que algo foi gravado |
| `--` passa pelo leitor de argumentos? | Passa, se não for negado antes. Daí a E3A-02 |
| O modelo com a gravação intermediária | 25.780 estados, sem violação. Oito guardas retiradas, cada uma acusada pela propriedade dela. Continuar sem julgar de novo quebra `NoClosed`. As 15 perguntas levam 26 s |

**Não provado:** o lado de software (`dev.follow` na mediação, `associate`, `reconcile`), os comandos com opções e a intercalação de dois atores com a gravação intermediária.

## 4. Classes

A tabela do código tem exatamente estas linhas. Vale o [§6.2](especificacao.md#62-classe-de-cada-comando).

| Classe | Ações na entrada | Journal |
| --- | --- | --- |
| Consulta | `status`, `doctor`, `check`, `context`, `plan`, `step`, `reconcile --dry-run`, `domain list` e `show`, `profile list` e `show`, `model verify`, `operation show` | Cópia só de leitura |
| Registro local, sem operação | `next`, `operation register` | O de hoje |
| Registro local, com operação | `operation track`, `operation associate`, `reconcile` | O de hoje, com a revisão julgada |
| Sensível | `dispatch`, `operation close`, `operation recover` | Não é aberto |

`reconcile --dry-run` é outra ação, com nome próprio na política. Ela e `operation show` recebem uma operação e passam pelo passo 5 do §5, mas não pela máquina: são consultas. `step` não tem `--live` nem `--confirm`. `demo` não é oferecido.

## 5. O caminho de um pedido

| Ordem | Pergunta | Se não |
| --- | --- | --- |
| 1 | Os argumentos são de um comando da entrada? | `UsageError`, código 1, antes de ler o perfil |
| 2 | A ação tem classe? | `UNKNOWN_ACTION` |
| 3 | Ela é de um papel? | `HUMAN_ONLY`, com o comando para a pessoa |
| 4 | O papel existe e tem a ação? | `NOT_OF_ROLE` |
| 5 | Há operação: ela é deste domínio e perfil? | `UNKNOWN_OPERATION` |
| 6 | É registro com operação: o runtime diz a máquina e os fatos? | `NOT_MEDIATED` |
| 7 | É registro com operação: a máquina admite? | `NOT_ADMITTED`, com `unmet`; ou `STATE_UNKNOWN`, com `missing` |
| 8 | A política permite? | As razões dela; ou `POLICY_UNAVAILABLE` |
| 9 | A gravação achou a revisão julgada? | Volta ao 7, observando de novo, uma vez; depois, `CHANGED_MEANWHILE` |

**Entrada da política:** `action.name` é `role.` e a ação, com ponto no lugar do espaço (`role.operation.track`, `role.reconcile.dry-run`). Os fatos são `role`, `kind`, `agent` (`expected`, `another` ou nulo) e `operation` (se há uma a julgar pela máquina; falso nas consultas). Com ela, também `admitted`, `state`, `revision`, `machine` e `digest`.

**Resposta:** um JSON, sempre com `action`, `role` e `status`.

| `status` | Código | Traz |
| --- | --- | --- |
| `done` | 0 | `agent` (`unknown` se não se sabe) e `result`, igual ao que a CLI daria, salvo o recorte da D-E3A-9. Num registro com operação: `transition`, `machine`, `digest` e `revision`. Numa consulta: `journal`, com `exists` e `available` |
| `refused` | 2 | `reasons` e, se houver, `state`, `unmet`, `missing`, `machine`, `digest`, `command`. `prepared: true` se algo já foi gravado (D-E3A-6) |
| `error` | 1 | O de hoje |

Nas consultas, o código de `doctor` e de `model verify` continua o da CLI. Um resultado `denied` de `check` sai com 2, como hoje.

## 6. Requisitos

| ID | Exigido | CO |
| --- | --- | --- |
| E3A-01 | `sawe.role` tem a entrada e a mediação do §5. Não importa `sawe_dev`, `sawe_orca` nem nome de host, e não entra na superfície pública | 06, 10 |
| E3A-02 | A entrada tem a sua lista de comandos e opções. Recusa `--live`, `--confirm`, `--authorization`, `--config`, `--config-dir`, `--state-dir`, `--` e abreviações, também na forma `--opção=valor`. O erro não repete o que foi escrito. Um teste falha se uma opção nova da CLI entrar sem decisão | 04, 06 |
| E3A-03 | As classes do §4 são código. Todo comando da CLI tem uma classe ou está na lista dos não oferecidos, com teste. Uma ação sensível é recusada antes de ler perfil, política ou journal, mesmo listada no papel. O comando mostrado à pessoa é um modelo com nomes de campos, sem o texto recebido | 04, 05 |
| E3A-04 | Nenhuma consulta cria o journal nem muda o que está gravado nele. Provado com cada consulta, com e sem journal | 04, 05 |
| E3A-05 | Uma consulta que depende de um journal que existe e não pôde ser lido é erro. Nunca responde como se ele estivesse vazio. `context`, `plan` e `step`, que já dizem isso na resposta, e `doctor`, que o confere, ficam como estão | 05 |
| E3A-06 | A máquina e a política recebem o mesmo estado, os mesmos fatos e a mesma revisão, observados no pedido. Nada é guardado entre pedidos, e a política é lida de novo a cada julgamento. Uma resposta incoerente dela é `POLICY_UNAVAILABLE`. A observação lê uma cópia nova do journal, e ele só é aberto para escrita depois que a máquina e a política permitem | 03, 07 |
| E3A-07 | `track`, `associate` e `reconcile` aceitam a revisão esperada, como parâmetro opcional. Com ela, não tentam de novo por conta própria, e qualquer diferença é `StaleError`. Sem ela, nada muda para a CLI | 07 |
| E3A-08 | A gravação intermediária segue a D-E3A-6. Vale para o recibo no exemplo documental e para a associação da PR em software | 07 |
| E3A-09 | Uma mudança leva a um novo julgamento; a segunda, a `CHANGED_MEANWHILE`. Nenhum pedido julga mais de três vezes | 07 |
| E3A-10 | O runtime diz a máquina e os fatos de uma operação por um protocolo separado de `Runtime`. Um runtime que não o tem continua válido, e recebe `NOT_MEDIATED` | 10 |
| E3A-11 | Em software, os fatos de `dev.follow` saem de uma função só, usada por `guided_operations` e pela mediação. `OrcaRuntime` responde à mediação e continua sem `supports_guided`. A saída de `step` não muda. Um fato que a ação não usa não é buscado | 03, 08 |
| E3A-12 | `associate` é admitido em todo estado que não é terminal, e recusado nos terminais | 03 |
| E3A-13 | O exemplo documental segue a D-E3A-5: ele tem casos `admitted`, `refused` e `unknown` próprios, pela entrada, e não só pelo método. Um registro ausente ou ilegível e uma fonte ausente são desconhecidos | 10 |
| E3A-14 | `role.rego` no exemplo documental e no domínio do piloto dos testes. Recusa ação que não conhece, papel que não conhece, registro sem `admitted` quando há operação e registro de outro agente. Tem testes de OPA | 02, 03 |
| E3A-15 | A identidade observada é dada pelo host, por função. Sem ela, é desconhecida: o registro local segue, e a resposta diz `unknown`. `another` não grava. Nenhuma fonte real entra neste lote | 01 |
| E3A-16 | `next` e `register` não têm operação a julgar, e a política recebe `operation: false`. `register` lê o arquivo de autorização padrão, como hoje, e nenhum argumento o troca | 03 |
| E3A-17 | A mediação não grava recusa, papel nem resposta da máquina ou da política no journal. Um texto de outro programa aparece só na resposta, pela regra da D-120-12 | 08 |
| E3A-18 | `tests/formal/Mediation.tla`, escrito à mão a partir do §4 da SEP e da D-E3A-6, entra no job `formal`, com as propriedades, o modelo sem cada guarda, as testemunhas e os dois intervalos declarados | 06, 07 |
| E3A-19 | Dois atores no mesmo arquivo, em todas as ordens de `interleave`, também com a gravação intermediária: cada gravação está sobre a revisão julgada | 07 |
| E3A-20 | A CLI, os perfis, `domain.json`, o journal, a superfície pública e o PDDL golden não mudam. As políticas de efeito e `coordinator-sawe.json` também não | 09 |
| E3A-21 | `current.md` descreve a entrada, diz que ela ainda não tem comando instalado e traz a lista do [§6.5](especificacao.md#65-o-que-é-mediado-e-o-que-não-é) | 06 |
| E3A-22 | O recorte da D-E3A-9, com um journal de dois perfis e dois domínios: nem `status`, nem `operation show`, nem `reconcile --dry-run` mostra uma operação de outro, e `pending_elsewhere` diz quantas há | 02, 04 |

**Cenários do [§6.6](especificacao.md#66-cenários):** 1 a 8, 9, 11, 12, 15 e 17 têm teste neste lote. O 10 e o 13 são os testes de hoje, refeitos sem mudar o código. O 14 é do E4, e o 16, do E3b.

## 7. Mutações

Uma por vez, desfazendo cada uma.

| # | Mutação | Requisito |
| --- | --- | --- |
| 1 | A resposta da máquina é ignorada; desconhecido vira admitido | 06 |
| 2 | A política é ignorada; um erro dela vira permissão; a decisão é guardada para o segundo julgamento | 06 |
| 3 | Uma gravação sem a revisão, em cada um dos três comandos | 07 |
| 4 | Sem novo julgamento; sem limite de repetição | 09 |
| 5 | Depois da gravação intermediária, continua sem julgar de novo; a resposta não diz que gravou | 08 |
| 6 | Ação sensível aceita porque o papel a lista | 03 |
| 7 | Papel desconhecido aceito; `another` aceito; desconhecido dito como `expected` | 14, 15 |
| 8 | `next` ou `track` como consulta | 03, 04 |
| 9 | Uma consulta com o journal de escrita; um journal ilegível respondido como vazio | 04, 05 |
| 10 | Cada opção proibida aceita; `--` aceito; o erro repete o argumento | 02 |
| 11 | `reconcile`, `reconcile --dry-run` ou `operation show` alcança outra operação ou outro perfil; `status` lista a de outro perfil ou não diz quantas omitiu | 07, 22 |
| 12 | Nos documentos: registro ilegível vira `open`; fonte ausente vira `true`; cada guarda retirada | 13 |
| 13 | A mediação usa a máquina de `step` no exemplo documental | 13 |
| 14 | Texto externo com marcador gravado | 17 |
| 15 | Cada guarda do modelo retirada | 18 |

## 8. Gates

Os do `AGENTS.md` e do [§9 da especificação](especificacao.md#9-gates). O job `formal` passa a rodar também o teste do modelo da mediação.

| Medida | Orçamento |
| --- | --- |
| Mediação de um registro local, com OPA em processo e sem rede | 100 ms |
| Modelo da mediação no job `formal` | 45 s a mais |
| Testes novos na suíte | 10 s |

## 9. Quando começar e quando parar

**Começar** só com este documento em `main` e com a [#145](https://github.com/A11yDevs/sawe/pull/145) mesclada ou fechada: as duas mudam `track` em `src/sawe_orca/runtime.py`.

**Parar e reportar** se:

- um comando precisar de mais de uma gravação intermediária por pedido;
- a mediação exigir mudar o formato do journal, `domain.json`, o perfil ou a superfície pública;
- a saída de `step` mudar em algum caso;
- uma ação em uso hoje pelo Coordinator não couber em nenhuma classe.

**Fora do lote:** o comando instalado, o papel no perfil, as regras do OpenCode, o host de teste sem suporte, os comandos do Orca, `worker permissions`, a T4, a M-4 e a M-5.

**Migração:** nenhum dado muda. **Volta:** desfazer a PR.
