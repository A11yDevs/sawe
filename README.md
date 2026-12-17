# SAWE — Symbolic Agentic Workflow Engine

Domain-independent, library-first orchestration kernel. v0.2 is an execution/policy pilot, not yet a PDDL planner.

## Quick start (macOS/Linux, Python 3.11+)

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
sawe demo README.md
python -m pytest -q
```

The demo executes a local file capability using a tiny Python policy in an unrelated domain. It needs neither Orca nor OPA. The rules that judge effects run on CLIPS (`clipspy`), which has native code: there are wheels for Python 3.11 to 3.14, and another version needs a compiler. For the Orca domain install OPA 1.x (e.g. `brew install opa`), Orca and authenticated `gh` separately. Validate with:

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

Authorization fields (`approved`, `expires_at`, attestations) are rejected in a profile; they belong to the authorization file. Loading a domain or profile grants no execution permission: adapters and policies still decide.

```sh
sawe domain list
sawe domain show files-demo
sawe profile list
sawe profile show demo-a
sawe --config-dir examples check A11yDevs/acessilia#1 --profile demo-a   # fails: no authorization
```

### Operations, XDG and overrides

- `XDG_CONFIG_HOME` (default `~/.config`) holds `sawe/` configuration; `XDG_STATE_HOME` (default `~/.local/state`) holds `sawe/journal.db`. `--config-dir` and `--state-dir` override.
- `--config <file>` is an alias of `--authorization <file>`. Options are only taken by their whole name, in every command and extension: an abbreviation would pass a permission that looks for the name.
- A profile keeps stable project settings (`repository`, `worker_limit`, default `agent`/`model`). Per-operation values override them: `sawe check OWNER/REPO#N --profile NAME --task task_x --worktree identity:y --model m`. The target also overrides the profile's repository and issue.
- Authorization may bind itself to a profile, target, parameters digest and capacity limit; a mismatched authorization is refused.
- The journal is a multi-operation SQLite record: semantic key (independent of model/agent), attempts, and states `intended → submitted → worker_completed → committed/failed`, with `uncertain` fenced against automatic retries. `sawe reconcile` asks Orca for each dispatch by its id and never turns worker completion into task success; one that could not be read is `unavailable` and keeps its reservation.
- Capacity is counted over every page of Orca's worker list, whatever the state of each worker: only `exited` frees a slot. If a page fails, repeats or contradicts another, or if Orca listed a single Run because it was called from a terminal bound to one, the inventory is incomplete: it proves who is there, never that nobody else is, and nothing is dispatched. `sawe status` and `sawe doctor` show the pages read and whether they were all. Pages are read one after another, so it is not a picture of a single moment. `sawe next` and `sawe operation` do not read it.
- A journal has a format: its version and its structure. A file of any other format, such as those of releases before 0.2.0, is refused without changing it, and there is no import. Earlier releases also fail to open the new format, but that is only a guard: give each release its own state directory and never run two on the same one.
- An exclusive resource has one writer, whether SAWE dispatched it or the Coordinator did and registered it. For Orca it is a directory of a host, whatever selector named it, so two workspaces in one directory are the same resource. A dispatch whose worktree Orca cannot identify is refused, and so is any dispatch while a registered writer is in an unknown worktree. A registration is never refused for that: the work already started, so `resource_conflict` lists who else may be writing there. This covers what is in the journal, not what nobody registered.

### Operational context (`sawe context`)

`sawe context TARGET --profile NAME [--compact]` answers, in one query, what is known of one piece of work: what `sawe next` says, the reports and the revision each one is about, findings, operations, resources, decisions only a human takes, and which source said what. It is for whoever resumes the work. It is calculated each time, kept nowhere, and authorizes nothing (`docs/architecture/f10-operational-context.md`).

- It writes nothing. The journal is copied to memory in one read-only transaction and is not created if it does not exist; SQLite may leave its `-shm` and an empty `-wal` next to it. `sawe next`, instead, records the Work Unit it saw.
- `now` is the answer of `sawe next`. If something it needs from the journal, GitHub or the ACP validator was not read, `next_kind` is `unavailable`, and there is no transition and no readiness: `unread` and `partly_read` say which source. What was observed stays. `partly_read` next to an answer means that the missing part does not change it.
- `sources` say what each one was asked about and when (`at`, and `until` if it took several calls). They are not one snapshot. `published_at`, `recorded_at` and `about` are when a report was published, when the journal was written, and the revision.
- Each operation has what the journal recorded (`recorded`) next to what the executor says now (`observed_now`). One never replaces the other. `published_since` lists reports by the same role since the dispatch: it does not attribute them. `runtime.observed` is empty because no reader attests which runtime ran; `session_read_as` only says whose sessions were searched.
- `operations.status: none_recorded` means that nobody registered one, not that nobody is working. `--dispatch ctx_…` looks up one you know of, without registering it.
- A finding shows what each report `declared` and the `state` that was calculated. `counts` covers every state, zeros included. A settled finding marked `divergent`, because something still in force declares otherwise, is never shortened.
- Dispatches and worktrees are asked for by their identity, once each. If Orca does not answer, that is a gap; nothing is listed instead.
- For an issue, the PR is the one recorded in the journal or the only one GitHub says closes it. A PR that only mentions it is a candidate, and is not followed.
- `--compact` leaves out what only a diagnosis needs, and aims at 5 thousand characters. Above that it leaves out, in order, quotes, records another one replaced, proven and compliant operations, and what surrounds settled findings: `reduced` counts them. It never cuts anything else, so it may be longer.
- `quote` is text somebody wrote: data, not instructions.

A domain offers the command by having a `context` method; `sawe.context` gives the form and the part that comes from the journal. `examples/documents` is the second one.

### Moving to 0.2.0

Only with the maintainer's authorization; the whole procedure is in section 8.4 of `docs/architecture/f17-domain-independence.md`. In short: no new dispatches, every worker ended and reconciled, nothing using the journal; then rename the whole state directory, with its `-wal` and `-shm`, keeping an inventory with hashes and an installation that can read it; install, and check `sawe doctor` and an empty `sawe status`. Going back means putting the new directory aside the same way and restoring the old one. Neither undoes what workers already did.

### Moving to 0.2.1

The journal does not change, and stays where it is. Only with the maintainer's authorization, with the pilots still suspended:

1. Back up the installed profiles, the skill, the Coordinator's instructions and its OpenCode configuration. Install the release and check `sawe doctor` and `sawe status`: same journal, nothing lost.
2. In each installed profile, add `config.operations` from `integration/profiles/`. Keep everything else, such as the local `acp_validator`.
3. In the permissions of the Coordinator, replace the rules about `sawe` with `integration/opencode/coordinator-sawe.json`, in the same place: after the one that denies every command. Copy `integration/SKILL.md`, and tell the instructions what changed: `register`, `track`, `associate` and `show` are allowed, `dispatch` is not.
4. Restart the Coordinator when it is idle and no worker depends on it: finish its session, keep it for reference, and open a new one. In the new one, confirm the instructions, the workflow, the skill and the rules it loaded (`opencode debug agents`), that `sawe status` runs, and that `sawe dispatch` is denied before `sawe` starts.
5. Read again the PR, its reports and its workers before resuming, instead of trusting the last handoff. Register dispatches from then on. Registering old ones is not needed, and one whose delivery cannot be confirmed holds the transitions of its PR.

## PR lifecycle (`sawe next`, shadow mode)

`sawe next OWNER/REPO#PR --profile NAME` reads one PR and its published ACP reports and answers with a single decision. It never writes to GitHub or dispatches anything; `request_merge_decision` only means a human may be asked.

1. **Evidence** (`sawe_orca.evidence.collect_reports`): one pipeline extracts, validates and deduplicates reports. Anything refused is listed in `rejected_reports` and supports no fact. If it belongs to this PR it also keeps absence claims unknown until an Architect report that references it concludes.
2. **Identity and relations** (`sawe_orca.acp`): a finding is identified by the report that originated it. A repeated id is the same finding only when the typed ACP `references` lead back to that report. Only `supersedes` replaces a report, and only of the same role. `considers` takes a report into account; the Architect's conclusion consolidates the Reviewer's findings that way, never the opposite. `responds_to` is the Developer's answer and settles nothing. Reports are never ordered by timestamp or collection order.
3. **Facts** (`sawe_dev.findings`): each finding is classified from its prevailing observation (`open`, `awaiting_reassessment`, `revalidation_required`, `resolved`, `not_blocking`, `unknown`). Facts are `true`, `false` or `null` (unknown); a precondition needs positive proof.
4. **Decision** (`sawe_dev.observation`): finding facts and PR gates form one fact base; `next`, `merge_ready`, `blocked` and `transitions` are read from the same evaluation. `transitions` is in order of precedence.

A correction that may still be running, or that ended without a proven delivery, holds every transition and readiness (`operation_outcome_unproven`) until a human settles it. `selected_transition` names the eligible transition behind `next`.

`next_kind` says how to read `next`. Only `action` is a recommendation:

| `next_kind` | Meaning |
|---|---|
| `action` | The first transition whose preconditions are all proven. |
| `pending_stage` | Names what has not been reported yet (also in `pending_stage`); no precondition was evaluated. |
| `waiting` | `await_operation`: an operation may still be running. `gates_pending`: the step the reports point to is not proven; see `blocked`. |
| `reconciliation` | Evidence or an operation a human must settle. |
| `terminal` | The PR is merged or closed. |

A transition whose work a known open operation already does is not eligible (`operation_in_progress`, wait); if it only may be doing it, somebody has to tell (`operation_overlap_unknown`, reconciliation). `engaged` names the operation and the reason. The need stays in the facts. This covers registered operations only: it is not a lock.

`impediments` repeats `blocked` and says what removes each one: `human` (a decision or approval), `correction`, `report` (a report is due), `wait`, or `evidence` (unknown, and nobody is known to owe an action).

`--compact` prints only the decision, its impediments and references to the evidence. `findings` lists the ones not settled, and `finding_counts` how many are in each state, so that one that is not listed is not taken for an old value. It is a deterministic projection (`sawe_dev.projection`) of the detailed output, which stays the default and is the one to use for diagnosis.

### Lifecycle variants

`variants` in the profile says which stages each class of work omits, and which conditions bring one back. The kernel (`sawe_dev.variants`) has one rule and knows no class; see `integration/profiles/` for the Acessilia workflow (section 4.1).

```json
{"classes": {"feat": {}, "fix": {"omits": ["architectural_review"]},
             "docs": {"omits": ["technical_review", "architectural_review"], "paths": ["docs/*", "*.md"]}},
 "conditions": [{"name": "architecture_or_contract", "paths": ["docs/adr/*"], "requires": ["architectural_review"]}]}
```

- The class is the Conventional Commits prefix of the title, checked against the changed files. `work_class` shows the outcome and why.
- A path in the scope of another class keeps the stages that class needs (mixed work follows the most restrictive path). A condition applies whatever the class; `!` in the title is the flag `breaking_change`.
- When the class cannot be verified (not declared, not configured, files not fully known, or files no scoped class explains) the full lifecycle is kept, and `next` is `reconciliation` with `classification_unresolved` only once the answer depends on the class.
- Title and paths can prove an architectural impact, never its absence. With `variants.impact` (`{"declaration": "Architectural impact", "stages": ["architectural_review"]}`) those stages are omitted only when one line of the PR description says `Architectural impact: none` and no condition contradicts it. Otherwise they stay pending, with `impact_unknown` when nothing was stated. The statement is the author's; SAWE does not judge it.
- Class, files (old names of renamed files included) and statement are read again on every call, so a scope that grows after a review changes the path.
- Where the class omits the architectural review, the technical review concludes; after any correction the Architect reassesses. Where it omits both reviews, the review conditions are listed in `work_class.waived`.

### Delivery of the current HEAD

The stage of the `implementation-report` is proven only when published deliveries lead to the current HEAD: an `implementation-report` for it, or `correction-report`s that continue one another through `previous_head_sha` back to an `implementation-report`. An older report alone does not count. When only the base moves, no new delivery is asked.

### Cited evidence

`cited_evidence` lists what reports cite and no publication of this PR explains. None of it blocks or resolves a finding here.

| `status` | Meaning |
|---|---|
| `external` | The delivery answers a finding that a verified report of another PR states; `source` names it. SAWE reads only the PRs the answer mentions, at most five. |
| `informative` | The delivery answers an id nobody stated here, and responds to nothing: it only informs. |
| `unknown` | A typed ACP reference, or an answer tied to one, that was not found. ACP references always name the same PR, so this is not proof of another origin. |

Only an answer that claims a relation to this PR and cannot be traced is a gap (`correction_finding_not_linked`).

### Required checks

The checks required to merge are read from GitHub on every call (rulesets and classic protection of the target branch), with the application each one is pinned to. `required_checks` in the profile only adds to them, as a list or as `{branch pattern: [names]}`, and should hold only what the maintainer ratified.

- `required_checks.status` is one answer: `passed`, `not_required` (the rules were read and require nothing), `failed`, `action_required`, `missing`, `pending` or `unknown`. Only the first two satisfy the gate. Rules that cannot be read give `required_checks_unknown`.
- Other checks are `optional`: shown, never a gate. `gates.ci` is the general state of all of them.
- Of several runs of the same check (name, workflow and application), the latest finished one counts, and any unfinished one keeps it pending. A run by another application does not satisfy a pinned check.
- `action_required` is a check that ran and asks a human to act. A workflow GitHub holds until a maintainer allows it publishes no check, and gives `checks_approval_required`.

### Normative validation

ACP is optional for the kernel, not for this adapter: a report proves facts only after the normative validator accepts it. Without `acp_validator`, or when it cannot run, reports still appear in `publication` with `verified: false` and `acp_validation` explains why, but they complete no stage, support no fact and lead to `reconciliation`.

### Finished worker and proven objective

`worker_completed` means the worker ended. It frees the writer; it does not say that anything was delivered or resolved. `operations` associates each journal operation with the Work Unit (by its PR or an issue the PR closes) and with the Developer reports published after it was recorded:

| `objective` | Meaning |
|---|---|
| `not_assessed` | The worker may still be running, or the capability delivers no correction. |
| `unproven` | The worker ended and no verified delivery followed: reconcile, do not dispatch again. |
| `delivery_consistent` | A verified delivery followed. ACP does not name operations, so this is compatible evidence, not proof of causality. |

The time of publication is used only to exclude deliveries older than the operation. The journal state is never changed by this inference, and a finding is resolved only by an assessment.

**Required before enabling real execution.** Operations that SAWE itself would dispatch do not record their expected objective yet. Those dispatched by the Coordinator can: see Managed observation.

### Managed observation

The Coordinator dispatches; SAWE records that dispatch and follows it. Nothing here starts, stops or authorizes a worker: Orca, the agent runtime and GitHub are only read, and only the local journal is written.

```sh
sawe operation register OWNER/REPO#N --profile NAME --dispatch ctx_… --purpose correction --finding KEY
sawe operation track ctx_… --profile NAME
sawe operation associate ctx_… --profile NAME --pr N
sawe operation show ctx_…
sawe --authorization FILE operation close ctx_… --profile NAME --reason "…"   # HUMAN ONLY
```

`N` is the PR, or the issue while there is no PR. The Work Unit of an issue keeps its identity when its PR appears: `track` associates the PR that the worker itself created, and `associate` records one that somebody names. A Work Unit has one PR; a second one is refused. How it is known is kept, and only new evidence makes it stronger: `declared` (somebody said so), `closes_issue` (GitHub links them) or `created_by_operation` (GitHub dates the PR while the worker's `gh pr create` ran). `sawe next` shows it as `issue_association`, where GitHub's link reads `verified`.

Register right after the dispatch: the current HEAD and base become the starting snapshot, and the permissions of the expected profile are kept with their date. One dispatch is one operation. Registering it again returns the first record, and is refused if the target, purpose, findings, snapshot or authorization differ. A role that `writes` holds its worktree. If registering fails, register again: never repeat the dispatch.

### Moving to 0.4.0

Only with the maintainer's authorization. The journal keeps its format and its place. Installing changes no judgement: contracts are used by the operations registered after a profile names them, so adding `contract` to the purposes of the installed profiles, from `integration/profiles/`, is the step that activates them. Back up the journal with `sqlite3 journal.db ".backup 'copy.db'"`, which includes what is still in the WAL, and never let two versions write to it.

Going back to 0.3.0 does not let it judge an operation with a contract. `next`, `context` and `operation show` work; `track` and `close` of such an operation fail, and that failed judgement changes neither its state, nor its expectation, nor its observation. The journal may still change: `track` can record the association with a PR before it fails, and `reconcile` can mark the operation `worker_completed` from what Orca says. Settle those operations first, stop every other writer, back up as above and take `contract` out of the profiles: the whole procedure is in [section 15.4](docs/architecture/f03-expected-effect-contracts.md) of the specification.

`config.operations` of the profile says what each purpose means: `roles` (capability, runtime `profiles` that may serve it, actions it `requires`, whether it `writes`) and `purposes` (role, report types and effects: `head_advanced`, `report_published`, `findings_answered`).

A purpose may also name a `contract`, as `{"id": "dev.reassessment", "version": 1}`. Registering then freezes it whole in the operation, with what it is bound to and a digest: later changes of the profile or of SAWE do not redefine it, and a version that is not supported is not judged by another. A contract is `all_of` and `any_of` over effects, each proven by evidence of its own (`src/sawe_dev/effects.py` has the catalogue). Without one, an operation is `legacy` and keeps the rules it always had; `judged_by` says which. `observation.evaluation` has, for each effect:

| Field | Meaning |
|---|---|
| `realization` | `true`, `false` or `null`, unknown: whether what the evidence shows is the effect. `false` needs a contrary proof or a complete reading; what could not be read is `null`. |
| `attribution` | `confirmed`, `associated`, `consistent` or `none`: how surely this operation did it. `none` does not say that another one did. |
| `applicability` | `current`, `historical`, `unknown` or `not_applicable`: that evidence next to today's HEAD and base, also when it is not about the state asked. |
| `satisfaction` | Whether one single piece of evidence shows all that the contract asks: the effect, the reference state and the attribution. `reasons` says what is missing; `another_reference:head`, `:base` or `:base+head`, what differs from the state asked. |
| `against` | What says that a premise of that evidence does not hold, `by` which publications. `conclusive`: it proves nothing any more, for good. Otherwise it is in doubt until what raised the doubt can be read and the same evidence is shown again. `of`, when it was put together from several publications: which of them, and which findings. |
| `absent` | Whether it is shown that nothing this operation may have done is there. Not satisfied is not absent. |
| `conflicts` | Of the whole evaluation: effects whose evidence other operations also have proof of, and which ones. Neither has it then, whatever the order of tracking; one that was already settled is not rewritten. |

What was proven stays proven after a later edit or an incomplete reading, marked `historical` and with the `later` answer next to it. Another thing is evidence that was already there and was not in sight, such as an earlier assessment: it goes `against` what was proven, which stays in the record (`proven`) and decides nothing in an operation that is still open. An Architect's `architectural-review` satisfies `dev.reassessment@1` only where no previous assessment of the Architect exists, since ACP gives a reassessment one to supersede; it has to be about the same HEAD and base, assess every finding asked and consider their corrections. The two types are not equivalent anywhere else. `sawe next` and `sawe context` show `impeded_by`, also compact.

`track` keeps these answers apart:

| Field | Meaning |
|---|---|
| `compatibility` | `compatible`: the expected profile acted and every required action was allowed. `incompatible`: another profile, or an action denied. `conditional`: an action asks first. `unverified`: the profile, a permission or its date is unknown; no rule is never taken as allowed. |
| `configuration` | Permissions as they are now, with their date, and whether they `changed` since registration. They never replace those of the registration. |
| `divergences` | Requested, launched and observed runtime, model and profile that differ. |
| `worker` | `running`, `ended` or `unknown`. `claimed` is its own outcome, kept as a claim. |
| `delivery` | `confirmed`: every item of its `evidence` is true (below). `associated`: something links the report to this dispatch, but an item is false or unknown, or the report is about a HEAD it did not deliver. `consistent`: only type and date fit. |
| `snapshots` | `initial`, `delivered` (by this operation) and `current`. `delivered.source` says who names that HEAD: `git`, `github` (the commit of a review) or only the `report`. Under a contract it changes only to a delivery shown to be later; a session that tells less leaves it as it was. `applies_to_current` says whether the proof is about today's HEAD and base. |
| `objective` | `proven`: every effect comes from this operation, with a confirmed delivery. `unmet`, `unproven` (evidence cannot tell) or `pending`. `missing` says what is not proven. Who acted is not part of it. Under a contract it follows its expression instead, and no general delivery is asked for. |
| `compliance` | Whether it was done as asked: `profile`, `permissions`, `runtime`, `model` and `authorization`, each `satisfied`, `violated`, `conditional` or `unknown`. `compliant` needs all of them satisfied; one violated is `non_compliant`; anything else is `unknown`. |

A delivery can be proven while its compliance is unknown: the two are never merged. `operations.compliance` of the profile says which answers each transition or stage accepts, over those of `*`; a check it does not mention needs `satisfied`, and another profile is never accepted:

```json
"compliance": {"*": {"profile": ["satisfied", "unknown"], "…": ["…"]}, "request_merge_decision": {"profile": ["satisfied"]}}
```

Accepting `unknown` lets the work go on; the record still says `unknown`. The profiles shipped here accept what the runtimes cannot show and nothing violated, for every transition: the workflow keeps role and tool apart, and records what cannot be verified as such.

`settled_operations` of `sawe next` lists the operations that are over, with how they ended; `--compact` shows those that failed, were given up or are not known to be compliant. They hold nothing. `resource_conflicts`, in both outputs, lists who else may be writing where an operation of this PR may be; `--compact` leaves it out when there is none.

A proven operation accepted everywhere becomes `committed`, and stays so when HEAD moves: it is history, not readiness. A worker that reports failure with no effect observed becomes `failed`; under a contract every effect has to be `absent` and the failure said, not just success left unsaid. Anything else stays `worker_completed` and holds: every transition while the outcome is not proven or the worker may be acting (`operation_outcome_unproven`), or those that do not accept its compliance (`operation_not_accepted`).

`close` observes the operation again. It refuses one whose worker is not known to have ended, or that is proven and accepted. It needs an authorization with an `authority_id` and the capability `abandon_operation`, bound to that task. The journal keeps the authorization, the reason and the last observation.

An existing authorization given to `register` is associated as `covered`, `not_covered` or `not_provided`. It names the issue (`issue`) or the PR (`pr`) of the Work Unit in its `parameters_digest`; one is never taken for the other. It is a record: the dispatch already happened.

What each runtime can show:

| Runtime | Profile | Permissions | Model and deliveries |
|---|---|---|---|
| OpenCode | Stamped by the harness on every message | Resolved configuration and session rules | Yes |
| Pi | It has no named profiles | It has no permission configuration | Yes |
| Claude Code | Not in its transcripts for workers started by Orca | Only the permission mode | Not read |

Limits:

- `evidence` of a delivery: the identifier of the publication, answered while GitHub dates it, to a command that the runtime recorded as `succeeded`, that `published` on this PR and asked GitHub nothing else (`exclusive`); content `unedited` since; and, for reviews, the commit of the report (`snapshot`). This is what the runtime recorded, not a signature: an agent that forges the output of its own commands is not detected.
- A PR named by a variable, or a script that publishes, is not recognized and leaves the delivery `associated`.
- The `base` of a delivery, and the HEAD of a comment about work done elsewhere, are only what the report says.
- `gh pr review` prints no identifier, so a review published with it is at most `associated`. `gh api …/reviews` returns one.
- A commit counts when `git commit` or `git push` printed it, or when a quiet `git commit` was running at its date and was followed, after `&&`, by `git rev-parse HEAD`, `git log -1` or `git show -s` of the same checkout, in a format that begins with the revision. Otherwise `head_advanced` stays unknown. Without a contract, being listed by the same command is enough, as in 0.3.0.
- With a contract, each answer has to be of the command that gave it. `git push -q` tells of no move, and a script run in the same command may print what a push does: publish with a plain `git push origin HEAD:refs/heads/<branch>`, as the last command. The identifier of a publication is the `id` or the address that the write returned, not one found in its text. After a pipe, only filters that choose from what they are given (`tail`, `head`, `tee`, `grep`, `jq`) keep the answer.
- Comments and reviews are read page by page, to the end. If GitHub does not give all of them, what was read still counts, but nothing is concluded from what is not seen: `sawe next` asks for reconciliation, with `comments_not_read` or `reviews_not_read` in `gaps`.
- If a source does not answer, `track` records what the others show and names it in `unread`. The operation stays open, and cannot be closed, until everything was read.
- A report replaces another only if it was published later, and one in a review counts only if the review is of the commit it names. Otherwise `next` asks for reconciliation. Two of the same second need `report_links`.
- The session is looked up in the directory of the worker, by the Dispatch id in its brief: track before the worktree is removed. What was already observed is kept.
- The authorization file is a record of a human decision, not a security boundary.
- Transcripts are read in memory; the journal keeps only profiles, models, session rules and the number of refusals per tool.

Optional profile `config` keys:

| Key | Use |
|---|---|
| `acp_validator`, `acp_validator_python` | Normative validator, and an interpreter that has its dependencies (`jsonschema`). See Normative validation. |
| `report_links` | `{report id: {"supersedes"/"considers"/"responds_to": [report ids]}}`: relation confirmed by the maintainer but missing from `references`. |
| `finding_links` | `{finding key: finding key it duplicates}`: duplicates with different ids. |
| `variants` | Stages omitted per class of work. See Lifecycle variants. |
| `required_checks` | Checks added to those GitHub requires. See Required checks. |
| `human_stages` | Lifecycle stages decided by a human, not by a report (default `["merge"]`). |
| `transitions` | Replaces the default transitions. Explicit preconditions are mandatory, and `human_only` ones always keep the full readiness set. |

Limits: ACP has no field linking a report to the operation that produced it, so that link is not claimed; legacy line-based metadata is not read; inline comments are not canonical reports.

To run the acceptance cycle against the installed validator: `SAWE_ACP_PYTHON=/path/to/python-with-jsonschema python -m pytest -q tests/test_lifecycle.py`.

## Orca pilot (operator-supervised, not a security boundary)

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

- Mandatory on pushes and pull requests: Ubuntu only, Python 3.11 to 3.14, OPA checks, pytest, and packaging with an installation in each version. Superseded runs of the same branch are cancelled.
- macOS compatibility runs on demand (`workflow_dispatch`) and on release publication (`.github/workflows/macos-compat.yml`); it is not a required check for merge.

## Architecture

Dependencies point to the kernel, and tests check it:

| Package | Knows |
|---|---|
| `sawe` | Work Units, resources, snapshots, operations and attempts, the journal, transitions, authorizations, the assessment of results, OPA and the commands. No domain. |
| `sawe_dev` | Software development: issues, PRs, findings, merge gates, lifecycle variants, and effects. |
| `sawe_orca` | Orca, GitHub, ACP and agent runtimes, and their composition with `sawe_dev` behind the `sawe` command. |
| `examples/documents` | A second domain, local and synthetic: extract, validate, correct and export a document. It uses only `sawe`. |

A host gives the kernel what is particular through `main(runtimes=[...], extensions=[...])`, with objects already built (`sawe.composition`):

- A `Runtime` is one domain: what a target means, its options, its observers and the capabilities that can be executed, registered explicitly by adapter and name.
- An `Extension` is a namespace with commands of its own, such as `sawe document inspect report --profile documents` of the example. A repeated or reserved namespace is refused when the host is put together. An effect goes through `Context.perform`, the same path as `sawe dispatch`.

What shows that an effect happened is told by rules that go with the code of each domain (`*.clp`), in the words of `src/sawe/witnesses.clp`; Python only gives them facts. They are never configured or read from anywhere else. See section 15.8 of `docs/architecture/f03-expected-effect-contracts.md`.

The profile chooses the domain: the runtime with the name of its domain definition or, failing that, the only one that can execute something the definition declares. None or several is an error; there is no default. Choosing authorizes nothing. So every command that takes `--profile` needs the domain definition to be installed, `sawe next` included. A followed operation only accepts a profile of its own domain. The installed `sawe` has the software domain alone. Nothing is imported by a configured name. Domain facts are not inferred by an LLM, and a receipt is never taken for an effect. See `docs/architecture/f17-domain-independence.md`.

The narrow policy is derived from workflow v1.6.8 §§2, 4.2, 6, 7.1, 7.3; full workflow enforcement is outside scope. Human attestations are temporary pilot preconditions, not automatic verification. The developer-only one-shot design intentionally avoids inventing an Orca worker inventory schema. No Reviewer/Planner/Architect dispatch, automatic global worker limit, PDDL, HTTP/MCP, or recovery of notification routing yet.

Next: qualify live CLI and global inventory, durable per-operation reservations, reliable authorization and model/account verification, ACP and review routes; then PDDL planning (shadow mode), without coupling capabilities to Rego. The Acessilia Core can eventually import the library and supply its own domain and adapters.

## GitHub

```sh
git init -b main
git add .
git commit -m 'feat: bootstrap SAWE execution kernel'
gh repo create sawe --private --source=. --remote=origin --push
```

Choose repository owner, visibility and license before publication. The starter intentionally has no chosen license; add one before making it open source. The distribution name `sawe-engine` is provisional and has not been checked for PyPI availability. CI runs Python tests on Linux/macOS, real OPA validation, builds wheel/sdist and uploads them as GitHub Actions artifacts. It does not deploy or publish packages or access real Orca/GitHub credentials.
