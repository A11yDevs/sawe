package sawe.documents
import rego.v1

ask(name, facts) := {"action": {"name": name, "target": "report"}, "facts": facts}

test_eligible_work_needs_no_decision if { allow with input as ask("extract_structure", {"eligible": true, "authorized": false}) }
test_unknown_preconditions if { not allow with input as ask("extract_structure", {"eligible": null}) }
test_missing_facts if { not allow with input as ask("extract_structure", {}) }
test_export_needs_a_decision if { not allow with input as ask("export_document", {"eligible": true, "authorized": false}) }
test_a_decision_does_not_make_it_eligible if { not allow with input as ask("export_document", {"eligible": false, "authorized": true}) }
test_authorized_export if { allow with input as ask("export_document", {"eligible": true, "authorized": true}) }
test_unsupported if { not allow with input as ask("publish", {"eligible": true, "authorized": true}) }
