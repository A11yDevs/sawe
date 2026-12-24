# SAWE: preparação da 1.0.0

> **Registro histórico.** Implementada na [#102](https://github.com/A11yDevs/sawe/pull/102) e publicada na `v1.0.0`. O texto é o entregue ao Developer: branches, commits de base e "propostas" são os daquele dia. O estado vigente está em [current.md](../../architecture/current.md). Pastas `sawe-*/`, `prototipo/` e arquivos `sawe-*` citados não estão no repositório.

**Data:** 23/12/2026. **Autor:** agente Arquiteto. **Destinatários:** agente Developer (Partes A e B) e mantenedor (merge, tag, release e declaração).

**Contexto:** épico [#88](https://github.com/A11yDevs/sawe/issues/88), [SEP-0001](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0001-escopo-1.0.0.md) §5, §7.1 e §9, e D-RC-6 e D-RC-7 do `current.md`.

**Base:** `main@502857349626fd05d9d8261c02ac52469443c701`, merge da [#101](https://github.com/A11yDevs/sawe/pull/101).

**Protótipo:** `sawe-100-prototipo.patch`, nesta pasta. É a PR inteira, já ensaiada.

## 1. O que é esta PR

Ela dá à candidata pilotada o nome de `1.0.0`. O código dos pacotes não muda: a evidência do ensaio (#92) e da V1-05a (#93) vale para a 1.0.0 porque os arquivos dos pacotes são idênticos, byte a byte (D-RC-6). A mudança da versão no `pyproject.toml` é a única prevista por essa decisão durante o congelamento.

**Evidência já registrada:**
- V1-01: [#91](https://github.com/A11yDevs/sawe/issues/91#issuecomment-7954880895)
- V1-06: [#92](https://github.com/A11yDevs/sawe/issues/92#issuecomment-7955629704)
- V1-05a: [#93](https://github.com/A11yDevs/sawe/issues/93#issuecomment-7977276061)

## 2. A ordem

| # | Passo | Quem |
| --- | --- | --- |
| 1 | PR de preparação (Parte A) | Developer; o Arquiteto revisa |
| 2 | Merge | Mantenedor |
| 3 | Qualificação da wheel do commit do merge (Parte B) | Developer; o Arquiteto repete no Linux |
| 4 | Tag `v1.0.0` e GitHub Release com a wheel | Mantenedor, com um script |
| 5 | Declaração no #88 e fechamento de #89, #90, #93 e #88 | Mantenedor, com o texto pronto |

O Arquiteto prepara o script do passo 4 e o texto do passo 5 depois da qualificação, porque os dois levam o commit e o SHA-256.

## 3. Decisões (propostas pelo Arquiteto; ratificadas no merge)

- **D-100-1. O texto não afirma que a tag existe.** A documentação diz que o pacote em `main` é a `1.0.0`, e remete às tags e ao #88 para saber o que foi publicado e concluído. O README vai dentro da wheel, então precisa estar certo antes e depois da tag. Assim, não é necessária outra PR só para registrar a tag.
- **D-100-2. As notas da release ficam no repositório,** em `docs/releases/1.0.0.md`, em inglês como o README. O GitHub Release usa esse arquivo. O CP-18 passa a exigir que elas digam o que não foi comprovado (SEP-0001 §7.1, item 8).
- **D-100-3. A SEP-0001 não muda nesta PR.** "A release não está concluída" continua verdadeiro até o passo 5. A marca de concluída entra na primeira PR de documentação posterior.

## 4. Parte A: a PR

Exatamente nove arquivos.

| Arquivo | Mudança |
| --- | --- |
| `pyproject.toml` | Só `version = "1.0.0"` |
| `docs/releases/1.0.0.md` | Novo: novidades, upgrade, o que foi e o que não foi demonstrado, limites e instalação |
| `README.md` | A abertura cita o passo guiado; "Open work"; "Versions"; `sawe step` "since 1.0.0"; entrada "1.0.0" de "Moving between versions"; saem as duas ocorrências de "not released yet" |
| `docs/architecture/README.md` | Situação do #88 e da #73 |
| `docs/architecture/current.md` | Linhas da versão; Parte B da #92 feita; D-RC-1 a D-RC-7 ratificadas; #73 fechada |
| `docs/architecture/roadmap.md` | Ensaio e V1-05a feitos; depois da declaração, V1-05b |
| `docs/architecture/public-surface.md` | Sai "a 1.0.0 ainda não foi lançada" |
| `tests/test_compatibility.py` | Só CP-18 |
| `tests/test_public_surface.py` | Só uma linha do SP-01 |

**Regras do texto:**
- O limite aparece sem atenuação: **o ciclo guiado numa Work Unit em andamento, em que o bloqueio surge sem o achado ser informado e a correção segue para o merge, não foi comprovado.**
- O ciclo com workers reais é sempre chamado de reprodução de uma PR histórica, com o achado informado ao arquiteto.
- Não se escreve que a 1.0.0 foi publicada ou concluída, nem que a V1-05b foi feita.
- Só se citam SHAs que já existem. O SHA-256 da wheel da 1.0.0 não entra no repositório.

### Matriz de aceite

| ID | Exigido |
| --- | --- |
| R-01 | O diff contra a base tem exatamente os nove arquivos; em `pyproject.toml`, uma linha |
| R-02 | Diff vazio em `src/`, `examples/`, `integration/`, `tests/fixtures/`, `tests/compat/`, `.github/`, `AGENTS.md` e `docs/architecture/sep/` |
| R-03 | `same_code.py` entre a wheel qualificada da `1.0.0rc1` (SHA-256 `0d51f22326b096c56d187438a9034fd60b2deadb042e773981b473bf5ec67ae5`) e a do HEAD: 70 arquivos, código idêntico |
| R-04 | "not released yet" e "ainda não foi lançada" não aparecem no README nem em `docs/` |
| R-05 | As notas dizem o limite, a reprodução histórica e que o achado foi informado |
| R-06 | A contagem da suíte é a da base: nenhum teste entra ou sai |
| R-07 | Os links relativos dos arquivos alterados resolvem |

**Mutações**, cada uma pega por um teste: título "What was not demonstrated" removido das notas; "told the historical finding" removido; "not released yet" de volta ao README; "ainda não foi lançada" de volta a `public-surface.md`.

**Gates:**

```
SAWE_REQUIRE_OPA=1 PYTHONPATH=src:tests:examples/documents python -m pytest -q
SAWE_REQUIRE_COMPAT=1 python -m pytest -q tests/test_compatibility.py   # com as duas wheels
git diff --check
```

A CI da PR precisa passar inteira. As políticas não mudam, então os testes de OPA rodam só na CI.

**O que o ensaio do protótipo deu** (Linux, Python 3.13.18): R-03 idêntico; suíte contra a wheel instalada, 3166 passed e 52 skipped, a mesma contagem da base; compatibilidade, 40 passed; as quatro mutações foram pegas.

## 5. Parte B: qualificação da wheel integrada

Roda sobre o **commit do merge** da Parte A. Os scripts são os de `sawe-rc1/prototipo/`, sem mudança.

| ID | Checagem | Exigido |
| --- | --- | --- |
| Q1 | `build_wheel.sh` | dois builds, um SHA-256 |
| Q2 | `same_code.py`, wheel da `1.0.0rc1` × wheel integrada | código idêntico, 70 arquivos |
| Q3 | `wheel_checks.py` com `1.0.0` | 5 de 5 |
| Q4 | `tests/wheel_surface.py`, em venv só com a wheel | código 0, 20 comandos |
| Q5 | Suíte inteira contra a wheel, sem `src/` no caminho | 0 falhas, contagem da `main` |
| Q6 | `tests/test_compatibility.py` | 40 passed |
| Q7 | CI do push em `main` | tudo verde no commit do merge |

O ensaio da #92 e a V1-05a não se repetem: a Q2 é o que os transfere. Se a Q2 falhar, não há tag.

## 6. Fora de escopo

Mudança em `src/`, PyPI, V1-05b, permissões dos agentes (1.1), o achado do Orca (issue própria, depois da 1.0.0) e o fechamento de issues.
