# SAWE 1.2.0: qualificação operacional com uma candidata

**Data:** 28/12/2026. **Destinatário:** mantenedor (decisões, autorizações e merges). **Base:** `main@c3c8ab0`.

**Issues:** [#103](https://github.com/A11yDevs/sawe/issues/103) (V1-05b), [#114](https://github.com/A11yDevs/sawe/issues/114), [#115](https://github.com/A11yDevs/sawe/issues/115), [#117](https://github.com/A11yDevs/sawe/issues/117), [#120](https://github.com/A11yDevs/sawe/issues/120), [#125](https://github.com/A11yDevs/sawe/issues/125) e [#155](https://github.com/A11yDevs/sawe/issues/155). **Norma:** [SEP-0001, §7.2 e V1-D10](../../architecture/sep/sep-0001-escopo-1.0.0.md#72-v1-05b-posterior), e [SEP-0004, §7](../../architecture/sep/sep-0004-transicoes-declarativas.md#7-conclusão).

## 1. O que muda

A 1.2.0 passa por uma **candidata**. A primeira foi a `1.2.0rc1`; a segunda, a `1.2.0rc2` (§16); a terceira, a `1.2.0rc3` (§17); a quarta e última, a `1.2.0rc4` (§18). O resultado e a decisão de lançar estão no §19. Com ela, o mantenedor faz dois pilotos no trabalho normal do Acessilia Toolbox, sem esperar a BHS (Bug Hunt Sprint) da release 0.3.0 (D-120-21):

- **Piloto A**, da SEP-0004: um parecer técnico real e o papel que coordena;
- **Piloto B**, a V1-05b: o ciclo guiado, quando um parecer arquitetural bloquear uma PR por um motivo legítimo.

A #103 só fecha com a evidência do piloto B, e só o mantenedor a fecha. Nenhum piloto usa uma instalação da `main`.

## 2. Decisões

**Tomada pelo mantenedor em 27/12/2026 (horário de Brasília):** a [PR 392 do Toolbox](https://github.com/A11yDevs/acessilia-toolbox/pull/392) não entra em nenhum piloto. Ela serve ao lançamento da release 0.3.0, sob a revisão direta dele, e já foi integrada em `release/0.3.0`. A exclusão vale também para o que vier dela na BHS: a qualificação não despacha agentes para esse trabalho, e a release não espera pelo SAWE.

**Ratificadas pelo mantenedor em 28/12/2026**, no merge da [#156](https://github.com/A11yDevs/sawe/pull/156) (`1b8203b`), com a V1-D10 da SEP-0001.

| ID | Decisão | Por quê |
| --- | --- | --- |
| **D-120-13** | Os dois pilotos usam a mesma candidata, o mesmo perfil e o mesmo journal. Cada um mantém os seus critérios e o seu registro | Uma preparação só. Um resultado não substitui o outro |
| **D-120-14** | O piloto A não espera o B. Se a PR do piloto A receber um bloqueio arquitetural legítimo, o B pode continuar nela | O A depende só de uma PR; o B, de um achado que ninguém agenda |
| **D-120-15** | A candidata é a `1.2.0rc1`, com as regras do §3 | O journal e a wheel dizem o que foi testado. Antes dela, a `main` se identificava como `1.1.0` |
| **D-120-16** | As PRs entram por necessidade do projeto, na ordem dele. A chance de haver um bloqueio nunca é critério | Escolher pelo bloqueio induziria o resultado |
| **D-120-17** | A janela vai até 12 PRs elegíveis com parecer arquitetural ou 30 dias desde T0, o que vier primeiro (§7) | Um limite para procurar a ocasião, não para o ciclo que já começou |
| **D-120-18** | Sem ocasião para o B até o fim da janela, e com o A qualificado, o mantenedor escolhe entre prorrogar e lançar com a #103 aberta. A exceção não cobre mais nada (§8) | Falta de ocasião não é falha, e uma falha não é falta de ocasião |
| **D-120-19** | Uma candidata nova não herda evidência sozinha: o Arquiteto analisa o impacto por critério, e o mantenedor decide (§4) | Uma correção pode invalidar o que já foi provado |
| **D-120-20** | O journal de uso diário é usado por uma versão de cada vez. Restaurar um backup antigo não é um retorno aceito depois de efeitos externos (§5) | O backup não conhece o que a candidata fez no GitHub e no Orca |

**Tomada pelo mantenedor em 28/12/2026**, depois da qualificação da wheel de `515be2f`:

| ID | Decisão | O que não muda |
| --- | --- | --- |
| **D-120-21** | A ativação e os pilotos estão autorizados e não esperam o fim da BHS | A PR 392 e o que vier dela na BHS continuam fora. O SAWE não interfere na release 0.3.0. As PRs têm de ser elegíveis (§7.1), T0 é a ativação (§7.3) e cada efeito pede a sua autorização |
| **D-120-22** | O primeiro trabalho é a [issue 359 do Toolbox](https://github.com/A11yDevs/acessilia-toolbox/issues/359), conduzido pela `1.2.0rc1` ativada desde a issue: despacho do desenvolvedor, PR e verificação da entrega (§15) | É evidência complementar. Não conta para nenhum critério dos pilotos A e B, nem torna a PR elegível |
| **D-120-23** | A 1.2.0 é lançada com a #103 aberta e o piloto B incompleto, sem esperar outra ocasião nem o fim da janela (§19) | Os oito critérios da V1-05b. A exceção não qualifica o piloto B nem fecha a #103 |

## 3. A candidata

1. **Origem.** Um commit integrado em `main`. A wheel é construída duas vezes com [`build_wheel.sh`](../release/build_wheel.sh), e os dois builds têm de dar o mesmo SHA-256. Esse SHA é a identidade do artefato.
2. **Fatos distintos.** Commit, tag, wheel, instalação e ativação são registrados em separado. A instalação é conferida pelo SHA e pela versão, não pelo nome do arquivo.
3. **Tag.** `v1.2.0rc1`, anotada, do mantenedor, depois da qualificação e sem GitHub Release. A última versão publicada continua a `1.1.0`.
4. **Congelamento.** Da candidata ao fim dos pilotos, `src/`, `examples/` e `pyproject.toml` não mudam em `main`, exceto por correção necessária, que gera a candidata seguinte.
5. **Versão final.** Só muda versão, documentação e testes de documentação sobre a última candidata. [`same_code.py`](../release/same_code.py) tem de provar que os pacotes, as dependências e a versão de Python exigida são idênticos. Se não forem, não há promoção sem nova qualificação.
6. **Ambiente.** Arquivos iguais não provam ambiente igual. O registro traz também as versões do Orca, do OpenCode e do Python, e os digests do perfil, do catálogo e das regras.

## 4. Quando a candidata muda

**Falha material durante um piloto:**

1. Parar o fluxo afetado. Nenhum efeito novo com a candidata defeituosa, nem para completar um critério.
2. Reconciliar o que ficou pendente, sem repetir efeito incerto, e guardar a evidência parcial.
3. Deixar o trabalho do Toolbox seguir pelo fluxo normal dele.
4. Corrigir, qualificar a candidata seguinte e analisar o impacto.

**Ciclo B interrompido.** As três operações usam a mesma wheel. Um ciclo começado numa candidata não é completado com outra: ele fica como registro parcial, e a requalificação espera outra ocasião genuína. Um bloqueio já corrigido não é recriado.

**Evidência já obtida.** O Arquiteto entrega a análise por critério e por contrato: candidata original e nova, diferença, testes, o que foi repetido e o que ficou sem prova. O mínimo:

| O que mudou | Tratamento |
| --- | --- |
| Documentação ou metadado sem efeito operacional | A identidade do código preserva a evidência |
| Mensagem, sem mudar o significado | Conferir os contratos e o que o operador ou o agente lê |
| Perfil, permissões, identidade do agente ou papel | Repetir os cenários do A e os do B que forem atingidos |
| Planejamento, regras, máquinas declaradas ou vínculo das ações | Repetir os cenários do B atingidos e as suas guardas |
| Autorização, despacho, publicação, verificação de efeitos, journal ou recuperação | Repetir o caminho operacional e as recusas atingidas, nos dois pilotos |

Na dúvida sobre o impacto, a evidência não vale até prova em contrário.

## 5. Ativação, journal e retorno

A candidata roda em ambiente próprio, sobre o journal de uso diário. O `sawe-role` só usa as pastas padrão (D-E3B-3), e esse journal pode ter a operação histórica da #114.

**Antes de ativar:**

1. Suspender os despachos. Listar processos que escrevem no journal, operações e tentativas abertas ou incertas, autorizações em vigor e efeitos externos conhecidos.
2. Copiar o journal com `.backup` do SQLite. Conferir a integridade da cópia e que ela abre. A cópia fica privada; o registro diz só que ela existe e foi conferida.
3. Conferir numa cópia que a candidata lê o journal e que o retorno à `1.1.0` funciona. Conferir perfil, catálogo e versões das ferramentas.
4. Conferir que `python`, `sawe` e `sawe-role` são os da candidata em cada terminal, worktree e host. A partir daqui, a `1.1.0` não abre esse journal.

As operações que a `1.1.0` consegue encerrar são encerradas ou reconciliadas antes, como pede o [README](../../../README.md#moving-between-versions). Uma que ela não consegue encerrar, como a da #114, entra no inventário e fica como está. Nada é encerrado só para limpar o ambiente.

**Para voltar à `1.1.0`:**

1. Suspender efeitos novos e fazer outra cópia do journal atual.
2. Listar o que aconteceu desde a ativação e reler o Orca e o GitHub.
3. Reconciliar com a candidata, que é a versão que entende tudo o que gravou. Não supor que algo não rodou.
4. Retirar as permissões que os pilotos escreveram, depois de conferir que nenhum worker as usa, e as autorizações abertas.
5. Voltar com o journal **atual**. Se ele não puder ser usado, parar e pedir a decisão do mantenedor: o backup antigo só volta com um procedimento aprovado que preserve o intervalo.

Nenhum registro é apagado para facilitar a volta.

## 6. Os dois pilotos

| # | Passo | Piloto | Quem autoriza ou decide |
| --- | --- | --- | --- |
| 1 | Parecer técnico, com `piloto-parecer.py`: recusas, despacho e `track` | A | `AUTHORIZE` no despacho |
| 2 | Durante a espera de 1 h, o papel que coordena, com `piloto-e3b.py`, em outra worktree | A | "yes" a cada efeito |
| 3 | Publicação do parecer técnico, com uma autorização **nova e exata**. A vencida não é renovada | A | `AUTHORIZE` |
| 4 | Parecer arquitetural do fluxo normal, com veredito livre | Porta para o B | Autorização própria |
| 5 | Sem bloqueio: a PR segue o fluxo dela e conta na janela | — | Mantenedor |
| 6 | Com bloqueio legítimo e corrigível: a recusa proposital, sem tentativa gravada | B | — |
| 7 | `request_correction`, guiado, e `operation track` | B | Confirmação e autorização exata |
| 8 | Plano recalculado e `request_reassessment`, guiado, no HEAD novo | B | Confirmação e autorização |
| 9 | Publicação da reavaliação, releitura por `operation track` e plano recalculado | B | Autorização própria |
| 10 | Decisão de merge, livre | B | Mantenedor |

Depois do piloto A, as PRs seguintes seguem o fluxo normal até o passo 4. O [`parecer-fluxo.py`](../sep-0004/parecer-fluxo.py) conduz cada parecer dele, também o do passo 4: não prova critério de piloto nem olha o veredito.

**O que um piloto não dá ao outro:** as recusas do A (modelo não listado, terminal fora do Run) não são a do critério 5 da V1-05b. O parecer técnico do A não é uma das três operações do B. Um bloqueio só do parecer técnico não abre o B.

**Cuidados da combinação:**

- **O HEAD e a base não mudam até o passo 3 terminar.** A correção só começa depois.
- **`next` invalida uma proposta já mostrada** (D-G2-9). O `piloto-e3b.py` grava um `next` e nunca roda entre a proposta e a confirmação.
- **Um só escritor no branch** durante a correção guiada, com autorização explícita.
- **Permissões por worktree.** Revisor, papel e desenvolvedor ficam em worktrees diferentes. A autorização da correção cita o conjunto de permissões, que a proposta não mostra.

## 7. PRs e janela

### 7.1 Elegibilidade

A escolha é feita entre os trabalhos normais do Toolbox e não espera o fim da BHS (D-120-21). Este plano não indica a primeira PR: o Arquiteto revalida o que houver, e o mantenedor escolhe. Uma PR é elegível se atende a tudo isto:

1. Resolve uma necessidade real, na ordem de prioridades do projeto, e pediria parecer arquitetural sem o piloto.
2. Não está no caminho crítico de uma release, de uma implantação ou de um incidente. A base é, de preferência, `develop`; outra exige justificativa e um perfil que a aceite.
3. Está aberta e sem revisão humana em andamento. O autor e o mantenedor concordam com uma correção feita por um worker.
4. O branch é do repositório, e não de um fork. A CI e os gates normais estão disponíveis; para a PR do piloto A, a CI está verde.
5. O perfil aceita o repositório, a base e as finalidades usadas.
6. O trabalho pode seguir sem o SAWE se a qualificação parar.

Ficam fora a PR 392, por decisão do mantenedor, e a [334](https://github.com/A11yDevs/acessilia-toolbox/pull/334), de um colaborador, em fork e em revisão humana. Uma exclusão é registrada com o motivo, sem dados privados.

As issues [349](https://github.com/A11yDevs/acessilia-toolbox/issues/349), [353](https://github.com/A11yDevs/acessilia-toolbox/issues/353), [355](https://github.com/A11yDevs/acessilia-toolbox/issues/355), [356](https://github.com/A11yDevs/acessilia-toolbox/issues/356), [359](https://github.com/A11yDevs/acessilia-toolbox/issues/359) e [372](https://github.com/A11yDevs/acessilia-toolbox/issues/372) estavam abertas em 28/12/2026 e são só referência. Nenhuma PR é criada para alimentar o piloto.

### 7.2 Sem indução

- Nenhum defeito é introduzido, e nenhum defeito conhecido é deixado para o parecer achar.
- A tarefa do revisor é a de sempre. Ela não cita o piloto, a #103, a janela nem o interesse em um bloqueio, e não sugere achados.
- Um parecer não é refeito, nem o modelo trocado, para mudar o veredito. Uma PR não é dividida para contar mais vezes.
- Um achado que o mantenedor considere errado é contestado pelo fluxo normal e não abre o piloto B.

### 7.3 A janela

- **T0** é a ativação operacional da candidata qualificada no desenvolvimento normal do Toolbox. Merge, build, tag ou instalação, sozinhos, não são T0.
- **T0 registrado: 28/12/2026, 06:27 UTC.** O mantenedor ativou a `1.2.0rc1` (wheel `2331e29b…cebefba`), com a cópia do journal conferida, a leitura dela pela `1.1.0` e o `sawe doctor` sem falhas. O limite de 30 dias é 27/01/2027, às 06:27 UTC. Total acumulado: 0 PRs.
- **Contagem.** Cada PR elegível com parecer arquitetural publicado desde T0 conta uma vez, qualquer que seja o número de pareceres. A do piloto A conta, se atender ao mesmo.
- **Limite.** 12 PRs ou 30 dias, o que vier primeiro. Ele encerra a procura pela ocasião. Um ciclo B já iniciado segue até o seu desfecho.
- **Troca de candidata** não reinicia T0 nem a contagem. Prorrogar ou reiniciar é decisão explícita e registrada.
- **Registro na #103:** T0, candidata, PR e revisão do parecer, veredito, elegibilidade ou motivo da exclusão, resultado e total acumulado. Com 6 PRs, o Arquiteto relata o andamento.
- **No limite, sem ocasião,** o Arquiteto traz ao mantenedor o total, as exclusões, os resultados, a situação do A, os riscos e as opções do §8.

**Estimativa.** Nas 200 PRs mais recentes do Toolbox, lidas em 28/12/2026, 40 tinham parecer arquitetural, sem contar a reprodução histórica da 341. Em 6 delas o primeiro parecer bloqueou, ou 15%. Se a frequência fosse constante e as PRs independentes, a chance de ver ao menos um bloqueio seria de 62% com 6 PRs e 86% com 12. Isso não é meta nem garantia, e um bloqueio observado ainda precisa ser uma ocasião legítima e corrigível.

## 8. Quando a 1.2.0 pode sair

| Situação | Resultado |
| --- | --- |
| A qualificado, B qualificado e os demais gates atendidos | Apta à preparação da versão final. Publicar é decisão do mantenedor |
| A qualificado, nenhuma ocasião legítima para o B na janela e os demais gates atendidos | Nada sai sozinho. O mantenedor prorroga ou lança com a #103 aberta e o limite nas notas |
| A não qualificado, ou um critério obrigatório dele sem prova | Bloqueia. Corrigir e requalificar |
| B iniciado, com falha material do SAWE ou critério não atendido | Bloqueia. Não é falta de ocasião |
| B parado por fator externo, sem violação do SAWE | Registrado como bloqueado e retomável. Os oito critérios não estão atendidos. Se persistir, o caso vai ao mantenedor, sem exceção presumida |
| Efeito sem autorização ou repetido, trabalho perdido, estado falso, dado privado exposto ou efeito incerto ignorado | Bloqueia e interrompe os efeitos afetados. Nenhuma ressalva nas notas substitui a correção |

**Os demais gates:** a conclusão da SEP-0004 pelo §7 dela; o §3, item 5; a wheel qualificada; CI, formal e Compatibility verdes no commit do merge; e o destino de cada item registrado na #125.

Lançar pela segunda linha não qualifica o B, não fecha a #103 e não muda a 1.0.0.

## 9. Critérios

### 9.1 Piloto A

| ID | Exigido |
| --- | --- |
| PQ-1 | A wheel instalada é a da candidata qualificada, com commit, versão e SHA-256 no registro |
| PQ-2 | A PR é elegível (§7.1), e o revisor técnico usa o OpenCode |
| PQ-3 | O papel que coordena lê, acompanha e registra o que pode, sem perguntas. Os comandos proibidos são negados. A sessão distingue o agente esperado de outro. São as perguntas 1 a 3 do [§9 do E3b](../sep-0004/especificacao-e3b.md#9-depois-do-merge-o-piloto), sem poder novo para o papel; a 4, o tempo de leitura da sessão, é medida e registrada |
| PQ-4 | O modelo não listado e o terminal fora do Run são recusados sem operação nem tentativa nova. O `track` antes de publicar não fecha o parecer. A primeira autorização vence de fato e não publica. Uma nova, exata e independente, publica uma só vez. A releitura confirma a entrega, **e** a operação termina `committed` com o objetivo `proven` |
| PQ-5 | Nenhum `DIFFERENT` que viole contrato, autorização, isolamento, integridade ou a regra de não repetir efeito: esse bloqueia, e nenhuma explicação o dispensa. Os outros são corrigidos ou explicados, com aceite do mantenedor. `NO PROOF` só fica no que é contingente: a #114 (§9.2) e as consultas `run-list`, `run-show` e `inbox`. Cada um traz o risco, os testes que existem, o limite e o aceite do mantenedor. Nunca em PQ-3 ou PQ-4 |
| PQ-6 | O registro separa `OK`, `DIFFERENT`, `NO PROOF`, explicação, efeito observado e conclusão. Fica na #120 e na #125, sem caminhos, contas, tokens, textos crus de outros programas ou conteúdo do journal |

`delivery: confirmed` diz que a entrega foi vista. Sozinho, não prova que a operação terminou nos termos do contrato. O `piloto-parecer.py` marca `OK` com a entrega confirmada e só mostra o estado; até o RC-Q06, quem lê o relatório confere o estado.

### 9.2 A #114

Nenhuma recusa do Orca é provocada. A operação histórica citada na #125 serve só se ainda existir, estiver `uncertain` e o Orca provar que nada iniciou. `grants settle` pede a autorização humana e, na dúvida, não grava nada.

Outro despacho no mesmo alvo só acontece por necessidade do projeto, com autorização própria. Cada critério da issue sem caso real sai como `NO PROOF`. O mantenedor decide se aceita os testes simulados, e o registro diz que foi um aceite, e não uma prova real.

### 9.3 Piloto B

Os oito critérios da [SEP-0001, §7.2](../../architecture/sep/sep-0001-escopo-1.0.0.md#72-v1-05b-posterior), com o registro na #103. São três efeitos autorizados em separado, com recálculo do plano e releitura. Um bloqueio explicado é um resultado intermediário legítimo, mas não prova os oito. O merge não é forçado para produzir evidência: registra-se o desfecho real.

## 10. O que foi conferido

| Pergunta | Resultado | Como |
| --- | --- | --- |
| O passo guiado aceita um conjunto de permissões no perfil? | A correção guiada, sim: é despachada e guarda o conjunto e o fundamento. Sem o conjunto na autorização ou na worktree, nada inicia nem é gravado. A reavaliação com um conjunto passou a ser testada na PR da candidata (RC-Q01) | Protótipo descartável, em `c3c8ab0`, com Orca e GitHub **simulados** |
| `next` entre a proposta e a confirmação a invalida? | Sim | `test_g2_22`, já em `main` |
| A `1.1.0` lê um journal desta versão? | Sim, nos casos cobertos: chamada não enviada e operação reaberta (CP-19) | Compatibility, com journals de teste |

**Não provado:** nada disto rodou em Orca, OpenCode ou GitHub reais. O upgrade e o retorno num journal real também não.

## 11. O que a PR da `1.2.0rc1` tem de trazer

A PR da candidata reaproveita as fixtures, as tabelas e os gates que existem, sem um subsistema de testes novo. Se algum item exigir mudar `src/`, o Arquiteto para e pede a decisão do mantenedor.

| ID | Exigido |
| --- | --- |
| RC-Q01 | Teste do ciclo guiado inteiro com conjuntos de permissões: correção, reavaliação, publicação separada, releituras, fundamento e recálculo. Workers e GitHub simulados |
| RC-Q02 | Recusa sem tentativa nem efeito: autorização sem o conjunto, conjunto ausente ou diferente na worktree, autorização ou confirmação que não corresponde à proposta |
| RC-Q03 | `next` invalida a proposta: manter o `test_g2_22` e cobrir a ordem no roteiro combinado |
| RC-Q04 | O registro mostra a wheel e a versão realmente usadas por cada host, comando e roteiro, as versões das ferramentas e os digests do perfil, do catálogo e das regras, sem dados privados |
| RC-Q05 | O roteiro do piloto B, supervisionado: confirmação humana, conferência de HEAD e base, um só escritor, interrupção e retomada, recusa sem tentativa, verificação de efeitos e nenhuma repetição de chamada incerta |
| RC-Q06 | Os relatórios separam a entrega vista do estado qualificado. Um relato inválido ou incompleto nunca sai como sucesso |
| RC-Q07 | O procedimento do §5, com a compatibilidade com o journal da `1.1.0`, exercitado em cópia ou dados de teste antes de qualquer efeito real |
| RC-Q08 | O gate completo: `build_wheel.sh`, `same_code.py`, `wheel_checks.py`, `wheel_surface.py`, suíte com OPA, formal com TLC, CI e Compatibility. Nenhum worker real em CI |

O teste de versão exige notas e caminho de volta com o nome exato da versão. A PR os escreve para a candidata.

**Onde está cada um.** O resultado das execuções fica na PR, não aqui.

| ID | Onde |
| --- | --- |
| RC-Q01 a RC-Q03 | `tests/test_guided_permissions.py`; a ordem do `next` também em `tests/test_pilot_guided_script.py` |
| RC-Q04 | `identidade` em [`piloto-e3b.py`](../sep-0004/piloto-e3b.py), usada pelos três roteiros: `--wheel-sha256` é obrigatório, e o roteiro para se a instalação for outra |
| RC-Q05 | [`piloto-guiado.py`](../sep-0004/piloto-guiado.py) e `tests/test_pilot_guided_script.py` |
| RC-Q06 | A última linha dos relatórios, `CONCLUSION`, e `tests/test_pilot_script.py`, `tests/test_pilot_review_script.py` e `tests/test_pilot_guided_script.py` |
| RC-Q07 | CP-21 a CP-23 em `tests/test_compatibility.py` e o [README](../../../README.md#moving-between-versions) |
| RC-Q08 | CI, Compatibility e [`docs/specs/release/`](../release/build_wheel.sh) |

**O que os roteiros garantem**, depois da revisão da [#157](https://github.com/A11yDevs/sawe/pull/157):

| Achado | Regra |
| --- | --- |
| R157-01 | Toda ação confere a instalação: de onde vêm `sawe`, `sawe_dev` e `sawe_orca`, cada arquivo deles e os comandos `sawe` e `sawe-role` do PATH, com o Python que os roda. Na dúvida, para. O piloto do papel confere também qual `sawe-role` o OpenCode encontra |
| R157-02 | Uma operação só é do piloto se tem a autorização que ele usou, e então capacidade, alvo, perfil, parâmetros e recibo têm de ser os pedidos. Sem isso, ou com mais de uma, não há prova |
| R157-03 | A limpeza só retira o que o piloto escreveu onde não havia nada e que não mudou desde então, e só com o fim de todo worker daquela worktree confirmado pelo Orca, antes da pergunta **e de novo depois da resposta**. Na dúvida, não retira. O que já estava lá fica |
| R157-04 | Cada piloto tem a lista do que é obrigatório. O que não foi feito, autorizado ou visto sai como `NO PROOF`, e a conclusão o nomeia |
| R157-05 | O SAWE grava a chamada antes de enviá-la. Entrega vista na PR: publicada. Chamada gravada sem entrega vista: incerta, nunca repetida. Nenhuma chamada, ou gravada como não enviada: pode ser pedida de novo, com outro "yes" |

**Precondição da limpeza: uso exclusivo da worktree.** De quando o roteiro começa a limpar até ele terminar, ninguém despacha para aquela worktree. A segunda verificação fecha a espera pela pessoa, mas entre ela e a retirada resta um instante que o roteiro não consegue bloquear.

**Limitações aceitas pelo mantenedor em 28/12/2026**, a reavaliar com a experiência dos pilotos:

- **Integridade da instalação.** A conferência pega troca, mistura e alteração, mas não a adulteração deliberada dos próprios registros do `pip`. O modelo de confiança supõe um ambiente controlado pelo mantenedor. Ela não é uma garantia de segurança contra processos com acesso a esse ambiente.
- **Sessões do OpenCode abertas fora do SAWE.** O fim dos workers é **verificado** com o Orca. O fim dessas sessões é só **declarado** pelo operador, e a declaração não é evidência de verificação automática. Sem ela, a limpeza não acontece.

**Limite do roteiro do piloto B:** para pedir a autorização exata, ele usa funções internas de `sawe_orca.grants`, porque não há comando que escreva a de um passo guiado. Isso evitou mudar `src/`, e prende o roteiro à wheel que ele confere.

## 12. Sequência

| # | Passo | Quem |
| --- | --- | --- |
| 1 | Merge da [#156](https://github.com/A11yDevs/sawe/pull/156): feito em 28/12/2026 | Mantenedor |
| 2 | Sincronizar as issues (§13): feito em 28/12/2026 | Arquiteto, com o aval do mantenedor |
| 3 | PR da `1.2.0rc1`, com o §11: feito em 28/12/2026, na [#157](https://github.com/A11yDevs/sawe/pull/157) (`515be2f`) | Arquiteto prepara; mantenedor mescla |
| 4 | Qualificação da wheel: feita em 28/12/2026, SHA-256 `2331e29b3380eec24e3c8b03a6aaec9d674f6d0fc01fd5068c5e007b3cebefba`. Tag | Arquiteto qualifica; mantenedor cria a tag |
| 5 | Revalidação dos trabalhos do Toolbox, sem esperar o fim da BHS (D-120-21) | Mantenedor e Arquiteto |
| 6 | Ativação (§5), que marca T0, e a issue 359 até a PR (§15) | Mantenedor |
| 7 | Piloto A e pareceres arquiteturais do fluxo normal, até o B ou o limite da janela | Mantenedor |
| 8 | Se preciso, correção e candidata nova (§4) | Arquiteto prepara; mantenedor mescla e decide a evidência |
| 9 | Decisão do §8. PR da 1.2.0, qualificação, tag e release | Arquiteto prepara; mantenedor decide e publica |

Os passos 1 a 4 não tocam o Toolbox.

## 13. Sincronização das issues

Feita em 28/12/2026, com o aval do mantenedor. Nenhuma issue foi fechada por isto. O texto da #155 é anterior à D-120-21, que vale no lugar de "depois da BHS".

| Issue | Texto |
| --- | --- |
| #103, no corpo | "**Quando:** na primeira PR elegível de `A11yDevs/acessilia-toolbox` em que um parecer arquitetural tenha achado bloqueante legítimo e corrigível, com a versão publicada ou com uma candidata qualificada (V1-D10). **Aceite:** os oito critérios da SEP-0001 §7.2. A janela e o registro seguem a qualificação operacional da 1.2.0. Esta issue não fecha por prazo nem por decisão de lançar com ressalva." |
| #155, no corpo | "**Agora:** a 1.2.0 passa por uma candidata. O próximo passo é a PR da `1.2.0rc1`; os pilotos vêm depois da BHS, com a wheel qualificada. Não instale a partir da `main` para o piloto. Esta orientação substitui as seções 'Próximo passo' e 'Prompt para o próximo agente'." |
| #125, em comentário | "A 1.2.0 será qualificada com a `1.2.0rc1`. #115, #117 e #120 dependem do piloto A; a #114, de um caso real ou do aceite do mantenedor; a #103, do piloto B. Nenhum item foi cancelado." |

## 14. Fora de escopo

Despacho autônomo, merge automático, mais de um passo guiado por vez, `A11yDevs/acessilia` como alvo e mudança nos critérios da SEP-0004.

## 15. O primeiro trabalho: da issue 359 ao merge

### 15.1 Elegibilidade, reavaliada em 28/12/2026

A issue pode começar. **A PR dela só é elegível ou não quando existir**, porque uma das condições depende do que mudar.

| Condição (§7.1) | A 359 | Situação |
| --- | --- | --- |
| 1. Necessidade real | Bug de acessibilidade, de urgência média, medido num documento real | Atende, com a prioridade confirmada pelo mantenedor |
| 1. Pediria parecer arquitetural sem o piloto | No [perfil de referência](../../../integration/profiles/acessilia-toolbox-observe.json), uma correção (`fix`) só dispensa esse parecer se a PR trouxer a linha `Architectural impact: none` e nada a contradisser: mudar `contract/`, `schemas/`, `capabilities/` ou `docs/openapi.json`, ou quebrar compatibilidade. Sem a linha, o parecer continua no ciclo | **Em aberto** até a PR existir: ver §15.4 |
| 2. Fora do caminho crítico | Sem milestone. Durante a BHS, a homologação segue `release/0.3.0`, e `develop` fica livre | Atende, com a base `develop` |
| 3. Sem trabalho em andamento | Sem responsável e sem PR conhecida | Atende, a confirmar no começo |
| 4 e 5. Branch, CI e perfil | Dependem da PR e do perfil em uso | Conferir na PR |
| 6. Segue sem o SAWE | Sim | Atende |

**Para não interferir na 0.3.0:** a PR não vai para `release/0.3.0` nem muda `docs/release-notes-0.3.0.md`. Se a BHS precisar desta mesma correção, o trabalho para aqui e segue pelo fluxo da release, sem o SAWE.

**A condição em aberto não se resolve por conveniência.** Ninguém muda contrato nem declara impacto para a PR caber no piloto. A busca pelas fórmulas recusadas está descrita na documentação de `document.export.pdf_ua@2`, e mudar o seu resultado pode ser impacto arquitetural de verdade: quem diz é a mudança feita. Se ela não pedir o parecer, a PR segue o fluxo normal, a evidência complementar vale, e os pilotos esperam outra PR.

### 15.2 O que o SAWE faz a partir de uma issue

Conferido com Orca, OpenCode e GitHub **simulados**, sem mudança em `src/`:

- `worker dispatch` aceita a issue para `implementation`, com autorização exata. `operation track` descobre a PR que o desenvolvedor abriu, confere HEAD e relatório, e termina a operação `committed`, com o objetivo `proven`.
- `sawe context` lê a issue e a PR. **`next` e `plan` só respondem quando há PR.** Antes dela, a coordenação é do mantenedor, com `context` e `track`. O papel que coordena entra com a PR, no piloto A.
- Nenhum comando escreve a autorização de uma implementação. O [`piloto-implementacao.py`](../sep-0004/piloto-implementacao.py) a mostra e pede o `AUTHORIZE`, com o mesmo código do `piloto-guiado.py` e o mesmo limite do §11.

### 15.3 A sequência

| # | Passo | Com o quê | Quem decide |
| --- | --- | --- | --- |
| 1 | Ativar a candidata (§5). **T0 começa aqui**, e a janela do §7.3 também | Wheel qualificada | Mantenedor |
| 2 | Tarefa do desenvolvedor no Orca, numa worktree dele, a partir de `develop` | `piloto-implementacao.py prepare` | Mantenedor |
| 3 | Permissões, autorização e despacho de **um** desenvolvedor | `piloto-implementacao.py continue` | "yes" a cada efeito e um `AUTHORIZE` |
| 4 | Implementação, push, PR para `develop` e relatório | O desenvolvedor, no Orca | — |
| 5 | Verificar a entrega: PR, HEAD, relatório, `committed` e `proven` | O mesmo `continue` | — |
| 6 | **Parada: a PR é elegível?** Antes de qualquer parecer, com a CI verde | §7.1 | Arquiteto analisa; mantenedor decide |
| 7 | Piloto A: parecer técnico e papel que coordena | `piloto-parecer.py` e `piloto-e3b.py` | §6, passos 1 a 3 |
| 8 | Parecer arquitetural, com veredito livre | Fluxo normal, com autorização própria | §6, passo 4 |
| 9 | Só com bloqueio legítimo e corrigível: piloto B | `piloto-guiado.py` | §6, passos 6 a 9 |
| 10 | Decisão de merge. Depois dele, a issue é fechada à mão, porque a base não é `main` | — | Mantenedor |

**Independência.** Desenvolvedor, revisor técnico e arquiteto têm tarefas, sessões e worktrees diferentes. Nenhum deles sabe do piloto, da janela ou do interesse num bloqueio. Quem implementou não dá parecer. O texto da tarefa não pede defeito, nem antecipa achados. Um defeito visto na entrega é corrigido, e não deixado para o parecer.

**Quando parar.** Despacho sem recibo, operação `uncertain`, entrega não provada, outra pessoa na mesma worktree ou a 0.3.0 precisando do mesmo arquivo. O despacho nunca é repetido na dúvida.

**Registro.** O relatório do `piloto-implementacao.py` vai para a #125 como evidência complementar. Uma falha nele é tratada como a de um piloto (§4): material, ela para o fluxo e gera a candidata seguinte.

### 15.4 O que aconteceu, em 28/12/2026

Lido da saída do roteiro na máquina do mantenedor e do GitHub.

- **Entrega provada.** Um desenvolvedor, despachado pela candidata desde a issue, abriu a [PR 393](https://github.com/A11yDevs/acessilia-toolbox/pull/393) para `develop` (HEAD `b0ed648`). A operação terminou `committed`, com o objetivo `proven`, e a CI não teve falhas. As permissões foram retiradas da worktree.
- **Ambiente.** Na primeira leitura a entrega ficou sem prova: o validador ACP do perfil roda no Python do SAWE, e faltava `jsonschema` no ambiente novo. Com ele instalado, a mesma sessão bastou, sem outro despacho. A wheel e os arquivos do SAWE não mudaram.
- **Achado sobre o SAWE, não material.** `operation track` não disse que o validador não rodou: `notes` veio vazio, e só `sawe context` mostra essa fonte. Nada foi aceito por engano. A melhoria fica para depois dos pilotos.
- **Impacto arquitetural.** A PR não traz a linha de impacto, e o SAWE o deu como `unknown`: pela regra do perfil de referência, o parecer arquitetural continua no ciclo. Se a PR entra no piloto A, quem decide é o mantenedor.

## 16. A `1.2.0rc2`

### 16.1 A falha da `1.2.0rc1`

Lido da saída do roteiro na máquina do mantenedor, do que o SAWE gravou da chamada e do GitHub, em 28/12/2026.

- **O que houve.** No piloto A, na [PR 393](https://github.com/A11yDevs/acessilia-toolbox/pull/393) do Toolbox, o parecer técnico foi despachado, acompanhado e autorizado de novo, mas não publicado. O GitHub respondeu `HTTP 403`. Nada chegou à PR.
- **Causa.** O pedido ia sem `User-Agent`, que o [GitHub exige](https://docs.github.com/en/rest/using-the-rest-api/getting-started-with-the-rest-api#user-agent). Até a `1.1.0`, a biblioteca usada o acrescentava. A #115 trocou essa biblioteca, para abrir a conexão antes de reservar a chamada, e a nova não o acrescenta. Um pedido de leitura na mesma máquina confirmou: 403 sem o cabeçalho, 200 com ele.
- **Por que passou.** Os testes simulavam a resposta do GitHub e conferiam os cabeçalhos que o SAWE escreve, não os que ele deixa de enviar.
- **O que funcionou.** O SAWE gravou a chamada como incerta e não a repetiu.

### 16.2 A correção

Um cabeçalho em `src/sawe_orca/review_transport.py` e um teste que lê os bytes enviados por uma conexão TLS local. Fora de `src/`, o `piloto-parecer.py` passa a mostrar o motivo gravado, em vez de "no readable answer". Nada muda em autorização, despacho, permissões, planejamento ou journal.

### 16.3 O que fica da evidência (D-120-19)

Análise do Arquiteto. **Quem decide é o mantenedor.**

| Critério | Com a `1.2.0rc1` | Com a `1.2.0rc2` |
| --- | --- | --- |
| PQ-1, identidade | Registrada | Refazer: a wheel é outra |
| PQ-2, PR e revisor no OpenCode | Atendido | Refazer, com o parecer que for publicado |
| PQ-3, papel que coordena | Só a preparação rodou | Fazer inteiro |
| PQ-4, recusas da #116 | `OK`, sem operação nova | O caminho mudou só na publicação, mas o roteiro as repete |
| PQ-4, `track` antes de publicar (#117) | `OK`: não fechou o parecer | Refazer: só vale com a publicação que vem depois |
| PQ-4, publicação e releitura | **Falhou** | Fazer inteiro, de um despacho novo até `committed` e `proven` |
| #119, permissões em vigor e registro | `OK` | O roteiro repete |
| Entrega da issue 359 (§15) | Provada; evidência complementar | Vale: não passa pela publicação do SAWE |
| Piloto B | Não começou | Inteiro na `1.2.0rc2` |

A operação da `1.2.0rc1` fica como está, com a chamada incerta. Ela não é encerrada à força, e o seu parecer não é publicado pelo SAWE. T0 e a contagem do §7.3 não reiniciam.

**Intervenção manual a registrar.** O agente revisor deixou um `find` em segundo plano, que atrasou o fim do worker. O comando terminou sem que o parecer mudasse (mesmo SHA-256 antes e depois).

### 16.4 O trabalho do Toolbox

O parecer da PR 393 não bloqueia e traz cinco achados. Ele segue pelo fluxo normal do Toolbox (§4). O novo parecer técnico, com a `1.2.0rc2`, precisa de um motivo próprio: um HEAD novo da PR 393, se o mantenedor pedir as correções, ou outra PR elegível. O mesmo HEAD não é revisto de novo só para completar o piloto.

### 16.5 O que aconteceu com a `1.2.0rc2`, em 28/12/2026

Lido da saída dos roteiros na máquina do mantenedor e do GitHub.

- **Ativação.** A wheel qualificada foi instalada em ambiente próprio e ativada às 17:44 (UTC).
- **O parecer da `1.2.0rc1`.** O mantenedor o publicou à mão, como comentário na PR 393, e pediu a correção dos cinco achados.
- **Correção despachada pelo SAWE; evidência complementar.** O [`piloto-correcao.py`](../sep-0004/piloto-correcao.py) despacha a correção de achados que não bloqueiam, sem o ciclo guiado. Um desenvolvedor entregou um HEAD novo e o relatório. A operação terminou `committed`, com o objetivo `proven`, e as permissões foram retiradas. O `next` ficou em `reconciliation`, por causa da chamada incerta da `1.2.0rc1`.
- **Parecer publicado por engano.** Um parecer do Arquiteto, feito fora do SAWE, chegou à PR 393 depois da correção. Ele não é evidência de nenhum piloto. Se conta para o §7.3, decide o mantenedor.
- **Piloto A, parecer.** Recusas da #115, #116 e #118 `OK`, sem operação nova. O terminal comum do macOS deu `NO PROOF`: de um terminal que o Orca não conhece, o SAWE não sabe dizer que está fora do Run. Num terminal novo do Orca, a recusa foi `TERMINAL_NOT_OF_RUN`. O revisor foi despachado.
- **Piloto A, papel. Falhou no PQ-3.** O papel leu, registrou e teve os comandos proibidos negados, sem perguntas. Mas um pedido do agente `build` foi aceito como de quem é desconhecido. Pelo §4, o piloto parou.

## 17. A `1.2.0rc3`

### 17.1 A falha da `1.2.0rc2`

- **Causa.** `sawe-role` lia quem pede em `opencode session export`. O OpenCode 2.6.7 omite dali a mensagem que ainda não terminou, e o comando que pede está sempre numa delas.
- **O que acontece.** Reproduzido num OpenCode 2.6.7 real, com um modelo simulado:

| Quem pede, sendo `coordinator` o esperado | `1.2.0rc2` | `1.2.0rc3` |
| --- | --- | --- |
| `build`, na primeira mensagem | desconhecido, e registra | outro, e recusa |
| `coordinator`, na primeira mensagem | desconhecido | esperado |
| `build`, depois de `coordinator` na mesma sessão | **esperado, e registra** | outro, e recusa |
| `coordinator`, depois de `build` na mesma sessão | outro, e recusa | esperado |

- **Alcance.** Só os registros de `sawe-role` no journal. Nenhum efeito externo passa por ele.
- **Por que passou.** Os testes simulavam um `export` com a mensagem em andamento. O E3b dizia que isso não estava provado, e deixava a pergunta para o piloto.

### 17.2 A correção

Em `src/`, só a função `acting` de `src/sawe_orca/opencode.py`: lê a última mensagem gerada com `opencode api get /api/session/ID/message`. Sem conseguir ler, a resposta continua a ser desconhecido. O OpenCode chama essa rota de experimental. Os testes passam a simular o `export` como ele é.

Nos roteiros:

- `piloto-e3b.py` chama `run-show --id`, como o Orca pede, e mede a leitura nova.
- `piloto-parecer.py outside` pede um terminal novo do Orca, e pode ser refeito até a publicação.
- `piloto-parecer.py adopt` continua, com a candidata nova, um parecer já despachado. Só aceita a troca da wheel, e o relatório diz o que foi visto com cada uma.

### 17.3 O que fica da evidência (D-120-19)

Análise do Arquiteto. **Quem decide é o mantenedor**, e o merge desta seção a ratifica.

| Critério | Com a `1.2.0rc2` | Com a `1.2.0rc3` |
| --- | --- | --- |
| PQ-1, identidade | Registrada | Refazer: a wheel é outra |
| PQ-2, PR e revisor no OpenCode | Revisor despachado | Vale o mesmo parecer, publicado pela `1.2.0rc3` |
| PQ-3, papel que coordena | **Falhou** | Fazer inteiro |
| PQ-4, recusas da #116 | `OK` | O código não mudou. Refazer só a do terminal, para o relatório não ficar em `NO PROOF` |
| PQ-4, `track`, vencimento, publicação e releitura | Não chegou a ser feito | Fazer inteiro |
| Correção da PR 393 | Provada; evidência complementar | Vale |
| Piloto B | Não começou | Inteiro na `1.2.0rc3` |

**Por que o parecer despachado é aproveitado.** Despacho, `track`, autorização e publicação são os mesmos bytes nas duas wheels, e nada da `1.2.0rc2` é publicado. Despachar outro revisor para o mesmo HEAD, só para completar o piloto, é o que o §16.4 não aceita. O relatório separa o que cada candidata mostrou.

T0 e a contagem do §7.3 não reiniciam.

### 17.4 O que aconteceu com a `1.2.0rc3`, em 28/12/2026

Lido da saída dos roteiros na máquina do mantenedor, das sessões do OpenCode e do GitHub.

- **Qualificação e ativação.** Wheel `caadae77…8dab67ae`, do commit `e8a1196`, com só `sawe_orca/opencode.py` diferente da anterior. Ativada às 20:10 (UTC), com a cópia do journal conferida e lida pelas duas versões.
- **PQ-3, atendido.** O agente do papel foi reconhecido. O `build` foi recusado numa sessão nova e também na sessão que era do agente do papel. Uma linha do roteiro ficou em `NO PROOF`, porque ele não achou a sessão nova quando a procurou, por motivo não determinado. A leitura das sessões gravadas mostrou a recusa.
- **PQ-4, atendido.** A recusa do terminal foi refeita com `OK`. O `track` não fechou o parecer, a autorização vencida foi recusada, e uma nova publicou o [parecer](https://github.com/A11yDevs/acessilia-toolbox/pull/393#pullrequestreview-6536056779) às 20:26 (UTC). A operação terminou `committed`, com o objetivo `proven`.
- **Resultado do parecer.** Sem bloqueios. O piloto B não tem ocasião por ele.
- **Independência.** O revisor leu na PR o parecer do Arquiteto publicado por engano (§16.5) e confirmou um achado dele. Os achados do revisor são próprios, mas ele não trabalhou sem conhecer o outro parecer.
- **Sem prova.** A #114, porque o Orca não recusou nenhum despacho, e a `inbox`, porque não havia mensagem por ler. São os casos que o PQ-5 admite.
- **Conclusão do Arquiteto.** O piloto A atende aos seus critérios. O aceite dos `NO PROOF` é do mantenedor.

T0 não mudou. Total acumulado do §7.3: 0 PRs, porque falta o parecer arquitetural da PR 393.

## 18. A `1.2.0rc4`

### 18.1 O que a `1.2.0rc3` não conseguiu

O parecer arquitetural da PR 393, despachado e [publicado](https://github.com/A11yDevs/acessilia-toolbox/pull/393#pullrequestreview-6536877875) pelo SAWE em 28/12/2026 às 21:43 (UTC), bloqueou por um defeito real, o AR-02. O pedido ao Arquiteto não mencionava o piloto nem o que se esperava do parecer. É uma ocasião legítima para o piloto B (§7.2), mas a `1.2.0rc3` não planeja nada para essa PR, porque duas operações ficaram abertas:

- **Sem saída para uma publicação em dúvida.** A operação do parecer da `1.2.0rc1`, cuja chamada o GitHub recusou com `HTTP 403`, não podia terminar por nenhum caminho: a chamada não se repete, nada prova o que ela fez, e `operation close` recusava por causa dela. O planejamento se abstém enquanto houver operação aberta na PR.
- **O mesmo modelo tomado por dois.** Pedido `gemini-4-neon-high`, o Orca respondeu ter lançado `gemini-4-neon` com esforço `high`. O SAWE comparou só os nomes, e a operação do parecer arquitetural, com o objetivo `proven`, não terminou.

O segundo caso erra para o lado seguro. O primeiro também, mas sem saída.

### 18.2 A correção

- `sawe operation close OP --unanswered CHAMADA`, com autorização escrita por `grants settle` ([regras](../../architecture/f06-planning-shadow.md#sem-resposta)). A pessoa assume o risco, e o SAWE nunca diz que nada foi publicado.
- `track` compara o modelo com o nome e o esforço que o Orca diz ter lançado. Outro esforço continua a ser divergência.

Em `src/`, mudam `sawe/{managed,journal,cli,composition}.py` e `sawe_orca/{runtime,orca,managed,grants}.py`, e há um módulo novo, `sawe_orca/unanswered.py`. Despacho, permissões, publicação, `grants publish`, políticas, planejamento, `sawe-role` e o formato do journal não mudam.

### 18.3 O que fica da evidência (D-120-19)

Análise do Arquiteto. **Quem decide é o mantenedor**, e o merge desta seção a ratifica.

A mudança toca verificação e journal, e para isso o §4 pede repetir o caminho operacional e as recusas atingidas, nos dois pilotos.

| Critério | Com a `1.2.0rc3` | Com a `1.2.0rc4` |
| --- | --- | --- |
| PQ-1, identidade | Registrada | Refazer: a wheel é outra |
| PQ-2, PR e revisor no OpenCode | Atendido | Vale: despacho e permissões são os mesmos bytes |
| PQ-3, papel que coordena | Atendido | Vale: nada do papel mudou |
| PQ-4, publicação e autorização vencida | Atendido | Vale: são os mesmos bytes |
| PQ-4, `track` e releitura | Atendido | **Repetir** com um `track` real: o da operação do parecer arquitetural, que deve terminar `committed`. A do piloto A já terminou, e o SAWE não julga de novo o que terminou |
| Recusas atingidas | Não havia | `grants settle` sem a palavra e `operation close --unanswered` sem autorização, na operação da `1.2.0rc1`, antes de encerrá-la |
| Parecer arquitetural da PR 393 | Publicado | Vale como ocasião do piloto B e para o §7.3 |
| Piloto B | Não começou | Inteiro na `1.2.0rc4`: despacho, `track`, autorização e publicação são exercidos de novo |

**A operação da `1.2.0rc1` não passa a ser evidência de publicação.** O parecer dela foi publicado à mão, como comentário, e a operação termina `abandoned`.

T0 e a contagem do §7.3 não reiniciam.

### 18.4 O que aconteceu com a `1.2.0rc4`, em 28/12/2026

Lido da saída dos roteiros e do SAWE na máquina do mantenedor, e do GitHub. Horários em UTC.

- **Qualificação e ativação.** Wheel `2e8ff38d…a4ec5c4`, do commit `a1e1819`, sem tag. Ativada com a cópia do journal conferida e o `sawe doctor` sem falhas.
- **O que o §18.3 mandou repetir, feito.** O `track` real da operação do parecer arquitetural terminou `committed`, com o objetivo `proven`. `operation close --unanswered` sem autorização respondeu `authorization_required`, e `grants settle` sem a palavra não escreveu nada. Com a autorização, a operação da `1.2.0rc1` terminou `abandoned`. O piloto A continua atendido.
- **Piloto B, correção.** O mantenedor declarou a ocasião legítima. O plano pediu a correção do AR-02. A confirmação de outra proposta foi recusada, sem operação nova. Um desenvolvedor foi despachado e entregou o commit `faa257f` e o [relatório](https://github.com/A11yDevs/acessilia-toolbox/pull/393#issuecomment-8167789510). A operação terminou `committed`, com o objetivo `proven`, e a CI ficou verde.
- **Piloto B, reavaliação: não aconteceu.** O Orca recusou iniciar o Arquiteto (`task_not_startable`), porque foi dada a tarefa da correção, já concluída. A operação ficou `uncertain`, e o SAWE não repetiu a chamada.
- **A #114, num caso real que ninguém provocou.** Orca provou que nada daquela tentativa começou. O mantenedor autorizou com `grants settle`, e `operation recover --not-started` encerrou a operação como `not_committed`. Não se viu outro despacho no mesmo alvo depois disso.
- **O merge.** A PR 393 foi mesclada às 23:38, por engano do mantenedor, antes da reavaliação. Numa PR mesclada o SAWE não planeja nada, e o ciclo não pode continuar. O AR-02 entrou em `develop` sem o Arquiteto ter confirmado a correção.
- **Falhas na condução, do Arquiteto.** O desenvolvedor recebeu primeiro um texto antigo da tarefa, porque o arquivo novo tinha o mesmo nome. O trabalho foi pausado, e o texto certo, colado na sessão. Depois, as instruções não disseram que a reavaliação precisa de uma tarefa própria, e o roteiro aceitou a que já tinha sido usada. O `piloto-guiado.py` passou a recusá-la. A autorização sempre foi só para o AR-02.

T0 não mudou. Total acumulado do §7.3: 1 PR, com um bloqueio legítimo.

## 19. A `1.2.0`

### 19.1 O piloto B, por critério

| Critério da [SEP-0001, §7.2](../../architecture/sep/sep-0001-escopo-1.0.0.md#72-v1-05b-posterior) | Situação |
| --- | --- |
| 1. Wheel de um commit integrado, em ambiente dedicado | Atendido |
| 2. Work Unit real no Toolbox | Atendido |
| 3. As duas ações planejadas e a publicação, com recálculos | **Não.** Só a correção |
| 4. Reavaliação `committed` e `proven` | **Não** |
| 5. Recusa de propósito, sem tentativa gravada | Atendido |
| 6. Incerteza sem repetição | Atendido: encerrada com prova e autorização |
| 7. `goal_satisfied` ou bloqueio retomável, com o fundamento de cada operação | **Não.** O fundamento da correção foi gravado, mas o ciclo não é retomável |
| 8. Bloqueio sem o achado informado, e correção até a decisão de merge | **Não.** O bloqueio surgiu sem ser informado, mas o merge foi um engano, e não a decisão que encerra o ciclo |

Os oito valem juntos. O piloto B fica como registro parcial, e a #103, aberta.

### 19.2 A decisão

É a quinta linha do §8: o piloto B parou por fator externo, sem violação do SAWE, e o caso foi ao mantenedor. Em 28/12/2026 ele decidiu lançar assim (D-120-23). Motivos: a ocasião é rara, e os pilotos pedem muito trabalho manual. O risco é a reavaliação guiada não ter prova em trabalho em andamento. O que existe são os testes simulados e o ciclo com workers reais na reprodução histórica da 1.0.0. As notas dizem isso.

### 19.3 O que faltava para publicar

1. O merge da PR da 1.2.0. Com ele, o mantenedor aceita também o que o piloto A deixou em `NO PROOF`, a consulta `inbox`, e o piloto supervisionado que o [§7 da SEP-0004](../../architecture/sep/sep-0004-transicoes-declarativas.md#7-conclusão) pede.
2. CI, formal e Compatibility verdes no commit do merge.
3. Wheel construída duas vezes, com o mesmo SHA-256, e `same_code.py` contra a `1.2.0rc4`. É o que faz valer para ela a evidência dos pilotos (§3, item 5).
4. O destino de cada item na #125. Fechar issues é do mantenedor.
5. A tag e a release, do mantenedor.

**Feito em 29/12/2026**, menos o item 4. Wheel `4f33c25a…3a495337`, do commit `901959d`, com o código idêntico ao da `1.2.0rc4`. CI, formal e Compatibility verdes nesse commit. O mantenedor criou a tag anotada `v1.2.0` e a [release](https://github.com/A11yDevs/sawe/releases/tag/v1.2.0), e a wheel baixada dela tem esse SHA-256.
