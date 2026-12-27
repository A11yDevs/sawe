"""Q3B-01 to Q3B-03 (SEP-0003): what the example of the documents says of an export, judged by tables of its own domain. The
mechanism is the one that the kernel and software use.

The tables are written from ``EFFECTS`` of the example and from what C22 and PR18-01 ask in ``test_documents``, and not from
``documents.clp``: a table that repeats the rules only says that they are the rules. What is judged is the real ``look``, from
what was already read. How the folder is read is for ``test_documents``."""
from __future__ import annotations

import itertools

import pytest

from sawe.contracts import WITNESSES
from sawe.qualification import APPROVED, VIOLATED, Table, compare
from sawe.rules import Module, Rules
from test_documents import SOURCE, demo

ME = "att_mine"
# PR18-01: who made it is shown by the receipt of its own write, of these very bytes. The name in the artifact only associates it.
MADE = Table({"execution": ("logged", "not known"), "producer": ("mine", "other", "unsaid"),
              "receipt": ("of it", "of other bytes", "of another hand", "of another artifact", "none")}, [
    {"id": "P1", "when": {"execution": ["logged"], "producer": ["mine"], "receipt": ["of it"]}, "is": "confirmed"},
    {"id": "P2", "when": {"execution": ["logged"], "producer": ["mine"]}, "is": "associated"},
    {"id": "P3", "when": {}, "is": "none"}], first=True)
# ``written`` asks for a whole artifact, and ``faithful`` also for the text of the structure that it was made from. Next to
# another structure, or to none, nobody knows what that one said.
TEXT = ("equal", "another", "no structure", "another structure")
DONE = Table({"effect": ("written", "faithful"), "whole": (True, False), "text": TEXT}, [
    {"id": "D1", "when": {"whole": [False]}, "is": False},
    {"id": "D2", "when": {"whole": [True], "effect": ["written"]}, "is": True},
    {"id": "D3", "when": {"whole": [True], "effect": ["faithful"], "text": ["equal"]}, "is": True},
    {"id": "D4", "when": {"whole": [True], "effect": ["faithful"], "text": ["another"]}, "is": False},
    {"id": "D5", "when": {"whole": [True], "effect": ["faithful"], "text": ["no structure", "another structure"]},
     "is": None}])
# It is of the revisions that were asked for: one that differs is enough to say no, and one that nobody knows, not to say yes.
SAID = ("same", "other", "not known when asked")
OF = Table({"source": SAID, "structure": SAID}, [
    {"id": "V1", "when": {"source": ["other"]}, "is": False},
    {"id": "V2", "when": {"structure": ["other"]}, "is": False},
    {"id": "V3", "when": {"source": ["same"], "structure": ["same"]}, "is": True},
    {"id": "V4", "when": {}, "is": None}], first=True)
# Next to the revisions that there are now, both of them. It is asked apart: what was shown of the ones asked for is not taken back.
NOW = ("same", "other", "not known now")
STILL = Table({"source": NOW, "structure": NOW}, [
    {"id": "N1", "when": {"source": ["other"]}, "is": "historical"},
    {"id": "N2", "when": {"structure": ["other"]}, "is": "historical"},
    {"id": "N3", "when": {"source": ["same"], "structure": ["same"]}, "is": "current"},
    {"id": "N4", "when": {}, "is": "unknown"}], first=True)
# The structure that there is now is also the one that the text is compared to: a case of DONE already says which it is.
STRUCTURE = {"equal": "same", "another": "same", "no structure": "not known now", "another structure": "other"}
# (whether all was looked at, why there is nothing, how many were found). What cannot be read is not said to be missing.
LOOKED = Table({"there": ("yes", "no", "unreadable")}, [
    {"id": "L1", "when": {"there": ["yes"]}, "is": (True, None, 1)},
    {"id": "L2", "when": {"there": ["no"]}, "is": (True, "export_missing", 0)},
    {"id": "L3", "when": {"there": ["unreadable"]}, "is": (False, "export_unreadable", 0)}])
TABLES = {"MADE": (MADE, 30), "DONE": (DONE, 16), "OF": (OF, 9), "STILL": (STILL, 9), "LOOKED": (LOOKED, 3)}

PRODUCER = {"mine": {"producer": ME}, "other": {"producer": "att_other"}, "unsaid": {}}
RECEIPT = {"of it": ("export", ME, "r1"), "of other bytes": ("export", ME, "r2"), "of another hand": ("export", "att_other", "r1"),
           "of another artifact": ("structure", ME, "r1")}


def look(folder, made, done, of, *, there="yes", unsaid=(), source="same"):
    """What the real ``look`` answers of the facts that a case says. The export is of source s1 and of structure t1, with the
    bytes r1. ``unsaid``: which of the two it does not say. ``source``: the one that there is now, next to s1."""
    made_from = {"source": "s1", "structure": "t1"}
    export = {**PRODUCER[made["producer"]], "of": {k: v for k, v in made_from.items() if k not in unsaid},
              "text": "hello", "sha256": demo._digest("hello") if done["whole"] else "0"}
    structure = {"blocks": [{"type": "text", "text": "bye" if done["text"] == "another" else "hello"}]}
    revision = {"same": "t1", "other": "t9", "not known now": None}[STRUCTURE[done["text"]]]
    now = {"source": {"same": "s1", "other": "s9", "not known now": None}[source], "structure": revision}
    log = {"execution": ME} if made["execution"] == "logged" else {}
    if made["receipt"] != "none":
        log["wrote"] = demo._receipt(*RECEIPT[made["receipt"]])
    asked = {k: {"same": v, "other": "z", "not known when asked": None}[of[k]] for k, v in made_from.items()}
    leaf = {"id": "l", "effect": done["effect"], "with": {"artifact": "export"}}
    return demo.look(folder, {"snapshot": asked, "target": "d"}, leaf, log, seen=(now, {
        "export": {"yes": (True, export, "r1"), "no": (False, {}, None), "unreadable": (None, {}, None)}[there],
        "structure": (True, structure, revision) if revision else (False, {}, None)}))


FIRST = next(MADE.combinations()), next(DONE.combinations()), next(OF.combinations())  # with nothing against it


def judged(folder, cases):
    """The tables next to what the example concludes of each case, with the source that there is now being the one of the export."""
    def expected(made, done, of):
        still = STILL.row({"source": "same", "structure": STRUCTURE[done["text"]]})
        return MADE.row(made)["is"], DONE.row(done)["is"], OF.row(of)["is"], still["is"]

    def observed(*case):
        return [tuple(w[k] for k in ("attribution", "realization", "reference", "applicability")) for w in look(folder, *case)[0]]
    cases = list(cases)
    return compare([(c, expected(*c)) for c in cases], [(c, answer) for c in cases for answer in observed(*c)])


@pytest.mark.parametrize("name", TABLES)
def test_q3b_01_every_combination_is_of_one_row(name):
    table, total = TABLES[name]
    found = table.check()
    assert (found.status, found.counts["combinations"]) == (APPROVED, total), found.violations


def test_q3b_02_the_example_concludes_what_its_tables_say(tmp_path):
    found = judged(tmp_path, itertools.product(MADE.combinations(), DONE.combinations(), OF.combinations()))
    assert (found.status, found.counts["cases"]) == (APPROVED, 4320), found.violations[:3]


def test_q3b_02_what_changed_since_is_told_apart_from_what_was_asked(tmp_path):
    """Each of the two revisions that there are now, next to each of the two that were asked for."""
    made, done, _ = FIRST
    text = {now: next(t for t in TEXT if STRUCTURE[t] == now) for now in NOW}

    def observed(of, now):
        found, *_ = look(tmp_path, made, {**done, "text": text[now["structure"]]}, of, source=now["source"])
        return [(w["reference"], w["applicability"]) for w in found]
    cases = list(itertools.product(OF.combinations(), STILL.combinations()))
    found = compare([((of, now), (OF.row(of)["is"], STILL.row(now)["is"])) for of, now in cases],
                    [((of, now), answer) for of, now in cases for answer in observed(of, now)])
    assert (found.status, found.counts["cases"]) == (APPROVED, 81), found.violations[:3]


def looked(folder, there):
    found, complete, why = look(folder, *FIRST, there=there)
    return complete, why, len(found)


def test_q3b_02_what_could_not_be_read_is_not_said_to_be_missing(tmp_path):
    cases = list(LOOKED.combinations())
    found = compare([(c, LOOKED.row(c)["is"]) for c in cases], [(c, looked(tmp_path, c["there"])) for c in cases])
    assert found.status == APPROVED, found.violations
    # Nor is it in a folder that is not there: nobody looked in it.
    assert looked(tmp_path / "nowhere", "no") == LOOKED.row({"there": "unreadable"})["is"]


@pytest.mark.parametrize("effect", ["written", "faithful"])
@pytest.mark.parametrize("unsaid", ["source", "structure"])
def test_q3b_03_an_export_that_does_not_say_what_it_is_of_is_not_said_to_be_of_another(tmp_path, unsaid, effect):
    made, done, of = FIRST
    [witness], *_ = look(tmp_path, made, {**done, "effect": effect}, of, unsaid=[unsaid])
    assert (witness["reference"], witness["applicability"]) == (None, "unknown")


@pytest.mark.parametrize("old, new, wrong", [
    # Any receipt is of this content, whoever wrote it: what only names the execution is confirmed.
    ('(strength "associated")', '(strength "confirmed")', {("P2", "attribution")}),
    # What nobody could compare is equal.
    ('(value ?equal)\n', '(value (if (eq ?equal nil) then TRUE else ?equal))\n', {("D5", "realization")})],
    ids=["associated as confirmed", "unknown as equal"])
def test_q3b_02_a_rule_that_says_something_else_is_found(tmp_path, monkeypatch, old, new, wrong):
    rules = (SOURCE / "rules/documents.clp").read_text(encoding="utf-8")
    assert rules.count(old) == 1
    changed = tmp_path / "documents.clp"
    changed.write_text(rules.replace(old, new), encoding="utf-8")
    monkeypatch.setattr(demo, "RULES", Rules(WITNESSES, Module("documents.effects", 2, changed)))
    made, done, of = FIRST  # one table at a time is enough here
    every = [(case, done, of) for case in MADE.combinations()] + [(made, case, of) for case in DONE.combinations() if case != done]
    found = judged(tmp_path, every)
    seen = set()
    for violation in found.violations:
        made, done, _ = violation["case"]
        [answer] = violation["observed"]
        rows = MADE.row(made)["id"], DONE.row(done)["id"]
        answers = zip(rows, ("attribution", "realization"), violation["expected"], answer)
        seen |= {(row, what) for row, what, due, got in answers if due != got}
    assert found.status == VIOLATED and seen == wrong
