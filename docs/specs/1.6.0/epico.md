# 1.6.0: texto proposto para o épico

Para o mantenedor abrir a issue depois de ratificar. Nenhuma foi criada, e por isso não há números aqui. Troque `COMMIT` pelo commit do merge desta documentação.

## Épico

**Título:** `1.6.0: extensibilidade declarativa e experiência de configuração`

```markdown
Escolher e configurar um workflow suportado sem mudar o núcleo, saber que configuração está valendo e ver isso no painel do Orca.

- **Decisões:** [SEP-0008](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0008-extensibilidade-declarativa.md) e a emenda da [SEP-0002](https://github.com/A11yDevs/sawe/blob/main/docs/architecture/sep/sep-0002-extensibilidade.md)
- **Plano:** [docs/specs/1.6.0/plano.md](https://github.com/A11yDevs/sawe/blob/main/docs/specs/1.6.0/plano.md)
- **Regra:** cada lote é autorizado à parte pelo mantenedor, que também decide merge e publicação.
- **Quem faz:** agentes no Orca. O Coordinator despacha, o Architect especifica, o Developer implementa e um Reviewer independente revisa. O autor da proposta não participa.
- **Retomar um lote:** AGENTS.md, a issue do lote, a SEP-0008, a especificação no commit fixado e a PR. Não há outra fonte.
- **Duas trilhas:** a 1.5.0 e o painel 0.2.0 coordenam até o fim. Cada incremento pode ser experimentado à parte, com instalação, perfis e journal próprios, como no [§2 do plano](https://github.com/A11yDevs/sawe/blob/main/docs/specs/1.6.0/plano.md#2-execução-com-orca-e-sawe). O experimento não é gate e não substitui o aceite da P5.

## Andamento

- [ ] **P0** — SEP, emenda, parecer, plano e especificação da P1, ratificados
- [ ] **P1** (SAWE) — presets, perfil derivado e resolução
- [ ] **P2** (SAWE) — identidade, base do plano e operação, com a condição de promoção do plano
- [ ] **P3** (SAWE) — definição, vínculos e consultas
- [ ] **P4** (SAWE) — `sawe-setup` com presets
- [ ] **UX-1** (painel) — catálogo e configuração
- [ ] **UX-2** (painel) — definição, diagnóstico e mudança
- [ ] **UX-3** (painel) — acessibilidade, contrato e roteiro
- [ ] **P5** — candidata, aceite, caso real, notas e publicação

## Critérios de saída

R8-01 a R8-10, no §8 da SEP-0008. Uma retomada por um agente novo é demonstrada uma vez.

## Fora

C6 e Acessília, C3b, C4, distribuição externa, motor de workflow, grafo e editor no painel, e ações novas no catálogo de software.
```

## Issue da P1

**Título:** `1.6.0, P1: presets registrados e perfil derivado`

```markdown
Um perfil passa a poder derivar de um preset que o SAWE distribui, e a trazer só o que é do projeto.

A especificação e o prompt valem mais que este texto. `COMMIT` é o do merge da documentação:
[especificação](https://github.com/A11yDevs/sawe/blob/COMMIT/docs/specs/1.6.0/especificacao-p1.md) ·
[prompt](https://github.com/A11yDevs/sawe/blob/COMMIT/docs/specs/1.6.0/prompt-p1.md)

**Pré-requisitos:** SEP-0008 ratificada pelo merge, e esta issue autorizada pelo mantenedor.

## Critérios

- [ ] PR-01 a PR-14 da especificação, cada um com o seu teste
- [ ] As duas tabelas do §5 como oráculo, escritas à parte do código
- [ ] Cada mutação do §6 derruba um teste
- [ ] Perfis de hoje: mesmas respostas e mesmas recusas
- [ ] CI e Compatibility verdes
- [ ] Revisão independente, sem achado que bloqueie

## Evidência na PR

HEAD, o que foi e o que não foi verificado, desvios, medidas do §8 da especificação, e um roteiro curto para experimentar pela CLI em pasta isolada. Se o roteiro não rodou, "não executado".

## Restrições

Nada na configuração, no journal ou na instalação em uso. Sem merge, tag ou despacho pelo Developer.

## Fora

Identidade, base do plano, operação, consulta nova, `sawe-setup` com presets e painel.

## Próximo passo

Depois do merge, o Architect do lote escreve a especificação da P2, que começa por um protótipo.
```
