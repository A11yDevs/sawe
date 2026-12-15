# SAWE — Symbolic Agentic Workflow Engine

Domain-independent, library-first orchestration kernel. v0.1.0 is an execution/policy pilot, not yet a PDDL planner.

## Quick start (macOS/Linux, Python 3.11+)

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
sawe demo README.md
python -m pytest -q
```

The demo executes a local file capability using a tiny Python policy in an unrelated domain. It needs neither Orca nor OPA. For the Orca domain install OPA 1.x (e.g. `brew install opa`), Orca and authenticated `gh` separately. Validate with:

```sh
opa check --strict tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies
opa test tests/fixtures/domains/orca-pilot/policies examples/domains/files-demo/policies -v
SAWE_REQUIRE_OPA=1 python -m pytest -q
```

## Domains and profiles

SAWE keeps domain definitions, project configuration and authorization separate:

```
~/.config/sawe/                 # default root (--config-dir to change)
  domains/<name>/domain.json    # domain descriptor
  domains/<name>/policies/*.rego
  profiles/<name>.json          # project profile: references a domain + configuration
  pilot.json                    # authorization (human-owned)
~/.local/state/sawe/journal.json # launch journal (never in the config dir)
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

Authorization fields (`approved`, `expires_at`, attestations) are rejected in a profile; they belong to the authorization file. Loading a domain or profile grants no execution permission: adapters and policies still decide.

```sh
sawe domain list
sawe domain show files-demo
sawe profile list
sawe profile show demo-a
sawe --config-dir examples check A11yDevs/acessilia#1 --profile demo-a   # fails: no authorization
```

### Migration from the embedded layout

- `src/sawe_orca/policies/` no longer exists. Move each application-specific policy into `~/.config/sawe/domains/<name>/policies/` and describe it in `domain.json`. The Acessilia Orca domain is at `~/.config/sawe/domains/acessilia-orca/`.
- Split the old single config: target fields (`repository`, `issue`, `task_id`, `worktree`, `agent`, `model`) go to the profile `config`; `approved`, `expires_at` and attestations stay in `pilot.json`.
- `--config <file>` is a deprecated alias of `--authorization <file>`.
- `check`/`dispatch` now require `--profile <name>`; `status` and `demo` are unchanged.
- Repository examples are synthetic (`examples/domains`, `examples/profiles`); CI checks the OPA policies under `examples/` and `tests/fixtures/domains/`.

### Operations, XDG and overrides

- `XDG_CONFIG_HOME` (default `~/.config`) holds `sawe/` configuration; `XDG_STATE_HOME` (default `~/.local/state`) holds `sawe/journal.db`. `--config-dir` and `--state-dir` override.
- A profile keeps stable project settings (`repository`, `worker_limit`, default `agent`/`model`). Per-operation values override them: `sawe check OWNER/REPO#N --profile NAME --task task_x --worktree identity:y --model m`. The target also overrides the profile's repository and issue.
- Authorization may bind itself to a profile, target, parameters digest and capacity limit; a mismatched authorization is refused.
- The journal is a multi-operation SQLite record: semantic key (independent of model/agent), attempts, and states `intended → submitted → worker_completed → committed/failed`, with `uncertain` fenced against automatic retries. `sawe reconcile` matches by exact dispatch identity and never turns worker completion into task success.
- On first use, an existing `~/.local/state/sawe/journal.json` is imported as fenced `uncertain` records; the file is preserved.


## Orca pilot (operator-supervised, not a security boundary)

1. Register this Git checkout in Orca with Add Repo. `orca.yaml` optionally prepares a per-worktree venv. No automatic agent launches.
2. In the existing Coordinator environment, run `orca status --json`, `orca skills get orchestration --full`, `orca orchestration worker-start --help` and `gh auth status`. Verify the installed CLI supports the documented flags and returns the expected JSON envelope. See https://orca.dev/docs/cli/orchestration.
3. The human creates an existing supervised task with the correct brief, issue URL, role skill, ACP and authorization; identifies the exact existing worktree; verifies dependencies, exclusive writer, current global worker budget (at most seven occupied), selected account, installed environment/model and sufficient quota. The pilot does not create tasks, choose models or derive authorization from GitHub. Do not proceed if another writer or launch could race.
4. Create a profile under `~/.config/sawe/profiles/` with the target fields (`repository`, `issue`, `task_id`, `worktree`, `agent`, `model`) and keep authorization separate: copy `examples/pilot.json` to `~/.config/sawe/pilot.json`, fill in a short expiry with timezone, and only the human changes the four approval/attestation fields after verification. The example is deliberately expired and denied. Protect the config, the executable, policies and journal from agent modification. For the pilot, do not give the Coordinator live launch permission.

```sh
sawe status
sawe check 'OWNER/REPO#1'
sawe dispatch 'OWNER/REPO#1'  # observe only
# HUMAN ONLY, after inspecting the exact task/worktree and checking capacity again:
sawe dispatch 'OWNER/REPO#1' --live
```

The CLI issues `orca orchestration worker-start --task ... --worktree identity:... --agent ... --model ... --full --json` only after OPA allows the action. Actual receipt shape may vary by Orca version; no completion is inferred. `gh issue view` confirms the issue is open. No GH writes. No polling. Continue using native Orca events and ACP outside SAWE.

The journal (`~/.local/state/sawe/journal.json`) is written before launch, under a POSIX file lock. **One launch attempt per journal**, even on timeout or error. A receipt does not prove effective model, completion or exit. `sawe status` reports only this journal, not global workers. Never clear it to retry an uncertain launch. Inspect Orca task/dispatch, GitHub and worktree; only a human may archive the journal after confirming the outcome and absence of conflicting activity, then configure a new pilot. This lock serializes cooperating local SAWE calls only, not external launches.

The config and journal are not a privilege boundary: a same-user process with arbitrary shell/file access can bypass them or call Orca directly. The CLI accepts a config path for development; it must not be treated as human authentication. The Coordinator skill in `integration/SKILL.md` is read-only guidance; install only after reviewing permissions. Do not enable autonomous enforcement until the trusted configuration, inventory, authorization and runtime boundaries are implemented and tested. Live Orca integration has not been tested in the packaging environment.

## CI

- Mandatory on pushes and pull requests: Ubuntu only, Python 3.11 and 3.13, OPA checks, pytest and packaging. Superseded runs of the same branch are cancelled.
- macOS compatibility runs on demand (`workflow_dispatch`) and on release publication (`.github/workflows/macos-compat.yml`); it is not a required check for merge.

## Architecture

`sawe` exports Action, Decision, Capability, Engine and the DecisionEngine protocol. Capabilities provide observed facts and execute a concrete action. The generic `sawe.opa` backend evaluates a policy given JSON input. `sawe_orca` supplies the domain, adapter, policy and CLI. The core does not import the integration package. Domain facts are not inferred by an LLM. The engine returns an observed decision or submission receipt, never an assumed effect.

The narrow policy is derived from workflow v1.6.8 §§2, 4.2, 6, 7.1, 7.3; full workflow enforcement is outside scope. Human attestations are temporary pilot preconditions, not automatic verification. The developer-only one-shot design intentionally avoids inventing an Orca worker inventory schema. No Reviewer/Planner/Architect dispatch, ACP parser, automatic global worker limit, PDDL, HTTP/MCP, or recovery of notification routing yet.

Next: qualify live CLI and global inventory, durable per-operation reservations, reliable authorization and model/account verification, ACP and review routes; then add a second production domain and PDDL planning (shadow mode), without coupling capabilities to Rego. The Acessilia Core can eventually import the library and supply its own domain and adapters.

## GitHub

```sh
git init -b main
git add .
git commit -m 'feat: bootstrap SAWE execution kernel'
gh repo create sawe --private --source=. --remote=origin --push
```

Choose repository owner, visibility and license before publication. The starter intentionally has no chosen license; add one before making it open source. The distribution name `sawe-engine` is provisional and has not been checked for PyPI availability. CI runs Python tests on Linux/macOS, real OPA validation, builds wheel/sdist and uploads them as GitHub Actions artifacts. It does not deploy or publish packages or access real Orca/GitHub credentials.
