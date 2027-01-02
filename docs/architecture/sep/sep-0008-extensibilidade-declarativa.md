# SEP-0008 — Extensibilidade declarativa de workflows e experiência do usuário

**Estado:** proposta. Nenhuma decisão do §9 foi ratificada.\
**Data:** 02/01/2027.\
**Horizonte:** SAWE 1.6.0, com uma versão compatível do painel do Orca (0.3.0, a confirmar).\
**Relação:** [SEP-0002](sep-0002-extensibilidade.md), cujas etapas E1 e E2 esta SEP concretiza, com a emenda do §10 dela · [SEP-0003](sep-0003-qualificacao-simbolica.md) · [SEP-0004](sep-0004-transicoes-declarativas.md) · [SEP-0005](sep-0005-reflective-composable-capabilities.pt-br.md) · [SEP-0006](sep-0006-delimitacao-de-responsabilidade.md) · [SEP-0007](sep-0007-integracao-simbolica-deliberacao-experiencia.md) · [parecer P0](../../specs/1.6.0/parecer-p0.md) · [plano](../../specs/1.6.0/plano.md)

## 1. Objetivo

Um mantenedor escolhe e configura um workflow que o SAWE já suporta sem mudar o núcleo, sabe qual configuração está valendo e vê tudo isso no painel.

Hoje ele copia um perfil de cerca de 260 linhas e o edita. Nada diz o que é dele e o que é do método, e nada diz quando a configuração mudou debaixo de um plano ou de uma operação aberta.

**A medida do sucesso:** um workflow novo, feito do que já existe, é um arquivo declarativo e nenhuma linha genérica; e uma mudança de configuração nunca passa em silêncio.

## 2. O que não muda

- O SAWE observa, registra e verifica. Ele não despacha, não publica, não dá permissão e não executa plano.
- Uma configuração não é autorização, e o nome de um consumidor não é identidade.
- Desconhecido não vira falso, e previsão não vira fato.
- O núcleo não conhece domínio, Orca, GitHub ou LLM.
- O formato do journal e o sentido do que já foi gravado.
- Não há motor de workflow, DSL, planejador ou catálogo novo.

## 3. Preset e perfil

**Preset** é uma receita versionada, em dados, que vai em um pacote. O host registra os que oferece, como já registra domínios e catálogos. Ele tem:

| Parte | O que é |
| --- | --- |
| Identidade | `id@versão`, domínio e descrição. Publicada, uma versão não muda de conteúdo |
| Configuração | Os valores que o domínio já aceita em um perfil |
| Pontos abertos | Os lugares que um perfil pode preencher ou trocar |
| Pontos exigidos | Os abertos que o perfil tem de preencher, como o repositório |

**Perfil** continua sendo a configuração local. Ele pode derivar de um preset, e só de um, e então traz apenas o que é do projeto. Um perfil sem preset continua valendo como hoje.

**Resolver** é determinístico e não tem efeito externo:

1. parte-se da configuração do preset;
2. o valor do perfil em um ponto aberto **substitui por inteiro** o do preset;
3. qualquer outra coisa no perfil é recusada, com o lugar e o motivo;
4. o resultado passa pelas mesmas validações de um perfil sem preset.

Não há mistura de listas ou objetos, herança múltipla, valor escolhido por convenção nem preset padrão. Preset desconhecido, repetido, de outro domínio ou fora da forma é recusado. Uma configuração recusada não atende consulta nem registro.

Nenhum arquivo de usuário escolhe módulo, comando ou endereço executável. Um preset só aponta para o que o host já tem.

**Formato:** JSONC estrito, com o leitor que as máquinas da SEP-0004 já usam. O JSON Schema entra nos testes, como nas tabelas da SEP-0003, e não no runtime.

## 4. Configuração efetiva e identidade

A configuração efetiva é o resultado da resolução mais o que o host instalou para ela. Não contém fatos, leituras, decisões nem plano.

A identidade tem quatro partes, cada uma com o seu digest, e um digest do conjunto:

| Parte | Cobre | Quem depende dela |
| --- | --- | --- |
| `workflow` | O domínio e a configuração efetiva, menos os consumidores | Plano, operação |
| `consumers` | Quem pode pedir o quê | Só quem pergunta |
| `components` | Versão e capacidades do domínio, catálogo, transições e máquina de registro | Plano, operação |
| `policy` | O conteúdo da política do domínio | A mediação de cada pedido |

Regras:

- **Vale o conteúdo resolvido.** Espaço, comentário e ordem de chaves não mudam a identidade. Dois perfis com a mesma configuração efetiva têm a mesma identidade, com ou sem preset; é isso que prova que uma migração não perdeu nada.
- **O que não foi declarado imaterial é material,** inclusive uma chave que ninguém conhece.
- O preset de origem e a versão do pacote são **ditos ao lado,** e não entram no digest.
- A identidade não é assinatura e não prova quem escreveu o arquivo.

**Cinco coisas diferentes,** cada uma com o dono que já tem:

| O quê | Diz |
| --- | --- |
| Identidade da configuração | Com que configuração e componentes o SAWE está respondendo |
| Base do plano | Tudo de que aquele plano dependeu |
| Modelo de planejamento | O problema que foi dado ao planejador |
| Revisão lida | O estado do artefato que foi observado |
| Fundamento de uma decisão | A evidência e a regra de um julgamento |

### 4.1 O plano

A base da SEP-0007 passa a cobrir **toda a configuração e todo componente que mudam o que um plano significa ou o que ele admite.** Um plano feito sob outra base material vem `stale`.

- A parte `workflow` entra, porque hoje falta inteira.
- De `components`, entra o que o planejamento usa: catálogo, transições, e versão e capacidades do domínio. Vale também quando o componente muda e o perfil não. O que a base de hoje já cobre, como o catálogo, é reaproveitado, sem um segundo digest da mesma coisa.
- A especificação da P2 traz a matriz: entrada material, quem a usa, digest que já existe, lacuna e teste. Um componente só fica fora com a razão escrita. Na dúvida, entra.
- `policy` e `consumers` ficam fora, enquanto não mudarem o modelo: eles decidem se a pergunta é respondida.

Base igual não autoriza nada. Uma consulta que a política de agora nega continua negada, e um plano `valid` não é aprovação de execução.

### 4.2 A operação

- Ao registrar, a operação guarda a identidade e as regras pelas quais o resultado dela seria aceito.
- **Trocar a configuração nunca libera o que estava preso.** Se as regras do registro ou as de agora prendem a operação, ela prende. A resposta diz que a configuração mudou. Vale para qualquer caminho: outro preset ou perfil no mesmo trabalho, arquivo editado à mão, regra retirada, outro componente instalado, arquivo restaurado ou journal copiado.
- Se as regras do registro não puderem ser avaliadas com os componentes de agora, o resultado é desconhecido, e prende.
- A configuração é conferida de novo imediatamente antes de gravar. Se mudou desde o julgamento, nada é gravado, e quem pediu recebe o aviso para pedir de novo. Um arquivo pode mudar fora do controle do SAWE: a especificação da P2 diz que janela sobra e o que acontece nela, sem prometer atomicidade que não demonstrou.
- Nada do que já foi gravado é reescrito ou reclassificado.

**Como uma operação presa se solta.** Só por evidência, com as quatro condições do [§6 da SEP-0006](sep-0006-delimitacao-de-responsabilidade.md#6-operação-que-terminou-sem-prova), que não mudam:

- Uma tentativa posterior que prova o objetivo e todos os efeitos pedidos solta **só a falta de prova do objetivo.**
- Uma violação de método da primeira continua visível e continua prendendo. Ela se resolve pela sua própria regra e evidência. Declarar que uma tentativa posterior basta (`resolved_by_substitute`) só serve se a declaração já valia no registro da primeira e ainda vale.
- As condições da superação também não se afrouxam depois: a evidência da segunda tem de satisfazer as regras do registro da primeira, as do seu próprio registro e as de agora.
- Executor que pode estar rodando, ou efeito incerto, prende. O SAWE não repete nada.
- A retenção segura a recomendação, e nunca o registro ou o acompanhamento de outra tentativa.

**Operação de antes desta SEP.** Ela não tem identidade nem regras guardadas, e nenhuma é deduzida: as duas são ditas desconhecidas.

- Aberta, incerta ou sem desfecho, ela prende, sob qualquer configuração.
- Terminada com um requisito de método violado ou desconhecido, ela **não se solta por uma regra permissiva de agora,** a menos que se prove que a regra já valia para ela antes da mudança. Sem essa prova, prende, e a resposta diz por quê. Uma configuração vista depois do registro pode servir de referência a partir da data em que foi vista; nunca é dita como a do registro.
- Terminada, provada e com os requisitos satisfeitos, ela não prende. Não há bloqueio geral por ser antiga.
- Consultar, acompanhar, observar e registrar outra tentativa continuam possíveis.

O alcance tem um limite: uma troca feita antes de a 1.6.0 chegar não deixou rastro, e o SAWE não a deduz. A P2 mede quantas operações antigas passam a prender sem que prendessem na 1.5.0. Se isso criar um bloqueio sem saída, ou se a garantia não couber no recorte, a decisão volta ao mantenedor antes do merge da P2. Não há comando para encerrar.

## 5. Workflow suportado e definição

Um preset escolhe entre catálogos, transições, propósitos, papéis, etapas, variantes, regras de aceite e consumidores **que o domínio já oferece**. Ação, transição, fato ou contrato novo é código do domínio, com a sua própria decisão.

A **definição** é a projeção inspecionável do workflow escolhido: etapas exigidas e quando são dispensadas, ações com o que pedem e o que se espera delas, objetivos e propósitos. A forma é do núcleo; o conteúdo, do domínio.

Definição, plano e execução observada são três respostas diferentes e nunca se misturam. A ordem de uma lista não é dependência. Uma relação só é mostrada se o contrato a declara.

### Dono de cada decisão

| Mecanismo | Decide | O que se confere no vínculo |
| --- | --- | --- |
| JSONC, schema e tipos do CTK | A forma | Preset, perfil e respostas |
| Catálogo e IR/PDDL | O que é planejável | Cada ação tem transição, capacidade instalada e propósito que o perfil define |
| EFSM | Que registro uma operação admite | A máquina é do host; o preset não a troca |
| CLIPS | O que a evidência diz | O contrato de efeito pedido tem regras instaladas |
| Rego | Se este consumidor pode perguntar | A política instalada conhece as capacidades listadas |
| Journal | O que foi registrado | — |
| TLC | As invariantes dos modelos do núcleo | Só quando um modelo muda; nunca em operação |

Nenhum é traduzido para outro. Uma busca limitada, um timeout e a falta de informação continuam distintos de impossível.

## 6. Instalação e mudança

O `sawe-setup` é o único escritor da configuração, e só uma pessoa o roda. Ele passa a criar um perfil a partir de um preset e a migrar um perfil existente, sempre mostrando antes, com cópia de segurança, e sem apagar o que a pessoa escreveu.

- Uma migração sem diferença na parte `workflow` é dita como tal.
- Se o perfil tem valores próprios em pontos que o preset não abre, a migração para e os lista.
- Com operação aberta, incerta ou sem desfecho naquele perfil, com ou sem identidade, uma mudança da parte `workflow` é recusada, com o nome das operações. Mudar só texto, consumidores ou política não é.
- Com operação terminada e ainda presa, a mudança é aceita com aviso: a pendência continua.
- **Essa recusa é conveniência, e não a garantia.** O `sawe-setup` não vê uma edição à mão nem a instalação de outra wheel. Quem garante é o julgamento do §4.2, a cada leitura.
- Rodar de novo não muda nada.

Voltar para a 1.5.0 pede a cópia de segurança do perfil: ela não lê um perfil com preset, e o recusa sem efeito. Ler o journal depois da volta não basta para operar com ele, porque a 1.5.0 ignora a proteção do §4.2. Uma cópia do journal anterior a um efeito externo não desfaz o efeito, e não é o estado real.

## 7. O painel

O painel melhorado é obrigatório para a release e opcional para quem usa o SAWE. Ele ganha:

1. **Catálogo** de presets e perfis, também antes de existir um perfil, com o ativo distinguido.
2. **Definição** do workflow, em lista estruturada. Não há grafo na 1.6.0.
3. **Configuração em vigor:** preset, versões, identidade por parte, parâmetros relevantes e o que mudou desde a última leitura.
4. **Diagnóstico** por código e lugar, com a orientação para o `sawe-setup`.
5. A execução, as evidências, as ações e o plano da 1.5.0, separados da definição.

Ele continua só de leitura, sem rede, sem ler journal ou perfil, sem regra do processo, com lista fixa de consultas e sem intervalo. Ele associa um contexto já configurado; **não ativa preset** e diz isso. Nada do domínio é escrito no JavaScript.

O contrato cresce o mínimo: `profile.show@1` ganha uma entrada opcional, e uma consulta neutra lista os presets. Os nomes finais são da especificação do lote.

## 8. Critérios de saída da 1.6.0

| ID | Critério |
| --- | --- |
| R8-01 | Esta SEP e a emenda da SEP-0002 ratificadas; escopo e adiamentos explícitos; baseline final registrado |
| R8-02 | Dois presets de software úteis, com diferença semântica demonstrada por oráculo. Um preset novo dentro do fragmento não muda núcleo, CTK ou painel, e isso é medido |
| R8-03 | Configuração efetiva determinística e inspecionável; identidade e cobertura da base do plano provadas por casos positivos e negativos, também com componente trocado sem mudar o perfil; incompatível recusada com código e lugar |
| R8-04 | Trocar preset, perfil, regra, componente ou revisão com operação aberta, incerta ou presa não altera prova, não cria efeito e não libera nada, também para operação de antes da 1.6.0. O que se solta, solta-se por evidência, e o alcance sobre as antigas está escrito |
| R8-05 | Os dois domínios passam pela mesma infraestrutura, com plano e avaliação sobre base identificada: um caso positivo, uma recusa e um desconhecido. Isso não conclui a C6 |
| R8-06 | Instalação limpa e atualização de uma 1.5.0 realista, com perfil e política alterados: cópia, volta e segunda execução demonstradas em pasta isolada; o que volta e o que não volta está escrito |
| R8-07 | O painel mostra os presets e perfis, a definição, a configuração, o diagnóstico e a execução, com aceite em um Orca real: teclado, VoiceOver, zoom de 200%, dois temas, painel estreito, troca de contexto e falhas |
| R8-08 | Gates, oráculos, mutações, paridade entre CLI e painel, fronteiras e orçamentos passam nas candidatas exatas. O que não rodou é dito |
| R8-09 | Um caso real de software, iniciado por uma issue e autorizado, usa um preset e a inspeção visual. Nada é provocado, e não se alega ganho |
| R8-10 | Nenhuma execução externa, escrita pelo painel, desvio da mediação, privilégio autodeclarado, grant, legado ou dependência do núcleo em domínio ou plataforma. Wheel, pin do CTK e commit do painel exatos |

Só o mantenedor dispensa um critério.

## 9. Decisões

| ID | Decisão | Estado |
| --- | --- | --- |
| D-SEP8-01 | A 1.6.0 concretiza a E1 e a E2 da SEP-0002, no recorte da SEP-0006, sem orquestração de agentes nem execução externa. | Proposta |
| D-SEP8-02 | Preset é dado de um pacote, registrado pelo host, com `id@versão` imutável. Um perfil deriva de no máximo um, em uma nova versão do formato de perfil; o formato atual continua lido. | Proposta |
| D-SEP8-03 | O preset declara os pontos abertos, e o valor do perfil substitui o ponto inteiro. O resto é recusado. Sem mistura, herança múltipla ou preset padrão. | Proposta |
| D-SEP8-04 | JSONC estrito com o leitor atual; JSON Schema só na qualificação. Sem DSL e sem dependência nova. | Proposta |
| D-SEP8-05 | A identidade tem as quatro partes do §4, sobre o conteúdo resolvido. O que não foi declarado imaterial é material. Preset de origem e versão do pacote são ditos ao lado. | Proposta |
| D-SEP8-06 | A base do plano cobre toda configuração e todo componente que mudam o significado ou a admissibilidade do plano (§4.1), reaproveitando os digests atuais. Política e consumidores ficam fora enquanto não mudarem o modelo. | Proposta |
| D-SEP8-07 | Uma operação guarda a identidade e as regras de aceite do registro, e a troca de configuração nunca a libera, por nenhum caminho. Ela se solta só por evidência, nas condições da SEP-0006. Uma operação sem identidade é dita assim, e uma regra permissiva de agora não a solta sem prova de que já valia (§4.2). O formato do journal não muda. | Proposta |
| D-SEP8-08 | O workflow configurável é seleção do que o domínio oferece. A definição é inspecionável, e relação só aparece se declarada; não há grafo na 1.6.0. | Proposta |
| D-SEP8-09 | O `sawe-setup` é o único escritor, e recusa mudar o workflow de um perfil com operação aberta, incerta ou sem desfecho. A garantia da D-SEP8-07 não depende dele. | Proposta |
| D-SEP8-10 | O contrato público cresce pelo menor acréscimo: entrada opcional em `profile.show@1`, uma consulta neutra de presets e código no diagnóstico. Uma só entrada de capacidades e uma só mediação. | Proposta |
| D-SEP8-11 | O painel cumpre o §7, obrigatório para a release e opcional no uso. A lista fixa da D-PN-4 ganha só as consultas do §7. | Proposta |
| D-SEP8-12 | R8-01 a R8-10 são os critérios de saída. Cada lote é autorizado à parte; a documentação não autoriza código. | Proposta |
| D-SEP8-13 | Ficam fora a primeira revisão e a correção pedida pelo mantenedor no catálogo de software, vistas no caso real da 1.5.0: são ação e transição novas, com decisão própria. | Proposta |
| D-SEP8-14 | C6 e Acessília ficam para uma eventual SEP-0009, sem compromisso de release. | Proposta |

## 10. Fora do escopo

C6, Acessília Toolbox e Core, C3b, C4, lote JSONL, composição com efeitos, E3 da SEP-0002, descoberta ou carga de plugins, objeto de metodologia, motor persistente, laços, paralelismo, scheduler, barramento de eventos, Z3, model checking em operação, LLM embutido, grants, despacho, escrita ou editor no painel e promessa de estabilidade da superfície. A SEP-0005 não é concluída por esta.
