"""S1B2-23: the tables S, H and O of the S-1b2 cover every combination, each in exactly one row (D-R5)."""
from __future__ import annotations

import copy

import pytest

import reconciliation_tables as T


@pytest.mark.parametrize("dims, rows, total", [(T.S_DIMS, T.S_ROWS, 72), (T.H_DIMS, T.H_ROWS, 8),
                                               (T.O_DIMS, T.O_ROWS, 2160)])
def test_s1b2_23_every_combination_is_in_exactly_one_row(dims, rows, total):
    found, hits = T.check(dims, rows)
    assert found == total and all(hits.values())


def test_s1b2_23_the_coverage_recorded_is_the_one_computed():
    for table, dims, rows in (("source", T.S_DIMS, T.S_ROWS), ("host", T.H_DIMS, T.H_ROWS),
                              ("operation", T.O_DIMS, T.O_ROWS)):
        total, hits = T.check(dims, rows)
        assert T.TABLES["coverage"][table] == {"combinations": total, "by_row": hits}


@pytest.mark.parametrize("change", [
    lambda rows: rows.append(("X01", {"colour": ["red"]}, "reason", None)),           # an unknown dimension
    lambda rows: rows.append(("X02", {"identity": ["maybe"]}, "reason", None)),       # an unknown value
    lambda rows: rows.append(("X03", {"identity": ["conflict"]}, "reason", None)),    # overlaps S01
    lambda rows: rows.pop(),                                                          # S07 removed: a gap
])
def test_s1b2_23_an_unknown_dimension_or_value_an_overlap_or_a_gap_is_refused(change):
    rows = copy.deepcopy(T.S_ROWS)
    change(rows)
    with pytest.raises(ValueError):
        T.check(T.S_DIMS, rows)
