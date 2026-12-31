# P3-a: avaliar um plano proposto de fora

**Estado:** proposta. A [SEP-0007](../../architecture/sep/sep-0007-integracao-simbolica-deliberacao-experiencia.md) foi ratificada em 31/12/2026; as D-VP só se ratificam no merge da PR. Ela pode ser preparada em rascunho, e **só entra em `main` depois da tag e da publicação da 1.4.0**. **Base:** `main@db607e7`. **Anexos:** [prompt](prompt-verificacao-de-plano.md) e [protótipo](prototipo-verificacao-de-plano.patch), descartável.

**Mudou em 31/12/2026, com a revisão da #201:** a base (R201-02), o que é previsto (R201-03), os limites e o plano vazio (R201-04) e o contrato de `workflow.plan@1` (R201-05). Os quatro achados foram reproduzidos na #202, em `6dc6937`.

## 1. O problema

`workflow.plan@1` gera um plano. `planning.verify@1` confere se um modelo guardado está íntegro. Nenhuma das duas responde a um agente que pergunta: "esta sequência cabe no estado de agora?". E um plano não diz sobre que base foi feito, então ninguém sabe se ele envelheceu.

O protótipo respondeu às duas nos dois domínios ([parecer, §3](parecer-p0.md#3-a-prova)).

## 2. Decisões

| ID | Decisão |
| --- | --- |
| D-VP-1 | **Uma consulta nova, `workflow.plan.check@1`.** `planning.verify@1` não muda: é neutra e não lê trabalho nenhum |
| D-VP-2 | **A entrada é fechada:** `target`; `steps`, uma lista que pode ser vazia, cada item com `action` e, se quiser, `capability` e `purpose`, em texto ou `null`; e, opcionais, `goal`, `catalog` e `based_on`. Não há texto livre, efeito, fato ou precondição vindos de quem propõe. **Campo ausente é "não informado", e não se confere. `null` é "o declarado é nenhum", e confere-se:** serve ao passo que não tem capacidade, e é `another_binding` no que tem. Assim, um passo de `workflow.plan@1` volta como veio, nesses três campos |
| D-VP-3 | **`base`, nova em `workflow.plan@1` e na avaliação:** `snapshot` e um SHA-256 da forma canônica de: **o trabalho** (domínio, `work_unit` e perfil); **as fontes lidas** (`id`, `kind` e `revision` de cada uma, por ordem de `id`); a revisão; o domínio da IR; o estado inicial; e o que era permitido na leitura. Assim, a base de um trabalho nunca serve a outro com os mesmos fatos, e uma evidência nova a muda mesmo que os fatos deem no mesmo. O objetivo não entra: a mesma leitura tem a mesma base para qualquer objetivo. Por isso ela é calculada sobre os fatos de **todos** os objetivos do catálogo; um que a leitura não disse, e que o objetivo pedido não usa, entra como desconhecido e não invalida o plano. A IR respondida continua a do objetivo pedido. Sem transições, `base` é `null` |
| D-VP-4 | **Seis respostas,** na ordem do §3. A primeira que servir vale |
| D-VP-5 | **O avaliador é o do planejador.** Precondições, guardas, retenções e efeitos vêm das mesmas funções. Não há segunda tabela de regras. **"Previsto" também quer dizer o mesmo nas duas consultas:** o passo exige um fato que um passo anterior toca, mesmo que o valor seja igual ao lido. Hoje o planejador compara valores; ele passa a seguir esta regra |
| D-VP-6 | **Só `valid` responde `ok`.** Quem olha só o código de saída não toma uma recusa por aprovação |
| D-VP-7 | A capacidade entra nas políticas distribuídas e na `surface-2`. A instalação que já existe, os perfis e a skill são da P3-b |
| D-VP-8 | **Todo plano que `workflow.plan@1` pode dar cabe na avaliação.** O limite de passos é o maior que o planejador admite, `MAX_DEPTH`, 64, e não o `max_depth` padrão dele, 8. Quem passa dele recebe `limit`, e não um erro de schema. A avaliação não busca nada, e por isso não tem `max_depth` na entrada. Um plano sem passos é uma proposta como outra: pergunta se o objetivo já está alcançado |
| D-VP-9 | **`base` é declarada na saída de `workflow.plan@1`,** como objeto com `sha256`, ou `null`. É **opcional no schema**, porque essa saída é também a entrada de `planning.verify@1`, que tem de continuar a aceitar um plano guardado da 1.4.0. Um teste, e não o schema, garante que os dois domínios sempre a trazem |

## 3. As respostas

`details.status` diz qual foi; em `valid`, `result.status`.

| # | Condição | `status` | Envelope | Razões |
| --- | --- | --- | --- | --- |
| 1 | Catálogo, objetivo ou ação que não existe, ou `capability` ou `purpose` diferente do declarado | `invalid_proposal` | `refused` | `another_catalog`, `unknown_goal`, `unknown_action`, `another_binding` |
| 2 | Mais de 64 passos | `limit` | `refused` | `too_many_steps` |
| 3 | `based_on` diferente da base de agora | `stale` | `unknown` | `base_changed`, com as duas |
| 4 | A leitura não sustenta um plano: fonte incompleta, mudança no meio, operação aberta, guarda sem prova | `unknown` | `unknown` | As de `workflow.plan@1` |
| 5 | Um passo exige um fato provado ao contrário, ou uma ação retida na leitura | `inadmissible` | `blocked` | `requirement_unmet`, `not_allowed_at_snapshot` |
| 6 | Um passo exige um fato que não se sabe, e nenhum contrário | `unknown` | `unknown` | `requirement_unknown` |
| 7 | Todos passam, e o objetivo fica provado ao contrário | `inadmissible` | `blocked` | `goal_not_reached` |
| 8 | Todos passam, e não se sabe se o objetivo foi alcançado | `unknown` | `unknown` | `goal_unknown` |
| 9 | Todos passam, e o objetivo é alcançado | `valid` | `ok` | — |

`stale` usa o envelope `unknown` pelo mesmo motivo de `CHANGED_MEANWHILE`: é preciso ler de novo. Um perfil sem catálogo responde o mesmo que em `workflow.plan@1`: `error`, com `REQUEST_FAILED`. Um catálogo do domínio que não vale responde `INVALID_MODEL`.

**Sem transições, não há base de agora:** PR mesclada ou fechada, ou revisão desconhecida. As linhas 1 e 2 continuam a vir antes. Depois, a resposta é `unknown`, com `base: null` e as razões da leitura, também quando veio `based_on`: `stale` só se diz com as duas bases.

**Sem passos,** as linhas 5 e 6 não se aplicam: o objetivo é conferido sobre o que foi lido. O `goal_satisfied` do planejador, devolvido, é `valid`.

**`stale` diz que a leitura é outra, e não que o plano ficou errado.** Um comentário novo na PR ou uma checagem que terminou mudam uma fonte, e portanto a base. Quem recebe `stale` pede o plano de novo. Quem só quer saber se os passos cabem agora omite `based_on`. O que o host observa das execuções não entra na base: isso nunca vira fato, e só pode levar à linha 4, avaliada a cada consulta.

**Cada passo** traz `action`, `stage`, `capability`, `human_only`, `expected_only`, `predicted_only`, `relies_on_predicted`, se houver, e `admitted`: `true`, `false` ou `null`. A avaliação para no primeiro que não passa. Os seguintes não aparecem.

## 4. Requisitos

| ID | Requisito |
| --- | --- |
| VP-01 | As nove linhas do §3, nesta ordem, com os envelopes ditos |
| VP-02 | O plano que `workflow.plan@1` acha, devolvido com a base dele e sem mudança no mundo, é `valid`. Vale para todo plano, do vazio (`goal_satisfied`) ao de 64 passos, qualquer que seja o `max_depth` com que foi pedido |
| VP-03 | A base muda com o trabalho, o perfil, a revisão de qualquer fonte, a revisão da PR ou do documento, com um fato, com uma retenção e com a versão do catálogo. Não muda com o objetivo, com os limites nem ao repetir a leitura |
| VP-04 | Um fato tocado por um efeito anterior é previsto, mesmo que o valor seja igual ao lido. O passo que o usa diz isso, com os mesmos `predicted_only` e `relies_on_predicted` nas duas consultas |
| VP-05 | Desconhecido nunca vira falso: a linha 6 não responde `inadmissible`, e um fato contrário no mesmo passo ganha do desconhecido |
| VP-06 | A consulta não escreve: journal igual, byte a byte, antes e depois; sem journal, nenhum arquivo é criado |
| VP-07 | As mesmas chamadas ao `gh` e ao `orca` que `workflow.plan@1` no mesmo caso |
| VP-08 | A resposta nunca traz autorização, comando ou instrução de despacho, e o resumo da capacidade diz que ela não autoriza |
| VP-09 | `sawe` não ganha palavra de domínio, e o exemplo documental passa com `sawe_dev` e `sawe_orca` bloqueados |
| VP-10 | Um consumidor que não a lista recebe a mesma recusa que receberia para qualquer outra |
| VP-11 | Em `workflow.plan@1` entra `base`, e `predicted_only` e `relies_on_predicted` seguem a D-VP-5. Nada mais muda, e o golden de planejamento também não |
| VP-12 | Entrada, saída, exemplo e ajuda vêm do registro. `surface-2.json` e a página são regenerados |
| VP-13 | `base` aparece na saída declarada de `workflow.plan@1`, em `surface-2.json` e na página. `planning.verify@1` aceita o mesmo plano com `base`, com `base: null` e sem `base` |

## 5. Oráculos

**Tabela, sem domínio.** Sobre o catálogo pequeno de `test_planning.py`, enumerar as sequências de até três ações a partir de cada estado com valores verdadeiro, falso e desconhecido. O esperado vem de um **avaliador escrito no teste**, a partir da tabela do §3, sem importar `sawe.planning`. As duas respostas têm de coincidir em todas.

**Cenários.** Os doze do [parecer, §3](parecer-p0.md#3-a-prova), nos dois domínios, com as fixtures que existem.

**Casos-limite:**

- objetivo já alcançado, com um passo a mais que o desfaz: `inadmissible`;
- a mesma ação duas vezes, com o primeiro efeito tornando a segunda inadmissível;
- ação só de pessoa: pode ser válida, com `human_only: true`;
- `based_on` malformado: só não coincide, logo `stale`;
- proposta malformada com base antiga: `invalid_proposal`;
- `capability: null` copiado de um plano, em ação sem capacidade: passa; em ação que tem uma: `another_binding`; o mesmo para `purpose`;
- 64 e 65 passos: o primeiro é avaliado, o segundo é `limit`, também sem transições;
- um plano de doze passos, pedido com `max_depth: 20`: `valid`;
- sem passos: `valid` com o objetivo alcançado, `inadmissible` com ele contrário, `unknown` sem saber;
- dois trabalhos com os mesmos fatos e a mesma revisão: bases diferentes, e a de um no outro é `stale`;
- uma fonte com outra revisão e os mesmos fatos: outra base;
- um passo que exige um fato já lido como verdadeiro e tocado pelo passo anterior: previsto nas duas consultas;
- leitura que não chega a produzir transições, com e sem `based_on`: `unknown`, com `base: null`, e nunca o `abstain` do planejador;
- catálogo com dois objetivos, um deles com um fato que nenhuma ação usa: a base é a mesma para os dois.

**Modelo formal.** Nenhum estado novo e nenhuma escrita: `Kernel.tla` e o modelo da mediação não mudam. Se mudarem, parar e relatar.

## 6. Mutações focais

Cada uma tem de derrubar um teste:

1. tratar um fato desconhecido como falso;
2. avaliar os passos antes de comparar a base;
3. tirar a revisão da base; e, à parte, pôr o objetivo nela;
4. usar o estado lido, e não o simulado, no segundo passo;
5. não marcar como previsto um fato tocado com o mesmo valor;
6. responder `ok` para `inadmissible`;
7. ignorar `purpose` diferente do declarado;
8. não conferir o objetivo no fim;
9. abrir o journal para escrita;
10. ignorar uma ação retida na leitura;
11. tirar o trabalho, o perfil ou as fontes da base, uma mutação para cada;
12. voltar a comparar valores no planejador para dizer o que é previsto;
13. dar à avaliação o `max_depth` padrão do planejador;
14. exigir `base` na entrada de `planning.verify@1`.

## 7. Gates e medida

Os do [AGENTS.md](../../../AGENTS.md#gates), com OPA obrigatório; CI e Compatibility verdes. O relatório da PR traz a latência das duas consultas, com 30 amostras no exemplo documental e a máquina usada, e a contagem de chamadas da VP-07. Meta: p95 até 1,25 vez o de `workflow.plan@1`.

## 8. Defeitos conhecidos do protótipo

- Compara valores para saber o que é previsto, e perde o caso da VP-04.
- Responde `ok` para tudo, e `invalid_model` para um objetivo desconhecido.
- Compara a base antes de recusar o excesso de passos, e usa o `max_depth` do planejador como limite.
- A base não diz de que trabalho nem de que fontes é.
- Diz `goal_not_reached` também quando só não se sabe.
- Deixa passar `abstain` quando a leitura não produz transições.
- Copia para a resposta uma lista fixa de campos, que não falha se um faltar.

## 9. Fora do escopo

Gravar uma proposta ou avaliação; mudar `propose`; planejar mais de um trabalho; parâmetros na IR; ligar EFSM ou Rego ao plano; perfis, skill e `sawe-setup` (P3-b); etapas para o painel (P3-c); qualquer mudança no CTK.
