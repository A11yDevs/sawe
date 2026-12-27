"""The S-1b2 decision tables, the oracle of the reconciliation. S and H are in ``fixtures/reconciliation``, one JSONC file each
(SEP-0003, Q2-D). O is in ``tables.json`` there, with how many combinations each row of the three has.

``sawe.qualification`` has the rows and says which one a combination is of. Here is what is of this subject: how the
readings of one operation are put together, and what the tables answer of it.
"""
from __future__ import annotations

import json
from functools import cache
from pathlib import Path

from declared_tables import table
from sawe.qualification import Table

HERE = Path(__file__).parent / "fixtures" / "reconciliation"
TABLES = json.loads((HERE / "tables.json").read_text())
S, H = (table(HERE / file, name, HERE / "tables.schema.json") for file, name in (("source.jsonc", "S"), ("host.jsonc", "H")))
O = Table(TABLES["operation"]["dimensions"], TABLES["operation"]["rows"])
ACTIVE = ["submitted", "uncertain"]
IDENT = ["attempt_receipt", "registered"]


@cache
def _row(reading):
    return S.row(dict(reading))


def verdict(reading):
    """(row, verdict, code) of one reading. Of the row that cannot be, what the table has as its code is why: no code."""
    row = _row(tuple(reading.items()))  # there are 72, all of texts, and they are asked for again and again
    return row["id"], row["verdict"], None if row["verdict"] == "impossible" else row["code"]


def aggregate(readings):
    """(reasons, said) of a list of source combinations, by the S rows."""
    verdicts = [verdict(r)[1] for r in readings]
    assert "impossible" not in verdicts
    said = {r["worker"] for r, v in zip(readings, verdicts) if v == "attributed"}
    return ("true" if "reason" in verdicts else "false"), ("none" if not said else said.pop() if len(said) == 1 else "mixed")


def is_read(op):
    """Whether its readings are looked at: active, identified, unchanged and observed."""
    return (op["state"] in ACTIVE and op["identity"] in IDENT and op["revision_changed"] == "false"
            and op["observer"] == "readings")


def expected(op, readings, host_facts):
    """What the tables answer of one operation: ((row, kind, code), state written or None); S04 stops at 'impossible'.

    As in S04, the code of a row that cannot be is why. That of O14 says that a host asked it: the rules say by which row."""
    decisive = is_read(op)
    if decisive and any(verdict(r)[1] == "impossible" for r in readings):
        return ("S04", "impossible", None), None
    asked = None if host_facts is None else H.row(host_facts)
    reasons, said = aggregate(readings) if decisive and readings else ("false", "none")
    row = O.row({**op, "reasons": reasons, "said": said, "host_override": asked["override"] if asked else "none"})
    code = None if row["outcome"] == "impossible" else asked["id"] if row["code"] == "host_override" else row["code"]
    return (row["id"], row["outcome"], code), row["writes"]
