# SEP-0005 — Arquitetura reflexiva, tipada e componível de capacidades

**Estado:** Proposta (não ratificada).\
**Data:** 28/12/2026.\
**Tipo:** Arquitetura e interoperabilidade.\
**Horizonte:** Adoção incremental após a qualificação das fundações pertinentes da SEP-0004; nenhuma versão de release é reservada. Esta proposta não bloqueia os pilotos operacionais existentes.\
**Idioma:** Tradução brasileira do rascunho canônico em inglês: `sep-0005-reflective-composable-capabilities.md`.\
**Relação:** [SEP-0001](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0001-escopo-1.0.0.md), [SEP-0002](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0002-extensibilidade.md), [SEP-0003](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0003-qualificacao-simbolica.md), [SEP-0004](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0004-transicoes-declarativas.md).

## 1. Resumo

O SAWE (Symbolic Agentic Workflow Engine) deve expor suas funcionalidades públicas por meio de uma interface uniforme, versionada e autodescritiva de capacidades, compartilhada por humanos, agentes baseados em modelos de linguagem, planejadores simbólicos e software convencional. Uma capacidade é uma operação semântica com contratos, condições de admissibilidade e efeitos explícitos, não apenas uma função de linguagem de programação ou um comando de shell.

Esta SEP propõe um registro de capacidades, reflexão, invocação tipada em JSON, uma interface de linha de comando (CLI) componível, um modelo limitado de composição declarativa e adaptadores de transporte, particularmente MCP. Uma composição registrada pode tornar-se uma capacidade. Os motores simbólicos existentes permanecem autoridades dentro de suas respectivas responsabilidades. Planejamento, permissão, autorização humana, execução, observação e comprovação continuam separados.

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
- Reflexão legível por máquina e ajuda humana gerada a partir do mesmo registro.
- Entradas, saídas e erros estruturados estritos, versionamento e classificação explícita de efeitos.
- Preferência funcional: entradas explícitas, valores imutáveis, ausência de estado de trabalho mutável oculto, efeitos colaterais controlados e composição reutilizável.
- Composição verificável estaticamente quando viável, sempre com validação em runtime, e integração com planejamento e qualificação simbólicos existentes.
- Compatibilidade incremental, extensão independente de domínio e interoperabilidade verificável entre projetos.

Não objetivos: substituir Python, journal, PDDL, CLIPS, Rego ou EFSM; prometer efeitos remotos exatamente uma vez; desenvolver uma linguagem de shell, avaliador de propósito geral, carregador arbitrário de plugins, coordenador de transações distribuídas ou motor persistente de metodologia; tornar Docker, MCP, Java, Z3, um planejador externo ou um serviço de rede obrigatórios na instalação base; ampliar retroativamente a autonomia dos agentes ou reivindicar originalidade científica.

## 3. Conceitos e modelo semântico

| Conceito | Significado nesta SEP |
| --- | --- |
| Função | Mapeamento computacional de entradas a um resultado; uma função pura é determinística e não produz efeito colateral externamente observável para entrada e implementação/configuração fixas. |
| Capacidade | Operação semântica nomeada, versionada e enquadrada por contratos de entradas, resultados, erros, efeitos e condições de execução. Pode ser implementada por função, adaptador, serviço ou composição. |
| Adaptador | Vínculo confiável de uma capacidade a uma implementação/transporte concreto. Não é a identidade semântica da capacidade. |
| Ação | Representação de domínio/planejador de uma mudança candidata, com bindings, precondições e efeitos esperados. Uma ação pode referenciar uma capacidade; nem toda capacidade é ação planejável. |
| Propósito | Objetivo pretendido e contrato de efeito de uma operação/tentativa, definidos pelo domínio. |
| Grant (concessão de autorização) | Autoridade derivada de uma identidade confiável ou aprovação humana, delimitada a uma operação permitida específica. Descobrir uma capacidade ou possuir seu nome não constitui grant. |
| Composição | Estrutura validada de fluxo de dados/controle que conecta invocações de capacidades. |
| Reflexão | Inspeção dos contratos registrados e visíveis de capacidades e seus metadados. |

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
| `sawe` | Registro genérico, validação de descritores/contratos, protocolo de invocação, infraestrutura limitada de composição e invariantes existentes do journal/segurança. Sem semântica de GitHub, Orca ou documentos. |
| Pacotes de domínio (p. ex. `sawe_dev`) | Tipos semânticos, definições públicas de capacidades, propósitos, mapeamentos para ações de planejamento, regras de evidência do domínio. |
| Pacotes de integração (p. ex. `sawe_orca`) | Implementações/adaptadores confiáveis, origem e identidade de observações, mediação do host, adaptadores de transporte e recibos específicos de efeito. |
| Composição do host | Registro explícito de provedores confiáveis e instalados; perfil selecionado, identidade observada, política e contexto de autoridade. |
| Qualificação | Tabelas independentes, modelos, testes, fixtures de conformidade; sem autoridade para invocar efeitos. |

Respeitar a distinção da SEP-0002 entre pacotes instalados, presets, perfis e grants. Nenhum descritor fornecido por usuário pode importar módulos Python, carregar código CLIPS/Rego arbitrário, nomear um executável de shell ou adicionar autoridade dinamicamente. O perfil seleciona e restringe; não pode sobrescrever a classe obrigatória de efeitos da capacidade nem as guardas do núcleo.

## 5. Registro e contratos de capacidades

### 5.1 Identidade e versão

Sintaxe proposta de identificadores (ASCII, diferencia maiúsculas/minúsculas): `namespace.subnamespace.name@N`, em que cada segmento é `[a-z][a-z0-9-]*`, há pelo menos dois segmentos e `N` é um inteiro positivo sem zeros à esquerda. A versão do protocolo é independente da versão da capacidade. Exemplos: `reflect.list@1`, `planning.solve@1`, `dev.review.publish@2`.

Os nomes descrevem semântica, não fornecedores. Versões exatas são obrigatórias para invocação programática; sem "latest" implícito, alias ou upgrade incompatível. Uma versão não pode modificar de modo incompatível seu significado observável, campos obrigatórios, efeitos ou fronteira de segurança. Mudanças que exigem nova semântica recebem nova versão; mudanças compatíveis de implementação continuam rastreáveis por digest de implementação/configuração. IDs existentes do SAWE, como IDs de catálogos de planejamento ou propósitos, não são automaticamente capacidades da CLI; inventário, mapeamento explícito e revisão de compatibilidade devem preceder a migração.

**O ID novo é um endereço, não uma identidade nova.** Os nomes atuais, como `publish_review`, seguem `[a-z][a-z0-9_]*` e não são IDs válidos aqui, nem o inverso. O nome participa da `operation_key` do journal e é comparado exatamente por um grant. Por isso `operation_key`, registros do journal e grants mantêm o nome atual do domínio, e o registro de capacidades guarda um mapa um para um, conferido, do ID base (o ID sem a versão) de cada capacidade que um domínio já declara para esse nome. O mesmo trabalho pedido por qualquer dos caminhos encontra o mesmo registro, inclusive um `uncertain`. Uma versão nova, sozinha, nunca muda a chave: só o domínio pode declarar que algo é outro trabalho, com outro nome.

O registro é construído a partir de provedores instalados explicitamente confiáveis. Rejeita IDs ambíguos, conflitos, referências não resolvidas e ciclos em composições registradas. A reflexão lista apenas capacidades atendidas e visíveis; estar listada não significa poder ser executada agora. A identidade da implementação inclui a configuração efetiva pertinente e as versões de regras/modelos. Digests existentes do SAWE não devem ser redefinidos silenciosamente. Para novos digests portáveis, especificar a serialização canônica e suas restrições de números/Unicode (RFC 8785 é uma candidata) [R13]. Um digest estabelece identidade, não confiança ou correção.

### 5.2 Contratos e tipos semânticos

Cada capacidade pública DEVE declarar:

- ID exato, versão de descritor/protocolo, propósito conciso e descrição legível por humanos, exemplos e metadados de descontinuação/substituição quando pertinentes.
- IDs e digests dos tipos de entrada e de saída bem-sucedida, cujos schemas pertencem ao registro de tipos e são resolvidos localmente; dialeto JSON Schema; erros e estados de resultado padronizados.
- Classe de efeitos, semântica de determinismo/cache/repetição, limites de recursos e dependências.
- Quando aplicáveis: precondições, efeitos esperados, requisitos de autorização, contrato de evidência/recibo e bindings de domínio; metadados descritivos não os impõem por si sós.
- Vínculo e identidade de implementação confiável (nativa, subprocesso, adaptador remoto ou composição). Detalhes privados não precisam ser expostos.

Preferir um subconjunto suportado, explicitamente documentado, do JSON Schema 2020-12 [R12]; contratos de objetos fechados por padrão, validação estrita, tratamento determinístico de números e sem coerção automática entre strings, números e booleanos. Rejeitar chaves duplicadas, números que não pertencem ao JSON e recuperação remota de schemas não confiáveis. O validador deve impor o perfil selecionado em runtime na nova interface pública; isso não redefine as decisões de validação exclusivamente para qualificação ou EFSM das SEP-0003/0004. A escolha proposta (D-SEP5-13) é um validador nativo, sem dependência nova em runtime, sobre um conjunto fechado de palavras-chave: `type`, `properties`, `required`, `additionalProperties`, `items`, `enum`, `const` e os limites de tamanho e de intervalo. Um schema com qualquer outra palavra-chave é recusado no registro. O `jsonschema` continua no desenvolvimento e na CI, como oráculo de paridade, como na SEP-0004.

Um tipo tem um só dono: seu schema é registrado uma vez, sob o seu ID, e um descritor cita o ID e o digest, nunca uma cópia do schema. Um digest que não confere recusa o registro. Estrutura não é significado. Um ID de commit Git e um hash de conteúdo documental podem ambos ser strings, mas não são intercambiáveis. Utilizar IDs nominais e versionados de tipos no registro e validar valores concretos contra seus schemas. Na composição v1, aceitar IDs e digests declarados de tipos idênticos ou um adaptador de compatibilidade/migração registrado explicitamente. Não tentar inferência geral de subtipagem por JSON Schema. Projeções/bindings explícitos são conferidos e validados em cada aresta consumidora.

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
  "typeDigests": {"text.value@1": "sha256:<digest of the type>"},
  "effects": {"class": "pure", "deterministic": true},
  "limits": {"maxInputBytes": 65536, "timeoutMs": 1000}
}
```

O descritor implantado também vincula uma versão/identidade de implementação, o dialeto do schema e as identidades do registro de tipos. A implementação/versão da normalização Unicode pertence à configuração efetiva. Schemas detalhados de descritores e vetores de canonicalização são entregáveis, não padrões existentes alegados.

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

As quatro primeiras são o mínimo; as três últimas podem inicialmente ser seções de `describe`. A listagem é limitada e reproduzível para um snapshot de catálogo e contexto de visibilidade; cursores não são tokens de autorização. Distinguir desconhecida, indisponível, não visível e não admissível no momento, sem vazar entradas protegidas do catálogo. Documentação externa é dado, não instrução. Uma consulta contextual atual pode explicar uma recusa, mas não garantir futura admissão.

## 6. CLI e protocolo de comunicação

### 6.1 Invocação

Uma gramática com versão exata e um único payload estruturado:

```text
sawe [<context>] <capability-name>@<version> [--live [--confirm <digest>]] [--value] [<json-object>]
sawe [<context>] --jsonl
sawe [--help]

<context> = [--profile <name>] [--config-dir <dir>] [--state-dir <dir>] [--authorization <file>]
```

O placeholder anterior a @ significa o nome pontuado sem versão; `--value` é o modo de saída restrito definido abaixo. O contexto, definido depois dos exemplos, nunca faz parte do payload. A invocação individual aceita um objeto JSON de um argumento **ou** stdin, jamais ambos; a omissão de argumento lê exatamente um objeto até EOF (TTY interativo sem entrada fornece instruções de uso, não mutação implícita). JSON é o formato dos dados; JSONL é o enquadramento de um fluxo de mensagens independentes. JSONC destina-se apenas a definições estáticas confiáveis, não à comunicação. Sem interpolação de shell, seletor de executável ou opções operacionais globais não declaradas em um payload. Configuração do host/bootstrap e autenticação permanecem separadas; o perfil é escolhido pelo contexto, nunca por um payload.

```bash
sawe reflect.list@1 '{"namespace":"planning"}'
sawe reflect.describe@1 '{"capability":"workflow.context@1"}'
sawe reflect.validate@1 '{"capability":"text.normalize@1","input":{"text":"hello"}}'
sawe text.normalize@1 < payload.json
sawe --jsonl < requests.jsonl
sawe --profile NAME dev.review.publish@1 < review.json                              # observes
sawe --profile NAME --authorization grant.json dev.review.publish@1 --live < review.json  # executes
```

**Contexto de uma invocação.** É dado fora do payload, por quem inicia o processo, com as opções que já são estáveis na 1.0.0:

- **Perfil.** Seleciona o domínio e, com ele, as capacidades, a política e o runtime. Sem perfil, só são listadas e invocáveis as capacidades que não pertencem a um domínio, como as de reflexão e as puras; qualquer outra responde com uma recusa que diz que falta o perfil.
- **Autorização e estado.** `--authorization`, `--config-dir` e `--state-dir` mantêm o sentido atual. Indicar um arquivo de autorização não prova autoridade: ele é conferido como hoje.
- **Modo.** O padrão é *observar*: uma capacidade `sensitive` (§7.3) é avaliada e nada é executado. `--live` pede a sua execução, e é recusado para qualquer outra classe. Uma `local` grava quando é chamada, como o seu comando faz hoje, sob a mesma mediação. Onde o contrato atual exige confirmação, como no passo guiado, também é preciso `--confirm` com o digest da proposta.
- **Lote.** O contexto vale para o fluxo inteiro e um registro não pode mudá-lo. Na v1 um lote não grava nem executa: `--jsonl` não aceita `--live`, e o pedido de uma capacidade `local` é recusado.

O SDK e os outros transportes levam as mesmas quatro coisas como argumentos do host, separadas da entrada.

Os exemplos ilustram nomes propostos. Os comandos legados e `--help` permanecem suportados durante a migração. Autocompletar do shell e ajuda compacta podem ser gerados a partir da reflexão. Preferir stdin para dados grandes ou sensíveis; argv pode ser visível à inspeção de processos. Credenciais não devem ser embutidas em payloads ou logs.

### 6.2 Enquadramento para máquinas e erros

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

`path` é um JSON Pointer [R14] para o valor mais interno que existe; quando falta uma propriedade, é o objeto que não a tem (aqui a raiz, `""`), e `property` diz o que falta.

Os resultados são disjuntos: `ok`, `observed`, `refused`, `unknown`, `error`, `pending`, `uncertain` (`observed` apenas para uma capacidade `sensitive` cuja execução não foi pedida; os dois últimos apenas quando ela suporta ciclo de vida operacional). `unknown` diz que não se sabe o necessário para responder, e lista o que falta. Não é recusa nem sucesso, e bloqueia o que depende dele. `refused` traz `by`: `policy`, `authorization`, `state`, `role`, `guided-step` ou `context`.

Correspondência proposta com as respostas atuais, que a C0 confirma contra as fixtures:

| Resposta atual | Resultado |
| --- | --- |
| Resposta de uma consulta; `plan` com `plan_found`, `goal_satisfied` ou `unsolvable_in_model`; `step` com `proposed` ou `goal_satisfied` | `ok` |
| `check`, e `dispatch` sem `--live`: `observed` | `observed`, com `allowed` |
| `denied` | `refused`, `by` `policy` ou `authorization` |
| `step`: `refused` | `refused`, `by` `guided-step` |
| `step`: `blocked` | `unknown` quando não se chegou a um plano ou houve abstenção; nos outros casos `refused`, `by` `guided-step` |
| `plan`: `abstain` ou `search_limit` | `unknown` |
| Máquina de estados: `refused`; `unknown` | `refused`, `by` `state`; `unknown` |
| `submitted` | `pending`, com a operação |
| `error`; `plan` com `invalid_model` | `error`; `uncertain` quando um efeito pode ter começado |

Os códigos atuais em `reasons` são mantidos na resposta. Os comandos legados mantêm seu próprio `status` e seus códigos de saída.

Um resultado com efeitos inclui referências a operação durável, tentativa, recibo e evidências quando disponíveis; estado da operação, realização do efeito, atribuição e satisfação existentes permanecem separados. Códigos estáveis de diagnóstico distinguem sintaxe/validação, versão/tipo, provedor indisponível, recusa de política, ausência de autorização, contexto desatualizado, limites de recursos, falha de implementação e efeito externo ambíguo.

O stdout para máquinas contém exclusivamente dados contratuais; stderr transporta diagnósticos com dados sensíveis suprimidos. Chamadas individuais retornam por padrão o envelope da resposta; um modo específico `--value` emite somente um resultado bem-sucedido e validado, nada emitindo em falha (código de saída não zero); restringir esse modo de valor bruto a capacidades puras ou observacionais. Definir as categorias de saída da interface nova no contrato detalhado sem modificar os códigos legados. JSONL termina com código não zero em qualquer falha de requisição ou fluxo; os envelopes de cada registro são a referência, não o status de processo. Nenhuma invocação em lote é implicitamente atômica, e timeout/cancelamento não implica ausência de efeito.

## 7. Composição funcional

### 7.1 Pipelines externos e grafos internos tipados

Pipelines Unix externos permitem reuso simples; o compositor interno limitado permite validação do grafo inteiro e execução controlada.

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

**Na v1 uma composição não tem efeitos.** `compose.check` e o registro recusam um grafo com qualquer folha que grave ou modifique algo, diretamente ou por uma composição aninhada. O journal conhece operações e tentativas, não instâncias de composição, e nada poderia dizer o que fazer com a primeira folha quando a segunda terminou `uncertain` e o grafo é pedido de novo. Composição com efeitos precisa de uma decisão própria, com a retomada, uma mediação e uma autorização por folha, e a relação com o workflow persistente que a SEP-0002 deixa para depois. O que este documento diz de folhas com efeitos em um grafo é condição para essa decisão.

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

| Classe | Classe no código (SEP-0004) | Exemplo | Regra operacional |
| --- | --- | --- | --- |
| Pura | `query` | `contract.validate@1`, `planning.compile@1` congelada | Referencialmente transparente para implementação/configuração fixas; cache apenas quando demonstrado o determinismo da implementação e de suas entradas efetivas. |
| Observação | `query` | `workflow.context@1`, leitura de status externo | Não modifica intencionalmente estado de negócio gerenciado; frescor, identidade, cobertura e proveniência importam. |
| Registro local | `local` | Registro de Work Unit/tentativa; `sawe next`, que grava o que lê | Mutação do journal, conferências de revisão e política de papel; classificar pelos efeitos reais. |
| Mutação sensível | `sensitive` | dispatch, publish, close, recover, merge | Autoridade humana existente, binding exato, recibo e reconciliação. |

A classe de uma ação é código (D-SEP4-7) e tem uma só fonte: o descritor mostra o que o código define, e um descritor que diverge é recusado no registro. Nem perfil nem composição a mudam. `--value` e a política de continuidade do lote são só para `query`.

Algumas leituras têm efeitos colaterais operacionais (logs, caches, registros auxiliares do SQLite); declará-los e distingui-los de mutações do estado gerenciado. Um solver com tempo, consumo de recursos ou desempate variáveis pode não ser determinístico. Idempotência, pureza e ausência de estado são propriedades distintas. Sem estado mutável oculto de sessão nas capacidades: referências explícitas de estado ou snapshots versionados atravessam as fronteiras; o journal permanece autoridade. Reutilizar processos somente com isolamento testado; chaves de cache incluem identidades de implementação/configuração e, para observações elegíveis, condições explícitas de frescor.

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

## 9. Segurança, falhas e auditoria

O pipeline de invocação DEVE: (1) resolver a capacidade registrada exata, (2) analisar/validar a entrada limitada, (3) derivar identidade/contexto confiáveis e classe de efeitos, (4) conferir papel, EFSM quando aplicável, política, guardas obrigatórias e autorização humana precisa, (5) reservar/conferir revisão/geração na fronteira transacional existente, (6) executar adaptador confiável, (7) validar resultado e (8) persistir/associar recibos aplicáveis e reconciliar evidências com a semântica de operação existente. São camadas conceituais; não duplicar lógica de domínio nem antecipar verificações autoritativas para antes do último ponto controlável pelo runtime.

**A entrada de um papel continua separada (D-SEP4-8).** Um papel que coordena pede pelo `sawe-role`, que passa a ser um adaptador do mesmo executor e continua sendo a fronteira restrita:

- oferece e lista só as capacidades `query` e `local` que o perfil dá ao papel, e nunca uma `sensitive`;
- não aceita `--live`, `--confirm`, `--authorization`, outra configuração ou estado, nem `--jsonl`, cujos pedidos chegam pelo stdin, onde as regras de texto de um host não os veem;
- a CLI pública não declara papel: quem a chama não é mediado como um, e um `role` em um payload é recusado. As regras do host continuam abrindo o `sawe-role` ao agente e fechando o resto de `sawe`, inclusive `--jsonl`.

Esta SEP não emenda a D-SEP4-8.

Invariantes:

- Recusa por padrão diante de autoridade desconhecida/indisponível, versão não suportada, binding incompleto, estado desatualizado ou falha de validação obrigatória. Um caminho funcional puro não precisa abrir journal apenas para normalizar dados imutáveis.
- Papel, identidade, perfil, snapshot, digest, ID de grant, anotações ou descrição de ferramenta fornecidos pelo consumidor não provam autoridade. Delimitar grant à capacidade/implementação/configuração material exata, alvo, parâmetros, propósito e expiração, conforme autorização existente; mudanças exigem nova avaliação ou grant.
- A SEP-0002 observa explicitamente que os digests atuais de grants ainda não cobrem a configuração efetiva material. Antes de promover uma invocação sensível por essa interface, definir e qualificar esse vínculo; não presumir que já exista. Ele é a condição de entrada da fatia C3b, com critério próprio (RC-13). Cada folha com efeitos confere a autoridade atual mesmo após preflight e confirmação bem-sucedidos. Preservar invariantes das SEP-0003/0004 (revisão/geração, incerteza, chamada única, ausência de repetição insegura), inclusive a janela de corrida externa remanescente.
- Validar saídas sem declarar desfeita uma mutação externa ambígua quando a validação falha. Timeout, cancelamento, desconexão ou recibo malformado após envio levam a incerteza e reconciliação, não repetição cega; apenas um não início comprovado admite repetição sob contrato e autoridade aplicáveis.
- Registrar correlação, capacidade e digest exatos de contrato, identidade/passo de composição, configuração efetiva, identidade da entrada (suprimida/minimizada conforme necessário), decisão de política/máquina, tentativa/chamada/recibo e referências de evidência para efeitos gerenciados. Preservar contratos históricos e evitar registrar credenciais, payloads sensíveis ou texto externo bruto não confiável.
- Sem comandos arbitrários de subprocesso/shell, imports dinâmicos, path traversal, recuperação remota de schemas, injeção de prompt por metadados ou registro de provedor não verificado/não confiável. Limitar bytes, profundidade, tempo de execução, tamanho de grafo, paralelismo, recursão e memória; isolar provedores não confiáveis e motores simbólicos conforme a implantação.
- O gateway medeia apenas chamadas que passam por ele. Sandbox de SO/container/host, credenciais restritas, política de rede e controle de ferramentas diretas são complementares. Uma string de capacidade ou JSON Schema não é sandbox de execução. Não se alega mediação completa de um shell irrestrito.

## 10. MCP, SDK, Toolbox e portabilidade

Mapear a mesma semântica para MCP, sem torná-lo dependência do núcleo. Fixar explicitamente uma revisão MCP (a especificação de ferramentas 2026-07-28 é referência [R4]); qualificar nomes de ferramentas, metadados, paginação, comportamento de versão de protocolo e mapeamento de erros perante aquela revisão.

| Interface nativa | Mapeamento MCP |
| --- | --- |
| Registro/reflexão | `tools/list` e, quando necessário, ferramentas/recursos explícitos de reflexão |
| ID + versão | Nome legal de ferramenta sem colisão; tabela reversível de mapeamento (ex. `workflow.context.v1` quando permitido) |
| Contrato de entrada | `inputSchema` e `tools/call.arguments` |
| Resultado bem-sucedido | `outputSchema` e `structuredContent`, sempre um objeto por regra do SAWE (a revisão 2026-07-28 aceita qualquer valor JSON; as anteriores, só objeto); ao projetar envelope, o schema declarado deve corresponder à projeção |
| Recusa/erro | Classificação correta de falha de protocolo versus ferramenta, dados de erro nativos estáveis |
| `pending`/`uncertain` | Um resultado completo de ferramenta com o resultado e a referência da operação, acompanhada pela sua própria capacidade de observação; a extensão de tarefas, fora do protocolo central na 2026-07-28, é opcional |
| Verificação/execução de composição | Ferramentas opcionais expostas explicitamente, ainda mediadas por folha |
| Atualizações de catálogo | Mecanismos de descoberta/invalidação suportados pela revisão, sem pressupor comportamento de sessão |

O cliente que recebe metadados anunciados ainda precisa de autorização contextual de execução. Não pressupor que todas as revisões MCP permitam filtragem do catálogo por sessão ou compartilhem semântica de notificação de mudanças. Na revisão 2026-07-28 a lista não pode variar por conexão, mas pode variar conforme a autorização apresentada em cada pedido: usar isso onde os pedidos são autenticados. Nos outros casos, expor apenas subconjunto estático seguro por endpoint servido e utilizar reflexão autorizada/verificação contextual para visibilidade mais fina. Não colocar permissões internas ou segredos em metadados MCP; dicas de cliente como anotações de somente leitura não são mecanismos de imposição. JSONL da CLI não é JSON-RPC do MCP; implementar tradução de transporte, não fusão dos protocolos.

SDKs e bindings HTTP/subprocesso usam a mesma semântica canônica de requisições e despachante. Python nativo permanece disponível para implementação privada. Um subprocesso local persistente é otimização opcional para reduzir custos de inicialização dos motores, não daemon obrigatório. Chamadas remotas precisam de transporte autenticado, vínculo de audiência/identidade, execução limitada e semântica de incerteza; sem rede obrigatória por padrão.

A Acessilia Toolbox já fornece arquitetura relacionada de capacidades; qualificar compatibilidade perante descritores e rotas reais antes de adotar sintaxe comum. Almejar identidade/versão, convenções de schemas/tipos, reflexão, invocação/resultados e vetores de conformidade compartilhados, não compartilhamento imediato de código nem implantação obrigatória de microsserviços de uma SAWE Toolbox. SAWE pode utilizar adaptadores leves locais/subprocesso para motores simbólicos, enquanto Acessilia mantém serviços de processamento documental. Se um protocolo comum for viável, uma especificação/SDK independentes e restritos podem ser extraídos após dois consumidores reais demonstrarem reuso.

## 11. Migração, qualificação e aceite

Sem substituição incompatível da superfície pública estável da 1.0.0. Comandos existentes mantêm gramática, comportamento, campos JSON, códigos de saída e guardas. Tornam-se progressivamente adaptadores finos de compatibilidade para o mesmo executor semântico. Comandos sem mapeamento claro permanecem temporariamente legados e explicitamente inventariados. Uma mutação não pode obter um segundo caminho de imposição. Migrar em pequenas fatias testadas por paridade; remover código de decisão duplicado somente após comprovar equivalência. Preservar formatos do journal e interpretação histórica; qualquer incompatibilidade exige decisão explícita separada, migração e ensaio de rollback.

| Fatia | Entrega e evidência de promoção |
| --- | --- |
| C0 | Inventariar baseline real de main/tag: comandos/opções públicos, saídas, classes de efeito, capacidades, bindings de host/política, IDs de planejamento e dependências. Mapear, não renomear por suposição. Registrar baseline de latência/tamanho. |
| C1 | Registro mínimo e tipos nominais, validação estrita de schemas, reflexão list/describe/validate/help; fixtures puras e entrada CLI/SDK nativa. |
| C2 | Composição sequencial nativa, check/run, limites, propagação de erros, modo de dados do shell; composição pura registrada e fixture de segundo domínio. |
| C3a | Encapsular comandos existentes de leitura/observação e então registro local governado, também pela entrada de um papel; gates de paridade legada, replay e política. |
| C3b | Condição de entrada: o vínculo entre grant e configuração efetiva material (SEP-0002 §5) especificado, implementado e qualificado (RC-13). Então uma operação sensível em host controlado de teste autorizado, com gates de reconciliação. Sem efeitos em trabalho real por padrão. |
| C4 | Só com um consumidor identificado. Adaptador MCP genérico perante revisão fixada, mapeamento schema/nome/resultado e conformidade entre transportes; demonstrar ausência de bypass. |
| C5 | Projeções explícitas para o catálogo simbólico e validação de plano para composição em shadow primeiro; passo guiado permanece confirmado e autorizado por humano. Ampliar operadores somente com consumidores reais e qualificação. |
| C6 | Protótipo entre projetos com Acessilia Toolbox ou outro provedor independente, suíte de conformidade e decisão de extração do protocolo. |

A SEP poderá ser concluída quando o escopo obrigatório acordado (C0–C3b proposto) tiver evidência, incluindo segundo domínio e uma composição registrada não trivial com duas ou mais capacidades. C4–C6 são direção e trabalho promovido separadamente, cada um por um caso concreto; mantenedor deve ratificar ou emendar o recorte. Não adiar os pilotos existentes por esta iniciativa.

| ID | Critério de aceite proposto |
| --- | --- |
| RC-01 | Toda capacidade pública migrada possui versão exata, schemas de entrada/saída, tipo semântico, exemplos, metadados de dependências/efeitos; versões desconhecidas/duplicadas e provedores inválidos falham explicitamente. |
| RC-02 | Cliente com apenas instruções de bootstrap consegue descobrir, validar e invocar capacidade permitida desconhecida; list/describe expõem somente metadados autorizados. |
| RC-03 | JSON inválido, chaves duplicadas, tentativas de coerção, estouro/violações de tamanho/profundidade e saídas inválidas são rejeitados com diagnósticos tipados estáveis. Nenhuma requisição inválida inicia efeito. |
| RC-04 | Sequências compatíveis por tipo executam; tipos semânticos diferentes com mesma forma, ciclos, bindings ausentes, limites esgotados e referências não registradas são detectados; sem avaliação arbitrária. |
| RC-05 | Composição registrada é também descobrível/invocável; efeitos/permissões aninhados não podem escalar. Falhas/desconhecidos bloqueiam etapas dependentes; validar cada folha. |
| RC-06 | Fixtures de comandos legados e nova interface são semanticamente equivalentes, inclusive recusas e casos incertos, sem alterar contratos documentados da CLI legada. O mesmo trabalho pedido pelas duas encontra a mesma operação no journal. |
| RC-07 | Testes de corridas com política/EFSM/geração/autorização desatualizada, grant ausente, envio ambíguo, replay, cancelamento e concorrência preservam invariantes SEP-0003/0004. Nenhum resultado previsto ou meramente retornado vira prova. |
| RC-08 | Segundo domínio acrescenta descritores/implementações sem modificar CLI/compositor genéricos; testes de arquitetura/imports verificam dependências. |
| RC-09 | Vetores de conformidade CLI e SDK produzem decisões/resultados equivalentes para mesmo contexto congelado, ou limitação explícita do transporte; sem bypass de adaptador. Os mesmos vetores valem para o MCP quando a C4 for promovida. |
| RC-10 | Testes de valores esperados independentes, fixtures negativas de schemas, mutações e, quando pertinente, modelo TLC mais testes de correspondência de transições/intercalação em implementação. Limites/falhas de modelo são inconclusivos, nunca prova. |
| RC-11 | Medir latência fria/quente, CPU/memória, bytes de payload, tamanho da descoberta de schemas, custos de inicialização e duração CI perante baseline; acordar orçamentos antes de promover implementação. Sem ganhos de desempenho alegados sem evidência. |
| RC-12 | Rollback preserva significado original do journal/evidências. Dry-run/observe por padrão e controle humano de ações sensíveis sobrevivem à migração; extensão incompatível exige decisão ratificada. |
| RC-13 | Um grant dado sob uma configuração efetiva material é recusado sob outra, tanto o exato quanto o escopado, e os grants existentes têm migração declarada. |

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

OWL-S + SHOP2 é o antecedente conceitual e científico mais próximo identificado; Nushell aproxima-se especialmente da experiência desejada de CLI e CWL dos workflows declarativos. WSMO é outra tradição pertinente de serviços semânticos [R18]. A comparação é delimitada, não um teste de conformidade funcional nem revisão exaustiva da literatura. Em particular, outros trabalhos podem tratar autorização, efeitos ou recuperação de workflows mais profundamente do que esta comparação. A possível contribuição é integrar um contrato de capacidades reflexivo, leve e independente de transporte e a composição tipada limitada com um workflow agêntico neurossimbólico que qualifica explicitamente evidência, efeitos e autoridade. Originalidade e benefícios permanecem hipóteses que exigem revisão sistemática e experimentação.

### 12.1 Potencial de avaliação científica e especificação aberta

Comparar agentes equivalentes em contratos de ferramentas inéditos, com tarefas de software e documentos:

1. CLI convencional mais documentação.
2. Ferramentas MCP padrão com funcionalidade equivalente.
3. Interface reflexiva tipada sem síntese simbólica.
4. Mesma interface com planejamento simbólico/evidência qualificada, opcionalmente com ablações de composição.

Manter fixos modelo/versão, funcionalidades das ferramentas, orçamentos, permissões, tarefas e ambiente quando viável. Distinguir o efeito da interface dos efeitos do planejador e da recuperação do catálogo. Contabilizar tarefas concluídas com oráculos de efeito independentes, chamadas inválidas, tentativas não autorizadas e violações reais, recuperação após falhas injetadas, tokens de descoberta/schemas e totais, tempo, custo e overhead. Incluir capacidades desconhecidas, divergência de versões, falhas ambíguas e contexto limitado; reportar distribuições, categorias de falha, repetições e incerteza. Tarefas do SWE-bench podem fornecer cenário de software, mas não testam sozinhas descoberta, segurança ou atribuição [R19]. Não se afirmam economias nem acurácia superior antes de medições.

Um eventual protocolo aberto (nome de trabalho **Reflective Composable Capability Protocol**, RCCP; verificação de colisão de nome pendente) poderia padronizar descoberta, identidade/versão, schema de contrato, enquadramento de entrada/saída/erro, compatibilidade de tipos semânticos, metadados de efeitos, composição limitada e considerações de interoperabilidade/segurança. Manter journal, motores, implementações de política e metodologias específicos do SAWE fora do núcleo do protocolo. Começar pela SEP do projeto, dois consumidores/provedores implementados independentemente e vetores portáveis de conformidade; então discutir publicamente um rascunho reproduzível. Um Internet-Draft pode ser submetido pelo IETF Datatracker; sua publicação como RFC Informational ou Experimental independente depende de avaliação editorial e relevância para a comunidade da Internet, não significa endosso como padrão [R20–R21]. Alternativamente propor uma SEP/extensão MCP delimitada se permanecer uma lacuna demonstrável de protocolo [R22]. Este rascunho não implica RFC, submissão externa, afiliação a projeto ou adoção.

## 13. Decisões propostas

Todas as decisões abaixo estão **pendentes de ratificação pelo mantenedor**. Registram direção arquitetural, não progresso de implementação. São dois grupos:

- **Proposta agora:** a direção, e o que mantém válidas as decisões anteriores. O merge desta SEP as ratifica e autoriza a C0, que só inventaria.
- **Proposta para depois da C0:** dependem do inventário e de uma especificação em `docs/specs/sep-0005/`. O merge não as ratifica.

| ID | Decisão | Estado |
| --- | --- | --- |
| D-SEP5-01 | Adotar fronteira pública de invocação independente de transporte, centrada em capacidades; manter funções comuns internamente. | Proposta agora |
| D-SEP5-02 | IDs pontuados com versão exata, contratos JSON estritos e tipos semânticos nominais; JSONC apenas para definições confiáveis. | Proposta para depois da C0 |
| D-SEP5-03 | Reflexão obrigatória e sujeita a visibilidade; ajuda derivada do registro. | Proposta agora |
| D-SEP5-04 | Chamadas JSON individuais, lote enquadrado JSONL, pipes de valores validados para chamadas sem mutação, erros estruturados. | Proposta para depois da C0 |
| D-SEP5-05 | Iniciar por sequências limitadas e composições registradas, sem efeitos na v1; promover operadores posteriores apenas mediante uso e qualificação. | Proposta para depois da C0 |
| D-SEP5-06 | Classes explícitas de efeitos, definidas em código com uma só fonte, e mediação por folha; sem nova autorização, repetição insegura ou autoridade sobre o journal. | Proposta para depois da C0 |
| D-SEP5-07 | Preservar ação → capacidade → propósito e responsabilidades dos motores; projeções são mapeamentos validados, não equivalência automática. | Proposta agora |
| D-SEP5-08 | Superfície pública legada permanece compatível; migrações exigem paridade e rollback. | Proposta agora |
| D-SEP5-09 | Implementar MCP como adaptador fino, fixar sua revisão; sem dependência obrigatória de transporte ou implantação de serviço. | Proposta para depois da C0 |
| D-SEP5-10 | Almejar protocolo compartilhado com Acessilia Toolbox após inventário de compatibilidade e segunda implementação; evitar extração prematura. | Proposta para depois da C0 |
| D-SEP5-11 | C0–C3b são o recorte de conclusão; C4–C6 são promovidas separadamente, por caso concreto; sem bloqueio de release/piloto ou exigência de Z3. | Proposta agora |
| D-SEP5-12 | Avaliação científica e possível RFC aberta/proposta MCP sucedem evidência e revisão comunitária; sem reivindicar novidade agora. | Proposta para depois da C0 |
| D-SEP5-13 | Validador nativo em runtime sobre um subconjunto fechado de JSON Schema, sem dependência nova; `jsonschema` só na CI, como oráculo de paridade. | Proposta para depois da C0 |
| D-SEP5-14 | `operation_key`, journal e grants mantêm o nome atual do domínio; o ID novo é um endereço público com mapa um para um conferido. | Proposta agora |
| D-SEP5-15 | A entrada de um papel continua separada e restrita (D-SEP4-8), como adaptador do mesmo executor; a CLI pública não declara papel. | Proposta agora |
| D-SEP5-16 | Uma operação sensível só passa por esta interface depois que o grant estiver vinculado à configuração efetiva material (RC-13). | Proposta agora |

Questões abertas ao arquiteto: a tabela dos identificadores existentes de capacidades/adaptadores/ações e seus IDs base; canonicalização e limites do subconjunto de schemas; a projeção da configuração coberta por um grant e os códigos finais dos envelopes; se e como uma composição pode ter efeitos depois da v1; qual host, segundo domínio e efeito controlado a qualificar; orçamentos de baseline e ordem de releases; se e quando padronizar protocolo compartilhado. Resolver com inventário em vez de inventar runtime paralelo.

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
