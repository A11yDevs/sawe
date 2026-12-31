# Prompt para o agente Developer: 1.4.0, E2

Um lote por vez, cada um em uma PR de `A11yDevs/sawe-orca-plugin`, e só depois de o mantenedor autorizar aquele lote. O **E2-a** foi autorizado em 31/12/2026.

Você é o Developer do painel do SAWE para o Orca. Faça o que a [especificação da E2](especificacao-painel.md) pede para o seu lote, e nada além.

**Leia antes, nesta ordem:** o `AGENTS.md` do SAWE; a especificação, que vale mais que este prompt; [plugin-orca.md](plugin-orca.md) e [`poc-orca.py`](poc-orca.py), que têm um plugin que já carregou; a SEP-0006, §§2 a 5; e a [seção de consumidores](../../architecture/current.md#consumidores) de `current.md`.

**E2-a, em ordem:**

1. Manifesto, com a licença do repositório, `AGENTS.md` curto e CI com `node --test`.
2. O cliente da `sawe`, sem nada do Orca: monta os argumentos, inicia o processo, corta por tempo e tamanho, e separa resposta do contrato de qualquer outra saída.
3. O teste dele sobre o exemplo documental do SAWE, em um commit fixo. O exemplo é servido por um host próprio, e não pela `sawe` instalada: veja como `tests/test_consumers.py` monta o de `consumer_client.py`.
4. O worker e uma tela mínima, com as cores do Orca.
5. Um roteiro só de leitura para o mantenedor medir a tabela do §6. O relatório tem sim e não, tempos, códigos, versões e nomes de variáveis: nenhum valor, caminho, conta, repositório ou branch.

**Pontos em que é fácil errar:**

- Achar a `sawe` não basta: sem `opa` no `PATH` que ela recebe, toda consulta ao trabalho é negada.
- O código de saída diferente de zero traz uma resposta válida no stdout. Leia o JSON antes de concluir que falhou.
- Um erro de uso pode deixar o stdout vazio, ou trazer um JSON sem `protocol`.
- `host.doctor@1` com falha responde `blocked`, com as verificações em `details.checks`, e não em `result`. Sem ela na lista do `panel`, responde `UNKNOWN_CAPABILITY`.
- `ok` não quer dizer que tudo foi lido: olhe `now.next_kind` e `sources`. Uma fonte `unavailable` pode vir com `next_kind: action`.
- `workflow.status@1` traz `target`, e também campos internos do journal. Use só `target`, `state` e `operation_id`.
- O worker não recebe `XDG_CONFIG_HOME` nem `XDG_STATE_HOME`. Sem as pastas das preferências, a `sawe` lê outro journal e responde `ok`.
- Um timeout pode deixar saída parcial: é timeout, e não erro de protocolo.
- `quote` e títulos são de terceiros. Só `textContent`.
- O painel html recomeça quando volta a aparecer: o estado que importa fica no worker.

**Limites:** nenhum registro em journal real, nenhuma escrita no GitHub fora da sua PR, nada em `~/.config/sawe` ou `~/.local/state/sawe`, nenhum plugin carregado no Orca sem a pessoa. Se o Orca diferir da especificação, pare e relate.

**No relatório da PR:** cada PN do lote com o teste que falha sem ele; cada mutação com o teste que ela derruba; o que o mantenedor precisa rodar; e o que não foi provado.
