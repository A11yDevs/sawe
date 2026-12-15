# SAWE development

- Keep `sawe` independent of domain, Orca, GitHub, ACP and LLMs.
- Put concrete operations and policies in integration packages.
- Do not infer execution success or retry an uncertain side effect.
- Keep the pilot default read-only; never launch live workers from tests or CI.
- Run `python -m pytest -q`, `opa check --strict src/sawe_orca/policies`, and `opa test src/sawe_orca/policies -v` before submitting changes.
- PDDL planning, persistent workflow state, bot dispatch and authorization enforcement are future increments. No automatic merge or cleanup.
