# E3: a candidata da 1.4.0

**Estado:** concluída. A etapa e, depois, a publicação foram autorizadas pelo mantenedor em 31/12/2026, e a [1.4.0](https://github.com/A11yDevs/sawe/releases/tag/v1.4.0) saiu nesse dia. As decisões D-CA-1 a D-CA-5 foram ratificadas pelo merge da [#199](https://github.com/A11yDevs/sawe/pull/199). A D-CA-6 e a D-CA-7, pelo merge da [#203](https://github.com/A11yDevs/sawe/pull/203). O que a E3 cumpre está no [plano](plano.md#5-critérios-de-saída) (R6-06 e R6-07).

## 1. Decisões

| ID | Decisão |
| --- | --- |
| D-CA-1 | **A candidata já se chama `1.4.0`, sem `rc`.** A wheel aceita no painel e no caso real é a mesma que sai na release, byte a byte, e o aceite não se repete só por causa do número. Até a tag, quem a distingue é o SHA-256 |
| D-CA-2 | **Se algo que vai na wheel mudar, é outra candidata,** com outro SHA-256. Ela é qualificada de novo, e o que foi aceito é conferido na combinação nova. O README vai na wheel; as notas e os documentos, não |
| D-CA-3 | **A candidata não vai para o GitHub como release.** O arquivo é entregue ao mantenedor, e o `install.sh` o instala com `SAWE_WHEEL` e `SAWE_WHEEL_SHA256`. Sem o hash certo, nada muda na máquina |
| D-CA-4 | **A lista das dependências, com os hashes, vai na wheel.** O SHA-256 da wheel cobre também o que é instalado ao lado dela |
| D-CA-5 | **A tag fica no commit de que a wheel saiu.** As notas recebem o resultado do caso real depois, em outra PR, e é esse texto que vai na página da release |

## 2. Qualificação

Sobre o commit do merge da PR que mudou o pacote por último.

| ID | Checagem | Exigido |
| --- | --- | --- |
| Q1 | `build_wheel.sh` | Dois builds, um SHA-256 |
| Q2 | `wheel_checks.py` com `1.4.0` | 5 de 5 |
| Q3 | `tests/wheel_surface.py`, em um ambiente só com a wheel | Código 0 |
| Q4 | Suíte inteira contra a wheel, sem `src/` no caminho | 0 falhas |
| Q5 | `tests/test_compatibility.py` | 0 falhas |
| Q6 | `install.sh` com `SAWE_WHEEL`, e com um hash errado | Instala; recusa sem mudar nada |
| Q7 | CI, `formal` e Compatibility no commit | Verdes |

## 3. Ordem até a release

| Passo | Quem |
| --- | --- |
| 1. Mesclar a PR da candidata | Mantenedor |
| 2. Qualificar a wheel e registrar o SHA-256 | Arquiteto |
| 3. Instalar a candidata no Mac. A configuração já foi convertida pelo `sawe-setup`, e as pendências antigas continuam abertas (D-IN-10) | Agente, com a autorização do mantenedor |
| 4. Conferir o resto do [corte](plano.md#6-o-corte-na-sua-máquina): regras antigas nos worktrees, autorizações abertas, cópia do journal e a wheel da 1.3.0 guardada | Agente, só lendo; o que mudar algo é perguntado |
| 5. Repetir o [aceite do painel](especificacao-painel.md#7-aceite-no-orca) com a candidata e o journal em uso | Agente no que puder; mantenedor no resto |
| 6. [Caso real](piloto.md), na issue que o mantenedor escolher, fora do alcance das pendências | Coordenador e mantenedor |
| 7. PR com o relato e as notas finais | Arquiteto; mantenedor mescla |
| 8. Autorizar a publicação, com a tag `v1.4.0` no commit da candidata e a wheel qualificada | Mantenedor |
| 9. PR que faz o `install.sh` instalar a wheel publicada, pelo SHA-256, e registra a release; no plugin, o README deixa de dizer que a 1.4.0 não saiu | Arquiteto; mantenedor mescla |

Os passos 1 a 8 estão feitos. O merge da PR que traz esta frase é o passo 9, e desde ele o `install.sh` instala a release.

## 4. Instalar a candidata

```sh
SAWE_WHEEL=/caminho/sawe_engine-1.4.0-py3-none-any.whl SAWE_WHEEL_SHA256=... sh install.sh
```

O instalador guarda no ambiente qual wheel instalou. Sem as duas variáveis, ele instala a release. O journal e a configuração não mudam.

## 5. A segunda candidata

A primeira saiu de `db607e7`, com o SHA-256 `4057bcddb3c2a3b7cfdd4bc31afc645ab0f7bfcc08ffc3284035d5e8c88d169d`. Foi qualificada e passou nos 17 passos do aceite do painel, mas não será publicada: o caso real mostrou um defeito.

**O defeito.** O primeiro despacho falhou, e o segundo entregou. Mesmo assim, a primeira tentativa continuou segurando o trabalho, com `not_current_then`. O segundo worker tinha publicado o relatório, enviado mais um commit e publicado um `correction-report` antes de terminar. O SAWE sabia pelo git qual era o HEAD entregue, mas nenhum relatório esperado falava dele, e a base ficou desconhecida. "Não sei" foi tratado como "não era a revisão atual", e `workflow.next@1` pedia uma pessoa sem necessidade.

| ID | Decisão |
| --- | --- |
| D-CA-6 | **Quando o HEAD entregue é conhecido pelo git e a base não, vale a base que os relatórios que provaram a própria operação declaram, se declaram uma só.** Ela é comparada com a revisão gravada quando a operação foi julgada. Base diferente, HEAD de outra pessoa ou base não declarada continuam sem superar. Nada é gravado de outro jeito, e a operação que já está no journal é solta sem novo `workflow.track@1`. Se a evidência foi contestada ou não foi lida, é isso que a resposta diz, antes de olhar a revisão |
| D-CA-7 | **O aceite do painel não é repetido inteiro com a segunda candidata.** É a exceção à D-CA-2, à D-IN-8 e ao R6-07, só para esta mudança. No Mac, conferem-se três coisas: a instalação, com `host.diagnose@1` e `host.doctor@1`; o que o painel mostra da primeira tentativa, comparado com `workflow.context@1`; e o resto do caso real, que ficou parado à espera dela. Os 17 passos aceitos com a primeira valem para a segunda, porque o plugin é o mesmo e, no pacote, só mudaram a regra acima e a ordem dos motivos. Se mais alguma coisa mudar no pacote, a exceção não vale |

A qualificação do §2 foi repetida inteira.

**A segunda saiu de `0b61578`, com o SHA-256 `92e7dae1dbe0cb4c4e9b96ea36537b121a6dc0706f5bf459eb242db659de1d90`.** É a publicada, com a tag nesse commit.

| ID | Resultado, em 31/12/2026 |
| --- | --- |
| Q1 | Dois builds, um SHA-256; setuptools 84.2.1, Python 3.13.18, Linux |
| Q2 | 5 de 5 |
| Q3 | 18 nomes perguntados, 34 comandos antigos recusados, 0 erros |
| Q4 | 3.912 passaram, 154 pulados, 0 falhas |
| Q5 | 56 passaram |
| Q6 | Instalou; com outro hash, recusou e nada mudou |
| Q7 | Verdes |

No Mac, pela D-CA-7: `host.diagnose@1` e `host.doctor@1` responderam bem nos quatro perfis, a configuração e o journal ficaram iguais, e o painel e `workflow.context@1` mostraram a primeira tentativa como superada. O resto está no [relato do caso real](caso-real.md).
