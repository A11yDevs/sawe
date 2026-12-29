# SEP-0005, fatia C0 — Medidas e distribuição

**Pacotes:** P6 e P7 do [plano da C0](plano-c0.md). **Data:** 29/12/2026. **Protótipo:** [prototipo-c0.md](prototipo-c0.md); o roteiro das medidas, `measure.py`, está no patch dele.
**Relação:** [SEP-0005](../../architecture/sep/sep-0005-reflective-composable-capabilities.pt-br.md), §10.1, RC-11 e RC-18.

## 1. O que se conclui

1. **O CTK não deixa uma capacidade nova mais curta.** O código escrito à mão para expor uma consulta fica igual ou um pouco maior. O ganho é outro: a descrição passa a existir em um só lugar, conferida, e nenhum ponto genérico muda.
2. **A maior parte do custo do SAWE não está na exposição.** Nas três últimas opções públicas, a exposição foi de 5% a 13% das linhas acrescentadas. Lógica e testes são o resto, e o CTK não os reduz.
3. **Não há perda de desempenho medida.** A consulta nova leva o mesmo tempo que o comando de hoje, dentro do ruído.
4. **Um repositório separado custa duas releases por mudança que atravessa a fronteira.** Na C1 quase não há mudanças assim, porque ela não usa o SAWE em runtime (§5).

## 2. Custo de exposição

### 2.1 O que já aconteceu

Linhas acrescentadas em cada mudança. "Exposição" é parser, composição, superfície pública, o seu documento e o seu teste.

| Mudança | Exposição | Lógica em `src/` | Outros testes | Outros textos | Exposição no total |
| --- | ---: | ---: | ---: | ---: | ---: |
| `--not-started` (`e674e31`) | 115 | 304 | 881 | 27 | 9% |
| `--undelivered` (`8b9478e`) | 106 | 348 | 341 | 32 | 13% |
| `--unanswered` (`3ad6f1e`) | 29 | 218 | 210 | 152 | 5% |

A separação é por arquivo, e por isso aproximada. As três são reservadas a uma pessoa, e não entrariam na C1 nem na C2.

### 2.2 Uma capacidade, antes e com o protótipo

| Caso | Hoje | Com o protótipo |
| --- | --- | --- |
| Consulta: `operation show` | 1 linha de parser e 1 em `ACTIONS`; 42 na superfície congelada e 11 no seu documento | 14 linhas: dois tipos, o binding e o descritor |
| Consulta simples: `domain list` | 1 linha de parser e 1 em `ACTIONS`; 13 na superfície | 6 linhas |
| Consulta do segundo domínio | `document inspect`: cerca de 7 linhas de parser na extensão, e nenhuma descrição da resposta | `documents.read@1`: 6 linhas de tipo e descritor |
| Registro local: `operation track` | 2 linhas de parser e 1 em `ACTIONS`; 56 na superfície | **Não medido.** O protótipo só tem consultas |

- **Linhas não são o ganho.** As da superfície congelada são o oráculo de compatibilidade. Elas podem passar a ser geradas do registro, mas continuam no repositório e continuam a ser revisadas.
- **Os tipos do protótipo são incompletos.** Dois campos nulos ficaram sem declarar e o `plan` tem partes abertas. Um tipo completo é maior.

### 2.3 Onde o mesmo contrato é escrito à mão

| | Hoje, para `operation show` | Com o CTK |
| --- | --- | --- |
| Escrito à mão | 5: parser, `ACTIONS`, `surface-1.json`, `public-surface.md` e `coordinator-sawe.json` | 1: tipo e descritor. A classe continua no binding, e o registro recusa a que divergir |
| Pontos genéricos mudados | 2: `cli.py` e `role.py`. Uma opção com lógica nova mudou 3 | 0 |
| Ajuda, reflexão e diagnóstico de entrada | Só a ajuda do `argparse` | Os três, sem linha a mais |

### 2.4 Infraestrutura fixa

O protótipo tem 511 linhas de núcleo e 103 de CLI e SDK. Os testes dele têm 526. A C1 e a C2 ficarão maiores: a estimativa da [issue #170](https://github.com/A11yDevs/sawe/issues/170), de 1.200 a 1.900 linhas nas duas, continua plausível, e nada aqui a confirma.

**Para o RC-18:** esse custo fixo não se paga em linhas no recorte da 1.3.0. Ele se paga se valerem os contratos conferidos, a descoberta por agentes e um segundo consumidor. É uma escolha de qualidade e de reuso, e não de economia.

## 3. Desempenho

Contêiner Linux com 4 núcleos e Python 3.13. São 20 execuções por caso, em rodízio, depois de uma de aquecimento.

| Caso | Mediana (ms) | p95 (ms) | Pico (MB) | Bytes da resposta |
| --- | ---: | ---: | ---: | ---: |
| `python -c pass` | 14 | 17 | 13 | 0 |
| CTK sozinho, `text.trim@1` | 45 | 49 | 17 | 116 |
| CTK sozinho, ajuda | 47 | 63 | 17 | 540 |
| Hoje, `domain list` | 112 | 124 | 27 | 32 |
| CTK com SAWE, `domain.list@1` | 110 | 159 | 25 | 138 |
| Hoje, `plan` | 116 | 122 | 29 | 3.958 |
| CTK com SAWE, `workflow.plan@1` | 113 | 151 | 26 | 4.063 |

- **Os dois lados usam o domínio de exemplo**, e não a `sawe` instalada. Por isso os tempos de hoje são menores que os 184 a 204 ms do plano. A comparação vale entre as linhas desta tabela.
- **A máquina é compartilhada, e o tempo varia com a carga.** Uma medição anterior, com outros processos rodando, deu 58 ms ao CTK sozinho e 126 a 137 ms ao SAWE, dos dois lados. O orçamento abaixo só se confere com a máquina parada.
- **O protótipo é um pouco mais rápido porque monta menos coisa,** sem todos os subcomandos. Isso não é um ganho a prometer.
- **Descoberta:** `reflect.list@1` com 12 capacidades tem 1,3 kB, e `reflect.describe@1` de `workflow.plan@1`, 1,4 kB. A ajuda atual do `plan` tem 1,2 kB, sem descrever a resposta.
- **CI:** o job mais lento do último `main` levou 389 s. Os testes do protótipo levam cerca de 1 s.

**Orçamentos propostos,** no mesmo ambiente e método:

| Medida | Orçamento |
| --- | --- |
| CTK sozinho, uma consulta pura | Mediana de até 60 ms |
| Uma consulta migrada do SAWE | Até 10% acima do comando de hoje |
| CI do SAWE | Até 30 s a mais no job mais lento, por fatia |
| CI do CTK | Até 3 min |
| `reflect.list@1` com as 26 capacidades do inventário | Até 4 kB |

## 4. Nomes, licença e versões

| Item | O que se verificou | Proposta |
| --- | --- | --- |
| Nome no PyPI | `ctk` está ocupado, por um pacote 0.1 sem descrição. `a11ydevs-ctk` e `capability-toolkit` estão livres | Distribuição `a11ydevs-ctk` |
| Módulo Python | Colide com o do pacote ocupado só se os dois forem instalados juntos | `ctk` |
| Repositório `A11yDevs/ctk` | Criado pelo mantenedor em 29/12/2026 | — |
| Licença | O SAWE não tem licença; a Toolbox é MIT | MIT para o CTK, desde o primeiro commit. A do SAWE é decisão à parte |
| Versões | — | `0.x` até a C6, com versão exata em quem consome. A versão do protocolo é outra, e começa em 1 |
| Artefato | O SAWE publica a wheel e o seu SHA-256 em uma release do GitHub | O mesmo. O PyPI fica para quando houver um consumidor externo |

**Sem licença, o SAWE não dá a ninguém o direito de reusar o seu código,** embora seja público. Isso não impede o CTK, se o que for levado do SAWE for do mesmo titular e ele o publicar sob MIT. Isto é uma leitura técnica, e não um parecer jurídico.

## 5. Repositório separado ou módulo isolado

| | Repositório separado | Módulo isolado no SAWE |
| --- | --- | --- |
| Fronteira | Garantida pela distribuição: não há como importar o SAWE | Garantida por um teste de imports |
| Mudança só no núcleo | 1 PR | 1 PR |
| Mudança que atravessa a fronteira | 2 PRs, 1 release do CTK e a troca da versão no SAWE | 1 PR |
| CI | Curta e própria | Cada PR do núcleo roda a suíte do SAWE, de mais de 6 min |
| Reuso pela Toolbox | Direto, com licença própria | Exigiria instalar o SAWE, com `clipspy` |
| Rollback do SAWE | Voltar a wheel, que fixa a versão do CTK | Voltar a wheel |
| Trabalho inicial | Criar repositório, CI, licença, release e regras de contribuição | Nenhum |
| Risco | Protocolo mudando a cada semana, em duas versões | Extração adiada, e a fronteira erodida por conveniência |

**O custo da separação depende de quantas mudanças atravessam a fronteira.** Na C1, só uma: um teste do SAWE que usa o CTK. Na C2, também poucas. Na C3a, muitas, e aí o protocolo já terá passado por duas fatias.

**O SAWE não precisa do CTK em runtime antes da C3a.** Até lá ele é uma dependência só de desenvolvimento. Assim, uma falha no CTK não alcança uma release do SAWE, e parar custa apagar um teste.

**Uma atualização do CTK no SAWE,** da C3a em diante: uma PR que troca a versão exata e o SHA-256, roda a suíte e a comparação de superfície, e entra nas notas. O rollback é a wheel anterior.

**Se der errado:** o núcleo não depende de nada e cabe em poucos arquivos. Trazê-lo de volta para o SAWE como módulo é copiar a pasta, com a mesma licença.

## 6. Limites

- Os números são de uma máquina e de um protótipo. O domínio de software não foi medido.
- O custo de exposição de um registro local e de um efeito não foi medido.
- Os nomes livres no PyPI foram conferidos em 29/12/2026, e não estão reservados.
- O tempo que uma pessoa ou um agente leva para escrever uma capacidade nova não foi medido. A C2 deve fazê-lo, com o segundo domínio.
