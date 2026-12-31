# Prompt para o agente Developer: 1.4.0, E1-c

Você é o Developer do SAWE. Faça o que a [especificação da E1-c](especificacao-corte.md) pede, e nada além, numa pilha de PRs: a especificação, a evidência contestada e o corte. **Título:** `feat!: SAWE observes, records and verifies, and executes nothing`.

**Leia antes, nesta ordem:** `AGENTS.md`; a especificação, que vale mais que este prompt; a SEP-0006, §§4 a 7; o [plano](plano.md), §§3 e 6; `src/sawe_orca/runtime.py`, `src/sawe/cli.py`, `src/sawe/capabilities.py` e `src/sawe/composition.py`.

**Ordem sugerida, com a suíte verde em cada commit:**

1. A evidência contestada (D-CE-1) e as checagens que o domínio faz (D-CE-3).
2. As portas: comandos, capacidades, autorização.
3. O que está atrás delas: executores, permissões, publicação, grants, recuperação. Com cada um, os testes dele.
4. Domínio pelo nome e `domain.json` versão 2, com os perfis do repositório.
5. Exemplo documental.
6. Wheel, `Compatibility` e OPA no CI.
7. Documentação: `current.md`, plano, índice, e na skill e no README só o que ficou falso.

**Pontos em que é fácil errar:**

- Um módulo de teste que importa o que sai pode guardar oráculo do domínio. Leia antes de apagar, e porte.
- `journal.py` importa nomes de `guided.py`; os eventos `guided_basis` antigos continuam legíveis.
- `witness` e `track` não mudam: a publicação é um fato, mesmo dispensada. `stands` olha a dispensa em cada prova, antes de perguntar a `witness`, que pode responder que falta ler algo.
- `profile.py` toma emprestados de `authorization.py` os nomes que recusa: a recusa fica, com outra mensagem.
- Três gates usam o que sai: `surface-1` na wheel, `Compatibility` e o laço do OPA. O destino de cada um está nas D-CE-12 a D-CE-14.
- Os documentos da SEP-0005 conferidos por teste mudam junto com as capacidades.
- Os contratos gravados e as regras CLIPS que os avaliam ficam.
- Um teste de operação antiga monta o journal como a 1.3.0 o gravou. O escritor antigo pode viver nos testes, e nunca no pacote.
- `sawe` não pode ganhar palavra de domínio: `test_packaging` recusa.

**Limites:** nenhum worker real, nenhuma escrita no GitHub fora da sua PR, nada em `~/.config/sawe` ou `~/.local/state/sawe`. Se a realidade diferir da especificação, pare e relate.

**No relatório da PR:** cada CE com o teste que falha sem ele; cada mutação do §6 com o teste que ela derruba; o destino de cada módulo de teste; as decisões D-CE que o merge ratifica; linhas a mais e a menos; o que não foi provado.
