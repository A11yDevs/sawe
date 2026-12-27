"""Q3-A (SEP-0003): the tables V/Q, M and G next to what is real, by ``compare``; and a cut of the F03, the judgement of one
published review, next to two tables that are written from its contract and not from its rules."""
from __future__ import annotations

import itertools

import pytest

import decision_tables as D
from acp_fixtures import BASE, H1, H2, H3
from sawe import guided, planning_binding, planning_ir
from sawe.contracts import CURRENT, HISTORICAL, UNDETERMINED
from sawe.qualification import APPROVED, VIOLATED, Table, compare
from sawe.rules import Module, Rules
from sawe_dev import effects
from sawe_dev.effect_verification import reviews
from test_binding_chain import OBSERVABLE, _facts
from test_clips_attribution import BINDING, LEAF, review
from test_guided_step import _table_answer
from test_report_published_baseline import LATE, look


# --- Q3A-08: V/Q, M and G -------------------------------------------------------------------------------------------------

def judged_actions(rules, together):
    """V and Q: all that is concluded, as many times as it is. A case is the run, by its place, and the action, by its own: what
    a run says of an action that it was not given is of nobody."""
    cases = list(D.VQ.combinations())
    due, told = {"binding": [], "observability": []}, {"binding": [], "observability": []}
    for run, batch in enumerate([cases] if together else [[case] for case in cases]):
        given = {fact["name"]: case for (_, fact), case in zip(_facts(batch), batch)}
        for name, case in given.items():
            row = D.VQ.row(case)["says"]
            due["binding"].append(([run, name, case], [row["row"], row["status"]]))
            due["observability"].append(([run, name, case], [row["observable_row"], OBSERVABLE[row["observable"]]]))
        found = rules.conclude(_facts(batch), tuple(told))
        for template, value in (("binding", "status"), ("observability", "observable")):
            told[template] += [([run, said["action"], given.get(said["action"])], [said["row"], said[value]]) for said in found[template]]
    return {template: compare(due[template], told[template]) for template in due}


@pytest.mark.parametrize("together", [False, True])
def test_q3a_08_an_action_is_bound_and_observed_as_v_and_q_say(together):
    for found in judged_actions(planning_binding.RULES, together).values():
        assert (found.status, found.counts["cases"]) == (APPROVED, 216), found.violations[:3]


V08 = '(assert (binding (action ?a) (row "V08") (status "bound")))'


@pytest.mark.parametrize("new, kinds", [
    (V08.replace("V08", "V09"), {"different"}), (V08 + " " + V08.replace("V08", "V01"), {"repeated"}),
    (V08 + ' (assert (binding (action "ghost") (row "V08") (status "bound")))', {"stranger"}), ("", {"missing"}),
    (V08.replace("?a", '"a000"'), {"missing", "repeated"})],
    ids=["another row", "said twice", "of no action", "not said", "of another action"])
def test_q3a_08_a_rule_that_says_something_else_of_an_action_is_found(tmp_path, new, kinds):
    module = planning_binding.MODULE
    text, file = module.file.read_text(encoding="utf-8"), tmp_path / "changed.clp"
    assert text.count(V08) == 1
    file.write_text(text.replace(V08, new), encoding="utf-8")
    found = judged_actions(Rules(Module(module.name, module.version, file)), together=True)
    assert found["observability"].status == APPROVED
    assert found["binding"].status == VIOLATED and {v["kind"] for v in found["binding"].violations} == kinds


def test_q3a_08_a_verification_is_its_row_of_table_m():
    found = compare([(case, [(row := D.M.row(case))["id"], row["status"], row["code"]]) for case in D.M.combinations()],
                    [(case, list(planning_ir.row_of(case))) for case in D.M.combinations()])
    assert (found.status, found.counts["cases"]) == (APPROVED, 36), found.violations[:3]


def test_q3a_08_a_guided_step_is_decided_as_table_g_says():
    def real(case):
        answer, confirm, digest = _table_answer(case)
        return guided.decide(answer, confirm=confirm, proposal_digest=digest)
    found = compare([(case, D.G.row(case)["says"]["decided"]) for case in D.G.combinations()],
                    [(case, real(case)) for case in D.G.combinations()])
    assert (found.status, found.counts["cases"]) == (APPROVED, 1296), found.violations[:3]


# --- Q3A-09: the judgement of one published review ------------------------------------------------------------------------

# Realization: whether the review shows the report as it is asked for. What may keep it from showing it leaves it not known, and
# never makes it false: only a review that was all read, and has none of that, shows it.
REALIZED = Table({"date": ["known", "unknown"], "edited": [False, True, None], "verified": [True, False], "refused": [False, True]}, [
    {"id": "R1", "when": {"date": ["known"], "edited": [False], "verified": [True], "refused": [False]}, "is": True},
    {"id": "R2", "when": {"date": ["unknown"]}, "is": None}, {"id": "R3", "when": {"edited": [True, None]}, "is": None},
    {"id": "R4", "when": {"verified": [False]}, "is": None}, {"id": "R5", "when": {"refused": [True]}, "is": None}], first=True)
# Two revisions next to the two of the contract. One that is another is enough to say no, even if the other is not known.
SAME, OTHER, UNSAID = "same", "other", "unsaid"
ABOUT = Table({"head": [SAME, OTHER, UNSAID], "base": [SAME, OTHER, UNSAID]}, [
    {"id": "A1", "when": {"head": [OTHER]}, "is": False}, {"id": "A2", "when": {"head": [SAME, UNSAID], "base": [OTHER]}, "is": False},
    {"id": "A3", "when": {"head": [UNSAID], "base": [SAME, UNSAID]}, "is": None},
    {"id": "A4", "when": {"head": [SAME], "base": [UNSAID]}, "is": None}, {"id": "A5", "when": {"head": [SAME], "base": [SAME]}, "is": True}])
STATE = {True: CURRENT, False: HISTORICAL, None: UNDETERMINED}  # the revisions of the contract, next to those of now


def seen(shown, now):
    """Each review of ``shown``, (how it is, which revisions it is about), all of them candidates of one evaluation, when the PR is
    at the revisions of ``now``: (case, [realization, reference, applicability]). Each one is told by its number."""
    head, base = {SAME: H1, OTHER: H2}, {SAME: BASE, OTHER: H3}
    given, reports = {}, []
    for number, (how, about) in enumerate(shown, 7):  # 7 is the one that the receipt names
        given[number] = [how, about, now]
        artifact = review(number=number, node=f"PRR_{number}", url=None, edited=how["edited"],
                          snapshot=LATE if how["date"] == "known" else None, **({"inadmissible": "superseded"} if how["refused"] else {}))
        content = {**({"head_sha": head[about["head"]]} if about["head"] != UNSAID else {}),
                   **({"base": {"sha": base[about["base"]]}} if about["base"] != UNSAID else {})}
        reports.append({"report_type": "technical-review", "report_id": f"r{number}", "content": content, "artifacts": [artifact],
                        **({} if how["verified"] else {"unverified": True})})
    read = {**look(now={"head": head.get(now["head"]), "base": base.get(now["base"])}), "accepted": reports}
    found, complete, _ = effects.publications({"id": LEAF, "with": {"report": "technical-review"}}, BINDING, judge=reviews._judged,
                                              traces=[], **read)
    assert complete
    return [(given[said["evidence"]["number"]], [said["realization"], said["reference"], said["applicability"]]) for said in found]


def test_q3a_09_the_judgement_of_a_review_is_the_one_of_its_tables():
    assert REALIZED.check().status == ABOUT.check().status == APPROVED
    shown = list(itertools.product(REALIZED.combinations(), ABOUT.combinations()))
    found = compare([([how, about, now], [REALIZED.row(how)["is"], ABOUT.row(about)["is"], STATE[ABOUT.row(now)["is"]]])
                     for now in ABOUT.combinations() for how, about in shown],
                    [answer for now in ABOUT.combinations() for answer in seen(shown, now)])
    assert (found.status, found.counts["cases"]) == (APPROVED, 1944), found.violations[:3]
