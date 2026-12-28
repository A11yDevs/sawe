# SEP-0004, lote E3b: o papel no perfil, o comando e as regras do host

**Data:** 27/12/2026. **Destinatários:** mantenedor (decisões e merge) e agente Developer.

**Base:** `main@c77463a`, merge da [#147](https://github.com/A11yDevs/sawe/pull/147). **Origem:** [especificação da SEP-0004](especificacao.md), §§ 6 a 8, e o que o [E3a](especificacao-e3a.md) deixou fora. **Protótipo:** [`prototipo-e3b.patch`](prototipo-e3b.patch), sobre essa base; descartável. **Prompt:** [`prompt-e3b.md`](prompt-e3b.md).

## 1. O que o lote entrega

O E3a fez a entrada mediada, que só um host chama em código. Este lote a põe em uso:

- o perfil diz que ações o papel tem;
- `sawe-role` é instalado junto do `sawe`;
- no OpenCode, o SAWE gera as regras que liberam essa entrada sem perguntas e fecham o resto do `sawe`, o que grava no Orca e no `gh`;
- a entrada passa a ver qual agente está pedindo, quando o OpenCode diz.

Com ele, o código da [#120](https://github.com/A11yDevs/sawe/issues/120) fica completo. A issue só fecha depois do piloto do §9.

## 2. Decisões

Ratificadas em 27/12/2026, no merge da [#148](https://github.com/A11yDevs/sawe/pull/148). O merge da [#149](https://github.com/A11yDevs/sawe/pull/149) ratificou as cinco diferenças que a implementação teve em relação a este texto, descritas nela.

| ID | Decisão | Por quê |
| --- | --- | --- |
| **D-E3B-1** | O campo é `config.operations.roles.<papel>.actions`: uma lista com os nomes das ações da entrada. Ação sensível, desconhecida ou repetida, ou lista vazia, é erro do perfil. Um papel sem `actions` não coordena | É o lugar previsto na SEP (CO-02), ao lado dos papéis que já existem. A lista só restringe |
| **D-E3B-2** | O argumento `roles` de `sawe.role.main` sai. A única fonte é o perfil. Substitui a D-E3A-2 | Duas fontes para a mesma decisão podem discordar. A entrada não é pública, e nenhum host instalado a chama |
| **D-E3B-3** | `sawe-role` é instalado com o pacote e usa a pasta de configuração e a de estado padrão do `sawe`, sem opção para mudá-las. Entra como **experimental** na [superfície pública](../../architecture/public-surface.md) | Uma promessa de estabilidade antes do piloto prenderia nomes e respostas |
| **D-E3B-4** | Quem pede é lido da sessão do OpenCode que `OPENCODE_SESSION_ID` nomeia: o agente da última mensagem gerada, inclusive a que ainda não terminou, comparado com `profiles` do papel. Só nos registros. Sem a variável, sem leitura ou sem `profiles`, é desconhecido | É a leitura que faltava para a D-SEP4-9. É observação, e não prova: um processo pode mudar a variável |
| **D-E3B-5** | Uma extensão dá classe aos seus comandos em `role_actions`, só como consulta ou sensível. Não muda uma ação do núcleo. `sawe-role` traz as consultas de `worker permissions` | Resolve a D-E3A-8. Um registro local de extensão não teria máquina nem revisão |
| **D-E3B-6** | `operations.roles.<papel>.permissions` nomeia um conjunto. O conjunto de um papel que coordena só pode ter o grupo `inspect`, com `read`, `run` e `must`. **É mais estrito que a C-09** | `test` e `setup` rodam código que nenhuma regra vê, e `deliver` libera `orca orchestration check`, que consome mensagens |
| **D-E3B-7** | As regras negam `sawe`, `orca` e `gh` e abrem só a entrada, com o papel e o perfil escritos, as leituras do §5 e as do grupo `inspect`. Também negam lançar subagentes | No OpenCode, um subagente usa as próprias permissões, e não as de quem o lançou |
| **D-E3B-8** | O adaptador diz que restrições expressa. Se faltar uma, a resposta é `not_supported`, com o que falta, e nada é gerado. O agy não expressa nenhuma: o hook dele responde por uma operação, e um papel não tem operação | CO-02 |
| **D-E3B-9** | `coordinator-sawe.json` continua no pacote, sem mudança. Os perfis de `integration/` também não mudam: a documentação traz o exemplo | C-11. O nome do agente que coordena é da máquina de quem usa |

**Consequência da D-E3B-7.** Com as regras aplicadas, o agente que coordena não roda mais `sawe status`, e sim `sawe-role --role coordinator --profile NOME status`. `integration/SKILL.md` precisa dizer isso.

## 3. O que foi conferido

| Pergunta | Resultado | Como |
| --- | --- | --- |
| Um perfil com `actions` muda alguma saída de hoje? | Não. Com o campo no perfil do exemplo documental, a suíte só falhou em 18 testes da própria entrada, que passavam `roles`, não tinham o papel no perfil ou negam que o comando exista | Protótipo, 5.468 passam |
| Com o papel no perfil, a entrada de software continua? | Sim: os testes de `test_role_software.py` passam | Protótipo |
| As regras geradas negam tudo o que o arquivo de hoje nega? | Sim, com `other` em `ask` e em `deny`, e também a lista `MAY_NOT` de `tests/test_authority.py` | Protótipo, com o casamento de regras do SAWE |
| O tamanho das regras | 1.068 regras, 74 kB. Quase todas são do grupo `inspect`, que já existe | Protótipo |
| O OpenCode diz ao comando qual é a sessão? | Sim. Na 2.6.7, a do piloto, o shell recebe `OPENCODE_SESSION_ID`. Não há variável com o nome do agente | Leitura do pacote publicado, sem executá-lo |
| Uma aprovação salva ("sempre") vence uma negação? | Não | [Documentação do OpenCode](https://opencode.ai/docs/permissions.md) |
| O log de permissões respeita o perfil do pedido? | **Não.** `worker permissions log` mostra as linhas de todos os perfis. Daí a E3B-08 | Protótipo |
| Negar um programa por caminho fecha leituras? | Só se a negação vier depois do grupo `inspect`: `ls src/sawe` e `cat src/sawe_orca/cli.py` ficavam negados. Escrita antes dele, nega `/usr/local/bin/orca …` e deixa essas leituras abertas | Protótipo |
| Um `profiles` escrito como texto é notado hoje? | **Não.** `"coord" in "coordinator"` é verdadeiro, e outro agente passaria por `expected`. Daí a conferência na E3B-01 | Revisão da [#148](https://github.com/A11yDevs/sawe/pull/148) |
| A borda da revisão da [#145](https://github.com/A11yDevs/sawe/pull/145) existe? | **Sim.** Uma operação sem `worktree` ou sem `started_at` faz o log inteiro terminar em `KeyError`. Daí a E3B-09 | Reproduzido |

**Não provado:** nada rodou em um OpenCode ou Orca real. Não se sabe quanto `opencode session export` demora, nem se ele já mostra a mensagem em andamento quando é chamado de dentro da própria sessão. **Respondido em 28/12/2026, no piloto da `1.2.0rc2`: não mostra.** A leitura passou a ser `opencode api get /api/session/ID/message` ([§17 da qualificação](../1.2.0/qualificacao-operacional.md#17-a-120rc3)).

## 4. O perfil

```json
"operations": {
  "roles": {
    "coordinator": {
      "profiles": ["NOME-DO-AGENTE-NO-OPENCODE"],
      "actions": ["status", "context", "next", "operation show", "operation register", "operation track", "worker permissions log"],
      "permissions": "coordenacao"
    }
  },
  "permission_sets": {
    "coordenacao": {"schema": "sawe.permissions@1", "other": "ask", "groups": ["inspect"]}
  }
}
```

`profiles` e `permissions` são opcionais. Sem `profiles`, quem pede é sempre desconhecido, e não há regras a gerar. Quando está presente, é uma lista não vazia de textos não vazios. Com mais de um nome, as regras são do primeiro, como já é numa finalidade. Um papel com `actions` não pode ser o de uma finalidade de despacho.

**O caminho de um pedido** continua o do [§5 do E3a](especificacao-e3a.md#5-o-caminho-de-um-pedido). O perfil é lido entre os passos 3 e 4. Por isso, uma recusa anterior (`UNKNOWN_ACTION`, `HUMAN_ONLY`) traz `role: null`.

## 5. As regras geradas

Na ordem em que são escritas. No OpenCode, a última que casa decide.

| Parte | Efeito |
| --- | --- |
| O resto (`other` do conjunto) | `ask` ou `deny` |
| `subagent` | `deny` |
| `sawe`, `sawe-role`, `orca`, `orca-ide` e `gh`, com qualquer argumento, pelo nome e por caminho (`*/orca *`); `python -m sawe…`; `git push`; e o `git` por caminho | `deny` |
| O grupo `inspect`, `read` e `run` do conjunto | Como hoje. Reabre as leituras do `gh` |
| Editar as pastas de configuração e de estado do SAWE | `deny` |
| De novo `sawe`, `sawe-role`, `orca`, `orca-ide`, `python -m sawe…` e `git push`, só pelo nome | `deny`, para que `run` não os abra. Por caminho não se repete: fecharia `ls src/sawe` |
| `sawe-role --role PAPEL --profile NOME` e o que vier depois | `allow` |
| As leituras do Orca, abaixo | `allow` |
| `sawe-role` ou `orca` com `>`, `<`, `$`, crase, `{`, tabulação ou quebra de linha | `deny` |

**Leituras do Orca:** `run-current`, `task-list`, `worker-list`, `worker-show`, `worker-read` e `dispatch-show`, com qualquer opção; e `check --peek` e `check --peek --json`, só assim escritos. O SAWE já usa todas como leitura, menos `worker-read` e `check --peek`, que a [documentação do Orca](https://orca.dev/docs/cli/orchestration) descreve assim. `run-list`, `run-show` e `inbox`, previstos no [§6.2](especificacao.md#62-classe-de-cada-comando), não estão nela. **Ficam fora** até o mantenedor conferi-los na versão em uso.

**Negados no Orca, com nome no teste:** `check` sem `--peek`, `worker-start`, `worker-stop`, `worker-release`, `worker-abandon`, `dispatch`, `send`, `reset`, `gate-resolve`, e `approve` e `deny`, que respondem a pedidos de permissão de um worker.

**Nomes na regra da entrada.** O papel e o perfil são escritos na regra como estão. Por isso, para gerar regras, os dois só podem ter letras sem acento, algarismos, `_`, `.` e `-`, e não começam com `.` nem `-`. Fora disso, um `*` viraria curinga, e um espaço quebraria o casamento. É erro, e nada é gerado. A entrada em si continua a aceitar esses nomes.

**O que cai no resto.** Um programa negado que venha atrás de outro (`env orca …`, `timeout 9 orca …`, `uv run sawe …`) ou entre aspas (`"orca" …`) não casa com essas negações e segue `other`. Com `ask`, o OpenCode iniciado com `--auto` o aprova. Para usar `--auto`, `other` tem de ser `deny`, e a documentação do lote diz isso.

**O que uma regra não vê** continua valendo: `export`, um redirecionamento fora de um comando simples e o que roda dentro de outro programa. A defesa contra `--live` e afins é a entrada, que os recusa, e não a regra.

## 6. Requisitos

| ID | Exigido | CO |
| --- | --- | --- |
| E3B-01 | O campo da D-E3B-1, lido por `sawe.role`. Cada forma inválida é erro do perfil, com o papel e as ações erradas. Num papel com `actions`, `profiles` presente que não seja uma lista não vazia de textos não vazios também é: um texto solto, `[]`, `[""]` ou `null`. Um papel sem `actions` é lido como hoje. Um perfil sem o campo tem os mesmos digests e as mesmas saídas. A 1.1.0 aceita um perfil com o campo | 02, 09 |
| E3B-02 | `sawe.role.main` não recebe mais as ações. `UNKNOWN_ACTION` e `HUMAN_ONLY` continuam a vir antes de ler o perfil. Um papel que o perfil não declara responde `NOT_OF_ROLE`, com `role: null` | 02, 04 |
| E3B-03 | `sawe-role` instalado, com a composição de `sawe` e as consultas de `worker permissions`. Usa as mesmas pastas padrão do `sawe`. A wheel instalada o traz, e o teste da wheel o chama | 05 |
| E3B-04 | Uma extensão dá classe aos seus comandos. Classe de registro local, nome fora do namespace dela ou nome do núcleo é erro. Um comando de extensão sem classe é `UNKNOWN_ACTION`. Provado com uma extensão de teste | 04, 10 |
| E3B-05 | `worker permissions show`, `check` e `log` são consultas; `apply`, `remove` e `worker dispatch` são sensíveis. As opções aceitas pela entrada são `--purpose` e `--agent` em `show`; as duas e `--worktree` em `check`; `--operation` e `--refused` em `log`. O `--role` da E3B-13 **não** é aceito em nenhum: é `UsageError`, como `show` ou `check` sem `--purpose`. Conferir as regras de um papel é de quem as aplica, pela CLI. O teste da E3A-02 passa a percorrer também os comandos da extensão. As ações entram em `role.rego` do domínio de teste do piloto, com casos em `role_test.rego` | 04, 05 |
| E3B-06 | A leitura da D-E3B-4, com tabela: última mensagem do agente do papel (`expected`), também quando é a primeira da sessão ou quando o agente foi trocado nela; de outro, mesmo que ele já tenha atuado (`another`); sem nome, sem mensagem, sem variável, ilegível ou com o tempo esgotado (desconhecido). Outro agente não registra. O tempo de espera é de no máximo 10 s, e uma consulta não faz essa leitura | 01 |
| E3B-07 | Nem o texto da sessão nem o nome do agente lido vão ao journal ou à resposta. A resposta diz só `expected`, `another` ou `unknown` | 01, 08 |
| E3B-08 | O recorte do §6.1 em `worker permissions log`, pela entrada. Pela CLI, o comando continua igual | 04 |
| E3B-09 | Uma operação identificada sem `worktree` em texto ou sem `started_at` numérico aparece em `unread`, com o motivo, e não interrompe o log. Vale para a CLI e para a entrada | — |
| E3B-10 | As regras do §5, conferidas pelo casamento que o SAWE já usa: o que é permitido, o que é negado e a ordem, com `other` em `ask` e em `deny`. Cada programa negado é testado pelo nome, por caminho absoluto e por caminho relativo. `ls src/sawe`, `grep -rn x src/sawe` e `cat src/sawe_orca/cli.py` continuam permitidos | 05, 06 |
| E3B-11 | C-11: nada que `coordinator-sawe.json` nega é liberado, regra por regra, e também cada item de `MAY_NOT` | 09 |
| E3B-12 | Conjunto de papel com grupo diferente de `inspect`, com `write`, ou com `run` em que alguma palavra seja `sawe`, `sawe-role`, `orca`, `orca-ide`, `git` ou `gh`, também no fim de um caminho, ou um módulo do SAWE (`sawe.…`, `sawe_orca…`), é erro, e nada é gerado. Papel ou perfil com nome que a regra não pode dizer (§5) também. Papel com `actions` usado numa finalidade também é erro | 02, 05 |
| E3B-13 | `worker permissions show`, `apply` e `check` aceitam `--role` no lugar de `--purpose`; os dois juntos, ou nenhum, é erro. `apply --role` não cria operação nem autorização. O arquivo é o de hoje, com as mesmas recusas: o que não é do SAWE e o que o git segue | 02 |
| E3B-14 | `apply --role` recusa uma worktree em que uma operação aberta tem regras do SAWE, para não trocar as do worker | — |
| E3B-15 | A D-E3B-8. O agy responde `not_supported`. Um adaptador de teste sem uma das restrições também, e com todas gera. O mesmo papel serve aos dois | 02, 10 |
| E3B-16 | A CLI `sawe`, o journal, as políticas de efeito, a máquina e o modelo da mediação não mudam, salvo a E3B-09 e as opções da E3B-13. O perfil do exemplo documental ganha o papel, e as saídas dele continuam iguais | 09, 10 |
| E3B-17 | Os cenários 10, 13 e 15 do [§6.6](especificacao.md#66-cenários) têm teste nomeado: autorização que vence antes do envio, resposta perdida sem reenvio e pedido de efeito pela entrada. Os que já existem são apontados, e não copiados | 07 |
| E3B-18 | Documentação: `current.md` com o campo, o comando, as regras e o que uma regra não vê (C-12); `public-surface.md`; `integration/SKILL.md`; `README.md` com os passos: copiar `role.rego`, declarar o papel, aplicar as regras. Diz que as regras restringem um agente, não um processo, e valem até `remove` | 06 |

### 6.1 O log de permissões pela entrada

O dono de cada linha é a operação no journal, com o domínio e o perfil do pedido.

| Caso | Resposta |
| --- | --- |
| `requests` | Só as linhas de operações do perfil |
| Uma linha de outro perfil, ou cuja operação não é achada | Não é mostrada. `requests_elsewhere` diz quantas foram, já com o filtro de `--refused` |
| `unread` | Só operações do perfil. A sessão de uma operação de outro perfil **não é lida**: o filtro vem antes de `opencode session export` |
| `--operation` com uma operação de outro perfil ou domínio, ou inexistente | `UNKNOWN_OPERATION`, código 2, igual nos dois casos, como na D-E3A-9. Vale o id da operação, como na CLI |
| `--operation` com uma do perfil | As linhas dela, sem `requests_elsewhere` |
| Journal que existe e não pôde ser lido | Erro, código 1, pela E3A-05. Sem ele, ninguém sabe de quem é cada linha |
| Journal que não existe | Nenhuma linha é de ninguém: `requests` vazio, e `requests_elsewhere` conta as do arquivo |

`requests_elsewhere` não conta o que o OpenCode recusou em outros perfis, porque isso exigiria ler as sessões deles. Do mesmo modo, um aviso de `worker permissions check` pela entrada não nomeia uma operação de outro perfil: diz só que as regras sobraram na worktree.

## 7. Mutações

Uma por vez, desfazendo cada uma.

| # | Mutação | Requisito |
| --- | --- | --- |
| 1 | Ação sensível, desconhecida ou repetida aceita no perfil; papel sem `actions` aceito; `profiles` como texto ou `[]` aceito | 01, 02 |
| 2 | O perfil é lido antes de recusar uma ação sensível | 02 |
| 3 | Uma extensão muda a classe de `dispatch`; registra uma ação local; comando sem classe vira consulta | 04 |
| 4 | `worker permissions apply` como consulta; `--role` aceito pela entrada em `show` ou em `check` | 05 |
| 5 | Qualquer mensagem, e não a última, decide quem pede; falha de leitura vira `expected`; sem variável vira `expected` | 06 |
| 6 | O nome do agente lido aparece na resposta | 07 |
| 7 | O log mostra outro perfil em `requests` ou em `unread`; lê a sessão de outro perfil; não diz quantas omitiu; `--operation` de outro perfil responde vazio; journal ilegível responde vazio; o aviso de `check` nomeia a operação de outro | 08 |
| 8 | Sem a conferência de `worktree`; sem a de `started_at` | 09 |
| 9 | Cada linha de negação do §5 retirada; a parte da entrada escrita antes das negações; cada negação por caminho retirada; a negação por caminho repetida depois do grupo `inspect` | 10, 11 |
| 10 | `check` do Orca liberado sem `--peek`; `approve` liberado | 10 |
| 11 | Outro papel ou outro perfil aceito pela regra da entrada | 10 |
| 12 | Cada grupo proibido aceito; `sawe` aceito em `run`, pelo nome ou por caminho; nome de papel ou de perfil com `*`, `?`, `\` ou espaço aceito | 12 |
| 13 | `--role` com `--purpose` aceitos juntos; `apply --role` sobre as regras de uma operação aberta | 13, 14 |
| 14 | O adaptador sem uma restrição gera mesmo assim | 15 |

## 8. Gates

Os do `AGENTS.md` e do [§9 da especificação](especificacao.md#9-gates).

| Medida | Orçamento |
| --- | --- |
| Mediação de um registro local, sem a leitura da sessão | 100 ms |
| Testes novos na suíte | 10 s |

O tempo da leitura da sessão só se conhece no piloto.

## 9. Depois do merge: o piloto

É do mantenedor, na máquina dele, com um roteiro que o Arquiteto prepara. Sem ele, a #120 não fecha ([§7 da SEP](../../architecture/sep/sep-0004-transicoes-declarativas.md#7-conclusão)). Ele responde ao que daqui não se prova:

1. O OpenCode usa as regras geradas, e o agente consulta e registra sem perguntas.
2. `sawe dispatch`, `orca orchestration worker-start`, `approve` e `check` sem `--peek` são negados.
3. A sessão é lida de dentro dela mesma, e a resposta diz `expected`. Com outro agente, diz `another`.
4. Quanto a leitura da sessão demora.
5. `run-list`, `run-show` e `inbox` só leem?

## 10. Quando começar e quando parar

**Começar** só com este documento em `main`, a pedido do mantenedor.

**Parar e reportar** se:

- o campo mudar um digest, uma saída da CLI ou o PDDL golden de um perfil que não o usa;
- uma regra necessária não puder ser escrita sem abrir algo que o arquivo de hoje nega;
- `sawe-role` precisar de uma opção de pasta, de autorização ou de efeito;
- a leitura de quem pede exigir gravar algo da sessão.

**Fora do lote:** a T4, a M-4 e a M-5 (E4); regras para o Claude Code ou outro host; a versão e a release (E5); qualquer autorização nova.

**Migração:** nenhum dado muda. Quem não declara o papel não percebe diferença. **Volta:** desfazer a PR e rodar `worker permissions remove` onde as regras foram aplicadas.
