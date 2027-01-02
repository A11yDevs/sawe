# 1.6.0: parecer P0

**Data:** 02/01/2027. **Destinatário:** mantenedor. **Estado:** para ratificação, com a [SEP-0008](../../architecture/sep/sep-0008-extensibilidade-declarativa.md).
**Como foi feito:** leitura do código e dos documentos, e um [protótipo](prototipo-presets.patch) em pasta temporária, com OPA real e GitHub e Orca simulados. Nenhum efeito real, nada na máquina do mantenedor, nenhum Orca aberto, nenhum agente.

## 1. Parecer

**Recomendo seguir, com redução.** Quase tudo que um workflow precisa já é dado no perfil. Falta dizer o que é do método e o que é do projeto, e falta a configuração ter identidade. Presets resolvem o primeiro com pouco código. O segundo é o que mais importa: **hoje, trocar a configuração passa em silêncio por um plano e pode liberar uma operação presa** (§4).

O que reduzi em relação à especificação recebida está no §8. O que não foi provado, no §6.

## 2. Baselines

Conferidos em 02/01/2027, pelo GitHub.

| Repositório | `main` | Publicado | Aberto |
| --- | --- | --- | --- |
| SAWE | `c48f5119c8bd5fa89673790fa09c3cd3486b3d19` | `v1.5.0`, commit `b6b916d3475e82664d7d993ae239377c0d8cc86f`, wheel `2805be1f…e93e9e`, 295.232 bytes | Nenhuma PR. Issue [#170](https://github.com/A11yDevs/sawe/issues/170), da SEP-0005 |
| Painel | `fe88282c72d6946738268bf9dd74cbc4b0cf8ff3` | `v0.2.0`, commit `85613ba1dcbe74e9b6ab15bd04fa7221a7af9a69`. O CI dele usa o SAWE em `b6b916d` | Nenhuma PR nem issue |
| CTK | `3ee883e24b9365c2c6f27eb6cebe19a0a43b0620` | `0.3.0`, o que o SAWE fixa | Só `main` e refs foram conferidas; issues e PRs, não |

**A 1.5.0 terminou.** Foi publicada em 01/01/2027, no horário do mantenedor, com o painel 0.2.0, e a [#200](https://github.com/A11yDevs/sawe/issues/200) está fechada. A R7-03 e a R7-04 foram aceitas demonstradas em parte; P4 e P5 do aceite do painel seguem não demonstradas. O levantamento de 01/01 da especificação recebida está superado nesse ponto, e a espera pela publicação já foi cumprida.

## 3. O que já existe

| Peça | Onde | Serve para |
| --- | --- | --- |
| Domínios registrados pelo host, sem importar código | `sawe.composition` | Registrar presets do mesmo modo |
| Catálogo escolhido por `id@versão` entre os que o host oferece | `sawe.planning.enabled` | É o molde da referência a um preset |
| Ciclo, variantes por classe, decisões, papéis, propósitos, regras de aceite, consumidores | `config` do perfil; `sawe_dev` | O conteúdo de um preset de software |
| Validação de catálogo contra transições, capacidades e contratos | `sawe.planning.catalog`, `check_planning` | Parte da qualificação de vínculos |
| Leitor de JSONC estrito: sem chave repetida, com limites | `sawe.machine.parse` | Ler o preset |
| Forma canônica e digest | `sawe.planning_ir` | A identidade |
| O contrato de efeito congelado no registro | `expectation`, com um campo `configuration` que hoje só diz a hora | Guardar a identidade sem mudar o journal |
| Base do plano | `sawe.planning._base` | Receber a parte `workflow` |
| `profile.show@1`, já aceita pelas políticas da 1.4.0 e da 1.5.0 | `sawe.capabilities` | Mostrar a configuração sem mexer em política |
| Consulta neutra, sem perfil nem consumidor | `host.diagnose@1` | Molde do catálogo de presets |
| Escritor único, com prévia, cópia, troca de política e recusas | `sawe-setup` | Instalar e migrar |
| Painel: associação, perfis, diagnóstico, etapas, plano, evidências | 0.2.0 | UX-05 e parte da UX-01 e da UX-04 |

A C3g já tinha definido o que é material em uma configuração ([§5 dela](../sep-0005/especificacao-c3g.md#5-o-que-é-material)). Saiu com os grants na 1.4.0. A regra "o que não foi declarado imaterial é material" é reaproveitada; o código, não.

### Lacunas

| # | Lacuna | Lote |
| --- | --- | --- |
| L-1 | Método e projeto estão no mesmo arquivo: os dois perfis distribuídos da Acessília têm 262 e 258 linhas de `config` e diferem quase só no repositório e nas condições | P1 |
| L-2 | Dois pontos leem um perfil sem passar pela composição, além do `sawe-setup` | P1 |
| L-3 | A base do plano não vê a mudança de configuração | P2 |
| L-4 | Mudar as regras de aceite pode liberar uma operação presa | P2 |
| L-5 | Nenhuma consulta mostra os valores em vigor nem a definição | P3 |
| L-6 | O `sawe-setup` não conhece presets, e regrava um perfil como JSON comum, o que apagaria comentários | P1 e P4 |
| L-7 | O painel só pergunta a `reflect.describe@1` sobre o contexto, e não tem `profile.show@1` na lista | UX-1 |

## 4. O que o protótipo mostrou

Sobre `main@c48f511`. O [patch](prototipo-presets.patch) tem 110 linhas de resolução e identidade, mexe em 21 linhas do que já existia, e traz três presets e o teste que gera estes resultados.

### Dois presets úteis, sem componente novo

- **`dev.full-review@1`:** toda mudança passa pelas duas revisões.
- **`dev.review-by-impact@1`:** as revisões dependem da classe da mudança, do que ela toca e do impacto declarado. É o que os perfis distribuídos da Acessília já fazem.

A mesma PR, um `fix` com impacto declarado como nenhum:

| Situação | `full-review` | `review-by-impact` |
| --- | --- | --- |
| Revisão técnica limpa | Falta a revisão arquitetural | Nada falta; a decisão é do mantenedor |
| Achado que bloqueia | Correção, e ainda falta a arquitetural | Correção |
| O HEAD mudou depois da revisão | Falta a entrega; plano `goal_satisfied` | Nova revisão técnica; plano `request_consolidation` |

A diferença é de **obrigação de evidência** e de **plano previsto**. Nenhuma evidência foi retirada para o exemplo: a dispensa só vale com prova positiva de classe, arquivos e impacto, como já é hoje.

O **documental**, com um preset próprio e o mesmo núcleo, respondeu os três casos: `extract` e `validate` válidos, `decide_export` direto inadmissível e o plano até a exportação abstido, porque os achados só se conhecem depois de validar.

### Resolução e identidade

| Pergunta | Resultado |
| --- | --- |
| Os perfis distribuídos cabem em um preset sem perder nada? | Sim. A configuração resolvida é igual, com 45 e 41 linhas no lugar de 262 e 258 |
| Comentário, espaço e ordem mudam o digest? | Não |
| O mesmo conteúdo, com e sem preset, tem a mesma identidade? | Sim |
| Trocar preset ou checagem, consumidores ou política muda só a sua parte? | Sim, e o digest do conjunto |
| O que é recusado? | Preset desconhecido ou de outro domínio, ponto fechado, chave a mais como `module`, parâmetro ausente, chave repetida no preset, arquivo grande. Nenhuma recusa chamou o GitHub |
| Um preset a mais pede código? | Não: um arquivo |
| A 1.5.0 lê um perfil com preset? | Não. Responde `PROFILE_UNREADABLE`, sem efeito |

### Dois defeitos de hoje, que a 1.6.0 precisa fechar

1. **O plano não vê a troca.** Em uma reavaliação devida, os dois presets deram a **mesma base**, e o plano feito sob um foi aceito como `valid` sob o outro. Com a configuração na base, veio `stale` (essa linha a mais não está no patch). Trocar um componente sem mudar o perfil não foi testado.
2. **A troca libera.** Uma entrega provada por um worker de perfil desconhecido, sob regras estritas, prende o trabalho: o próximo passo é reconciliar. Trocado o perfil pelo `full-review`, que aceita o desconhecido, o próximo passo passou a ser a revisão técnica. Nada foi reescrito no journal, mas a pendência sumiu. Editar o perfil à mão faz o mesmo hoje.

Já uma operação com o efeito **não provado** continuou prendendo tudo, com os dois presets e também a partir de outro perfil do mesmo repositório.

### Limite da seleção

Os dois presets têm a **mesma lista de ações**; a diferença está nas etapas e em quando são dispensadas. Uma definição que só listasse ações mostraria dois workflows iguais. Por isso a definição leva as dispensas.

Cruzando o que cada ação espera com o que outra exige, aparecem três ligações em software, duas delas um ciclo entre correção e reavaliação, e sete no documental. São coincidências de fato, não dependências declaradas, e em software deixam de fora a primeira revisão e o merge. **Recomendo lista, e não grafo.**

O catálogo não tem a primeira revisão. Com a revisão arquitetural em falta, o plano diz `goal_satisfied`. É o que o [caso real](../1.5.0/caso-real.md#o-plano-e-os-dois-papéis) viu. O painel precisa dizer que o objetivo do plano não é o fim do workflow.

## 5. Medidas

| Medida | Resultado |
| --- | --- |
| Exemplo documental, processo novo, 20 amostras depois de uma: `workflow.status@1` | p50 153 ms, p95 158 ms em `main`; 149 e 150 com preset |
| `workflow.plan@1`, igual | 155 e 160 ms; 154 e 160 com preset |
| Tamanho da definição em JSON | 3,7 mil bytes em software, sem as dispensas; 1,2 mil no documental |
| Custo de um preset de software a mais | Um arquivo, nenhum ponto genérico |
| CI de `main` | Job de testes mais lento, 4 min 16 s; formal, 1 min 48 s |
| Testes sobre o protótipo | 20 do próprio protótipo passam. Em oito módulos atuais, 525 passaram, 5 foram pulados e 3 falharam: duas guardas que só admitem JSONC de máquinas e uma que exige o campo novo declarado no protocolo do host |

Python 3.13, OPA 1.23.2, contêiner Linux. A diferença entre as colunas é ruído.

**Não medido:** Mac, memória, consulta de definição por nome, painel com as respostas novas, CI com o protótipo e tráfego do painel. As consultas novas não leem GitHub nem Orca, por desenho; isso vira teste.

## 6. O que não ficou provado

Os dois defeitos do §4 foram **reproduzidos.** As soluções abaixo são **propostas.**

- **A regra da D-SEP8-07.** A P2 começa por um protótipo dela, com troca de pacote e de perfil e com o journal reaberto.
- **A saída de quem fica preso.** A superação da SEP-0006 solta só a falta de prova do objetivo. No segundo defeito, o que prendia era uma checagem de método, e a superação sozinha **não** a solta. Nenhuma saída foi demonstrada para esse caso.
- **As operações de antes da 1.6.0.** Elas não guardam as regras do registro. Não se sabe quantas passariam a prender, nem se há uma referência confiável do que valia antes da mudança.
- **A cobertura da base.** Lido no código: ela já cobre o catálogo e os requisitos das transições, e não a configuração nem a versão do domínio. Falta a matriz da P2.
- **Troca no meio de um registro.** Lido no código: cada processo resolve a configuração uma vez, e nada a confere de novo antes de gravar.
- **Que a 1.5.0 lê um journal com a identidade gravada.** O formato não muda, mas falta o teste. Mesmo que leia, ela ignora a proteção nova: ler não autoriza voltar a operar com ela.
- **Duas instalações do SAWE ou do painel ao mesmo tempo no Orca.** O aceite isolado da 0.2.0 foi serial.
- **`sawe-setup` com presets.** Lido, e não prototipado.
- **Painel.** A viabilidade é de leitura: as duas consultas cabem no cliente atual e não pedem API nova do Orca. Nenhuma tela foi feita.
- A suíte inteira sobre o protótipo.

## 7. Alternativas descartadas

| Alternativa | Por que não |
| --- | --- |
| Só documentar perfis de exemplo | Não fecha os dois defeitos, e cada cópia continua divergindo |
| Mistura profunda entre preset e perfil | Não se sabe de quem é um valor em uma lista; é a arbitragem que a especificação proíbe |
| Presets em uma pasta do usuário | Abre descoberta e confiança, que são a E3. Quem quer algo próprio usa um perfil sem preset |
| Incluir política e consumidores na base do plano | Não mudam o que o modelo admite, e fariam um plano vencer à toa. A recusa da consulta já cobre |
| Uma capacidade `configuration.inspect@1` | Ficaria recusada em toda política já instalada e mudada pela pessoa. `profile.show@1` já é aceita |
| Liberar pela regra nova, avisando | Uma pendência sumiria por troca de arquivo, contra a CFG-05 |

## 8. Diferenças para a especificação recebida

| O que ela dizia | O que se propõe | Por quê |
| --- | --- | --- |
| D-SEP8-01 a 12 | 14 decisões, com outra numeração | A identidade, a base e a operação viraram decisões próprias. As antigas 08 e 11 são as atuais 11 e 12; as 09 e 10, as 12 e 14 |
| Mudança de **política** invalida o plano antigo | Muda a identidade, e não a base; cada pedido é julgado pela política de agora | SEP-0007, §3.1: Rego não participa do plano |
| UX-02 com grafo, se houver relação | Lista na 1.6.0 | Não há relação declarada (§4) |
| UX-0 como lote | Fica dentro da especificação da UX-1, depois do contrato da P3 | Não depende de API do Orca |
| UX-C1 e UX-C2 | Fora | Não são condição de saída, e a cota é curta |
| Trilha CTK, se houver lacuna | Nenhuma | O CTK 0.3.0 atendeu sem mudança |

Nenhum requisito obrigatório foi rebaixado. A [matriz](plano.md#4-rastreio) diz onde cada um é cumprido.

## 9. Decisões do mantenedor

1. **Ratificar a SEP-0008 e a emenda da SEP-0002,** pelo merge desta documentação. Três itens merecem leitura com atenção:
   - **D-SEP8-07:** trocar a configuração nunca libera uma operação. O preço é que editar o perfil deixa de resolver uma pendência. A falta de prova se resolve com outra tentativa que prove o efeito; uma violação de método, só pela regra e evidência próprias dela. Uma operação antiga, sem regras guardadas, pode passar a prender onde a 1.5.0 a deixava passar; a P2 mede isso e, se não houver saída, traz a escolha a você antes do merge.
   - **D-SEP8-13:** a primeira revisão e a correção pedida por você continuam fora do catálogo na 1.6.0. Recomendo tratá-las à parte, porque são regra nova do processo.
   - **D-SEP8-08:** sem grafo.
2. **Autorizar a P1,** em separado.
