# E2: o painel do Orca

**Estado:** a E2 passou a ser obrigatória na 1.4.0 por pedido do mantenedor em 31/12/2026, para que o piloto seja mais útil e ergonômico. As decisões D-PN foram ratificadas no merge da [#194](https://github.com/A11yDevs/sawe/pull/194). **O lote E2-a foi autorizado em 31/12/2026;** os outros, não. **Base:** `main@db1383d`. **Anexo:** [prompt](prompt-painel.md). A prova da API do Orca está em [plugin-orca.md](plugin-orca.md); onde o recorte dela (§3) divergir daqui, vale este texto.

## 1. O problema

Quem acompanha um trabalho no Orca precisa sair do workspace, montar um comando com perfil, consumidor e JSON, e ler a resposta crua. No [caso real](piloto.md) isso se repete em cada momento do ciclo. O painel mostra a mesma resposta ao lado do trabalho.

**Obrigatório é ter o painel pronto e usado no piloto para a release sair.** Usar o SAWE continua sem exigir o Orca nem o painel: a CLI, a skill e qualquer cliente fazem as mesmas consultas (D-SEP6-03).

### Cabe na SEP-0006?

Cabe. O painel é um cliente que consulta e apresenta ([SEP-0006, §2](../../architecture/sep/sep-0006-delimitacao-de-responsabilidade.md#2-quem-faz-o-quê)): não registra, não despacha, não publica e não decide. O SAWE não importa nada dele. O que muda na SEP é só a saída que permitia lançar sem ele.

### O que se conferiu

O contrato de `main` foi chamado com um ambiente limpo: no exemplo documental, por um processo Node, com lista de argumentos; no domínio de software, pela `sawe` instalada, sem `gh` e sem `orca`, e em teste com os dois simulados. Nenhum Orca foi aberto, e nada foi registrado em um journal real.

| Pergunta | Resultado |
| --- | --- |
| O consumidor `panel` é reconhecido e recebe um contexto? | Sim, nos dois domínios. No documental, `workflow.next@1` com `--mode execute` responde `UNKNOWN_CAPABILITY`, e nenhuma pasta de estado é criada |
| Basta saber o caminho da `sawe`, como diz a P-1? | **Não.** `host.whoami@1` responde bem, mas sem `opa` no `PATH` toda consulta ao trabalho é `POLICY_UNAVAILABLE`. A `sawe` procura `opa`, `gh` e `orca` no `PATH` de quem a chama |
| E se só faltarem `gh` e `orca`? | A resposta é `ok`, com `next_kind: unavailable`, a fonte `unavailable` e `why_withheld: true`. O painel saberia que o GitHub não foi lido, e não por quê |
| Que consulta diz por quê? | `host.doctor@1`: `orca`, `gh-auth` e `orca-workers` com `ok: false`. O consumidor `panel` dos perfis de exemplo **não** a tem hoje |
| Como achar o trabalho deste workspace? | O Orca dá id, branch e caminho, e a `sawe` pede `DONO/REPO#N`. Nada na resposta liga um ao outro com certeza. `workflow.status@1` lista o alvo de cada operação pendente, e serve de sugestão |
| Toda saída da `sawe` é uma resposta do contrato? | **Não.** Um erro de uso sai com código 1 e a saída vazia, com texto só no `stderr`; ou, pela gramática antiga, em outro JSON, sem `protocol` |

**O que a documentação e o código do Orca 1.4.326 dizem,** lidos na tag em 31/12/2026, e ainda não vistos em um Orca aberto:

- O worker recebe uma lista fechada de variáveis. `PATH`, `HOME` e `USER` passam. `GH_TOKEN`, `GITHUB_TOKEN`, `XDG_CONFIG_HOME` e `XDG_STATE_HOME` não: daí o `gh auth login` e as pastas da D-PN-6.
- As preferências declaradas no manifesto (`contributes.settings`) aparecem no Settings do Orca, que as guarda.
- Um pedido do painel ao worker espera 30 s por padrão e 120 s no máximo, e é cancelado se o painel fecha. A resposta tem até 1 MiB; daí o limite de 900 KiB para a saída da `sawe`, no E-03. Um worker pode ser encerrado a qualquer momento, e o que está na memória dele se perde.
- `workspace.changed` diz ao painel quando o workspace em foco muda.

## 2. Decisões

| ID | Decisão |
| --- | --- |
| D-PN-1 | **A E2 é obrigatória na 1.4.0** e vem antes da E3. Se ela não puder terminar, a release espera, ou o mantenedor decide de novo. Não há adiamento automático |
| D-PN-2 | **Repositório próprio,** `A11yDevs/sawe-orca-plugin`, criado pelo mantenedor, com versão, CI e release próprios. Nenhum código do SAWE dentro, e nenhuma dependência do SAWE em relação a ele (D-SEP6-07) |
| D-PN-3 | **JavaScript puro, sem dependência de execução e sem etapa de build.** O que a pessoa aprova no Orca é o que está no commit. Testes com `node --test` |
| D-PN-4 | **Só cinco consultas:** `host.whoami@1`, `host.doctor@1`, `workflow.context@1`, `workflow.status@1` e `workflow.operation@1`, em uma lista fixa no worker. O consumidor é sempre `panel`, e `--mode` nunca é passado. O painel pede "contexto deste alvo", e nunca um comando ou um nome livre. O contexto é pedido com `compact: true` |
| D-PN-5 | **`host.doctor@1` entra na lista do `panel`** nos perfis de `integration/profiles`, no exemplo documental, na skill e no README. É consulta, e é a única que diz qual ferramenta falta. Se o perfil da pessoa não a tiver, o painel funciona e diz como acrescentá-la. Vai em uma PR pequena no SAWE, depois da E1-d, que mexe nos mesmos arquivos |
| D-PN-6 | **Quatro preferências de máquina:** o caminho da `sawe`; as pastas onde ela acha `opa`, `gh` e `orca`; e as pastas-base de configuração e de estado, que o worker passa como `XDG_CONFIG_HOME` e `XDG_STATE_HOME`. **As duas últimas têm de ser as do coordenador.** Vazias, valem `~/.config` e `~/.local/state`, como na `sawe`. São da instalação: ficam no Settings do Orca, e nenhum pedido do painel as traz. O painel mostra sempre as duas pastas em uso. O padrão das pastas é o `PATH` do worker, mais a pasta da `sawe`, `/opt/homebrew/bin` e `/usr/local/bin`. O painel não abre um shell de login, não lê arquivos de configuração do shell e não guarda nem pede credencial |
| D-PN-7 | **A pessoa associa o workspace a um perfil e um trabalho,** uma vez. O painel sugere os alvos pendentes daquele perfil e aceita um digitado. Ele não deduz o alvo pelo nome da branch. A associação fica na preferência local, pelo id do workspace, e não dá autoridade |
| D-PN-8 | **Consulta ao abrir e a pedido.** Abrir com a leitura de mais de 5 minutos, ou sem leitura, consulta de novo. Nada roda em intervalo: em software, cada consulta pergunta ao GitHub e ao Orca. A leitura anterior fica à vista, marcada como velha, enquanto a nova não chega ou se ela falhar |
| D-PN-9 | **A leitura fica só na memória do worker.** Em disco vão as preferências e as associações. O contexto pode ter texto de um repositório privado |
| D-PN-10 | **Português, com o código ao lado.** O painel traduz os códigos que conhece e mostra os outros como vieram. A tradução é apresentação: nenhuma regra do processo é refeita, e o que falta na resposta é dito como desconhecido |
| D-PN-11 | **Workspace remoto não é suportado na primeira versão.** O painel diz isso e não consulta, porque a `sawe` do desktop responderia sobre outra máquina |

## 3. O que a pessoa vê

De cima para baixo, na ordem em que ajuda a decidir:

1. **Trabalho:** alvo, perfil, hora da leitura, e os botões Atualizar e Trocar trabalho.
2. **Próximo passo:** `now.next` e `now.next_kind`. Só `action` é apresentado como recomendação. Os outros dizem o que são: `waiting`, espera; `reconciliation`, alguém precisa resolver uma contradição ou uma dúvida; `pending_stage`, etapa que falta; `terminal`, acabou; `unknown`, não se sabe, como em uma issue ainda sem PR; `unavailable`, não foi lido. Um valor fora desta lista aparece como veio. O que está em `decisions` é decisão de uma pessoa, também quando `next_kind` é `action`, e o painel diz isso.
3. **Impedimentos e achados** em aberto, com a contagem.
4. **Operações:** finalidade, estado gravado, o que o executor diz agora, e `superseded_by`, se houver. Abrir uma chama `workflow.operation@1` e mostra os eventos.
5. **O que não se sabe:** fontes não lidas ou lidas em parte, e lacunas. Com `why_withheld`, diz que há uma razão, e que a resposta não a traz.

O texto de `quote` é de terceiros: aparece como texto, marcado como citação, e nunca como HTML ou link. `reduced` é dito, para ninguém tomar a lista curta por inteira.

## 4. Oráculo dos estados

Cada linha é um teste, com respostas gravadas. A primeira que servir vale.

| # | O que aconteceu | O painel mostra | Consulta ao trabalho |
| --- | --- | --- | --- |
| E-01 | Workspace em outra máquina | Não suportado, e por quê | Não |
| E-02 | Sem caminho da `sawe`, ou o programa não existe | Como informar o caminho | Não |
| E-03 | O tempo acabou, com qualquer saída parcial | Sem resposta a tempo. O processo foi encerrado | — |
| E-04 | A saída passou de 900 KiB, não é JSON do `protocol` 1 ou é de outra capacidade | A `sawe` respondeu algo que não é do contrato; conferir a versão | — |
| E-05 | Workspace sem perfil associado | O pedido do nome do perfil. Nem `whoami` nem `status` são chamados | Não |
| E-06 | `whoami` com `recognized: false` | O código (`UNKNOWN_CONSUMER`, `PROFILE_UNREADABLE`, `CONSUMERS_INVALID`, `ROLE_ACTIONS`…), a pasta de configuração usada, o que mudar no perfil, e a opção de trocar de perfil | Não |
| E-07 | Perfil reconhecido, sem trabalho associado | Escolha do trabalho, com as sugestões de `workflow.status@1` daquele perfil. Se elas falharem, o código, e o campo para digitar continua. Sem sugestões, "nenhuma operação pendente registrada nesta pasta de estado", com a pasta | Não |
| E-08 | `POLICY_UNAVAILABLE` | Falta o `opa` nas pastas informadas, ou a política do domínio | Feita |
| E-09 | `REQUEST_FAILED` | O alvo não é deste perfil, ou a consulta falhou; trocar o trabalho ou o perfil, e ver o diagnóstico | Feita |
| E-10 | Outro erro ou recusa, também um código novo | O código como veio | Feita |
| E-11 | `ok`, com `next_kind: unavailable` | Que fonte não foi lida e, com `host.doctor@1`, que verificação falhou. Nenhuma recomendação | Feita |
| E-12 | `ok`, com qualquer outro `next_kind` e alguma fonte `partial` ou `unavailable` | O contexto, com o aviso junto do próximo passo e, com `host.doctor@1`, que verificação falhou | Feita |
| E-13 | `ok`, sem nenhuma dessas | O contexto | Feita |

**Cada consulta é classificada nesta ordem, e para na primeira que servir:** cancelada ou de uma geração antiga (PN-04), e então descartada; programa ausente; tempo; limite de saída; `protocol` e capacidade; e só então o que a resposta diz. Uma saída cortada pelo tempo nunca é julgada como erro de protocolo. Código de saída diferente de zero não é, sozinho, uma falha: uma recusa também o tem.

**Journal ausente não é journal vazio.** `workflow.context@1` responde com a fonte `journal` lida e `why: "there is no journal yet"`. Em qualquer linha com contexto, o painel diz então "não há journal nesta pasta de estado", com a pasta, junto do próximo passo, e nunca "nenhuma operação". `workflow.status@1` não distingue os dois casos, e por isso a frase do E-07 só fala do que está registrado.

**`host.doctor@1`** tem respostas próprias. Tudo funciona: `ok`, com `result.checks`. Algo falhou: `blocked`, código de saída 1, com `details.checks`. O perfil não a lista para o `panel`: `UNKNOWN_CAPABILITY`, e o painel diz como acrescentá-la. Sem o `opa` ou sem a política do domínio, ela também é negada, com `POLICY_UNAVAILABLE`: a falta do `opa` se sabe por esse código (E-08), e não por uma verificação. Nenhuma das quatro muda a linha do trabalho na tabela.

O E-12 existe porque o Orca não é necessário para calcular o próximo passo: ele pode falhar e a resposta ainda trazer uma ação.

Em qualquer falha, de E-02 a E-04 e de E-08 a E-10, a última leitura válida **do mesmo contexto** continua à vista, marcada como velha, com a hora. O contexto é o conjunto de preferências, perfil, workspace e trabalho. A leitura de outro contexto nunca é reaproveitada. Um erro nunca vira lista vazia nem "nada pendente".

## 5. Requisitos

| ID | Requisito |
| --- | --- |
| PN-01 | Argumentos em lista, sem shell. São recusados, antes de iniciar um processo, um perfil fora de `^[A-Za-z0-9_][A-Za-z0-9_.-]*$` e um alvo ou uma operação vazios, longos demais ou com caractere de controle. Os dois últimos vão dentro do JSON, e por isso não viram opção. A forma `DONO/REPO#N` é do domínio, e quem a julga é a `sawe`: no exemplo documental o alvo é `report` |
| PN-02 | Um pedido do painel com outra capacidade, outro consumidor ou opção a mais é recusado pelo worker |
| PN-03 | Uma consulta por vez em cada workspace. Pedir de novo durante uma não inicia outra |
| PN-04 | Cada consulta leva a **geração** do contexto em que foi feita: um número que só cresce, com um identificador do worker, que muda se ele reiniciar. Mudar uma preferência, o perfil, o workspace ou o trabalho, ou fechar o painel, abre outra geração e cancela as consultas da anterior. Só aparece a resposta da geração vigente. Comparar valores não basta: em A → B → A, a resposta do primeiro A é descartada |
| PN-05 | A geração aberta por uma mudança de contexto começa sem leitura nenhuma. A aberta por fechar e reabrir o painel, no mesmo contexto, pode mostrar a última leitura válida, com a hora dela |
| PN-06 | Um processo que passa do tempo é encerrado, com os filhos dele. O limite sai da medida do lote A |
| PN-07 | As treze linhas do §4, e as quatro respostas de `host.doctor@1` |
| PN-08 | Teclado para tudo; foco visível, que não se perde ao atualizar; títulos e listas de verdade; o fim da consulta anunciado em uma frase curta, sem ler o painel inteiro |
| PN-09 | As cores vêm do Orca e acompanham a troca de tema; contraste de pelo menos 4,5:1 no texto e 3:1 no foco; nada dito só pela cor; legível com zoom de 200% e na menor largura do painel |
| PN-10 | O painel não usa a rede nem lê o journal, o perfil ou o repositório. Uma busca no código não acha `execute`, `next@1`, `register@1`, `track@1`, `associate@1`, `reconcile@1` nem SQLite |
| PN-11 | A CI faz as mesmas consultas pelo mesmo cliente, sem Orca, sobre um commit fixo do SAWE e o exemplo documental. As respostas gravadas dizem de que commit vieram, e um teste acusa quando a forma muda. O exemplo documental prova que o cliente não depende de domínio, e não basta para o de software: as respostas dele são gravadas com os simuladores de Orca e GitHub dos testes do SAWE, com pelo menos issue sem PR, achados com `complete: false`, operação pendente, operação superada, impedimentos ao merge e fonte lida em parte |
| PN-12 | Desligar ou remover o plugin não muda nada no journal, no perfil nem no trabalho |
| PN-13 | O README diz que o worker roda com os privilégios da conta, que isso não é isolamento, o que o plugin executa e o que ele guarda |
| PN-14 | Lista vazia só é ausência quando a resposta o diz. `findings.items: []` com `complete: false` é "não se sabe se há achados", e `operations.status: unknown` é "não foi possível ler" |
| PN-15 | Dois ambientes com perfil e trabalho de mesmo nome, e journals diferentes: o painel mostra o do ambiente informado nas preferências. Trocar a pasta de estado troca o que ele mostra. Ele não abre o SQLite nem repete a leitura do SAWE |

**Mutações focais.** Cada uma tem de derrubar um teste: passar `--mode execute`; aceitar uma capacidade vinda do painel; mostrar erro como lista vazia; apresentar como recomendação um `next_kind` que não é `action`; mostrar a leitura velha sem marca; aceitar a resposta de outro workspace; interpretar `quote` como HTML; iniciar uma segunda consulta durante a primeira; esconder um código desconhecido; seguir com `recognized: false`; aceitar a resposta de uma geração antiga em A → B → A; mostrar um timeout como erro de protocolo; tratar `complete: false` como "nenhum achado"; esquecer a pasta de estado ao chamar a `sawe`; dizer "nenhuma operação" sem journal.

## 6. Entrega

| Lote | Onde | O que | Depende de | Pronto quando |
| --- | --- | --- | --- | --- |
| **E2-a** | Repositório novo | Esqueleto, cliente da `sawe`, preferências, e uma tela que só mostra o reconhecimento, o diagnóstico e um contexto | O repositório criado e a autorização do mantenedor | A lista abaixo foi medida no Orca do mantenedor |
| **E2-b** | SAWE | `host.doctor@1` na lista do `panel` (D-PN-5) | E1-d | Os testes de perfis e consumidores passam |
| **E2-c** | Repositório novo | O painel dos §§3 a 5 | E2-a, E2-b e E1-d | PN-01 a PN-15 |
| **E2-d** | Repositório novo | Versão 0.1.0, instalada do repositório e vista em um workspace real | E2-c | O mantenedor confirma o roteiro do §7, também com a PN-15 em um ambiente isolado |

A E2-a pode correr junto com a E1-d: usa só `NOME@VERSÃO`, que a E1-d conserva, e outro repositório. As respostas gravadas da E2-c são tiradas depois da E1-d.

**O que a E2-a mede, e o que cada resultado muda:**

| Medida | Se falhar |
| --- | --- |
| `host.whoami@1` e um `workflow.context@1` real, pelo worker | Parar e relatar. Sem isso não há painel |
| Que variáveis o worker tem, só pelos nomes, e se `gh` e `orca` funcionam nele | Se o `gh` só tiver a credencial em uma variável, o painel diz isso e indica `gh auth login`. Ele não copia o token |
| Preferências do plugin: se o Settings as mostra e se ficam depois de reiniciar o Orca | A configuração passa para uma tela do próprio painel |
| Tempo de três contextos reais, contra o limite de 120 s de um pedido | O worker responde logo que começou, e o painel pergunta depois se acabou |
| Fechar o painel no meio da consulta, e voltar | O mesmo |
| As pastas de configuração e de estado das preferências chegam à `sawe`, com uma instalação de teste separada | Parar e relatar: o painel poderia ler o journal errado |

## 7. Aceite no Orca

O mantenedor segue um roteiro pronto, só de leitura: instalar do repositório, informar o caminho, conferir que as pastas de configuração e de estado são as do coordenador, associar um workspace, ler o contexto, comparar com a CLI do coordenador, abrindo no painel uma operação que ele registrou, atualizar, trocar de workspace, trocar o tema, percorrer tudo pelo teclado e com o VoiceOver, e desligar o plugin. O que ele não fizer é relatado como não testado.

**O aceite vale para o que foi visto.** Ele registra a versão e o commit do SAWE, o SHA-256 da wheel, o pin do CTK, a versão e o commit do plugin, e a versão e a `pluginApi` do Orca. Na E3, o roteiro roda de novo com a wheel candidata e o plugin que vai com ela: o aceite da E2-d não a substitui. Se a wheel, o plugin ou o Orca mudar depois disso, a combinação nova é conferida.

No [caso real](piloto.md), o painel é usado nos passos 2, 4 e 5. O registro e o acompanhamento continuam com o coordenador, pela skill.

## 8. Fora

Registrar, acompanhar ou associar pelo painel; despachar, publicar ou mesclar; notificações, atualização contínua e painel de vários trabalhos; deduzir o trabalho pela branch; workspace remoto; catálogo público do Orca; outros editores; e mudar o contrato do SAWE além da D-PN-5. Se faltar um campo na resposta, isso é relatado, e a decisão é do mantenedor.

## 9. O que não está provado

- O ambiente real do worker, as preferências do plugin, os limites de tempo e a credencial do `gh`: é o que a E2-a mede. O que se leu no código do Orca vale para a 1.4.326.
- Que o journal lido é o do coordenador. O contrato não identifica o journal, e o painel só mostra a pasta: um caminho errado com um journal real nele não é detectado sozinho. Por isso a conferência do §7.
- Um contexto de software com GitHub e Orca de verdade chamado pelo worker.
- Que o painel economiza trabalho. O relato do piloto descreve o que aconteceu, sem medir ganho.
