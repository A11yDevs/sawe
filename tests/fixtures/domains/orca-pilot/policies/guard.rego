package sawe.pilot
import rego.v1

# Synthetic Orca adapter fixture. No application-specific rules.
reasons contains "UNSUPPORTED_ACTION" if { input.action.name != "dispatch_developer" }
reasons contains "UNAUTHORIZED_TARGET" if { not input.facts.authorized == true }
reasons contains "ISSUE_NOT_OPEN" if { not input.facts.issue_open == true }
reasons contains "LAUNCH_BUDGET_UNVERIFIED" if { not input.facts.budget_attested == true }
reasons contains "MODEL_OR_ACCOUNT_UNVERIFIED" if { not input.facts.profile_attested == true }
reasons contains "DEPENDENCIES_OR_WORKTREE_UNVERIFIED" if { not input.facts.prerequisites_attested == true }
reasons contains "DUPLICATE_OR_UNCERTAIN" if { not input.facts.unused == true }
reasons contains "ORCA_UNAVAILABLE" if { not input.facts.orca_available == true }
reasons contains "CAPACITY_UNAVAILABLE" if { not input.facts.capacity_available == true }
reasons contains "DUPLICATE_OPERATION" if { not input.facts.no_duplicate == true }

default allow := false
allow if {
  input.action.name == "dispatch_developer"
  input.facts.authorized == true
  input.facts.issue_open == true
  input.facts.budget_attested == true
  input.facts.profile_attested == true
  input.facts.prerequisites_attested == true
  input.facts.unused == true
  input.facts.orca_available == true
  input.facts.capacity_available == true
  input.facts.no_duplicate == true
  count(reasons) == 0
}

decision := {"allow": allow, "reasons": sort([r | some r in reasons])}
