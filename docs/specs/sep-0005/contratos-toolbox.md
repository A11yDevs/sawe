# SEP-0005, fatia C0 — Os contratos da Acessilia Toolbox

**Pacote:** P4 do [plano da C0](plano-c0.md#3-pacotes-de-trabalho). **Base lida:** [`acessilia-toolbox@e77869b`](https://github.com/A11yDevs/acessilia-toolbox/tree/e77869be7522ad61ba82ebd7a09fc61175f47f97), versão 0.2.0, em 29/12/2026.
**Relação:** [SEP-0005](../../architecture/sep/sep-0005-reflective-composable-capabilities.pt-br.md), §5.1, §5.2, §6.2, §10 e §10.1.

Foi só leitura do código público. Nada foi executado nem alterado lá, e nada aqui pede uma mudança àquele projeto. A pergunta é uma: os contratos reais dela cabem no modelo do CTK sem que o núcleo precise conhecê-la?

## 1. O que se conclui

1. **O desenho é o mesmo, feito de forma independente.** Capacidade com ID e versão, provider separado do contrato, adaptador atrás de um `Protocol`, registro explícito que recusa duplicatas, e várias interfaces derivadas de um manifesto. É a melhor evidência até aqui de que a abstração não é só do SAWE.
2. **Os contratos dela não cabem hoje, como estão, no perfil proposto.** Quatro diferenças pesam: a entrada são bytes, os parâmetros não têm schema, 15 dos 28 schemas usam palavras que o perfil recusa, e 6 dos 34 IDs têm `_`.
3. **A comparação assíncrona que o plano pedia não existe.** A Toolbox não tem jobs. Toda execução é síncrona, com dicas de tempo de até 900 s. A documentação só diz que um job, se vier, terá o estado fora do processo.
4. **Nada disso obriga o núcleo a conhecer documentos ou HTTP.** As diferenças se resolvem em um adaptador, menos duas, que são decisões do protocolo e precisam ser tomadas na C1: o artefato por referência e a gramática do ID.
5. **O reaproveitamento é de ideias e de casos de teste, e não de código.** O núcleo dela depende de `pydantic`, `PyYAML` e `jsonschema`, e o CTK deve usar só a biblioteca padrão.

Pela tabela do [§6 do plano](plano-c0.md#6-saída-o-que-decide-a-recomendação), o critério do P4 para um repositório separado é: "os contratos síncronos da Toolbox cabem sem mudar o núcleo". A leitura diz que isso é **provável por meio de um adaptador, e ainda não demonstrado**. O protótipo responde, com um caso real (§5).

## 2. O que a Toolbox tem

| Aspecto | Como é |
| --- | --- |
| Catálogo | 35 manifestos YAML, com 34 IDs. Só `pdf.render` tem duas versões |
| Identidade | `id` em minúsculas com pontos e `_`, e `version` inteira. A chave é `id@version` |
| Sem versão | Executa a mais nova, em REST, MCP e CLI |
| Contrato | Entrada e saída por nome de schema e tipos de mídia; `deterministic`, `idempotent`, `cacheable`, dica de tempo; predicados para PDDL |
| Execução | `executor.execute(id, bytes, filename, media_type, provider, version, parameters, language, no_cache)` |
| Resultado | `status: succeeded`, documento, artefatos e proveniência. Falhas são exceções com um código estável e um status HTTP |
| Providers | HTTP, S3, Redis e no próprio processo. Se há mais de um, quem chama precisa dizer qual |
| Artefatos | Identificados por `sha256:` do conteúdo, guardados fora, e passados por referência |
| Interfaces | REST com chave, um servidor MCP por stdio e uma CLI, sobre o mesmo executor |
| Publicação | `contract/toolbox-contract.json`, gerado e conferido por teste, que o consumidor usa na sua CI |
| Autoridade | Uma chave de API. Não há papel, classe de efeito, política nem confirmação |
| Licença | MIT |

## 3. O que cabe e o que não cabe

| Tema | SEP-0005 | Toolbox | Leitura |
| --- | --- | --- | --- |
| ID e versão | `nome@N`, versão exata obrigatória | `id@version`, com a mais nova como padrão | **Cabe.** Um adaptador fixa a versão. O padrão dela não entra no protocolo |
| Gramática do ID | Letras minúsculas, dígitos e hífen | 6 IDs com `_`: `dataset.get_artifact`, `get_item`, `list_items`, `list_splits`, `document.export.pdf_ua` e `pdf.validate.pdf_ua` | **Não cabe.** Ou a gramática aceita `_`, ou há uma tabela de nomes (§4) |
| Tipo nominal | ID próprio, com um dono e um digest | `artifact/image@1` | **Quase.** Falta o digest, e a barra não está na gramática |
| Schema de cada tipo | Obrigatório, no registro | 36 tipos citados, e 10 sem arquivo, como `binary`, `document`, `query` e `reference`. 15 das 35 entradas e 26 das 35 saídas têm schema | **Não cabe sem trabalho.** Um tipo binário não é um valor JSON |
| Dialeto | JSON Schema 2020-12, perfil fechado | 27 dos 28 em draft-07 | Precisa de conversão |
| Palavras do perfil | A lista do §5.2 | 13 dos 28 cabem, sem contar `$id` e o dialeto. Os outros usam `pattern` (8), lista de tipos (6), `$ref` (5) e `exclusiveMinimum` (5); `anyOf`, `format` e `default` aparecem em um | **Dado para a D-SEP5-13** (§4) |
| Validação em execução | Entrada e saída, sempre | A entrada confere tamanho, nome do arquivo e tipo de mídia. O schema citado na entrada não é aplicado pelo executor | O CTK seria mais estrito. Uma saída real poderia ser recusada |
| Entrada | Um objeto JSON | Bytes, tipo de mídia e nome, mais `parameters` | **Não cabe direto.** Com uma referência a artefato no lugar dos bytes, cabe |
| Parâmetros | Parte do tipo de entrada | Um objeto livre, que cada provider interpreta | **Não cabe.** É a maior lacuna: sem schema, não há validação, ajuda nem exemplo gerados |
| Provider | Binding do host, em geral escondido | Escolha explícita de quem chama, porque muda o significado do resultado | **Diferença de propósito.** Aqui o provider é parte do pedido (§4) |
| Efeitos | `query`, `local`, `sensitive` | Só `idempotent` e `cacheable`. `artifact.store`, `dataset.sync` e as três saídas por referência gravam no armazenamento | Falta a classe. O dono do provider a diria no registro |
| Resultado | Nove resultados | Um sucesso, e códigos de erro | **Cabe.** Os códigos viram `error`. Um tempo esgotado em algo que grava é `uncertain` |
| Tempo | `timeoutMs` como limite | `timeout_hint_seconds` como dica | Cabe, com o limite decidido pelo host |
| Assíncrono | `pending`, sem jobs no núcleo | Não existe | Nada a comparar. Uma chamada de 15 min continua síncrona |
| Cache | Só com determinismo demonstrado | 9 capacidades declaradas não determinísticas e com cache | Não entra no núcleo. É do provider |
| Reflexão | `list`, `describe`, `validate`, `help` | Lista e detalhe em REST e MCP; sem validar antes e sem ajuda por capacidade | O CTK acrescentaria as duas que faltam |
| MCP | Projeção do descritor | Uma ferramenta por ID, com a mesma forma de argumentos para quase todas | Mostra o custo de não ter schema de parâmetros |
| Planejamento | Projeção explícita, fora do núcleo | `requires` e `produces` no manifesto | Cabe como metadado do domínio. O núcleo não o interpreta |

## 4. O que a C1 precisa decidir com isto

| Questão | Recomendação | Por quê |
| --- | --- | --- |
| `_` no ID | Aceitar no segmento, desde a versão 1 | Custa um caractere na gramática, e evita uma tabela de nomes para o primeiro consumidor externo |
| Perfil de schema | Manter o perfil e registrar o que ficou de fora. Reavaliar `pattern` e `exclusiveMinimum`, com os vetores do C0-T6 | São duas palavras simples e frequentes. `$ref` pode ser resolvido antes do registro. O perfil não cresce por um consumidor que ainda não existe |
| Conteúdo binário | Um tipo nominal de referência a artefato: digest, tipo de mídia e tamanho. O armazenamento fica fora, atrás de um provider | O envelope JSON continua pequeno, e é o que a Toolbox já faz |
| Provider como parte do pedido | O binding continua do host. Quando a escolha muda o significado, ela é um campo do tipo de entrada, com valores enumerados | Não cria no núcleo a ideia de escolher um provider, e o que foi usado aparece na proveniência |
| Proveniência | Um campo opcional do envelope, com a identidade da implementação e os digests | Os dois projetos já têm isso, cada um com a sua forma |

São propostas para a especificação da C1, e não decisões deste documento.

## 5. O que o protótipo deve experimentar

O C0-T2 e o C0-T6 ganham um caso tirado daqui, copiado como fixture e sem dependência da Toolbox: o contrato de `code.normalize@1`. Ela é pura, determinística, tem os dois schemas dentro do perfil, fora o dialeto, e roda no próprio processo. Lá o texto chega puro, como `text/plain`, embora o schema da entrada seja um objeto: o caso usa o objeto. O provider do protótipo implementa uma versão mínima atrás do mesmo contrato. Se entrar sem mudar o núcleo, o critério do P4 está atendido para esse recorte. Um segundo caso, só de leitura do descritor, usa `pdf.validate.pdf_ua@1`, que tem `_` e entrada binária, e precisa ser recusado com um diagnóstico claro.

## 6. O que seria reaproveitável, e em que direção

| Peça | Direção | Como |
| --- | --- | --- |
| Contrato publicado, gerado, conferido por teste e usado na CI do consumidor | Toolbox → CTK | A ideia, para a D-SEP5-06 e o RC-15 |
| Códigos de erro estáveis e separados do transporte | Toolbox → CTK | A ideia |
| Os 28 schemas reais | Toolbox → CTK | Como casos do leitor de schema. A licença MIT permite copiá-los com o aviso |
| Validação de parâmetros, ajuda e exemplos por capacidade, ferramenta MCP com schema próprio | CTK → Toolbox | O ganho mais claro que o CTK teria a oferecer, se um dia aquele projeto quiser |
| Composição de consultas com tipos conferidos | CTK → Toolbox | Hoje quem compõe é o agente, e a constituição dela diz que a escolha é dele. Uma composição registrada não pode mudar isso |

- **Sem ciclo.** O CTK não importa nenhum dos dois, e nenhum dos dois importa o outro. A Toolbox já tem uma regra de dependências em camadas e aceita uma biblioteca pequena abaixo dela, fixada por hash: `acessilia-docstruct`. O CTK entraria no mesmo lugar.
- **Governança dela.** A adoção mudaria contratos de que aquele projeto é dono, e seria uma decisão dele, no processo dele. A constituição pede contratos versionados, estado fora do processo e nenhuma escolha semântica escondida. O modelo da SEP não contraria nenhum desses pontos.
- **Licença.** O SAWE não tem um arquivo de licença, e a Toolbox é MIT. Um CTK que as duas usem precisa de uma licença compatível. É o P7.

## 7. Limites

- Só foi lido o ramo principal. As issues e as PRs de lá não foram consultadas.
- As contagens vêm dos manifestos e dos schemas daquele commit, por um script de leitura. Uma instalação pode registrar outros providers.
- Não se verificou se as saídas reais obedecem aos schemas publicados.
