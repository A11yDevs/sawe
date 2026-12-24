# SAWE 1.1.0: menos interrupções no fluxo com agentes

**Data:** 23/12/2026. **Autor:** agente Arquiteto. **Destinatários:** agente Developer (implementação) e mantenedor (decisões, teste no Mac, merge).

**Base:** `v1.0.0` = `main@d7694f2`. **Protótipo:** [`prototipo.patch`](prototipo.patch), nesta pasta, sobre essa base.

**Fora desta versão:** a V1-05b (#103), que segue aberta e independente.

## 1. O que muda para quem usa

| Hoje | Na 1.1.0 |
| --- | --- |
| Chamado de um terminal dentro de uma worktree do Orca, o SAWE recusa o despacho | Despacha; se ainda assim o Orca listar um Run só, a recusa diz isso |
| Dois `sim` por parecer: despachar e publicar | Um `sim` por parecer, que vale para os dois |
| As permissões do agente ficam num kit fora do SAWE | O perfil declara o que cada finalidade pode; o `sim` do despacho autoriza isso; o resto é recusado sem perguntar |

O Developer (implementação e correção) já tem um `sim` só, porque ele mesmo publica o relatório. Contagem no piloto: na PR 338, 5 autorizações passariam a 3; na PR 341, 7 passariam a 4.

## 2. O que foi verificado

**Correção de uma afirmação anterior.** Foi dito ao mantenedor que juntar as duas autorizações exigiria mudar o SAWE. Não exige: desde a `v0.8.0`, uma autorização escopada (`grant_mode: "scoped"`) com `capabilities: ["dispatch_reviewer", "publish_review"]` despacha e publica. O teste `test_T4_one_scoped_grant_dispatches_and_publishes_the_reviewer_and_the_architect` prova. Os dois `sim` vieram do kit do piloto, que usa autorizações exatas, de uso único e de até 60 minutos. O que falta na 1.1 é tornar isso estreito, durável o bastante e pronto para usar.

**Por que o Orca lista um Run só.** O Orca 1.4.319 descobre quem chama por quatro caminhos: sessão injetada, `ORCA_TERMINAL_HANDLE`, pasta ou worktree, e, na falta deles, o único terminal vivo. A `resolveWorkerListRunScope` do próprio Orca, executada com o runtime simulado, respondeu:

| Situação da chamada | Resposta |
| --- | --- |
| Dentro da worktree, sem nenhuma `ORCA_*` | um Run |
| Em `/`, com dois ou mais terminais vivos | todos |
| Em `/`, com **um só** terminal vivo, ligado a um Run | **um Run** |
| Em `/`, com `ORCA_TERMINAL_HANDLE` ou `ORCA_WORKTREE_ID` | um Run |
| Em `/` ou na worktree, com `ORCA_STRUCTURED_SESSION=1` | todos |

Duas consequências:
- A correção proposta logo depois do piloto (só trocar a pasta) falha quando há um terminal só.
- Tirar **todas** as `ORCA_*`, como o kit faz, é inseguro. Algumas dizem **qual** Orca responde (`ORCA_USER_DATA_PATH`, `ORCA_ENVIRONMENT`, `ORCA_PAIRING_CODE`, `ORCA_REMOTE_PAIRING`, `ORCA_RUNTIME_SOURCE_*`). Sem elas, outro Orca poderia responder "todos" sobre os workers dele.

**Permissões.**
- O `worker-start` do Orca não aceita permissões, e o recibo não informa o modo (Auto, Yolo etc.). O SAWE não pode verificar esse modo nem afirmar que o verificou.
- O agy consulta um hook antes de cada ferramenta ([documentação](https://antigravity.google/docs/hooks?tab=cli)). `auto_approve` evita a pergunta, `deny` bloqueia, `allow` segue o fluxo normal. **Se o hook falha, o agy segue o fluxo normal**, sem bloquear.
- O kit do piloto já usou esse caminho com o agy 1.6.2 nos pareceres das PRs 338 e 341, com recusa sem pergunta, e os agentes terminaram.
- Uma falha real a não repetir: na PR 338, o validador do relatório não estava liberado e o worker terminou sem entregá-lo.

**Protótipo** (Linux, Python 3.13, OPA 1.23.3; a CI fixa 1.23.2): a suíte inteira deu 3176 passed, 52 skipped. Depois dela, o protótipo ganhou uma linha no hook e três casos de teste, e só os testes dele foram repetidos (13 passed). Sete mutações foram pegas. O hook como processo leva de 57 a 74 ms, com journals de 0 a 29 MB.

**Não foi verificado:** nada rodou contra um Orca, um agy ou um OpenCode reais nesta etapa. Isso fica para o §8.

## 3. Entregas

| PR | Conteúdo | No protótipo |
| --- | --- | --- |
| **A** | Lista de workers de qualquer lugar | Completo |
| **B** | Um `sim` por parecer | Regra completa; falta o comando que cria a autorização |
| **C** | Permissões por finalidade, com agy | Regra, hook e juiz; faltam comandos e grupos |
| **D** | Permissões do Developer no OpenCode | Nada; a fonte é [`permissoes-kit.py`](permissoes-kit.py), do kit do piloto |

A e B são independentes. C vem depois de B, e D depois de C. Cada PR é útil sozinha. A preparação da release (versão, notas) é uma PR à parte, com outro prompt.

## 4. PR A: a lista de workers

| ID | Exigido |
| --- | --- |
| A-01 | `worker-list` roda em `/`, sem as variáveis que identificam **quem chama**: `ORCA_AGENT_SESSION_ID`, `ORCA_AGENT_SESSION_SPAWN_TOKEN`, `ORCA_TERMINAL_HANDLE`, `ORCA_PANE_KEY`, `ORCA_TAB_ID`, `ORCA_WORKTREE_ID`, `ORCA_WORKSPACE_ID`, `ORCA_CLI_CWD` |
| A-02 | Qualquer outra `ORCA_*` é mantida |
| A-03 | Se a resposta não é `scope.source == "all"`, tenta uma segunda vez com `ORCA_STRUCTURED_SESSION=1` |
| A-04 | As páginas seguintes são lidas do mesmo modo que a primeira |
| A-05 | `scope.source == "all"` continua obrigatório. Sem ele, levanta `OrcaScope`, subclasse de `OrcaError`, e nada é despachado |
| A-06 | Todos os outros comandos do Orca, inclusive `worker-start`, mantêm a pasta e o ambiente de quem chamou |
| A-07 | Executável com caminho relativo vira absoluto antes da troca de pasta |
| A-08 | Fato novo `inventory_of_all_runs`; é falso só quando houve `OrcaScope`. A política soma a razão `ORCA_ONE_RUN_ONLY` às atuais, sem substituir `ORCA_UNAVAILABLE` |

| Primeira leitura | Segunda leitura | Resultado |
| --- | --- | --- |
| todos | não é feita | segue |
| um Run | todos | segue |
| um Run | um Run | recusa com `ORCA_ONE_RUN_ONLY` |
| Orca não responde | não é feita | recusa com `ORCA_UNAVAILABLE`, sem a razão nova |

`ORCA_STRUCTURED_SESSION` é um detalhe interno do Orca. Por isso ela é a segunda tentativa, e A-05 continua decidindo: se uma versão futura mudar, o pior caso é a recusa de hoje.

## 5. PR B: um `sim` por parecer

| ID | Exigido |
| --- | --- |
| B-01 | A autorização escopada aceita `purposes`, uma lista de finalidades. No despacho, a finalidade pedida tem de estar nela |
| B-02 | Na publicação, com `purposes`, a operação tem de ser de uma dessas finalidades **e** ter sido despachada com o mesmo `authority_id` |
| B-03 | Sem `purposes`, tudo decide como na 1.0.0 |
| B-04 | `purposes` que não seja lista, ou lista vazia, não autoriza nada |
| B-05 | Comando novo `python -m sawe_orca.grants review`: mostra PR, HEAD, base, finalidade, agente, modelo e validade, e só grava depois que a pessoa digita `AUTORIZO` num terminal. Sem terminal, recusa. O `authority_id` é único por autorização; o arquivo é novo, com modo `0600`, e nunca sobrescreve outro |
| B-06 | Validade padrão de 4 horas, máxima de 8 |
| B-07 | O arquivo é mantido até a publicação ou o vencimento. O host não o apaga depois do despacho |
| B-08 | Implementação, correção e `abandon_operation` continuam só com autorização exata |

**Situações:**

| Situação ao publicar | Resultado |
| --- | --- |
| Parecer válido, mesmo HEAD, dentro da validade | publica, sem novo `sim` |
| Autorização vencida | recusa; a pessoa pode criar uma autorização exata de publicação, como hoje |
| HEAD ou base mudou | recusa; o parecer é de outra revisão |
| Tipo de relatório errado ou relatório inválido | recusa |
| Operação despachada com outra autorização | recusa |
| Já publicado | recusa, como hoje (`ALREADY_CALLED`) |

**O que se perde:** o parecer vai para a PR sem que o mantenedor leia o texto antes. O que continua protegendo é a validação do relatório, a revisão exata e o fato de ser só um `COMMENT`: nunca aprovação nem merge. Quem quiser ler antes usa uma autorização só com a capacidade de despacho.

**Limites a documentar:** o `sim` escopado cobre também uma nova tentativa explícita (`--supersedes`) do mesmo trabalho. Digitar `AUTORIZO` não é barreira contra um processo do mesmo usuário.

## 6. PR C: permissões por finalidade

### 6.1 Declaração no perfil

```json
"operations": {
  "permission_sets": {
    "parecer-tecnico": {
      "schema": "sawe.permissions@1",
      "other": "deny",
      "hours": 8,
      "groups": ["inspect", "test", "setup", "deliver"],
      "read": ["~/.agents/skills", "~/.config/coding-agents/protocols"],
      "write": ["parecer-tecnico.md", ".sawe-scratch"],
      "run": [["python3", "~/.config/coding-agents/protocols/validate_report.py", "parecer-tecnico.md"]],
      "must": ["git diff origin/develop...HEAD", "python3 ~/.config/coding-agents/protocols/validate_report.py parecer-tecnico.md"]
    }
  },
  "purposes": {"technical_review": {"permissions": "parecer-tecnico"}}
}
```

| Campo | Sentido |
| --- | --- |
| `other` | O resto: `deny` (recusa com motivo, sem perguntar) ou `ask` |
| `hours` | Até quando vale a partir da reserva; máximo e padrão 8 |
| `groups` | Grupos fixos no código. `inspect`: leitura, git e GitHub só de leitura. `test`: pytest, ruff e mypy sem alterar arquivos. `setup`: preparar o ambiente. `deliver`: avisar o fim ao Orca, perguntar e atualizar a própria tarefa. `commit` e `publish` são da PR D |
| `read`, `write` | Caminhos além da leitura da worktree; `write` é a única escrita |
| `run` | Comandos exatos, palavra por palavra |
| `must` | Comandos que o conjunto tem de liberar; se um for recusado, o conjunto não é aplicado |

Mudar o que um grupo libera exige `sawe.permissions@2`, porque o digest autorizado cobre o nome do grupo e não o conteúdo dele.

### 6.2 Requisitos

| ID | Exigido |
| --- | --- |
| C-01 | Sem `permission_sets`, nada muda: mesmos digests, mesma chave, mesma decisão |
| C-02 | Com conjunto, a referência `{name, sha256}` entra no material da autorização exata. Na escopada, tem de estar na lista `permissions` |
| C-03 | O conjunto autorizado é gravado na expectativa da operação. Mudar o perfil depois não muda o que o agente em curso pode fazer |
| C-04 | Agente sem adaptador: despacha como hoje, e a observação diz que as permissões são as do próprio agente. Nunca afirma cobertura |
| C-05 | Conjunto inválido, campo desconhecido ou grupo que o adaptador não oferece: erro antes de qualquer despacho |
| C-06 | Fato `permissions_applied`, verdadeiro sem conjunto. Falso soma a razão `PERMISSIONS_NOT_APPLIED` |
| C-07 | A mesma verificação se repete logo antes do início (`_recheck`), para valer também com uma política da 1.0.0 |
| C-08 | Comandos explícitos no host piloto: `worker permissions show`, `apply`, `check`, `log`, `remove`. O despacho só confere; observar não grava nada |
| C-09 | `apply` recusa um `.agents/hooks.json` que não seja do SAWE ou que esteja versionado; acrescenta o arquivo ao `info/exclude`; roda `must`; e testa o próprio comando gravado |
| C-10 | O registro de pedidos e recusas fica na pasta de estado, fora da worktree, com modo `0600`. Guarda ferramenta, comando ou caminho cortado em 300 caracteres e motivo; nunca o conteúdo de um arquivo |
| C-11 | O hook abre o journal só para leitura e nunca muda uma operação |
| C-12 | O hook não segue o fluxo normal em silêncio por erro próprio: responde `force_ask` |

### 6.3 O que o hook responde

Ele procura as operações `intended` ou `submitted` cuja expectativa nomeia esta worktree. `intended` conta porque o agente pode pedir a primeira ferramenta antes de o recibo ser gravado.

| Situação | Resposta ao agy |
| --- | --- |
| Uma operação, com conjunto, no prazo, pedido liberado | `auto_approve` |
| A mesma, pedido não liberado, `other: deny` | `deny`, com o motivo |
| A mesma, `other: ask` | `ask` |
| Nenhuma operação aberta, ou já terminada | `allow` (fluxo normal do agy) |
| Duas ou mais operações na mesma worktree | `allow` |
| Operação sem conjunto | `allow` |
| Prazo vencido | `allow` |
| Journal ausente ou ilegível | `allow` |
| Entrada inválida ou erro interno | `force_ask` |

`allow` aqui **não aprova nada**: o agy decide e pergunta como faria sem o SAWE.

O juiz separa a linha de comando e recusa o que não dá para saber sem executar: substituição, variáveis desconhecidas, redirecionamento para fora de `write`. A pasta de artefatos do próprio agy (`artifactDirectoryPath`) é liberada para escrita.

### 6.4 Limites que a documentação tem de dizer

- Não é um sandbox: o código dos testes roda com o usuário da pessoa.
- Uma sessão pessoal do agy aberta na mesma worktree, durante a operação, recebe as mesmas permissões.
- Se o hook não rodar (arquivo apagado, tempo esgotado), o agy volta ao fluxo normal, e no modo Yolo isso significa aprovar.
- Regras explícitas do agy continuam valendo por cima.
- O SAWE não sabe em que modo o agente foi iniciado.
- Entre o fim real do worker e o `track`, o conjunto ainda responde, até o prazo.

## 7. PR D: o Developer no OpenCode

O OpenCode não tem consulta por hook neste fluxo: as regras são um arquivo fixo na worktree.

| ID | Exigido |
| --- | --- |
| D-01 | O adaptador gera `.opencode/opencode.json` a partir do conjunto, com as listas de `permissoes-kit.py` como ponto de partida |
| D-02 | `commit`: adicionar e gravar commits na branch atual. `publish`: só `git push origin HEAD` (com ou sem `-u`), `gh pr create --base <base do perfil>` e `gh pr comment` com `--body-file` |
| D-03 | Nunca, mesmo com `publish`: push forçado, push para `main` ou `develop`, merge, review, fechar PR, escrever em issue, release, workflow, trocar de branch, mudar configuração do git |
| D-04 | `apply` recusa arquivo versionado ou alheio, e só termina bem se `opencode debug agents` mostrar as regras em uso |
| D-05 | As regras não vencem sozinhas. `check` avisa quando a operação terminou e o arquivo ficou; `remove` o apaga |
| D-06 | Leituras por comando, como `cat`, alcançam arquivos fora da worktree. A documentação diz isso |

Claude Code fica fora: o fluxo atual não o usa para escrever nem para dar parecer, e gravar `.claude/settings.json` numa worktree pode conflitar com um arquivo versionado.

## 8. Testes e gates

**Automáticos (cada PR):**

```
SAWE_REQUIRE_OPA=1 python -m pytest -q
opa check --strict tests/fixtures/domains/orca-pilot/policies
opa test tests/fixtures/domains/orca-pilot/policies
git diff --check
```

Nenhum teste inicia worker real nem acessa a rede. Os testes do protótipo (`tests/test_v110_prototype.py`) devem ser distribuídos por assunto e renomeados. **O GitHub Actions em macOS não é gate nem prioridade:** nenhum job novo nessa plataforma.

**Mutações, cada uma pega por um teste.** As sete primeiras já foram pegas no protótipo:

| # | Mutação |
| --- | --- |
| 1 | Sem a segunda tentativa do A-03 |
| 2 | `ORCA_TERMINAL_HANDLE` mantida |
| 3 | Todas as `ORCA_*` removidas |
| 4 | Publicar sem conferir o `authority_id` |
| 5 | Hook responde com duas operações |
| 6 | Hook ignora o prazo |
| 7 | Referência do conjunto fora do material autorizado |
| 8 | `_recheck` sem a verificação de permissões |
| 9 | Hook responde `allow` em erro interno |
| 10 | `apply` ignora uma recusa em `must` |

**Na máquina do mantenedor, antes da release.** O Arquiteto prepara o roteiro e um pacote de comandos quando as PRs estiverem integradas:

| ID | Teste | Passa se |
| --- | --- | --- |
| M1 | Observar um despacho de dentro de uma worktree, com um terminal só e com vários | a lista é de todos |
| M2 | Um parecer real de ponta a ponta | um `sim`, nenhuma pergunta do agy, parecer publicado |
| M3 | No M2, um comando fora do conjunto | é recusado, aparece em `log`, e o agente termina |
| M4 | Uma implementação ou correção real no OpenCode | um `sim`, nenhuma pergunta, relatório entregue |

M2 a M4 podem usar trabalho normal do projeto. A lista de recusas do piloto, que está só na máquina do mantenedor, ajuda a ajustar os conjuntos, mas não bloqueia nada.

## 9. Compatibilidade

| Item | Efeito |
| --- | --- |
| Journal | `user_version=1` sem mudança; a expectativa ganha a chave `permissions` |
| Autorizações e perfis atuais | decidem igual; digests iguais |
| Política antiga do host | continua funcionando; mostra só as razões antigas. Para ver as novas, copie o `guard.rego` |
| Voltar à 1.0.0 | ela **ignora** `purposes` e `permissions` numa autorização escopada, que passa a valer para qualquer finalidade coberta pelas capacidades (conferido no código da 1.0.0). Apague as autorizações abertas antes de voltar |
| Superfície pública | só acréscimos, todos experimentais. `surface-1.json` e `public-surface.md` ganham os comandos novos na parte experimental |

Documentos a atualizar em cada PR: `current.md` (inventário Q03, autorização escopada, permissões), `public-surface.md`, `README.md` onde citar o comportamento e, na preparação da release, `docs/releases/1.1.0.md`.

## 10. Decisões do mantenedor

Aprovar esta especificação aprova as recomendações. Para mudar uma, basta citar o número.

| ID | Pergunta | Recomendação | Motivo |
| --- | --- | --- | --- |
| D-110-1 | Um `sim` publica o parecer sem leitura prévia? | Sim | Era o segundo `sim` questionado no piloto; ler antes continua possível |
| D-110-2 | Por quanto tempo vale? | 4 horas, máximo 8 | O parecer precisa caber na validade; 60 minutos é apertado |
| D-110-3 | O que fazer com pedido fora da lista? | Recusar com motivo | No piloto os agentes seguiram sem o que foi recusado e terminaram; perguntar traz a interrupção de volta |
| D-110-4 | Se a permissão não estiver aplicada, despachar? | Não | Senão o agente trabalha sem o que foi autorizado, e pergunta |
| D-110-5 | Quais agentes entram? | agy e OpenCode | São os do fluxo atual |
