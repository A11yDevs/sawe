"""Q1-02 to Q1-06 and Q1-14 (SEP-0003): what ``sawe.qualification`` finds, on small tables made for it."""
from __future__ import annotations

import pytest

from sawe.qualification import APPROVED, INCONCLUSIVE, VIOLATED, Report, Table, compare, digest

DIMS = {"x": [1, 2], "y": ["a", "b"]}
ROWS = [{"id": "one", "when": {"x": [1]}}, {"id": "two", "when": {"x": [2], "y": ["a"]}}, {"id": "three", "when": {"x": [2], "y": ["b"]}}]


def kinds(found: Report) -> list[str]:
    return [v["kind"] for v in found.violations]


# --- Q1-02, Q1-03, Q1-04 · the table ----------------------------------------------------------------------------------

def test_q1_02_each_combination_is_of_one_row_and_each_row_says_how_many():
    found = Table(DIMS, ROWS).check()
    assert (found.status, found.violations, found.why) == (APPROVED, (), None)
    assert found.counts == {"combinations": 4, "by_row": {"one": 2, "two": 1, "three": 1}}


def test_q1_02_with_first_the_first_row_that_has_it_is_the_one():
    rows = [{"id": "one", "when": {"x": [1]}}, {"id": "rest", "when": {}}]
    assert kinds(Table(DIMS, rows).check()) == ["overlap", "overlap"]
    table = Table(DIMS, rows, first=True)
    assert table.check().counts["by_row"] == {"one": 2, "rest": 2}
    assert [table.row({"x": x, "y": "a"})["id"] for x in (1, 2)] == ["one", "rest"]


@pytest.mark.parametrize("dims, rows, first, wrong", [
    (DIMS, ROWS[:2], False, {"kind": "gap", "case": {"x": 2, "y": "b"}, "rows": ()}),
    (DIMS, [*ROWS, {"id": "again", "when": {"x": [2], "y": ["b"]}}], False,
     {"kind": "overlap", "case": {"x": 2, "y": "b"}, "rows": ("three", "again")}),
    (DIMS, [*ROWS, {"id": "never", "when": {"x": [1]}}], True, {"kind": "unreachable", "row": "never"}),
    (DIMS, [*ROWS, {"id": "never", "when": {"x": []}}], False, {"kind": "unreachable", "row": "never"}),
    (DIMS, [*ROWS[:2], {**ROWS[2], "id": "one"}], False, {"kind": "repeated_id", "row": "one"}),
    ({**DIMS, "z": []}, ROWS, False, {"kind": "dimension", "dimension": "z"}),
    ({**DIMS, "z": [1, 1]}, ROWS, False, {"kind": "dimension", "dimension": "z"}),
    (DIMS, [*ROWS, {"id": "odd", "when": {"z": [1]}}], False, {"kind": "unknown", "row": "odd", "dimension": "z"}),
    (DIMS, [*ROWS, {"id": "odd", "when": {"z": []}}], False, {"kind": "unknown", "row": "odd", "dimension": "z"}),
    (DIMS, [*ROWS, {"id": "odd", "when": {"x": [1, 3]}}], False, {"kind": "unknown", "row": "odd", "dimension": "x"}),
], ids=["gap", "overlap", "shadowed", "no value", "repeated id", "empty dimension", "repeated value", "unknown dimension",
        "unknown dimension without values", "unknown value"])
def test_q1_03_what_is_wrong_with_a_table_is_told(dims, rows, first, wrong):
    found = Table(dims, rows, first).check()
    assert found.status == VIOLATED and found.violations == (wrong,)


@pytest.mark.parametrize("case", [{"x": 3, "y": "a"}, {"x": 1}, {"x": 1, "y": "a", "z": 1}, {"x": True, "y": "a"}, {}])
def test_q1_04_a_case_that_is_not_of_the_table_is_an_error(case):
    with pytest.raises(ValueError, match="not a combination"):
        Table(DIMS, ROWS).row(case)


@pytest.mark.parametrize("rows", [ROWS[:2], [*ROWS, {"id": "again", "when": {"x": [2]}}]])
def test_q1_04_a_case_without_one_row_is_an_error(rows):
    with pytest.raises(ValueError, match="is in"):
        Table(DIMS, rows).row({"x": 2, "y": "b"})


# --- Q1-05 · the comparison -------------------------------------------------------------------------------------------

def test_q1_05_the_answers_are_put_next_to_their_cases_in_any_order():
    found = compare([({"n": 1}, "a"), ({"n": 2}, "b")], iter([({"n": 2}, "b"), ({"n": 1}, "a")]))
    assert (found.status, found.counts, found.violations) == (APPROVED, {"cases": 2}, ())


@pytest.mark.parametrize("expected, observed, wrong", [
    ("AB", ["Ax", "By"], {"kind": "different", "case": "B", "expected": "x", "observed": ("y",)}),
    ("AB", ["Ax"], {"kind": "missing", "case": "B", "expected": "x", "observed": ()}),
    ("AB", ["Ax", "By", "Bx"], {"kind": "repeated", "case": "B", "expected": "x", "observed": ("y", "x")}),
    ("AB", ["Ax", "Bx", "Bx"], {"kind": "repeated", "case": "B", "expected": "x", "observed": ("x", "x")}),
    ("AB", ["Ax", "Bx", "Cx"], {"kind": "stranger", "case": "C", "observed": ("x",)}),
    ("ABB", ["Ax", "Bx"], {"kind": "expected_twice", "case": "B"}),
    ("", ["Ax"], {"kind": "stranger", "case": "A", "observed": ("x",)})])
def test_q1_05_each_case_is_answered_once_and_no_other_is(expected, observed, wrong):
    found = compare([(case, "x") for case in expected], [tuple(o) for o in observed])
    assert found.status == VIOLATED and found.violations == (wrong,)


def test_q1_05_one_case_in_the_place_of_another_is_found_though_the_count_is_right():
    assert kinds(compare([("A", 1), ("B", 1)], [("A", 1), ("A", 1)])) == ["repeated", "missing"]


def test_q1_05_no_case_is_no_approval():
    found = compare((), ())
    assert (found.status, found.why) == (INCONCLUSIVE, "no case")


@pytest.mark.parametrize("inside", [lambda v: v, lambda v: [v], lambda v: {"a": [v]}], ids=["alone", "in a list", "deeper"])
def test_q1_05_false_0_and_nothing_are_not_the_same(inside):
    values = [False, 0, None, "false", ""]
    for one in values:
        for other in values:
            same = one is other
            assert compare([("c", inside(one))], [("c", inside(other))]).status == (APPROVED if same else VIOLATED)
            assert (kinds(compare([(inside(one), 1)], [(inside(other), 1)])) == []) == same  # nor as the case


def test_q1_05_an_answer_is_the_one_it_was_when_it_was_given():
    def reused():
        answer = []
        for case, value in (("A", 1), ("B", 2)):
            answer[:] = [value]
            yield case, answer
    assert compare([("A", [1]), ("B", [2])], reused()).status == APPROVED


@pytest.mark.parametrize("wrong", [
    [{"case": "A", "answer": "allow"}], ["ab"], {"ab": 1}, {("A", 1): 2}, "ab", [("A",)], [("A", 1, 2)], [()], [None], [1]],
    ids=["object", "text", "object of texts", "object of pairs", "one text", "one", "three", "none", "null", "number"])
def test_r127_04_what_is_not_a_pair_is_refused(wrong):
    for expected, observed in ((wrong, wrong), (wrong, [("A", 1)]), ([("A", 1)], wrong), (wrong, []), ([], wrong)):
        with pytest.raises(TypeError, match="pair|list of"):
            compare(expected, observed)


def test_r127_04_objects_that_differ_only_in_their_values_are_not_approved():
    expected, observed = {"case": "A", "answer": "allow"}, {"case": "B", "answer": "deny"}
    with pytest.raises(TypeError):
        compare([expected], [observed])
    found = compare([list(expected.values())], (tuple(o.values()) for o in [observed]))
    assert kinds(found) == ["missing", "stranger"]


def test_r127_04_a_pair_is_a_list_or_a_tuple_of_whatever_json_can_say():
    pairs = [({"a": [1, {"b": None}]}, {"c": []}), ([1, 2], "ab"), ("ab", {"case": 1, "answer": 2})]
    assert compare(pairs, (list(pair) for pair in reversed(pairs))).status == APPROVED


# --- Q1-06 · the result and the identity ------------------------------------------------------------------------------

@pytest.mark.parametrize("change", [
    lambda dims, rows: rows[0]["when"]["x"].append(2), lambda dims, rows: rows[0]["when"].clear(),
    lambda dims, rows: dims["x"].append(3), lambda dims, rows: dims.update(z=[1, 2]), lambda dims, rows: rows.pop(),
    lambda dims, rows: rows[0].update(id="other"), lambda dims, rows: rows[1]["says"].append("more")],
    ids=["a value", "a condition", "a dimension", "another dimension", "a row", "an id", "what it says"])
def test_q1_06_a_table_is_what_it_was_given(change):
    dims = {"x": [1, 2]}
    rows = [{"id": "one", "when": {"x": [1]}, "says": ["a"]}, {"id": "two", "when": {"x": [2]}, "says": ["b"]}]
    table = Table(dims, rows)
    before, row = table.check(), table.row({"x": 2})
    change(dims, rows)
    assert table.check() == before and before.status == APPROVED and before.identity == table.identity
    assert table.row({"x": 2}) == row == {"id": "two", "when": {"x": (2,)}, "says": ("b",)}
    assert Table(dims, rows).identity != table.identity


class Listed(list):
    """A list all the same: it is copied like one."""


def test_q1_06_a_list_of_another_class_is_copied_too():
    values = Listed([1, 2])
    table = Table({"x": values}, [{"id": "all", "when": {"x": values}}])
    values.append(3)
    assert table.dims["x"] == table.rows[0]["when"]["x"] == (1, 2)


def test_q1_06_what_a_table_and_a_result_show_cannot_be_changed():
    table = Table(DIMS, ROWS)
    good, bad = table.check(), Table(DIMS, ROWS[:2]).check()
    for thing, name in ((table, "rows"), (table, "identity"), (good, "status")):
        with pytest.raises(AttributeError):
            setattr(thing, name, ())
    for thing in (table.dims, table.rows[0], table.rows[0]["when"], good.counts, good.counts["by_row"], bad.violations[0],
                  bad.violations[0]["case"]):
        with pytest.raises(TypeError):
            thing["x"] = 1
    assert all(type(shown) is tuple for shown in (table.rows, table.dims["x"], bad.violations, bad.violations[0]["rows"]))


def test_q1_06_the_identity_is_of_the_dimensions_the_rows_and_the_precedence():
    table = Table(DIMS, ROWS)
    others = [Table({**DIMS, "x": [1, 2, 3]}, ROWS), Table({**DIMS, "x": [True, 2]}, ROWS), Table(DIMS, ROWS[:2]),
              Table(DIMS, [{**ROWS[0], "says": 0}, *ROWS[1:]]), Table(DIMS, [{**ROWS[0], "says": False}, *ROWS[1:]]),
              Table(DIMS, ROWS[::-1]), Table(DIMS, ROWS, first=True)]
    assert len({t.identity for t in [table, *others]}) == len(others) + 1
    assert table.identity == Table(DIMS, ROWS).identity == digest([DIMS, ROWS, False])
    assert all(t.check().identity == t.identity for t in others)


@pytest.mark.parametrize("value", [{1, 2}, object(), {1: "a"}, b"a"])
def test_q1_06_what_cannot_be_kept_nor_told_apart_is_refused(value):
    for made in (lambda: Table(DIMS, [{**ROWS[0], "says": value}]), lambda: compare([("c", value)], []),
                 lambda: compare([], [("c", value)])):
        with pytest.raises(TypeError):
            made()


@pytest.mark.parametrize("dims, rows, first", [
    (DIMS, [{"id": "all", "when": {"y": "ab"}}], False), ({**DIMS, "y": "ab"}, ROWS, False),
    ({**DIMS, "y": {"a": 1, "b": 2}}, ROWS, False), (DIMS, [{"id": "all", "when": {"y": {"a": 1, "b": 2}}}], False),
    ({**DIMS, "y": 1}, ROWS, False), (DIMS, [{"id": "all", "when": {"x": None}}], False), (["x"], ROWS, False),
    (DIMS, [{"id": "all", "when": ["x"]}], False), (DIMS, [{"id": "all"}], False), (DIMS, [{"when": {}}], False),
    (DIMS, [{"id": 1, "when": {}}], False), (DIMS, ["all"], False), (DIMS, {"id": "all", "when": {}}, False),
    (DIMS, ROWS, 1), (DIMS, ROWS, None)])
def test_r127_02_what_has_not_the_form_of_a_table_is_refused(dims, rows, first):
    with pytest.raises(TypeError):
        Table(dims, rows, first)


@pytest.mark.parametrize("inside", [lambda v: v, lambda v: [[v]], lambda v: {"a": [v]}], ids=["alone", "in a list", "deeper"])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf"), "\ud800", {"\ud800": 1}],
                         ids=["nan", "inf", "-inf", "surrogate", "surrogate in a key"])
def test_r127_02_what_json_cannot_say_is_refused(value, inside):
    value = inside(value)
    for made in (lambda: Table({"x": [value]}, [{"id": "all", "when": {}}]), lambda: Table(DIMS, [{**ROWS[0], "says": value}]),
                 lambda: Table(DIMS, ROWS).row({"x": value, "y": "a"}), lambda: compare([("c", value)], [("c", value)]),
                 lambda: compare([(value, 1)], [(value, 1)]), lambda: digest(value)):
        with pytest.raises(ValueError):
            made()


@pytest.mark.parametrize("value", [frozenset({1}), {"state": frozenset()}], ids=["alone", "deeper"])
def test_q2_07a_a_set_is_in_no_result_nor_digest(value):
    with pytest.raises(TypeError):
        digest(value)
    with pytest.raises(TypeError):
        Report(VIOLATED, {}, [{"state": value}])


def test_r127_02_what_json_can_say_is_kept():
    values = [False, 0, None, 0.5, -1e300, "é", "\U0001f600", [], [[]], {}, {"é": [False, 0, None]}]
    table = Table({"x": values}, [{"id": str(n), "when": {"x": [v]}} for n, v in enumerate(values)])
    assert table.check().status == APPROVED
    assert compare([(v, v) for v in values], [(v, v) for v in values]).status == APPROVED


# --- Q1-14 · types, and the limit -------------------------------------------------------------------------------------

VALUES = [False, 0, None, "unknown", [False], [0], [None]]


def test_q1_14_a_row_of_false_is_not_the_one_of_0():
    rows = [{"id": str(n), "when": {"a": [v]}} for n, v in enumerate(VALUES)]
    table = Table({"a": VALUES}, rows)
    assert table.check().status == APPROVED
    assert [table.row({"a": v})["id"] for v in VALUES] == [r["id"] for r in rows]
    for n, value in enumerate(VALUES):  # without its row, no other one takes it
        [gap] = Table({"a": VALUES}, rows[:n] + rows[n + 1:]).check().violations
        assert gap["kind"] == "gap" and digest(gap["case"]) == digest({"a": value})


def test_q1_14_a_row_that_names_0_where_there_is_false_is_unknown():
    assert kinds(Table({"a": [False, True]}, [{"id": "1", "when": {"a": [0, 1]}}]).check()) == ["unknown"]


def test_q1_14_more_combinations_than_the_limit_are_no_approval():
    table = Table(DIMS, ROWS)
    found = table.check(limit=3)
    assert (found.status, found.counts, found.identity) == (INCONCLUSIVE, {"combinations": 4, "limit": 3}, table.identity)
    assert found.why == "more than 3 combinations" and table.check(limit=4).status == APPROVED
    wide = {str(n): list(range(10)) for n in range(5)}
    assert Table(wide, [{"id": "all", "when": {}}]).check().status == APPROVED  # 100,000
    assert Table({**wide, "x": [1, 2]}, [{"id": "all", "when": {}}]).check().status == INCONCLUSIVE


def test_q1_14_what_is_wrong_in_the_rows_is_not_lost_in_the_limit():
    found = Table(DIMS, [*ROWS, {"id": "odd", "when": {"colour": ["red"]}}]).check(limit=1)
    assert found.status == VIOLATED and kinds(found) == ["unknown"]


def test_r127_03_a_row_without_a_value_to_take_is_not_lost_in_the_limit():
    table = Table(DIMS, [*ROWS, {"id": "never", "when": {"x": [], "y": []}}])
    for limit in (1, 4):  # and it is told once
        found = table.check(limit)
        assert (found.status, found.violations) == (VIOLATED, ({"kind": "unreachable", "row": "never"},))


@pytest.mark.parametrize("limit", [float("nan"), float("inf"), 1.5, True, None, "9"])
def test_r127_04_a_limit_that_limits_nothing_is_refused(limit):
    with pytest.raises(TypeError, match="limit"):
        Table(DIMS, ROWS).check(limit)


def test_q1_14_a_limit_of_nothing_approves_nothing():
    assert [Table(DIMS, ROWS).check(limit).status for limit in (0, -1)] == [INCONCLUSIVE, INCONCLUSIVE]
