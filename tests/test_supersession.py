"""AJ-04..AJ-09 and SE-02, SE-05..SE-09 of 1.4.0 E1-b, in the kernel alone: each row changes one fact of a case that supersedes."""
import json
from copy import deepcopy

import pytest

from sawe import planning, planning_basis, supersession
from sawe.coordination import held, holding, pending_facts, released
from sawe.journal import STATES
from sawe.profile import ProfileError

CHECKS = ("executor", "paper")
YES = {"same_work": True, "covers": True, "current_then": True, "stands": True}


def observation(objective="proven", delivery="confirmed", worker="ended", checks=None, **more):
    return {"worker": {"status": worker}, "objective": {"status": objective, "effects": {"made": objective == "proven"}},
            "delivery": {"status": delivery}, "compliance": {"checks": checks or {"executor": "satisfied", "paper": "satisfied"}}, **more}


def record(name, state, seen, **more):
    return {"operation_id": name, "state": state, "domain": "d", "unit_id": "u", "profile": "p", "capability": "make",
            "executor": "e", "created_at": 0, "expectation": {"effects": ["made"]}, "observation": seen, **more}


def seen_at(at, worker="ended"):
    return {"at": at, "kind": "observed", "detail": {"worker": {"status": worker}}}


def case():
    """A ran from 100 to 110 and proved nothing, and was seen ended at 112. B ran from 200, delivered at 210, and was concluded at 220."""
    return {"a": record("A", "worker_completed", observation("unproven", "none")), "b": record("B", "committed", observation()),
            "others": [], "events": {"A": [{"at": 90, "kind": "adopted", "detail": {}}, seen_at(112)],
                                     "B": [seen_at(220), {"at": 220, "kind": "committed", "detail": "from observation"}]},
            "told": {**YES, "began": 100, "other_began": 200, "other_delivered": 210}, "how": {}}


def row(one):
    return {**one, "expectation": json.dumps(one["expectation"]), "observation": json.dumps(one["observation"])}


def relation(of):
    return supersession.superseded(
        [row(of["a"])], lambda: [row(one) for one in (*of["others"], of["b"])], lambda a, b: of["told"],
        lambda name: [{**e, "detail": json.dumps(e["detail"])} for e in of["events"][name]], **of["how"])


def changed(change):
    of = case()
    change(of)
    return relation(of)


def put(*path):
    """A change of one fact: the last of ``path`` is put where the others say."""
    def change(of):
        for name in path[:-2]:
            of = of[name]
        of[path[-2]] = path[-1]
    return change


def drop(*path):
    def change(of):
        for name in path[:-1]:
            of = of[name]
        del of[path[-1]]
    return change


def test_aj_04_one_that_proved_the_same_later_supersedes():
    assert relation(case()) == {"A": {"by": "B", "checks": {"executor": "satisfied", "paper": "satisfied"}}}


# --- of B, by its record: one that does not pass is not even a candidate (SE-06, SE-07) ---

@pytest.mark.parametrize("change", [
    *(put("b", "state", state) for state in ("worker_completed", "submitted", "uncertain", "failed", "abandoned")),
    *(put("b", "observation", "objective", "status", status) for status in ("unproven", "unmet", "pending")),
    *(put("b", "observation", "delivery", "status", status) for status in ("associated", "consistent", "none")),
    *(put("b", "observation", "worker", "status", status) for status in ("running", "unknown")),
    *(put("b", name, "another") for name in ("domain", "unit_id", "profile", "capability")),
    put("b", "operation_id", "A")])
def test_aj_04_se_07_one_that_did_not_prove_its_own_or_is_of_something_else_is_no_candidate(change):
    of = case()
    of["events"]["A"].append({"at": 1, "kind": "committed", "detail": ""})
    change(of)
    assert relation(of) == {}


# --- of A: what cannot be given up cannot be superseded ---

@pytest.mark.parametrize("change", [
    *(put("a", "state", state) for state in ("intended", "submitted", "uncertain", "committed", "failed", "abandoned")),
    *(put("a", "observation", "worker", "status", status) for status in ("running", "unknown")),
    put("a", "observation", {}),
    put("a", "observation", "unread", {"comments": "timeout"}),
    put("a", "observation", "integrity", "an answer of another one"),
    put("a", "observation", "calls", [{"call_id": "c", "unresolved": "no_receipt"}]),
    put("a", "observation", "evaluation", {"unsupported": "rules_failed"}),
    *(put("a", name, None) for name in ("domain", "unit_id", "profile"))])
def test_aj_07_one_whose_end_or_effect_may_still_be_told_is_not_superseded(change):
    of = case()
    change(of)
    if None in (of["a"]["domain"], of["a"]["unit_id"], of["a"]["profile"]):
        of["b"].update({k: of["a"][k] for k in ("domain", "unit_id", "profile")})
    assert relation(of) == {}


def test_se_08_nothing_else_is_read_if_nothing_may_be_superseded():
    def no(*_):
        raise AssertionError("it was read")
    assert supersession.superseded([], no, no, no) == {}
    running = case()["a"] | {"state": "submitted"}
    assert supersession.superseded([row(running)], no, no, no) == {}
    of = case()
    assert supersession.superseded([row(of["a"])], lambda: [], no, no) == {}


# --- of the two ---

def bind(a, b):
    def change(of):
        for name, contract in (("a", a), ("b", b)):
            if contract:
                of[name]["expectation"]["contract"] = dict(zip(("id", "version"), contract))
    return change


@pytest.mark.parametrize("change, why", [
    (bind(("c", 1), None), "another_contract"), (bind(None, ("c", 1)), "another_contract"),
    (bind(("c", 1), ("c", 2)), "another_contract"), (bind(("c", 1), ("k", 1)), "another_contract"),
    (bind((None, None), (None, None)), "another_contract"), (bind(("c", 1), ("c", 1)), None),
    (put("a", "expectation", "effects", ["made", "answered"]), "effects_not_proven"),
    (put("a", "expectation", "effects", []), "effects_not_proven"), (drop("a", "expectation", "effects"), "effects_not_proven"),
    (put("b", "observation", "objective", "effects", {"made": None}), "effects_not_proven"),
    (put("b", "observation", "objective", "effects", {"made": True, "more": False}), None),
    *((put("told", name, False), why) for name, why in (
        ("same_work", "another_work"), ("covers", "not_covered"), ("current_then", "not_current_then"), ("stands", "evidence_contradicted"))),
    *((put("told", name, None), why) for name, why in (
        ("same_work", "another_work"), ("covers", "not_covered"), ("current_then", "not_current_then"), ("stands", "evidence_not_read"))),
    *((drop("told", name), why) for name, why in (
        ("same_work", "another_work"), ("covers", "not_covered"), ("current_then", "not_current_then"), ("stands", "evidence_not_read"))),
    (put("told", "stands", "yes"), "evidence_contradicted")])
def test_aj_04_aj_09_only_a_proven_yes_to_everything_supersedes(change, why):
    found = changed(change)
    assert found == ({"A": {"not_by": [{"operation": "B", "why": why}]}} if why else {"A": {"by": "B", "checks": found["A"]["checks"]}})


@pytest.mark.parametrize("contracts, why", [((("c", 1), ("c", 1)), "contract_not_compared"), ((("c", 1), None), "contract_not_compared"),
                                            ((None, ("c", 1)), "contract_not_compared"), ((None, None), None)])
def test_d_se_7_a_domain_that_does_not_compare_contracts_says_so(contracts, why):
    of = case()
    of["how"]["contracts"] = False
    bind(*contracts)(of)
    found = relation(of)["A"]
    assert found.get("not_by", [{}])[0].get("why") == why and ("by" in found) is (why is None)


# --- the order: when they ran and what they did ---

def times(**dates):
    def change(of):
        of["told"] = {k: v for k, v in {**of["told"], **dates}.items() if v != "absent"}
    return change


@pytest.mark.parametrize("change, why", [
    # B of before A, whichever was recorded first: the kernel is never told when they were recorded.
    (times(other_began=50, other_delivered=60), "not_after"), (times(other_began=100, other_delivered=100), "not_after"),
    # B began before A and delivered after it began, or the other way round.
    (times(other_began=50, other_delivered=101), None), (times(other_began=101, other_delivered="absent"), None),
    (times(other_began="absent"), None), (times(other_began=50, other_delivered="absent"), "order_unknown"),
    (times(other_began="absent", other_delivered="absent"), "order_unknown"),
    (times(began="absent"), "order_unknown"),
    *((times(began=wrong), "order_unknown") for wrong in (None, "2026-12-30", True, float("nan"), float("inf"), [100])),
    *((times(other_began=wrong, other_delivered=wrong), "order_unknown") for wrong in (None, "200", True, float("nan"), float("inf"))),
    (times(other_began=300, other_delivered=210), "order_unknown"),  # it delivered before it began: neither is known
    # The end of A: the executor's, if it dated it.
    (times(ended=110), None), (times(ended=220), None), (times(ended=221), "end_known_after_the_proof"),
    (times(ended=99), "order_unknown"), *((times(ended=wrong), "order_unknown") for wrong in (None, "110", float("nan"))),
    # Without it, when the journal knew.
    (put("events", "A", [seen_at(220)]), None), (put("events", "A", [seen_at(221)]), "end_known_after_the_proof"),
    (put("events", "A", [seen_at(99)]), "order_unknown"), (put("events", "A", []), "order_unknown"),
    (put("events", "A", [seen_at(105, "running"), seen_at(112), seen_at(230)]), None),  # the first of the last ones without a break
    (put("events", "A", [seen_at(112), seen_at(150, "running"), seen_at(230)]), "end_known_after_the_proof"),
    (put("events", "A", [seen_at(112), seen_at(150, "unknown"), seen_at(230)]), "end_known_after_the_proof"),
    (put("events", "A", [seen_at(112), {"at": 130, "kind": "attempt", "detail": {}}, seen_at(230)]), "end_known_after_the_proof"),
    (put("events", "A", [seen_at(112), {"at": 130, "kind": "reopened", "detail": {}}, seen_at(230)]), "end_known_after_the_proof"),
    (put("events", "A", [seen_at(112), {"at": 130, "kind": "requested", "detail": {}}, seen_at(230)]), None),
    (put("events", "B", [seen_at(220)]), "order_unknown")])
def test_aj_08_the_order_is_of_when_they_ran_and_of_what_they_did(change, why):
    found = changed(change)["A"]
    assert found.get("not_by") == ([{"operation": "B", "why": why}] if why else None), found


def test_aj_08_known_by_the_executor_an_end_that_the_journal_knew_late_serves():
    of = case()
    of["events"]["A"] = [seen_at(500)]
    assert relation(of)["A"]["not_by"][0]["why"] == "end_known_after_the_proof"
    of["told"]["ended"] = 110
    assert relation(of)["A"]["by"] == "B"


@pytest.mark.parametrize("delivered, why", [(160, "not_after"), (160.5, None)])
def test_aj_08_with_two_clocks_a_delivery_within_the_margin_is_not_after(delivered, why):
    of = case()
    of["how"]["margin"] = 60
    of["told"].update(other_began=50, other_delivered=delivered)
    assert relation(of)["A"].get("not_by", [{"why": None}])[0]["why"] == why


def test_aj_08_when_they_began_is_compared_only_by_one_clock():
    of = case()
    of["b"]["executor"] = "another"
    of["told"]["other_delivered"] = None
    assert relation(of)["A"]["not_by"][0]["why"] == "order_unknown"
    of["told"]["other_delivered"] = 210
    assert relation(of)["A"]["by"] == "B"


def test_d_se_3_when_they_were_recorded_says_nothing():
    of = case()
    of["a"]["created_at"], of["b"]["created_at"] = 900, 1
    assert relation(of)["A"]["by"] == "B"


# --- more than one ---

def test_of_several_that_serve_it_is_the_first_that_was_concluded_in_any_order():
    of = case()
    of["others"] = [record("C", "committed", observation()), record("D", "committed", observation())]
    of["events"].update({name: [{"at": at, "kind": "committed", "detail": ""}] for name, at in (("C", 215), ("D", 400))})
    assert relation(of)["A"]["by"] == "C"
    of["others"].reverse()
    assert relation(of)["A"]["by"] == "C"
    of["others"][1]["profile"] = "q"
    assert relation(of)["A"]["by"] == "B"


def test_r190_01_it_is_the_first_of_those_that_satisfied_what_holds_it_and_is_declared():
    of = case()
    of["others"] = [record("C", "committed", observation(checks={"executor": "unknown", "paper": "satisfied"}))]
    of["events"]["C"] = [{"at": 215, "kind": "committed", "detail": ""}]
    every = ("executor", "paper", "nobody")
    for holds, resolves, by in (((), (), "C"), (("executor",), (), "C"), ((), every, "C"), (("paper",), every, "C"),
                                (("executor",), every, "B"), (("executor", "paper"), every, "B"), (every, ("executor",), "B"),
                                (every, ("paper",), "C"), (every, every, "C")):
        of["how"].update(holds={"A": holds, "B": every, "C": every}, resolves=resolves)
        assert relation(of)["A"]["by"] == by, (holds, resolves)


def test_se_05_each_one_that_does_not_serve_says_why():
    of = case()
    of["others"] = [record("C", "committed", observation(), expectation={"contract": {"id": "c", "version": 1}})]
    of["events"]["C"] = [{"at": 230, "kind": "committed", "detail": ""}]
    of["told"]["covers"] = False
    assert relation(of) == {"A": {"not_by": [{"operation": "B", "why": "not_covered"}, {"operation": "C", "why": "another_contract"}]}}


def test_se_06_every_code_that_is_given_is_enumerated():
    assert supersession.REASONS == {
        "another_contract", "contract_not_compared", "effects_not_proven", "another_work", "not_covered", "not_current_then",
        "evidence_contradicted", "evidence_not_read", "order_unknown", "not_after", "end_known_after_the_proof"}
    from sawe.context import REASONS
    assert supersession.REASONS <= REASONS


# --- what it lets go (3.4) ---

NAMES = ("go", "stop")


def let_go(own, others, resolves=(), rules=None, objective="unproven"):
    a = row(record("A", "worker_completed", observation(objective, "none", checks=own)))
    by = {"A": {"by": "B", "checks": others}}
    gone = released([a], by, holding([a], rules or {}, NAMES, CHECKS), resolves)
    return gone["A"], held([a], rules or {}, NAMES, CHECKS, gone), pending_facts([a], gone)


FINE = {"executor": "satisfied", "paper": "satisfied"}


@pytest.mark.parametrize("own, others, resolves, gone, holds", [
    (FINE, FINE, (), ["operation_outcome_unproven", "operation_pending"], False),
    ({**FINE, "executor": "violated"}, FINE, (), ["operation_outcome_unproven"], True),
    ({**FINE, "executor": "unknown"}, FINE, (), ["operation_outcome_unproven"], True),
    ({**FINE, "executor": "violated"}, FINE, ("paper",), ["operation_outcome_unproven"], True),
    ({**FINE, "executor": "violated"}, FINE, ("executor",), ["operation_outcome_unproven", "operation_pending", "executor"], False),
    *(({**FINE, "executor": "violated"}, other, ("executor",), ["operation_outcome_unproven"], True)
      for other in ({**FINE, "executor": "unknown"}, {**FINE, "executor": "conditional"}, {**FINE, "executor": "violated"}, {})),
    ({"executor": "violated", "paper": "unknown"}, FINE, ("executor",), ["operation_outcome_unproven", "executor"], True)])
def test_aj_05_aj_06_a_check_goes_only_if_the_profile_says_so_and_the_substitute_satisfied_it(own, others, resolves, gone, holds):
    assert let_go(own, others, resolves) == (gone, dict.fromkeys(NAMES, ["A"] if holds else []), {
        "conflicting_operation_pending": False, "operation_outcome_unproven": False})


def test_the_plan_is_held_by_a_check_that_any_transition_does_not_accept():
    rules = {"go": {"executor": ["satisfied", "violated"]}}
    gone, holds, _ = let_go({**FINE, "executor": "violated"}, FINE, (), rules)
    assert (gone, holds) == (["operation_outcome_unproven"], {"go": [], "stop": ["A"]})


def test_d_se_5_one_that_proved_its_objective_has_only_its_checks_to_let_go():
    assert let_go({**FINE, "executor": "violated"}, FINE, ("executor",), objective="proven")[0] == ["operation_pending", "executor"]
    assert let_go({**FINE, "executor": "violated"}, FINE, objective="proven")[0] == []


def test_one_that_is_not_superseded_lets_nothing_go():
    a = row(case()["a"])
    assert released([a], {"A": {"not_by": [{"operation": "B", "why": "not_after"}]}}, holding([a], {}, NAMES, CHECKS), CHECKS) == {}
    assert released([a], {}, holding([a], {}, NAMES, CHECKS), CHECKS) == {}
    assert pending_facts([a])["operation_outcome_unproven"] is True


def test_se_05_what_is_told_of_one():
    assert supersession.told("A", {}, {}) == {}
    assert supersession.told("A", {"A": {"by": "B", "checks": {}}}, {"A": ["x"]}) == {"superseded_by": "B", "releases": ["x"]}
    assert supersession.told("A", {"A": {"not_by": [{"operation": "B", "why": "not_after"}]}}, {}) == {
        "not_superseded_by": [{"operation": "B", "why": "not_after"}]}


# --- the profile (SE-09) and the plan ---

@pytest.mark.parametrize("value, found", [(None, ()), ([], ()), (["executor"], ("executor",))])
def test_se_09_a_declaration(value, found):
    assert supersession.resolved_by(value, CHECKS, "x") == found


@pytest.mark.parametrize("value", ["executor", ["executor", "executor"], ["other"], [1], {"executor": True}, True, [["executor"]]])
def test_se_09_an_invalid_declaration_is_an_error_of_the_profile(value):
    with pytest.raises(ProfileError, match="x must list"):
        supersession.resolved_by(value, CHECKS, "x")


def reading(*others, **operation):
    return {"domain": "d", "work_unit": "u", "snapshot": {"r": "1"}, "facts": {}, "coverage": {"complete": True},
            "sources": [{"id": "s", "kind": "journal", "revision": "1", "scope": "u", "current": True}],
            "operations": [{"id": "A", "attempt": 1, "state": "worker_completed", **operation}, *others]}


ANOTHER = {"id": "B", "attempt": 1, "state": "committed"}


def test_the_plan_abstains_for_an_ended_operation_unless_it_is_told_by_which_it_was_superseded():
    _, reasons, summary = planning_basis.qualify(planning_basis.reading(reading()))
    assert [r["code"] for r in reasons] == ["operation_pending"] and "superseded_by" not in summary["operations"][0]
    _, reasons, summary = planning_basis.qualify(planning_basis.reading(reading(ANOTHER, superseded_by="B")))
    assert reasons == [] and summary["operations"] == [{"id": "A", "attempt": 1, "state": "worker_completed", "superseded_by": "B"}, ANOTHER]


@pytest.mark.parametrize("others, by", [
    ((), "B"), ((ANOTHER,), "A"), ((ANOTHER,), "C"), ((ANOTHER, ANOTHER), "B"), ((ANOTHER, {**ANOTHER, "state": "failed"}), "B"),
    *((({**ANOTHER, "state": state},), "B") for state in STATES if state != "committed")])
def test_r190_04_the_plan_abstains_unless_the_one_that_supersedes_is_in_the_reading_once_and_concluded(others, by):
    _, reasons, _ = planning_basis.qualify(planning_basis.reading(reading(*others, superseded_by=by)))
    assert {"code": "operation_pending", "operation": "A", "state": "worker_completed"} in reasons


@pytest.mark.parametrize("wrong", [{"state": "submitted", "superseded_by": "B"}, {"state": "uncertain", "superseded_by": "B"},
                                   {"superseded_by": ""}, {"superseded_by": 1}])
def test_the_plan_takes_no_other_operation_as_superseded(wrong):
    with pytest.raises(planning.PlanningError):
        planning_basis.reading(reading(**wrong))


def test_nothing_of_what_it_was_given_is_changed():
    of = case()
    before = deepcopy(of)
    relation(of)
    assert of == before


@pytest.mark.parametrize("answer", ["violated", "unknown", "conditional"])
def test_ce_03_a_check_that_the_domain_does_not_make_any_more_holds_nothing(answer):
    """What was recorded of it is there, and is no requirement. What the domain still makes holds as before, also if nobody recorded it."""
    done = {"conflicting_operation_pending": False, "operation_outcome_unproven": False}
    gone = ["operation_outcome_unproven", "operation_pending"]
    assert let_go({**FINE, "grant": answer}, FINE) == (gone, dict.fromkeys(NAMES, []), done)
    assert let_go({**FINE, "grant": answer, "executor": "violated"}, FINE) == (gone[:1], dict.fromkeys(NAMES, ["A"]), done)
    assert let_go({"executor": "satisfied", "grant": "satisfied"}, FINE) == (gone[:1], dict.fromkeys(NAMES, ["A"]), done)


@pytest.mark.parametrize("answer", [{}, {"executor": None}, {"executor": ""}])
def test_ce_03_a_check_recorded_without_an_answer_is_unknown_as_one_that_was_not_recorded(answer):
    """R192-03."""
    record = {"operation_id": "A", "state": "worker_completed", "observation": json.dumps({"compliance": {"checks": answer}})}
    assert held([record], {"*": {"executor": ["satisfied", "unknown"]}}, NAMES, ("executor",)) == dict.fromkeys(NAMES, [])
    assert held([record], {}, NAMES, ("executor",)) == dict.fromkeys(NAMES, ["A"])
