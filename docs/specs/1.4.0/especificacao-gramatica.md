# E1-d: uma só gramática

**Estado:** em `main`. O mantenedor pediu a etapa em 31/12/2026, depois do merge da [#193](https://github.com/A11yDevs/sawe/pull/193). As decisões D-UG abaixo foram ratificadas em 31/12/2026, no merge da [#195](https://github.com/A11yDevs/sawe/pull/195), que as implementa. A especificação e o código estão na mesma PR, sem prompt separado, porque quem especificou também implementou. **Base:** `main@db1383d`.

## 1. O problema

Desde a 1.3.0 a `sawe` tem duas gramáticas: os comandos da 1.x (`sawe next …`) e os nomes com versão (`sawe … workflow.next@1 '{…}'`). A [SEP-0006](../../architecture/sep/sep-0006-delimitacao-de-responsabilidade.md) (D-SEP6-05) manda ficar com a segunda, sem alias, adaptador ou implementação dupla.

Só retirar os comandos deixaria um buraco. Por nome, uma configuração recusada responde um código sem texto, como `REQUEST_FAILED`: o motivo aparecia só nos comandos ([E1-c, §6.1](especificacao-corte.md#61-o-que-a-implementação-mostrou)). E `host.doctor@1` precisa de um perfil válido, que pode ser justamente o que está errado. Quem sobe da 1.3.0, com a configuração antiga, não teria como saber o que mudar.

## 2. Decisões

| ID | Decisão |
| --- | --- |
| D-UG-1 | **Uma só forma.** `sawe [--profile] [--consumer] [--mode] NOME@VERSÃO [JSON]`. Saem o parser de comandos (`sawe.cli`) e todos os comandos que restavam. Não há alias nem período de transição |
| D-UG-2 | **Comando antigo é erro de uso:** código `1`, stdout vazio e, no stderr, que os comandos saíram e a forma que vale. Nada é lido, gravado ou executado. Isso encerra a D-SP-2, que punha um JSON `UsageError` no stdout: quem lê a resposta como JSON falha logo, em vez de tomar o erro por resposta |
| D-UG-3 | **`--config-dir` e `--state-dir` saem.** As pastas são as do XDG, ou as que o host passa em Python. Por nome, elas já não valiam |
| D-UG-4 | **`host.diagnose@1`, nova e neutra:** diz qual definição de domínio, perfil ou journal é recusado, e o que mudar. Não precisa de perfil, não chama programa e não escreve. `ok`, ou `blocked` com `CHECK_FAILED` e as checagens em `details`. As fichas da C3a diziam que `host.doctor@1`, `profile.list@1` e `domain.list@1` não são neutras porque contam o que a instalação tem. Elas continuam assim. Esta é a exceção, e a razão é o modelo da SEP-0006: um operador, local, que já pode ler esses arquivos. O texto mostrado é o que o SAWE escreveu sobre a configuração |
| D-UG-5 | **Sem substituto:** `sawe demo`, com `sawe.engine.Engine` e `Capability`, que só ele usava; `document inspect` (a D-CE-10 e a D-CE-14 os mantinham); as `extensions` de um host, que só serviam a comandos; e `context --dispatch`, que olhava um despacho não registrado. Por nome ele nunca foi oferecido, porque distinguiria um despacho de outro perfil de um que ninguém registrou |
| D-UG-6 | **`surface-2`** diz o que cada nome recebe e exige em `ok`, as opções e os códigos de saída. Os testes a comparam com o que os dois domínios respondem de si, e a wheel também. É um retrato que acusa mudança sem aviso, **e não uma promessa de estabilidade**. A da 1.x termina na 1.3.0, e `surface-1.json` fica como registro |
| D-UG-7 | **Uma operação por vez.** `status` e `reconcile` de todos os perfis não têm equivalente: por nome, só se vê e se concilia o que é do perfil. A lista de workers do Orca, que `sawe status` mostrava, sai também: `workflow.status@1` responde do journal, sem perguntar nada ao Orca, e a lacuna `global_capacity` não aponta consulta alguma |

## 3. O que muda para quem usa

A [tabela de comando para nome](../../architecture/current.md#o-que-saiu-na-1-4-0) está em `current.md`; a skill e o README ensinam só os nomes. Regra de permissão ou script que escreva um comando tem de mudar antes. O journal e o formato da configuração não mudam nesta etapa.

O painel da E2 não é afetado: `host.whoami@1`, `host.doctor@1`, `workflow.context@1`, `workflow.status@1` e `workflow.operation@1` recebem e respondem os mesmos campos. Muda um texto dentro de `workflow.context@1`: uma lacuna que citava um comando, como `operation track`, cita o nome, `workflow.track@1`, e `global_capacity` deixa de ter `needs`.

## 4. Requisitos

| ID | Requisito |
| --- | --- |
| UG-01 | Cada comando antigo, com ou sem opções, é erro de uso nos dois hosts: código `1`, stdout vazio, ajuda no stderr, nenhum arquivo novo e nenhum programa chamado. Não resta parser de comandos |
| UG-02 | `--help` responde sem perfil, e com perfil e consumidor lista o que ele pode pedir |
| UG-03 | `host.diagnose@1` responde sem perfil, sem chamar programa e sem escrever |
| UG-04 | Cada configuração que a E1-c recusa aparece em `host.diagnose@1` com o que mudar, nos dois domínios. Um arquivo ilegível, ou com uma parte de outro tipo, é uma checagem falha, e não uma falha da consulta; o mesmo vale para as regras CLIPS (R195-01) |
| UG-05 | Os nomes, as entradas, as saídas exigidas, as opções e os códigos são os de `surface-2.json`, nos dois domínios e sem perfil; a página é gerada dele |
| UG-06 | O `Protocol` `Runtime` declara tudo o que o núcleo pede, e nada de comando |
| UG-07 | Nenhum texto instalado ou ensinado manda escrever um comando que não existe, e o que uma lacuna pede é um nome que existe |
| UG-08 | A wheel instalada responde o mesmo, também sem o módulo `sawe.cli` |

## 5. Oráculo

| Caso | Resultado |
| --- | --- |
| `sawe status`, `sawe --profile p next a/b#1`, `sawe` sem nada | Código `1`, stdout vazio |
| `sawe --config-dir . host.whoami@1 '{}'` | O mesmo |
| `host.diagnose@1`, sem configuração | `blocked`, com a pasta em que procurou |
| O mesmo, com perfil que tem `operations.contracts`, `permission_sets`, `roles.*.actions`, `approved`, checagem retirada ou capacidade retirada | `blocked`; a checagem daquele perfil diz o que tirar, e a dos outros continua `ok` |
| `domain.json` versão 1, JSON pela metade, bytes que não são UTF-8, journal que não é um | `blocked`, cada um na sua checagem |
| Perfil de domínio que este host não serve | `ok`, com `runtime: null` |
| Perfil com `operations`, `lifecycle` ou `report_stages` de outro tipo, ou com algo que o runtime não previu | `blocked`, só na checagem daquele perfil |
| `workflow.status@1` | Nenhum programa além do `opa` é chamado |
| Pedido por nome com o perfil recusado | Um código, sem o texto |
| Journals da 0.9.0, 1.1.0 e 1.3.0 | Lidos como quem os escreveu os lia, sem mudar um byte |

## 6. Mutações focais

Cada uma tem de derrubar um teste: responder JSON no stdout num erro de uso; aceitar uma palavra sem `@`; ignorar `--config-dir` em silêncio; exigir perfil em `host.diagnose@1`; deixar de chamar `check_profile`; fazer um arquivo ilegível, um perfil malformado ou uma falha das regras derrubar o diagnóstico; perguntar ao Orca em `workflow.status@1`; tirar um campo exigido de uma saída; oferecer um nome fora da `surface-2`; citar um comando numa lacuna.

## 7. Limites

- `why_withheld: true` diz que há uma razão que não pode ser mostrada, e nada mais na `sawe` a mostra.
- `host.diagnose@1` julga o arquivo, e não o mundo: não sabe se o repositório existe ou se o `gh` está autenticado. Isso é de `host.doctor@1`.
- Os métodos do runtime podem ser chamados em Python sem mediação. É uma biblioteca, e nunca foi fronteira de segurança.
- Operação pendente de um perfil que não existe mais não é vista por nome. O [corte](plano.md#6-o-corte-na-sua-máquina) manda resolvê-la antes, com a 1.3.0.

## 8. Fora

O painel (E2); candidata, caso real, notas da release e o corte na máquina do mantenedor (E3); uma promessa nova de estabilidade; pedidos em lote.
