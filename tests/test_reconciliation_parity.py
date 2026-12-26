"""S1B2-24: the two CLIPS modules of the reconciliation conclude what the tables S, H and O say, case by case.

The 72 single readings, and every combination of an operation with every single reading and every pair of possible
readings where it is read, with and without facts of the host, in batches (nothing of one operation reaches another).
What is expected is of the tables alone. All that the rules conclude is compared, as many times as they conclude it and
of whoever it is. The rogue host asks ``committed`` and gets nothing.
"""
from __future__ import annotations

import itertools

import pytest

import reconciliation_tables as T
from sawe import reconciliation
from sawe.qualification import APPROVED, VIOLATED, compare
from sawe.rules import Module, Rules
from sawe_orca import reconciliation as orca_reconciliation

CORE = reconciliation.RULES
BOTH = Rules(reconciliation.MODULE, orca_reconciliation.MODULE)
READ = {"state": "submitted", "identity": "attempt_receipt", "revision_changed": "false", "observer": "readings"}
SINGLES = list(T.S.combinations())
HOSTS = [None, *T.H.combinations()]


def facts(oid, op, readings, host):
    found = [("operation", {"id": oid, "state": op["state"], "identity": op["identity"],
                            "revision-changed": op["revision_changed"], "observer": op["observer"]})]
    found += [("reading", {"operation": oid, "source": f"s{i}", **r}) for i, r in enumerate(readings)]
    if host is not None:
        found.append(("orca-end", {"operation": oid, **host}))
    return found


def cases(pairs=True):
    possible = [r for r in SINGLES if T.verdict(r)[1] != "impossible"]
    pairs = list(itertools.combinations_with_replacement(possible, 2)) if pairs else []
    found = []
    for values in itertools.product(*(T.O.dims[k] for k in READ)):
        op = dict(zip(READ, values))
        decisive = T.is_read(op)
        sets = [[]] + [[r] for r in SINGLES] + [list(p) for p in pairs] if decisive else [[], [possible[0]]]
        for readings in sets:
            for host in (HOSTS if decisive else [None, HOSTS[-1]]):
                found.append((op, readings, host))
    return found


def judged_readings(rules):
    """Table S: each single reading, of an operation that is read."""
    of = {f"op{i}": reading for i, reading in enumerate(SINGLES)}
    found = rules.conclude([f for oid, r in of.items() for f in facts(oid, READ, [r], None)], reconciliation.WANTED)
    return compare((([0, oid, "s0", reading], T.verdict(reading)) for oid, reading in of.items()),
                   (([0, v["operation"], v["source"], of.get(v["operation"])], (v["row"], v["verdict"], v["code"]))
                    for v in found["source-verdict"]))


def judged_operations(rules, every, batch=400):
    """Tables O and H, and S of each reading: the verdicts, the outcomes and what is settled, each on its own.

    A case is the run, by the place in ``every`` where it starts, and the operation, by its own: ``op<n>``. What a run says
    of an operation that only another was given is of nobody."""
    due, told = ({template: [] for template in reconciliation.WANTED} for _ in range(2))
    for start in range(0, len(every), batch):
        given = []
        for n, (op, readings, host) in enumerate(every[start:start + batch], start):
            oid = f"op{n}"
            given += facts(oid, op, readings, host)
            outcome, state = T.expected(op, readings, host)
            due["outcome"].append(([start, oid], outcome))
            due["source-verdict"] += [([start, oid, f"s{i}"], T.verdict(r)) for i, r in enumerate(readings)]
            if state is not None:
                due["settle"].append(([start, oid], (outcome[0], state)))
        found = rules.conclude(given, reconciliation.WANTED)
        told["outcome"] += [([start, o["operation"]], (o["row"], o["kind"], o["code"])) for o in found["outcome"]]
        told["source-verdict"] += [([start, v["operation"], v["source"]], (v["row"], v["verdict"], v["code"]))
                                   for v in found["source-verdict"]]
        told["settle"] += [([start, s["operation"]], (s["row"], s["state"])) for s in found["settle"]]
    return {template: compare(due[template], told[template]) for template in reconciliation.WANTED}


def test_s1b2_24_each_single_reading_is_its_row_of_table_s():
    found = judged_readings(CORE)
    assert (found.status, found.counts) == (APPROVED, {"cases": 72}), found.violations[:3]


def test_s1b2_24_every_operation_is_its_row_of_tables_o_and_h():
    every = cases()
    assert len({repr(case) for case in every}) == len(every) == 77852  # none is there in the place of another
    found = judged_operations(BOTH, every)
    wrong = [(template, v, every[int(v["case"][1][2:])] if v["case"][1][2:].isdigit() else None)
             for template, report in found.items() for v in report.violations[:3]]  # with the case that it is of
    assert not wrong and {report.status for report in found.values()} == {APPROVED}, wrong
    assert found["outcome"].counts == {"cases": 77852}


# --- The other side: with a rule that says something else, the same comparison finds it (Q1-08) -------------------------

def changed(tmp_path, old, new, module=reconciliation.MODULE):
    """The rules of both modules, with one text of ``module`` in the place of another."""
    text = module.file.read_text(encoding="utf-8")
    assert text.count(old) == 1, old
    file = tmp_path / "changed.clp"
    file.write_text(text.replace(old, new), encoding="utf-8")
    return Rules(*(Module(m.name, m.version, file) if m is module else m
                   for m in (reconciliation.MODULE, orca_reconciliation.MODULE)))


def told(found):
    return {(v["kind"], v["expected"][0] if "expected" in v else None) for v in found.violations}


O12 = '(assert (outcome (operation ?o) (row "O12") (kind "abstain") (code "execution_unknown")))'
FIRST = ";;; Table S: one reading of one source.\n"
AGAIN = '(defrule again (logical (reading (operation ?o) (source ?s) (identity "unknown")))\n  => (assert (source-verdict ' \
        '(operation ?o) (source ?s) (row "S01") (verdict "reason") (code "execution_identity_conflict"))))\n'
GHOST = '(defrule ghost (logical (reading (source ?s)))\n  => (assert (source-verdict (operation "ghost") (source ?s) ' \
        '(row "S01") (verdict "reason") (code "execution_identity_conflict"))))\n'


@pytest.mark.parametrize("old, new, wrong", [
    ('(code "source_stale")', '(code "freshness_unknown")', {("different", "S06")}),
    ('(row "S05") (verdict "reason") (code "freshness_unknown")', '(row "S05") (verdict "attributed")', {("different", "S05")}),
    (FIRST, AGAIN, {("repeated", "S02")}),  # the right one is also said, and it is the last
    (FIRST, GHOST, {("stranger", None)}),
    ('(identity "conflict")', '(identity "conflicts")', {("missing", "S01")})],
    ids=["another code", "unknown as current", "said twice", "of no operation", "not said"])
def test_q1_08_a_rule_that_says_something_else_of_a_reading_is_found(tmp_path, old, new, wrong):
    found = judged_readings(changed(tmp_path, old, new))
    assert found.status == VIOLATED and told(found) == wrong


@pytest.mark.parametrize("module, old, new, template, wrong", [
    (reconciliation.MODULE, O12, "(assert (end-observed (operation ?o)))", "outcome", {("different", "O12")}),
    (reconciliation.MODULE, O12, "(assert (end-observed (operation ?o)))", "settle", {("stranger", None)}),
    (reconciliation.MODULE, O12, O12[:-1] + ' (settle (operation ?o) (row "O12") (state "failed")))', "settle", {("stranger", None)}),
    (reconciliation.MODULE, O12, O12[:-1] + ' (outcome (operation ?o) (row "O01") (kind "not_active")))', "outcome",
     {("repeated", "O12")}),
    (reconciliation.MODULE, O12, O12[:-1] + ' (outcome (operation "ghost") (row "O12") (kind "abstain")))', "outcome",
     {("stranger", None)}),
    (reconciliation.MODULE, '(state "worker_completed"))))', '(state "failed"))))', "settle", {("different", "O13")}),
    (orca_reconciliation.MODULE, '"failed" | "cancelled"', '"failed"', "outcome", {("different", "O14")}),
    (orca_reconciliation.MODULE, '(row "H03")', '(row "H02")', "outcome", {("different", "O14")})],
    ids=["unknown as ended", "unknown is settled", "settled too", "said twice", "of no operation", "another state",
         "a claim out", "another row of the host"])
def test_q1_08_a_rule_that_says_something_else_of_an_operation_is_found(tmp_path, module, old, new, template, wrong):
    found = judged_operations(changed(tmp_path, old, new, module), cases(pairs=False))[template]
    assert found.status == VIOLATED and told(found) == wrong


@pytest.mark.parametrize("template, conclusion", [
    ("outcome", '(outcome (operation ?o) (row "O13")'), ("settle", '(settle (operation ?o) (row "O13")'),
    ("source-verdict", '(source-verdict (operation ?o) (source ?s) (row "S07")')])
def test_r127_01_an_answer_of_another_batch_is_of_nobody(tmp_path, template, conclusion):
    """Two operations with the same answer, each with the ID of the other: only apart are they told from one another."""
    ended = {"identity": "match", "complete": "true", "current": "true", "worker": "ended"}
    every = [({**READ, "state": state}, [ended], None) for state in T.ACTIVE]
    rules = changed(tmp_path, conclusion, conclusion.replace("?o", '(if (eq ?o "op0") then "op1" else "op0")'))
    assert judged_operations(rules, every, batch=2)[template].status == APPROVED
    found = judged_operations(rules, every, batch=1)[template]
    assert sorted(v["kind"] for v in found.violations) == ["missing", "missing", "stranger", "stranger"]


def test_s1b2_24_a_host_that_asks_anything_but_failed_settles_nothing(tmp_path):
    rogue = tmp_path / "rules" / "rogue.clp"
    rogue.parent.mkdir()
    rogue.write_text('(defrule ask-committed (logical (end-observed (operation ?o))) => '
                     '(assert (host-settles (operation ?o) (state "committed") (row "X"))))\n')
    rules = Rules(reconciliation.MODULE, Module("rogue", 1, rogue))
    found = rules.conclude(facts("op", READ, [{"identity": "match", "complete": "true", "current": "true",
                                               "worker": "ended"}], None), reconciliation.WANTED)
    assert [o["kind"] for o in found["outcome"]] == ["impossible"] and not found["settle"]
