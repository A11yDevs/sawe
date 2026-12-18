"""#29, first rules: realization, reference and applicability of ``report_published``, decided by ``sawe_dev.realization``.

The cases of ``test_report_published_baseline`` are run again here by the judge of new contracts, ``effects._judged``,
with the same expected values, written by hand; the table of ``effects._shown``, kept for the contracts bound before,
is only a second control. The public path is the one of ``test_review_receipt``: the publisher and both services are
simulated.
"""
import itertools
import json
import random

import pytest

from acp_fixtures import BASE, H1, H2
from sawe.contracts import CURRENT, HISTORICAL, UNDETERMINED
from sawe.contracts import RULES as KERNEL
from sawe.rules import Conclusions, RuleError
from sawe_dev import effects
from test_clips_attribution import BINDING, LEAF, PILOT, call, rebound, review
from test_report_published_baseline import CASES, H3, LATE, look
from test_review_receipt import COMMITTED, frozen, press, told, written  # noqa: F401 (press is a fixture)

WANTED = {'report': 'technical-review'}


def judged(inputs, judge=effects._judged):
    traces = []
    found, complete, why_not = effects.publications({'id': LEAF, 'with': WANTED}, BINDING, **look(**inputs), judge=judge, traces=traces)
    return found, complete, why_not, traces


@pytest.mark.parametrize('name, inputs, expected, completeness', CASES, ids=[c[0] for c in CASES])
def test_the_rules_come_to_the_values_of_the_baseline(name, inputs, expected, completeness):
    (seen,), complete, why_not, traces = judged(inputs)
    realization, reference, applicability, why, differs = expected
    assert (seen['realization'], seen['reference'], seen['applicability']) == (realization, reference, applicability)
    assert sorted(seen['why']) == sorted(why) and sorted(seen['differs']) == sorted(differs)
    assert (complete, why_not) == completeness and seen['attribution'] == 'confirmed'
    assert seen['basis'] == ([] if why else [seen['ref']])  # what it rests on is itself only when it shows it
    assert [t['rules'] for t in traces] == [{'sawe.witnesses': 1, 'sawe_dev.attribution': 1, 'sawe_dev.realization': 1}]
    assert all(len(t['digest']) == len(t['facts']) == 64 for t in traces)
    assert effects.publications({'id': LEAF, 'with': WANTED}, BINDING, **look(**inputs))[0] == [seen]  # the table, as a control


# More than the baseline: what may be said of one review at once, and of several ----------------

REASONS = {
    'date_not_known': {'artifact': {'snapshot': None}},
    'not_normatively_verified': {'report': {'unverified': True}},
    'edited': {'artifact': {'edited': True}},
    'edition_not_known': {'artifact': {'edited': None}},
    'superseded': {'artifact': {'inadmissible': 'superseded'}},
}


def merged(*changes):
    out = {}
    for change in changes:
        for part, values in change.items():
            out.setdefault(part, {}).update(values)
    return out


@pytest.mark.parametrize('names', [c for n in (2, 3) for c in itertools.combinations(sorted(set(REASONS) - {'edited'}), n)]
                         + [tuple(sorted(set(REASONS) - {'edition_not_known'}))], ids=lambda c: '+'.join(c))
def test_reasons_that_hold_together_are_all_told(names):
    (seen,), *_ = judged(merged(*(REASONS[n] for n in names)))
    assert seen['realization'] is None and sorted(seen['why']) == sorted(names) and seen['basis'] == []


@pytest.mark.parametrize('content, reference, differs', [
    ({'head_sha': H2}, False, ['head']),  # known to differ, the other one not said
    ({'base': {'sha': H3}}, False, ['base']),
    ({'head_sha': H2, 'base': {'sha': H3}}, False, ['base', 'head']),
    ({'head_sha': '', 'base': {'sha': BASE}}, None, []),  # said as nothing is not said
    ({'base': {'sha': BASE}}, None, []),
    ({'head_sha': H1, 'base': {}}, None, [])])
def test_what_a_report_is_about_is_known_to_differ_or_it_is_not_known(content, reference, differs):
    (seen,), *_ = judged({'report': {'content': content}})
    assert (seen['reference'], seen['differs'], seen['realization']) == (reference, differs, True)


@pytest.mark.parametrize('now, applicability', [
    ({'head': H1, 'base': BASE}, CURRENT), ({'head': H2, 'base': BASE}, HISTORICAL), ({'head': H1, 'base': H3}, HISTORICAL),
    ({'head': None, 'base': BASE}, UNDETERMINED), ({'head': H2, 'base': None}, HISTORICAL), ({'head': '', 'base': BASE}, UNDETERMINED),
    ({'head': None, 'base': None}, UNDETERMINED)])
def test_applicability_is_of_the_revisions_of_now(now, applicability):
    (seen,), *_ = judged({'now': now})
    assert seen['applicability'] == applicability and seen['realization'] is True  # what it showed is not taken back


def several(order):
    """Reviews of one attempt in two reports, each with its own evidence, in the order given."""
    artifacts = [{**review(), 'snapshot': LATE, 'edited': False, 'url': None},
                 {**review(number=8, node='PRR_8', version='v8'), 'snapshot': LATE, 'edited': True, 'url': None},
                 {**review(number=9, node='PRR_9', version='v9'), 'snapshot': None, 'edited': None, 'url': None},
                 {**review(number=10, node='PRR_10', version='v10'), 'snapshot': LATE, 'edited': False, 'url': None, 'inadmissible': 'superseded'}]
    reports = [{'report_type': 'technical-review', 'report_id': 'r1', 'content': {'head_sha': H1, 'base': {'sha': BASE}},
                'artifacts': [artifacts[i] for i in order if i < 2]},
               {'report_type': 'technical-review', 'report_id': 'r2', 'content': {'head_sha': H2}, 'unverified': True,
                'artifacts': [artifacts[i] for i in order if i >= 2]}]
    inputs = look()
    inputs['accepted'] = reports if order[0] < 2 else reports[::-1]
    return inputs


def test_each_review_is_judged_by_its_own_evidence_in_any_order():
    rng, seen = random.Random(29), {}
    orders = [list(p) for p in itertools.permutations(range(4))]
    for order in [orders[0], *rng.sample(orders, 8)]:
        traces = []
        found, complete, _ = effects.publications({'id': LEAF, 'with': WANTED}, BINDING, **several(order), judge=effects._judged, traces=traces)
        assert len(traces) == 1 and complete  # one run for all of them
        by = {w['ref']: w for w in found}
        assert by == {w['ref']: w for w in effects.publications({'id': LEAF, 'with': WANTED}, BINDING, **several(order))[0]}
        seen.setdefault('first', by)
        assert by == seen['first']
    by = seen['first']
    assert {ref: (w['realization'], w['reference'], w['attribution'], w['why'], w['differs']) for ref, w in by.items()} == {
        'review:7@v1': (True, True, 'confirmed', [], []),
        'review:8@v8': (None, True, 'consistent', ['edited'], []),
        'review:9@v9': (None, False, 'consistent', ['date_not_known', 'edition_not_known', 'not_normatively_verified'], ['head']),
        'review:10@v10': (None, False, 'consistent', ['not_normatively_verified', 'superseded'], ['head'])}


def test_attribution_and_what_is_shown_stay_apart():
    """A review that is surely the one of the call may show nothing yet; one that shows it may be of nobody in particular."""
    (seen,), *_ = judged({'artifact': {'edited': None}})
    assert (seen['attribution'], seen['realization'], seen['why']) == ('confirmed', None, ['edition_not_known'])
    inputs = look()
    inputs['calls'] = [call(answer={})]
    (other,), _, _ = effects.publications({'id': LEAF, 'with': WANTED}, BINDING, **inputs, judge=effects._judged)
    assert (other['attribution'], other['realization'], other['reference']) == ('consistent', True, True)


def test_no_review_runs_no_rule():
    runs = []
    original = effects.JUDGMENT.conclude
    try:
        effects.JUDGMENT.conclude = lambda *a, **k: runs.append(1) or original(*a, **k)  # type: ignore[method-assign]
        inputs = look()
        inputs['accepted'] = []
        assert effects.publications({'id': LEAF, 'with': WANTED}, BINDING, **inputs, judge=effects._judged)[:2] == ([], True)
    finally:
        del effects.JUDGMENT.conclude
    assert runs == []


@pytest.mark.parametrize('field, value', [('edited', 'yes'), ('edited', 0), ('inadmissible', 3.5), ('snapshot', None)])
def test_a_value_of_no_form_is_no_input_of_the_rules(field, value):
    if field == 'snapshot':  # a date not known is a value, not a failure
        assert judged({'artifact': {field: value}})[0][0]['why'] == ['date_not_known']
        return
    with pytest.raises(RuleError):
        judged({'artifact': {field: value}})


# Through ``track``: what a contract is bound with is what judges it ------------------------------

def test_a_new_contract_runs_the_three_dimensions_in_the_run_of_its_attribution(press, monkeypatch):
    runs = []
    conclude = effects.JUDGMENT.conclude
    monkeypatch.setattr(effects.JUDGMENT, 'conclude', lambda facts, wanted, **kw: runs.append(sorted({n for n, _ in facts})) or conclude(facts, wanted, **kw))
    monkeypatch.setattr(effects, '_shown', lambda *a: pytest.fail('a new contract is not judged by the table'))
    dispatch = press.starts()
    assert press.contract(dispatch)['rules'] == {**PILOT, 'sawe_dev.realization': 1}
    press.publishes(dispatch, written())
    result = press.ends(dispatch)
    assert told(result) == COMMITTED and len(runs) == 1 and len(press.posted) == 1
    assert {'published', 'revisions', 'review', 'receipt'} <= set(runs[0])
    derivation = result['observation']['evaluation']['derivation']['runs']
    assert [r['rules'] for r in derivation] == [{'sawe.witnesses': 1, 'sawe_dev.attribution': 1, 'sawe_dev.realization': 1}, KERNEL.versions]
    assert effects.unsupported(press.contract(dispatch)) is None


def test_a_new_contract_with_no_review_runs_no_rule_of_the_domain(press, monkeypatch):
    monkeypatch.setattr(effects.JUDGMENT, 'conclude', lambda *a, **k: pytest.fail('nothing to judge'))
    dispatch = press.starts()
    result = press.ends(dispatch, 'failed')
    runs = result['observation']['evaluation']['derivation']['runs']
    assert result['observation']['evaluation']['satisfaction'] is not True and [r['rules'] for r in runs] == [KERNEL.versions]


def test_a_contract_bound_with_the_pilot_keeps_its_attribution_and_the_table(press, monkeypatch):
    dispatch = press.starts()
    frozen(press, dispatch, lambda e: rebound(e['contract'], dict(PILOT)))
    assert effects.unsupported(press.contract(dispatch)) is None  # what the publisher asks first
    monkeypatch.setattr(effects.JUDGMENT, 'conclude', lambda *a, **k: pytest.fail('a contract of #26 keeps its own judge'))
    press.publishes(dispatch, written())
    result = press.ends(dispatch)
    assert told(result) == COMMITTED and len(press.posted) == 1
    derivation = result['observation']['evaluation']['derivation']['runs']
    assert [r['rules'] for r in derivation] == [{'sawe.witnesses': 1, 'sawe_dev.attribution': 1}, KERNEL.versions]


@pytest.mark.parametrize('rules', [{'sawe.contracts': 1}, PILOT, None], ids=['before_clips', 'pilot', 'new'])
def test_the_three_judges_come_to_the_same_through_track(press, rules):
    """The same review, under each manifest that is admitted, is judged alike."""
    dispatch = press.starts()
    if rules is not None:
        frozen(press, dispatch, lambda e: rebound(e['contract'], dict(rules)))
    press.publishes(dispatch, written())
    result = press.ends(dispatch)
    (seen,) = result['observation']['evaluation']['requirements'][0]['witnesses']
    assert told(result) == COMMITTED and len(press.posted) == 1
    assert {k: seen.get(k) for k in ('realization', 'reference', 'applicability', 'attribution', 'satisfaction', 'why', 'differs')} == {
        'realization': True, 'reference': True, 'applicability': CURRENT, 'attribution': 'confirmed', 'satisfaction': True,
        'why': None, 'differs': None}
    assert seen['basis'] == [seen['ref']]


@pytest.mark.parametrize('failure', ['two_realizations', 'no_reference', 'no_applicability', 'unknown_applicability', 'error'])
def test_rules_that_give_no_one_answer_settle_nothing_and_track_recovers_without_a_new_post(press, monkeypatch, failure):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    proven = press.track(dispatch)['observation']['evaluation']
    assert proven['satisfaction'] is True
    conclude = effects.JUDGMENT.conclude

    def broken(facts, wanted, **kw):
        if failure == 'error':
            return conclude(facts, wanted, seconds=-1)
        found = dict(conclude(facts, wanted, **kw).found)
        if failure == 'two_realizations':
            found['realization'] = [*found['realization'], *({**f, 'value': None} for f in found['realization'])]
        elif failure == 'no_reference':
            found['about'] = []
        elif failure == 'no_applicability':
            found['applies'] = []
        else:
            found['applies'] = [{**f, 'to': 'later'} for f in found['applies']]
        return Conclusions(found, conclude(facts, wanted, **kw).trace)

    monkeypatch.setattr(effects.JUDGMENT, 'conclude', broken)
    result = press.ends(dispatch)
    evaluation = result['observation']['evaluation']
    assert (result['state'], evaluation['unsupported'], evaluation['satisfaction']) == ('worker_completed', 'rules_failed', None)
    assert evaluation['last']['requirements'] == proven['requirements']  # what was known stays, as history
    assert result['observation']['worker']['status'] == 'ended' and len(press.posted) == 1
    from test_clips_attribution import PR
    refused = press.close(dispatch, code=1, bound=('pr', PR))
    assert 'rules_failed' in refused['message'] and press.operation(dispatch)['state'] == 'worker_completed'
    monkeypatch.undo()
    assert told(press.track(dispatch)) == COMMITTED
    operation = press.operation(dispatch)
    assert len(press.posted) == 1 and len(press.journal.calls(operation['operation_id'])) == 1  # the same receipt, no new POST
