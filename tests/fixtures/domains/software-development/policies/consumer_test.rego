package sawe.consumer_test
import rego.v1
import data.sawe.consumer

asks(capability, facts) := {"action": {"name": capability, "target": "t"}, "facts": object.union({"consumer": "coordinator", "operation": false}, facts)}
judged := {"operation": true, "admitted": true}

test_every_query_is_allowed if { every q in consumer.queries { consumer.allow with input as asks(q, {}) } }
test_what_has_no_operation_is_recorded if { every c in {"workflow.next@1", "workflow.register@1"} { consumer.allow with input as asks(c, {}) } }
test_what_was_judged_is_recorded if { every c in consumer.of_an_operation { consumer.allow with input as asks(c, judged) } }
test_what_was_not_judged_is_not if {
  every c in consumer.of_an_operation {
    every facts in [{}, {"operation": true}, {"operation": true, "admitted": false}, {"admitted": true}] {
      consumer.decision == {"allow": false, "reasons": ["NOT_ADMITTED"]} with input as asks(c, facts)
    }
  }
}
test_a_panel_only_reads if {
  every c in consumer.of_an_operation { consumer.decision.reasons == ["ONLY_READS"] with input as asks(c, object.union(judged, {"consumer": "panel"})) }
  consumer.decision.reasons == ["ONLY_READS"] with input as asks("workflow.next@1", {"consumer": "panel"})
  consumer.allow with input as asks("workflow.status@1", {"consumer": "panel"})
}
test_what_is_sensitive_or_not_known if {
  every c in {"workflow.dispatch@1", "workflow.close@1", "workflow.recover@1", "dispatch_developer", "role.status", "workflow.status"} {
    consumer.decision.reasons == ["UNSUPPORTED_CAPABILITY"] with input as asks(c, {})
  }
}
test_without_a_consumer if {
  every facts in [{"consumer": null}, {"consumer": 1}] { consumer.decision.reasons == ["NO_CONSUMER"] with input as asks("workflow.status@1", facts) }
  consumer.decision.reasons == ["NO_CONSUMER"] with input as {"action": {"name": "workflow.status@1"}, "facts": {}}
  consumer.decision.reasons == ["NO_CONSUMER", "UNSUPPORTED_CAPABILITY"] with input as {}
}
