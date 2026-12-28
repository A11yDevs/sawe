# SEP-0001 — Escopo e critérios de conclusão da SAWE 1.0.0

**Estado:** concluída. O escopo foi decidido pelo mantenedor em 21/12/2026, e a V1-05 foi emendada em 23/12/2026 (V1-D9) e em 28/12/2026 (V1-D10). O mantenedor declarou a 1.0.0 concluída em 23/12/2026, nos termos do §9 ([declaração](https://github.com/A11yDevs/sawe/issues/88#issuecomment-7979875426)). A V1-05b, posterior, segue na [#103](https://github.com/A11yDevs/sawe/issues/103); a V1-D10 (28/12/2026) permite fazê-la com uma candidata, sem reabrir a 1.0.0.
**Base efetiva:** `main` no merge da [#85](https://github.com/A11yDevs/sawe/pull/85), com a preparação da 0.9.0 em PR própria ([#86](https://github.com/A11yDevs/sawe/pull/86)).
**Relação:**
- [SEP-0002](sep-0002-extensibilidade.md): fronteiras de extensão e horizonte posterior;
- [current.md](../current.md): estado implementado;
- [roadmap.md](../roadmap.md): sequência;
- [f06-planning-shadow.md](../f06-planning-shadow.md): decisões ratificadas do modo *shadow*;
- issue épica [#88](https://github.com/A11yDevs/sawe/issues/88): as entregas ([§10](#10-rastreamento)).

## 1. Propósito

Esta SEP é o **contrato de conclusão** da 1.0.0: metas, decisões e o que fica de fora. Ela não acompanha progresso. Isso cabe à issue épica e ao `current.md`.

**Meta de produto.** A pessoa conduz **uma Work Unit real**, passo a passo, pelas ações de um plano:
- cada passo recebe confirmação humana do despacho;
- antes do efeito, há nova leitura, guardas, política e autorização;
- depois do efeito, o resultado é verificado pelo contrato;
- o plano é recalculado para o passo seguinte.

O plano nunca concede autorização, e nenhum efeito incerto é repetido automaticamente. O modo *shadow* da 0.9.0 continua como diagnóstico, com as decisões D1–D6 e as das fatias S-* preservadas, mas sozinho não cumpre a meta.

## 2. Ponto de partida e o que falta

A 1.0.0 parte do que a 0.9.0 empacotar:
- contratos de efeito (F03) e journal com guarda de revisão;
- despacho supervisionado com propósito, autorização exata e escopada;
- reconciliação e recuperação de recibo;
- planejamento *shadow* com observação qualificada, vínculos e IR v1.

O inventário fica no `current.md`. Faltam três coisas:
1. **Consumir a próxima ação.** Nenhum caminho de hoje leva a primeira ação de um plano até um despacho.
2. **Vincular as ações de revisão no software.** Em `dev.review-cycle@1`, só `request_correction` tem capacidade (`sawe_dev/lifecycle.py`, `default_transitions`); as outras ações de revisão recebem `no_direct_capability` (S-2a).
3. **Qualificar o caminho guiado no artefato instalado.**

## 3. O passo guiado

### 3.1 Sequência de um passo

1. **Proposta.** A pessoa pede o próximo passo de uma Work Unit para um objetivo. O SAWE faz uma leitura nova, calcula o plano com os vínculos sempre conferidos e, se as guardas do §3.2 valem, apresenta a **proposta** (§3.2.1) com o seu **digest**. Nada é escrito.
2. **Confirmação.** A pessoa confirma aquela proposta, citando o seu digest, e fornece a autorização que a política do domínio exige para aquele despacho: exata ou escopada, nas regras que já existem. A confirmação é consentimento ao passo, não autorização. A autorização continua sendo do despacho.
3. **Reconferência imediatamente antes do efeito.** O SAWE lê de novo, recalcula o plano e a proposta, e confere:
   - as guardas do §3.2;
   - que o digest da proposta recalculada é o confirmado, o que inclui o fundamento observado (§3.2.1);
   - a política e a autorização do despacho, que cobre exatamente os parâmetros materiais.

   Se qualquer campo coberto pelo digest mudou, o efeito é **recusado sem tentativa gravada**, e a resposta traz a nova proposta para uma nova confirmação. Isso vale mesmo quando a ação, os parâmetros e o grant continuam iguais. A reconferência reduz a janela, mas não forma transação com o fornecedor externo: a guarda de revisão do journal e a reconferência do host na reserva continuam necessárias.
4. **Efeito.** O despacho segue pelo caminho existente: `Context.perform`, política, reserva, tentativa e journal. Com ele, o fundamento do passo é gravado (§3.4).
5. **Observação.** O fim do worker é só `worker_completed`. O efeito é julgado, por releitura, pelo contrato de efeito aplicável à capacidade; no domínio de software, pelo contrato do propósito. Sem prova, o SAWE se abstém. Uma resposta incerta fica `uncertain` e só é recuperada por nomeação humana (S-1b3), sem repetição.
6. **Próximo plano.** Só quando a operação do passo anterior não está mais pendente o plano é recalculado e uma nova proposta pode existir. Enquanto ela está pendente, a resposta é abstenção com a razão (`conflicting_operation_pending` e afins).

Um **bloqueio** é sempre apresentado do mesmo modo: o estado do plano (`abstain`, `invalid_model`, `search_limit`, `unsolvable_in_model` ou `goal_satisfied`), as razões com código e, se houver, a operação pendente que o explica e o comando que a pessoa pode usar (`operation track`, `reconcile`, `operation recover`).

### 3.2 Guardas do passo

Todas são lidas da mesma resposta de planejamento e da mesma leitura:
- `status` é `plan_found`, e não há razão de abstenção;
- `bindings_status` é `complete`; neste caminho, a conferência dos vínculos é sempre ligada;
- a primeira ação concorda com `propose` no mesmo snapshot (`agree`); uma divergência é recusa;
- a primeira ação é observadamente elegível, isto é, não depende de efeito previsto (`predicted_only`), e não é `human_only`. Uma ação `human_only` nunca é despachada por este caminho.

#### 3.2.1 O que a confirmação identifica

O **digest da proposta** é o SHA-256 do JSON canônico de um objeto versionado (`sawe.guided-proposal@1`, formato fixado em G-1) que contém:
- a **Work Unit**: domínio e identificador da unidade;
- o **objetivo** do plano;
- o **catálogo** (`id@versão`) e `action_bindings_sha256`;
- a **ação**, a capacidade e, quando o domínio usa propósito, o propósito;
- o **alvo** e os **parâmetros materiais** que o domínio deriva da ação;
- o **fundamento observado**: a projeção canônica da leitura qualificada que sustenta o plano.

O fundamento observado contém:
- cada fato qualificado com seu valor e a evidência que o sustenta (fonte e revisão);
- cada fonte com identificador, tipo, revisão e escopo;
- o snapshot.

Ficam de fora campos voláteis que não mudam o significado, como horários. O `current` das fontes também fica de fora, porque uma fonte não corrente já é abstenção pelas guardas.

A projeção é **conservadora**: toda a leitura qualificada da Work Unit entra nela, e não só os fatos que a primeira ação exige. Reduzi-la exige provar, por oráculo, que a parte omitida não muda o passo. Enquanto isso não estiver provado, qualquer mudança de fonte é material.

Três coisas continuam separadas:
- a **confirmação**, que é o consentimento da pessoa a este passo e se identifica pelo digest;
- a **autorização**, que é a validade do grant para os parâmetros do despacho, nas regras de hoje;
- o **frescor**, isto é, as fontes ainda serem as lidas, conferido pelas guardas e pela reserva.

Um grant válido não substitui uma nova confirmação quando o fundamento muda, e uma confirmação válida não substitui o grant.

**Oráculos para G-1 (critérios de aceite, não testes desta SEP):**
1. A mesma ação e os mesmos parâmetros, mas outro objetivo ou outra Work Unit: recusa antes do efeito, sem tentativa gravada.
2. A mesma ação e os mesmos parâmetros, mas uma revisão de fonte do fundamento alterada: recusa antes do efeito, sem tentativa gravada.
3. Todos os campos cobertos iguais: a confirmação continua válida, e o despacho segue para a política e o grant.

### 3.3 Retomada

O plano não é estado de workflow: ele não é guardado e é recalculado depois de cada passo e de cada retomada, a partir do journal e de novas leituras. A aceitação exercita quatro interrupções:
1. entre a reserva e a chamada;
2. entre a chamada e o recibo: a tentativa fica `uncertain` e só é recuperável por nomeação humana, sem repetição;
3. depois do fim do worker e antes do julgamento;
4. depois de um efeito provado e antes do próximo plano.

### 3.4 Fundamento gravado (auditoria)

Com cada operação guiada, na mesma transação da reserva, o SAWE grava um registro versionado (`sawe.guided-basis@1`, formato e limite de tamanho fixados em G-1) com:
- a **proposta confirmada** inteira (§3.2.1) e o seu digest. Assim, os valores dos fatos qualificados, as fontes, as revisões e o snapshot usados no passo ficam normalizados ao lado do resto;
- o **documento IR v1** completo, em JSON canônico, com o seu digest e os digests de domínio e problema. A IR descreve o modelo e não carrega proveniência; a proveniência vem da proposta;
- a lista de vínculos da ação e `action_bindings_sha256`;
- as versões e o digest das regras que julgaram a leitura;
- a identidade e a versão do catálogo, e a versão do pacote `sawe-engine`;
- a referência da autorização aplicada: `authority_id` e o seu digest. O grant em si não é gravado.

**O que isso permite.** Depois, é possível **explicar a decisão**: que fatos, com que valores, de que fontes e revisões, sob que catálogo, vínculos, regras e IR, levaram àquele despacho. Catálogo, regras e código são verificáveis contra a tag e a wheel daquela versão, pelos digests gravados.

**O que isso não permite.** Não é possível obter de novo os **bytes originais** das fontes. HEAD, base, publicações e comentários no fornecedor, e os arquivos locais de um domínio, podem mudar ou desaparecer. Uma revisão gravada é uma referência, não uma cópia. Quando uma auditoria precisar consultar a origem, ela depende do fornecedor ou do arquivo: se estes não estiverem disponíveis, a auditoria fica com a explicação normalizada e diz que a origem não pôde ser consultada.

**O que não é gravado.** Documentos, respostas brutas do fornecedor, transcrições e credenciais não entram no journal. Um replay integral exigiria retenção própria, com contrato de segurança de dados, volume e prazo, e isso não é requisito da 1.0.0.

O arquivo de autorização é do operador e é guardado por ele durante o piloto.

### 3.5 Invariantes

Valem os da [SEP-0002 §3](sep-0002-extensibilidade.md#3-invariantes-perante-extensões), e mais estes:
- integração em `main`, tag, wheel instalada e ativação no piloto são fatos distintos, registrados em separado;
- a CLI padrão continua observacional; o caminho guiado de software é composto por um host confiável.

## 4. Piloto de software (opção A)

Este piloto é a V1-05b, posterior à 1.0.0 (V1-D9). O que a 1.0.0 exige no lugar dele é a V1-05a ([§7.1](#71-v1-05a-antes-da-100)).

Em `A11yDevs/acessilia-toolbox`, por host confiável (`sawe_orca.dispatch_pilot` com `sawe_orca.review_pilot`), numa PR real com achado bloqueante corrigível de um parecer arquitetural. São **três operações de escrita externas**, cada uma com a sua autorização:

| # | Operação | Origem | Autorização | Efeito observado | Quando |
| --- | --- | --- | --- | --- | --- |
| 1 | `request_correction` → `dispatch_developer`, propósito `correction` | 1ª ação planejada | Exata, sobre os parâmetros materiais do despacho | Correção na PR, pelo contrato do propósito (HEAD avançado e achados respondidos), por releitura | `operation track` depois do fim do worker |
| 2 | `request_reassessment` → `dispatch_architect`, propósito `reassessment` | 2ª ação planejada, do plano recalculado depois da 1 | Exata ou escopada, na **nova** revisão da PR | Nenhum ainda: o fim do worker é `worker_completed` | — |
| 3 | Publicação do parecer de reavaliação pelo `review_pilot` | Operação separada, não planejada e não contada entre as ações | Própria (R21) | `dev.reassessment@1` só fica `committed`/`proven` depois da publicação e da releitura admissível | `operation track` da operação 2 depois da publicação |

Depois da operação 3, o plano recalculado deve dar `goal_satisfied` para `owed_reviews_reported`, ou um bloqueio explicado e retomável.

**No domínio documental**, `extract` → `validate`, com a meta `validated`, demonstra em CI a independência do núcleo. Isso não implica implantação operacional do exemplo. Ali, a confirmação do passo é o consentimento exigido, e a autorização segue a política do domínio (hoje, só `export_document` pede grant, e ele é `human_only`).

## 5. Metas

As metas têm duas dimensões:
- **tipo:** implementação (código, documentação ou teste novos) ou demonstração (evidência sobre o artefato distribuído);
- **condição:** obrigatória (a release não sai sem ela) ou posterior.

| ID | Meta | Tipo | Condição | Evidência de aceitação |
| --- | --- | --- | --- | --- |
| V1-01 | Superfície pública declarada (§6.1) | Implementação | Obrigatória | Lista explícita na documentação e teste que falha se um comando, código de saída ou campo declarado sumir ou mudar de sentido; instalação da wheel em ambiente limpo. |
| V1-02 | Identidade, proveniência, frescor, revisão e desconhecido preservados | Implementação (qualificação no caminho guiado) | Obrigatória | Matriz adversarial (execução de outra tentativa, fonte obsoleta, concorrência, resposta incerta) contra o passo guiado, sem escrita indevida. |
| V1-03 | Efeitos julgados por contrato; `worker_completed` não é entrega | Implementação no caminho guiado; demonstração nos dois domínios | Obrigatória | Cada passo guiado é julgado pelo contrato de efeito aplicável à capacidade (no documental, o único efeito de cada capacidade, e o contrato `documents.export@1` na exportação; no software, o contrato do propósito); `worker_completed` nunca equivale a entrega; negativos e recuperação preservam a incerteza. |
| V1-04 | Consumo supervisionado da próxima ação (§3) | Implementação | Obrigatória | G-1 e G-2 aceitos em fixtures, com as guardas do §3.2 negadas uma a uma sem tentativa, os três oráculos do §3.2.1 e as quatro retomadas do §3.3. |
| V1-05a | Operação real da candidata, com o ciclo guiado em ensaio e numa reprodução histórica | Demonstração | **Obrigatória:** sem ela, não há release | Os critérios do §7.1, sobre a wheel de um commit integrado. |
| V1-05b | Piloto do §4 | Demonstração | Posterior | Os critérios do §7.2, na primeira PR elegível com achado bloqueante legítimo. |
| V1-06 | Instalação, compatibilidade, upgrade e rollback (§6.2) | Implementação (matriz e testes); demonstração (upgrade) | Obrigatória, inclusive o ensaio de upgrade | Testes da matriz com a wheel candidata e as da 0.9.0; ensaio de upgrade sobre cópia de journal real; entrada "1.0.0" em "Moving between versions". |

## 6. Superfície pública e compatibilidade

### 6.1 Superfície pública (V1-D1)

Estável na 1.0.0, e só isto:

1. **Comandos.** Da CLI do pacote: `domain list|show`, `profile list|show`, `next`, `context`, `operation register|track|associate|show|close|recover`, `status`, `doctor`, `reconcile`, `check`, `dispatch`, `plan` e `model verify`. Também o comando do passo guiado, cujo nome é definido em G-1.
2. **Códigos de saída.** `0` sucesso; `2` negado pela política ou autorização (`status: denied`); `1` erro, `doctor` com verificação falha, `model verify` não `verified` e `operation recover` fora de `list`/`would_recover`/`recover`.
3. **Campos JSON.** Só os que a página da superfície pública (subissue de V1-01) enumerar e o teste fixar. Até lá, nenhum campo é estável por constar no README. Para `plan`, são candidatos `shadow`, `status`, `comparison`, `reasons`, os passos (`action`, `capability`, `stage`, `human_only`, `expected_only`, `predicted_only`), `bindings_status`, `action_bindings_sha256` e os digests de domínio e problema.
4. **Formatos.** Journal, arquivo de autorização, perfil e `domain.json` `schema_version: 1`, nos termos do §6.2.
5. **Identificadores.** Contratos, catálogos e módulos de regras (`id@versão`): um identificador nunca muda de significado.
6. **API Python.** Só o contrato mínimo de composição dos hosts suportados: `sawe.cli.main(argv, runtimes=..., extensions=...)`, os protocolos `Runtime` e `Extension` nos métodos que esses hosts usam, `Composition` e `Context.perform`. A lista exata sai na subissue de V1-01.

**Experimental:**
- os comandos dos hosts piloto (`worker dispatch`, `review publish`) e `demo`;
- o texto PDDL, identificado por digest e sem promessa de bytes;
- o resto da API Python, sem aviso prévio.

**Interno:** os arquivos `.clp` e as tabelas oráculo. Só as versões nos traços são públicas.

### 6.2 Matriz de leitura, migração e rollback (V1-D4)

**Alvo:** a 1.0.0 mantém o journal em `user_version=1`. Se G-1 ou G-2 provarem que isso não é possível, a linha "Journal" muda para uma migração explícita, por nova decisão.

| Dado | A 1.0.0 lê da 0.9.0 | Uma 1.x futura lê das anteriores | A 0.9.0 lê depois de escritas da 1.0.0 | Rollback 1.0.0 → 0.9.0 |
| --- | --- | --- | --- | --- |
| Journal (`user_version=1`) | Tudo: operações, tentativas, eventos (inclusive `receipt_recovered`), unidades e referências, julgadas pelas regras gravadas em cada contrato. | Todo journal escrito por 0.9.0..1.(x−1). Uma mudança de formato só por migração explícita, com cópia prévia e procedimento próprio; a versão antiga nunca é obrigada a ler o novo formato. | Abre o journal. Operações não guiadas, igual a hoje. Operações guiadas: legíveis como despachos com propósito; o evento do fundamento é tratado como de tipo desconhecido. **A verificar** pelo teste C-2. | Encerrar ou reconciliar com a 1.0.0 as operações guiadas abertas antes de voltar; as encerradas continuam legíveis. Se C-2 falhar, o rollback exige restaurar a cópia do journal feita antes do upgrade. |
| Arquivo de autorização | Sem mudança: grants exatos e escopados da 0.9.0 valem iguais. | Campos novos só com versão nova do formato; os anteriores continuam válidos. | Sem mudança: a 1.0.0 não acrescenta campo ao grant (a confirmação do passo não fica no grant). | Nada a fazer. |
| Perfil (`schema_version: 1`) | Sem mudança. | A 1 continua lida; campos novos só com nova `schema_version`. | Um perfil com `"planning": "dev.review-cycle@2"` é recusado pelo `plan` da 0.9.0 (catálogo desconhecido); o resto do perfil é lido. | Voltar o perfil para `@1`. |
| Catálogo `dev.review-cycle@1` | Lido com a mesma semântica e os mesmos digests. | Mantido legível enquanto houver operação que o cite. | — | — |
| Catálogo `dev.review-cycle@2` | — | Mantido como o `@1`. | Desconhecido (ver Perfil). | Ver Perfil. |
| Contratos e módulos de regras | Lidos e julgados. | Um `id@versão` nunca muda; versões novas convivem. | Contrato com versão de regra que a 0.9.0 não conhece: deixado sem julgamento (`rules_not_supported`), como nas versões anteriores. | Reconciliar com a 1.0.0 antes de voltar. |
| IR `sawe.planning-ir@1` | Lida e verificada (`model verify`). | A v1 continua verificável em toda 1.x. | Lida, se o `@2` continuar proposicional (v1). | — |
| Texto PDDL | Sem promessa. | Sem promessa. | Sem promessa. | — |

**Testes, com a wheel candidata e a wheel da 0.9.0:**
- C-1: a 1.0.0 abre e julga um journal escrito pela 0.9.0;
- C-2: a 0.9.0 abre um journal com operações guiadas escritas pela 1.0.0 e se comporta como a matriz diz;
- C-3: grants da 0.9.0 são aceitos pela 1.0.0;
- C-4: perfis `@1` dão as mesmas respostas nas duas versões;
- C-5: o perfil `@2` é recusado pelo `plan` da 0.9.0 sem alterar o journal.

## 7. Critérios do piloto (V1-05)

O piloto do §4 depende de um parecer arquitetural encontrar um achado bloqueante, o que ninguém pode agendar. Defeito não se injeta para provocá-lo, e um achado não bloqueante não abre o ciclo: `request_correction` exige `correctable_blocking_findings_present`. Por isso a V1-D9 divide a V1-05: antes da 1.0.0, o ciclo guiado é exercitado de verdade numa reprodução histórica; numa Work Unit em andamento, depois.

### 7.1 V1-05a, antes da 1.0.0

1. A wheel é construída de um commit integrado identificado e instalada num ambiente dedicado. Commit, tag, wheel, instalação e ativação são registrados em separado.
2. **Operação real.** Numa Work Unit real em `A11yDevs/acessilia-toolbox`, a candidata despacha `implementation`, `technical_review` e `architectural_review` e publica os dois pareceres pelo `review_pilot`. Cada despacho e cada publicação têm a sua autorização, e cada operação fica `committed`/`proven` por releitura. Nenhum `worker_completed` é apresentado como entrega.
3. **Leitura guiada real.** Na mesma Work Unit, com os pareceres publicados e antes do merge, o passo guiado sem `--live` calcula o plano sobre os relatórios reais. A resposta é guardada, e nada é escrito.
4. **Ciclo guiado em ensaio.** Sobre a wheel instalada, e não sobre `src/`, com Orca e GitHub simulados, passam os testes do passo guiado de software: as três operações do §4 com as três autorizações, o plano recalculado, a reavaliação `committed`/`proven` só depois da publicação, `goal_satisfied` e o fundamento (§3.4) de cada operação guiada. Nenhum teste é pulado.
5. No mesmo ensaio, autorizações inválidas e confirmações que não correspondem à proposta são recusadas sem tentativa gravada.
6. **Ciclo guiado real em reprodução histórica.** Uma PR nova em `A11yDevs/acessilia-toolbox` reabre, sem alterar o código, um estado que um parecer arquitetural bloqueou, com base própria, e é fechada sem merge. Nela:
   - os dois pareceres são novos, e o achado histórico pode ser informado ao arquiteto, que o verifica com veredito livre;
   - antes do primeiro efeito, uma autorização e uma confirmação erradas são recusadas sem tentativa gravada;
   - a correção e a reavaliação são propostas pelo passo guiado e despachadas a workers reais, e a reavaliação é publicada em separado, cada operação com a sua autorização;
   - o plano é recalculado sobre os relatórios reais, as operações ficam `committed`/`proven` por releitura, e o resultado é `goal_satisfied`;
   - o registro diz que é uma reprodução, se o achado foi informado e se o desenvolvedor consultou a correção original.
7. Uma incerteza, se surgir, é recuperada por nomeação humana ou fica bloqueada e explicada, sem repetição.
8. O registro e as notas da release dizem o que **não** foi comprovado: o ciclo guiado numa Work Unit em andamento, em que o bloqueio surge sem o achado ser informado e a correção segue para o merge.

### 7.2 V1-05b, posterior

O piloto do §4 roda na primeira PR elegível em que um parecer arquitetural tenha achado bloqueante legítimo e corrigível, com a versão então publicada ou com uma **candidata qualificada** de uma versão posterior (V1-D10). Um defeito encontrado nele é corrigido numa versão posterior ou, se o piloto usa uma candidata, na candidata seguinte.

**Com uma candidata:**
- as três operações do §4 usam a mesma wheel, identificada pelo SHA-256. Um ciclo interrompido por defeito da candidata fica como registro parcial e não é completado com outra;
- a evidência vale para a versão final se os arquivos dos pacotes nas duas wheels são idênticos byte a byte. Se uma candidata posterior mudar o pacote, o mantenedor decide, com uma análise do impacto por critério, se a evidência ainda vale, e o registro diz em que candidata o ciclo rodou;
- a candidata não é release, e fazer o piloto com ela não a promove.

**Ocasião legítima.** A PR existe por necessidade do projeto e pediria o parecer mesmo sem o piloto. Nenhum defeito é introduzido, o achado não é informado ao arquiteto, e a tarefa dele não cita o piloto nem o interesse em um bloqueio. Uma reprodução histórica não atende a esta meta. Enquanto não houver ocasião, a meta continua aberta: o tempo decorrido não a cumpre nem a dispensa.

Critérios:

1. A wheel é construída de um commit integrado identificado e instalada num ambiente dedicado. Commit, tag, wheel, instalação e ativação são registrados em separado.
2. Uma Work Unit real em `A11yDevs/acessilia-toolbox`.
3. As duas ações planejadas e a publicação separada do §4, cada uma com a sua autorização. O plano é recalculado depois da operação 1 e depois da 3.
4. O efeito de reavaliação fica `committed`/`proven` por releitura depois da publicação. Nenhum `worker_completed` é apresentado como entrega.
5. Antes do primeiro efeito, uma recusa provocada de propósito (por exemplo, uma autorização de outra revisão ou uma proposta confirmada que não é mais a recalculada), sem tentativa gravada.
6. Uma incerteza, se surgir, é recuperada por nomeação humana ou fica bloqueada e explicada, sem repetição.
7. O resultado é `goal_satisfied`, ou um bloqueio explicado e retomável. O registro traz o fundamento (§3.4) de cada operação guiada.
8. O registro mostra que o bloqueio surgiu sem o achado ser informado, e que a correção seguiu para a decisão humana de merge, com o resultado dela. A decisão é livre.

Os oito valem juntos. Um bloqueio explicado e retomável (item 7) é um resultado intermediário legítimo, mas não cumpre a meta enquanto o item 8 não tiver evidência.

## 8. Decisões (fechadas pelo mantenedor em 21/12/2026; V1-D9 em 23/12/2026; V1-D10 em 28/12/2026)

| ID | Decisão |
| --- | --- |
| V1-D1 | Superfície pública do §6.1: só o contrato mínimo da API; os campos JSON são estáveis só depois de enumerados e testados. |
| V1-D2 | Execução guiada e supervisionada obrigatória na 1.0.0, no recorte do §3. Piloto na opção A (§4); a publicação é uma terceira operação separada e autorizada. |
| V1-D3 | Software em `A11yDevs/acessilia-toolbox`, por host confiável; documentos em CI, sem implantação; `A11yDevs/acessilia` fora da release. |
| V1-D4 | A matriz do §6.2. Nenhuma promessa de que uma versão antiga leia dados futuros além do que a matriz diz. |
| V1-D5 | A classificação do §5, em duas dimensões; V1-05 e o upgrade de V1-06 são demonstrações obrigatórias. |
| V1-D6 | O fundamento do §3.4 é gravado com cada operação guiada: a explicação normalizada fica no journal, e as fontes externas e os arquivos locais ficam só por referência. O plano não é persistido como estado. |
| V1-D7 | Catálogo `dev.review-cycle@2`. O lugar canônico do vínculo ação → capacidade → propósito é a **declaração da transição** no domínio, onde a capacidade já vive hoje (`request_correction`, transições documentais). O catálogo continua referindo transições por nome e acrescenta só efeitos esperados e metas, sem precondições. As transições vinculadas do `@2` valem só para perfis que optam por ele, e o `@1` mantém leitura, semântica e digests. `human_only` não é despachado. |
| V1-D8 | Distribuição: a 0.9.0 é qualificada e publicada pelos seus próprios critérios antes da 1.0.0. A 1.0.0 é distribuída por tag e wheel, e PyPI não é requisito. Integrar código, criar tag ou instalar a wheel não declara a release pronta. |
| V1-D9 | (23/12/2026) A V1-05 é dividida. V1-05a, obrigatória: operação real da candidata, leitura guiada real e ciclo guiado em ensaio sobre a wheel instalada e com workers reais numa reprodução histórica (§7.1). V1-05b, posterior: o piloto do §4 (§7.2). Emenda a V1-D2, quanto ao piloto antes da release, e a V1-D5. A execução guiada continua obrigatória na 1.0.0, e o limite do §7.1, item 8, é declarado. |
| V1-D10 | (28/12/2026, ratificada no merge da [#156](https://github.com/A11yDevs/sawe/pull/156)) A V1-05b pode ser feita com uma candidata qualificada de uma versão posterior, além da versão publicada. O §7.2 passa a dizer o que é uma ocasião legítima, quando a evidência vale para a versão final e, no critério 8, o que já faltava comprovar pelo §7.1, item 8. Emenda a V1-D9 só nisso: a V1-05b continua posterior à 1.0.0, os sete critérios anteriores não mudam, e nada na 1.0.0 é reaberto. |

## 9. Fechamento

1. Cada meta do §5 aponta, na issue épica, para issue, PR integrada, testes, tag/wheel, instalação e evidência.
2. Os riscos aceitos e os limites conhecidos ficam registrados, inclusive o de que observação externa e escrita local não formam uma transação e o do §7.1, item 8.
3. Um commit integrado e a sua wheel são qualificados contra a matriz do §6.2 e os critérios do §7.1.
4. O mantenedor declara a 1.0.0 concluída, com o estado de cada meta e das exceções.

## 10. Rastreamento

A issue épica [#88](https://github.com/A11yDevs/sawe/issues/88) acompanha as entregas, com as subissues, em ordem de dependência:
- [#89](https://github.com/A11yDevs/sawe/issues/89) G-1, passo guiado e prova documental;
- [#90](https://github.com/A11yDevs/sawe/issues/90) G-2, catálogo `@2`, host de software e publicação separada;
- [#91](https://github.com/A11yDevs/sawe/issues/91) superfície pública (V1-01);
- [#92](https://github.com/A11yDevs/sawe/issues/92) compatibilidade e rollback (V1-06);
- [#93](https://github.com/A11yDevs/sawe/issues/93) G-3, piloto (V1-05a e V1-05b).

A [#73](https://github.com/A11yDevs/sawe/issues/73) continua ligada à 0.9.0.

**Regra editorial:** esta SEP muda por decisão de escopo ou de critério. Progresso, SHAs, CI e listas de PRs ficam na issue épica e no `current.md`.
