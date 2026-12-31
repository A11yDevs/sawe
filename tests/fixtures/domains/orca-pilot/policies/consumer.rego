package sawe.consumer
import rego.v1

# What a consumer of the profile may ask of this domain, besides what the profile lists for it: this may deny, and opens nothing.
# The name of a consumer is only declared. It says nothing of an effect: those are for the other policy and a person.
queries := {
  "workflow.status@1", "host.doctor@1", "workflow.check@1", "workflow.context@1", "workflow.plan@1", "workflow.propose@1", "domain.list@1",
  "domain.show@1", "profile.list@1", "profile.show@1", "planning.verify@1", "workflow.operation@1", "workflow.reconcile.preview@1",
}
of_an_operation := {"workflow.track@1", "workflow.associate@1", "workflow.reconcile@1"}
records := {"workflow.next@1", "workflow.register@1"} | of_an_operation
# A panel shows what there is, whatever the profile lists for it.
only_read := {"panel"}

reasons contains "UNSUPPORTED_CAPABILITY" if { not known }
reasons contains "NO_CONSUMER" if { not declared }
reasons contains "ONLY_READS" if { input.action.name in records; input.facts.consumer in only_read }
# A record of an operation is of one that was judged; what has none yet says so.
reasons contains "NOT_ADMITTED" if { input.action.name in of_an_operation; not judged }
reasons contains "NOT_ADMITTED" if { input.facts.operation == true; not input.facts.admitted == true }

# Each apart: a "not" over what is absent would say nothing, instead of yes.
known if { input.action.name in (queries | records) }
declared if { is_string(input.facts.consumer) }
judged if { input.facts.operation == true; input.facts.admitted == true }

default allow := false
allow if { count(reasons) == 0 }
decision := {"allow": allow, "reasons": sort([r | some r in reasons])}
