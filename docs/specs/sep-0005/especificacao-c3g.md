# SEP-0005, fatia C3g — A autorização ligada à configuração em vigor

**Data:** 30/12/2026. **Destinatários:** mantenedor (revisão e ratificação) e, depois dela, quem implementar.
**Estado:** concluída, na [#185](https://github.com/A11yDevs/sawe/pull/185), mesclada em 30/12/2026. O mantenedor autorizou a C3g em 30/12/2026, e o merge da [#184](https://github.com/A11yDevs/sawe/pull/184), no mesmo dia, ratificou as D-C3G-1 a 9 e a D-SEP5-14, que elas detalham. O que veio depois está no [§11](#11-depois-da-ratificação).
Revisada no mesmo dia com os achados R184-01 a 04 (§10).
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
| **D-C3G-6** | A conferência compara o campo com a configuração **carregada**, que é a que será usada, e com a que está **no disco** naquele momento. As duas têm de bater | Só o disco deixaria executar sob a antiga com uma autorização da nova. Só a carregada não veria a troca no meio. A releitura segue as regras da primeira leitura: um perfil que passou a atestar algo, ou um domínio que passou a outro runtime, é recusado |
| **D-C3G-7** | Ela é feita na observação, na última conferência e imediatamente antes do envio. Uma troca nesse último ponto é registrada como `configuration_changed`, com nada enviado | RC-13. Vale para os dois despachos, `worker dispatch` e `sawe dispatch --live`, que hoje conferem a validade nos mesmos pontos, para a publicação e para a exportação do exemplo documental |
| **D-C3G-8** | `grants review` e `grants publish` escrevem o campo, e o mostram inteiro antes de pedir `AUTHORIZE`. `grants settle` não | Encerrar uma tentativa não envia nada e não passa pela política do domínio. Se alguém puser o campo nela, ele é conferido |
| **D-C3G-9** | Um comando novo, só de leitura, mostra o campo para quem escreve a autorização à mão: `python -m sawe_orca.grants configuration --profile P --capability C [--capability C2] [--config-dir PASTA]` | O despacho de um desenvolvedor, que é o que escreve código, só tem autorização exata, feita à mão. Sem isto, ficaria sem o vínculo |

**O comando da D-C3G-9:**

- `--capability` é obrigatório e pode ser repetido. O conjunto tem de ser o da autorização, em qualquer ordem, porque `bindings` depende dele.
- Responde `{"configuration": {…}}`, pronto para copiar para o arquivo, e termina com 0.
- Aceita as capacidades do `domain.json` e as três que só encerram ou recuperam uma operação: `recover_receipt`, `settle_not_started` e `abandon_operation`. Outra é erro, com código 1.
- É experimental, como os outros comandos de `grants`.

## 4. A alternativa à D-C3G-2

**Exigir o campo em toda autorização já na 1.3.0.** Como você é o único usuário e dados podem ser perdidos, a migração não é um obstáculo. O que pesa contra:

- não protege de quem quer burlar, porque quem escreve o arquivo escreve o campo;
- toda autorização feita à mão, inclusive as dos roteiros de piloto, pararia de funcionar até ser refeita com o comando da D-C3G-9;
- muda o caminho legado, que a SEP diz que não muda, e pediria uma emenda.

A favor: uma autorização à mão nunca ficaria sem a proteção por esquecimento. A recomendação é a D-C3G-2 agora. Passar a exigir depois é trocar um parâmetro.

## 5. O que é material

| Parte | O que cobre | Por quê |
| --- | --- | --- |
| `bindings` | O nome do domínio e, para cada capacidade da autorização, o adaptador e a `config` do `domain.json`. Uma que ele não declara entra como não declarada | Diz quem executa. Declará-la depois é uma mudança |
| `policy` | A consulta e o conteúdo do arquivo da política | Diz quem julga. Um comentário também conta: decidir o que é equivalente seria outro juiz |
| `implementation` | Os arquivos dos pacotes `sawe`, `sawe_dev` e `sawe_orca`, por nome e conteúdo. Ficam fora `__pycache__`, os `.pyc` e o que está oculto. Outro domínio diz onde está o seu código | Traz junto as máquinas, as regras CLIPS e os contratos de efeito, que vão no pacote |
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
| 9 | Campo nulo, de outra versão, com parte a mais ou a menos; ou `capabilities` que não é uma lista de um ou mais nomes | Qualquer | Recusa | Recusa |
| 10 | Com o campo | Quem confere não tem a configuração | Recusa | Recusa |

- Na linha 6, a operação de um despacho fica `not_committed`; a de uma publicação guarda a chamada como não enviada. As duas podem ser pedidas de novo com outra autorização.
- As linhas 2 a 9 valem para a autorização exata e para a escopada, no despacho e na publicação.
- Uma autorização com o campo passa pela mesma conferência em `operation register`, em `operation recover`, com ou sem `--not-started`, e em `operation close`, com ou sem `--undelivered` e `--unanswered`. Se não bater, ela não cobre. As quatro partes contam também ali.

## 7. Requisitos

| ID | Requisito |
| --- | --- |
| C3G-01 | O §6 é um teste, com uma linha por caso, contando inícios de worker e envios ao GitHub. As linhas 4 a 6 são testadas nos dois despachos, na publicação e na exportação documental |
| C3G-02 | Cada parte do §5 tem um teste que a muda sozinha, e a recusa nomeia só essa parte |
| C3G-03 | Cada linha imaterial do §5 tem um teste em que a operação segue. Outro percorre as chaves que o código lê do perfil: cada uma está declarada imaterial ou é tratada como material |
| C3G-04 | O núcleo não tem nome de chave, de pacote ou de conceito de um domínio. O exemplo documental usa o vínculo sem mudança em `sawe` |
| C3G-05 | Um runtime que não diz onde está o seu código não serve a uma autorização com o campo |
| C3G-06 | A recusa chega a quem pediu, em `notes`, com as partes que mudaram e sem caminho nem conteúdo |
| C3G-07 | A operação de um despacho, com ou sem finalidade, guarda em `authority` o campo da autorização, se houver, e a chamada de publicação, no seu `intent`. Registros antigos ficam como estão |
| C3G-08 | A autorização que `grants review` escreve serve ao host do piloto, com o mesmo código instalado: os dois lados calculam o mesmo valor |
| C3G-09 | `grants configuration` não escreve, não chama rede nem abre o journal, e o que mostra é aceito em uma autorização exata. O §3 é a sua tabela de testes |
| C3G-12 | O que `grants review` e `grants publish` gravam em `configuration` aparece inteiro na tela antes de `AUTHORIZE`, e um teste confere cada valor |
| C3G-13 | Uma recusa de uma observação não aparece na seguinte, e uma chamada não enviada sempre tem um motivo gravado |
| C3G-10 | Sem o campo, os comandos, as respostas e o journal são os de hoje. Os únicos testes atuais que mudam são os que comparam o arquivo inteiro escrito por `grants review` e `grants publish` |
| C3G-11 | `current.md`, `public-surface.md` e as notas da 1.3.0 dizem o que o campo cobre, o que não cobre e que ele não é uma assinatura |

**Mutações,** cada uma achada por um teste: ignorar o campo quando não se sabe conferi-lo; comparar só com o disco; comparar só com o que foi carregado; conferir só na observação; não conferir antes do envio; deixar de fora uma das quatro partes; tomar uma chave desconhecida por imaterial; usar o número da versão no lugar do conteúdo; conferir só a autorização exata, ou só a escopada; dizer `authorization_expired` quando foi a configuração; aceitar outro `schema`.

## 8. O que o protótipo mostrou

Sobre `main@fd2e050`, com OPA 1.23.2, tudo simulado:

| Pergunta | Resultado |
| --- | --- |
| Dá para recusar nos três pontos, sem mudar a assinatura dos runtimes? | Sim. O perfil resolvido leva a configuração, e todos os pontos já recebem o perfil |
| Quanto muda? | Um módulo de cerca de 110 linhas no núcleo, mudanças em oito arquivos, e uma guarda no exemplo documental |
| Quebra algo de hoje? | Não. A suíte teve 6652 testes passando, 157 pulados e uma falha: a do comando novo, que faltava na lista de comandos experimentais. Acrescentado ali, o teste passou. Dois testes atuais mudaram, os do C3G-10 |
| Quanto custa? | Cerca de 10 ms por conferência, e cinco conferências em um despacho escopado. Sem o campo, nada |
| O que ele corrigiu no desenho? | Identificar o código pelo nome do módulo falha no exemplo documental. O runtime passa a dizer onde o seu código está |

**Não foi conferido:** as mutações do §7; os modelos TLC, que estão entre os testes pulados; e nada com o Orca, o GitHub ou o OpenCode reais.

## 9. Ordem de trabalho e gates

1. **Uma PR** com o vínculo, os testes e a documentação, depois do merge desta.
2. **Sem piloto próprio.** A fatia só acrescenta recusas, e o caminho feliz não muda. A primeira autorização de parecer que você der com a 1.3.0 já a exercita.
3. **Gates:** os do `AGENTS.md`, com o job `formal`. Um despacho com o campo gasta até 100 ms a mais que sem ele, na máquina da CI.

**Volta:** a 1.2.0 ignora o campo. Antes de voltar a ela, apague as autorizações abertas, que passariam a valer sob qualquer configuração.

**Fora:** qualquer capacidade sensível no caminho novo (C3b); presets (SEP-0002); assinatura de autorizações; conferir programas de fora.

**Pare e reporte** se o formato do journal precisar mudar, além de um valor novo no motivo de uma chamada não enviada; se o núcleo precisar conhecer algo de um domínio; ou se um comando atual, sem o campo, precisar responder diferente.

## 10. A revisão

Da [PR 184](https://github.com/A11yDevs/sawe/pull/184), sobre `4a975176`. O protótipo também foi corrigido, com testes.

| ID | Estado | O que ficou |
| --- | --- | --- |
| R184-01 | Incorporada | O que não é código fica fora do digest, `capabilities` é conferida, e uma capacidade fora do `domain.json` entra como não declarada (§§ 5 e 6). Os nomes dela no código são `recover_receipt`, `settle_not_started` e `abandon_operation` |
| R184-02 | Incorporada | A releitura segue as regras da primeira (D-C3G-6). Os dois despachos e a exportação documental têm os mesmos três pontos (D-C3G-7, C3G-01 e 07) |
| R184-03 | Incorporada, menos um ponto | O contrato do comando está no §3, e o campo é mostrado antes de `AUTHORIZE` (C3G-12). **O ponto que não procede:** o `operation close` sem outra opção também exige uma autorização, com `abandon_operation`, e continua no §6 |
| R184-04 | Corrigida no protótipo | C3G-13 |

## 11. Depois da ratificação

A implementação partiu do protótipo. O que mudou em relação a ele:

- **A política e o código carregados são guardados no começo do comando.** O protótipo os lia do disco nas duas comparações, e aceitaria uma autorização da configuração nova em um processo que carregou a antiga (linha 7 do §6). Eles são lidos logo que o perfil é resolvido, e só se a autorização tiver o campo: sem ele, nada é lido a mais. Entre o processo carregar um módulo e resolver o perfil ainda há um instante que não é visto.
- **Qualquer falha ao reler é uma recusa,** inclusive um arquivo que deixou de ser texto.
- **Uma observação que falha não deixa a recusa da anterior** (C3G-13).

**As mutações do §7** foram todas achadas pelos testes, com outras que deixam de fazer uma das conferências repetidas.

### A revisão da implementação

Da [PR 185](https://github.com/A11yDevs/sawe/pull/185), sobre `23f6a27b`. Os quatro achados procedem, e foram corrigidos com testes.

| ID | O que ficou |
| --- | --- |
| R185-01 | `grants configuration`, `review` e `publish` resolvem o perfil uma vez, e recusam um de um domínio que os hosts do Orca não atendem |
| R185-02 | A política carregada é guardada, como o código |
| R185-03 | O código só é lido quando a autorização tem o campo. Volta a valer o "sem o campo, nada" do §8 |
| R185-04 | O teste da recuperação passa por `OrcaRuntime.recover` |

### Texto para as notas da 1.3.0

Está nas [notas](../../releases/1.3.0.md), em inglês, junto do aviso sobre a cópia antiga do `coordinator-sawe.json`:

> **A autorização vale para a configuração em que foi dada.** `grants review` e `grants publish` gravam, em `configuration`, quatro digests: a ligação das capacidades, a política, o código instalado e o que importa do perfil. Se um deles mudar antes do envio, inclusive por uma atualização do SAWE, nada é enviado, a recusa diz qual mudou, e é preciso autorizar de novo. Para uma autorização feita à mão, `python -m sawe_orca.grants configuration` (experimental) mostra o campo. Uma autorização sem ele continua aceita.
>
> O campo não é uma assinatura: quem escreve o arquivo pode tirá-lo. Ele não cobre o que o host monta em código, o conteúdo do validador externo, o Orca, o `gh`, o OPA e os agentes, nem o intervalo entre a última conferência e o envio. A 1.2.0 o ignora: antes de voltar a ela, apague as autorizações abertas.
