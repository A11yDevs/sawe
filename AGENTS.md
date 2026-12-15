# SAWE development

- Keep `sawe` independent of domain, Orca, GitHub, ACP and LLMs.
- Put concrete operations and policies in integration packages.
- Do not infer execution success or retry an uncertain side effect.
- Keep the pilot default read-only; never launch live workers from tests or CI.
- Run `python -m pytest -q`, `opa check --strict tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies`, and `opa test tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies -v` before submitting changes.
- PDDL planning, persistent workflow state, bot dispatch and authorization enforcement are future increments. No automatic merge or cleanup.
