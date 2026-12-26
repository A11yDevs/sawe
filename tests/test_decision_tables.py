"""Q1-07 (SEP-0003): every combination of each versioned decision table is of one row, and none is there twice."""
from __future__ import annotations

import pytest

import decision_tables as D
from sawe.qualification import APPROVED, VIOLATED, Table, compare

COUNTS = {"S": 72, "O": 2160, "H": 8, "V/Q": 216, "C": 144, "K": 288, "M": 36, "G": 1296}


def test_q1_07_there_are_eight():
    assert D.TABLES.keys() == COUNTS.keys()


@pytest.mark.parametrize("name", COUNTS)
def test_q1_07_every_combination_is_of_one_row(name):
    found = D.TABLES[name].check()
    assert found.status == APPROVED, found.violations[:3]
    assert found.counts["combinations"] == COUNTS[name]


@pytest.mark.parametrize("name", ["V/Q", "C", "K", "G"])
def test_q1_07_a_case_written_twice_in_the_place_of_another_is_found(name):
    """The number of cases is the same: a count alone does not see it."""
    table = D.TABLES[name]
    rows = [*table.rows[:-1], {**table.rows[0], "id": "again"}]
    found = Table(table.dims, rows).check()
    assert len(rows) == len(table.rows) and found.status == VIOLATED
    assert sorted(v["kind"] for v in found.violations) == ["gap", "overlap"]


def _rows(rows) -> Table:
    return Table(D.BINDING["dims"], [{"id": row[0], "when": row[1]} for row in rows])


@pytest.mark.parametrize("table, cases, name", [
    (_rows(D.BINDING["rows"]), D.BINDING["cases"], "row"), (_rows(D.BINDING["q_rows"]), D.BINDING["cases"], "observable_row"),
    (D.M, D.MODEL["combinations"], "row")], ids="VQM")
def test_q1_07_the_cases_written_one_by_one_are_the_ones_of_the_rows(table, cases, name):
    assert table.check().status == APPROVED
    found = compare(((case, table.row(case)["id"]) for case in table.combinations()),
                    (({k: case[k] for k in table.dims}, case[name]) for case in cases))
    assert found.status == APPROVED, found.violations[:3]
