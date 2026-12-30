# SEP-0005 — Arquitetura reflexiva, tipada e componível de capacidades

**Estado:** Aceita como direção, em parte. O mantenedor ratificou as D-SEP5-01, 03, 07, 08, 11 e 15 em 28/12/2026, no merge da [#160](https://github.com/A11yDevs/sawe/pull/160), e as D-SEP5-16 a 19, da emenda, em 29/12/2026, no merge da [#168](https://github.com/A11yDevs/sawe/pull/168). No mesmo dia, o merge da [#173](https://github.com/A11yDevs/sawe/pull/173) concluiu a fatia C0: ratificou as D-SEP5-02, 06 e 13, a parte da D-SEP5-04 sobre chamadas individuais e erros, e as D-C0-5 a 13 (§13.1). Ao autorizar a fatia C2, ainda em 29/12/2026, o mantenedor ratificou a D-SEP5-05 e os pipes de valores da D-SEP5-04, e adiou o lote dela (§13.2). As outras três decisões do §13 continuam propostas. O mantenedor também fez desta SEP a principal iniciativa arquitetural da release 1.3.0 ([#170](https://github.com/A11yDevs/sawe/issues/170)). Ele autorizou a C1 no mesmo dia, e ela está concluída: a release [0.1.0](https://github.com/A11yDevs/ctk/releases/tag/v0.1.0) do CTK, com a prova no SAWE na [#175](https://github.com/A11yDevs/sawe/pull/175). A C2 também está concluída: a release [0.2.0](https://github.com/A11yDevs/ctk/releases/tag/v0.2.0), com a prova no SAWE na [#177](https://github.com/A11yDevs/sawe/pull/177). A primeira parte da C3a foi autorizada em 30/12/2026, com ressalvas; a sua especificação foi ratificada no mesmo dia, no merge da [#178](https://github.com/A11yDevs/sawe/pull/178), e ela está concluída, com o piloto na [#183](https://github.com/A11yDevs/sawe/pull/183) (§13.3). A C3g foi autorizada no mesmo dia, e a sua especificação foi ratificada também em 30/12/2026, no merge da [#184](https://github.com/A11yDevs/sawe/pull/184), com a D-SEP5-14; ela está concluída, na [#185](https://github.com/A11yDevs/sawe/pull/185) (§13.4). As demais fatias aguardam evidência e autorização expressa do mantenedor. Nenhuma é requisito da release 1.2.0.\
**Data:** 28/12/2026; emenda de 29/12/2026, com o Capability Toolkit (CTK), a ergonomia de CLI e SDK, e os providers; segunda emenda do mesmo dia, com as decisões da C0 (§13.1); terceira emenda, com as que abrem a C2 (§13.2); quarta emenda, de 30/12/2026, com as que abrem a primeira parte da C3a (§13.3); quinta emenda, do mesmo dia, com o corte da 1.4.0 (§13.5).\
**Tipo:** Arquitetura e interoperabilidade.\
**Horizonte:** Adoção incremental após a qualificação das fundações pertinentes da SEP-0004; o alvo é a release 1.3.0, com o recorte da D-SEP5-11, como as D-C0-11 e D-C0-13 o mudaram (§11), publicada em 30/12/2026 ([v1.3.0](https://github.com/A11yDevs/sawe/releases/tag/v1.3.0)). Esta proposta não bloqueia os pilotos operacionais existentes.\
**Idioma:** Tradução brasileira do texto canônico em inglês: `sep-0005-reflective-composable-capabilities.md`.\
**Relação:** [SEP-0001](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0001-escopo-1.0.0.md), [SEP-0002](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0002-extensibilidade.md), [SEP-0003](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0003-qualificacao-simbolica.md), [SEP-0004](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0004-transicoes-declarativas.md).

## 1. Resumo

O SAWE (Symbolic Agentic Workflow Engine) deve expor suas funcionalidades públicas por meio de uma interface uniforme, versionada e autodescritiva de capacidades, compartilhada por humanos, agentes baseados em modelos de linguagem, planejadores simbólicos e software convencional. Uma capacidade é uma operação semântica com contratos, condições de admissibilidade e efeitos explícitos, não apenas uma função de linguagem de programação ou um comando de shell.

Esta SEP propõe um registro de capacidades, reflexão, invocação tipada em JSON, uma interface de linha de comando (CLI) componível, um modelo limitado de composição declarativa e adaptadores de transporte, particularmente MCP. Uma composição registrada pode tornar-se uma capacidade. Os motores simbólicos existentes permanecem autoridades dentro de suas respectivas responsabilidades. Planejamento, permissão, autorização humana, execução, observação e comprovação continuam separados.

A parte genérica disso (registro, reflexão, validação, invocação, composição e as projeções para cada interface) é o **Capability Toolkit (CTK)**: um toolkit independente de domínio para construir, estender e operar toolboxes de capacidades interoperáveis, por meio de capacidades computacionais reflexivas, tipadas e componíveis. O SAWE é o primeiro consumidor a qualificar, e a Acessilia Toolbox um segundo consumidor potencial. O CTK é uma biblioteca. Não é um motor de workflow e não autoriza nada. A release [0.1.0](https://github.com/A11yDevs/ctk/releases/tag/v0.1.0) tem o registro, a reflexão, a invocação e a primeira CLI e SDK, e a [0.2.0](https://github.com/A11yDevs/ctk/releases/tag/v0.2.0) acrescenta a composição de consultas.

A direção de longo prazo é um protocolo independente de implementação que também possa servir à Acessilia Toolbox e a outros sistemas. Não se exige outra linguagem universal, motor de workflow distribuído ou ampliação automática de autoridade.

## 2. Contexto e justificativa (rationale)

### 2.1 O SAWE hoje: um núcleo robusto com superfície de interação heterogênea

O SAWE já possui fundações importantes: um núcleo independente de domínio e concebido prioritariamente como biblioteca, um journal durável de operações, contratos versionados de efeitos, inferência com CLIPS, políticas OPA/Rego, planejamento PDDL em modo shadow e um passo guiado explicitamente confirmado e autorizado. O domínio de desenvolvimento de software e um exemplo documental local demonstram a separação de um host específico. O projeto já rejeitou a ideia de que um plano, um adaptador instalado ou um perfil selecionado constitua permissão [S1–S5].

A superfície pública da 1.0.0 estabiliza comandos da CLI, campos JSON, códigos de saída e fronteiras da composição Python. O README utiliza formas específicas de comando como `sawe context TARGET --profile NAME --compact`, `sawe operation show ID`, `sawe plan` e `sawe step`. O protocolo `Runtime` de `sawe.composition` contém explicitamente `options(command, parser)`, `parameters(command, args)` e métodos de runtime nomeados; ele já anuncia capacidades executáveis por adaptador/nome. A CLI utiliza um analisador de argumentos e handlers de comandos que resolvem perfis, vinculam parâmetros e projetam resultados. Portanto, o registro de capacidades já existe, mas a interface pública ainda é parcialmente organizada em torno da sintaxe dos comandos e da composição do host em Python [S1, S2, S6].

A SEP-0002 estabelece que a configuração seleciona componentes registrados, extensões fornecem implementações e o vínculo ação → capacidade → propósito pertence ao domínio. A SEP-0003 estabelece a qualificação simbólica independente, incluindo o TLC como verificador oficial dos modelos de transição em uma trilha específica de CI; seu experimento com JSONC/JSON Schema diz respeito à qualificação, não a um registro geral de runtime. O Z3 não foi adotado naquela SEP. A SEP-0004 introduz uma EFSM declarativa e limitada para admissibilidade de estados e mediação contextual por papel, não um mecanismo novo de autorização ou formato público de máquina. Essas decisões são fundações, não candidatas à substituição [S3–S5].

O problema arquitetural é a **fragmentação da superfície de interação**, não uma falha do núcleo existente:

- Um consumidor precisa aprender gramáticas particulares dos comandos, flags, projeções de saída, funcionalidades disponíveis em cada host e, possivelmente, documentação manual para determinar o que está disponível.
- Novas operações podem exigir alterações no parser, tradução de argumentos, documentação e adaptadores adicionais, mesmo quando seu contrato semântico já existe.
- O nome de um comando ou seu código de saída não expressa, por si só, tipos de entrada/saída, classe de efeitos, requisitos de evidência ou relação com o planejador.
- Padrões textuais de permissão não conseguem expressar de forma confiável toda a decisão contextual de autorização. O trabalho histórico do F03 sobre atribuição, observações incompletas e recibos ambíguos ilustra por que texto de comando e encerramento de processo são evidências insuficientes.
- Descrições mantidas separadamente para CLI, SDK, MCP, planejamento e política podem divergir. Um catálogo tipado torna as correspondências verificáveis, sem justificar a fusão de suas semânticas distintas.
- Com o crescimento dos motores simbólicos e domínios, código Python de integração específico e gramáticas particulares aumentam o custo de extensão. Esse risco deve ser medido, e não presumido em todo comando atual.

O desenho baseia-se na documentação da main e em trechos do código consultados para este rascunho, além dos materiais históricos do F03 do projeto. O índice upstream de SEPs registra a SEP-0003 como concluída e a SEP-0004 como aceita. O README distingue a v1.1.0 publicada da candidata 1.2.0rc1. Esta não é uma auditoria integral nem uma afirmação de que toda funcionalidade aceita esteja implantada operacionalmente. Antes de implementar, congelar e inventariar a base efetiva, incluindo hosts suportados, comandos, schemas, políticas, adaptadores, capacidades e versões instaladas.

### 2.2 Autodescoberta como requisito nativo para agentes

Humanos conseguem ler manuais e aprender as convenções da CLI. Agentes frequentemente precisam descobrir ferramentas desconhecidas em tempo de inferência, selecionar a operação correta, construir uma requisição bem tipada, interpretar erros e decidir o próximo passo. Exigir que o agente carregue previamente um manual crescente ou deduza a semântica de `--help` é frágil e pode consumir contexto desnecessariamente.

Toolformer, ToolLLM e LLMCompiler ilustram os problemas contemporâneos de seleção de ferramentas, construção de argumentos, recuperação de ferramentas relevantes e execução de múltiplas ferramentas [R9–R11]. O MCP já padroniza aspectos importantes de descoberta e invocação [R4]. A demanda, portanto, não é por outra lista proprietária de ferramentas. É por um pequeno **contrato comportamental legível por máquina** que possa ser descoberto sob demanda, compreendido por agentes e humanos, validado por software, composto e mediado pela mesma autoridade através das interfaces.

Um novo agente deve conseguir iniciar seu uso a partir de uma instrução mínima: descobrir capacidades visíveis em seu contexto, descrever uma versão selecionada, validar um payload, invocá-la quando permitido e examinar uma resposta estruturada. A reflexão deve oferecer divulgação progressiva de informação, resumos compactos, exemplos e limitações explícitas; não deve revelar segredos nem tornar-se fonte de autorização.

### 2.3 Objetivos e não objetivos

Objetivos:

- Um identificador semântico e contrato por capacidade, através de CLI, Python/SDK, MCP e futuros adaptadores remotos.
- Uma só CLI, `sawe`, para humanos e agentes. A autoridade vem de um contexto que o host verifica, nunca do nome do executável.
- Reflexão legível por máquina e ajuda humana gerada a partir do mesmo registro.
- Uma só interface, feita primeiro para máquinas e amigável para pessoas: o mesmo contrato e a mesma autoridade, com apresentações que quem chama pede.
- Um SDK fino, funcional e reflexivo, em que uma composição construída em um programa é o mesmo dado declarativo que uma escrita à mão.
- Um toolkit genérico, o CTK, separado de domínio e de host, que uma toolbox nova estende com providers e sem mudar o seu núcleo.
- Entradas, saídas e erros estruturados estritos, versionamento e classificação explícita de efeitos.
- Preferência funcional: entradas explícitas, valores imutáveis, ausência de estado de trabalho mutável oculto, efeitos colaterais controlados e composição reutilizável.
- Composição verificável estaticamente quando viável, sempre com validação em runtime, e integração com planejamento e qualificação simbólicos existentes.
- Compatibilidade incremental, extensão independente de domínio e interoperabilidade verificável entre projetos.

Não objetivos: substituir Python, journal, PDDL, CLIPS, Rego ou EFSM; prometer efeitos remotos exatamente uma vez; desenvolver uma linguagem de shell, avaliador de propósito geral, carregador arbitrário de plugins, gerenciador universal de pacotes, catálogo remoto com instalação automática, framework de injeção de dependências, coordenador de transações distribuídas ou motor persistente de metodologia; tornar Docker, MCP, Java, Z3, um planejador externo ou um serviço de rede obrigatórios na instalação base; ampliar retroativamente a autonomia dos agentes ou reivindicar originalidade científica; publicar um padrão ou uma RFC agora.

### 2.4 Por que um toolkit separado

Um registro, um validador, um gerador de ajuda e um compositor não têm nada do SAWE. Escritos dentro dele, seriam escritos de novo pela próxima toolbox, e duas implementações do mesmo contrato passariam a divergir no que mais importa: os tipos, os resultados e as recusas. Separados, com uma fronteira que se testa pelos imports, uma capacidade nova traz o seu contrato e a sua implementação, e não um parser, um texto de ajuda e um adaptador por transporte.

Isto é uma hipótese com custo. Um toolkit feito para um só consumidor pode abstrair a coisa errada, e um segundo repositório tem versões, releases e compatibilidade próprias. Por isso a C0 mede antes de qualquer separação, o ganho é contado por capacidade acrescentada e não por linhas removidas (RC-18), e há um caminho de volta se a fronteira não se sustentar (§10.1).

## 3. Conceitos e modelo semântico

| Conceito | Significado nesta SEP |
| --- | --- |
| Função | Mapeamento computacional de entradas a um resultado; uma função pura é determinística e não produz efeito colateral externamente observável para entrada e implementação/configuração fixas. |
| Capacidade | Operação semântica nomeada, versionada e enquadrada por contratos de entradas, resultados, erros, efeitos e condições de execução. Pode ser implementada por função, adaptador, serviço ou composição. |
| Toolbox de capacidades | Instância lógica de um catálogo configurado de capacidades e providers, ligada a um host e às suas políticas. Não é necessariamente um processo, um serviço ou um contêiner. |
| Capability Toolkit (CTK) | A biblioteca genérica e reutilizável proposta, com que toolboxes são construídas e operadas, e a implementação de referência do protocolo. Não é uma toolbox. |
| Protocolo de capacidades | Aquilo em que duas implementações independentes precisam concordar para interoperar (§5.4). É experimental, e não um padrão aberto. |
| Provider (provedor) | Pacote ou módulo confiável que fornece definições, tipos, bindings e implementações, e que um host registra explicitamente. |
| Port (porta) | Contrato estrutural pelo qual o núcleo pede algo que não sabe fazer: resolver um contexto, mediar, executar. |
| Adaptador | Integração técnica confiável que implementa um port ou traduz um transporte. Não é a identidade semântica da capacidade. |
| Binding (vínculo) | Resolução explícita e inequívoca de um ID e versão, com seus tipos e semântica, para uma implementação confiável no contexto de um host. |
| Composition Root | O lugar único em que um host monta o registro e conecta providers, contexto, mediação e limites. É uma fronteira de confiança. |
| Ação | Representação de domínio/planejador de uma mudança candidata, com bindings, precondições e efeitos esperados. Uma ação pode referenciar uma capacidade; nem toda capacidade é ação planejável. |
| Propósito | Objetivo pretendido e contrato de efeito de uma operação/tentativa, definidos pelo domínio. |
| Grant (concessão de autorização) | Autoridade derivada de uma identidade confiável ou aprovação humana, delimitada a uma operação permitida específica. Descobrir uma capacidade ou possuir seu nome não constitui grant. |
| Composição | Estrutura validada de fluxo de dados/controle que conecta invocações de capacidades. |
| Reflexão | Inspeção dos contratos registrados e visíveis de capacidades e seus metadados. |
| Principal | Quem age: uma pessoa, uma instância de agente ou um serviço, com quem o atesta e com que garantia. |
| Papel atribuído | As responsabilidades e os limites dados a um principal por configuração confiável. Não é o que o principal diz de si. |
| Perfil de workflow | O perfil atual do SAWE: domínio, política e runtime. Escolher um não dá autoridade. |
| Sessão e delegação | O vínculo entre principal, host e um período de trabalho, com prazo ou revogação quando se aplicam. |
| Escopo | O projeto, alvo, perfil, diretórios e operações dentro dos quais o principal pode pedir. |
| ExecutionContext | Snapshot imutável, para uma invocação, de tudo o que está acima, com a sua proveniência e garantia. |
| CapabilityView | A parte do catálogo único que um contexto pode descobrir e solicitar. |

Para uma capacidade pura, o núcleo computacional pode ser modelado como:

    f : A -> Result<B, Error>

Para uma observação ou mutação, é mais adequado escrever:

    invoke_c : (A, trusted_context, observed_state) -> Outcome<B, Error, Evidence>

Aqui, `A` e `B` são tipos semânticos versionados; o resultado pode representar falha, recusa, pendência ou efeito incerto. Não se pode pressupor invocação total, pura ou determinística. Observações externas dependem de estado e frescor; um serviço pode falhar após o início de um efeito. Evidência não é apenas o valor retornado. O contexto de execução é fornecido/verificado pelo host, não aceito como alegação de autoridade do consumidor.

O termo *capacidade* designa aqui uma operação semântica disponível. Na segurança baseada em capacidades de objeto (object-capability security), uma capacidade frequentemente é uma referência infalsificável que confere autoridade [R15]. Esta SEP não alega que um identificador pontuado tenha essa propriedade: exige autorização explícita e poderá futuramente suportar referências vinculadas de maneira adequada.

Exemplo: `planning.compile@1` pode encapsular uma função pura que compila uma IR congelada em PDDL. `dev.review.publish@1` pode encapsular um adaptador externo que publica uma revisão, com autorização delimitada, tentativa, recibo e reconciliação posterior. Uma função pode ser privada; apenas uma capacidade registrada intencionalmente é pública. Implementações puras são preferíveis quando a semântica permite, mas representar entradas em JSON não torna pura uma capacidade com efeitos.

## 4. Fronteiras e arquitetura

```text
 Humanos / agentes LLM / clientes simbólicos / aplicações
                  |
 CLI / MCP / SDK / transporte remoto opcional
                  |
   ContextProvider do host -> ExecutionContext
                  |
        porta comum de invocação e reflexão
                  |
    registro + validação de tipos + resolução
                  |
    mediação contextual / política / autorização
                  |
    executor: atômico ou composição validada
                  |
         portas e adaptadores confiáveis
                  |
 CLIPS | PDDL | EFSM | OPA | journal | sistemas externos
```

Trata-se de uma decomposição lógica, não de uma obrigação de microsserviços. CLI/MCP são adaptadores, não autoridades separadas. Uma chamada de biblioteca que atravessa a fronteira pública de execução utiliza a mesma mediação. A implementação confiável de uma folha pode chamar funções privadas convencionais, mas não pode encaminhar um efeito externamente visível contornando o plano de controle estabelecido.

| Dono | Responsabilidade |
| --- | --- |
| CTK (D-SEP5-18) | Registro genérico, validação de descritores/contratos, reflexão, serviço de invocação, infraestrutura limitada de composição, as projeções para CLI e SDK, e os ports de contexto, mediação e execução. Sem semântica do SAWE, de um host, de um motor ou de um domínio. |
| `sawe` | Invariantes existentes do journal/segurança, e a mediação que ele conecta àqueles ports. Se a C0 não sustentar um repositório separado, a parte genérica fica por um tempo aqui, em um módulo isolado, sob a mesma regra de imports (§4.2). Sem semântica de GitHub, Orca ou documentos. |
| Pacotes de domínio (p. ex. `sawe_dev`) | Tipos semânticos, definições públicas de capacidades, propósitos, mapeamentos para ações de planejamento, regras de evidência do domínio. |
| Pacotes de integração (p. ex. `sawe_orca`) | Implementações/adaptadores confiáveis, origem e identidade de observações, mediação do host, adaptadores de transporte e recibos específicos de efeito. |
| Composição do host (Composition Root) | Registro explícito de provedores confiáveis e instalados; perfil selecionado, identidade observada, política e contexto de autoridade. |
| Qualificação | Tabelas independentes, modelos, testes, fixtures de conformidade; sem autoridade para invocar efeitos. |

Respeitar a distinção da SEP-0002 entre pacotes instalados, presets, perfis e grants. Nenhum descritor fornecido por usuário pode importar módulos Python, carregar código CLIPS/Rego arbitrário, nomear um executável de shell ou adicionar autoridade dinamicamente. O perfil seleciona e restringe; não pode sobrescrever a classe obrigatória de efeitos da capacidade nem as guardas do núcleo.

### 4.1 Uma só CLI e mediação contextual

Humanos e agentes usam a mesma `sawe`. O que cada um pode ver e fazer depende do contexto que o host verificou, e não de qual executável foi chamado. **Isto substitui a D-SEP4-8 quanto ao mecanismo de entrada** (D-SEP5-15): o `sawe-role`, experimental, é removido, sem alias, shim ou fallback, quando houver o isolamento que o RC-14 pede. A C0 viu que hoje não há, e por isso ele fica por enquanto (D-C0-11). Todo o resto da SEP-0004 permanece: a classe de uma ação é código e um papel que coordena nunca alcança uma `sensitive` (D-SEP4-7), a máquina de estados, a política, a identidade observada separada do papel declarado, e a autoridade de uma pessoa.

Contrato conceitual, cujos nomes são decididos depois da C0:

```python
resolve_context(host_evidence, requested_selectors) -> ExecutionContext
capability_view(registry, context, policy_snapshot) -> CapabilityView
invoke(capability_id, input, context) -> CapabilityResult
```

Exemplo de um contexto já resolvido pelo host. Não é um payload que o SAWE aceite, nem prova de identidade:

```json
{
  "principal": "orca/session-42/agent-7",
  "principalKind": "agent",
  "role": "coordinator",
  "workflowProfile": "demo",
  "sessionId": "session-42",
  "scope": {"target": "EXAMPLE/REPO#1"},
  "authoritySource": "host-delegation",
  "assurance": "host_bound"
}
```

**De onde vem o contexto.** O host ou integrador que inicia uma sessão atribui principal, papel, perfil de workflow e escopo a partir de configuração confiável, e dá evidência disso. O ContextProvider confere origem, escopo, prazo e o vínculo com a sessão, e diz a garantia a que chegou. Quem chama não escolhe o provider, nem um mais permissivo. Uma referência como `SAWE_CONTEXT=ctx_42` seria transporte, e não credencial: se quem chama pode mudá-la, ela não prova nada.

**O que não prova identidade:** uma opção `--role`, uma variável de ambiente, o usuário ou o processo do sistema operacional, um terminal, o diretório de trabalho, um campo do payload, ou a ausência de contexto.

**O que existe hoje.** O `sawe-role` recebe um papel declarado e compara com o perfil o agente que o host observou, pela sessão que `OPENCODE_SESSION_ID` nomeia. O código e a documentação já dizem que isso é observação e não prova, porque um processo pode nomear outra sessão. Não existe no SAWE um contexto verificado do tipo descrito aqui, e esta SEP não afirma que o Orca forneça um.

**Sem contexto suficiente.** Um contexto ausente, inválido, expirado, contraditório ou com garantia insuficiente nunca é tomado por uma pessoa. Só são respondidos o bootstrap e as consultas neutras expressamente permitidas; capacidades protegidas e mutações são recusadas. Uma pessoa também tem um contexto, estabelecido pelo host, e ele não é um grant universal.

**O limite de uma invocação** é a interseção do que o host serve, do escopo do principal e do seu papel, das classes e restrições obrigatórias, e dos limites do perfil e da delegação. Estado, política, guardas e grant são julgados depois e nunca o ampliam. Descobrível, solicitável, admissível agora e comprovado são quatro coisas diferentes. Uma delegação não pode dar mais do que tem a sessão de onde vem.

| Capacidade candidata (ilustrativa) | Coordenador | Mantenedor | Sem contexto confiável |
| --- | --- | --- | --- |
| `reflect.list@1` | Catálogo filtrado | Catálogo filtrado pela política | Bootstrap permitido |
| `reflect.whoami@1` | O próprio contexto, sanitizado | O próprio contexto, sanitizado | Diz que o contexto está ausente ou é desconhecido |
| `workflow.plan@1` | Consulta, dentro do escopo | Consulta, dentro do escopo | Não |
| `workflow.track@1` | Local, por pedido explícito, com contexto verificado, máquina e política | O mesmo | Não |
| `workflow.dispatch@1`, para executar | Não | Só com grant válido e as guardas | Não |

**Um só gate para todos os caminhos.** A CLI atual, a nova, o SDK, lotes, reflexão, composições e um futuro adaptador MCP chegam à mesma mediação, e não há um segundo gate de política. Um comando legado sem equivalente não pode estar ao alcance de um agente delegado. As regras de texto de um host são defesa complementar: não veem o que chega pelo stdin, e `sawe *` não deve ser aberto a um agente enquanto algum caminho escapar do gate.

**O que isto não protege.** O SAWE medeia o que passa por ele. Se agente e pessoa dividem um usuário do sistema operacional e qualquer um pode forjar a evidência, não há fronteira adversarial, e testes cooperativos não a criam. Nesse caso as mutações protegidas ficam fechadas neste caminho, o RC-14 não é atendido, e o `sawe-role` não é removido antes do que o substitui. A C0 viu que este é o caso hoje: um agente em execução pode ser corroborado, e uma pessoa não pode ser reconhecida. O isolamento é, portanto, uma condição para remover o `sawe-role` e para a C3b, e qual deles ainda está por decidir (D-C0-11, D-C0-13). No caminho novo, uma identidade desconhecida não faz registro algum (D-C0-12). Nenhum daemon, serviço de identidade ou infraestrutura de chaves é exigido por padrão.

### 4.2 O CTK e a sua fronteira hexagonal

A arquitetura, ratificada como direção (D-SEP5-19), é hexagonal e funcional. É uma regra de dependências, e não uma hierarquia de classes ou um framework que toma o controle do host.

| Princípio | O que pede aqui |
| --- | --- |
| Ports e adaptadores | O núcleo não conhece CLI, MCP, HTTP, subprocesso, motor, domínio ou host. O que entra e o que sai passa por um port. |
| Inversão de dependências | O núcleo define os ports. Adaptadores e providers dependem deles, e o núcleo nunca de uma implementação. |
| Registro (Registry) | Tipos, capacidades, providers e composições são resolvidos explicitamente, e o que é ambíguo é recusado. |
| Providers | Um domínio novo é um provider novo, e não muda o núcleo, a CLI nem o compositor. |
| Composition Root | O host escolhe os providers e conecta implementações, contexto, mediação e limites, em um só lugar. |
| Núcleo funcional, casca imperativa | Resolução, validação e preflight são funções sobre dados imutáveis. Os efeitos ficam nas implementações confiáveis, atrás da mediação. |

Cada seta diz quem importa quem, e não quem chama quem:

```text
 SAWE / Acessilia Toolbox / outro host (Composition Root)
        |                         |
        v                         v
 providers e adaptadores    adaptadores CLI / SDK / MCP
        |                         |
        +------------+------------+
                     v
             núcleo do CTK + ports
                     |
                     v
         tipos e contratos genéricos
```

Em runtime, uma chamada vai do cliente a um adaptador de entrada, ao serviço de invocação, à resolução e validação, à mediação que o host conectou, ao port de execução e à implementação confiável; o resultado é validado na volta. Isso não inverte os imports.

- **O que o núcleo não importa:** um provider, o SAWE, a Acessilia Toolbox, um motor, um host ou um transporte. Adaptadores genéricos (CLI, SDK, execução nativa) podem vir na mesma distribuição, como módulos fora do núcleo, e importar o pacote não carrega nenhum deles por si.
- **CLI e SDK são entradas de um só serviço.** O port de execução não é oferecido a quem chama: não há atalho do SDK para uma implementação.
- **A menor forma que funciona.** Funções tipadas, valores imutáveis e contratos estruturais (em Python, `Protocol`) bastam. Não se pedem herança, service locator, injeção automática nem abstrações sem um segundo uso.
- **Sem mediação, recusa.** Se o host não conectou uma mediação, ou ela não responde, uma capacidade protegida é recusada. O núcleo não tem um modo próprio mais permissivo, e só as operações declaradas neutras (§4.1) dispensam um contexto verificado.

| Assunto | CTK | SAWE ou outro host |
| --- | --- | --- |
| Identidade, tipos, contratos e reflexão | Valida e projeta | Define o que cada capacidade e tipo significa, e registra os bindings |
| CLI, SDK e composição de consultas | Genéricos, sem lógica de domínio | Escolhe catálogo e contexto, e não repete a semântica |
| Contexto, política e autorização | Define os ports e faz cumprir a resposta | Resolve a identidade, decide e responde pela decisão |
| Classe de efeito | Faz cumprir a classe do binding confiável | Define-a em código (D-SEP4-7) |
| `operation_key`, journal, grants, máquina de estados, Rego, reconciliação, evidência, planejamento | Não conhece nem substitui | A única autoridade |
| Motores e sistemas externos | Não importa nem nomeia | Providers, com as suas próprias dependências |

**Uma biblioteca não é um sandbox.** Um SDK dentro do processo de quem chama pode ser contornado por código que já roda nesse processo. Os limites do §4.1 valem para ele sem mudança: onde um agente não é confiável, o host precisa de uma fronteira fora desse processo, e guarda ali as credenciais.

## 5. Registro e contratos de capacidades

### 5.1 Identidade e versão

Sintaxe proposta de identificadores (ASCII, diferencia maiúsculas/minúsculas): `namespace.subnamespace.name@N`, em que cada segmento é `[a-z][a-z0-9_-]*`, há pelo menos dois segmentos e `N` é um inteiro positivo sem zeros à esquerda. A versão do protocolo é independente da versão da capacidade. Exemplos: `reflect.list@1`, `planning.solve@1`, `dev.review.publish@2`.

Os nomes descrevem semântica, não fornecedores. Versões exatas são obrigatórias para invocação programática; sem "latest" implícito, alias ou upgrade incompatível. Uma versão não pode modificar de modo incompatível seu significado observável, campos obrigatórios, efeitos ou fronteira de segurança. Mudanças que exigem nova semântica recebem nova versão; mudanças compatíveis de implementação continuam rastreáveis por digest de implementação/configuração. IDs existentes do SAWE, como IDs de catálogos de planejamento ou propósitos, não são automaticamente capacidades da CLI; inventário, mapeamento explícito e revisão de compatibilidade devem preceder a migração.

**O ID novo é um endereço, não uma identidade nova.** O ID público, o nome da capacidade dentro do domínio, a ação da política e o propósito são coisas diferentes. Os nomes atuais, como `publish_review`, seguem `[a-z][a-z0-9_]*` e não são IDs válidos aqui, porque não têm namespace nem versão, nem o inverso. O nome participa da `operation_key` do journal e é comparado exatamente por um grant. Por isso:

- `operation_key`, registros do journal, grants e digests históricos mantêm os nomes, algoritmos e a serialização atuais. Nem o ID público, nem o modo, a correlação ou o transporte entram na chave.
- Em um domínio e host dados, cada versão pública resolve para exatamente um binding: a capacidade atual, o normalizador de alvo e parâmetros, o propósito e a ação da política. Reflexão e funções puras não têm operação, e não inventam uma no journal.
- O mesmo trabalho pedido por qualquer caminho encontra o mesmo registro, inclusive um `uncertain`, e não inicia nada de novo.
- `@2` não é, por si, outra operação nem outro grant. Uma versão que muda semântica, efeitos ou propósito precisa de decisão própria sobre identidade, risco de duplicidade e autorização. Enquanto a equivalência não estiver provada, essa versão não é habilitada para o efeito.
- Uma operação já registrada é julgada pelo contrato congelado nela. Se um contrato novo não puder interpretá-la com segurança, a resposta é uma recusa e a reconciliação existente, nunca uma nova reserva.

O registro é construído a partir de provedores instalados explicitamente confiáveis. Rejeita IDs ambíguos, conflitos, referências não resolvidas e ciclos em composições registradas. A reflexão lista apenas capacidades atendidas e visíveis; estar listada não significa poder ser executada agora. A identidade da implementação inclui a configuração efetiva pertinente e as versões de regras/modelos. Digests existentes do SAWE não devem ser redefinidos silenciosamente. Para novos digests portáveis, especificar a serialização canônica e suas restrições de números/Unicode (RFC 8785 é uma candidata) [R13]. Um digest estabelece identidade, não confiança ou correção.

### 5.2 Contratos e tipos semânticos

Cada capacidade pública DEVE declarar:

- ID exato, versão de descritor/protocolo, propósito conciso e descrição legível por humanos, exemplos e metadados de descontinuação/substituição quando pertinentes.
- IDs e digests dos tipos de entrada e de saída bem-sucedida, cujos schemas pertencem ao registro de tipos e são resolvidos localmente; dialeto JSON Schema; erros e estados de resultado padronizados.
- Classe de efeitos, semântica de determinismo/cache/repetição, limites de recursos e dependências.
- Quando aplicáveis: precondições, efeitos esperados, requisitos de autorização, contrato de evidência/recibo e bindings de domínio; metadados descritivos não os impõem por si sós.
- Vínculo e identidade de implementação confiável (nativa, subprocesso, adaptador remoto ou composição). Detalhes privados não precisam ser expostos.

Preferir um subconjunto suportado, explicitamente documentado, do JSON Schema 2020-12 [R12]; contratos de objetos fechados por padrão, validação estrita, tratamento determinístico de números e sem coerção automática entre strings, números e booleanos. Rejeitar chaves duplicadas, números que não pertencem ao JSON e recuperação remota de schemas não confiáveis. O validador deve impor o perfil selecionado em runtime na nova interface pública; isso não redefine as decisões de validação exclusivamente para qualificação ou EFSM das SEP-0003/0004. A escolha (D-SEP5-13) é um leitor nativo pequeno de um perfil fechado e versionado, sem validador adicional de terceiros no runtime da infraestrutura genérica, seja ela o CTK separado ou um módulo isolado (§10.1):

| Categoria | Palavras-chave |
| --- | --- |
| Dialeto e anotação | `$schema` (fixado em 2020-12), `title`, `description` |
| Tipos e valores | `type` (um só, ou uma lista de dois em que um é `null`), `enum`, `const` |
| Objetos | `properties`, `required`, `additionalProperties` (booleano), `minProperties`, `maxProperties` |
| Arrays | `items` (um só schema), `minItems`, `maxItems` |
| Limites | `minLength`, `maxLength`, `minimum`, `maximum` |

Qualquer outra palavra-chave recusa o registro, inclusive `$ref`, os combinadores, `pattern`, `format` e `default`. `false`, `0`, `null` e ausente são diferentes, e um booleano não é um inteiro. Tamanho, profundidade e número de nós são limitados antes da interpretação, e um número fora da faixa acordada é recusado, não arredondado. Os números escritos em um schema são inteiros, e um número sem fração é lido como o inteiro, para que um digest não dependa de como uma linguagem escreve uma fração (D-C0-7). Os valores de um tipo `number` podem ter fração. O `jsonschema` continua no desenvolvimento e na CI, como oráculo independente. Isto não é conformidade integral com JSON Schema, nem um validador geral: se tipos reais pedirem muito mais, compara-se uma biblioteca existente com o leitor nativo antes de o perfil crescer. A D-SEP4-4 permanece para a máquina de estados.

Um tipo tem um só dono: seu schema é registrado uma vez, sob o seu ID, e um descritor cita o ID, nunca uma cópia do schema. O host calcula o digest do tipo, e a forma publicada e congelada do descritor o traz; um digest dado pelo consumidor não é confiável. Dois schemas para um ID, um digest que não confere e uma referência ausente recusam o registro. Estrutura não é significado. Um ID de commit Git e um hash de conteúdo documental podem ambos ser strings, mas não são intercambiáveis. Utilizar IDs nominais e versionados de tipos no registro e validar valores concretos contra seus schemas. Na composição v1, aceitar IDs e digests declarados de tipos idênticos ou um adaptador de compatibilidade/migração registrado explicitamente. Não tentar inferência geral de subtipagem por JSON Schema. Projeções/bindings explícitos são conferidos e validados em cada aresta consumidora.

Tipo e descritor ilustrativos (propostos, não uma API atual do SAWE):

```json
{
  "id": "text.value@1",
  "schema": {
    "type": "object",
    "properties": {"text": {"type": "string"}},
    "required": ["text"],
    "additionalProperties": false
  }
}
```

```json
{
  "id": "text.normalize@1",
  "descriptorVersion": 1,
  "description": "Return NFC-normalized text.",
  "inputType": "text.value@1",
  "outputType": "text.value@1",
  "effects": {"class": "query", "purity": "pure", "deterministic": true},
  "limits": {"maxInputBytes": 65536, "timeoutMs": 1000}
}
```

O descritor implantado também traz os digests dos seus tipos e vincula uma versão/identidade de implementação, o dialeto do schema e as identidades do registro de tipos. A implementação/versão da normalização Unicode pertence à configuração efetiva. Schemas detalhados de descritores e vetores de canonicalização são entregáveis, não padrões existentes alegados.

### 5.3 Reflexão

O bootstrap mínimo de autodescoberta é uma entrada estável e documentada de reflexão. Metacapacidades padrão propostas:

| Capacidade | Finalidade do contrato |
| --- | --- |
| `reflect.list@1` | Filtrar/paginar por namespace, tipo, classe de efeitos ou disponibilidade; resumos compactos e identidade do catálogo. |
| `reflect.describe@1` | Versão exata, IDs de tipos com os schemas já resolvidos, restrições, efeitos, requisitos e referências. |
| `reflect.validate@1` | Validar um payload sem executar ou conceder autoridade; diagnósticos tipados com caminhos. |
| `reflect.help@1` | Ajuda legível por humanos derivada dos metadados; exemplos e uso opcionais. |
| `reflect.examples@1` | Exemplos válidos perante os contratos, sem segredos ou credenciais reais. |
| `reflect.dependencies@1` | Dependências declaradas de tipos/capacidades e disponibilidade de provedores, sujeitas à visibilidade. |
| `reflect.permissions@1` | Explicar pré-requisitos de política e necessidade de autoridade adicional; não é uma permissão transferível. |
| `reflect.whoami@1` | O contexto que o SAWE resolveu para esta chamada, sanitizado: sem segredo, sem referência reutilizável e sem meio de alterá-lo. |

As quatro primeiras são o mínimo; as outras são sugestões, e dependências, exemplos e permissões podem inicialmente ser seções de `describe`. Listar, descrever, validar e invocar usam o mesmo universo e a mesma visibilidade. A listagem é limitada e reproduzível para um snapshot de catálogo e contexto de visibilidade; cursores não são tokens de autorização. Distinguir desconhecida, indisponível, não visível e não admissível no momento, sem vazar entradas protegidas do catálogo. Documentação externa é dado, não instrução. Uma consulta contextual atual pode explicar uma recusa, mas não garantir futura admissão.

### 5.4 Uma só fonte, várias projeções

Um contrato é escrito uma vez, no registro. A ajuda e a leitura de argumentos da CLI, a reflexão e os tipos do SDK, a documentação gerada e o mapeamento para MCP são projeções dele, e nenhuma é editada à mão nem guarda um schema próprio. Arquivos gerados, quando houver, dizem de que catálogo vieram, e a CI encontra os que divergem. Um descritor, um texto de ajuda ou um schema descreve um requisito de autoridade, e nunca o satisfaz.

O núcleo de interoperabilidade é o que não depende do transporte:

| Parte | O que precisa ser igual em duas implementações |
| --- | --- |
| Identidade | ID e versão de capacidade e de tipo; versão do contrato; versão do protocolo. São separadas e mudam separadamente |
| Tipos | ID nominal, schema no perfil fechado, digest. A mesma forma sob dois IDs não os torna iguais |
| Reflexão | O que é listado e descrito, com visibilidade por contexto |
| Invocação | Payload separado do contexto solicitado e do enquadramento |
| Resultados | Os envelopes e os resultados do §6.2, inclusive recusas e incerteza |
| Composição | A definição do §7.1, com seus limites e seu preflight |
| Fronteira de autoridade | O que vem de quem chama, o que vem do host, e quem decide |

Sintaxe parecida ou um arquivo com manifesto não demonstra interoperabilidade. O que a demonstra são os mesmos vetores dando os mesmos tipos, resultados, efeitos e bindings nas duas, e isso é a C6. Não existe RFC, e ninguém pode ainda alegar conformidade.

## 6. CLI e protocolo de comunicação

### 6.1 Invocação

Uma gramática com versão exata e um único payload estruturado:

```text
sawe [<host-options>] [--profile NAME] [--mode observe|execute] [--confirm SHA256]
     <capability-name>@<version> [--value] [--format json|human] [<json-object>]
sawe [<host-options>] [--profile NAME] --jsonl
sawe [--help]

<host-options> = [--config-dir DIR] [--state-dir DIR] [--authorization FILE]
```

O placeholder anterior a @ significa o nome pontuado sem versão; `--value` é o modo de saída restrito definido abaixo. O contexto, definido depois dos exemplos, nunca faz parte do payload. A invocação individual aceita um objeto JSON de um argumento **ou** stdin, jamais ambos; a omissão de argumento lê exatamente um objeto até EOF (TTY interativo sem entrada fornece instruções de uso, não mutação implícita). JSON é o formato dos dados; JSONL é o enquadramento de um fluxo de mensagens independentes. JSONC destina-se apenas a definições estáticas confiáveis, não à comunicação. Sem interpolação de shell, seletor de executável ou opções operacionais globais não declaradas em um payload. Configuração do host/bootstrap e autenticação permanecem separadas; o perfil é selecionado fora do payload, nunca nele.

```bash
sawe reflect.list@1 '{"namespace":"planning"}'
sawe reflect.describe@1 '{"capability":"workflow.context@1"}'
sawe reflect.validate@1 '{"capability":"text.normalize@1","input":{"text":"hello"}}'
sawe text.normalize@1 < payload.json
sawe --jsonl < requests.jsonl
```

**Três coisas separadas.**

| Estrutura | O que tem | Quem decide |
| --- | --- | --- |
| Contexto solicitado | Seletor do perfil de workflow, modo, confirmação e as opções do host que são admitidas | Quem chama pede, e não ganha autoridade por pedir |
| ExecutionContext (§4.1) | Principal, papel, garantia, sessão, escopo, perfil e domínio resolvidos, diretórios, autorização conferida, política, revisão e bindings | O ContextProvider do host e os controles existentes |
| Payload de negócio | Só os dados tipados da capacidade | Quem chama fornece; o domínio normaliza e valida |

- **Perfil.** Seleciona domínio, política e runtime, e não é papel nem autoridade. Uma capacidade que depende de um domínio o exige. Sem ele, só respondem a reflexão de bootstrap e as operações declaradas neutras: não se procura entre perfis e nenhum é presumido.
- **Modo.** `observe` é o padrão. `execute` declara a intenção de um efeito e não é uma autorização. Uma capacidade `local` também precisa dele, e nem por isso passa a precisar da aprovação de uma pessoa onde a SEP-0004 não a pede. Se ela não tem um diagnóstico que nada grava, `observe` é recusado. `execute` não transforma uma consulta em mutação.
- **Confirmação.** `--confirm` leva o digest da proposta exata onde o fluxo atual o exige, e é recusado onde não se aplica. Nunca cria um grant.
- **Opções do host.** `--config-dir`, seu alias `--config`, `--state-dir` e `--authorization` mantêm o sentido onde o contexto as admite. Para um agente delegado, o host fixa diretórios, perfil e grant: uma opção diferente do que foi fixado é recusada.
- **Payload.** Um campo como `mode`, `role` ou `authorization` nele não configura nada. Duas origens de payload, um seletor repetido e modos em conflito são recusados, e o valor mais permissivo nunca é escolhido em silêncio.
- **Lote.** Adiado (§13.2): não há `--jsonl` enquanto não forem identificados casos concretos de uso. O que esta SEP diz dele é um ponto de partida para essa decisão. Como proposto, `--jsonl` só aceita `query`, em observe. Host, perfil e principal são fixos no fluxo; um registro só tem `protocol`, `id`, `capability` e `input`, e não sobrescreve nenhum deles. A autoridade é conferida de novo a cada registro.
- **Legado.** `--live` e as outras opções atuais mantêm exatamente o seu sentido nos comandos atuais.

Exemplo proposto de um passo guiado, não implementado nem para ser executado. O primeiro só observa. O segundo pede o efeito, e precisa de um grant válido e da confirmação, por uma pessoa, dessa mesma proposta:

```bash
sawe --profile demo --mode observe workflow.step@1 '{"target":"EXAMPLE/REPO#1","goal":"owed_reviews_reported"}'

sawe --profile demo --authorization grant.json --mode execute --confirm "$PROPOSAL_SHA256" \
  workflow.step@1 '{"target":"EXAMPLE/REPO#1","goal":"owed_reviews_reported"}'
```

O SDK e os outros transportes levam o mesmo contexto solicitado, separado da entrada. Um remoto usa o contexto do seu servidor, e não caminhos dados pelo cliente.

### 6.2 Enquadramento para máquinas e erros

**O lote descrito aqui é uma evolução futura, e nenhuma fatia o entrega** (§13.2). O envelope e os resultados são de toda chamada.

O perfil nativo de lote utiliza JSON Lines em UTF-8: um objeto por linha, sem linhas vazias ou BOM, limites de bytes/profundidade/registros, uma resposta por requisição aceita, ID de correlação explícito e versão exata, inicialmente processamento sequencial em ordem. Um ID de requisição correlaciona a chamada, não é um token de idempotência. IDs de requisição duplicados em um fluxo são rejeitados; em reconexões, requisições com efeitos devem utilizar a semântica durável existente de operação/tentativa/chamada, não depender da deduplicação do fluxo. Enquadramento inválido produz diagnóstico estruturado quando há correlação possível, ou falha do fluxo quando não há, sem executar o registro inválido. Por padrão interrompe em um registro malsucedido; uma política opcional de continuidade limita-se a chamadas sem mutação.

```jsonl
{"protocol":1,"id":"r1","capability":"reflect.list@1","input":{}}
{"protocol":1,"id":"r2","capability":"text.normalize@1","input":{"text":"hello"}}
{"protocol":1,"id":"r3","capability":"text.normalize@1","input":{}}
```

Exemplo de resposta (sucesso refere-se à chamada, não prova efeitos externos):

```json
{
  "protocol": 1,
  "id": "r2",
  "capability": "text.normalize@1",
  "status": "ok",
  "resultType": "text.value@1",
  "result": {"text": "hello"}
}
```

```json
{
  "protocol": 1,
  "id": "r3",
  "capability": "text.normalize@1",
  "status": "error",
  "error": {"code": "INVALID_INPUT", "path": "", "property": "text", "message": "Required property missing"}
}
```

`path` é um JSON Pointer [R14] para o valor mais interno que existe; quando falta uma propriedade, é o objeto que não a tem (aqui a raiz, `""`), e `property` diz o que falta. Ele é relativo à raiz do valor validado, aqui a entrada, com os escapes da RFC 6901. Se não houve uma árvore válida para apontar, como quando o texto não é JSON, `path` fica ausente e o código diz isso.

O resultado de uma chamada e o estado de uma operação são duas camadas. Os resultados, com os nomes que a C0 manteve:

| Resultado | Significado | Pode alimentar o passo seguinte |
| --- | --- | --- |
| `ok` | O cálculo ou a consulta terminou, com um valor válido do tipo prometido | Sim, se o contrato diz que o valor é consumível |
| `observed` | Observado ou proposto, sem efeito; `allowed`, razões e digests são mantidos | Não, salvo por projeção explícita e qualificada |
| `denied` | Proibido pela política ou por falta de grant | Não |
| `refused` | Uma guarda ou a admissibilidade do pedido disse não | Não |
| `unknown` | Não se sabe o necessário para responder: abstenção, fatos que faltam ou limite atingido | Não |
| `blocked` | Um impedimento determinado ao objetivo ou ao passo | Não |
| `pending` | Iniciado ou submetido, com o resultado ainda por vir; nunca prova de efeito | Não |
| `uncertain` | Um efeito pode ter começado | Não; reconciliação, nunca repetição automática |
| `error` | Sintaxe, validação, infraestrutura ou implementação falhou. Se algo pode ter sido enviado, prevalece `uncertain` | Não |

Correspondência mínima com as respostas atuais. A C0 a completa para todos os comandos, e o que não está mapeado não é exportado:

| Resposta atual | Resultado |
| --- | --- |
| `check`, e `dispatch` sem `--live`: `observed` | `observed`; `allowed: true` não autoriza nada |
| `dispatch` ou `step`: `denied` | `denied` |
| `step`: `refused`; um papel recusado por guarda determinada | `refused` |
| Máquina de estados: `unknown`; um papel recusado com `STATE_UNKNOWN` | `unknown`, com os fatos que faltam |
| `plan`: `abstain` ou `search_limit` | `unknown` |
| `plan`: `invalid_model` | `error` |
| `plan`: `plan_found` | `ok`, como resposta de uma consulta; não autoriza nada |
| `plan` ou `step`: `goal_satisfied` | `ok`, com um tipo que diz que não há passo |
| `plan`: `unsolvable_in_model` | `blocked`, naquele modelo limitado e não no mundo |
| `step`: `proposed` | `observed`, com a proposta e o seu digest |
| `step`: `blocked` | `blocked`; `unknown` quando a razão é falta de conhecimento |
| `dispatch` ou `step`: `submitted` | `pending`, com a operação e o recibo |
| Algo possivelmente enviado, seja qual for a falha posterior | `uncertain`, com a tentativa |
| `operation show`, `context` ou `operation track` de uma operação `uncertain` ou `failed` | O resultado da leitura; o estado da operação é um campo próprio |

As razões atuais são mantidas em campos tipados, sem texto externo. Os comandos legados mantêm seu próprio `status` e seus códigos de saída.

Um resultado com efeitos inclui referências a operação durável, tentativa, recibo e evidências quando disponíveis; estado da operação, realização do efeito, atribuição e satisfação existentes permanecem separados. Códigos estáveis de diagnóstico distinguem sintaxe/validação, versão/tipo, provedor indisponível, recusa de política, ausência de autorização, contexto desatualizado, limites de recursos, falha de implementação e efeito externo ambíguo.

O stdout para máquinas contém exclusivamente dados contratuais; stderr transporta diagnósticos com dados sensíveis suprimidos. Chamadas individuais retornam por padrão o envelope da resposta; um modo específico `--value` emite somente um resultado bem-sucedido e validado, nada emitindo em falha (código de saída não zero); restringir esse modo de valor bruto a capacidades puras ou observacionais. Os códigos de saída da interface nova são 0 para `ok` e `observed`, 2 para `denied` e `refused`, 3 para `pending` e 1 para o resto; com `--value`, só um `ok` termina com 0. Os códigos legados não mudam.

O envelope é fechado e tem uma só forma, venha de quem vier o resultado (D-C0-8): `result` só em `ok`; `error`, com um código, só em `error`; `reasons` nos outros; `details`, de um tipo declarado, no que não é `ok`; e `operation`, com dono, ID e a capacidade que a observa, em `pending`, e em `uncertain` quando é conhecida. Um cancelamento é um `error` com código próprio. A resposta de uma composição que não terminou `ok` tem também `step`, o caminho até o passo que a causou, sempre que foi um passo; um erro da composição inteira não o tem.

JSONL termina com código não zero em qualquer falha de requisição ou fluxo; os envelopes de cada registro são a referência, não o status de processo. Nenhuma invocação em lote é implicitamente atômica, e timeout/cancelamento não implica ausência de efeito.

### 6.3 Para agentes e para pessoas

A CLI é feita primeiro para máquinas e é amigável para pessoas: uma interface semântica, apresentações diferentes, a mesma autoridade (D-SEP5-16). Cada toolbox tem uma só CLI, com o seu próprio nome, e nenhuma capacidade escreve um parser ou um texto de ajuda. Não há CLI separada para agentes.

```bash
sawe --help
sawe reflect.help@1 '{"capability":"text.normalize@1"}'
sawe text.normalize@1 '{"text":"hello"}'
sawe text.normalize@1 --format human '{"text":"hello"}'
```

`--format json|human` entra com a C1, antes do objeto JSON. Ele só muda a apresentação, e `--value` o recusa.

| Alcance | O quê |
| --- | --- |
| Mínimo, na C1 | `--help` e ajuda por ID a partir do registro; descoberta contextual; exemplos válidos; um diagnóstico que diz o que está errado, onde, e o que se esperava; JSON como saída padrão; um renderizador genérico para pessoas, pedido explicitamente |
| Desejável, se for barato e houver caso real | Tabelas de resultados; autocompletar de IDs, versões e opções para Bash, Zsh e Fish. A falta deles não segura nada |
| Posterior | Flags geradas da parte de um schema que não deixa ambiguidade, formulários interativos, uma TUI e configuração de apresentação |

- **A apresentação não muda o significado.** Resultado, razões, códigos estáveis e código de saída são os do envelope. Uma recusa, um `unknown`, um `uncertain` e a necessidade da aprovação de uma pessoa continuam visíveis, e são legíveis sem cor.
- **A apresentação não dá autoridade.** Um terminal pode, no máximo, influenciar a aparência. Ele não diz quem chama, não confirma, e não escolhe perfil, modo ou classe. O formato é pedido, e não adivinhado pelo terminal.
- **A saída para máquinas continua limpa.** Um formato humano junto com `--value` ou `--jsonl` é recusado. Diagnósticos vão para o stderr, com dados sensíveis suprimidos.
- **Ajuda e autocompletar veem a CapabilityView.** Não revelam uma capacidade protegida, nem por um erro diferente, e o autocompletar não executa nada.
- **O payload JSON continua a fonte.** Qualquer conveniência posterior produz o mesmo payload, sem coerção silenciosa. Os comandos atuais mantêm a sua saída e os seus códigos (D-SEP5-08).

## 7. Composição funcional

### 7.1 Pipelines externos e grafos internos tipados

Pipelines Unix externos permitem reuso simples; o compositor interno limitado permite validação do grafo inteiro e execução controlada. São dois mecanismos, e nenhum faz as vezes do outro (§13.2):

| | Composição pelo shell, com `--value` | Composição tipada pelo CTK |
| --- | --- | --- |
| O que passa adiante | Um valor JSON puro, sem o nome do seu tipo | Um valor de um tipo nominal declarado |
| Conferência | Cada comando confere a forma do que lê, quando lê | A sequência inteira, por tipos nominais, antes do primeiro passo |
| Unidade | Uma chamada por comando, cada uma com o seu contexto | Uma chamada, com um só contexto e uma mediação para cada passo |
| Limites | Os de cada comando | De chamadas e de tempo, para o todo |
| Identidade | Nenhuma: é texto de um shell | Dado com digest, que pode ser revisado e instalado |

```bash
set -o pipefail
sawe planning.compile@1 --value < model.json |
  sawe planning.solve@1 --value |
  sawe planning.summarize@1 --value
```

O exemplo pressupõe Bash e contratos propostos compatíveis. Cada etapa consome exatamente um objeto e emite um valor bem-sucedido; envelopes de erro não se disfarçam de dados. O valor bruto perde identidade do tipo semântico e proveniência, exceto quando representadas em seu tipo. Etapas do pipeline podem iniciar antes de se conhecer um erro anterior; `pipefail` apenas reporta falhas agregadas do shell. Portanto, pipes de valores brutos não são um verificador global de tipos ou mecanismo de autorização. A etapa seguinte deve rejeitar entradas ausentes/inválidas. Pipes de valores brutos nunca transportam uma mutação e, na v1, o compositor interno também não.

```bash
sawe compose.check@1 < definition.json
sawe compose.run@1 < request.json
```

Um descritor mínimo de composição:

```json
{
  "compositionVersion": 1,
  "inputType": "planning.model@1",
  "outputType": "planning.summary@1",
  "steps": [
    {"id": "compile", "capability": "planning.compile@1", "from": "$input"},
    {"id": "solve", "capability": "planning.solve@1", "from": "compile"},
    {"id": "summarize", "capability": "planning.summarize@1", "from": "solve"}
  ],
  "output": "summarize",
  "limits": {"maxCalls": 3, "timeoutMs": 30000}
}
```

`compose.check` aceita um descritor; `compose.run` aceita um objeto que contém esse descritor em `composition` e o payload concreto em `input` (portanto os dois arquivos do exemplo de CLI têm conteúdos diferentes). Essa notação v1 de sequência referencia o valor inteiro do predecessor. Bindings explícitos de campos posteriores utilizam nome de origem restrito e JSON Pointer [R14]; sem expressões arbitrárias, eval ou referências dinâmicas a capacidades.

O compositor resolve e congela o grafo, valida IDs, tipos compatíveis, aciclicidade, limites, dependências e restrições de efeitos antes de qualquer invocação. Rejeita compatibilidade desconhecida. Check não executa nem autoriza. Em runtime cada folha valida entradas e saídas. Valores intermediários são snapshots imutáveis; saídas e recibos são mantidos separados. Uma recusa, um erro ou um `unknown` bloqueia nós dependentes. Saídas parciais independentes podem ser diagnósticas, mas não rotuladas como composição bem-sucedida.

**Na v1 uma composição não tem efeitos.** Isto vale para toda composição pública, registrada ou não, venha a definição ou a chamada da CLI, do SDK ou de um futuro adaptador MCP: há uma só representação declarativa, um só serviço de invocação e uma só validação. `compose.check` e o registro recusam um grafo com qualquer folha que grave ou modifique algo, diretamente ou por uma composição aninhada. O journal conhece operações e tentativas, não instâncias de composição, e nada poderia dizer o que fazer com a primeira folha quando a segunda terminou `uncertain` e o grafo é pedido de novo. Composição com efeitos precisa de uma decisão própria, com a retomada, uma mediação e uma autorização por folha, e a relação com o workflow persistente que a SEP-0002 deixa para depois. O que este documento diz de folhas com efeitos em um grafo é condição para essa decisão. Tudo é conferido antes da primeira folha, inclusive composições aninhadas e ramos que parecem inalcançáveis, e uma folha sem classe verificável é recusada. Repetir uma composição é uma nova avaliação, e o que ela lê fora pode ter mudado. Uma capacidade sensível pedida sozinha é outro assunto: é a fatia C3b.

### 7.2 Operadores e fechamento sob composição

| Operador | Semântica | Escopo proposto |
| --- | --- | --- |
| sequence | Encadear resultado bem-sucedido à próxima capacidade compatível. | MVP |
| map | Aplicar capacidade a cada elemento com cardinalidade limitada; coleção ordenada de resultados. | Após sequence |
| parallel / join | Ramos independentes sobre entrada congelada; união explícita de saídas. | Posterior; puras/observações qualificadas primeiro |
| branch | Selecionar ramo por condição tipada declarada; não decidir com valor desconhecido sem tratamento explícito sem mutação. | Posterior |
| reduce | Agregar coleção limitada com combinador puro registrado e tipo/valor inicial explícito. | Posterior |
| iterate | Repetir com predicado de parada registrado, máximo de iterações e orçamento de tempo. | Futuro; sem recursão ilimitada |

Operadores de ordem superior aceitam referências de capacidades registradas, nunca código. Ramos paralelos exigem efeitos sobre recursos disjuntos ou explicitamente coordenados; não há comutatividade ou atomicidade implícitas. Sem repetição oculta, compensação ou laço em condição ambígua. Um workflow persistente de metodologia com ramificação e replanejamento duráveis é uma preocupação separada sob a SEP-0002.

Uma composição pode ser instalada como nova capacidade com ID exato, contratos de tipo e versão próprios. Exemplo: `dev.review.readiness@1` encapsula `dev.observe@1` → `dev.qualify@1` → `dev.review.evaluate@1`, sujeito a bindings de tipos explícitos. Seus metadados e proveniência identificam todos os componentes transitivos. Classe de efeitos e autoridade exigida incluem conservadoramente todas as folhas alcançáveis; autoridade jamais é ampliada por aninhamento, ramificação ou registro. Consumidores externos utilizam a mesma interface independentemente do tipo de implementação. O grafo é conferido no registro e rechecado no uso perante as identidades congeladas.

Como exemplo puro concreto, o fragmento de registro abaixo pressupõe `text.trim@1` instalada com o mesmo tipo semântico e implementação pura de remoção de espaços nas extremidades. O descritor público completo resolve os schemas de entrada/saída por meio dos tipos e fornece documentação, identidade de implementação e metadados de efeitos derivados.

```json
{
  "id": "text.clean@1",
  "inputType": "text.value@1",
  "outputType": "text.value@1",
  "implementation": {
    "kind": "composition",
    "definition": {
      "compositionVersion": 1,
      "inputType": "text.value@1",
      "outputType": "text.value@1",
      "steps": [
        {"id": "normalize", "capability": "text.normalize@1", "from": "$input"},
        {"id": "trim", "capability": "text.trim@1", "from": "normalize"}
      ],
      "output": "trim",
      "limits": {"maxCalls": 2, "timeoutMs": 2000}
    }
  }
}
```

```bash
sawe text.clean@1 '{"text":"  hello  "}'
```

Seu valor bem-sucedido esperado é `{"text":"hello"}`. O fragmento é declarativo, não um comando de instalação controlado pelo usuário.

Agentes podem propor composições JSONC, validá-las e qualificá-las, e submeter PRs no repositório para revisão humana; nem o agente nem seu payload instalam capacidades executáveis ou modificam políticas na sessão atual. Isso possibilita extensão declarativa sem Python específico para composições comuns suportadas.

### 7.3 Pureza, estado e efeitos

| Classe no código (D-SEP4-7) | Propriedades descritivas | Exemplo | Regra operacional |
| --- | --- | --- | --- |
| `query` | Pura, ou observação de estado externo com o seu frescor; não grava nada do estado gerenciado | `planning.compile@1` congelada; `workflow.context@1`; `plan`; `step` que só propõe | Reflexão, composição, pipes de valores e lote, quando expressamente oferecidas. Cache só com determinismo demonstrado |
| `local` | Muda o estado local gerenciado, mesmo que também leia | `next`, `operation track`, `operation register`, `reconcile` sem `--dry-run` | Pedido individual e explícito, com a mediação e as conferências de revisão existentes |
| `sensitive` | Um efeito externo, ou uma ação reservada a uma pessoa mesmo que só mude estado local | dispatch, publish, close, recover, merge, conceder autorização | Pedido individual sob autoridade humana, binding exato, recibo e reconciliação; nunca para um papel que coordena |

A classe de uma ação é código (D-SEP4-7) e tem uma só fonte: o descritor mostra o que o código define, e um descritor que diverge é recusado no registro. Nem perfil, nem modo, nem composição a mudam: onde um comando tem modos, como `step`, a classe é a do que foi de fato pedido, e a de uma composição nunca é menor que a de uma folha. Pureza, determinismo, idempotência e cache são propriedades, e não autorizam nada. `--value` e a política de continuidade do lote são só para `query`.

Algumas leituras têm efeitos colaterais operacionais (logs, caches, registros auxiliares do SQLite); declará-los e distingui-los de mutações do estado gerenciado. Um solver com tempo, consumo de recursos ou desempate variáveis pode não ser determinístico. Idempotência, pureza e ausência de estado são propriedades distintas. Sem estado mutável oculto de sessão nas capacidades: referências explícitas de estado ou snapshots versionados atravessam as fronteiras; o journal permanece autoridade. Reutilizar processos somente com isolamento testado; chaves de cache incluem identidades de implementação/configuração e, para observações elegíveis, condições explícitas de frescor.

### 7.4 Composição construída em um programa

O SDK é um adaptador fino do mesmo serviço de invocação: descobrir, descrever, validar e invocar na C1, construir composições na C2 (D-SEP5-17). O builder descreve e não executa. O que sai dele é a definição do §7.1, como dado. Exemplo:

```python
from ctk import compose, step

pipeline = compose(
    step("normalize", "text.normalize@1"),
    step("trim", "text.trim@1"),
    input_type="text.value@1",
    output_type="text.value@1",
    limits={"maxCalls": 2, "timeoutMs": 2000},
)

definition = pipeline.to_definition()
diagnosis = client.check(definition)
result = client.run(definition, {"text": "  hello  "})
```

`definition` tem o mesmo conteúdo da `definition` de `text.clean@1` no §7.2, e o mesmo digest sob a mesma canonicalização. Por isso pode ser revisada em uma PR, instalada por um host confiável e refletida como capacidade nova, sem Python próprio.

- **O host dá o `client`,** já com o seu contexto. O programa não atribui papel a si mesmo, nem escolhe um provider de contexto.
- **Construir e conferir não executam nada.** `check` passa por todo o preflight do §7.1, inclusive composições aninhadas, e não autoriza nada. `run` confere de novo contexto, catálogo, tipos, política e limites, tenha havido ou não um `check`, e medeia cada folha.
- **Só referências são serializadas:** capacidades registradas, tipos e bindings permitidos. Uma closure, uma função, um import ou uma expressão é recusada, não convertida. Chamar uma função Python privada e invocar uma capacidade pública continuam visivelmente diferentes.
- **Os limites são os da v1 (§7.1), e não do SDK.** Só folhas `query`, em todo ramo e nível, como em qualquer outra interface. O SDK não acrescenta efeitos, repetições, retomada ou compensação, e não executa um plano. Uma capacidade sensível é pedida sozinha, na C3b.
- **Tipos.** A reflexão em runtime é o requisito. Stubs `.pyi` ou `TypedDict` gerados são uma conveniência posterior: projeções do registro, que não substituem a validação nominal e de schema de cada chamada. Os operadores posteriores do §7.2 continuam posteriores também no SDK.

## 8. Integração simbólica e governança

Utilizar um catálogo semântico compartilhado com **projeções explícitas**, não uma tradução indiscriminada entre linguagens.

| Mecanismo | Papel | Fronteira |
| --- | --- | --- |
| JSON Schema e registro de tipos | Forma e identidade semântica dos dados | Não estabelecem correção, permissão ou prova. |
| CLIPS | Conclusões derivadas e avaliação de evidências a partir de fatos qualificados | Sem efeitos externos ou sobrescrita de política. |
| PDDL (busca nativa limitada; Fast Downward só para validação externa) | Planos candidatos a partir de objetivos, estado conhecido, ações vinculadas, precondições, efeitos esperados e custos | Sem despacho, grants ou conversão de previsões em observações. |
| EFSM | Admissibilidade de estado sobre fatos finitos declarados | Não é dona do estado ou da autorização. |
| OPA/Rego | Política contextual para identidade, papel, ação e parâmetros | Não vence guardas obrigatórias nem cria grant humano. |
| Journal SQLite | Identidade durável de operação/tentativa/chamada, revisão e histórico causal | Não prova efeitos externos apenas por conter um registro. |
| TLA+/TLC | Qualificação de modelos, invariantes, exploração/replay limitados | Fora da autorização operacional; prova do modelo não é prova da implementação. |
| Z3 (opcional futuro) | Questões de restrições limitadas, quando justificadas | Não adotado pela SEP-0003; exige decisão e qualificação separadas. |

Capacidades componíveis ilustrativas: `observation.qualify@1`, `logic.infer@1`, `policy.evaluate@1`, `state.enabled@1`, `planning.compile@1`, `planning.solve@1`, `planning.validate@1`, `workflow.reconcile@1`; para qualificação futura, `model.check@1` e, opcionalmente, `constraint.solve@1`. Encapsular um motor não o disponibiliza para todo papel ou host instalado. Superfícies operacionais e de qualificação devem ser distintas.

O mapeamento autoritativo de domínio ação → capacidade → propósito permanece intacto; vincular parâmetros tipados a predicados e efeitos e conferir versões/guardas entre EFSM, planejador e registro. Nem toda capacidade é planejável (reflexão, gestão de autorização e mecanismos internos são exemplos evidentes). O planejador PDDL pode futuramente sintetizar sequência ou grafo tipado resolvendo um estado/tipo objetivo, não adivinhando schemas. Pode escolher observações quando explicitamente modeladas. O plano resultante deve satisfazer a composição e as guardas existentes de execução guiada; é uma proposta. Composição pura de fluxo de dados não é idêntica ao planejamento sobre um mundo mutável. Sem autorização do plano inteiro, execução automática de passo meramente previsto ou substituição das confirmações humanas estabelecidas.

Exemplo: a partir de uma IssueRef e observações qualificadas, recomendar a próxima ação do ciclo de revisão ou bloquear com evidências faltantes; o PR não precisa existir no momento da descoberta. Qualquer despacho real deve vincular-se a um propósito suportado e ao alvo atual exato, com autorização revalidada no despacho. A elegibilidade existente de issue/PR e os bindings de Work Unit não são relaxados pelo exemplo.

Desta tabela, o CTK fornece só a infraestrutura genérica da primeira linha: o registro nominal e versionado de tipos e a validação de contratos pelo perfil adotado de JSON Schema (§5.2). O que os tipos significam pertence ao domínio. Os demais mecanismos não integram o seu núcleo. Os motores são conectados por providers, ou usados na infraestrutura de qualificação do host, conforme a responsabilidade de cada um. O journal, a política, os grants e a reconciliação continuam sob a autoridade do host: o CTK define ports para eles onde se aplicam e faz cumprir a resposta (§4.2), e isso não os torna providers substituíveis. O CTK não traduz entre motores, não escolhe entre as suas respostas, e não substitui as autoridades operacionais e de domínio.

## 9. Segurança, falhas e auditoria

O pipeline de invocação DEVE: (1) resolver a capacidade registrada exata, (2) analisar/validar a entrada limitada, (3) derivar identidade/contexto confiáveis e classe de efeitos, (4) conferir papel, EFSM quando aplicável, política, guardas obrigatórias e autorização humana precisa, (5) reservar/conferir revisão/geração na fronteira transacional existente, (6) executar adaptador confiável, (7) validar resultado e (8) persistir/associar recibos aplicáveis e reconciliar evidências com a semântica de operação existente. São camadas conceituais; não duplicar lógica de domínio nem antecipar verificações autoritativas para antes do último ponto controlável pelo runtime.

Os passos (3) e (4) são os do §4.1, para todo consumidor e todo caminho. O contexto é resolvido dentro da fronteira confiável e verificado de novo a cada chamada e a cada folha. Uma resposta positiva de reflexão, validação ou planejamento não é uma autorização.

Invariantes:

- Recusa por padrão diante de autoridade desconhecida/indisponível, versão não suportada, binding incompleto, estado desatualizado ou falha de validação obrigatória. Um caminho funcional puro não precisa abrir journal apenas para normalizar dados imutáveis.
- Papel, identidade, perfil, snapshot, digest, ID de grant, anotações ou descrição de ferramenta fornecidos pelo consumidor não provam autoridade. Delimitar grant à capacidade/implementação/configuração material exata, alvo, parâmetros, propósito e expiração, conforme autorização existente; mudanças exigem nova avaliação ou grant.
- A SEP-0002 observa explicitamente que os digests atuais de grants ainda não cobrem a configuração efetiva material. Antes de promover uma invocação sensível por essa interface, definir e qualificar esse vínculo; não presumir que já exista. Essa é a fatia C3g, o gate da C3b (D-SEP5-14, RC-13). O domínio e o host declaram, com versão, que partes da configuração são materiais e por quê: o binding, o contrato, a implementação, a política, a máquina e o perfil, quando importa. Fatos, revisão e snapshot não são configuração, e as guardas atuais continuam a conferi-los. O vínculo é conferido no último ponto antes do envio, para grants exatos e escopados. Um grant sem ele não é aceito no caminho novo, e o caminho legado não muda. Cada folha com efeitos confere a autoridade atual mesmo após preflight e confirmação bem-sucedidos. Preservar invariantes das SEP-0003/0004 (revisão/geração, incerteza, chamada única, ausência de repetição insegura), inclusive a janela de corrida externa remanescente.
- Validar saídas sem declarar desfeita uma mutação externa ambígua quando a validação falha. Timeout, cancelamento, desconexão ou recibo malformado após envio levam a incerteza e reconciliação, não repetição cega; apenas um não início comprovado admite repetição sob contrato e autoridade aplicáveis.
- Registrar correlação, capacidade e digest exatos de contrato, identidade/passo de composição, configuração efetiva, identidade da entrada (suprimida/minimizada conforme necessário), decisão de política/máquina, tentativa/chamada/recibo e referências de evidência para efeitos gerenciados. Preservar contratos históricos e evitar registrar credenciais, payloads sensíveis ou texto externo bruto não confiável.
- Sem comandos arbitrários de subprocesso/shell, imports dinâmicos, path traversal, recuperação remota de schemas, injeção de prompt por metadados ou registro de provedor não verificado/não confiável. Limitar bytes, profundidade, tempo de execução, tamanho de grafo, paralelismo, recursão e memória; isolar provedores não confiáveis e motores simbólicos conforme a implantação.
- O gateway medeia apenas chamadas que passam por ele. Sandbox de SO/container/host, credenciais restritas, política de rede e controle de ferramentas diretas são complementares. Uma string de capacidade ou JSON Schema não é sandbox de execução. Não se alega mediação completa de um shell irrestrito.
- O CTK faz as conferências genéricas (contrato, classe do binding, limites, uma mediação por folha) e pede ao host a decisão. Não tem autorização própria, nem journal, nem fallback quando o host não responde. Instalar um provider, registrá-lo, listar as suas capacidades e ler o seu manifesto não dão autoridade.

## 10. MCP, SDK, Toolbox e portabilidade

Mapear a mesma semântica para MCP, sem torná-lo dependência do núcleo. Fixar explicitamente uma revisão MCP (a especificação de ferramentas 2026-07-28 é referência [R4]); qualificar nomes de ferramentas, metadados, paginação, comportamento de versão de protocolo e mapeamento de erros perante aquela revisão.

| Interface nativa | Mapeamento MCP |
| --- | --- |
| Registro/reflexão | `tools/list` e, quando necessário, ferramentas/recursos explícitos de reflexão |
| ID + versão | Nome legal de ferramenta sem colisão; tabela reversível de mapeamento (ex. `workflow.context.v1` quando permitido) |
| Contrato de entrada | `inputSchema` e `tools/call.arguments` |
| Resultado bem-sucedido | `outputSchema` e `structuredContent`. A revisão 2026-07-28 aceita qualquer valor JSON; usar um objeto é escolha do perfil do SAWE, que serve também às revisões anteriores |
| Enquadramento | `resultType: "complete"` diz que a resposta está completa, nunca que um efeito aconteceu |
| Recusa/erro | Ferramenta desconhecida ou pedido malformado é erro de protocolo; falha da ferramenta é `isError`; uma recusa de domínio mantém o seu resultado e as suas razões |
| `pending`/`uncertain` | Um resultado estruturado com o desfecho, as referências de operação e recibo, e como observá-lo; nunca um sucesso do efeito, nem `input_required`. A extensão de tarefas, fora do protocolo central, é opcional e precisa de decisão própria |
| Verificação/execução de composição | Ferramentas opcionais expostas explicitamente, ainda mediadas por folha |
| Atualizações de catálogo | Mecanismos de descoberta/invalidação suportados pela revisão, sem pressupor comportamento de sessão |

O cliente que recebe metadados anunciados ainda precisa de autorização contextual de execução. Não pressupor que todas as revisões MCP permitam filtragem do catálogo por sessão ou compartilhem semântica de notificação de mudanças. Na revisão 2026-07-28 a lista não pode variar por conexão, mas pode variar conforme a autorização apresentada em cada pedido: usar isso onde os pedidos são autenticados. Ordenar a lista de forma determinística. Nos outros casos, expor apenas subconjunto estático seguro por endpoint servido e utilizar reflexão autorizada/verificação contextual para visibilidade mais fina. Não colocar permissões internas ou segredos em metadados MCP; dicas de cliente como anotações de somente leitura não são mecanismos de imposição. JSONL da CLI não é JSON-RPC do MCP; implementar tradução de transporte, não fusão dos protocolos. Desde a C1, identidade, tipos, reflexão e resultados são independentes do transporte, com mapeamento e vetores documentados para aquela revisão. O adaptador em si é a C4, e uma capacidade cujos resultados ele não consiga representar não é exposta. Nenhuma interoperabilidade existe hoje.

SDKs e bindings HTTP/subprocesso usam a mesma semântica canônica de requisições e despachante (§4.2, §7.4). No começo só é preciso a execução nativa de funções confiáveis; subprocesso e HTTP esperam uma necessidade concreta. Python nativo permanece disponível para implementação privada. Um subprocesso local persistente é otimização opcional para reduzir custos de inicialização dos motores, não daemon obrigatório. Chamadas remotas precisam de transporte autenticado, vínculo de audiência/identidade, execução limitada e semântica de incerteza; sem rede obrigatória por padrão.

A Acessilia Toolbox já fornece arquitetura relacionada de capacidades; qualificar compatibilidade perante descritores e rotas reais antes de adotar sintaxe comum. Almejar identidade/versão, convenções de schemas/tipos, reflexão, invocação/resultados e vetores de conformidade compartilhados, não a implantação obrigatória de microsserviços de uma SAWE Toolbox. A Toolbox só adota o CTK por decisão do seu próprio projeto, e nada aqui a modifica. SAWE pode utilizar adaptadores leves locais/subprocesso para motores simbólicos, enquanto Acessilia mantém serviços de processamento documental. Se um protocolo comum for viável, uma especificação independente e restrita pode ser extraída após dois consumidores reais demonstrarem reuso.

### 10.1 Distribuição: o CTK, e toolboxes feitas de providers

Duas separações se confundem com facilidade, e têm evidências diferentes:

| Separação | O que é | Evidência e decisão |
| --- | --- | --- |
| Código genérico | O CTK em um repositório próprio, com o SAWE como consumidor | A C0 mostra a fronteira e o benefício, e o mantenedor decide expressamente (D-SEP5-18) |
| Protocolo público | Uma especificação que outros possam implementar, com compromisso de compatibilidade | Dois consumidores reais na C6, e uma decisão posterior (D-SEP5-10) |

A primeira não prova a segunda: um repositório pequeno com um só consumidor não demonstra portabilidade.

**O CTK.** Mora no repositório `A11yDevs/ctk`, criado pelo mantenedor em 29/12/2026, com o módulo Python `ctk`, a distribuição `a11ydevs-ctk` e a licença MIT (D-C0-5). A release [0.1.0](https://github.com/A11yDevs/ctk/releases/tag/v0.1.0) entrega a C1, e `tests/test_ctk.py` compara três consultas do SAWE por ele com os comandos de hoje ([#175](https://github.com/A11yDevs/sawe/pull/175)). CTK, SAWE e Acessilia Toolbox têm versões próprias. Um consumidor depende de uma versão exata e qualificada de um artefato, e uma atualização tem a sua qualificação e o seu rollback: nunca um branch flutuante em uma release, um submódulo Git obrigatório ou uma dependência circular. Para o SAWE, ele é uma dependência só de desenvolvimento até a C3a, e dali em diante uma dependência de runtime com versão exata e SHA-256 (D-C0-6), o que o lote 2 da primeira parte da C3a faz, com a release [0.3.0](https://github.com/A11yDevs/ctk/releases/tag/v0.3.0); o que a D-SEP5-13 evita é um validador de terceiros. Enquanto for experimental, o protocolo mora com a sua implementação de referência.

**A volta.** O núcleo não depende de nada e tem poucos arquivos. Se a separação não compensar, ele volta ao SAWE como um módulo isolado, com os mesmos testes de imports. A conclusão desta SEP não depende do repositório.

**Toolboxes.** A unidade portável de extensão é o provider: um pacote confiável com manifesto, tipos, capacidades, composições, bindings e testes. Um layout possível, e não um formato ratificado:

```text
text-provider/
  manifest.jsonc
  types/
  capabilities/
  compositions/
  implementations/
  provider.py
  tests/
```

- **O manifesto é dado.** Tem identidade, versão, namespaces, dependências e referências a contratos. Não nomeia módulo a importar, comando ou URL a executar. Só o Composition Root conecta uma implementação.
- **Instalado, habilitado, visível, autorizado.** São quatro estados diferentes, e cada um é decidido separadamente. Entry points do Python, se usados, só mostram candidatos; a configuração explícita do host os habilita.
- **Tudo é resolvido antes de o catálogo ser oferecido.** Um conflito de namespace, tipo ou ID, uma versão ou dependência ausente, um binding ambíguo, um digest que não confere ou um provider não habilitado é recusado com diagnóstico, e nunca resolvido em silêncio.
- **O que não existe aqui:** download ou instalação automática, catálogo remoto, marketplace, ou um carregador que tire imports ou shell de JSONC ou de um payload.

Providers externos são a etapa E3 da SEP-0002, e a evidência dela é exigida: compatibilidade, confiança, isolamento, teste da wheel e rollback, com caso real.

## 11. Migração, qualificação e aceite

Sem substituição incompatível da superfície pública estável da 1.0.0. Comandos existentes mantêm gramática, comportamento, campos JSON, códigos de saída e guardas. Tornam-se progressivamente adaptadores finos de compatibilidade para o mesmo executor semântico. Comandos sem mapeamento claro permanecem temporariamente legados e explicitamente inventariados. Uma mutação não pode obter um segundo caminho de imposição. Migrar em pequenas fatias testadas por paridade; remover código de decisão duplicado somente após comprovar equivalência. Preservar formatos do journal e interpretação histórica; qualquer incompatibilidade exige decisão explícita separada, migração e ensaio de rollback.

| Fatia | Entrega e evidência de promoção |
| --- | --- |
| C0 | Inventariar baseline real de main/tag: comandos/opções públicos, saídas, classes de efeito, capacidades, bindings de host/política, IDs de planejamento e dependências. Mapear, não renomear por suposição. Registrar baseline de latência/tamanho. Inventariar também de onde vem a identidade de pessoa e de agente no Orca e no shell local, o modelo de ameaça, todo consumidor do `sawe-role` e todo caminho que possa escapar do gate; propor o menor ContextProvider. Para o CTK: prototipar a fronteira isoladamente, sem efeitos e sem criar repositório; comparar os contratos reais da Acessilia Toolbox (nomes, síncrono e assíncrono, estados de jobs, idempotência, isolamento); conferir nomes, licença e empacotamento; medir o baseline do RC-18, e recomendar o repositório separado ou o fallback. |
| C1 | Registro mínimo e tipos nominais, validação estrita de schemas, reflexão list/describe/validate/help; fixtures puras e entrada CLI/SDK nativa. O mínimo do §6.3. No CTK; uma fixture do SAWE entra por um port. |
| C2 | Composição sequencial nativa, check/run, limites, propagação de erros, modo de dados do shell; composição pura registrada e fixture de segundo domínio. O builder do SDK, equivalente à definição declarativa, e o segundo domínio como provider, sem mudança no núcleo. |
| C3a | Em duas partes (D-C0-11). Primeiro, na 1.3.0: as consultas e os registros locais na `sawe`, sob um só gate, com registros só para um agente corroborado. Depois, com o isolamento e a evidência do RC-14: migrar os consumidores do `sawe-role` e remover o seu script, parser e entrypoint, mantendo as funções de mediação no núcleo comum. Sem efeito sensível novo. |
| C3g | Vínculo entre grant e configuração efetiva material, sob a SEP-0002 §5 (E1) ou aqui, com uma só autoridade (D-SEP5-14, RC-13). É o gate da C3b, e segue sem ela, porque também protege os grants de hoje. |
| C3b | Depois da 1.3.0, com o isolamento (D-C0-13). Uma operação sensível individual, depois da C3a e da C3g, em host de teste controlado, com gates de reconciliação. Sem efeitos em trabalho real por padrão. |
| C4 | Só com um consumidor identificado. Adaptador MCP genérico perante revisão fixada, mapeamento schema/nome/resultado e conformidade entre transportes; demonstrar ausência de bypass. |
| C5 | Projeções explícitas para o catálogo simbólico e validação de plano para composição em shadow primeiro; passo guiado permanece confirmado e autorizado por humano. Ampliar operadores somente com consumidores reais e qualificação. |
| C6 | Protótipo entre projetos com Acessilia Toolbox ou outro provedor independente, com os seus contratos reais, suíte de conformidade e decisão de extração do protocolo. É a prova de portabilidade, e uma fixture não a substitui. |

A SEP poderá ser concluída quando o escopo obrigatório acordado (C0, C1, C2, C3a inteira, C3g e C3b, pela D-SEP5-11) tiver evidência, incluindo segundo domínio e uma composição registrada não trivial com duas ou mais capacidades. C4–C6 são direção e trabalho promovido separadamente, cada um por um caso concreto. Não adiar os pilotos existentes por esta iniciativa.

**Ordem de adoção.** Primeiro o SAWE, e depois a Acessilia Toolbox, se o projeto dela assim decidir. A release 1.3.0 trouxe a C1, a C2, a primeira parte da C3a e a C3g (D-C0-11, D-C0-13). A release não conclui esta SEP: o resto da C3a e a C3b esperam o isolamento. C4, C5 e C6 não são condições de nenhuma das duas. Autorizar cada fatia seguinte é uma decisão à parte.

| ID | Critério de aceite proposto |
| --- | --- |
| RC-01 | Toda capacidade pública migrada possui versão exata, schemas de entrada/saída, tipo semântico, exemplos, metadados de dependências/efeitos; versões desconhecidas/duplicadas e provedores inválidos falham explicitamente. Cada ID público resolve para um binding interno, cada tipo para um schema, e a classe é a do código. |
| RC-02 | Cliente com apenas instruções de bootstrap consegue descobrir, validar e invocar capacidade permitida desconhecida; list/describe expõem somente metadados autorizados, pela CapabilityView do contexto, com e sem perfil. |
| RC-03 | JSON inválido, chaves duplicadas, tentativas de coerção, estouro/violações de tamanho/profundidade e saídas inválidas são rejeitados com diagnósticos tipados estáveis. Nenhuma requisição inválida inicia efeito. |
| RC-04 | Sequências compatíveis por tipo executam; tipos semânticos diferentes com mesma forma, ciclos, bindings ausentes, limites esgotados e referências não registradas são detectados; sem avaliação arbitrária. Só folhas `query`, inclusive as aninhadas. |
| RC-05 | Composição registrada é também descobrível/invocável; efeitos/permissões aninhados não podem escalar. Falhas/desconhecidos bloqueiam etapas dependentes; validar cada folha. |
| RC-06 | Fixtures de comandos legados e nova interface são semanticamente equivalentes, inclusive recusas e casos incertos, sem alterar contratos documentados da CLI legada. O mesmo trabalho pedido pelas duas tem a mesma `operation_key` e encontra a mesma operação, em qualquer estado, sem outra chamada. |
| RC-07 | Testes de corridas com política/EFSM/geração/autorização desatualizada, grant ausente, envio ambíguo, replay, cancelamento e concorrência preservam invariantes SEP-0003/0004. Nenhum resultado previsto ou meramente retornado vira prova. |
| RC-08 | Segundo domínio acrescenta descritores/implementações sem modificar CLI/compositor genéricos; testes de arquitetura/imports verificam dependências. |
| RC-09 | Vetores de conformidade CLI e SDK produzem decisões/resultados equivalentes para mesmo contexto congelado, ou limitação explícita do transporte; sem bypass de adaptador. O mapeamento para MCP é documentado com vetores; os mesmos rodam contra o adaptador quando a C4 for promovida. |
| RC-10 | Testes de valores esperados independentes, fixtures negativas de schemas, mutações e, quando pertinente, modelo TLC mais testes de correspondência de transições/intercalação em implementação. Limites/falhas de modelo são inconclusivos, nunca prova. |
| RC-11 | Medir latência fria/quente, CPU/memória, bytes de payload, tamanho da descoberta de schemas, custos de inicialização e duração CI perante baseline; os orçamentos da C0 estão adotados (D-C0-10), e cada fatia é medida contra eles antes de ser promovida. Sem ganhos de desempenho alegados sem evidência. |
| RC-12 | Rollback preserva significado original do journal/evidências. Dry-run/observe por padrão e controle humano de ações sensíveis sobrevivem à migração; extensão incompatível exige decisão ratificada. |
| RC-13 | Um grant dado sob uma configuração efetiva material é recusado sob outra, tanto o exato quanto o escopado, sem tentativa e sem chamada externa, também quando a mudança vem depois do preflight. Uma mudança não material não o invalida. Um grant sem o vínculo é recusado no caminho novo, e grants e journal antigos ficam como estão. |
| RC-14 | Uma só CLI, com contexto verificado. Dois contextos legítimos veem visões diferentes de um só catálogo. Um contexto ausente, forjado, expirado ou de terceiro, um papel autodeclarado e um escopo, perfil, diretório, grant ou provider trocado não dão autoridade e causam zero efeitos. Nenhum caminho escapa do gate: CLI legada, SDK, stdin, lote, reflexão ou composição. A fronteira escolhida tem teste de integração no host real. No fim da C3a não existe `sawe-role` nem substituto dele. Só é atendido com isolamento, depois da 1.3.0 (D-C0-11). |
| RC-15 | Um só contrato para pessoas e agentes. Uma capacidade recém-registrada aparece na ajuda e na reflexão, com o mesmo significado e visibilidade, exemplos válidos e diagnóstico coerente, e sem parser próprio. Uma apresentação não muda resultado, código de saída nem autoridade, e não polui JSON, JSONL ou pipes de valores. Complementa o RC-02 e o RC-09. |
| RC-16 | Uma só composição, no SDK e como dado. O builder dá a mesma definição que a forma declarativa, e ir e voltar conserva tipos, IDs, limites e digest. CLI e SDK dão resultados e recusas equivalentes para um mesmo contexto congelado. Uma folha que não é `query`, direta ou aninhada, é recusada no preflight. Construir e conferir não executam nada. Complementa o RC-04 e o RC-05. |
| RC-17 | Núcleo independente e providers confiáveis. Um provider de segundo domínio entra sem mudança em núcleo, CLI ou compositor. Testes de imports não encontram motor, SAWE, Toolbox ou transporte no núcleo. Um conflito, um binding ausente e um provider não habilitado são recusados; nada de um manifesto ou payload é importado ou executado. Sem mediação não há fallback privilegiado. Complementa o RC-08 e o RC-14. |
| RC-18 | Custo de extensão, medido. Em casos comparáveis, antes e depois: a infraestrutura fixa, e por capacidade o Python, os descritores, a documentação, os testes e o tempo, com a lógica de domínio contada à parte; pontos genéricos modificados, com zero como objetivo no recorte suportado; latência, dependências e CI. Um aumento também é relatado. Nenhuma guarda ou teste é removido para economizar linhas, e nenhuma economia é alegada sem a medida. A meta é um contrato por comando e zero pontos genéricos; o custo em linhas é relatado, sem meta (D-C0-10). Complementa o RC-11. |

**Mutações que as suítes futuras precisam encontrar,** cada uma na sua suíte e nunca em um piloto real: um schema duplicado em um descritor; uma capacidade protegida mostrada pela ajuda; uma recusa que o formato humano mostra como sucesso; uma chamada feita pelo builder ou pelo `check`; um grafo conferido só na raiz; um provider importado de um payload; uma dependência concreta no núcleo; a mediação retirada; um contexto ausente tomado pelo mantenedor. Estes critérios são das fatias que os entregam, e aceitar este texto não significa que algum deles esteja atendido.

## 12. Trabalhos relacionados e posicionamento

| Trabalho | Precedente pertinente | Diferença de escopo / lição |
| --- | --- | --- |
| Pipes Unix [R1], PowerShell e Nushell [R2] | Comandos pequenos e componíveis, fluxos de objetos estruturados e comandos personalizados tipados. | Adotar fluxo de dados e ergonomia conhecidos; acrescentar contratos semânticos explícitos, versionamento e governança de efeitos. Códigos de saída do shell não são provas. |
| Common Workflow Language (CWL) [R3] | Ferramentas portáveis de linha de comando e workflows tipados, workflows aninhados, scatter/gather. | Modelo estabelecido mais próximo da composição declarativa da CLI; esta SEP enfatiza descoberta reflexiva em runtime e autoridade contextual de agentes, em vez de execução de jobs científicos. |
| MCP [R4] e OpenRPC [R5] | Descrições de ferramentas/métodos, descoberta estruturada e contratos de invocação. | Reutilizar convenções de transporte e descoberta; não inventar outro RPC sem necessidade. Composição tipada geral e semântica específica de prova/autorização do SAWE exigem contratos adicionais explícitos. |
| OWL-S (2004) [R6] | Descrição semântica de serviços com entradas, saídas, precondições e efeitos (IOPEs); processos atômicos/compostos e estruturas de controle. | Predecessor conceitual mais próximo: nomes/tipos e metadados não são novos. Preferir contratos JSON leves e evidência operacional explícita sem exigir ontologias OWL. |
| Sirin et al., SHOP2 (2004) [R7] | Tradução de OWL-S em planejamento HTN e execução de serviços compostos; resultado formal de tradução. | Precedente científico mais próximo para composição automática integrada. SAWE utiliza PDDL, observações qualificadas e execução supervisionada, não necessariamente HTN. |
| Kuter et al., ENQUIRER (2005) [R8] | Aquisição de informação durante planejamento HTN com estado inicial incompleto. | Pertinente à distinção entre observação e mutação, frescor, incerteza e replanejamento. |
| Toolformer, ToolLLM, LLMCompiler [R9–R11] | Aprendizado de uso de ferramentas, recuperação em catálogos extensos e planejamento/execução paralela de chamadas de função. | Baselines modernos para agentes; nossa hipótese é que tipos explícitos, reflexão e governança simbólica reduzem erros evitáveis e custos. |
| WebAssembly Component Model/WIT [R16] | Interfaces tipadas independentes de linguagem e composição de componentes. | Estudar identidade de interface, compatibilidade e validação em vinculação; sem exigir Wasm. |
| PDDL [R17] | Ações, estados e problemas de planejamento declarativos. | Reutilizar representação consagrada sem tratar efeitos esperados como realizados. |

OWL-S + SHOP2 é o antecedente conceitual e científico mais próximo identificado; Nushell aproxima-se especialmente da experiência desejada de CLI e CWL dos workflows declarativos. WSMO é outra tradição pertinente de serviços semânticos [R18]. A comparação é delimitada, não um teste de conformidade funcional nem revisão exaustiva da literatura. Em particular, outros trabalhos podem tratar autorização, efeitos ou recuperação de workflows mais profundamente do que esta comparação. A possível contribuição é integrar um contrato de capacidades reflexivo, leve e independente de transporte e a composição tipada limitada com um workflow agêntico neurossimbólico que qualifica explicitamente evidência, efeitos e autoridade. Separar a parte genérica em um toolkit acrescenta a hipótese de que um contrato escrito uma vez reduz o custo de cada capacidade nova (RC-18). Os seus padrões, como ports e adaptadores, são estabelecidos e não uma contribuição. Originalidade e benefícios permanecem hipóteses que exigem revisão sistemática e experimentação.

### 12.1 Potencial de avaliação científica e especificação aberta

Comparar agentes equivalentes em contratos de ferramentas inéditos, com tarefas de software e documentos:

1. CLI convencional mais documentação.
2. Ferramentas MCP padrão com funcionalidade equivalente.
3. Interface reflexiva tipada sem síntese simbólica.
4. Mesma interface com planejamento simbólico/evidência qualificada, opcionalmente com ablações de composição.

Manter fixos modelo/versão, funcionalidades das ferramentas, orçamentos, permissões, tarefas e ambiente quando viável. Distinguir o efeito da interface dos efeitos do planejador e da recuperação do catálogo. Contabilizar tarefas concluídas com oráculos de efeito independentes, chamadas inválidas, tentativas não autorizadas e violações reais, recuperação após falhas injetadas, tokens de descoberta/schemas e totais, tempo, custo e overhead. Incluir capacidades desconhecidas, divergência de versões, falhas ambíguas e contexto limitado; reportar distribuições, categorias de falha, repetições e incerteza. Tarefas do SWE-bench podem fornecer cenário de software, mas não testam sozinhas descoberta, segurança ou atribuição [R19]. Não se afirmam economias nem acurácia superior antes de medições.

Um eventual protocolo aberto (nome de trabalho **Reflective Composable Capability Protocol**, RCCP; verificação de colisão de nome pendente) seria a especificação, e o CTK uma implementação dela. Ele poderia padronizar descoberta, identidade/versão, schema de contrato, enquadramento de entrada/saída/erro, compatibilidade de tipos semânticos, metadados de efeitos, composição limitada e considerações de interoperabilidade/segurança. Manter journal, motores, implementações de política e metodologias específicos do SAWE fora do núcleo do protocolo. Começar pela SEP do projeto, dois consumidores/provedores implementados independentemente e vetores portáveis de conformidade; então discutir publicamente um rascunho reproduzível. Um Internet-Draft pode ser submetido pelo IETF Datatracker; sua publicação como RFC Informational ou Experimental independente depende de avaliação editorial e relevância para a comunidade da Internet, não significa endosso como padrão [R20–R21]. Alternativamente propor uma SEP/extensão MCP delimitada se permanecer uma lacuna demonstrável de protocolo [R22]. Este rascunho não implica RFC, submissão externa, afiliação a projeto ou adoção.

## 13. Decisões

As decisões abaixo registram direção arquitetural, não progresso de implementação. São dois grupos, e o último item diz o que a emenda não decide:

- **Ratificadas:** só como direção, pelo mantenedor: seis (01, 03, 07, 08, 11 e 15) no merge da [#160](https://github.com/A11yDevs/sawe/pull/160), e quatro (16, 17, 18 e 19) no da [#168](https://github.com/A11yDevs/sawe/pull/168). Mais três (02, 06 e 13), e a parte da 04 sobre chamadas individuais e erros, foram ratificadas no da [#173](https://github.com/A11yDevs/sawe/pull/173), com as decisões do §13.1. A 05, e a parte da 04 sobre pipes de valores, foram ratificadas com a autorização da C2 (§13.2). Nenhum dos merges autorizou uma fatia. A C0 e a C1 foram autorizadas à parte, em 29/12/2026, e estão concluídas; a C2 foi autorizada no mesmo dia (§13.2); a primeira parte da C3a, em 30/12/2026 (§13.3); as demais aguardam autorização expressa do mantenedor, e nenhuma é requisito da release 1.2.0.
- **Proposta para depois da C0:** esperam a fatia que as usa, com a sua especificação em `docs/specs/sep-0005/`. Os merges não as ratificaram, nem o mecanismo concreto do ContextProvider. Uma guarda já ratificada em outra SEP não fica facultativa por ser citada aqui.
- **Limites das quatro da emenda:** nenhuma delas cria o CTK, autoriza uma fatia, ou decide nomes, formatos, opções ou APIs.

| ID | Decisão | Estado |
| --- | --- | --- |
| D-SEP5-01 | Adotar fronteira pública de invocação independente de transporte, centrada em capacidades, com uma só CLI para humanos e agentes; manter funções comuns internamente. | Ratificada pelo mantenedor, 28/12/2026, no merge da [#160](https://github.com/A11yDevs/sawe/pull/160) |
| D-SEP5-02 | IDs pontuados com versão exata, contratos JSON estritos e tipos semânticos nominais; JSONC apenas para definições confiáveis. | Ratificada pelo mantenedor, 29/12/2026, no merge da [#173](https://github.com/A11yDevs/sawe/pull/173) |
| D-SEP5-03 | Reflexão obrigatória e sujeita a visibilidade; ajuda derivada do registro. | Ratificada pelo mantenedor, 28/12/2026, no merge da [#160](https://github.com/A11yDevs/sawe/pull/160) |
| D-SEP5-04 | Chamadas JSON individuais, lote enquadrado JSONL, pipes de valores validados para chamadas sem mutação, erros estruturados. A parte sobre chamadas individuais e erros foi ratificada pela D-C0-9, e a dos pipes de valores com a autorização da C2. O lote está adiado, e espera casos concretos de uso (§13.2). | Ratificada em parte pelo mantenedor, 29/12/2026, com a autorização da C2 |
| D-SEP5-05 | Iniciar por sequências limitadas e composições registradas, sem efeitos na v1; promover operadores posteriores apenas mediante uso e qualificação. | Ratificada pelo mantenedor, 29/12/2026, com a autorização da C2 |
| D-SEP5-06 | Classes explícitas de efeitos, definidas em código com uma só fonte, e mediação por folha; sem nova autorização, repetição insegura ou autoridade sobre o journal. | Ratificada pelo mantenedor, 29/12/2026, no merge da [#173](https://github.com/A11yDevs/sawe/pull/173) |
| D-SEP5-07 | Preservar ação → capacidade → propósito e responsabilidades dos motores; projeções são mapeamentos validados, não equivalência automática. | Ratificada pelo mantenedor, 28/12/2026, no merge da [#160](https://github.com/A11yDevs/sawe/pull/160) |
| D-SEP5-08 | Superfície pública legada permanece compatível; migrações exigem paridade e rollback. `operation_key`, journal e grants mantêm as identidades atuais. A remoção do `sawe-role`, experimental, é exceção deliberada. | Ratificada pelo mantenedor, 28/12/2026, no merge da [#160](https://github.com/A11yDevs/sawe/pull/160) |
| D-SEP5-09 | Implementar MCP como adaptador fino, fixar sua revisão; sem dependência obrigatória de transporte ou implantação de serviço. | Proposta para depois da C0 |
| D-SEP5-10 | Almejar protocolo compartilhado com Acessilia Toolbox após inventário de compatibilidade e segunda implementação, provado na C6; evitar extração prematura. Separar o código genérico no início (D-SEP5-18) é outro assunto: não publica protocolo, não assume compromisso de interoperabilidade e não prova portabilidade. | Proposta para depois da C0 |
| D-SEP5-11 | C0, C1, C2, C3a, C3g e C3b são o recorte de conclusão; C4–C6 são promovidas separadamente, por caso concreto; sem bloqueio de release/piloto ou exigência de Z3. O recorte conclui a SEP, e não mais a 1.3.0 (D-C0-11, D-C0-13). | Ratificada pelo mantenedor, 28/12/2026, no merge da [#160](https://github.com/A11yDevs/sawe/pull/160) |
| D-SEP5-12 | Avaliação científica e possível RFC aberta/proposta MCP sucedem evidência e revisão comunitária; sem reivindicar novidade agora. | Proposta para depois da C0 |
| D-SEP5-13 | Validador nativo em runtime sobre um subconjunto fechado e versionado de JSON Schema, sem dependência adicional de validador de terceiros no runtime da infraestrutura genérica; `jsonschema` só no desenvolvimento e na CI, como oráculo de paridade. A eventual adoção do CTK como dependência do SAWE tem qualificação e decisão próprias (§10.1). | Ratificada pelo mantenedor, 29/12/2026, no merge da [#173](https://github.com/A11yDevs/sawe/pull/173) |
| D-SEP5-14 | Um caminho sensível novo exige grant vinculado à configuração efetiva material, exato ou escopado; a C3g vem antes da C3b. | Ratificada pelo mantenedor, 30/12/2026, no merge da [#184](https://github.com/A11yDevs/sawe/pull/184) |
| D-SEP5-15 | Substituir a D-SEP4-8 quanto ao mecanismo de entrada: uma só CLI `sawe`, mediação por contexto verificado e um só executor; o `sawe-role` é removido no fim da C3a, sem shim, sob o RC-14. A D-SEP4-7 e as outras guardas permanecem. A C3a foi dividida, e a remoção é da sua segunda parte (D-C0-11). | Ratificada pelo mantenedor, 28/12/2026, no merge da [#160](https://github.com/A11yDevs/sawe/pull/160) |
| D-SEP5-16 | Um só contrato, registro e serviço de invocação, de que derivam as interfaces para pessoas e programas; a CLI é feita primeiro para máquinas e amigável para pessoas, uma por toolbox. Não fixa sintaxe de formatos, flags geradas ou autocompletar, e não pede TUI. | Ratificada pelo mantenedor, 29/12/2026, no merge da [#168](https://github.com/A11yDevs/sawe/pull/168) |
| D-SEP5-17 | SDK funcional e reflexivo, cujas composições usam a mesma representação declarativa e serializável das demais interfaces. A composição pública na v1, seja qual for a interface, admite só folhas `query`, inclusive as aninhadas. Não fixa API concreta, sintaxe, operador posterior ou mecanismo de transporte, e não admite código arbitrário nem composição com efeitos. As sequências e os operadores concretos ficam na D-SEP5-05, que esta não ratifica. | Ratificada pelo mantenedor, 29/12/2026, no merge da [#168](https://github.com/A11yDevs/sawe/pull/168) |
| D-SEP5-18 | O CTK como toolkit genérico e portável, de preferência em repositório próprio, depois da evidência da C0 e de decisão expressa; uma toolbox é uma instância lógica, e o SAWE o primeiro consumidor. Não cria repositório ou pacote, não fixa versão, e não declara compatibilidade com a Toolbox nem RFC. | Ratificada pelo mantenedor, 29/12/2026, no merge da [#168](https://github.com/A11yDevs/sawe/pull/168) |
| D-SEP5-19 | Fronteira hexagonal e funcional: inversão de dependências, ports e adaptadores, registro, providers confiáveis e Composition Root. O núcleo não depende de consumidor ou implementação, e o host conserva a autoridade. Não impõe hierarquia de classes, framework de injeção ou sistema novo de segurança. | Ratificada pelo mantenedor, 29/12/2026, no merge da [#168](https://github.com/A11yDevs/sawe/pull/168) |

### 13.1 As decisões da C0

Ratificadas pelo mantenedor em 29/12/2026, no merge da [#173](https://github.com/A11yDevs/sawe/pull/173). A evidência e os porquês estão no [parecer da C0](https://github.com/A11yDevs/sawe/blob/main/docs/specs/sep-0005/parecer-c0.md).

| ID | Decisão | O que muda aqui |
| --- | --- | --- |
| D-C0-5 | O CTK nasce em repositório próprio, com o módulo `ctk`, a distribuição `a11ydevs-ctk` e a licença MIT. | §10.1 |
| D-C0-6 | Até a C3a, o CTK é dependência só de desenvolvimento do SAWE; dali em diante, versão exata com SHA-256. | §10.1 |
| D-C0-7 | Os IDs aceitam `_`. O perfil aceita `type` com dois nomes, se um for `null`, e só inteiros nos números de um schema. Nada mais entra na versão 1 do perfil. | §5.1, §5.2, D-SEP5-13 |
| D-C0-8 | Uma só forma fechada do envelope, e os códigos de saída da interface nova. | §6.2 |
| D-C0-9 | Ratificar as D-SEP5-02, 06 e 13, e a parte da D-SEP5-04 sobre chamadas individuais e erros. | §13 |
| D-C0-10 | Adotar os orçamentos das [medidas](https://github.com/A11yDevs/sawe/blob/main/docs/specs/sep-0005/medidas-e-distribuicao.md). A meta é um contrato por comando e zero pontos genéricos; linhas são relatadas, sem meta. | RC-11, RC-18 |
| D-C0-11 | A C3a se divide. O gate comum, as consultas e os registros de agentes corroborados entram na 1.3.0; a remoção do `sawe-role` e o RC-14 inteiro esperam o isolamento. | §4.1, §11, D-SEP5-11, D-SEP5-15, RC-14 |
| D-C0-12 | A D-SEP4-9 fica no `sawe-role`. No caminho novo, uma identidade desconhecida não faz registro algum. | §4.1, SEP-0004 |
| D-C0-13 | A C3b sai da 1.3.0 e espera o isolamento. A C3g segue. | §11, D-SEP5-11 |

### 13.2 As decisões que abrem a C2

Tomadas pelo mantenedor em 29/12/2026, no projeto, ao autorizar a fatia C2. A [especificação da C2](https://github.com/A11yDevs/sawe/blob/main/docs/specs/sep-0005/especificacao-c2.md) tem os detalhes (D-C2-1 a 6), ratificados no merge da [#176](https://github.com/A11yDevs/sawe/pull/176).

- **Ratificada: D-SEP5-05.** A composição na v1 é uma sequência limitada de consultas, conferida antes de rodar, e um host pode instalar uma como capacidade.
- **Ratificados: os pipes de valores da D-SEP5-04.** Consultas são encadeadas no shell com `--value`.
- **Adiado: o lote JSONL da D-SEP5-04.** Ele é preservado como evolução futura. Retomá-lo pede um caso concreto de uso que nem uma chamada individual, nem um pipe, nem uma composição atenda, e uma decisão própria.
- **Mantidas separadas:** a composição pelo shell e a composição tipada pelo CTK (§7.1).
- **Autorizada: a C2, e só ela.** As fatias seguintes ainda aguardam autorização expressa.

### 13.3 As decisões que abrem a primeira parte da C3a

Tomadas pelo mantenedor em 30/12/2026, no projeto, ao autorizar a primeira parte da C3a. A [especificação dela](https://github.com/A11yDevs/sawe/blob/main/docs/specs/sep-0005/especificacao-c3a-1.md) tem os detalhes (D-C3A-1 a 15), que o merge da [#178](https://github.com/A11yDevs/sawe/pull/178) ratificou no mesmo dia.

- **Quem não é reconhecido** só tem ajuda, descoberta e consultas neutras. Para uma pessoa, a restrição é transitória, até haver um mecanismo confiável que estabeleça o contexto humano. Os comandos atuais não mudam.
- **O `sawe-role`** fica só como mecanismo transitório, sem expansão funcional, e a sua remoção futura é preservada.
- **Os nomes das ações no perfil,** e o formato dele, não mudam. Quem usa as regras antigas sem declarar o papel precisa acrescentar o papel e a política do domínio. A tradução para os IDs é uma só, explícita e testável, no SAWE, sem duplicar políticas e sem nada do SAWE no CTK.
- **As regras do `coordinator-sawe.json`** passam para o caminho conferido, com testes contra desvios da mediação e regressões funcionais.
- **Mediação contextual não é isolamento efetivo.** O RC-14 continua aberto depois desta parte.
- **Autorizada: a primeira parte da C3a, e só ela.** As fatias seguintes ainda aguardavam autorização expressa.

### 13.4 A autorização da C3g

Dada pelo mantenedor em 30/12/2026, no projeto, sem ressalvas. A [especificação dela](https://github.com/A11yDevs/sawe/blob/main/docs/specs/sep-0005/especificacao-c3g.md) tem as D-C3G-1 a 9, que o merge da [#184](https://github.com/A11yDevs/sawe/pull/184) ratificou no mesmo dia, com a D-SEP5-14. Elas respondem à questão de qual projeção da configuração um grant cobre. **Ela está concluída:** o mantenedor mesclou a implementação, a [#185](https://github.com/A11yDevs/sawe/pull/185), em 30/12/2026.

- **Autorizada: a C3g, e só ela.** O resto da C3a e a C3b aguardam o isolamento e uma autorização expressa.

### 13.5 O corte da 1.4.0

**Ratificada pelo mantenedor, 30/12/2026, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188).** A direção é desse dia: remover o legado, quebrar a compatibilidade das interfaces e reduzir o recorte. Ela veio junto da [SEP-0006](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0006-delimitacao-de-responsabilidade.md), que tem os porquês. Onde as linhas acima divergem desta seção, vale esta seção. O código a segue por partes, e até uma parte estar em `main` o que ela substitui continua lá. As entregas da 1.3.0 não mudam.

**O isolamento que o RC-14 pede não foi alcançado, e nada aqui diz que foi.** A condição é substituída por uma decisão, porque o que ela protegia sai do produto: o SAWE deixa de despachar, publicar e autorizar efeitos externos.

| O que muda | Até a 1.3.0 | A partir da 1.4.0 |
| --- | --- | --- |
| As fatias C0, C1 e C2 | Concluídas | Mantidas: contratos, reflexão e composição só de consultas |
| O resto da C3a (D-C0-11, D-SEP5-15) | Espera o isolamento | Feito pelo corte: o `sawe-role`, o parser e as regras dele, e a gramática de comandos saem, sem alias nem shim |
| Quem pode registrar (D-C0-12) | Só um agente corroborado do OpenCode | Um consumidor que o perfil declara, com a capacidade na lista dele e `--mode execute`. O nome é escopo e não prova identidade. Sem um consumidor declarado, nada é registrado |
| RC-14 | Uma só CLI, contexto verificado, isolamento e nenhum `sawe-role` | Uma só CLI e um só gate. Um consumidor ausente, desconhecido ou sem a capacidade, e um escopo, perfil ou operação de outro, causam zero efeitos. Nenhum caminho legado fica. Nada sensível é oferecido. O isolamento passa a ser condição da C3b |
| C3g, RC-13 e D-SEP5-14 | Grants ligados à configuração material | Os grants de despacho e de publicação saem com os seus executores. O requisito fica para qualquer decisão sensível futura: um caminho novo não aceita grant sem o vínculo |
| C3b (D-C0-13) | Depois da 1.3.0, com o isolamento | Depois da 1.4.0, para um efeito interno sensível com caso concreto e uma autoridade que quem pede não possa declarar. Nunca um despacho por nome. Enquanto isso, não tem substituto privilegiado |
| C4, C5 e C6 | Cada uma promovida por um caso concreto | O mesmo, depois da 1.4.0. Um segundo cliente do mesmo contrato não é a prova entre projetos da C6 |
| O recorte de conclusão (D-SEP5-11) | C0, C1, C2, C3a, C3g e C3b | O mesmo para esta SEP. A C3b não é critério da 1.4.0 |
| SEP-0004: D-SEP4-7, 8 e 9 | A classe de uma ação é código; uma entrada própria; identidade desconhecida registra ali | A D-SEP4-7 fica. A D-SEP4-8 e a D-SEP4-9 terminam com o `sawe-role` |
| Estabilidade (V1-D1 da SEP-0001, D-SP-3) | A superfície da 1.x é estável | A promessa termina na 1.3.0, pela exceção de protótipo (D-SEP6-05) |

Questões abertas ao arquiteto: se e como uma composição pode ter efeitos depois da v1; que isolamento usar, e a que custo; qual host, segundo domínio e efeito controlado a qualificar; se o perfil de schemas cresce para os contratos da Toolbox, de que 26 dos 72 cabem com um adaptador; o formato do manifesto, a alocação de namespaces e a sintaxe do formato humano; se e quando padronizar protocolo compartilhado. Resolver com inventário em vez de inventar runtime paralelo.

## 14. Referências

### Referências do projeto SAWE

- [S1] SAWE, [README](https://github.com/A11yDevs/sawe/blob/main/README.md), [arquitetura vigente](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/current.md) e [superfície pública estável](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/public-surface.md).
- [S2] SAWE, [SEP-0001: escopo da 1.0.0](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0001-escopo-1.0.0.md).
- [S3] SAWE, [SEP-0002: extensibilidade](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0002-extensibilidade.md).
- [S4] SAWE, [SEP-0003: qualificação simbólica](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0003-qualificacao-simbolica.md).
- [S5] SAWE, [SEP-0004: transições declarativas](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0004-transicoes-declarativas.md); [índice e regras das SEPs](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/README.md).
- [S6] SAWE, [composition.py](https://github.com/A11yDevs/sawe/blob/main/src/sawe/composition.py), [cli.py](https://github.com/A11yDevs/sawe/blob/main/src/sawe/cli.py) e [contratos de efeitos F03](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/f03-expected-effect-contracts.md).

### Referências técnicas e científicas

- [R1] POSIX Shell Command Language, [Pipelines](https://pubs.opengroup.org/onlinepubs/9799919799/utilities/V3_chap02.html).
- [R2] Nushell, [Pipelines](https://www.nushell.sh/book/pipelines.html), [Custom Commands](https://www.nushell.sh/book/custom_commands.html); Microsoft, [PowerShell about_Pipelines](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_pipelines).
- [R3] Common Workflow Language, [v1.2.1 standards](https://www.commonwl.org/v1.2/) e [Workflow](https://www.commonwl.org/v1.2/Workflow).
- [R4] Model Context Protocol, [Tools, revision 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) e [revision changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog); [2025-11-25 tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools) para comparação histórica.
- [R5] OpenRPC, [Specification](https://spec.open-rpc.org/).
- [R6] Martin, D. et al. (2004). *OWL-S: Semantic Markup for Web Services*. W3C Member Submission, 22 de novembro de 2004. [Text](https://www.w3.org/submissions/OWL-S/). Uma submissão de membros, não uma Recomendação W3C.
- [R7] Sirin, E.; Parsia, B.; Wu, D.; Hendler, J.; Nau, D. (2004). *HTN planning for Web Service composition using SHOP2*. Journal of Web Semantics, 1(4), 377–396. [DOI 10.1016/j.websem.2004.06.005](https://doi.org/10.1016/j.websem.2004.06.005); [PDF dos autores](https://www.cs.umd.edu/~nau/papers/sirin2004htn.pdf).
- [R8] Kuter, U.; Sirin, E.; Parsia, B.; Nau, D.; Hendler, J. (2005). *Information gathering during planning for Web Service composition*. Journal of Web Semantics, 3, 183–205. [DOI 10.1016/j.websem.2005.07.001](https://doi.org/10.1016/j.websem.2005.07.001).
- [R9] Schick, T. et al. (2023). *Toolformer: Language Models Can Teach Themselves to Use Tools*. [arXiv:2302.04761](https://arxiv.org/abs/2302.04761).
- [R10] Qin, Y. et al. (2023). *ToolLLM: Facilitating Large Language Models to Master 16000+ Real-world APIs*. [arXiv:2307.16789](https://arxiv.org/abs/2307.16789).
- [R11] Kim, S. et al. (2023). *An LLM Compiler for Parallel Function Calling*. [arXiv:2312.04511](https://arxiv.org/abs/2312.04511).
- [R12] [RFC 8259, JSON](https://www.rfc-editor.org/rfc/rfc8259); [JSON Schema Draft 2020-12](https://json-schema.org/draft/2020-12/); [JSON Lines convention](https://jsonlines.org/) (não é um tipo de mídia padronizado pela IETF).
- [R13] Rundgren, A. et al. (2020). [RFC 8785, JSON Canonicalization Scheme](https://www.rfc-editor.org/rfc/rfc8785).
- [R14] Bryan, P. et al. (2013). [RFC 6901, JSON Pointer](https://www.rfc-editor.org/rfc/rfc6901).
- [R15] Miller, M. S.; Yee, K.-P.; Shapiro, J. (2003). *Capability Myths Demolished*. [Relatório técnico](https://srl.cs.jhu.edu/pubs/SRL2003-02.pdf).
- [R16] Bytecode Alliance, WebAssembly Component Model, [WIT reference](https://component-model.bytecodealliance.org/design/wit.html) e [Component Model repository](https://github.com/WebAssembly/component-model).
- [R17] McDermott, D. et al. (1998). *PDDL — The Planning Domain Definition Language*. [Manual AIPS-98](https://ipc08.icaps-conference.org/deterministic/data/mcdermott-et-al-tr-1998.pdf).
- [R18] W3C Member Submission (2005), [Web Service Modeling Ontology (WSMO)](https://www.w3.org/submissions/WSMO/).
- [R19] Jimenez, C. E. et al. (2023). *SWE-bench: Can Language Models Resolve Real-World GitHub Issues?* [arXiv:2310.06770](https://arxiv.org/abs/2310.06770).
- [R20] IETF, [Submitting your Internet-Draft](https://authors.ietf.org/submitting-your-internet-draft).
- [R21] RFC Editor, [Independent Submissions](https://www.rfc-editor.org/authors/rfc-independent-submissions/).
- [R22] MCP, [Specification Enhancement Proposals](https://modelcontextprotocol.io/seps).

As fontes centrais e os principais antecedentes técnicos/científicos foram consultados durante a elaboração; referências bibliográficas complementares merecem revisão integral antes de uma RFC formal ou publicação científica. Os exemplos são contratos ilustrativos propostos, não comandos atualmente suportados.
