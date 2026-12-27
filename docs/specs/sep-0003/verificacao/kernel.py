"""SEP-0003, prototype for Q2-B. Kernel.tla, checked by TLC, next to the model in Python and to the real journal.

    PYTHONPATH=src:tests python kernel.py tla2tools-1.7.4.jar     (a checkout of main@1e42d5b, installed)

It says: whether the two models have the same transitions, one by one, with all the guards and without each one; what TLC
finds broken; that what is admissible happens; whether the real journal does each step of the graph of TLC, with no
part of the model in Python that says what comes next; and what the journal does with the counterexample of each guard,
with the guard and without it. It is a trial, and not the runner of Q2-B."""
import hashlib, inspect, json, re, resource, subprocess, sys, tempfile, textwrap, time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import kernel_model as M
import test_kernel_steps as S
from sawe import journal as J
from sawe.qualification import explore

HERE = Path(__file__).resolve().parent
JAR_SHA256 = "936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88"  # v1.7.4 of tlaplus/tlaplus
NAMES = {"IQ01": M.ANOTHER, "IQ02": M.TWICE, "IQ03_Begins": M.BEGINS, "IQ03_Releases": M.RELEASES, "IQ03_Outcome": M.OUTCOME,
         "IQ04_Taken": M.TAKEN, "IQ04_Closed": M.CLOSED, "IQ05": M.STALE, "IQ07": M.UNPROVEN, "IQ08": M.CALLS}
BROKEN = {"IQ01": M.ANOTHER, "IQ03b": M.BEGINS, "IQ03c": M.RELEASES, "IQ03o": M.OUTCOME, "IQ04r": M.TAKEN, "IQ05": M.STALE}
TOKEN = re.compile(r'\s*(<<|>>|\|->|[\[\]{},]|"[^"]*"|-?\d+|\w+)')

# guard of the model -> the method of the journal that has it, the text that is the guard, and what is put in its place
CODE = {
    "begin_generation": ("begin_attempt", "if generation is not None and self._generation(connection, operation_id) != generation:", "if False:"),
    "begin_attempt": ("begin_attempt", 'if latest is not None and latest["state"] in ("started", "uncertain"):', "if False:"),
    "begin_resource": ("begin_attempt", 'self._hold(connection, row["resource"], operation_id)', "pass"),
    "release_generation": ("release", "or self._generation(connection, operation_id) != generation", "or False"),
    "release_attempt": ("release", "or self._begun(connection, operation_id) is not None", "or False"),
    "reserve_resource": ("reserve", "self._hold(connection, resource and resource.key)", "pass"),
    "reopen_resource": ("reopen", 'self._hold(connection, row["resource"], operation_id)', "pass"),
    "revision": ("settle", "self._unchanged(connection, operation_id, revision)", "pass"),
    "one_call": ("begin_call", 'and known["unsent"] is None:', "and False:")}
INDEX = {"reserve_resource", "reopen_resource"}  # without the guard, the index of the file still refuses


def without(method, old, new):
    """The journal with one method compiled again without a guard. The product is only read: a guard whose text is not
    there exactly once is an error, and not a mutation that nobody made."""
    source = textwrap.dedent(inspect.getsource(inspect.getattr_static(J.Journal, method)))
    assert source.count(old) == 1, (method, source.count(old), old)
    names = dict(vars(J))
    exec(compile(source.replace(old, new), f"<{method} without a guard>", "exec"), names)
    return type("Journal", (J.Journal,), {method: names[method]})


def tlc(jar, *, generations=3, out=(), invariants=(), properties=(), spec="Spec", view=True, edges=False):
    """(whether it finished with nothing broken, what broke, the events of the way to it, all that it said)"""
    lines = [f"SPECIFICATION {spec}", "CONSTANTS", '  Actors = {"A", "B"}', f"  MaxGeneration = {generations}", "  MaxCalls = 2",
             f"  Out = {{{', '.join(map(json.dumps, sorted(out)))}}}", *(f"INVARIANT {i}" for i in invariants),
             *(f"PROPERTY {p}" for p in properties), *["VIEW View"] * view, *["ACTION_CONSTRAINT Edge"] * edges]
    with tempfile.TemporaryDirectory() as folder:
        (Path(folder) / "Kernel.tla").write_bytes((HERE / "Kernel.tla").read_bytes())
        (Path(folder) / "run.cfg").write_text("\n".join([*lines, ""]))
        ran = subprocess.run(["java", f"-Djava.io.tmpdir={folder}", "-XX:+UseParallelGC", "-Xmx1g", "-cp", str(jar), "tlc2.TLC",
                              "-workers", "1", "-config", "run.cfg", "Kernel.tla"], cwd=folder, capture_output=True, text=True, timeout=60)
        said = ran.stdout
    broken = re.search(r"Error: (?:Invariant (\w+) is violated|Temporal properties were violated|Deadlock reached)", said)
    whole = "Model checking completed. No error has been found." in said and " 0 states left on queue" in said
    if not whole and not broken:  # neither is an answer: it is not taken for one
        raise RuntimeError(f"TLC did not say (exit {ran.returncode}): {said[-600:]} {ran.stderr[-300:]}")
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



def done(kind, path, way, after):
    """The last step of ``way`` in a new file: (state before, actor, what the file had, what it has, why it was refused)."""
    journal, state = kind(path), M.State()
    for event in way:
        actor, had = None if event[0] == "R" else state.actors["AB".index(event[0])], S.read(path)
        why = None if S.asked(event) in S.NOT_ASKED else S.does(journal, had, S.asked(event), actor)
        last, state = (state, actor, had, S.read(path), why), after[state, event]
    return last


def replayed(jar, guard, nominal):
    """What TLC finds without the guard, done by the journal that has it and by the one that does not."""
    _, _, way, _ = tlc(jar, out=(guard,), invariants=NAMES)
    way, after = [".".join(w) for w in way], {(s, event): to for s, event, to in graph(jar, out=(guard,))}
    with tempfile.TemporaryDirectory() as folder:
        state, actor, had, has, why = done(J.Journal, Path(folder) / "with.db", way, after)
        refused = next(event for s, event in nominal if s == state and S.asked(event) == S.asked(way[-1]) and event[0] == way[-1][0])
        kept = why is not None and why == S.reason(state, refused, actor) and has.rows == had.rows
        state, _, had, has, instead = done(without(*CODE[guard]), Path(folder) / "without.db", way, after)
    end = after[state, way[-1]]
    if guard in INDEX:
        broke = instead == "index" and has.rows == had.rows
    else:
        broke = instead is None and has.projected == M.projected(end) and not all(holds(end) for holds in M.INVARIANTS.values())
    return kept and broke, f"{guard}: {' '.join(way)}; with it, refused ({why}); without it, {instead or 'done, and broken'}"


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
        nominal = [(s, event) for s, event, _ in graph(jar)]
        for ok, what in pool.map(lambda guard: replayed(jar, guard, nominal), CODE):
            said(ok, "in the journal,", what)
    print("the most memory of a process:", resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss // 1024, "MB")
    sys.exit(bool(bad))
