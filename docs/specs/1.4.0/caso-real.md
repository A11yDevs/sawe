# Relato do caso real da 1.4.0

**Estado:** concluído em 31/12/2026, com o merge decidido pelo mantenedor ([roteiro](piloto.md)). É **um** caso: não compara, não mede ganho e não generaliza. Números, identificadores e conteúdo do journal ficam fora daqui, porque o repositório é público.

## O que rodou

| O quê | Qual |
| --- | --- |
| Data e plataforma | 31/12/2026, um Mac Intel, Orca 1.4.326 |
| SAWE | Duas candidatas da 1.4.0: a de `db607e7`, até o defeito abaixo, e a de `0b61578`, dali em diante ([SHA-256](candidata.md#5-a-segunda-candidata)) |
| CTK e plugin | CTK 0.3.0; plugin 0.1.0, no commit `3603d57` |
| Trabalho | Uma issue de correção do Acessília Core, escolhida pelo mantenedor, com critérios escritos e sem PR. O journal era o que estava em uso, com duas pendências antigas em outros trabalhos |
| Coordenador | Um agente no Orca, com a skill `sawe-pilot` e o consumidor `coordinator` |
| Workers | Developer no Pi e Reviewer no OpenCode, com `subq-savant-1.5`; a primeira tentativa usou `subq-savant-1.4-free` |

## O que aconteceu

1. **Contexto.** Sem PR, a resposta foi `next_kind: unknown`, com o motivo. Era o esperado.
2. **Primeiro despacho.** Falhou sem entregar: o provedor tinha descontinuado o modelo. A operação foi acompanhada e ficou sem prova.
3. **Segundo despacho.** Aceito com a primeira em aberto, na mesma issue e no mesmo worktree. Entregou a PR, com o objetivo provado.
4. **O defeito.** A primeira tentativa continuou segurando o trabalho. O coordenador parou, como o roteiro manda, sem encerrar nada nem editar o journal. A causa e a correção estão na [candidata, §5](candidata.md#5-a-segunda-candidata), e a PR foi a [#203](https://github.com/A11yDevs/sawe/pull/203).
5. **Revisão técnica.** Já estava despachada. Terminou sem impedimentos, com dois achados P3 de documentação, que o mantenedor decidiu tratar depois.
6. **Segunda candidata.** Com ela instalada e sem nenhum registro novo, a primeira tentativa apareceu como superada e deixou de segurar o trabalho. As duas pendências antigas continuaram iguais.
7. **Impacto arquitetural.** O SAWE disse que não era conhecido. O mantenedor decidiu que não havia, e a descrição da PR passou a dizê-lo.
8. **Fim.** `workflow.next@1` respondeu `maintainer_review`, com `merge_ready: true` e nenhum impedimento.
9. **Merge.** O mantenedor mesclou a PR. O SAWE passou a mostrar o trabalho como acabado, sem impedimentos. A issue continua aberta no GitHub: a PR entrou em um ramo de integração, e o GitHub só fecha a issue pelo ramo padrão.

## As respostas

**A tarefa atingiu os critérios?** O parecer técnico não achou nada que bloqueie, e a CI passou. Os critérios não foram conferidos de novo, um a um, para este relato. O SAWE deixou como desconhecidos o perfil com que o Developer rodou, porque o Pi não tem perfis nomeados, a capacidade do Orca, os despachos que ninguém registrou e as decisões tomadas fora das fontes.

**Onde ajudou:**

- ligou a operação à PR e confirmou as duas entregas pela evidência publicada;
- apontou o impacto que ninguém tinha declarado;
- depois da correção, mostrou qual tentativa superou a primeira.

**Onde atrapalhou:**

- o defeito parou o trabalho até sair outro pacote;
- enquanto a sessão do Reviewer não saiu, a operação dele ficou aberta, já com o objetivo provado, e só outro `workflow.track@1` a fechou. É a regra, mas confundiu;
- nem o contexto nem o painel dizem por que o primeiro worker falhou;
- `host.diagnose@1` sem o JSON espera a entrada em silêncio.

**Quantos comandos e intervenções?** Pelo relato do coordenador, 17 comandos do SAWE, nenhum corrigido, e dois negados antes, porque o OpenCode ainda não os permitia. O mantenedor interveio para liberar essas permissões, escolher o modelo do Developer e o do Reviewer, decidir o impacto e retomar com o pacote novo. Antes de começar, foi preciso trocar a skill e as instruções do coordenador, que ensinavam comandos retirados.

**O painel.** Foi conferido quatro vezes, e disse o mesmo que a CLI em tudo o que foi comparado. A issue foi associada com um clique. Não mostra o motivo de uma tentativa não ser superada, que a primeira parou sem entregar, a PR que entrega a issue, a etapa pendente, as checagens exigidas, o modelo de cada operação, nem de qual operação é cada lacuna. Dois limites: na segunda conferência, a tela estava em uso, e só os textos foram conferidos; e, depois do merge, a tela foi comparada só na PR, porque o painel aberto na issue não tinha sido atualizado.

**Fora do SAWE.** A edição da descrição da PR foi um despacho não registrado, porque não é uma das finalidades de `workflow.register@1`. O SAWE não o conhece.

**Tempo, tokens, custo e latência:** não disponível.
