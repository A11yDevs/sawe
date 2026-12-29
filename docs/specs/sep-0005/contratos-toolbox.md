# SEP-0005, fatia C0 — Os contratos da Acessilia Toolbox

**Pacote:** P4 do [plano da C0](plano-c0.md#3-pacotes-de-trabalho). **Base lida:** `release/0.3.0`, em [`acessilia-toolbox@b44c199`](https://github.com/A11yDevs/acessilia-toolbox/tree/b44c19975463a57b1bb5db952bf3ce52ee87c427), versão 0.3.0 ainda não publicada, em 29/12/2026.
**Relação:** [SEP-0005](../../architecture/sep/sep-0005-reflective-composable-capabilities.pt-br.md), §5.1, §5.2, §6.2, §10 e §10.1.

Foi só leitura do código público. Nada foi executado nem alterado lá, e nada aqui pede uma mudança àquele projeto. A pergunta é uma: os contratos reais dela cabem no modelo do CTK sem que o núcleo precise conhecê-la?

**Por que esse ramo.** A primeira versão deste documento leu o `main`, que está na 0.2.0, e concluiu que não havia execução assíncrona. Era a base errada: o trabalho ativo está em `develop` e em `release/0.3.0`. Nos dois, os manifestos, os schemas, o `core/` e as operações duráveis são iguais ([`develop@516ea56`](https://github.com/A11yDevs/acessilia-toolbox/tree/516ea56c6eaebb0deb38f98d288ced43a0418b8b)), então o que está aqui vale para ambos.

## 1. O que se conclui

1. **O desenho é o mesmo, feito de forma independente.** Capacidade com ID e versão, provider separado do contrato, adaptador atrás de um `Protocol`, registro explícito que recusa duplicatas, e várias interfaces derivadas de um manifesto. É a melhor evidência até aqui de que a abstração não é só do SAWE.
2. **O assíncrono existe, e confirma a escolha da SEP de deixar jobs fora do núcleo.** A Toolbox tem um armazenamento durável próprio, com fila, posse, cancelamento e reconciliação. O CTK não precisa de nada disso: precisa que uma resposta `pending` leve uma referência, e que observar seja outra capacidade (§4).
3. **A incerteza é tratada com o mesmo cuidado que no SAWE.** Um tempo esgotado ou uma conexão perdida não provam que o trabalho parou, e há um código para isso, `operation_outcome_uncertain`. São duas chegadas independentes à mesma regra.
4. **Os contratos dela não cabem hoje, como estão, no perfil proposto.** Quatro diferenças pesam: a entrada são bytes, os parâmetros não têm schema publicado, 60 dos 72 schemas usam palavras que o perfil recusa, e 9 dos 47 IDs têm `_`.
5. **Nada disso obriga o núcleo a conhecer documentos, HTTP ou filas.** As diferenças se resolvem em um adaptador, menos quatro, que são decisões do protocolo e precisam ser tomadas na C1: o artefato por referência, a gramática do ID, a forma de `pending` e o cancelamento.
6. **O reaproveitamento é de ideias e de casos de teste, e não de código.** O núcleo dela depende de `pydantic`, `PyYAML` e `jsonschema`, e o CTK deve usar só a biblioteca padrão.

Pela tabela do [§6 do plano](plano-c0.md#6-saída-o-que-decide-a-recomendação), o critério do P4 para um repositório separado é que os contratos síncronos caibam sem mudar o núcleo, e que se diga o que falta para os assíncronos. A leitura diz que o primeiro é **provável por meio de um adaptador, e ainda não demonstrado**: o protótipo responde (§6). O segundo está no §4.

## 2. O que a Toolbox tem

| Aspecto | Como é |
| --- | --- |
| Catálogo | 56 manifestos YAML, com 47 IDs. Oito têm mais de uma versão: `pdf.render` tem três; `document.export.docx`, `document.export.pdf_ua`, `document.table.normalize`, `math.convert`, `math.recognize`, `math.verbalize` e `pdf.validate.pdf_ua` têm duas |
| Identidade | `id` em minúsculas com pontos e `_`, e `version` inteira. A chave é `id@version` |
| Sem versão | Executa a mais nova. REST e CLI aceitam uma versão exata; o MCP usa sempre a mais nova |
| Contrato | Entrada e saída por nome de schema e tipos de mídia; `deterministic`, `idempotent`, `cacheable`, dica de tempo; predicados para PDDL |
| Resultado | `status: succeeded`, documento, artefatos e proveniência. Falhas são exceções com um código estável e um status HTTP |
| Providers | HTTP, S3, Redis e no próprio processo. Se há mais de um, quem chama precisa dizer qual |
| Artefatos | Identificados por `sha256:` do conteúdo, guardados fora, e passados por referência |
| Interfaces | REST com chave, um servidor MCP por stdio e uma CLI, sobre o mesmo executor. As operações duráveis só existem em REST |
| Publicação | `contract/toolbox-contract.json`, gerado e conferido por teste, que o consumidor usa na sua CI |
| Autoridade | Uma chave de API. Não há papel, classe de efeito, política nem confirmação |
| Licença | MIT |

### 2.1 Parâmetros e validação

- **Parâmetros:** nenhum manifesto cita um schema para eles. `core/parameters.py` impõe só a forma: um objeto JSON com chaves únicas, números finitos, até 64 níveis, 1 MiB e 100 mil valores. O conteúdo é conferido por código de cada capacidade. `math.recognize@2` já recusa um parâmetro que não conhece, mas essa regra não está publicada como schema.
- **Entrada:** o executor confere se há conteúdo, o nome do arquivo e o tipo de mídia. Em 16 manifestos, um validador do provider confere o conteúdo antes do cache.
- **Saída:** é conferida contra o schema publicado, na publicação e quando vem do cache. O padrão de `TOOLBOX_OUTPUT_VALIDATION` é `observe`, que só registra. Com `enforce`, uma saída inválida vira `502 provider_output_invalid` (ADR-0040).

### 2.2 Operações identificadas e duráveis

Há dois níveis, e a diferença importa para quem integra:

| | Registro em memória (padrão) | Armazenamento durável (opcional) |
| --- | --- | --- |
| Onde | `core/operations.py` | `core/durable_operations.py`, SQLite em WAL, em um só host |
| Liga com | Os cabeçalhos de tarefa e operação | A configuração do armazenamento; o assíncrono pede também `TOOLBOX_DURABLE_ASYNC=1` |
| Sobrevive a reinício | Não | Sim |
| Janela de repetição | 15 min no máximo, 64 entradas, sem mínimo garantido | 7 dias, configurável |
| Mesmo `operation_id`, pedido diferente | `400 invalid_input` | `409 operation_conflict` no `:submit` e no perfil novo; `400` nas chamadas síncronas antigas |

- **Identidade.** `operation_id` é escolhido por quem chama e nomeia uma execução lógica dentro de um `task_id`. `attempt_id` muda a cada tentativa HTTP e não entra na identidade. `api/operation_identity.py` sela um digest do pedido inteiro: rota, capacidade e versão, provider resolvido, entrada, parâmetros, idioma e cache. A repetição só recebe o resultado guardado se tudo coincide (ADR-0019 e ADR-0035). No durável, a chave é o par (`authority_id`, `operation_id`), e `authority_id` identifica o armazenamento, para que um pedido não seja repetido em outro.
- **Estados.** `queued`, `running` e `reconciling` não são finais; `finished`, `failed` e `cancelled` são. À parte vai o estado físico: `idle`, `active`, `possibly_active` ou `drained`. O prazo de posse que vence leva a operação a `reconciling`, e a vaga continua ocupada até haver evidência de que o trabalho parou.
- **Assíncrono.** `POST /v1/capabilities/{id}:submit` responde `202` a um pedido novo e `200` a uma repetição idêntica, com o endereço da operação e um intervalo de espera. Estado, resultado e cancelamento são três rotas próprias. `api/durable_dispatcher.py` retira da fila dentro de uma transação, sem broker.
- **Alcance real.** Só `math.recognize@2` pode ser submetida. O contrato se chama `operations.v1-candidate` e é um candidato. A própria documentação diz que falta qualificar reinício do host, queda de energia, a integração com o Core e um provider de produção. O assíncrono é, portanto, uma referência de desenho, e ainda não um contrato estável para o CTK seguir.

## 3. O que cabe e o que não cabe

| Tema | SEP-0005 | Toolbox | Leitura |
| --- | --- | --- | --- |
| ID e versão | `nome@N`, versão exata obrigatória | `id@version`, com a mais nova como padrão | **Cabe.** Um adaptador fixa a versão. Na 0.3.0 o padrão muda o que duas exportações aceitam, o que reforça a exigência da SEP |
| Gramática do ID | Letras minúsculas, dígitos e hífen | 9 IDs com `_`, como `dataset.get_item`, `document.text.repair_unicode` e `pdf.validate.pdf_ua` | **Não cabe.** Ou a gramática aceita `_`, ou há uma tabela de nomes (§5) |
| Tipo nominal | ID próprio, com um dono e um digest | `artifact/image@1` | **Quase.** Falta o digest, e a barra não está na gramática |
| Schema de cada tipo | Obrigatório, no registro | 67 tipos citados; 4 sem schema, de propósito: `binary`, `document` e `query` são descrições, e `pandoc-ast` é de outro projeto. 32 das 56 entradas e 54 das 56 saídas têm schema | **Cabe na saída.** Na entrada, um tipo binário não é um valor JSON |
| Dialeto | JSON Schema 2020-12, perfil fechado | 34 dos 72 em 2020-12, e 38 em draft-07 | Os antigos precisam de conversão |
| Palavras do perfil | A lista do §5.2 | **12 dos 72 cabem**, sem contar `$id` e o dialeto | **Dado para a D-SEP5-13** (§3.1) |
| Validação em execução | Entrada e saída, sempre | Saída conferida, por padrão só observada. O schema da entrada não é aplicado pelo executor | O CTK seria mais estrito. Uma saída real poderia ser recusada |
| Entrada | Um objeto JSON | Bytes, tipo de mídia e nome, mais `parameters`; ou a referência a um artefato | **Cabe pela referência**, que o `:submit` já exige |
| Parâmetros | Parte do tipo de entrada | Um objeto com limites de forma, sem schema publicado | **Não cabe.** É a maior lacuna: não há ajuda, exemplo nem validação que se possa gerar |
| Provider | Binding do host, em geral escondido | Escolha explícita de quem chama, porque muda o significado do resultado | **Diferença de propósito.** Aqui o provider é parte do pedido (§5) |
| Efeitos | `query`, `local`, `sensitive` | Só `idempotent` e `cacheable`. `artifact.store`, `dataset.sync` e as oito capacidades com saída por referência gravam no armazenamento | Falta a classe. O dono do provider a diria no registro |
| Resultado | Nove resultados | Um sucesso, e códigos de erro | **Cabe, menos o cancelamento** (§4) |
| Tempo | `timeoutMs` como limite | `timeout_hint_seconds` como dica, até 900 s | Cabe, com o limite decidido pelo host |
| Assíncrono | `pending`, sem jobs no núcleo | Submeter, observar, buscar o resultado e cancelar, em rotas separadas | **Cabe como quatro capacidades** (§4) |
| Idempotência | Um ID de requisição correlaciona, e não é token de idempotência | `operation_id` é um token de idempotência | **Cabe se ficar no tipo de entrada**, e nunca no ID de requisição do CTK (§4) |
| Cache | Só com determinismo demonstrado | 11 capacidades declaradas não determinísticas e com cache | Não entra no núcleo. É do provider |
| Reflexão | `list`, `describe`, `validate`, `help` | Lista e detalhe em REST e MCP; sem validar antes e sem ajuda por capacidade | O CTK acrescentaria as duas que faltam |
| MCP | Projeção do descritor | Uma ferramenta por ID, com a mesma forma de argumentos para quase todas | Mostra o custo de não ter schema de parâmetros |
| Planejamento | Projeção explícita, fora do núcleo | `requires` e `produces` no manifesto | Cabe como metadado do domínio. O núcleo não o interpreta |

### 3.1 Quanto do perfil faltaria

| Perfil | Schemas que cabem, de 72 |
| --- | ---: |
| O proposto no §5.2 | 12 |
| Mais `pattern` e `exclusiveMinimum` | 19 |
| Mais `$ref` interno e anotações (`default`, `format`, `discriminator`) | 22 |
| Mais lista de tipos | 34 |
| Mais `anyOf` | 50 |
| Mais `oneOf` | 62 |

As linhas são cumulativas. `$ref` está em 44 schemas, `pattern` em 36, `anyOf` em 31, `oneOf` em 17 e a lista de tipos em 16. **O `anyOf` quase sempre diz só "ou nulo":** 216 dos 225 usos. É um campo opcional escrito por um gerador, e não uma união de formas.

## 4. O que falta para os contratos assíncronos

O núcleo não ganha jobs, fila nem estado. Um adaptador da Toolbox apresentaria quatro capacidades comuns:

| Capacidade | Classe provável | Resposta |
| --- | --- | --- |
| Submeter | `sensitive` | `pending`, com a referência da operação |
| Observar | `query` | `ok`, com o estado da operação como valor. A consulta terminou, mesmo que a operação não |
| Buscar o resultado | `query` | O valor, ou por que ele não existe |
| Cancelar | `sensitive` | O estado depois do pedido. Cancelar não prova que o trabalho parou |

Como o desfecho da operação se traduz, para quem espera por ela:

| Na Toolbox | Resultado da SEP | Observação |
| --- | --- | --- |
| `queued`, `running`; `504 operation_wait_timeout` | `pending` | O tempo de espera acabou, e a operação não |
| `reconciling` | `uncertain` | Quem reconcilia é o dono da operação. Quem chama só observa |
| `finished`, com o resultado disponível | `ok` | |
| `finished`, com o resultado expirado (`410`) | `unknown` | O trabalho foi feito e o valor se perdeu. Não autoriza repetir |
| `failed` com `operation_outcome_uncertain` | `uncertain` | |
| `failed` com outro código | `error` | |
| `cancelled`, ainda `possibly_active` | `uncertain` | |
| `cancelled`, já parada | **Não há** | Os nove resultados não têm um cancelamento |
| `409 operation_conflict` | `refused` | O mesmo ID para outro pedido |
| `409 authority_mismatch`; `404` de uma operação já submetida | `unknown` | A ausência não prova que nada aconteceu |
| Resposta perdida ao submeter | `uncertain` | Repetir com o mesmo ID, na mesma autoridade e dentro da janela, é seguro; com outro ID, não |

Três pontos ficam para a especificação da C1:

1. **`pending` e `uncertain` precisam de uma referência**: o dono da operação, o ID dela e a capacidade que a observa. A SEP já pede isso para o MCP. Falta a forma no envelope. No SAWE, o dono é o journal; aqui, a autoridade é o armazenamento.
2. **O cancelamento não tem resultado.** O caso não aparece no inventário do SAWE. É preciso escolher entre um décimo resultado e um `error` com código próprio.
3. **Idempotência é do dono da operação.** No SAWE, a `operation_key` é calculada do trabalho pedido; na Toolbox, o `operation_id` é escolhido por quem chama. As duas são válidas, e nenhuma serve para a outra. O núcleo não deve ter um conceito comum: a chave é um campo do tipo de entrada, ou um cálculo do host.

## 5. O que a C1 precisa decidir com isto

| Questão | Recomendação | Por quê |
| --- | --- | --- |
| `_` no ID | Aceitar no segmento, desde a versão 1 | Custa um caractere na gramática, e evita uma tabela de nomes para o primeiro consumidor externo |
| Perfil de schema | Manter o perfil fechado. Reavaliar, com os vetores do C0-T6, `pattern`, `exclusiveMinimum` e uma forma única de dizer "ou nulo". Deixar `oneOf` de fora | O "ou nulo" explica a maior parte da distância. O `$ref` pode ser resolvido antes do registro. O perfil não cresce por um consumidor que ainda não existe |
| Conteúdo binário | Um tipo nominal de referência a artefato: digest, tipo de mídia e tamanho. O armazenamento fica fora, atrás de um provider | O envelope JSON continua pequeno, e é o que a Toolbox já faz |
| Referência de operação | Um campo do envelope, obrigatório em `pending` e, quando a operação é conhecida, em `uncertain` | Sem ele, quem recebe não sabe a quem perguntar, e a saída seria repetir |
| Cancelamento | Um `error` com código próprio, e nenhum resultado novo por ora | Só um dos dois projetos precisa disso, e um código não muda o que pode alimentar o passo seguinte |
| Provider como parte do pedido | O binding continua do host. Quando a escolha muda o significado, ela é um campo do tipo de entrada, com valores enumerados | Não cria no núcleo a ideia de escolher um provider, e o que foi usado aparece na proveniência |
| Proveniência | Um campo opcional do envelope, com a identidade da implementação e os digests | Os dois projetos já têm isso, cada um com a sua forma |

São propostas para a especificação da C1, e não decisões deste documento.

## 6. O que o protótipo deve experimentar

São casos copiados como fixture, sem dependência da Toolbox, para o C0-T2 e o C0-T6:

1. **`code.normalize@1`.** É pura, determinística, tem os dois schemas dentro do perfil, fora o dialeto, e roda no próprio processo. Lá o texto chega puro, como `text/plain`, embora o schema da entrada seja um objeto: o caso usa o objeto. O provider do protótipo implementa uma versão mínima atrás do mesmo contrato. Se entrar sem mudar o núcleo, o critério do P4 está atendido para esse recorte.
2. **`pdf.validate.pdf_ua@1`, só o descritor.** Tem `_` e entrada binária, e precisa ser recusado com um diagnóstico claro.
3. **Submeter e observar, com um provider falso em memória.** A primeira chamada responde `pending` com a referência, e a segunda observa. O que se verifica é que o núcleo não muda, que `pending` não alimenta uma composição, e que nada repete a submissão. Não há fila nem espera no caso.

## 7. O que seria reaproveitável, e em que direção

| Peça | Direção | Como |
| --- | --- | --- |
| Contrato publicado, gerado, conferido por teste e usado na CI do consumidor | Toolbox → CTK | A ideia, para a D-SEP5-06 e o RC-15 |
| Códigos de erro estáveis e separados do transporte | Toolbox → CTK | A ideia |
| Validação de saída que primeiro observa e depois impõe | Toolbox → CTK | A ideia, para adotar o CTK em uma superfície que já existe |
| Limites de forma do JSON: profundidade, tamanho, chaves únicas, números finitos | Toolbox → CTK | Os valores e os casos de teste |
| Os 72 schemas reais | Toolbox → CTK | Como casos do leitor de schema. A licença MIT permite copiá-los com o aviso |
| Validação de parâmetros, ajuda e exemplos por capacidade, ferramenta MCP com schema próprio | CTK → Toolbox | O ganho mais claro que o CTK teria a oferecer, se um dia aquele projeto quiser |
| Composição de consultas com tipos conferidos | CTK → Toolbox | Hoje quem compõe é o agente, e a constituição dela diz que a escolha é dele. Uma composição registrada não pode mudar isso |

- **O que não deve ser compartilhado.** O armazenamento durável da Toolbox e o journal do SAWE resolvem problemas parecidos, mas cada um é a autoridade sobre as suas operações. Juntar os dois em uma biblioteca acoplaria os projetos no ponto mais delicado de cada um.
- **Sem ciclo.** O CTK não importa nenhum dos dois, e nenhum dos dois importa o outro. A Toolbox já tem uma regra de dependências em camadas e aceita uma biblioteca pequena abaixo dela, fixada por hash: `acessilia-docstruct`. O CTK entraria no mesmo lugar.
- **Governança dela.** A adoção mudaria contratos de que aquele projeto é dono, e seria uma decisão dele, no processo dele.
- **Licença.** O SAWE não tem um arquivo de licença, e a Toolbox é MIT. Um CTK que as duas usem precisa de uma licença compatível. É o P7.

## 8. Limites

- A 0.3.0 não foi publicada, e o ramo ainda recebe mudanças. As contagens são daquele commit, por um script de leitura dos manifestos e dos schemas. Antes de a C1 usar um número daqui, vale conferir de novo contra a tag.
- As ADRs citadas ficam em outro repositório. Foi lido o que a documentação da Toolbox diz delas, e não o texto original.
- As issues e as PRs de lá não foram consultadas. Uma instalação pode registrar outros providers.
- As operações duráveis foram lidas no código e na documentação, e nunca executadas. Não se verificou se as saídas reais obedecem aos schemas publicados.
