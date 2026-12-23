# SAWE — Symbolic Agentic Workflow Engine

A domain-independent, library-first orchestration kernel: an operation journal, versioned effect contracts, and policy (OPA/Rego) and rule (CLIPS) evaluation. Today it observes and follows software-development work (issues, PRs, reviews and workers dispatched by an orchestrator) and ships a second, local domain (documents) as a demonstration. It does not execute plans: an opt-in `sawe plan` query produces a PDDL plan in shadow mode, which dispatches, authorizes and writes nothing.

Where to go next:

- [How it works today](docs/architecture/current.md) — boundaries, journal, operations and guards, `sawe next`, `sawe context`, effect contracts.
- [Roadmap](docs/architecture/roadmap.md) — direction and the next verifiable milestone of each theme.
- [Open work](https://github.com/A11yDevs/sawe/issues) — scope, dependencies and acceptance criteria. [#21](https://github.com/A11yDevs/sawe/issues/21), [#42](https://github.com/A11yDevs/sawe/issues/42), [#47](https://github.com/A11yDevs/sawe/issues/47), [#49](https://github.com/A11yDevs/sawe/issues/49) (Trail D: supervised dispatch with an expected effect contract and a dedicated host), [#53](https://github.com/A11yDevs/sawe/issues/53) (controlled operational pilot of `technical_review`, `architectural_review` and `reassessment` on `A11yDevs/acessilia-toolbox#332`), [#60](https://github.com/A11yDevs/sawe/issues/60) (the surgical Q03-A capacity fix, [#61](https://github.com/A11yDevs/sawe/pull/61), `38b023b`, published in the tag `v0.7.1` (`b02164c` on `93a4bf5`, [#62](https://github.com/A11yDevs/sawe/pull/62))), [#64](https://github.com/A11yDevs/sawe/issues/64) (the operational fixes P072-R1..R4 of the pilot on `A11yDevs/acessilia-toolbox#252`, [#65](https://github.com/A11yDevs/sawe/pull/65), `7da5186`, published in the tag `v0.7.2` (`b407051` on `e990163`, [#66](https://github.com/A11yDevs/sawe/pull/66))), [#55](https://github.com/A11yDevs/sawe/issues/55) (Trail D+: `dispatch_architect` in `dispatch_pilot`, [#57](https://github.com/A11yDevs/sawe/pull/57), `87d7f3b`, since `v0.7.0`; its end-to-end controlled operational pilot on `A11yDevs/acessilia-toolbox#252`, PR `#333`, concluded with reviews `6426710021` and `6426770605`, recorded in [#55#issuecomment-7875863466](https://github.com/A11yDevs/sawe/issues/55#issuecomment-7875863466)) and [#68](https://github.com/A11yDevs/sawe/issues/68) (`v0.8.0` Frente A: Phase 1 was documentation; Phase 2 implements V08-R1..V08-R4 — authorization scoped by PR snapshot, and findings 3b, 4 and 5 of that pilot — in `main` ([#70](https://github.com/A11yDevs/sawe/pull/70), `af4b478`), tested in fixtures, outside `v0.7.2` and earlier, and published in the tag `v0.8.0` (`da236f7` on `0718818`, [#71](https://github.com/A11yDevs/sawe/pull/71)); closing record in [#68#issuecomment-7877598298](https://github.com/A11yDevs/sawe/issues/68#issuecomment-7877598298)) were closed as completed; the active initiative is [#73](https://github.com/A11yDevs/sawe/issues/73) (`v0.9.0` Trail C / F06: symbolic PDDL planning in shadow mode — design D1–D6 in [f06-planning-shadow.md](docs/architecture/f06-planning-shadow.md), Phase 2 ([#76](https://github.com/A11yDevs/sawe/pull/76)), slices S-1a to S-3b ([#77](https://github.com/A11yDevs/sawe/pull/77)–[#84](https://github.com/A11yDevs/sawe/pull/84)) and closing ([#85](https://github.com/A11yDevs/sawe/pull/85), `570634e`) are in `main`, outside `v0.8.0` and earlier, and published in the tag `v0.9.0` (`d85555f` on `27c7ec2`, [#86](https://github.com/A11yDevs/sawe/pull/86))); #73 stays open until the maintainer closes it. The epic [#88](https://github.com/A11yDevs/sawe/issues/88) tracks 1.0.0, whose scope is [SEP-0001](docs/architecture/sep/sep-0001-escopo-1.0.0.md); its code is in `main` ([#95](https://github.com/A11yDevs/sawe/pull/95)–[#99](https://github.com/A11yDevs/sawe/pull/99)), and the rest is demonstrated on the candidate `1.0.0rc1`: the upgrade rehearsal on a real journal, concluded in [#92](https://github.com/A11yDevs/sawe/issues/92), and V1-05a, whose record is pending in [#93](https://github.com/A11yDevs/sawe/issues/93); the two are distinct.
- [Architecture index and maintenance rule](docs/architecture/README.md).

## Versions

`main` carries `1.0.0rc1`, a candidate and not a release: it exists for the upgrade rehearsal and the demonstration that 1.0.0 needs ([SEP-0001](docs/architecture/sep/sep-0001-escopo-1.0.0.md), V1-05a: real dispatches and publications, with the guided cycle rehearsed on the installed wheel and run with real workers on a replayed historical PR; the guided pilot on ongoing work, V1-05b, comes after 1.0.0), and the stability of [public-surface.md](docs/architecture/public-surface.md) starts with 1.0.0. A candidate that needs a change in `src/` is replaced by the next one (`1.0.0rc2`), and what ran on it is repeated.

The latest published tag is `v0.9.0` (annotated `d85555f`, on `27c7ec2`, the merge of [#86](https://github.com/A11yDevs/sawe/pull/86)), a minor release that packages F06 — symbolic planning in shadow mode and slices S-1a to S-3b ([#73](https://github.com/A11yDevs/sawe/issues/73), [#74](https://github.com/A11yDevs/sawe/pull/74)–[#85](https://github.com/A11yDevs/sawe/pull/85), F06 closed at `570634e`) over `v0.8.0` (annotated `da236f7`, on `0718818`, the merge of [#71](https://github.com/A11yDevs/sawe/pull/71)), itself a minor release that packages V08-R1..V08-R4 ([#68](https://github.com/A11yDevs/sawe/issues/68), closed as completed, [#68#issuecomment-7877598298](https://github.com/A11yDevs/sawe/issues/68#issuecomment-7877598298); [#70](https://github.com/A11yDevs/sawe/pull/70), `af4b478`) over `v0.7.2` (annotated `b407051`, on `e990163`, the merge of [#66](https://github.com/A11yDevs/sawe/pull/66)), itself a patch release that packages the operational fixes P072-R1..R4 of the pilot on `A11yDevs/acessilia-toolbox#252` ([#64](https://github.com/A11yDevs/sawe/issues/64), [#65](https://github.com/A11yDevs/sawe/pull/65), `7da5186`) over `v0.7.1` (annotated `b02164c`, on `93a4bf5`, the merge of [#62](https://github.com/A11yDevs/sawe/pull/62)), itself a patch release that packages the surgical Q03-A capacity fix ([#60](https://github.com/A11yDevs/sawe/issues/60), [#61](https://github.com/A11yDevs/sawe/pull/61), `38b023b`) over `v0.7.0` (annotated `f9ca426`, on `93119c1`, the merge of [#58](https://github.com/A11yDevs/sawe/pull/58)), itself a minor release that packages `dispatch_architect` over `v0.6.0` (annotated `ca43b56`, on `93795ec`, the merge of [#52](https://github.com/A11yDevs/sawe/pull/52)), itself a minor release over `v0.5.0` (annotated `cf2af5f`, on `a486491`, the merge of [#45](https://github.com/A11yDevs/sawe/pull/45)), `v0.4.1` (annotated `c1ca2f8`, on `e61152d`) and the observational baseline `v0.4.0` (annotated, on `a816046`). `v0.4.1` is a patch over `v0.4.0` that packages the host of the R21 pilot. `v0.4.0` over `v0.3.0` adds F03: versioned effect contracts (kernel, documents export, and the opt-in `technical_review` contract of software, with attribution and judgment in CLIPS rules shipped in the package), canonical acquisition of PR publications, the concurrent-write guard of `track` (M17), and the `effect_verification` modules. Publishing a review is implemented and tested in fixtures, and no composition publishes by default. Its technical qualification ([#24](https://github.com/A11yDevs/sawe/issues/24), closed on 2026-12-18) is complete, with documented limits: C10 is partial in `v0.4.0` and `v0.4.1` (their software catalog has only `technical-review`); C17 holds with a rollback limit (an older package does not judge open operations whose rules it does not know); C18 was verified on a consistent read-only copy of the real abandoned operation of #1232, which `v0.3.0`, the `v0.4.0` wheel and `main` read identically, with no write and no call to the worker; C20 is accepted for its behavior, with its size target exceeded in the large case. The principle of R21, the rule for when a review counts as published by an operation, is ratified for `technical_review`. `v0.4.1` adds the host of that pilot ([#38](https://github.com/A11yDevs/sawe/pull/38), `1c979c0`) (`sawe_orca.review_pilot`), tested in fixtures through the real command line and composed by nothing by default: `OrcaRuntime()` and `sawe_orca.cli` stay observational and never compose `publish_review`. The first real pilot of R21, in a controlled sandbox (`marceloakira/sawe-r21-sandbox#1`, recorded in [#21](https://github.com/A11yDevs/sawe/issues/21#issuecomment-7857550228)), concluded `committed`/`proven`: one `COMMENT` review, the negative controls and `ALREADY_CALLED` refused with no POST, and no secret in the journal. The first controlled operational pilot of `technical_review`, on `A11yDevs/acessilia-toolbox#331` (review `6423382250`), also concluded `committed`/`proven`: the negative controls and `ALREADY_CALLED` refused with no POST, and no secret in the journal ([#47](https://github.com/A11yDevs/sawe/issues/47), closed as completed on 2026-12-19, recorded in [#47](https://github.com/A11yDevs/sawe/issues/47#issuecomment-7866664333)). No pilot is active in `A11yDevs/acessilia`. `v0.5.0` packages the widened catalog of the three reviews ([#44](https://github.com/A11yDevs/sawe/pull/44), `f47738d`; [#42](https://github.com/A11yDevs/sawe/issues/42), closed on 2026-12-18): `report_published` 1 with `technical-review`, `architectural-review` and `architectural-reassessment`, the opt-in contracts `dev.technical-review@1`, `dev.architectural-review@1` and `dev.reassessment@1`, a closed payload of one `COMMENT` with no inline comments, and strict non-substitution by `(report_type, role)`, besides `sawe_orca.review_pilot` ([#38](https://github.com/A11yDevs/sawe/pull/38)). `OrcaRuntime()` and `sawe_orca.cli` stay observational and never compose `publish_review`, and no pilot is active in `A11yDevs/acessilia`. The run of #47 exercised only `technical_review`; the controlled operational pilot of `technical_review`, `architectural_review` and `reassessment` on `A11yDevs/acessilia-toolbox#332` was concluded in [#53](https://github.com/A11yDevs/sawe/issues/53) (all three operations `committed`/`proven`), closed as completed on 2026-12-19. `v0.4.0` and `v0.4.1` still cover only `technical-review`. Supervised dispatch with an expected effect contract and a dedicated host (TD1–TD7, [#49](https://github.com/A11yDevs/sawe/issues/49), closed as completed on 2026-12-19) is in `main` ([#51](https://github.com/A11yDevs/sawe/pull/51), `9c82188`) and packaged by `v0.6.0`, outside `v0.5.0` and earlier, and tested in fixtures only: a developer (`implementation`, `correction`), a reviewer (`technical_review`, `dispatch_reviewer`) or, in `main` and since `v0.7.0` (including `v0.7.1`, `v0.7.2`, `v0.8.0` and `v0.9.0`), outside `v0.6.0` and earlier ([#55](https://github.com/A11yDevs/sawe/issues/55)), an architect (`architectural_review`, `reassessment`, `dispatch_architect`, with `dev.architectural-review@1` and `dev.reassessment@1`) dispatched with its purpose records what it has to achieve when it is reserved and binds it to its execution with its receipt, in the same transaction and with the journal schema unchanged (`user_version=1`); such an operation is followed as one registered from the Coordinator is, and a reviewer or architect carries the contract of its purpose. It is composed only by the dedicated host `sawe_orca.dispatch_pilot` (`worker dispatch`, observe by default), which fixes configuration, journal, authorization, profile and repository, and never composes `publish_review`. `OrcaRuntime()` and `sawe_orca.cli` stay observational by default, with only the legacy `dispatch_developer` and none of `dispatch_reviewer`, `dispatch_architect` or `publish_review`. Capacity (Q03) stays fail-closed: workers that cannot be verified count, and an incomplete inventory holds every dispatch; in `main` and since `v0.7.1` (including `v0.7.2`, `v0.8.0` and `v0.9.0`; [#60](https://github.com/A11yDevs/sawe/issues/60); outside `v0.7.0` and earlier), a complete inventory frees the slot of one whose record proves, by its structure alone, that it was handed on or never materialized. No real dispatch is active. The operational fixes P072-R1..R4 ([#64](https://github.com/A11yDevs/sawe/issues/64), [#65](https://github.com/A11yDevs/sawe/pull/65), `7da5186`) are in `main` and in `v0.7.2`, outside `v0.7.1` and earlier: `publish_review` accepts a worker known to have exited with success (`execution_publishable`), `worker-list` is read without the variables that bind a terminal to a Run, Orca's failures say their code and message, and the receipt of `worker-start --full` tells what was launched. In `main` and in the tag `v0.8.0` (`da236f7` on `0718818`, [#71](https://github.com/A11yDevs/sawe/pull/71); [#70](https://github.com/A11yDevs/sawe/pull/70), `af4b478`), outside `v0.7.2` and earlier, [#68](https://github.com/A11yDevs/sawe/issues/68) adds four more (V08-R1..V08-R4), tested in fixtures: one human grant scoped to a PR at its revisions (`grant_mode: "scoped"`, `scope_digest`) may authorize a reviewer, an architect and `publish_review` on it, never a developer nor `abandon_operation`; `dispatch_pilot --supersedes <operation_id>` re-dispatches the same work after an attempt that failed, was not committed or was abandoned (finding 3b); a profile may name `integration_branches`, into which the body of a PR that closes the issue gives the association `closes_issue_body` (finding 4); and the sessions of Claude Code are read, read-only, as those of Pi are (finding 5). In `main` and in the tag `v0.9.0` (`d85555f` on `27c7ec2`, [#86](https://github.com/A11yDevs/sawe/pull/86)), outside `v0.8.0` and earlier, [#73](https://github.com/A11yDevs/sawe/issues/73) packages F06 — symbolic planning in shadow mode and slices S-1a to S-3b ([#74](https://github.com/A11yDevs/sawe/pull/74)–[#85](https://github.com/A11yDevs/sawe/pull/85), F06 closed at `570634e`). Where a feature differs, the docs say whether it is in the tag or only in `main`. `dispatch_architect` (`architectural_review`, `reassessment`; [#57](https://github.com/A11yDevs/sawe/pull/57), `87d7f3b`) is in `main` and since `v0.7.0` (including `v0.7.1`, `v0.7.2`, `v0.8.0` and `v0.9.0`), outside `v0.6.0` and earlier, tested in fixtures and, with `v0.7.2`, in the end-to-end controlled operational pilot of [#55](https://github.com/A11yDevs/sawe/issues/55) on `A11yDevs/acessilia-toolbox#252` / PR `#333`: developer, then the reviewer's review `6426710021` and the architect's review `6426770605`, both `committed`/`proven`, and the merge `5776e6e8` on `develop` ([#55#issuecomment-7875863466](https://github.com/A11yDevs/sawe/issues/55#issuecomment-7875863466)). Which version is installed or activated where you work is not something this repository can tell.

## Quick start (macOS/Linux, Python 3.11 to 3.14)

From a checkout (for `main`, or `git checkout v0.4.0` first for the tag):

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
sawe demo README.md
python -m pytest -q
```

The demo executes a local file capability with a tiny Python policy in an unrelated domain, in memory. It needs neither Orca nor OPA and writes no journal. For the Orca domain install OPA 1.x (e.g. `brew install opa`), Orca and an authenticated `gh` separately. Validate with:

```sh
opa check --strict tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies
opa test tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies examples/documents/domains/documents-demo/policies -v
SAWE_REQUIRE_OPA=1 python -m pytest -q
```

The second domain runs from its own host, on a copy because it writes next to the source:

```sh
cp -r examples/documents /tmp/documents && cd /tmp/documents
python documents_demo.py --config-dir . --state-dir state next report --profile documents
python documents_demo.py --config-dir . document inspect report --profile documents
```

## Domains and profiles

SAWE keeps domain definitions, project configuration and authorization separate:

```
~/.config/sawe/                 # default root (--config-dir to change)
  domains/<name>/domain.json    # domain descriptor
  domains/<name>/policies/*.rego
  profiles/<name>.json          # project profile: references a domain + configuration
  pilot.json                    # authorization (human-owned)
~/.local/state/sawe/journal.db   # operation journal (never in the config dir)
```

A minimal domain descriptor:

```json
{
  "schema_version": 1,
  "name": "files-demo",
  "version": "0.1.0",
  "description": "Synthetic local file domain",
  "policy": {"file": "policies/guard.rego", "query": "data.sawe.demo.decision"},
  "capabilities": {"validate_file": {"adapter": "local"}}
}
```

A project profile references the domain by name (or relative path) and carries configuration only:

```json
{
  "schema_version": 1,
  "name": "demo-a",
  "domain": "files-demo",
  "config": {"path": "README.md", "label": "documentation"}
}
```

Authorization fields (`approved`, `expires_at`, attestations) are rejected in a profile; they belong to the authorization file. Loading a domain or profile grants no execution permission: adapters and policies still decide. The profile chooses the domain, and there is no default: every command that takes `--profile` needs that domain definition installed.

```sh
sawe domain list
sawe domain show files-demo
sawe profile list
sawe profile show demo-a
```

`domain` and `profile` only list and show definitions (try them with `--config-dir examples`). Running a profile needs a host that serves its domain: the installed `sawe` serves the software domain only, so `sawe --config-dir examples check A11yDevs/acessilia#1 --profile demo-a` is refused with `domain files-demo is not served here`.

## Using the CLI

`sawe --help` and `sawe COMMAND --help` list what the installed composition offers. Options are only taken by their whole name, in every command and extension (an abbreviation would pass a permission that looks for the name). `--config <file>` is an alias of `--authorization <file>`. The stable 1.0.0 CLI commands, options, exit codes, JSON fields and minimal Python composition contract are listed in [public-surface.md](docs/architecture/public-surface.md) (valid from 1.0.0; not released yet).

| Command | What it does | Authority and effects |
|---|---|---|
| `sawe next OWNER/REPO#PR --profile NAME [--compact]` | One decision for a PR from its published ACP reports. Only `next_kind: action` is a recommendation | Writes nothing to GitHub and dispatches nothing; records the Work Unit it saw in the local journal |
| `sawe context TARGET --profile NAME [--compact] [--dispatch ctx_…]` | What is known of one piece of work, from which source, and what is not known | Read-only; SQLite may leave its `-shm` and an empty `-wal` beside the journal |
| `sawe operation register\|track\|associate\|show` | Follows a dispatch that an orchestrator already made | Never dispatches; only the local journal is written |
| `sawe operation close` | Gives up an ended operation | **Human only**: needs an authorization with `abandon_operation` |
| `sawe operation recover` | Lists the dispatches that may be those of an attempt left `uncertain` without a receipt, and records the receipt of the one a human names | **Human only**: never chooses one; needs `--dispatch`, `--reason` and an authorization with `recover_receipt` (`--dry-run` writes nothing) |
| `sawe status`, `sawe doctor`, `sawe reconcile` | Operations in the journal, installation check, reconcile pending operations with the executor | `reconcile` never turns a finished worker into task success |
| `sawe check TARGET` | Evaluates whether a capability may run | Does not execute |
| `sawe plan TARGET --profile NAME [--goal G] [--pddl] [--ir] [--bindings]` | A plan in shadow mode, compared with `next` ([planning](docs/architecture/f06-planning-shadow.md)); only in compositions that offer `plan` | Writes and executes nothing; works on a copy of the journal |
| `sawe model verify FILE` | Verifies a saved answer of `sawe plan --ir`: a well-formed model, with the digests and PDDL it says ([S-3b](docs/architecture/f06-planning-shadow.md#s3b)) | Reads only the file; needs no profile, opens no journal and writes nothing; exits 0 only for `verified` |
| `sawe step TARGET --profile NAME [--goal G] [--confirm SHA256 --live]` | One guided step from the shadow plan, checked by fixed guards and proposal digest ([G-1](docs/architecture/current.md#passo-guiado-g1), [G-2](docs/architecture/current.md#passo-guiado-software-g2)); only on runtimes with `supports_guided` (in `main`, proved in `examples/documents` and in software fixtures via `dispatch_pilot.guided_main`; `step` appears in `sawe --help` of the default CLI, where `OrcaRuntime` answers with error, exit code `1`; outside `v0.9.0`) | Without `--live`, proposes on a copy of the journal and writes nothing; **`--live` requires `--confirm` and is human only**, recording `guided_basis` in the reservation transaction |
| `sawe dispatch TARGET [--live]` | Evaluates, and observes by default | **`--live` executes and is human only** |
| `sawe demo FILE` | Local demonstration, in memory | No journal, Orca or OPA |

Details of each command, its fields and its limits are in [current.md](docs/architecture/current.md): [`next`](docs/architecture/current.md#fluxo-de-software-next), [operations](docs/architecture/current.md#observacao-gerenciada), [`context`](docs/architecture/current.md#observacao-e-contexto-f10), [guards](docs/architecture/current.md#operacao-e-guardas).

### Operations, XDG and overrides

- `XDG_CONFIG_HOME` (default `~/.config`) holds `sawe/` configuration; `XDG_STATE_HOME` (default `~/.local/state`) holds `sawe/journal.db`. `--config-dir` and `--state-dir` override.
- A profile keeps stable project settings (`repository`, `worker_limit`, default `agent`/`model`). Per-operation values override them: `sawe check OWNER/REPO#N --profile NAME --task task_x --worktree identity:y --model m`. The target also overrides the profile's repository and issue.
- Authorization may bind itself to a profile, target, parameters digest and capacity limit; a mismatched authorization is refused.
- A journal has a format. A file of any other format, such as those of releases before 0.2.0, is refused without changing it, and there is no import. Give each release its own state directory and never run two on the same one.
- A worker that has ended is not a delivery, a delivery is not a proven objective, and a receipt is never taken for an effect. `sawe reconcile` asks Orca for each dispatch by its id and never turns worker completion into task success.
- Capacity is counted over every page of Orca's worker list. If the inventory is incomplete, nothing is dispatched. `sawe next` and `sawe operation` do not read it.

### Moving between versions

Only with the maintainer's authorization, with new dispatches suspended and every worker ended and reconciled. The journal format is checked on opening, and an incompatible one is refused unchanged. Each past transition has its own procedure, kept in the history:

- 0.2.0 (new journal format): [section 8.4 of F17](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/docs/architecture/f17-domain-independence.md#L213-L222), and the original [README instructions](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/README.md#L98-L100).
- 0.2.1 (journal unchanged; profiles, Coordinator rules and skill): [README instructions](https://github.com/A11yDevs/sawe/blob/e0cd222a05f7c480c8ace213e577c43e6e7c07be/README.md#L102-L110).

- 0.4.0 (journal format unchanged; effect contracts): with new dispatches suspended, list the open operations and the rules manifest of each; install 0.4.0 beside the previous package and reconcile with it. Going back to an older package keeps ended operations readable, but leaves an open operation whose contract names rules it does not know unjudged (`rules_not_supported`), and `v0.3.0` does not read contracts at all: reconcile those with 0.4.0 before going back. Restoring an older copy of the journal is a decision of its own.
- 0.4.1 (journal format unchanged; no code change over `main` after `v0.4.0`): over `v0.4.0` it adds `sawe_orca.review_pilot`, which the default command line never imports. Install it in a dedicated virtual environment for the pilot host, and keep `v0.4.0` as the observational baseline.
- 0.5.0 (journal format unchanged; three review contracts): before going back to `v0.4.0` or `v0.4.1`, reconcile the open `architectural_review` and `reassessment` operations that have a contract. Those packages leave them unjudged (`effect_not_supported`); ended ones stay readable.
- 0.6.0 (journal format unchanged; supervised dispatch with expected effect and dedicated host): before going back to v0.5.0 or earlier, settle or reconcile open operations dispatched natively with a purpose. Those packages treat only origin="external" as followed, refuse operation track on them, and settle a failed or cancelled worker as legacy failed instead of worker_completed; ended operations stay readable.
- 0.7.0 (journal format unchanged; dispatch_architect in dispatch_pilot): v0.6.0 still reads and tracks open dispatch_architect operations already recorded (since is_followed and dev.architectural-review@1 / dev.reassessment@1 already exist there), but cannot dispatch new dispatch_architect operations; before going back to v0.5.0 or earlier, settle or reconcile open operations dispatched natively with a purpose (same rollback boundary as 0.6.0); ended operations stay readable.
- 0.7.1 (journal format unchanged; Q03-A structural capacity exclusion in complete inventories): patch over v0.7.0 with no journal, contract or policy format change; rolling back to v0.7.0 keeps all operations readable and tracked identically, and only restores v0.7.0's stricter Q03 counting of handed_on/transferred and not_materialized unverifiable workers.
- 0.7.2 (journal format unchanged; P072-R1..R4 pilot operational fixes): patch over v0.7.1 adding execution_publishable for publish_review (keeping execution_running literal), scoping worker-list env removal in Orca._run, surfacing Orca JSON stdout errors, and reading root launch.effective from worker-start --full; no journal, contract or policy schema break, and rolling back to v0.7.1 keeps all recorded operations readable while restoring v0.7.1's execution_running-only publish behavior and wrapper-level worker-list env handling.
- 0.8.0 (journal format unchanged; V08-R1..V08-R4 scoped PR authorization, --supersedes re-dispatch, GitFlow closes_issue_body and Claude Code session reader): minor over v0.7.2 with user_version=1 unchanged; keep a pre-upgrade backup of journal.db before enabling integration_branches, because a unit reference recorded with basis="closes_issue_body" is unknown to v0.7.2's ASSOCIATIONS table, and rolling back to v0.7.2 also drops authorized_scoped, --supersedes and ClaudeCode session evidence (legacy policies that check only authorized continue working unchanged on 0.8.0).
- 0.9.0 (journal format unchanged; F06 shadow planning, S-1a to S-3b): minor over v0.8.0 with user_version=1 unchanged, adding `sawe plan` (shadow planning with qualified/execution observation, action bindings and planning IR v1 `--ir`), `sawe model verify`, S-1b2 `sawe reconcile` (worker-end recording and `--dry-run`) and S-1b3 `sawe operation recover` (`precall` on attempts and `receipt_recovered` event). `sawe plan` and `sawe model verify` write nothing (`sawe plan` works on a copy of the journal; `sawe model verify` opens no journal), while `sawe reconcile` (without `--dry-run`) and `sawe operation recover --dispatch` write to the journal. Verified on a 0.9.0 journal containing an attempt with `precall`, a `receipt_recovered` transition from `uncertain` to `submitted`, and an S-1b2 `worker_completed` record, `v0.8.0` accepts the journal (`user_version=1`), lists and shows all operations and their events via `sawe status` and `sawe operation show`, and rewrites nothing (identical `journal.db` SHA-256, with SQLite clearing empty `-wal`/`-shm` on close); rolling back to `v0.8.0` drops `sawe plan`, `sawe model verify`, `sawe operation recover`, `sawe reconcile --dry-run` and S-1b2 worker-end recording. Switching versions follows the section rules: only with the maintainer's authorization, with new dispatches suspended and every worker ended and reconciled.
- 1.0.0 (not released yet; this describes `main`, whose package is the candidate `1.0.0rc1`; journal format unchanged): `user_version=1`, authorization files and `dev.review-cycle@1` profiles keep their meaning. Before upgrading, close or reconcile open operations and keep a copy of the journal made with SQLite's `.backup` (copying `journal.db` alone may lose what is still in `journal.db-wal`). Guided steps in software need a profile with `"planning": "dev.review-cycle@2"`; with `@1`, `sawe step` answers `blocked`. A profile with its own `transitions` is now refused if one has a malformed `purpose`, or one without a `capability`; 0.9.0 ignored that key. A command line that cannot be read now exits with 1 and prints one JSON error on stdout; 0.9.0 exits with 2 and prints none. In 1.0.0, 2 only means denied or refused. Going back to 0.9.0: with 1.0.0, publish the reviews still owed, then track or close the guided operations; set the profile back to `@1`; install 0.9.0. The journal does not need to be restored: 0.9.0 reads guided operations as dispatches with a purpose and shows `guided_basis` as it is. It has no `sawe step`, refuses `plan` with `@2` (exit code 1, nothing written), and with `@2` shows no capability for `request_reassessment`. Checked with both wheels in `tests/test_compatibility.py`.

## Orca pilot (operator-supervised, not a security boundary)

The pilot is read-only by default and no test or CI job launches a live worker.

1. Register this Git checkout in Orca with Add Repo. `orca.yaml` optionally prepares a per-worktree venv. No automatic agent launches.
2. In the existing Coordinator environment, run `orca status --json`, `orca skills get orchestration --full`, `orca orchestration worker-start --help` and `gh auth status`. Verify the installed CLI supports the documented flags and returns the expected JSON envelope. See https://orca.dev/docs/cli/orchestration.
3. The human creates an existing supervised task with the correct brief, issue URL, role skill, ACP and authorization; identifies the exact existing worktree; verifies dependencies, exclusive writer, current global worker budget (at most seven occupied), selected account, installed environment/model and sufficient quota. The pilot does not create tasks, choose models or derive authorization from GitHub. Do not proceed if another writer or launch could race.
4. Create a profile under `~/.config/sawe/profiles/` with the target fields (`repository`, `issue`, `task_id`, `worktree`, `agent`, `model`) and keep authorization separate: copy `examples/pilot.json` to `~/.config/sawe/pilot.json`, fill in a short expiry with timezone, and only the human changes the four approval/attestation fields after verification. The example is deliberately expired and denied. Protect the config, the executable, policies and journal from agent modification. For the pilot, do not give the Coordinator live launch permission: `integration/opencode/coordinator-sawe.json` has its rules for OpenCode. They deny the whole `sawe dispatch`, because a rule sees the command as it was written and the shell may still turn `--li""ve` into `--live`. `sawe check` evaluates the same without executing.

```sh
sawe status
sawe check 'OWNER/REPO#1'
sawe dispatch 'OWNER/REPO#1'  # observe only
# HUMAN ONLY, after inspecting the exact task/worktree and checking capacity again:
sawe dispatch 'OWNER/REPO#1' --live
```

The CLI issues `orca orchestration worker-start --task ... --worktree identity:... --agent ... --model ... --full --json` only after OPA allows the action. Actual receipt shape may vary by Orca version; no completion is inferred. `gh issue view` confirms the issue is open. No GH writes. No polling. Continue using native Orca events and ACP outside SAWE.

The journal (`~/.local/state/sawe/journal.db`) is written before launch, in one transaction. **One launch attempt per operation**, even on timeout or error. A receipt does not prove effective model, completion or exit. `sawe status` reports this journal and the workers Orca lists. Never clear it to retry an uncertain launch. Inspect Orca task/dispatch, GitHub and worktree; only a human may archive the journal after confirming the outcome and absence of conflicting activity, then configure a new pilot. It serializes cooperating local SAWE calls only, not external launches.

The config and journal are not a privilege boundary: a same-user process with arbitrary shell/file access can bypass them or call Orca directly. The rules of the Coordinator restrain an agent, not a process; OpenCode does not check where the output of an allowed command is redirected (the rules about `sawe` deny it for `sawe` only). The CLI accepts a config path for development; it must not be treated as human authentication. The Coordinator skill in `integration/SKILL.md` is read-only guidance; install only after reviewing permissions. Do not enable autonomous enforcement until the trusted configuration, inventory, authorization and runtime boundaries are implemented and tested. Live Orca integration has not been tested in the packaging environment.

## CI

- Mandatory on pushes and pull requests: Ubuntu only, Python 3.11 to 3.14, OPA checks, pytest and packaging. Superseded runs of the same branch are cancelled.
- macOS compatibility runs on demand (`workflow_dispatch`) and on release publication (`.github/workflows/macos-compat.yml`); it is not a required check for merge.
- CI builds the wheel and sdist and uploads them as GitHub Actions artifacts. It does not deploy or publish packages or access real Orca/GitHub credentials.

## Project status

The distribution name `sawe-engine` is provisional and has not been checked for PyPI availability. No license has been chosen yet. Contributor rules for this repository are in [AGENTS.md](AGENTS.md).
