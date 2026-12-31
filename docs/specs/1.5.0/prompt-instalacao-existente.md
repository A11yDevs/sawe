# Prompt para o agente Developer: 1.5.0, P3-b

Você é o Developer do SAWE. Faça **uma PR**, com o que a [especificação da P3-b](especificacao-instalacao-existente.md) pede, e nada além. **Título:** `feat: sawe-setup brings planning to who already has SAWE`.

**Antes de começar, confira** que o mantenedor autorizou o código da P3-b, e se a 1.4.0 já foi publicada. Se não foi, a PR fica em **rascunho** e ninguém a mescla.

**De onde partir:** de `main`, se a [#202](https://github.com/A11yDevs/sawe/pull/202) já foi mesclada. Se não, do ramo dela, e a sua PR aponta para ele. Não envie nada para os ramos da #201 e da #202.

**Leia antes, nesta ordem:** `AGENTS.md`; a especificação, que vale mais que este prompt; as D-IN da [E2-e](../1.4.0/especificacao-pacote.md); `src/sawe_orca/setup.py` e `tests/test_setup.py`; `_policy` e `Gate.ask` em `src/sawe/mediation.py`; `integration/SKILL.md`.

**Ordem sugerida, com a suíte verde em cada commit:**

1. O arquivo de versões da política, com o teste da mutação 9, e a troca da D-IE-1.
2. `--planning`: os acréscimos e a experiência na cópia.
3. Os perfis e a skill.
4. README, `current.md`, `plano.md` e o índice das especificações.

**Pontos em que é fácil errar:**

- A política da pessoa é dela. Na dúvida, não troque.
- `_apply` resolve os links antes de escrever. Isso serve aos perfis, e não aos arquivos do domínio (D-IE-10).
- O que se confere depois da pergunta é o que foi lido para decidir (D-IE-12). Um retrato tirado depois de decidir deixaria passar uma mudança. O teste muda os arquivos de dentro do `ask`.
- Pergunte à política pelo OPA, com os mesmos fatos que `Gate.ask` monta. Não procure o nome no texto do Rego.
- Falta de `opa` não é aceitação. Sem `--planning`, também não é motivo para parar.
- `_tried` já experimenta em uma cópia. Use a mesma, sem criar outra.
- O perfil inicial é igual ao de `integration/profiles`, sem `variants`: o teste da IN-02 compara.
- Um perfil convertido da 1.3.0 já recebe os consumidores do perfil inicial. Sem `--planning`, eles não podem trazer consultas que a política recuse nem um `planner` sem catálogo.
- Texto para a pessoa em português, uma frase por mudança. A skill e o código, em inglês.
- Não copie o protótipo sem ler o fim do §1 da especificação.

**Limites:** nenhum worker real, nenhuma escrita no GitHub fora da sua PR, e **nada em `~/.config/sawe` ou `~/.local/state/sawe`**, nem para experimentar. Não mude o painel, o CTK, `install.sh` ou `docs/specs/1.4.0`. Se a realidade diferir da especificação, pare e relate.

**No relatório da PR:** cada IE com o teste que falha sem ele; as catorze mutações com o teste que cada uma derruba; as decisões D-IE que o merge ratifica; o que o `sawe-setup --planning --dry-run` diz sobre uma instalação da 1.4.0, com caminhos trocados; linhas a mais e a menos; o que não foi provado.
