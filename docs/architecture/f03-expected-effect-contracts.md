# SAWE — F03: Expected Effect Contracts

**Status:** baseline arquitetural ratificada pelo mantenedor; candidata de implementação sujeita a revisão técnica e ratificação final.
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
- R19. Alternativa architectural-review para objetivo de avaliação/reavaliação só é considerada quando o contrato versionado a admite e o domínio demonstra papel, snapshot HEAD/base exigidos, validação normativa, cobertura integral das chaves solicitadas, escopo e relações ACP/workflow requeridas. O caso sem Architect anterior pode justificar architectural-review com avaliação dos findings; não afirmar equivalência automática nem dispensar critérios. Se a regra concreta não puder ser sustentada pelo ACP/workflow inspecionados, manter tipo estrito e pedir decisão específica; não modificar ACP. Uma avaliação com findings ainda abertos pode satisfazer objetivo de avaliar, não objetivo de resolver todos. O objetivo do trabalho continua separado.
- R20. Candidatos semanticamente relevantes podem ser observados mesmo se tipo literal diverge; marcar admissível/inadmissível/incerto com motivo. Não aceitar retroativamente candidato alternativo em contrato legado. Não expandir seleção a outras PRs/repositorios sem vínculo explicitamente comprovado. Datas, identidade, versão e tentativa são vinculadas; autor GitHub, menção ou proximidade temporal isolada não constituem prova de autoria da operação.
- R21. Reutilizar leitores de runtime existentes; runtime não suportado produz lacuna, não evidência negativa de realização nem confirmação de atribuição. Não implementar leitor completo Claude nesta PR. Recibos heurísticos atuais são força de evidência definida pelo contrato, não prova criptográfica; não enfraquecer seus critérios. Preservar distinção solicitado/lançado/observado. Verificar evidência reaproveitada após edição, alteração do artefato, snapshot ou tentativa; não transferir confirmação antiga para conteúdo diferente. Se uma publicação foi historicamente comprovada, preservar o registro mesmo quando deixou de ser aplicável.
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

A ratificação arquitetural autoriza a preparação e implementação deste incremento dentro do escopo acima. A aceitação técnica final, merge e ativação de 0.4.0 são decisões posteriores e independentes.

## 15. Registro da implementação (candidata 0.4.0)

Esta seção registra como os requisitos acima foram realizados e qualificados. Ela não os altera. Termos novos: *testemunha* é uma evidência candidata a demonstrar um efeito; *folha* é um efeito da expressão.

### 15.1 Onde está cada parte

| Parte | Local |
|---|---|
| Forma, validação e digest do contrato; fatos e registro de cada avaliação | `src/sawe/contracts.py` |
| Julgamento: três valores, `all_of`/`any_of`, testemunhas, preservação da prova, conflitos, objeções, ausência | `src/sawe/contracts.clp` |
| Vocabulário com que um domínio diz o que cada testemunha mostra | `src/sawe/witnesses.clp` |
| Execução das regras, único módulo que conhece o CLIPS | `src/sawe/rules.py` |
| Objetivo e estado a partir da avaliação, ao lado da regra legada | `assess` e `next_state` em `src/sawe/managed.py` |
| Catálogo de efeitos e contratos de desenvolvimento, fatos e registros de evidência | `src/sawe_dev/effects.py` |
| Condições dos efeitos e das alternativas, atribuição, respostas reunidas, contestação, objeções e dúvidas | `effects.clp`, `doubts.clp` e `reports.clp` em `src/sawe_dev` |
| Congelamento no registro; leitura de GitHub e do runtime; vínculo com o dispatch | `register` e `_judged_by_contract` em `src/sawe_orca/runtime.py` |
| Segundo domínio: contrato `documents.export@1`, sem publicação | `documents_demo.py` e `documents.clp` em `examples/documents` |

O perfil **nomeia** um contrato do domínio (`{"id", "version"}`); não o escreve. Assim não há expressão configurável para validar em produção, e uma mudança de significado exige nova versão no catálogo. Finalidade sem `contract` continua no caminho legado. O digest é SHA-256 do contrato sem o próprio digest, em JSON com chaves ordenadas, sem espaços, em UTF-8; a ordem dos ramos é material, pois dá identidade às folhas. Limites: 4 níveis e 16 folhas.

| Finalidade (Core e Toolbox, idênticas) | Contrato | Exige |
|---|---|---|
| `implementation` | `dev.implementation@1` | `all_of`: `head_advanced`; `report_published` sobre revisão produzida pela operação |
| `correction` | `dev.correction@1` | `all_of`: `report_published` e `findings_answered`, sobre revisão própria ou a de partida (contestação não exige commit) |
| `technical_review` | `dev.technical-review@1` | `report_published` sobre HEAD/base de partida |
| `architectural_review` | `dev.architectural-review@1` | idem |
| `reassessment` | `dev.reassessment@1` | `any_of`: `architectural-reassessment` que substitui o parecer anterior; ou `architectural-review` quando não há anterior |

### 15.2 Decisões ratificadas

**R19, ratificada pelo mantenedor: aceitação condicional.** `architectural-review` satisfaz `dev.reassessment@1` somente quando não existe parecer arquitetural anterior reconhecido pelo ACP. Os dois tipos não se tornam equivalentes.

O ACP inspecionado (seção 3 e schema) exige que `architectural-reassessment` tenha `previous_head_sha` e `supersedes` ao parecer anterior do Architect, e proíbe `previous_head_sha` em `architectural-review`. Sem parecer anterior, uma reavaliação não pode ser publicada sem inventar referência; a skill do Architect também reserva `architectural-review` ao parecer inicial. Havendo parecer anterior, só a reavaliação é conforme. A etapa W08 do workflow cita apenas `architectural-reassessment`, porque pressupõe o W05; seu alinhamento à semântica do ACP é tratado em separado.

Por isso a alternativa só é satisfeita quando se demonstra, na **mesma** publicação: papel Architect; validação normativa; HEAD e base de partida; todos os findings pedidos avaliados pela chave canônica; toda correção anterior desses findings considerada (`considers`); e **nenhuma** avaliação anterior do mesmo papel. Parecer anterior existente refuta a alternativa, inclusive quando a própria publicação diz substituí-lo. Deixam-na desconhecida: publicação ilegível, não validada ou de tipo não reconhecido que possa ser esse parecer; `supersedes` a algo não encontrado; correção ilegível ou sem vínculo com um finding, se a avaliação não a reconhece; dispatch sem findings. No ramo literal, o parecer substituído precisa ser avaliação do mesmo papel, reconhecida pelo ACP e **anterior**; posterior ou de outro papel refuta, e empate de data é desconhecido. `NOT_VERIFIABLE` ou `OPEN` contam como avaliado, nunca como resolvido.

**HEAD e base, ratificada pelo mantenedor.** Avaliação vinculada ao snapshot inicial exige identidade dos dois. Satisfação histórica e aplicabilidade atual são respostas distintas: base que avança depois não desfaz efeito provado, apenas o torna `historical`; avaliação do estado de hoje que não é o contratado é `current` e não satisfaz. A razão diz o que diverge: `another_reference:head`, `:base` ou `:base+head`. Recuperar operações superadas por essa divergência (reconciliação, replanejamento) é evolução posterior; nenhum estado, despacho ou permissão foi criado para isso.

### 15.3 Mudanças intencionais de semântica (só em operações com contrato)

1. `confirmed_delivery` deixa de ser requisito geral; cada folha exige a própria atribuição confirmada.
2. O relatório de avaliação precisa ser sobre HEAD **e base** de partida (15.2). O legado não verificava isso para revisões.
3. `delivery` passa a dizer só de quem é a publicação. Um relatório próprio sobre HEAD de terceiro é entrega `confirmed` com objetivo não provado; no legado era `associated`.
4. `failed` exige alegação explícita `failed` e ausência demonstrada de **todos** os efeitos (`absent`): leitura completa, sem nenhuma testemunha que possa ser desta operação. Efeito realizado de outro modo (outro tipo, outra referência, entrega `BLOCKED`, revisão que não avançou) não satisfaz, mas não é ausência: fica `worker_completed` e retém o trabalho para reconciliação. Alegação ausente ou `ready` mantém `worker_completed`. Que a PR esteja onde começou não demonstra que a branch não avançou: isso exige a sessão e a resposta de todos os pushes que possam ter sido para ela. Sem sessão legível, ou com uma resposta ausente, cortada ou de destino desconhecido, o avanço fica desconhecido (`pushes_not_all_seen`). O código de saída não supre a resposta: uma etapa pode falhar depois do push, e uma conexão pode cair depois que o remoto o aplicou. Demonstram ausência a recusa da própria branch, `Everything up-to-date` numa resposta inteira e sem erro, e a falha anterior a qualquer envio (remoto inacessível ou sem credencial). Uma saída como a de um push da branch sem que se conheça a chamada que a deu (alias, script) não prova avanço, mas também impede concluir a ausência; o mesmo vale se não deixou saída nenhuma (15.8). Uma revisão enviada que saiu da PR antes da primeira leitura continua sendo avanço. Do mesmo modo, se a lista de comentários ou a de revisões não foi lida até o fim (15.10), nenhuma publicação está ausente (`publications_not_all_read`), e fica desconhecido tudo que depende de não haver outra: que não exista parecer anterior (R19), que a avaliação tenha considerado toda correção ou que não substitua nenhum parecer. O que se vê continua a contar, e o que já estava provado permanece.
5. Publicação já provada como de outra operação refuta a testemunha. Com recibo inteiro em duas, não é de nenhuma, e `conflicts` nomeia as concorrentes. O conflito se deriva dos recibos registrados, não da conclusão de cada operação: a ordem de `track`, uma edição, a remoção da publicação ou a perda da sessão não o resolvem. No kernel, o conflito acompanha a testemunha mesmo quando ela é vista de novo sem ele; só outra testemunha suficiente, ou outro conjunto de partes, satisfaz o requisito, e `conflicts` continua a registrá-lo. Vale entre todas as Work Units que conhecem a mesma PR.
   Conflito descoberto depois que uma operação já terminou **não** reabre nem reescreve o registro dela; a posterior fica `unproven`, nomeia a outra e retém o trabalho.
6. Uma revisão que a operação criou é avanço mesmo que o registro, tardio, já a tenha encontrado como HEAD de partida.
7. `objective.effects` e `missing` usam a identidade da folha (`report_published@1`), não os nomes antigos.

8. Prova anterior e evidência nova (R11, R14, R19, R21) seguem quatro tratamentos:
   - Ver menos (sessão perdida, fonte indisponível, publicação apagada) ou algo posterior (edição, avanço de HEAD ou base) não desfaz o que foi provado.
   - Evidência que **já existia** e não estava à vista, e que contradiz uma premissa, refuta a testemunha (`against`, `conclusive: true`). Ela fica no registro com `proven`, e não decide mais nada. Vale também se a publicação provada foi editada ou apagada antes da descoberta, e deixar de ver a refutação não a desfaz.
   - Se a contradição não é conclusiva (empate de data, publicação ilegível que possa ser o parecer anterior, finding que passou a ser ambíguo), a testemunha fica desconhecida até que o que gerou a dúvida possa ser lido e a mesma testemunha seja demonstrada de novo.
   - Outra testemunha, ou outro ramo, é julgada por si.
   - Numa resposta reunida de várias publicações, cada parte registra versão, data, vínculo, findings que sustenta e o que estava à vista. A dúvida recai sobre a parte e o finding (`of` em `against`, `affects` nos compactos) e fica com a publicação (`doubts`), de modo que outro conjunto com a mesma parte também a herda. A cobertura é refeita só com as partes sem dúvida e sem autoria concorrente: se ainda bastam, nada muda. O conjunto não tem `seen_at`; cada parte conserva o seu.

   O domínio diz qual premissa, por qual publicação e se é conclusivo (`objection` em `effects.clp`); o kernel só aplica. `basis`, na testemunha, lista as publicações à vista quando ela foi provada: é o que distingue descoberta de edição posterior ou de perda de leitura. Operações terminais não são reavaliadas.

9. `snapshots.delivered` guarda a última entrega conhecida. Ela só avança para uma revisão atribuída à operação e comprovadamente posterior: por push ou criação ocorridos depois do último push conhecido da anterior ou, se ele não é conhecido, de quando ela já estava registrada. Esse horário fica na evidência da revisão (`pushed_at`), gravada para toda revisão entregue, também quando o contrato não pede nenhuma (`dev.correction@1`), em que ela não é testemunha de requisito. Assim, uma sessão parcial que só mostre um envio mais antigo do mesmo SHA não o substitui. Se o registro não tem esse horário, um push anterior ao próprio registro não ordena nada. Desde quando a entrega está registrada (`seen_at`) não muda com leituras posteriores, com ou sem sessão; numa observação que ainda não tem a evidência da revisão, é a data da última atualização da operação. Pushes de um mesmo comando têm todos o horário dele; a ordem entre eles fica à parte (`pushed_turn`) e só é registrada se a resposta do git a demonstra: um resultado por push, no mesmo remoto, sem execução em paralelo, e cada um partindo de onde o anterior deixou a branch. Um push de outro comando é posterior se começou depois que o anterior terminou (`pushed_until`) ou, se correram ao mesmo tempo, se partiu de onde aquele deixou a branch, e não o contrário; essa ordem, que os horários não contam, fica em `pushed_after`. Sem isso nenhum deles é o último: permanece o que havia, ou nada. A ordem dos commits da PR é a da história, não a das entregas: só vale quando nenhum push data a entrega anterior nem mostra que algo posterior a ela nessa história já tinha sido enviado quando foi registrada. Cada candidata é comparada primeiro com a entrega registrada, e só as posteriores a ela disputam entre si; um commit intermediário não traz de volta uma revisão mais antiga. Em avaliações, pela data da publicação, comparada só com a de publicações que o contrato aceita como entrega. A ordem no journal, o texto do SHA e a ponta da PR não contam, e na falta de ordem a referência permanece.

10. A resposta de um push só prova avanço se for de um push efetivo (não `--dry-run`), que possa ser para a branch da PR, no repositório em que ela está, inclusive um fork. Com vários pushes no comando, cada resposta é a do push que ocupa o mesmo lugar; se a correspondência não é demonstrada, nenhuma conta. Um push silenciado (`-q`, saída descartada) não informa movimento algum, então uma linha de movimento não é dele. Se outro comando da mesma etapa pode ter impresso a linha (script, leitura de arquivo, `git fetch` com a saída cortada), ela só conta se todo push tinha de ter dado a sua própria resposta, ou se é a última coisa impressa e um push foi o último a rodar. O remoto é o endereço que o git informou ou, se essa linha foi cortada, o que a sessão **já tinha** mostrado para o nome usado (`git remote -v`, `remote add`) no mesmo diretório, sem alteração possível desde então nem configuração dada na própria chamada (`git -c remote...`). O que ela mostra depois não vale para trás. Se uma palavra que o shell produz pode ser `--dry-run` (`$FLAGS`, `${PREVIEW:+--dry-run}`), não se sabe se o push foi efetivo, e ele não prova nem afasta nada. Um SHA abreviado vale pelo único que pode ser entre todos os já vistos; senão fica `associated`, com `candidates`, e não prova nada. O git mostra branch e tag pelo mesmo nome curto, mas só move uma tag à força: uma atualização comum é da branch, e uma forçada só conta se o próprio comando a destina à branch (`origem:refs/heads/<branch>`, `HEAD`, `--all`). Um push forçado sem refspec, só com o nome ou com `refs/heads/<branch>` sem destino é ambíguo e não prova: um `remote.<nome>.push`, mesmo que a sessão não o mostre, pode levá-lo a uma tag. `origem:<branch>` é o que o remoto tiver com esse nome naquele momento: que a branch existisse na partida não basta, e só conta se partiu de onde um push comprovado e anterior da mesma sessão a tinha deixado, sem exclusão à vista nem comando que a pudesse esconder, pois o git recusa esse destino quando há também a tag. O recibo vale ainda que a etapa termine com falha, porque o git só o mostra depois da confirmação do remoto. Nada disso afeta de quem é a publicação.

11. Uma revisão foi **criada** pela operação se o `git commit` que rodou a nomeou ou, silencioso, se rodava na data dela e o HEAD foi lido logo em seguida, no mesmo checkout e só em caso de sucesso (`&&`): `git rev-parse HEAD`, ou `git log -1` e `git show -s` num formato que comece pela revisão, com uma única revisão na saída. Um commit que pode não ter rodado (`||`) ou ter sido ensaio (`--dry-run`, ou opção que o shell produz) não conta. Duas revisões podem ter a mesma data, então a data só restringe. Outra referência, outro checkout, um ancestral, várias revisões, um `git log` ao lado, o código final da etapa ou a descrição da ferramenta não bastam.

12. O recibo de uma publicação é a identidade que a escrita devolveu: o `id` ou `html_url` do próprio objeto, na API, ou o endereço impresso pelo `gh`, quando nada mais na etapa o pode ter impresso. Tipo, número e endereço têm de ser da mesma publicação, do tipo que o comando cria. Num pipe, depois da escrita só cabem filtros que escolhem do que recebem (`tail`, `head`, `tee`, `grep`, `jq` e semelhantes, sem arquivo de entrada); isso vale também para push e commit. O mesmo número no corpo, num diagnóstico ou numa leitura deixa a publicação `associated`.

Nas demais operações, a única diferença de saída é o campo aditivo `judged_by: legacy`.

### 15.4 Compatibilidade

Sem mudança de schema SQLite. Operações sem contrato seguem as regras da 0.3.0, abertas ou terminais, e não são reescritas, salvo no que 15.11 indica como comum às duas; isso inclui a leitura de commits, pushes e recibos (`committed`, `pushed` e `answered` em `transcript.py`), que os itens 10 a 12 não alteram. Uma versão de contrato ou efeito não suportada, ou conteúdo que não confere com o digest, resulta em `unsupported`, objetivo `unproven` e última avaliação preservada em `last`.

Uma observação só é gravada se as observações em que se baseou continuam as mesmas e se nenhuma outra Work Unit passou a compartilhar a PR, o que se confere na transação da própria escrita; senão a operação é julgada de novo, até três vezes, e depois falha sem gravar. Assim duas leituras simultâneas não provam a mesma publicação, e uma leitura atrasada não substitui outra mais nova nem uma operação já encerrada.

Rollback, testado com o código da 0.3.0 sobre journals com operações novas, com e sem PR: `next`, `context` e `operation show` funcionam; `track` e `close` de operação com contrato falham com erro, sem alterar estado, expectativa ou observação, porque `expectation.effects` tem nelas uma forma que a 0.3.0 não aceita. `reconcile` da 0.3.0 ainda marca `worker_completed` pelo que o Orca informa, sem tocar na observação, e seu `track` pode registrar a associação com uma PR que reconheça antes de falhar; a 0.4.0 retoma essas operações e as julga normalmente. **Procedimento:** (1) assentar, com a 0.4.0, as operações com contrato; as que ficarem abertas só voltam a ser julgadas pela 0.4.0; (2) parar quem usa o `sawe`; nunca duas versões gravando ao mesmo tempo; (3) `sqlite3 journal.db ".backup 'copia.db'"`, que inclui o que ainda está no WAL, ao contrário de copiar só o `.db`; (4) retirar `contract` dos perfis e instalar a versão anterior.

### 15.5 Disposição dos critérios

Todos os testes usam hosts simulados ou cópias isoladas; nenhum despacha trabalho. `K` = `tests/test_contracts.py`, `E` = `tests/test_effects.py`, `D` = `tests/test_documents.py`.

| Critério | Evidência |
|---|---|
| C01 | `tests/test_packaging.py` (dependências e vocabulário do kernel) |
| C02, C05, C08, C14, C15 | K: tabela, forma, digest fixado, versões, objetivo e estados; E: congelamento, perfil alterado, contrato adulterado |
| C03, C04, C13 | K: dimensões e testemunhas; E: evidência por efeito, HEAD de partida, avanço alheio |
| C06, C11 | E: envelope ilegível, validador indisponível, runtime não suportado, GitHub fora do ar |
| C07 | E: duas tentativas, recibo em duas sessões, respostas de operações diferentes |
| C09 | E: HEAD/base divergentes, base ausente, partida desconhecida, HEAD posterior |
| C10, C12 | E: cada condição da alternativa quebrada uma a uma; resposta parcial |
| C16 | E: abandono exige autorização, preserva avaliação e não é reavaliado |
| C17 | E: legado e versionado no mesmo journal; suíte da 0.3.0 sobre este código; rollback (15.4) |
| C18 | E: piloto legado e contrafactual; leitura de cópia do journal real (15.6) |
| C19, C20, C21 | `tests/test_context.py`; E: mesmas razões em `next`, `context` e compactos, também acima da meta |
| C22 | D: regras próprias, só sobre o vocabulário do kernel; `tests/test_rules.py`: um terceiro domínio de exemplo, sem mudança no kernel; D: exportação provada por conteúdo, revisão e registro do executor, com oito negativas e reinício |
| Revisão da PR #17 | AR-01: E `test_AR01_*`, K prova contestada; AR-02: K e E `test_AR02_*`; AR-03: E `test_AR03_*`; AR-04: E R26 e rollback real (15.4); AR-05: E `test_AR05_*`; AR-06: E `test_prior_discovered` e `test_AR06_*`, K `test_AR06_*`; AR-07: README conforme 15.4; AR-08: E `test_AR08_*` e `test_split_evidence`; AR-09: E `test_split_evidence` e `test_AR09_*`; AR-10: K e E `test_AR10_*`; AR-11: E `test_AR11_*`; AR-13: E `test_AR13_*`; AR-14: E `test_AR14_*`; AR-15: E `test_AR15_*`; AR-16: E `test_AR16_*` |
| Matriz ampliada | 15.9 |
| Motor de regras | `tests/test_dev_rules.py`: as regras de desenvolvimento, sem hosts; `tests/test_rules.py`: suportes múltiplos, negação, contradição, isolamento, ordem, limites, erro dentro de regra, versões; `tests/test_packaging.py`: o que uma regra não pode usar |
| C23 | suítes completas, OPA, ACP normativo; CI no HEAD da PR |
| C24, C26 | nenhuma regra, skill instalada, perfil instalado ou journal operacional alterado |
| C25 | `tests/test_context.py` (`engaged`, sem contrato); E (com contrato) |

### 15.6 O piloto #1232

- **(a) Histórico real**, lido de uma cópia do journal: `abandoned`, `unmet`, `compliance: unknown`, `judged_by: legacy`. `track` sobre a cópia não alterou expectativa, observação ou estado.
- **(b) Simulação contrafactual**, em journal vazio e isolado, com `dev.reassessment@1`, o mesmo dispatch, findings e snapshot declarado, sobre **(c)** leitura pública atual da PR, validada pelo validador ACP instalado: ramo literal refutado (`another_type:architectural-review`); ramo alternativo realizado e atual, com atribuição apenas `consistent`. Resultado: `worker_completed`, `unproven`. A causa que resta é quem publicou: não há leitor de evidência para o runtime Claude. Nada disso altera ou reinterpreta o registro original.

Medições únicas, na mesma PR e máquina, em caracteres: `context --compact` 5.128 na 0.3.0 e 5.128 nesta versão sobre o histórico; 5.812 no contrafactual, cuja operação aberta traz as razões (`impeded_by`) e uma chamada a mais ao executor. `next --compact`: 830, 830 e 1.256. Chamadas e bytes lidos iguais entre versões sobre o histórico; tempos entre 3,7 e 6,0 s, dominados por GitHub. Tokens não foram medidos.

### 15.7 Limitações e débitos

- A atribuição continua a ser o recibo heurístico dos leitores existentes; não é atestação. Sem leitor Claude Code, operações desse runtime não chegam a `proven` nem, se deviam avançar a branch, a `failed`: encerram-se por decisão humana (`operation close`).
- Um push forçado que não diz que o destino é a branch (`git push --force`, `--force origin <branch>`, `--force origin refs/heads/<branch>`, `--force origin HEAD:<branch>`), ou uma etapa que falhou sem que se veja a resposta do seu push (também se ele nem chegou a rodar), deixa o avanço desconhecido, salvo outra prova. `--force origin HEAD:refs/heads/<branch>` evita o primeiro caso. A configuração do git não é lida, só o que a sessão mostra dela: um `remote.<nome>.push` que ela não mostre pode levar um push comum a uma referência de outro espaço com o mesmo nome curto. Uma exclusão da branch feita fora da sessão também não é vista. Comandos que escondem o que fizeram tornam a ausência desconhecida (15.8); um programa comum que envie por conta própria (`python -m ...`, um executável instalado) não é percebido.
- Push, commit e publicação legítimos também ficam sem prova se a etapa não distingue a resposta deles: `git push -q`, `git commit -q; git log`, `git log -2`, ou um comando que leia arquivos depois de publicar. Outra testemunha da mesma sessão ainda os prova.
- Um endereço com apelido definido só na configuração do ssh, ou o nome antigo de um repositório, não é reconhecido: o push fica desconhecido.
- Uma operação pode terminar antes que a prova concorrente de outra seja registrada (15.3, item 5); o conflito aparece só na segunda.
- Uma revisão criada por uma operação e enviada por outra pode ser atribuída às duas: são atos distintos, e `how` registra qual.
- Parecer antigo ilegível mantém a alternativa do R19 desconhecida até alguém resolvê-lo.
- Evidência descoberta depois do `committed` não reabre a operação (R14).
- A identidade de um finding é relida em cada publicação, isolada ou parte de um conjunto, e a mudança gera dúvida, nunca refutação. Se a versão provada não pode mais ser lida, ou falta algo de que ela partiu, só conta a publicação que ela (ou um relatório a que se refere) citava, sem que fosse encontrada, e que declara outro finding com o mesmo id.
- Depois de uma dúvida, uma parte que não está mais no GitHub não se soma a uma resposta nova: o resultado fica `unproven`.
- Publicação apagada do GitHub é indistinguível de nunca publicada, salvo se já estava provada.
- A ausência de parecer anterior é demonstrada sobre envelopes ACP. Parecer textual sem envelope não é visto, como em todo o SAWE.
- GitHub data em segundos: publicações do mesmo segundo não são ordenadas e resultam em desconhecido. Entre relatórios, `report_links` do perfil resolve o empate, não uma ordem invertida.
- Um interpretador no pipe (`| python ...`, `sed` ou `awk` além de escolher linhas) tira a prova da escrita, mesmo que só a repita.
- A conformidade `runtime` ainda aceita a existência da sessão; a especificação não autorizou mudar regras de conformidade.

### 15.8 Motor de regras: CLIPS

**Decisão.** O julgamento da F03 é feito por regras CLIPS (`clipspy>=1.0.6,<1.1`, CLIPS 6.4.2), e não mais por funções Python. A semântica das seções 5 a 10 e as decisões de 15.2 não mudam. OPA/Rego continua a autoridade de política e autorização, e SQLite, o único estado durável. O perfil continua a só nomear contratos.

**Divisão.** Python observa, CLIPS conclui.

| Fica em Python | Fica em regras |
|---|---|
| leitura de GitHub, ACP, Orca e sessões; normalização; parsing de shell e de respostas do git | o que cada efeito pede e o que o satisfaz, refuta ou deixa desconhecido |
| validação, digest e congelamento do contrato; persistência e concorrência | atribuição, conflito entre operações, dúvidas e o que as resolve |
| forma do registro e dos textos de saída | três valores, alternativas, preservação da prova, ausência demonstrada |

O CLIPS não corrige uma observação errada: AR-14 e AR-15 se resolvem em `transcript.py`, que entrega um fato certo ou desconhecido.

**Execução.** Cada avaliação usa ambientes novos: um para as regras do domínio, outro para as do kernel, de modo que uma regra de domínio não alcança conclusões do kernel. Os fatos têm tipos e são validados; texto lido é dado e nunca é interpretado. Toda conclusão é `logical`: existe enquanto houver ao menos um suporte, e some com o último. Não há `salience`, `retract`, laço, E/S nem carga dinâmica (há teste para isso), então nem a ordem dos fatos nem a das regras decide algo. O CLIPS para em um erro sem avisar; `rules.py` detecta isso, e qualquer erro, fato inválido ou limite (50.000 fatos, 200.000 disparos, 20 s) descarta tudo. O prazo é cooperativo: é conferido depois de cada passo, inclusive a carga, o último disparo e a coleta, de modo que um passo pode exceder o prazo, mas nenhuma conclusão sai depois dele. Nesses casos a avaliação sai `unsupported: rules_failed`, com `detail`, objetivo `unproven` e a anterior em `last`.

**Versões e auditoria.** O contrato congela a versão de cada módulo de regras (`rules`), coberta pelo digest. Mudar o significado de uma regra exige nova versão do módulo, e um contrato de outra versão fica `rules_not_supported`, sem reinterpretação. Todo contrato novo grava esse manifesto. Um contrato anterior a ele é comparado com uma baseline escrita no código (`BASELINE`, do kernel e do domínio), e não com o que está instalado: módulo acrescentado, removido ou trocado, ainda que na versão 1, resulta em `rules_not_supported`, assim como um domínio que não declare a sua. A avaliação registra em `derivation` os módulos, o digest do texto das regras e o dos fatos de cada execução, e se cada busca foi completa.

**Equivalência.** Antes de retirar a lógica Python, as duas implementações julgaram as mesmas entradas: toda avaliação das suítes, 22.724 avaliações aleatórias do kernel e mais de 100 mil do domínio de desenvolvimento, sem diferença além de `derivation`. O domínio documental foi comparado pelos testes que já tinha.

**Diferença intencional**, pela exigência de que evidência incompleta nunca vire ausência (AR-15): um comando que esconde o que executou (script, `make`, `npm run`, alias de git, `eval`, variável no lugar do comando, ferramenta desconhecida do runtime) e não respondeu como um push deixa o avanço desconhecido. Antes, o silêncio dele contava como ausência. Uma operação que alega falha depois disso fica `worker_completed`, para reconciliação, e não `failed`.

**Medidas** (macOS arm64, Python 3.13, entradas das suítes): por execução, mediana de 6 ms no kernel, 8 ms no domínio de desenvolvimento e 2 ms no documental, sem crescimento de memória. O custo cresce mais que linearmente com a PR: 0,2 s com 30 relatórios e 30 findings pedidos, 2,6 s com 120 e 30, 18 s com 200 e 40; acima disso a avaliação fica indisponível. A avaliação gravada cresce cerca de 700 caracteres; `next` e os compactos não mudam.

**Lógica específica em Python** em `bf94344`, em linhas de código e pontos de decisão (condições, comparações e filtros):

| Arquivo | Antes | Depois | Regras |
|---|---|---|---|
| `sawe/contracts.py` | 278 / 226 | 278 / 197 | 278 linhas, 64 regras |
| `sawe/rules.py` | – | 91 / 43 | – |
| `sawe_dev/effects.py` | 384 / 423 | 291 / 184 | 416 linhas, 90 regras |
| `documents_demo.py` | 338 / 160 | 339 / 153 | 46 linhas, 10 regras |
| `sawe_orca/transcript.py` | 345 / 307 | 415 / 359 | – (leitura mais conservadora) |

O total de código cresceu. O ganho está em outro lugar: as decisões do domínio ficaram em um só lugar, declaradas, e um novo domínio escreve fatos e regras sem tocar no kernel.

**Dependência nativa.** Há wheels para Python 3.9 a 3.14 em macOS, Linux (glibc x86_64 e aarch64; musl x86_64) e Windows. Em outra combinação, como Python 3.15, o pip precisa compilar, e uma instalação sem o módulo não inicia o `sawe`. `sawe doctor` informa em `rules` se as regras carregam.

### 15.9 Matriz ampliada: resultado por achado

Comparação com o HEAD revisado, `bf94344`. Os 85 casos executáveis entregues com o parecer foram rodados nos dois; falhas antes → depois.

| Achado | Casos | Falhas | Correção | Regressões em `tests/` |
|---|---|---|---|---|
| P1 Push | 22 | 6 → 0 | `transcript.py`: a resposta é ligada à chamada que a pode ter dado (`_of_calls`), ao modo e ao remoto; 15.3, item 10 | `test_effects.py`: `test_AR14_the_answer_is_of_the_push_that_ran`, `test_AR14_what_else_may_have_printed_it` |
| P1 Push, pontos restantes do AR-14 | – | – | ordem dentro da etapa, `-qd`, `-c remote...pushurl`, refspec sem destino | `test_AR14_a_short_destination_is_the_branch_only_if_it_had_been_left_there`, `test_AR14_a_tag_of_the_same_name_is_not_the_branch` |
| P1 Criação de commit | 14 | 6 → 0 | `created`; 15.3, item 11 | `test_a_revision_was_created_by_what_git_commit_tells`, `test_what_shows_that_a_commit_was_created`, `test_what_describes_a_command_is_not_run` |
| P1 Recibo de publicação | 14 | 4 → 0 | `receipt`; 15.3, item 12 | `test_a_receipt_names_what_the_command_published`, `test_a_publication_is_confirmed_by_what_the_write_returned` |
| P1 Cobertura de comentários e revisões | 10 | 4 → 0 | `github.py` informa as listas não lidas; `effects.clp` julga; lacuna em `next` e `context` | `test_publications_nobody_told_of_are_not_absent`, `test_the_next_step_and_the_context_say_what_was_not_read` |
| P1 R19 com leitura parcial | 5 | 3 → 0 | as mesmas regras | `test_R19_that_there_was_none_before_is_known_only_of_what_was_read`; `test_dev_rules.py` |
| P2 Prazo | 5 | 3 → 0 | `rules.py` confere antes de devolver | `test_rules.py`: `test_there_is_no_answer_after_the_time_is_over` |
| P2 Manifesto | 10 | 3 → 1 | `BASELINE`, do kernel e do domínio | `test_rules.py`: `test_the_rules_of_a_contract_are_a_fixed_set`; `test_a_contract_from_before_the_rules_were_recorded_has_the_first_ones` |
| Preservação | 5 | 0 → 0 | – | já cobertas |

O caso restante é `test_version_manifest_is_a_fixed_set[matching-True-False]`. Ele pede que um contrato sem manifesto, de um domínio que não declara baseline, seja aceito com `test.rules` e recusado com `test.rules` e `test.extra`. Sem a baseline, nada distingue os dois, e o próprio parecer pede `rules_not_supported` quando não há compatibilidade conhecida. Com a baseline informada, os dez casos passam; é assim que a regressão permanente os confere.

Os 141 casos anteriores não foram rodados como conjunto, porque dois dos arquivos (`repro_f227e6e.py` e `repro_matriz_contexto_f227e6e.py`) não foram entregues. As 171 reproduções disponíveis de revisões anteriores passam, salvo duas (uma, nos dois runtimes): o controle de `e08d414` que exigia prova para `git push --force origin refs/heads/<branch>`, invertido por este parecer. Os três pontos do AR-14 que o parecer descreve têm testes próprios.

Com o git real e remotos locais descartáveis, 33 sequências de push e 10 de commit não produziram nenhuma conclusão errada; em `bf94344`, o redirecionamento por `remote.origin.push` ainda provava falsamente.

### 15.10 Revisão de `5a7b97a`: resultado por achado

Falhas da matriz de 24 casos entregue com o parecer, em `5a7b97a` → depois. Os casos de worker rodam em OpenCode e Pi, pelo CLI.

| Achado | Falhas | Correção | Regressões em `tests/` |
|---|---|---|---|
| F03-01 P1 Cobertura | 4 → 0 de 8 | `GitHub.publications` lê cada lista por GraphQL, página a página. Ela só é inteira se o GitHub diz que não há outra página e o total confere. Página que falha ou se repete, item ausente ou divergente deixam a lista parcial, com a razão, e o que foi lido continua a valer | `test_effects.py`: `test_a_publication_counts_on_whatever_page_it_is`, `test_R19_an_earlier_assessment_on_another_page_is_one`, `test_the_same_gap_is_told_by_every_answer`; `test_observation.py`: `test_a_list_of_publications_is_whole_only_if_github_shows_it`; `test_variants.py`: finding de outra PR |
| F03-02 P1 Commit | 6 → 0 de 10 | `_head_told`: 15.3, item 11 | `test_what_shows_that_a_commit_was_created` |
| F03-03 P2 Edição | 2 → 0 de 6 | identidade, corpo, SHA e `includesCreatedEdit` vêm do mesmo nó. Se o mesmo ID vem com conteúdos diferentes, a edição fica desconhecida | `test_a_review_is_confirmed_as_it_was_published`, `test_a_review_told_in_two_ways_on_a_list_that_goes_on_is_not_confirmed` |

**O que o `gh` faz.** A premissa de F03-01 e F03-03 depende da versão. O `gh` 2.92.0 percorre as páginas em `pr view` (1.027 reviews de uma PR pública) e traz `includesCreatedEdit` com valores verdadeiros. Nenhuma das duas coisas é visível na saída, e outra versão pode diferir; por isso a leitura não depende mais dele. Na mesma PR, a leitura nova chegou às 1.027, com o total conferido.

**Custo**, uma medição: na #1232, 3 chamadas em vez de 2 e 1,8 s em vez de 1,6 s; na PR de 1.027 reviews, 13 em vez de 2, 11,5 s em vez de 19,9 s e um quinto dos caracteres. Se nenhuma das duas listas responde, `next` e `context` falham, como antes; `track` registra o que as outras fontes mostram (15.11). Acima de 10 mil publicações por lista, ela fica parcial.

**`pushurl` na chamada.** `git -c remote.origin.pushurl=<esperada> push … | tail -1` fica sem prova. `pushurl` aceita vários valores, o `-c` se soma aos de uma configuração que a sessão não mostrou, e o envio vai a todos; a linha cortada não diz de qual veio. Com o recibo completo, o endereço que o git informou decide: o esperado prova, outro não (`test_AR14_what_else_may_have_printed_it`).

**Reproduções anteriores.** Os 85 casos de 15.9 e as 171 reproduções mantêm os resultados de lá. As que simulam perda no `gh pr view` precisam repassá-la à fonte paginada, e a suíte da 0.3.0 precisa de fixture que a responda. Os 38 casos recuperados de `f227e6e` não foram rodados aqui, porque os blocos não foram entregues neste ambiente; a divergência que o parecer descreve neles é a do `pushurl`.

### 15.11 Matriz consolidada sobre `a26b35d`: resultado por achado

182 casos: 66 falhas em `a26b35d`, nenhuma depois. Regressões permanentes em `tests/`, como `test_F03_<nn>_*`, salvo indicação. As de worker rodam em OpenCode e Pi, pelo CLI.

| Achado | O que mudou | O que fica conservador |
|---|---|---|
| F03-05 Pipe de publicação, F03-13 de push e commit | A resposta é do comando só se o que vem depois dele no pipe escolhe do que recebe (`test_a_receipt_names_what_the_command_published`, `test_what_shows_that_a_commit_was_created`) | Interpretadores e filtros que leem arquivo |
| F03-04 Commit silencioso | `||`, ensaio, opção expandida, outro checkout e formato que não começa pela revisão não provam | `git log -1` sem formato exige a saída padrão |
| F03-09 Tipo da publicação | Tipo do endpoint, ID e endereços têm de concordar | Objeto contraditório não prova nada |
| F03-10 Cópia do relatório | A referência da evidência inclui endereço e commit. A prova histórica fica com os seus | Referências anteriores não são casadas com as novas |
| F03-14 SHA abreviado | O nome que o git deu fica na evidência (`named`). Outro objeto com o mesmo prefixo, ainda que tardio, desfaz a prova enquanto a operação está aberta; um recibo inteiro a refaz | Evidência sem `named` é tratada como abreviada se houver ambiguidade |
| F03-06 Nulos, F03-07 GraphQL parcial | O que veio válido conta, com a lacuna e a razão, também se o `gh` terminou com erro | Só vale para as publicações; as outras leituras falham como antes |
| F03-08 Estado do review | `PENDING` não é publicação. Estado desconhecido ou sem data de envio é lacuna (`review_submission_unknown`) | |
| F03-11 Commit do review | Review de outro commit, ou de commit desconhecido, não conclui nem resolve em `next` e `context`, como já não provava em `track`. O que ele encontrou continua à vista | Um parecer posterior que o considere fecha a lacuna |
| F03-12 Ordem de `supersedes` | Só substitui o que foi publicado antes, também na cadeia transitiva; senão, `supersedes_not_earlier` | Empate de segundo pede decisão do mantenedor |
| F03-15 `register` | A repetição é reconhecida antes de consultar o perfil | Pedido diferente continua recusado |
| F03-16 Fonte que falha | O término e o que as outras fontes mostram ficam registrados, com `unread`. Nada é encerrado sem todas as fontes, nem por `operation close` | `next` e `context` falham sem o estado da PR |
| F03-17 Liveness | `unverifiable` depois de um término visto na mesma tentativa o mantém | `live` volta a ser `running`, com nota |
| F03-18 Objetivo | `proven` exige o export atual, íntegro e fiel; `was_proven` diz que já houve um (`test_documents.py`) | Export ilegível não prova |
| F03-19 Operação encerrada | `track` devolve o registro, sem ler arquivos | |
| F03-20 Contrato pré-CLIPS | `documents-demo` declara a baseline. Contrato escrito pelo código de `f227e6e` é retomado, e os dois julgamentos coincidem em 864 combinações | Versão posterior das regras é incompatível |
| F03-21 Uma leitura, F03-23 forma | Conteúdo e digest saem dos mesmos bytes, uma vez por avaliação. Artefato ou log de outra forma não é legível | |
| F03-22 Contrato ilegível | Sem digest possível é `contract_altered`, com o registro anterior preservado (`test_contracts.py`). O CLI responde JSON válido | |
| F03-24 Manifesto | Um domínio não declara versão de regra do kernel, nem na baseline | |

**Comum às operações sem contrato:** F03-08, 11, 12, 15 e 17, por estarem na leitura dos relatórios e no ciclo da operação. F03-04 a 07, 09, 10, 13, 14 e 16 só mudam operações com contrato, exceto a lacuna de F03-06 e F03-07, que `next` já mostrava.

**O que muda em casos históricos.** Com a fixture dessa suíte, que dava o mesmo segundo a um parecer e ao que ele substitui, 11 testes da 0.3.0 passam a pedir reconciliação; datadas em ordem, passam. Um teste usa um review sem commit nem data e deixa de ser concluído. Nos 8 reviews com envelope ACP das 40 PRs mais recentes do piloto, o commit é sempre o do relatório.
