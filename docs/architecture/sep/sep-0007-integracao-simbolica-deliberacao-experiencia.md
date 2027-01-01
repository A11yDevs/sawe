# SEP-0007 — Integração simbólica, deliberação agêntica e experiência do usuário

**Estado:** aceita. Ratificada pelo mantenedor em 31/12/2026: valem as D-SEP7-01 a D-SEP7-09, com as emendas do §6. A D-SEP7-10 foi aceita em 01/01/2027. A [#201](https://github.com/A11yDevs/sawe/pull/201), que traz este texto, só é mesclada depois da publicação da 1.4.0.\
**Data:** 31/12/2026.\
**Horizonte:** release 1.5.0. A 1.4.0 e os critérios dela não mudam.\
**Relação:** [SEP-0003](sep-0003-qualificacao-simbolica.md) · [SEP-0004](sep-0004-transicoes-declarativas.md) · [SEP-0005](sep-0005-reflective-composable-capabilities.pt-br.md), cuja C5 esta SEP promove · [SEP-0006](sep-0006-delimitacao-de-responsabilidade.md), que continua valendo · [plano da 1.5.0](../../specs/1.5.0/plano.md) · [parecer P0](../../specs/1.5.0/parecer-p0.md)

## 1. Objetivo

O SAWE já produz um plano, mas não avalia o plano de outra pessoa ou agente. Quem coordena com um LLM precisa das duas coisas: receber uma recomendação e perguntar "esta sequência que eu pensei cabe no estado de agora?". A resposta tem de separar o que está provado, o que é previsto e o que não se sabe.

A 1.5.0 entrega isso no contrato que já existe e leva o resultado para o painel do Orca, que passa a acompanhar vários trabalhos.

**A medida do sucesso é a qualidade e a rastreabilidade da resposta,** e não o controle sobre os agentes.

## 2. O que não muda

- O SAWE observa, registra e verifica. Ele não despacha, não publica, não mescla, não dá permissão e não executa um plano ([SEP-0006, §2](sep-0006-delimitacao-de-responsabilidade.md#2-quem-faz-o-quê)).
- Desconhecido não vira falso. Efeito previsto não vira fato observado. Recomendação, plano e recibo não provam efeito.
- O consumidor declarado é um escopo, e não uma identidade.
- O núcleo não conhece domínio, Orca, GitHub, LLM, plugin ou MCP. Um domínio novo não pede mudança nele.
- O journal guarda identidade, histórico e revisões. Uma consulta não o altera.
- Toda interface passa pela mesma resolução, validação, política e mediação.

## 3. Eixo A: plano gerado, avaliado e explicado (obrigatório)

### 3.1 Projeção explícita

O domínio declara quais ações são planejáveis, e liga cada uma a uma transição, uma capacidade, uma finalidade, precondições e efeitos esperados. Isso é o catálogo de planejamento da F06, que continua sendo a única fonte. A forma do JSON de uma capacidade não cria uma ação planejável.

| Mecanismo | O que responde | O que não responde |
| --- | --- | --- |
| Schema e CTK | A forma, os tipos e as versões do pedido | Se o pedido é admissível ou autorizado |
| CLIPS | O que a evidência diz de um efeito | O que vai acontecer |
| Transições do domínio e IR do planejamento | Se uma sequência é admitida pelo modelo sobre os fatos lidos | Se ela foi autorizada ou executada |
| EFSM | Que registro uma operação admite | Se uma etapa futura do plano é admissível |
| Rego | Se este consumidor pode fazer esta pergunta | Se o plano é bom |
| Journal | O que foi registrado | Prova, sozinho |
| TLC | Se os modelos do núcleo e da mediação cumprem as invariantes | Nada em operação |

Os motores não são equivalentes, e nenhum é traduzido para outro. O que os une é a mesma leitura qualificada, com origem, revisão, frescor e lacunas.

### 3.2 Avaliar uma proposta de fora

Uma proposta é uma lista limitada de passos do catálogo, com um objetivo dele. Texto livre, ação fora do catálogo ou vínculo diferente do declarado são recusados; nada é adivinhado.

A avaliação responde exatamente uma destas:

| Resposta | Quer dizer |
| --- | --- |
| Válida | O modelo admite a sequência, sobre a base identificada, e ela chega ao objetivo |
| Inadmissível | Um passo tem uma precondição provada ao contrário, ou o objetivo não é alcançado. Diz qual passo e qual fato |
| Desconhecida | Falta evidência para decidir |
| Desatualizada | A proposta foi feita sobre outra base |
| Malformada | Não é deste catálogo |
| Limite | Passou do tamanho ou da busca permitidos |

**Válida não é autorizada,** e um passo futuro que depende de efeito previsto é marcado como tal. Só o primeiro passo se refere ao estado de agora.

### 3.3 A base

Todo plano e toda avaliação levam o identificador da **base**: a revisão lida, os fatos, o modelo e o que nele estava impedido. Quem propõe pode dizer sobre qual base pensou. Se ela mudou, a resposta é "desatualizada", antes de qualquer juízo sobre os passos.

### 3.4 Agentes

O ciclo é: o agente propõe ou pergunta; o SAWE lê, gera ou avalia, e explica; o coordenador decide e despacha pela plataforma; o que foi feito é registrado pelos contratos de hoje; uma nova leitura gera uma nova base.

Um papel usa o contrato por um consumidor com a lista mínima de capacidades. Não há capacidade, subsistema ou autoridade por papel.

## 4. Eixo B: o painel do Orca (obrigatório)

O painel passa de um trabalho por workspace para uma central dos trabalhos que a pessoa escolheu. Ele continua sendo cliente do contrato público, só de leitura, em repositório e release próprios. O SAWE funciona sem ele.

1. **Configuração e diagnóstico.** Diz o que falta e onde, sem pedir credencial. Separa pasta errada, perfil inválido, journal ausente e journal vazio.
2. **Associação semiautomática.** Sugere um trabalho só por vínculo qualificado que o SAWE ou o Orca dão. A pessoa confirma. Branch ou número, sozinhos, não sugerem nada, e uma associação confirmada não muda em silêncio.
3. **Atualização por sinal.** Abertura, pedido e eventos do Orca, com limite de concorrência, agrupamento e espera depois de falha. Sem consulta em intervalo e sem promessa de tempo real.
4. **Visão consolidada.** Só dos trabalhos e perfis escolhidos, com a cobertura dita. Uma fonte que falhou nunca aparece como "nada pendente".
5. **Fluxo e plano.** Desenhados do que o SAWE responde, com alternativa em texto. Comprovado, previsto, impedido e desconhecido se distinguem por texto e forma, e não só pela cor. O ciclo de software não é escrito no JavaScript.
6. **Evidência, navegação e avisos.** Origem e frescor de cada fato; abrir um endereço validado ou copiar a referência; aviso sem repetição de mudança que uma leitura atual comprova. Se a API do Orca não oferecer algo, vale a alternativa dentro do painel.

O painel não repete regra do processo, não lê o journal, o perfil ou o repositório, e só faz as consultas de uma lista fixa. Escrever pelo painel fica fora: pede emenda própria, com necessidade demonstrada.

Quando faltar dado ao painel, a falta é suprida por um incremento pequeno no contrato do SAWE.

## 5. Eixo C: MCP (condicional)

A C4 só entra com um consumidor concreto, que não consiga usar a CLI ou o SDK, e com decisão própria. Se entrar: adaptador fino no CTK, local, por stdio, só de consultas e composições puras, na revisão do protocolo que esse cliente comprovadamente fala, e com equivalência provada entre transportes. O P0 não achou esse consumidor, e a C4 continua adiada. A 1.5.0 não depende dela.

Um segundo cliente do mesmo contrato não é a prova da C6.

## 6. Relação com decisões vigentes

| Decisão | O que muda, só a partir da 1.5.0 |
| --- | --- |
| D-SEP6-07 | Nada na regra: o painel segue só de leitura e em repositório próprio. Ele passa a ser obrigatório também para a release 1.5.0 |
| D-SEP6-09 | A C5 deixa de estar adiada, no recorte do §3. C3b, C4, C6, eventos e escrita pelo painel continuam adiados |
| [SEP-0005, §13.5](sep-0005-reflective-composable-capabilities.pt-br.md#135-o-corte-da-140) | A linha "C4, C5 e C6" vale agora só para C4 e C6. O caso concreto da C5 é o do §3.2 |
| D-PN-4 | A lista fixa do painel ganha `host.diagnose@1`, `workflow.plan@1` e, se for usada, a avaliação de plano. Continua fixa, no worker |
| D-PN-7 | O painel pode sugerir por vínculo qualificado, além das operações pendentes. A confirmação continua da pessoa |
| D-PN-8 | Eventos do Orca também pedem atualização. Continua sem intervalo |

As D-PN estão na [especificação do painel](../../specs/1.4.0/especificacao-painel.md#2-decisões). Nenhuma emenda alcança o painel que a 1.4.0 qualifica.

## 7. Critérios de saída da 1.5.0

| ID | Critério |
| --- | --- |
| R7-01 | Decisões ratificadas e escopo rastreável. A 1.4.0 terminou pelas decisões dela, sem código da 1.5 no artefato |
| R7-02 | Um plano é gerado, avaliado e explicado nos dois domínios, com uma recusa significativa em cada um; desconhecido, base e previsão aparecem na resposta |
| R7-03 | O coordenador e o planejador usam o contrato no caso escolhido. Os outros papéis têm exemplo e lista mínima, sem autoridade nova |
| R7-04 | Release própria do painel, compatível com a wheel candidata. As seis entregas do §4 vistas em um Orca real: dois workspaces, dois perfis, plano, troca de contexto, teclado, zoom de 200%, VoiceOver e comparação com a CLI. Limite da API é declarado |
| R7-05 | A C4 tem decisão registrada, com o motivo |
| R7-06 | Gates e mutações focais passam; wheel, pin do CTK e commit do painel exatos; notas de compatibilidade e migração |
| R7-07 | Um caso real, autorizado e iniciado por uma issue, é relatado como aconteceu, sem achado provocado, com o que foi medido e o que não foi |
| R7-08 | Nenhum efeito externo pelo SAWE, nenhuma escrita no journal pelo painel e nenhum caminho que evite a mediação |

Um critério não demonstrado é dito assim. Só o mantenedor pode dispensá-lo.

## 8. Decisões

| ID | Decisão | Estado |
| --- | --- | --- |
| D-SEP7-01 | A 1.5.0 se centra na C5, no apoio à deliberação dos agentes e na ergonomia do painel. | Ratificada pelo mantenedor em 31/12/2026, antes do merge da [#201](https://github.com/A11yDevs/sawe/pull/201) |
| D-SEP7-02 | O painel melhorado é obrigatório para a release e opcional para quem usa o SAWE. | Ratificada pelo mantenedor em 31/12/2026, antes do merge da [#201](https://github.com/A11yDevs/sawe/pull/201) |
| D-SEP7-03 | O SAWE avalia uma sequência proposta de fora, com as seis respostas do §3.2, sem autorizar nem registrar. O catálogo do domínio é a única fonte de ações planejáveis; não há IR nem planejador novo. | Ratificada pelo mantenedor em 31/12/2026, antes do merge da [#201](https://github.com/A11yDevs/sawe/pull/201) |
| D-SEP7-04 | Plano e avaliação levam o identificador da base (§3.3). | Ratificada pelo mantenedor em 31/12/2026, antes do merge da [#201](https://github.com/A11yDevs/sawe/pull/201) |
| D-SEP7-05 | O painel cumpre o §4 como cliente do contrato, com lista fixa de consultas e sem regra do processo. Emendas às D-PN-4, 7 e 8 só para a 1.5.0. | Ratificada pelo mantenedor em 31/12/2026, antes do merge da [#201](https://github.com/A11yDevs/sawe/pull/201) |
| D-SEP7-06 | Escrita pelo painel fica fora da 1.5.0. A C3b continua fechada. | Ratificada pelo mantenedor em 31/12/2026, antes do merge da [#201](https://github.com/A11yDevs/sawe/pull/201) |
| D-SEP7-07 | A C4 continua adiada, até existir o consumidor do §5. | Ratificada pelo mantenedor em 31/12/2026, antes do merge da [#201](https://github.com/A11yDevs/sawe/pull/201) |
| D-SEP7-08 | A 1.5 é preparada em paralelo e isolada. Nenhum código dela entra em `main` antes da tag e da publicação da 1.4.0. | Ratificada pelo mantenedor em 31/12/2026, antes do merge da [#201](https://github.com/A11yDevs/sawe/pull/201) |
| D-SEP7-09 | Incrementos pequenos, com oráculos, mutações focais e medida de custo. R7-01 a R7-08 são os critérios de saída. | Ratificada pelo mantenedor em 31/12/2026, antes do merge da [#201](https://github.com/A11yDevs/sawe/pull/201) |
| D-SEP7-10 | A #103 é encerrada como **não realizada**, superada pela SEP-0006, com a história e os critérios preservados. O caso da R7-07 é uma qualificação nova, e não a substitui como prova. | Aceita pelo mantenedor em 01/01/2027; issue encerrada |

## 9. Fora do escopo

C3b, C6, composição com efeitos, execução automática de plano, barramento de eventos, serviço residente, workspace remoto, LLM embutido, texto livre convertido em ação, Z3, model checking em operação, linguagem universal entre motores, presets externos e promessa formal de estabilidade da superfície.
