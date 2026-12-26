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
test_unsupported if { not allow with input as object.union(valid, {"action": {"name": "dispatch_other"}}) }
test_developer_facts_do_not_open_architect if {
  not allow with input as object.union(valid, {"action": {"name": "dispatch_architect"}})
}

publication := {"action": {"name": "publish_review", "target": "demo/repo#1"}, "facts": {"authorized": true, "operation_open": true, "contract_supported": true, "execution_verified": true, "execution_publishable": true, "snapshot_current": true, "report_admissible": true, "publisher_in_scope": true, "already_called": false}}

test_publish_allow if { allow with input as publication }
test_publish_refused_by_default if { not allow with input as {"action": {"name": "publish_review"}, "facts": {}} }
test_publish_each_fact_false if {
  every key, value in publication.facts {
    bad := object.union(publication, {"facts": object.union(publication.facts, {key: value == false})})
    not allow with input as bad
  }
}
test_publish_each_fact_missing if {
  every key, _ in publication.facts {
    bad := {"action": publication.action, "facts": object.remove(publication.facts, [key])}
    not allow with input as bad
  }
}
test_publish_each_fact_null if {
  every key, _ in publication.facts {
    bad := object.union(publication, {"facts": object.union(publication.facts, {key: null})})
    not allow with input as bad
  }
}
test_publish_reasons if {
  d := decision with input as object.union(publication, {"facts": object.union(publication.facts, {"already_called": true, "authorized": false})})
  d == {"allow": false, "reasons": ["ALREADY_CALLED", "UNAUTHORIZED_PUBLICATION"]}
}
# P072-R1: what may be published is of an execution running, or known to have exited with success; running alone is not asked.
test_publish_ended_well_allow if {
  allow with input as object.union(publication, {"facts": object.union(publication.facts, {"execution_running": false})})
}
test_publish_not_publishable_refused if {
  every value in [false, null] {
    d := decision with input as object.union(publication, {"facts": object.union(publication.facts, {"execution_running": true, "execution_publishable": value})})
    d == {"allow": false, "reasons": ["EXECUTION_NOT_PUBLISHABLE"]}
  }
}
test_publish_publishable_missing_refused if {
  d := decision with input as {"action": publication.action, "facts": object.union(object.remove(publication.facts, ["execution_publishable"]), {"execution_running": true})}
  d == {"allow": false, "reasons": ["EXECUTION_NOT_PUBLISHABLE"]}
}
test_publish_facts_do_not_open_dispatch if {
  not allow with input as {"action": {"name": "dispatch_developer"}, "facts": publication.facts}
}

reviewer := {"action": {"name": "dispatch_reviewer", "target": "demo/repo#1"}, "facts": {"authorized": true, "pr_open": true, "snapshot_current": true, "contract_supported": true, "budget_attested": true, "profile_attested": true, "prerequisites_attested": true, "unused": true, "orca_available": true, "capacity_available": true, "no_duplicate": true}}

test_reviewer_allow if { allow with input as reviewer }
test_reviewer_refused_by_default if { not allow with input as {"action": {"name": "dispatch_reviewer"}, "facts": {}} }
test_reviewer_each_fact_false if {
  every key, _ in reviewer.facts {
    bad := object.union(reviewer, {"facts": object.union(reviewer.facts, {key: false})})
    not allow with input as bad
  }
}
test_reviewer_each_fact_missing if {
  every key, _ in reviewer.facts {
    bad := {"action": reviewer.action, "facts": object.remove(reviewer.facts, [key])}
    not allow with input as bad
  }
}
test_reviewer_each_fact_null if {
  every key, _ in reviewer.facts {
    bad := object.union(reviewer, {"facts": object.union(reviewer.facts, {key: null})})
    not allow with input as bad
  }
}
test_reviewer_reasons if {
  d := decision with input as object.union(reviewer, {"facts": object.union(reviewer.facts, {"snapshot_current": false, "pr_open": false, "contract_supported": false})})
  d == {"allow": false, "reasons": ["CONTRACT_UNSUPPORTED", "PR_NOT_OPEN", "SNAPSHOT_NOT_CURRENT"]}
}
test_developer_facts_do_not_open_reviewer if {
  not allow with input as {"action": {"name": "dispatch_reviewer"}, "facts": valid.facts}
}
test_reviewer_facts_do_not_open_developer if {
  not allow with input as {"action": {"name": "dispatch_developer"}, "facts": reviewer.facts}
}
test_reviewer_facts_do_not_open_publish if {
  not allow with input as {"action": {"name": "publish_review"}, "facts": reviewer.facts}
}
test_publish_facts_do_not_open_reviewer if {
  not allow with input as {"action": {"name": "dispatch_reviewer"}, "facts": publication.facts}
}

architect := {"action": {"name": "dispatch_architect", "target": "demo/repo#1"}, "facts": reviewer.facts}

test_architect_allow if { allow with input as architect }
test_architect_refused_by_default if { not allow with input as {"action": {"name": "dispatch_architect"}, "facts": {}} }
test_architect_each_fact_false if {
  every key, _ in architect.facts {
    bad := object.union(architect, {"facts": object.union(architect.facts, {key: false})})
    not allow with input as bad
  }
}
test_architect_each_fact_missing if {
  every key, _ in architect.facts {
    bad := {"action": architect.action, "facts": object.remove(architect.facts, [key])}
    not allow with input as bad
  }
}
test_architect_each_fact_null if {
  every key, _ in architect.facts {
    bad := object.union(architect, {"facts": object.union(architect.facts, {key: null})})
    not allow with input as bad
  }
}
test_architect_reasons if {
  d := decision with input as object.union(architect, {"facts": object.union(architect.facts, {"snapshot_current": false, "pr_open": false, "contract_supported": false})})
  d == {"allow": false, "reasons": ["CONTRACT_UNSUPPORTED", "PR_NOT_OPEN", "SNAPSHOT_NOT_CURRENT"]}
}
test_architect_facts_do_not_open_developer if {
  not allow with input as {"action": {"name": "dispatch_developer"}, "facts": architect.facts}
}
test_architect_facts_do_not_open_publish if {
  not allow with input as {"action": {"name": "publish_review"}, "facts": architect.facts}
}
test_publish_facts_do_not_open_architect if {
  not allow with input as {"action": {"name": "dispatch_architect"}, "facts": publication.facts}
}
test_architect_reasons_are_its_own if {
  d := decision with input as {"action": architect.action, "facts": {}}
  not "ISSUE_NOT_OPEN" in d.reasons
  not "UNAUTHORIZED_PUBLICATION" in d.reasons
  count(d.reasons) == 11
}

# V08-R1 of #68: one grant scoped to the PR at its revisions authorizes a reviewer, an architect and publishing, as
# ``authorized_scoped``, a fact of its own; a developer is only ever authorized by an exact grant.
scoped(case) := object.union(case, {"facts": object.union(case.facts, {"authorized": false, "authorized_scoped": true})})

test_scoped_allows_reviewer_architect_and_publish if {
  allow with input as scoped(reviewer)
  allow with input as scoped(architect)
  allow with input as scoped(publication)
}
test_scoped_never_allows_developer if {
  d := decision with input as scoped(valid)
  d == {"allow": false, "reasons": ["UNAUTHORIZED_TARGET"]}
}
test_scoped_each_other_fact_false_refused if {
  every case in [reviewer, architect] {
    every key, _ in object.remove(case.facts, ["authorized"]) {
      bad := object.union(scoped(case), {"facts": object.union(scoped(case).facts, {key: false})})
      not allow with input as bad
    }
  }
  every key, value in object.remove(publication.facts, ["authorized"]) {
    bad := object.union(scoped(publication), {"facts": object.union(scoped(publication).facts, {key: value == false})})
    not allow with input as bad
  }
}
test_scoped_and_exact_both_absent_refused if {
  every value in [false, null] {
    every case in [reviewer, architect] {
      d := decision with input as object.union(case, {"facts": object.union(case.facts, {"authorized": value, "authorized_scoped": value})})
      d == {"allow": false, "reasons": ["UNAUTHORIZED_TARGET"]}
    }
    p := decision with input as object.union(publication, {"facts": object.union(publication.facts, {"authorized": value, "authorized_scoped": value})})
    p == {"allow": false, "reasons": ["UNAUTHORIZED_PUBLICATION"]}
  }
  every case in [reviewer, architect] {
    d := decision with input as {"action": case.action, "facts": object.remove(case.facts, ["authorized"])}
    d == {"allow": false, "reasons": ["UNAUTHORIZED_TARGET"]}
  }
  p := decision with input as {"action": publication.action, "facts": object.remove(publication.facts, ["authorized"])}
  p == {"allow": false, "reasons": ["UNAUTHORIZED_PUBLICATION"]}
}
test_scoped_true_only_when_exactly_true if {
  every value in ["true", 1, {}] {
    not allow with input as object.union(reviewer, {"facts": object.union(reviewer.facts, {"authorized": false, "authorized_scoped": value})})
  }
}

# #105: Orca listed the workers of one Run alone. It says why, and adds to the reasons there were; nothing else gives it.
test_one_run_only_is_said_with_the_others if {
  every case in [valid, reviewer, architect] {
    d := decision with input as object.union(case, {"facts": object.union(case.facts, {"orca_available": false, "capacity_available": false, "inventory_of_all_runs": false})})
    d == {"allow": false, "reasons": ["CAPACITY_UNAVAILABLE", "ORCA_ONE_RUN_ONLY", "ORCA_UNAVAILABLE"]}
    alone := decision with input as object.union(case, {"facts": object.union(case.facts, {"inventory_of_all_runs": false})})
    alone == {"allow": false, "reasons": ["ORCA_ONE_RUN_ONLY"]}
  }
}
test_one_run_only_is_not_said_of_an_orca_that_did_not_answer if {
  every case in [valid, reviewer, architect] {
    every facts in [{}, {"inventory_of_all_runs": true}] {
      allow with input as object.union(case, {"facts": object.union(case.facts, facts)})
      d := decision with input as object.union(case, {"facts": object.union(case.facts, object.union(facts, {"orca_available": false}))})
      d == {"allow": false, "reasons": ["ORCA_UNAVAILABLE"]}
    }
  }
}

# #107: the worktree was seen without the permission set of the purpose. A host that does not send the fact decides as before.
test_permissions_not_applied_is_refused if {
  every case in [valid, reviewer, architect] {
    d := decision with input as object.union(case, {"facts": object.union(case.facts, {"permissions_applied": false})})
    d == {"allow": false, "reasons": ["PERMISSIONS_NOT_APPLIED"]}
  }
}
test_permissions_applied_or_not_told_change_nothing if {
  every case in [valid, reviewer, architect] {
    every facts in [{}, {"permissions_applied": true}] {
      allow with input as object.union(case, {"facts": object.union(case.facts, facts)})
    }
  }
}

# #116: what was seen before the start, of the terminal and of the model. A host that does not send the facts decides as before.
test_terminal_or_model_seen_wrong_is_refused if {
  every case in [valid, reviewer, architect] {
    every fact, reason in {"terminal_of_run": "TERMINAL_NOT_OF_RUN", "model_listed": "MODEL_NOT_LISTED"} {
      d := decision with input as object.union(case, {"facts": object.union(case.facts, {fact: false})})
      d == {"allow": false, "reasons": [reason]}
    }
  }
}
test_terminal_and_model_right_or_not_told_change_nothing if {
  every case in [valid, reviewer, architect] {
    every facts in [{}, {"terminal_of_run": true}, {"model_listed": true}] {
      allow with input as object.union(case, {"facts": object.union(case.facts, facts)})
    }
  }
}

# #115: no connection to GitHub could be made before the call. A host that does not send the fact decides as before.
test_publish_not_reachable_is_refused if {
  d := decision with input as object.union(publication, {"facts": object.union(publication.facts, {"publisher_reachable": false})})
  d == {"allow": false, "reasons": ["GITHUB_NOT_REACHABLE"]}
}
test_publish_reachable_or_not_told_change_nothing if {
  every facts in [{}, {"publisher_reachable": true}] {
    allow with input as object.union(publication, {"facts": object.union(publication.facts, facts)})
  }
}
