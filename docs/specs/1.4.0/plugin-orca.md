# Painel do Orca: prova da API e recorte

**Estado:** prova **aprovada com ressalva** em 30/12/2026, na máquina do mantenedor (Orca 1.4.326, API 1.10). O painel é viável. Desde 31/12/2026 ele é obrigatório na 1.4.0, e a [especificação da E2](especificacao-painel.md) o detalha e vale mais que o §3 daqui. Ele só começa com a autorização do mantenedor e a criação do repositório (D-SEP6-07).

## 1. O que a documentação diz

Lida no repositório público do Orca, nas tags v1.4.322, v1.4.326 e v1.4.328. A visão geral no site oficial não pôde ser aberta daqui.

| Necessidade | API | Limite |
| --- | --- | --- |
| Painel lateral | `contributes.panels` | O painel html é fechado quando fica escondido e recomeça ao voltar |
| Chamar a `sawe` | `plugin.request` até um worker Node, que inicia um processo | Exige `trusted-worker`: o worker roda com os privilégios da sua conta. **Não é isolamento**, e o Orca pede aprovação de acesso total |
| Saber o workspace em foco | `workspace.readContext` e `workspace.list` | O foco traz id e branch; o caminho e a máquina vêm da lista |
| Preferência local | `settings` e `storage` do plugin | — |
| Workspace remoto (SSH, WSL) | O worker roda sempre no desktop | Para um workspace remoto, o painel consulta o SAWE do desktop, e precisa dizer isso |

A prova abaixo confirmou os três primeiros na versão instalada. Preferências do plugin e workspace remoto não foram testados.

## 2. A prova

[`poc-orca.py`](poc-orca.py) monta um plugin descartável em uma pasta temporária, pede a sua confirmação duas vezes, testa e o descarrega. Ele não registra, não despacha, não usa rede e não abre perfil nem journal. No macOS, com o Orca aberto em um workspace e a partir da raiz de um clone do SAWE:

```sh
python3 docs/specs/1.4.0/poc-orca.py            # só mostra o plugin
python3 docs/specs/1.4.0/poc-orca.py --testar   # pergunta, testa e descarrega
```

Leia o relatório antes de colá-lo: ele só tem sim e não, contagens, códigos e versões. 
### Resultado

| O que se testou | Resultado |
| --- | --- |
| Manifesto, aprovação, carga e retirada | Sim. O Orca disse que o worker roda com o acesso da conta da pessoa: é a limitação esperada, e não um isolamento |
| Workspace em foco, achado na lista, com caminho | Sim; os 15 workspaces têm caminho. Nenhum em outra máquina, logo o caso remoto **não foi testado** |
| Resposta e erro tipados, programa ausente, demora cortada | Sim, os quatro, no worker e no painel |
| Painel aberto pela CLI e atualizado a pedido | Sim |
| `sawe` chamada pelo worker | **Não encontrada.** O worker não achou o programa no `PATH` dele. Ela também não está no `PATH` do terminal do mantenedor: a falta não é do Orca. Pode estar só em um ambiente virtual. A chamada real continua sem prova |
| Leitura no tema escuro | **Falhou.** O texto não aparecia; só foi lido ao ser selecionado. O defeito é do painel de teste, que não usava as cores do Orca |

Duas exigências novas para o painel:

- **P-1.** O caminho da `sawe` é uma preferência do plugin. Sem ele, ou se o programa não for achado, o painel diz isso e como resolver, e nunca mostra um estado vazio. O primeiro passo da E2 é provar, pelo worker e com a `sawe` instalada, `host.whoami@1` com o consumidor `panel` reconhecido e uma `workflow.context@1` real, conferindo o resultado e os erros tipados, e não só que o processo iniciou.
- **P-2.** As cores vêm das variáveis do Orca (`--orca-foreground`, `--orca-background` e as outras) e acompanham a troca de tema. Texto e foco legíveis no claro e no escuro, com contraste de pelo menos 4,5:1; nenhum estado dito só pela cor.

O script já usa as cores do Orca desde então, e essa correção não foi vista em um Orca.

### O que cada resultado pede

| Resultado | O que fazer |
| --- | --- |
| Carregou, a resposta e o erro tipados chegaram, o painel os mostrou e o plugin saiu | Aprovada. Você cria o repositório, com o nome sugerido `A11yDevs/sawe-orca-plugin` |
| `sawe pelo worker` diz que o programa falta | Aprovada com ressalva: o caminho da `sawe` vira uma preferência do plugin |
| Não carregou, ou o painel não recebeu a resposta | Reprovada: registro a versão e a limitação no roadmap. *Superado em 31/12/2026: previa a 1.4.0 só com a CLI e a skill. Sem o painel, a release espera (D-PN-1)* |

## 3. O painel, se aprovada

Só lê. Versão própria, sem código do SAWE dentro e sem que o SAWE dependa dele.

| Mostra | De onde vem |
| --- | --- |
| Projeto, perfil e unidade deste workspace | Preferência local; associar não dá autoridade |
| Estado, próxima ação, impedimentos, achados e lacunas | `workflow.context@1`, com `compact` |
| Operações e o que foi observado de cada uma | `workflow.context@1` e `workflow.operation@1` |
| Quando foi lido, e se está velho, indisponível ou com erro | Hora da leitura, `sources`, `status` e códigos da resposta |

- Consumidor `panel`, sem nenhum registro na lista. Nunca chama `workflow.next@1` nem passa `--mode execute`.
- Argumentos em lista, sem shell. Nenhuma leitura do SQLite. Nenhuma regra do processo em TypeScript: o que falta na resposta aparece como desconhecido.
- Atualiza quando a pessoa pede ou quando o painel abre com a leitura velha. No domínio de software, cada consulta pergunta ao GitHub, ao Orca e ao validador; por isso não há atualização contínua.
- Desligado, nada muda no trabalho.

**Aceite:** P-1 e P-2; os quatro estados (com dados, erro, indisponível, velho) testados com respostas gravadas do contrato; as mesmas consultas por um cliente que não é o Orca; uma busca no código sem `execute`, `next@1` ou escrita; e o painel visto em um workspace real.
