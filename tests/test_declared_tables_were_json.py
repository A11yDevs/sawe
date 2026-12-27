"""Q2D-06 (SEP-0003): S and H in JSONC next to the ones of ``tables.json``. It can only be asked while there are both."""
import json

import pytest

import declared_tables as D
import reconciliation_tables as T
from sawe.qualification import APPROVED, compare, digest

HERE = D.FORM.parents[1] / "reconciliation"


@pytest.mark.parametrize("name, file, old, total, identity", [
    ("S", "source.jsonc", "source", 72, "399a6b2ce738529a7044a3ef74012c3e9694f2dbfd304368681909d728735212"),
    ("H", "host.jsonc", "host", 8, "71bbc5341fb1c24758c75779f4432036d1084c586a89a58e98a0e7ad87c2512c")])
def test_q2d_06_the_table_in_jsonc_is_the_one_in_json(name, file, old, total, identity):
    was, now = getattr(T, name), D.table(HERE / file, name, HERE / "tables.schema.json")
    cases = list(was.combinations())
    assert len(cases) == total and json.dumps(cases) == json.dumps(list(now.combinations()))  # in the same order too
    found = compare([(c, was.row(c)) for c in cases], [(c, now.row(c)) for c in now.combinations()])  # the whole row, with its id
    assert (found.status, found.counts) == (APPROVED, {"cases": total}), found.violations
    assert now.check().status == APPROVED and now.check().counts == was.check().counts == T.TABLES["coverage"][old]
    assert now.identity == was.identity == identity
    assert digest([now.dims, now.rows, now.first]) == digest([T.TABLES[old]["dimensions"], T.TABLES[old]["rows"], False])
