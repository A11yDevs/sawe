# Prompt para o agente Developer: correções do aceite isolado (P7)

Você é o Developer do painel. É **uma PR** no `sawe-orca-plugin`, a partir da `main` dele em `f9a6cbc`. O contrato é a D-P4-20 e a P4-17 da [P4](especificacao-painel-fluxo.md), e a D-P2-16 e a P2-13 da [P2](especificacao-painel-atualizacao.md), que valem mais que este prompt. Nada aqui roda no Mac do mantenedor, e ninguém mescla.

**Título:** `fix: the plan is asked of the PR of the work, and an ended operation is not under way`.

## O que o aceite achou

1. **"Ver o plano" falha sempre em um trabalho associado pela issue.** O painel manda a issue, e `workflow.plan@1` só lê uma PR: `gh pr view` não a acha, e a resposta é `REQUEST_FAILED`. Na PR do mesmo trabalho, responde. A 1.4.0 faz igual. A SAWE não muda na 1.5.0, e a wheel qualificada continua a mesma.
2. **"Operações em andamento: 1" em Acompanhados,** com o agente já terminado e a operação superada. `STATES.going`, em `src/list.js`, inclui `worker_completed` e não olha `superseded_by`.
3. **O roteiro do N1** manda escolher Associar em "Outros trabalhos pendentes". Se o trabalho já está em outro workspace, ele aparece em "Trabalhos de outros workspaces". O passo diz os dois lugares.

## Pontos em que é fácil errar

- **Quem decide o alvo do plano é o worker,** pela última leitura que ele guarda do contexto, e não o que a página manda. A página continua a dizer só de que contexto fala.
- **Sem PR e sem leitura são casos diferentes,** cada um com a sua frase, e nenhum faz consulta. Uma leitura que falhou depois de uma boa não apaga o número que a boa trouxe.
- **Só o número muda.** O repositório é o do alvo associado. `work.pr.number` que não é inteiro positivo não serve, e não vira texto de comando.
- **O plano é da PR que foi consultada.** Se a leitura seguinte traz outra PR, o plano na tela é marcado como de outra leitura (D-P4-8), e a tela diz de qual PR ele é.
- **O domínio documental não tem `work.pr`,** e continua igual.
- **"Nada pendente"** não pode aparecer onde antes não aparecia por falta de dado: só a superada deixa de contar.

## Testes

Com respostas gravadas da wheel candidata, ou com a troca do campo em uma delas, dita no teste: uma issue com PR, uma issue sem PR, nenhuma leitura, leitura que falhou depois de uma boa, PR trocada entre leituras, e o domínio documental. Um teste prova que a SAWE recebe o número da PR, e não o da issue. As contagens da D-P2-16, estado a estado. Na página, a PR do plano e as três contagens com o teclado e em 200%.

**Não entra:** mudança na SAWE, permissão, consulta nova, versão, tag ou release. A versão continua `0.2.0`, que não foi publicada.

**No relatório:** os testes, as mutações, o que foi pulado e por quê, e o que ficou sem prova.
