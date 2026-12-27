# Prompt para o agente Developer: SEP-0003, lote Q2-D

Você é o Developer do SAWE (`A11yDevs/sawe`). Faça **só o lote Q2-D**: as tabelas S e H da reconciliação passam a ser escritas em JSONC, conferidas por JSON Schema, e viram a mesma `Table` de hoje. É um piloto, só no suporte de testes.

**Leia antes, nesta ordem:** `AGENTS.md`; [`especificacao.md`](especificacao.md), os §§ 2, 4C, 7 e 8 (vale mais que este prompt); a [SEP-0003](../../architecture/sep/sep-0003-qualificacao-simbolica.md), §§ 3 e 11 e as D-SEP3-16 a 20; `src/sawe/qualification/__init__.py`; `tests/reconciliation_tables.py`, `test_reconciliation_tables.py`, `test_reconciliation_parity.py`, `decision_tables.py`, `test_planning_ir.py` (`PINNED`) e `test_packaging.py`.

**Pare e reporte** se esta especificação não estiver em `main`, se houver outra PR aberta nos mesmos arquivos, ou se for preciso mudar `src/`, mudar uma decisão de S ou H, ou manter duas cópias editáveis de uma tabela.

**Título da PR:** `test(qualification): the tables S and H are written in JSONC`

**Do protótipo:** [`prototipo-q2d.patch`](prototipo-q2d.patch) aplica em `4372572` e passa na suíte. Ele não traz o commit de comparação com o JSON antigo, o trecho de uso (Q2D-11) nem os documentos. Confira cada linha: ele é descartável, e a PR é sua.

**Ordem que ajuda:**

1. O leitor, os esquemas e os testes deles, com as tabelas antigas ainda no lugar (Q2D-01 a 05, 08 a 10).
2. Num commit próprio, os dois documentos e a comparação dos 80 casos, das contagens e das identidades com o JSON antigo (Q2D-06). A PR cita esse commit: depois dele, a comparação não pode mais ser feita na árvore.
3. A migração: `source` e `host` saem de `tables.json`, o digest fixado muda, e o teste que lia as duas cópias sai (Q2D-07).
4. O uso e os documentos (Q2D-11): um parágrafo em `current.md`, e a nota das tabelas S/O/H em `f06-planning-shadow.md`, que hoje aponta para o JSON.
5. As medidas (Q2D-12).

**Pontos em que é fácil errar:**

- Um padrão que termina em `$` aceita uma quebra de linha no fim. Vale para todos os padrões dos dois esquemas.
- O limite de níveis é conferido antes do `json.loads`, que levanta `RecursionError`. Colchetes dentro de strings e de comentários não contam.
- `//` e `/*` dentro de uma string são texto. Uma string que não fecha é um pedaço só, até o fim do documento.
- As duas pontas dos inteiros: `9007199254740991` e o seu negativo passam, e o próximo de cada lado é recusado.
- Um limite não protege se a conferência cara roda antes dele ou junto com ele. Meça com um documento de quase 256 KiB.
- O esquema genérico e o do dono precisam de provas separadas: tire um de cada vez e veja um teste falhar.
- Um esquema que falta ou está errado não é erro do documento: carregue os dois antes do `try` que cria a recusa.
- Um código trocado passa no esquema e na cobertura. Quem acusa são a identidade fixada e a paridade com o CLIPS. Não ponha as decisões no esquema para "corrigir" isso: seria uma segunda cópia da tabela.
- As identidades fixadas são as de hoje. Se uma mudar, a tabela mudou: não atualize o teste.
- O CLIPS e os `.clp` não mudam, nem as contagens de `coverage`.
- Uma mutação cujo texto não foi achado não foi detectada.

**Gates e mutações:** §8; MQ-19 a MQ-22 e uma para cada correção das duas tabelas do §4C, uma por vez, com os arquivos do último commit. Os jobs `formal`, `package` e Compatibility têm de estar verdes nele.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; worker real, endpoint vivo, credencial em log; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto. Nada das outras seis tabelas, da SEP-0004 ou do Q3 entra nesta PR.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito Q2D-01 a Q2D-12 com o que o prova; o commit da comparação com o JSON antigo; as mutações e o que falhou em cada uma; as medidas, antes e depois; os pacotes que o extra `dev` passou a trazer; os limites; as diferenças em relação à especificação; o que ficou sem verificar. Diga também se o JSONC ficou melhor de ler e de editar que o JSON: é a pergunta do piloto. A descrição da PR tem de bater com o último commit.
