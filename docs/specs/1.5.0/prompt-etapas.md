# Prompt para o agente Developer: 1.5.0, P3-c

Você é o Developer do SAWE. Faça **uma PR**, com a [especificação da P3-c](especificacao-etapas.md), e nada além. **Título:** `feat: workflow.context tells the stages to who asks for them`. Parta da `main` com a P1-b ([#209](https://github.com/A11yDevs/sawe/pull/209)): as duas mudam o arquivo da superfície.

**Leia antes:** `AGENTS.md`; a especificação, que vale mais que este prompt; `evaluate` em `src/sawe/transitions.py`; `assemble` e `compact` em `src/sawe/context.py`; `reconstruct` em `src/sawe_dev/observation.py`; `context` no exemplo documental. O [protótipo](prototipo-etapas.patch) mostra um caminho que funciona. Ele é descartável e não tem testes; a especificação vale mais.

**Pontos em que é fácil errar:**

- A avaliação é uma só, e guarda a origem de cada impedimento. Se você descobrir a origem depois, pelo nome, um fato e uma razão homônimos se confundem.
- `OVERLAP_UNKNOWN` é "não se sabe". `NOT_ACCEPTED` e uma operação em andamento barram. O núcleo não conhece os códigos do domínio: é o domínio que diz quais são só dúvida.
- `report` e `missing` respondem perguntas diferentes, e um não se calcula do outro.
- "Não achei" só é `none`, e "só achei de outra revisão" só é `other`, se tudo foi lido. Uma PR mesclada responde mesmo com publicações não lidas, e é ali que isso aparece.
- `compact` mede o tamanho. `stages` sai antes da medida e volta depois; senão, pedi-lo tira outras coisas.
- `null`, lista vazia e campo ausente são três respostas: a tabela do §2.1 vale caso a caso. HEAD ou base desconhecidos dão `stages: null` inteiro, e não `actions: null`.
- Reconciliação não é desconhecimento de classe: não apaga `missing`.
- Por nome, `now.detail`, `now.unread` e um motivo que não é código conhecido não saem. Confira a resposta pela consulta, e não pelo runtime.
- Pedir os fatos da avaliação não pode trazer outros campos novos para a resposta.

**Mutações, cada uma derruba um teste:** desconhecido vira `false`; contrário vira `null`; `OVERLAP_UNKNOWN` barra; origem do impedimento deduzida do nome; relato de outro HEAD como `current`; `none` ou `other` com publicações não lidas; `missing` calculado de `report`; `missing` apagado na reconciliação; ações em um trabalho acabado; `null` no lugar de ausente; um `detail.stages` de terceiro tomado por etapas; etapas fora da forma derrubando a resposta; `stages` contado no tamanho; `stages` em quem não pediu; `stages` com o próximo passo retido; lista vazia no lugar de `null`; importar `sawe_dev` no exemplo; uma chamada a mais ao GitHub; a ordem das ações trocada.

**Limites:** nada em `~/.config/sawe` ou `~/.local/state/sawe`, nenhum worker real, e nenhuma mudança no painel, no CTK, nas políticas, nos perfis ou em `docs/specs/1.4.0`. Sem capacidade nova e sem dependência nova. Se a realidade diferir da especificação, pare e relate.

**No relatório da PR:** o teste de cada ET e de cada mutação; uma resposta de cada domínio, com dados fictícios; os tamanhos e os tempos da ET-13; os goldens que mudaram e por quê; que o merge ratifica as D-ET-1 a D-ET-15; linhas a mais e a menos; o que não foi provado.
