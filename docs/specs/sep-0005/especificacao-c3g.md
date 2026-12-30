# SEP-0005, fatia C3g — A autorização ligada à configuração em vigor

**Data:** 30/12/2026. **Destinatários:** mantenedor (revisão e ratificação) e, depois dela, quem implementar.
**Estado:** proposta. O mantenedor autorizou a C3g em 30/12/2026. O merge desta especificação ratifica as D-C3G-1 a 9 e a D-SEP5-14, que elas detalham, salvo as que ele separar. **Nada em `src/` muda antes disso.**
**Base:** `main@fd2e050`. **Relação:** [SEP-0005](../../architecture/sep/sep-0005-reflective-composable-capabilities.pt-br.md), §9, D-SEP5-14 e RC-13; [SEP-0002](../../architecture/sep/sep-0002-extensibilidade.md), §5; D-C0-13. **Anexo:** o [protótipo](prototipo-c3g.patch), descartável.

## 1. O problema

Uma autorização diz o que foi autorizado: perfil, alvo, capacidades e parâmetros, ou a PR nas suas revisões. Ela não diz **sob que configuração**. Se a política, o perfil ou o próprio SAWE mudar depois que a pessoa digitou `AUTHORIZE`, a autorização continua valendo.

Isso foi conferido em `main`, com Orca e GitHub simulados. Depois de dada a autorização, exata ou escopada:

| O que mudou | Hoje |
| --- | --- |
| A política passou a permitir tudo | O worker é iniciado |
| O perfil passou a apontar para outro validador de relatórios | O worker é iniciado |
| O limite de workers do perfil mudou | O worker é iniciado |
| A finalidade passou a esperar outro relatório | Recusado, mas porque o contrato deixou de ser suportado, e não pela mudança |

## 2. O que a fatia entrega

A autorização passa a poder levar um campo `configuration`, com quatro digests. Se ele estiver lá, a operação só acontece sob aquela configuração. Os comandos do SAWE que autorizam um parecer ou uma publicação passam a escrevê-lo sempre.

```json
"configuration": {
  "schema": "sawe.effective-configuration@1",
  "bindings": "…", "policy": "…", "implementation": "…", "profile": "…"
}
```

**Para quem usa:** nada a mais para digitar. Quem mudar a configuração, ou atualizar o SAWE, entre autorizar e executar, recebe uma recusa que diz qual das quatro partes mudou, e autoriza de novo.

**Não é uma assinatura.** Quem pode escrever o arquivo da autorização pode escrever este campo ou tirá-lo. Ele protege de um engano e de uma troca no meio do caminho, e não de um processo hostil do mesmo usuário. Isso continua à espera do isolamento.

## 3. Decisões propostas

| ID | Decisão | Por quê |
| --- | --- | --- |
| **D-C3G-1** | O vínculo é especificado e implementado aqui, para todos os domínios, e a E1 da SEP-0002 passa a usá-lo quando existir | A D-SEP5-14 pede uma só autoridade |
| **D-C3G-2** | O campo é conferido **sempre que estiver presente**. Uma autorização sem ele continua aceita no caminho de hoje. O caminho sensível novo, da C3b, a recusa | A SEP diz que o caminho legado não muda. A alternativa está no §4 |
| **D-C3G-3** | São quatro partes, da tabela do §5. Fatos, revisões e snapshots ficam fora, porque outras guardas já os conferem | §9 da SEP |
| **D-C3G-4** | No perfil, **o que não foi declarado imaterial é material**, inclusive uma chave desconhecida. O runtime declara as exceções no código, cada uma com a razão | Esquecer uma chave causa uma recusa a mais, e não uma autorização a mais |
| **D-C3G-5** | A implementação é o **conteúdo** do código instalado, e não o número da versão | A `main` se chama `1.2.0` em todos os commits, e o número não veria a troca |
| **D-C3G-6** | A conferência compara o campo com a configuração **carregada**, que é a que será usada, e com a que está **no disco** naquele momento. As duas têm de bater | Só o disco deixaria executar sob a antiga com uma autorização da nova. Só a carregada não veria a troca no meio |
| **D-C3G-7** | Ela é feita na observação, na última conferência e imediatamente antes do envio. Uma troca nesse último ponto é registrada como `configuration_changed`, com nada enviado | RC-13. São os pontos em que a validade já é conferida hoje |
| **D-C3G-8** | `grants review` e `grants publish` escrevem o campo. `grants settle` não | Encerrar uma tentativa não envia nada e não passa pela política do domínio. Se alguém puser o campo nela, ele é conferido |
| **D-C3G-9** | Um comando novo, só de leitura, mostra o campo para quem escreve a autorização à mão: `python -m sawe_orca.grants configuration --profile P --capability C` | O despacho de um desenvolvedor, que é o que escreve código, só tem autorização exata, feita à mão. Sem isto, ficaria sem o vínculo |

## 4. A alternativa à D-C3G-2

**Exigir o campo em toda autorização já na 1.3.0.** Como você é o único usuário e dados podem ser perdidos, a migração não é um obstáculo. O que pesa contra:

- não protege de quem quer burlar, porque quem escreve o arquivo escreve o campo;
- toda autorização feita à mão, inclusive as dos roteiros de piloto, pararia de funcionar até ser refeita com o comando da D-C3G-9;
- muda o caminho legado, que a SEP diz que não muda, e pediria uma emenda.

A favor: uma autorização à mão nunca ficaria sem a proteção por esquecimento. A recomendação é a D-C3G-2 agora. Passar a exigir depois é trocar um parâmetro.

## 5. O que é material

| Parte | O que cobre | Por quê |
| --- | --- | --- |
| `bindings` | O nome do domínio e, para cada capacidade da autorização, o adaptador e a `config` do `domain.json` | Diz quem executa |
| `policy` | A consulta e o conteúdo do arquivo da política | Diz quem julga. Um comentário também conta: decidir o que é equivalente seria outro juiz |
| `implementation` | Os arquivos dos pacotes `sawe`, `sawe_dev` e `sawe_orca`, por nome e conteúdo. Outro domínio diz onde está o seu código | Traz junto as máquinas, as regras CLIPS e os contratos de efeito, que vão no pacote |
| `profile` | A `config` do perfil, sem o que está na tabela abaixo | Muda o que é despachado, publicado ou aceito |

**Imaterial no domínio de software:**

| No perfil | Por quê |
| --- | --- |
| `transitions`, `lifecycle`, `variants`, `human_stages` | Só recomendam o próximo passo. O que se executa está nos parâmetros autorizados |
| `required_checks` | É fato da PR, e nenhuma guarda de despacho ou publicação o pergunta |
| `planning` | Só escolhe o catálogo do plano. O passo guiado é confirmado pelo digest da proposta |
| Um papel com `actions`, em `operations.roles` | Ele coordena, e nada é despachado para ele |

Também não contam: outros perfis e domínios, a descrição e a versão escrita no `domain.json`, os campos das capacidades que a autorização não cobre e o lugar das pastas. O domínio documental não declara nada como imaterial.

**O que o campo não cobre,** e a documentação dirá:

- o que um host monta em código, como o publicador, um validador próprio e o teto de workers;
- o **conteúdo** do validador externo: só o caminho dele está no perfil;
- os programas de fora: Orca, `gh`, OPA, OpenCode e o agente; e as versões do CTK e do CLIPS;
- `role.rego`, porque nenhuma operação sensível passa por ela hoje. A C3b, se passar, acrescenta uma parte e muda a versão do `schema`;
- o intervalo entre a última conferência e o envio, que nenhum processo fecha sozinho.

## 6. O oráculo

Com tudo o mais certo. **Recusa** é nenhuma tentativa e nenhuma chamada externa.

| # | Autorização | Configuração | Caminho de hoje | Caminho novo (C3b) |
| --- | --- | --- | --- | --- |
| 1 | Sem o campo | Qualquer | Segue | Recusa |
| 2 | Com o campo | Igual, carregada e no disco | Segue | Segue |
| 3 | Com o campo | Mudou algo imaterial | Segue | Segue |
| 4 | Com o campo | Uma parte mudou antes do comando | Recusa, e diz qual | Recusa |
| 5 | Com o campo | Mudou depois da observação | Recusa | Recusa |
| 6 | Com o campo | Mudou depois da última conferência, antes do envio | Recusa, `configuration_changed` | Recusa |
| 7 | Com o campo da nova | A antiga foi carregada, e a nova está no disco | Recusa | Recusa |
| 8 | Com o campo | Não pode ser lida | Recusa | Recusa |
| 9 | Campo nulo, de outra versão, com parte a mais ou a menos | Qualquer | Recusa | Recusa |
| 10 | Com o campo | Quem confere não tem a configuração | Recusa | Recusa |

- Na linha 6, a operação de um despacho fica `not_committed`; a de uma publicação guarda a chamada como não enviada. As duas podem ser pedidas de novo com outra autorização.
- As linhas 2 a 9 valem para a autorização exata e para a escopada, no despacho e na publicação.
- Uma autorização com o campo, usada em `operation register`, `close` ou `recover`, passa pela mesma conferência. Se não bater, ela não cobre.

## 7. Requisitos

| ID | Requisito |
| --- | --- |
| C3G-01 | O §6 é um teste, com uma linha por caso, contando inícios de worker e envios ao GitHub |
| C3G-02 | Cada parte do §5 tem um teste que a muda sozinha, e a recusa nomeia só essa parte |
| C3G-03 | Cada linha imaterial do §5 tem um teste em que a operação segue. Outro percorre as chaves que o código lê do perfil: cada uma está declarada imaterial ou é tratada como material |
| C3G-04 | O núcleo não tem nome de chave, de pacote ou de conceito de um domínio. O exemplo documental usa o vínculo sem mudança em `sawe` |
| C3G-05 | Um runtime que não diz onde está o seu código não serve a uma autorização com o campo |
| C3G-06 | A recusa chega a quem pediu, em `notes`, com as partes que mudaram e sem caminho nem conteúdo |
| C3G-07 | A operação despachada guarda, em `authority`, o campo da autorização, e a chamada de publicação, no seu `intent`. Registros antigos ficam como estão |
| C3G-08 | A autorização que `grants review` escreve serve ao host do piloto, com o mesmo código instalado: os dois lados calculam o mesmo valor |
| C3G-09 | `grants configuration` não escreve, não chama rede nem abre o journal, e o que mostra é aceito em uma autorização exata |
| C3G-10 | Sem o campo, os comandos, as respostas e o journal são os de hoje. Os únicos testes atuais que mudam são os que comparam o arquivo inteiro escrito por `grants review` e `grants publish` |
| C3G-11 | `current.md`, `public-surface.md` e as notas da 1.3.0 dizem o que o campo cobre, o que não cobre e que ele não é uma assinatura |

**Mutações,** cada uma achada por um teste: ignorar o campo quando não se sabe conferi-lo; comparar só com o disco; comparar só com o que foi carregado; conferir só na observação; não conferir antes do envio; deixar de fora uma das quatro partes; tomar uma chave desconhecida por imaterial; usar o número da versão no lugar do conteúdo; conferir só a autorização exata, ou só a escopada; dizer `authorization_expired` quando foi a configuração; aceitar outro `schema`.

## 8. O que o protótipo mostrou

Sobre `main@fd2e050`, com OPA 1.23.2, tudo simulado:

| Pergunta | Resultado |
| --- | --- |
| Dá para recusar nos três pontos, sem mudar a assinatura dos runtimes? | Sim. O perfil resolvido leva a configuração, e todos os pontos já recebem o perfil |
| Quanto muda? | Um módulo de cerca de 90 linhas no núcleo, e mudanças pequenas em oito arquivos |
| Quebra algo de hoje? | A suíte passa: 6637 testes, com 157 pulados. Dois testes mudaram, os do C3G-10 |
| Quanto custa? | Cerca de 10 ms por conferência, e cinco conferências em um despacho escopado. Sem o campo, nada |
| O que ele corrigiu no desenho? | Identificar o código pelo nome do módulo falha no exemplo documental. O runtime passa a dizer onde o seu código está |

**Não foi conferido:** `grants configuration` (D-C3G-9), que o protótipo não tem; as mutações do §7; os modelos TLC, que estão entre os testes pulados; e nada com o Orca, o GitHub ou o OpenCode reais.

## 9. Ordem de trabalho e gates

1. **Uma PR** com o vínculo, os testes e a documentação, depois do merge desta.
2. **Sem piloto próprio.** A fatia só acrescenta recusas, e o caminho feliz não muda. A primeira autorização de parecer que você der com a 1.3.0 já a exercita.
3. **Gates:** os do `AGENTS.md`, com o job `formal`. Um despacho com o campo gasta até 100 ms a mais que sem ele, na máquina da CI.

**Volta:** a 1.2.0 ignora o campo. Antes de voltar a ela, apague as autorizações abertas, que passariam a valer sob qualquer configuração.

**Fora:** qualquer capacidade sensível no caminho novo (C3b); presets (SEP-0002); assinatura de autorizações; conferir programas de fora.

**Pare e reporte** se o formato do journal precisar mudar, além de um valor novo no motivo de uma chamada não enviada; se o núcleo precisar conhecer algo de um domínio; ou se um comando atual, sem o campo, precisar responder diferente.
