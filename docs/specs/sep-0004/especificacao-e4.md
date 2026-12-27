# SEP-0004, lote E4: autorizar de novo um parecer pronto, e o que fica como está

**Data:** 27/12/2026. **Destinatários:** mantenedor (decisões e merge) e agente Developer.

**Base:** `main@6cfcf06`, merge da [#149](https://github.com/A11yDevs/sawe/pull/149). **Origem:** [especificação da SEP-0004](especificacao.md), §§ 2 e 8. **Protótipo:** [`prototipo-e4.patch`](prototipo-e4.patch), sobre essa base; descartável. **Prompt:** [`prompt-e4.md`](prompt-e4.md).

## 1. O que o lote entrega

O E4 tinha três itens em aberto. Só um vira código.

| Item | Proposta |
| --- | --- |
| **M-4:** a autorização de um parecer vence antes da publicação, e nenhum comando cria outra | Fazer: `python -m sawe_orca.grants publish` |
| **T4:** passar `managed.next_state` e `managed.admitted` para uma máquina declarada | Não fazer |
| **M-5:** recuperar uma operação terminal cuja última tentativa ficou `started` | Não fazer sem um caso real |

**O problema da M-4.** `grants review` cria uma autorização que vale até 8 horas e só publica o que ela mesma despachou. Se ela vence com o parecer pronto, uma nova não serve. O SAWE já aceita uma autorização exata para aquele texto, mas ela tem de ser escrita à mão, com um digest calculado por script. A alternativa é despachar o parecer outra vez.

## 2. Decisões

Ratificadas em 27/12/2026, no merge da [#150](https://github.com/A11yDevs/sawe/pull/150).

| ID | Decisão | Por quê |
| --- | --- | --- |
| **D-E4-1** | Um comando novo, `python -m sawe_orca.grants publish OPERAÇÃO --profile P --body-file TEXTO --output ARQUIVO`, mostra a operação e o texto inteiro e cria a autorização depois de `AUTORIZO`. Entra como **experimental** | É o que a M-4 pede, nos moldes de `grants settle` |
| **D-E4-2** | A autorização criada é a **exata** que já existe: um texto, uma operação, uma execução, uma PR, um HEAD e uma base. Só tem a capacidade `publish_review` | Nenhum formato, fato ou política muda. Ela não despacha, e não serve a outro texto |
| **D-E4-3** | O comando não renova nem procura uma autorização vencida, e não exige que tenha havido uma | Renovar sozinho é o que a SEP proíbe. O que conta é o que a pessoa lê e digita agora |
| **D-E4-4** | O comando só pergunta se a publicação seria aceita agora, pelo mesmo julgamento que `review publish` faz antes do envio. A política do domínio continua a decidir só na publicação | Uma segunda lista de condições poderia discordar da primeira. Autorizar o que será recusado faz a pessoa ler e digitar à toa |
| **D-E4-5** | Uma operação iniciada fora do SAWE e registrada também pode ser autorizada, e a tela diz isso | Uma autorização exata já vale para ela hoje. A restrição da 1.1.0 é da escopada, que confia em quem despachou; aqui a pessoa lê o texto |
| **D-E4-6** | **T4 fica em Python.** O item sai do plano | A D-SEP4-5 só permite migrar com ganho, e o protótipo da SEP mostrou paridade sem ganho: oito transições e um módulo no lugar de cerca de 35 linhas claras, com mensagens piores. `managed.py` não mudou desde então. A SEP já tem os dois consumidores que o §7 dela exige: `dev.follow` e as máquinas do exemplo documental |
| **D-E4-7** | **M-5 não ganha comando.** O item sai do plano e volta se houver caso real | Nenhuma sequência do código atual chega a esse estado, só um journal que sofreu a corrida corrigida na [#124](https://github.com/A11yDevs/sawe/pull/124). A mensagem já foi corrigida na [#143](https://github.com/A11yDevs/sawe/pull/143). O trabalho não fica preso: um despacho novo com `--supersedes` olha o estado da operação, que é `failed` ou `not_committed`, e é admitido |
| **D-E4-8** | **Um piloto só, depois do E4,** com o que o E3b precisa provar ([§9 dele](especificacao-e3b.md#9-depois-do-merge-o-piloto)), a M-4 e o que a 1.2.0 deve (#114 a #118) | O E4 não muda nenhum arquivo das regras nem da entrada do E3b, e não depende da resposta do piloto. Assim o mantenedor prepara a máquina uma vez. O custo é saber mais tarde se algo do E3b falha no OpenCode real |

**Se a D-E4-8 não for aceita,** o piloto do E3b pode ser feito já, em paralelo ao E4. Nada neste lote muda.

## 3. O que foi conferido

| Pergunta | Resultado | Como |
| --- | --- | --- |
| Uma autorização exata publica o que uma escopada vencida não publica? | Sim, com o worker rodando e também depois de `track`. O ciclo termina em `committed` | Protótipo, pelo host de publicação |
| O julgamento da publicação serve a quem só pergunta? | Sim. Ele lê de novo tudo e não grava. Com a autorização candidata em memória, ele a confere também | Protótipo, com uma cópia do journal |
| Muda algum teste de hoje? | Só o que enumera os comandos experimentais, que tem de ganhar o novo. 5.612 passam, 1 falha e 143 são pulados, que são as perguntas ao TLC | Suíte inteira com o protótipo e OPA obrigatório |
| Um texto com sequências de controle engana quem lê? | Engana, se for mostrado como está. O protótipo mostra o código de cada caractere não imprimível, inclusive os que invertem a direção do texto | Protótipo |
| Depois de uma chamada que comprovadamente não foi enviada, dá para autorizar outra? | Sim. Depois de uma em dúvida, não | Protótipo |
| As regras geradas para o coordenador já negam o comando? | A negação é de `python -m sawe…`, com qualquer argumento, e já é testada com `grants settle`. Falta o caso com `publish` | Leitura |

**Não provado:** nada rodou em um Orca ou GitHub real. Não se sabe por quanto tempo o Orca ainda responde por um worker que terminou. Sem essa resposta, o parecer não é publicável, com ou sem este comando.

## 4. O comando

```
python -m sawe_orca.grants publish OPERAÇÃO --profile P --body-file TEXTO --output ARQUIVO
    [--hours N] [--config-dir PASTA] [--state-dir PASTA]
```

`OPERAÇÃO` é o id que o SAWE mostra, como em `grants settle`. `--hours` vai de 1 a 8, com 4 por padrão. O arquivo de `--body-file` é o que será publicado.

**Na ordem:**

1. Sem terminal, com validade fora do limite, com o arquivo de saída já existente ou com um texto que não é um arquivo comum, UTF-8 e com conteúdo: recusa.
2. Lê o perfil, o domínio e uma cópia do journal. Operação desconhecida, de outro domínio, de outro perfil, de outro executor ou sem contrato de publicação: recusa.
3. Monta a autorização em memória e pergunta ao julgamento da publicação. Se já houve uma chamada, ou pode ter havido, recusa e indica `operation track`. Se falta algo, recusa e diz o quê.
4. Confere que a conexão com o GitHub abre, sem enviar nada, como `grants review`.
5. Mostra o texto inteiro e, **depois dele**, o resumo: PR, HEAD, base, operação e origem, relatório, tamanho e digest do texto, validade e arquivo.
6. Só depois de `AUTORIZO` grava o arquivo novo, com as garantias dos outros dois comandos.

**O que falta para publicar**, nos nomes que já existem:

| Situação | Motivo na recusa |
| --- | --- |
| A operação já terminou | `operation_open` |
| A PR fechou, ou o HEAD ou a base mudou | `snapshot_current`. Só um parecer novo resolve |
| O worker falhou, foi cancelado ou não pôde ser lido | `execution_publishable` |
| O worker não é o da operação | `execution_verified` |
| O texto não é o relatório do contrato, ou não foi validado | `report_admissible` |

## 5. Requisitos

| ID | Exigido |
| --- | --- |
| E4-01 | O comando do §4, com as opções exatas. Abreviação de opção é erro, como nos outros |
| E4-02 | A autorização tem só `approved`, `authority_id` (`publish-` e um UUID novo), `expires_at`, `profile`, `target`, `capabilities` com `publish_review`, e `parameters_digest` sobre `publishing.material`. Nenhuma atestação, `grant_mode`, `purposes` ou `permissions` |
| E4-03 | De ponta a ponta: um parecer cuja autorização escopada venceu é recusado com ela, autorizado pelo comando e publicado pelo host, uma vez, e a operação chega a `committed`. Com a operação em `submitted` e em `worker_completed` |
| E4-04 | A autorização não publica outro texto, nem com um byte a mais; não publica por outra operação; e não despacha, nem com `--supersedes` |
| E4-05 | Cada situação do §4 é recusada antes da pergunta, com o motivo, e nada é gravado. Cada uma tem o seu teste |
| E4-06 | Uma chamada feita, ou em dúvida, nunca é autorizada de novo. Uma que comprovadamente não foi enviada pode ser |
| E4-07 | O julgamento é o de `Publishing`: as condições e a lista do que falta têm uma só definição, usada pela publicação e pelo comando. `review publish` responde igual a hoje, em saída e em razões |
| E4-08 | O texto é mostrado inteiro, sem corte. Todo caractere não imprimível aparece como código; quebra de linha continua quebra. O resumo vem depois dele, logo antes da pergunta |
| E4-09 | O texto é lido uma vez. O digest é dos bytes lidos, e não do que a tela mostra |
| E4-10 | Nenhum byte do journal muda, um journal que não existe não é criado, e nada é enviado ao GitHub além das leituras e da conexão que se abre e fecha |
| E4-11 | O validador é o do perfil. Um host que usa o seu, como já faz na publicação, pode passá-lo a `grants.main`. Sem nenhum, ou se ele não roda, a recusa diz isso, e não só `report_admissible` |
| E4-12 | As garantias de `grants review`: terminal de verdade; o que foi digitado antes da tela não vale; arquivo novo, só do usuário, nunca sobrescrito, e retirado se não pôde ser escrito inteiro |
| E4-13 | A resposta em JSON traz `status`, `authorization`, `authority_id`, `operation`, `target`, `head`, `base`, `version` e `expires_at`. Não traz o texto. O que o `gh` ou o Orca dizem de uma falha passa por `shown_text`, quando interrompe o comando e também quando vem em `notes` do julgamento. O filtro é do comando: `review publish` não muda (E4-07) |
| E4-14 | A tela diz se a operação foi despachada pelo SAWE ou registrada de fora |
| E4-15 | `sawe-role` não ganha ação nem comando. As regras geradas para um papel que coordena negam o comando novo (`deny`), com `other` em `ask` e em `deny`. `coordinator-sawe.json` não muda (D-E3B-9) e não o libera: não tem regra para `python -m sawe…`, e vale o que o host tiver por padrão, que é negar na base de `tests/test_authority.py` |
| E4-16 | O formato do journal, as políticas, as máquinas, os perfis e o comportamento de `grants review` e `settle` não mudam. A `v1.1.0` aceita a autorização criada, que é a exata que ela já conhece |
| E4-17 | Documentação: `current.md`, `public-surface.md`, `surface-1.json` e `README.md`, com o caso de uso e os limites do §6. Na [tabela da especificação da SEP](especificacao.md#2-destino-dos-itens-da-125), M-4, M-5 e T4 ganham o destino |

## 6. Limites, para a documentação

- Digitar `AUTORIZO` não é barreira contra um processo do mesmo usuário, como nos outros dois comandos.
- O comando não prova quem escreveu o texto. Prova que é um relatório válido, do tipo e das revisões do contrato, e que uma pessoa o teve diante de si.
- A PR ou o worker podem mudar entre a autorização e a publicação. A publicação confere tudo de novo e recusa.
- O host do operador precisa receber o arquivo novo como autorização.

## 7. Mutações

Uma por vez, desfazendo cada uma. As marcadas com ✓ já foram detectadas no protótipo.

| # | Mutação | Requisito |
| --- | --- | --- |
| 1 | A capacidade de despacho entra na autorização ✓ | 02, 04 |
| 2 | O digest deixa de fora o texto ✓; a operação; o HEAD | 04 |
| 3 | A chamada já feita é ignorada ✓; uma chamada não enviada conta como feita | 06 |
| 4 | O que falta é ignorado ✓; cada condição retirada da lista comum | 05, 07 |
| 5 | O texto vai cru à tela ✓; é cortado; o resumo vem antes dele | 08 |
| 6 | O texto é lido de novo depois da pergunta | 09 |
| 7 | O journal é aberto para escrita | 10 |
| 8 | A palavra não é exigida ✓; a conexão não é conferida ✓ | 05, 12 |
| 9 | A origem não é dita ✓; a falta de validador não é dita | 11, 14 |
| 10 | O domínio da operação não é conferido; o texto de uma falha aparece sem filtro, na exceção ou em `notes` | 05, 13 |

## 8. Gates

Os do `AGENTS.md` e do [§9 da especificação](especificacao.md#9-gates). Testes novos em até 10 s; os do protótipo levam cerca de 1 s.

## 9. Depois do merge

O Arquiteto prepara o roteiro do piloto único (D-E4-8). Para a M-4, ele responde: com uma autorização de um parecer vencida de fato, o texto sai pelo SAWE sem arquivo escrito à mão? Depois do piloto vem o E5: versão, notas, qualificação da wheel e release.

## 10. Quando começar e quando parar

**Começar** só com este documento em `main`, a pedido do mantenedor.

**Parar e reportar** se o julgamento da publicação não puder ser usado sem mudar uma resposta de `review publish`; se for preciso um fato, uma política ou um formato de autorização novo; ou se algo precisar ser gravado no journal.

**Fora do lote:** indicar o comando na recusa de `review publish`; ligar o comando a `sawe`; autorizar o despacho ou a publicação de vários pareceres de uma vez; estender a validade; T4; M-5; versão e release.

**Migração:** nenhum dado muda. **Volta:** desfazer a PR. As autorizações já criadas continuam válidas até vencer.
