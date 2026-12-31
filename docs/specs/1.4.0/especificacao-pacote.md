# E2-e: o pacote e a configuração inicial

**Estado:** pedido pelo mantenedor em 31/12/2026, depois de achar a instalação complexa demais no aceite do painel. As decisões D-IN foram ratificadas pelo mantenedor em 31/12/2026, no merge da [#198](https://github.com/A11yDevs/sawe/pull/198). **Base:** `main@6808261`.

## 1. O problema

Quem instala a 1.4.0 precisa escolher um Python de 3.11 a 3.14, criar um ambiente virtual, instalar o OPA e o `gh`, informar caminhos ao painel e escrever domínio, política e perfil à mão. **O pacote nem traz a definição do domínio e a política:** elas só estavam nos testes. Quem vem da 1.3.0 ainda converte cada arquivo.

## 2. Decisões

| ID | Decisão |
| --- | --- |
| D-IN-1 | **Um instalador próprio, `install.sh`, e não o Homebrew.** Um comando traz o Python 3.13 e, se faltar, o OPA, já compilados, para Mac Intel, Mac Apple e Linux. Ele não pede `sudo`, não atualiza nada que já exista e põe a `sawe` em `/opt/homebrew/bin` ou `/usr/local/bin`, onde o painel já procura: nenhuma preferência a preencher e nenhuma mudança no plugin. **O Homebrew foi a primeira escolha, e foi abandonado:** ele não publica mais pacotes prontos para Mac Intel, que é o do mantenedor, e deixa de rodar nele [em ou depois de setembro de 2027](https://docs.brew.sh/Support-Tiers). Lá, instalar compilaria o OPA, e podia atualizar o que a pessoa já usa |
| D-IN-2 | **Tudo em uma pasta,** `~/.local/share/sawe-engine`, e só links fora dela. Uma versão nova é montada ao lado e provada antes de os links mudarem; se falhar, a anterior continua. Se a pasta dos comandos mudar, os links antigos saem. `--uninstall` tira a pasta e os links, e não toca na configuração nem no journal. Um arquivo que não é do instalador nunca é trocado |
| D-IN-3 | **O que vem de fora é conferido por SHA-256:** o `uv`, que só monta o ambiente, o OPA, as dependências de Python (`src/sawe_orca/requirements.txt`, que vai na wheel desde a [candidata](candidata.md)), só já compiladas, e o `setuptools`, que só constrói o SAWE e sai em seguida (`packaging/build.txt`). O Python é o que o `uv` publica, conferido por ele. O SAWE é a wheel da release, conferida do mesmo modo. Só com `SAWE_REF` ou `SAWE_SOURCE` ele vem sem hash e é construído ali |
| D-IN-4 | **O domínio de software e a política vão na wheel** (`sawe_orca/domains`), com um perfil inicial sem nada de um projeto. São iguais, byte a byte, aos que a suíte qualifica. A `sawe` não os lê de lá: quem vale é a cópia na pasta de configuração, que a pessoa pode mudar |
| D-IN-5 | **`sawe-setup` é um programa à parte**, e não uma capacidade: ele escreve o que cada consumidor pode pedir. Emenda o §4 da SEP-0006 |
| D-IN-6 | **A conversão só acontece a pedido,** depois de mostrar o que muda e de uma cópia da pasta inteira. Um journal que não se lê a impede, e uma pendência antiga também, salvo a D-IN-10. A `sawe` continua recusando o formato antigo |
| D-IN-7 | **Tudo ou nada.** O resultado é lido antes em uma cópia, como a `sawe` o leria. Um arquivo que ainda seria recusado é dito pelo nome, e nada é escrito |
| D-IN-8 | **Um aceite do painel, com o pacote.** O roteiro do §7 da [especificação do painel](especificacao-painel.md) é feito com o pacote da candidata, e serve à E2-d e à E3. Se a wheel, o plugin ou o Orca mudar depois, a combinação nova é conferida, como já era |
| D-IN-9 | **O que o validador de ACP pede vem no pacote.** Ele roda com o Python da `sawe`, se o perfil não disser outro, e precisa do `jsonschema`. No aceite, sem ele, nenhum parecer foi julgado, e `host.doctor@1` dizia que tudo funcionava. Em outra instalação, instala-se o `jsonschema` no ambiente da `sawe`, ou o perfil diz outro Python em `acp_validator_python`. A `sawe` mesma não precisa dele. **`host.doctor@1` passa a rodar o validador de cada perfil**, com um envelope vazio, e acusa o que não roda, como `profile:NOME:acp-validator`. Um consumidor só faz rodar o do seu perfil, e só vê esse; o `sawe-setup` confere todos |
| D-IN-10 | **Uma pendência antiga que não se consegue encerrar pode ficar aberta,** se a pessoa disser isso dela. Na 1.3.0 há casos sem saída: a tentativa que o Orca não sabe mais dizer se terminou, por exemplo. O `sawe-setup` lista cada uma, e pede a palavra `MANTER`, ou `--keep-pending` com o ID de todas; `--yes` não basta. O journal é o mesmo e não é escrito: nada é encerrado nem reclassificado, e cada operação continua segurando o próprio trabalho. Os trabalhos delas ficam fora da 1.4.0 até serem reconciliados (AJ-01). Só vale para `uncertain` e `worker_completed`, com o trabalho e o recurso conhecidos; o que ainda pode estar em andamento, ou cuja abrangência não se conhece, impede a conversão (AJ-03) |

## 3. Requisitos

| ID | Requisito |
| --- | --- |
| IN-01 | Em uma instalação nova, o repositório é a única resposta, e o diagnóstico aceita o que foi escrito |
| IN-02 | Domínio e política da wheel são os dos testes; o perfil inicial é o de `integration/profiles`, sem `variants` |
| IN-03 | Os perfis de antes viram os de agora. O que não é da execução retirada fica, como `acp_validator` e `integration_branches`. A cópia tem tudo o que havia |
| IN-04 | Rodar de novo não muda nada |
| IN-05 | Sem confirmação nada é escrito; `--dry-run` só mostra |
| IN-06 | Com journal ilegível, ou pendência antiga que a pessoa não disse que fica aberta, nada é convertido. O journal nunca é escrito |
| IN-07 | Um perfil de software, mudado ou não, ou um domínio que ainda seria recusado para tudo, e é dito pelo nome. Um domínio de software de antes sai mesmo sem perfil |
| IN-08 | Política mudada pela pessoa, perfil já em dia e perfil de outro domínio ficam como estão; um arquivo que é link continua link |
| IN-09 | O instalador instala, atualiza e se retira, no Linux (workflow `Installer`) e em um Mac (à mão). O que já existe com o mesmo nome o faz parar antes de baixar algo |
| IN-10 | `host.doctor@1` acusa o validador que não roda, só ao perfil dele, e não confunde um envelope recusado com um validador que falta |
| IN-11 | Só a palavra ou o ID de cada pendência a deixa aberta, e ela continua pendente, igual, depois da conversão. `intended`, `submitted` e trabalho ou recurso desconhecido não podem ficar. Só é perguntado de uma conversão que pode ser feita |

IN-01 a IN-08, IN-10 e IN-11 estão em `tests/test_setup.py`; o que o IN-09 tem sem rede, em `tests/test_install.py`.

## 4. O que não resolve

- Entrar no `gh` e aprovar o plugin no Orca continuam com a pessoa.
- As pendências da 1.3.0 são resolvidas com a 1.3.0 ([plano, §6](plano.md#6-o-corte-na-sua-máquina)). A que ficar aberta pela D-IN-10 pode não ter como ser encerrada depois: nada na 1.4.0 abandona uma operação.
- O perfil inicial não tem `variants`, `acp_validator` nem `integration_branches`: são de cada projeto.

## 5. Na release

Desde a release, `install.sh` baixa a wheel publicada e confere o SHA-256 dela. `SAWE_REF` e `SAWE_SOURCE` continuam, para quem desenvolve e para a CI, e são os únicos que usam o `setuptools`. Para outra wheel, `SAWE_WHEEL` e `SAWE_WHEEL_SHA256` dizem qual ([candidata.md](candidata.md)).

## 6. Fora

PyPI, que não aceita a dependência do CTK por endereço; instalador `.pkg`; Homebrew, que pode voltar para Mac Apple se alguém pedir; instalar o `gh`, que o instalador só acusa; escolher o perfil em uma lista no painel, que muda o plugin e pede novo aceite.
