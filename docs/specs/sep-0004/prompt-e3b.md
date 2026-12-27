# Prompt para o agente Developer: SEP-0004, lote E3b

Você é o Developer do SAWE (`A11yDevs/sawe`). Faça **só o lote E3b**: o papel no perfil, o comando `sawe-role`, a leitura de quem pede e as regras do OpenCode para um papel que coordena.

**Só comece** com a [especificação do E3b](especificacao-e3b.md) em `main` e a pedido do mantenedor. **Base:** `main`.

**Leia antes, nesta ordem:** `AGENTS.md`; [`especificacao-e3b.md`](especificacao-e3b.md), que vale mais que este prompt; a [do E3a](especificacao-e3a.md), §§ 2, 4 e 5; a [da SEP](especificacao.md), § 6; `src/sawe/role.py`; `src/sawe_orca/permissions/__init__.py` e `rules.py`; `DispatchPilotExtension` e `permissions_main` em `src/sawe_orca/dispatch_pilot.py`; `src/sawe_orca/opencode.py`; `tests/test_authority.py`, `tests/test_permission_rules.py` e `tests/test_permissions_opencode.py`.

**Pare e reporte** nos casos do §10, ou se houver outra PR aberta nos mesmos arquivos.

**Título da PR:** `feat(role): the profile declares a role, and sawe-role takes its requests`

**Do protótipo:** [`prototipo-e3b.patch`](prototipo-e3b.patch) aplica com `git apply` sobre `c77463a`. Servem de ponto de partida `declared` e `offered` em `role.py`, `role_cli.py`, `acting` em `opencode.py` e `of_role` em `rules.py`. `refused_by_opencode` e `_log` mostram o recorte do log, mas passam o perfil por um atributo dos argumentos: procure uma forma melhor. Ele não tem `--role` em `worker permissions`, o recorte do aviso de `check`, a correção da E3B-09, as conferências da E3B-12, a negação de editar as pastas do SAWE nem o adaptador de teste. O teste da borda da #145 nele mostra o defeito, e não a correção. Com ele, seis testes de `test_role.py` falham, porque ainda são da forma do E3a. É descartável, e a PR é sua.

**Ordem que ajuda:**

1. A medida da base: suíte e tempos.
2. A borda da #145 (E3B-09), que não depende do resto.
3. O campo no perfil e a saída de `roles` (E3B-01, 02). Adapte os testes do E3a ao perfil, sem perder nenhum caso.
4. As ações de extensão e o comando (E3B-03 a 05, 08).
5. Quem pede (E3B-06, 07).
6. As regras e os adaptadores (E3B-10 a 15).
7. As mutações e a documentação (E3B-17, 18).

**Pontos em que é fácil errar:**

- `sawe.role` não pode citar OpenCode nem Orca: `test_e3a_01…` olha o texto do arquivo. A leitura de quem pede é de `sawe_orca`.
- Esse mesmo teste nega `sawe-role` no `pyproject.toml`. Mude só essa linha.
- Uma ação sensível é recusada sem ler o perfil. Não o leia antes para preencher `role`.
- No OpenCode, a última regra que casa decide. `run` e o grupo `inspect` vêm depois da primeira negação: por isso a segunda existe.
- O OpenCode lê barra invertida como `/`. Uma regra que nega `/` também nega `OWNER/REPO#N`.
- Um programa por caminho (`*/orca *`) só é negado antes dos grupos. Depois deles, a negação fecharia `ls src/sawe`.
- `profiles` como texto passa num `in` do Python. A conferência é na leitura do perfil, e só para papel com `actions`.
- No log pela entrada, filtre antes de ler a sessão do OpenCode, e não depois.
- `sawe-role` tem o seu `--role` antes do comando. O `--role` de `worker permissions` não entra por ela.
- `gh` é negado antes do grupo `inspect`, que reabre as leituras. Negá-lo de novo depois fecharia tudo.
- `worker permissions log` pela CLI não tem perfil. O recorte só vale quando o pedido vem da entrada.
- A última mensagem gerada pode ser de outro agente mesmo que o papel tenha atuado antes. É ela que decide.
- O tempo de espera padrão de `OpenCode` é de 60 s. Para um pedido da entrada, é demais.
- `surface-1.json` tem a lista `experimental`: o comando e as opções novas entram ali e na documentação.
- O perfil do exemplo documental é usado por testes de planejamento com arquivos golden, que não podem mudar.
- `opa check` e `opa test` rodam um domínio por vez.

**Critérios de aceite:** E3B-01 a E3B-18, cada um com o teste que falha sem ele. **Mutações:** as do §7. Uma mutação cujo texto não foi achado não foi detectada.

**Gates:** §8. Rode a suíte inteira uma vez antes de abrir a PR; durante o trabalho, só o que falhou.

**Proibições:** merge, tag, release, force-push, review ou comentário em issue; fechar ou reclassificar issues; worker real, endpoint vivo, credencial em log; OpenCode ou Orca reais; acesso a `~/.local/state/sawe/`, `~/.config/sawe/`, journals ou hosts de piloto; mudar arquivos golden de planejamento.

**Relatório final:** link da PR, HEAD, gates e contagens; cada requisito com o teste que o prova; as mutações e o que falhou em cada uma; os tempos; as diferenças em relação à especificação; o que ficou sem verificar. A descrição da PR tem de bater com o último commit.
