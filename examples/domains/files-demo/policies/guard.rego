package sawe.demo
import rego.v1

# Synthetic example policy: allows validating an existing local file.
reasons contains "UNSUPPORTED_ACTION" if { input.action.name != "validate_file" }
reasons contains "FILE_MISSING" if { not input.facts.exists == true }

default allow := false
allow if {
  input.action.name == "validate_file"
  input.facts.exists == true
  count(reasons) == 0
}

decision := {"allow": allow, "reasons": sort([r | some r in reasons])}
