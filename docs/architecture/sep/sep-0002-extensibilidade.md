# SEP-0002 — Extensibilidade, pacotes, presets e perfis do SAWE

**Estado:** aceita como direção arquitetural; a D-SEP2-1 foi ratificada pelo mantenedor em 21/12/2026. As etapas E1 a E3 são posteriores à 1.0.0 e não têm release comprometida. A [emenda do §10](#10-emenda-de-02012027) está **proposta**, e só vale depois de ratificada.
**Horizonte:** uma 2.0.0 só existe se houver mudança incompatível justificada. Ela não é data nem número reservado.
**Relação:** [SEP-0001](sep-0001-escopo-1.0.0.md) (obrigações da 1.0.0) · [current.md](../current.md) (estado implementado)

## 1. Objetivo

O SAWE deve poder incorporar domínios, fornecedores, políticas e métodos de trabalho sem mudar a semântica da evidência nem deixar que uma configuração amplie a autoridade de escrita. Esta SEP registra as fronteiras de extensão e desenvolve a evolução posterior. As obrigações concretas da 1.0.0 estão na SEP-0001; esta SEP as referencia no §3.1 como fronteiras já adotadas.

**Regra de fronteira:** configuração seleciona componentes registrados e valores permitidos; extensão fornece contratos e implementações novos; nenhuma das duas converte incerteza em prova ou plano em autorização.

## 2. Modelo e dependências

| Unidade | Responsabilidade | Dependência |
| --- | --- | --- |
| `sawe` | Núcleo genérico: journal, operação e tentativa, observação qualificada, revisão, transições, regras, planejamento e fronteira de escrita. | Não importa domínio nem integração. `test_packaging` e `test_composition` conferem a direção e as palavras proibidas. |
| Pacote lógico de domínio, como `sawe_dev` | Vocabulário, contratos de efeito, transições, catálogo de planejamento, propósitos e regras de julgamento do domínio. | Usa contratos públicos do núcleo; não importa fornecedor. |
| Pacote lógico de integração, como `sawe_orca` | Observa o sistema externo, normaliza identidade e revisão, implementa capacidades e compõe hosts. | Depende dos contratos necessários; não define o que prova um efeito do domínio. |
| Pacote transversal de política ou metodologia | Reuso entre domínios, só com um segundo caso real. | Declara fatos, domínios e pontos de decisão exigidos. |
| Preset | Receita versionada, publicada por um pacote, que seleciona componentes compatíveis e parâmetros tipados. | Não instala código nem autoriza escrita. |
| Perfil | Configuração local de um projeto: seleciona um domínio e, no futuro, deriva no máximo um preset. | Não contém autorização, aprovação nem atestação (já recusado por `sawe.profile`). |

Pacote lógico, wheel Python, `package` Rego, preset e perfil são coisas distintas. Uma wheel pode conter vários pacotes lógicos, e uma integração pode servir a vários domínios. O host registra objetos já construídos (`sawe.composition`); um nome num arquivo de usuário não importa código.

O vocabulário comum (operação, tentativa, execução, fonte, revisão, evidência e as relações entre eles) é uma **ontologia operacional pequena**. Novos domínios acrescentam termos e mapeamentos versionados, sem OWL/RDF e sem modelar o mundo externo.

## 3. Invariantes perante extensões

1. Identidade e proveniência ligam cada observação à execução e à tentativa corretas; desconhecido continua desconhecido.
2. O fim de um worker (`worker_completed`) não prova o efeito. Uma previsão da IR ou do PDDL não é fato observado.
3. A escrita confere a revisão julgada, e uma resposta incerta não autoriza repetir o efeito.
4. Uma ação planejável liga transição, capacidade declarada, par instalado, implementação, verificador e observador, conforme os seus contratos.
5. Instalação, validação, seleção, política e autorização têm responsabilidades distintas. Um preset não aprova nem atesta.
6. Para a **mesma composição, fatos e alvo**, uma política local só restringe as guardas obrigatórias do núcleo, do domínio e da autorização. Presets diferentes podem escolher objetivos ou catálogos diferentes, e seus conjuntos de ações não precisam ser comparáveis.

Esses invariantes evoluem por mudança versionada com prova de compatibilidade, nunca por parâmetro de perfil ou sobreposição de regra.

### 3.1 Fronteiras já adotadas pela 1.0.0

O passo guiado da SEP-0001 fixa três fronteiras, e esta SEP as trata como adotadas:
1. **O vínculo ação → capacidade → propósito é declarado pelo domínio**, na declaração da transição, e conferido contra o que o host instalou (SEP-0001, V1-D7).
2. **O fundamento de uma operação guiada é gravado com digests separáveis** (SEP-0001 §3.4): a explicação normalizada fica no journal, e as fontes externas e os arquivos locais ficam só por referência. Uma configuração efetiva futura se compõe deles, sem mecanismo paralelo.
3. **A autorização continua sendo do despacho, separada da confirmação do passo** (SEP-0001 §3.1 e §3.2.1). Nada nela depende de preset ou de perfil derivado.

Essa lista é o que a 1.0.0 exige hoje, não um limite definitivo. Outras fronteiras podem ser adotadas por SEP ou decisão registrada, quando houver caso. Presets, carregamento genérico de plugins, distribuições separadas e um motor de metodologia longa continuam posteriores e não são pré-requisitos da 1.0.0.

## 4. Superfícies de configuração e extensão

| Superfície | Preset ou perfil pode | Novo pacote ou contrato pode |
| --- | --- | --- |
| Observação | Escolher um adaptador registrado e parâmetros declarados. | Acrescentar fornecedor, leitura tipada, identidade, frescor e diagnóstico. |
| CLIPS (julgamento de evidência) | Fixar uma versão compatível de módulo de domínio ou de host. | Introduzir julgamento novo, com tabela oráculo e limite de escrita demonstrados. Mudar o que conta como prova exige nova versão de contrato. |
| Rego (autorização e admissibilidade) | Selecionar restrições locais sobre o limite obrigatório. | Acrescentar políticas e pontos de decisão versionados. |
| Planejamento | Selecionar catálogo, objetivo e parâmetros admitidos. | Introduzir ações e versões da IR, ligadas às transições e implementações instaladas. |
| Metodologia | Nada além de escolher o catálogo e os propósitos que o domínio já oferece. | Ver §6. |

As tabelas oráculo da reconciliação, dos vínculos e da recuperação não são configuração do runtime. Tornar políticas ou métodos configuráveis exige verificação própria, além da sintaxe dos arquivos.

## 5. Preset, autoridade e reprodutibilidade

**D-SEP2-1 (ratificada).** Preset é receita reutilizável publicada por um pacote. Perfil é a configuração local, que deriva no máximo um preset. Preset não instala código nem autoriza escrita.

Os valores que um perfil fornece são tipados, e cada um é declarado material ou não. Um preset de domínio pode ser independente do Orca; um preset de integração declara a sua dependência do domínio. JSON é o primeiro candidato de formato, por continuidade com os perfis atuais, sem sintaxe ratificada.

Resolver um perfil é:
1. descobrir os componentes registrados;
2. conferir versões e dependências;
3. vincular ações e capacidades;
4. validar políticas e parâmetros;
5. mostrar a configuração efetiva;
6. fixar a sua identidade para a operação.

Uma mudança numa operação ativa exige regra de migração ou nova tentativa ou operação, conforme o contrato. Ela nunca altera o passado em silêncio.

Há dois registros distintos:
- **Configuração efetiva:** preset, perfil, catálogo, política, contratos, módulos e implementações selecionados, com versões, digests e parâmetros materiais. Não inclui fatos.
- **Decisão:** acrescenta as leituras e revisões externas, os digests dos fatos qualificados, o problema de planejamento quando houver, a autorização e o traço das regras.

Antes de usar presets em operações autorizadas, é preciso especificar a **projeção material da configuração coberta pelo grant**, na autorização exata e na escopada. Os `parameters_digest` e `scope_digest` atuais não a cobrem. Registrar só o digest no evento não impede que uma autorização anterior seja reaproveitada sob outra composição.

## 6. Metodologia

Nesta SEP, metodologia é um contrato versionado que organiza papéis, objetivos, ações, dependências, decisões humanas, evidência de conclusão e caminhos de falha de um domínio. Ela usa transições canônicas, contratos de evidência CLIPS e guardas Rego, e o plano não autoriza escrita.

**Ainda não existe objeto de metodologia no código.** O que mais se aproxima dele é o conjunto formado pelo catálogo de planejamento, pelas transições e pelos propósitos (`operations.purposes`) do domínio de software. Nenhum objeto novo é criado antes de um segundo caso.

Uma SEP própria de metodologia só será elaborada quando um caso concreto exigir decisões transversais, com reuso comprovado. Exemplos dessas decisões:
- formato público de workflow longo;
- estado persistido;
- laços e ramificações;
- replanejamento sem confirmação por passo;
- migração de instâncias;
- reuso entre domínios.

Esse tema é distinto da jornada guiada da SEP-0001, que é um passo por vez sobre uma Work Unit, sem estado próprio. Ele também não substitui as decisões da F06.

## 7. Etapas posteriores

| Etapa | Evidência de promoção |
| --- | --- |
| E1 — Contratos | Interface mínima de componentes registrados, parâmetros tipados e vínculo material com a autorização; composição inválida recusada; o segundo domínio continua sem mudar o núcleo. O vínculo material é o da SEP-0005, C3g (D-C3G-1). |
| E2 — Presets locais | Dois presets independentes, configuração efetiva inspecionável, digests separados e migração de perfil e autorização qualificada. |
| E3 — Distribuições externas | Descoberta, compatibilidade, confiança e isolamento, teste da wheel e rollback, com caso real. |

Nenhuma etapa é promessa de release.

**Dependência ratificada pelo mantenedor em 26/12/2026:** pela D-SEP3-1 da [SEP-0003](sep-0003-qualificacao-simbolica.md), a expansão a novos domínios espera a infraestrutura de qualificação. Correções de defeito e segurança não esperam por ela.

## 8. Questões para amadurecimento

1. Que interface mínima os dois domínios demonstram sem dependência reversa no núcleo?
2. Que parâmetros e versões de componentes são materiais para cada tipo de autorização? Como migrar grants existentes?
3. Que prova de compatibilidade permite escolher versões de módulos CLIPS e de políticas sem mudar o significado da evidência?
4. Quando um método do domínio deve virar contrato transversal e motivar a SEP de metodologia?
5. Qual formato de manifesto, modelo de instalação e semântica de atualização são mais fáceis de validar e auditar?

## 9. Decisões

| ID | Decisão | Estado |
| --- | --- | --- |
| D-SEP2-1 | Preset é receita reutilizável publicada por pacote; perfil é a configuração local derivada de no máximo um preset; preset não instala código nem autoriza escrita. | Ratificada pelo mantenedor, 21/12/2026 |
| D-SEP2-2 | A 1.0.0 preserva só as fronteiras do §3.1, formalizadas na SEP-0001. Presets, plugins, distribuições separadas e motor de metodologia longa são posteriores. | Ratificada pelo mantenedor, 21/12/2026 |
| D-SEP2-3 | Uma SEP de metodologia só com caso concreto que exija decisões transversais e reuso comprovado. Sem 2.0.0 sem mudança incompatível justificada. | Ratificada pelo mantenedor, 21/12/2026 |

**Regra editorial:** esta SEP muda por evidência e decisão, sem copiar inventários de PRs. O estado do código fica no `current.md`, as obrigações da 1.0.0 na SEP-0001 e as entregas nas issues.

## 10. Emenda de 02/01/2027

**Estado:** proposta, junto com a [SEP-0008](sep-0008-extensibilidade-declarativa.md). Até a ratificação, vale o texto acima. Ratificada, onde ele divergir desta seção, vale esta. Os §§1 a 9 ficam como foram escritos, porque são a história das decisões.

### 10.1 O que deixou de valer

A [SEP-0006](sep-0006-delimitacao-de-responsabilidade.md) retirou do SAWE o despacho, a publicação, os grants e o passo guiado. Por isso:

| Onde | O que dizia | Como se lê agora |
| --- | --- | --- |
| §2, núcleo | O núcleo tem a "fronteira de escrita" | A única escrita é o registro no journal. Nada externo é escrito |
| §3, invariante 3 | "A escrita confere a revisão julgada" | O **registro** confere a revisão julgada. Uma resposta incerta continua sem autorizar repetição |
| §3, invariante 4 | Ação ligada a "par instalado, implementação" | Ação ligada a transição, capacidade declarada, propósito e contrato de efeito, quando houver. O executor é de fora |
| §3, invariante 6 | Guardas "da autorização" | Guardas do núcleo, do domínio e da mediação. Não há autorização no SAWE |
| §3.1, item 2 | O fundamento da operação guiada | O passo guiado saiu. A regra fica: digests separáveis, sem mecanismo paralelo |
| §3.1, item 3 | A autorização é do despacho | É da plataforma de quem despacha. Nenhum preset trata dela |
| §4, linha do Rego | "Autorização e admissibilidade" | Só se o consumidor pode perguntar ou registrar |
| §5, último parágrafo, e §8, questão 2 | A projeção coberta pelo grant | Sem grant, não se aplica. O requisito volta se uma operação sensível for ratificada, como diz a [SEP-0005, §13.5](sep-0005-reflective-composable-capabilities.pt-br.md#135-o-corte-da-140) |
| §7, E1 e E2 | "Vínculo material com a autorização", "migração de autorização" | Vínculo material com o **plano e a operação registrada**; migração só de perfil |

Os registros antigos, inclusive os da C3g, guardam o sentido que tinham. Nada aqui restaura `sawe-role`, despacho, grant ou autorização.

### 10.2 O que fica mais preciso

- **Host, CTK e preset.** O host compõe implementações confiáveis já registradas. O CTK descreve, valida e invoca capacidades; não resolve domínio, não isola e não orquestra. O preset escolhe entre o que o host registrou.
- **Formato.** JSONC estrito, com o leitor da SEP-0004, e JSON Schema na qualificação, como na SEP-0003. Responde à parte de formato da questão 5 do §8.
- **Configuração efetiva.** O §5 já a separa da decisão. Ela também se distingue da base de um plano (SEP-0007, §3.3) e da revisão lida. Uma mudança de configuração não altera o passado nem dissolve uma pendência.
- **Os passos da resolução** do §5 continuam, sem "fixar a identidade para a operação" como autorização: a identidade é gravada no registro e comparada depois.
- **Metodologia.** A D-SEP2-3 não muda. Escolher configurações de componentes que existem não cria um objeto de metodologia, e dois presets do mesmo domínio não são o segundo caso concreto que ela pede.

### 10.3 Etapas

| Etapa | Evidência de promoção | Destino |
| --- | --- | --- |
| E1 — Contratos | Componentes registrados e pontos tipados; composição inválida recusada; identidade material ligada ao plano e à operação; os dois domínios sem dependência reversa | SEP-0008, 1.6.0 |
| E2 — Presets locais | Dois presets independentes e úteis; configuração efetiva inspecionável; digests separados; migração de perfil qualificada; operações e evidências preservadas | SEP-0008, 1.6.0 |
| E3 — Distribuições externas | Como no §7 | Posterior, com caso concreto e sem release |

"Local" na E2 quer dizer de um pacote instalado. A parte entregue pela C3g não conta como E1, porque saiu com os grants. Esta SEP continua sendo direção aceita depois da 1.6.0: publicar a E1 e a E2 não a conclui. A E3 não é a C6 da SEP-0005.

### 10.4 Decisões da emenda

| ID | Decisão | Estado |
| --- | --- | --- |
| D-SEP2-4 | As referências a despacho, passo guiado, grant e autorização se leem como no §10.1. O requisito do vínculo do grant só volta com uma operação sensível ratificada. | Proposta |
| D-SEP2-5 | O formato é JSONC estrito, com JSON Schema na qualificação. | Proposta |
| D-SEP2-6 | A E1 e a E2, com a evidência do §10.3, vão para a SEP-0008 e a 1.6.0. A E3 continua posterior, sem release. | Proposta |
| D-SEP2-7 | Mudar a configuração, ou um componente dela, não reescreve evidência nem libera operação, também a registrada sem identidade (SEP-0008, §4.2). A D-SEP2-3 fica como está. | Proposta |
