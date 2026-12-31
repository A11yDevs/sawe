# E3: a candidata da 1.4.0

**Estado:** etapa autorizada pelo mantenedor em 31/12/2026, sem a publicação, que pede outro sim. As decisões D-CA são propostas, e o merge da PR que traz este texto as ratifica. O que a E3 cumpre está no [plano](plano.md#5-critérios-de-saída) (R6-06 e R6-07).

## 1. Decisões propostas

| ID | Decisão |
| --- | --- |
| D-CA-1 | **A candidata já se chama `1.4.0`, sem `rc`.** A wheel aceita no painel e no caso real é a mesma que sai na release, byte a byte, e o aceite não se repete só por causa do número. Até a tag, quem a distingue é o SHA-256 |
| D-CA-2 | **Se algo que vai na wheel mudar, é outra candidata,** com outro SHA-256. Ela é qualificada de novo, e o que foi aceito é conferido na combinação nova. O README vai na wheel; as notas e os documentos, não |
| D-CA-3 | **A candidata não vai para o GitHub como release.** O arquivo é entregue ao mantenedor, e o `install.sh` o instala com `SAWE_WHEEL` e `SAWE_WHEEL_SHA256`. Sem o hash certo, nada muda na máquina |
| D-CA-4 | **A lista das dependências, com os hashes, vai na wheel.** O SHA-256 da wheel cobre também o que é instalado ao lado dela |
| D-CA-5 | **A tag fica no commit de que a wheel saiu.** As notas recebem o resultado do caso real depois, em outra PR, e é esse texto que vai na página da release |

## 2. Qualificação

Sobre o commit do merge desta PR.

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
| 1. Mesclar esta PR | Mantenedor |
| 2. Qualificar a wheel e registrar o SHA-256 | Arquiteto |
| 3. Instalar a candidata no Mac. A configuração já foi convertida pelo `sawe-setup`, e as pendências antigas continuam abertas (D-IN-10) | Agente, com a autorização do mantenedor |
| 4. Conferir o resto do [corte](plano.md#6-o-corte-na-sua-máquina): regras antigas nos worktrees, autorizações abertas, cópia do journal e a wheel da 1.3.0 guardada | Agente, só lendo; o que mudar algo é perguntado |
| 5. Repetir o [aceite do painel](especificacao-painel.md#7-aceite-no-orca) com a candidata e o journal em uso | Agente no que puder; mantenedor no resto |
| 6. [Caso real](piloto.md), na issue que o mantenedor escolher, fora do alcance das pendências | Coordenador e mantenedor |
| 7. PR com o relato e as notas finais | Arquiteto; mantenedor mescla |
| 8. Autorizar a publicação, com a tag `v1.4.0` no commit da candidata e a wheel qualificada | Mantenedor |
| 9. PR que faz o `install.sh` instalar a wheel publicada, pelo SHA-256, e registra a release; no plugin, o README deixa de dizer que a 1.4.0 não saiu | Arquiteto; mantenedor mescla |

Entre os passos 8 e 9, o `install.sh` ainda instala a `main`.

## 4. Instalar a candidata

```sh
SAWE_WHEEL=/caminho/sawe_engine-1.4.0-py3-none-any.whl SAWE_WHEEL_SHA256=... sh install.sh
```

O instalador guarda no ambiente qual wheel instalou. Para voltar à `main`, basta rodá-lo sem as duas variáveis. O journal e a configuração não mudam.
