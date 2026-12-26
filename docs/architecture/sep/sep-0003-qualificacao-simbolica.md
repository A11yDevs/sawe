# SEP-0003 — Infraestrutura genérica de modelagem e qualificação simbólica de workflows

**Estado:** proposta. Nenhuma decisão do §9 foi ratificada. O aceite é do mantenedor.
**Horizonte:** depois da PR B da 1.2.0 e antes da PR C, conforme o [checkpoint #125](https://github.com/A11yDevs/sawe/issues/125). Não reserva versão, não pressupõe 1.3.0 nem 2.0.0.
**Relação:** [SEP-0001](sep-0001-escopo-1.0.0.md) · [SEP-0002](sep-0002-extensibilidade.md) · [current.md](../current.md) (estado implementado) · [especificação dos lotes](../../specs/sep-0003/especificacao.md)

## 1. Objetivo

O SAWE já qualifica decisões com tabelas normativas, regras CLIPS, paridade e mutações. Cada assunto, porém, reescreve a enumeração, a conferência de cobertura e a comparação, e nenhum explora sequências de eventos. O custo aparece em comportamentos concorrentes: cada rodada de revisão descobre mais uma combinação.

Esta SEP cria um mecanismo comum, pequeno, para:
- declarar situações e conferir que toda combinação está classificada;
- comparar o esperado com o observado, com contraexemplo;
- explorar sequências limitadas de eventos e conferir invariantes em cada estado;
- executar o código real de dois atores em todas as ordens entre as suas transações, com journal temporário.

Um domínio novo deve acrescentar só o que é dele: dimensões, tabela, regras, eventos e harness.

**Não objetivos:** outro executor de regras; mudar `sawe.rules`; levar a lógica transacional ou as políticas Rego para tabelas; DSL, ontologia, plugins ou formato público; metodologia ou presets da SEP-0002; provar ausência de defeitos por exploração finita; usar qualquer resultado de qualificação para autorizar ou iniciar um efeito.

## 2. Fronteiras

| Unidade | O que lhe cabe |
| --- | --- |
| `sawe` | O mecanismo e os modelos das garantias universais (reserva, geração, tentativa, chamada). Sem palavras de domínio ou fornecedor |
| `sawe_dev` | Tabelas e modelos do julgamento de efeitos de software |
| `sawe_orca` | Tabelas e modelos das fronteiras com o Orca, os agentes e o GitHub |
| Outro domínio | Os seus, sem mudança no núcleo |

| Motor | Papel, que não muda |
| --- | --- |
| CLIPS (`sawe.rules`) | Conclui a partir de fatos. Pode ser o julgado ou o oráculo, nunca os dois na mesma comparação |
| Tabela normativa | Diz o que se espera. Não é gerada pelo código que julga |
| Explorador | Gera sequências e procura violações. Não é o planejador: não busca um objetivo |
| SQLite | Decide, numa transação, o que depende do estado atual |
| Rego, PDDL | Admissibilidade; planejamento |

Um modelo de domínio ou de integração pode acrescentar invariantes. Não pode retirar nem relaxar os do núcleo.

## 3. Contrato mínimo

Quatro peças pequenas, tiradas do protótipo. Cada uma só fica se tiver dois consumidores reais.

| Peça | Recebe | Responde |
| --- | --- | --- |
| **Matriz** | dimensões finitas; linhas com condições, exclusivas ou por precedência declarada | a linha de cada combinação; contagem por linha; lacunas, sobreposições, valores fora da dimensão, IDs repetidos e linhas que nada alcança |
| **Comparação** | cada caso, com o esperado e o observado | divergências, cada uma com o caso, o esperado e o observado. `false`, `0` e nulo são diferentes |
| **Exploração** | estado inicial, função de transição, invariantes, limites | estados e transições vistos; se terminou dentro dos limites; violações, com a sequência que leva a elas |
| **Intercalação** | atores que chamam o código real e param em pontos marcados; o que conferir depois de cada passo; limite de ordens | quantas ordens executou; se foram todas; a primeira ordem que viola |

**Resultado.** Só há três: `approved`, `violated` e `inconclusive`. Um limite atingido, um ator que não responde ou nenhum caso comparado é `inconclusive`. O gate só aceita `approved`. Uma falha do motor de regras ou do harness é erro e também reprova.

**Oráculo.** É uma função. Não há interface nem registro próprios: quem usa CLIPS chama `Rules.conclude` e traduz a conclusão.

**Classes de uma combinação.** Toda combinação é de uma linha. A linha pode concluir que ela é impossível, com o motivo; se um dado de fora pode produzi-la, a recusa também é testada. Desconhecido é um valor declarado da dimensão, com resultado conservador próprio, e nunca é contado como falso. Não explorado nunca é contado como aprovado.

**Identidade.** O resultado leva a versão e o digest da tabela ou do modelo, o traço das regras e os limites. A exploração é em largura e em ordem fixa, sem sorteio; por isso, o primeiro contraexemplo é um dos mais curtos do modelo.

**Lugar.** Um subpacote `sawe.qualification`, experimental, que nenhum módulo do SAWE importa em execução. As tabelas e os modelos ficam com os testes de cada dono.

## 4. Independência

1. O esperado vem do contrato ou da tabela, nunca do `Journal`, do executor ou do adaptador que será comparado.
2. Se CLIPS é o julgado, a tabela é o oráculo. Se CLIPS é o oráculo, há exemplos escritos à mão e mutações dos dois lados.
3. Uma tabela convertida mecanicamente em regras não prova as regras que gerou.
4. Projeção, regras, transição e escrita são testadas separadamente.
5. Uma transição atômica no modelo é uma hipótese. A intercalação a confere no código, com duas instâncias do journal no mesmo arquivo, sem espera por relógio, e só aceita estados que o modelo também alcança.

## 5. Invariantes

| ID | Propriedade |
| --- | --- |
| IQ-01 | Uma observação é da identidade e da revisão a que se refere. Ausência não prova que nada foi executado |
| IQ-02 | Um efeito possivelmente iniciado não é repetido automaticamente |
| IQ-03 | Uma requisição só começa, encerra ou libera a geração que adquiriu, seja por reserva ou por reabertura. A conferência é na transação da escrita |
| IQ-04 | Uma operação com tentativa ativa ou incerta não é liberada nem reaberta sem resolução, e o recurso continua ocupado |
| IQ-05 | Uma decisão tomada sobre revisão antiga não grava. Uma observação muda a revisão e não muda a geração |
| IQ-06 | A autorização vale até a última conferência que o SAWE controla antes do efeito. Política, plano e oráculo não autorizam |
| IQ-07 | Não iniciado, quando provado, é diferente de falha ambígua. Não há sucesso sem recibo ou evidência |
| IQ-08 | Uma chamada enviada, ou talvez enviada, é única por execução e efeito. Uma provadamente não enviada admite outra, com id próprio e pedido novo |
| IQ-09 | Nos canais em que o contrato proíbe texto livre externo, ele não é gravado, e o motivo continua visível para a pessoa |
| IQ-10 | Configuração, domínio, host ou motor não relaxam os anteriores |

## 6. Cenários mínimos

Os resultados supõem satisfeitas as outras condições. O modelo do núcleo usa termos genéricos; os de Orca e GitHub ficam com a integração.

| ID | Situação | Esperado | Dono |
| --- | --- | --- | --- |
| CQ-01 | Reserva atual, sem tentativa | Uma tentativa, uma vez | núcleo |
| CQ-02 | A geração muda durante a rechecagem | O início da requisição antiga é recusado; a nova reserva fica intacta e depois inicia uma vez | núcleo |
| CQ-03 | Outra conexão começa antes do fechamento | O fechamento é recusado; o recibo ainda é aceito | núcleo |
| CQ-04 | O fechamento termina antes do início | O início é recusado, sem tentativa | núcleo |
| CQ-05 | Reabertura antes de um fechamento tardio | O fechamento antigo é recusado | núcleo |
| CQ-06 | Só uma observação muda a revisão | A geração continua a mesma, e o início não é impedido por isso | núcleo |
| CQ-07 | Tentativa incerta, sem prova | Nada é repetido; o recurso continua ocupado | núcleo |
| CQ-08 | A autorização vence durante leitura ou reserva | O início não é chamado; o que se provou não iniciado é encerrado | integração |
| CQ-09 | O terminal não é do Run da tarefa | Recusa, sem reserva | integração |
| CQ-10 | Run ou lista ilegível ou incompleta | "Não conferido"; as outras guardas continuam | integração |
| CQ-11 | Modelo fora da lista completa | OpenCode recusa; agy avisa | integração |
| CQ-12 | Recusa com `effectsApplied` igual ao `false` do JSON | `not_committed`, com quem disse | integração |
| CQ-13 | `effectsApplied` 0, nulo ou ausente, ou envelope que não é recusa | `uncertain` | integração |
| CQ-14 | A autorização vence ao conectar | Nada é reservado nem enviado | integração |
| CQ-15 | Vence ao reservar, obter a credencial ou montar o pedido | Nada é enviado; a chamada fica como não enviada | integração |
| CQ-16 | O envio pode ter ocorrido e a resposta se perdeu | Dúvida gravada; nenhum reenvio | integração |
| CQ-17 | Chamada não enviada, com pedido novo e autorizado | Outra chamada, com outro id; entre concorrentes, só uma | núcleo e integração |
| CQ-18 | Notas, avisos ou erro externo | Não decidem, não escondem o motivo e não são gravados onde é proibido | integração |
| CQ-19 | Recuperação depois de mudar a identidade ou a revisão | Nada de outra tentativa, geração ou operação é alterado | núcleo |
| CQ-20 | Resposta incompatível ou falha de leitura | Desconhecido, nunca fato positivo | integração |
| CQ-21 | A geração muda sem que o concorrente tenha criado tentativa | Como CQ-02 | núcleo |
| CQ-22 | A geração muda entre a reabertura e a nova tentativa de quem reabriu | Como CQ-02; vale para a repetição pedida por um domínio | núcleo, exercitado pelo domínio documental |

Cada fronteira tem a sua matriz pequena. Não há matriz única: as interações entre fronteiras são conferidas por sequência.

## 7. Requisitos e conclusão

| ID | Exigido |
| --- | --- |
| QS-01 | Inventário e baseline reexecutados sobre a base integrada |
| QS-02 | Mecanismo no núcleo, sem dependência reversa nem palavra de domínio, e sem ser importado em execução |
| QS-03 | Matriz com cobertura, exclusividade ou precedência, valores inválidos e linhas inalcançáveis, cada falha com teste |
| QS-04 | CLIPS só por `sawe.rules`, com os mesmos limites, versões e digests |
| QS-05 | Exploração limitada, sem repetir estados, que acha uma violação que nenhuma linha isolada mostra |
| QS-06 | Contraexemplo com caso, regra ou invariante, esperado e observado; `inconclusive` reprova |
| QS-07 | IQ-01 a IQ-10 e CQ-01 a CQ-22 rastreados a testes; os de concorrência, no journal real com duas conexões |
| QS-08 | Todas as tabelas normativas versionadas conferidas pelo mecanismo, com os IDs e resultados atuais; um recorte do F03 de software com dimensões declaradas |
| QS-09 | Uso real no software, numa fronteira do Orca e no exemplo documental. O último consumidor entra sem mudar o núcleo |
| QS-10 | Projeção, paridade, transição, concorrência e integração em testes separados; mutações dos dois lados |
| QS-11 | Resultado com a identidade do §3, sem segredo nem saída externa real |
| QS-12 | Superfície pública, formato do journal, digests das regras e golden PDDL sem mudança |
| QS-13 | Tempo e contagens medidos; orçamento de CI fixado depois da baseline |
| QS-14 | Uma página curta: como acrescentar um caso e como repetir um contraexemplo |
| QS-15 | O gate é a suíte que já existe na CI. Nenhum workflow nem serviço novo |
| QS-16 | Os itens do checkpoint #125 classificados na entrada e na saída, sem fechamento implícito |

**Concluída** quando os dezesseis tiverem evidência no commit integrado, com CI, Compatibility e wheel qualificada, e o mantenedor aceitar. A PR C, o teste real e a publicação da 1.2.0 não são condição: dependem desta conclusão.

**Um defeito real achado pelo mecanismo** é relatado e corrigido em PR própria, pelo ciclo normal. Não entra escondido num lote desta SEP.

## 8. Mutações mínimas

Uma por vez, em cópia descartável.

| ID | Mutação | Quem tem de falhar |
| --- | --- | --- |
| MQ-01 | Tirar a guarda de geração do início | CQ-02, CQ-21, CQ-22 |
| MQ-02 | Ler a última tentativa fora da transação do fechamento | CQ-03, no harness |
| MQ-03 | Tratar desconhecido como falso ou verdadeiro | CQ-10, CQ-20 |
| MQ-04 | Tirar a conferência da validade depois da reserva ou antes do envio | CQ-08, CQ-15 |
| MQ-05 | Tratar 0 como `false` | CQ-13 |
| MQ-06 | Permitir outra chamada depois de uma incerta | CQ-16, CQ-17 |
| MQ-07 | Ignorar identidade ou revisão na recuperação | CQ-19 |
| MQ-08 | Gravar o texto externo | CQ-18 |
| MQ-09 | Tirar, duplicar ou sobrepor uma linha de tabela | a matriz |
| MQ-10 | Trocar a conclusão de uma regra CLIPS | a comparação |
| MQ-11 | Tratar limite atingido como aprovação | a exploração e a intercalação |
| MQ-12 | Usar o observado como esperado, ou importar um domínio no núcleo | a contraprova; `test_packaging` |
| MQ-13 | Uma regra de domínio relaxar um invariante do núcleo | a exploração |

Uma mutação equivalente é justificada, não contada como detectada.

## 9. Decisões

| ID | Decisão | Estado |
| --- | --- | --- |
| D-SEP3-1 | A infraestrutura de qualificação é pré-requisito da expansão da SEP-0002 a novos domínios. Correções de defeito e segurança não esperam por ela | Proposta |
| D-SEP3-2 | O mecanismo tem quatro peças (matriz, comparação, exploração e intercalação) e reusa `sawe.rules`. Sem interface de oráculo, DSL nem registro | Proposta |
| D-SEP3-3 | Modelo, oráculo, projeção e execução são separados. Nenhum resultado de qualificação autoriza ou inicia efeito | Proposta |
| D-SEP3-4 | Toda exploração declara limites, e o que faltou é `inconclusive`, que reprova | Proposta |
| D-SEP3-5 | `sawe.qualification` é experimental e não é importado em execução | Proposta |
| D-SEP3-6 | Tabelas, regras e modelos ficam com o dono: núcleo, software, integração ou outro domínio | Proposta |
| D-SEP3-7 | Os lotes desta SEP não mudam módulos existentes de `src/`. Se um consumidor provar que isso é necessário, o lote para e a mudança é decidida à parte | Proposta |
| D-SEP3-8 | Ordem: PR B, esta SEP, PR C, release 1.2.0 com as três PRs | Proposta |
| D-SEP3-9 | A #125 continua aberta e registra a classificação de entrada e de saída | Proposta |
