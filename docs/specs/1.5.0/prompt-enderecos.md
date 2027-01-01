# Prompt para o agente Developer: 1.5.0, P4-a

Você é o Developer do SAWE. Faça **uma PR**, com a **P4-a** da [especificação da P4](especificacao-painel-fluxo.md), e nada além. **Título:** `feat: workflow.context tells where the issue and the PR are`. Parta da P3-c aprovada, em `main` ou no ramo dela ([pilha](plano.md#21-a-pilha)): as duas mexem nos mesmos arquivos.

**Entra:** a D-P4-12 e a P4-15. `work.issue.url` e `work.pr.url` em `workflow.context@1`, opcionais, com o que o GitHub respondeu. O da PR já está em `work.pr.detail`, que não sai por nome.

**Pontos em que é fácil errar:** a leitura já traz os dois, e não há chamada nova; uma resposta sobre outro repositório, PR ou issue não serve, e o endereço dela não sai; ausente é "não informado", e não texto vazio; o campo não conta no alvo de tamanho da resposta reduzida, e a regra do núcleo que o diz não conhece palavra de domínio.

**Mutações, cada uma derruba um teste:** endereço de outro repositório; endereço montado a partir do alvo; campo vazio em vez de ausente; endereço contado no tamanho; issue recusada inteira por causa do endereço; uma chamada a mais.

**Limites:** nada em `~/.config/sawe` ou `~/.local/state/sawe`, e nenhuma mudança no painel, no CTK, nos perfis ou em `docs/specs/1.4.0`. Se a realidade diferir da especificação, pare e relate.

**No relatório da PR:** os testes e as mutações; o tamanho de antes e de depois em cada caso do contexto; os goldens que mudaram e por quê; que o merge ratifica a D-P4-12; o que não foi provado.
