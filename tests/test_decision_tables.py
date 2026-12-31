"""Q1-07 (SEP-0003): every combination of each versioned decision table is of one row, and none is there twice."""
from __future__ import annotations

import pytest

import decision_tables as D
from sawe.qualification import APPROVED, VIOLATED, Table, compare

COUNTS = {"S": 72, "O": 2160, "H": 8, "M": 36}


def test_q1_07_there_are_four():
    assert D.TABLES.keys() == COUNTS.keys()


@pytest.mark.parametrize("name", COUNTS)
def test_q1_07_every_combination_is_of_one_row(name):
    found = D.TABLES[name].check()
    assert found.status == APPROVED, found.violations[:3]
    assert found.counts["combinations"] == COUNTS[name]


def test_q1_07_the_cases_written_one_by_one_are_the_ones_of_the_rows():
    assert D.M.check().status == APPROVED
    cases = D.MODEL["combinations"]
    found = compare(((case, D.M.row(case)["id"]) for case in D.M.combinations()),
                    (({k: case[k] for k in D.M.dims}, case["row"]) for case in cases))
    assert found.status == APPROVED, found.violations[:3]


def test_q1_07_a_case_written_twice_in_the_place_of_another_is_found():
    """The number of cases is the same: a count alone does not see it."""
    dims, cases = D.M.dims, D.MODEL["combinations"]
    rows = [{"id": str(n), "when": {k: [case[k]] for k in dims}} for n, case in enumerate(cases)]
    assert Table(dims, rows).check().status == APPROVED
    found = Table(dims, [*rows[:-1], {**rows[0], "id": "again"}]).check()
    assert found.status == VIOLATED and sorted(v["kind"] for v in found.violations) == ["gap", "overlap"]
