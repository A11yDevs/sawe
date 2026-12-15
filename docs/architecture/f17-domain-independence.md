# SAWE — F17: Domain Independence & Kernel Boundary

**Status:** Revisão 3 — proposta para ratificação pelo mantenedor (baseline limpa 0.2.0 e CLI extensível)  
**Baseline:** PR A11yDevs/sawe #13, HEAD `c0e3dbfd537d43ab86456d757576f9489041b9c1`, base `acc724d51c04b0a2fc503426bdd0195af8685fc4`  
**Implementação de referência:** PR #14, HEAD auditado `ab9b2a1de25f680a86d9a3db87b21533606f69cb`; revisão focal e extensão da CLI pendentes. Reconciliar a base após o merge da #13.
**Escopo:** refatoração incremental do kernel e das fronteiras de integração; baseline persistente limpa 0.2.0; preparação para F10  
**Modo de operação:** Shadow / Managed Observation. Sem habilitação de execução autônoma.

## 1. Propósito e autoridade

O SAWE (Symbolic Agentic Workflow Engine) é um motor genérico para observar, coordenar e, em incrementos futuros, planejar e executar workflows agênticos simbólicos. O workflow de desenvolvimento do Acessilia é o primeiro domínio de aplicação; não define o kernel.

Esta especificação concretiza a diretriz do `AGENTS.md` de manter `sawe` independente de domínio, Orca, GitHub, ACP e LLMs. Complementa o prompt F17 e seus achados DI-01 a DI-12. Após ratificação humana, os requisitos marcados **DEVE**, **NÃO DEVE** e as invariantes são normativos para F17; exemplos de interfaces, nomes de módulos e layouts físicos são propostas não normativas.

O workflow canônico do Acessilia e o ACP externo permanecem normativos no respectivo domínio. Esta especificação não os substitui, não ratifica políticas novas de execução e não concede autorização para merge, encerramento ou cleanup. Divergências materiais devem ser encaminhadas ao mantenedor. A PR #13 é a baseline examinada, não uma afirmação de que já foi mesclada ou instalada.

## 2. Objetivos e não objetivos

### Objetivos

- Separar mecanismo simbólico, semântica de domínio e infraestrutura.
- Preservar observação, persistência, idempotência, exclusividade, autorização delimitada, proveniência e reconciliação desenvolvidas até #13.
- Tornar possível adicionar um domínio sem modificar o kernel para acomodar conceitos daquele domínio.
- Demonstrar reutilização mediante um segundo workflow não relacionado a desenvolvimento de software.
- Preparar uma base genérica para F10 (reconstrução de contexto operacional) e, posteriormente, planejamento simbólico.

### Fora do escopo

PDDL e Fast Downward; execução autônoma; implementação real do pipeline Acessilia; novas integrações com runtimes de LLM; distribuição independente de pacotes; daemon, HTTP, MCP, barramento de eventos, framework de plugins ou segunda infraestrutura de persistência. Não implementar um sistema universal de ontologias, uma linguagem de regras própria ou um modelo distribuído de locks por antecipação. Preservar Python, SQLite e o mecanismo OPA existente.

## 3. Fronteiras e direção das dependências

```mermaid
flowchart TB
    APP[Composition root / CLI / aplicações]
    DEV[Domínio de desenvolvimento]
    DOC[Domínio documental de demonstração]
    ADP[Adaptadores Orca, GitHub, Git, ACP, runtimes]
    LOCAL[Adaptadores locais de demonstração]
    K[Kernel SAWE: contratos, estado, transições, operações]
    SQL[Persistência SQLite]
    OPA[Políticas OPA]
    APP --> DEV
    APP --> DOC
    APP --> ADP
    APP --> LOCAL
    DEV --> K
    DOC --> K
    ADP --> K
    LOCAL --> K
    APP --> SQL
    APP --> OPA
    SQL --> K
    OPA --> K
```

As setas representam dependências de código ou composição, não ordem de execução. Adaptadores podem depender de contratos do domínio que implementam; o domínio não deve importar uma implementação concreta de infraestrutura para executar sua lógica. O kernel chama portas fornecidas pelo host. Uma distribuição Python única é suficiente neste incremento. SQLite e OPA podem permanecer em módulos existentes dentro de `sawe`, desde que não definam a semântica universal do domínio.

| Camada | Responsabilidade | Proibido |
|---|---|---|
| Kernel | Identidade, estado, evidências normalizadas, avaliação de precondições, operações, reservas, registro e reconciliação | Conhecer PR, issue, merge, ACP, worktree, GitHub, Orca, nomes de modelos ou formatos de relatórios concretos como requisitos universais |
| Domínio de desenvolvimento | Significado de issue/PR, avaliações e correções, gates, variantes, objetivos, regras de associação, projeções | Impor essas regras aos demais domínios |
| Domínio documental demo | Significado de documentos, revisões, validação, correção e exportação | Exigir credenciais GitHub ou ACP, simular artificialmente PRs para satisfazer o kernel |
| Adaptadores | Observar e executar operações concretas, interpretar formatos externos, devolver evidências com proveniência | Decidir unilateralmente autorizações ou promover ausência de evidência a sucesso |
| Composition root | Resolver domínio/perfil, conectar implementações a portas, expor CLI e compatibilidade | Importar módulos dinamicamente a partir de configuração não confiável; conceder autoridade por composição |

### Organização sugerida (não normativa)

Manter `sawe` como kernel; extrair a semântica de software para `sawe_dev` (ou nome equivalente); manter `sawe_orca` como integração e composição compatível. A interpretação normativa ACP pode ficar no adaptador ACP, com as regras de revisão e merge no domínio de software. Adaptadores GitHub/Git e Orca não precisam ser separados em distribuições agora. O módulo `managed.py` é uma boa base; `engine.py`, `domain.py`, `layout.py` e o mecanismo de políticas devem ser reutilizados. Não criar classes ou módulos sem uso comprovado.

## 4. Modelo conceitual mínimo

| Conceito | Contrato semântico |
|---|---|
| Domain | Identifica e versiona o vocabulário, capacidades, precondições, efeitos, regras e critérios de aceitação. Configuração não é autorização. |
| WorkUnit | Identidade durável de trabalho, associada a domínio, sujeito e objetivo; independente de execução ou artefato particular. |
| ResourceRef | Referência tipada e qualificada por namespace/autoridade; identificador opaco para o kernel. |
| Snapshot | Conjunto de revisões relevantes de recursos; o domínio determina quais são necessárias e comparáveis. |
| Fact | Proposição observada com valor verdadeiro, falso ou desconhecido, escopo, revisão e evidência de suporte. |
| Goal / Effect | Condição desejada / alteração esperada, expressas em vocabulário do domínio. Não são fatos até observação suficiente. |
| Capability | Contrato de uma atividade observável/executável, identificado e resolvido por registro explícito. |
| Operation | Instância semântica de trabalho orientada a efeitos, ligada a WorkUnit, capacidade e parâmetros materiais. |
| Attempt | Tentativa concreta de uma Operation; distingue reexecuções, despachos e mudanças de runtime/modelo. |
| Evidence | Registro de observação, fonte, escopo, tempo e conteúdo ou referência verificável; não é necessariamente prova de um efeito. |
| Transition | Candidata a mudança de estado/ação, com precondições explícitas e restrição de autoridade. |
| Authorization | Concessão delimitada e verificável para uma capacidade, sujeito e parâmetros; não decorre da elegibilidade lógica. |

### 4.1 Identidade e referências

WorkUnit DEVE ter ID estável no escopo do domínio e da instância/projeto. O kernel NÃO DEVE derivar a identidade de uma sintaxe de issue ou PR. Não colidir recursos com o mesmo ID em namespaces diferentes. Uma associação posterior não renomeia a WorkUnit.

Exemplo de contrato mínimo, não de schema obrigatório:

```python
@dataclass(frozen=True)
class ResourceRef:
    namespace: str
    kind: str
    identifier: str

@dataclass(frozen=True)
class WorkUnit:
    id: str
    domain: str
    subject: ResourceRef
    goal: str
    profile: str | None
```

O relacionamento entre WorkUnit e referências externas preserva tipo, fonte, força da evidência, momento e estado de verificação. `declared`, `closes_issue`, `created_by_operation` continuam distinguíveis na integração de software; o kernel não precisa conhecer esses nomes nem fixar sua ordem. Uma associação declarada nunca se torna comprovada por mera persistência. O domínio decide cardinalidade: a restrição atual de uma PR por unidade deve permanecer na compatibilidade de software, mas não ser universal. Suporte operacional a múltiplas PRs não é requisito de F17.

### 4.2 Snapshots, fatos e findings

Snapshots podem conter uma ou várias revisões, por exemplo `{source: hash, structure: revision}` no domínio documental, ou `{head: sha, base: sha}` no domínio de software. Revisão ausente ou incomparável não comprova igualdade. Preservar estado inicial, estado entregue e estado atual e sua aplicabilidade. Evidência histórica válida não comprova automaticamente o estado atual.

Findings podem permanecer na camada de domínio enquanto não houver abstração comum demonstrada. Se compartilhados, sua identidade deve usar escopo/WorkUnit, origem e identificador local, sem exigir GitHub. Preservar as distinções entre achado, correção alegada, reavaliação independente, resolução e necessidade de revalidação. O normalizador ACP preserva a identidade canônica anterior ou uma correspondência explícita no domínio de software; não recriar RVs por troca de representação.

Fatos usam lógica trivalente: `true`, `false`, `unknown`. A ausência de um fato requerido ou uma observação falha impede conclusão positiva. Conflitos de evidência permanecem explícitos; precedência, supersessão e relevância dependem das regras declaradas do domínio. Não inventar um novo formato universal de ACP.

### 4.3 Capacidade, operação e tentativa

Preservar a separação existente `Action`, `Capability.observe`, `Capability.execute`, `DecisionEngine`. A capacidade é resolvida por registro explícito fornecido pelo host; não por uma lista universal de `dispatch_developer`. Um domínio desconhecido ou uma capacidade não registrada falha de modo conservador.

A Operation persiste a intenção material, objetivo, snapshot inicial conhecido, efeitos esperados e parâmetros que determinam sua identidade. A Attempt mantém identificadores externos (run/task/dispatch ou equivalentes), executor, resultados e evidências. Alterar modelo, renovar autorização ou recuperar uma sessão não cria automaticamente nova intenção material. Quando o significado do trabalho muda, o domínio determina uma nova identidade ou replanejamento. Na baseline 0.2.0, a identidade semântica deve permanecer estável entre tentativas e reinícios; não é exigido reconhecer chaves dos schemas experimentais anteriores. O registro de um despacho externo é observação, não uma reserva retroativa de autoridade nem um novo despacho.

## 5. Portas mínimas e fluxo de controle

Utilizar Protocols/funções injetáveis e estruturas existentes. As assinaturas abaixo expressam responsabilidades; não exigem uma camada de classes para cada porta.

| Porta | Entrada / saída | Responsável |
|---|---|---|
| Target resolution | referência externa → WorkUnit / referências / evidências de associação | Domínio + adaptador |
| Observation | WorkUnit + contexto → evidências e fatos de domínio, com lacunas explícitas | Observadores |
| Effect assessment | expectativa + evidências → avaliação por efeito e aplicabilidade | Domínio |
| Execution observation | Attempt → liveness, entrega, identidade, recibos e lacunas | Adaptador do executor |
| Policy decision | ação/fatos/autoridade → decisão, razões | Mecanismo de políticas + domínio |
| Persistence | unidades, operações, tentativas, eventos, recursos e referências | Journal existente |
| Projection | estado avaliado → saída completa/compacta | Host/domínio |

Fluxo observacional: resolver alvo → coletar evidências → normalizar fatos → reconciliar operações → avaliar efeitos e conformidade → avaliar transições → projetar decisão. Não há despacho nesse fluxo. Uma falha de aquisição não pode ser tratada como ausência comprovada de trabalho. A coleta é orientada aos eventos já adotados no workflow, sem polling permanente.

O fluxo futuro de execução exigirá avaliação de política, autorização explícita vinculada aos parâmetros efetivos e reserva durável antes de produzir efeitos. F17 preserva as capacidades existentes e seus limites; não amplia seu uso live.

## 6. Semântica de operações e invariantes

Preservar as quatro dimensões introduzidas na PR #13:

| Dimensão | Estados preservados |
|---|---|
| Worker | running / ended / unknown |
| Delivery | confirmed / associated / consistent / none |
| Objective | proven / unmet / unproven / pending |
| Compliance | compliant / non_compliant / unknown; verificações individuais satisfied / violated / conditional / unknown |

Os nomes atuais podem permanecer como API de compatibilidade. Os significados não podem ser enfraquecidos.

- I01 — Encerramento do executor não comprova entrega, e entrega não comprova objetivo.
- I02 — Efeitos esperados não se tornam fatos por previsão, declaração do executor ou sucesso do comando isolado.
- I03 — Atribuição da entrega à tentativa exige evidência suficiente. Não atribuir efeitos de outra tentativa por coincidência temporal.
- I04 — Objetivo e conformidade são independentes. `objective=proven` pode coexistir com `compliance=unknown`; isso não cria autorização.
- I05 — Uma violação de perfil observada não se torna compatibilidade por política. Outras violações e incertezas permanecem explícitas; a política de observação não é política de execução.
- I06 — Uma operação potencialmente ativa ou com resultado incerto não pode ser repetida automaticamente nem ter seu recurso exclusivo liberado sem reconciliação segura.
- I07 — Correção e reavaliação preservam identidade do achado, proveniência e revisão avaliada.
- I08 — Histórico de operações terminais da baseline vigente permanece consultável. O histórico experimental anterior é preservado em arquivo separado conforme a seção 8. Falha ou não conformidade relevante não deve desaparecer semanticamente apenas porque a operação saiu da lista de pendentes. F17 deve ao menos preservar e expor esses registros; qualquer mudança no gate normativo requer validação do domínio.
- I09 — Abandono exige autoridade adequada, evidência de término, motivo e registro. Não é mecanismo para simular sucesso ou dispensar validação.
- I10 — Evidência de execução e política devem ser versionáveis e auditáveis. Alterações de configuração não reescrevem retrospectivamente as observações.

## 7. Transições, políticas e autorização

### 7.1 Separar elegibilidade de autoridade

O avaliador genérico recebe fatos e transições declaradas, guardas e impedimentos do domínio. `human_only` indica que a ação depende de decisão humana; não injeta MERGE_READINESS. A regra de merge permanece obrigatória no domínio de desenvolvimento e não pode ser omitida por uma configuração permissiva. A exportação do demo possui suas próprias precondições.

```text
Evidência → fatos → elegibilidade lógica → decisão de política
            → autorização efetiva (quando requerida) → execução
```

Uma recomendação não é autorização. A política pode restringir uma transição elegível, mas não promover um fato desconhecido a verdadeiro. O motor não deve gerar `action` a partir de etapa pendente ou de fallback textual sem uma transição elegível. Distinguir `action`, `pending_stage`, `waiting`, `reconciliation`, `terminal`. Se houver operação em curso conflitante, o estado deve impedir despachos concorrentes, mesmo que a etapa lógica seja conhecida. O domínio informa conflitos específicos; a proteção de recursos e resultados incertos pertence ao kernel.

### 7.2 Autorização

Preservar vínculo de autoridade, escopo, capacidade, digest de parâmetros materiais, validade, perfil e restrições. O domínio define os parâmetros materiais; o kernel/serviço de autorização verifica a correspondência exata. Não converter ausência de autorização em aprovação. Separar leitura, registro observacional, abandono e execução. O modo observacional pode registrar `not_provided` ou `unknown`, sem ampliar permissão. Uma associação externa meramente declarada não estende automaticamente o escopo de uma autorização. Preservar as restrições vigentes de abandono e a responsabilidade humana por merge/cleanup.

OPA continua sendo o mecanismo de políticas existente. Não criar uma segunda linguagem de políticas. As regras de conformidade do Managed Observation continuam registradas e aplicadas, sem serem confundidas com permissões live. Mudanças materiais nas políticas do Acessilia precisam de aprovação humana.

## 8. Persistência, recursos e baseline limpa 0.2.0

### 8.1 Decisão de compatibilidade persistente

Manter um único journal SQLite, com schema genérico, versionado e validado. A 0.2.0 constitui uma fronteira incompatível com os formatos persistentes experimentais anteriores. A compatibilidade de CLI, domínio, workflow e ACP permanece obrigatória; compatibilidade de leitura/escrita do banco antigo não é exigida nesta transição excepcional.

O relato do Developer informa que o journal operacional contém zero operações, tentativas e eventos, e 12 PRs observadas. Essa informação justifica a proposta, mas DEVE ser revalidada antes de qualquer mudança operacional, inclusive a existência de outros journals e de workers ativos. O protótipo local não foi auditado independentemente.

Remover a importação de `journal.json`, o tradutor e o comando `journal migrate` para schemas experimentais, aliases de chaves antigas, campos e ramificações exclusivamente legados. Remover recuperação de recibos gravados apenas na tentativa somente se a atomicidade atual e os testes demonstrarem que esse estado não é alcançável no fluxo suportado. Preservar recuperação de falhas e estados incertos legítimos. `run_id` e `task` específicos do Orca devem permanecer em metadados da integração, não como colunas obrigatórias do kernel. Preservar `dispatch_id`, `--config` e a proteção estrutural existente enquanto necessários. Não implementar antecipadamente migrações futuras.

### 8.2 Identidade canônica e exclusividade

A reserva de um recurso DEVE ser transacional e compartilhada por operações adotadas e despachadas. Worktree, árvore documental ou arquivo são recursos concretos; o kernel trabalha com identidade genérica, qualificada por namespace/autoridade e opaca quanto à infraestrutura. Preservar capacidade/slots, idempotência e o tratamento conservador de workers incertos.

O adaptador responsável DEVE resolver as representações `id:…` e `identity:…` para uma mesma identidade canônica quando houver evidência de que designam a mesma worktree no mesmo escopo. Não basta substituir prefixos: verificar identidade do recurso, escopo da instalação e correspondência entre identificadores. Identificadores semelhantes de recursos distintos não podem colidir. Se a equivalência necessária não puder ser comprovada, bloquear a execução que depende da exclusividade e reportar a lacuna; não presumir que os recursos são distintos.

Ambas as origens de operação usam a mesma porta de reserva e a mesma proteção transacional. Uma operação possivelmente ativa ou incerta mantém sua reserva até reconciliação segura, nos termos de I06. O registro de operação externa não autoriza seu despacho nem garante exclusividade retroativa sobre ações realizadas fora do SAWE. Se a adoção descobrir conflito já existente, registrar a situação sem mascará-la nem liberar o recurso para novo despacho. O escopo da garantia é o journal e os participantes que respeitam o mecanismo; não prometer lock distribuído sobre Orca ou outros executores.

Testes obrigatórios: mesma worktree com representações distintas, nas duas ordens de registro; disputa concorrente por conexões independentes; operação incerta e reinício; liberação somente após resolução segura; recursos distintos sem colisão; identidade ambígua sem autorização de novo despacho. Usar fixtures, sem lançar workers reais.

### 8.3 Validação de schema e isolamento

A 0.2.0 DEVE rejeitar journal de formato incompatível antes de qualquer alteração de schema ou dados. Validar versão e estrutura efetiva: tabelas, colunas, tipos, chaves, restrições e índices relevantes. Evitar comparação textual frágil de SQL; quando alguma restrição não puder ser inspecionada diretamente, utilizar verificação estrutural equivalente ou representação canônica justificada. Não reparar automaticamente um banco incompatível. Testar versão ausente/incorreta, estrutura adulterada apesar de versão correta, arquivo legado e abertura concorrente.

Preservar a proteção que impede a versão anterior de escrever no schema novo, inclusive o índice identificado pelo Developer, enquanto necessária. Não confiar exclusivamente nessa proteção: usar isolamento operacional por diretório de estado e impedir uso simultâneo de versões incompatíveis. Ensaiar abertura da baseline nova pela versão anterior em cópia descartável. Caso não seja possível garantir rejeição sem escrita pela versão anterior, exigir isolamento explícito de caminhos e reportar essa limitação, sem alterar o banco real.

### 8.4 Procedimento de transição (somente após autorização humana)

1. Confirmar merge das PRs #13 e #14, nessa ordem, e identificar os commits efetivamente instaláveis. Registrar versão antiga, executável, configuração, caminhos de estado e inventário dos journals.
2. Suspender novos despachos e aguardar término/reconciliação de todos os workers relevantes, sem interrompê-los abruptamente. Verificar ausência de reservas ativas, tentativas incertas e operações não reconciliadas. Se houver estado relevante que não possa ser descartado com segurança, interromper a transição e consultar o mantenedor.
3. Parar os processos que acessam o journal. Arquivar o diretório inteiro de estado (incluindo WAL/SHM e outros auxiliares existentes) de forma consistente com SQLite. Registrar hashes e inventário do arquivo arquivado e preservar uma versão executável compatível com sua leitura. Não excluir os dados nem misturar journals experimentais separados.
4. Instalar a 0.2.0 integrada, preservar configuração, perfis, políticas e validador ACP, atualizar a skill. Criar um diretório de estado vazio, explicitamente isolado da versão anterior (preferencialmente versionado), configurar de forma consistente a CLI e o Coordinator e executar `sawe doctor` e `sawe status`.
5. Confirmar journal novo vazio e schema correto, reobservar PRs em modo somente leitura e reconciliar o estado externo antes de permitir novos despachos. Autorizações anteriores devem ser reavaliadas; o reset não as amplia nem cria autorização nova. Preservar GitHub, worktrees, sessões e evidências experimentais.
6. Ensaiar rollback em cópias: parar a versão nova, arquivar também seu estado e restaurar a versão/configuração anterior com seu próprio diretório de estado. Não sobrescrever o arquivo histórico nem perder operações novas silenciosamente. Rollback não desfaz efeitos externos; reconciliá-los antes de retomar.

Nesta PR são autorizáveis apenas código, documentação e testes em cópias. Merge, tag, atualização da instalação estável e transição operacional exigem decisões separadas do mantenedor. A dispensa de migração é excepcional para a 0.2.0 experimental; uma versão futura com operações reais exigirá estratégia de evolução de dados aprovada, não reset automático.

## 9. Compatibilidade e composição

Manter `sawe next OWNER/REPO#N --profile ... --compact`, `operation register/track/show/associate/close`, `doctor`, `status`, `reconcile` e os comandos existentes de check/dispatch, com os limites atuais de autoridade. As opções Git (`--head`, `--base`, `--pr`, `--finding`) pertencem à integração de software, não ao contrato universal. O composition root seleciona o domínio/perfil e os adaptadores de forma explícita; não construir carregamento arbitrário de código por strings de configuração.

As projeções de software preservam campos utilizados pela skill sawe-pilot e pelos consumidores existentes. Campos adicionais devem ser compatíveis ou versionados. Uma projeção compacta não pode esconder impedimentos necessários para a decisão. A API genérica deve funcionar sem importar ou inicializar Orca, GitHub ou ACP. A CLI geral pode compartilhar parser e comandos; não é obrigatório criar outro executável.

### 9.1 Extensibilidade da CLI

A CLI é uma camada de apresentação e composição, não parte da semântica do kernel. O SAWE DEVE distinguir comandos universais, comandos específicos de domínio e comandos específicos de infraestrutura. Comandos universais operam sobre contratos genéricos; comandos especializados são registrados pelas respectivas integrações, sem modificar o kernel ou seu parser universal para cada novo domínio.

#### Composição e registro

- O host DEVE fornecer explicitamente as extensões disponíveis e as implementações de domínio e capacidade. O perfil seleciona um domínio previamente registrado; não importa código nem concede autorização.
- Cada extensão DEVE possuir namespace próprio. Colisões de namespaces, comandos reservados ou registros duplicados DEVEM ser recusadas de forma determinística na composição, sem sobrescrita silenciosa.
- A extensão DEVE poder registrar subcomandos, argumentos, ajuda e handlers. O parser universal NÃO DEVE conter condicionais para reconhecer cada domínio novo. Reutilizar os hooks `options` e `parameters` existentes quando úteis, sem manter dois mecanismos concorrentes de despacho.
- O comando `--help` DEVE mostrar somente comandos disponíveis na composição corrente, sem inicializar executores, acessar rede ou abrir o journal apenas para apresentar ajuda.
- A CLI DEVE resolver o runtime/domínio dos comandos universais a partir do perfil quando o comando depender de domínio. Operações identificadas por ID devem respeitar seu domínio persistido e rejeitar perfil incompatível. Comandos globais que não dependem de domínio não devem exigir um perfil artificial. Se uma resolução necessária for ausente ou ambígua, recusar com diagnóstico, sem recorrer silenciosamente a Orca.
- Uma composição documental isolada DEVE funcionar sem importar ou inicializar `sawe_dev`, `sawe_orca`, GitHub ou ACP. Uma composição de teste com ambos os domínios DEVE permitir selecionar cada um por perfil sem alterar o parser universal.

#### Semântica e segurança

Os handlers DEVEM delegar às interfaces apropriadas. NÃO DEVEM implementar regras de negócio, avaliação de efeitos, políticas, autorização ou persistência diretamente. Registrar um comando, selecionar um perfil ou listar uma capacidade não autoriza execução. Comandos com efeitos externos DEVEM utilizar o mesmo caminho de autorização, idempotência, reserva de recursos, tentativa, evidência e reconciliação que a API do motor. Comandos somente leitura não devem acionar executores. A introdução de comandos não habilita execução autônoma nem novos despachos reais.

#### Compatibilidade

Preservar o executável `sawe`, os comandos, argumentos, códigos de saída e formatos JSON relevantes ao Coordinator e à skill `sawe-pilot`, incluindo `--config`, `--compact` e opções especializadas existentes. A compatibilidade deve residir na composição ou na integração pertinente, não em regras de software incorporadas ao parser universal. Não exigir migração dos snippets do Coordinator. Campos novos devem ser aditivos ou explicitamente versionados conforme seção 9.

#### Contrato ilustrativo (não normativo)

```python
class CLIExtension(Protocol):
    namespace: str
    def register_commands(self, subparsers) -> None: ...

# O host fornece extensões e serviços previamente construídos.
main(argv, extensions=[document_cli, dev_cli], runtimes=registered_runtimes)
```

Os nomes e assinaturas acima são ilustrativos. Um registro explícito de funções ou objetos e o `argparse` existente são suficientes. Não é necessário criar quatro classes Registry, descoberta automática via entry points, novas distribuições Python, carregamento arbitrário de módulos ou framework de plugins. A composição de produção pode continuar fornecendo a integração Orca; o mecanismo universal não deve depender dela.

#### Qualificação mínima

Exemplos de comandos (nomes não normativos): `sawe document inspect DOC --profile documents`, `sawe next DOC --profile documents` e os comandos de software já existentes. O comando documental especializado deve ser registrado pela extensão e exercitar um serviço real do demo, não apenas imprimir uma mensagem. Demonstrar também um comando com efeito simulado autorizado através do caminho comum e sua recusa sem autorização, sem despachos reais. Testar ajuda, namespace duplicado/reservado, domínio inexistente, perfil incompatível, coexistência de dois domínios e compatibilidade das invocações anteriores. Usar fixtures locais e journal temporário.

## 10. Segundo domínio: documents-demo

O demo deve ser pequeno, determinístico e local, baseado em fixtures. Não usa Docling, MinerU, veraPDF real, rede, GitHub, Orca, ACP ou modelos de linguagem. Pode estender `files-demo` ou ser um novo exemplo. Não usar nomes de PR/issue fictícios para contornar as APIs.

### Cenário principal

| Etapa | Precondições (exemplos) | Efeito a verificar |
|---|---|---|
| Registrar documento | recurso identificado | WorkUnit persistida |
| Extrair estrutura | fonte disponível, recurso reservado | artefato estrutural associado à revisão da fonte |
| Validar | estrutura observada | relatório de validação com achado ou resultado válido |
| Corrigir | achado aberto, ausência de operação conflitante | nova revisão de estrutura, correção atribuída à tentativa |
| Revalidar | correção entregue | validação independente da revisão corrente |
| Autorizar exportação | validação atual favorável, nenhum impedimento | decisão humana registrada (simulada no teste) |
| Exportar e confirmar | autorização adequada, precondições satisfeitas | artefato exportado observado e objetivo comprovado |

A decisão humana é representada por fixture explícita, nunca por autoaprovação do motor. O demo usa o mesmo avaliador de transições, journal, reserva e semântica de operações que a integração de desenvolvimento. Se um contrato ainda não for compartilhável, identificar o acoplamento e extrair apenas o mecanismo comum necessário.

### Cenários negativos obrigatórios

- Extração termina sem artefato: objetivo não comprovado.
- Observação indisponível: fato desconhecido não habilita ação.
- Correção produz nova revisão; relatório antigo não valida a nova revisão.
- Segunda tentativa não recebe crédito pelo artefato da primeira.
- Reinício durante operação incerta preserva estado e impede duplicidade.
- Dois escritores disputam o mesmo recurso: reserva exclusiva funciona.
- Autorização ausente, expirada ou de outro escopo: não executa exportação.
- A transição humana de exportação não requer campos de merge ou revisão de código.

## 11. Plano de entrega e checkpoints

| Lote | Resultado verificável | Achados |
|---|---|---|
| A — Extrair semântica | Parser ACP, estado GitHub, gates de merge e projeções fora do kernel; avaliador genérico preservado | DI-03/04/05/06/11 |
| B — Identidade e persistência | WorkUnit, referência, snapshot e reserva genéricos; schema novo, rejeição de legado e equivalências testadas | DI-01/02/06 |
| C — Composição e portas | Runtime/CLI compatíveis, capacidades injetáveis, autorização genérica sem enfraquecimento | DI-07/08/09/10 |
| D — Qualificação | Demo documental completo, testes arquiteturais e regressão software | DI-12 e validação transversal |

A ordem pode ser ajustada por dependências técnicas documentadas. Introduzir o demo cedo como teste de pressão das interfaces, mesmo antes de completar o lote D. Cada lote deve deixar os testes verdes e evitar grandes reescritas. Uma PR focal ou uma sequência pequena de PRs é aceitável; não abrir PRs meramente documentais. Antes de mudanças destrutivas na persistência ou alterações materiais de política/contrato, apresentar a decisão ao mantenedor. Não fazer merge automático.

## 12. Critérios de aceitação

| ID | Evidência exigida |
|---|---|
| A01 | Instanciar e acompanhar WorkUnit sem repository/issue/PR/worktree. Identidade permanece estável após associação. |
| A02 | Reservar recurso genérico e impedir escritor conflitante; preservar idempotência, incerteza e histórico após reinício. Testar exclusividade entre adoção e despacho, identidade canônica, concorrência, ambiguidade e ausência de colisão, conforme 8.2. |
| A03 | Avaliar transição human_only documental sem nenhum fato de merge; regressão confirma gates de merge obrigatórios no domínio de software. |
| A04 | Introduzir capacidade e efeito do demo sem modificar o kernel para reconhecê-los. |
| A05 | Evidências ACP interpretadas fora do kernel; domínio documental executa ciclo completo sem importar/consultar integrações de software. |
| A06 | Usar mesmo journal, avaliação de efeitos, políticas e motor de transições nos dois domínios; não duplicar algoritmos de coordenação. |
| A07 | Baseline 0.2.0 limpa e versionada; recusar formatos incompatíveis sem alteração, inclusive schema divergente com versão correta. Ensaiar arquivamento, isolamento, inicialização e rollback em cópias, com hashes e inventário; preservar a proteção contra escrita por versões antigas. Sem importação ou migração legada obrigatória; não tocar no estado operacional sem autorização. Ver seções 8.1–8.4. |
| A08 | Comandos/saídas relevantes do Coordinator e skill sawe-pilot permanecem compatíveis; snapshots e associações não perdem proveniência. |
| A09 | Regressões de perfil incompatível, efeito sem conformidade comprovada, entrega histórica, tentativa distinta, abandono e autorização; nenhuma redução de gates. |
| A10 | Testes arquiteturais verificam direção de dependências e contratos; testes comportamentais demonstram substituição real de domínio. |
| A11 | Execução autônoma continua desabilitada; testes/CI não disparam workers live; ACP e workflow normativo não alterados. |
| A12 | CLI extensível conforme 9.1: novo comando documental registrado fora do parser universal, comandos universais resolvidos por perfil em composição com dois domínios, composição documental isolada, rejeição de colisões e perfis incompatíveis, ajuda sem efeitos, execução simulada pelo caminho comum com teste negativo de autorização e compatibilidade do Coordinator. |

Executar a suíte Python completa e os comandos OPA indicados no `AGENTS.md`, além dos testes de schema, inicialização/rollback em cópias, exclusividade entre origens, compatibilidade, CLI extensível (A12) e demo. Reexecutar cenários representativos dos pilotos #1066 e #643/#1232 em fixtures/replay ou observação autorizada e somente leitura; identificar claramente dados reais e simulados. Reportar lacunas de validação normativa ACP se o validador local não estiver disponível. Não alegar economia de tokens sem medição.

## 13. Rastreabilidade e limites da baseline

Os achados vêm da auditoria estática do HEAD indicado. Fontes para conferência:

- [AGENTS.md](https://github.com/A11yDevs/sawe/blob/c0e3dbfd537d43ab86456d757576f9489041b9c1/AGENTS.md)
- [WorkUnit](https://github.com/A11yDevs/sawe/blob/c0e3dbfd537d43ab86456d757576f9489041b9c1/src/sawe/work_unit.py), [Journal](https://github.com/A11yDevs/sawe/blob/c0e3dbfd537d43ab86456d757576f9489041b9c1/src/sawe/journal.py)
- [Evidence](https://github.com/A11yDevs/sawe/blob/c0e3dbfd537d43ab86456d757576f9489041b9c1/src/sawe/evidence.py), [Findings](https://github.com/A11yDevs/sawe/blob/c0e3dbfd537d43ab86456d757576f9489041b9c1/src/sawe/findings.py), [Observation](https://github.com/A11yDevs/sawe/blob/c0e3dbfd537d43ab86456d757576f9489041b9c1/src/sawe/observation.py)
- [Engine](https://github.com/A11yDevs/sawe/blob/c0e3dbfd537d43ab86456d757576f9489041b9c1/src/sawe/engine.py), [Managed](https://github.com/A11yDevs/sawe/blob/c0e3dbfd537d43ab86456d757576f9489041b9c1/src/sawe/managed.py), [Domain](https://github.com/A11yDevs/sawe/blob/c0e3dbfd537d43ab86456d757576f9489041b9c1/src/sawe/domain.py)
- [CLI](https://github.com/A11yDevs/sawe/blob/c0e3dbfd537d43ab86456d757576f9489041b9c1/src/sawe/cli.py), [Runtime](https://github.com/A11yDevs/sawe/blob/c0e3dbfd537d43ab86456d757576f9489041b9c1/src/sawe_orca/runtime.py), [Tests de arquitetura](https://github.com/A11yDevs/sawe/blob/c0e3dbfd537d43ab86456d757576f9489041b9c1/tests/test_packaging.py)

Limitações conhecidas da #13 a preservar como explícitas, não mascarar: atribuição de entregas baseada em transcripts/recibos, ausência de perfil verificável em PI/Claude Code, `gh pr review` sem identificador retornado, visibilidade limitada de operações terminais em `next` e políticas observacionais que aceitam certas incertezas. F17 não precisa corrigir todas essas limitações, mas não deve promovê-las a garantias mais fortes nem dificultar sua resolução futura.

## 14. Decisões para ratificação e margem de implementação

O mantenedor deve ratificar: (a) fronteira kernel/domínio/infraestrutura; (b) preservação de semântica e compatibilidade; (c) qualificação em dois domínios; (d) F17 antes de F10; (e) ausência de execução autônoma. A dispensa excepcional de migração, a adoção da versão 0.2.0 e o procedimento de transição da seção 8 exigem ratificação. A autorização de implementar o delta não ratifica automaticamente o F17 nem autoriza merge, tag ou alteração operacional. Qualquer alteração material de autoridade ou gate permanece decisão humana.

O Developer pode decidir nomes de módulos, dataclasses versus estruturas existentes, representação interna, organização de testes e ordem de extrações, desde que satisfaça os contratos e invariantes. Não precisa reproduzir os pseudocódigos literalmente. Quando duas alternativas satisfizerem os requisitos, preferir a menor alteração que demonstre independência real. Não introduzir uma abstração apenas para completar uma taxonomia.

**Saída esperada:** código e testes; disposição sucinta de DI-01 a DI-12 e A01 a A12 na descrição da PR, evidências de CI e limitações remanescentes. Não produzir relatórios ou documentos paralelos sem necessidade. A extensão da CLI da seção 9.1 integra o escopo de conclusão do F17 (DI-07/P2-55); não é débito aceito nesta revisão. F10 só deve avançar sobre a fronteira qualificada e ratificada.
