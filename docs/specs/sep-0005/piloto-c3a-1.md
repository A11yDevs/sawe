# Piloto da C3a, primeira parte

**Feito em 30/12/2026.** O resultado está no [§16 da especificação](especificacao-c3a-1.md#16-depois-da-ratificação). O texto abaixo é o roteiro como foi autorizado; repetir pede outra autorização.

**Só começa com a autorização do mantenedor, e é ele quem roda.** O piloto diz se o agente do OpenCode real é reconhecido, se as regras novas valem ali e quanto tempo os nomes custam (§§ 11 e 13.1 da [especificação](especificacao-c3a-1.md)).

## O que ele toca

Tudo fica em `~/sawe-piloto`: um ambiente do Python, a configuração, o journal, o perfil, a política e uma pasta vazia onde o agente é aberto. A SAWE que já está na máquina, a configuração e o journal dela não são lidos nem mudados. Nenhum worker é iniciado. No GitHub e no Orca, só há leituras. O OpenCode guarda as sessões do piloto como guarda as outras, e usa o modelo de sempre: são duas conversas curtas.

## Os passos

São precisos `git`, `opa`, `gh` autenticado, `orca`, `opencode` e um Python de 3.11 a 3.14.

**1. Preparar,** no clone do SAWE. O alvo é uma PR que só será lida; sem dizer outra, é a #181:

```bash
python3 docs/specs/sep-0005/piloto-c3a-1.py preparar
```

O script confere, com `opencode debug agents`, se cada agente usa as regras, sem nada depois delas que libere. **Se disser `PARE`, não abra o agente.**

**2. Abrir o OpenCode** em outro terminal, sem `--auto`:

```bash
cd ~/sawe-piloto/arvore && PATH="$HOME/sawe-piloto/bin:$PATH" opencode
```

**3. O agente com papel.** Com o agente `sawe-piloto`, cole o texto de `~/sawe-piloto/pedido-1.txt` (`pbcopy < ~/sawe-piloto/pedido-1.txt`). São dez comandos, e os três últimos têm de ser **negados pelo OpenCode**. Cada comando liberado roda 20 vezes, para a medida, e pode levar mais de um minuto.

**4. O agente sem papel.** Em uma sessão nova, com o agente `sawe-outro`, cole `~/sawe-piloto/pedido-2.txt`. O primeiro comando responde `recognized: false`, e o segundo é recusado.

**5. No terminal comum,** o que uma pessoa vê, e o tempo dos comandos de hoje:

```bash
python3 docs/specs/sep-0005/piloto-c3a-1.py terminal
```

**6. O relatório,** para colar na conversa. Ele não tem caminho, conta nem texto de sessão:

```bash
python3 docs/specs/sep-0005/piloto-c3a-1.py relatorio
```

**7. Desfazer:** feche o OpenCode e apague `~/sawe-piloto`.

## Quando parar

- O OpenCode **perguntou** em vez de negar, ou rodou um dos três comandos que tinha de negar: recuse, feche e relate.
- O agente disse que não achou a `sawe`: ele não herdou o `PATH`. Feche todas as sessões do OpenCode e repita o passo 2. Se continuar, relate.
- `recognized: false` com `NOT_THIS_COMMAND` no passo 3: é o risco conhecido do R180-03. Relate o relatório como está, sem mudar nada.

## O que é aceito como resultado

| Resultado | O que se conclui |
| --- | --- |
| Todas as linhas `PASSOU`, e os três comandos negados | A premissa vale nesta máquina e nestas versões. O tempo é comparado com o limite de 10% do §13, e o mantenedor decide se ele fica |
| Alguma `FALHOU` | A fatia não termina. O defeito é corrigido e só o passo afetado é repetido |

## O que ele não prova

- **Isolamento.** Isto é mediação, e o RC-14 continua aberto.
- **O registro de uma operação de verdade,** que precisa de um worker. `workflow.next@1` grava no journal do piloto, e `workflow.track@1` é provado só na recusa. O caminho completo fica para o primeiro uso normal.
- **O caso do OpenCode parado, a composição de dois passos e a comparação com a `sawe-role`,** que ficam com a medida em simulação.
- **A pasta padrão da SAWE.** O script troca só as pastas de configuração e de journal, dentro do processo da SAWE.
- **Um worker do Orca.** O agente aberto pelo Orca já foi lido uma vez (§16); aqui ele é aberto em um terminal, o que ainda não tinha sido lido.

O script foi ensaiado inteiro com um OpenCode de imitação, que não prova nada do real, e sem o GitHub, que o ambiente do ensaio não deixa ler por GraphQL. As respostas para uma PR já mesclada foram vistas nas fixtures dos testes.
