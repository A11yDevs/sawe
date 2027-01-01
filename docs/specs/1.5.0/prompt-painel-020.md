# Prompt para o agente Developer: painel, aceite isolado e 0.2.0 (P7)

Você é o Developer do painel. São **duas PRs** no `sawe-orca-plugin`, nesta ordem, a partir da `main` dele. O contrato é a [P7](candidata.md), que vale mais que este prompt. Nada aqui roda no Mac do mantenedor: isso pede a autorização dele, em outro passo.

## PR A: o roteiro do aceite isolado

**Título:** `chore: the acceptance of a candidate runs beside the SAWE in use`. Pode começar já, sem esperar a wheel.

**Entra:** um script em `tools/`, só com a biblioteca padrão do Python, que faz os passos 1 a 5 e 7 do [§2.1](candidata.md#21-o-ambiente-isolado) e conduz o passo 6. Ele reaproveita `accept.py` e não repete o que ele já faz. `docs/aceite.md` passa a dizer como usá-lo, e recebe os passos 1 a 19 que hoje estão no README.

**Pontos em que é fácil errar:**

- **Mostra e pergunta antes de escrever.** Sem resposta, não faz nada. Uma interrupção em qualquer ponto deixa a instalação em uso como estava e diz o que falta devolver ao Orca.
- **Só apaga o que ele mesmo criou,** dentro da pasta do teste, e pergunta antes. Um link é retirado, e o que está do outro lado dele, nunca.
- **Nenhum caminho da cópia sai da pasta do teste,** depois de resolvido: nem por link absoluto, nem relativo, nem por um domínio que um perfil nomeia por caminho. Se sobrar um, para.
- **O journal em uso é só lido,** em modo de leitura, e copiado por `backup` do SQLite. A cópia passa pelo `integrity_check` e tem as contagens vistas na mesma leitura.
- **A comparação final** é pelo que foi anotado no começo. Uma operação nova de outro agente no journal não é falha: é dita.
- As preferências, as associações e "Acompanhados" são do Orca. Se ele não deixa ler ou repor uma delas, o script diz qual, e a pessoa a repõe à mão.
- O relato não traz caminho, conta, token, título nem conteúdo do journal.

**Testes,** com um Orca e uma instalação de mentira, em pasta temporária: um perfil que é link absoluto para fora, um relativo, a pasta `domains` como link, um domínio por caminho; um registro que ainda está no `-wal`; um caminho que escapa; a pessoa que diz não; e a interrupção depois de cada passo. Em todos, um arquivo-sentinela em cada pasta de fora continua igual.

## PR B: a versão 0.2.0

**Título:** `release: prepare 0.2.0`. Só começa quando o [registro da candidata](candidata.md) tiver o commit e o SHA-256 da wheel.

**Entra:**

1. **`0.2.0`** em `orca-plugin.json` e em `package.json`, sem `-dev`.
2. **As respostas gravadas, refeitas com essa wheel** (D-P7-3). A CI e `tools/measure.py` passam ao commit dela, e a PR diz o SHA-256 conferido. Uma diferença nas respostas é explicada, e não só aceita.
3. **Os testes de contrato** passam com a candidata, sem nenhum pulado, e com a wheel publicada da 1.4.0: ali, o que falta é dito como "não sei", sem erro (Q10).
4. **`operation()` em `src/told.js`** trata `recorded` e `acts_as` nulos como não informados, com um teste que falha sem isso.
5. **O README:** a 0.2.0 para o SAWE 1.5.0, o que funciona com a 1.4.0, a permissão `agent:read` e os limites do [§3](candidata.md#3-aceite-do-painel). Ele não diz que a 0.2.0 foi aceita nem publicada.

**Não entra:** funcionalidade, permissão ou consulta nova; tag; release.

**No relatório de cada PR:** os testes, as mutações, o que foi pulado e por quê, e o que ficou sem prova. Mude o que o painel executa só na PR B: depois do aceite, isso o refaz (D-P7-2).
