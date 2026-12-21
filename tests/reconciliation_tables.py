"""The S-1b2 decision tables, read from ``fixtures/reconciliation/tables.json``: the oracle of the reconciliation.

Each table is a set of rows over named dimensions; every combination of their values is in exactly one row.
Ported from the Architect's prototype (``table.py``), reading the versioned JSON instead of its own copy.
"""
from __future__ import annotations

import itertools
import json
from pathlib import Path

TABLES = json.loads((Path(__file__).parent / "fixtures/reconciliation/tables.json").read_text())
S_DIMS, O_DIMS, H_DIMS = (TABLES[t]["dimensions"] for t in ("source", "operation", "host"))
S_ROWS = [(r["id"], r["when"], r["verdict"], r["code"]) for r in TABLES["source"]["rows"]]
O_ROWS = [(r["id"], r["when"], r["outcome"], r["code"], r["writes"]) for r in TABLES["operation"]["rows"]]
H_ROWS = [(r["id"], r["when"], r["override"]) for r in TABLES["host"]["rows"]]
ACTIVE = ["submitted", "uncertain"]
IDENT = ["attempt_receipt", "registered"]


def matches(conditions, combo):
    return all(combo[k] in v for k, v in conditions.items())


def check(dims, rows):
    """(combinations, by row): every combination matches exactly one row; an unknown dimension or value is refused."""
    for rid, cond, *_ in rows:
        for k, v in cond.items():
            if k not in dims or not set(v) <= set(dims[k]):
                raise ValueError(f"{rid}: {k}={v} is not of the table")
    hits = {r[0]: 0 for r in rows}
    total = 0
    for values in itertools.product(*dims.values()):
        combo = dict(zip(dims, values))
        found = [r[0] for r in rows if matches(r[1], combo)]
        if len(found) != 1:
            raise ValueError(f"{combo} is in {found}")
        hits[found[0]] += 1
        total += 1
    return total, hits


def source(combo):
    return next(r for r in S_ROWS if matches(r[1], combo))


def operation(combo):
    return next(r for r in O_ROWS if matches(r[1], combo))


def host(combo):
    return next(r for r in H_ROWS if matches(r[1], combo))


def aggregate(readings):
    """(reasons, said) of a list of source combinations, by the S rows."""
    verdicts = [source(r) for r in readings]
    assert all(v[2] != "impossible" for v in verdicts)
    reasons = any(v[2] == "reason" for v in verdicts)
    said = {r["worker"] for r, v in zip(readings, verdicts) if v[2] == "attributed"}
    return ("true" if reasons else "false"), ("none" if not said else said.pop() if len(said) == 1 else "mixed")


def expected(op, readings, host_facts):
    """What the tables answer of one operation: (row, state written or None); S04 stops at 'impossible'."""
    decisive = (op["state"] in ACTIVE and op["identity"] in IDENT and op["revision_changed"] == "false"
                and op["observer"] == "readings")
    if decisive and any(source(r)[2] == "impossible" for r in readings):
        return "S04", None
    override = "none" if host_facts is None else host(host_facts)[2]
    reasons, said = aggregate(readings) if decisive and readings else ("false", "none")
    row = operation({**op, "reasons": reasons, "said": said, "host_override": override})
    return row[0], row[4]
