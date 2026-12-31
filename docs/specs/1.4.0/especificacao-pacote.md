# E2-e: o pacote e a configuração inicial

**Estado:** pedido pelo mantenedor em 31/12/2026, depois de achar a instalação complexa demais no aceite do painel. As decisões D-IN são propostas, e o merge da PR que traz este texto as ratifica. **Base:** `main@6808261`.

## 1. O problema

Quem instala a 1.4.0 precisa escolher um Python de 3.11 a 3.14, criar um ambiente virtual, instalar o OPA e o `gh`, informar caminhos ao painel e escrever domínio, política e perfil à mão. **O pacote nem traz a definição do domínio e a política:** elas só estavam nos testes. Quem vem da 1.3.0 ainda converte cada arquivo.

## 2. Decisões propostas

| ID | Decisão |
| --- | --- |
| D-IN-1 | **Homebrew.** A fórmula traz o Python 3.13, o OPA e o `gh`, e põe a `sawe` onde o painel já procura: nenhuma preferência a preencher e nenhuma mudança no plugin. O `uv` instala em um comando, mas deixa o OPA e o `gh` à parte e põe a `sawe` em `~/.local/bin`, fora das pastas padrão do painel |
| D-IN-2 | **A fórmula fica neste repositório**, em `Formula/`, sem outro repositório a manter. O custo é o endereço no `brew tap`. Um `homebrew-tap` próprio encurta o comando para `brew install A11yDevs/tap/sawe`, e pode vir depois |
| D-IN-3 | **Dependências de Python fixadas por SHA-256, já compiladas.** O fonte do `clipspy` precisa de uma biblioteca em C que o Homebrew não tem |
| D-IN-4 | **O domínio de software e a política vão na wheel** (`sawe_orca/domains`), com um perfil inicial sem nada de um projeto. São iguais, byte a byte, aos que a suíte qualifica. A `sawe` não os lê de lá: quem vale é a cópia na pasta de configuração, que a pessoa pode mudar |
| D-IN-5 | **`sawe-setup` é um programa à parte**, e não uma capacidade: ele escreve o que cada consumidor pode pedir. Emenda o §4 da SEP-0006 |
| D-IN-6 | **A conversão só acontece a pedido,** depois de mostrar o que muda e de uma cópia da pasta inteira. Uma pendência antiga no journal, ou um journal que não se lê, a impede. A `sawe` continua recusando o formato antigo |
| D-IN-7 | **Tudo ou nada.** O resultado é lido antes em uma cópia, como a `sawe` o leria. Um arquivo que ainda seria recusado é dito pelo nome, e nada é escrito |
| D-IN-8 | **Um aceite do painel, com o pacote.** O roteiro do §7 da [especificação do painel](especificacao-painel.md) é feito com o pacote da candidata, e serve à E2-d e à E3. Se a wheel, o plugin ou o Orca mudar depois, a combinação nova é conferida, como já era |
| D-IN-9 | **O que o validador de ACP pede vem na fórmula.** Ele roda com o Python da `sawe`, se o perfil não disser outro, e precisa do `jsonschema`. No aceite, sem ele, nenhum parecer foi julgado, e `host.doctor@1` dizia que tudo funcionava. Fora do Homebrew, instala-se o `jsonschema` no ambiente da `sawe`, ou o perfil diz outro Python em `acp_validator_python`. A `sawe` mesma não precisa dele. **`host.doctor@1` passa a rodar o validador de cada perfil**, com um envelope vazio, e acusa o que não roda, como `profile:NOME:acp-validator`. Um consumidor só vê o do seu perfil |

## 3. Requisitos

| ID | Requisito |
| --- | --- |
| IN-01 | Em uma instalação nova, o repositório é a única resposta, e o diagnóstico aceita o que foi escrito |
| IN-02 | Domínio e política da wheel são os dos testes; o perfil inicial é o de `integration/profiles`, sem `variants` |
| IN-03 | Os perfis de antes viram os de agora. O que não é da execução retirada fica, como `acp_validator` e `integration_branches`. A cópia tem tudo o que havia |
| IN-04 | Rodar de novo não muda nada |
| IN-05 | Sem confirmação nada é escrito; `--dry-run` só mostra |
| IN-06 | Com pendência antiga, ou journal ilegível, nada é convertido. O journal nunca é escrito |
| IN-07 | Um perfil que ainda seria recusado para tudo, e é dito pelo nome |
| IN-08 | Política mudada pela pessoa, perfil já em dia e perfil de outro domínio ficam como estão; um arquivo que é link continua link |
| IN-09 | A fórmula instala, e o teste dela passa, no Linux (workflow `Formula`) e em um Mac (à mão) |
| IN-10 | `host.doctor@1` acusa o validador que não roda, só ao perfil dele, e não confunde um envelope recusado com um validador que falta |

IN-01 a IN-08 e IN-10 estão em `tests/test_setup.py`.

## 4. O que não resolve

- Entrar no `gh` e aprovar o plugin no Orca continuam com a pessoa.
- As pendências da 1.3.0 são resolvidas com a 1.3.0 ([plano, §6](plano.md#6-o-corte-na-sua-máquina)).
- O perfil inicial não tem `variants`, `acp_validator` nem `integration_branches`: são de cada projeto.

## 5. Na release

A fórmula aponta para um commit até a E3. Na release, `url` passa a ser a wheel qualificada, com o SHA-256 dela, `version` passa a `1.4.0`, e o recurso `setuptools` sai. Para a candidata, o mesmo, com a wheel dela.

## 6. Fora

PyPI, que não aceita a dependência do CTK por endereço; instalador `.pkg`; escolher o perfil em uma lista no painel, que muda o plugin e pede novo aceite.
