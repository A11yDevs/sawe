# Prompt para o agente Developer: 1.5.0, P3-c

Você é o Developer do SAWE. Faça **uma PR**, com a [especificação da P3-c](especificacao-etapas.md), e nada além. **Título:** `feat: workflow.context tells the stages to who asks for them`. Comece depois de a P1-b ([#209](https://github.com/A11yDevs/sawe/pull/209)) estar em `main`: as duas mudam o arquivo da superfície.

**Leia antes:** `AGENTS.md`; a especificação, que vale mais que este prompt; `evaluate` em `src/sawe/transitions.py`; `assemble` e `compact` em `src/sawe/context.py`; `reconstruct` em `src/sawe_dev/observation.py`; `context` no exemplo documental. O [protótipo](prototipo-etapas.patch) mostra um caminho que funciona. Ele é descartável e não tem testes.

**Pontos em que é fácil errar:**

- A avaliação é uma só. Se você escrever outra regra para dizer o que é admitido, a resposta vai divergir de `next`.
- `OVERLAP_UNKNOWN` é "não se sabe". `NOT_ACCEPTED` e uma operação em andamento barram. O núcleo não conhece os códigos do domínio: é o domínio que diz quais são só dúvida.
- `report` e `missing` respondem perguntas diferentes, e um não se calcula do outro.
- "Não achei" só é `none` se tudo foi lido. Uma PR mesclada responde mesmo com publicações não lidas, e é ali que isso aparece.
- `compact` mede o tamanho. `stages` sai antes da medida e volta depois; senão, pedi-lo tira outras coisas.
- `null`, lista vazia e campo ausente são três respostas (D-ET-3, D-ET-11 e D-ET-13).
- Pedir os fatos da avaliação não pode trazer outros campos novos para a resposta.

**Mutações, cada uma derruba um teste:** desconhecido vira `false`; contrário vira `null`; `OVERLAP_UNKNOWN` barra; relato de outro HEAD como `current`; `none` com publicações não lidas; `missing` calculado de `report`; `stages` contado no tamanho; `stages` em quem não pediu; `stages` com o próximo passo retido; lista vazia no lugar de `null`; importar `sawe_dev` no exemplo; uma chamada a mais ao GitHub; a ordem das ações trocada.

**Limites:** nada em `~/.config/sawe` ou `~/.local/state/sawe`, nenhum worker real, e nenhuma mudança no painel, no CTK, nas políticas, nos perfis ou em `docs/specs/1.4.0`. Sem capacidade nova e sem dependência nova. Se a realidade diferir da especificação, pare e relate.

**No relatório da PR:** o teste de cada ET e de cada mutação; uma resposta de cada domínio, com dados fictícios; os tamanhos com e sem `stages`; os goldens que mudaram e por quê; que o merge ratifica as D-ET-1 a D-ET-14; linhas a mais e a menos; o que não foi provado.
