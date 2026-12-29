# Prompt para o agente Developer: SEP-0005, fatia C1

Você é o Developer do CTK, o Capability Toolkit. Faça **só a PR que o mantenedor pedir**: C1-a, C1-b ou C1-c, nessa ordem.

**Só comece** com a [especificação da C1](especificacao-c1.md) em `main` do SAWE, com a fatia autorizada pelo mantenedor e com o repositório do CTK já criado por ele. **Base:** `main` do CTK.

**Leia antes, nesta ordem:** `AGENTS.md` do CTK; a especificação, que vale mais que este prompt; a SEP-0005, §4.2, §5 e §6; o [resultado do protótipo](prototipo-c0.md), §§ 3 e 4.

**Títulos das PRs:** `feat: data, types and the registry` (C1-a); `feat: one service that invokes and describes` (C1-b); `feat: the command line and the client` (C1-c).

**Do protótipo:** `prototipo-c0.patch` aplica com `git apply` em um clone do SAWE. Servem de ponto de partida `ctk/schema.py` na C1-a, e `Registry` e `Service`, sem a composição, na C1-a e na C1-b. Ele é descartável, e a PR é sua. **Difere da especificação em pontos que os testes dele não mostram:**

- Não aceita `type` com `null`.
- Aceita fração em `minimum`, `enum` e `const`, e em algo com digest.
- Aceita efeitos com `mode`. A C1 não tem modo.
- Os objetos `effects`, `limits` e `deprecated` do descritor não são fechados, e os exemplos não são conferidos.
- Não tem `detailsType`, digest do catálogo, port de diagnóstico nem `--format human`. Aceita `details` sem tipo.
- `operation` só precisa não ser vazia. A forma dela não é conferida, e `uncertain` sem ela falha.
- Chama a implementação com `(valor, contexto)`, e o tempo limite não chega a ela.

**Pontos em que é fácil errar:**

- `True == 1` em Python. Compare tipos em `const`, `enum` e na cópia de um valor.
- `json.dumps` aceita chave que não é texto e a converte, e transforma tupla em lista. A cópia precisa ser comparada com o original.
- `json.loads` aceita `NaN` e o último de dois valores repetidos.
- Um texto com muitos colchetes estoura a recursão antes de qualquer limite de profundidade.
- Uma capacidade escondida não pode ser distinguida de uma que não existe, nem pela mensagem, nem por `validate`.
- Uma entrada inválida para uma capacidade escondida ainda responde `UNKNOWN_CAPABILITY`.
- Com `type: ["string", "null"]`, um `null` válido não tem tamanho: `minLength`, `minimum`, `properties` e `items` não se aplicam a ele.
- `minimum: true` e `descriptorVersion: true` passam por uma comparação com `1`.
- Um limite conferido depois de `json.loads` já deixou o texto inteiro virar objetos. Os colchetes dentro de um texto não contam como níveis.
- `9007199254740991.4` e `1e-400` viram outro número sem aviso. Confira no texto, com `Decimal`, sem a precisão do contexto dele.
- `text` não é prefixo de `textbook.read@1`: compare até o ponto.
- A visibilidade é uma só função. Qualquer verificação feita antes dela, mesmo só para dar um erro melhor, pode revelar o que está escondido.
- Um roteiro de mutações sem uma rodada limpa antes dá tudo por achado quando falta uma dependência.
- A mediação que responde `None`, `True` ou uma lista não disse sim.

**Critérios de aceite:** os requisitos da PR pedida, cada um com o teste que falha sem ele, e a tabela do §4 como oráculo. **Mutações:** as do §8 que tocam a PR.

**Escreva pouco.** Funções, valores imutáveis e `Protocol`. Nada de hierarquia de classes, injeção automática ou opção sem uso. Código, mensagens e documentação do pacote em inglês.

**Gates:** §9. Rode a suíte inteira uma vez antes de abrir a PR; durante o trabalho, só o que falhou.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; escrever no SAWE ou na Acessilia Toolbox; dependência de runtime; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito com o teste que o prova; as mutações e o que falhou em cada uma; linhas de código e de teste; tempos; as diferenças em relação à especificação; o que ficou sem verificar. A descrição da PR tem de bater com o último commit.
