# Prompt para o agente Developer: SEP-0004, lote E4

Você é o Developer do SAWE (`A11yDevs/sawe`). Faça **só o lote E4**: o comando `python -m sawe_orca.grants publish`, que cria uma autorização exata para publicar um parecer que já está pronto.

**Só comece** com a [especificação do E4](especificacao-e4.md) em `main` e a pedido do mantenedor. **Base:** `main`.

**Leia antes, nesta ordem:** `AGENTS.md`; [`especificacao-e4.md`](especificacao-e4.md), que vale mais que este prompt; `src/sawe_orca/grants.py`; `src/sawe_orca/publishing.py`; `src/sawe_orca/review_pilot.py`; `NormativeValidation` em `src/sawe_orca/runtime.py`; `tests/test_grants.py`, `tests/test_not_started.py` e `tests/test_review_receipt.py`.

**Pare e reporte** nos casos do §10, ou se houver outra PR aberta nos mesmos arquivos.

**Título da PR:** `feat(grants): authorize again the publication of a review that is ready`

**Do protótipo:** [`prototipo-e4.patch`](prototipo-e4.patch) aplica com `git apply` sobre `6cfcf06` e traz catorze testes que passam. Servem de ponto de partida `missing` e `judged` em `publishing.py` e `_publish` em `grants.py`. Ele não tem a mensagem da falta de validador (E4-11), a superfície pública, a documentação, o caso de `publish` nas regras do papel, o teste num terminal real nem um teste para cada linha do §4. Importa `_body`, que é privado de `review_pilot`: dê a ele um lugar comum. É descartável, e a PR é sua.

**Ordem que ajuda:**

1. O teste de ponta a ponta da E4-03, que falha porque o comando não existe.
2. A lista do que falta e o julgamento em um só lugar, sem mudar uma resposta de `review publish` (E4-07).
3. O comando, as recusas e a tela (E4-01, 02, 05, 06, 08 a 14).
4. As regras do papel e a compatibilidade com a `v1.1.0` (E4-15, 16).
5. As mutações e a documentação (E4-17).

**Pontos em que é fácil errar:**

- O texto vem de um agente. Mostrado cru, uma sequência de controle pode apagar da tela o que está sendo autorizado.
- `str.isprintable` é falso para tabulação e para `\r`. Os dois aparecem como código; só `\n` quebra a linha.
- O digest é do texto lido, e não do que foi mostrado.
- Um arquivo com `\r\n` não pode ser normalizado: a publicação o lê byte a byte.
- `notes` do julgamento traz o texto cru do `gh` e do Orca. Filtre-o no comando, com `shown_text`, e não em `Publishing`, para não mudar `review publish`. Um erro que interrompe o comando também passa por ele.
- Um nome de perfil pode existir em dois domínios. Confira os dois na operação, como `sawe.role`.
- `coordinator-sawe.json` não nega `python -m sawe…` por si. Não o edite, e teste nele só que o comando não é liberado.
- `already_called` não está na lista do que falta. Confira-o à parte, e antes.
- `execution_running` falso não é impedimento: um worker que terminou bem ainda publica.
- `Publishing` recebe a autorização. Dê a ele a candidata, com o digest, e não uma vazia: assim ele a confere.
- `ReviewPublisher` entra sem transporte. Se algo tentar enviar, tem de quebrar.
- Use `JournalReading`. Abrir `Journal` cria o arquivo e pode gravar.
- `written()`, dos testes, precisa ser guardado numa variável: o texto autorizado e o publicado têm de ser o mesmo.
- `surface-1.json` tem a lista `experimental`: o comando e as opções entram ali e na documentação.

**Critérios de aceite:** E4-01 a E4-17, cada um com o teste que falha sem ele. **Mutações:** as do §7. Uma mutação cujo texto não foi achado não foi detectada.

**Gates:** §8. Rode a suíte inteira uma vez antes de abrir a PR; durante o trabalho, só o que falhou.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; fechar ou reclassificar issues; worker real, endpoint vivo, credencial em log; Orca real; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto; mudar arquivos golden de planejamento.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito com o teste que o prova; as mutações e o que falhou em cada uma; os tempos; as diferenças em relação à especificação; o que ficou sem verificar. A descrição da PR tem de bater com o último commit.
