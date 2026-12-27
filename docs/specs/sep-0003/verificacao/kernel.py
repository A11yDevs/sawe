"""SEP-0003, prototype for Q2-B. Kernel.tla, checked by TLC, next to the model in Python and to the real journal.

    PYTHONPATH=src:tests python kernel.py tla2tools-1.7.4.jar     (a checkout of main@1e42d5b, installed)

It says: whether the two models have the same transitions, one by one, with all the guards and without each one; what TLC
finds broken; that what is admissible happens; and whether the real journal does each step of the graph of TLC, with no
part of the model in Python that says what comes next. It is a trial, and not the runner of Q2-B."""
import hashlib, json, re, resource, subprocess, sys, tempfile, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import kernel_model as M
import test_kernel_steps as S
from sawe.qualification import explore

HERE = Path(__file__).resolve().parent
JAR_SHA256 = "936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88"  # v1.7.4 of tlaplus/tlaplus
NAMES = {"IQ01": M.ANOTHER, "IQ02": M.TWICE, "IQ03_Begins": M.BEGINS, "IQ03_Releases": M.RELEASES, "IQ03_Outcome": M.OUTCOME,
         "IQ04_Taken": M.TAKEN, "IQ04_Closed": M.CLOSED, "IQ05": M.STALE, "IQ07": M.UNPROVEN, "IQ08": M.CALLS}
BROKEN = {"IQ01": M.ANOTHER, "IQ03b": M.BEGINS, "IQ03c": M.RELEASES, "IQ03o": M.OUTCOME, "IQ04r": M.TAKEN, "IQ05": M.STALE}
TOKEN = re.compile(r'\s*(<<|>>|\|->|[\[\]{},]|"[^"]*"|-?\d+|\w+)')


def tlc(jar, *, generations=3, out=(), invariants=(), properties=(), spec="Spec", view=True, edges=False):
    """(whether it finished with nothing broken, what broke, the events of the way to it, all that it said)"""
    lines = [f"SPECIFICATION {spec}", "CONSTANTS", '  Actors = {"A", "B"}', f"  MaxGeneration = {generations}", "  MaxCalls = 2",
             f"  Out = {{{', '.join(map(json.dumps, sorted(out)))}}}", *(f"INVARIANT {i}" for i in invariants),
             *(f"PROPERTY {p}" for p in properties), *["VIEW View"] * view, *["ACTION_CONSTRAINT Edge"] * edges]
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "Kernel.tla").write_bytes((HERE / "Kernel.tla").read_bytes())
        (Path(folder) / "run.cfg").write_text("\n".join([*lines, ""]))
        said = subprocess.run(["java", "-XX:+UseParallelGC", "-Xmx1g", "-cp", str(jar), "tlc2.TLC", "-workers", "1", "-config", "run.cfg",
                               "Kernel.tla"], cwd=folder, capture_output=True, text=True, timeout=60).stdout
    broken = re.search(r"Error: (?:Invariant (\w+) is violated|Temporal properties were violated|Deadlock reached)", said)
    whole = "Model checking completed. No error has been found." in said and " 0 states left on queue" in said
    return whole, broken and (broken[1] or broken[0]), re.findall(r'did = <<"(\w+)", "(\w+)">>', said), said


def value(text):
    tokens = iter(TOKEN.findall(text))

    def read(token):
        if token in ("<<", "{"):
            items = [read(t) for t in iter(lambda: next(tokens), {"<<": ">>", "{": "}"}[token]) if t != ","]
            return tuple(items) if token == "<<" else frozenset(items)
        if token == "[":
            fields = {}
            for t in iter(lambda: next(tokens), "]"):
                if t != ",":
                    next(tokens)  # |->
                    fields[t] = read(next(tokens))
            return fields
        return token == "TRUE" if token in ("TRUE", "FALSE") else token[1:-1] if token[0] == '"' else int(token)
    return read(next(tokens))


def state(op, generation, attempts, calls, rival, who, bad):
    """What the model in Python calls the same state. Nothing is left out: each field is of one of the other."""
    actors = tuple(M.Actor(w["at"], w["gen"], w["mine"] - 1, w["fresh"]) for w in (who["A"], who["B"]))
    return M.State(None if op == "none" else op, generation, attempts, calls, rival, actors, frozenset(BROKEN[b] for b in bad))


def graph(jar, generations=3, out=()):
    whole, _, _, said = tlc(jar, generations=generations, out=out, edges=True)
    assert whole, said[-500:]
    told = (value(line[1:-1].replace('\\"', '"')) for line in said.splitlines() if line.startswith('"<<\\"EDGE'))
    return [(state(*t[1:8]), ".".join(t[8]), state(*t[9:16])) for t in told]


def native(generations=3, out=()):
    moves = M.moves(M.GUARDS - set(out), generations)
    found, states = explore(M.State(), moves, M.INVARIANTS)
    return {v["invariant"] for v in found.violations}, [(s, event, after) for s in states for event, after in moves(s)]


def mutant(jar, out):
    broken, edges = native(out=out)
    found = {name for name in NAMES if tlc(jar, out=out, invariants=[name])[1] == name}
    same = Counter(graph(jar, out=out)) == Counter(edges)
    _, first, way, _ = tlc(jar, out=out, invariants=NAMES)
    return same and {NAMES[n] for n in found} == broken, out, sorted(found), first, " ".join(".".join(w) for w in way)


if __name__ == "__main__":
    jar, bad = Path(sys.argv[1]).resolve(), 0
    assert hashlib.sha256(jar.read_bytes()).hexdigest() == JAR_SHA256, "another TLC"

    def said(ok, *what):
        global bad
        bad += not ok
        print("ok " if ok else "BAD", *what, flush=True)
    for generations, histories in ((3, 1), (2, 2)):
        began = time.time()
        edges = graph(jar, generations)
        took = time.time() - began
        said(Counter(edges) == Counter(native(generations)[1]), f"{generations} generations: {len({s for s, *_ in edges})} states,",
             f"{len(edges)} transitions, the same ones in Python; {took:.1f} s")
        S.edges, began = (lambda _, edges=edges: edges), time.time()
        with tempfile.TemporaryDirectory() as folder:
            walk = S.walk(Path(folder), generations=generations, histories=histories)
        said(not walk.wrong and not walk.missing, f"the real journal: {sum(walk.done.values())} steps, {dict(walk.done)}; {time.time() - began:.1f} s")
    whole, broken, *_ = tlc(jar, invariants=[*NAMES, "OnlyKnownRests"])
    said(whole and not broken, "all the guards: every invariant, and no unexpected rest")
    whole, broken, *_ = tlc(jar, properties=["IsAnswered"], spec="Fair", view=False)
    said(whole and not broken, "whoever was checked is answered, if it goes on")
    said(tlc(jar, properties=["IsAnswered"], view=False)[1], "and not without that hypothesis")
    for name in ("Never_LastBegins", "Never_LastReceipt", "Never_AnotherCall", "Never_Recovers"):
        _, broken, way, _ = tlc(jar, invariants=[name], view=False)
        said(broken == name, f"{name} is broken:", " ".join(".".join(w) for w in way if w[1]))
    with ThreadPoolExecutor(4) as pool:
        for ok, *what in pool.map(lambda out: mutant(jar, out), [
                *((g,) for g in sorted(M.GUARDS)), ("revision", "last_attempt"), ("release_attempt", "reopen_attempt")]):
            said(ok, "without", *what)
    print("the most memory of a process:", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024, "MB")
    sys.exit(bool(bad))
