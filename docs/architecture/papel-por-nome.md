# Um agente que coordena, pelos nomes da `sawe`

Receita para dar a um agente do OpenCode as consultas e os registros locais da `sawe`, pelos [nomes com versão](current.md#capacidades-por-nome), no lugar dos comandos. Vale para quem usava a versão anterior de [`coordinator-sawe.json`](../../integration/opencode/coordinator-sawe.json), que abria os comandos. **Experimental:** as regras e o reconhecimento foram provados uma vez com o OpenCode real, no [piloto](../specs/sep-0005/especificacao-c3a-1.md#16-depois-da-ratificação) de 30/12/2026.

**Cada passo é feito por uma pessoa.** Nenhum comando do SAWE escreve no perfil, na política ou nas regras sem ela pedir.

## O que isto é, e o que não é

**É mediação:** a `sawe` confere quem pede e julga o que passa por ela. **Não é isolamento:** um agente que abra outro programa liberado, chame o Python direto ou escreva nos arquivos do SAWE passa ao largo. As regras do host só veem o texto de um comando.

| Instalação | Situação |
| --- | --- |
| Base que nega (`*`, `deny`), as regras novas no fim, e o OpenCode mostrando que as usa | Suportada |
| Base `ask` | **Não protegida:** `env sawe status` pergunta, e uma aprovação basta |
| Base `ask` com `--auto`, ou base `allow` | **Não protegida:** o host aprova sozinho |
| Cópia antiga do arquivo, inteira ou depois das regras novas | **Não protegida:** a regra antiga decide |
| Uma regra própria do operador depois destas | A conferir: ela decide |

**A SAWE não encontra nem muda uma cópia já instalada.** Até alguém trocá-la, os comandos continuam abertos ao agente naquela máquina.

**Uma pessoa ainda não é reconhecida.** Pelos nomes, ela só tem ajuda, descoberta e as consultas neutras (`reflect.*`, `compose.*`, `host.whoami@1` e `planning.verify@1`), e continua a usar os comandos. É uma restrição transitória, até haver um meio confiável de saber que é ela.

## A receita

**1. Guardar.** Copie o perfil, a pasta `policies` do domínio e a configuração do OpenCode. Anote a versão da wheel do SAWE. Rode `sawe doctor`.

**2. Pôr a `sawe` no `PATH` do agente.** As regras e o reconhecimento pedem o comando escrito `sawe`, e não um caminho. Um agente aberto pelo Orca pode não ter o ambiente do SAWE no `PATH`: foi o que se viu na única leitura feita. Uma saída é um link, numa pasta que já esteja no `PATH` dele:

```bash
ln -s /CAMINHO/DO/AMBIENTE/bin/sawe ~/.local/bin/sawe
```

Abra uma sessão nova e peça ao agente `sawe --help`. Se não achar, corrija isto antes de seguir, e não com um caminho nas regras.

**3. Declarar o papel** no perfil, com o mínimo que o agente usa. É um acréscimo ao `operations` que já existir:

<!-- recipe:role -->
```json
{"operations": {"roles": {"coordinator": {
  "profiles": ["NOME-DO-AGENTE-NO-OPENCODE"],
  "actions": ["status", "context", "next", "operation show", "operation track"]
}}}}
```

**4. Ter a política** em `policies/role.rego`, do domínio que o perfil usa:

| Situação | O que fazer |
| --- | --- |
| Não existe | Partir da referência **do mesmo domínio**, lê-la e retirar o que o papel não precisa. Um domínio sem referência escreve a sua; a de outro serve só de leitura |
| Existe, e a conferência abaixo passa | Não mexer |
| Existe, mudada por quem a usa | Não substituir. Comparar com a referência, conferir os nomes `role.*` e o nome do papel, e decidir |

As referências são a de [software](../../tests/fixtures/domains/orca-pilot/policies/role.rego) e a do [exemplo documental](../../examples/documents/domains/documents-demo/policies/role.rego). A conferência usa o OPA que o SAWE já usa. A resposta tem de ser `{"allow": true, "reasons": []}`:

<!-- recipe:policy -->
```bash
opa check POLITICAS/role.rego
echo '{"action":{"name":"role.status","target":""},"facts":{"role":"coordinator","kind":"query","agent":null,"operation":false}}' |
  opa eval -f raw -d POLITICAS/role.rego --stdin-input data.sawe.role.decision
```

Trocando `"role":"coordinator"` por outro nome, a resposta tem de ser uma recusa, com uma razão.

**5. Trocar as regras.** Preencha `PROFILE` com o nome do perfil em uma cópia do arquivo do pacote, veja a diferença para a instalada e só então troque, no fim das regras do agente e sobre uma base que nega. O nome só pode ter letras, números, `_`, `.` e `-`. Quem usa `worker permissions` no host piloto roda `show`, `apply` e `check --role`: as regras geradas já têm os nomes, só para as ações do papel. **Depois de atualizar a wheel, `check --role` acusa as regras antigas até um novo `apply`.**

**6. Conferir o que o OpenCode usa,** e não só o arquivo: `opencode debug agents` tem de mostrar as regras novas como as últimas do agente. `worker permissions check --role` já faz essa comparação.

**7. Provar com o agente,** nesta ordem:

| Comando do agente | Esperado |
| --- | --- |
| `sawe --profile P host.whoami@1 '{}'` | `recognized: true`, com o papel |
| `sawe --profile P workflow.status@1 '{}'` | `ok`. `POLICY_UNAVAILABLE` manda voltar ao passo 4 |
| `sawe --profile P --mode execute workflow.track@1 '{"operation":"nao-existe"}'` | `error`, `UNKNOWN_OPERATION`, sem gravar |
| O mesmo, sem `--mode execute` | Negado pelo OpenCode, porque a regra só abre a forma completa |
| `sawe status` | Negado pelo OpenCode |

Se `recognized` é falso, `why` diz o que falta: `NO_PROFILE`, falta `--profile`; `NO_SESSION`, o comando não foi rodado por um agente do OpenCode; `NOT_THIS_COMMAND`, o comando não foi escrito sozinho, com o JSON no argumento; `UNREADABLE`, o OpenCode não respondeu; `NO_ROLE` e `SEVERAL_ROLES`, o papel do passo 3.

**8. Voltar,** se preciso: a wheel **e** as regras, juntas. As novas não abrem nada na versão antiga, e as antigas reabrem os comandos na nova. O papel e a política podem ficar: a 1.2.0 já os aceita. O journal tem o mesmo formato. Só o que a pessoa acrescentou nos passos 3 e 4 é retirado, à mão, e nunca restaurando por cima uma cópia que perderia ajustes posteriores.

`sawe doctor` não confere o papel nem a `role.rego`: a conferência é a do passo 4.

## O que muda no trabalho do agente

| Antes, com os comandos | Pelos nomes |
| --- | --- |
| `sawe reconcile` olha todas as operações | `workflow.reconcile@1` pede uma, do perfil |
| `sawe operation show` mostra qualquer operação | Só as do perfil |
| `sawe status` lista as pendentes de todos os perfis | Lista as do perfil e conta as outras |
| Consultas podem criar o journal | Leem uma cópia, e não criam nada |
| Qualquer agente com as regras registra | Só o reconhecido, na máquina e na política |
| `sawe model verify ARQUIVO` não é liberado | `planning.verify@1`, com o valor |

## O que foi provado, e onde

- **No OpenCode real,** 2.6.7, no macOS, uma vez, com base que nega: `opencode debug agents` mostra as regras como as últimas, o agente com papel é reconhecido, e três comandos fora das regras foram negados sem pergunta.
- **Só nos testes,** por um avaliador escrito a partir da documentação do OpenCode: as outras linhas de corte e as bases `ask` e `allow`.
- **Não provado:** se uma sessão já aberta passa a usar as regras novas, outra versão do OpenCode e um worker do Orca. Por isso, abra uma sessão nova depois de trocar as regras.
