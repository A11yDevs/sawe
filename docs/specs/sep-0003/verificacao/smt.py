"""SEP-0003, Q0. The questions that a decision table has to answer, asked to Z3 and to the enumeration.

    PYTHONPATH=src python smt.py tests/fixtures [OUT.json]      (a checkout with the prototype applied, and z3-solver)

Each question says what its answer means: ``sat`` is good of a row that has to be reached, and bad of a gap. That the
rows are well written (ids, dimensions, values) is for ``Table.check``, and is not asked here."""
import json, sys, time
from pathlib import Path

import z3

from sawe.qualification import INCONCLUSIVE, Table

LIMIT = 10_000  # ms of each question
BASE = "main@92912f36fd6860cedb68ef8726bac250794ff87a"

SAID = lambda value: json.dumps(value, sort_keys=True)  # false is neither 0 nor null


def asked(solver, *terms):
    """(what Z3 said, the witness)"""
    solver.push()
    solver.add(*terms)
    said = str(solver.check())
    witness = solver.model() if said == "sat" else None
    solver.pop()
    return said, witness


def questions(table, universe=None, solver=None):
    """{"verdict", "found": {(kind, rows): witness}, "undecided", "table": its digest, "asked": of each question, what
    Z3 said, what would be bad, and the witness}. ``universe``: of what cases, if not of all."""
    solver = solver or z3.Solver()
    solver.set("timeout", LIMIT)
    context, sorts, at = z3.main_ctx(), {}, {}
    for n, (name, values) in enumerate(table.dims.items()):
        sort, members = z3.EnumSort(f"D{n}_{time.time_ns()}", [f"d{n}v{m}_{time.time_ns()}" for m in range(len(values))], context)
        sorts[name], at[name] = dict(zip(map(SAID, values), members)), z3.Const(f"x{n}", sort)

    def of(row):
        return z3.And([z3.Or([at[k] == sorts[k][SAID(v)] for v in values]) for k, values in row["when"].items()])

    def case(witness):
        back = {k: {str(m): v for m, v in zip(sorts[k].values(), table.dims[k])} for k in at}
        return {k: back[k][str(witness.eval(at[k], model_completion=True))] for k in at}
    if universe is not None:
        solver.add(universe(at, sorts))
    rows, found, undecided, every = [of(r) for r in table.rows], {}, [], []

    def ask(kind, ids, bad, *terms):
        said, witness = asked(solver, *terms)
        witness = case(witness) if witness is not None else None
        every.append({"question": kind, "rows": ids, "said": said, "bad": bad, "witness": witness})
        if said == "unknown":
            undecided.append((kind, ids))
        elif said == bad:
            found[kind, ids] = witness
    ask("empty_universe", (), "unsat")
    ask("gap", (), "sat", z3.Not(z3.Or(rows)))
    for i, row in enumerate(rows):
        name = table.rows[i]["id"]
        if table.first:
            ask("unreachable", (name,), "unsat", row, z3.Not(z3.Or(rows[:i])))
        else:
            ask("unreachable", (name,), "unsat", row)
            for j in range(i):
                ask("overlap", (table.rows[j]["id"], name), "sat", rows[j], row)
    return {"verdict": "violated" if found else "inconclusive" if undecided else "approved", "found": found,
            "undecided": undecided, "asked": every, "table": table.identity, "universe": "all" if universe is None else "restricted"}


def enumerated(table):
    """The same, of ``Table.check``: only if it looked at all of it."""
    report, found = table.check(), set()
    if report.status == INCONCLUSIVE:
        raise ValueError(f"nothing to compare with: {report.why}")
    for v in report.violations:
        if v["kind"] == "overlap":
            found |= {("overlap", (a, b)) for n, b in enumerate(v["rows"]) for a in v["rows"][:n]}
        else:
            found.add((v["kind"], (v["row"],) if v["kind"] == "unreachable" else ()))
    return found


class Undecided:
    """A solver that never decides. It is not Z3 that says it: it is how ``unknown`` is treated that is tried."""

    def __getattr__(self, name):
        return lambda *a, **k: "unknown" if name == "check" else None


def tables(fixtures):
    read = lambda name: json.loads((Path(fixtures) / name).read_text())
    by_case = lambda dims, cases: Table(dims, [{"id": str(n), "when": {k: [c[k]] for k in dims}} for n, c in enumerate(cases)])
    s, m, r = read("reconciliation/tables.json"), read("planning/model_verification.json"), read("recovery/tables.json")
    found = {t[0].upper(): Table(s[t]["dimensions"], s[t]["rows"]) for t in ("source", "operation", "host")}
    return found | {"M": Table(m["dims"], m["rows"], True), "C": by_case(r["c_dims"], r["c_cases"])}


def changed(table, rows, first=None):
    return Table(table.dims, rows, table.first if first is None else first)


if __name__ == "__main__":
    all_of_them, bad, kept = tables(sys.argv[1]), 0, {}
    s, m = all_of_them["S"], all_of_them["M"]
    typed = {"x": [False, 0, None, "unknown"]}
    one = lambda v: {"id": SAID(v), "when": {"x": [v]}}
    trials = {name: (table, True) for name, table in all_of_them.items()} | {
        "S without its last row": (changed(s, s.rows[:-1]), False),
        "S with a row twice": (changed(s, [*s.rows, {**s.rows[0], "id": "again"}]), False),
        "S with a row that overlaps": (changed(s, [*s.rows, {"id": "X", "when": {"complete": ["true"]}}]), False),
        "M with a row that is shadowed": (changed(m, [m.rows[0], {**m.rows[0], "id": "shadowed"}, *m.rows[1:]]), False),
        "M read as if it were exclusive": (changed(m, m.rows, False), False),
        "false, 0, null and unknown": (Table(typed, [one(v) for v in typed["x"]]), True),
        "the same without 0": (Table(typed, [one(v) for v in typed["x"] if SAID(v) != "0"]), False),
    }
    for name, (table, whole) in trials.items():
        start = time.perf_counter()
        z = questions(table)
        middle = time.perf_counter()
        e = enumerated(table)
        end = time.perf_counter()
        for (kind, ids), witness in z["found"].items():  # a witness is of the table, and shows what it is said to show
            if witness is not None:
                hit = [r["id"] for r in table.rows if all(SAID(witness[k]) in map(SAID, vs) for k, vs in r["when"].items())]
                assert (not hit) if kind == "gap" else set(ids) <= set(hit), (name, kind, ids, witness, hit)
        same = set(z["found"]) == e
        ok = same and (z["verdict"] == "approved") == whole
        bad += not ok
        kept[name] = {k: z[k] for k in ("verdict", "table", "universe", "asked")}
        print(f"{'ok ' if ok else 'BAD'} {name}: Z3 {z['verdict']}, {len(z['asked'])} questions, {middle - start:.3f} s; "
              f"enumeration {end - middle:.3f} s; same findings: {same}; e.g. {next(iter(z['found'].items()), None)}"
              + ("" if same else f" ENUM {sorted(e)[:6]} Z3 {sorted(z['found'])[:6]}"))
    empty = questions(s, lambda at, sorts: z3.And(at["identity"] == sorts["identity"]['"match"'], at["identity"] != sorts["identity"]['"match"']))
    print("empty universe:", empty["verdict"], sorted({k for k, _ in empty["found"]}))
    never = questions(s, solver=Undecided())
    print("a solver that does not decide:", never["verdict"], len(never["undecided"]))
    bad += (empty["verdict"], never["verdict"]) != ("violated", "inconclusive")
    print("z3", z3.get_version_string())
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps({"base": BASE, "tool": f"z3 {z3.get_version_string()}", "limit_ms": LIMIT,
                                                 "tables": kept}, default=dict))
    sys.exit(bool(bad))
