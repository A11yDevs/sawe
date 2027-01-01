# Prompt para o agente Developer: 1.5.0, P1-b

Você é o Developer do SAWE. Faça **uma PR**, com o lote **P1-b** da [especificação da P1](especificacao-painel-configuracao.md), e nada além. **Título:** `feat: host.diagnose tells the version and whether there is a journal`.

**Leia antes:** `AGENTS.md`; a D-P1-9, as linhas DG-05 e DG-11 a DG-14 e o P1-15 da especificação, que vale mais que este prompt; `installation` em `src/sawe/requests.py`; `diagnose` em `src/sawe/capabilities.py`; `docs/architecture/public-surface.md`.

**O que entra:**

1. `version` em `host.diagnose@1`: texto, ao lado de `checks`, com a versão do pacote instalado, em `result` e em `details`. Se o pacote não tem metadados, o campo não vem.
2. `present` na verificação `journal`: booleano, se o arquivo existe. Vem também quando `ok` é `false`.
3. `pending[].target` (texto) e `pending[].resource` (texto ou `null`) de `workflow.status@1`, que já vêm hoje, passam a ser garantidos: no tipo, no arquivo da superfície e na página.

**Pontos em que é fácil errar:**

- `version` e `present` são opcionais no contrato: uma resposta da 1.4.0, sem eles, continua válida no tipo. A página diz em que versão começam. Não os ponha entre os campos exigidos.
- `ok` da verificação `journal` não muda: um journal ausente continua `ok: true`, porque uma instalação nova não está errada.
- A consulta não cria o journal, nem a pasta dele, nem abre o que só quer saber se existe.
- Hoje, sem permissão na pasta de estado, a consulta inteira falha. Passa a falhar só a verificação `journal`: `ok: false`, com `path` e `detail`, e as outras continuam. Se não der para saber se o arquivo existe, `present` não vem; se existe e não se lê, é `true`. Não saber não é `false`, em nenhuma versão do Python aceita: em algumas, `is_file` devolve `False` quando falta permissão.
- `host.doctor@1` não muda: por nome, ele responde só `check` e `ok` de cada verificação.
- As tabelas da página são geradas do arquivo da superfície. Mude o arquivo e copie a saída.
- Se um golden mudar, diga qual e por quê na PR.

**Mutações, cada uma derruba um teste:** `present` verdadeiro sem arquivo; `present` falso quando não se sabe; journal ausente com `ok: false`; criar a pasta de estado na consulta; exigir `version` no tipo; tirar `version` de `details`; tirar `resource` de uma operação pendente.

**Limites:** nada em `~/.config/sawe` ou `~/.local/state/sawe`, nenhum worker real, e nenhuma mudança no painel, no CTK ou em `docs/specs/1.4.0`. Sem capacidade nova e sem dependência nova. Se a realidade diferir da especificação, pare e relate.

**No relatório da PR:** o teste de cada item e de cada mutação; a resposta de antes e de depois, com caminhos trocados; que o merge ratifica a D-P1-9; linhas a mais e a menos; o que não foi provado.
