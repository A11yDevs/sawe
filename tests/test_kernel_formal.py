"""Q2B-01 to Q2B-05, Q2B-08, Q2B-10, Q2B-11 and Q2B-13 (SEP-0003): TLC checks ``formal/Kernel.tla``, and the real journal does what
it found. It needs Java and the .jar of TLC, and runs only when it is asked to:

    SAWE_REQUIRE_TLC=1 SAWE_TLC_JAR=tla2tools.jar python -m pytest -q tests/test_tlc.py tests/test_kernel_formal.py

Without the first one everything here is skipped, which proves nothing. With it, no .jar or no Java is a failure.
``SAWE_TLC_MANIFESTS`` is a folder for the manifest of each question. After a change of the model, this writes its steps again:

    SAWE_TLC_JAR=tla2tools.jar PYTHONPATH=src:tests python tests/test_kernel_formal.py"""
from __future__ import annotations

import inspect
import json
import os
import random
import re
import tempfile
import textwrap
from functools import cache, lru_cache
from pathlib import Path
from typing import Any, Iterable, NamedTuple

import pytest

import kernel_model as M
import test_kernel_steps as S
from sawe import journal as J
from sawe.qualification import explore
from test_tlc import FORMAL, SAMPLES, session, tlc

APPROVED, INCONCLUSIVE, VIOLATED, Answer, Question = tlc.APPROVED, tlc.INCONCLUSIVE, tlc.VIOLATED, tlc.Answer, tlc.Question

REQUIRED = os.environ.get("SAWE_REQUIRE_TLC") == "1"
pytestmark = pytest.mark.skipif(not REQUIRED, reason="SAWE_REQUIRE_TLC is not 1: TLC was not asked, and nothing was proven")

KERNEL, DOMAIN = S.MODEL, S.MODEL.with_name("Domain.tla")
IDS = {  # property -> (its ID in the SEP or in the specification, its name in the model in Python, what a step that breaks it leaves)
    "IQ01_LastAttempt": ("IQ-01", M.ANOTHER, "IQ01"), "IQ02_NoSecondEffect": ("IQ-02", M.TWICE, None),
    "IQ03_Begins": ("IQ-03", M.BEGINS, "IQ03b"), "IQ03_Releases": ("IQ-03", M.RELEASES, "IQ03c"),
    "IQ03_Outcome": ("IQ-03", M.OUTCOME, "IQ03o"), "IQ04_Taken": ("IQ-04", M.TAKEN, "IQ04r"),
    "IQ04_Closed": ("IQ-04", M.CLOSED, None), "IQ05_Fresh": ("IQ-05", M.STALE, "IQ05"),
    "IQ07_Receipt": ("IQ-07", M.UNPROVEN, None), "IQ08_OneCall": ("IQ-08", M.CALLS, None)}
GUARDS = {*re.findall(r'"(\w+)"', re.search(r"^Guards == \{([^}]*)\}", KERNEL.read_text(encoding="utf-8"), re.M)[1])}
ALL = ("TypeOK", *IDS, "OnlyKnownRests")
RESTS = ("completed", "abandoned", "taken", "exhausted")
WITNESSES = ("Never_LastBegins", "Never_LastReceipt", "Never_AnotherCall", "Never_Recovers", "Never_Known")
FAIR = "whoever was checked goes on (weak fairness on its refusal, its start and the refusal of its start)"
TARGET = {  # guard -> what is broken without it
    "begin_generation": "IQ03_Begins", "begin_attempt": "IQ02_NoSecondEffect", "begin_resource": "IQ04_Taken",
    "release_generation": "IQ03_Releases", "release_attempt": "IQ04_Closed", "reopen_resource": "IQ04_Taken",
    "reserve_resource": "IQ04_Taken", "revision": "IQ05_Fresh", "receipt": "IQ07_Receipt", "one_call": "IQ08_OneCall"}
PAIRS = {("revision", "last_attempt"): "IQ01_LastAttempt", ("release_attempt", "reopen_attempt"): "IQ03_Outcome"}
ALONE = ("last_attempt", "reopen_attempt", "another_if_unsent")  # without one of them no invariant is broken (Q2-08)


def kernel(name: str, *, out: Iterable[str] = (), generations: int = 3, undeclared: Iterable[str] = (), view: bool = True,
           modules: tuple[Path, ...] = (KERNEL,), **asked: Any) -> Question:
    def names(those: Iterable[str]) -> str:
        return "{" + ", ".join(f'"{n}"' for n in sorted(those)) + "}"
    return Question(name, modules, (("Actors", names("AB")), ("MaxGeneration", str(generations)), ("MaxCalls", "2"),
                                    ("Out", names(out)), ("Undeclared", names(undeclared))), view="View" if view else "", **asked)


def ask(question: Question) -> Answer:
    """Once in each session. What tells a graph is of tens of megabytes: only the last two are kept."""
    return (graph_asked if question.action_constraint else asked)(question)


KEPT: dict[Question, Path] = {}  # where the manifest of each question is
temporary = cache(tempfile.TemporaryDirectory)


def anew(question: Question) -> Answer:
    """One execution, with its manifest kept."""
    answer = tlc.ask(question, Path(os.environ.get("SAWE_TLC_JAR") or "no-jar-was-given"))
    assert not tlc.differs(answer.manifest, question) or answer.verdict == INCONCLUSIVE
    folder = Path(os.environ.get("SAWE_TLC_MANIFESTS") or temporary().name)
    folder.mkdir(parents=True, exist_ok=True)
    KEPT[question] = tlc.keep(answer, folder)
    return answer


asked, graph_asked = cache(anew), lru_cache(maxsize=2)(anew)


def way(answer: Answer) -> list[str]:
    """The events of a counterexample, as in the model in Python."""
    return [".".join(step.state["did"][:2]) for step in answer.trace[1:]]


# --- the questions --------------------------------------------------------------------------------------------------------

def whole(generations: int = 3, out: tuple[str, ...] = ()) -> Question:
    """The graph. What breaks an invariant would stop TLC before its end: without such a guard only the sorts are asked."""
    invariants = ("TypeOK",) if {*TARGET} & {*out} else ALL
    return kernel(f"graph {generations} without {' '.join(out) or 'nothing'}", out=out, generations=generations,
                  invariants=invariants, action_constraint="Edge")


def without(*out: str) -> Question:
    target = TARGET[out[0]] if len(out) == 1 else PAIRS[out]
    return kernel(f"without {' '.join(out)}", out=out, invariants=(target,))


def undeclared(rest: str) -> Question:
    return kernel(f"rest {rest} not declared", undeclared=(rest,), invariants=("OnlyKnownRests",))


def witness(name: str) -> Question:
    return kernel(f"witness {name}", invariants=(name,), view=False)


ANSWERED = kernel("progress", properties=("IsAnswered",), spec="Fair", view=False, hypotheses=(FAIR,))
UNFAIR = kernel("progress without fairness", properties=("IsAnswered",), view=False)
NOBODY = Question("nobody", (KERNEL,), (("Actors", "{}"), *ANSWERED.constants[1:]), ("TypeOK",))
RETRY = kernel("a domain repeats an uncertain attempt", modules=(DOMAIN, KERNEL), spec="DomainSpec", invariants=("IQ02_NoSecondEffect",))


@pytest.fixture(scope="session")
def odd(tmp_path_factory) -> Question:
    """A step that leaves a state that there is not: what breaks TypeOK."""
    module = tmp_path_factory.mktemp("odd") / "Odd.tla"
    module.write_text('---- MODULE Odd ----\nEXTENDS Kernel\nOddly == op = "none" /\\ op\' = "lost" /\\ Did("D", "lose")'
                      " /\\ UNCHANGED <<gen, att, calls, rival, who, bad>>\nOdd == Init /\\ [][Oddly]_<<vars, did>>\n====\n")
    return kernel("a value of no sort", modules=(module, KERNEL), spec="Odd", invariants=("TypeOK",))


# --- the properties -------------------------------------------------------------------------------------------------------

def test_q2b_03_the_model_keeps_its_properties_and_each_one_is_broken_by_some_mutation(odd):
    """Q2B-08: a property that nothing in this same run breaks was maybe never looked at, and is not accepted."""
    controls = [ask(q) for q in (odd, undeclared("completed"), *map(without, TARGET), *(without(*pair) for pair in PAIRS))]
    for generations in (3, 2):
        answer = ask(whole(generations))
        assert answer.verdict == APPROVED, answer.why or (answer.broken, way(answer))
        assert tlc.unproven(answer, whole(generations), controls) == []
        assert (answer.counts["distinct"], answer.counts["queue"]) == ({3: 4144, 2: 1574}[generations], 0)
        assert answer.counts["collision"]


@pytest.mark.parametrize("out", [*((guard,) for guard in TARGET), *PAIRS], ids=" ".join)
def test_q2b_03_without_a_guard_its_property_is_broken(out):
    answer, target = ask(without(*out)), (TARGET | PAIRS)[out if len(out) > 1 else out[0]]
    assert (answer.verdict, answer.broken) == (VIOLATED, target), answer.why
    *before, end = map(M.INVARIANTS[IDS[target][1]], states(answer))  # what judges the real one sees it too, and only at the end
    assert all(before) and end is False


@pytest.mark.parametrize("guard", ALONE)
def test_q2b_03_the_other_guards_break_nothing_alone(guard):
    answer = ask(kernel(f"without {guard} alone", out=(guard,), invariants=ALL))
    assert answer.verdict == APPROVED, answer.why or answer.broken


def test_q2b_01_every_guard_is_asked_about():
    """The guards are those of ``Kernel.tla``, both the ones it declares and the ones it asks about."""
    assert {*TARGET, *ALONE} == GUARDS == {*re.findall(r'\bOn\("(\w+)"\)', KERNEL.read_text(encoding="utf-8"))}
    assert {guard for pair in PAIRS for guard in pair} <= GUARDS
    assert {name for name, _, _ in IDS.values()} == {f"IQ-0{n}" for n in (1, 2, 3, 4, 5, 7, 8)}


def test_q2c_05_every_invariant_in_python_is_broken_by_some_counterexample():
    assert {IDS[target][1] for target in (TARGET | PAIRS).values()} == M.INVARIANTS.keys()


@pytest.mark.parametrize("more", [{"out": ("begin_generatoin",)}, {"undeclared": ("complete",)}])
def test_q2b_01_a_name_that_is_nothing_is_refused_and_takes_nothing_out(more):
    answer = ask(kernel(f"a wrong name {next(iter(more))}", invariants=("TypeOK",), **more))
    assert answer.verdict == INCONCLUSIVE and answer.why.startswith("Assumption "), answer.why


def test_q2b_01_nobody_is_refused():
    assert ask(NOBODY).verdict == INCONCLUSIVE and ask(NOBODY).why.startswith("Assumption ")


@pytest.mark.parametrize("rest", RESTS)
def test_q2b_03_a_rest_that_is_not_declared_is_found(rest):
    answer = ask(undeclared(rest))
    assert (answer.verdict, answer.broken) == (VIOLATED, "OnlyKnownRests"), answer.why


def test_q2b_03_whoever_was_checked_is_answered_if_it_goes_on_and_not_without_that():
    """Of progress, one property and nothing else: TLC does not say which one was violated."""
    fair, unfair = ask(ANSWERED), ask(UNFAIR)
    assert fair.verdict == APPROVED and fair.manifest["hypotheses"] == [FAIR], fair.why
    assert (unfair.verdict, unfair.broken) == (VIOLATED, "IsAnswered"), unfair.why
    assert unfair.trace and tlc.unproven(fair, ANSWERED, [unfair]) == []


@pytest.mark.parametrize("name", WITNESSES)
def test_q2b_04_what_is_admissible_does_happen(name):
    answer = ask(witness(name))
    assert (answer.verdict, answer.broken) == (VIOLATED, name), answer.why


def test_q2b_04_without_another_call_after_one_that_was_not_sent_its_witness_is_not_seen():
    answer = ask(kernel("witness Never_AnotherCall without another_if_unsent", out=("another_if_unsent",), view=False,
                        invariants=("Never_AnotherCall",)))
    assert answer.verdict == APPROVED, answer.why


def test_q2b_02_with_the_view_a_witness_that_reads_the_label_is_hidden():
    """Why ``witness`` asks without it: what differs only in the label is one state, and TLC finds nothing broken."""
    hidden = ask(kernel("witness Never_Known hidden by the view", invariants=("Never_Known",)))
    assert hidden.verdict == APPROVED and ask(witness("Never_Known")).verdict == VIOLATED
    assert not any(ask(q).manifest["config"].count("VIEW") for q in (*map(witness, WITNESSES), ANSWERED, UNFAIR))


def test_q2b_05_a_domain_that_repeats_an_uncertain_attempt_is_found():
    answer = ask(RETRY)
    assert (answer.verdict, answer.broken) == (VIOLATED, "IQ02_NoSecondEffect"), answer.why
    assert way(answer) == ["A.reserve", "A.begin", "A.uncertain", "D.retry"]


# --- the graph, next to the model in Python -------------------------------------------------------------------------------

@cache
def read(text: str) -> M.State:
    return state(*tlc.value(text))


def state(op: str, generation: int, attempts: tuple, calls: tuple, rival: bool, who: dict, bad: frozenset) -> M.State:
    """The same state in Python. Each field of one is of one of the other: a sort that is not as it should be is an error."""
    actors = tuple(M.Actor(w["at"], w["gen"], w["mine"] - 1, w["fresh"]) for w in (who["A"], who["B"]))
    broken = {left: name for _, name, left in IDS.values() if left}
    return M.State(None if op == "none" else op, generation, attempts, calls, rival, actors, frozenset(broken[b] for b in bad))


class Edge(NamedTuple):
    before: M.State
    actor: str  # A, B or R
    event: str
    why: str
    after: M.State


@lru_cache(maxsize=2)
def graph(generations: int = 3, out: tuple[str, ...] = ()) -> tuple[Edge, ...]:
    answer = ask(whole(generations, out))
    assert answer.verdict == APPROVED, answer.why
    return edges(answer)


def edges(answer: Answer) -> tuple[Edge, ...]:
    """What was printed, if it is all that TLC went through: ``Edge`` keeps nothing out, and is silent about nothing."""
    found = tuple(Edge(read(before), *tlc.value(did), read(after)) for before, did, after in tlc.printed(answer.out, "EDGE"))
    assert len(found) + 1 == answer.counts["generated"], "not every transition was printed"  # the one more is the initial state
    assert len({edge.before for edge in found}) == answer.counts["distinct"], "not every state has its next ones"
    return found


@pytest.mark.parametrize("generations, distinct, transitions", [(2, 1574, 8767), (3, 4144, 22966)])
def test_q2c_04_the_graph_is_whole(generations, distinct, transitions):
    """No other model says what this one does. These numbers are fixed by hand: whoever changes them says why."""
    found = graph(generations)
    assert (len({edge.before for edge in found}), len({*found})) == (distinct, transitions)


@pytest.mark.parametrize("name, constraint", [
    ("silent", 'IF did\'[2] = "observe" /\\ op = "uncertain" THEN TRUE ELSE Edge'),
    ("cut", '~(did\'[2] = "observe" /\\ op = "uncertain") /\\ Edge')],
    ids=["silent", "cut"])
def test_q2c_04_a_graph_that_lacks_a_transition_is_refused(tmp_path_factory, name, constraint):
    module = tmp_path_factory.mktemp(name) / "Lacks.tla"
    module.write_text(f"---- MODULE Lacks ----\nEXTENDS Kernel\nLacks == {constraint}\n====\n")
    answer = anew(kernel(f"graph 2 {name}", modules=(module, KERNEL), generations=2, invariants=ALL, action_constraint="Lacks"))
    assert answer.verdict == APPROVED, answer.why  # TLC finds nothing wrong
    with pytest.raises(AssertionError, match="not every transition was printed"):
        edges(answer)


@pytest.mark.parametrize("generations", [2, 3])
def test_q2c_05_every_invariant_in_python_holds_in_the_whole_graph(generations):
    every = {state for edge in graph(generations) for state in (edge.before, edge.after)}
    assert M.State() in every
    assert {name for name, holds in M.INVARIANTS.items() if not all(holds(state) is True for state in every)} == set()


def exact(s: M.State) -> str:
    """Every value with its sort: False, 0 and None are three. It is not cached: a cache would take 1 for True."""
    return repr((*s[:-1], sorted(s.broken)))


def compared(found: Iterable[Edge]) -> set[tuple[str, str, str]]:
    return {(exact(e.before), f"{e.actor}.{e.event}", exact(e.after)) for e in found}


@lru_cache(maxsize=2)
def native(generations: int = 3, out: tuple[str, ...] = ()) -> set[tuple[str, str, str]]:
    moves = M.moves(M.GUARDS - {*out}, generations)
    return {(exact(s), event, exact(after)) for s in explore(M.State(), moves, M.INVARIANTS)[1] for event, after in moves(s)}


@pytest.mark.parametrize("generations, out", [*((3, (g,)) for g in sorted(M.GUARDS)), *((3, p) for p in PAIRS), (3, ()), (2, ())],
                         ids=lambda v: str(v) if isinstance(v, int) else " ".join(v) or "nothing")
def test_q2b_10_the_two_models_have_the_same_transitions(generations, out):
    of_tlc, of_python = compared(graph(generations, out)), native(generations, out)
    assert not (of_tlc ^ of_python), (min(of_tlc - of_python, default=None), min(of_python - of_tlc, default=None))
    if not out:
        assert len(of_tlc) == {3: 22966, 2: 8767}[generations]


def test_q2b_10_what_is_lacking_changed_or_erased_is_told_and_a_repetition_is_not():
    edges = list(graph(2))
    n = next(n for n, e in enumerate(edges) if e.after.attempts and e.after.rival and e.after != e.before)
    one = edges[n]

    def same(*instead: Edge) -> bool:
        return compared([*edges[:n], *instead, *edges[n + 1:]]) == native(2)
    assert same(one) and same(one, one)
    assert not same()
    assert not same(one._replace(event="observed")) and not same(one._replace(actor="B" if one.actor == "A" else "A"))
    assert not same(one._replace(after=one.before))  # as many as before
    for name in M.State._fields:
        erased = one._replace(after=one.after._replace(**{name: M.State._field_defaults[name]}))
        assert erased == one or not same(erased), name
    assert not same(one._replace(after=one.after._replace(rival=1)))  # it is not True


# --- the steps ------------------------------------------------------------------------------------------------------------

def moves(edges: Iterable[Edge]) -> list[S.Move]:
    """What the journal is asked, without who of the two asks it."""
    return [S.Move(M.projected(e.before), f"R.{e.event}" if e.actor == "R" else e.event, e.why or None,
                   None if e.actor == "R" else e.before.actors["AB".index(e.actor)], M.projected(e.after)) for e in edges]


def steps(change=lambda edges: edges) -> str:
    return S.written({n: moves(change(graph(n))) for n in (2, 3)}, model_sha256=tlc.digest(KERNEL.read_bytes()), tool_sha256=tlc.SHA256)


def test_q2b_11_the_file_has_the_steps_that_tlc_finds():
    kept = S.STEPS.read_bytes()
    assert kept == steps().encode() and len(kept) <= 500_000
    assert [len(json.loads(kept)["steps"][n]) for n in "32"] == [4490, 1834]


def test_q2b_11_the_file_does_not_depend_on_the_order_nor_on_which_actor_came_first():
    def shuffled(edges):
        return random.Random(7).sample(edges, len(edges))

    def swapped(edges):
        def of(s):
            return s._replace(actors=s.actors[::-1])
        return [Edge(of(e.before), {"A": "B", "B": "A"}.get(e.actor, e.actor), e.event, e.why, of(e.after)) for e in edges]
    assert steps(shuffled) == steps() == steps(swapped)
    # What the second one is for: half of the edges, where only one actor did what the other did in the same way.
    first = [e for e in graph(2) if e.actor != "B"]
    assert S.written({2: moves(first)}) == S.written({2: moves(swapped(first))})


# --- the counterexamples, in the real journal -----------------------------------------------------------------------------

class Code(NamedTuple):
    method: str
    text: str  # the guard, as it is written there
    instead: str
    why: str  # the real one refuses it


CODE = {  # receipt has no guard there, because a doubt is recorded as one. Nor are the two pairs done there
    "begin_generation": Code("begin_attempt", "if generation is not None and self._generation(connection, operation_id) != generation:",
                             "if False:", "generation"),
    "begin_attempt": Code("begin_attempt", 'if latest is not None and latest["state"] in ("started", "uncertain"):', "if False:", "attempt"),
    "begin_resource": Code("begin_attempt", 'self._hold(connection, row["resource"], operation_id)', "pass", "resource"),
    "release_generation": Code("release", "or self._generation(connection, operation_id) != generation", "or False", "not said"),
    "release_attempt": Code("release", "or self._begun(connection, operation_id) is not None", "or False", "not said"),
    "reserve_resource": Code("reserve", "self._hold(connection, resource and resource.key)", "pass", "resource"),
    "reopen_resource": Code("reopen", 'self._hold(connection, row["resource"], operation_id)', "pass", "resource"),
    "revision": Code("settle", "self._unchanged(connection, operation_id, revision)", "pass", "revision"),
    "one_call": Code("begin_call", 'and known["unsent"] is None:', "and False:", "known")}
INDEX = {"reserve_resource", "reopen_resource"}  # without the guard, the index of the file refuses it all the same


def unguarded(code: Code) -> type[J.Journal]:
    """The journal with one method compiled again without its guard. A guard whose text is not there exactly once is a
    failure, and not a mutation that nobody made."""
    source = textwrap.dedent(inspect.getsource(inspect.getattr_static(J.Journal, code.method)))
    assert source.count(code.text) == 1, (code.method, source.count(code.text), code.text)
    names = dict(vars(J))
    exec(compile(source.replace(code.text, code.instead), f"<{code.method} without a guard>", "exec"), names)
    return type("Journal", (J.Journal,), {code.method: names[code.method]})


def states(answer: Answer) -> list[M.State]:
    return [state(*(step.state[v] for v in ("op", "gen", "att", "calls", "rival", "who", "bad"))) for step in answer.trace]


def done(kind: type[J.Journal], path: Path, answer: Answer) -> tuple[S.Found, S.Found, str | None]:
    """The sequence, in a new file: what it had before the last step, what it has, and why that step was refused."""
    journal, events = kind(path), way(answer)
    for n, (before, event) in enumerate(zip(states(answer), events), 1):
        what, actor = (event, None) if event[0] == "R" else (event[2:], before.actors["AB".index(event[0])])
        had = S.read(path)
        assert had.projected == M.projected(before), events[:n]
        why = None if what in S.NOT_ASKED else S.does(journal, had, S.asked(what), actor)
        assert n == len(events) or why is None, (events[:n], why)
    return had, S.read(path), why


@pytest.mark.parametrize("guard", CODE)
def test_q2b_13_the_journal_refuses_the_counterexample_of_each_guard_and_does_it_without_it(tmp_path, guard):
    answer = ask(without(guard))
    assert (answer.verdict, answer.broken) == (VIOLATED, TARGET[guard]), answer.why
    had, has, why = done(J.Journal, tmp_path / "with.db", answer)
    assert why == CODE[guard].why and has.rows == had.rows
    had, has, why = done(unguarded(CODE[guard]), tmp_path / "without.db", answer)
    if guard in INDEX:
        assert why == "index" and has.rows == had.rows
        return
    end = states(answer)[-1]
    assert why is None and has.projected == M.projected(end)
    assert not M.INVARIANTS[IDS[TARGET[guard]][1]](end)  # what TLC says is broken there is so


def test_q2b_13_every_guard_that_the_journal_has_is_done():
    assert CODE.keys() == TARGET.keys() - {"receipt"}


# --- the tool -------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", SAMPLES)
def test_q2b_15_tlc_still_says_what_was_recorded(name):
    """What ``test_tlc`` reads without Java is what the tool does answer."""
    question, code, verdict, broken, _ = SAMPLES[name]
    answer = ask(question)
    assert (answer.manifest["exit"], answer.verdict, answer.broken) == (code, verdict, broken), answer.why


def test_q2b_09_every_question_that_was_asked_has_its_own_manifest():
    """It is the last to look, at the files that the job publishes. These two have the names of two samples."""
    for question in (ANSWERED, NOBODY, SAMPLES["progress"][0], SAMPLES["nobody"][0]):
        ask(question)
    assert len({*KEPT.values()}) == len(KEPT)
    for question, path in KEPT.items():
        manifest = json.loads(path.read_text(encoding="utf-8"))
        assert tlc.differs(manifest, question) == [] and manifest["model"] == question.modules[0].name, path.name


def test_q2b_15_with_the_jar_and_no_java_the_gate_fails(tmp_path):
    one = f"{FORMAL}::test_q2b_05_a_domain_that_repeats_an_uncertain_attempt_is_found"
    failed = session(one, path=str(tmp_path), SAWE_REQUIRE_TLC="1", SAWE_TLC_JAR=os.path.abspath(os.environ["SAWE_TLC_JAR"]))
    assert failed.returncode == 1 and "java is not there, or cannot be used" in failed.stdout, failed.stdout[-500:]


if __name__ == "__main__":
    S.STEPS.write_text(steps(), encoding="utf-8")
    print(f"{S.STEPS.name}: {S.STEPS.stat().st_size} bytes")
