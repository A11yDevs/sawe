# 1.6.0: plano

**Data:** 02/01/2027. **Destinatário:** mantenedor. **Estado:** proposto. Base e medidas no [parecer P0](parecer-p0.md); decisões na [SEP-0008](../../architecture/sep/sep-0008-extensibilidade-declarativa.md). O andamento ficará no épico, cujo texto está em [epico.md](epico.md).

O desenvolvimento é conduzido pelo mantenedor, com Orca e SAWE. Cada lote é uma PR, com especificação e prompt próprios, escritos pelo Architect quando o anterior terminar. Só a P1 está especificada: as outras dependem do que ela mostrar.

## 1. Lotes

| Lote | Onde | Entrega | Depende de | Pronto quando |
| --- | --- | --- | --- | --- |
| **P0** | SAWE | Esta documentação | — | Ratificada |
| **P1** | SAWE | Preset registrado, perfil que deriva dele, resolução em um só lugar, três presets ([especificação](especificacao-p1.md), [prompt](prompt-p1.md)) | P0 | PR-01 a PR-14 |
| **P2** | SAWE | Identidade em quatro partes; base do plano; operação com a identidade e as regras do registro; conferência antes de gravar | P1 | Os dois defeitos do [parecer](parecer-p0.md#dois-defeitos-de-hoje-que-a-160-precisa-fechar) viram teste e deixam de ocorrer |
| **P3** | SAWE | Definição do workflow; vínculos conferidos; `profile.show@1` com a configuração; consulta neutra de presets; código e lugar no diagnóstico | P2 | Os dois domínios respondem pelo contrato, e uma tabela cobre os vínculos errados |
| **P4** | SAWE | `sawe-setup`: criar com preset, migrar, recusar com operação aberta; `SKILL.md` e perfis distribuídos | P2; a parte do consumidor do painel, P3 | Instalação limpa e uma 1.5.0 alterada, em pasta isolada, com volta |
| **UX-1** | Painel | Viabilidade e especificação visual; catálogo e configuração em vigor | P3 em `main` | UX-01, UX-03, UX-07 a UX-09 |
| **UX-2** | Painel | Definição, diagnóstico com orientação, mudança de configuração junto da execução | UX-1 | UX-02, UX-04, UX-05, UX-10, UX-11 |
| **UX-3** | Painel | Acessibilidade, contrato contra a candidata, roteiro do aceite isolado | UX-2 e P4 | UX-06 e regressões da 0.2.0 |
| **P5** | Todos | Candidata, aceite no Orca, caso real, notas, publicação | Todos | R8-01 a R8-10 |

**Caminho crítico:** P1, P2, P3, UX-1, UX-2, UX-3, P5.

**Em paralelo:** só a P4 com a UX-1 e a UX-2, porque estão em repositórios diferentes. A P4 mexe em `setup.py`; a P2 e a P3, em `capabilities.py`, `planning_basis.py` e nos dois runtimes: não se sobrepõem entre si sem conflito. Uma PR por vez nos mesmos arquivos.

**Se for preciso cortar,** corte dentro da UX-2, e não a P2. Dispensar o painel é decisão sua, registrada.

### O que cada especificação futura precisa responder

- **P2:** protótipo da D-SEP8-07 primeiro. Onde as regras do registro ficam no `expectation`; como a resposta diz "configuração mudou"; a saída de quem fica preso, que deve ser uma tentativa que supere a anterior (`resolved_by_substitute`); o que a 1.5.0 faz com esse journal; o que acontece com o que já estava aberto.
- **P3:** a forma da definição, do núcleo, com as dispensas por nome; o que de um valor pode sair a um consumidor, como caminhos do validador; o nome da consulta neutra. Um vínculo por linha na tabela: ação sem propósito no perfil, propósito de papel ausente, contrato sem regra, capacidade fora do domínio ou da política.
- **P4:** a opção nova do `sawe-setup`; como editar um perfil com comentários sem os apagar, ou recusar; a comparação por identidade antes e depois.
- **UX-1:** quando pedir a configuração, sem consulta a mais por sinal; como dizer "associar não é ativar"; o pin novo do SAWE e as respostas gravadas.

## 2. Para rodar com Orca e SAWE

- **Use a 1.5.0 instalada** para coordenar, do começo ao fim. O código da 1.6.0 roda só em testes e pastas temporárias, até a candidata da P5. Senão, a ferramenta que acompanha o trabalho muda no meio dele.
- **Uma issue por lote,** com os critérios copiados da especificação. Para a P1, o texto está no [épico](epico.md#issue-da-p1).
- **O repositório do SAWE precisa de um perfil.** Se ainda não houver, `sawe-setup --repository A11yDevs/sawe` o cria, depois de mostrar e perguntar.
- **O Architect revisa cada PR,** com mutações próprias, antes do merge. O merge é seu e ratifica as decisões do lote.
- **O desenvolvimento da 1.6.0 não é o caso real da R8-09.** Aquele usa a candidata, em outra issue.

## 3. Qualificação

Cada lote traz requisitos com id, tabela escrita à parte do código, mutações focais, testes negativos e a medida do que mudou.

| Situação | Resultado exigido | Lote |
| --- | --- | --- |
| Preset ausente, repetido, de outro domínio, fora da forma ou grande demais | Recusa com código | P1 |
| Ponto fechado, chave desconhecida, módulo, comando, tipo errado, parâmetro ausente | Recusa, sem chamada externa | P1 |
| Só comentário, espaço ou ordem | Mesma identidade | P2 |
| Uma parte muda | Muda essa parte e o conjunto, e nenhuma outra | P2 |
| Plano de outra configuração | `stale` | P2 |
| Perfil trocado durante a consulta ou antes de gravar | Resposta da configuração lida; nada gravado, e pedido de novo | P2 |
| Operação incerta, não provada ou fora das regras, e troca de preset, regra ou perfil | Continua presa; evidência igual byte a byte | P2 |
| Operação de antes da 1.6.0 | Identidade desconhecida, julgada como hoje | P2 |
| Vínculo errado entre ação, propósito, papel, contrato, capacidade e política | Inconsistência com código e lugar | P3 |
| Previsão, leitura ausente ou busca limitada | Nunca fato, falso ou impossível | P3, UX-2 |
| `sawe-setup` interrompido, repetido, com personalização ou com operação aberta | Estado anterior, nada a mudar, aviso ou recusa | P4 |
| Lista mostrada como dependência; previsão como feita; plano satisfeito como workflow terminado | O teste do painel cai | UX-2 |
| Painel com chamada que grava, leitura de journal, HTML da resposta ou comando montado com ela | O teste cai | UX-1 |
| SAWE antigo, capacidade ausente, leitura parcial, contexto trocado, base velha | Cada um com o seu estado, nunca vazio como êxito | UX-2 |

**Gates:** os do [AGENTS.md](../../../AGENTS.md#gates) de cada repositório. `CI` e `Compatibility` verdes; macOS só informa. O job formal roda sempre, e um modelo só muda se a P2 mudar quando um registro é admitido; se mudar, TLC é obrigatório. Teste pulado é relatado como pulado.

**Candidata (P5):** a wheel exata, o CTK fixado e o commit do painel; instalação limpa e uma cópia de instalação 1.5.0 com perfil e política alterados; volta para a 1.5.0; segunda execução; comparação da CLI com o painel; aceite no Orca com roteiro autorizado, incluindo P4 e P5, que a 0.2.0 deixou sem demonstrar, se aparecerem sem provocação.

### Orçamento

| Medida | Limite |
| --- | --- |
| Consultas que já existem | p95 até 1,10 vez o da 1.5.0, mesma máquina |
| Configuração e lista de presets | Nenhuma chamada a GitHub ou Orca; p95 até 1,25 vez o de `workflow.status@1` |
| Resposta com a configuração e a definição | Até 16 mil bytes por preset distribuído. O protótipo deu cerca de 4 mil de definição |
| Job de testes mais lento da CI | Até 10% acima de 4 min 16 s |
| Wheel | Medir e explicar |
| Painel | Duas consultas ao mesmo tempo e até 500 chamadas ao GitHub por hora, como hoje. A configuração é pedida ao abrir ou por clique |
| Preset novo | Um arquivo de dados e o teste dele; zero linhas genéricas |

Passar de um limite pede explicação na PR. Nenhum teste ou guarda sai para caber.

## 4. Rastreio

Os ids são os da especificação recebida.

| Requisito | Lote |
| --- | --- |
| EXT-01 | P0, [§3 do parecer](parecer-p0.md#3-o-que-já-existe) |
| EXT-02 a EXT-07 | P1. Os vínculos da EXT-02 terminam na P3 |
| CFG-01 | P2 calcula; P3 mostra |
| CFG-02 a CFG-06 | P2 |
| CFG-07 | P4 |
| CFG-08 | P3 |
| WF-01, WF-02 | P1 |
| WF-03 | P1, com plano e recusa por preset; P2, com a base |
| WF-04 | P3 e UX-2 |
| WF-05 | Nenhuma transição nova (D-SEP8-13) |
| QUAL-01, QUAL-02, QUAL-05 | P3 |
| QUAL-03 | Nada novo: o protótipo não mostrou utilidade além do que o plano já responde |
| QUAL-04 | Todos |
| UX-01, UX-03, UX-07 a UX-09 | UX-1 |
| UX-02, UX-04, UX-05, UX-10, UX-11 | UX-2 |
| UX-06 | UX-3 |
| UX-C1, UX-C2 | Fora |

| Critério | Onde se demonstra |
| --- | --- |
| R8-01 | P0 e P5 |
| R8-02 | P1 |
| R8-03 | P2 e P3 |
| R8-04 | P2 |
| R8-05 | P1 a P3 |
| R8-06 | P4 e P5 |
| R8-07 | UX-3 e P5 |
| R8-08 | Todos, e de novo na P5 |
| R8-09 | P5 |
| R8-10 | Todos, e de novo na P5 |

## 5. Riscos

| Risco | O que o reduz |
| --- | --- |
| A D-SEP8-07 deixar um trabalho preso sem saída | Protótipo antes da especificação da P2; a saída é critério dela |
| Um leitor de perfil esquecido atender sem resolver o preset | Um só lugar de resolução, e um teste que procura os outros |
| Preset publicado mudar de conteúdo | Lista de digests por versão, conferida em teste, como a das políticas |
| A dispensa de revisão ser lida como menos rigor | A definição diz quando vale; sem prova positiva, vale o caminho estrito |
| Plano satisfeito lido como fim do trabalho | O painel mostra as etapas que faltam ao lado |
| Escopo crescer com o catálogo de software | D-SEP8-13 |
| Cota acabar no meio | Um lote por PR, cada um útil sozinho; documentos já na branch |

## 6. Publicação

A ordem é a da 1.5.0: PR de versão e notas, wheel do commit de merge qualificada, aceite isolado, caso real, e então tag e publicação pelo mantenedor, com o painel junto. As notas dizem: o formato novo de perfil, como voltar, o que muda para uma operação presa, e que um plano da 1.5.0 vence ao atualizar.
