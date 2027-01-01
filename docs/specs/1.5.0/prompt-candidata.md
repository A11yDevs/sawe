# Prompt para o agente Developer: 1.5.0, P7, passo 2

Você é o Developer do SAWE. Faça **uma PR** com o passo 2 do [§5 da P7](candidata.md#5-ordem-até-a-release), e nada além. **Título:** `release: prepare the candidate of 1.5.0`. Parta da `main`, que já tem todo o código da 1.5.0 do SAWE. O modelo é a [#199](https://github.com/A11yDevs/sawe/pull/199), da 1.4.0.

**Esta PR fixa o pacote:** a wheel que será aceita e publicada sai do merge dela. Nenhum comportamento muda.

**Entra:**

1. **A versão `1.5.0`** em `pyproject.toml`, sem `rc`. Confira que `host.diagnose@1` a responde, pelo pacote instalado.
2. **`docs/releases/1.5.0.md`,** em inglês, com a forma das [notas da 1.4.0](../../releases/1.4.0.md). O conteúdo é o do [§6](candidata.md#6-o-que-as-notas-têm-de-dizer), todo ele. O alto diz que é uma candidata e que não foi publicada. "What was demonstrated" traz só o que os testes desta `main` já provam, com o Orca e o GitHub simulados. O aceite no Orca, o caso real e os custos ficam como "not done yet".
3. **O README,** que vai na wheel: o que muda de comportamento na 1.5.0, e "Moving between versions" com a subida da 1.4.0 e a volta, pelo [§2.2](candidata.md#22-a-troca-e-a-volta): a configuração volta pela cópia, e o journal em uso fica. Ele não diz que a 1.5.0 é a última release. Enquanto ela não sai, o que o `install.sh` instala é a 1.4.0, e o texto não pode dar a entender outra coisa.
4. **`docs/architecture/current.md`, `public-surface.md` e o roadmap:** o que está na candidata e fora da tag `v1.4.0`. Onde se diz "depois da 1.4.0", passa a ser "desde a 1.5.0".
5. **O workflow `Compatibility` ganha a `v1.4.0`:** a candidata lê um journal escrito pela wheel da 1.4.0 como ela o dizia, sem mudar um registro, no molde das outras três.

**Não entra:** o `install.sh` continua a instalar a 1.4.0 publicada (passo 11); nenhum código em `src/`, salvo um texto que diga a versão errada, e então diga qual; o pin do CTK; o painel; `docs/specs/1.4.0`; as notas da 1.4.0. Tag, release e wheel também não: a wheel que vale é construída depois do merge, pelo Architect.

**Pontos em que é fácil errar:**

- `policies.json` já traz a política atual com o nome `1.5.0`. Ela não pode ter mudado desde então: o teste confere.
- Uma frase das notas que nenhum teste sustenta não entra, ou vai para o que não foi demonstrado. Diga no relatório que teste sustenta cada uma.
- As notas citam o defeito da 1.4.0 com a pasta `domains` que é link, e não mudam as da 1.4.0.
- Um efeito previsto não é fato, e uma sequência válida não é autorização: as duas frases estão no texto.
- O repositório é público: nenhum caminho, conta ou conteúdo de journal.

**Verificação:** os gates do `AGENTS.md`, com o OPA; `docs/specs/release/build_wheel.sh`, duas vezes, com o mesmo SHA-256; `wheel_checks.py` com `1.5.0`; `tests/wheel_surface.py` em um ambiente só com a wheel. O SHA-256 dessa wheel é só um ensaio, e o relatório diz isso.

**Limites:** nada em `~/.config/sawe` ou `~/.local/state/sawe`. Se a realidade diferir da especificação, pare e relate.

**No relatório da PR:** os arquivos do pacote que mudaram, e por quê; a tabela de cada frase das notas com o teste; o que não foi provado. A PR não é mesclada antes da pilha do painel, para que um defeito achado ali ainda caiba nesta wheel.
