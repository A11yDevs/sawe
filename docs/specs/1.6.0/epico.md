# 1.6.0: texto proposto para o épico

Para o mantenedor abrir a issue depois de ratificar. Nenhuma foi criada, e por isso não há números aqui.

## Épico

**Título:** `1.6.0: extensibilidade declarativa e experiência de configuração`

```markdown
Escolher e configurar um workflow suportado sem mudar o núcleo, saber que configuração está valendo e ver isso no painel do Orca.

- **Decisões:** [SEP-0008](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0008-extensibilidade-declarativa.md) e a emenda da [SEP-0002](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0002-extensibilidade.md)
- **Plano:** [docs/specs/1.6.0/plano.md](https://github.com/A11yDevs/sawe/blob/main/docs/specs/1.6.0/plano.md)
- **Regra:** cada lote é autorizado à parte. A 1.5.0 instalada coordena o trabalho, e o código da 1.6.0 não roda na máquina em uso antes da candidata.

## Andamento

- [ ] **P0** — SEP, emenda, parecer, plano e especificação da P1, ratificados
- [ ] **P1** (SAWE) — presets, perfil derivado e resolução
- [ ] **P2** (SAWE) — identidade, base do plano e operação
- [ ] **P3** (SAWE) — definição, vínculos e consultas
- [ ] **P4** (SAWE) — `sawe-setup` com presets
- [ ] **UX-1** (painel) — catálogo e configuração
- [ ] **UX-2** (painel) — definição, diagnóstico e mudança
- [ ] **UX-3** (painel) — acessibilidade, contrato e roteiro
- [ ] **P5** — candidata, aceite, caso real, notas e publicação

## Critérios de saída

R8-01 a R8-10, no §8 da SEP-0008.

## Fora

C6 e Acessília, C3b, C4, distribuição externa, motor de workflow, grafo e editor no painel, e ações novas no catálogo de software.
```

## Issue da P1

**Título:** `1.6.0, P1: presets registrados e perfil derivado`

```markdown
Um perfil passa a poder derivar de um preset que o SAWE distribui, e a trazer só o que é do projeto.

A especificação e o prompt valem mais que este texto:
[especificação](https://github.com/A11yDevs/sawe/blob/main/docs/specs/1.6.0/especificacao-p1.md) ·
[prompt](https://github.com/A11yDevs/sawe/blob/main/docs/specs/1.6.0/prompt-p1.md)

## Critérios

- [ ] PR-01 a PR-14 da especificação, cada um com o seu teste
- [ ] As duas tabelas do §5 como oráculo, escritas à parte do código
- [ ] Cada mutação do §6 derruba um teste
- [ ] Perfis de hoje: mesmas respostas e mesmas recusas
- [ ] CI e Compatibility verdes

## Fora

Identidade, base do plano, operação, consulta nova, `sawe-setup` com presets e painel.
```
