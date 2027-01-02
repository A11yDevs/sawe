# P1: presets registrados e perfil derivado

**Estado:** proposta, à espera da ratificação da [SEP-0008](../../architecture/sep/sep-0008-extensibilidade-declarativa.md) e de autorização própria. **Base:** o código de `main@c48f511`. Quem começar confere se `main` mudou nos arquivos tocados e, se mudou, relata antes. **Anexos:** [prompt](prompt-p1.md) e [protótipo](prototipo-presets.patch), descartável.

## 1. O problema

Quem quer um workflow copia um perfil inteiro. Os dois perfis distribuídos da Acessília têm 262 e 258 linhas de `config` e diferem quase só no repositório e nas condições. Nada separa o método do projeto.

A P1 faz um perfil poder derivar de um preset que o host oferece. Ela não dá identidade à configuração, não muda plano, operação ou journal, e não acrescenta consulta: isso é da P2 e da P3.

## 2. O que passa a existir

### 2.1 O preset

Um arquivo JSONC em um pacote. A forma proposta:

```jsonc
{
  "schema": "sawe.preset@1",
  "id": "dev.full-review", "version": 1,
  "domain": "software-development",
  "description": "Toda mudança passa pelas duas revisões.",
  "config": { /* o que um perfil deste domínio aceita em config */ },
  "open": ["repository", "required_checks", "operations.consumers"],
  "required": ["repository"]
}
```

Um **ponto** é um caminho de chaves, separado por pontos, a partir de `config`. Nenhum ponto aberto pode estar dentro de outro.

### 2.2 O perfil

```jsonc
{
  "schema_version": 2, "name": "sawe", "domain": "software-development",
  "preset": "dev.full-review@1",
  "config": { "repository": "A11yDevs/sawe" }
}
```

- Na versão 2, `preset` é obrigatório. Um perfil sem preset é da versão 1, lida exatamente como hoje.
- O arquivo continua em `profiles/NOME.json`. Na versão 2 ele aceita comentários e é lido pelo leitor estrito.
- Depois da resolução, quem usa o perfil recebe a configuração inteira em `config`, como hoje, e sabe de que preset ela veio.

### 2.3 Os presets distribuídos

| Preset | O que é | De onde sai |
| --- | --- | --- |
| `dev.full-review@1` | As duas revisões sempre | `profiles/new.json` |
| `dev.review-by-impact@1` | A revisão que a classe, os arquivos e o impacto pedem | Os perfis distribuídos da Acessília, **sem as condições que são daqueles repositórios** |
| `documents.checked-export@1` | Validar antes de exportar, com planejamento | O exemplo documental |

Nos de software, são abertos: `repository`, `issue`, `integration_branches`, `required_checks`, `acp_validator`, `acp_validator_python`, `acp_role_types`, `report_links`, `finding_links` e `operations.consumers`; no segundo, também `variants.conditions`. No documental, `library` e `operations.consumers`. Exigidos: `repository` e `library`.

As condições genéricas do segundo são `breaking_change` e `security`, com `SECURITY*`. Um projeto que troque `variants.conditions` troca a lista inteira, e por isso a descrição do preset avisa de copiar as que quiser manter.

## 3. Decisões propostas

| ID | Decisão | Por quê |
| --- | --- | --- |
| D-PR-1 | O host oferece os presets do domínio em um campo opcional do protocolo `Runtime`. O núcleo valida e resolve, sem conhecer nenhum | É como ele já trata os domínios. Um host sem o campo não oferece nenhum |
| D-PR-2 | Os presets são lidos e conferidos ao serem pedidos, e um errado não derruba perfis sem preset | Um defeito em um arquivo não pode parar quem não o usa |
| D-PR-3 | A resolução fica em um só lugar, por onde passam todos os que leem um perfil | Um leitor esquecido atenderia com meia configuração |
| D-PR-4 | O valor do perfil substitui o ponto inteiro, também se for lista ou objeto | SEP-0008, D-SEP8-03 |
| D-PR-5 | Um valor do perfil que só leva a um ponto aberto tem de ser objeto. Se não for, é recusado como ponto fechado | Senão, `"operations": null` apagaria o método |
| D-PR-6 | As recusas têm código e lugar. `host.whoami@1` passa a dizer o código, e `host.diagnose@1`, o texto | São os dois caminhos que já existem |
| D-PR-7 | Uma tabela de digests guarda cada preset publicado. Até a publicação da 1.6.0, o conteúdo pode mudar com a tabela | `id@versão` imutável, como a das políticas |
| D-PR-8 | O `sawe-setup` não muda um perfil da versão 2. Confere-o já resolvido e diz se algo está errado | Hoje ele acrescentaria chaves em pontos fechados. Criar e migrar é da P4 |
| D-PR-9 | Os valores de um preset e de um perfil da versão 2 são os que o leitor estrito aceita: números, só inteiros de até nove dígitos | Nenhum valor atual pede mais |

### Códigos

| Código | Quando |
| --- | --- |
| `PRESET_UNKNOWN` | O perfil nomeia um que o host não oferece. O texto lista os oferecidos do domínio |
| `PRESET_DOMAIN` | O preset oferecido diz outro domínio |
| `PRESET_INVALID` | O arquivo do preset está fora da forma, ou dois têm o mesmo `id@versão`. Só atinge quem nomeia um preset |
| `OVERRIDE_NOT_OPEN` | O perfil traz algo fora dos pontos abertos. O texto diz o caminho |
| `PARAMETER_MISSING` | Falta um ponto exigido |

Um perfil fora da forma continua sendo `PROFILE_UNREADABLE`. Um consumidor errado continua com os códigos de hoje, julgado depois da resolução.

## 4. Requisitos

| ID | Requisito |
| --- | --- |
| PR-01 | A tabela T1 é um teste, com uma linha por caso |
| PR-02 | A tabela T2 é um teste, contra um oráculo que não importa nada do SAWE |
| PR-03 | Todo arquivo de perfil da versão 1 tem a mesma resposta e a mesma recusa, com o mesmo texto. Conferido com os perfis distribuídos, os do exemplo e os casos de `test_profile.py`, sem mudá-los |
| PR-04 | `composition.resolve`, `_described` em `requests.py`, `doctor_profile` e a conferência do `sawe-setup` recebem o perfil já resolvido. Um teste lê o código e falha se outro lugar chamar `load_profile` |
| PR-05 | Cada perfil distribuído da Acessília, reescrito com o segundo preset, resolve para a mesma configuração que tem hoje |
| PR-06 | `new.json` e o `dev.full-review@1` resolvem para a mesma configuração com o mesmo repositório. É o que impede que se afastem |
| PR-07 | A diferença entre os dois presets de software é um teste, com a tabela T3 |
| PR-08 | Com cada um dos três presets, o catálogo serve às transições, e um plano, uma avaliação válida, uma recusa e um desconhecido aparecem na suíte |
| PR-09 | Nenhuma recusa da T1 ou da T2 lê o journal, chama programa ou cria arquivo |
| PR-10 | O exemplo documental usa o preset dele com `sawe_dev` e `sawe_orca` bloqueados, e sem palavra de domínio em `sawe` |
| PR-11 | O `sawe-setup`, com e sem `--planning`, deixa um perfil da versão 2 byte a byte igual, e para se ele for recusado. Um perfil da versão 1 ao lado é tratado como hoje |
| PR-12 | O JSON Schema do preset fica em `tests/`, vale para os três, e os casos da T1 sobre o arquivo do preset que o schema estrutural expressa são recusados por ele e pelo leitor. Só o leitor recusa chave repetida, tamanho, profundidade e as verificações semânticas que o schema não expressa: `required` fora de `open`, ponto aberto dentro de outro, `domain`/`description` só com espaços e números estritos em `config`. Teste e `current.md` fixam o que cada um garante |
| PR-13 | Os presets vão na wheel e são lidos dela |
| PR-14 | `current.md` e `public-surface.md` dizem o formato, os pontos, os códigos, e que um perfil da versão 2 não é lido pela 1.5.0 |

**Guardas que mudam.** Duas de `test_packaging.py` só admitem JSONC em `machines/`, e uma de `test_public_surface.py` exige que o protocolo declare o que o núcleo pede. Elas são **estendidas** para `presets/`, com a mesma força: todo arquivo ali tem de ser oferecido por um host, e só o leitor de presets o lê. Nenhuma sai.

## 5. Oráculos

### T1. O que se lê

| # | Perfil | Preset oferecido | Resultado |
| --- | --- | --- | --- |
| 1 | Versão 1, sem `preset` | Qualquer, até inválido | Como hoje |
| 2 | Versão 1, com `preset` | — | Recusado, chave desconhecida, como hoje |
| 3 | Versão 2, sem `preset`, ou com um que não é texto `id@versão` | — | Recusado, fora da forma |
| 4 | Versão 2, com chave repetida, chave a mais, número fora do limite ou arquivo grande demais | Válido | Recusado, fora da forma |
| 5 | Versão 2, com comentário | Válido | Resolve |
| 6 | Versão 2, preset que ninguém oferece, ou outra versão dele | — | `PRESET_UNKNOWN` |
| 7 | Versão 2 | De outro domínio | `PRESET_DOMAIN` |
| 8 | Versão 2 | Fora da forma, com chave a mais, repetida, ponto exigido que não é aberto, ponto dentro de outro, ou `id@versão` em dois arquivos | `PRESET_INVALID` |
| 9 | Versão 2, com `approved` ou `expires_at` | Válido | Recusado, como hoje na versão 1 |
| 10 | Versão 3, ou `true` | — | Recusado, versão não suportada |

### T2. O que se resolve

Com um preset de teste: `config` `{"a": 1, "m": {"x": [1, 2], "y": {"k": 1}}}`; abertos `b`, `m.x` e `m.y`; exigido `b`.

| # | `config` do perfil | Resultado |
| --- | --- | --- |
| 1 | `{"b": 2}` | A do preset, com `b` |
| 2 | `{}` | `PARAMETER_MISSING`, em `config.b` |
| 3 | `{"b": 2, "a": 1}` | `OVERRIDE_NOT_OPEN`, em `config.a`, mesmo com o valor igual |
| 4 | `{"b": 2, "m": {"x": [3]}}` | `m.x` é `[3]`; `m.y` é a do preset |
| 5 | `{"b": 2, "m": {"y": {}}}` | `m.y` é vazio |
| 6 | `{"b": 2, "m": {"z": 1}}` | `OVERRIDE_NOT_OPEN`, em `config.m.z` |
| 7 | `{"b": 2, "m": null}`, ou uma lista | `OVERRIDE_NOT_OPEN`, em `config.m` |
| 8 | `{"b": 2, "m": {}}` | A do preset, com `b` |
| 9 | `{"b": null}` | `b` é nulo: foi dado. Se serve, diz o domínio |
| 10 | `{"c": 1}` | `OVERRIDE_NOT_OPEN`, em `config.c`: o que está a mais vem antes do que falta |
| 11 | Dois perfis, em seguida, do mesmo preset | Um não vê o valor do outro |

### T3. O que os presets de software exigem

A mesma PR: `fix`, `src/a.py`, impacto declarado como nenhum, relatório de implementação e uma revisão técnica.

| Situação | `dev.full-review@1` | `dev.review-by-impact@1` |
| --- | --- | --- |
| Sem achado | Próximo: `architectural_review`, que falta | Próximo: `maintainer_review`; nada falta |
| Um achado que bloqueia | Próximo: `corrections`; falta `architectural_review` | Próximo: `corrections`; nada falta |
| Sem achado, e o HEAD mudou | Próximo: `implementation`; plano `goal_satisfied` | Próximo: `technical_review`; plano com `request_consolidation` |
| Sem achado, com impacto não declarado | Igual à primeira linha | Falta `architectural_review` |

A quarta linha é o que já existe em `test_variants.py` para perfis sem preset; o protótipo não a rodou com preset.

## 6. Mutações

Cada uma derruba um teste: juntar listas em vez de substituir; juntar objetos em um ponto aberto; ignorar o que está a mais; aceitar ponto fechado com valor igual; aceitar `null` no caminho de um ponto; não conferir o domínio do preset; usar o primeiro de dois presets iguais; escolher outra versão quando falta a pedida; usar `new.json` quando não há preset; alterar o preset ao resolver; ler a versão 2 com o leitor comum; ler a versão 1 com o estrito; julgar consumidores antes de resolver; um leitor de perfil que não resolve; um preset inválido derrubar um perfil da versão 1; o `sawe-setup` acrescentar `planning` em um perfil da versão 2; mudar um preset sem mudar a tabela de digests.

## 7. Defeitos conhecidos do protótipo

- Só `composition.resolve` resolve; `host.diagnose@1`, `doctor_profile` e o `sawe-setup` leem o perfil cru.
- Não confere os tipos dentro do preset nem ponto dentro de ponto.
- Aceita a versão 2 sem preset, e a lê sem o leitor estrito.
- Relê os arquivos dos presets a cada uso.
- O segundo preset leva as condições da Acessília.
- Os códigos não chegam à lista de razões de `host.whoami@1`.
- A função de identidade que está nele é da P2. **Não a traga.**

## 8. Gates e medidas

Os do [AGENTS.md](../../../AGENTS.md#gates), inteiros, uma vez, no fim. Nenhum modelo formal muda. Relatar: linhas a mais e a menos em `src/` e em `tests/`; tamanho da wheel antes e depois; job mais lento da CI; p50 e p95 de `workflow.status@1` e `workflow.plan@1` no exemplo documental, 20 amostras, com e sem preset, na mesma máquina que a 1.5.0. Limites no [plano](plano.md#orçamento).

Para provar o custo de um preset, a PR descreve quantos arquivos o terceiro exigiu. O esperado é um de dados, a entrada na tabela de digests e o teste.

## 9. Fora

Identidade e digests da configuração; base do plano; operação; consulta nova ou campo novo em uma que existe; criar ou migrar perfil com preset pelo `sawe-setup`; mudar os perfis em `integration/profiles`, as políticas, o catálogo ou as transições; presets do usuário; painel; CTK; dependência nova.
