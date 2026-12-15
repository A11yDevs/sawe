package sawe.documents
import rego.v1

# Synthetic example policy. Eligible comes from the observed document; an export
# also needs a human decision about exactly these revisions.
known := {"extract_structure", "validate_structure", "correct_structure", "export_document"}

reasons contains "UNSUPPORTED_ACTION" if { not input.action.name in known }
reasons contains "PRECONDITIONS_NOT_PROVEN" if { not input.facts.eligible == true }
reasons contains "EXPORT_NOT_AUTHORIZED" if {
  input.action.name == "export_document"
  not input.facts.authorized == true
}

default allow := false
allow if {
  input.action.name in known
  input.facts.eligible == true
  count(reasons) == 0
}

decision := {"allow": allow, "reasons": sort([r | some r in reasons])}
