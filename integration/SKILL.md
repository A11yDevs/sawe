---
name: sawe-pilot
description: Read SAWE's view of a PR lifecycle (sawe next) and inspect operations for the Orca pilot, without launching live workers.
---
SAWE is in shadow mode: it informs, the workflow decides. It never authorizes anything.

## PR lifecycle

Run `sawe next OWNER/REPO#PR --profile acessilia-observe` (the profile fixes the repository) at lifecycle moments only: a report was published, HEAD or base changed, checks finished, before asking for a merge decision, after a merge, or when a session starts. Never poll.

Read in this order:

1. `acp_validation.status`: if not `available`, SAWE proves nothing; use the workflow alone and report it.
2. `next_kind`, then `next`:
   - `action`: the only operational recommendation. Confirm it against the workflow and the current authorization before acting. `maintainer_review` means asking the maintainer to decide, never merging.
   - `pending_stage`: names what has not been reported; not a recommendation to dispatch.
   - `waiting`: do nothing new; `blocked` says why.
   - `reconciliation`: settle the evidence in `findings.gaps` or the operation in `operations` first.
   - `terminal`: the PR is merged or closed.
3. `blocked`: what still prevents readiness.
4. `transitions`: eligible ones in order of precedence, and `unmet` for the others. Act on one at a time.
5. `findings.items`: state of each finding. `null` facts are unknown, never false.

If SAWE and the workflow disagree, follow the workflow and record: PR, HEAD, `next`/`next_kind`, what was done and why. Do not edit reports or configuration to make SAWE agree.

Known limits: every PR is expected to go through implementation, technical review and architectural review, so classes the workflow shortens (for example `docs` and `fix`) stay at a `pending_stage`; a follow-up PR whose implementation-report cites findings of another PR shows `reconciliation` with `correction_finding_not_linked`.

## Operations

Use `sawe status` for the durable journal and Orca worker summary, `sawe doctor` for installation/configuration/dependencies, and `sawe check OWNER/REPO#ISSUE --profile NAME` to evaluate preconditions. `sawe dispatch ... --profile NAME` without `--live` only evaluates; `sawe reconcile` compares pending operations with Orca and never infers success. Never run `--live`, edit `~/.config/sawe/`, or clear the journal. A human performs the initial controlled live test; continue to use the existing workflow for other operations. A successful observation is not authorization to bypass the existing workflow.
