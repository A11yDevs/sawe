# P4: fluxo, plano, evidências e navegação no painel

**Estado:** em `main` do SAWE e do painel. A D-P4-12 foi ratificada em 01/01/2027, no merge da [#213](https://github.com/A11yDevs/sawe/pull/213). As D-P4-1 a D-P4-9 e a D-P4-19, no mesmo dia, no merge da P4-b, a [PR 14 do painel](https://github.com/A11yDevs/sawe-orca-plugin/pull/14); as D-P4-10, D-P4-11 e D-P4-13 a D-P4-18, no da P4-c, a [PR 15](https://github.com/A11yDevs/sawe-orca-plugin/pull/15). **Base:** painel em `40afe49` e `main` do SAWE em `5ef3eaf`, com os contratos da [P2](especificacao-painel-atualizacao.md) e da [P3-c](especificacao-etapas.md). **Anexos:** os prompts da [P4-a](prompt-enderecos.md), no SAWE, e da [P4-b e P4-c](prompt-painel-fluxo.md), no painel. A D-P4-20 foi ratificada em 01/01/2027, no merge da [#218](https://github.com/A11yDevs/sawe/pull/218), e a mudança dela sobre a leitura parcial, no merge da [#219](https://github.com/A11yDevs/sawe/pull/219).

## 1. O problema

- O painel diz o próximo passo, mas não mostra em que ponto do fluxo o trabalho está (UX-05).
- Quem quer saber o que vem depois precisa da CLI.
- No [caso real da 1.4.0](plano.md#8-o-que-o-caso-real-da-140-já-mostrou), várias coisas estavam na resposta e não na tela: modelo e agente de cada tentativa, por que uma tentativa não supera a outra, o HEAD avaliado, as checagens (UX-06).
- Para abrir uma PR ou pedir algo a um agente, a pessoa copia à mão (UX-07).

## 2. Partes

| Parte | Onde | Entrega | Depende de |
| --- | --- | --- | --- |
| **P4-a** | SAWE | O endereço da issue e o da PR no contexto (D-P4-12) | P3-c em `main`, pelos mesmos arquivos |
| **P4-b** | Painel | O fluxo e o plano (UX-05) | P2 e P3-c em `main` |
| **P4-c** | Painel | As evidências e a navegação (UX-06, UX-07) | P4-b; a P4-a, só para abrir endereços |

Com uma `sawe` sem uma dessas partes, o painel funciona e diz o que ela não informa.

## 3. Decisões

### O fluxo

| ID | Decisão |
| --- | --- |
| D-P4-1 | **O fluxo é uma lista, e não um grafo.** O contrato não traz ligações entre etapas, e desenhá-las seria inventá-las. A lista serve à menor largura e ao leitor de tela, e é ela mesma a alternativa em texto |
| D-P4-2 | **Duas partes, na ordem recebida.** "Relatos deste trabalho", de `path`: a etapa, de que revisão é o relato e se ainda falta. "Ações", de `actions`: admitida agora, barrada, ou não se sabe, com cada impedimento. Nada é ordenado, filtrado ou escolhido pelo painel |
| D-P4-3 | **As palavras seguem o contrato.** Nunca "concluída" para uma etapa com relato. Ação admitida leva ao lado: "admitida agora não é recomendada nem autorizada". A recomendação é só a de `now.next`, e o painel não a liga a uma ação pelo nome |
| D-P4-4 | **Cada caso do [§2.1 da P3-c](especificacao-etapas.md#21-os-casos) tem a sua frase:** esta `sawe` não informa; este domínio não informa; falta uma leitura, e qual; veio fora da forma; o trabalho acabou. Uma lista vazia nunca aparece sem dizer o que significa |
| D-P4-5 | **O suporte é descoberto como no [§2.2 da P3-c](especificacao-etapas.md#22-o-que-o-painel-faz),** por `reflect.describe@1`, que só é pedida sobre `workflow.context@1`, sem outro valor possível |

### O plano

| ID | Decisão |
| --- | --- |
| D-P4-6 | **O plano só é lido a pedido,** pelo botão "Ver o plano", no trabalho em foco. Em software são 10 chamadas ao GitHub no caso medido, e o botão diz que consulta. Nenhum sinal o pede, nem "Acompanhados". Conta no limite de duas consultas ao mesmo tempo. Depois de uma falha, nada o pede de novo sozinho, e o botão tenta na hora, como na D-P2-6. Essa falha não marca o contexto como velho nem muda a espera dele |
| D-P4-7 | **O plano fica separado do estado,** com o título "Previsto, e não feito", borda tracejada e a palavra "previsto" em cada passo. Cada passo diz a ação, a etapa, a capacidade, se é de uma pessoa, e se depende de algo que só o próprio plano prevê (`predicted_only`). O primeiro também é previsto: só `actions` fala de agora |
| D-P4-8 | **Plano e contexto são duas leituras.** Cada uma mostra a sua hora e revisão. Se um campo de `snapshot` que as duas trazem é diferente, ou se há contexto mais novo que o plano, o painel marca o plano como de outra leitura e oferece ler de novo. Ele não os junta |
| D-P4-9 | **Sem plano, diz por quê,** pelo `status` e pelos códigos recebidos. "O modelo não acha caminho", "parou no limite", "não se sabe o bastante" e "o objetivo já está atendido" são frases diferentes. **Plano que não pôde ser pedido não é erro do trabalho,** e o painel separa: `REQUEST_FAILED`, a `sawe` não informou o motivo, que pode ser o perfil não planejar, talvez por escolha, pedir um catálogo que ela não oferece, ou uma leitura que falhou, e o painel não afirma nenhum; `UNKNOWN_CAPABILITY`, esta `sawe` não tem a consulta ou o consumidor `panel` não a lista, e o painel não sabe qual; recusa da política, com o que ela disse; catálogo inválido, com os códigos. Nos dois primeiros ele diz que, em um perfil de software de uma instalação existente, `sawe-setup --planning` acrescenta o que falta, e que em outro caso quem decide é a configuração do perfil. Nos outros, diz o que precisa ser corrigido. Nunca sugere trocar de consumidor. **Limite:** pela consulta por nome, `not_enabled` nunca chega. Só uma mudança no SAWE separaria o perfil que não planeja de uma falha, e ela não está na 1.5 |
| D-P4-20 | **O plano é pedido pela PR do trabalho.** `workflow.plan@1` só aceita uma PR, na 1.4.0 e na 1.5.0. Achado no aceite isolado de 01/01/2027: com o trabalho associado pela issue, "Ver o plano" falhava sempre, e a D-P4-9 não dizia por quê. O número vem de `work.pr.number` e troca só o número do alvo associado. Vale a leitura mais nova que respondeu sobre a PR, também a parcial, que não toma o lugar da última completa: senão, o painel avisaria de uma PR nova e continuaria a pedir o plano da antiga. Uma leitura que falhou, ou que não leu o GitHub, não diz nada sobre a PR e não apaga o que se sabia; sem o GitHub, a SAWE toma o número pedido por uma PR, e ele pode ser o da issue. Nada é adivinhado: **`work.pr` nulo**, ainda não há PR conhecida, e o painel diz isso sem consultar; **nulo com o GitHub não lido por inteiro**, não se sabe qual é a PR, nem se há uma; **nulo com `work.candidates`**, só se conhecem candidatas, e o painel não escolhe; **nenhuma leitura**, o painel pede que o trabalho seja lido antes, e por isso o botão aparece também aí, mas não sem a `sawe` instalada; **resposta sem `work.pr`**, como no domínio documental, ou alvo que não termina em `#` e um número, vai o alvo associado, como antes. O painel diz de que PR é o plano, e "Comando do plano" copia o mesmo alvo. A associação não muda. Emenda a D-P4-6 |

### As evidências

| ID | Decisão |
| --- | --- |
| D-P4-10 | **Abrir um item mostra o que a resposta traz dele,** sem consulta nova, salvo os eventos de uma operação. **Achado:** estado e por quê, gravidade, se impede, quem o levantou, quem o avaliou por último, de que revisão, o que cada parecer declarou e as correções que respondem a ele. **Operação:** o que foi pedido, com que modelo e agente, pedido, lançado e observado lado a lado; fim do worker, o que ele alegou, entrega, objetivo e conformidade, **cada um na sua linha**; a superação. A que foi omitida mostra menos (D-P4-14). **Relato:** tipo, papel, revisão, se vale na atual e por qual foi sucedido |
| D-P4-11 | **Nenhuma dimensão resume as outras.** "O worker disse que terminou" aparece como alegação. `superseded_by` diz por qual; `not_superseded_by` diz cada outra operação e o motivo. Tentativa que falhou sem motivo na resposta: "motivo não informado". `published_since` é "publicado pelo mesmo papel depois do início", e não "entregue por esta operação" |
| D-P4-12 | **O SAWE diz os endereços; o painel não os monta.** `work.issue` e `work.pr` ganham `url`, o que o GitHub respondeu, que o SAWE já lê. Eles não contam para o alvo de tamanho da resposta reduzida, como as etapas: contando, oito casos de teste passariam a perder citações. Um endereço de outro repositório não sai, e o resto da leitura continua como é hoje, também em um repositório renomeado. É a P4-a. Um relato é aberto no endereço da PR com `#` e **a referência exatamente como veio**, porque é dali que o SAWE a tira. Só há dois formatos, `issuecomment-` e `pullrequestreview-`, com algarismos; qualquer outro, como o de um documento, só pode ser copiado. Sem `url`, não há botão de abrir, e a referência pode ser copiada |
| D-P4-13 | **O trabalho tem um resumo:** issue e PR com o estado, o HEAD avaliado, a etapa que falta, **o estado agregado das checagens obrigatórias** (`required_checks`) e as que não passaram, cada uma dita obrigatória ou opcional, com o HEAD avaliado ao lado, se conhecido. A resposta não lista as que passaram, e o painel diz isso. Uma lista vazia não é aprovação: quem diz é o agregado. Se o trabalho acabou e a issue está aberta, as duas coisas aparecem juntas, e o motivo só se a resposta o diz |
| D-P4-14 | **Operação omitida por tamanho abre pelo ID** de `reduced.operations`, com `workflow.operation@1`. O painel diz quantas são e oferece cada uma. Ela mostra **o que o journal gravou**, com a hora dessa leitura, e não o que o contexto calcula: superação, publicações desde o início e observação de agora ficam como "não lido aqui". Uma que não é achada, é recusada ou é de outro trabalho não abre detalhe nenhum |

### A navegação

| ID | Decisão |
| --- | --- |
| D-P4-15 | **Abrir endereço é sempre um clique e a confirmação do Orca.** Só `https`, sem usuário, senha nem porta, e com até 2.048 caracteres. A referência acrescentada é de um dos dois formatos da D-P4-12. O painel mostra o site antes. Um endereço de checagem vem de terceiro, e o painel diz isso. Endereço dentro de texto citado nunca vira link |
| D-P4-16 | **Copiar é um clique, com três textos fixos:** a referência do trabalho; a da publicação; e o comando de consulta. O painel mostra o texto inteiro antes de copiar. Se a cópia falhar, o texto fica selecionável |
| D-P4-17 | **O comando copiado é só de consulta:** `workflow.context@1`, `workflow.operation@1` ou `workflow.plan@1`, com perfil, alvo ou operação. Leva as pastas de configuração e de estado quando não são as de sempre, cada valor protegido para o shell, e `</dev/null` no fim. O consumidor é `coordinator`, com o aviso de trocá-lo se quem vai usar for outro. Nada que grave é oferecido, e o painel não o executa nem o envia a ninguém |
| D-P4-18 | **Não há texto de terceiro no que se copia:** nem título, nem citação, nem achado. Um agente que recebe o texto não recebe instrução de ninguém |
| D-P4-19 | **A lista fixa de consultas ganha duas:** `workflow.plan@1` e `reflect.describe@1`. Emenda a D-PN-4. O painel continua sem nada que grave, e nenhuma permissão nova do Orca é pedida. Se abrir ou copiar exigir uma, o Developer para e relata |

## 4. Requisitos

| ID | Requisito |
| --- | --- |
| P4-01 | As respostas gravadas dos dois domínios desenham o fluxo. Trocar todos os nomes de etapa, ação e fato por outros inventados não muda a forma nem a ordem |
| P4-02 | Uma resposta para cada linha do §2.1 da P3-c, e cada linha do §2.2, com a frase certa |
| P4-03 | `admitted: null` nunca aparece como barrada, e um fato desconhecido nunca como contrário. A mesma informação se lê sem cor e sem borda |
| P4-04 | Abrir o painel, trocar de workspace, sinais e "Acompanhados" não pedem plano. Um clique pede um |
| P4-05 | Plano com cada `status`, com HEAD diferente do contexto, e mais velho que ele. Nenhum passo previsto aparece como admitido agora |
| P4-06 | Perfil sem planejamento, com a resposta gravada `REQUEST_FAILED` e sem afirmar o motivo; `sawe` ou consumidor sem a consulta, recusa da política e catálogo inválido: a frase de cada um na D-P4-9, e o resto do painel igual |
| P4-17 | Trabalho associado pela issue: com PR, o plano é pedido pelo número dela, e a tela e o comando copiado dizem a PR; sem PR, e sem leitura, nenhuma consulta, com a frase de cada caso. Associado pela PR, e no domínio documental, o alvo é o de antes. Outra PR na leitura seguinte não deixa o plano da anterior como se fosse dela |
| P4-07 | Um achado e uma operação com todos os campos, e com cada um ausente: o que falta é "não informado", e não some nem vira negativo |
| P4-08 | Duas tentativas: a superada e a que não é, com cada motivo que o SAWE declara. A CI compara os códigos declarados com os traduzidos, também os de etapas e plano |
| P4-09 | Uma resposta reduzida: a operação omitida abre pelo ID, sem inventar o que só o contexto traz. Não achada, recusada e de outro trabalho |
| P4-10 | Endereços recusados: `http`, `javascript:`, com usuário, com porta, longo demais, referência de formato desconhecido ou com caractere a mais, e os de dentro de uma citação. Os dois formatos conhecidos abrem. Sem clique, nada abre |
| P4-11 | Perfil, alvo e pastas com espaço, aspas, `$`, crase e quebra de linha: o comando copiado, lido por um shell, dá os mesmos valores, ou não é oferecido |
| P4-12 | Nenhum título, citação ou texto de achado entra no que se copia |
| P4-13 | Teclado para tudo; abrir um item leva o foco a ele, e fechar o devolve; estados anunciados em texto; 200% e a menor largura, nos dois temas |
| P4-14 | PN-01 a PN-15, a P1 e a P2 continuam valendo, salvo a lista de consultas da PN-02 e da D-PN-4 |
| P4-15 | **P4-a:** `url` da issue e da PR quando lidas, ausente quando não; o de outro repositório nunca sai, também com o mesmo número; nenhuma chamada a mais; tirados os endereços, a resposta reduzida é igual à de antes em todo caso de teste, com o mesmo `reduced`; o maior excesso sobre o alvo é medido e relatado |
| P4-16 | Checagens: todas aprovadas, parte aprovada, falha, estado desconhecido e fonte parcial. O painel nunca diz que a lista é completa nem atribui revisão a uma checagem além do HEAD avaliado |

## 5. O que não foi provado

- As frases para `blocked` e `waiting` de um agente e o uso com VoiceOver ficam para o aceite no Orca, com autorização própria.
- Abrir endereço e copiar foram vistos no Orca 1.4.326 pela [prova](roteiro-orca.md#resultados) (OR-4 e OR-5). Outra versão não foi testada.
- O peso do plano em um trabalho real não foi medido: 10 chamadas é o caso de teste.

## 6. Fora

Avaliar no painel um plano proposto por alguém; gravar ou despachar; enviar texto a um agente; grafo com ligações; histórico guardado entre sessões; avisos (P6); o motivo da falha de uma tentativa, até se ver o que o Orca responde.
