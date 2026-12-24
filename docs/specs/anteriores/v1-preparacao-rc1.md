# SAWE: preparação da 1.0.0rc1

> **Registro histórico.** Implementada na [#100](https://github.com/A11yDevs/sawe/pull/100) e publicada na `v1.0.0rc1`. O texto é o entregue ao Developer: branches, commits de base e "propostas" são os daquele dia. O estado vigente está em [current.md](../../architecture/current.md). Pastas `sawe-*/`, `prototipo/` e arquivos `sawe-*` citados não estão no repositório.

**Data:** 22/12/2026. **Autor:** agente Arquiteto. **Destinatários:** agente Developer (Partes A e B), mantenedor (tag) e operador (ensaio).

**Contexto:** épico [#88](https://github.com/A11yDevs/sawe/issues/88), [SEP-0001](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0001-escopo-1.0.0.md) §5, §6.2, §7 e §9.

**Base:** `main@c758bc4`, merge da [#99](https://github.com/A11yDevs/sawe/pull/99).

**Protótipo:** `sawe-rc1/prototipo/` (também em `prototipo.zip`). O `prototipo.patch` é a PR inteira, já ensaiada.

---

## 0. O que é a 1.0.0rc1

É uma versão **candidata**, não uma release. Ela dá nome próprio à wheel que vai ao ensaio de upgrade (#92, Parte B) e ao piloto (#93). Hoje a wheel da `main` se chama `0.9.0`, como a da tag, e o journal do piloto não distinguiria uma da outra.

A preparação não muda código: `src/`, `examples/`, regras e políticas ficam iguais aos de `c758bc4`.

## 1. A ordem

A ordem proposta (rc1, ensaio, piloto) está certa. A razão é a SEP-0001 §9.3: um mesmo commit e a sua wheel são qualificados contra a matriz de compatibilidade e contra o piloto.

| # | Passo | Quem | Entrega |
| --- | --- | --- | --- |
| 1 | PR da candidata (Parte A) | Developer | PR verde |
| 2 | Merge | Mantenedor | ratifica D-RC-1 a D-RC-6 |
| 3 | Qualificação da wheel do commit integrado (Parte B) | Developer | a wheel e o seu SHA-256 |
| 4 | Tag `v1.0.0rc1` | Mantenedor | script pronto |
| 5 | Ensaio sobre journal real | Operador | JSON na #92 |
| 6 | Piloto G-3 | Operador e mantenedor | registro na #93 |
| 7 | 1.0.0 final | PR própria | §6 |

**O que o épico e a SEP exigem, e onde cada item fica:**

| Meta | Situação em `c758bc4` | O que falta |
| --- | --- | --- |
| V1-01, #91 | Código e testes em `main` (#99) | A wheel **candidata** em ambiente limpo: passo 3 |
| V1-02, V1-03, V1-04 (#89, #90) | Em `main` (#95, #96, #97), em fixtures | Nada antes da rc1. A demonstração real está no piloto |
| V1-06, #92 | Parte A em `main` (#98) | Ensaio: passo 5 |
| V1-05, #93 | Preparação em `main` (#97) | Piloto: passo 6 |

Nada do épico bloqueia a rc1. A C2 do piloto pede #91 e #92 concluídas: a #91 pode fechar depois do passo 3, e a #92, depois do passo 5. As issues #89 a #93 continuam abertas, porque as PRs só as referenciam. Fechá-las é do mantenedor.

## 2. O que o ensaio encontrou

- **P-1. Ratificar as D-SP quebra um teste.** O SP-01 exige a palavra "propostas" em `public-surface.md`. A PR precisa ajustar essa linha do teste.
- **P-2. O SHA da wheel é reproduzível entre sistemas, se o `setuptools` for o mesmo.** Três commits que o Developer construiu no macOS deram, no Linux, o mesmo SHA-256. A versão do `setuptools` fica escrita na wheel, e por isso o `build_wheel.sh` a fixa.
- **P-3. O roteiro atual do ensaio constrói outra wheel.** O `ambiente.sh` da #92 parte de `HEAD`, que pode não ser mais o commit qualificado. O roteiro novo, nesta pasta, instala o arquivo qualificado e confere o SHA.
- **P-4. CP-11 é mais rígido que a sua especificação.** Ele falha com qualquer catálogo, contrato ou regra novo, embora só a mudança de um identificador antigo seja proibida.
- **P-5. CP-17 não confere a versão da candidata.** Com a wheel errada instalada, ele passava.
- **P-6. Um GitHub Release da rc1, mesmo como *pre-release*, dispara o workflow de macOS** (`release: published`).

## 3. Decisões (propostas pelo Arquiteto; ratificadas no merge da Parte A)

- **D-RC-1. Candidata não é release.** A versão é `1.0.0rc1`. A última tag publicada continua `v0.9.0`, e a estabilidade da superfície pública começa na `1.0.0`.
- **D-RC-2. Código congelado até o fim do piloto.** Do merge da candidata ao fim do piloto, `src/`, `examples/` e `pyproject.toml` não mudam em `main`. Se `src/` precisar mudar, sai a `1.0.0rc2`, e qualificação, ensaio e piloto se repetem. Isso completa a D-G3-3, que só falava em repetir o piloto.
- **D-RC-3. Tag anotada `v1.0.0rc1`, sem GitHub Release.** Recomendo cortá-la depois da qualificação. A SEP-0001 §3.4 diz que o fundamento gravado é verificável contra "a tag e a wheel daquela versão". *Alternativa:* não cortar e registrar "sem tag", que a C3 do G-3 aceita.
- **D-RC-4. Uma só wheel.** O arquivo qualificado, identificado pelo SHA-256, é o instalado no ensaio e no piloto. Nenhum host a reconstrói.
- **D-RC-5. CP-11 admite acréscimos.** Ele passa a exigir os identificadores da 0.9.0 idênticos e o `@2` presente.
- **D-RC-6. A evidência da candidata vale para a 1.0.0 se o código for idêntico.** A final muda só versão, documentação e testes de documentação, e `same_code.py` prova que os arquivos dos pacotes são os mesmos, byte a byte. *Alternativa:* repetir ensaio e piloto sobre a wheel final, que é a leitura mais literal da SEP-0001 §9.3 e custa mais três operações reais.

## 4. Parte A: a PR

Exatamente oito arquivos. O `prototipo.patch` traz o texto proposto de cada um.

| Arquivo | Mudança |
| --- | --- |
| `pyproject.toml` | Só `version = "1.0.0rc1"` |
| `README.md` | Em "Open work", o que falta à 1.0.0. Em "Versions", um parágrafo sobre a candidata. Na entrada "1.0.0" de "Moving between versions", o nome dela |
| `docs/architecture/README.md` | D-SP ratificadas; situação do #88 |
| `docs/architecture/current.md` | Linha `main` em `c758bc4`, com #94 a #99; D-SP ratificadas; D-RC-1 a D-RC-6 como propostas, no fim da seção de compatibilidade |
| `docs/architecture/public-surface.md` | D-SP-1 e D-SP-3 a D-SP-8 "ratificadas pelo mantenedor no merge da #99 (22/12/2026)". A D-SP-2 não muda |
| `docs/architecture/roadmap.md` | G-1, G-2 e a preparação do G-3 em `main`; próximos marcos: ensaio e piloto |
| `tests/test_public_surface.py` | SP-01: exige a frase da ratificação e recusa "proposta" na tabela |
| `tests/test_compatibility.py` | CP-11 (D-RC-5); CP-17 confere a versão da candidata com a do `pyproject.toml`; CP-18 exige `1.0.0rc1` na entrada "1.0.0" |

**Regras do texto:**
- "not released yet" (README) e "a 1.0.0 ainda não foi lançada" (`public-surface.md`) ficam.
- A documentação não diz se a tag `v1.0.0rc1` existe. Assim, cortá-la não exige outra PR; o registro vai para o #88.
- Não se escreve que V1-01, V1-05 ou V1-06 está cumprida.
- Só se citam SHAs que já existem.

### Matriz de aceite

| ID | Exigido |
| --- | --- |
| RC-01 | O diff contra `c758bc4` tem exatamente os oito arquivos; em `pyproject.toml`, uma linha |
| RC-02 | Diff vazio em `src/`, `examples/`, `integration/`, `tests/fixtures/`, `tests/compat/`, `.github/`, `AGENTS.md` e `docs/architecture/sep/` |
| RC-03 | Nenhuma D-SP como proposta em `docs/`; D-SP-2 continua "decidida pelo mantenedor em 22/12/2026" |
| RC-04 | `v0.9.0` continua como última tag; as duas frases de "não lançada" ficam |
| RC-05 | D-RC-1 a D-RC-6 aparecem como propostas |
| RC-06 | CP-11 passa com um identificador acrescentado e falha com um da 0.9.0 alterado ou com o `@2` ausente |
| RC-07 | CP-17 falha se a wheel instalada não tiver a versão do `pyproject.toml` |
| RC-08 | A contagem da suíte é a mesma da `main`: nenhum teste entra ou sai |
| RC-09 | `same_code.py` entre a wheel de `c758bc4` e a do HEAD da PR: código idêntico |

**Mutações**, cada uma pega por um teste: `@1` alterado; `@2` removido; um `.clp` alterado; a wheel de `c758bc4` instalada como candidata; uma D-SP de volta a "proposta"; "not released yet" removido. Um catálogo `@3` acrescentado tem de **passar**.

**Gates:**

```
SAWE_REQUIRE_OPA=1 PYTHONPATH=src:tests:examples/documents python -m pytest -q
SAWE_REQUIRE_COMPAT=1 python -m pytest -q tests/test_compatibility.py   # com as duas wheels construídas
opa check --strict tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies
opa test tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies -v
git diff --check
```

CI 12/12.

## 5. Parte B: qualificação da wheel integrada

Roda sobre o **commit do merge** da Parte A, não sobre o HEAD da PR. A saída é um relatório e o arquivo da wheel. Nada muda no repositório.

| ID | Checagem | Exigido |
| --- | --- | --- |
| Q1 | `build_wheel.sh` | dois builds, um SHA-256 |
| Q2 | `same_code.py`, wheel de `c758bc4` × wheel integrada | código idêntico |
| Q3 | `wheel_checks.py` na wheel instalada | 5 de 5 |
| Q4 | `tests/wheel_surface.py` na wheel instalada, em venv só com ela (V1-01) | código 0, 20 comandos |
| Q5 | Suíte inteira contra a wheel, sem `src/` no caminho | mesma contagem da `main`, 0 falhas |
| Q6 | `tests/test_compatibility.py` com os venvs de `env_wheel.sh` | 40 passed |
| Q7 | CI do push em `main` | 6/6 no commit do merge |

O arquivo da wheel fica guardado com o SHA-256 ao lado. É ele que segue para o ensaio e para o piloto (D-RC-4).

**Se uma checagem falhar,** o commit não está qualificado: nem tag, nem ensaio.

## 6. Depois da candidata

- **Ensaio:** `sawe-rc1-prompt-operador-ensaio-2026-12-22.md`. Ele substitui o roteiro de `sawe-compat/`.
- **Piloto:** a especificação e o prompt de `sawe-g3/` valem como estão. O commit e o SHA-256 da qualificação preenchem os campos deles. A preparação da PR alvo (§4.2 de lá) já usa essa wheel; a escolha da issue pode começar antes.
- **1.0.0 final:** PR própria, depois do piloto, com versão, registro das evidências, retirada de "not released yet", ratificação das D-RC e `same_code.py` contra a candidata pilotada. A abertura do README ainda diz que o SAWE "does not execute plans", sem citar o passo guiado; convém corrigi-la ali.
- **Texto a acertar na PR da final** (achado na revisão da #100): se a tag `v1.0.0rc1` for cortada, "a tag mais recente continua `v0.9.0`" (`current.md`, `roadmap.md`) e "the latest published tag" (README) ficam inexatos. O sentido é "a última release".
- **Declarar a 1.0.0 concluída** é decisão do mantenedor (SEP-0001 §9.4).

## 7. Fora de escopo

Mudança em `src/`, GitHub Release, PyPI, o ensaio e o piloto em si, o fechamento de issues e a SEP-0001.
