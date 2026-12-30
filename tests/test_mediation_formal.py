"""E3A-18 (SEP-0004): TLC checks ``formal/Mediation.tla``, the model of one request of a role while others act.

It is asked as ``test_kernel_formal.py`` says, by the same variables. Without ``SAWE_REQUIRE_TLC=1`` it is skipped, and nothing is
proven. That the code of ``sawe.mediation`` does what the model says is for ``test_consumers.py``: nothing here runs it."""
from __future__ import annotations

import re

import pytest

from test_kernel_formal import APPROVED, KERNEL, VIOLATED, Question, ask, pytestmark, tlc  # noqa: F401

MODEL = KERNEL.with_name("Mediation.tla")
SAFE = ("TypeOK", "NoUnknown", "NoStale", "NoClosed", "NoPolicy", "NoOutside", "Bounded", "PreparedOnce")
TARGET = {  # guard -> what is broken without it
    "machine": "NoClosed", "policy": "NoPolicy", "revision": "NoStale", "unknown": "NoUnknown", "sensitive": "NoOutside",
    "bound": "Bounded", "rejudge": "NoClosed", "prepared": "PreparedOnce"}
WITNESSES = ("NeverDone", "NeverAgain", "NeverPrepared", "NeverHuman")
GAPS = ("GapPolicy", "GapWorld")  # what may still change between the judgement and the record


def mediation(name: str, *invariants: str, out: str = "", spec: str = "Spec", modules=(MODEL,)) -> Question:
    return Question(f"mediation {name}", modules, (("MaxRevision", "5"), ("Out", f'{{"{out}"}}' if out else "{}")), invariants, spec=spec)


def without(guard: str) -> Question:
    return mediation(f"without {guard}", TARGET[guard], out=guard)


@pytest.fixture(scope="session")
def odd(tmp_path_factory) -> Question:
    """A step that leaves a state that there is not: what breaks TypeOK."""
    module = tmp_path_factory.mktemp("odd") / "OddRequest.tla"
    module.write_text('---- MODULE OddRequest ----\nEXTENDS Mediation\nOddly == pc = "idle" /\\ pc\' = "lost" /\\ UNCHANGED '
                      "<<op, rev, readable, policy, world, action, seen, changed, prep, bad>>\nOdd == Init /\\ [][Oddly]_vars\n====\n")
    return mediation("of no sort", "TypeOK", spec="Odd", modules=(module, MODEL))


def test_e3a_18_every_guard_and_every_property_of_the_model_is_asked_about():
    text = MODEL.read_text(encoding="utf-8")
    assert {*re.findall(r'"(\w+)"', re.search(r"^Guards == \{([^}]*)\}", text, re.M)[1])} == TARGET.keys()
    after = text[text.index("\nTypeOK =="):]
    assert [*re.findall(r"^(\w+) ==", after, re.M)] == [*SAFE, *WITNESSES, *GAPS]


def test_e3a_18_the_model_keeps_its_properties_and_each_one_is_broken_by_some_guard_taken_out(odd):
    whole = mediation("whole", *SAFE)
    answer = ask(whole)
    assert answer.verdict == APPROVED, answer.why or (answer.broken, answer.trace)
    assert tlc.unproven(answer, whole, [ask(q) for q in (odd, *map(without, TARGET))]) == []
    assert (answer.counts["distinct"], answer.counts["queue"]) == (25780, 0)


@pytest.mark.parametrize("guard", TARGET)
def test_e3a_18_without_a_guard_its_property_is_broken(guard):
    answer = ask(without(guard))
    assert (answer.verdict, answer.broken) == (VIOLATED, TARGET[guard]), answer.why


@pytest.mark.parametrize("name", WITNESSES)
def test_e3a_18_what_the_properties_are_about_does_happen(name):
    answer = ask(mediation(f"witness {name}", name))
    assert (answer.verdict, answer.broken) == (VIOLATED, name), answer.why


@pytest.mark.parametrize("name", GAPS)
def test_e3a_18_what_is_not_under_the_revision_may_change_after_the_judgement(name):
    """Declared, and not closed (specification, 6.5). In the counterexample all was judged well, on the revision it is recorded on."""
    answer = ask(mediation(f"gap {name}", name))
    assert (answer.verdict, answer.broken) == (VIOLATED, name), answer.why
    assert answer.trace[-1].state["bad"] == {name}
