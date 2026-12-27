package sawe.role
import rego.v1

# What the role that coordinates may ask of this domain. It says nothing of an effect: those are for the other policy and a person.
queries := {
  "role.status", "role.doctor", "role.check", "role.context", "role.plan", "role.step", "role.domain.list", "role.domain.show",
  "role.profile.list", "role.profile.show", "role.model.verify", "role.operation.show", "role.reconcile.dry-run",
  "role.worker.permissions.show", "role.worker.permissions.check", "role.worker.permissions.log",
}
of_an_operation := {"role.operation.track", "role.operation.associate", "role.reconcile"}
records := {"role.next", "role.operation.register"} | of_an_operation

reasons contains "UNSUPPORTED_ACTION" if { not input.action.name in (queries | records) }
reasons contains "ROLE_UNKNOWN" if { not input.facts.role == "coordinator" }
# A record of an operation is of one that was judged; what has none yet says so.
reasons contains "NOT_ADMITTED" if { input.action.name in of_an_operation; not judged }
reasons contains "NOT_ADMITTED" if { input.facts.operation == true; not input.facts.admitted == true }
# Who acts may be unknown, and it is told. Another agent than the expected one records nothing.
reasons contains "ANOTHER_AGENT" if { input.action.name in records; input.facts.agent == "another" }

judged if { input.facts.operation == true; input.facts.admitted == true }

default allow := false
allow if { count(reasons) == 0 }
decision := {"allow": allow, "reasons": sort([r | some r in reasons])}
