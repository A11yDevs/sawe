# P3-b: a avaliação de plano chega a quem usa

**Estado:** código autorizado pelo mantenedor em 31/12/2026, e escrito na PR que traz esta mudança. As D-IE continuam propostas, e se ratificam no merge. A P3-a ([#202](https://github.com/A11yDevs/sawe/pull/202)), de que ela depende, já está em `main`, e a 1.4.0 foi publicada. **Base:** a prova foi feita sobre `36c10d3`, na #202. **Anexos:** [prompt](prompt-instalacao-existente.md) e [protótipo](prototipo-instalacao-existente.patch), descartável.

**Mudou em 31/12/2026, com a revisão da #201:** a política que é um link (R201-01) e o `planner` que já existe (R201-06). Depois, o que muda enquanto o comando espera a resposta (D-IE-12). Os três foram reproduzidos no protótipo anterior e corrigidos no atual.

**Mudou com o código, de acordo com o Architect:** a política fora da pasta do domínio, por um link, que a `sawe` não lê (§3 e D-IE-7), e a retirada de um domínio antigo através de um link (D-IE-10 e IE-11). Com a revisão, também o aviso de um perfil novo que a política recusa (D-IE-8 e IE-14).

**Mudou com o parecer do mantenedor sobre a [#207](https://github.com/A11yDevs/sawe/pull/207):** consumidores só entram na conversão de um perfil de antes da 1.4.0 (D-IE-3, D-IE-4); `planning: null` é não ter catálogo (D-IE-4); um domínio nomeado por caminho é lido onde a `sawe` o lê, e também é conferido (D-IE-7, D-IE-12); o aviso de um perfil novo inclui o catálogo (D-IE-8); voltar atrás quando há links (D-IE-9); e uma escrita que falha é desfeita (D-IE-13).

## 1. O problema

Depois da P3-a, o SAWE sabe avaliar um plano, mas ninguém consegue pedir isso:

1. **A política instalada recusa o nome novo.** Ela tem uma lista fechada, e o `sawe-setup` não toca em uma política que já existe, porque pode ser da pessoa.
2. **Nenhum perfil liga o planejamento.** Nem os de `integration/profiles`, nem o inicial do `sawe-setup`.
3. **A skill não o cita.** O agente não sabe que pode perguntar, nem que a resposta não autoriza.

### O que se provou

Sobre a base, com OPA real, GitHub e Orca simulados e pastas temporárias:

| Pergunta | Resultado |
| --- | --- |
| A política da 1.4.0 aceita `workflow.plan@1`? E `workflow.plan.check@1`? | Sim; e não, com `UNSUPPORTED_CAPABILITY` |
| Dá para saber se a pessoa mudou a política? | Sim, pelo SHA-256: a 1.4.0 é a primeira versão que a distribui, e há uma só |
| E se mudou, dá para saber se ela ainda aceita o nome? | Sim, perguntando a ela pelo OPA, sem ler o Rego: com um comentário a mais, recusa; com o nome acrescentado, aceita; com sintaxe errada, falha |
| O perfil inicial com o catálogo `dev.review-cycle@2` planeja e avalia? | Sim: o plano concorda com `next`, e a avaliação dele é `valid` |
| O que ligar o catálogo muda em `workflow.next@1`? | Um campo, no detalhe: `capability` da transição `request_reassessment` passa de `null` a `dispatch_architect`. O próximo passo é o mesmo |
| Um perfil com transições próprias, sem uma das do catálogo? | `next` funciona, e o plano responde `INVALID_MODEL`. Ligar sem conferir deixaria a pessoa com um planejamento quebrado |
| **Voltar para a 1.4.0 com o perfil novo?** | **Todos os consumidores são recusados** (`CONSUMERS_INVALID`), porque a 1.4.0 não conhece `workflow.plan.check@1` |
| A troca da política atravessa um link? | Atravessava: com o arquivo, a pasta `policies` ou a pasta do domínio como link, o arquivo de fora era trocado. No protótipo atual, não. Com a pasta inteira da configuração atrás de um link, a troca continua a funcionar |

O protótipo não pergunta à política, não confere o catálogo e não mexe na skill. A suíte inteira não foi rodada sobre ele.

## 2. Decisões

| ID | Decisão |
| --- | --- |
| D-IE-1 | **A política que a pessoa não mudou é trocada pela nova,** ao rodar o `sawe-setup`, com a cópia de segurança e a pergunta de sempre. "Não mudou" quer dizer: o SHA-256 é o de uma versão já distribuída. Qualquer outra fica como está, e **também a que se alcança por um link** (D-IE-10) |
| D-IE-2 | **As versões distribuídas ficam em um arquivo de dados** do pacote, com o SHA-256 e a versão do SAWE, a atual inclusive. Um teste falha se a política muda sem que a nova entre ali |
| D-IE-3 | **Ligar o planejamento é um pedido:** `sawe-setup --planning`. Sem a opção, nenhum perfil existente muda. O `sawe-setup` diz, em uma linha, que ela existe, se algum perfil de software não planeja. A conversão de um perfil de antes da 1.4.0, que recebe os consumidores do perfil inicial, sem a opção os recebe sem `planner` e sem as consultas de plano. Só ela os recebe: "de antes" é ter um domínio de antes, ou algo que a 1.4.0 retirou. Em um perfil atual, não ter `consumers` é não deixar ninguém pedir nada, e fica assim |
| D-IE-4 | **A opção só acrescenta,** em cada perfil de software: `planning`, se não houver; o consumidor `planner`, se não houver; e as consultas que faltam em `planner`, `coordinator` e `panel`, quando já existem. Um catálogo já escolhido fica, e `planning: null` é não ter escolhido nenhum. Em um perfil sem `consumers`, só o `planner` entra. Nada sai |
| D-IE-5 | **Listas:** `planner` tem, novo ou de antes, `workflow.context@1`, `workflow.plan@1` e `workflow.plan.check@1`. `coordinator` ganha as duas últimas. `panel` ganha só `workflow.plan@1`, já para a P4, e assim a pessoa não precisa migrar de novo. São todas consultas |
| D-IE-6 | **O catálogo é `dev.review-cycle@2`,** porque liga cada ação à capacidade e à finalidade, e a avaliação confere as duas |
| D-IE-7 | **Tudo ou nada, também aqui** (D-IN-7). Com `--planning`, o resultado é experimentado na cópia: o catálogo tem de valer para as transições do perfil, e a política tem de aceitar cada consulta acrescentada. Se não, nada é escrito, e a mensagem diz o perfil ou o consumidor, e o que mudar. A pergunta à política é a que a `sawe` faria na configuração real, com o domínio no lugar dele: a cópia não tem os links, e esconderia uma política que a `sawe` não lê. De uma que vai ser trocada ou criada, vale a que será escrita. Um domínio nomeado por caminho também é lido no lugar dele, a partir do perfil real, e o campo `domain` não muda. A pergunta usa um alvo só, `<repositório>#1`, e a recusa o diz: uma política que decide pelo alvo pode responder outra coisa a outro, e volta a ser perguntada em cada consulta. Cada recusa diz só os alvos em que aconteceu, e uma política que o OPA não lê não esconde as recusas das outras |
| D-IE-8 | **Um perfil novo já nasce com o planejamento.** Os de `integration/profiles` também o ganham. Sem `--planning`, o `sawe-setup` pergunta à política só por ele. Se ela recusa, ou se o OPA falta ou não tira uma decisão, o perfil é criado assim mesmo, como na 1.4.0, e o aviso vem antes da pergunta, com o texto de `--planning`. Se a política está fora da pasta do domínio, o aviso é o dela. Se o catálogo não serve ao domínio, o aviso diz isso. Os perfis que já existem não são perguntados |
| D-IE-9 | **Voltar para a 1.4.0 pede a cópia da configuração.** O `sawe-setup` diz isso ao ligar o planejamento, com o caminho da cópia, e as notas da 1.5.0 repetem. O journal não muda e serve às duas. **Se há um link na configuração, a raiz inclusive,** trocar a pasta pela cópia não basta: a cópia tem o conteúdo, e não os links, e o arquivo real de um perfil ficaria mudado. O `sawe-setup` diz isso antes da pergunta, com os comandos que devolvem cada arquivo ao seu lugar real e refazem os links que saíram. As pastas que ele criou saem só se ficarem vazias, e os repete no fim com o caminho da cópia. Ele avisa para não os rodar sobre um arquivo mudado depois |
| D-IE-10 | **O `sawe-setup` nunca escreve no domínio através de um link.** Um arquivo do domínio só é trocado ou criado se o seu caminho real for o lugar dele dentro da configuração, isto é, se nem ele nem uma pasta entre ele e a raiz da configuração for um link. A própria raiz pode ser: é onde a pessoa escolheu guardar tudo. Com link, a política existente fica como está, e o `sawe-setup` diz isso, e aponta o arquivo real; se faltar um arquivo, ele para. **Vale também para retirar:** nada é apagado através de um link na pasta `domains`, nem acima do que sai, abaixo da raiz. Ele para e diz o caminho. Se a pasta do domínio antigo é ela mesma o link, sai só o link, como na 1.4.0 |
| D-IE-11 | **Um perfil que é link continua a ser escrito no arquivo real,** como na 1.4.0 (IN-08), porque ali a mudança é o que a pessoa pediu. O aviso passa a dizer o caminho real antes da pergunta |
| D-IE-12 | **Só se escreve sobre o que foi mostrado.** Antes de ler qualquer coisa para decidir, o `sawe-setup` guarda o caminho real e o SHA-256 de cada arquivo da configuração, a política entre eles. Depois da pergunta e da cópia de segurança, ele confere tudo de novo, duas vezes: antes de criar qualquer arquivo, até um temporário, porque um link novo o levaria para fora da configuração, e imediatamente antes da primeira troca. Se um conteúdo ou um destino mudou, ou se um arquivo apareceu ou sumiu, ele para, não muda a configuração, diz quais e pede para rodar de novo. Vale também com `--yes`, e para os perfis. A cópia já feita fica, e ele diz onde. **Vale também para o domínio de fora da configuração** que um perfil nomeia por caminho: o lugar real, o descritor e a política dele. O resto da pasta dele não é lido |
| D-IE-13 | **Uma escrita que falha é desfeita.** Os arquivos novos, e uma cópia dos que eles trocam, são preparados ao lado de cada lugar real antes da última conferência. Um domínio que sai é posto de lado, e só é apagado no fim. Se uma troca falha, ou é interrompida, as anteriores voltam, e ele diz que voltaram e onde está a cópia. Uma interrupção durante o desfazer não o encerra: o resto volta, e o que estava de lado fica. Se algo não voltar, ele diz que a configuração ficou pela metade, o que não voltou, e os comandos para devolver tudo a partir da cópia. Uma queda de energia no meio não está coberta: resta a cópia |

**Por que a D-IE-1 não pede a opção:** trocar uma política intocada não abre nada, porque o perfil é que diz o que cada consumidor pode pedir. E sem ela, a próxima capacidade cairia no mesmo problema.

## 3. O que acontece em cada caso

| Política instalada | Sem opção | Com `--planning` |
| --- | --- | --- |
| A da 1.4.0, sem mudança | Troca pela nova | Troca, e liga nos perfis |
| A atual | Nada | Liga nos perfis |
| Mudada, e aceita as consultas | Nada | Liga nos perfis, sem tocar nela |
| Mudada, e recusa alguma | Nada | Para. Diz qual consulta, de qual consumidor, e o código da recusa. Se for `UNSUPPORTED_CAPABILITY`, diz a linha a acrescentar em `queries` |
| Ilegível para o OPA, ou sem `opa` | Nada | Para, e diz qual dos dois |
| Ausente | Cria, como hoje | Cria, e liga |
| **Alcançada por um link, dentro da pasta real do domínio:** a pasta do domínio, ou uma acima dela, é o link, ou ele aponta para outro arquivo do próprio domínio | Nada. Se for a da 1.4.0, diz que não a trocou, por ser um link, e o caminho real | Pergunta a ela, como a uma mudada: se aceita, liga; se recusa, para, com o que acrescentar |
| **Alcançada por um link, fora dela:** o arquivo ou a pasta `policies` é o link | Nada. Diz também que a `sawe` já recusa todos os consumidores por isso (`POLICY_UNAVAILABLE`), com qualquer conteúdo | Para, e diz o caminho real e o motivo |
| Ausente, com o link quebrado ou a pasta sendo um link | Para, e diz o caminho | Para, e diz o caminho |

| Perfil | Com `--planning` |
| --- | --- |
| De software, sem `planning` | Recebe o que falta |
| Com `planning: null` | Recebe `dev.review-cycle@2` e o que falta. Sem a opção, fica `null` |
| Atual, sem `consumers` ou com a lista vazia | Recebe o catálogo e só o `planner`. Sem a opção, nada |
| Com outro catálogo oferecido, como `@1` | O catálogo fica; os consumidores recebem o que falta |
| Já completo | Nada |
| Com um `planner` de antes, como o que só tinha `workflow.plan@1` | Recebe as consultas que faltam, no fim da lista. As que tinha ficam |
| Com transições próprias que o catálogo não aceita | Para, com o nome do perfil e a transição |
| Sem `coordinator` ou `panel` | Só `planner` entra, se não havia; os outros não são criados |
| Com o domínio nomeado por caminho, dentro ou fora da configuração | Como os outros. O domínio de fora é lido, e nunca escrito |
| De outro domínio | Não é tocado |
| De antes da 1.4.0 | Convertido e ligado, na mesma pergunta. Sem a opção, só convertido, como hoje |

## 4. Requisitos

| ID | Requisito |
| --- | --- |
| IE-01 | As duas tabelas do §3 |
| IE-02 | Uma instalação da 1.4.0 passa a planejar com um comando: depois de `sawe-setup --planning`, o `planner` recebe um plano e uma avaliação `valid` dele |
| IE-03 | Rodar de novo, com ou sem a opção, não muda nenhum arquivo e não faz cópia |
| IE-04 | Uma política mudada pela pessoa, ou alcançada por um link, fica igual, byte a byte, em todos os casos |
| IE-05 | Sem confirmação, com `--dry-run` ou quando para, nada é escrito. `--yes` vale para a opção: ela não encerra nem deixa aberta operação nenhuma |
| IE-06 | Tudo o que entra em um consumidor é consulta (`QUERY`). Um teste confere pela classe, e não pelos nomes |
| IE-07 | O que já estava no perfil continua igual: a diferença são só acréscimos |
| IE-08 | A política atual está no arquivo de versões; a da 1.4.0 também, com o SHA-256 da wheel **publicada** |
| IE-09 | O perfil inicial e os de `integration/profiles` planejam e avaliam, na mesma fixture |
| IE-10 | A skill diz como pedir um plano e uma avaliação, o que cada resposta pede, e que `valid` não autoriza. Os comandos dela rodam em teste, como os que já estão lá |
| IE-11 | Nenhum arquivo fora da configuração é criado, mudado ou apagado por causa do domínio: com o link no arquivo, na pasta `policies` e na pasta do domínio, com a política presente e ausente, com e sem `--planning`. O link continua link. Com a raiz da configuração atrás de um link, tudo funciona como sem ele |
| IE-12 | Um `planner` que já existia, com qualquer lista, recebe um plano e uma avaliação depois de `--planning` |
| IE-13 | Com a pergunta aberta, cada uma destas mudanças para o comando, e a configuração fica como a pessoa a deixou, byte a byte: política editada, apagada ou trocada por um link com o mesmo conteúdo; pasta `policies` trocada por um link; perfil editado; perfil novo; a raiz apagada. Nenhum temporário é criado fora da configuração, e a mensagem é a da mudança, também se o lugar novo não aceita escrita. Sem mudança, a escrita segue |
| IE-14 | Um perfil novo é criado com qualquer política. Se ela recusa as consultas de plano, ou não se sabe, isso é dito antes da pergunta: a consulta, os consumidores e a linha a acrescentar. Se aceita, nada é dito. Vale também para um catálogo que não serve ao domínio |
| IE-15 | A mudança de IE-13, feita na política, no descritor ou no lugar de um domínio de fora, nomeado por caminho absoluto ou relativo, para o comando: durante a pergunta e, com `--yes`, entre a experiência e a escrita |
| IE-16 | A experiência e a `sawe` leem o mesmo descritor e a mesma política, com o domínio por nome e por caminho relativo ou absoluto, dentro e fora da configuração |
| IE-17 | Com uma falha em qualquer das trocas, a configuração fica igual, byte a byte e link a link, também fora dela, sem sobras e sem dizer que deu certo. Se não der para desfazer, isso é dito, e os comandos mostrados devolvem o que havia |
| IE-18 | Os comandos mostrados para voltar, rodados como estão, devolvem os bytes, os links e as pastas, e o `sawe-setup` pode rodar de novo: com o perfil, a raiz, o domínio antigo e uma pasta dele como link. O journal não muda. Sem links, trocar a pasta pela cópia basta |

### A skill

Na tabela de comandos entram "Ask for a plan" e "Ask whether your plan holds". Uma seção curta diz:

- Peça o plano antes de propor outro. Leve o `base.sha256` dele em `based_on`.
- O que fazer com cada resposta: `valid`, leve ao coordenador, ou, se for você, confira o passo no workflow antes de despachar; `stale`, peça o plano de novo; `unknown`, diga o que falta, e não trate como recusa; `inadmissible`, não siga; leia `reasons`; `invalid_proposal` e `limit`, corrija os passos.
- `goal_satisfied` é um plano sem passos: não há o que propor. `search_limit` e `abstain` também vêm sem passos, e não são um plano: não os devolva como proposta.
- Só o primeiro passo fala de agora. Os outros dependem de efeitos que ainda não aconteceram.
- Passe o JSON como argumento e feche a entrada com `</dev/null`. Sem o argumento, e com a entrada aberta e vazia, o comando espera em silêncio.
- Registre com `workflow.register@1`, como antes. Um plano não registra nada.

E os exemplos por papel, com as listas do [parecer, §4](parecer-p0.md#4-quem-consulta-o-quê). Só `planner` e `coordinator` vêm prontos; os outros três são exemplo para a pessoa copiar.

## 5. Mutações focais

Cada uma tem de derrubar um teste:

1. trocar uma política mudada pela pessoa;
2. deixar de trocar a da 1.4.0;
3. ligar o planejamento sem a opção;
4. trocar um catálogo já escolhido;
5. escrever o perfil quando a política recusa;
6. escrever quando o catálogo não vale para o perfil;
7. acrescentar um registro, como `workflow.next@1`, ao `planner`;
8. criar `coordinator` ou `panel` onde a pessoa os tirou;
9. mudar a política sem registrar a versão;
10. tratar a falta do `opa` como aceitação;
11. conferir o link só no arquivo, e não nas pastas acima dele;
12. não conferir de novo depois da pergunta; e, à parte, conferir só o conteúdo, ou só o destino;
13. recusar também a raiz atrás de um link;
14. deixar como está um `planner` que já existia;
15. perguntar à política só na cópia;
16. apagar um domínio antigo através de um link;
17. não avisar que a política recusa o planejamento de um perfil novo;
18. dar os consumidores de uma conversão a um perfil atual;
19. não conferir de novo o domínio nomeado por caminho;
20. resolver na cópia o caminho do domínio;
21. não desfazer uma escrita que falha;
22. não dizer o que não se desfez;
23. mandar trocar a pasta pela cópia quando há links;
24. devolver um perfil que é link a outro lugar que não o arquivo real;
25. não avisar que o catálogo não serve a um perfil novo;
26. tratar `planning: null` como um catálogo escolhido;
27. parar de desfazer em uma interrupção;
28. não tirar, nos comandos para voltar, as pastas que criou;
29. conferir só depois de preparar os arquivos; e, à parte, só antes;
30. parar de perguntar na primeira política que o OPA não lê;
31. juntar em uma recusa os alvos de outra.

## 6. Gates

Os do [AGENTS.md](../../../AGENTS.md#gates), e o workflow `Installer`. Nada roda na configuração real: os testes usam as pastas temporárias de `tests/test_setup.py`.

**Conferido em 31/12/2026:** a política na wheel publicada da 1.4.0 (`92e7dae1…de1d90`) tem o SHA-256 `7f8979c90707c51fa8c0666453cfc371bc6c2e948a48845458b4025e291484da`, o mesmo que o protótipo usa.

## 7. Fora do escopo

Mudar o painel (P4), o estado das etapas (P3-c), o CTK ou o instalador; desligar o planejamento por comando; remover consultas; juntar a política da pessoa com a nova; perfis prontos para desenvolvedor, revisor e arquiteto; migrar um domínio que não é de software.
