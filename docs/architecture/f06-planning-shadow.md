# F06 — Planejamento simbólico em modo shadow

**Estado: Fase 2 implementada em modo shadow ([#76](https://github.com/A11yDevs/sawe/pull/76)), fora da tag `v0.8.0`.** Desenho do primeiro recorte da [#73](https://github.com/A11yDevs/sawe/issues/73) (`v0.9.0`, Trilha C). O mantenedor ratificou D1–D6 para este recorte em 19/12/2026, com a precisão sobre a D1 registrada abaixo. O que foi comprovado está em [Implementação](#implementacao) e em [current.md](current.md); o tema, no [roadmap](roadmap.md#pddl).

## Propósito e recorte

Para **uma Work Unit**, o SAWE projeta o estado observado em fatos trivalentes, avalia um catálogo pequeno e fechado de ações declaradas pelo domínio, gera `domain.pddl` e `problem.pddl` reproduzíveis, busca um plano candidato com limites explícitos, explica a primeira ação e a compara com a recomendação que `sawe.transitions.propose` calcula sobre os mesmos fatos. O plano é uma hipótese: nada é despachado, publicado ou autorizado por ele.

Ficam fora deste recorte: workflows longos ou multiunidade persistidos, replanejamento automático, execução guiada pelo plano, Fast Downward como motor de runtime, integração com a Toolbox ou o Core do Acessília, HTTP/MCP, HTN, planejamento temporal ou numérico e linguagem natural no núcleo.

## Decisões D1–D6 (ratificadas para o recorte)

| ID | Decisão | Limite |
| --- | --- | --- |
| D1 · motor | Busca determinística limitada em Python puro sobre um modelo proposicional finito, como primeiro motor do modo shadow, com exportação de PDDL clássico. Na Fase 2, ao menos os casos PDDL representativos são validados com um parser ou solucionador externo real (por exemplo, Fast Downward). | Fast Downward não é motor de runtime nesta versão, e a busca em Python não é decisão de manter dois planejadores permanentemente. A validação externa pode ficar fora da matriz obrigatória da CI (Python 3.11–3.14, sem binário obrigatório); sem ela, a exportação é descrita como experimental, sem afirmar interoperabilidade comprovada. |
| D2 · desconhecido | Cada fato `p` vira dois símbolos de prova disjuntos, `known-true-p` e `known-false-p`. `True` emite só o primeiro, `False` só o segundo, `None` nenhum. Um requisito `p = True` ou `p = False` exige o símbolo positivo correspondente. | Nunca `(not p)` no lugar de desconhecido, nem ausência tomada como `False` (sem hipótese de mundo fechado). |
| D3 · ações | Catálogo de planejamento opt-in e versionado no domínio, ligado **por nome** às transições já declaradas. Os requisitos vêm da declaração canônica existente (`requires` da transição, guardas, condições humanas) e são avaliados em cada estado simulado da busca; o catálogo acrescenta efeitos esperados, meta e vínculo de capacidade e contrato. | Uma só fonte para `requires`. `domain.json` versão 1, `validate_transitions` e `propose` não mudam para perfis sem catálogo. |
| D4 · interface | Consulta `plan` opt-in do host, composta como extensão da CLI existente, com saída JSON em stdout e cálculo em memória. | Nenhuma gravação lógica no journal (`user_version=1`), nenhuma mudança em `sawe next` ou `sawe dispatch`, nenhum HTTP/MCP. |
| D5 · guardas | As guardas trivalentes do F01 (`conflicting_operation_pending`, `operation_outcome_unproven`), `held`, `prevented`, condições humanas e a necessidade de reconciliação entram como requisitos ou abstenções, avaliados sobre o mesmo snapshot. | Elegível é recomendação, não permissão. O catálogo não vai ao Rego, e a OPA continua sendo a única autoridade de política. |
| D6 · aceite | Dois domínios (software e `examples/documents`) sobre o mesmo núcleo, comparação com `propose`, casos de desconhecido, efeito previsto, determinismo, limite de busca e PDDL externo quando disponível, e mutações que detectem as duas violações centrais. Fases documental e de código separadas. | Sem operação real, workflow persistido, migração do Acessília ou mudança no schema do journal. |

Trocar o motor do modo shadow por um solucionador PDDL externo é uma decisão posterior, que revê CI, limites e matriz de aceite.

## Fronteiras

| Camada | Papel | Não faz |
| --- | --- | --- |
| `sawe` | Modelo genérico imutável de fatos, ações, metas e estados simulados; validação fail-closed; busca limitada; serialização PDDL com digests; comparação e diagnóstico. | Não conhece PR, GitHub, Orca, ACP, LLM ou Toolbox. |
| `sawe_dev` | Meta e ações a partir das transições do ciclo de vida (`default_transitions`), com estágio, capacidade e efeito esperado. | Não importa integrações nem inventa recibos. |
| `sawe_orca` | Host opt-in que lê as observações de software e expõe a consulta. | Não dispara worker nem publica review. |
| `examples/documents` | Segundo domínio do mesmo núcleo, com `extract`, `validate`, `correct` e `decide_export`. | Não exige mudança no núcleo. |
| Journal, fontes externas e adaptadores | Fontes admissíveis da observação: estado das operações, snapshot e fatos que o domínio normaliza, com referência e lacunas. | Não recebem nem guardam o plano. |
| F03 e CLIPS | Verificação e atribuição dos efeitos observados de uma execução: se o efeito aconteceu e se é desta tentativa. | Um efeito simulado no plano nunca entra como fato observado nem como prova. |
| OPA/Rego | Autoridade de política e autorização quando uma ação real é pedida por outro caminho. | Não recebe o catálogo PDDL nem decide se a meta é alcançável. |

## Modelo

**Entrada interna.** Um problema imutável reúne: identidade e versão do domínio; fatos trivalentes normalizados pelo domínio, com a referência do snapshot e o alcance da observação; ações com nome estável, requisitos booleanos, efeitos **esperados** booleanos, capacidade, estágio e `human_only`; uma meta positiva ou negativa declarada; e limites de profundidade e de estados. A validação recusa símbolos desconhecidos ou repetidos, nomes que colidem depois da sanitização, efeitos contraditórios, meta sem cobertura e capacidade ou contrato não vinculados. Um limite operacional nunca é um efeito esperado.

**Observado e simulado.** No estado inicial, `known-true-p` e `known-false-p` só surgem de prova admissível, e nunca juntos. A busca aplica efeitos esperados a uma cópia simulada; todo passo que depende disso leva `predicted_only`. Um passo previsto nunca é precondição verificada nem motivo para despacho, e o estado efetivo só muda por nova observação, com a verificação de efeitos (F03) depois de uma execução externa.

**Requisitos na busca.** A busca reaproveita os `requires` da declaração canônica de cada transição e os avalia em cada estado simulado; a elegibilidade calculada no snapshot inicial não substitui essas pré-condições. Assim, `validate` pode ficar habilitada no plano hipotético pelo efeito previsto de `extract`. Guardas operacionais (`conflicting_operation_pending`, `operation_outcome_unproven`), `held` e `prevented` ficam presos ao snapshot observado: nenhum efeito previsto os satisfaz, e nada disso autoriza execução. Exemplo: com `validated = None`, a ação que exige `validated = False` não é elegível; um resultado futuro previsto de `validate` pode habilitar o passo seguinte só no plano hipotético.

**PDDL exportado.** PDDL clássico portável: nomes sanitizados com mapeamento bijetivo para os IDs do domínio; predicados de prova de aridade zero; precondições positivas explícitas; efeitos add/delete que mantêm `known-true` e `known-false` exclusivos; `:init` só com fatos provados; `:goal` da meta tipada. O par de arquivos é renderizado em bytes determinísticos, com SHA-256 no resultado. O compilador nunca aceita texto PDDL ou CLIPS de perfil, journal, agente ou transcript. Cada snapshot e meta geram um problema novo, porque as transformações do Fast Downward dependem do estado inicial e da meta ([documentação](https://www.fast-downward.org/latest/for-developers/problem-transformations/)).

## Busca e resultado

A busca ordena as ações de forma estável, deduplica estados imutáveis e respeita limites explícitos. O resultado é um destes estados:

| `status` | Quando |
| --- | --- |
| `goal_satisfied` | A meta já está provada pela observação; o plano é vazio. |
| `plan_found` | Há uma sequência de ações no modelo; só a primeira tem precondições observadas. |
| `search_limit` | O teto de profundidade ou de estados foi atingido antes de terminar. Nunca vira `unsolvable_in_model`. |
| `unsolvable_in_model` | A busca foi exaustiva no modelo finito e as condições relevantes tinham cobertura. Não afirma impossibilidade no mundo. |
| `abstain` | Observação incompleta ou incoerente, snapshot diferente, operação pendente, `held`/`prevented` ou guarda desconhecida: a razão é dita. |
| `invalid_model` | O catálogo ou a meta não passam na validação; o símbolo ou a ação são identificados. |

**Comparação com `propose`.** A primeira ação candidata é comparada à recomendação do mesmo snapshot por nome, estágio e capacidade. `agree` só quando ambas são uma ação elegível equivalente; `diverge` quando ambas são conclusivas e incompatíveis; `abstain` quando uma fonte é desconhecida, bloqueada, aguardando ou sem equivalente. Aquisições diferentes nunca produzem `diverge`.

**Saída JSON.** `shadow: true`, identidade e versão do domínio, meta, referência e alcance da observação, limites, digests de `domain.pddl` e `problem.pddl`, `status`, `comparison`, passos e razões de abstenção. Cada passo traz `capability`, `stage`, `human_only`, `expected_only: true` e, quando depende de efeito simulado, `predicted_only: true`. Nenhum campo diz `authorized` por mera elegibilidade.

## Interação com agentes externos

Direção futura: um agente externo propõe um **objetivo tipado** (vocabulário fechado do domínio, alvo e restrições), nunca fatos, `:init` ou fragmentos PDDL; o SAWE valida, observa, compõe o problema e devolve plano e razões. Uma proposta de workflow seria um grafo versionado de objetivos com dependências obrigatórias, validado sem efeitos, qualificado contra as fontes (`invalid`, `stale`, `waiting_for_evidence`, `blocked`, `accepted_shadow`) e adotado por revisão, sem reescrever a história das operações. Este recorte implementa só a consulta de uma Work Unit; o contrato externo, o schema e a persistência de workflows ficam para incrementos posteriores. O bloco opcional do diagrama é etapa futura.

```mermaid
sequenceDiagram
    actor Agente as Agente externo
    participant SAWE as SAWE
    participant Fontes as Journal e fontes
    participant Solver as Planejador
    participant Host as Adaptador de execução

    Agente->>SAWE: Propõe objetivo estruturado
    SAWE->>SAWE: Valida vocabulário, vínculos e dependências
    alt Proposta inválida
        SAWE-->>Agente: Diagnósticos com código e caminho
    else Proposta válida
        SAWE->>Fontes: Consulta estado, evidência e operações
        Fontes-->>SAWE: Fatos com referência e lacunas
        alt Evidência insuficiente
            SAWE-->>Agente: Abstenção: esperar observação ou reconciliação
        else Fatos suficientes
            SAWE->>SAWE: Compõe domínio e gera problema PDDL
            SAWE->>Solver: Busca limitada para a meta
            Solver-->>SAWE: Plano candidato, limite ou insolúvel no modelo
            SAWE-->>Agente: Próximo passo, comparação e razões (shadow)
            opt Execução autorizada (etapa futura, fora da v0.9.0)
                SAWE->>SAWE: Revalida estado, política e autoridade
                SAWE->>Host: Solicita uma operação reservada
                Host-->>SAWE: Recibo e identidade da tentativa
                SAWE->>Fontes: Reobserva efeito e atribuição (F03)
                SAWE-->>Agente: Progresso, reconciliação ou replanejamento
            end
        end
    end
```

## Critérios de aceite da Fase 2

| Cenário | Resultado exigido |
| --- | --- |
| Meta já provada | `goal_satisfied`, plano vazio, nenhuma escrita lógica. |
| Revisão técnica necessária, guardas provadas | Primeira ação compatível com `propose`, ou divergência fundamentada; um parecer não é dado como publicado. |
| `None` onde se exige `False` | Ação inelegível ou abstenção; nunca elegível por hipótese de mundo fechado. |
| Capacidade ou contrato ausente ou incompatível | `invalid_model` com o símbolo ou a ação; nenhum contrato inferido por nome parecido. |
| Operação pendente, resultado não provado, `held` ou `prevented` | Ação não recomendada, com a razão; a reserva continua valendo. |
| Decisão humana (export, merge) | Passo `human_only`; o plano não concede permissão nem executa. |
| Documentos: `extract → validate` | O segundo passo é só previsto; nenhum artefato é criado. Um resultado variável de `validate` não prova `findings_open = False` nem justifica `export`. |
| Snapshot alterado ou observação parcial | Abstenção coerente, sem comparar snapshots diferentes. |
| Teto de busca atingido | `search_limit`, nunca `unsolvable_in_model`. |
| Modelo finito completo sem caminho | `unsolvable_in_model`, com cobertura declarada e zero efeitos. |
| Mesma entrada, dois domínios | Bytes e digests reproduzíveis; o domínio documental não importa `sawe_dev`. |
| Journal sem permissão de escrita | A consulta funciona com fontes legíveis; `journal.db` e `user_version` não mudam. |

Os testes incluem casos adversariais contra a hipótese de mundo fechado e contra efeito previsto apresentado como observado, e mutações focais provam que a suíte detecta as duas. Procurar a string `(:action` não qualifica o PDDL. A validação externa verifica sintaxe e plano nos casos representativos; onde não for executada, o relatório diz isso e a exportação segue como experimental.

## Fases

- **Fase 1 (esta página, [#75](https://github.com/A11yDevs/sawe/pull/75)):** desenho e D1–D6 ratificadas, ligados ao roadmap e ao índice; naquela fase, F06 ficou como planejado em `current.md`. Hoje F06, S-1a, S-1b1, S-2a e S-1b2 estão em `main`, e nenhuma tag nova foi criada.
- **Fase 2 ([#76](https://github.com/A11yDevs/sawe/pull/76)):** núcleo, catálogos nos dois domínios, consulta opt-in, exportação PDDL, busca, comparação e a matriz acima, sobre a Fase 1 integrada. `current.md` muda só com o que os testes comprovarem; nenhum bump ou tag.
- **S-1a ([observação qualificada](#s1a), [#77](https://github.com/A11yDevs/sawe/pull/77)):** os fatos de entrada passam a citar fonte, revisão e escopo, com abstenção quando a leitura não sustenta a conclusão (O01–O12).
- **S-1b1 ([observação de execuções](#s1b1), [#78](https://github.com/A11yDevs/sawe/pull/78)):** primeira parte da S-1b, a leitura somente leitura do estado externo de uma operação registrada, que explica a espera ou a reconciliação sem decidir o efeito (S1B-01–S1B-14). O resto da S-1b, a reconciliação que muda estados, segue pendente.
- **S-1b2 ([reconciliação com escrita](#s1b2)):** em `main` desde [#80](https://github.com/A11yDevs/sawe/pull/80); segunda e última parte da S-1b, o `sawe reconcile` reescrito sobre o contrato da S-1b1, gravando só o fim do worker de uma execução identificada (S1B2-01 a S1B2-28, C01 a C22). A S-1b3 (recuperação de recibo) fica pendente.
- **S-2a ([vínculo das ações](#s2a)):** em `main` desde [#79](https://github.com/A11yDevs/sawe/pull/79); primeira parte da S-2, cada ação do catálogo conferida contra a transição canônica, a capability, o adapter declarado, o par instalado no host e o contrato nomeado (B01–B20). S-2b (parâmetros, implementações e observadores versionados) e S-3 (IR/PDDL versionado) seguem pendentes.

<a id="implementacao"></a>
## Implementação (Fase 2)

**Núcleo.** `sawe.planning` não conhece domínio: `catalog()` valida o catálogo contra as transições declaradas, as capacidades e os contratos do host (fail-closed, com código e caminho); `plan()` projeta os fatos, renderiza o PDDL e faz a busca em largura, em ordem de catálogo, avaliando em cada estado simulado os `requires` canônicos com `sawe.transitions.evaluate`; `compare()` confronta a primeira ação com `propose` sobre o mesmo snapshot; `shadow()` reúne os três. `held`, `prevented`, as guardas do núcleo e as do domínio (`holds`) ficam presas ao snapshot: um efeito que as toque é `invalid_model`, e um valor diferente do exigido é `abstain`. O PDDL tem `(:requirements :strips)`, predicados `known-true-*`/`known-false-*` e `allowed-*` (este só no `:init`, para as transições não retidas nem impedidas). Domínio e problema saem de um único vocabulário, que inclui os `holds`: todo átomo do `:init`, das precondições, dos efeitos e da meta é declarado em `:predicates` (teste estrutural). Nomes de meta seguem o `<name>` de PDDL 3.1 (minúsculas, dígitos, `-` e `_`, sem ponto); tipos malformados no catálogo são `invalid_model`, nunca exceção.

**Consulta.** `sawe plan TARGET --profile P [--goal G] [--max-depth N] [--max-states N] [--pddl]` existe onde um runtime oferece `plan`; ela abre o journal com `JournalReading` (cópia em memória; um journal ausente não é criado), devolve JSON em stdout, os digests sempre e os textos PDDL com `--pddl`. O perfil escolhe o catálogo com `"planning": "<id>@<versão>"`; sem isso, a consulta é recusada e nada muda em `next`, `dispatch` ou `context`.

**Software (`dev.review-cycle@1`, `sawe_dev.planning`).** Reaproveita a leitura de `context` (`_state` com `reconstruct(..., basis=True)`, sem registrar a Work Unit como `next`) e os mesmos fatos, guardas, `waived`, `held` e `prevented`. A meta é `owed_reviews_reported`: nenhuma reavaliação, revalidação ou consolidação devida. Cada ação só espera o que seu relatório resolve por si; o que ele conclui (achados, recomendação de merge, checks) fica desconhecido. `request_merge_decision` não está no catálogo: a comparação com `maintainer_review` se abstém (`no_equivalent_action`). Com achados bloqueantes, nenhuma revisão é devida: o plano é `goal_satisfied` e a comparação, `diverge` com `goal_satisfied_but_propose_acts` (a correção não é meta deste catálogo). PR fechado, mesclado ou de snapshot desconhecido, sobreposição desconhecida ou leitura incompleta resultam em abstenção.

**Documentos (`documents.planning@1`, `examples/documents`).** Metas `accessible_export` (padrão: `export_proven`, derivado só para o planejamento: verdadeiro quando a meta do domínio está provada, falso quando `exported` é falso) e `validated`. `validate` deixa `findings_open` desconhecido; `decide_export` é `human_only` e vinculado a `documents.export@1`. O snapshot é lido antes e depois da aquisição; se mudar, a consulta se abstém. O exemplo não importa `sawe_dev` nem `sawe_orca`.

**Validação externa (A15).** Fast Downward 23.06 (`up_fast_downward` 0.4.1, wheel macOS x86_64, sha256 `0edc4908…`), fora da CI obrigatória: `tests/test_planning.py::test_a15_*` roda com `SAWE_FAST_DOWNWARD=<fast-downward.py>` e `--search "astar(blind())"`. No catálogo de software (reavaliação devida), o plano do Fast Downward foi `request-reassessment`, `request-consolidation`, igual ao da busca em Python. O tradutor do Fast Downward aceita átomos não declarados no `:init`; por isso a declaração é garantida pelo teste estrutural, e o parser estrito `pddl` 0.6.1 (AI-Planning) confirmou, nos seis pares, que nenhum átomo do `:init` fica sem declaração e recusa nome de problema com ponto. Em 5 casos (três passos, desconhecido, `human_only`, `extract → validate` e o export documental com achados desconhecidos), o tradutor aceitou o par de arquivos, o plano encontrado foi o mesmo da busca em Python, e nos dois casos de abstenção por desconhecido o tradutor já detectou a tarefa sem solução relaxada e a busca explorou todo o espaço sem solução (saída 12). Sem prova de `known-*` para o desconhecido, nenhum planejador externo encontra caminho. Isso qualifica a interoperabilidade nesses seis casos, não em qualquer catálogo; um catálogo novo deve repetir a validação.

**Limites.** Uma Work Unit por consulta; nenhum plano é executado, autorizado ou gravado; a meta de software cobre só as revisões devidas, não o merge; só PDDL STRIPS sem tipos, objetos nem custos.

<a id="s1a"></a>
## Observação qualificada (S-1a)

**Em `main` desde [#77](https://github.com/A11yDevs/sawe/pull/77), fora da tag `v0.8.0`.** Os hosts não entregam mais fatos soltos ao F06: entregam uma **leitura** (`sawe.planning_basis`), validada antes da busca, em memória e sem esquema persistido.

- **Leitura.** Domínio, Work Unit e o snapshot usado também por `propose`; as **fontes** lidas (`journal`, `acquisition` ou `artifact`), cada uma com a revisão lida, a Work Unit a que se refere e `current`; os **fatos**, cada valor conhecido citando as fontes e revisões de onde foi lido; a cobertura; e as **operações** da Work Unit (identificador, tentativa, estado). Só o host constrói a leitura, a partir do que ele mesmo leu.
- **`current`.** `true` quando a fonte, lida de novo ao fim da consulta, ainda estava na revisão de onde os fatos foram lidos; `false` quando mudou; desconhecido quando não pôde ser lida de novo. Vale para a janela da consulta, não depois da resposta, e as fontes não formam um snapshot atômico entre GitHub, arquivos e journal: uma execução futura terá de reler tudo antes de um efeito real. Ter lido uma cópia não prova o journal vivo, e HEAD/base estáveis não provam reports ou checks correntes. Não há TTL geral.
- **Qualificação.** Valor conhecido sem fonte, com fonte de outra Work Unit, de outra revisão ou de revisão desconhecida, fato com tipo malformado, cobertura completa com lacunas, ou um mesmo par fonte/revisão citado por valores opostos: `invalid_model` com `code` e `path`. Fontes disjuntas em desacordo, fonte não corrente ou de frescor desconhecido, leitura incompleta, operação não encerrada (`intended`, `submitted`, `worker_completed`) ou incerta e `propose` sobre outro snapshot: `abstain`, com a razão. `None` exige a razão e nunca vira `False`. Um valor declarado como resultado de execução (`origin: effect`) só vale com a operação e a tentativa desta leitura, operação `committed` e veredito `proven` já dado pelo F03; sem isso, fica desconhecido e a razão aparece. Efeito esperado não é origem aceita.
- **Resposta.** A mesma do F06, com `observation_basis` (fontes com revisão e `current`, operações e, por fato, valor, fontes ou razões, sem conteúdo bruto). Uma abstenção pode trazer o PDDL hipotético, nunca passos. Para os mesmos fatos válidos e fontes estáveis, PDDL, digests e busca não mudam: comparado no teste com o caminho anterior e com `main@7e297e8`.
- **Software.** A aquisição inteira (PR, publicações, checks e requisitos, sobre a mesma cópia do journal) é feita duas vezes, e cada fonte é comparada consigo mesma: `github.revision` (`HEAD:base`), `github.pull` (estado, rascunho, mergeabilidade, corpo e referências da PR, sem o rollup), `github.publications` (artefatos publicados e sua cobertura) e `github.checks` (rollup e projeção dos checks exigidos). O `journal` é o digest das operações da Work Unit, do seu registro, referências e associações; ao fim, o arquivo é aberto de novo, só para leitura, e comparado com a cópia. Custo nas fixtures: 10 leituras do GitHub por `sawe plan` (`main`: 5), mais uma leitura do journal.
- **Documentos.** Uma fonte por arquivo (`source`, `structure`, `validation`, `export`, com `absent` quando o arquivo comprovadamente não existe), cada uma lida antes e depois da consulta, e o `journal`, com o mesmo digest e a mesma releitura do arquivo. `export_proven` verdadeiro é um efeito: cita a operação de export `committed`, sua tentativa e o veredito do F03.
- **Limites.** A segunda aquisição também relê as menções a outras PRs; os arquivos da PR são os do mesmo HEAD. Uma mudança depois da última releitura não é vista: por isso a resposta é shadow. O SAWE não certifica o conteúdo das fontes, que é do observador do domínio. Sem a reconciliação da S-1b, S-2/S-3, custos, multi-Work Unit, motor PDDL de runtime, importação de PDDL de terceiros, workflows persistidos, execução guiada ou integração com Core/Toolbox.

<a id="s1b1"></a>
## Observação de execuções (S-1b1)

**Em `main` desde [#78](https://github.com/A11yDevs/sawe/pull/78), fora da tag `v0.8.0`.** Enquanto uma operação da Work Unit não terminou de vez, a S-1a já se abstém. A S-1b1 diz por quê, de fora do journal: se a execução que o journal registrou está na fila, rodando ou encerrada, ou se isso não se sabe. Não decide o efeito.

- **Opt-in em código.** O host recebe um observador no construtor (`OrcaRuntime(execution_observer=...)`, `DocumentsHost(..., execution_observer=...)`); nada o carrega de perfil, journal ou agente. Sem observador, a resposta é a da S-1a, byte a byte. Com ele, a resposta ganha `execution_observation`: por operação, identificador externo, tentativa, fontes (revisão, cobertura, `current`, estado do worker e se o resultado foi dito) e o que falta (`wait`, `reconcile`, `identity_unknown` ou `unknown`), sem conteúdo bruto.
- **Contrato (`sawe.stateful_observation`).** O observador recebe a operação e a tentativa atual, como a cópia do journal as registrou, e responde uma leitura por fonte: `source`, `revision` (da projeção inteira), `scope`, `complete`, `operation_id`, `attempt_id`, `attempt_number`, `executor`, `external_execution_id`, `worker_status` (`queued`, `running`, `ended`, `unknown`), `result_status` (`known`, `unknown`) e `evidence_refs`. Ele só lê; não inicia, reenvia, marca nem libera. O núcleo valida (malformado: `invalid_model` com código e caminho) e qualifica, sem saber o que é executor, review ou documento.
- **Identidade.** Só se pergunta pela execução que o journal identificou: a tentativa atual, com o seu próprio recibo, e o `dispatch_id` gravado com ele (`record_receipt` grava os dois numa transação). O `dispatch_id` que a operação guarda de uma tentativa anterior, depois de `reopen` e de uma nova tentativa ainda sem recibo, não identifica a atual nem autoriza a consulta. Sem isso (timeout depois do início, sem recibo, ou só o ID antigo), o observador não é chamado e a resposta é `execution_identity_unknown`; nada se escolhe por horário ou capability. Uma leitura com outra operação, tentativa (identificador ou número), executor, identificador externo ou Work Unit é `execution_identity_conflict` e não é atribuída.
- **Frescor.** O observador é chamado duas vezes na janela da consulta, e o journal vivo é relido no fim; o digest do journal passa a incluir as tentativas das operações da Work Unit, com o recibo. Leitura parcial (`execution_incomplete`), sem revisão ou sem releitura (`freshness_unknown`), ausente (`execution_unobserved`) ou com outra revisão na releitura (`source_stale`) não é atribuída. A mesma fonte, na mesma revisão, dizendo duas coisas é `invalid_model`; fontes diferentes em desacordo são `executions_disagree`.
- **O que se conclui.** Fila ou execução: `execution_running`. Encerrada: `reconciliation_required`, porque o que ela fez é do veredito do efeito (F03), não do worker; um “success” do provedor não é `proven`, e a operação continua bloqueando como na S-1a. Um recurso nunca aparece liberado (`released: null`). Todas são razões de `abstain`, com `steps=[]`; nenhuma vira fato do plano. Achados de uma extração ou validação continuam desconhecidos até o relatório ser lido.
- **Custo.** Duas chamadas do observador por operação ativa e identificada; nenhuma leitura a mais do GitHub (10 por `sawe plan` nas fixtures, como na S-1a); a mesma reabertura do journal.
- **Limites.** Sem reconciliação que mude estados, `sawe reconcile` automático, nova tentativa, adaptador real (Orca, Toolbox) ou API pública de observadores: os dois observadores são fixtures. Operações encerradas não são observadas; seu efeito é julgado onde já era.

<a id="s2a"></a>
## Vínculo das ações planejáveis (S-2a)

**Em `main` desde [#79](https://github.com/A11yDevs/sawe/pull/79) (`472b101`), fora da tag `v0.8.0`.** O catálogo já liga cada ação, pelo nome, à transição declarada, de onde vêm `requires`, estágio, capability e `human_only`; não tem precondições próprias. A S-2a confere o resto da cadeia contra o que o host compôs em código: transição → capability declarada → par `(adapter, capability)` instalado → contrato nomeado.

- **Opt-in diagnóstico.** `sawe plan --bindings` liga a conferência numa consulta. Antes de qualquer execução guiada consumir vínculos, a ativação deve migrar para o perfil ou ficar sempre ligada (**proposta**, não implementada). Um runtime diz que a oferece com `supports_bindings = True`; o CLI recusa `--bindings` a outro com "does not support --bindings", antes de ler qualquer coisa.
- **Declarado e instalado.** O CLI passa ao `plan` do host, sempre, o adapter que o `domain.json` declara para cada capability (`planning_binding.declared_of`). O catálogo conhece só essas capabilities, nos dois hosts. O que está instalado é conferido só pela S-2a, com os pares que o host compôs (`OrcaRuntime.capabilities`; no exemplo documental, as ferramentas de `DocumentsHost.tools`, não o que `PRODUCES` descreve). Sem `--bindings`, uma capability declarada e não instalada não muda a resposta da F06. Por isso, desde a #79, um runtime sem `dispatch_developer` instalado responde à consulta sem `--bindings` como qualquer outro (por exemplo, `plan_found`); antes, a resposta era `invalid_model` com `unknown_capability`, porque o catálogo recebia os nomes instalados (teste `test_b18_*`).
- **Antes de ler.** `planning_binding.check` é pura: monta o catálogo e confere cada ação sem ler o trabalho. Os hosts a chamam logo depois de `planning.enabled`, antes do GitHub, dos arquivos, do journal e do observador. Em software, ela usa as transições como o perfil as declara (as padrão, quando ele não declara); o estágio dessas pode depender da leitura, o nome, a capability e os requisitos não. O plano é montado com as transições lidas, e uma transição lida que vincule uma ação de outro modo dá `invalid_model` com `bindings_changed`.
- **Regra (`sawe.planning_binding`).** Ação com capability: a capability declarada pelo domínio e o par exato instalado; o mesmo nome sob outro adapter não serve, e ser declarado não é estar instalado. Cada ação é conferida, qualquer que seja o resultado das outras. Ação sem capability (as recomendações do ciclo de software) recebe `no_direct_capability` e continua hipótese do plano.
- **Divergência: dimensão própria** (opção A do R79-02, **ratificada pelo mantenedor no merge da #79**). Cada ação diz seu `status`: `bound`, `no_direct_capability`, `capability_undeclared`, `capability_not_installed` ou `adapter_mismatch`; numa divergência, também `expected` (o par exigido) e `found` (os pares da capability sob outros adapters, ordenados). A resposta diz `bindings_status`: `complete` ou `broken`. `status`, passos, PDDL, comparação com `propose` e `reasons` do plano são os da consulta sem `--bindings`, e nenhuma razão de vínculo entra em `reasons`. `invalid_model` fica para registros de tipo errado (`type`, com o caminho exato, em qualquer ordem) e para o que o catálogo da F06 já recusa, com os códigos dele. A única situação em que `--bindings` muda o `status` do plano é `bindings_changed` (R79-08), que dá `invalid_model`: nela, a transição lida vincula a ação de outro modo que a declarada. Pelos hosts, `capability_undeclared` não ocorre: o catálogo recusa antes, com `unknown_capability`, a capability que o domínio não declara.
- **Contrato nomeado.** O contrato F03 `id@version` é conferido como nomeado e coerente com a capability da transição, contra o mapa `id@version → capability` que o host entrega ao catálogo. Não é conferido contra um verificador F03 instalado, e nomeá-lo não prova efeito.
- **Resposta.** Em toda consulta com `--bindings`, qualquer que seja o `status` (inclusive a abstenção de uma PR encerrada e o `invalid_model` da leitura): `action_bindings`, por ação em ordem de nome, com estágio, capability, adapter, `human_only`, contrato, estado e a definição canônica (transição e SHA-256 de nome, estágio, capability, `human_only` e `requires`); `action_bindings_sha256`, sobre a lista inteira, divergências incluídas; e `bindings_status`.
- **Erros.** `PlanningError(detail=...)` recusa as chaves `code`, `path` e `message`, que a razão já diz; uma razão é plana (`{"code", "path", "message", **detail}`). Uma única função, `planning.invalid_model`, monta a resposta `invalid_model`, para o catálogo, a leitura e a conferência antes da leitura.
- **O que não é.** Estar vinculado não é autorização nem decisão: `human_only` continua, e política, aprovação humana e nova leitura vêm antes de qualquer execução. Não há `not_executable`, parâmetros tipados, pacote PDDL, importador ou execução guiada.
- **Limites.** A instalação é a que o host declara em código; a S-2a não prova que uma implementação funciona. Em software, o estágio informado nos vínculos é o das transições declaradas, que a leitura pode nomear de outro modo.

<a id="s1b2"></a>
## Reconciliação com escrita (S-1b2)

**Em `main` desde [#80](https://github.com/A11yDevs/sawe/pull/80), fora da tag `v0.8.0`; chega na próxima tag.** Segunda e última parte da S-1b. A S-1b1 só lê o estado externo de uma execução registrada; a S-1b2 grava no journal, a partir dessa leitura, a única transição que ela sustenta: o fim do worker. Ela reescreve o `sawe reconcile` que já existia sobre o contrato da S-1b1, e corrige no caminho quatro defeitos dele: perguntar pelo `dispatch_id` guardado de uma tentativa anterior (RC-1), abortar o laço numa operação `intended` com `dispatch_id` antigo (RC-2), gravar sem conferir a revisão (RC-3) e gravar de novo, a cada execução, uma operação já em `worker_completed` (RC-4).

- **Tabelas (oráculo).** As tabelas S (leitura de uma fonte, 72 combinações), O (operação, 2160) e H (regra do host Orca, 8), cada combinação em exatamente uma linha, estão em [`tests/fixtures/reconciliation/tables.json`](https://github.com/A11yDevs/sawe/blob/d05007f7ee44e19a19b5958e6426dec90c5f9336/tests/fixtures/reconciliation/tables.json); a W (mapeamento do Orca) é normalização da fonte, em `sawe_orca.reconciliation`. A paridade exaustiva dos módulos CLIPS contra as tabelas roda na suíte (77.852 casos).
- **Julgamento em CLIPS** (D-R5, **decidida pelo mantenedor**). `sawe.reconciliation` 1 (tabelas S e O) e `sawe_orca.reconciliation` 1 (tabela H), carregado depois do núcleo. Cada conclusão nomeia a linha de onde vem. Python faz só a projeção P (P01 a P10), a guarda X01 e a escrita.
- **O que se grava** (D-R1, opção A, **ratificada pelo Arquiteto, por delegação do mantenedor, em 21/12/2026**). Só `submitted → worker_completed` e `uncertain → worker_completed`, e só quando todas as fontes da leitura atribuída dizem `ended` (linha O13). Nunca `committed`, `not_committed` nem `abandoned`, e nenhum `record_receipt`: a recuperação de recibo fica para a S-1b3. O evento traz `{"detail", "evidence"}`: a linha, a tentativa, o id externo, as fontes com revisão, as referências, as versões das regras e o digest. `observation`, `receipt`, `expectation` e `attempts` não mudam.
- **Identidade** (D-R2, opção A, **ratificada pelo Arquiteto, por delegação do mantenedor, em 21/12/2026**). A mesma `stateful_observation.identity` da S-1b1: o recibo da tentativa atual, ou, numa operação registrada (`adopt`: sem tentativas, `attempt` 0, `origin` externa, estado diferente de `intended`), o `dispatch_id` com que foi registrada. Na registrada, a leitura não nomeia tentativa, e nomear uma é conflito. Sem identidade, o observador não é chamado. Consequência declarada: `sawe plan` com observador passa a observar operações registradas, que antes eram `execution_identity_unknown`.
- **Unanimidade.** Uma fonte com razão (identidade em conflito ou desconhecida, leitura parcial, frescor desconhecido, obsoleta) faz a operação se abster (O08), mesmo que outra fonte diga `ended`. Fontes atribuídas em desacordo dão `executions_disagree` (O10).
- **Revisão.** A revisão da operação é lida antes da primeira leitura do observador e relida depois da segunda (O05). A escrita passa essa revisão a `Journal.mark(..., revision=...)`, conferida na mesma transação (X01): se algo foi gravado da operação desde então, nada é gravado, a resposta é `journal_changed`, e não há nova tentativa. Um erro numa operação é dito dela e não interrompe as outras.
- **Observador Orca.** Lê só `worker-show`. No Orca, a identidade da fonte é o dispatch: com execução vinculada pelo recibo, o observador lê o registro completo (`worker-show --full`, `Orca.worker`) e confere dispatch, run e task, como o `track` (`same_execution`); sem ela, lê o resumo (`Orca.seen`) e confere o dispatch. Ele **ecoa** do journal o que o Orca não conhece (operação, tentativa, executor e escopo). O vínculo entre tentativa e dispatch é garantido pelo journal, porque `record_receipt` grava os dois numa transação. A revisão é o SHA-256 da projeção normalizada (dispatch, run, task, estado e liveness). Tabela W: `exited` com estado terminal é `ended`, `live`/`running` é `running`, e qualquer outro caso, inclusive `exited` com estado não terminal, é `unknown`.
- **Regra legada `failed`** (D-R3, opção B, **ratificada pelo Arquiteto, por delegação do mantenedor, em 21/12/2026**). Uma operação não acompanhada (sem propósito) cujo worker terminou `failed` ou `cancelled` vai para `failed` (linha H03 → O14), como o `sawe reconcile` sempre fez. Isso é do host `sawe_orca`, nunca do núcleo, e passa pela mesma identidade, unanimidade e revisão. O núcleo só admite `failed` vindo de um host, e nada além disso.
- **Relação com os comandos.** `sawe reconcile` é o único que grava a partir da observação de uma execução. `sawe operation track` continua o único que julga o efeito (F03 ou legado) e parte de `worker_completed` quando o `reconcile` chegou antes; as duas escritas se excluem pela revisão. Desde a S-1b2, o `track` do Orca também não lê o fim de worker de uma execução que o journal não identificou (antes, tomava o fim da tentativa anterior). `sawe operation close` continua o único abandono. `sawe plan`, `sawe next` e `sawe context` continuam sem escrever; depois de um `reconcile`, a operação em `worker_completed` ainda não está provada, e o plano continua se abstendo. Depois de um `reconcile`, `sawe plan` continua dizendo `reconciliation_required` para a operação, porque, na S-1b1, essa razão quer dizer que o efeito ainda espera o seu veredito (pelo `track`); o estado da operação em `execution_observation` mostra se o fim já foi gravado. Sem identidade, o `track` grava a observação com o objetivo `unproven` e `attribution: "execution_unidentified"`: o que se provou de uma execução não identificada não se prova desta.
- **`--dry-run`** (D-R4, opção A, **ratificada pelo Arquiteto, por delegação do mantenedor, em 21/12/2026**). `sawe reconcile --dry-run` toma as mesmas decisões sobre uma cópia do journal (`JournalReading`), não grava nada e responde `would_reconcile` no lugar de `reconciled`, com `dry_run: true`. Sem a flag, o comportamento é o de antes: `reconcile` grava.
- **Saída.** Compatível com a anterior (`operation_id`, `state`, `dispatch_id`, `orca`, `detail`, e `reconciled` só quando algo foi gravado), mais `attempt`, `outcome`, `row`, `reasons` e `written`. Uma operação que o Orca não foi perguntado, embora tenha `dispatch_id`, diz `orca: "not_asked"`.
- **Custo.** Duas leituras do Orca por operação ativa identificada (o legado fazia uma) e uma execução das regras por chamada.
- **Limites.** Sem recuperação de recibo (S-1b3), sem reconciliação disparada por `plan`, `next` ou `context`, e `DocumentsHost` não ganha `reconcile` (o núcleo é exercitado pelos testes com o observador de fixture). Um journal que passou pelo `sawe reconcile` da `v0.8.0` pode ter operações em `worker_completed` cuja tentativa atual não tem recibo (RC-1); desde a S-1b2, o `track` não atribui mais o fim a elas, e elas ficam até um `sawe operation close` humano, com autorização.
