"""Q2D-01 to Q2D-03 (SEP-0003): what is a document in JSONC, and what is refused."""
from __future__ import annotations

import time

import pytest

import declared_tables as D
from sawe.qualification import digest


@pytest.mark.parametrize("raw, value", [
    (b'// a\n{"a": 1} // b', {"a": 1}), (b'/* a\n * b */ [1, /**/ 2]', [1, 2]), (b"[1] /***/", [1]),
    (b'{"u": "http://x/*y*/", "q": "\\"// \\\\"}', {"u": "http://x/*y*/", "q": '"// \\'}),
    (b"[false, 0, null, \"false\", \"0\"]", [False, 0, None, "false", "0"]),
    (b"[9007199254740991, -9007199254740991]", [2 ** 53 - 1, 1 - 2 ** 53]), (b"[" * 32 + b"]" * 32, None),
    ('"é\\ud83d\\ude00"'.encode(), "é\U0001f600")])
def test_q2d_01_what_is_a_document(raw, value):
    read = D.parse(raw)
    assert value is None or digest(read) == digest(value)


@pytest.mark.parametrize("raw, why", [
    (b'{"a": 1, "a": 1}', "a key twice"), (b'[{"b": {"a": 1, "\\u0061": 2}}]', "a key twice"), (b'{"a": 1,}', "line 1"), (b"[1,]", "line 1"),
    (b"\n/* a", "line 2: a comment that does not end"), (b"/* /* */ */ 1", "line 1"), (b"/*/ 1", "does not end"), (b"{} x", "Extra data"),
    (b"1/**/2", "Extra data"), (b"/", "line 1"), (b"", "line 1"), (b"// a", "line 1"), (b"{'a': 1}", "line 1"), (b'"a\nb"', "control character"),
    (b'"a // b', "Unterminated"), (b"\xef\xbb\xbf{}", "BOM"), (b'"\xff"', "utf-8"), (b'"\\ud800"', "surrogate pair"), (b'{"\\udc00": 1}', "surrogate pair"),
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


@pytest.mark.parametrize("raw", [
    b"{" + b",".join(b'"%x": 1' % n for n in range(20_000)) + b', "4e1f": 1}', b'"' + b'\\"' * 100_000, b"/*" + b"*/ /*" * 50_000],
    ids=["keys", "a text with no end", "comments"])
def test_q2d_02_a_document_within_the_limit_is_refused_in_a_time_that_grows_with_it(raw):
    before = time.process_time()
    with pytest.raises(D.Refused):
        D.parse(raw)
    assert time.process_time() - before < 2  # it took 5 s or more when each key, or each quote, looked at all the others
