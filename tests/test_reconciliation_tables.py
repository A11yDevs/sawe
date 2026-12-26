"""S1B2-23: the tables S, H and O of the S-1b2 cover every combination, each in exactly one row (D-R5)."""
from __future__ import annotations

import pytest

import reconciliation_tables as T
from sawe.qualification import APPROVED, VIOLATED, Table


@pytest.mark.parametrize("table, name, total", [(T.S, "source", 72), (T.H, "host", 8), (T.O, "operation", 2160)],
                         ids=["S", "H", "O"])
def test_s1b2_23_every_combination_is_in_exactly_one_row_and_the_coverage_recorded_is_the_one_computed(table, name, total):
    found = table.check()
    assert found.status == APPROVED, found.violations[:3]
    assert found.counts["combinations"] == total and found.counts == T.TABLES["coverage"][name]


@pytest.mark.parametrize("change, kind", [
    (lambda rows: rows.append({"id": "X01", "when": {"colour": ["red"]}}), "unknown"),
    (lambda rows: rows.append({"id": "X02", "when": {"identity": ["maybe"]}}), "unknown"),
    (lambda rows: rows.append({"id": "X03", "when": {"identity": ["conflict"]}}), "overlap"),  # with S01
    (lambda rows: rows.append({**rows[5], "id": "X04"}), "overlap"),  # S06 again, with another ID
    (lambda rows: rows.append(rows[5]), "repeated_id"),
    (lambda rows: rows.pop(), "gap"),  # S07
])
def test_s1b2_23_an_unknown_dimension_or_value_an_overlap_or_a_gap_is_refused(change, kind):
    rows = list(T.S.rows)
    change(rows)
    found = Table(T.S.dims, rows).check()
    assert found.status == VIOLATED and {v["kind"] for v in found.violations} == {kind}
