"""A decision table that is written in JSONC, read into the ``Table`` that there is (SEP-0003, Q2-D). Experimental, and only
for the tests: nothing that runs reads JSONC.

The schemas say whether the document has the form of one. Whether it has every case is for ``Table.check``, and whether it
is right for the comparison with what is real. What is not a document is ``Refused``, which nobody turns into an approval."""
from __future__ import annotations

import json
import re
from itertools import islice
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry

from sawe.qualification import Table

FORM = Path(__file__).parent / "fixtures" / "qualification" / "table.schema.json"
BYTES, LEVELS, WHOLE = 256 * 1024, 32, 2 ** 53 - 1
# A text, a comment, one that does not end, a number, or what opens or closes a level. What is in a text or in a
# comment is nothing else. A text that does not end goes to the end of the document, or it would be looked for again from each quote in it.
TOKEN = re.compile(r'"(?:[^"\\]|\\.)*"?|//[^\r\n]*|/\*.*?\*/|/\*|-?[0-9][0-9.eE+-]*|-?Infinity|NaN|[\[{\]}]', re.S)


class Refused(ValueError):
    """It is no document, or not the one that was asked for."""


def _whole(text: str) -> bool:
    return re.fullmatch(r"-?[0-9]{1,16}", text) is not None and abs(int(text)) <= WHOLE and text != "-0"


def _half(text: str) -> bool:
    """Whether a text, as it is written, has half of a surrogate pair. One that is not well written is for ``json`` to refuse."""
    try:
        json.loads(text).encode("utf-8")
    except UnicodeEncodeError:
        return True
    except json.JSONDecodeError:
        pass
    return False


def parse(raw: bytes) -> Any:
    """Strict JSON with ``//`` and ``/* */``, in UTF-8. Each comment gives its place to spaces: an error says the right line."""
    if len(raw) > BYTES:
        raise Refused(f"more than {BYTES} bytes")
    level, ends = 0, []  # where each object ends: in that order they are made

    def refused(text: str, at: int, why: str) -> Refused:
        return Refused(f"line {text.count(chr(10), 0, at) + 1}: {why}")

    def seen(found: re.Match[str]) -> str:
        nonlocal level
        token, why = found[0], None
        if token == "/*":
            why = "a comment that does not end"
        elif token[0] == "/":
            return re.sub(r"[^\r\n]", " ", token)
        elif token[0] == '"':
            why = "half of a surrogate pair" if "\\u" in token and _half(token) else None
        elif token in "[{":
            level += 1
            why = f"more than {LEVELS} levels" if level > LEVELS else None
        elif token in "]}":
            level -= 1
            ends.extend([found.start()] * (token == "}"))
        elif not _whole(token):
            why = f"{token[:20]} is no whole number between -(2^53-1) and 2^53-1"
        if why:
            raise refused(found.string, found.start(), why)
        return token

    def once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        made, end = {}, next(closed)
        for name, value in pairs:
            if name in made:
                raise refused(text, end, f"the object that ends here has a key twice: {ascii(name)[:80]}")
            made[name] = value
        return made
    try:
        text = TOKEN.sub(seen, raw.decode("utf-8"))
        closed = iter(ends)
        return json.loads(text, object_pairs_hook=once)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise Refused(str(exc)) from None


def schema(path: Path) -> Draft202012Validator:
    value = json.loads(path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(value)
    return Draft202012Validator(value, registry=Registry())  # without one of its own, it fetches a schema that it does not have


def table(path: Path, name: str, owner: Path) -> Table:
    """The table ``name`` of the document. ``owner``: the schema of whoever it belongs to, next to that of every table."""
    forms = [schema(of) for of in (FORM, owner)]  # what is wrong in one is no fault of the document
    try:
        document = parse(path.read_bytes())
        for form in forms:
            if wrong := list(islice(form.iter_errors(document), 3)):  # each one costs, and there may be one for each value
                raise Refused("; ".join(f"{e.json_path}: {ascii(e.message)[1:-1][:200]}" for e in wrong))
        if document["id"] != name:
            raise Refused(f"$.id: it is the table {document['id']}, and {name} was asked for")
    except (Refused, OSError) as exc:
        raise Refused(f"{path.name}: {exc}") from None
    return Table(document["dimensions"], [{"id": row["id"], "when": row["when"], **row["says"]} for row in document["rows"]],
                 first=document["first"])
