# SAWE 1.2.0: qualificação operacional com uma candidata

**Data:** 28/12/2026. **Destinatário:** mantenedor (decisões, autorizações e merges). **Base:** `main@c3c8ab0`.

**Issues:** [#103](https://github.com/A11yDevs/sawe/issues/103) (V1-05b), [#114](https://github.com/A11yDevs/sawe/issues/114), [#115](https://github.com/A11yDevs/sawe/issues/115), [#117](https://github.com/A11yDevs/sawe/issues/117), [#120](https://github.com/A11yDevs/sawe/issues/120) e [#125](https://github.com/A11yDevs/sawe/issues/125). **Norma:** [SEP-0001, §7.2 e V1-D10](../../architecture/sep/sep-0001-escopo-1.0.0.md#72-v1-05b-posterior).

## 1. O que muda

A 1.2.0 passa por uma **candidata**, a `1.2.0rc1`. Com ela, o mantenedor faz dois pilotos no trabalho normal do Acessilia Toolbox:

- **Piloto A**, da SEP-0004: um parecer técnico real e o papel que coordena;
- **Piloto B**, a V1-05b: o ciclo guiado, quando um parecer arquitetural bloquear uma PR por um motivo legítimo.

A #103 só fecha com a evidência do piloto B. Se a ocasião não surgir na janela do §6, ela continua aberta, e a decisão volta ao mantenedor.

## 2. Decisões

Propostas. O merge desta PR as ratifica.

| ID | Decisão | Por quê |
| --- | --- | --- |
| **D-120-13** | Os dois pilotos usam a mesma candidata, o mesmo perfil e o mesmo journal. Cada um mantém os seus critérios e o seu registro | Uma preparação só. Um resultado não substitui o outro |
| **D-120-14** | O piloto A não espera o B. Se a PR do piloto A receber um bloqueio arquitetural legítimo, o B continua nela | O A depende só de uma PR; o B, de um achado que ninguém agenda |
| **D-120-15** | A candidata é a `1.2.0rc1`, com as regras do §3 | O journal e a wheel dizem o que foi testado. Hoje a `main` se identifica como `1.1.0` |
| **D-120-16** | As PRs entram por necessidade do projeto, na ordem dele. A chance de haver um bloqueio nunca é critério | Escolher pelo bloqueio induziria o resultado |
| **D-120-17** | A janela vai até 12 PRs elegíveis com parecer arquitetural ou 30 dias desde a ativação da candidata, o que vier primeiro | §6 |
| **D-120-18** | No fim da janela sem ocasião, nada é decidido por omissão: a #103 fica aberta, a versão final não sai, e o mantenedor escolhe | Pedido do mantenedor |

## 3. A candidata

**Conteúdo da PR:** versão, notas, registro das decisões e testes. O código em `src/` é o de `main`. Ela traz também um teste do passo guiado com um conjunto de permissões, combinação que nenhum teste cobre hoje (§5). O teste de versão pede notas e caminho de volta com o nome exato da versão; a PR os escreve para a candidata.

**Regras**, adaptadas das D-RC da 1.0.0:

1. A wheel é construída uma vez, do commit do merge, com `docs/specs/release/build_wheel.sh`. Ela é qualificada e identificada pelo SHA-256, e é o arquivo instalado nos pilotos.
2. A tag anotada `v1.2.0rc1` é do mantenedor, depois da qualificação. Não há GitHub Release, e a última versão publicada continua a `1.1.0`.
3. Durante os pilotos, `src/`, `examples/` e `pyproject.toml` não mudam em `main`, exceto por correção do que eles mostrarem.
4. Uma correção no pacote gera a `rc2`, qualificada de novo.
5. A versão final só muda versão, documentação e testes de documentação sobre a última candidata, e `same_code.py` prova que os pacotes são idênticos.

**O que se repete numa candidata nova:**

| Piloto | Regra |
| --- | --- |
| A | Repete-se a parte que passa pelo código alterado |
| B, em andamento | As três operações são da mesma candidata. O ciclo começa só depois da correção ou termina na candidata em que começou |
| B, já concluído | O mantenedor decide, com a diferença entre as wheels à vista, se a evidência ainda vale. O registro e as notas dizem em que candidata o ciclo rodou |

**Ativação:** ambiente próprio, novos despachos suspensos e cópia do journal feita com `.backup` do SQLite. Depois dela, a `1.1.0` não é usada no mesmo journal até o fim. É o journal de uso diário, porque nele pode estar a operação que o Orca recusou no piloto da 1.1.0, um caso real para a #114.

## 4. Os dois pilotos numa PR

| # | Passo | Piloto | Quem autoriza ou decide |
| --- | --- | --- | --- |
| 1 | Papel que coordena, com `piloto-e3b.py`, em worktree própria | A | "yes" a cada efeito |
| 2 | Parecer técnico, com `piloto-parecer.py`: recusas, `track`, espera de 1 h e publicação com outra autorização | A | `AUTHORIZE` no despacho e na publicação |
| 3 | Parecer arquitetural do fluxo normal, com veredito livre | Porta para o B | Uma autorização |
| 4 | Sem bloqueio: a PR segue para o merge e conta na janela | — | Mantenedor |
| 5 | Com bloqueio legítimo e corrigível: a recusa proposital, sem tentativa gravada | B | — |
| 6 | `request_correction`, guiado, e `operation track` | B | Confirmação e autorização exata |
| 7 | Plano recalculado e `request_reassessment`, guiado, no HEAD novo | B | Confirmação e autorização |
| 8 | Publicação da reavaliação, `operation track` e plano recalculado | B | Autorização própria |
| 9 | Decisão de merge | B | Mantenedor |

Depois do piloto A, as PRs seguintes só precisam dos passos 3 a 9, com o parecer técnico normal antes.

**O que um piloto não pode dar ao outro:**

- As recusas do piloto A (modelo não listado, terminal fora do Run) não valem como a recusa do critério 5 da V1-05b, que é de autorização ou de proposta.
- O parecer técnico do piloto A não é uma das três operações do B.
- Um bloqueio só do parecer técnico não abre o piloto B. A SEP-0001 pede o do parecer arquitetural.

**Cuidados da combinação:**

- **O HEAD não muda durante o passo 2.** A correção só começa depois de o parecer técnico sair.
- **`next` muda a proposta.** Ele atualiza o journal, e uma proposta já mostrada deixa de valer (D-G2-9). O `piloto-e3b.py` grava um `next`: ele roda antes do passo 5 ou depois do 8.
- **Um só escritor.** Enquanto a correção guiada roda, nenhum outro agente ou pessoa envia commits ao branch.
- **Permissões por worktree.** As do revisor, as do papel e as do desenvolvedor ficam em worktrees diferentes e saem no fim. A autorização da correção precisa citar o conjunto de permissões, que a proposta não mostra.

## 5. O que foi conferido

| Pergunta | Resultado | Como |
| --- | --- | --- |
| O passo guiado aceita um conjunto de permissões no perfil? | Sim. A correção é despachada, e a operação guarda o conjunto e o fundamento do passo. Sem o conjunto na autorização ou na worktree, nada inicia nem é gravado | Protótipo descartável, em `c3c8ab0`, com Orca e GitHub simulados |
| `next` entre a proposta e a confirmação a invalida? | Sim | `test_g2_22`, já em `main` |
| Há PRs suficientes no Toolbox? | Sim. O que falta são pareceres arquiteturais: nas PRs abertas depois da 341, de 23/12, não achei nenhum publicado como review no formato ACP | Leitura da API do GitHub em 28/12/2026 |
| Com que frequência o primeiro parecer arquitetural bloqueia? | 6 de 40 PRs, ou 15%: 278, 309, 310, 311, 312 e 332 | As 200 PRs mais recentes do Toolbox. A 341, reprodução histórica, ficou fora |

**Não provado:** a combinação nunca rodou em Orca, OpenCode ou GitHub reais.

## 6. A janela

Se a frequência de 15% se mantiver, e cada PR for independente, a chance de pelo menos uma ocasião é:

| PRs com parecer arquitetural | Chance |
| --- | --- |
| 6 | 62% |
| 12 | 86% |
| 18 | 95% |

É uma estimativa sobre poucos casos, e não uma meta de bloqueios. A janela proposta é de 12 PRs ou 30 dias. Com 6 PRs, o Arquiteto relata o andamento na #103.

**No fim da janela, sem ocasião,** o Arquiteto traz ao mantenedor quantas PRs passaram, o que os pareceres disseram e as opções: prorrogar, lançar a 1.2.0 com a #103 aberta e o limite nas notas, ou outra. A #103 continua aberta em qualquer delas até haver evidência.

## 7. As PRs do Toolbox

**Uma PR é elegível se:** resolve uma necessidade real do projeto; pediria parecer arquitetural mesmo sem o piloto; o branch é do repositório e o autor concorda com a correção por um worker; e ninguém mais envia commits a ele durante o ciclo.

**Abertas em 28/12/2026:**

| PR | Situação | Uso proposto |
| --- | --- | --- |
| [392](https://github.com/A11yDevs/acessilia-toolbox/pull/392), fechamento da BHS e troca de staging | Do mantenedor, sem parecer, para `release/0.3.0` | Primeira candidata aos dois pilotos, se o mantenedor a quiser revisar assim e a CI passar. O perfil precisa aceitar essa base |
| [334](https://github.com/A11yDevs/acessilia-toolbox/pull/334), blocos duplicados no resgate | De um colaborador, em fork, com conflito e revisão humana em andamento | Não usar. A correção escreveria no branch de outra pessoa |
| [144](https://github.com/A11yDevs/acessilia-toolbox/pull/144), atualização do Dependabot | Mudança de uma dependência | Não usar |

**Issues que podem dar as próximas PRs.** A ordem é uma sugestão pela urgência e pela dependência; quem a decide é o mantenedor.

| Issue | Por que é trabalho legítimo |
| --- | --- |
| [359](https://github.com/A11yDevs/acessilia-toolbox/issues/359) | Fórmulas válidas saem como texto no PDF/UA. Urgência média, acessibilidade |
| [353](https://github.com/A11yDevs/acessilia-toolbox/issues/353) | Três defeitos no atualizador de staging. Depois da PR 392, que mexe no mesmo script |
| [372](https://github.com/A11yDevs/acessilia-toolbox/issues/372) | Conferir se o Core em uso aceita a versão do Toolbox antes de atualizar |
| [356](https://github.com/A11yDevs/acessilia-toolbox/issues/356) | Exportações grandes à espera ocupam as vagas da API |
| [349](https://github.com/A11yDevs/acessilia-toolbox/issues/349) | A verificação de evidência guardada depende da versão instalada do Docstruct |
| [355](https://github.com/A11yDevs/acessilia-toolbox/issues/355) | O esquema publicado não mostra o limite de três listas |

Ficam fora a [330](https://github.com/A11yDevs/acessilia-toolbox/issues/330), já tratada na PR 334, e as que esperam decisão, como a [271](https://github.com/A11yDevs/acessilia-toolbox/issues/271) e a [384](https://github.com/A11yDevs/acessilia-toolbox/issues/384).

## 8. Sem indução

- Nenhum defeito é introduzido, e nenhum defeito conhecido é deixado na PR para o parecer achar.
- A tarefa do revisor é a de sempre. Ela não cita o piloto, a #103, a janela nem o interesse em um bloqueio, e não sugere achados.
- Um parecer não é refeito, nem o modelo trocado, para mudar o veredito. Uma PR não é dividida para contar mais vezes.
- Um achado que o mantenedor considere errado é contestado pelo fluxo normal. Ele não serve ao piloto B.
- O registro diz quantas PRs passaram pela janela, e não só a que bloqueou.

## 9. Critérios

**Piloto A, qualificado quando:**

| ID | Exigido |
| --- | --- |
| PQ-1 | A wheel instalada é a da candidata qualificada, com commit e SHA-256 no registro |
| PQ-2 | A PR é elegível, e o revisor técnico usa o OpenCode |
| PQ-3 | O papel que coordena consulta e registra sem perguntas; os comandos proibidos são negados; a sessão distingue o agente esperado de outro |
| PQ-4 | O parecer é publicado uma vez, depois do `track` e com uma segunda autorização, porque a primeira venceu. O modelo não listado e o terminal fora do Run são recusados sem operação nova |
| PQ-5 | Nenhum `DIFFERENT` fica sem correção ou explicação aceita. `NO PROOF` só é aceito na #114, em `run-list`, `run-show` e `inbox`, ou por decisão registrada |
| PQ-6 | Os relatórios estão na #120 e na #125, sem caminhos, contas ou tokens |

**Piloto B:** os oito critérios da [SEP-0001, §7.2](../../architecture/sep/sep-0001-escopo-1.0.0.md#72-v1-05b-posterior), com o registro na #103.

**Versão final:** os dois pilotos qualificados, ou a decisão do §6; o §3, item 5; a CI e o Compatibility verdes no commit do merge; e o destino de cada item registrado na #125. Se a #114 não tiver um caso real, o mantenedor decide se aceita os testes simulados.

## 10. Sequência

| # | Passo | Quem |
| --- | --- | --- |
| 1 | Merge desta PR | Mantenedor |
| 2 | PR da `1.2.0rc1` e roteiro do piloto B, `piloto-guiado.py`, nos moldes dos outros dois | Arquiteto |
| 3 | Merge, qualificação da wheel e tag | Mantenedor, com a qualificação do Arquiteto |
| 4 | Ativação e escolha da primeira PR | Mantenedor |
| 5 | Piloto A. A janela começa na ativação | Mantenedor |
| 6 | Pareceres arquiteturais nas PRs elegíveis, até a ocasião do piloto B ou o fim da janela | Mantenedor |
| 7 | Correções, se houver, com candidata nova | Arquiteto |
| 8 | PR da 1.2.0, qualificação, tag e release | Arquiteto prepara; mantenedor publica |

## 11. Fora de escopo

Despacho autônomo, merge automático, mais de um passo guiado por vez, `A11yDevs/acessilia` como alvo do piloto e mudança nos critérios da SEP-0004.
