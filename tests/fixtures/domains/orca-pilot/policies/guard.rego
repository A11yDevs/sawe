package sawe.pilot
import rego.v1

# Synthetic Orca adapter fixture. No application-specific rules.
# Four actions: dispatching a developer, dispatching a reviewer for the technical review of a PR, dispatching an
# architect for the architectural review or the reassessment of a PR, and publishing the review of an operation whose
# contract asks for it. Anything else is refused, and so is every fact that is
# missing, null or not the value asked for. Each action has its own facts: those of one never open another.
supported := {"dispatch_developer", "dispatch_reviewer", "dispatch_architect", "publish_review"}

reasons contains "UNSUPPORTED_ACTION" if { not input.action.name in supported }

reasons contains r if { input.action.name == "dispatch_developer"; some r in dispatch }
reasons contains r if { input.action.name == "dispatch_reviewer"; some r in reviewer_dispatch }
reasons contains r if { input.action.name == "dispatch_architect"; some r in architect_dispatch }
reasons contains r if { input.action.name == "publish_review"; some r in publish }

dispatch contains "UNAUTHORIZED_TARGET" if { not input.facts.authorized == true }
dispatch contains "ISSUE_NOT_OPEN" if { not input.facts.issue_open == true }
dispatch contains "LAUNCH_BUDGET_UNVERIFIED" if { not input.facts.budget_attested == true }
dispatch contains "MODEL_OR_ACCOUNT_UNVERIFIED" if { not input.facts.profile_attested == true }
dispatch contains "DEPENDENCIES_OR_WORKTREE_UNVERIFIED" if { not input.facts.prerequisites_attested == true }
dispatch contains "DUPLICATE_OR_UNCERTAIN" if { not input.facts.unused == true }
dispatch contains "ORCA_UNAVAILABLE" if { not input.facts.orca_available == true }
dispatch contains "CAPACITY_UNAVAILABLE" if { not input.facts.capacity_available == true }
dispatch contains "DUPLICATE_OPERATION" if { not input.facts.no_duplicate == true }
# Orca answered, of one Run alone. It says why ORCA_UNAVAILABLE, which is always there with it: only false gives it, so that
# a host that does not send this fact decides as before.
dispatch contains "ORCA_ONE_RUN_ONLY" if { input.facts.inventory_of_all_runs == false }
# The purpose has a permission set and the worktree was seen without it. As above, only false gives it (C-06, #107).
dispatch contains "PERMISSIONS_NOT_APPLIED" if { input.facts.permissions_applied == false }
# The terminal was seen to be of no Run, or of another one, and the agent not to list the model (#116). Only false gives them.
dispatch contains "TERMINAL_NOT_OF_RUN" if { input.facts.terminal_of_run == false }
dispatch contains "MODEL_NOT_LISTED" if { input.facts.model_listed == false }

# A reviewer is dispatched on an open PR at the revisions it was authorized for, with the contract its purpose asks for.
# Authorized by an exact grant or, V08-R1 of #68, by one scoped to the PR at its revisions (``authorized_scoped``).
reviewer_dispatch contains "UNAUTHORIZED_TARGET" if {
  not input.facts.authorized == true
  not input.facts.authorized_scoped == true
}
reviewer_dispatch contains "PR_NOT_OPEN" if { not input.facts.pr_open == true }
reviewer_dispatch contains "SNAPSHOT_NOT_CURRENT" if { not input.facts.snapshot_current == true }
reviewer_dispatch contains "CONTRACT_UNSUPPORTED" if { not input.facts.contract_supported == true }
reviewer_dispatch contains "LAUNCH_BUDGET_UNVERIFIED" if { not input.facts.budget_attested == true }
reviewer_dispatch contains "MODEL_OR_ACCOUNT_UNVERIFIED" if { not input.facts.profile_attested == true }
reviewer_dispatch contains "DEPENDENCIES_OR_WORKTREE_UNVERIFIED" if { not input.facts.prerequisites_attested == true }
reviewer_dispatch contains "DUPLICATE_OR_UNCERTAIN" if { not input.facts.unused == true }
reviewer_dispatch contains "ORCA_UNAVAILABLE" if { not input.facts.orca_available == true }
reviewer_dispatch contains "CAPACITY_UNAVAILABLE" if { not input.facts.capacity_available == true }
reviewer_dispatch contains "DUPLICATE_OPERATION" if { not input.facts.no_duplicate == true }
reviewer_dispatch contains "ORCA_ONE_RUN_ONLY" if { input.facts.inventory_of_all_runs == false }
reviewer_dispatch contains "PERMISSIONS_NOT_APPLIED" if { input.facts.permissions_applied == false }
reviewer_dispatch contains "TERMINAL_NOT_OF_RUN" if { input.facts.terminal_of_run == false }
reviewer_dispatch contains "MODEL_NOT_LISTED" if { input.facts.model_listed == false }

# An architect, for the architectural review or the reassessment of a PR, on the same facts as a reviewer: its own rule.
architect_dispatch contains "UNAUTHORIZED_TARGET" if {
  not input.facts.authorized == true
  not input.facts.authorized_scoped == true
}
architect_dispatch contains "PR_NOT_OPEN" if { not input.facts.pr_open == true }
architect_dispatch contains "SNAPSHOT_NOT_CURRENT" if { not input.facts.snapshot_current == true }
architect_dispatch contains "CONTRACT_UNSUPPORTED" if { not input.facts.contract_supported == true }
architect_dispatch contains "LAUNCH_BUDGET_UNVERIFIED" if { not input.facts.budget_attested == true }
architect_dispatch contains "MODEL_OR_ACCOUNT_UNVERIFIED" if { not input.facts.profile_attested == true }
architect_dispatch contains "DEPENDENCIES_OR_WORKTREE_UNVERIFIED" if { not input.facts.prerequisites_attested == true }
architect_dispatch contains "DUPLICATE_OR_UNCERTAIN" if { not input.facts.unused == true }
architect_dispatch contains "ORCA_UNAVAILABLE" if { not input.facts.orca_available == true }
architect_dispatch contains "CAPACITY_UNAVAILABLE" if { not input.facts.capacity_available == true }
architect_dispatch contains "DUPLICATE_OPERATION" if { not input.facts.no_duplicate == true }
architect_dispatch contains "ORCA_ONE_RUN_ONLY" if { input.facts.inventory_of_all_runs == false }
architect_dispatch contains "PERMISSIONS_NOT_APPLIED" if { input.facts.permissions_applied == false }
architect_dispatch contains "TERMINAL_NOT_OF_RUN" if { input.facts.terminal_of_run == false }
architect_dispatch contains "MODEL_NOT_LISTED" if { input.facts.model_listed == false }

# The authorization is a human's, for this very text, execution, target, revisions and profile (check_binding, valid_at),
# or one scoped to the PR at its revisions (check_scoped_binding, valid_at; V08-R1 of #68).
publish contains "UNAUTHORIZED_PUBLICATION" if {
  not input.facts.authorized == true
  not input.facts.authorized_scoped == true
}
publish contains "OPERATION_NOT_OPEN" if { not input.facts.operation_open == true }
publish contains "CONTRACT_UNSUPPORTED" if { not input.facts.contract_supported == true }
publish contains "EXECUTION_UNVERIFIED" if { not input.facts.execution_verified == true }
# Running, or known to have exited with success: a human may authorize after its resource was released.
publish contains "EXECUTION_NOT_PUBLISHABLE" if { not input.facts.execution_publishable == true }
publish contains "SNAPSHOT_NOT_CURRENT" if { not input.facts.snapshot_current == true }
publish contains "REPORT_NOT_ADMISSIBLE" if { not input.facts.report_admissible == true }
publish contains "PUBLISHER_OUT_OF_SCOPE" if { not input.facts.publisher_in_scope == true }
publish contains "GITHUB_NOT_REACHABLE" if { input.facts.publisher_reachable == false }
# Only a new publication: a call already reserved is followed by track, and never made again.
publish contains "ALREADY_CALLED" if { not input.facts.already_called == false }

default allow := false
allow if {
  input.action.name in supported
  count(reasons) == 0
}

decision := {"allow": allow, "reasons": sort([r | some r in reasons])}
