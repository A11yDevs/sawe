package sawe.role_test
import rego.v1
import data.sawe.role

asks(action, facts) := {"action": {"name": action, "target": "t"}, "facts": object.union({"role": "coordinator", "agent": null, "operation": false}, facts)}
judged := {"operation": true, "admitted": true}

test_every_query_is_allowed if { every q in role.queries { role.allow with input as asks(q, {}) } }
test_what_has_no_operation_is_recorded if { every a in {"role.next", "role.operation.register"} { role.allow with input as asks(a, {}) } }
test_what_was_judged_is_recorded if { every a in role.of_an_operation { role.allow with input as asks(a, judged) } }
test_what_was_not_judged_is_not if {
  every a in role.of_an_operation {
    every facts in [{}, {"operation": true}, {"operation": true, "admitted": false}, {"admitted": true}] {
      role.decision == {"allow": false, "reasons": ["NOT_ADMITTED"]} with input as asks(a, facts)
    }
  }
}
test_another_agent_only_reads if {
  every a in role.of_an_operation { role.decision.reasons == ["ANOTHER_AGENT"] with input as asks(a, object.union(judged, {"agent": "another"})) }
  role.decision.reasons == ["ANOTHER_AGENT"] with input as asks("role.next", {"agent": "another"})
  role.allow with input as asks("role.status", {"agent": "another"})
}
test_unknown_action if {
  every a in {"role.dispatch", "role.operation.close", "role.operation.recover", "dispatch_developer", "role.other",
    "role.worker.dispatch", "role.worker.permissions.apply", "role.worker.permissions.remove"} {
    role.decision.reasons == ["UNSUPPORTED_ACTION"] with input as asks(a, {})
  }
}
test_unknown_role if {
  role.decision.reasons == ["ROLE_UNKNOWN"] with input as asks("role.status", {"role": "other"})
  not role.allow with input as {"action": {"name": "role.status"}, "facts": {}}
}
test_what_is_of_the_extension_only_reads if {
  every a in {"role.worker.permissions.show", "role.worker.permissions.check", "role.worker.permissions.log"} { a in role.queries; not a in role.records }
}
