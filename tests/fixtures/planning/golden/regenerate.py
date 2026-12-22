"""Regenerate the golden fixtures of the three stable planning cases (S-3a, D-S3a-5).

This script is the only writer of these files; no test writes them. Run it from the repository root, with OPA
installed (the software case evaluates its policy):

    python tests/fixtures/planning/golden/regenerate.py

For each case it writes ``domain.pddl``, ``problem.pddl`` and, once the code has the IR, ``domain.ir.json`` and
``problem.ir.json`` (their canonical form, the bytes their digests are of); and ``digests.json`` for all of them.
"""
from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "src"), str(ROOT / "examples" / "documents")]

CASES = ("documents-validated", "documents-export", "software-reassessment",
         "software-v2-reassessment", "software-v2-correction")


class _Out:
    """What ``capsys`` gives the fixtures: what was printed since the last reading."""

    def __init__(self):
        self.buffer = io.StringIO()

    def readouterr(self):
        told = self.buffer.getvalue()
        self.buffer.seek(0)
        self.buffer.truncate(0)
        return type("Captured", (), {"out": told, "err": ""})()


def run(case: str) -> dict:
    from test_planning_basis import qualified_case
    extra = ("--ir",) if _has_ir() else ()
    out = _Out()
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(out.buffer):
        if not extra:
            return qualified_case(case, Path(tmp), out)
        import test_planning_basis as basis
        original = basis.Documents.plan, basis.Software.plan
        basis.Documents.plan = lambda self, *a, **k: original[0](self, *a, *extra, **k)
        basis.Software.plan = lambda self, *a, **k: original[1](self, *a, *extra, **k)
        try:
            return qualified_case(case, Path(tmp), out)
        finally:
            basis.Documents.plan, basis.Software.plan = original


def _has_ir() -> bool:
    try:
        import sawe.planning_ir  # noqa: F401
    except ImportError:
        return False
    return True


def main() -> None:
    digests = {}
    for case in CASES:
        result = run(case)
        folder = HERE / case
        folder.mkdir(exist_ok=True)
        (folder / "domain.pddl").write_text(result["pddl"]["domain"], encoding="utf-8")
        (folder / "problem.pddl").write_text(result["pddl"]["problem"], encoding="utf-8")
        digests[case] = {"pddl": {k: result["pddl"][k] for k in ("domain_sha256", "problem_sha256")}}
        model = result.get("model")
        if model is not None:
            from sawe import planning_ir
            for part in ("domain", "problem"):
                (folder / f"{part}.ir.json").write_text(planning_ir.canonical(model[part]), encoding="utf-8")
            digests[case]["ir"] = {k: model[k] for k in ("ir", "domain_sha256", "problem_sha256")}
        print(case, result["status"], digests[case]["pddl"]["domain_sha256"][:12], digests[case]["pddl"]["problem_sha256"][:12])
    (HERE / "digests.json").write_text(json.dumps(digests, indent=1, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
