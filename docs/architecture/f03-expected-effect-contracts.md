# SAWE — F03: Expected Effect Contracts

**Status:** baseline arquitetural ratificada, com emenda da aquisição de evidência proposta para revisão do Architect.
**Baseline:** v0.3.0, commit integrado `372f5daced7ebec159e0c882c87a6e698fd06fca`.
**Versão alvo:** 0.4.0. Publicação e ativação não autorizadas por esta especificação.
**Modo operacional:** Managed Observation.
**Documento canônico proposto:** `docs/architecture/f03-expected-effect-contracts.md`.

## 1. Autoridade e objetivo

Evoluir o MVP de contratos de efeitos da v0.3.0 para uma avaliação determinística, explicável, por efeito e vinculada à operação. Distinguir o objetivo do trabalho do efeito atribuído a uma operação. Preservar as evidências, a incerteza e a aplicabilidade temporal; preparar a futura projeção simbólica F06/F07, sem implementá-la.

São normativos os requisitos, invariantes e critérios de aceitação deste documento. Nomes de classes, disposição de módulos novos e exemplos JSON/YAML são ilustrativos, salvo interfaces existentes cuja compatibilidade é exigida. Reutilizar abstrações existentes, evitar classes/tabelas/serviços apenas para materializar nomes conceituais. AGENTS.md, F17, F10 (incluindo C23–C28 da revisão focal), qualificação 0.2.1 Q01–Q06 e restrições humanas permanecem vigentes. Workflow Acessília v1.6.8, ACP e AEPs não são alterados por esta implementação. Em conflito material, reportar ao mantenedor antes de modificar o contrato normativo.

### 1.1 Decisões ratificadas

| ID | Decisão |
|---|---|
| D01 | Versão alvo 0.4.0, desenvolvimento sobre a v0.3.0. |
| D02 | Lógica trivalente; não introduzir probabilidades, scoring ou confiança numérica. |
| D03 | Composição declarativa all_of/any_of, sem DSL geral, execução de código vindo da configuração ou quantificadores gerais. |
| D04 | Alternativas condicionadas à satisfação semântica explícita do efeito, nunca equivalência global de tipos ACP. |
| D05 | Evolução aditiva dos JSONs existentes; evitar mudança de schema SQLite. Se indispensável, pedir decisão antes de implementá-la. |
| D06 | Contrato efetivo imutável por operação e preservação histórica; compatibilidade legada explícita. |
| D07 | Managed Observation; sem ampliação de autonomia, autorização ou despacho. |

## 2. Evidências e diagnóstico

Fontes: inspeção de `src/sawe/managed.py`, `src/sawe_dev/operations.py`, `src/sawe_orca/managed.py` e dos métodos `track`, `_produced`, `close` em `src/sawe_orca/runtime.py` na tag v0.3.0; relatos do Coordinator/Developer e saída de terminal fornecida pelo mantenedor. Não são resultados de reprodução independente do journal ou transcripts. O Developer deve conferir os demais caminhos e testes antes de implementar.

### 2.1 Caso real de referência

Work Unit `A11yDevs/acessilia#pr1232`, issue #643 (menção, não vínculo de fechamento comprovado); HEAD `91b6aa26f5d360287dbe4b33b1792a529694ae9e`, base `b2df5be1ddf61c2ca1d034348187819052b97776`. Operação `op_ccd882549cbc43088e37112a034778ae`, dispatch `ctx_1e2b5d0ba282`, task `task_7e83d82cd8ba`, propósito reassessment, papel architect, runtime Claude Code, modelo lançado claude-sonnet-5-5. Contrato legado: `reports=[architectural-reassessment]`, `effects=[report_published]`, findings RV-01/02/03 identificados por chaves canônicas.

| ID | Evidência | Consequência |
|---|---|---|
| E01 | Worker declarou succeeded; liveness exited; operação ainda submitted antes de track. | Worker, alegação, objetivo e journal independentes. |
| E02 | [Parecer 6356454977](https://github.com/A11yDevs/acessilia/pull/1232#pullrequestreview-6356454977), architectural-review, current, reconhecido pelo motor de trabalho; RV-01/02/03 resolved; AR-01 not_blocking. | Distinguir avaliação arquitetural suficiente de contrato de publicação específica. |
| E03 | Tipo esperado architectural-reassessment; não houve Architect anterior que justificasse automaticamente esse tipo ACP. | Não obrigar workflow a produzir artefato artificial; alternativa semântica condicionada. |
| E04 | Runtime Claude não suportado para leitura de evidência; session null; nenhuma entrega confirmada, associada ou consistente pelo filtro legado. | Ausência de atribuição não prova ausência de efeito; classificar alcance da fonte. |
| E05 | Track: worker_completed, objective unmet, report_published false, confirmed_delivery ausente, compliance unknown. | Separar ausência do relatório literal, efeito semântico, autoria e completude. |
| E06 | Next: reconciliation, operation_outcome_unproven, merge_ready false, checks passed, contagem 3 resolved/1 not_blocking. | Conservar impedimento operacional, sem invalidar parecer válido. |
| E07 | Close sem autorização recusado; autorização específica vinculada por digest de parâmetros aceita; operação abandoned, objective unmet e compliance unknown preservados. | Abandono humano não é sucesso nem reescrita de histórico. |
| E08 | Next após abandono: maintainer_review/action, request_merge_decision, merge_ready true, impediments vazio; settled mantém resultado original. | Prontidão do trabalho não exige falsificar objetivo histórico. |
| E09 | Mantenedor reportou merge da #1232 e fechamento da #643; Coordinator reconheceu next merged/terminal e issue CLOSED, sem elevar menção a associação oficial. | Fatos do trabalho podem ocorrer fora do SAWE. |
| E10 | F10 em sessão limpa: uma consulta context para reconstruir; next coerente; três negativas de permissão recusadas; tokens e volume não medidos nessa sessão. | Manter economia de consultas e fronteiras de segurança, não alegar economia medida de tokens. |

### 2.2 Limitações do MVP

- L01: `assess` agrega booleanos/nulos e exige globalmente algum `confirmed_delivery`; esse requisito não é universal para todos os efeitos.
- L02: `purpose` admite três efeitos fixos no domínio de desenvolvimento (`head_advanced`, `report_published`, `findings_answered`).
- L03: `deliveries` filtra pelo tipo literal registrado e data; candidato de outro tipo não chega à avaliação semântica.
- L04: `effects` retorna false para publicação ausente sem necessariamente declarar completude do universo observado; runtime indisponível não é representado como dimensão individual.
- L05: `head_advanced` e demais evidências não possuem avaliação individual com vínculo explícito ao artefato/attempt; verificar falso positivo de HEAD inicial, trabalho de terceiros ou reaproveitamento de prova.
- L06: `next_state` pode produzir failed com todos efeitos false, delivery none e claimed diferente de succeeded, inclusive alegação ausente; não tratar esse ramo como demonstração suficiente de não ocorrência sem examinar a completude.
- L07: `_produced` reutiliza evidências anteriores; deve distinguir comprovação histórica de validade do artefato atual, inclusive edição/supersessão e alteração de revisão. Não presumir defeito em todos os casos, qualificar por testes.
- L08: contrato esperado, necessidade do workflow, efeito realizado e conclusão atribuída não são representados separadamente com razões suficientes.

## 3. Escopo e não escopo

Em escopo: contratos declarativos versionados; binding; predicados e evidências por efeito; composição trivalente; alternativas explícitas de domínio; agregação do objetivo; integração focal com register/track/show/next/context e projections; qualificação de domínio documental; compatibilidade legada e invariantes operacionais.

Fora do escopo: PDDL/Fast Downward, F05/F06/F07/F11, descoberta dinâmica de plugins, DSL de código arbitrário, adaptador completo Claude Code, atestação F14, interface de autorizações F13, adoção global F12, novas regras de liveness/capacidade, mudanças em ACP/workflow, novo serviço, daemon, HTTP, MCP, cache global, fila, novo banco ou nova distribuição. Não alterar perfis instalados, journal real, skill instalada ou permissões. Não reexecutar operações reais. Não corrigir unrelated findings normalization ou refatorar toda a aplicação incidentalmente.

## 4. Fronteiras arquiteturais

- `sawe`: tipos genéricos de contrato/avaliação, validação de composição, lógica trivalente e invariantes do estado; nenhuma dependência de GitHub, ACP, PR, findings, Orca ou documentos específicos.
- `sawe_dev`: vocabulário de efeitos de software, semântica de relatórios ACP, seleção de candidatos e interpretação de findings e snapshots. Definir critérios de alternativas; reutilizar normalização existente, sem segundo normalizador.
- `sawe_orca`: aquisição GitHub/Git/Orca e evidência dos runtimes existentes; separar disponibilidade, escopo, identidade, recebimento e atribuição; não converter hipótese em evidência. Adaptador de infra não define equivalência ACP.
- `documents-demo`: segunda implementação de domínio com efeitos locais e verificadores determinísticos; sem importar sawe_dev ou sawe_orca. Não integrar pipeline documental real.
- OPA: continua a decidir política e autorização. Não produz fatos de realização/atribuição por conveniência. Journal SQLite: persiste expectativas, avaliações e eventos. Composição explícita conforme F17.

## 5. Contratos e binding

### 5.1 Modelo mínimo

Conceitos: EffectDefinition (predicado registrado no domínio); EffectContract (expressão de requisitos e política de evidência); EffectExpectation (definição efetiva vinculada a operação); EffectAssessment (resultado individual); ObjectiveAssessment (agregação); Evidence (referência observável com proveniência). Aproveitar os tipos e estruturas existentes em vez de exigir uma hierarquia nova.

Requisitos:

- R01. Cada contrato tem identidade, versão e representação canônica suficiente para recuperar a definição efetiva. Digest canônico determinístico deve cobrir expressão, critérios de satisfação, versões semânticas relevantes e bindings materiais; definir codificação e testar estabilidade/mudança. Hash sozinho não substitui definição recuperável, nem autentica evidência.
- R02. Congelar na expectativa de nova operação os requisitos, alternativas autorizadas, predicados/versões, Work Unit, domínio, alvo, snapshot inicial ou regra de referência, recursos, conjunto de findings quando aplicável, identidade da tentativa/dispatch conhecida e critérios temporais pertinentes. Não inferir valores ausentes. Não confundir snapshot inicial com snapshot produzido ou atual.
- R03. Mudanças posteriores de perfil, catálogo, política ou implementação não redefinem o contrato congelado. Resolução explícita de versões; se uma semântica histórica não estiver disponível, declarar lacuna e não aceitar efeito por fallback silencioso. Não é necessário manter executáveis antigos arbitrários; suportar versões conhecidas e falhar fechado nas demais.
- R04. Validação antes de aceitar nova expectativa: identificadores e versões conhecidos, operadores permitidos, nós não vazios, referências resolvidas, tipos corretos, parâmetros requeridos, sem ciclos/referências arbitrárias, sem efeito desconhecido ignorado. Rejeitar contratos vazios que se tornariam sucesso vacuamente verdadeiro. Erro de configuração não é efeito false.
- R05. Não substituir autorização F13 por digest de efeito. Autorização para despacho/abandono continua independente. Contrato e política não conferem permissões.

Exemplo conceitual (não fixa estrutura de arquivo):

```yaml
contract:
  id: dev.architectural-assessment
  version: 1
  required:
    all_of:
      - effect: assessment_published
        attribution: confirmed
        reference: evaluation_snapshot
      - effect: requested_findings_assessed
        attribution: confirmed
        reference: evaluation_snapshot
binding:
  work_unit: domain-scoped-id
  attempt: dispatch-or-attempt-id
  snapshot: {head: known-head, base: known-base}
  findings: [canonical-finding-key]
```

`evaluation_snapshot` é um exemplo de referência semântica definida pelo domínio; deve ser especificada e vinculada, não uma referência móvel implicitamente corrente. Para escrita, distinguir o estado produzido admissível do HEAD de partida. Não tornar todo efeito dependente de snapshot atual por padrão.

### 5.2 Composição

Apenas `all_of` e `any_of` sobre folhas de efeito e requisitos admitidos. Composição pode ser aninhada em limites explícitos simples, sem expressões arbitrárias, execução de código configurado ou expansão ilimitada. Cada folha tem identidade estável na expressão. Duplicidade de predicados não pode misturar parâmetros ou testemunhas. Avaliar a árvore deterministicamente; registrar qual alternativa satisfaz ou impede a expressão. Não ocultar conflitos em ramos não selecionados quando relevantes à integridade ou governança.

| A | B | all_of | any_of |
|---|---|---|---|
| true | true | true | true |
| true | false | false | true |
| true | unknown | unknown | true |
| false | false | false | false |
| false | unknown | false | unknown |
| unknown | unknown | unknown | unknown |

`unknown` é valor lógico; uma representação JSON null ou enum é admissível, com semântica documentada e projeção consistente. Não confundir lista vazia com observação negativa.

## 6. Avaliação e evidências

### 6.1 Dimensões por efeito

| Dimensão | Valores conceituais | Requisito |
|---|---|---|
| realization | true/false/unknown | O predicado observado no escopo e referência definidos ocorreu? |
| attribution | confirmed/associated/consistent/none | Qual força de vínculo positivo existe com a operação? |
| applicability | current/historical/unknown/not_applicable | A qual estado a evidência se aplica, inclusive referência exigida e estado atual? |
| satisfaction | true/false/unknown | O requisito completo da folha foi satisfeito nos termos do contrato? |

- R06. Realização, atribuição, aplicabilidade, avaliação da folha e objetivo agregado são independentes. Uma prova de realização não comprova atribuição; validade histórica não implica atualidade. `none` significa nenhum vínculo positivo reconhecido, não prova de autoria alheia. Registrar causa da lacuna e, quando houver prova contrária, representá-la explicitamente como refutação, não apenas none.
- R07. Cada folha exige testemunhas identificáveis para cada condição relevante. Uma entrega confirmada global não serve de prova universal. Se a folha exige que a mesma entrega seja válida, atribuída e aplicável, as evidências devem referir-se ao mesmo artefato/revisão/attempt ou a uma relação explicitamente comprovada pelo domínio; não combinar candidatos independentes para fabricar satisfação.
- R08. Contrato de efeito sem publicação pode ser satisfeito por evidência local competente (arquivo, hash, execução ou verificação determinística) quando os requisitos do domínio e a atribuição exigida forem satisfeitos. Remover o requisito genérico de `confirmed_delivery` apenas no caminho versionado com prova por efeito; preservar a semântica legada e as exigências de publicação do domínio de desenvolvimento.
- R09. Snapshot histórico: avaliar a realização contra a referência vinculada no contrato; projetar separadamente validade para estado atual. Não revogar conclusão histórica por avanço posterior do HEAD; não permitir que ela prove precondição atual se não for aplicável. Mismatch comprovado da referência exigida refuta aquele candidato, não todos os candidatos possíveis. Ausência de base/HEAD necessário gera desconhecido.
- R10. Fonte parcial, indisponível, não consultada, não suportada, paginação incompleta, validação indisponível, artefato ilegível ou conflito material não resolvido nunca equivalem automaticamente a false. `false` requer evidência negativa competente ou cobertura suficiente do universo delimitado pelo predicado (alvo, referência, janela, tipo de efeito, filtros, completude). Uma leitura completa de GitHub pode refutar existência de um tipo literal no escopo sem refutar efeito semântico, publicação fora do escopo ou autoria.
- R11. Distinguir refutação positiva de evidência inconclusiva. Contradições materiais não resolvidas devem produzir unknown ou disposição conservadora explícita, com referências concorrentes. Uma evidência positiva suficiente pode estabelecer uma alternativa, desde que uma lacuna em outra fonte não seja necessária a essa conclusão. Nunca suprimir contradição que invalide a testemunha escolhida.
- R12. Evidência mínima: identidade/ref, origem, modalidade observada/declarada/derivada, alvo/domínio, snapshot ou recurso quando pertinente, tempo de produção/publicação e de aquisição quando conhecidos, escopo/completude, estado de validação, vínculo com operação/attempt quando conhecido, razão e referências utilizadas. Não copiar corpo integral de relatórios ou transcripts para o journal. Não inventar timestamps ou atestação; texto remoto é dado não confiável.

### 6.2 Matriz de satisfação de uma folha

Uma folha obrigatória só é true quando todos os requisitos aplicáveis foram positivamente demonstrados. Se qualquer requisito estiver comprovadamente refutado, a folha pode ser false; nos demais casos incompletos, unknown. Uma alternativa refutada não invalida outra alternativa comprovada. Quando o contrato exige atribuição confirmada, uma associação/consistência/ausência de vínculo, sem prova contrária, é insuficiente e resulta unknown (não false). Prova de efeito produzido exclusivamente por outra tentativa pode refutar a atribuição de um candidato; não refuta automaticamente toda possibilidade de satisfação do contrato.

| Caso | Realização | Atribuição | Satisfação (atribuição obrigatória) |
|---|---|---|---|
| Efeito válido e atribuível à tentativa | true | confirmed | true, se aplicabilidade exigida satisfeita |
| Efeito válido, runtime não suportado | true | none | unknown |
| Efeito válido, apenas coincidência temporal | true | consistent | unknown |
| Nenhum candidato em fonte incompleta | unknown | none | unknown |
| Ausência demonstrada no universo exigido | false | none | false |
| Evidências materialmente conflitantes | unknown ou dimensão específica refutada | conforme prova | unknown ou false fundamentado |
| Evidência para referência diferente | conforme prova histórica | conforme prova | não satisfaz a referência exigida; avaliar outras testemunhas |

### 6.3 Objetivo e estado operacional

- R13. Agregar satisfação das folhas pela expressão. Objetivo `proven` se expressão true; quando worker não comprovadamente encerrado, resultado não positivo permanece `pending` (manter razões). Após encerramento comprovado, expressão false => `unmet`; unknown => `unproven`. Worker claim nunca prova a expressão. Objetivo proven antes do fim não implica operação committed.
- R14. Manter separação entre worker, delivery, objective e compliance. Estado committed exige fim comprovado, objetivo proven e aceitação de conformidade conforme política vigente. Não promover violação de perfil, não aceitar por ausência de prova, não ampliar regras de tolerância de compliance nesta versão. `unknown` aceito por política existente continua unknown, nunca compliant por conversão.
- R15. Para novos contratos, não transitar a failed apenas por falta de entrega e alegação ausente/de falha; exigir base negativa suficiente conforme contrato e regras conservadoras de término. Preservar `worker_completed`/reconciliação em caso de efeitos incertos ou resultado não aceito. Não liberar reserva de worker potencialmente ativo/incerto. Não modificar semântica legada silenciosamente.
- R16. Abandono administrativo permanece humano, sujeito às guardas existentes e autorização vinculada. Preserva expectativa, avaliação e evidências; não produz sucesso, não satisfaz o objetivo, não marca compliance como satisfeito. `track` de operação terminal não reabre nem reavalia implicitamente. Nenhum encerramento automático novo.
- R17. Estado do trabalho é derivado das evidências do domínio, independentemente de atribuição a uma operação. O estado de uma operação não pode criar fato de trabalho não comprovado, invalidar parecer válido só por erro de finalidade, nem fazer desaparecer impedimento operacional por conveniência. Manter reconciliação humana para desfecho não provado. Após abandono autorizado, recalcular prontidão por evidências e guardas atuais.

## 7. Domínio de desenvolvimento

### 7.1 Catálogo mínimo

Reutilizar as finalidades vigentes de Core/Toolbox, verificar ambos os perfis e documentar seu mapeamento real. Não retirar requisitos existentes por conveniência. Qualificar no mínimo:

| Efeito | Evidência de realização | Atribuição e restrições |
|---|---|---|
| head_advanced | estado Git e revisão produzida compatível com a expectativa | commit/push atribuível e vínculo ao recurso/attempt; HEAD de partida não é avanço; mudança alheia não é prova |
| report_published | publicação ACP validada, artefato e revisão coerentes | recibo/vínculo segundo adaptador, identidade, janela, edição e snapshot; tipo permitido pelo contrato |
| findings_answered | cobertura das chaves canônicas solicitadas por evidência válida | respostas atribuíveis quando exigidas; resposta não é resolução |
| avaliação arquitetural semântica | parecer normativo aplicável que cobre o objetivo de avaliação | papel, escopo, tipo alternativo explicitamente permitido, relações normativas e atribuição quando requerida |

- R18. Preservar ACP normativo, relações typed (supersedes/considers/responds_to e demais vigentes), chave canônica do finding, regra de revisão e autoridade do papel. Não criar novos tipos ACP, promover parecer técnico a arquitetural por coincidência ou resposta de Developer a resolução de finding.
- R19. Alternativa architectural-review para objetivo de avaliação/reavaliação só é considerada quando o contrato versionado a admite e o domínio demonstra papel, snapshot HEAD/base exigidos, validação normativa, cobertura integral das chaves solicitadas, escopo e relações ACP/workflow requeridas. A alternativa architectural-review só é admissível quando a ausência de parecer anterior do Architect reconhecido pelo ACP foi demonstrada; não afirmar equivalência automática nem dispensar critérios. Se a regra concreta não puder ser sustentada pelo ACP/workflow inspecionados, manter tipo estrito e pedir decisão específica; não modificar ACP. Uma avaliação com findings ainda abertos pode satisfazer objetivo de avaliar, não objetivo de resolver todos. O objetivo do trabalho continua separado.
- R20. Candidatos semanticamente relevantes podem ser observados mesmo se tipo literal diverge; marcar admissível/inadmissível/incerto com motivo. Não aceitar retroativamente candidato alternativo em contrato legado. Não expandir seleção a outras PRs/repositorios sem vínculo explicitamente comprovado. Datas, identidade, versão e tentativa são vinculadas; autor GitHub, menção ou proximidade temporal isolada não constituem prova de autoria da operação.
- R21 (**proposta**, até a ratificação registrada pelo mantenedor).
  1. **Observação canônica por afirmação.** GitHub é a fonte do estado, da identidade e da versão de PRs, reviews, comentários e referências remotas. Orca é a fonte do estado dos dispatches sob sua gestão. ACP é a interpretação normativa do envelope publicado. OPA/Rego decide política e autorização. O journal conserva contrato, testemunhas e transições.
  2. **Dados estruturados e cobertura no adaptador.** Os adaptadores existentes entregam fatos tipados com origem, alvo, tipo, identidade, versão ou snapshot, escopo e cobertura necessários à conclusão. Ferramentas, credenciais, flags, paginação e diferenças de transporte ficam na integração. `sawe_dev` interpreta os fatos compartilhados e `sawe` avalia os contratos independentemente do domínio. Consultas com lacuna material preservam a incerteza.
  3. **Vínculo causal independente da existência do artefato.** Confirmar atribuição exige recibo confiável da chamada que produziu o efeito, ligado à operação, à tentativa, ao alvo e à versão específica. Validar o recibo por leitura independente do objeto. O próprio executor pode prover o recibo quando oferece a garantia estruturada. Publicador isolado é alternativa para o piloto. Horário, autor e stdout servem ao diagnóstico. Para efeito local, o recibo identifica o conteúdo efetivamente escrito pela execução. Para atualização remota, o recibo liga repositório, referência e SHAs completos de antes e depois. **Criação local de commit e atualização de referência remota são efeitos distintos, cada qual com testemunha própria.** O push atribuível de um commit já existente pode provar a atualização remota, quando o recibo e a observação de repositório, referência e SHAs a sustentam. A criação local exige testemunha da execução que criou o commit. HEAD atual igual ao inicial não demonstra que não houve mudanças intermediárias.
  4. **Consumidores e semântica operacional.** A admissibilidade normalizada é a mesma para `track`, `next` e `context`. Um parecer validado pode mudar o estado do trabalho sem comprovar a tentativa. Evidência insuficiente mantém `unproven` ou a disposição conservadora prevista nas guardas. Preservar R19, a identidade de HEAD/base, a competência das provas negativas e a distinção entre autorização, origem do efeito e término do worker.
  5. **Oráculo de independência.** Respostas semanticamente equivalentes da implementação de referência e de um transporte simulado produzem os mesmos fatos, julgamento e referências. Uma omissão material produz lacuna nos dois caminhos. Alterar texto de transcript com fatos e recibos fixos tem efeito zero na avaliação. Usar esse oráculo a partir dos PRs 02–03, sem exigir um segundo conector real neste lote.
  - **Recorte de R21 no PR 03 (proposta, pendente de decisão do Architect e do mantenedor).** Vale só para `technical_review` com o contrato `dev.technical-review` 1, pedido em `operations.contracts`. O efeito `report_published` 1 exige atribuição `confirmed`, e só o recibo da chamada única de um publicador isolado a fornece. Esse recibo é conferido pela leitura independente do review: identidade, commit, versão, edição e validação ACP. Sessão do agente, autor e horário não elevam a atribuição. Resposta perdida deixa a chamada pendente, sem novo POST, e o efeito indeterminado, mesmo que o review esteja visível. A composição padrão não tem publicador.
- R22. Preservar `engaged` do F10: sobreposição de trabalho pode orientar espera/reconciliação mesmo quando o tipo esperado é diferente; não implica equivalência de efeitos. Testar operação conhecida, outra tentativa/papel/unidade, associação declarada, snapshot divergente e janela despacho/registro. Não prometer exclusividade global nem resolver adoção F12 nesta versão.

## 8. Persistência e compatibilidade

- R23. Evolução aditiva de expectation/observation JSON. Não criar schema novo, migrar/resetar journal ou alterar caminho de estado. Verificar todos os leitores, serialização, projections, validação e round-trip. Se mudança de schema indispensável, interromper esse ponto e apresentar justificativa/alternativa ao mantenedor.
- R24. Operações sem contrato versionado são legadas. Identificar explicitamente a versão/semântica legada sem reescrever registros; preservar avaliação original e regras históricas para operações abertas legadas, inclusive limitações documentadas. Não reclassificar `unmet` histórico do piloto como `unproven` em dado persistido. Operações terminais são legíveis, não reavaliadas implicitamente. Eventual reavaliação em fixture/cópia é contrafactual rotulado; não altera original. Se não houver versão de avaliador necessária, reportar incompatibilidade sem inventar avaliação.
- R25. Novas operações congelam definição efetiva no registro; `track` usa essa definição e não a versão mais recente do perfil. Idempotência de register preservada: repetição não muda contrato, binding, finalidade ou atribuição; conflito explícito se pedido material mudar. Preserve configuração/autoridade original; eventos de avaliação registram versão e evidências pertinentes. Não sobrescrever prova histórica por uma leitura posterior incompleta.
- R26. Qualificar leitura do journal v0.3.0 e compatibilidade de rollback. Não afirmar que binário antigo entende novos JSONs ou estados sem teste. Se rollback para 0.3.0 não for semanticamente seguro após registros novos, documentar limite e procedimento candidato separado; não executar ativação. Backup WAL-consistente e proibição de duas versões escrevendo simultaneamente continuam requisitos operacionais.

## 9. Integração CLI e F10

Preservar comandos e opções existentes: `operation register`, `track`, `show`, `next`, `context`; `close` mantém autoridade explícita e suas guardas. Não adicionar comando operacional novo sem necessidade. Parser exato, restrições de perfil e composição F17 preservados.

- R27. Track produz avaliação por efeito para novos contratos; show expõe expectativa congelada, detalhes, histórico e evidências. Campos legados existentes mantêm forma compatível; não atribuir significados novos silenciosamente aos booleanos antigos. Campos aditivos preferidos; alteração necessária de decisão/campo deve ser enumerada e testada. Next mantém efeito de persistência documentado; context nunca executa track/register/reconcile/associate/close implicitamente.
- R28. Next/context reutilizam cálculo compartilhado para mesmas entradas. Não criar segundo motor na projeção. A avaliação registrada e observações recentes são distintas; nenhuma inferência de efeito pela liveness. Fonte necessária ausente impede recomendação/prontidão dependente conforme F10; se irrelevante, demonstrar. Não modificar regras de transição fora das consequências focalizadas de novos contratos.
- R29. Compact preserva estado objetivo, motivo impeditivo, requisitos não satisfeitos/incertos, evidência/ref necessária, distinção trabalho/operação, aplicabilidade e lacunas. Detalhe expõe árvore, critérios, testemunhas e escopo; sem transcrições extensas. Meta F10 de 5.000 caracteres continua flexível; medir tamanho, chamadas e tempo em casos comparáveis; não cortar fatos críticos. Não afirmar economia de tokens sem medida real. Não introduzir consultas globais/polling para produzir explicação.
- R30. Context permanece somente leitura conforme exceção SQLite WAL/SHM já ratificada. Preserve bytes lógicos do banco/WAL atribuíveis à consulta, isolamento da leitura e proveniência. Operações reais não são alteradas durante qualificação; testes que escrevem usam fixtures/journals isolados.

## 10. Qualificação em domínio documental

Estender `documents-demo` de forma mínima: contrato de efeito local, por exemplo exportação de um artefato vinculado à revisão esperada e hash verificável. Atestar execução/atribuição segundo evidência determinística do demo, não mera presença do arquivo. Testar composição all_of/any_of, ausência, fonte inacessível, revisão errada, hash inválido, artefato de outra tentativa, restart e operação cujo efeito não exige publicação GitHub. Usar o mesmo kernel de avaliação; nenhuma importação do domínio de software. Não implementar Docling, MinerU, veraPDF, LLM ou serviço real.

## 11. Preparação simbólica futura

Um efeito esperado do PDDL não é fato observado. O F03 deve oferecer representação de predicados identificáveis, parâmetros vinculados, referência de estado e evidência de satisfação, com unknown explícito. Não implementar tradução PDDL, compilador, action schema, execução planejada ou replanejamento. Não converter unknown em false pela hipótese de mundo fechado. O avanço futuro dependerá de fatos atuais e guardas de execução, além de satisfação histórica. Nenhuma lógica de seleção de ação nova é autorizada aqui.

## 12. Lotes de implementação

Uma PR, commits focalizados, documentação canônica única. Evitar PRs de documentação intermediárias e abstrações sem uso.

1. A — Kernel: representação/validação de contrato, avaliação individual, composição trivalente, agregação e invariantes. Testes unitários puros.
2. B — Domínio dev: catálogo e mapeamento dos perfis, alternativas condicionadas, critérios de cobertura, realização versus atribuição. Depende de A.
3. C — Binding e evidência: congelamento, versão, digest, compatibilidade legada, completude e referências; aquisição focalizada pelos adaptadores. Parte pode ocorrer em paralelo com B após contrato comum. Depende de A e integra B.
4. D — Integração: register/track/show/next/context e projections, preservando autoridade, guardas, F10 e regras de lifecycle. Depende de A–C.
5. E — Qualificação: regressões, cenário #1232, domínio documental, medições e CI. Depende de A–D.

## 13. Critérios de aceitação (C01–C26)

| ID | Critério | Evidência mínima |
|---|---|---|
| C01 | Kernel independente de GitHub/ACP/PR/findings/Orca | Testes arquiteturais F17 e inspeção de dependências |
| C02 | Contrato identificado, versionado e imutável por operação | Digest, round-trip, alteração de perfil, tentativa de re-registro, versão indisponível |
| C03 | Avaliação por efeito com referências | Dois efeitos independentes, evidências e razões identificáveis |
| C04 | Realização/atribuição/aplicabilidade separadas | Efeito válido não atribuído, histórico, referência ausente |
| C05 | All_of/any_of trivalentes | Tabela completa, composição, expressão inválida/vazia, alternativa suficiente |
| C06 | Falha de observação não prova unmet | Fonte parcial/indisponível/não suportada versus ausência competente; conflito de fontes |
| C07 | Evidência de outro dispatch não prova operação | Duas tentativas, mesma PR/snapshot, candidato de terceiro; não combinar testemunhas incompatíveis |
| C08 | Alegação de sucesso não prova efeito | Worker succeeded sem prova; falha/claim ausente também não prova ausência |
| C09 | Snapshot histórico não implica atual | HEAD/base alterados, revisão exigida desconhecida; conclusão histórica preservada |
| C10 | Alternativas condicionadas e explícitas | Tipo diferente permitido com critérios completos, proibido, snapshot/role/relações incorretos |
| C11 | ACP inválido/não verificado não prova efeito | Validador ausente, envelope inválido, publicação editada/sem vínculo |
| C12 | Cobertura parcial não é integral | Chaves canônicas e findings omitidos; resposta não equivale a resolução |
| C13 | Confirmação global não prova efeitos distintos | Uma entrega confirma apenas efeito correspondente; HEAD inicial/avanço alheio |
| C14 | Efeitos sem publicação possíveis | Efeito local demonstrado conforme contrato sem confirmed_delivery global |
| C15 | Proven não implica compliance ou commit | Worker ativo, perfil violado, desconhecido, política não aceita; guardas preservadas |
| C16 | Abandono preserva avaliação | Autorização exigida, worker encerrado, evento com motivo; sem sucesso fabricado |
| C17 | Registros v0.3.0 legíveis e preservados | Operações legadas abertas/terminais, schema intacto, compatibilidade e limites de rollback |
| C18 | Operação piloto abandonada não é modificada | Fixture/cópia com expectativa e resultado reais reportados; igualdade histórica |
| C19 | Next/context coerentes em mesmas entradas | Comparação de ações, impedimentos, contagens, prontidão; falhas necessárias e irrelevantes |
| C20 | Compact preserva razões críticas | Caso pequeno e acima da meta, referências e lacunas; tamanho/tempo/chamadas medidos |
| C21 | Context somente leitura | Journal existente/ausente, WAL, escritor concorrente conforme F10; sem efeitos externos |
| C22 | Segundo domínio usa mesmo kernel | Demo documental com efeito local e testes negativos, arquitetura independente |
| C23 | Regressões preservadas | Suítes completas Python, OPA, F17, F10 C01–C28, Q01–Q06, ACP normativo quando disponível; CI HEAD |
| C24 | Permissões não ampliadas | Regras e skill instalada intocadas; negativas existentes e parser exato |
| C25 | Sem regressão de prevenção de duplicidade | Engaged, outras operações independentes, snapshot incerto, operação terminada sem prova |
| C26 | Nenhuma operação real reexecutada | Fixtures/cópias isoladas, relatório separa real de simulado; sem escrita operacional |

### 13.1 Cenários obrigatórios de qualificação

| Cenário | Resultado esperado |
|---|---|
| Worker ended/succeeded sem evidência suficiente | unproven, salvo requisito demonstravelmente refutado => unmet |
| Worker não comprovadamente ended | Não assentar operação nem liberar reserva indevidamente, mesmo com efeito proven |
| Relatório correto, atribuição desconhecida | Realização true quando comprovada, objetivo unproven se atribuição obrigatória |
| Tipo literal diferente, alternativa explicitamente admissível | Efeito semântico avaliado; atribuição separada; nunca mudar contrato legado |
| Alternativa não admitida ou critérios não satisfeitos | Candidato não satisfaz; objetivo unmet apenas se refutação suficiente, senão unproven |
| Mesmo artefato associado a tentativas diferentes | Não confirmar ambos por coincidência; vínculo e razões explícitos |
| Artefato editado após confirmação | Prova histórica preservada; conteúdo atual não herda confirmação indevida |
| Um de vários efeitos independentes comprovado | Objetivo não proven até composição satisfeita |
| Fonte indisponível com outra alternativa suficiente | Resultado positivo apenas se lacuna não necessária à testemunha escolhida |
| Fonte necessária incompleta e candidato ausente | unknown/unproven, não falso por default |
| Efeito histórico válido; HEAD/base atual alterado | Não reescrever conclusão histórica; não satisfazer automaticamente precondição corrente |
| Operação legada abandonada #1232 | Abandoned, unmet, compliance unknown preservados |
| Contrafactual novo contrato sobre evidência #1232 | Explicar tipo literal versus objetivo semântico; não confirmar atribuição Claude; unproven se alternativa válida mas atribuição ausente; caso contrário justificar pela evidência; rotular simulação |
| Exportação local determinística | Efeito comprovável sem GitHub/ACP, com vínculo correto e hash válido |

A reprodução da #1232 deverá distinguir: (a) estado histórico real preservado; (b) simulação do contrato novo com critérios explícitos; (c) eventual leitura pública atual, se útil e autorizada somente leitura. Não alegar que o novo contrato teria sido satisfeito sem avaliar a norma ACP e a atribuição. Não requerer acesso a transcripts privados não disponibilizados; registrar limitação e usar fixtures fielmente rotuladas.

## 14. Entrega e governança

- Criar branch focal a partir de main compatível com baseline 0.3.0; se main avançou, reconciliar e informar delta, sem alterar instalação estável.
- Incorporar especificação ratificada no documento canônico proposto. Manter uma única fonte normativa; não criar relatórios documentais redundantes.
- Executar testes focais, regressões completas, OPA, CI e testes ACP normativos quando disponíveis. Reportar skips e limitações; CI no HEAD efetivo. Enumerar mudanças intencionais de semântica/saída versus regressões não permitidas. Não ajustar testes existentes apenas para aceitar comportamento inseguro.
- Reportar disposições C01–C26, evidências reais versus fixtures, compatibilidade, tamanho/latência/chamadas das projeções, limitações, débitos e decisões necessárias. Não afirmar economia de tokens não medida.
- Preparar PR para revisão humana; não fazer merge, tag, publicação de release, instalação, migração, alteração de journal operacional, skill/permissões/configurações instaladas, cleanup, interrupção de workers, despacho real ou retomada do piloto. A versão 0.3.0 continua disponível ao Coordinator em uso cotidiano.

A aprovação da emenda de R21 pelo Architect e pelo mantenedor define o contrato de evidência para os incrementos de integração. A aceitação técnica final, merge e ativação de 0.4.0 são decisões posteriores e independentes.

## 15. Implementação em etapas

A série parte de `372f5da`, com a PR #17 em `2f5e5b3` como referência para selecionar mudanças. O primeiro lote reaproveita o kernel CLIPS e o domínio documental. As guardas transacionais de julgamento concorrente entram com a integração de operações. Os lotes seguintes incorporam a coleta estruturada e a interpretação compartilhada da publicação e dos vínculos ACP. A implementação da #17 que deduz confirmação ou ausência a partir de shell, projeções de stdout e prefixos de SHA fica fora da série.

| Etapa | Bloqueio de aceite |
|---|---|
| Kernel e segundo domínio | Contratos congelados e trivalência, histórico e journal compatíveis, independência F17. Exportação válida com recibo da própria tentativa e incerteza quando a tentativa diverge. |
| Observação GitHub e ACP | Paginação com identidade e cobertura material, reviews submetidos e versionados, arestas de precedência admissíveis, mesmas entradas para os consumidores. |
| Julgamento da operação | Recibo estruturado e objeto remoto conferido independentemente. Efeito sem recibo permanece indeterminado quanto à autoria. Falha, encerramento e autorização preservam as guardas R13–R17. |
| Qualificação antes de ativar | C01–C26, F10, F17, Q01–Q06, regressões materiais F03-25 a F03-33, OPA, ACP normativo, CI no HEAD de cada lote e piloto isolado com emissor confiável. |

Uma coleção paginada precisa demonstrar seu universo antes de sustentar ausência. A lista pode preservar nós válidos durante uma leitura parcial. A decisão de consumir um nó depende do escopo da conclusão e de eventuais conflitos com outros nós. Um recibo de publicação fornece atribuição apenas à versão observada, e o corpo ACP segue a validação normativa. A relação R19 exige antecedente comprovado para o ramo literal ou ausência demonstrada para o ramo alternativo.

**M17, para a qualificação transacional.** Dois `track` intercalados podem deixar a operação `committed` com a observação do primeiro, que ainda dizia `running`: `record_observation` aceita `states=()` depois que outro acompanhamento a encerrou. Já era assim em `5c67a07`. A regressão é `test_M17_a_stale_reading_does_not_overwrite_what_settled_it`, em `tests/test_acquisition_matrix.py`, com `xfail(strict=True)`: a suíte falha quando a correção chegar, para que a marca seja retirada. O aceite é que uma leitura obsoleta não substitua a observação terminal.

**Recibo de um review técnico (PR 03).** O contrato é congelado no registro. `sawe_orca.publishing` confere operação, execução, autorização do texto exato e HEAD/base, antes da política e outra vez antes do efeito. O journal reserva a chamada por operação, execução e efeito na tabela de eventos (`begin_call`, `record_call`, `calls`), sem schema novo. `sawe_dev.effects` forma a testemunha, e `track` a avalia.

A sequência comum com `export_document`, como insumo ao PR 04, onde entram a extração e o M17:

| Passo | Review | Export |
|---|---|---|
| Congelar contrato e alvo | `register`, sobre operação adotada | operação reservada por `submit` |
| Revalidar logo antes do efeito | `Publishing._examined` | `_recheck` |
| Reservar de modo durável | `begin_call` | `begin_attempt` |
| Produzir o recibo | resposta do POST, gravada por `record_call` | log do executor (`wrote`), recuperado por `record_receipt` |
| Reler o objeto | aquisição compartilhada do PR | arquivo e revisão |
| Formar testemunhas e julgar | `effects.publications`, `evaluate` | `look`, `evaluate` |
| Resposta perdida | pendente, o POST não se repete | pendente, o log da tentativa a resolve |

O review de uma chamada é localizado por identidade em `effects.locate`: alvo, número, node quando os dois lados o têm, submissão e janela da execução. A prova de ausência e o `close` usam essa mesma localização, e uma chamada sem review localizado impede `failed` e o abandono comum. Uma testemunha nomeia uma versão do review, então uma edição aparece ao lado da versão provada. Um recibo que contradiz onde está o review (alvo, id, node ou um localizador presente sem valor) deixa a chamada pendente (`receipt_identity_in_conflict`). Um conflito só de conteúdo não tem esse efeito. A refutação olha cada review lido pela identidade, número ou node, mesmo quando ele já não traz relatório ou a lista ficou incompleta. Número e node que discordam viram `identity_contradicted`. Uma resposta do GitHub sobre outro PR, ou fora da forma esperada, no estado do PR ou em qualquer página da lista (`GitHubMismatch`, `Coverage.integrity`), não decide estado terminal. Já a indisponibilidade só deixa a leitura parcial. Um relato do Orca sobre outro dispatch, run ou task, ou fora da forma (`OrcaMismatch`), deixa a liveness desconhecida, mesmo com término visto antes. Um contrato gravado que não pode ser julgado (`unsupported`, com a vinculação validada pelo kernel e pelo domínio) não conclui nada, deixa pendentes as chamadas que já tiver e é recusado pelo publicador. No caminho com contrato, `track` e `close` gravam só se a revisão da operação (último evento: estado, observação e chamadas) for a da decisão; caso contrário, recebem `StaleError`, e `track` observa de novo uma vez. A guarda nos caminhos legados continua sendo o M17 do PR 04.

Cada adaptador classifica a resposta na entrada, e a aplicação recebe só a classificação. As quatro são:
- fato;
- leitura parcial: campo não informado, `errors` do GraphQL, falha de página posterior;
- indisponibilidade ou falha explícita: `GitHubError`, `OrcaError`, `ok:false`;
- integridade: `GitHubMismatch`, `OrcaMismatch`, `Page.integrity`.

Integridade é identidade, coleção, paginação ou revisões em outra forma, `hasNextPage` sem cursor numa resposta sem erros, total negativo, JSON ilegível ou envelope de sucesso fora de forma. Uma página de PR verificado conserva os nós tipados ao lado do diagnóstico. Uma página sem identidade verificável não empresta nada.

A identidade da página é conferida antes da conexão, inclusive com `errors` ou com o JSON de um erro do `gh`. Um nome ou número presente que contradiz o pedido é integridade, mesmo se o outro faltar. Se só faltar, a leitura é parcial.

Um review cujo URL canônico aponta para outro PR ou repositório é descartado e a página leva integridade. A comparação do repositório não distingue maiúsculas, e o review sem URL continua valendo.

A localização do recibo e a admissibilidade da evidência usam os mesmos estados de submissão (`SUBMITTED_REVIEW_STATES`, com `DISMISSED`). Uma data sem estado reconhecido deixa a chamada pendente.

No caminho com contrato, `track` e `close` passam pela mesma decisão, `sawe.managed.admitted`, antes de gravar:
- `committed` e `failed` exigem que nenhuma integridade tenha sido violada no ciclo;
- `failed` exige também que nenhuma chamada esteja pendente;
- o abandono exige worker encerrado, leitura completa, nenhuma chamada pendente e nenhuma integridade violada.

Os requisitos de prova continuam no domínio, e a revisão continua sendo a precondição do journal.

Diferem no que o executor deixa para trás: o export grava o próprio recibo junto ao efeito e o recupera depois de uma queda. O GitHub não guarda o identificador da chamada, por isso uma resposta perdida não volta a ser confirmada. A extração precisa preservar essa diferença.

Operações experimentais abertas da #17 com critérios de evidência diferentes ficam em reconciliação ou recebem indicação explícita de incompatibilidade. Registros terminais continuam históricos. No domínio documental, o log anterior ao recibo não prova escrita, e um contrato de `documents.effects` 1 ainda aberto recebe `rules_not_supported`. A v0.3.0 conserva sua semântica legada. O mantenedor decide quando a cobertura operacional do produtor de recibos permite ativar perfis.
