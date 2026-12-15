package sawe.pilot
import rego.v1

valid := {"action": {"name": "dispatch_developer", "target": "demo/repo#1"}, "facts": {"authorized": true, "issue_open": true, "budget_attested": true, "profile_attested": true, "prerequisites_attested": true, "unused": true, "orca_available": true, "capacity_available": true, "no_duplicate": true}}

test_allow if { allow with input as valid }
test_missing_facts if { not allow with input as {"action": {"name": "dispatch_developer"}, "facts": {}} }
test_each_required_fact if {
  every key, _ in valid.facts {
    bad := object.union(valid, {"facts": object.union(valid.facts, {key: false})})
    not allow with input as bad
  }
}
test_unsupported if { not allow with input as object.union(valid, {"action": {"name": "dispatch_reviewer"}}) }
