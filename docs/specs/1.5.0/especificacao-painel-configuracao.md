# P1: configuração, diagnóstico e associação no painel

**Estado:** em `main`. A P1-a e a P1-c ([#11](https://github.com/A11yDevs/sawe-orca-plugin/pull/11)) no painel, e a P1-b ([#209](https://github.com/A11yDevs/sawe/pull/209)) no SAWE. Os merges ratificaram as D-P1. Falta o aceite no Orca, que se faz junto com o da P2. O mantenedor retomou o desenvolvimento do painel em 01/01/2027. **Base:** painel 0.1.0 (`A11yDevs/sawe-orca-plugin`) e `main` do SAWE em `fb2237a`. **Anexo:** [prompt da P1-a](prompt-painel-configuracao.md). Vale a [especificação da 1.4.0](../1.4.0/especificacao-painel.md), com o que este texto muda.

## 1. O problema

O painel 0.1.0 funciona, mas exige que a pessoa saiba o que ele não diz:

- **O nome do perfil.** Um workspace novo pede um nome, e o painel não mostra quais existem.
- **O que está errado antes de haver um perfil.** O diagnóstico só existe depois da associação, porque `host.doctor@1` pede perfil.
- **Que trabalho é o deste workspace.** No [caso real](plano.md#8-o-que-o-caso-real-da-140-já-mostrou), ao passar do workspace do coordenador para o do worker, o painel pareceu ter perdido o acompanhamento.
- **Os códigos em inglês,** como `not_proven` e os nomes dos eventos.

### O que o contrato de hoje já dá

Conferido com a `sawe` de `main`, em pasta temporária, e nas respostas gravadas do painel.

| Pergunta | Resposta |
| --- | --- |
| Que perfis existem, e qual está errado? | `host.diagnose@1`, sem perfil: uma verificação `profile:NOME` para cada um, com `ok` e, na falha, `detail`. Não chama outro programa |
| Falta `opa`? O journal é de outro formato? | A mesma consulta: `opa` e `journal`, este com o caminho |
| O journal existe? | **Ela não diz.** Responde `ok: true` também quando não há nenhum |
| Que versão da `sawe` respondeu? | **Nenhuma consulta diz** |
| Que trabalho pendente está neste workspace? | `workflow.status@1` traz, em cada operação do Orca que escreve, `resource: "orca/worktree/MÁQUINA:CAMINHO"`, e `target`. Uma que só lê, como uma revisão, vem com `resource: null`. Nenhum dos dois campos está na [superfície pública](../../architecture/public-surface.md) |
| Quanto custa? | `workflow.status@1` lê só o journal: não pergunta ao GitHub nem ao Orca |

## 2. Lotes

| Lote | Onde | O que | Depende de |
| --- | --- | --- | --- |
| **P1-a** | Painel | Diagnóstico sem perfil, procura da `sawe`, escolha do trabalho, tradução dos códigos | **Em `main`** desde 01/01/2027, pela [PR 10 do painel](https://github.com/A11yDevs/sawe-orca-plugin/pull/10) |
| **P1-b** | SAWE | Três acréscimos ao contrato (D-P1-9) | Em `main`, pela [#209](https://github.com/A11yDevs/sawe/pull/209) ([prompt](prompt-diagnostico-sawe.md)) |
| **P1-c** | Painel | Sugestão pelo lugar da operação | Em `main`, pela [#11](https://github.com/A11yDevs/sawe-orca-plugin/pull/11) ([prompt](prompt-painel-lugar.md)) |

O painel da P1 funciona com a `sawe` 1.4.0. O que a P1-b acrescenta aparece quando vem; sem ele, o painel diz que não sabe.

## 3. Decisões

| ID | Decisão |
| --- | --- |
| D-P1-1 | **Uma sexta consulta: `host.diagnose@1`,** sem `--profile`. É a única sem perfil. As outras continuam a exigi-lo. Muda a D-PN-4 |
| D-P1-2 | **O diagnóstico está sempre à mão,** com ou sem associação. Sem perfil, usa `host.diagnose@1`. Com perfil, também `host.doctor@1`. Ele só informa: não corrige, não instala e não escreve |
| D-P1-3 | **A `sawe` é procurada também em `~/.local/bin`,** que é onde o instalador a liga quando não pode usar as outras pastas. Com o caminho vazio, vale a primeira encontrada. O diagnóstico mostra o caminho em uso e, se houver outra instalação diferente pelo caminho real, diz que ela existe. Nada é executado para descobrir |
| D-P1-4 | **Quem monta as opções é o worker.** A página pede "opções" e não diz perfil nem consulta. O worker lê `host.diagnose@1`, e pergunta `workflow.status@1` a cada perfil válido, em ordem alfabética, um por vez, até 8 perfis e 60 segundos no total. O que não foi perguntado, ou foi recusado, é dito, com o nome do perfil e o código. Muda o E-05 |
| D-P1-5 | **As opções, nesta ordem:** operação pendente neste mesmo lugar (P1-c); trabalhos associados em outros workspaces, com o nome do workspace; outros trabalhos pendentes, com o perfil; escolher só o perfil; digitar. Um clique associa perfil e trabalho. Um trabalho aparece uma vez, na primeira posição em que couber |
| D-P1-6 | **Nada se associa sozinho,** nem com uma opção só. Uma associação confirmada não muda sem um clique. Branch, título e número nunca geram sugestão |
| D-P1-7 | **Os trabalhos de outros workspaces saem das associações que já estão guardadas.** O worker percorre `workspace.list` e lê a de cada um, até 50. Não há lista nova em disco. A de um workspace que não existe mais, ou que está em outra máquina, não é oferecida |
| D-P1-8 | **O painel diz sempre de que workspace fala,** com o nome que o Orca dá, também no título das opções: "Trabalho do workspace NOME". Com duas janelas, o Orca informa às duas o mesmo workspace, que pode ser o da outra, e o painel não tem como saber. O nome é o que evita associar o trabalho ao workspace errado. Sem associação, diz: "Este workspace ainda não tem um trabalho. Os outros continuam guardados." |
| D-P1-9 | **O SAWE ganha três coisas, sem nome novo:** em `host.diagnose@1`, `version` com a versão do pacote, e `present` na verificação `journal`. Se o journal não pode ser lido, ou não se sabe se existe, falha só essa verificação, com `ok: false`, `path` e `detail`, e as outras continuam; `present` não vem quando não se sabe. E a superfície pública passa a garantir `pending[].target` (texto) e `pending[].resource` (texto ou `null`) em `workflow.status@1`, que já vêm hoje. Campos a mais não quebram quem consome |
| D-P1-10 | **Todo código que o SAWE declara tem tradução,** e um teste compara as duas listas. Um código novo aparece como veio, e faz o teste falhar na próxima troca do commit fixo do SAWE. Muda a D-PN-10 só em ser conferida |
| D-P1-11 | **O texto de `detail` é citação:** vem em inglês, pode ter um caminho, e aparece como texto, só na tela de quem usa a máquina |

**Por que o painel não pergunta o perfil a cada workspace:** quase sempre há um trabalho pendente ou já associado, e um clique basta. **Por que não guardar uma lista de trabalhos:** seria outro estado a manter certo; as associações já dizem o mesmo.

## 4. Diagnóstico: o que distinguir

Cada linha é um teste. As que são de configuração aparecem todas juntas, e não só a primeira.

| # | O que se sabe | O que o painel diz |
| --- | --- | --- |
| DG-01 | Nenhuma `sawe` nas pastas procuradas | Quais pastas procurou, e como informar o caminho |
| DG-02 | Caminho informado que não existe ou não é executável | Que é o caminho informado que está errado. Não usa outra no lugar |
| DG-03 | Mais de uma instalação | Qual está em uso, e onde está a outra |
| DG-04 | Resposta fora do contrato | Pode ser anterior à 1.4.0 ou outro programa; mostra o caminho |
| DG-05 | `version` ausente | "Versão não informada: é anterior à 1.5.0" |
| DG-06 | `config-dir` com `ok: false` | Não há configuração nesta pasta, e sugere `sawe-setup` |
| DG-07 | Configuração sem nenhum perfil | O mesmo, com `sawe-setup --repository DONO/REPO` |
| DG-08 | Perfil ou domínio com `ok: false` | O nome e a citação do `detail`. Os outros perfis continuam à escolha |
| DG-09 | Perfil válido que não reconhece `panel` | O nome do perfil e o que acrescentar |
| DG-10 | `opa` com `ok: false` | Falta o `opa` nas pastas informadas; sem ele, nenhum trabalho pode ser consultado |
| DG-11 | Journal com `present: false` | "Não há journal em CAMINHO. Confira se a pasta de estado é a de quem coordena." |
| DG-12 | Journal presente, sem operação pendente | "Há journal em CAMINHO, e nenhuma operação pendente deste perfil" |
| DG-13 | Journal sem `present` na resposta | "Esta versão da sawe não diz se o journal existe" |
| DG-14 | Journal com `ok: false` | Que o journal em CAMINHO não pode ser lido, com a citação, que diz o motivo: outro formato, ou falta de acesso. Até a P1-c, o painel diz só "de outro formato" |
| DG-15 | Pastas-base relativas | O texto de hoje |
| DG-16 | Workspace em outra máquina, ou máquina desconhecida | O de hoje. O diagnóstico desta máquina continua disponível, e diz que é dela |
| DG-17 | `gh-auth`, `orca` ou `orca-workers` com `ok: false` | O de hoje, e só com perfil |

**O que nenhuma linha afirma:** que o journal é o do coordenador. O painel mostra o caminho; quem confere é a pessoa.

## 5. Requisitos

| ID | Requisito |
| --- | --- |
| P1-01 | DG-01 a DG-17 |
| P1-02 | Em uma instalação nova feita com `sawe-setup`, a pessoa associa o primeiro workspace sem digitar o perfil |
| P1-03 | Coordenador, worker e volta: com o primeiro associado, o segundo diz o que a D-P1-8 pede e oferece o trabalho do primeiro; um clique associa; ao voltar, o primeiro está como antes |
| P1-04 | As associações feitas com a 0.1.0 continuam valendo, sem conversão, e aparecem como opções |
| P1-05 | Um perfil que recusa, demora ou responde errado não impede as opções dos outros. O painel diz "perguntei a N de M perfis" se faltou algum, e então nunca diz que não há trabalho pendente |
| P1-06 | O mesmo trabalho em dois perfis são duas opções, cada uma com o seu perfil |
| P1-07 | Trocar de workspace, de preferência ou fechar o painel cancela as opções em andamento. As de um contexto nunca aparecem em outro, também em A → B → A. Continua uma consulta por vez em cada workspace |
| P1-08 | Um clique em uma opção leva a geração em que ela foi mostrada. Se o contexto mudou, nada é gravado |
| P1-09 | A página não pode pedir perfil, caminho ou consulta ao worker. Um pedido com campo a mais é recusado |
| P1-10 | Com contexto lido, o título da issue ou da PR, a branch e os worktrees aparecem para a pessoa reconhecer o trabalho. O título é citação |
| P1-11 | A CI extrai do commit fixo do SAWE os `why` que ele declara (`sawe.context.REASONS` e os do domínio de software) e os tipos de evento do journal, e falha com a lista dos que não têm tradução. O SAWE não exporta os tipos de evento: o teste os tira do código de `sawe/journal.py`, pelo terceiro argumento de cada `_event`, com `STATES` no lugar do estado variável. Uma chamada de forma desconhecida faz o teste falhar, para nenhum tipo ficar de fora em silêncio. Nada disso roda no painel |
| P1-12 | Teclado, foco, leitor de tela, contraste e 200%, como na PN-08 e na PN-09, também na lista de opções |
| P1-13 | O README e o texto de ajuda dizem que o agente que coordena deve chamar `host.whoami@1` ao começar. O painel não vê as permissões da plataforma dele, e diz isso |
| P1-14 | PN-01 a PN-15 continuam valendo, salvo o que a D-P1-1 e a D-P1-4 mudam |
| P1-15 | **P1-b:** os três acréscimos, com o `host.diagnose@1` sem criar journal nem pasta; sem acesso à pasta de estado ou ao arquivo, só a verificação `journal` falha; a resposta da 1.4.0 continua válida no tipo; as tabelas da superfície pública dizem os campos. Um caminho que não serve não é um journal ausente (R209-01): outra coisa no lugar do arquivo ou da pasta, ou um link quebrado que impede criá-lo, é `ok: false` e `present: false` |
| P1-17 | O nome do workspace está no cabeçalho, no título das opções e no formulário, e muda junto com o contexto. O README e a ajuda do painel dizem que, com mais de uma janela do Orca, o painel pode mostrar o workspace de outra, e que o nome mostrado é o que vale |

**P1-c, depois da P1-a:**

| ID | Requisito |
| --- | --- |
| P1-16 | Uma operação pendente cujo `resource` é `orca/worktree/` com a mesma máquina e o mesmo caminho deste workspace vira a primeira opção: "Há uma operação pendente neste lugar". A máquina vem codificada como em URL; `local` e ausente são a mesma. A comparação é exata, sem normalizar o caminho. Duas operações do mesmo trabalho são uma opção; de trabalhos diferentes, são duas |
| P1-18 | O texto da DG-14 não afirma que o journal é de outro formato: diz que não pode ser lido, e cita o motivo. Vale no diagnóstico e nas opções |
| P1-19 | Com um perfil associado, se `host.doctor@1` não foi consultada porque `host.diagnose@1` falhou ou acusou falta do `opa`, o painel diz que o `gh` e o Orca não foram verificados |

**Mutações.** Cada uma derruba um teste: associar sozinho com uma opção só; sugerir pela branch; esconder que um perfil não foi perguntado; dizer "nenhuma operação pendente" com um perfil recusado; aceitar um perfil vindo da página; passar `--profile` a `host.diagnose@1`, ou chamar outra consulta sem ele; usar outra `sawe` quando o caminho informado está errado; tratar `present` ausente como journal presente; mostrar `detail` como HTML; oferecer o trabalho de um workspace em outra máquina; gravar a escolha de uma geração antiga; juntar o mesmo trabalho de dois perfis; tirar a tradução de um código declarado; tirar o nome do workspace das opções.

## 6. Aceite no Orca

Com autorização do mantenedor, e em pastas de teste, separadas das reais, com a combinação de versões anotada como na [1.4.0](../1.4.0/especificacao-painel.md#7-aceite-no-orca):

1. Instalação nova: abrir o painel, ver o diagnóstico e associar sem digitar o perfil.
2. Instalação que já usava a 0.1.0: as associações continuam.
3. Coordenador, worker e volta (P1-03).
4. Um perfil quebrado de propósito em uma pasta de teste: os outros continuam.
5. Teclado, VoiceOver, 200% e os dois temas.

## 7. Fora

Acompanhar duas janelas em separado, que o Orca 1.4.326 não permite; corrigir a configuração pelo painel; criar perfil; associar pela branch; workspace remoto; vários trabalhos à vista ([P2](especificacao-painel-atualizacao.md)); plano e evidências (P4); copiar texto e abrir endereço (P4).

## 8. O que não está provado

- Que o caminho que o SAWE registra, tirado do worker do Orca, é o de `workspace.list`. A prova comparou a lista do plugin com a da CLI, e não com um registro. O aceite confere com uma operação de verdade.
- Um workspace em outra máquina: nenhum existia na rodada.
- Que 60 segundos bastam para 8 perfis no Mac do mantenedor. O painel diz quantos perguntou.
- Uma revisão pendente, que só lê, não diz o lugar dela: aparece entre os outros trabalhos pendentes, e não como "neste lugar".
