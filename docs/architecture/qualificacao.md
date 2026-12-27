# Usar a qualificação

Como acrescentar um caso e como repetir um contraexemplo, com o `sawe.qualification` (experimental) e com o TLC. O que está coberto, e o que não está, fica em [current.md](current.md#qualificacao). O porquê, na [SEP-0003](sep/sep-0003-qualificacao-simbolica.md).

Os comandos rodam na raiz do repositório, depois de `python -m pip install '.[dev]'`. Os que alteram um arquivo de propósito são para uma cópia descartável, como a de `git worktree add --detach ../sawe-copia`. Ela só tem o que já está em commit.

## O que cada resultado permite dizer

| Resultado | Permite dizer | Não permite dizer |
| --- | --- | --- |
| `approved` | Todos os casos, ordens ou estados **declarados** foram vistos, e nenhum viola | Nada do que ficou fora das dimensões, dos atores ou dos limites. Nem que a tabela ou o modelo estejam certos |
| `violated` | Há um contraexemplo, e ele vem junto. Mesmo que um limite tenha interrompido o resto | De quem é o erro: pode ser do código, da tabela ou do modelo |
| `inconclusive` | Não se sabe, e `why` diz o motivo | Que passou. **Reprova**, como a violação |

Nenhum deles autoriza ou inicia nada. Se aparecer um defeito real do produto, ele é relatado e corrigido em PR própria.

## Acrescentar um caso a uma tabela

Uma tabela tem dimensões e linhas, e cada combinação é de uma só linha (ou, com `first=True`, da primeira que a aceita). Acrescente o valor à dimensão e pergunte o que falta. Com um valor a mais em `LOOKED`, de [`test_documents_table.py`](../../tests/test_documents_table.py):

```sh
PYTHONPATH=src:tests python - <<'EOF'
from sawe.qualification import Table
from test_documents_table import LOOKED
found = Table({"there": [*LOOKED.dims["there"], "empty"]}, LOOKED.rows).check()
print(found.status, *(v["kind"] + " " + str(dict(v["case"])) for v in found.violations), sep="\n")
EOF
```

A resposta é `violated`, com a lacuna `{'there': 'empty'}`. Depois:

1. Escreva a linha do valor novo **a partir do contrato**, e não da regra que ela vai julgar.
2. Ensine ao teste como montar esse caso (em `look`, no exemplo) e corrija a contagem fixada.
3. Rode a paridade. Troque o resultado da linha e veja o teste falhar: uma linha que nunca falha não confere nada.

As tabelas S e H são escritas em JSONC: veja [current.md](current.md#qualificacao).

## Acrescentar uma cena concorrente

Uma cena são atores reais, cada um com o seu `Journal` sobre o mesmo arquivo. `played`, de [`test_kernel_orders.py`](../../tests/test_kernel_orders.py), a executa em todas as ordens das transações e leituras, e confere os invariantes depois de cada passo. Este arquivo, em `tests/test_my_scene.py`, já é uma cena inteira:

```python
from sawe.qualification import APPROVED, VIOLATED
from test_kernel_orders import KEY, PLACE, played, quietly, read, reads_the_last_attempt_before

def reserved(journal):  # o que o arquivo tem no começo
    journal.reserve(operation_key=KEY, capability="c", target="t", resource=PLACE)

def actors(run, journal):  # um fecha a reserva, e o outro a começa
    found, closer, starter = read(run.path), journal(), journal()
    [mine] = found.reservations
    return {"A": quietly(lambda: closer.release(found.op, "x", generation=mine)),
            "B": quietly(lambda: starter.begin_attempt(found.op, generation=mine))}

def test_one_of_them_does_it(tmp_path):
    found, runs = played(tmp_path, actors, before=reserved)
    assert found.status == APPROVED, found
    assert {(run.seen[-1][0], run.seen[-1][2]) for run in runs} == {("not_committed", ()), ("intended", ("started",))}

def test_without_its_guard_it_is_found(tmp_path):
    found, _ = played(tmp_path, actors, before=reserved, change=reads_the_last_attempt_before)
    assert found.status == VIOLATED, found
```

Rode `python -m pytest -q tests/test_my_scene.py`: dois passam. As duas partes são necessárias: em alguma ordem o trabalho é feito, porque uma cena que recusa tudo não prova nada; e, sem a guarda de que ela trata, ela falha. Um ator não devolve valor, e só `AssertionError` é violação. Qualquer outro erro é do teste, e o resultado é `inconclusive`.

## Mudar o modelo e regravar os passos

O modelo do núcleo é o [`Kernel.tla`](../../tests/formal/Kernel.tla). Para perguntar ao TLC é preciso Java 21 e o `tla2tools.jar` da [1.7.4](https://github.com/tlaplus/tlaplus/releases/tag/v1.7.4), que nada aqui baixa:

```sh
SAWE_TLC_JAR=tla2tools.jar PYTHONPATH=src:tests python tests/test_kernel_formal.py
SAWE_REQUIRE_TLC=1 SAWE_TLC_JAR=tla2tools.jar python -m pytest -q tests/test_tlc.py tests/test_kernel_formal.py tests/test_kernel_steps.py
```

O primeiro comando regrava `tests/fixtures/qualification/kernel_steps.json`; o segundo é a conferência. Revise a diferença do arquivo como a de um código. Os números de estados e transições são fixos no teste, e quem os muda explica por quê. Se os passos novos divergem do `Journal` real, regravar não resolve: um dos dois está errado.

**Sem `SAWE_REQUIRE_TLC=1`, as perguntas ao TLC são puladas.** O `pytest` termina bem, e isso não é aprovação: nada foi perguntado.

## Repetir um contraexemplo

**De uma tabela.** A violação traz o caso, o esperado e o observado, e o caso basta para repeti-la. Numa cópia descartável, com uma regra do exemplo trocada de propósito:

```sh
sed -i.bak 's/(strength "associated")/(strength "confirmed")/' examples/documents/rules/documents.clp
PYTHONPATH=src:tests python - <<'EOF'
import json
from itertools import product
from pathlib import Path
from test_documents_table import DONE, MADE, OF, judged
found = judged(Path("."), product(MADE.combinations(), DONE.combinations(), OF.combinations()))
print(found.status, len(found.violations), "de", found.counts["cases"])
again = judged(Path("."), [found.violations[0]["case"]])  # só ele
print(json.dumps(again.violations[0], default=dict))
EOF
```

**De uma cena.** A violação traz a ordem, passo a passo, e o que se quebrou. A cena é sempre a mesma: rodá-la de novo chega à mesma ordem. Aqui, duas pessoas decidem sobre uma tentativa incerta, sem a guarda de revisão:

```sh
PYTHONPATH=src:tests python - <<'EOF'
import tempfile
from pathlib import Path
from test_kernel_orders import decisions, played, uncertain
found, _ = played(Path(tempfile.mkdtemp()), decisions, before=uncertain,
                  change=lambda journal: setattr(journal, "_unchanged", lambda *asked: None))
print(found.status, *found.violations[0]["order"], found.violations[0]["broken"], sep="\n")
EOF
```

**Do TLC.** A resposta traz a propriedade e a sequência de eventos. O segundo comando faz essa sequência no `Journal` real, que recusa o último passo com a guarda e o faz sem ela. Na CI, o job `formal` publica um manifesto por pergunta, no artefato `tlc-manifests`:

```sh
SAWE_TLC_JAR=tla2tools.jar PYTHONPATH=src:tests python - <<'EOF'
from test_kernel_formal import ask, way, without
answer = ask(without("begin_generation"))
print(answer.verdict, answer.broken, *way(answer))
EOF
SAWE_REQUIRE_TLC=1 SAWE_TLC_JAR=tla2tools.jar python -m pytest -q tests/test_kernel_formal.py -k "counterexample_of_each_guard and begin_generation"
```
