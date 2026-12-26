# Prompt para o agente Developer: SAWE 1.2.0, PR A

Você é o Developer do SAWE (`A11yDevs/sawe`). Implemente **só a PR A** da 1.2.0 (issues #114, #115 e #117).

**Leia antes, nesta ordem:** `AGENTS.md`; [`especificacao.md`](especificacao.md), inteira (vale mais que este prompt); [`prototipo.patch`](prototipo.patch), que se aplica à base com `git apply`; `docs/architecture/README.md#manutencao`.

**Pare e reporte** se `src/` da `main` não for igual ao da base da especificação, ou se houver outra PR aberta nos mesmos arquivos.

**Título da PR:** `fix(orca): keep a finished review and a refused dispatch from getting stuck`

**O protótipo cobre** as regras das três partes. **Falta nele:** A-05 com o texto da resposta revisto, A-16 (texto para quem lê), A-17, A-18 em todos os pontos, A-26, **A-27 e A-28 inteiras** (o protótipo recusa `--not-started` com `--dispatch`), os testes que mudam (§5.4), a superfície pública e a documentação. `tests/test_v120_prototype.py` deve ser distribuído por assunto.

**Pontos em que é fácil errar:**
- `worker_completed` não basta para publicar: o worker tem de ter terminado com sucesso, lido agora.
- A conexão é aberta **antes** de `begin_call`. Conferir e depois abrir outra não cumpre a D-120-2.
- Uma falha depois de aberta a conexão continua em dúvida. Não a trate como "não enviada".
- A credencial não aparece em mensagem, causa nem contexto de exceção. Os testes de hoje sobre isso continuam valendo.
- Uma lista de workers incompleta nunca prova ausência.
- Na A-27, quem decide são os campos, nunca o texto da falha.
- `sawe` e `sawe_dev` não conhecem Orca nem GitHub: a prova fica em `sawe_orca`.

**Documentação:** `current.md` (publicação, passo guiado, recuperação), `public-surface.md`, `README.md` e a linha da release anterior onde ela diz que `track` fecha a publicação, sempre com "desde a 1.2.0". Não mude as notas da 1.1.0 nem a versão do pacote.

**Gates e mutações:** §8 e §5.5, uma mutação por vez, desfazendo cada uma.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; worker real, endpoint vivo, credencial em log; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito com o teste que o prova; as mutações; os testes que mudaram e por quê; as diferenças em relação à especificação; o que ficou sem verificar. A descrição da PR tem de bater com o último commit.
