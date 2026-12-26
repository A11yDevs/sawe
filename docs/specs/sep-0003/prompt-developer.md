# Prompt para o agente Developer: SEP-0003, lote Q1

Você é o Developer do SAWE (`A11yDevs/sawe`). Faça **só o lote Q1**: uma peça comum que confere as tabelas de decisão, usada pelas tabelas que já existem.

**Leia antes, nesta ordem:** `AGENTS.md`; [`especificacao.md`](especificacao.md), os §§ 1, 1A, 2, 3, 7 e 8 (vale mais que este prompt); a [SEP-0003](../../architecture/sep/sep-0003-qualificacao-simbolica.md), §§ 2 a 4; [`prototipo.patch`](prototipo.patch); `docs/architecture/README.md#manutencao`.

**Pare e reporte** se a SEP-0003 não estiver em `main` (o merge dela a aceita, e a sua PR registra isso: Q1-13), se houver outra PR aberta nos mesmos arquivos ou em qualquer caso de "Quando parar" (§3).

**Título da PR:** `feat(qualification): one check for every decision table`

**Onde mexer:**

| Arquivo | O quê |
| --- | --- |
| `src/sawe/qualification/` | Novo: `Table`, `compare`, o resultado e o digest |
| `tests/reconciliation_tables.py`, `test_reconciliation_tables.py`, `test_reconciliation_parity.py` | S, O e H passam a usar as duas peças |
| `tests/test_recovery.py` | C e K, idem |
| Um teste novo de cobertura | As oito tabelas, com as contagens da Q1-07 |
| `tests/test_packaging.py` | Nada importa `sawe.qualification` em execução |
| `docs/architecture/current.md` | Um parágrafo |
| `docs/architecture/sep/`, `docs/architecture/roadmap.md` | O registro da ratificação (Q1-13) |

**Do protótipo,** aproveite só `Table`, `compare`, `Report` e `digest`, com o que usam. `explore`, `_key`, `Stage` e `interleave` são do Q2: não os traga. Os três arquivos de `tests/` do patch não entram. TLC, Z3 e a pasta `verificacao/` também não: nada do Q1 os instala, importa ou chama.

**Pontos em que é fácil errar:**
- Em Python, `False == 0`. A comparação, a conferência de valores **e a escolha da linha** não podem aceitar um pelo outro (Q1-14).
- O limite de combinações não troca a cobertura das tabelas de hoje por amostra: todas cabem nele.
- `frozen=True` não congela o que está dentro. A tabela copia tudo ao ser criada, e a decisão e o digest saem dessa cópia (Q1-06).
- Não ponha as conclusões do CLIPS num dicionário por operação antes de comparar: a última apaga as outras. Entregue todas a `compare` (Q1-05, Q1-08).
- Uma contagem certa não prova cobertura: um caso pode ter tomado o lugar de outro. Confira os casos, não só o número.
- O esperado vem do JSON. Nunca o derive do que o CLIPS respondeu, nem gere a tabela a partir das regras.
- As dimensões da G são escritas à mão, com o sentido de cada uma, não deduzidas dos casos.
- Um valor `unknown` é um valor da dimensão. Ele nunca some da contagem.
- O núcleo não conhece domínio nem fornecedor; `test_packaging` também confere palavras.
- Não crie interface de oráculo, registro, DSL nem opção que nenhum consumidor use.

**Não mude:** os JSON das tabelas, os `.clp`, módulos existentes de `src/`, a versão do pacote, a superfície pública.

**Gates e mutações:** §8 e as dezoito do §3, uma por vez, desfazendo cada uma.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; worker real, endpoint vivo, credencial em log; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito Q1-01 a Q1-14 com o teste que o prova; as dezoito mutações e o que falhou em cada uma; os testes que mudaram e por quê; linhas do mecanismo e tempo da suíte, antes e depois; as diferenças em relação à especificação; o que ficou sem verificar. A descrição da PR tem de bater com o último commit.
