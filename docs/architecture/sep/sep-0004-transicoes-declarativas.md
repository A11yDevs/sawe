# SEP-0004 — Transições declarativas e coordenação contextual

**Estado:** aceita. O mantenedor ratificou as decisões do §8 em 27/12/2026, no merge da PR que trouxe esta SEP ([#141](https://github.com/A11yDevs/sawe/pull/141)). A conclusão segue o §7.
**Horizonte:** depois da conclusão da [SEP-0003](sep-0003-qualificacao-simbolica.md) e antes da próxima release, pela D-SEP3-24. Não reserva versão e não pressupõe quebra de compatibilidade.
**Relação:** [SEP-0002](sep-0002-extensibilidade.md) · [SEP-0003](sep-0003-qualificacao-simbolica.md) · [current.md](../current.md) (estado implementado) · [especificação, protótipo e lotes](../../specs/sep-0004/especificacao.md)

## 1. Objetivo

O SAWE decide em vários lugares o que pode ser feito a seguir com uma operação. Parte dessas decisões está em condicionais de Python, junto de leitura e de escrita, e cada domínio ou host novo as reescreve. A sessão que coordena, por sua vez, só tem regras de texto do host: elas liberam ou negam um comando pelo que está escrito, qualquer que seja o estado da operação.

Esta SEP cria uma máquina de estados estendida (EFSM) pequena, escrita como dado, que responde a uma pergunta: **neste estado, com estes fatos, esta ação é admissível?** E a usa em um caso concreto: a coordenação por papel ([#120](https://github.com/A11yDevs/sawe/issues/120)).

**O que muda para quem usa.** Quem coordena deixa de confirmar consultas e registros locais que o estado admite, e recebe o motivo quando não admite. Despachar, publicar, encerrar, recuperar e autorizar continuam com uma pessoa.

**Não objetivos:** outro planejador, policy engine, provador ou DSL; substituir PDDL, CLIPS, Rego ou o journal; migrar todas as decisões de Python; formato público de máquina; mudar o formato do journal; conceder autorização; ser sandbox de processo; workflows distribuídos; adotar Z3 ou exigir Java na execução; definir a versão da próxima release.

## 2. Quem decide o quê

| Pergunta | Quem responde | O que não faz |
| --- | --- | --- |
| O que convém fazer? | PDDL e `sawe.transitions` | Não autoriza nem comprova |
| O que foi observado, e quão certo é? | Observadores e CLIPS | Não escolhe a ação |
| O estado admite esta ação? | A EFSM | Não autoriza, não executa e não guarda estado |
| Este papel pode, neste contexto? | OPA/Rego | Não vence uma recusa da EFSM nem do núcleo |
| Uma pessoa autorizou este efeito? | A autorização exata que já existe | Não vem de estado, plano ou papel |
| O que aconteceu, e em que ordem? | O journal, única autoridade persistente | Não conhece máquinas |
| A regra escrita está certa? | Tabelas, TLA+/TLC, testes e mutações | Fora da execução |

As condições são somadas: basta um "não" ou um "não se sabe" para não agir. O núcleo não conhece nome de host, de provedor, nem de objeto de um domínio.

## 3. A máquina

- **Documento.** Identidade, versão, estados, estados terminais, fatos com os seus valores possíveis, eventos e transições. Cada transição tem identidade, evento, origens, guarda, destino opcional e nomes de efeitos.
- **Guarda.** Uma conjunção: cada fato citado tem um dos valores listados. Sem expressão, negação, aritmética, tempo, texto livre ou chamada. O que exige cálculo (prazo, digest, comparação de revisões) é projetado antes, por função nativa, em um fato com valores finitos.
- **Desconhecido.** Um fato ausente não tem valor. Ele nunca satisfaz nem viola uma guarda.
- **Determinismo.** Duas transições do mesmo evento e da mesma origem têm de se excluir por algum fato. O documento que não garante isso é recusado inteiro na leitura. Por isso não há precedência, e a ordem do arquivo não muda a resposta.
- **Resposta.** Uma de três: `admitted`, com a transição; `refused`, com os fatos que não servem; `unknown`, com os fatos que faltam. Documento inválido, estado, evento, fato ou valor não declarado são erro, e nunca uma resposta.
- **Estados terminais** não têm saída.
- **Efeitos** são nomes. Quem os executa é uma função registrada em código, e a máquina não a chama.
- **Estado.** A máquina não o guarda. Quem pergunta lê o estado do journal, com a revisão, e grava com ela.
- **Identidade.** Um digest do conteúdo lido. Comentários e ordem das chaves não o mudam; uma mudança de significado muda. O digest diz qual máquina respondeu, e não que ela está certa nem que algo foi autorizado.

**Formato.** JSONC estrito, lido e conferido por código nativo. O JSON Schema descreve a mesma forma e é usado só no desenvolvimento e na CI, com teste de que os dois concordam. As máquinas são arquivos do pacote do dono, nomeados em código, como os módulos de regras. Um perfil não aponta para uma máquina nem altera uma.

## 4. A mediação de um papel

Um pedido passa, nesta ordem, por:

1. **Classe da ação**, definida em código: consulta, registro local ou sensível. Uma ação sensível nunca é de um papel que coordena, diga o que disser a configuração. A resposta traz o comando que a pessoa pode executar.
2. **Papel.** O perfil lista as ações do papel. A lista só restringe.
3. **Máquina**, quando há operação, sobre o estado e os fatos observados agora. Um registro que ainda não tem operação, como o de uma Work Unit ou de uma execução iniciada fora, não tem estado a julgar: valem a classe, o papel, a política e as guardas do journal.
4. **Política**, sobre os mesmos fatos, com o papel, a identidade observada do agente, a revisão e a identidade da máquina. Ação que a política não conhece é recusada.
5. **Gravação** com a revisão do que foi julgado, quando há operação. Se algo foi gravado no intervalo, tudo é observado e julgado mais uma vez. Na segunda, o pedido é recusado.

O papel é declarado por quem pede, e isso não é identidade. A identidade observada entra como `expected`, `another` ou desconhecida.

**O que fica fora.** A mediação vale para o que passa por ela. Outro processo, um shell, um arquivo de configuração adulterado e o uso direto de outros comandos não passam. As regras do host continuam, como segunda defesa, e não são sandbox.

**O intervalo que não se fecha.** O journal protege o que é gravado nele. A política e o mundo externo podem mudar depois da última conferência. Para um registro local, a consequência é um registro feito sob a política de instantes antes. Para um efeito externo, valem as conferências do último ponto antes do envio, que já existem, e o intervalo restante é declarado.

## 5. Invariantes preservados

| ID | Invariante |
| --- | --- |
| IE-01 | O journal é a única autoridade persistente. As IQ-01 a IQ-08 da SEP-0003 continuam, e nenhuma transição do journal passa a depender de uma máquina |
| IE-02 | Desconhecido nunca vira permissão, nem recusa por falsidade |
| IE-03 | Admissível não é autorizado. Nenhuma máquina, plano, papel ou perfil cria autorização |
| IE-04 | Uma configuração não relaxa guarda do núcleo nem muda a classe de uma ação |
| IE-05 | Um efeito possivelmente ocorrido não é repetido |
| IE-06 | O que foi julgado sobre uma revisão só é gravado nela |
| IE-07 | Texto externo não entra na máquina, no digest nem no journal por ela |
| IE-08 | A CLI, os perfis, os digests, a IR, o PDDL e o formato do journal que existem continuam válidos |

## 6. Requisitos

Os requisitos EF e CO são os do despacho do mantenedor, precisados aqui.

| ID | Exigido |
| --- | --- |
| EF-01 | A semântica do §3, com limites de tamanho declarados. Nada do documento é executado |
| EF-02 | Resposta tipada, com os três resultados separados de erro. `false`, `0` e ausente são diferentes |
| EF-03 | A máquina não tem estado. A gravação leva a revisão julgada, e a mudança dela é detectada na transação do journal |
| EF-04 | Efeitos externos seguem os contratos de tentativa, chamada e recibo que existem. O intervalo externo é declarado |
| EF-05 | JSONC estrito e JSON Schema fora da execução, com concordância testada e identidade semântica |
| EF-06 | A separação do §2. Cada decisão tem um dono. Onde a mesma condição é conferida duas vezes de propósito, a razão está escrita |
| EF-07 | Outro domínio usa o mesmo interpretador sem mudar `sawe` |
| EF-08 | Cada decisão migrada tem paridade completa com o código que sai, no mesmo lote. Dois executores não ficam |
| EF-09 | Nenhuma mudança em saída, perfil ou journal que não esteja decidida |
| CO-01 | Papel declarado, perfil pretendido e identidade observada são três coisas. Outra identidade não grava; desconhecida não alcança efeito sensível |
| CO-02 | O papel é declarado no perfil, sem nome de host, e o adaptador traduz para o host o que ele consegue expressar |
| CO-03 | Quando há operação, máquina e política julgam o mesmo contexto versionado, e as duas têm de permitir. Sem operação, a política julga sozinha, e o pedido diz isso a ela |
| CO-04 | Cada comando tem uma classe, pelo que ele de fato faz |
| CO-05 | Consulta permitida não pede confirmação. Ação sensível mantém o controle de hoje |
| CO-06 | O ponto de verificação do §4 e a lista do que fica fora |
| CO-07 | Mudança de revisão, geração, alvo, papel, política ou máquina entre julgar e gravar leva a novo julgamento ou recusa, exceto o intervalo declarado no §4 |
| CO-08 | A resposta traz motivo, transição, identidade da máquina e fatos que faltam, sem texto externo |
| CO-09 | O arquivo de regras de hoje continua, sem relaxamento |
| CO-10 | O mesmo caso roda com o host existente e com um host de teste. O de teste prova a fronteira, e não o comportamento de outro produto |

## 7. Conclusão

A SEP está concluída quando:

1. o interpretador está em `sawe`, com pelo menos dois consumidores reais: um de software e o exemplo documental. **Sem o segundo consumidor, ele sai;**
2. a decisão que ele substituiu não existe mais em Python, e a paridade completa ficou como tabela do contrato;
3. a #120 está entregue pelos critérios da especificação, com os cenários e as mutações;
4. o modelo da mediação está no gate formal, com as testemunhas de que algo é feito;
5. a compatibilidade, a wheel e os orçamentos estão conferidos no commit integrado;
6. o mantenedor fez o piloto supervisionado e aceitou.

Aprovar o modelo formal ou gerar um arquivo de regras não conclui a #120.

## 8. Decisões

| ID | Decisão | Estado |
| --- | --- | --- |
| D-SEP4-1 | A EFSM responde só à admissibilidade. Não autoriza, não executa e não guarda estado | Ratificada pelo mantenedor, 27/12/2026, no merge da [#141](https://github.com/A11yDevs/sawe/pull/141) |
| D-SEP4-2 | O interpretador é nativo e restrito ao fragmento do §3, sem dependência nova. Uma biblioteca é reavaliada se um caso real pedir hierarquia, paralelismo ou tempo | Ratificada pelo mantenedor, 27/12/2026, no merge da [#141](https://github.com/A11yDevs/sawe/pull/141) |
| D-SEP4-3 | Ambiguidade é erro de leitura. Não há precedência entre transições | Ratificada pelo mantenedor, 27/12/2026, no merge da [#141](https://github.com/A11yDevs/sawe/pull/141) |
| D-SEP4-4 | As máquinas são JSONC estrito dentro do pacote do dono, com leitor nativo. `jsonschema` continua só no desenvolvimento. O formato é interno, sem promessa de compatibilidade | Ratificada pelo mantenedor, 27/12/2026, no merge da [#141](https://github.com/A11yDevs/sawe/pull/141) |
| D-SEP4-5 | As transições do journal ficam onde estão e não são geradas de uma máquina. A decisão de encerramento por observação (`sawe.managed`) só migra se um lote mostrar ganho | Ratificada pelo mantenedor, 27/12/2026, no merge da [#141](https://github.com/A11yDevs/sawe/pull/141) |
| D-SEP4-6 | O primeiro uso é a decisão, só de leitura, sobre que comandos oferecer para uma operação. O segundo é a mediação da #120 | Ratificada pelo mantenedor, 27/12/2026, no merge da [#141](https://github.com/A11yDevs/sawe/pull/141) |
| D-SEP4-7 | A classe de uma ação é código. Despacho real, publicação, encerramento, recuperação, autorização e mudança de configuração nunca são de um papel que coordena | Ratificada pelo mantenedor, 27/12/2026, no merge da [#141](https://github.com/A11yDevs/sawe/pull/141) |
| D-SEP4-8 | A mediação tem uma entrada própria e restrita, separada da CLI pública, e a política é Rego com nomes de ação novos. A forma final da entrada e do campo no perfil é decidida na PR da #120 | Ratificada pelo mantenedor, 27/12/2026, no merge da [#141](https://github.com/A11yDevs/sawe/pull/141) |
| D-SEP4-9 | Registros locais que o Coordinator já faz sem confirmação continuam assim quando a identidade dele não pôde ser observada, e a resposta diz que ela é desconhecida. Com outra identidade observada, são recusados. Vale só para o `sawe-role`: no caminho novo da SEP-0005, uma identidade desconhecida não faz registro algum (D-C0-12, [#173](https://github.com/A11yDevs/sawe/pull/173)) | Ratificada pelo mantenedor, 27/12/2026, no merge da [#141](https://github.com/A11yDevs/sawe/pull/141) |
| D-SEP4-10 | O modelo da mediação, a tabela do contrato e os testes do código real são três evidências. O interpretador não gera o modelo que o qualifica | Ratificada pelo mantenedor, 27/12/2026, no merge da [#141](https://github.com/A11yDevs/sawe/pull/141) |

A [SEP-0005](sep-0005-reflective-composable-capabilities.pt-br.md) substitui a D-SEP4-8 quanto ao mecanismo de entrada (D-SEP5-15, ratificada como direção em 28/12/2026, no merge da [#160](https://github.com/A11yDevs/sawe/pull/160)). A troca não está autorizada nem feita: enquanto a retirada do `sawe-role` não for qualificada, a D-SEP4-8 vale como está. As outras decisões desta tabela não mudam. A [SEP-0006](sep-0006-delimitacao-de-responsabilidade.md), proposta, retira o `sawe-role` na 1.4.0: se ratificada, encerra a D-SEP4-8 e a D-SEP4-9, e mantém a D-SEP4-7.
