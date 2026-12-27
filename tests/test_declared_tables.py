"""Q2D-01 to Q2D-10 (SEP-0003): the tables S and H are read from JSONC as they were, and what is no document is refused."""
from __future__ import annotations

import copy
import json
import time
from pathlib import Path

import pytest

import declared_tables as D
import reconciliation_tables as T
from sawe.qualification import APPROVED, VIOLATED, compare, digest

HERE = T.HERE
OWNER = HERE / "tables.schema.json"
WAS = {  # Table.identity in main@4372572, where both were in tables.json
    "S": "399a6b2ce738529a7044a3ef74012c3e9694f2dbfd304368681909d728735212",
    "H": "71bbc5341fb1c24758c75779f4432036d1084c586a89a58e98a0e7ad87c2512c"}
S = D.parse((HERE / "source.jsonc").read_bytes())


def test_q2d_06_the_tables_are_the_ones_that_there_were():
    assert {name: getattr(T, name).identity for name in WAS} == WAS
    # the cases are in the order of the document
    assert list(T.S.dims) == list(S["dimensions"]) and list(S["dimensions"]) != sorted(S["dimensions"])


@pytest.mark.parametrize("raw, value", [
    (b'// a\n{"a": 1} // b', {"a": 1}), (b'/* a\n * b */ [1, /**/ 2]', [1, 2]), (b"[1] /***/", [1]),
    (b'{"u": "http://x/*y*/", "q": "\\"// \\\\"}', {"u": "http://x/*y*/", "q": '"// \\'}),
    (b"[false, 0, null, \"false\", \"0\"]", [False, 0, None, "false", "0"]),
    (b"[9007199254740991, -9007199254740991]", [2 ** 53 - 1, 1 - 2 ** 53]), (b"[" * 32 + b"]" * 32, None),
    (b'// ' + b"[" * 40 + b'\n["' + b"[{" * 40 + b'\\"["] /* ' + b"{" * 40 + b"*/", ["[{" * 40 + '"[']),
    ('"é\\ud83d\\ude00"'.encode(), "é\U0001f600")])
def test_q2d_01_what_is_a_document(raw, value):
    read = D.parse(raw)
    assert value is None or digest(read) == digest(value)


@pytest.mark.parametrize("raw, why", [
    (b'{"a": 1, "a": 1}', "a key twice"), (b'[{"b": {"a": 1, "\\u0061": 2}}]', "a key twice"), (b'{"a": 1,}', "line 1"), (b"[1,]", "line 1"),
    (b"\n/* a", "line 2: a comment that does not end"), (b"/* /* */ */ 1", "line 1"), (b"/*/ 1", "does not end"), (b"{} x", "Extra data"),
    (b"1/**/2", "Extra data"), (b"/", "line 1"), (b"", "line 1"), (b"// a", "line 1"), (b"{'a': 1}", "line 1"), (b'"a\nb"', "control character"),
    (b'"a // b', "Unterminated"), (b"\xef\xbb\xbf{}", "BOM"), (b'"\xff"', "utf-8"), (b'"\\ud800"', "surrogate pair"), (b'{"\\udc00": 1}', "surrogate pair"),
    (b'"a\\ud800b"', "surrogate pair"),
    (b"NaN", "whole number"), (b"-Infinity", "whole number"), (b"1.0", "whole number"), (b"1e3", "whole number"), (b"-0", "whole number"),
    (b"9007199254740992", "whole number"), (b"-9007199254740992", "whole number"), (b"9" * 5000, "whole number"),
    (b"[" * 33 + b"]" * 33, "more than 32 levels"), (b"[" * 100_000, "more than 32 levels"), (b'{"a":' * 50_000, "more than 32 levels"),
    (b" " * (256 * 1024 + 1), "bytes")], ids=lambda v: repr(v)[:24])
def test_q2d_01_what_is_no_document_is_refused(raw, why):
    with pytest.raises(D.Refused, match=why):
        D.parse(raw)


@pytest.mark.parametrize("wrong, why", [
    (b"x", "Expecting value: line 4 column 2"), (b"1.5", "line 4: 1.5 is no whole number"), (b'"\\ud800"', "line 4: half of a surrogate"),
    (b"[" * 33, "line 4: more than 32 levels"), (b"/*", "line 4: a comment"), (b'{"a": {}, "b": {"c": 1,\n"c": 2}}', "line 5: the object that ends here")],
    ids=["json", "number", "surrogate", "levels", "comment", "key"])
def test_q2d_03_an_error_after_a_long_comment_says_its_line(wrong, why):
    with pytest.raises(D.Refused, match=why):
        D.parse(b'/* 1\n 2\r\n 3 */ [{"n": 0}, // {\n ' + wrong + b"]")


def of(tmp_path: Path, change, name="S", form=False):
    document = copy.deepcopy(S)
    change(document)
    path = tmp_path / "changed.jsonc"
    path.write_text(json.dumps(document), encoding="utf-8")
    return D.table(path, name, D.FORM if form else OWNER)


SHAPE = {
    "no version": lambda d: d.pop("version"), "version 2": lambda d: d.update(version=2), "version true": lambda d: d.update(version=True),
    "another kind": lambda d: d.update(kind="x"), "one more key": lambda d: d.update({"$schema": "http://x.invalid/s"}),
    "first 0": lambda d: d.update(first=0), "no dimension": lambda d: d.update(dimensions={}), "no row": lambda d: d.update(rows=[]),
    "a line end in the id": lambda d: d.update(id="S\n"), "a line end in a dimension": lambda d: d["dimensions"].update({"x\n": ["a"]}),
    "a line end in a condition": lambda d: d["rows"][0]["when"].update({"x\n": ["a"]}),
    "a value twice in a condition": lambda d: d["rows"][0]["when"].update(identity=["conflict", "conflict"]),
    "a value twice": lambda d: d["dimensions"].update(x=["a", "a"]), "a value that is a list": lambda d: d["dimensions"].update(x=[["a"]]),
    "257 values": lambda d: d["dimensions"].update(x=list(range(257))), "17 dimensions": lambda d: d["dimensions"].update({f"d{n}": [1] for n in range(17)}),
    "an empty condition": lambda d: d["rows"][0]["when"].update(identity=[]), "a text as a condition": lambda d: d["rows"][0]["when"].update(identity="conflict"),
    "an id that it says": lambda d: d["rows"][0]["says"].update(id="x"), "a when that it says": lambda d: d["rows"][0]["says"].update(when="x"),
    "nothing said": lambda d: d["rows"][0].update(says={}), "an id that is a number": lambda d: d["rows"][0].update(id=1)}


@pytest.mark.parametrize("change", SHAPE.values(), ids=SHAPE)
def test_q2d_04_what_has_not_the_form_is_refused_by_the_schema_of_every_table(tmp_path, change):
    with pytest.raises(D.Refused, match=r"^changed\.jsonc: \$") as refused:
        of(tmp_path, change, form=True)
    assert "was asked for" not in str(refused.value)  # that is not of the schema


OWN = {
    "a verdict that there is not": lambda d: d["rows"][0]["says"].update(verdict="maybe"),
    "a reason with no code": lambda d: d["rows"][0]["says"].update(code=None), "an attribution with a code": lambda d: d["rows"][-1]["says"].update(code="x"),
    "one more thing said": lambda d: d["rows"][0]["says"].update(x="y"), "the first one": lambda d: d.update(first=True),
    "a value less in the whole table": lambda d: (d["dimensions"]["worker"].remove("ended")), "one more dimension": lambda d: d["dimensions"].update(x=["a"]),
    "a dimension less": lambda d: d["dimensions"].pop("worker"), "another table": lambda d: d.update(id="O")}


@pytest.mark.parametrize("change", OWN.values(), ids=OWN)
def test_q2d_04_what_is_not_of_the_owner_is_refused_by_its_schema(tmp_path, change):
    of(tmp_path, change, name="O" if change is OWN["another table"] else "S", form=True)  # it has the form
    with pytest.raises(D.Refused, match=r"^changed\.jsonc: \$"):
        of(tmp_path, change)


WRONG = {  # with the form, and with the words of the owner
    "gap": lambda d: d["rows"].pop(), "repeated_id": lambda d: d["rows"].append(d["rows"][0]), "overlap": lambda d: d["rows"].append({**d["rows"][0], "id": "X"}),
    "unknown": lambda d: d["rows"][0]["when"].update(identity=["maybe"])}


@pytest.mark.parametrize("kind", WRONG)
def test_mq_19_what_is_wrong_in_the_rows_is_for_the_table_to_say(tmp_path, kind):
    found = of(tmp_path, WRONG[kind]).check()
    assert found.status == VIOLATED and kind in {v["kind"] for v in found.violations}


def test_mq_19_a_row_in_the_shade_of_another_is_unreachable(tmp_path):
    found = of(tmp_path, lambda d: (d.update(first=True), d["rows"].append({**d["rows"][0], "id": "X"})), form=True).check()
    assert [dict(v) for v in found.violations] == [{"kind": "unreachable", "row": "X"}]


def test_mq_20_the_sorts_are_kept_from_the_document_to_the_answer(tmp_path):
    values = [False, 0, None, "false", "0", "unknown", "", True, 1]
    made = of(tmp_path, lambda d: d.update(dimensions={"x": values}, rows=[
        {"id": str(n), "when": {"x": [v]}, "says": {"it": v}} for n, v in enumerate(values)]), form=True)
    assert made.check().status == APPROVED
    assert compare([(v, v) for v in values], [(v, made.row({"x": v})["it"]) for v in values]).status == APPROVED


def test_mq_21_another_answer_is_another_table_and_the_form_does_not_see_it(tmp_path):
    changed = of(tmp_path, lambda d: d["rows"][0]["says"].update(code="another"))
    assert changed.check().status == APPROVED and changed.identity != WAS["S"]
    found = compare([(c, T.S.row(c)) for c in T.S.combinations()], [(c, changed.row(c)) for c in changed.combinations()])
    assert found.status == VIOLATED and len(found.violations) == 24


def test_mq_21_the_document_of_another_table_is_refused():
    with pytest.raises(D.Refused, match="it is the table H, and S was asked for"):
        D.table(HERE / "host.jsonc", "S", OWNER)


@pytest.mark.parametrize("raw", [
    b"{" + b",".join(b'"%x": 1' % n for n in range(20_000)) + b', "4e1f": 1}', b'"' + b'\\"' * 100_000, b"/*" + b"*/ /*" * 50_000],
    ids=["keys", "a text with no end", "comments"])
def test_q2d_02_a_document_within_the_limit_is_refused_in_a_time_that_grows_with_it(raw):
    before = time.process_time()
    with pytest.raises(D.Refused):
        D.parse(raw)
    assert time.process_time() - before < 2  # it took 5 s or more when each key, or each quote, looked at all the others


def test_q2d_02_too_many_values_are_not_compared_with_each_other(tmp_path):
    before = time.process_time()
    with pytest.raises(D.Refused):
        of(tmp_path, lambda d: d["dimensions"].update(x=[*range(5000), *map(str, range(5000))]))
    assert time.process_time() - before < 2


def test_q2d_02_what_is_wrong_in_each_row_is_not_all_told(tmp_path):
    before = time.process_time()
    with pytest.raises(D.Refused) as refused:
        of(tmp_path, lambda d: d.update(rows=[0] * 80_000))
    assert time.process_time() - before < 1.5 and str(refused.value).count("$.rows[") == 3


def test_q2d_04_both_schemas_are_asked(tmp_path):
    with pytest.raises(D.Refused, match=r"\$\.version"):  # that of the owner says nothing of the version
        of(tmp_path, lambda d: d.update(version=2))


def test_q2d_03_no_file_is_refused_too(tmp_path):
    with pytest.raises(D.Refused, match="none.jsonc"):
        D.table(tmp_path / "none.jsonc", "S", OWNER)


def test_q2d_04_a_schema_that_is_not_there_is_no_fault_of_the_document(tmp_path):
    with pytest.raises(FileNotFoundError, match="none.schema.json"):
        D.table(HERE / "source.jsonc", "S", tmp_path / "none.schema.json")


def test_q2d_09_a_comment_and_the_order_of_the_keys_are_of_the_file_and_not_of_the_table(tmp_path):
    def turned(value):
        return {k: turned(v) for k, v in reversed(value.items())} if isinstance(value, dict) else value
    path = tmp_path / "turned.jsonc"
    path.write_text("/* one\n more */" + json.dumps({**turned(S), "rows": [turned(row) for row in S["rows"]]}), encoding="utf-8")
    assert D.table(path, "S", OWNER).identity == WAS["S"] and list(turned(S)) != list(S)
    assert of(tmp_path, lambda d: d["rows"].reverse()).identity != WAS["S"]  # the order of the rows is of the table


def test_q2d_10_a_schema_is_checked_and_nothing_is_fetched(tmp_path, monkeypatch):
    import urllib.request
    asked = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: asked.append(a) or 1 / 0)
    assert D.table(HERE / "source.jsonc", "S", OWNER).identity == WAS["S"]
    wrong = tmp_path / "wrong.schema.json"
    for text, why in (('{"maxItems": -1}', "less than the minimum"), ('{"$ref": "http://x.invalid/s"}', "x.invalid")):
        wrong.write_text(text)
        with pytest.raises(Exception, match=why) as raised:  # as it is, and not as a fault of the document
            D.table(HERE / "source.jsonc", "S", wrong)
        assert not isinstance(raised.value, (D.Refused, OSError)) and not asked
