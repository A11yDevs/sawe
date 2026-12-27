# SEP-0003 — Infraestrutura genérica de modelagem e qualificação simbólica de workflows

**Estado:** concluída. O mantenedor ratificou as decisões do §9 a partir de 26/12/2026, no merge da PR que trouxe esta SEP ([#126](https://github.com/A11yDevs/sawe/pull/126)), e aceita a conclusão do §7 no merge da PR que muda este estado. A evidência está na [saída](../../specs/sep-0003/especificacao.md#5b-saída-da-sep).
**Emenda de 27/12/2026:** o TLC passa a verificador oficial dos modelos de transição, com um marco formal antes do lote Q3. O que mudou está no §10; as decisões D-SEP3-12 a D-SEP3-15 foram ratificadas no merge da [#130](https://github.com/A11yDevs/sawe/pull/130).
**Segunda emenda de 27/12/2026:** um piloto de tabelas escritas em JSONC, conferidas por JSON Schema, entra antes do lote Q3. O que mudou está no §11; as decisões D-SEP3-16 a D-SEP3-20 foram ratificadas no merge da [#132](https://github.com/A11yDevs/sawe/pull/132).
**Terceira emenda de 27/12/2026:** a ordem depois desta SEP muda: a SEP-0004 vem antes da próxima release. O que mudou está no §12; a decisão D-SEP3-24 foi ratificada no merge da [#141](https://github.com/A11yDevs/sawe/pull/141).
**Horizonte:** depois da PR B da 1.2.0 e antes da PR C, conforme o [checkpoint #125](https://github.com/A11yDevs/sawe/issues/125). Não reserva versão, não pressupõe 1.3.0 nem 2.0.0.
**Relação:** [SEP-0001](sep-0001-escopo-1.0.0.md) · [SEP-0002](sep-0002-extensibilidade.md) · [current.md](../current.md) (estado implementado) · [especificação dos lotes](../../specs/sep-0003/especificacao.md)

## 1. Objetivo

O SAWE já qualifica decisões com tabelas normativas, regras CLIPS, paridade e mutações. Cada assunto, porém, reescreve a enumeração, a conferência de cobertura e a comparação, e nenhum explora sequências de eventos. O custo aparece em comportamentos concorrentes: cada rodada de revisão descobre mais uma combinação.

Esta SEP cria um mecanismo comum, pequeno, para:
- declarar situações e conferir que toda combinação está classificada;
- comparar o esperado com o observado, com contraexemplo;
- explorar sequências limitadas de eventos e conferir invariantes em cada estado;
- executar o código real de dois atores em todas as ordens entre as suas transações, com journal temporário;
- verificar com o TLC os modelos de transição, escritos em TLA+, e fazer no código real cada passo que eles preveem;
- experimentar, em duas tabelas que já existem, a escrita em JSONC com JSON Schema.

Um domínio novo deve acrescentar só o que é dele: dimensões, tabela, regras, modelo, propriedades e a ligação dos eventos ao seu código.

**Não objetivos:** outro executor de regras; um verificador de modelos próprio; exigir TLC, Z3 ou Java de quem instala ou usa o SAWE, ou de quem roda a suíte base; traduzir automaticamente regras CLIPS, políticas Rego ou código; mudar `sawe.rules`; levar a lógica transacional ou as políticas Rego para tabelas; DSL universal, ontologia, plugins ou formato público (o perfil JSONC do piloto é experimental e só dos testes); metodologia ou presets da SEP-0002; provar ausência de defeitos por exploração finita; usar qualquer resultado de qualificação para autorizar ou iniciar um efeito; escolher a linguagem declarativa de execução, que é assunto da futura SEP-0004.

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
| Explorador em Python (`explore`) | Retirado no Q2-C ([#133](https://github.com/A11yDevs/sawe/pull/133)), com o critério da D-SEP3-13 atendido. Foi a referência transitória do Q2 |
| TLC, sobre modelos em TLA+ | Verificador oficial dos modelos de transição: invariantes, progresso sob hipótese declarada, repousos e o grafo de passos. Não diz nada do código que o modelo descreve |
| Intercalação (`interleave`) | Roda o código real em todas as ordens dos passos marcados. Não cobre quedas nem o que acontece dentro de uma transação |
| Z3 | Não adotado; reabre pelo critério da D-SEP3-15. Responde a uma pergunta lógica sobre um universo declarado. Não conta casos nem mostra que um estado é alcançável |
| JSON Schema, sobre tabelas em JSONC | Confere a forma do documento. Não diz se a tabela é completa nem se a decisão está certa: isso é da matriz e da comparação. Só nos testes, no piloto do Q2-D |
| SQLite | Decide, numa transação, o que depende do estado atual |
| Rego, PDDL | Admissibilidade; planejamento |

Um modelo de domínio ou de integração pode acrescentar invariantes. Não pode retirar nem relaxar os do núcleo.

## 3. Contrato mínimo

Quatro peças pequenas, tiradas do protótipo. Cada uma só fica se tiver dois consumidores reais.

| Peça | Recebe | Responde |
| --- | --- | --- |
| **Matriz** | dimensões finitas; linhas com condições, exclusivas ou por precedência declarada | a linha de cada combinação; contagem por linha; lacunas, sobreposições, valores fora da dimensão, IDs repetidos e linhas que nada alcança |
| **Comparação** | os casos obrigatórios, com o esperado; todas as respostas observadas, com o caso de cada uma | divergências: resposta diferente, ausente, repetida ou de um caso que não foi pedido. `false`, `0` e nulo são diferentes |
| **Exploração** | modelo com estado inicial e transições, propriedades com nome, limites | estados e transições vistos; se terminou dentro dos limites; violações, com a sequência que leva a elas. É feita pelo TLC |
| **Intercalação** | atores que chamam o código real e param em pontos marcados; o que conferir depois de cada passo; limite de ordens | quantas ordens executou; se foram todas; a primeira ordem que viola |

**Modelo de transições.** Declara o estado inicial, as variáveis e os seus valores, os eventos com o ator, as guardas, o que cada evento muda, os invariantes com nome e as hipóteses sobre o ambiente. É um modelo para qualificar, não um motor de execução. Uma propriedade de progresso declara de que hipótese depende e nunca exige que uma operação incerta se resolva sem prova ou autorização.

**Estratégia.** Um comportamento de transição é modelado em TLA+ e verificado pelo TLC. A matriz é conferida por enumeração. Não há registro de ferramentas, formato comum nem conversor: o que se compartilha é o significado dos eventos e do resultado.

**Python na qualificação.** Fica com o que é infraestrutura ou toca o código real: comparação, projeção, ligação de eventos a pedidos, repetição dos passos, intercalação e leitura do que a ferramenta disse. Uma função de transição escrita em Python que repita a semântica de um modelo é exceção, com motivo, recorte e destino escritos.

**Resultado.** Só há três: `approved`, `violated` e `inconclusive`. Um limite atingido, um ator que não responde ou nenhum caso comparado é `inconclusive`. O gate só aceita `approved`. Um harness em que algum ator não fez nada também é `inconclusive`. Uma falha do motor de regras ou do harness reprova, e nunca é relatada como violação de um invariante. Uma violação comprovada continua violação, mesmo que outro limite seja atingido.

**Gate formal.** Exige o TLC, numa lane própria da CI. Nela, ferramenta ausente, tempo esgotado, saída que não se entende, propriedade não executada, universo vazio, identidade diferente ou busca incompleta reprovam. A suíte base, a instalação e a wheel não dependem dele.

**Resultado de uma ferramenta externa.** Guarda o que ela disse, a pergunta feita e o que a resposta significa para a propriedade. O código de saída sozinho não basta. `sat` é bom quando se pergunta se uma linha é alcançada, e ruim quando se pergunta se há lacuna. `unknown`, tempo esgotado, ferramenta ausente ou saída que não se entende é `inconclusive`. Antes de uma propriedade universal, confere-se que o universo não é vazio.

**Oráculo.** É uma função. Não há interface nem registro próprios: quem usa CLIPS chama `Rules.conclude` e traduz a conclusão.

**Classes de uma combinação.** Toda combinação é de uma linha. A linha pode concluir que ela é impossível, com o motivo; se um dado de fora pode produzi-la, a recusa também é testada. Desconhecido é um valor declarado da dimensão, com resultado conservador próprio, e nunca é contado como falso. Não explorado nunca é contado como aprovado.

**Identidade.** O resultado leva a versão e o digest da tabela ou do modelo, o traço das regras e os limites. De uma execução externa, também a ferramenta, a versão, o comando, a propriedade, as hipóteses e a base do código; quem reaproveita um resultado confere essa identidade antes. Um digest identifica, não prova. A exploração é em largura e em ordem fixa, sem sorteio; por isso, o primeiro contraexemplo é um dos mais curtos do modelo. De quais resultados ela é exigida, e o que cada um leva, está nas D-SEP3-22 e 23.

A decisão e a identidade saem da mesma cópia, que ninguém altera depois. Dois estados só são o mesmo se todos os valores forem iguais, com o tipo.

**O que uma peça aprova.** Só o que recebeu. A comparação aprova os casos pedidos; que eles são todos os do universo é a matriz que diz. O gate exige os dois.

**Lugar.** Um subpacote `sawe.qualification`, experimental, que nenhum módulo do SAWE importa em execução. As tabelas e os modelos ficam com os testes de cada dono.

## 4. Independência

1. O esperado vem do contrato ou da tabela, nunca do `Journal`, do executor ou do adaptador que será comparado.
2. Se CLIPS é o julgado, a tabela é o oráculo. Se CLIPS é o oráculo, há exemplos escritos à mão e mutações dos dois lados.
3. Uma tabela convertida mecanicamente em regras não prova as regras que gerou.
4. Projeção, regras, transição e escrita são testadas separadamente.
5. Uma transição atômica no modelo é uma hipótese. A intercalação a confere no código, com duas instâncias do journal no mesmo arquivo, sem espera por relógio, e só aceita estados que o modelo também alcança. Isso não basta: também se confere, transição por transição, que o código termina onde o modelo diz, porque dois passos errados podem terminar em estados permitidos. Cada evento do modelo diz a ação real que lhe corresponde, ou que não há nenhuma, e a recusa é conferida pelo motivo. Um passo que diverge é relatado, e nada parte dele.
6. Um modelo certo não prova o código, e um contraexemplo não substitui o grafo: cada passo distinto do modelo verificado é feito no código real. O contraexemplo de uma ferramenta externa é repetido no código real, com a guarda e sem ela. Se não puder ser repetido, diz-se por quê.
7. Dois artefatos gerados da mesma fonte não se confirmam um ao outro.
8. Uma tabela que passa no esquema não está certa por isso. A equivalência com a anterior é conferida contra uma referência fixada antes da migração e contra as regras reais.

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
| QS-05 | Exploração limitada, sem repetir estados nem confundir dois diferentes, que acha uma violação que nenhuma linha isolada mostra. É feita pelo TLC sobre um modelo em TLA+, com propriedades, hipóteses e recorte declarados. Sem tradução automática. *(emendado)* |
| QS-06 | Cada caso obrigatório respondido uma vez, e nenhum outro. Contraexemplo com caso, regra ou invariante, esperado e observado; `inconclusive` reprova; o que a ferramenta disse é distinto do veredito |
| QS-07 | IQ-01 a IQ-10 e CQ-01 a CQ-22 rastreados a testes; os de concorrência, no journal real com duas conexões |
| QS-08 | Todas as tabelas normativas versionadas conferidas pelo mecanismo, com os IDs e resultados atuais; um recorte do F03 de software com dimensões declaradas |
| QS-09 | Uso real no software, numa fronteira do Orca e no exemplo documental. O último consumidor entra sem mudar o núcleo |
| QS-10 | Projeção, paridade, transição, concorrência e integração em testes separados; mutações dos dois lados |
| QS-11 | Resultado com a identidade do §3, sem segredo nem saída externa real |
| QS-12 | Superfície pública, formato do journal, digests das regras e golden PDDL sem mudança |
| QS-13 | Tempo e contagens medidos; cada verificação com o seu orçamento; o de CI, fixado depois da baseline |
| QS-14 | Uma página curta: como acrescentar um caso e como repetir um contraexemplo |
| QS-15 | O gate base é a suíte que já existe na CI, sem ferramenta formal. **Exceção:** o gate formal exige o TLC num job a mais do workflow `CI`, uma vez, em Linux. Nenhum workflow nem serviço novo *(emendado)* |
| QS-16 | Os itens do checkpoint #125 classificados na entrada e na saída, sem fechamento implícito |
| QS-17 | Verificação de modelos qualificada no modelo ampliado do núcleo: propriedades, hipóteses, testemunhas, mutações, cada passo e cada contraexemplo repetidos no código real. A prova de conceito do Q0 fica como histórico *(emendado)* |
| QS-18 | Prova de conceito de solver numa tabela normativa: lacuna, exclusividade, precedência, universo vazio e `unknown`, confrontados com a enumeração. Refeita sobre `1e42d5b`, nas oito tabelas *(emendado)* |
| QS-19 | A instalação, a wheel e a suíte base funcionam sem as ferramentas externas; nada em execução as importa, e o QS-12 continua valendo *(emendado)* |
| QS-20 | A decisão de adotar ou não cada ferramenta registrada, com cobertura por propriedade, custo e limite. Uma prova que não foi feita não conta como aprovada. A decisão é tomada antes do Q3 *(emendado)* |
| QS-21 | Duas tabelas reais (S e H) escritas em JSONC, conferidas por JSON Schema sem rede. Um documento que não vale é erro, com o lugar e o motivo, e nada volta em silêncio ao JSON antigo *(segunda emenda)* |
| QS-22 | Os 72 casos de S e os 8 de H com os mesmos IDs, resultados, contagens e identidade de antes, e a paridade com o CLIPS verde. Cada tabela tem uma só fonte mantida *(segunda emenda)* |
| QS-23 | Nenhuma dependência nova em execução nem na wheel; o custo do piloto medido contra a base *(segunda emenda)* |
| QS-24 | Identidade da configuração: um comentário ou a ordem das chaves não muda a da tabela; uma decisão muda. Nenhum documento inválido nem conferência incompleta aprova *(segunda emenda)* |

**Concluída** quando os vinte e quatro tiverem evidência no commit integrado, com CI, gate formal, Compatibility e wheel qualificada, e o mantenedor aceitar. A PR C, o teste real e a publicação da 1.2.0 não são condição: dependem desta conclusão.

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
| MQ-14 | Escolher a linha com a igualdade do Python, em que `false` é `0` | a matriz |
| MQ-15 | Tirar, repetir, sobrepor ou sombrear uma linha | o solver e a enumeração, com os mesmos achados |
| MQ-16 | Tirar a guarda de geração do modelo externo | o verificador, e o código real sem a guarda |
| MQ-17 | Tratar `unknown`, tempo esgotado, ferramenta ausente, saída ilegível ou universo vazio como aprovação, ou como violação | a leitura do resultado externo |
| MQ-18 | Mudar a tabela, o modelo ou a configuração sem mudar a identidade, usar um resultado de outro modelo, ou comparar um resultado com ele mesmo | a identidade; a contraprova |
| MQ-19 | Numa tabela em JSONC: tirar linha, repetir ID, sobrepor condição, citar dimensão ou valor que não existe, esvaziar o universo, sombrear uma linha | o esquema ou a matriz |
| MQ-20 | Tratar `false`, `0`, nulo e `"false"` como iguais na leitura do documento | os testes do leitor e a comparação |
| MQ-21 | Trocar a decisão de uma linha sem mudar a forma, ou entregar o documento de outra tabela | a identidade fixada e a paridade; o leitor, que sabe qual tabela pediu |
| MQ-22 | Tirar a conferência do esquema, aceitar versão desconhecida ou engolir um erro de leitura | contraprovas próprias |

Uma mutação equivalente é justificada, não contada como detectada. A mesma mutação achada por duas ferramentas é um defeito só.

## 9. Decisões

| ID | Decisão | Estado |
| --- | --- | --- |
| D-SEP3-1 | A infraestrutura de qualificação é pré-requisito da expansão da SEP-0002 a novos domínios. Correções de defeito e segurança não esperam por ela | Ratificada pelo mantenedor, 26/12/2026 |
| D-SEP3-2 | O mecanismo tem quatro peças (matriz, comparação, exploração e intercalação) e reusa `sawe.rules`. Uma ferramenta externa pode complementar a matriz e a exploração, por evidência. Sem interface de oráculo, DSL nem registro de ferramentas | Ratificada pelo mantenedor, 26/12/2026. Emendada pela D-SEP3-12 e pela D-SEP3-13 |
| D-SEP3-3 | Modelo, oráculo, projeção e execução são separados. Nenhum resultado de qualificação autoriza ou inicia efeito | Ratificada pelo mantenedor, 26/12/2026 |
| D-SEP3-4 | Toda verificação declara universo, propriedades, hipóteses e limites. O que faltou é `inconclusive`, que reprova, salvo violação comprovada. Uma redução preserva a propriedade examinada ou é declarada como recorte menor | Ratificada pelo mantenedor, 26/12/2026 |
| D-SEP3-5 | `sawe.qualification` é experimental e não é importado em execução | Ratificada pelo mantenedor, 26/12/2026 |
| D-SEP3-6 | Tabelas, regras e modelos ficam com o dono: núcleo, software, integração ou outro domínio | Ratificada pelo mantenedor, 26/12/2026 |
| D-SEP3-7 | Os lotes desta SEP não mudam módulos existentes de `src/`. Se um consumidor provar que isso é necessário, o lote para e a mudança é decidida à parte | Ratificada pelo mantenedor, 26/12/2026 |
| D-SEP3-8 | Ordem: PR B, esta SEP, PR C, release 1.2.0 com as três PRs | Ratificada pelo mantenedor, 26/12/2026. Emendada pela D-SEP3-24 |
| D-SEP3-9 | A #125 continua aberta e registra a classificação de entrada e de saída | Ratificada pelo mantenedor, 26/12/2026 |
| D-SEP3-10 | A qualificação admite verificadores de modelos externos, fora da instalação e da execução. O modelo e o que ele prova ficam com o dono. TLC é candidato, não requisito | Ratificada pelo mantenedor, 26/12/2026. A última frase é substituída pela D-SEP3-12 |
| D-SEP3-11 | A qualificação admite solvers de restrições externos, nas mesmas condições. Cada resposta é ligada à pergunta, ao universo e ao requisito, e `sat` não prova que um estado é alcançável. Z3 é candidato, não requisito | Ratificada pelo mantenedor, 26/12/2026. Decidida pela D-SEP3-15 |
| D-SEP3-12 | TLA+ é a linguagem dos modelos de transição da qualificação, e o TLC, o verificador oficial. A adoção vale quando o lote Q2-B for integrado com os critérios dele atendidos. O Q3 não começa antes. Se o Q2-B não puder atendê-los, o avanço para, e o mantenedor decide | Ratificada pelo mantenedor, 27/12/2026, no merge da [#130](https://github.com/A11yDevs/sawe/pull/130) |
| D-SEP3-13 | Não se mantém um segundo verificador de modelos. `explore` e a função de transição em Python ficam congelados e saem quando: o grafo do TLC for igual ao deles nas configurações e mutações do Q2; todos os passos e históricos forem feitos no journal a partir do TLC; e cada mutação que eles detectam tiver outro teste que a detecte. `interleave`, `Table`, `compare`, `Report` e `digest` ficam | Ratificada pelo mantenedor, 27/12/2026, no merge da [#130](https://github.com/A11yDevs/sawe/pull/130) |
| D-SEP3-14 | O gate formal é obrigatório e isolado: um job do workflow `CI`, em Linux, em todo push e PR, sem filtro de caminhos e sem reaproveitar resultado. A versão e o digest da ferramenta são fixos | Ratificada pelo mantenedor, 27/12/2026, no merge da [#130](https://github.com/A11yDevs/sawe/pull/130) |
| D-SEP3-15 | Z3 não é adotado: nas oito tabelas e nas mutações, não achou nada que a enumeração não ache, e não dá as contagens. Reabre com uma tabela acima do limite da matriz, uma restrição sobre números ou uma pergunta lógica que a enumeração não termine | Ratificada pelo mantenedor, 27/12/2026, no merge da [#130](https://github.com/A11yDevs/sawe/pull/130) |
| D-SEP3-16 | Para as operações próprias do SAWE, preferem-se funções nativas pequenas, restritas e qualificadas. Ferramentas de qualificação não são dependência de execução, e verificadores gerais não são reimplementados | Ratificada pelo mantenedor, 27/12/2026, no merge da [#132](https://github.com/A11yDevs/sawe/pull/132) |
| D-SEP3-17 | O piloto escreve tabelas em JSONC estrito, conferidas por JSON Schema, e as transforma na `Table` que já existe, com a identidade que já existe. `jsonschema` é dependência só de desenvolvimento. Nada disso é formato público | Ratificada pelo mantenedor, 27/12/2026, no merge da [#132](https://github.com/A11yDevs/sawe/pull/132) |
| D-SEP3-18 | O piloto é o lote Q2-D, depois do Q2-C e antes do Q3-A, só no suporte de testes. Se não atender aos critérios, é retirado, e o mantenedor decide se o Q3-A começa sem ele | Ratificada pelo mantenedor, 27/12/2026, no merge da [#132](https://github.com/A11yDevs/sawe/pull/132) |
| D-SEP3-19 | Forma válida, decisão qualificada, implementação e autorização são quatro coisas. Uma configuração não relaxa invariante nem autoriza efeito, e a evidência independente continua obrigatória | Ratificada pelo mantenedor, 27/12/2026, no merge da [#132](https://github.com/A11yDevs/sawe/pull/132) |
| D-SEP3-20 | Levar JSONC ou as funções nativas à execução é direção para a SEP-0004, que decidirá fragmento, compatibilidade e custo. O journal não muda | Ratificada pelo mantenedor, 27/12/2026, no merge da [#132](https://github.com/A11yDevs/sawe/pull/132) |
| D-SEP3-21 | As fronteiras com o Orca e com o GitHub são conferidas no código real, em cada ponto em que ele pergunta algo a alguém, e não ganham modelo em TLA+ no Q3-A. Reabre se uma fronteira repetir pedidos, dividir estado entre atores fora do journal ou prometer progresso | Ratificada pelo mantenedor, 27/12/2026, no merge da [#136](https://github.com/A11yDevs/sawe/pull/136) |
| D-SEP3-22 | A identidade do §3 é exigida do resultado que pode ser reaproveitado fora da execução que o produziu: o da matriz e o de uma ferramenta externa. `compare` e `interleave` respondem dentro de um teste, sobre o commit em execução, e o resultado deles não é guardado nem reaproveitado; por isso não levam digest nem traço. Reabre se um deles passar a ser gravado ou comparado entre execuções | Ratificada pelo mantenedor, 27/12/2026, no merge da [#139](https://github.com/A11yDevs/sawe/pull/139) |
| D-SEP3-23 | Precisa a D-SEP3-22. O resultado da matriz leva o digest da tabela. Leva o limite só quando ele é ultrapassado, porque só então ele muda a resposta. Não leva o traço das regras, porque a matriz não executa regra nenhuma: o traço é da conclusão que `sawe.rules` devolve a quem a pede | Ratificada pelo mantenedor, 27/12/2026, no merge da [#140](https://github.com/A11yDevs/sawe/pull/140) |
| D-SEP3-24 | Emenda a D-SEP3-8. Ordem: conclusão desta SEP, SEP-0004, qualificação e release quando o escopo novo for aceito. A PR C da 1.2.0 não é feita como estava escrita. Defeitos e segurança não esperam. A versão da release é decisão do mantenedor | Ratificada pelo mantenedor, 27/12/2026, no merge da [#141](https://github.com/A11yDevs/sawe/pull/141) |

## 10. Emenda de 27/12/2026

**Motivo.** Até o Q2, o explorador em Python era o gate das sequências, e o TLC, uma conferência manual do Arquiteto. Cada domínio novo pediria outro modelo escrito em Python, ao lado do formal. O mantenedor decidiu antecipar o verificador maduro e não manter um próprio.

**O que mudou de fato desde o Q0.** O protótipo da emenda mostra que o TLC entrega o grafo inteiro do modelo do Q2, com o nome de cada evento, e que esse grafo basta para fazer todos os passos no journal real ([medidas](../../specs/sep-0003/verificacao/README.md)). Sem isso, o explorador teria de ficar.

| Antes | Depois |
| --- | --- |
| D-SEP3-2: a ferramenta externa complementa a exploração | O TLC faz a exploração (D-SEP3-12). As outras três peças não mudam |
| D-SEP3-10: TLC é candidato | Verificador oficial, depois do Q2-B (D-SEP3-12) |
| D-SEP3-11: Z3 é candidato | Não adotado, com critério para reabrir (D-SEP3-15) |
| QS-05: explorador próprio, confronto externo opcional | Exploração pelo TLC |
| QS-15: nenhuma ferramenta externa obrigatória | O mesmo na suíte base; exceção para o gate formal |
| QS-17, QS-18: provas de conceito | Qualificação no modelo do Q2; Z3 refeito nas oito tabelas |
| QS-19 | Inclui a suíte base |
| QS-20: decisão no Q3 | Decisão antes do Q3 |

**Não mudam:** as IQ, os CQ, as MQ, os outros QS e as decisões D-SEP3-1 e D-SEP3-3 a D-SEP3-9. Na D-SEP3-5, `sawe.qualification` continua experimental e fora da execução. A concordância de dois modelos do mesmo autor confere a escrita, não a intenção: quem julga o código é a repetição no journal real.

## 11. Segunda emenda de 27/12/2026: piloto de tabelas em JSONC

**Motivo.** O mantenedor escolheu a direção: funções nativas pequenas na execução, especificações declarativas na autoria e ferramentas formais na qualificação. Esta SEP só experimenta a parte da autoria, em duas tabelas reais e pequenas. A execução fica para a SEP-0004.

**O que o piloto pode provar.** Que uma tabela existente cabe no formato sem mudar uma decisão, e quanto isso custa. **O que não prova:** que um workflow possa ser declarado assim, que haja ganho de desempenho ou que a decisão escrita esteja certa.

**O que foi conferido na base integrada** (`62c77c0`), com um leitor escrito pelo Arquiteto e os documentos da proposta: os 80 casos, as contagens e as duas identidades são os mesmos, e as tabelas alimentam os testes de paridade com o CLIPS sem outra mudança. O leitor e os esquemas da proposta não servem como estão; o que corrigir está na [especificação do Q2-D](../../specs/sep-0003/especificacao.md#4c-lote-q2-d-piloto-de-tabelas-em-jsonc).

**Perguntas para a SEP-0004,** registradas e não respondidas aqui: que fragmento de estados e transições executar; o que uma guarda pode dizer; como distinguir fato observado, efeito esperado e autorização; como compilar sem que o modelo e o código confirmem um ao outro; como respeitar a transação do journal.

**Não mudam:** as IQ, os CQ, as MQ-01 a 18, os QS-01 a 20 e as decisões D-SEP3-1 a D-SEP3-15. O TLC continua o verificador oficial, e o Z3, não adotado.

## 12. Terceira emenda de 27/12/2026: a SEP-0004 vem antes da release

**Motivo.** A PR C da 1.2.0 geraria mais regras de texto para um host. O mantenedor decidiu tratar antes a coordenação por papel, estado e autorização, na [SEP-0004](sep-0004-transicoes-declarativas.md), para não fazer duas vezes o mesmo trabalho.

| | Antes (D-SEP3-8) | Depois (D-SEP3-24) |
| --- | --- | --- |
| Ordem | PR B, SEP-0003, PR C, release 1.2.0 | Conclusão da SEP-0003, SEP-0004, qualificação e release |
| Release 1.2.0 | Com as três PRs | Adiada. Conteúdo e número são decididos depois do escopo novo aceito |
| [#120](https://github.com/A11yDevs/sawe/issues/120) | Na PR C | Redesenhada na SEP-0004 |
| [#119](https://github.com/A11yDevs/sawe/issues/119) | Na PR C | PR própria e pequena, antes da #120 |
| M-1, M-2 (b), M-3 e a mensagem da M-5 | Na PR C ou a rever | PR própria, sem esperar a SEP-0004 |

O destino de cada item está na [especificação da SEP-0004](../../specs/sep-0004/especificacao.md#2-destino-dos-itens-da-125). Nenhum foi cancelado, e esta emenda não fecha nenhuma issue.

**Não mudam:** os critérios de conclusão desta SEP, com CI, gate formal, Compatibility e wheel; as IQ, os CQ, as MQ, os QS e as demais decisões. O código da SEP-0004 só começa depois da conclusão desta. O desenho e o protótipo descartável puderam vir antes.
