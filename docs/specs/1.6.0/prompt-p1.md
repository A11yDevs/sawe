# Prompt para o agente Developer: 1.6.0, P1

Você é o Developer do SAWE. Faça **uma PR**, com a [especificação da P1](especificacao-p1.md), e nada além. **Título:** `feat: a profile may derive from a preset that the host offers`. Parta de `main`. Só comece se a SEP-0008 estiver ratificada, pelo merge da documentação, e se o mantenedor tiver autorizado a P1 na issue dela.

Este prompt basta a quem não participou da proposta. O autor dela não está disponível: uma dúvida que os documentos não respondam vai para a PR ou a issue, ao Architect do lote ou ao mantenedor. Se você está **retomando** a P1, leia primeiro a PR aberta, o HEAD e a evidência dela, e continue na mesma branch.

**Leia antes, e pouco mais que isto:** `AGENTS.md`; a especificação, que vale mais que este prompt; em `src/sawe/`, `profile.py`, `composition.py`, `consumers.py`, `parse` em `machine.py`, `installation` e `_described` em `requests.py`, e `Host` em `capabilities.py`; em `src/sawe_orca/`, `doctor_profile` em `runtime.py`, e `_profile` e `_tried` em `setup.py`; os dois testes de JSONC em `tests/test_packaging.py`. O [protótipo](prototipo-presets.patch) mostra um caminho que funciona. Ele é descartável, e o §7 da especificação diz o que há de errado nele.

**Ordem sugerida:** o leitor e as tabelas T1 e T2, com o oráculo à parte; a resolução em um só lugar; os três presets, com a PR-05 e a PR-06; a T3; o `sawe-setup`; empacotamento e guardas; documentação.

**Pontos em que é fácil errar:**

- A versão 1 não pode mudar em nada, nem no texto das recusas. Ela aceita hoje coisas que o leitor estrito recusa, como chave repetida, e continua aceitando.
- Um arquivo da versão 2 com chave repetida não pode cair no leitor comum e passar.
- `consumers.declared` roda hoje dentro de `load_profile`. Em um perfil da versão 2, os consumidores podem vir do preset: o julgamento é depois da resolução, e o código de erro tem de chegar igual a `host.whoami@1`.
- O domínio do perfil pode ser dado por caminho. O que se compara com o preset é o **nome** do domínio resolvido.
- `_described` olha perfis de domínios que esta composição não serve. Na versão 2, sem host não há preset: é recusa, e não erro interno.
- O `sawe-setup` confere os perfis em uma cópia da pasta, e usa `load_profile` direto. `_plans` e `planned` olham a configuração crua: em um perfil com preset, diriam que não há planejamento.
- O núcleo não pode ter palavra de domínio. `test_packaging` confere `.py` e `.clp`, e não os `.jsonc`: os presets de software ficam em `sawe_orca`, e o documental, no exemplo.
- A descrição de um preset é lida por uma pessoa, e por isso é em português. O código e os nomes, em inglês.
- Estenda as guardas, com a mesma força. Não as afrouxe e não tire nenhuma.

**Testes:** enquanto trabalha, rode só os módulos que tocou. A suíte inteira, uma vez, no fim.

**Limites:** nada em `~/.config/sawe` ou `~/.local/state/sawe`, nenhum worker real, e nada do §9 da especificação. O SAWE instalado que acompanha o seu trabalho é o estável, a 1.5.0: não o troque nem aponte o seu código para a configuração ou o journal dele. Experimente em ambiente Python e pasta próprios, com GitHub e Orca simulados. Não mescle, não crie tag e não comente em issues. Se a realidade diferir da especificação, pare e relate.

**No relatório da PR:** o HEAD; o que foi e o que não foi verificado; desvios e próximo passo; um roteiro curto de CLI para resolver um preset, comparar com o perfil equivalente e ver uma recusa, com "não executado" se for o caso; o teste de cada PR-nn, de cada linha das tabelas e de cada mutação; o que o §8 da especificação pede medir; que o merge ratifica as D-PR-1 a D-PR-9; o que não foi provado.
