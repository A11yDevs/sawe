# SEP-0005, fatia C0 — Quem está agindo, e o que se pode provar

**Pacote:** P3 do [plano da C0](plano-c0.md#3-pacotes-de-trabalho). **Leitura:** 29/12/2026, na máquina do mantenedor, com o [roteiro só de leitura](leitura-identidade.py): macOS, Orca 1.4.326 e OpenCode 2.6.7.
**Relação:** [SEP-0005](../../architecture/sep/sep-0005-reflective-composable-capabilities.pt-br.md), §4.1 e RC-14; [inventário](inventario.md), §4; D-SEP4-9, na [SEP-0004](../../architecture/sep/sep-0004-transicoes-declarativas.md).

A pergunta: quando alguém chama a `sawe`, o que o host prova sobre quem é, e isso basta para retirar o `sawe-role`?

## 1. O que se conclui

1. **Um agente do OpenCode pode ser reconhecido, com uma evidência melhor que a de hoje.** A sessão mostra, enquanto o comando roda, uma chamada em andamento com o texto desse mesmo comando. Isso confirma o que `OPENCODE_SESSION_ID` só declara.
2. **Uma pessoa não pode ser reconhecida.** Nada no Orca, no OpenCode ou no terminal separa uma pessoa de um agente que abriu um terminal. O terminal do Orca usado nesta leitura foi aberto por um agente, e tudo o que o roteiro observa nele é o que se espera do de uma pessoa.
3. **Não há fronteira contra quem queira enganar.** Tudo roda com o mesmo usuário do sistema, e um agente comum pode escrever nas configurações, nos perfis, nos domínios e no journal da SAWE. É o caso que a SEP previu no §4.1.
4. **O RC-14 não é atendido nesta máquina como ela está.** Pela regra já ratificada, o `sawe-role` fica. A C1 e a C2 não dependem disto.
5. **A D-SEP4-9 não deve passar para o caminho novo** (§6).

## 2. O que foi lido

O roteiro foi rodado em dois lugares, na mesma worktree. Ele mostra só sim ou não, contagens, versões e nomes.

| O que se observou | Terminal do Orca | Agente do OpenCode |
| --- | --- | --- |
| Terminal na entrada | Sim | Não |
| Programas acima | `bash`, `login` e dois não reconhecidos | Um não reconhecido e `opencode` |
| Variáveis do OpenCode | Nenhuma | `OPENCODE`, `OPENCODE_SESSION_ID` e `OPENCODE_TERMINAL` |
| Variáveis do Orca | 32, entre elas `ORCA_TERMINAL_HANDLE` | Nenhuma: a sessão não foi aberta pelo Orca |
| A última mensagem da própria sessão diz o agente | — | Sim |
| **Ela tem, em andamento, a chamada deste mesmo comando** | — | **Sim** |
| **Lê o agente de uma sessão que não é a sua** | **Sim** | **Sim** |
| O Orca lista o terminal que o processo diz ser o seu | Sim | Não há um |
| **O Orca responde a quem diz ser o terminal de outro** | **Sim** | **Sim** |
| Pode escrever na configuração, nos perfis, nos domínios, no estado e no journal | Sim | Sim |

Como cada leitura foi feita:

- **Orca:** em um terminal novo, criado por um agente externo com o comando do próprio Orca, e fechado depois.
- **OpenCode:** em uma sessão nova de `opencode run`, com o agente padrão. A primeira tentativa errou o argumento e não leu nada; vale a segunda.
- **Terminal comum, fora do Orca:** não foi lido. A conclusão 2 não depende dele: se um terminal aberto por um agente já parece o de uma pessoa, o que um terminal comum mostra também não prova quem o usa.
- **OpenCode aberto pelo Orca:** não foi lido nesta fatia. Foi lido depois, em 30/12/2026, para a C3a (§8).

## 3. O que cada evidência vale

| Evidência | O que diz | Como se engana | Garantia |
| --- | --- | --- | --- |
| `--role`, ou um campo do pedido | O que quem chama quer | Escrevendo outra coisa | Nenhuma |
| `OPENCODE_SESSION_ID` | De qual sessão o comando diz vir | Trocando a variável: qualquer processo lê o agente de qualquer sessão | Declarada |
| **A chamada em andamento, na sessão declarada, com este comando** | Que aquela sessão pediu este comando agora | Rodando o mesmo texto enquanto a sessão alvo o roda, ou alterando os dados do OpenCode | **Corroborada** |
| `opencode` entre os programas acima | Que o comando desceu dele | Rodando por um programa que ele iniciou, ou com um nome igual | Apoio; sozinha, não basta |
| `ORCA_TERMINAL_HANDLE` | De qual terminal o comando diz vir | Trocando a variável: o Orca responde sobre o terminal dado, sem conferir quem pergunta | Declarada |
| Terminal na entrada, sem variáveis de agente | Nada sobre quem usa | Abrindo um terminal, ou apagando as variáveis | Nenhuma |
| `AUTHORIZE` digitado | Que alguém escreveu a palavra | Escrevendo a palavra de um programa | Nenhuma contra um agente com shell |

As formas de enganar desta tabela decorrem das observações do §2 e do código. Nenhuma foi tentada na máquina, além das duas leituras que o roteiro faz em nome de outra sessão e de outro terminal.

**A assimetria é o resultado principal.** Dá para dizer "isto veio de um agente", com boa confiança contra um engano. Não dá para dizer "isto veio de uma pessoa". Por isso, a falta de evidência de agente nunca pode virar autoridade de pessoa, como a SEP já exige.

## 4. Modelo de ameaça

**O que se protege:** o journal, os grants, as políticas e os perfis, e os efeitos externos, que são iniciar um worker e publicar um parecer.

| Quem | O que faz | Hoje | Com evidência corroborada | Com isolamento |
| --- | --- | --- | --- | --- |
| Agente que erra | Chama um comando que não é do seu papel | As regras do host e o `sawe-role` seguram o que veem | Segura também a `sawe` direta | Segura |
| Agente confuso, ou com instrução maliciosa em um texto que leu | Declara outro papel, troca uma variável | O `sawe-role` pode ser enganado pela sessão | Segura a troca de variável | Segura |
| O mesmo agente, insistindo | Abre um terminal, apaga as variáveis, chama Python direto | Passa | **Passa como desconhecido, e o caminho novo recusa; a CLI legada ainda aceita** | Segura |
| Agente que escreve nos arquivos da SAWE | Muda o journal, a política ou um grant | Passa | **Passa** | Segura |
| Outro usuário da máquina | Lê o estado | A pasta do estado é só do dono | O mesmo | O mesmo |
| Quem controla a conta da pessoa | Tudo | Fora do alcance | Fora do alcance | Fora do alcance |

A evidência corroborada resolve as duas primeiras linhas, que são as que mais acontecem. As duas do meio só o isolamento resolve, e nenhuma quantidade de código na SAWE muda isso enquanto o usuário do sistema for o mesmo.

### O RC-14, parte por parte

| O que o RC-14 pede | Hoje é possível? |
| --- | --- |
| Uma só CLI, com visões diferentes por contexto | Sim |
| Papel autodeclarado, escopo ou perfil trocado não dá autoridade | Sim, entre agentes reconhecidos |
| Contexto ausente não dá autoridade | Sim, no caminho novo |
| Contexto forjado ou de terceiro não dá autoridade | **Só contra a troca de variável** |
| Nenhum caminho escapa do gate, nem a CLI legada | **Não.** Um agente com shell chama a CLI legada, o Python ou escreve no arquivo |
| Teste de integração no host real | Sim, para o que é possível |

## 5. O menor ContextProvider

Uma leitura, sem daemon, serviço ou chave, na integração, e não no núcleo:

- **Entrada:** o ambiente do processo e o comando que está rodando. Nada do pedido.
- **Saída:** `agent`, com o nome e a sessão, ou `unknown`. **Nunca `person`.** Com ela vai a garantia: `corroborated` ou `declared`.
- **Como corrobora:** lê a última mensagem da sessão declarada, como `OpenCode.acting` já faz, e procura nela uma chamada em andamento cujo comando seja o deste processo. Sem ela, a garantia é `declared`, e isso não abre um registro.
- **O papel** continua a vir do perfil: o nome do agente precisa estar em `operations.roles.<papel>.profiles`.
- **Em erro, tempo esgotado ou resposta que não se entende:** `unknown`.

A garantia `host_bound` do exemplo da SEP não existe hoje em nenhum dos dois hosts. Um host a daria se entregasse a cada comando uma prova que só ele cria e que ele mesmo confere. O Orca tem duas variáveis com nome de token, `ORCA_AGENT_HOOK_TOKEN` na leitura e `ORCA_AGENT_SESSION_SPAWN_TOKEN` no código do SAWE. Não se sabe para que servem, e este documento não supõe que provem algo.

Dois cuidados para a C3a:

- O comando da sessão é o texto inteiro que o agente pediu, que pode ter mais de um programa. A comparação precisa ser exata sobre uma forma única, a que as regras do papel geram, e não uma busca por um trecho. O roteiro só buscou o nome do arquivo. O OpenCode guarda a linha como foi escrita, com aspas, e o processo só vê os argumentos já separados: a comparação é entre listas de argumentos, e uma linha com operador do shell não corrobora.
- A versão do OpenCode muda os campos. Um campo que falte leva a `unknown`, e o teste no host real precisa rodar a cada versão nova.

## 6. A D-SEP4-9

Hoje, um registro local do Coordinator é aceito mesmo quando a identidade não pôde ser observada, e a resposta diz que ela é desconhecida.

**Recomendação:** manter a decisão no `sawe-role`, enquanto ele existir, e **não a levar para o caminho novo**, onde uma identidade desconhecida recusa todo registro. São duas razões: a SEP-0005 já recusa mutações sem contexto suficiente, e a leitura mostrou que um agente comum é reconhecido, de modo que recusar o desconhecido deve custar pouco. O custo aparece quando o OpenCode não responde: o registro espera ou é feito por uma pessoa.

Isto muda uma decisão ratificada, e por isso só vale com a sua decisão, no parecer da C0.

## 7. As saídas para a C3a

| Saída | O que dá | O que custa |
| --- | --- | --- |
| **A. Dividir a C3a** | Na 1.3.0: o gate comum, as consultas e os registros pela `sawe`, só para agentes corroborados. O `sawe-role` fica, marcado para sair | O RC-14 fica aberto, e há duas entradas por mais tempo |
| **B. Isolar os agentes** em um usuário do sistema separado, com a SAWE escrevendo por outro | A fronteira real. O RC-14 pode ser atendido, e o `sawe-role` sai | Muda como o Orca e o OpenCode rodam na máquina: credenciais, worktrees e permissões. Precisa de um experimento próprio, e não cabe sem ele na 1.3.0 |
| **C. Rever o RC-14** para exigir proteção contra engano, e não contra um agente que insiste | O `sawe-role` sai na 1.3.0 | Aceita, por escrito, que um agente com shell alcança a autoridade de uma pessoa. A guarda contra isso continua nas regras do host |

**Recomendação: A**, com o experimento da B como trabalho separado, depois da 1.3.0. Ela entrega o que os agentes usam no dia a dia, não promete uma proteção que não existe e não desfaz uma decisão ratificada. A C é mais simples de executar, mas troca o critério no momento em que ele revelou um problema.

Em qualquer uma, três coisas valem para a C3a:

1. O destino do `coordinator-sawe.json` precisa ser decidido, porque ele abre a `sawe` direta a um agente ([inventário, §4.3](inventario.md)).
2. Um efeito continua fora do alcance de um papel, e a falta de evidência continua sem valer como pessoa.
3. A documentação diz o que a mediação protege e o que não protege, com as palavras do §4.

A escolha entre A, B e C é do mantenedor, e só é necessária antes da C3a. Ela entra no parecer da C0 (P8), junto com o resto.

## 8. Limites

- Foi uma máquina, um dia e uma versão de cada programa.
- **Um agente do OpenCode aberto pelo Orca foi lido em 30/12/2026,** uma vez, com a autorização do mantenedor. O que a leitura mostrou, e o que não mostrou, está na [especificação da C3a, §16](especificacao-c3a-1.md#16-depois-da-ratificação). Ela não muda as conclusões 2 e 3.
- Não foi testado quanto tempo a corroboração leva, nem o que ela diz quando há várias chamadas ao mesmo tempo. É trabalho da C3a.
- O custo da saída B é uma estimativa por leitura, sem experimento.
- Agentes que não são do OpenCode não foram estudados. Para eles, a resposta é `unknown`.
