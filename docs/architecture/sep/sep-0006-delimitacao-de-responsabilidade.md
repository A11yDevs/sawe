# SEP-0006 — Delimitação de responsabilidade e contrato genérico

**Estado:** aceita. Ratificada pelo mantenedor em 30/12/2026, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188), com a direção que ele deu nesse dia: remover o legado, quebrar a compatibilidade das interfaces e reduzir o recorte. Cada decisão do §7 vale; o código a cumpre por partes, nas PRs do [plano](../../specs/1.4.0/plano.md#4-prs).\
**Data:** 30/12/2026.\
**Horizonte:** release 1.4.0, publicada em 31/12/2026 ([v1.4.0](https://github.com/A11yDevs/sawe/releases/tag/v1.4.0)). A 1.3.0 e o que ela garantiu não mudam.\
**Relação:** [SEP-0001](sep-0001-escopo-1.0.0.md) · [SEP-0002](sep-0002-extensibilidade.md) · [SEP-0004](sep-0004-transicoes-declarativas.md) · [SEP-0005](sep-0005-reflective-composable-capabilities.pt-br.md), emendada junto (§13.5 dela) · [plano da 1.4.0, com o inventário](../../specs/1.4.0/plano.md)

## 1. Objetivo

O SAWE volta a ser o que ele faz bem: um motor simbólico que cuida da **consistência de um trabalho**. Ele diz em que estado o trabalho está, o que o impede, o que convém fazer a seguir, e se o que foi feito teve o efeito esperado. Quem escolhe agentes, modelos e sessões, dá permissões, despacha, publica e mescla é o coordenador, com a plataforma e a pessoa.

Hoje o SAWE também despacha, publica pareceres, gera regras de permissão e digita autorizações para isso. Em um corte experimental, retirar só esses módulos tirou 25% das linhas de `src/`, e a observação continuou funcionando ([evidência](../../specs/1.4.0/plano.md#2-o-que-foi-provado)). O projeto é um protótipo sem usuários externos, e esta é a hora mais barata de cortar.

**Não objetivos:** isolar agentes, provar a identidade de quem pede, orquestrar, criar serviço residente, outra linguagem ou outro framework de segurança.

## 2. Quem faz o quê

| Componente | Faz | Não faz |
| --- | --- | --- |
| SAWE (`sawe`) | Journal, admissibilidade, PDDL, CLIPS, Rego, EFSM, contratos de efeito, explicação e replanejamento | Não conhece domínio, Orca, GitHub, OpenCode ou LLM; não inicia nada fora dele |
| Domínio (`sawe_dev`) | O que ações, papéis metodológicos, efeitos e critérios significam | Não conhece a plataforma |
| Host e adaptadores (`sawe_orca`) | Observam e traduzem o que Orca e GitHub dizem | Não despacham, não publicam e não dão permissão |
| CTK | Registro, tipos, reflexão, invocação e composição de consultas | Não conhece o SAWE e não autoriza |
| Coordenador | Objetivo, escolha e despacho de agentes, pela plataforma; leva decisões à pessoa | Não altera o journal por fora |
| Plataforma e ambiente | Sessões, worktrees, modelos, skills, credenciais, permissões e isolamento | Não decide se um efeito foi provado |
| Cliente, skill ou plugin | Consulta e registra pelo contrato, e apresenta | Não repete a lógica do processo |

```text
CLI · skill · cliente independente · plugin do Orca (opcional)
                     │  contrato nominal de capacidades (CTK)
              SAWE + domínio + host
                     ▲
                     │  observações e recibos
Coordenador ──► plataforma ──► agentes, worktrees, GitHub
```

## 3. O que não muda

- Recomendar não é autorizar. Uma sessão encerrada, um recibo e uma entrega não provam o objetivo.
- Desconhecido não vira falso. Lacuna, contradição, frescor, atribuição e justificativa são ditos.
- Um pedido inválido, repetido ou concorrente não corrompe o journal. Um efeito incerto não é repetido.
- Papel metodológico (`developer`, `reviewer`, `architect`) não é permissão. Texto de um LLM e nome declarado não provam autoridade.
- O SAWE pode **detectar** uma ação externa fora do processo. Ele não a impede. Não há merge automático.

## 4. O contrato nominal

A única interface é `sawe [--profile P] [--consumer C] [--mode execute] NOME@VERSÃO JSON`, a mesma da 1.3.0 com o consumidor no lugar da sessão do OpenCode.

**O consumidor é um escopo, e não uma identidade.** O perfil declara cada consumidor e a lista de capacidades dele. Quem pede diz qual consumidor é. O nome escolhe uma lista que a pessoa escreveu; não dá autoridade e não prova quem pediu, e a resposta diz isso (`assurance: declared`).

| Classe | Exemplos | Regra na 1.4.0 |
| --- | --- | --- |
| Consulta (`query`) | contexto, estado, operação, plano em shadow, reflexão | O consumidor tem a capacidade. Nada é escrito |
| Registro ordinário (`local`) | `next`, `register`, `track`, `associate`, `reconcile` | O mesmo, mais `--mode execute`, estado admissível pela máquina, política e revisão ainda atual |
| Efeito interno sensível | encerrar à força, recuperar recibo | Não é oferecido. O conceito e a exigência de autoridade ficam |
| Efeito externo | despachar, publicar, mesclar | Não é do SAWE |

Um perfil que tente abrir algo sensível é recusado inteiro. `workflow.next@1` registra; um painel que só lê usa `workflow.context@1`.

## 5. Modelo de confiança

O modelo é **cooperativo, local e de um só operador**. Agente, pessoa, plugin e SAWE rodam no mesmo usuário do sistema operacional. Um processo desses pode editar o perfil ou o journal por fora, e o SAWE não tem como impedir.

| O contrato protege | O contrato não protege |
| --- | --- |
| Contra engano: consumidor sem a capacidade, falta de `--mode execute`, estado que não admite, revisão velha, repetição | Contra um processo que se passe por outro consumidor ou altere arquivos |
| O sentido do que está no journal, entre pedidos concorrentes | Contra despacho, publicação ou merge feitos por fora: só os observa |

Por isso nada que dependa de autoridade humana é oferecido na 1.4.0. Reabrir uma operação sensível pede, antes, uma autoridade que quem pede não possa declarar sozinho, o vínculo com a configuração material (D-SEP5-14) e uma decisão própria.

## 6. Operação que terminou sem prova

Hoje, uma operação registrada cujo agente terminou sem entregar segura todas as recomendações daquele trabalho, até uma pessoa encerrá-la com `operation close` e uma autorização. Sem esse comando, o trabalho ficaria preso para sempre, mesmo depois de outro agente provar o mesmo objetivo. Isso foi reproduzido no exemplo documental, e a regra abaixo, testada nele, o resolve.

A regra é derivada só de evidência, sem comando, grant ou despacho novo. O mantenedor a aprovou em 30/12/2026, com quatro condições:

1. **Sem bloqueio circular.** A falta de prova de uma tentativa segura a recomendação, e nunca o registro ou o acompanhamento de outra tentativa. É registrando e provando a outra que o trabalho se solta.
2. **Evidência qualificada, atual e suficiente.** A outra operação é distinta, produziu o efeito depois, e está concluída, com o objetivo provado e a entrega confirmada como dela, sobre a revisão que valia quando foi julgada. Ela prova todos os efeitos pedidos à primeira. Alvo e finalidade iguais não bastam: o domínio confirma que o pedido é o mesmo, como os achados a corrigir. Sem resposta do domínio, não supera. **Depois** se prova pela evidência da execução e do efeito, e não pela ordem de registro no journal: um trabalho antigo registrado mais tarde não é posterior. Ordem desconhecida não supera.
3. **Nada é reescrito.** A primeira continua inconclusiva no journal, com a lacuna dela. O contexto a mostra e diz qual operação a superou.
4. **Fim desconhecido protege.** Se não se sabe que o executor terminou, se a operação está em curso ou `uncertain`, se algo não foi lido, ou se há uma chamada que pode ter tido efeito e ninguém identificou, ela continua segurando.

**O que a superação solta, e o que não solta.** Ela solta só uma retenção: a falta de prova daquele objetivo. A operação superada continua em todos os outros cálculos. Um requisito metodológico que ela deixou violado ou desconhecido, como a skill, o runtime ou o modelo pedidos, segura as mesmas transições de antes. Ele se resolve por regra e evidência próprias: a política declarativa do domínio diz qual evidência basta para aquele requisito, e sem essa declaração ele segura. `superseded_by` não é decisão de conformidade, e a violação antiga continua visível.

Isso não conserva a autorização operacional. As checagens de grant e de permissão de worker deixam de ser requisito quando saem do produto (D-SEP6-01 e 02), também para as operações antigas que as têm gravadas.

**Revisão nova e contradição são coisas diferentes.** Uma revisão nova do artefato não traz a primeira tentativa de volta: o que falta provar nela é dito pelo estado do trabalho. Se a evidência usada deixa de valer, porque a publicação foi editada, retirada ou contestada, a superação deixa de valer com ela, a retenção volta e o contexto diz por quê. Por isso a relação é calculada a cada leitura, e nunca gravada.

O fim é julgado pela mesma função que hoje admite encerrar uma operação (`managed.admitted`), sem a parte da autorização; a prova, pelo que `track` já registra. Consultas, plano em shadow, CLIPS e guardas usam a mesma resposta.

## 7. Decisões

| ID | Decisão | Estado |
| --- | --- | --- |
| D-SEP6-01 | Separar a consistência do trabalho da coordenação operacional. Despacho, sessões, publicação e outros efeitos externos são do coordenador e da plataforma; o SAWE observa e verifica. | Ratificada pelo mantenedor, 30/12/2026, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188) |
| D-SEP6-02 | Segurança operacional e isolamento são da plataforma e do ambiente. O SAWE mantém a validade e a autoridade do que muda o estado do processo, sob o modelo de confiança do §5. | Ratificada pelo mantenedor, 30/12/2026, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188) |
| D-SEP6-03 | Contrato nominal genérico, com consumidor declarado no perfil. O uso ordinário não exige OpenCode nem Orca. O nome do consumidor é escopo, e não identidade. | Ratificada pelo mantenedor, 30/12/2026, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188) |
| D-SEP6-04 | Consultas e registros ordinários são oferecidos; operações sensíveis ficam fechadas; nenhum efeito externo é acrescentado. | Ratificada pelo mantenedor, 30/12/2026, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188) |
| D-SEP6-05 | Romper a compatibilidade da superfície 1.x e retirar o legado, sem alias, shim, implementação dupla ou downgrade. **O número continua 1.4.0, como exceção de protótipo ao SemVer**, dita nas notas da release. A promessa da D-SP-3 termina na 1.3.0, e a próxima promessa de estabilidade pede decisão própria. | Ratificada pelo mantenedor, 30/12/2026, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188) |
| D-SEP6-06 | Quebrar a interface não autoriza apagar dados. O formato do journal não muda. As pendências reais são tratadas com a 1.3.0 antes do corte, e nenhuma autorização antiga vale no caminho novo. **Um journal novo não apaga um impedimento antigo:** ele só serve a trabalhos e recursos comprovadamente independentes do que ficou incerto. Sem saber a abrangência de uma pendência, a adoção do escopo afetado é adiada ([corte](../../specs/1.4.0/plano.md#6-o-corte-na-sua-máquina)). | Ratificada pelo mantenedor, 30/12/2026, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188) |
| D-SEP6-07 | Plugin do Orca em repositório próprio, só de leitura, cliente do contrato público. O SAWE não depende dele. A prova da API vem antes do compromisso com o painel; se ela falhar, a 1.4.0 segue sem plugin. | Ratificada pelo mantenedor, 30/12/2026, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188) |
| D-SEP6-08 | Qualificar com um caso real iniciado por uma issue, em relato descritivo. Sem comparação A/B/C, ganho percentual ou afirmação causal. | Ratificada pelo mantenedor, 30/12/2026, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188) |
| D-SEP6-09 | MCP (C4), operação sensível por nome (C3b), C5, C6, eventos e escrita no plugin ficam para depois da 1.4.0. | Ratificada pelo mantenedor, 30/12/2026, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188) |
| D-SEP6-10 | Superação por evidência (§6), como regra do kernel, com as quatro condições, sem comando nem autoridade nova. Solta só a falta de prova do objetivo; a conformidade independente continua julgada pela sua regra. | Ratificada pelo mantenedor, 30/12/2026, no merge da [#188](https://github.com/A11yDevs/sawe/pull/188) |

**Emenda de 31/12/2026, à D-SEP6-07.** A prova da API passou, com ressalva, e o mantenedor pediu que o painel seja obrigatório na 1.4.0. A saída "a 1.4.0 segue sem plugin" deixa de valer. O resto da decisão fica: repositório próprio, só de leitura, e o SAWE não depende dele nem exige o Orca para ser usado. Ratificada no merge da [#194](https://github.com/A11yDevs/sawe/pull/194), que trouxe a [especificação da E2](../../specs/1.4.0/especificacao-painel.md).

**Emenda de 31/12/2026, ao §4.** Um segundo programa, `sawe-setup`, escreve a configuração: a de uma instalação nova, ou a de antes da 1.4.0 no formato desta versão. Quem o roda é uma pessoa, no terminal. Ele não é uma capacidade: decide o que cada consumidor pode pedir, e por isso nenhum consumidor o pede. O que se pergunta e se registra continua só por `NOME@VERSÃO`. A conversão acontece uma vez, a pedido, e não é um segundo leitor do formato antigo, que a `sawe` continua recusando (D-SEP6-05). Com pendência antiga no journal, ela só acontece se a pessoa disser, de cada uma, que ela fica aberta. Nenhuma é encerrada nem reclassificada, e cada uma continua segurando o próprio trabalho; a que ainda pode estar em andamento, ou cuja abrangência não se conhece, impede a conversão (D-SEP6-06; D-IN-10 da especificação). Ratificada no merge da [#198](https://github.com/A11yDevs/sawe/pull/198), que trouxe a [especificação do pacote](../../specs/1.4.0/especificacao-pacote.md).

## 8. Conclusão

Esta SEP é concluída quando os critérios R6-01 a R6-07 tiverem evidência. Eles, e a PR que atende cada um, estão no [plano](../../specs/1.4.0/plano.md#5-critérios-de-saída). Desde a emenda de 31/12/2026, isso inclui o painel do Orca, sem adiamento automático. A [#103](https://github.com/A11yDevs/sawe/issues/103) conserva os critérios dela e não é fechada por esta SEP.
