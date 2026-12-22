"""Inspect what each id@version means in the installed wheel: catalogs, contracts, rules, schema and IR."""
import hashlib
import json
import re
from pathlib import Path

import sawe
import sawe_dev
import sawe_orca
from sawe import journal, planning_ir
from sawe_dev import lifecycle, planning
from sawe_dev.effect_verification import reviews

for _mod in (sawe, sawe_dev, sawe_orca):
    assert "site-packages" in _mod.__file__, _mod.__file__


def sha(b):
    return hashlib.sha256(b).hexdigest()


def plain(v):
    if isinstance(v, (set, frozenset)):
        return sorted(map(plain, v), key=str)
    if hasattr(v, "items"):
        return {str(k): plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if isinstance(v, (str, int, float, bool, type(None))):
        return v
    return str(v)


found = {f"catalog {k}": plain(v) for k, v in planning.OFFERED.items()}
found["transitions @1"] = plain(lifecycle.default_transitions({}, {}))
for pkg in (sawe, sawe_dev, sawe_orca):
    for f in Path(pkg.__file__).parent.rglob("*.py"):
        for name, version, file in re.findall(
            r'Module\("([\w.]+)", (\d+), Path\(__file__\)\.parent / "rules" / "(\w+\.clp)"', f.read_text()
        ):
            found[f"rules {name}@{version}"] = sha((f.parent / "rules" / file).read_bytes())
for name, value in vars(reviews).items():
    if isinstance(value, dict) and name.isupper():
        found[f"reviews.{name}"] = plain(value)
found["journal"] = [journal.VERSION, list(journal._SCHEMA)]
found["ir"] = planning_ir.REF
print(json.dumps(found, sort_keys=True))
