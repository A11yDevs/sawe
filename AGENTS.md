# SAWE development

This file is where a new session starts. What is implemented is in [current.md](docs/architecture/current.md), direction in [roadmap.md](docs/architecture/roadmap.md), work in progress in the [open issues](https://github.com/A11yDevs/sawe/issues), and the specifications in [docs/specs](docs/specs/README.md). Check the live state of `main`, issues and PRs before acting: they win over any text here.

## Code rules

- Keep `sawe` independent of domain, Orca, GitHub, ACP and LLMs. `test_packaging` refuses domain words (report, issue, document…) in its `.py` and `.clp`.
- Put what issues, PRs, reviews and merges mean in `sawe_dev`, which imports no integration; put concrete operations and formats in integration packages (`sawe_orca`).
- A new domain must not need a change in `sawe`. `examples/documents` is the test of that.
- Do not infer execution success or retry an uncertain side effect. Unknown never becomes false, and an expected effect is not an observed fact.
- Keep the pilot default read-only; never launch live workers from tests or CI.
- Supervised single-step guided execution (`sawe step`, G-1 in `examples/documents` and G-2 in software via `dispatch_pilot.guided_main` in fixtures) is in `main` and in `v1.0.0`. Its cycle with real workers ran only on a replayed PR (V1-05a, [#93](https://github.com/A11yDevs/sawe/issues/93)); the live pilot (G-3) on ongoing work ([#103](https://github.com/A11yDevs/sawe/issues/103)), persistent workflow state, bot dispatch and authorization enforcement are future increments. No automatic merge or cleanup.
- The planning golden (`tests/fixtures/planning/golden/`) changes only by a decision, through its `regenerate.py`.

## Gates

Run before submitting changes, with OPA 1.x in the `PATH`:

```sh
SAWE_REQUIRE_OPA=1 python -m pytest -q
opa check --strict tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies
opa test tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies -v
git diff --check
```

The job `formal` of `CI` also asks TLC about the model of the kernel. To run it, with Java 21 and the [`tla2tools.jar` of 1.7.4](https://github.com/tlaplus/tlaplus/releases/tag/v1.7.4):

```sh
SAWE_REQUIRE_TLC=1 SAWE_TLC_JAR=tla2tools.jar python -m pytest -q tests/test_tlc.py tests/test_kernel_formal.py
```

Without `SAWE_REQUIRE_TLC=1` those questions are skipped, and that proves nothing. After a change of `tests/formal/Kernel.tla`, write its steps again as `tests/test_kernel_formal.py` says, and review the difference.

The Linux workflows (`CI` and `Compatibility`) must be green. **macOS on GitHub Actions is informative only:** its runners are very slow. Do not wait for that workflow, gate on it or add jobs to it.

## Roles

The session follows the role it was given. Without one, it is the Architect.

| Role | Does | Does not |
| --- | --- | --- |
| **Maintainer** | Decides, merges, tags, releases, authorizes real dispatches, runs what needs their machine | |
| **Architect** | Specifies, prototypes, writes the Developer's prompt, reviews each PR, qualifies the wheel, prepares release scripts and texts | Merge, tag, release |
| **Developer** (a separate agent, started by the maintainer) | Implements one specified PR on a new branch and ends with a report | Merge, tag, release, force-push, review, comment on issues, touch `~/.local/state/sawe/`, `~/.config/sawe/`, journals or pilot hosts |

## The cycle of an increment

1. **Specify.** The Architect tests the premise on `main` with a prototype and writes the specification and the prompt, in Portuguese, in `docs/specs/<version>/`. The specification has the problem, decisions with ids marked as proposed, requirements with ids, focal mutations, gates and what is out of scope. Combinations of conditions become a table used as the test oracle, and CLIPS rules when they interact.
2. **Implement.** The maintainer hands the prompt to the Developer: one PR at a time, never two open on the same files. If the real world differs from the specification, the Developer stops and reports.
3. **Review.** The Architect checks the report against GitHub, runs mutations of its own and names findings `R<PR>-nn` with a severity. Fixes go in the same PR.
4. **Merge.** The maintainer merges, and the merge ratifies the decisions the PR describes. The next PR records that in the docs.
5. **Release.** A PR of its own with the version and the notes; then the wheel of the merge commit is qualified (`docs/specs/release/`), and the maintainer tags and publishes.

## Working with the maintainer

- Write to the maintainer in Portuguese, starting with the result and the next step they have to take.
- Recommend one option and say why. Bring only the decisions that are theirs.
- When something must run on their machine, give one ready script that shows what it will do and asks before any effect. Give complete commands to paste.
- Avoid asking for authorizations that add no protection: reducing them is the reason for 1.1.
- Never inject a defect to provoke a finding in a pilot.
- This repository is public: no paths, account data, tokens or journal content from the maintainer's machine.
