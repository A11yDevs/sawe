"""F03, first pilot of the adoption plan: the attribution of a technical review, decided by ``sawe_dev.attribution``.

The table of ``_receipt`` is kept for the contracts bound before the module, and the module decides for those bound with
it. New contracts are bound with it and with ``sawe_dev.realization`` (#29), in one run: ``effects.JUDGMENT``. Both are
given the same inputs here, and the public path is the one of ``test_review_receipt``: the publisher and both services
are simulated.
"""
import itertools
import json
import random

import pytest

from acp_fixtures import BASE, H1, H2, PR, REPO
from sawe.contracts import RULES as KERNEL
from sawe.contracts import digest
from sawe.rules import Conclusions, RuleError
from sawe_dev import effects
from sawe_dev.effect_verification import reviews  # where the module-level names are looked up
from test_review_receipt import COMMITTED, frozen, leaf, press, told, written

LEAF = 'report_published@0'
BINDING = {'repository': REPO, 'pr': PR, 'snapshot': {'head': H1, 'base': BASE}, 'execution': 'orca:ctx_1', 'target': f'{REPO}#{PR}'}
OLD = {'sawe.contracts': 1}
PILOT = {**KERNEL.versions, 'sawe.witnesses': 1, 'sawe_dev.attribution': 1}  # the contracts bound with #26


def call(**change):
    """The one call of an operation whose receipt names review 7, as the publisher records it, with ``change``."""
    intent = {'publisher': 'github-review@1', 'head': H1, 'base': BASE, 'version': 'v1', 'report': 'r1', **change.pop('intent', {})}
    if change.get('answer') in (None, {}) and 'answer' in change:  # no answer, or one that says nothing
        return {'call_id': 'c1', 'execution': 'orca:ctx_1', 'effect': LEAF, 'intent': intent, **change}
    answer = {'publisher': 'github-review@1', 'commit': H1, 'publication': {
        'repository': REPO, 'pr': PR, 'kind': 'review', 'number': 7, 'node': 'PRR_7', **change.pop('said', {})}, **change.pop('answer', {})}
    return {'call_id': 'c1', 'execution': 'orca:ctx_1', 'effect': LEAF, 'intent': intent, 'answer': answer, **change}


def review(**change):
    return {'kind': 'review', 'number': 7, 'node': 'PRR_7', 'commit': H1, 'version': 'v1', **change}


# What of a call or of its review disagrees, each one alone, and the reason the table gives it.
DEVIATIONS = {
    'located': ({}, {}, (None, 'receipt_submission_unknown'), 'receipt_submission_unknown'),
    'node': ({}, {'node': 'PRR_8'}, None, 'another_node'),
    'publisher': ({'answer': {'publisher': 'other@1'}}, {}, None, 'another_publisher'),
    'snapshot': ({'intent': {'base': H2}}, {}, None, 'another_snapshot'),
    'receipt_commit': ({'answer': {'commit': H2}}, {}, None, 'another_commit'),
    'review_commit': ({}, {'commit': H2}, None, 'another_commit'),
    'text': ({}, {'version': 'v2'}, None, 'another_text'),
    'report': ({'intent': {'report': 'r2'}}, {}, None, 'another_report'),
    'conflict': ({'answer': {'conflict': ['text']}}, {}, None, 'receipt_in_conflict'),
}


def combined(names):
    change, seen, located, why = {}, {}, ({'number': 7, 'node': 'PRR_7'}, None), set()
    for name in names:
        c, r, place, reason = DEVIATIONS[name]
        for part, values in c.items():
            change.setdefault(part, {}).update(values)
        seen.update(r)
        located, why = place or located, why | {reason}
    if located[0] is None:  # with no review found, there is no node of it to compare
        why -= {'another_node'}
    return change, seen, located, why


def both(one, artifacts, located, report='r1'):
    candidates = [(f'k{n}', artifact, report) for n, artifact in enumerate(artifacts)]
    traces = []
    new = effects._attributed(one, BINDING, LEAF, candidates, located, traces)
    # A witness keeps its reasons as a set: the table gave them in its own order.
    before = {k: (strength, sorted(why)) for k, (strength, why) in effects._before(one, BINDING, LEAF, candidates, located, []).items()}
    return before, new, traces


CASES = [(), *((name,) for name in DEVIATIONS), *itertools.combinations(DEVIATIONS, 2), tuple(DEVIATIONS)]


@pytest.mark.parametrize('names', CASES, ids=lambda names: '+'.join(names) or 'agrees')
def test_parity_every_reason_alone_in_pairs_and_all_at_once(names):
    change, seen, located, why = combined(names)
    before, new, traces = both(call(**change), [review(**seen)], located)
    assert new == before
    assert new['k0'] == (('associated', sorted(why)) if why else ('confirmed', []))  # the oracle, from the inputs
    assert traces and traces[0]['rules'] == {'sawe.witnesses': 1, 'sawe_dev.attribution': 1}


OPTIONAL = {  # (call change, review change, located, expected)
    'review_without_node': ({}, {'node': None}, ({'number': 7, 'node': 'PRR_7'}, None), ('confirmed', [])),
    'located_without_node': ({}, {}, ({'number': 7, 'node': None}, None), ('confirmed', [])),
    'receipt_without_commit': ({'answer': {'commit': None}}, {}, None, ('confirmed', [])),
    'review_without_commit': ({}, {'commit': None}, None, ('confirmed', [])),
    'no_answer': ({'answer': None}, {}, (None, 'call_unresolved'), ('consistent', [])),
    'empty_answer': ({'answer': {}}, {}, (None, 'call_unresolved'), ('consistent', [])),
    'review_without_number': ({}, {'number': None}, None, ('consistent', [])),
    'another_number': ({'said': {'number': 8}}, {}, (None, 'receipt_not_observed'), ('consistent', [])),
    'another_kind': ({'said': {'kind': 'issue_comment'}}, {}, (None, 'receipt_of_another_target'), ('consistent', [])),
    'publisher_unsaid_on_both': ({'answer': {'publisher': None}, 'intent': {'publisher': None}}, {}, None, ('confirmed', [])),
    'publisher_unsaid_by_answer': ({'answer': {'publisher': None}}, {}, None, ('associated', ['another_publisher'])),
    'version_unknown_on_both': ({'intent': {'version': None}}, {'version': None}, None, ('confirmed', [])),
    'intent_without_head': ({'intent': {'head': None}}, {}, None, ('associated', ['another_commit', 'another_snapshot'])),
}


@pytest.mark.parametrize('name', list(OPTIONAL))
def test_parity_optional_fields_keep_their_meaning(name):
    change, seen, located, expected = OPTIONAL[name]
    one = call(**change)
    before, new, _ = both(one, [review(**seen)], located or ({'number': 7, 'node': 'PRR_7'}, None))
    assert new == before == {'k0': expected}


def test_each_candidate_is_judged_by_its_own_evidence_in_any_order():
    artifacts = [review(), review(version='v2'), review(number=8, node='PRR_8'), review(node='PRR_9'), review(commit=H2, version='v3')]
    located = ({'number': 7, 'node': 'PRR_7'}, None)
    alone = {n: both(call(), [a], located)[1]['k0'] for n, a in enumerate(artifacts)}
    assert alone == {0: ('confirmed', []), 1: ('associated', ['another_text']), 2: ('consistent', []),
                     3: ('associated', ['another_node']), 4: ('associated', ['another_commit', 'another_text'])}
    for order in itertools.islice(itertools.permutations(range(len(artifacts))), 0, None, 7):
        candidates = [(f'c{n}', artifacts[n], 'r1') for n in order]
        traces = []
        together = effects._attributed(call(), BINDING, LEAF, candidates, located, traces)
        assert {int(k[1:]): v for k, v in together.items()} == alone
        assert len(traces) == 1  # one run for all of them


def test_permuting_the_facts_of_the_public_path_keeps_the_witnesses(press, monkeypatch):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    first = press.track(dispatch)['observation']['evaluation']
    shuffled = random.Random(20).sample
    conclude = effects.ATTRIBUTION.conclude
    monkeypatch.setattr(effects.ATTRIBUTION, 'conclude', lambda facts, wanted, **kw: conclude(shuffled(list(facts), len(list(facts))), wanted, **kw))
    again = press.track(dispatch)['observation']['evaluation']
    assert again['requirements'] == first['requirements'] and again['satisfaction'] is first['satisfaction'] is True


def look(artifact, *, edited=False):
    report = {'report_type': 'technical-review', 'report_id': 'r1', 'content': {'head_sha': H1, 'base': {'sha': BASE}},
              'artifacts': [{**artifact, 'snapshot': '2999-01-01T00:00:00Z', 'edited': edited, 'url': None}]}
    observed = [{'number': 7, 'node': 'PRR_7', 'state': 'COMMENTED', 'at': '2999-01-01T00:00:00Z', 'version': 'v1'}]
    return {'calls': [call()], 'accepted': [report], 'rejected': [], 'unread': {}, 'gaps': [], 'now': {'head': H1, 'base': BASE},
            'observed': observed, 'started': 0.0}


@pytest.mark.parametrize('attribute', [effects._before, effects._attributed], ids=['before', 'module'])
def test_attribution_and_realization_stay_apart(attribute):
    """An edition leaves what the review shows unknown, and says nothing of who published it."""
    leaf_ = {'id': LEAF, 'with': {'report': 'technical-review'}}
    (seen,), complete, _ = effects.publications(leaf_, BINDING, **look(review(), edited=True), attribute=attribute)
    assert (seen['attribution'], seen['realization'], seen['why']) == ('confirmed', None, ['edited']) and complete
    (seen,), _, _ = effects.publications(leaf_, BINDING, **look(review(version='v2')), attribute=attribute)
    assert (seen['attribution'], seen['realization'], seen['why']) == ('associated', True, ['another_text'])


# Which judge a contract has ----------------------------------------------------------------------

def rebound(contract, rules):
    contract['rules'] = rules
    contract.pop('digest')
    contract['digest'] = digest(contract)


def test_a_new_contract_is_bound_with_the_module_and_track_runs_it(press, monkeypatch):
    runs = []
    conclude = effects.JUDGMENT.conclude
    monkeypatch.setattr(effects.JUDGMENT, 'conclude', lambda facts, wanted, **kw: runs.append(1) or conclude(facts, wanted, **kw))
    monkeypatch.setattr(effects.ATTRIBUTION, 'conclude', lambda *a, **k: pytest.fail('a new contract is judged by the rules of now'))
    dispatch = press.starts()
    assert press.contract(dispatch)['rules'] == {**PILOT, 'sawe_dev.realization': 1}
    press.publishes(dispatch, written())
    assert runs == []  # registering and publishing judge nothing
    result = press.ends(dispatch)
    assert told(result) == COMMITTED and runs == [1]  # one run for the whole contract, each time it is judged
    used = [run['rules'] for run in result['observation']['evaluation']['derivation']['runs']]
    assert {'sawe.witnesses': 1, 'sawe_dev.attribution': 1, 'sawe_dev.realization': 1} in used and KERNEL.versions in used
    assert len(press.posted) == 1


def test_a_contract_bound_before_keeps_its_judge_and_comes_to_the_same(press, monkeypatch):
    dispatch = press.starts()
    frozen(press, dispatch, lambda e: rebound(e['contract'], dict(OLD)))
    assert effects.unsupported(press.contract(dispatch)) is None
    monkeypatch.setattr(effects.ATTRIBUTION, 'conclude', lambda *a, **k: pytest.fail('an old contract is judged by its own table'))
    monkeypatch.setattr(effects.JUDGMENT, 'conclude', lambda *a, **k: pytest.fail('an old contract is judged by its own table'))
    press.publishes(dispatch, written())
    result = press.ends(dispatch)
    assert told(result) == COMMITTED and len(press.posted) == 1
    assert [run['rules'] for run in result['observation']['evaluation']['derivation']['runs']] == [KERNEL.versions]


@pytest.mark.parametrize('rules, why', [
    ({**KERNEL.versions, 'sawe.witnesses': 1, 'sawe_dev.attribution': 2}, 'rules_not_supported'),
    ({**KERNEL.versions, 'sawe.witnesses': 2, 'sawe_dev.attribution': 1}, 'rules_not_supported'),
    ({**KERNEL.versions, 'sawe_dev.attribution': 1}, 'rules_not_supported'),
    ({**PILOT, 'sawe_dev.realization': 2}, 'rules_not_supported'),
    ({**KERNEL.versions, 'sawe.witnesses': 1, 'sawe_dev.realization': 1}, 'rules_not_supported'),
    ({'sawe.contracts': 2}, 'rules_not_supported'),
    ({'sawe.contracts': 1, 'sawe_dev.attribution': [1]}, 'rules_not_supported'),
    (None, 'contract_altered')])
def test_a_contract_of_other_rules_or_altered_is_judged_by_none(press, rules, why):
    dispatch = press.starts()
    if rules is None:  # changed without its digest
        frozen(press, dispatch, lambda e: e['contract'].update(rules=dict(OLD)))
    else:
        frozen(press, dispatch, lambda e: rebound(e['contract'], rules))
    assert effects.unsupported(press.contract(dispatch)) == why  # what the runtime and the publisher ask first
    refused = press.publishes(dispatch, written())
    assert refused['status'] == 'denied' and len(press.posted) == 0
    result = press.ends(dispatch, 'failed')
    assert (result['state'], result['observation']['evaluation']['unsupported']) == ('worker_completed', why)


@pytest.mark.parametrize('failure', ['error', 'limit', 'two_strengths', 'no_strength', 'unknown_value'])
def test_rules_that_conclude_nothing_settle_nothing_and_keep_the_history(press, monkeypatch, failure):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    proven = press.track(dispatch)['observation']['evaluation']
    assert proven['satisfaction'] is True
    conclude = effects.JUDGMENT.conclude

    def broken(facts, wanted, **kw):
        if failure in ('error', 'limit'):
            return conclude(facts, wanted, **({'limit': 1} if failure == 'limit' else {'seconds': -1}))
        found = conclude(facts, wanted, **kw)
        candidates = list(found['candidate'])
        if failure == 'two_strengths':
            candidates += [{**c, 'strength': 'consistent' if c['strength'] != 'consistent' else 'confirmed'} for c in candidates]
        elif failure == 'no_strength':
            candidates = []
        else:
            candidates = [{**c, 'strength': 'sure'} for c in candidates]
        return Conclusions({**found.found, 'candidate': candidates}, found.trace)

    monkeypatch.setattr(effects.JUDGMENT, 'conclude', broken)
    result = press.ends(dispatch)
    evaluation = result['observation']['evaluation']
    assert (result['state'], evaluation['unsupported'], evaluation['satisfaction']) == ('worker_completed', 'rules_failed', None)
    assert evaluation['last']['requirements'] == proven['requirements']  # what was known stays, as history
    assert result['observation']['worker']['status'] == 'ended' and len(press.posted) == 1
    monkeypatch.undo()
    assert told(press.track(dispatch)) == COMMITTED and len(press.posted) == 1


def test_a_value_of_no_form_is_no_input_of_the_rules():
    one = call(answer={'publisher': {'name': 'github-review@1'}})
    with pytest.raises(RuleError, match='not a value'):
        effects._attributed(one, BINDING, LEAF, [('k0', review(), 'r1')], ({'number': 7, 'node': 'PRR_7'}, None), [])


def test_the_selector_is_given_by_the_contract_and_nothing_else():
    new = effects.contract('technical_review', work_unit='w', target=f'{REPO}#{PR}', profile='p', repository=REPO, pr=PR,
                           snapshot={'head': H1, 'base': BASE}, operation='external:ctx_1', execution='orca:ctx_1')
    old = json.loads(json.dumps(new))
    rebound(old, dict(OLD))
    assert (effects.made_with(new), effects.made_with(old)) == (effects.RULES, {})
    pilot = json.loads(json.dumps(new))
    rebound(pilot, dict(PILOT))
    assert effects.made_with(pilot) == effects.ATTRIBUTION.versions
    assert effects._evaluator(new) is effects._judged
    assert [effects._evaluator(c) for c in (old, pilot)] == [judge for _, judge in effects._EVALUATORS[:2]]
    assert effects.made_with({}) == effects.made_with({'rules': 'x'}) == effects.RULES  # then ``unsupported`` says why


# The review of the pilot (P2, P3) -----------------------------------------------------------------

def unavailable(monkeypatch):
    """The module of the domain cannot be loaded: only its path is another one, that is nowhere."""
    from pathlib import Path
    from sawe.rules import Module, Rules
    monkeypatch.setattr(reviews, 'JUDGMENT', Rules(*effects.ATTRIBUTION.modules, Module('sawe_dev.realization', 1, Path('/nonexistent/realization.clp'))))


@pytest.mark.parametrize('proven_before', [False, True])
def test_P2_close_refuses_while_the_evaluation_is_not_available_and_track_recovers(press, monkeypatch, proven_before):
    dispatch = press.starts()
    press.publishes(dispatch, written())
    if proven_before:
        assert press.track(dispatch)['observation']['evaluation']['satisfaction'] is True
    unavailable(monkeypatch)
    result = press.ends(dispatch)
    evaluation = result['observation']['evaluation']
    assert (result['state'], evaluation['unsupported'], evaluation['satisfaction']) == ('worker_completed', 'rules_failed', None)
    assert result['observation']['worker']['status'] == 'ended' and not result['observation'].get('unread')
    assert not [c for c in result['observation'].get('calls', []) if c.get('unresolved')]  # the call is located: only rules failed
    refused = press.close(dispatch, code=1, bound=('pr', PR))
    assert 'evaluation is not available' in refused['message'] and 'rules_failed' in refused['message']
    operation = press.operation(dispatch)
    kept = json.loads(operation['observation'])['evaluation']
    assert operation['state'] == 'worker_completed' and kept['unsupported'] == 'rules_failed' and kept['satisfaction'] is None
    assert (kept.get('last', {}).get('satisfaction') is True) is proven_before  # history, not proof of now
    monkeypatch.undo()
    assert told(press.track(dispatch)) == COMMITTED
    assert len(press.posted) == 1 and len(press.journal.calls(operation['operation_id'])) == 1  # the same receipt, no new POST


@pytest.mark.parametrize('module, value', [
    ('sawe_dev.attribution', True), ('sawe_dev.attribution', 1.0), ('sawe_dev.attribution', '1'), ('sawe_dev.realization', True),
    ('sawe.witnesses', True), ('sawe.contracts', 1.0), ('sawe.contracts', '1')])
def test_P3_a_version_of_rules_in_no_form_of_a_version_is_not_supported(press, monkeypatch, module, value):
    dispatch = press.starts()
    frozen(press, dispatch, lambda e: rebound(e['contract'], {**e['contract']['rules'], module: value}))
    contract = press.contract(dispatch)
    assert contract['rules'][module] == value and contract['digest'] == digest({k: v for k, v in contract.items() if k != 'digest'})
    assert effects.unsupported(contract) == 'rules_not_supported'  # what the runtime and the publisher ask first
    monkeypatch.setattr(effects.JUDGMENT, 'conclude', lambda *a, **k: pytest.fail('no rule runs for it'))
    refused = press.publishes(dispatch, written())
    assert refused['status'] == 'denied' and len(press.posted) == 0
    result = press.ends(dispatch, 'failed')
    assert (result['state'], result['observation']['evaluation']['unsupported']) == ('worker_completed', 'rules_not_supported')


def test_P3_a_version_in_no_form_is_refused_by_the_kernel_itself():
    from sawe.contracts import unsupported
    new = effects.contract('technical_review', work_unit='w', target=f'{REPO}#{PR}', profile='p', repository=REPO, pr=PR,
                           snapshot={'head': H1, 'base': BASE}, operation='external:ctx_1', execution='orca:ctx_1')
    assert unsupported(new, effects.CATALOG, effects.RULES) is None
    for value in (True, 1.0, '1', 0, -1, None, [1]):
        bad = json.loads(json.dumps(new))
        rebound(bad, {**bad['rules'], 'sawe_dev.attribution': value})
        assert unsupported(bad, effects.CATALOG, effects.RULES) == 'rules_not_supported', value
    for rules in ([], 'x', {1: 1}):
        bad = json.loads(json.dumps(new))
        rebound(bad, rules)
        assert unsupported(bad, effects.CATALOG, effects.RULES) == 'rules_not_supported', rules


@pytest.mark.parametrize('evaluation, expected', [
    ({'unsupported': 'rules_failed', 'detail': 'RuleError: x'}, ('worker_completed', 'its evaluation is not available (rules_failed): RuleError: x')),
    ({'unsupported': 'rules_failed'}, ('worker_completed', 'its evaluation is not available (rules_failed)')),
    ({'unsupported': 'contract_altered'}, ('abandoned', None)),  # one nobody can judge is given up as before, if nothing is pending
    ({'unsupported': None}, ('abandoned', None))])
def test_P2_only_rules_that_reached_no_answer_hold_the_abandon(evaluation, expected):
    from sawe.managed import admitted
    from test_review_receipt import judged
    evaluation = {'satisfaction': None, 'requirements': [], 'impeded_by': [], **evaluation}  # as ``evaluate`` gives one it could not judge
    assert admitted('abandon', 'worker_completed', {**judged(satisfied=None), 'evaluation': evaluation}) == expected
    assert admitted('observe', 'submitted', {**judged(satisfied=None), 'evaluation': evaluation})[0] == 'worker_completed'
