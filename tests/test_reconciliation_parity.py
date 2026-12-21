"""S1B2-24: the two CLIPS modules of the reconciliation conclude what the tables S, H and O say, case by case.

Ported from the Architect's prototype (``parity.py``): the 72 single readings, and every combination of an operation
with every single reading and every pair of possible readings where it is read, with and without facts of the host,
in batches (nothing of one operation reaches another). The rogue host asks ``committed`` and gets nothing.
"""
from __future__ import annotations

import itertools
import reconciliation_tables as T
from sawe import reconciliation
from sawe.rules import Module, Rules
from sawe_orca import reconciliation as orca_reconciliation

CORE = reconciliation.RULES
BOTH = Rules(reconciliation.MODULE, orca_reconciliation.MODULE)
OPERATION = ("state", "identity", "revision_changed", "observer")
SINGLES = [dict(zip(T.S_DIMS, v)) for v in itertools.product(*T.S_DIMS.values())]
POSSIBLE = [r for r in SINGLES if T.source(r)[2] != "impossible"]
PAIRS = list(itertools.combinations_with_replacement(POSSIBLE, 2))
HOSTS = [None] + [dict(zip(T.H_DIMS, v)) for v in itertools.product(*T.H_DIMS.values())]


def facts(oid, op, readings, host):
    found = [("operation", {"id": oid, "state": op["state"], "identity": op["identity"],
                            "revision-changed": op["revision_changed"], "observer": op["observer"]})]
    found += [("reading", {"operation": oid, "source": f"s{i}", **r}) for i, r in enumerate(readings)]
    if host is not None:
        found.append(("orca-end", {"operation": oid, **host}))
    return found


def answer(found, oid):
    outs = [o for o in found["outcome"] if o["operation"] == oid]
    sets = [s for s in found["settle"] if s["operation"] == oid]
    assert len(outs) == 1, (oid, outs)
    assert len(sets) <= 1, sets
    return outs[0]["row"], (sets[0]["state"] if sets else None)


def cases():
    found = []
    for values in itertools.product(*(T.O_DIMS[k] for k in OPERATION)):
        op = dict(zip(OPERATION, values))
        decisive = (op["state"] in T.ACTIVE and op["identity"] in T.IDENT and op["revision_changed"] == "false"
                    and op["observer"] == "readings")
        sets = [[]] + [[r] for r in SINGLES] + [list(p) for p in PAIRS] if decisive else [[], [POSSIBLE[0]]]
        for readings in sets:
            for host in (HOSTS if decisive else [None, HOSTS[-1]]):
                found.append((op, readings, host))
    return found


def test_s1b2_24_each_single_reading_is_its_row_of_table_s():
    op = {"state": "submitted", "identity": "attempt_receipt", "revision_changed": "false", "observer": "readings"}
    for r in SINGLES:
        found = CORE.conclude(facts("op", op, [r], None), reconciliation.WANTED)
        [verdict] = found["source-verdict"]
        assert verdict["row"] == T.source(r)[0], (r, verdict)


def test_s1b2_24_every_operation_is_its_row_of_tables_o_and_h(batch=400):
    every = cases()
    assert len(every) == 77852
    for start in range(0, len(every), batch):
        chunk = every[start:start + batch]
        found = BOTH.conclude([f for i, c in enumerate(chunk) for f in facts(f"op{i}", *c)], reconciliation.WANTED)
        for i, c in enumerate(chunk):
            assert answer(found, f"op{i}") == T.expected(*c), (c, answer(found, f"op{i}"))


def test_s1b2_24_a_host_that_asks_anything_but_failed_settles_nothing(tmp_path):
    rogue = tmp_path / "rules" / "rogue.clp"
    rogue.parent.mkdir()
    rogue.write_text('(defrule ask-committed (logical (end-observed (operation ?o))) => '
                     '(assert (host-settles (operation ?o) (state "committed") (row "X"))))\n')
    rules = Rules(reconciliation.MODULE, Module("rogue", 1, rogue))
    op = {"state": "submitted", "identity": "attempt_receipt", "revision_changed": "false", "observer": "readings"}
    found = rules.conclude(facts("op", op, [{"identity": "match", "complete": "true", "current": "true",
                                             "worker": "ended"}], None), reconciliation.WANTED)
    assert [o["kind"] for o in found["outcome"]] == ["impossible"] and not found["settle"]
