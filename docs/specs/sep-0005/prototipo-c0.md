# SEP-0005, fatia C0 — O protótipo da fronteira do CTK

**Pacote:** P5 do [plano da C0](plano-c0.md#4-o-protótipo-p5). **Código:** [`prototipo-c0.patch`](prototipo-c0.patch), descartável. Ele só cria a pasta `prototype/c0`, e não muda `src/`, testes, CI ou dependências.
**Relação:** [SEP-0005](../../architecture/sep/sep-0005-reflective-composable-capabilities.pt-br.md), §4.2, §5, §6.2 e §7; [inventário](inventario.md); [contratos da Toolbox](contratos-toolbox.md); [medidas](medidas-e-distribuicao.md).

Para rodar, em uma cópia do repositório:

```bash
git apply docs/specs/sep-0005/prototipo-c0.patch
pytest prototype/c0
python prototype/c0/mutations.py
python prototype/c0/measure.py
```

## 1. O que se conclui

1. **A fronteira se sustenta.** As seis perguntas da C0 passam: 111 casos de teste, e as 20 mutações foram achadas.
2. **O núcleo não precisou conhecer o SAWE, nem um documento, nem um job.** Ele tem 511 linhas, com o leitor de schema, e só usa a biblioteca padrão. A CLI e o SDK somam mais 103.
3. **As três consultas do SAWE reusam os handlers de hoje**, sem repetir lógica. As respostas são as mesmas, e o journal deixa de ser criado por uma leitura.
4. **Um contrato real da Toolbox entrou sem mudar o núcleo.** Com isso, o critério do P4 está atendido para um contrato síncrono, puro e que cabe em um objeto JSON. Submeter e observar também coube, sem fila no núcleo.
5. **O perfil de schema precisa de uma mudança:** uma forma de dizer "ou nulo". Ela falta nos dois projetos (§3).

Isto é evidência a favor do CTK como projeto separado. A recomendação, com as medidas e o custo de distribuição, está no [parecer](parecer-c0.md).

## 2. As seis perguntas

| Id | Pergunta | Resultado | Como se viu |
| --- | --- | --- | --- |
| C0-T1 | O núcleo é independente? | Sim | Leitura dos imports, e um processo novo que importa o núcleo e lista os módulos carregados |
| C0-T2 | O segundo domínio entra sem mudar o núcleo? | Sim | O núcleo e o provider de texto foram gravados antes. O de documentos e o do SAWE vieram depois, com zero linhas mudadas em `ctk/` |
| C0-T3 | As três consultas mantêm o sentido? | Sim, no domínio de exemplo | Resposta antiga e nova comparadas por uma tabela escrita à mão, com plano achado, meta atendida, abstenção, limite, modelo inválido e erro de uso. `unsolvable_in_model` só foi conferido contra a tabela do inventário |
| C0-T4 | SDK e dado são a mesma composição? | Sim | Mesma definição e mesmo digest; uma folha com efeito é recusada antes da primeira chamada, também dentro de uma composição instalada |
| C0-T5 | Sem mediação há recusa? | Sim | Sem o port, com ele em erro, sem contexto e com o contexto em erro: recusa e zero execuções, pelo SDK, pela CLI e por composição |
| C0-T6 | O leitor do schema basta? | Para validar, sim; para descrever os tipos reais, quase | Mesma resposta que `jsonschema` em 54 mil valores gerados, sobre 18 schemas. O que não coube está no §3 |

As mutações pedidas pelo plano são as seis primeiras do roteiro: importar o SAWE no núcleo, repetir um schema no descritor, executar no `check`, conferir só o começo do grafo, tomar a falta de contexto por uma pessoa, e mostrar o que o contexto não vê. As outras cobrem a mediação, a visibilidade, os resultados, a CLI e o leitor de JSON. O roteiro para se os testes não passam antes da primeira mutação.

## 3. O que não coube no perfil de schema

| O que falta | Onde aparece | O que o protótipo fez |
| --- | --- | --- |
| Um texto ou objeto que pode ser nulo | 11 dos 145 campos da superfície pública, como `dispatch_id` em `operation show`; e 216 dos 225 usos de `anyOf` na Toolbox | Deixou o campo sem declarar. O valor passa, sem ser conferido |
| Um objeto com nomes livres e valores de um tipo | `facts` e `observation_basis`, em `plan` | Um objeto aberto |

- **Recomendação para a C1:** aceitar `type` como uma lista de dois nomes, em que um é `null`. É uma regra pequena, tem um só sentido e resolve o caso mais comum dos dois projetos. Um booleano ou uma lista de valores que pode ser nula já cabe, com `enum`.
- **O segundo caso pode esperar.** `additionalProperties` com um schema o resolveria, mas nenhum passo seguinte precisa disso ainda.
- **Consequência hoje:** o tipo de `workflow.plan@1` garante só os campos declarados. O resto é aberto, e uma mudança ali não seria percebida pelo contrato.

## 4. O que a especificação da C1 precisa resolver

O protótipo teve de escolher, e a SEP não diz:

| Questão | O que o protótipo fez | Recomendação |
| --- | --- | --- |
| Onde vai o conteúdo de um resultado que não é `ok` | Um campo `details`, sem tipo | Manter separado de `result`, para que nada o consuma como sucesso. Dizer no descritor o tipo dele, quando houver |
| O tipo do resultado de `compose.run@1` | Um tipo aberto, igual para toda composição | Devolver o tipo de saída da definição, que já foi conferido |
| A quem perguntar depois de `pending` ou `uncertain` | Um campo `operation`, com dono, ID e a capacidade que observa. `pending` sem ele é tratado como falha | Adotar. Em `uncertain`, exigir só quando a operação é conhecida: uma falha inesperada não tem o que apontar |
| Capacidade protegida, sem contexto ou sem mediação | Responde como uma desconhecida, e não a lista | Adotar, com o motivo só no diagnóstico do host |
| Composição instalada com uma folha que o contexto não vê | `compose.check@1` a aceita, e a execução para na folha | Decidir na C2 |
| Erros que o domínio prevê | O SAWE usa `ValueError` para quase tudo. Sem uma tradução por caso, um alvo inválido vira `IMPLEMENTATION_FAILED` | Dar um código a cada erro previsto. É trabalho do binding, e entra no custo da C1 |
| Entradas dos handlers | Os handlers recebem o `Namespace` do `argparse`, e o binding monta um | Aceitável na C1. Separar os dois é uma simplificação para quando houver mais consultas |

**A primeira versão do protótipo tinha defeitos que a revisão da PR achou,** e que foram corrigidos aqui, cada um com um teste: sem mediação, a reflexão mostrava o que era protegido; o `check` dizia a classe de uma capacidade escondida; um `error` tinha duas formas; um namespace aceitava um prefixo; os limites do JSON eram conferidos tarde; e o roteiro de mutações dava tudo por achado em um ambiente sem `pytest`.

## 5. Limites

- **É um protótipo.** O tempo limite não é aplicado, a listagem não é paginada, não há lote, e o SDK e a CLI têm só o necessário para as perguntas.
- **A mediação é falsa,** controlada pelo teste. Ela mostra que o núcleo obedece ao port, e não que uma política real esteja certa.
- **Só o domínio de exemplo foi usado.** As consultas do domínio de software, com o Orca e o GitHub, não foram exercitadas.
- **C0-T2 tem uma ressalva:** quem escreveu o núcleo já sabia quais providers viriam. A prova mais forte é um consumidor escrito por outra pessoa, que é a C6.
- **Da Toolbox, são contratos copiados como dado.** Nada foi executado lá, e o provider é uma versão mínima. Só `code.normalize@1` foi tentado como contrato completo.
- Os números de linhas são do protótipo. Não são a estimativa do CTK pronto, que o P6 e o P7 tratam.
