# SAWE development

- Keep `sawe` independent of domain, Orca, GitHub, ACP and LLMs.
- Put what issues, PRs, reviews and merges mean in `sawe_dev`, which imports no integration; put concrete operations and formats in integration packages (`sawe_orca`).
- A new domain must not need a change in `sawe`. `examples/documents` is the test of that.
- Do not infer execution success or retry an uncertain side effect.
- Keep the pilot default read-only; never launch live workers from tests or CI.
- Run `python -m pytest -q`, `opa check --strict tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies`, and `opa test tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies -v` before submitting changes.
- Supervised single-step guided execution (`sawe step`, G-1 in `examples/documents` and G-2 in software via `dispatch_pilot.guided_main` in fixtures) is in `main`; live pilot (G-3), persistent workflow state, bot dispatch and authorization enforcement are future increments. No automatic merge or cleanup.
