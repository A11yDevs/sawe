package sawe.demo
import rego.v1

valid := {"action": {"name": "validate_file", "target": "README.md"}, "facts": {"exists": true}}

test_allow if { allow with input as valid }
test_missing_file if { not allow with input as {"action": {"name": "validate_file"}, "facts": {"exists": false}} }
test_unsupported if { not allow with input as object.union(valid, {"action": {"name": "other"}}) }
