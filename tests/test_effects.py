"""Versioned contracts of the development domain, followed through the real CLI over simulated hosts.

Nothing here is the real pilot. ``test_the_pilot_*`` rebuild its public facts (types, relations,
coverage and runtime of #1232) to tell the preserved history from a counterfactual evaluation.
"""
import copy
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from acp_fixtures import ROLES, BASE, H1, H2, H3, PR, REPO, considers, finding, proposal, responds_to, supersedes
from sawe.contracts import ContractError, bind, digest, requirements, unsupported
from sawe.journal import Journal, StaleObservation
from sawe.rules import Module, Rules
from sawe.work_unit import ResourceRef, WorkUnit
from sawe_dev import effects as catalogue
from sawe_dev.operations import explained, purpose
from sawe_orca import github, runtime, transcript
from sawe_orca.github import GitHubError
from test_context import Room, files, gaps, only
from test_managed import BRANCH, ISSUE, OPERATIONS, TARGET, VERSIONED, Desk, status

ALTERNATIVE, LITERAL = 'findings_assessed@1', 'findings_assessed@0'


@pytest.fixture
def desk(tmp_path, capsys):
    return Desk(tmp_path, capsys, operations=VERSIONED)


@pytest.fixture
def room(tmp_path, capsys):
    return Room(tmp_path, capsys, operations=VERSIONED)


def evaluation(result):
    """What was concluded. How it was arrived at is another thing, and has tests of its own."""
    return {k: v for k, v in result['observation']['evaluation'].items() if k != 'derivation'}


def outcome(result):
    return result['state'], result['observation']['objective']['status']


def leaf(result, name):
    return next(r for r in evaluation(result)['requirements'] if r['id'] == name)


def dims(result, name):
    return tuple(leaf(result, name)[k] for k in ('realization', 'attribution', 'applicability', 'satisfaction'))


def raw(desk, dispatch):
    return Journal(desk.path / 'state/journal.db').by_dispatch(dispatch, 'orca')


def use(desk, operations):
    """The profile changes while operations are open."""
    file = desk.path / 'profiles/p.json'
    profile = json.loads(file.read_text())
    profile['config']['operations'] = operations
    file.write_text(json.dumps(profile))


def corrected(desk, findings=('RV-01', 'RV-02')):
    """A review and its correction at H2: what an Architect is asked to assess."""
    desk.pull.report('implementation-report')
    review = desk.pull.report('technical-review', [finding(f) for f in findings])
    desk.pull.head = H2
    fix = desk.pull.report('correction-report', [proposal(f) for f in findings], [responds_to(review)])
    keys = {i['key'].rpartition(':')[2]: i['key'] for i in desk.next()['findings']['items']}
    age(desk)
    return review, fix, keys


def age(desk):
    """What is already published was published an hour ago: GitHub only tells seconds."""
    then = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    for item in desk.pull.comments:
        item['createdAt'] = min(item['createdAt'], then)
    for item in desk.pull.reviews:
        item['submittedAt'] = min(item['submittedAt'], then)


def reassess(desk, keys, number=1, **host):
    dispatch = desk.host.dispatch(number, 'architect', **host)
    desk.register(dispatch, 'reassessment', *(x for k in keys for x in ('--finding', k)))
    return dispatch


def reviewed(desk, dispatch, kind='architectural-review', findings=('RV-01', 'RV-02'), references=(), *, by=True, **changes):
    """The Architect publishes, through the runtime of ``dispatch`` if ``by``."""
    got = desk.pull.report(kind, [finding(f, 'RESOLVED') for f in findings], references, **changes)
    if by:
        desk.host.publish(dispatch, desk.pull)
    return got


# --- the contracts and the two profiles ----------------------------------------------

@pytest.mark.parametrize('name', ['acessilia-observe', 'acessilia-toolbox-observe'])
def test_both_profiles_name_contracts_that_fit_their_purposes(name):
    config = json.loads((Path(__file__).parents[1] / f'integration/profiles/{name}.json').read_text())['config']
    assert config['operations']['purposes'] == VERSIONED['purposes']
    for each in config['operations']['purposes']:
        spec = purpose(config, each)
        definition = catalogue.contract(spec['contract'], role=spec['role'], reports=spec['reports'])
        bound = bind(definition, catalogue.EFFECTS, {'domain': 'd', 'work_unit': 'u', 'target': 't', 'snapshot': {'head': None}})
        asked = {r['effect'] for r in requirements(bound['requires'])}
        # No requirement the purpose already had is lost; the assessment is a report, and more.
        assert set(spec['effects']) <= asked | ({'report_published'} if 'findings_assessed' in asked else set())
        assert all(r['attribution'] == 'confirmed' for r in requirements(bound['requires']))


@pytest.mark.parametrize('change, message', [
    ({'id': 'dev.other', 'version': 1}, 'unknown contract'), ({'id': 'dev.reassessment', 'version': 2}, 'unknown contract'),
    ({'id': 'dev.correction', 'version': 1}, 'role developer'), ({'id': 'dev.architectural-review', 'version': 1}, 'does not expect'),
    ({'id': 'dev.reassessment'}, '{id, version}'), ({'id': 'dev.reassessment', 'version': True}, '{id, version}'),
    ('dev.reassessment', '{id, version}'), (None, '{id, version}'), ({'id': ['x'], 'version': 1}, 'unknown contract')])
def test_R04_a_wrong_contract_refuses_the_registration_and_records_nothing(desk, change, message):
    operations = copy.deepcopy(VERSIONED)
    operations['purposes']['reassessment']['contract'] = change
    use(desk, operations)
    dispatch = desk.host.dispatch(1, 'architect')
    assert message in desk.register(dispatch, 'reassessment', code=1)['message']
    assert raw(desk, dispatch) is None


def test_C02_the_contract_is_frozen_whole_at_registration(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    record = desk.register(dispatch)
    contract = record['expectation']['contract']
    assert record['judged_by'] == 'dev.implementation@1' and contract['digest'] == digest(contract)
    binding = contract['binding']
    assert (binding['work_unit'], binding['target'], binding['attempt'], binding['role'], binding['findings']) == (
        f'{REPO}#pr{PR}', TARGET, dispatch, 'developer', [])
    assert binding['snapshot'] == {'head': H1, 'base': BASE, 'source': 'observed'} and binding['resource'] == '/w/pr-1'
    frozen = raw(desk, dispatch)['expectation']
    # The profile goes back to no contract, and then to one nobody knows: the operation keeps its own.
    unknown = copy.deepcopy(VERSIONED)
    unknown['purposes']['implementation']['contract'] = {'id': 'x', 'version': 9}
    for operations in (OPERATIONS, unknown):
        use(desk, operations)
        again = desk.register(dispatch)
        assert again['created'] is False and again['judged_by'] == 'dev.implementation@1'
        assert raw(desk, dispatch)['expectation'] == frozen
    assert 'purpose' in desk.register(dispatch, 'technical_review', code=1)['message']
    desk.deliver(dispatch)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0] == 'committed' and evaluation(result)['digest'] == contract['digest']
    assert raw(desk, dispatch)['expectation'] == frozen


@pytest.mark.parametrize('break_it', ['version', 'content'])
def test_C02_a_contract_this_version_cannot_judge_settles_nothing(desk, monkeypatch, break_it):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.deliver(dispatch)
    desk.host.finish(dispatch, 'failed')
    if break_it == 'version':
        monkeypatch.setattr(catalogue, 'EFFECTS', {**catalogue.EFFECTS, 'head_advanced': {2: {}}})
    else:
        row = raw(desk, dispatch)
        changed = json.loads(row['expectation'])
        changed['contract']['binding']['snapshot']['head'] = H3
        with Journal(desk.path / 'state/journal.db').transaction() as connection:
            connection.execute('update operations set expectation=? where operation_id=?', (json.dumps(changed), row['operation_id']))
    result = desk.track(dispatch)
    assert status(result)[:4] == ('worker_completed', 'ended', 'none', 'unproven')
    why = 'effect_not_supported' if break_it == 'version' else 'contract_altered'
    assert evaluation(result)['unsupported'] == why
    followed = only(desk.next()['operations'])
    assert followed['not_judged'] == why and followed['unresolved'] is True
    assert desk.next('--compact')['followed'][followed['operation_id']]['not_judged'] == why


# --- one effect at a time ---------------------------------------------------------------

def test_C03_each_effect_has_its_own_evidence(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.deliver(dispatch)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[:4] == ('committed', 'ended', 'confirmed', 'proven')
    advanced, published = leaf(result, 'head_advanced@0'), leaf(result, 'report_published@1')
    assert advanced['evidence'] == [f'revision:{H2}'] and advanced['evidence'] != published['evidence']
    record = evaluation(result)['evidence'][published['evidence'][0]]
    assert (record['report'], record['type'], record['head'], record['base'], record['target']) == (
        desk.pull.reports[0]['report_id'], 'implementation-report', H2, BASE, TARGET)
    assert (record['modality'], record['validated'], record['edited'], record['origin']) == ('observed', True, False, 'comment')
    assert record['link']['strength'] == 'confirmed' and record['link']['how'] == 'receipt' and record['published_at']
    assert 'Synthetic' not in json.dumps(evaluation(result))  # the report itself is not copied


def test_C13_one_proven_effect_does_not_prove_the_other(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.pull.report('implementation-report')  # at the HEAD it started from
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[:4] == ('worker_completed', 'ended', 'confirmed', 'unmet')
    assert dims(result, 'head_advanced@0') == (False, 'none', 'not_applicable', False)
    assert leaf(result, 'report_published@1')['reasons'] == ['another_reference:head']


def test_C13_an_advance_of_somebody_else_is_realized_and_proves_nothing(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.pull.head, desk.commits = H2, [H2]
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    # It published the report; who delivered the revision it is about is not known.
    assert status(result)[:4] == ('worker_completed', 'ended', 'confirmed', 'unproven')
    assert dims(result, 'head_advanced@0') == (True, 'none', 'current', None)
    assert dims(result, 'report_published@1') == (True, 'confirmed', 'current', None)
    assert leaf(result, 'report_published@1')['reasons'] == ['reference_not_known']
    assert result['observation']['snapshots']['delivered'] is None


def test_a_revision_registered_after_it_was_pushed_is_an_advance_only_if_the_operation_created_it(desk):
    for number, head, command, answer, expected in (
            (1, H2, 'git commit -m x', f'[topic {H2[:7]}] x\n', 'proven'), (2, H3, None, None, 'unmet')):
        dispatch = desk.host.dispatch(number, 'developer', directory=f'/w/{number}')
        if command:
            desk.host.say(dispatch, command=command, answer=answer)
        desk.host.push(dispatch, head)
        desk.pull.head = head
        desk.commits.append(head)
        assert desk.register(dispatch)['expectation']['snapshot']['head'] == head  # registered late
        desk.pull.report('implementation-report')
        desk.host.publish(dispatch, desk.pull)
        desk.host.finish(dispatch)
        assert status(desk.track(dispatch))[3] == expected


def test_C08_success_without_evidence_is_not_success_and_silence_is_not_failure(desk):
    for number, claimed, state in ((1, 'succeeded', 'worker_completed'), (2, 'ready', 'worker_completed'),
                                   (3, 'failed', 'failed')):
        dispatch = desk.host.dispatch(number, 'reviewer')
        desk.register(dispatch, 'technical_review')
        desk.host.finish(dispatch, claimed)
        result = desk.track(dispatch)
        # GitHub was read whole and there is no such report: its absence is demonstrated.
        assert (result['state'], status(result)[3]) == (state, 'unmet'), claimed
        if result['state'] == 'worker_completed':
            desk.close(dispatch, bound=('pr', PR), target=TARGET)


@pytest.mark.parametrize('hide', ['unreadable', 'unvalidated', 'runtime'])
def test_C06_what_could_not_be_observed_is_not_absent(desk, hide):
    dispatch = desk.host.dispatch(1, 'reviewer', runtime='claude' if hide == 'runtime' else 'opencode')
    desk.register(dispatch, 'technical_review')
    if hide == 'unreadable':
        desk.pull.post('<!-- acessilia-agent-report: json\n{broken\n-->\nx', 'review')
    elif hide == 'unvalidated':
        desk.run = unvalidated(desk)
        desk.pull.report('technical-review')
        desk.host.publish(dispatch, desk.pull)
    else:
        desk.pull.report('technical-review')
        desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch, 'failed')
    result = desk.track(dispatch)
    assert status(result)[0] == 'worker_completed' and status(result)[3] == 'unproven'
    only_leaf = leaf(result, 'report_published@0')
    assert only_leaf['satisfaction'] is None and only_leaf['reasons'] == {
        'unreadable': ['unreadable_publication'], 'unvalidated': ['not_validated'], 'runtime': ['attribution_consistent']}[hide]
    assert only_leaf['realization'] is (True if hide == 'runtime' else None)


def unvalidated(desk, only=lambda report: True):
    """The same ``sawe``, with a normative validator that cannot run (C11), from the first report that is ``only``."""
    from sawe.cli import main
    from sawe_orca.github import GitHub
    from sawe_orca.opencode import OpenCode
    from sawe_orca.orca import Orca
    from sawe_orca.runtime import OrcaRuntime, ValidatorUnavailable

    def broken(report):
        if only(report):
            raise ValidatorUnavailable('no jsonschema')
        return True

    def run(*args, code=0):
        runtime = OrcaRuntime(orca=Orca(runner=desk.host.orca), github=GitHub(runner=desk.gh), validator=broken,
                              runtimes={'opencode': OpenCode(runner=desk.host.opencode)})
        got = main(['--config-dir', str(desk.path), '--state-dir', str(desk.path / 'state'), *args], runtimes=[runtime])
        out = json.loads(desk.capsys.readouterr().out)
        assert got == code, out
        return out
    return run


def test_C06_a_source_that_fails_takes_nothing_back_and_settles_nothing(desk):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    desk.host.publish(dispatch, desk.pull)
    desk.track(dispatch)
    before, gh = raw(desk, dispatch), desk.pull.gh

    def down(args):
        from sawe_orca.github import GitHubError
        raise GitHubError('HTTP 502')
    desk.pull.gh = down
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert (result['state'], result['observation']['worker']['status'], result['observation']['objective']['status']) == (
        'worker_completed', 'ended', 'proven')  # it ended, and what had been shown still is
    assert set(result['observation']['unread']) == {'pull_request', 'publications'}
    was = json.loads(before['observation'])['evaluation']
    assert {k: v['link'] for k, v in evaluation(result)['evidence'].items()} == {k: v['link'] for k, v in was['evidence'].items()}
    assert 'not read' in desk.close(dispatch, code=1)['message']  # what was not read may prove it
    desk.pull.gh = gh
    result = desk.track(dispatch)
    assert status(result)[0] == 'committed' and 'unread' not in result['observation']


# --- whose it is ---------------------------------------------------------------------------

def test_C07_two_attempts_on_the_same_snapshot(desk):
    first, second = desk.host.dispatch(1, 'reviewer'), desk.host.dispatch(2, 'reviewer')
    for dispatch in (first, second):
        desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    desk.host.publish(first, desk.pull)
    for dispatch in (first, second):
        desk.host.finish(dispatch)
    # Before anybody proves whose it is, it may be of either.
    assert dims(desk.track(second), 'report_published@0') == (True, 'consistent', 'current', None)
    assert status(desk.track(first))[0] == 'committed'
    result = desk.track(second)
    assert dims(result, 'report_published@0') == (True, 'consistent', 'current', False)
    assert leaf(result, 'report_published@0')['reasons'] == ['made_by_another_operation']
    assert leaf(result, 'report_published@0')['witnesses'][0]['elsewhere'] == raw(desk, first)['operation_id']
    assert status(result)[:4] == ('worker_completed', 'ended', 'none', 'unmet')


def test_C07_a_receipt_in_two_sessions_confirms_neither_by_coincidence(desk):
    first, second = desk.host.dispatch(1, 'reviewer'), desk.host.dispatch(2, 'reviewer')
    for dispatch in (first, second):
        desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    for dispatch in (first, second):
        desk.host.publish(dispatch, desk.pull)
        desk.host.finish(dispatch)
    assert status(desk.track(first))[0] == 'committed'
    result = desk.track(second)
    assert status(result)[:4] == ('worker_completed', 'ended', 'associated', 'unproven')
    assert evaluation(result)['conflicts'] == {'report_published@0': [raw(desk, first)['operation_id']]}
    assert leaf(result, 'report_published@0')['reasons'] == ['conflicting_evidence']


def test_C09_history_stays_proven_and_is_not_the_present(desk):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    desk.host.publish(dispatch, desk.pull)
    assert dims(desk.track(dispatch), 'report_published@0') == (True, 'confirmed', 'current', True)
    desk.pull.head = H2
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert dims(result, 'report_published@0') == (True, 'confirmed', 'historical', True) and result['state'] == 'committed'
    assert result['observation']['snapshots']['applies_to_current'] is False
    assert desk.next()['merge_ready'] is False


@pytest.mark.parametrize('break_it, reference', [('head', False), ('base', False), ('no_base', None), ('not_known', None)])
def test_C09_a_report_about_another_state_is_not_the_one_asked(desk, break_it, reference):
    dispatch = desk.host.dispatch(1, 'reviewer')
    if break_it == 'not_known':
        desk.host.finish(dispatch)  # registered when its start could no longer be observed
    desk.register(dispatch, 'technical_review')
    if break_it == 'head':
        desk.pull.head = H2
    desk.pull.report('technical-review', **{'base': {'ref': 'develop', 'sha': {'base': H3, 'no_base': None}[break_it]}}
                     if break_it in ('base', 'no_base') else {})
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    witness = only(leaf(result, 'report_published@0')['witnesses'])
    assert witness['realization'] is True and witness['reference'] is reference and witness['attribution'] == 'confirmed'
    assert status(result)[2:4] == ('confirmed', 'unmet' if reference is False else 'unproven')
    # Which of them differs is told, and the contract says nothing of what is current (AR-05).
    assert witness.get('differs') == ([break_it] if reference is False else None)
    assert witness['applicability'] == {'head': 'current', 'base': 'historical'}.get(break_it, witness['applicability'])


@pytest.mark.parametrize('moved, differs', [({'base': H3}, 'base'), ({'head': H2}, 'head'), ({'head': H2, 'base': H3}, 'base+head')])
def test_AR05_an_assessment_of_the_present_is_current_also_when_it_is_not_the_one_asked(desk, moved, differs):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')  # bound to H1 over BASE
    for name, value in moved.items():
        setattr(desk.pull, name, value)
    desk.pull.report('technical-review')
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert dims(result, 'report_published@0') == (True, 'confirmed', 'current', False)
    assert leaf(result, 'report_published@0')['reasons'] == [f'another_reference:{differs}']
    assert only(desk.next()['operations'])['impeded_by']['report_published@0']['applicability'] == 'current'


def test_a_base_that_moves_later_takes_nothing_back(desk):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    desk.host.publish(dispatch, desk.pull)
    desk.pull.base = H3
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert result['state'] == 'committed' and dims(result, 'report_published@0') == (True, 'confirmed', 'historical', True)


def test_an_edit_after_the_proof_keeps_the_history_and_inherits_nothing(desk):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    desk.host.publish(dispatch, desk.pull)
    proven = leaf(desk.track(dispatch), 'report_published@0')
    desk.pull.reviews[-1]['includesCreatedEdit'] = True
    result = desk.track(dispatch)
    now = leaf(result, 'report_published@0')
    assert now['satisfaction'] is True and now['evidence'] == proven['evidence'] and now['applicability'] == 'historical'
    assert now['later']['reasons'] == ['attribution_associated'] and now['later']['evidence'] != proven['evidence']
    assert status(result)[2] == 'associated'  # what is published now is not what was confirmed
    records = evaluation(result)['evidence']
    assert [records[r]['edited'] for r in (*now['evidence'], *now['later']['evidence'])] == [False, True]
    # An edited publication nobody had proven stays an association, whatever session reads it.
    other = desk.host.dispatch(2, 'reviewer')
    desk.register(other, 'technical_review')
    desk.host.publish(other, desk.pull)
    desk.host.finish(other)
    assert status(desk.track(other))[2:4] == ('associated', 'unproven')


def test_a_proof_holds_without_the_session_that_gave_it(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.deliver(dispatch)
    first = desk.track(dispatch)
    del desk.host.sessions[dispatch]
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[:4] == ('committed', 'ended', 'confirmed', 'proven')
    assert evaluation(result) == evaluation(first)  # the evidence was acquired once, and then


# --- two operations with proof of one publication (AR-01) -----------------------------------------

def contested(desk):
    """Two dispatches whose sessions both show the command that published the same review."""
    both = desk.host.dispatch(1, 'reviewer'), desk.host.dispatch(2, 'reviewer')
    for dispatch in both:
        desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    for dispatch in both:
        desk.host.publish(dispatch, desk.pull)
    return both


@pytest.mark.parametrize('order', [(0, 1), (1, 0)])
@pytest.mark.parametrize('then', ['nothing', 'restart', 'edit', 'delete', 'edit_first'])
def test_AR01_the_order_of_tracking_settles_no_contradiction(desk, order, then):
    both = contested(desk)
    first, second = (both[n] for n in order)
    if then != 'edit_first':
        assert status(desk.track(first))[3] == 'proven'  # nobody knew of the other yet
    else:
        desk.pull.reviews[-1]['includesCreatedEdit'] = True
        desk.track(first)
    assert status(desk.track(second))[3] == 'pending'
    if then == 'restart':  # and no session is left
        desk.host.sessions.clear()
    elif then == 'edit':
        desk.pull.reviews[-1]['includesCreatedEdit'] = True
    elif then == 'delete':
        desk.pull.reviews.clear()
    for dispatch in (first, second, first, second):
        result = desk.track(dispatch)
        assert status(result)[3] == 'pending' and evaluation(result)['satisfaction'] is None, (dispatch, evaluation(result))
        assert evaluation(result)['conflicts'] and status(result)[2] != 'confirmed'
    for dispatch in (first, second):
        desk.host.finish(dispatch, 'failed')
        assert status(desk.track(dispatch))[0::3][:2] == ('worker_completed', 'unproven')


def test_AR01_a_conflict_found_after_one_was_settled_rewrites_nothing_and_is_told(desk):
    first, second = contested(desk)
    for dispatch in (first, second):
        desk.host.finish(dispatch)
    assert status(desk.track(first))[0] == 'committed'
    settled = raw(desk, first)
    for _ in range(2):
        assert status(desk.track(second))[0::3][:2] == ('worker_completed', 'unproven')
        assert desk.track(first)['state'] == 'committed' and raw(desk, first) == settled
    followed = next(o for o in desk.next()['operations'] if o['operation_id'] == raw(desk, second)['operation_id'])
    assert followed['conflicts'] == {'report_published@0': [settled['operation_id']]}
    assert desk.next()['next_kind'] == 'reconciliation'


@pytest.mark.parametrize('gone', ['edit', 'delete'])
def test_AR01_a_receipt_counts_also_when_it_satisfies_nothing_of_its_own_contract(desk, gone):
    """The other one was asked about another snapshot: its receipt does not serve it, and still contradicts this one."""
    first, second = desk.host.dispatch(1, 'reviewer'), desk.host.dispatch(2, 'reviewer')
    desk.register(first, 'technical_review')
    desk.register(second, 'technical_review', '--head', H3, '--base', BASE)
    desk.pull.report('technical-review')
    for dispatch in (first, second):
        desk.host.publish(dispatch, desk.pull)
    assert status(desk.track(first))[3] == 'proven'
    desk.track(second)
    if gone == 'edit':
        desk.pull.reviews[-1]['includesCreatedEdit'] = True
    else:
        desk.pull.reviews.clear()
    desk.host.sessions.clear()
    for _ in range(2):
        desk.track(second)
        assert evaluation(desk.track(first))['satisfaction'] is None


def test_AR01_having_read_a_publication_is_not_a_claim_to_it(desk):
    first, second = desk.host.dispatch(1, 'reviewer'), desk.host.dispatch(2, 'reviewer')
    for dispatch in (first, second):
        desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    desk.host.publish(first, desk.pull)
    desk.host.publish(second, desk.pull, wrap='{} --dry; gh api repos/o/r/issues/1/comments')
    desk.track(second)
    assert status(desk.track(first))[3] == 'proven'
    assert leaf(desk.track(second), 'report_published@0')['reasons'] == ['made_by_another_operation']


def test_AR01_a_joint_answer_is_contested_by_any_of_its_parts():
    def contested(others, doubts={}, *more):
        parts = [{'ref': r, 'report': r, 'findings': f, 'link': {'strength': 'confirmed'}} for r, f in (('a', ['1']), ('b', ['2']), *more)]
        ref = '+'.join(p['ref'] for p in parts)
        told = {'evidence': {ref: {'kind': 'publications', 'of': parts}, **{r: {'kind': 'publication', 'report': r, 'doubts': d} for r, d in doubts.items()}},
                'requirements': [{'id': 'x', 'witnesses': [{'ref': ref}]}]}
        contract = {'binding': {'role': 'developer', 'since': 0, 'snapshot': {}, 'findings': []}, 'requires': {'all_of': []}}
        return catalogue.Examined(contract, catalogue.Seen(target='t', others=others), told).contested({'ref': ref})
    assert contested({'b': ['op']}) == {'op'} and contested({'c': ['op']}) == set()
    # Unless the rest is enough without it, and nothing of that is in doubt.
    assert contested({'b': ['op']}, {}, ('c', ['2'])) == set()
    assert contested({'b': ['op'], 'c': ['other']}, {}, ('c', ['2'])) == {'op', 'other'}
    assert contested({'b': ['op']}, {'c': {'2': ['x']}}, ('c', ['2'])) == {'op'}


def test_AR01_two_units_of_one_pr_do_not_hide_the_conflict(desk):
    """One was registered by the PR and the other by its issue, before they were associated."""
    first, second = (desk.host.dispatch(n, 'developer', directory=f'/w/{n}') for n in (1, 2))
    desk.register(first)
    desk.register(second, target=f'{REPO}#{ISSUE}')
    desk.deliver(first)
    desk.host.push(second, H2)
    desk.host.publish(second, desk.pull)
    assert status(desk.track(first))[3] == 'proven'
    desk.run('operation', 'associate', second, '--profile', 'p', '--pr', str(PR))
    assert raw(desk, first)['unit_id'] != raw(desk, second)['unit_id']
    for dispatch in (second, first, second):
        assert list(evaluation(desk.track(dispatch))['conflicts']) == ['report_published@1']


def test_AR01_two_trackings_at_once_do_not_both_settle(desk, monkeypatch):
    """The second reads the journal, and the first writes, before the second does."""
    both = contested(desk)
    for dispatch in both:
        desk.host.finish(dispatch)
    real, nested = Journal.record_observation, []

    def slow(self, *args, **more):
        if not nested:
            nested.append(None)
            nested[0] = status(desk.track(both[1]))[0]
        return real(self, *args, **more)
    monkeypatch.setattr(Journal, 'record_observation', slow)
    result = desk.track(both[0])
    assert nested == ['committed'] and status(result)[0::3][:2] == ('worker_completed', 'unproven')


def test_AR13_an_association_made_meanwhile_is_part_of_what_is_judged(desk, monkeypatch):
    """The first was judged before the other work had anything to do with its PR, and writes after the other settled."""
    first, second = (desk.host.dispatch(n, 'developer', directory=f'/w/{n}') for n in (1, 2))
    desk.register(first)
    desk.register(second, target=f'{REPO}#{ISSUE}')
    desk.deliver(first)
    desk.host.push(second, H2)
    desk.host.publish(second, desk.pull)
    for dispatch in (first, second):
        desk.host.finish(dispatch)
    real, nested = Journal.record_observation, []

    def slow(self, *args, **more):
        if not nested:
            nested.append(None)
            desk.run('operation', 'associate', second, '--profile', 'p', '--pr', str(PR))
            nested[0] = status(desk.track(second))[0]
            nested.append(raw(desk, second))
        return real(self, *args, **more)
    monkeypatch.setattr(Journal, 'record_observation', slow)
    result = desk.track(first)
    assert nested[0] == 'committed' and status(result)[0::3][:2] == ('worker_completed', 'unproven')
    assert evaluation(result)['conflicts']['report_published@1'] == [nested[1]['operation_id']]
    assert raw(desk, second) == nested[1]  # settled, so not judged again


def test_AR13_the_journal_refuses_what_was_judged_without_a_unit_of_the_resource(desk):
    """In the same transaction as the write, and in words of no domain."""
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    journal, before = Journal(desk.path / 'state/journal.db'), raw(desk, dispatch)
    shared, mine = ResourceRef('n', 'k', '1'), before['unit_id']
    basis = {mine: journal.of_unit(before['domain'], mine)}

    def record():
        return journal.record_observation(before['operation_id'], {'x': 1}, states=('worker_completed',), basis=basis, shared=shared)
    journal.register_unit(WorkUnit(before['domain'], 'other', ResourceRef('n', 'issue', '2'), 'g'))
    journal.refer(before['domain'], 'other', shared)
    with pytest.raises(StaleObservation):
        record()
    assert raw(desk, dispatch) == before
    basis['other'] = []
    assert record()['state'] == 'worker_completed'


def test_an_observation_that_arrives_late_does_not_replace_a_newer_one(desk, monkeypatch):
    """Also for one settled meanwhile: what is over is not written again."""
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    real, settled = Journal.record_observation, []

    def slow(self, *args, **more):
        if not settled:
            settled.append(None)
            desk.host.publish(dispatch, desk.pull)
            desk.host.finish(dispatch)
            assert status(desk.track(dispatch))[0] == 'committed'
            settled[0] = raw(desk, dispatch)
        return real(self, *args, **more)
    monkeypatch.setattr(Journal, 'record_observation', slow)
    assert desk.track(dispatch)['state'] == 'committed' and raw(desk, dispatch) == settled[0]


def test_one_given_up_while_it_was_being_tracked_stays_as_it_was(desk, monkeypatch):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    desk.host.finish(dispatch)
    desk.track(dispatch)
    desk.pull.report('technical-review')
    desk.host.publish(dispatch, desk.pull)
    real, settled = Journal.record_observation, []

    def slow(self, *args, **more):
        if not settled:
            self.abandon(raw(desk, dispatch)['operation_id'], 'meanwhile', authority={'id': 'x'})
            settled.append(raw(desk, dispatch))
        return real(self, *args, **more)
    monkeypatch.setattr(Journal, 'record_observation', slow)
    assert desk.track(dispatch)['state'] == 'abandoned' and raw(desk, dispatch) == settled[0]


def test_the_last_revision_is_still_the_last_without_the_session(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    for head in ('f' * 40, '1' * 40):
        desk.pull.head = head
        desk.commits.append(head)
        desk.host.push(dispatch, head)
    before = desk.track(dispatch)['observation']['snapshots']
    assert before['delivered']['head'] == '1' * 40
    desk.host.sessions.clear()
    result = desk.track(dispatch)
    assert result['observation']['snapshots'] == before
    assert leaf(result, 'head_advanced@0')['evidence'] == [f'revision:{"1" * 40}']


F, ONE, ZERO = 'f' * 40, '1' * 40, '0' * 40


def pushes(desk, dispatch, *heads, at=None):
    """The branch moves to each of ``heads`` in order. ``at``: only the session tells it, as of then."""
    for head in heads:
        if at is None:
            desk.pull.head = head
            desk.commits.append(head)
        desk.host.push(dispatch, head, at=at)


def forgets(desk, dispatch):
    """The session is there, and tells nothing but its start."""
    for told in ('messages', 'pi'):
        del desk.host.sessions[dispatch][told][2:]


def twice(desk):
    """Two deliveries, the second with a lower SHA, and its report. (dispatch, snapshots, when they were pushed)"""
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    then = datetime.now(timezone.utc)
    pushes(desk, dispatch, F, ONE)
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    snapshots = desk.track(dispatch)['observation']['snapshots']
    assert (snapshots['delivered'], snapshots['applies_to_current']) == ({'head': ONE, 'base': BASE, 'source': 'git'}, True)
    return dispatch, snapshots, then


@pytest.mark.parametrize('session', ['nothing', 'the_first', 'none'])
def test_AR11_a_session_that_tells_less_does_not_change_what_was_delivered_last(desk, session):
    dispatch, before, then = twice(desk)
    if session == 'none':
        desk.host.sessions.clear()
    else:
        forgets(desk, dispatch)
    if session == 'the_first':
        pushes(desk, dispatch, F, at=then)
    for _ in range(2):
        assert desk.track(dispatch)['observation']['snapshots'] == before
    desk.pull.comments.clear()  # nor does a report that is not there any more: its base was known
    assert desk.track(dispatch)['observation']['snapshots'] == before
    desk.commits[:] = []  # nor not finding any of them in the PR
    assert desk.track(dispatch)['observation']['snapshots'] == before


def test_AR11_an_advance_of_somebody_else_is_not_a_delivery(desk):
    dispatch, before, then = twice(desk)
    forgets(desk, dispatch)
    pushes(desk, dispatch, F, at=then)
    desk.pull.head = ZERO
    desk.commits.append(ZERO)
    after = desk.track(dispatch)['observation']['snapshots']
    assert after['delivered'] == before['delivered'] and after['current']['head'] == ZERO and after['applies_to_current'] is False


@pytest.mark.parametrize('how', ['added', 'added_quietly', 'rewritten', 'rewritten_less', 'quiet', 'back'])
def test_AR11_a_later_delivery_is_the_last_whatever_its_name(desk, how):
    dispatch, _, then = twice(desk)
    later, new = datetime.now(timezone.utc) + timedelta(seconds=5), F if how == 'back' else ZERO
    if how in ('rewritten_less', 'quiet'):
        forgets(desk, dispatch)
    if not how.startswith('added'):  # a forced push: what was there is not in the PR any more
        desk.commits.clear()
    desk.pull.head = new
    desk.commits.append(new)
    if 'quiet' in how:  # and the PR may have both, whatever the date of the new one
        desk.dates[new] = (later if how == 'quiet' else then - timedelta(days=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
        desk.host.say(dispatch, command='git commit -m x', answer=f'[{BRANCH} {new[:8]}] x', at=later)
    else:
        desk.host.push(dispatch, new, at=later)
    after = desk.track(dispatch)['observation']['snapshots']
    assert after['delivered'] == {'head': new, 'base': None, 'source': 'git'}
    assert after['applies_to_current'] is None  # no report of its own says over which base
    desk.pull.comments[-1]['createdAt'] = (then - timedelta(seconds=2)).strftime('%Y-%m-%dT%H:%M:%SZ')
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    after = desk.track(dispatch)['observation']['snapshots']
    assert after['delivered'] == {'head': new, 'base': BASE, 'source': 'git'} and after['applies_to_current'] is True


def test_AR11_an_earlier_revision_found_later_is_not_a_later_delivery(desk):
    """The first look saw only the second push; then the PR was rewritten by somebody, so it orders nothing."""
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    then = datetime.now(timezone.utc) - timedelta(seconds=2)
    pushes(desk, dispatch, ONE)
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == ONE
    forgets(desk, dispatch)
    desk.commits[:] = [F]
    pushes(desk, dispatch, F, at=then)
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == ONE


def test_AR11_a_later_push_that_was_not_seen_at_first_is_the_last(desk):
    """Both came before the first look, which saw one. The session tells their order, and not when they were looked at."""
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    then = datetime.now(timezone.utc) - timedelta(seconds=3)
    desk.commits.append(ONE)
    desk.host.push(dispatch, ONE, at=then)
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == ONE
    desk.commits[:] = [ZERO]
    desk.host.push(dispatch, ZERO, at=then + timedelta(seconds=1))
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == ZERO


def test_AR11_the_base_of_the_last_report_is_kept_too(desk):
    dispatch, _, then = twice(desk)
    desk.pull.base = H3
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    desk.pull.comments[-1]['createdAt'] = (then + timedelta(seconds=2)).strftime('%Y-%m-%dT%H:%M:%SZ')
    before = desk.track(dispatch)['observation']['snapshots']
    assert before['delivered'] == {'head': ONE, 'base': H3, 'source': 'git'}
    desk.pull.comments.pop()
    assert desk.track(dispatch)['observation']['snapshots'] == before


def test_AR11_a_later_report_about_the_start_does_not_take_the_revision_back(desk):
    dispatch, before, then = twice(desk)
    desk.pull.head = H1
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    desk.pull.comments[-1]['createdAt'] = (then + timedelta(seconds=2)).strftime('%Y-%m-%dT%H:%M:%SZ')
    desk.pull.head = ONE
    assert desk.track(dispatch)['observation']['snapshots'] == before
    desk.host.sessions.clear()
    assert desk.track(dispatch)['observation']['snapshots'] == before


def again(desk, *, record=lambda evidence: None):
    """The branch went to one revision, to another and back to the first, which is what was last delivered.

    Then the session shows only the first two pushes. ``record`` changes what the journal has of that delivery.
    """
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    then = datetime.now(timezone.utc) - timedelta(seconds=15)
    for n, head in enumerate((ONE, F, ONE)):
        pushes(desk, dispatch, head, at=then + timedelta(seconds=n))
    desk.commits[:], desk.pull.head = [ONE], ONE
    delivered = desk.track(dispatch)['observation']['snapshots']['delivered']
    assert delivered['head'] == ONE
    row = raw(desk, dispatch)
    changed = json.loads(row['observation'])
    record(changed['evaluation']['evidence'][f'revision:{ONE}'])
    with Journal(desk.path / 'state/journal.db').transaction() as connection:
        connection.execute('update operations set observation=? where operation_id=?', (json.dumps(changed, sort_keys=True), row['operation_id']))
    forgets(desk, dispatch)
    for n, head in enumerate((ONE, F)):
        pushes(desk, dispatch, head, at=then + timedelta(seconds=n))
    desk.pull.head = F
    return dispatch, delivered, then


@pytest.mark.parametrize('commits', [[F], [ONE, F], []])
@pytest.mark.parametrize('recorded', [True, False])
def test_AR11_an_older_push_of_the_same_revision_is_not_when_it_was_delivered(desk, commits, recorded):
    """Also when the journal does not have the time of that push: it was already delivered when it was seen."""
    dispatch, delivered, _ = again(desk, record=lambda e: None if recorded else e.pop('pushed_at'))
    desk.commits[:] = commits
    for _ in range(2):
        after = desk.track(dispatch)['observation']['snapshots']
        assert (after['delivered'], after['current']['head'], after['applies_to_current']) == (delivered, F, False)


@pytest.mark.parametrize('recorded', [True, False])
def test_AR11_a_push_after_that_one_is_the_last(desk, recorded):
    dispatch, _, then = again(desk, record=lambda e: None if recorded else e.pop('pushed_at'))
    desk.commits[:] = [F]
    first = evaluation(desk.track(dispatch))['evidence'][f'revision:{F}']
    # Without the time of the previous one, it has to be after that one was known.
    pushes(desk, dispatch, F, at=then + timedelta(seconds=3 if recorded else 25))
    result = desk.track(dispatch)
    assert result['observation']['snapshots']['delivered']['head'] == F
    second = evaluation(result)['evidence'][f'revision:{F}']
    assert second['pushed_at'] > first['pushed_at'] and second['seen_at'] == first['seen_at']  # the same evidence
    forgets(desk, dispatch)  # and that is remembered too
    pushes(desk, dispatch, ONE, at=then + timedelta(seconds=2))
    desk.commits[:] = [ONE]
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == F


def corrects_again(desk, *, forget=False):
    """The same, in a correction, whose contract asks for no revision. ``forget``: the journal has no record of them."""
    desk.pull.report('implementation-report')
    desk.pull.report('technical-review', [finding('RV-01')])
    key = desk.next()['findings']['items'][0]['key']
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, 'correction', '--finding', key)
    then = datetime.now(timezone.utc) - timedelta(seconds=15)
    for n, head in enumerate((ONE, F, ONE)):
        pushes(desk, dispatch, head, at=then + timedelta(seconds=n))
    desk.commits[:], desk.pull.head = [ONE], ONE
    first = desk.track(dispatch)
    assert first['observation']['snapshots']['delivered']['head'] == ONE
    if forget:
        row = raw(desk, dispatch)
        changed = json.loads(row['observation'])
        changed['evaluation']['evidence'] = {
            ref: r for ref, r in changed['evaluation']['evidence'].items() if r['kind'] != 'revision'}
        with Journal(desk.path / 'state/journal.db').transaction() as connection:
            connection.execute('update operations set observation=? where operation_id=?',
                               (json.dumps(changed, sort_keys=True), row['operation_id']))
    forgets(desk, dispatch)
    for n, head in enumerate((ONE, F)):
        pushes(desk, dispatch, head, at=then + timedelta(seconds=n))
    desk.pull.head = F  # another actor restored it
    return dispatch, first['observation']['snapshots']['delivered'], then


@pytest.mark.parametrize('commits', [[ONE, F], [F], []])
@pytest.mark.parametrize('forget', [False, True])
def test_AR11_a_correction_keeps_its_last_delivery_too(desk, commits, forget):
    dispatch, delivered, _ = corrects_again(desk, forget=forget)
    desk.commits[:] = commits
    for _ in range(2):
        result = desk.track(dispatch)
        after = result['observation']['snapshots']
        assert after == {**after, 'delivered': delivered, 'current': {'head': F, 'base': BASE}, 'applies_to_current': False}
    # It is kept as evidence of what was delivered, not as something the contract asks for.
    assert [r['id'] for r in evaluation(result)['requirements']] == ['report_published@0', 'findings_answered@1']
    assert not any('revision' in w['ref'] for r in evaluation(result)['requirements'] for w in r['witnesses'])


@pytest.mark.parametrize('forget', [False, True])
def test_AR11_a_later_push_of_a_correction_is_its_last_delivery(desk, forget):
    dispatch, _, then = corrects_again(desk, forget=forget)
    desk.commits[:] = [ONE, F]
    desk.track(dispatch)
    pushes(desk, dispatch, F, at=then + timedelta(seconds=25))
    after = desk.track(dispatch)['observation']['snapshots']
    assert after['delivered'] == {'head': F, 'base': None, 'source': 'git'} and after['applies_to_current'] is None
    desk.pull.report('correction-report', [proposal('RV-01')])
    desk.host.publish(dispatch, desk.pull)
    after = desk.track(dispatch)['observation']['snapshots']
    assert after['delivered'] == {'head': F, 'base': BASE, 'source': 'git'} and after['applies_to_current'] is True


def test_AR11_a_correction_records_when_each_revision_was_pushed(desk):
    """So one that was pushed later, but before the first reading, is its last delivery once it is seen."""
    dispatch, _, then = corrects_again(desk)
    desk.commits[:] = [ONE, F]
    record = evaluation(desk.track(dispatch))['evidence'][f'revision:{ONE}']
    assert abs(record['pushed_at'] - (then + timedelta(seconds=2)).timestamp()) < 1 and record['link']['how'] == 'pushed'
    pushes(desk, dispatch, F, at=then + timedelta(seconds=4))
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == F


def test_AR11_a_delivery_without_a_record_gets_one(desk):
    """Also with no session, and from then on its date is that of the record, not of the last thing that was observed."""
    dispatch, delivered, _ = corrects_again(desk, forget=True)
    desk.host.sessions.clear()
    for _ in range(2):
        result = desk.track(dispatch)
        record = evaluation(result)['evidence'][f'revision:{ONE}']
        assert record['link'] == {'strength': 'confirmed', 'how': 'pushed'} and 'pushed_at' not in record
        assert result['observation']['snapshots']['delivered'] == delivered


def creates(desk, dispatch, head, *, at, date=None):
    """The operation made ``head``, and nothing tells when it was pushed."""
    desk.dates[head] = (date or at).isoformat()
    desk.host.say(dispatch, command='git commit -m x', answer=f'[{BRANCH} {head[:8]}] x', at=at)


@pytest.mark.parametrize('commits, forget', [
    *(([ONE, F], f) for f in (False, True)), *(([ONE, ZERO, F], f) for f in (False, True)), *(([ZERO, ONE, F], f) for f in (False, True)),
    *(([ONE, F, ZERO], f) for f in (False, True)), ([ONE, ZERO], False)])  # with no push to go by, only the PR orders these two
def test_AR11_another_revision_in_between_does_not_bring_an_older_one_back(desk, commits, forget):
    """The history of the PR has a commit of the operation that nothing shows it delivered after the last one."""
    dispatch, delivered, then = corrects_again(desk, forget=forget)
    desk.commits[:], desk.pull.head = commits, commits[-1]
    if ZERO in commits:
        creates(desk, dispatch, ZERO, at=then + timedelta(milliseconds=500))
    for _ in range(2):
        result = desk.track(dispatch)
        after = result['observation']['snapshots']
        assert (after['delivered'], after['current']['head'], after['applies_to_current']) == (delivered, commits[-1], False)
    records = evaluation(result)['evidence']
    assert ZERO not in commits or records[f'revision:{ZERO}']['link']['how'] == 'created'
    if not forget and F in commits:
        assert records[f'revision:{F}']['pushed_at'] < records[f'revision:{ONE}']['pushed_at']
    if F in commits:  # it does advance to what is shown to be later, with that commit there too
        pushes(desk, dispatch, F, at=then + timedelta(seconds=25))
        after = desk.track(dispatch)['observation']['snapshots']
        assert (after['delivered']['head'], after['applies_to_current']) == (F, None if commits[-1] == F else False)


def test_AR11_a_revision_made_after_the_last_push_is_later_whatever_its_date(desk):
    """When the command ran counts: the date of a commit can be any, and has no fractions of a second."""
    dispatch, _, then = corrects_again(desk)
    desk.commits[:], desk.pull.head = [F, ZERO], ZERO
    creates(desk, dispatch, ZERO, at=then + timedelta(seconds=4), date=then - timedelta(days=1))
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == ZERO


def test_AR11_a_revision_known_without_a_date_is_not_later_than_one_with_it(desk):
    dispatch, delivered, _ = corrects_again(desk)
    desk.commits[:] = [ONE, F]
    desk.track(dispatch)
    row = raw(desk, dispatch)
    changed = json.loads(row['observation'])
    del changed['evaluation']['evidence'][f'revision:{F}']['pushed_at']
    with Journal(desk.path / 'state/journal.db').transaction() as connection:
        connection.execute('update operations set observation=? where operation_id=?', (json.dumps(changed, sort_keys=True), row['operation_id']))
    forgets(desk, dispatch)
    assert desk.track(dispatch)['observation']['snapshots']['delivered'] == delivered


def test_AR11_two_pushes_of_one_command_go_by_the_history(desk):
    """They have the same date, that of the command."""
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.commits[:], desk.pull.head = [F, ONE], ONE
    desk.host.say(dispatch, command=f'git push origin {F}:refs/heads/{BRANCH} && git push origin {ONE}:refs/heads/{BRANCH}', answer=''.join(
        f'To https://github.com/{REPO}\n   {a[:8]}..{b[:8]}  {b[:8]} -> {BRANCH}\n' for a, b in ((H1, F), (F, ONE))))
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == ONE


def moves(*heads, start=H1, to=REPO):
    """What git answers to each push, that moves the branch from one revision to the next."""
    return [f'To https://github.com/{to}\n + {a[:8]}...{b[:8]} {b[:8]} -> {BRANCH} (forced update)\n'
            for a, b in zip((start, *heads), heads)]


def one_step(desk, heads, *, joined=' && ', answer=None, at=None):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.commits[:], desk.pull.head = [ONE, F], F  # whatever was pushed last, somebody left it there
    desk.host.say(dispatch, command=joined.join(f'git push --force origin {h}:refs/heads/{BRANCH}' for h in heads),
                  answer=''.join(moves(*heads)) if answer is None else answer, at=at)
    return dispatch


@pytest.mark.parametrize('heads', [(F, ONE), (ONE, F, ONE), (ONE, F), (F, ONE, F)])
@pytest.mark.parametrize('joined', [' && ', '; ', ' 2>&1\n'])
def test_AR11_the_pushes_of_one_command_keep_their_order(desk, heads, joined):
    then = datetime.now(timezone.utc) - timedelta(seconds=4)
    dispatch = one_step(desk, heads, joined=joined, at=then)
    first = desk.track(dispatch)
    after, records = first['observation']['snapshots'], evaluation(first)['evidence']
    assert (after['delivered']['head'], after['current']['head']) == (heads[-1], F)
    assert after['applies_to_current'] is (None if heads[-1] == F else False)
    # The order is kept apart from the time, which is the one that was observed.
    assert all(abs(records[f'revision:{h}']['pushed_at'] - then.timestamp()) < .01 for h in heads)
    forgets(desk, dispatch)
    session = desk.host.sessions.pop(dispatch)
    for session in (None, session):  # lost, and then one that tells nothing
        if session:
            desk.host.sessions[dispatch] = session
        again = desk.track(dispatch)
        assert again['observation']['snapshots'] == after
        assert evaluation(again)['evidence'] == records
    # That order still counts when only the same command is seen again, and a later push is later.
    desk.host.say(dispatch, command=f'git push origin {F}:refs/heads/{BRANCH} && git push -f origin {ONE}:refs/heads/{BRANCH}', answer=moves(F)[0], at=then)
    again = desk.track(dispatch)
    assert again['observation']['snapshots']['delivered'] == after['delivered'] and evaluation(again)['evidence'] == records
    other = ONE if heads[-1] == F else F
    pushes(desk, dispatch, other, at=then + timedelta(seconds=2))
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == other


UNORDERED = {
    'in the background': {'joined': ' &\n'},
    'in the background of one line': {'joined': ' & '},
    'a receipt missing': {'answer': moves(F, ONE)[0] + moves(ONE)[0].split('\n', 1)[1]},
    'another push with no receipt': {'joined': f' && git push -q origin {F}:refs/heads/{BRANCH} && '},
    'not one after the other': {'answer': moves(F)[0] + moves(ONE)[0]},
    'printed the other way': {'answer': ''.join(moves(F, ONE)[::-1])},
}


@pytest.mark.parametrize('how', UNORDERED)
def test_AR11_pushes_of_one_command_that_nothing_orders_are_not_ordered(desk, how):
    """Not by the history either: none of them is the last until something says so, and then it stays."""
    then = datetime.now(timezone.utc) - timedelta(seconds=4)
    dispatch = one_step(desk, (F, ONE), at=then, **UNORDERED[how])
    for _ in range(2):
        result = desk.track(dispatch)
        records, after = evaluation(result)['evidence'], result['observation']['snapshots']
        assert all(records[f'revision:{h}']['link']['strength'] == 'confirmed' for h in (F, ONE))
        assert (after['delivered'], after['current']['head'], after['applies_to_current']) == (None, F, None)
    pushes(desk, dispatch, ONE, at=then + timedelta(seconds=2))
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == ONE


@pytest.mark.parametrize('was, now', [(7, 10), (10, 7)])
def test_AR11_git_may_shorten_the_same_revision_to_another_length(desk, was, now):
    first, second = moves(F, ONE)
    dispatch = one_step(desk, (F, ONE), answer=first.replace(F[:8], F[:was]) + second.replace(F[:8], F[:now]))
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == ONE


def test_AR11_what_was_known_stays_if_nothing_orders_what_came_after(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    then = datetime.now(timezone.utc) - timedelta(seconds=4)
    pushes(desk, dispatch, H2, at=then)
    desk.commits[:], desk.pull.head = [H2], H2
    before = desk.track(dispatch)['observation']['snapshots']['delivered']
    assert before == {'head': H2, 'base': None, 'source': 'git'}
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    desk.commits[:], desk.pull.head = [H2, ONE, F], F
    desk.host.say(dispatch, command=f'git push origin {F}:refs/heads/{BRANCH} &\ngit push origin {ONE}:refs/heads/{BRANCH}', answer=''.join(moves(F, ONE, start=H2)),
                  at=then + timedelta(seconds=1))
    assert desk.track(dispatch)['observation']['snapshots']['delivered'] == {**before, 'base': BASE}  # which its report tells


@pytest.mark.parametrize('head, other, later', [
    ((1, 1), (1, 0), True), ((1, 0), (1, 1), False), ((1, 1), (1, None), False), ((1, None), (1, 0), False),
    ((1, 2), (5, 0), False), ((5, 0), (1, 2), True)])
def test_AR11_turns_only_compare_pushes_of_the_same_command(head, other, later):
    pushed = {name: {'pushed_at': at, **({} if turn is None else {'pushed_turn': turn})} for name, (at, turn) in (('a', other), ('b', head))}
    assert runtime._follows('b', 'a', {'a': 0, 'b': 1}, pushed, {}, {}) is later


@pytest.mark.parametrize('between', [None, 'another type', 'disputed', 'the kept one disputed'])
@pytest.mark.parametrize('lost', [False, True])
def test_AR16_only_what_may_be_a_delivery_dates_the_one_that_is_kept(desk, between, lost):
    """Another publication about the same revision does not make a later assessment look older than what was kept."""
    dispatch = desk.host.dispatch(1, 'architect')
    desk.register(dispatch, 'architectural_review')
    then = datetime.now(timezone.utc) - timedelta(seconds=4)

    def publishes(kind, after, *by, **more):
        at = then + timedelta(seconds=after)
        ref = desk.pull.report(kind, **more)
        desk.pull.comments[-1]['createdAt'] = at.strftime('%Y-%m-%dT%H:%M:%SZ')
        for who in by:
            desk.host.publish(who, desk.pull, at=at)
        return ref
    initial = publishes('architectural-review', 0, dispatch)
    if between == 'the kept one disputed':
        desk.track(dispatch)
        other = desk.host.dispatch(2, 'architect', directory='/w/2')
        desk.register(other, 'architectural_review')
        desk.host.publish(other, desk.pull, at=then)
        desk.track(other)
    if between == 'another type':
        publishes('architectural-reassessment', 3, dispatch, references=[supersedes(initial)])
    if between == 'disputed':
        other = desk.host.dispatch(2, 'architect', directory='/w/2')
        desk.register(other, 'architectural_review')
        desk.track(dispatch)
        publishes('architectural-review', 3, dispatch, other)
        desk.track(other)
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == H1
    if lost:
        desk.pull.comments.clear()  # what it was kept from is not there any more: its date is still known
    desk.pull.head = H2
    publishes('architectural-review', 2, dispatch)
    after = desk.track(dispatch)['observation']['snapshots']
    assert (after['delivered']['head'], after['applies_to_current']) == (H2, True)


def test_AR16_a_report_of_no_delivery_dates_none(desk):
    """Of the type that is asked, and telling that it is blocked."""
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    then = datetime.now(timezone.utc) - timedelta(seconds=4)
    pushes(desk, dispatch, H2)

    def publishes(after, **more):
        at = then + timedelta(seconds=after)
        desk.pull.report('implementation-report', **more)
        desk.pull.comments[-1]['createdAt'] = at.strftime('%Y-%m-%dT%H:%M:%SZ')
        desk.host.publish(dispatch, desk.pull, at=at)
        return desk.track(dispatch)['observation']['snapshots']['delivered']
    assert publishes(0) == publishes(3, delivery={'state': 'BLOCKED', 'ci': 'PASSED'}) == {'head': H2, 'base': BASE, 'source': 'git'}
    desk.pull.base = H3
    assert publishes(2) == {'head': H2, 'base': H3, 'source': 'git'}


def test_AR14_an_answer_that_may_be_of_something_else_is_of_no_push(desk):
    """One push and the answers of more: the rest is something that was only read."""
    dispatch = one_step(desk, (F, ONE), answer=''.join(moves(F, ONE, F)))
    result = desk.track(dispatch)
    assert result['observation']['snapshots']['delivered'] is None
    assert not any(r['link']['strength'] == 'confirmed' for r in evaluation(result)['evidence'].values())


HERE = f'https://github.com/{REPO}'


@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
@pytest.mark.parametrize('remote, fork, proven', [
    (HERE, None, True), (f'{HERE}.git/', None, True), (f'https://x-access-token:t@github.com/{REPO}.git', None, True),
    (HERE.upper().replace('HTTPS', 'https'), None, True), (f'ssh://git@github.com/{REPO}.git', None, True),
    (f'ssh://git@ssh.github.com:443/{REPO}', None, True), (f'github.com:{REPO}', None, True),
    (f'git@work:{REPO}.git', None, False), (f'/srv/{REPO}.git', None, False), (f'https://github.com.evil.example/{REPO}', None, False),
    (f'https://evil.example/github.com/{REPO}', None, False),
    ('https://github.com/Some-One/project', 'Some-One/project', True), (HERE, 'Some-One/project', False),
    ('https://github.com/Some-One/project', None, False), (HERE, '', False), ('https://github.com/Some-One/project', '', False)])
def test_AR14_a_push_advances_the_pr_only_where_its_branch_is(desk, runtime_name, remote, fork, proven):
    """``fork``: where the branch of the PR is, if not in its repository; empty if GitHub does not tell any more."""
    if fork is not None:
        owner, _, name = fork.partition('/')
        desk.pull.fork = {'isCrossRepository': True, 'headRepositoryOwner': {'login': owner} if owner else None,
                          'headRepository': {'name': name} if name else None}
    dispatch = desk.host.dispatch(1, 'developer', runtime=runtime_name)
    desk.register(dispatch)
    desk.host.say(dispatch, command='git push', answer=f'To {remote}\n   {H1[:8]}..{H2[:8]}  {BRANCH} -> {BRANCH}\n')
    desk.commits[:], desk.pull.head = [H2], H2
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert (result['state'], result['observation']['objective']['status']) == (
        ('committed', 'proven') if proven else ('worker_completed', 'unproven'))
    assert result['observation']['delivery']['status'] == 'confirmed'  # the report is its own all the same


LINE = f'   {H1[:8]}..{H2[:8]}  {BRANCH} -> {BRANCH}\n'
TO, ELSE = f'To {HERE}\n', 'To https://github.com/o/other\n'


@pytest.mark.parametrize('before, command, answer, proven', [
    # Which push an answer is of: the one in its place, if there is one for each.
    (None, f'git push --dry-run origin {BRANCH} && git push origin {BRANCH}', TO + LINE + TO + LINE, True),
    (None, f'git push --dry-run origin {BRANCH}; git push origin {BRANCH}', TO + LINE, False),
    (None, f'git push --dry-run mirror {BRANCH} && git push origin {BRANCH}', ELSE + LINE + TO + LINE, True),
    (None, f'git push -fn origin {BRANCH} && git push origin other', TO + LINE + TO + LINE.replace(BRANCH, 'other'), False),
    (None, f'git push origin {BRANCH} --dry-run', TO + LINE, False),
    (None, f'cat push.log; git push origin other', TO + LINE, False),
    (None, f'git stash push; git push origin {BRANCH}', TO + LINE, True),
    (None, f'git fetch && git push', f'From github.com:{REPO}\n{LINE}Everything up-to-date\n', False),
    (None, f'git push -o ci.skip --force-with-lease origin +HEAD:refs/heads/{BRANCH} 2>&1 | tail -3', TO + LINE, True),
    (None, 'for b in a b; do git push origin $b; done', TO + LINE + TO + LINE.replace(BRANCH, 'other'), True),
    # The line of the remote was cut, and the session tells where the one it names is.
    (None, 'git push origin HEAD 2>&1 | tail -1', LINE, False),
    (f'origin\t{HERE}.git (fetch)\norigin\t{HERE}.git (push)\n', 'git push origin HEAD 2>&1 | tail -1', LINE, True),
    ('origin\thttps://github.com/o/other (push)\n', 'git push origin HEAD 2>&1 | tail -1', LINE, False),
    (f'origin\t{HERE} (push)\norigin\thttps://github.com/o/other (push)\n', 'git push origin HEAD | tail -1', LINE, False),
    (None, f'git push {HERE} HEAD:{BRANCH} 2>&1 | tail -1', LINE, True),
])
def test_AR14_an_answer_counts_for_the_push_it_is_of(desk, before, command, answer, proven):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    if before:
        desk.host.say(dispatch, command='git remote -v', answer=before)
    desk.host.say(dispatch, command=command, answer=answer)
    desk.commits[:], desk.pull.head = [H2], H2
    desk.host.finish(dispatch, 'failed')
    result = desk.track(dispatch)
    assert leaf(result, 'head_advanced@0')['satisfaction'] is (True if proven else None)
    assert result['state'] == 'worker_completed'


def test_AR14_a_shortened_revision_is_the_only_one_it_may_be(desk):
    """Of all that were ever seen: that one of them is not in the PR any more does not make it the other."""
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    mine, not_mine = ('12345678' + c * 32 for c in 'ab')
    desk.host.say(dispatch, command='git push', answer=TO + LINE.replace(H2[:8], mine[:8]))
    desk.commits[:], desk.pull.head = [mine, not_mine], not_mine
    record = evaluation(desk.track(dispatch))['evidence']['revision:12345678']
    assert record['link'] == {'strength': 'associated', 'how': 'pushed', 'candidates': [mine, not_mine]}
    desk.commits[:] = [not_mine]
    for gone in (False, True):
        if gone:
            desk.host.sessions.clear()
        result = desk.track(dispatch)
        assert leaf(result, 'head_advanced@0')['satisfaction'] is None and result['observation']['snapshots']['delivered'] is None
        assert evaluation(result)['evidence']['revision:12345678']['link']['candidates'] == [mine, not_mine]


def test_AR14_a_correction_records_it_too(desk):
    desk.pull.report('implementation-report')
    desk.pull.report('technical-review', [finding('RV-01')])
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, 'correction', '--finding', desk.next()['findings']['items'][0]['key'])
    desk.host.say(dispatch, command='git push', answer=TO + LINE)
    result = desk.track(dispatch)  # H2 is not in the PR
    assert evaluation(result)['evidence'][f'revision:{H2[:8]}']['link'] == {'strength': 'associated', 'how': 'pushed', 'candidates': []}
    assert result['observation']['snapshots']['delivered'] is None
    desk.commits[:], desk.pull.head = [H2], H2  # and now it is known which one it was
    result = desk.track(dispatch)
    assert result['observation']['snapshots']['delivered']['head'] == H2
    assert [ref for ref, r in evaluation(result)['evidence'].items() if r['kind'] == 'revision'] == [f'revision:{H2}']


def test_AR14_a_commit_that_git_shortened_to_what_two_begin_with_is_not_known_to_be_made(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    heads = ['12345678' + c * 32 for c in 'ab']
    desk.host.say(dispatch, command='git commit -m x', answer=f'[{BRANCH} {heads[0][:8]}] x')
    desk.commits[:], desk.pull.head = heads, heads[1]
    assert leaf(desk.track(dispatch), 'head_advanced@0')['satisfaction'] is None


@pytest.mark.parametrize('command, answer, code, state', [
    ('ls', '', 0, 'failed'),
    ('git stash push', 'Saved working directory\n', 0, 'failed'),
    (f'git push origin {BRANCH}', 'fatal: unable to access\n', 1, 'failed'),
    (f'git push origin {BRANCH}', 'Everything up-to-date\n', 0, 'failed'),
    (f'git push origin {BRANCH}', TO + f' ! [rejected]        {BRANCH} -> {BRANCH} (fetch first)\n', 1, 'failed'),
    (f'git push --dry-run origin {BRANCH}', TO + LINE, 0, 'failed'),
    ('git push origin other', TO + LINE.replace(BRANCH, 'other'), 0, 'failed'),
    (f'git push mirror {BRANCH}', ELSE + LINE, 0, 'failed'),
    # It was moved, but to what: git shortens it, and it is not in the PR any more.
    (f'git push origin {BRANCH}', TO + LINE, 0, 'worker_completed'),
    (f'git push origin {BRANCH}', TO + f' * [new branch]      {BRANCH} -> {BRANCH}\n', 0, 'worker_completed'),
    # It may have been moved, and nothing tells.
    (f'git push -q origin {BRANCH}', '', 0, 'worker_completed'),
    (f'git push origin {BRANCH} | head -1', TO, 0, 'worker_completed'),
    (f'git push --dry-run origin {BRANCH}; git push origin {BRANCH}', TO + LINE, 0, 'worker_completed'),
    (f'git push origin {BRANCH}', f'To git@work:{REPO}\n' + LINE, 0, 'worker_completed'),
])
@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
def test_AR15_nothing_was_advanced_only_if_every_push_tells_so(desk, runtime_name, command, answer, code, state):
    """The PR is where it started, which does not say that it was always there."""
    dispatch = desk.host.dispatch(1, 'developer', runtime=runtime_name)
    desk.register(dispatch)
    desk.host.say(dispatch, command=command, answer=answer, code=code)
    desk.host.finish(dispatch, 'failed')
    result = desk.track(dispatch)
    assert result['state'] == state
    assert leaf(result, 'head_advanced@0')['satisfaction'] is (False if state == 'failed' else None)
    assert leaf(result, 'report_published@1')['absent'] is True  # which is another matter


FORCED = f' + {H1[:8]}...{H2[:8]} {BRANCH} -> {BRANCH} (forced update)\n'
OTHER = LINE.replace(BRANCH, 'other')
REFUSED = f' ! [rejected]        HEAD -> {BRANCH} (fetch first)\n'
DROPPED = ('error: RPC failed; curl 52 Empty reply from server\nsend-pack: unexpected disconnect while reading sideband packet\n'
           'fatal: the remote end hung up unexpectedly\n')


@pytest.mark.parametrize('command, answer, proven', [
    # Git tells of a branch and of a tag by the same short name; only by force does it move a tag.
    (f'git push --force origin HEAD:refs/heads/{BRANCH}', TO + FORCED, True),
    # Without a destination, ``remote.origin.push`` may send it to the tag, though nobody showed it.
    (f'git push --force origin refs/heads/{BRANCH}', TO + FORCED, False),
    (f'git push --force origin heads/{BRANCH}', TO + FORCED, False),
    (f'git push origin refs/heads/{BRANCH}', TO + LINE, True),
    (f'git push --force origin {H2}:refs/heads/{BRANCH}', TO + FORCED, True),
    ('git push', TO + LINE, True),
    (f'git push origin HEAD:{BRANCH}', TO + LINE, True),
    ('git push --force origin HEAD', TO + FORCED, True),
    ('git push --force --all origin', TO + FORCED, True),
    ('git push --force origin "HEAD:refs/heads/$B"', TO + FORCED, True),
    ('git push --force origin "refs/heads/$B"', TO + FORCED, False),
    (f'git push origin {BRANCH}', TO + LINE, True),
    (f'git push --tags origin {BRANCH}', TO + LINE, True),
    ('git push origin "refs/$KIND/topic"', TO + LINE, True),
    ('git push --force origin topic:HEAD', TO + FORCED, False),
    (f'git push --force origin {BRANCH}', TO + FORCED, False),
    (f'git push origin +{BRANCH}', TO + FORCED, False),
    # The remote may have only the tag by now, and the configuration may send the branch to it.
    (f'git push --force origin HEAD:{BRANCH}', TO + FORCED, False),
    (f'git push --force origin {H2}:{BRANCH}', TO + FORCED, False),
    ('git push --force', TO + FORCED, False),
    ('git push --force origin', TO + FORCED, False),
    (f'git -c remote.origin.push=refs/heads/{BRANCH}:refs/tags/{BRANCH} push --force origin refs/heads/{BRANCH}', TO + FORCED, False),
    (f'git config remote.origin.push refs/heads/{BRANCH}:refs/tags/{BRANCH}; git push --force origin heads/{BRANCH}', TO + FORCED, False),
    (f'git config remote.origin.push refs/tags/{BRANCH}; git push --force origin HEAD', TO + FORCED, True),
    (f'git config remote.origin.push refs/tags/{BRANCH}; git push --force origin HEAD:refs/heads/{BRANCH}', TO + FORCED, True),
    (f'git config remote.origin.pushurl {HERE}; git push --force origin HEAD:refs/heads/{BRANCH}', TO + FORCED, True),
    (f'git push --force origin refs/tags/{BRANCH}', TO + FORCED, False),
    (f'git push --force origin HEAD:refs/tags/{BRANCH}', TO + FORCED, False),
    (f'git push --force origin tags/{BRANCH}', TO + FORCED, False),
    (f'git push --force origin tag {BRANCH}', TO + FORCED, False),
    ("git push --force origin 'refs/tags/*'", TO + FORCED, False),
    ("git push --force origin 'refs/*:refs/*'", TO + FORCED, False),
    ('git push --force origin "$REF"', TO + FORCED, False),
    ('git push --force origin "$(git describe --all)"', TO + FORCED, False),
    ('git push --force --tags origin', TO + FORCED, False),
    (f'git push --force --tags origin refs/heads/{BRANCH}', TO + FORCED, False),
    (f'git push --force origin refs/heads/{BRANCH} refs/tags/{BRANCH}', TO + FORCED, False),
    ('git push --mirror origin', TO + FORCED, False),
    # The answer may be that of the push of the tag, as the other one gave none.
    (f'git push -q origin HEAD:refs/heads/{BRANCH}; git push -f origin refs/tags/{BRANCH}', TO + FORCED, False),
    (f'git push -f origin refs/tags/{BRANCH} && git push -f origin HEAD:refs/heads/{BRANCH}', TO + FORCED + TO + FORCED, True),
])
@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
def test_AR14_a_tag_of_the_same_name_is_not_the_branch(desk, runtime_name, command, answer, proven):
    """Somebody else took the PR to the same revision, and the report of this operation is its own all the same."""
    dispatch = desk.host.dispatch(1, 'developer', runtime=runtime_name)
    desk.register(dispatch)
    desk.host.say(dispatch, command=command, answer=answer)
    desk.commits[:], desk.pull.head = [H2], H2
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert (result['state'], result['observation']['objective']['status']) == (
        ('committed', 'proven') if proven else ('worker_completed', 'unproven'))
    assert result['observation']['delivery']['status'] == 'confirmed'


def answered(*told):
    """What the pushes of a session of (command, answer), one after the other, are known to have moved."""
    session = transcript.Session('s', [transcript.Step(n, command, n + .5, answer, True) for n, (command, answer) in enumerate(told)])
    pushes, whole = session.pushes(BRANCH, REPO)
    return [p.new for p in pushes], whole


@pytest.mark.parametrize('between, proven', [
    (None, True), (('git status', 'clean\n'), True),
    ((f'git push origin :{BRANCH}', f'To {HERE}\n - [deleted]         {BRANCH}\n'), False),
    ((f'git push -q origin --delete {BRANCH}', ''), False), ((f'git push -q origin :refs/heads/{BRANCH}', ''), False),
    (('./clean.sh', f'To {HERE}\n - [deleted]         {BRANCH}\n'), False)])
def test_AR14_a_short_destination_is_the_branch_that_a_push_had_left_there(between, proven):
    """Git refuses it if there is a tag too, so it was the tag only if the branch was not there any more."""
    first, then = (f'git push origin HEAD:{BRANCH}', TO + LINE), (f'git push -f origin HEAD:{BRANCH}', moves(ONE, start=H2)[0])
    found, whole = answered(*filter(None, (first, between, then)))
    assert found == ([H2[:8], ONE[:8]] if proven else [H2[:8]]) and (whole or not proven)


def test_AR14_what_comes_later_or_from_elsewhere_does_not_tell_what_a_short_destination_was():
    forced = (f'git push -f origin HEAD:{BRANCH}', moves(ONE, start=H2)[0])
    assert answered(forced, (f'git push origin HEAD:{BRANCH}', TO + LINE)) == ([H2[:8]], False)
    assert answered((f'git push origin HEAD:{BRANCH}', TO + LINE.replace(H2[:8], F[:8])), forced) == ([F[:8]], False)
    # A name alone is that of the local repository, so the branch that is at the remote tells nothing.
    assert answered((f'git push origin HEAD:{BRANCH}', TO + LINE), (f'git push -f origin {BRANCH}', forced[1])) == ([H2[:8]], False)


def test_AR14_the_configuration_may_have_been_told_at_any_time():
    push = ('git push origin other', TO + LINE.replace(BRANCH, 'other', 1))
    assert answered(push) == ([], False)  # nothing tells how that push could have moved the branch
    for told in (f'remote.origin.push=refs/heads/{BRANCH}:refs/tags/{BRANCH}\n', f'[remote "origin"]\n\tpush = refs/heads/{BRANCH}:refs/tags/{BRANCH}\n'):
        told = told.replace(f'refs/heads/{BRANCH}:refs/tags/', 'refs/heads/other:refs/heads/')
        assert answered(push, ('git config -l', told)) == ([H2[:8]], True)


@pytest.mark.parametrize('command, answer, code, state', [
    # It answers as a push of the branch does, and no push of it is known.
    (f'git -c alias.send=push send origin HEAD:refs/heads/{BRANCH}', TO + LINE, 0, 'worker_completed'),
    ('./publish.sh', TO + LINE, 0, 'worker_completed'), ('./publish.sh && false', TO + LINE, 1, 'worker_completed'),
    ('./publish.sh', TO + FORCED, 0, 'worker_completed'), ('./publish.sh | tail -1', LINE, 0, 'worker_completed'),
    ('./publish.sh', TO + f' * [new branch]      HEAD -> {BRANCH}\n', 0, 'worker_completed'),
    ('./publish.sh', TO + REFUSED.replace('rejected', 'remote failure'), 1, 'worker_completed'),
    ('./publish.sh', DROPPED + 'Everything up-to-date\n', 1, 'worker_completed'),
    ('./publish.sh | head -1', TO, 0, 'worker_completed'), ('./publish.sh | head -2', TO + OTHER, 0, 'worker_completed'),
    ('./publish.sh', f'To git@work:{REPO}\n' + LINE, 0, 'worker_completed'),
    ('git push origin other; ./publish.sh', TO + OTHER + TO + LINE, 0, 'worker_completed'),
    ('git push -q origin other; ./publish.sh', TO + LINE, 0, 'worker_completed'),
    ('git push -q origin other; ./publish.sh', TO + f' * [new branch]      HEAD -> {BRANCH}\n', 0, 'worker_completed'),
    (f'git push --dry-run origin {BRANCH}; ./publish.sh', TO + LINE + TO + LINE, 0, 'worker_completed'),
    (f'git push origin {BRANCH}; ./publish.sh', TO + REFUSED + TO + LINE, 0, 'worker_completed'),
    # It tells that the branch was not moved, or of something else.
    ('./publish.sh', TO + REFUSED, 1, 'failed'), ('./publish.sh', 'Everything up-to-date\n', 0, 'failed'),
    ('./publish.sh', TO + OTHER, 0, 'failed'), ('./publish.sh', ELSE + LINE, 0, 'failed'),
    ('git push origin other | head -1', TO, 0, 'failed'),
    ('git fetch', f'From {HERE}\n{LINE}', 0, 'failed'), ('git fetch', f' * [new branch]      {BRANCH} -> origin/{BRANCH}\n', 0, 'failed'),
    ('ls -l', 'lrwxr-xr-x  1 a  b  3 Dec 16 10:00 one -> other\n', 0, 'failed'),
    ('./steps.sh', 'To continue\n', 0, 'worker_completed'),  # and it does not tell what it ran
])
@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
def test_AR15_the_answer_of_a_push_that_is_not_known_is_no_absence(desk, runtime_name, command, answer, code, state):
    dispatch = desk.host.dispatch(1, 'developer', runtime=runtime_name)
    desk.register(dispatch)
    desk.host.say(dispatch, command=command, answer=answer, code=code)
    desk.host.finish(dispatch, 'failed')
    result = desk.track(dispatch)
    effect = leaf(result, 'head_advanced@0')
    assert (result['state'], effect['absent']) == (state, state == 'failed')
    assert effect['satisfaction'] is (False if state == 'failed' else None)  # nor does it prove anything


PUSH = f'git push origin HEAD:refs/heads/{BRANCH}'
WHERE = ('git remote -v', f'origin\t{HERE} (push)\n')
TAIL = (PUSH + ' | tail -1', LINE)  # the line that tells the remote was cut


@pytest.mark.parametrize('told, proven', [
    ((WHERE, TAIL), True), (((f'git remote add origin {HERE}', ''), TAIL), True),
    ((('cd /w && git remote -v', WHERE[1]), (f'cd /w && {TAIL[0]}', LINE)), True),
    # It was told, or set, only later.
    ((TAIL, WHERE), False), ((TAIL, (f'git remote set-url origin {HERE}', '')), False), ((TAIL, (f'git remote add origin {HERE}', '')), False),
    ((TAIL, ('git remote -v', 'origin\thttps://github.com/backup/mirror (push)\n')), False),
    # Something may have changed it in between, or it is of another directory.
    ((WHERE, ('git remote set-url origin "$URL"', ''), TAIL), False), ((WHERE, ('git remote rename backup origin', ''), TAIL), False),
    ((WHERE, ('git config remote.origin.pushurl https://github.com/backup/mirror', ''), TAIL), False),
    ((WHERE, (f'cd ../other && {TAIL[0]}', LINE)), False), ((WHERE, (TAIL[0].replace('git', 'git -C ../other', 1), LINE)), False)])
def test_AR14_where_a_remote_went_is_what_had_been_told_by_then(told, proven):
    assert answered(*told) == (([H2[:8]], True) if proven else ([], False))


@pytest.mark.parametrize('command, proven', [
    (f'git push -o no-ci origin HEAD:{BRANCH}', True), (f'git push -ono-ci origin HEAD:{BRANCH}', True),
    (f'git push --dry-run --no-dry-run origin HEAD:{BRANCH}', True), (f'B={BRANCH}; git push origin "$B"', True),
    ('git push origin "$(git branch --show-current)"', True), ('git push -u origin $(git branch --show-current)', True),
    (f'git push -qn origin HEAD:{BRANCH}', False), (f'git push -fn origin HEAD:{BRANCH}', False),
    (f'git push --dry origin HEAD:{BRANCH}', False), (f'git push --no-dry-run -n origin HEAD:{BRANCH}', False),
    # Nothing tells whether it was one.
    (f'git push $FLAGS origin HEAD:{BRANCH}', None), (f'git push "$FLAGS" origin HEAD:{BRANCH}', None),
    (f'F=--dry-run; git push $F origin HEAD:{BRANCH}', None), (f'F=; git push $F origin HEAD:{BRANCH}', None),
    (f'for f in -n -v; do git push $f origin HEAD:{BRANCH}; done', None), (f'git push `cat flags` origin HEAD:{BRANCH}', None)])
def test_AR15_a_rehearsal_is_one_only_if_it_was_told(command, proven):
    assert answered((command, TO + LINE)) == {True: ([H2[:8]], True), False: ([], True), None: ([], False)}[proven]


@pytest.mark.parametrize('command, whole', [
    # It may have pushed, and told nothing.
    (f'git -c alias.send=push send -q origin HEAD:{BRANCH}', False), ('git pu', False), ('git $DO -q origin', False),
    ('./publish.sh', False), ('bash scripts/publish.sh -q', False), ('. ./publish.sh', False), ('python publish.py', False),
    ('./publish.sh > out.txt 2>&1', False), ('./publish.sh | tail -1', False), ('$PUBLISH', False), ('make publish', False), ('npm run publish', False),
    (f'bash -c "git push -q origin HEAD:{BRANCH}"', False), (f"eval 'git push -q origin {BRANCH}'", False),
    (f'git send-pack --quiet origin {BRANCH}', False), (f'gh api -X PATCH repos/{REPO}/git/refs/heads/{BRANCH} -f sha={H2}', False),
    (f'gh pr update-branch {PR}', False), (f'OUT="$(git push -q origin HEAD:{BRANCH} 2>&1)"', False),
    ("gh api graphql -f query='mutation { updateRef(input: $i) { id } }'", False),
    # It can be read whole, or is a tool of its own.
    ('git status --short', True), ('git -C sub log -1', True), ('git commit -m "make it git push again"', True), ('python -m pytest -q', True),
    ('.venv/bin/python -m pytest', True), ('/usr/bin/git status', True), ("python - <<'E'\nprint(1)\nE", True), ('bash -c "ls -l"', True),
    (f'gh api repos/{REPO}/git/refs/heads/{BRANCH}', True), ('rg push src | head', True)])
def test_AR15_a_silent_command_that_hides_what_it_ran_shows_no_absence(command, whole):
    assert answered((command, '')) == ([], whole)


@pytest.mark.parametrize('tool, given, whole', [
    ('bash', {'command': 'ls', 'description': './publish.sh', 'workdir': '/w/repo'}, True),
    ('edit', {'path': 'scripts/publish.sh', 'text': './publish.sh'}, True), ('read', {'path': 'scripts/publish.sh'}, True),
    ('bash', {'command': './publish.sh', 'description': 'List'}, False), ('task', {'prompt': 'publish it'}, False)])
def test_AR15_what_only_describes_a_command_is_not_run(tool, given, whole):
    step = transcript.Step(0, transcript.strings(given), 1, '', True, **transcript.execution(tool, given))
    assert transcript.Session('s', [step]).pushes(BRANCH, REPO) == ([], whole)


@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
@pytest.mark.parametrize('command, answer, state', [
    (f'git -c alias.send=push send -q origin HEAD:refs/heads/{BRANCH}', '', 'worker_completed'), ('./publish.sh', '', 'worker_completed'),
    (f'git push $FLAGS origin HEAD:{BRANCH}', TO + LINE, 'worker_completed'), ('git status --short', '', 'failed')])
def test_AR15_nothing_told_does_not_fail_an_operation(desk, runtime_name, command, answer, state):
    dispatch = desk.host.dispatch(1, 'developer', runtime=runtime_name)
    desk.register(dispatch)
    desk.host.say(dispatch, command=command, answer=answer)
    desk.host.finish(dispatch, 'failed')
    result = desk.track(dispatch)
    assert (result['state'], leaf(result, 'head_advanced@0')['absent']) == (state, state == 'failed')


@pytest.mark.parametrize('command, answer, code, state', [
    # What the remote said of the branch, or that git never reached it, however the command ended.
    (f'git push origin HEAD:{BRANCH}', TO + REFUSED, 1, 'failed'),
    (f'git push origin {BRANCH}', TO + REFUSED, 1, 'failed'),
    (f'git push origin HEAD:{BRANCH} | tail -2', REFUSED, 0, 'failed'),
    (f'git push origin HEAD:{BRANCH}', TO + REFUSED.replace('rejected', 'remote rejected'), 1, 'failed'),
    (f'git push origin {BRANCH} && false', 'Everything up-to-date\n', 1, 'failed'),
    (f'git push --force origin refs/tags/{BRANCH}', TO + FORCED, 0, 'failed'),
    (f'git push --force origin tag {BRANCH}', TO + FORCED, 0, 'failed'),
    ('git push --tags origin && false', '', 1, 'failed'),
    (f'git push origin {BRANCH}', "fatal: unable to access 'https://github.com/o/r/': Could not resolve host: github.com\n", 128, 'failed'),
    (f'git push origin {BRANCH}', "fatal: could not read Username for 'https://github.com': terminal prompts disabled\n", 128, 'failed'),
    (f'git push origin {BRANCH} other', TO + OTHER, 0, 'failed'),
    (f'git push origin {BRANCH} other', TO + ' * [new branch]      other -> other\n', 0, 'failed'),
    # Nothing tells that it was not moved.
    (f'git push --quiet origin HEAD:{BRANCH} && false', '', 1, 'worker_completed'),
    (f'git push -q origin HEAD:{BRANCH}; pytest', '1 failed\n', 1, 'worker_completed'),
    (f'git push --quiet origin HEAD:{BRANCH}', DROPPED, 1, 'worker_completed'),
    (f'git push origin HEAD:{BRANCH}', DROPPED + 'Everything up-to-date\n', 1, 'worker_completed'),  # and the remote may have it
    (f'git push origin HEAD:{BRANCH}', DROPPED.split('fatal')[0] + 'Everything up-to-date\n', 1, 'worker_completed'),
    (f'git push origin HEAD:{BRANCH} 2>&1 | tail -1', 'Everything up-to-date\n', 0, 'worker_completed'),
    (f'git push origin HEAD:{BRANCH}', TO + REFUSED.replace('rejected', 'remote failure'), 1, 'worker_completed'),
    (f'git push origin HEAD:{BRANCH} HEAD:other', TO + REFUSED.replace(BRANCH, 'other'), 1, 'worker_completed'),
    (f'git push origin {BRANCH} other | head -2', TO + OTHER, 0, 'worker_completed'),
    (f'git push origin {BRANCH} other', OTHER, 0, 'worker_completed'),  # part of the answer is missing
    (f'git push origin {BRANCH} other', TO + OTHER, 1, 'worker_completed'),  # or may be
    (f'git push --tags origin {BRANCH} | grep rejected', REFUSED, 0, 'worker_completed'),
    (f'git push --tags origin HEAD:{BRANCH} | grep rejected', REFUSED, 0, 'worker_completed'),
    (f'git push -q origin HEAD:{BRANCH}; git push origin HEAD:{BRANCH}', TO + REFUSED, 1, 'worker_completed'),
    (f'until git push -q origin HEAD:{BRANCH}; do sleep 1; done; false', TO + REFUSED, 1, 'worker_completed'),
    (f'git fetch; git push -q origin HEAD:{BRANCH}; false', "fatal: unable to access 'https://github.com/o/r/'\n", 1, 'worker_completed'),
    (f'git push --force origin {BRANCH}', TO + FORCED, 0, 'worker_completed'),
    ('git push origin "$(git branch --show-current)" && false', '', 1, 'worker_completed'),
])
@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
def test_AR15_how_a_command_ended_does_not_tell_what_its_push_did(desk, runtime_name, command, answer, code, state):
    """The PR is back where it started before the first observation."""
    dispatch = desk.host.dispatch(1, 'developer', runtime=runtime_name)
    desk.register(dispatch)
    desk.host.say(dispatch, command=command, answer=answer, code=code)
    desk.host.finish(dispatch, 'failed')
    result = desk.track(dispatch)
    effect = leaf(result, 'head_advanced@0')
    assert (result['state'], effect['absent']) == (state, state == 'failed')
    assert effect['satisfaction'] is (False if state == 'failed' else None)


@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
def test_AR15_what_the_remote_confirmed_stands_if_the_command_failed_later(desk, runtime_name):
    dispatch = desk.host.dispatch(1, 'developer', runtime=runtime_name)
    desk.register(dispatch)
    desk.host.say(dispatch, command=f'git push origin {BRANCH} && false', answer=TO + LINE.replace(H2[:8], H2), code=1)
    desk.host.finish(dispatch, 'failed')
    result = desk.track(dispatch)
    advanced = leaf(result, 'head_advanced@0')
    assert (result['state'], advanced['satisfaction'], advanced['applicability']) == ('worker_completed', True, 'historical')
    assert result['observation']['snapshots']['delivered']['head'] == H2


def test_AR15_where_the_branch_was_is_not_known_once_the_fork_is_gone(desk):
    desk.pull.fork = {'isCrossRepository': True, 'headRepositoryOwner': None, 'headRepository': None}
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.host.say(dispatch, command='git push', answer=ELSE + LINE)
    desk.host.finish(dispatch, 'failed')
    assert desk.track(dispatch)['state'] == 'worker_completed'


def test_AR15_without_the_session_nothing_tells_that_it_was_not_advanced(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.host.finish(dispatch, 'failed')
    session = desk.host.sessions.pop(dispatch)
    result = desk.track(dispatch)
    assert result['state'] == 'worker_completed' and leaf(result, 'head_advanced@0')['reasons'] == ['pushes_not_all_seen']
    desk.host.sessions[dispatch] = session  # it is not settled: it is judged again
    assert desk.track(dispatch)['state'] == 'failed'


@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
def test_AR15_a_revision_that_left_the_pr_before_the_first_reading_was_delivered(desk, runtime_name):
    """Its whole name is told by the session, not by the answer, which shortens it."""
    dispatch = desk.host.dispatch(1, 'developer', runtime=runtime_name)
    desk.register(dispatch)
    desk.host.say(dispatch, command='git rev-parse HEAD', answer=F + '\n')
    desk.host.say(dispatch, command=f'git push origin {BRANCH}', answer=TO + LINE.replace(H2[:8], F[:8]))
    desk.host.finish(dispatch, 'failed')
    result = desk.track(dispatch)
    advanced, after = leaf(result, 'head_advanced@0'), result['observation']['snapshots']
    assert result['state'] == 'worker_completed' and advanced['satisfaction'] is True and advanced['applicability'] == 'historical'
    assert (after['delivered']['head'], after['current']['head'], after['applies_to_current']) == (F, H1, False)


def overlapped(desk, *moved, runtime_name='opencode'):
    """Pushes that ran at the same time: (revision it was at, revision it goes to), in the order they began."""
    dispatch = desk.host.dispatch(1, 'developer', runtime=runtime_name)
    desk.register(dispatch)
    then = datetime.now(timezone.utc) - timedelta(seconds=9)
    for n, (old, new) in enumerate(moved):
        desk.host.say(dispatch, command=f'git push -f origin {new}:refs/heads/{BRANCH}', answer=moves(new, start=old)[0], at=then + timedelta(seconds=n), took=8000)
    desk.commits[:], desk.pull.head = [ONE, ZERO, F], F
    return dispatch, then


@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
@pytest.mark.parametrize('moved, last', [
    ([(F, ONE), (H1, F)], ONE), ([(H1, F), (F, ONE)], ONE), ([(ZERO, ONE), (H1, F), (F, ZERO)], ONE), ([(ONE, F), (H1, ONE)], F),
    ([(H1, F), (H1, ONE)], None), ([(F, ONE), (ONE, F)], None), ([(H1, F), (ZERO, ONE)], None)])
def test_AR11_pushes_that_overlap_go_by_what_each_one_moved(desk, runtime_name, moved, last):
    dispatch, then = overlapped(desk, *moved, runtime_name=runtime_name)
    first = desk.track(dispatch)
    delivered = first['observation']['snapshots']['delivered']
    assert (delivered or {}).get('head') == last
    records = {ref: r for ref, r in evaluation(first)['evidence'].items() if r['kind'] == 'revision'}
    assert last or not any('pushed_after' in r for r in records.values())
    # And that is remembered, with no session and with one that tells nothing or only one of them.
    session = desk.host.sessions.pop(dispatch)
    for file in desk.host.pi.rglob('*.jsonl'):
        file.unlink()
    assert desk.track(dispatch)['observation']['snapshots']['delivered'] == delivered
    desk.host.sessions[dispatch] = session
    forgets(desk, dispatch)
    for old, new in moved[1:2]:
        desk.host.say(dispatch, command=f'git push -f origin {new}:refs/heads/{BRANCH}', answer=moves(new, start=old)[0], at=then + timedelta(seconds=1), took=8000)
    again = desk.track(dispatch)
    assert again['observation']['snapshots']['delivered'] == delivered
    assert {ref: r for ref, r in evaluation(again)['evidence'].items() if r['kind'] == 'revision'} == records
    other = F if last != F else ONE
    desk.host.say(dispatch, command=f'git push -f origin {other}:refs/heads/{BRANCH}', answer=moves(other, start=last or H1)[0], at=then + timedelta(seconds=20))
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == other


@pytest.mark.parametrize('mine, theirs, later', [
    ({'a': 1}, {}, True), ({}, {'b': 2}, False), ({'a': 1}, {'b': 2}, False), ({'a': 0}, {}, False), ({}, {}, False)])
def test_AR11_what_is_recorded_of_an_overlap_is_of_those_pushes(mine, theirs, later):
    """``a`` was pushed from 1 to 9, and ``b`` from 2 to 8. Told both ways, or of another push of ``a``, it says nothing."""
    pushed = {'a': {'pushed_at': 1, 'pushed_until': 9, 'pushed_after': theirs}, 'b': {'pushed_at': 2, 'pushed_until': 8, 'pushed_after': mine}}
    assert runtime._follows('b', 'a', {'a': 0, 'b': 1}, pushed, {}, {}) is later


def test_AR11_what_was_delivered_stays_if_a_push_overlaps_and_nothing_orders_them(desk):
    dispatch, then = overlapped(desk, (H1, F))
    delivered = desk.track(dispatch)['observation']['snapshots']['delivered']
    assert delivered['head'] == F
    desk.host.say(dispatch, command=f'git push -f origin {ONE}:refs/heads/{BRANCH}', answer=moves(ONE)[0], at=then + timedelta(seconds=1))
    assert desk.track(dispatch)['observation']['snapshots']['delivered'] == delivered


def test_AR11_two_commands_that_began_at_once_are_not_ordered_by_the_turns_of_each(desk):
    then = datetime.now(timezone.utc) - timedelta(seconds=4)
    dispatch = one_step(desk, (F, ONE), at=then)
    desk.commits.extend((H2, H3, ZERO))
    desk.host.say(dispatch, command=' && '.join(f'git push -f origin {h}:{BRANCH}' for h in (H2, H3, ZERO)), answer=''.join(moves(H2, H3, ZERO)), at=then)
    result = desk.track(dispatch)
    assert result['observation']['snapshots']['delivered'] is None
    assert not any('pushed_turn' in r for r in evaluation(result)['evidence'].values())


@pytest.mark.parametrize('kept', [ONE, F])
@pytest.mark.parametrize('seen', [True, False])
def test_AR11_a_record_without_the_order_gets_it_from_the_session_or_stays(desk, kept, seen):
    """It had only the time, and the delivery may have been chosen by the history of the PR."""
    then = datetime.now(timezone.utc) - timedelta(seconds=4)
    dispatch = one_step(desk, (F, ONE), at=then)
    desk.track(dispatch)
    row = raw(desk, dispatch)
    changed = json.loads(row['observation'])
    changed['snapshots']['delivered']['head'] = kept
    for head in (F, ONE):
        del changed['evaluation']['evidence'][f'revision:{head}']['pushed_turn']
    with Journal(desk.path / 'state/journal.db').transaction() as connection:
        connection.execute('update operations set observation=? where operation_id=?', (json.dumps(changed, sort_keys=True), row['operation_id']))
    if not seen:
        forgets(desk, dispatch)
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == (ONE if seen else kept)


@pytest.mark.parametrize('before', [False, True])
def test_AR11_a_quiet_push_of_what_was_made_before_the_last_reading_is_a_delivery(desk, before):
    """No push of them was seen, only one of what came before: the order of the PR is all there is, and counts."""
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    then = datetime.now(timezone.utc) - timedelta(seconds=9)
    if before:
        pushes(desk, dispatch, H2, at=then - timedelta(seconds=1))
        desk.commits.append(H2)
    for n, head in enumerate((ONE, F)):
        creates(desk, dispatch, head, at=then + timedelta(seconds=n))
        desk.commits.append(head)
        desk.pull.head = head
        assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == head


@pytest.mark.parametrize('commits', [[ZERO, ONE, F], [ONE, ZERO, F]])
def test_AR11_the_first_reading_also_goes_by_the_pushes(desk, commits):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    then = datetime.now(timezone.utc) - timedelta(seconds=9)
    creates(desk, dispatch, ZERO, at=then - timedelta(seconds=1))
    for n, head in enumerate((F, ONE)):
        pushes(desk, dispatch, head, at=then + timedelta(seconds=n))
    desk.commits[:], desk.pull.head = commits, F
    assert desk.track(dispatch)['observation']['snapshots']['delivered']['head'] == ONE


@pytest.mark.parametrize('gaps', [(), (None,), (None, None), ('created',), (None, 'created')])
def test_AR11_readings_in_between_do_not_change_since_when_a_delivery_is_known(desk, monkeypatch, gaps):
    """What is read with no session, or with one that only tells who created it, does not make a later push look older."""
    dispatch, delivered, _ = corrects_again(desk, forget=True)
    recorded = raw(desk, dispatch)['updated_at']
    clock = [recorded + 10]
    monkeypatch.setattr(runtime, 'time', SimpleNamespace(time=lambda: clock[0]))
    forgets(desk, dispatch)
    session = desk.host.sessions.pop(dispatch)
    desk.commits[:] = [ONE]
    for gap in gaps:
        if gap:
            desk.host.sessions[dispatch] = session
            desk.host.say(dispatch, command='git commit -m x', answer=f'[{BRANCH} {ONE[:8]}] x')
        result = desk.track(dispatch)
        after, record = result['observation']['snapshots'], evaluation(result)['evidence'][f'revision:{ONE}']
        assert (after['delivered'], after['current']['head'], after['applies_to_current']) == (delivered, F, False)
        assert record['link']['how'] == (gap or 'pushed')
        assert record['seen_at'] == recorded and 'pushed_at' not in record  # known since then, and no push was seen
        clock[0] += 10
    desk.host.sessions[dispatch] = session
    desk.commits[:] = [F]
    pushes(desk, dispatch, F, at=datetime.fromtimestamp(recorded, timezone.utc) - timedelta(seconds=1))
    assert desk.track(dispatch)['observation']['snapshots']['delivered'] == delivered  # it may have been before
    pushes(desk, dispatch, F, at=datetime.fromtimestamp(recorded, timezone.utc) + timedelta(seconds=1))
    result = desk.track(dispatch)
    assert result['observation']['snapshots']['delivered']['head'] == F
    assert evaluation(result)['evidence'][f'revision:{ONE}']['seen_at'] == recorded


def test_AR11_that_a_revision_was_created_is_kept_without_the_session(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.host.say(dispatch, command='git commit -m x', answer=f'[{BRANCH} {H2[:8]}] x')
    desk.deliver(dispatch)
    first = desk.track(dispatch)
    head = first['observation']['snapshots']['delivered']['head']
    record = evaluation(first)['evidence'][f'revision:{head}']
    assert record['link']['how'] == 'created'
    desk.host.sessions.clear()
    assert evaluation(desk.track(dispatch))['evidence'][f'revision:{head}'] == record


def test_AR11_the_push_of_a_revision_first_seen_as_nobodys_is_recorded(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    then = datetime.now(timezone.utc) - timedelta(seconds=3)
    desk.commits.append(F)
    desk.pull.head = F
    assert leaf(desk.track(dispatch), 'head_advanced@0')['attribution'] == 'none'
    pushes(desk, dispatch, F, at=then)
    record = evaluation(desk.track(dispatch))['evidence'][f'revision:{F}']
    assert 'pushed_turn' not in record  # there was only one
    assert record['link']['strength'] == 'confirmed' and abs(record['pushed_at'] - then.timestamp()) < 1


def test_AR11_moving_the_branch_to_where_it_started_delivers_nothing(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    pushes(desk, dispatch, H1)
    assert desk.track(dispatch)['observation']['snapshots']['delivered'] is None


def test_AR11_the_last_review_is_the_last_one_published(desk):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    for head in (H1, H2):
        desk.pull.head = head
        desk.pull.report('technical-review')
        desk.host.publish(dispatch, desk.pull)
        desk.pull.reviews[-1]['submittedAt'] = (datetime.now(timezone.utc) + timedelta(seconds=head == H2)).strftime('%Y-%m-%dT%H:%M:%SZ')
        before = desk.track(dispatch)['observation']['snapshots']
        assert before['delivered']['head'] == head
    desk.pull.reviews.pop()
    assert desk.track(dispatch)['observation']['snapshots'] == before


# --- an answer is of the command that gave it, and a list that was not read is not empty ---------------

FROM_HERE, NAMED = f'origin\t{HERE} (push)\n', f'HEAD:refs/heads/{BRANCH}'
PUSH = f'git push origin {NAMED}'
TAG = TO + FORCED


def after_this(dispatch, desk, command, answer, code=0, **more):
    """The branch is where that command was to leave it, and the report is of this operation."""
    desk.host.say(dispatch, command=command, answer=answer, code=code, **more)
    desk.commits[:], desk.pull.head = [H2], H2
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert result['observation']['delivery']['status'] == 'confirmed'  # its own, whatever is known of the branch
    return result['state'], result['observation']['objective']['status']


PROVEN, UNPROVEN = ('committed', 'proven'), ('worker_completed', 'unproven')


@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
@pytest.mark.parametrize('command, answer, expected', [
    (PUSH, TO + LINE, PROVEN),
    (f'DST=refs/heads/{BRANCH}; git push origin HEAD:$DST', TO + LINE, PROVEN),
    (f'git push --force origin HEAD:refs/tags/{BRANCH} && {PUSH}', TAG + TO + LINE, PROVEN),
    # A silenced push tells of no move: that one was told by a script, or by a fetch whose header was cut.
    (f'git push -q origin {NAMED} && ./release-tag.sh', TAG, UNPROVEN),
    (f'git push -q origin {NAMED}; git fetch --no-tags origin refs/heads/{BRANCH}:refs/heads/{BRANCH} 2>&1 | tail -1', LINE, UNPROVEN),
    # The shell gives the option, or it is taken back.
    (f'PREVIEW=yes; git push ${{PREVIEW:+--dry-run}} origin {NAMED}', TO + LINE, UNPROVEN),
    (f'PREVIEW=yes; git push ${{PREVIEW:+--dry-run}} --no-dry-run origin {NAMED}', TO + LINE, PROVEN),
])
def test_AR14_the_answer_is_of_the_push_that_ran(desk, runtime_name, command, answer, expected):
    dispatch = desk.host.dispatch(1, 'developer', runtime=runtime_name)
    desk.register(dispatch)
    desk.host.say(dispatch, command='git remote -v', answer=FROM_HERE)
    assert after_this(dispatch, desk, command, answer) == expected


REMOTE = ('git remote -v', FROM_HERE)
OF_OTHER = LINE.replace(BRANCH, 'other')


@pytest.mark.parametrize('told, moved', [
    # Something else of the same script may have printed it.
    ([(f'make test && {PUSH}', 'ok\n' + TO + LINE)], True),
    ([(f'python check.py && {PUSH} 2>&1 | tail -3', 'ok\n' + TO + LINE)], True),
    ([REMOTE, (f'python check.py && {PUSH} 2>&1 | tail -1', 'ok\n' + LINE)], True),
    ([(f'{PUSH} > push.log 2>&1; cat push.log', TO + LINE)], True),
    ([(f'{PUSH} > push.log 2>&1; cat before.log', TO + LINE)], False),
    ([(f'{PUSH} 2>/dev/null; ./release.sh', TO + LINE)], False),
    ([(f'./release.sh; git push -q origin {NAMED}', TO + LINE)], False),
    ([(f'{PUSH}; cat before.log', 'fatal: bad config line 3\n' + TO + LINE)], False),
    ([(f'{PUSH} 2>&1 | grep -v To; cat before.log', TO + LINE)], False),
    ([(f'test -f ready && {PUSH}; ./release.sh', TO + LINE)], False),
    ([(f'if test -f ready; then {PUSH}; fi; ./release.sh', TO + LINE)], False),
    ([(f'git push origin HEAD:other {NAMED}; ./release.sh | tail -1', TO + OF_OTHER + LINE)], False),
    # Without its header, a line looks as if it were of the remote before.
    ([REMOTE, (f'git fetch origin && {PUSH} 2>&1 | tail -1', LINE)], True),
    ([REMOTE, (f'( {PUSH}; git fetch origin ) 2>&1 | tail -1', LINE)], False),
    ([REMOTE, (f'git push origin HEAD:other; git push mirror {NAMED} 2>&1 | tail -1', TO + OF_OTHER + LINE)], False),
    ([REMOTE, (f'./release.sh && git push mirror {NAMED} 2>&1 | tail -1', TO + OF_OTHER + LINE)], False),
    ([REMOTE, (f'git -c remote.origin.pushurl=https://github.com/o/other push origin {NAMED} 2>&1 | tail -1', LINE)], False),
    # ``-c`` adds an address to those of a configuration nobody showed, and the push goes to all of them: only what git
    # told of where it went counts, even if the one written there is the right one.
    ([REMOTE, (f'git -c remote.origin.pushurl={HERE} push origin {NAMED} 2>&1 | tail -1', LINE)], False),
    ([REMOTE, (f'git -c remote.origin.pushurl={HERE} push origin {NAMED}', TO + LINE)], True),
    ([REMOTE, (f'git -c remote.origin.pushurl={HERE} push origin {NAMED}', ELSE + LINE)], False),
    # A value of more than one word may have an option in it.
    ([(f'DST="refs/heads/{BRANCH} --dry-run"; git push origin HEAD:$DST', TO + LINE)], False),
    ([(f'git push ${{MODE:---dry-run}} origin {NAMED}', TO + LINE)], False),
    ([(f'R=origin; git push ${{R:-origin}} {NAMED}', TO + LINE)], True),
])
def test_AR14_what_else_may_have_printed_it(told, moved):
    assert answered(*told)[0] == ([H2[:8]] if moved else [])


AGAIN = FORCED.replace(H2[:8], H3[:8]).replace(H1[:8], H2[:8])  # from where the branch was left


@pytest.mark.parametrize('told, moved', [
    ([(PUSH, TO + LINE), (f'git push -f origin HEAD:{BRANCH}', TO + AGAIN)], [H2, H3]),
    ([(f'{PUSH} && git push -f origin HEAD:{BRANCH}', TO + LINE + TO + AGAIN)], [H2, H3]),
    # What was left afterwards tells nothing of what the remote had by that name before.
    ([(f'git push -f origin HEAD:{BRANCH} && {PUSH}', TO + FORCED + TO + AGAIN.replace('+', ' ').replace('...', '..').replace(' (forced update)', ''))], [H3]),
    ([(PUSH, TO + LINE), (f'git push -qd origin {BRANCH}', ''), (f'git push -f origin HEAD:{BRANCH}', TO + AGAIN)], [H2]),
    ([(PUSH, TO + LINE), ('gh pr close 3 -d', ''), (f'git push -f origin HEAD:{BRANCH}', TO + AGAIN)], [H2]),
    ([(PUSH, TO + LINE), ('./clean.sh', ''), (f'git push -f origin HEAD:{BRANCH}', TO + AGAIN)], [H2]),
])
def test_AR14_a_short_destination_is_the_branch_only_if_it_had_been_left_there(told, moved):
    assert answered(*told)[0] == [sha[:8] for sha in moved]


NOTHING = f'On branch {BRANCH}\nnothing to commit, working tree clean\n'
MADE = f'[{BRANCH} {H2[:8]}] change\n'


@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
@pytest.mark.parametrize('command, answer, code, expected', [
    ('git commit -m change', MADE, 0, PROVEN),
    ('git commit -q -m change && git log -1 --format=%H', H2, 0, PROVEN),
    ('git log -1 --format=%H', H2, 0, UNPROVEN),
    ('git commit -q -m change; git log -1 --format=%H', NOTHING + H2, 0, UNPROVEN),
    ('git commit -q -m change; git log -1 --format=%H; false', NOTHING + H2, 1, UNPROVEN),
])
def test_a_revision_was_created_by_what_git_commit_tells(desk, runtime_name, command, answer, code, expected):
    dispatch = desk.host.dispatch(1, 'developer', runtime=runtime_name)
    desk.register(dispatch)
    at = datetime.now(timezone.utc).replace(microsecond=0)
    desk.dates[H2] = at.isoformat()
    assert after_this(dispatch, desk, command, answer, code, at=at) == expected


def created(command, answer, ran=None):
    session = transcript.Session('s', [transcript.Step(10, command, 12, answer, True, ran=ran)])
    return session.created(H2, 11.0) is not None, session.committed(H2, 11.0)


@pytest.mark.parametrize('command, answer, mine', [
    ('git add . && git commit -m "a change" && git status --short', MADE, True),
    ('git -c user.name=x commit -m change; cat notes.md', MADE + 'notes', True),
    ('git commit -F - <<EOF\ngit log\nEOF', MADE, True),
    ('rtk git commit -m change', f'ok {H2[:8]}', True),
    ('git commit --amend -q --no-edit && git rev-parse HEAD', H2, True),
    ('cat > m <<EOF\nchange\nEOF\ngit commit -q -F m && git log --oneline -1; echo done', f'{H2[:8]} change\ndone', True),
    ('python check.py && git commit -qm change && git push -q && git show -s --format="%h %s"', f'ok\n{H2[:8]} change', True),
    ('git -C here commit -qm change && git -C here rev-parse --short HEAD', H2[:8], True),
    # Something else was read, though it has the same date: another reference or checkout, or an older commit.
    ('git commit -qm change && git rev-parse refs/heads/other', H2, False), ('git commit -qm change && git rev-parse HEAD^', H2, False),
    ('git commit -qm change && git rev-parse HEAD~1', H2, False), ('git commit -qm change && git log -1 --format=%H other', H2, False),
    ('git commit -qm change && git log -2 --format=%H', f'{H1}\n{H2}', False), ('git commit -qm change && git log --all --format=%H', H2, False),
    ('git commit -qm change && git log -1 --skip=1 --format=%H', H2, False), ('git commit -qm change && git log -1 --format=%P', H2, False),
    ('git commit -qm change && git log -1 --format="%an %H"', f'me {H2}', False), ('git commit -qm change && git show -s --format=%H notes.md', H2, False),
    ('git commit -qm change && git -C there rev-parse HEAD', H2, False), ('git commit -qm change && cd there && git rev-parse HEAD', H2, False),
    ('GIT_DIR=there git commit -qm change && git rev-parse HEAD', H2, False), ('(cd there && git commit -qm change) && git rev-parse HEAD', H2, False),
    ('git commit -qm change && git checkout -q other && git rev-parse HEAD', H2, False),
    ('git commit -qm change && git rev-parse HEAD && git rev-parse other', f'{H1}\n{H2}', False),
    ('git rev-parse other; git commit -qm change && git rev-parse HEAD', H2, False),
    (f'echo {H2}; git commit -qm change && git rev-parse HEAD', H2, False), ('./show.sh; git commit -qm change && git rev-parse HEAD', H2, True),
    ('./show.sh; git commit -qm change && git rev-parse HEAD; ./more.sh', H2, False),
    ('git commit -qm change; git rev-parse HEAD', H2, False),
    ('git commit -qm change || true && git rev-parse HEAD', H2, False),
    ('git commit -qm change | tail -1 && git rev-parse HEAD', H2, False),
    ('! git commit -qm change && git rev-parse HEAD', H2, False),
    ('git log -1; git commit -qm change && git log -1', H2, False),
    ('git commit -qm change && git push; git log -1', H2, False),
    ('git commit -q --dry-run && git log -1', H2, False),
    # It may not have run, it may have been a rehearsal, or HEAD was read somewhere else or told as something else.
    ('true || git commit -qm change && git rev-parse HEAD', H2, False), ('test -f x || git commit -qm change && git rev-parse HEAD', H2, False),
    ('test -f x && git commit -qm change && git rev-parse HEAD', H2, True),
    ('git commit -q "$how" -m change && git rev-parse HEAD', H2, False), ('git commit -q $how -m change && git rev-parse HEAD', H2, False),
    ('git commit -qm $text && git rev-parse HEAD', H2, False), ('git commit -qm "$text" && git rev-parse HEAD', H2, True),
    ('git commit -q --dry -m change && git rev-parse HEAD', H2, False), ("git commit -q '--dry-run' -m change && git rev-parse HEAD", H2, False),
    ('git commit -q --por"celain" -m change && git rev-parse HEAD', H2, False), ('git commit -q `how` -m change && git rev-parse HEAD', H2, False),
    ('git commit -q -m change -- "$file" && git rev-parse HEAD', H2, True),
    ('git commit -q -m "$(cat <<\'EOF\'\nfix: it || not\nEOF\n)" && git rev-parse HEAD', H2, True),
    ('git commit -qm change >/dev/null 2>&1 && git rev-parse HEAD 2>/dev/null', H2, True), ('git commit -qm change && git rev-parse HEAD >out', H2, False),
    ('git -C "a b" commit -qm change && git -C "c d" rev-parse HEAD', H2, False), ('git -C "a b" commit -qm change && git -C "a b" rev-parse HEAD', H2, True),
    ('git -C "$here" commit -qm change && git -C "$here" rev-parse HEAD', H2, True), ('git -C "$here" commit -qm change && git -C "$there" rev-parse HEAD', H2, False),
    ('git -C "$(next)" commit -qm change && git -C "$(next)" rev-parse HEAD', H2, False), ('git -C "$RANDOM" commit -qm change && git -C "$RANDOM" rev-parse HEAD', H2, False),
    ('git commit -qm change && git --git-dir="a b/.git" rev-parse HEAD', H2, False),
    ('git commit -qm change && git -c format.pretty=format:%P log -1', H2, False), ('git commit -qm change && git -c color.ui=false log -1 --format=%H', H2, True),
    ('git commit -qm change && git log -1', H2, False),  # as the configuration has it: it may begin with the parent
    ('git commit -qm change && git log -1', f'commit {H2}\nAuthor: me <m@e>\n\n    change', True),
    ('git config format.pretty %P && git commit -qm change && git show -s', H2, False),
    ('git commit -qm change && git rev-parse HEAD | cat before.txt', H2, False), ('git commit -m change | cat before.log', MADE, False),
    ('git commit -m change 2>&1 | tail -3', MADE, True),
    ('git commit -m change; cat before.log', NOTHING + MADE, False),
    ('git commit -q -m change; cat before.log', MADE, False),
])
def test_what_shows_that_a_commit_was_created(command, answer, mine):
    """Without a contract the rule is still that of 0.3.0, for which each of these is enough."""
    assert created(command, answer) == (mine, True)


def test_what_describes_a_command_is_not_run():
    for command in ('git log --grep commit', 'git log -1'):
        assert created(f'{command}\nInspect git commit status', H2, ran=command) == (False, True)


ADDRESS = f'{HERE}/pull/{PR}#issuecomment-777'
REVIEW = f'{HERE}/pull/{PR}#pullrequestreview-777'
COMMENT, POST = f'gh pr comment {PR} --body-file r.md', f'gh api repos/{REPO}/issues/{PR}/comments -F body=@r.md'
OBJECT = json.dumps({'url': 'https://api.github.com/x/777', 'html_url': ADDRESS, 'id': 777, 'user': {'id': 5}, 'body': 'the text'})


@pytest.mark.parametrize('command, answer, mine', [
    (COMMENT, ADDRESS, True), (POST, OBJECT, True), (POST, json.dumps(json.loads(OBJECT), indent=2), True), (POST + ' | head -c 200', OBJECT[:200], True),
    (POST + ' --jq .id', '777', True), (POST + " | jq -r '.html_url'", ADDRESS, True), (POST + " --jq '\"\\(.id) \\(.html_url)\"'", f'777 {ADDRESS}', True),
    (POST.replace('issues', 'pulls').replace('comments', 'reviews'), json.dumps({'id': 777, 'user': {'id': 1}, 'html_url': REVIEW}), True),
    # The address is of another kind of publication than what the command makes, or than its own number.
    (POST.replace('issues', 'pulls').replace('comments', 'reviews'), json.dumps({'id': 777, 'html_url': ADDRESS}), False),
    (POST, json.dumps({'id': 777, 'html_url': REVIEW}), False), (POST, json.dumps({'id': 778, 'html_url': ADDRESS}), False),
    (POST, json.dumps({'id': 777, 'html_url': ADDRESS, 'url': f'https://api.github.com/repos/{REPO}/issues/comments/778'}), False),
    # What else is in the pipe only chooses from what it is given, or may say anything.
    *((f'{COMMENT} | {after}', ADDRESS, True) for after in (
        'tail -1', 'head -n 1', 'tee out.txt', 'cat', "grep -o 'https://.*'", "sed -n '1p'", "awk '{print $1}'", 'tail -1 | tr -d "\r"')),
    *((f'{COMMENT} | {after}', ADDRESS, False) for after in (
        'cat out.txt', 'cat - out.txt', 'tail -1 out.txt', 'tail -1 < out.txt', 'grep issuecomment out.txt', 'grep -r issuecomment', "sed 'r out.txt'",
        "sed 's/x/y/' out.txt", "awk '{print $1}' out.txt", "awk 'BEGIN{while((getline l<\"out.txt\")>0) print l}'", 'python show.py', './show.sh',
        'xargs cat', 'tail -1 | cat out.txt', '(cat; cat out.txt)', 'tee >(cat out.txt)', 'cat $FILE')),
    (POST + ' | jq -r .body', ADDRESS, False), (POST + " | jq -rn '$x'", ADDRESS, False),
    (f"cat > r.md <<'EOF'\nthe text\nEOF\n{COMMENT}", ADDRESS, True), (f'python check.py r.md && {COMMENT}', f'ok\n{ADDRESS}', True),
    (f'URL=$({COMMENT}); echo "at: $URL"', f'at: {ADDRESS}', True), (f'cat a.json && {POST}', '{"id": 5}\n' + OBJECT, True),
    # It is in the text, in something that is not what was made, or in a complaint.
    (POST, json.dumps({'id': 778, 'body': f'Related: {ADDRESS}'}), False), (POST, '{"id": 778, "body": "\\"id\\": 777, ', False),
    (POST, '{"user": {"id": 777}, "id": 778}', False), (POST + ' --jq .body', f'See\n{ADDRESS}', False),
    (COMMENT, f'HTTP 422: there is one at {ADDRESS}', False), (f'echo {ADDRESS}; {COMMENT}', ADDRESS, False),
    # Something else may have printed it.
    (f'{COMMENT}; cat before.txt', f'HTTP 422: Validation Failed\n{ADDRESS}', False), (f'cat before.txt; {COMMENT}', f'{ADDRESS}\nHTTP 422', False),
    (f'{COMMENT} || cat before.txt', ADDRESS, False), (f'{COMMENT}; echo "$(cat before.txt)"', ADDRESS, False), (f'{COMMENT}; ./show.sh', ADDRESS, False),
    (f'cat a.json && {POST}', OBJECT + '\nHTTP 422', False),
])
def test_a_receipt_names_what_the_command_published(command, answer, mine):
    """Without a contract the rule is still that of 0.3.0, for which each of these is enough if a command publishes."""
    session = transcript.Session('s', [transcript.Step(10, command, 12, answer, True)])
    assert all(session.receipt('777', 11.0, REPO, PR, 'pullrequestreview' if '/reviews' in str(command) else 'issuecomment').values()) is mine and all(session.answered('777', 11.0, REPO, PR).values())


@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
@pytest.mark.parametrize('how, proven', [('api', True), ('in the body', False), ('read beside it', False)])
def test_a_publication_is_confirmed_by_what_the_write_returned(desk, runtime_name, how, proven):
    dispatch = desk.host.dispatch(1, 'architect', runtime=runtime_name)
    desk.register(dispatch, 'architectural_review')
    _, number = desk.pull.report('architectural-review')
    url = desk.pull.comments[-1]['url']
    command, answer = {'api': (POST, json.dumps({'id': number, 'body': 'text'})),
                       'in the body': (POST, json.dumps({'id': number + 10, 'body': f'Related: {url}'})),
                       'read beside it': (f'{COMMENT}; cat before.txt', f'HTTP 422: Validation Failed\n{url}\n')}[how]
    desk.host.say(dispatch, command=command, answer=answer)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert (result['state'], result['observation']['objective']['status']) == (PROVEN if proven else UNPROVEN)
    assert result['observation']['delivery']['status'] == ('confirmed' if proven else 'associated')


def losing(desk, monkeypatch, *lost, left=None):
    """GitHub does not tell of these lists of the PR any more: they are not in the answer or, with ``left``, are that."""
    original = desk.gh

    def gh(args):
        output = original(args)
        if args[1:3] == ['api', 'graphql']:
            told = json.loads(output)
            pull = told['data']['repository']['pullRequest']
            for channel in set(lost) & set(pull):
                del pull[channel]
                pull.update({} if left is None else {channel: json.loads(left)})
            return json.dumps(told)
        return output
    monkeypatch.setattr(desk, 'gh', gh)


@pytest.mark.parametrize('left', [None, 'null', '{}'])
@pytest.mark.parametrize('role, purpose, kind, lost', [
    ('architect', 'architectural_review', 'architectural-review', 'comments'), ('reviewer', 'technical_review', 'technical-review', 'reviews')])
def test_publications_nobody_told_of_are_not_absent(desk, monkeypatch, role, purpose, kind, lost, left):
    dispatch = desk.host.dispatch(1, role)
    desk.register(dispatch, purpose)
    desk.host.finish(dispatch, 'failed')
    with monkeypatch.context() as partly:
        losing(desk, partly, lost, left=left)
        result = desk.track(dispatch)
        found = leaf(result, 'report_published@0')
        assert (result['state'], found['absent'], found['reasons']) == ('worker_completed', False, ['publications_not_all_read'])


def test_what_can_be_seen_counts_whatever_is_lacking(desk, monkeypatch):
    dispatch = desk.host.dispatch(1, 'architect')
    desk.register(dispatch, 'architectural_review')
    desk.pull.report('architectural-review')
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    losing(desk, monkeypatch, 'reviews')
    result = desk.track(dispatch)
    assert (result['state'], result['observation']['objective']['status']) == PROVEN


def test_the_same_publications_are_absent_when_every_list_was_read(desk):
    dispatch = desk.host.dispatch(1, 'architect')
    desk.register(dispatch, 'architectural_review')
    desk.host.finish(dispatch, 'failed')
    result = desk.track(dispatch)
    assert result['state'] == 'failed' and leaf(result, 'report_published@0')['absent']


def test_what_was_proven_stays_when_its_list_is_not_read_again(desk, monkeypatch):
    dispatch = desk.host.dispatch(1, 'architect')
    desk.register(dispatch, 'architectural_review')
    desk.pull.report('architectural-review')
    desk.host.publish(dispatch, desk.pull)
    assert desk.track(dispatch)['observation']['objective']['status'] == 'proven'
    losing(desk, monkeypatch, 'comments', 'reviews')
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert (result['state'], result['observation']['objective']['status']) == PROVEN


@pytest.mark.parametrize('lost', ['comments', 'reviews'])
def test_the_next_step_and_the_context_say_what_was_not_read(room, monkeypatch, lost):
    room.pull.report('implementation-report')
    assert room.next()['next'] == 'technical_review'
    losing(room.pull, monkeypatch, lost)
    result = room.next()
    assert (result['next'], result['findings']['gaps']) == ('reconciliation', [{'reason': f'{lost}_not_read', 'source': None}])
    found = room.context()
    assert (found['now']['next_kind'], found['now']['partly_read'], found['findings']['complete']) == ('unavailable', ['github'], False)
    assert lost in found['sources']['github']['why'] and ('published_evidence', f'{lost}_not_read') in gaps(found)


def failing_after(desk, monkeypatch, channel, page=1):
    """GitHub gives the first pages of this list and not the others."""
    original = desk.gh

    def gh(args):
        if args[1:3] == ['api', 'graphql'] and f'{{{channel}(' in args[-1] and f'after=page:{100 * page}' in args:
            raise GitHubError('HTTP 502')
        return original(args)
    monkeypatch.setattr(desk, 'gh', gh)


@pytest.mark.parametrize('role, purpose, kind, channel', [
    ('architect', 'architectural_review', 'architectural-review', 'comment'), ('reviewer', 'technical_review', 'technical-review', 'review')])
@pytest.mark.parametrize('before', [99, 100, 200])
def test_a_publication_counts_on_whatever_page_it_is(desk, monkeypatch, role, purpose, kind, channel, before):
    for _ in range(before):
        desk.pull.post('Ordinary.', channel=channel)
    age(desk)
    dispatch = desk.host.dispatch(1, role)
    desk.register(dispatch, purpose)
    desk.pull.report(kind)
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch, 'failed')
    if before >= 100:
        with monkeypatch.context() as partly:
            failing_after(desk, partly, channel + 's', before // 100)
            found = leaf(desk.track(dispatch), 'report_published@0')
            assert (found['absent'], found['satisfaction'], found['reasons']) == (False, None, ['publications_not_all_read'])
    result = desk.track(dispatch)
    assert (result['state'], leaf(result, 'report_published@0')['satisfaction']) == ('committed', True)


@pytest.mark.parametrize('number, absent', [(100, True), (101, True)])
def test_a_list_read_to_its_end_shows_that_there_is_no_report(desk, number, absent):
    for _ in range(number):
        desk.pull.post('Ordinary.')
    dispatch = desk.host.dispatch(1, 'architect')
    desk.register(dispatch, 'architectural_review')
    desk.host.finish(dispatch, 'failed')
    result = desk.track(dispatch)
    assert (result['state'], leaf(result, 'report_published@0')['absent']) == ('failed', absent)


@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
def test_R19_an_earlier_assessment_on_another_page_is_one(desk, monkeypatch, runtime_name):
    """Not known while that page is not read, refuted once it is, and neither is undone by reading less again."""
    review, fix, keys = corrected(desk, ('RV-01',))
    for _ in range(100):
        desk.pull.post('Ordinary.', channel='review')
    desk.pull.report('architectural-review', [finding('RV-01')], [considers(review), considers(fix)], channel='review')
    age(desk)
    dispatch = reassess(desk, keys.values(), runtime=runtime_name)
    reviewed(desk, dispatch, findings=('RV-01',), references=[considers(review), considers(fix)])
    with monkeypatch.context() as partly:
        failing_after(desk, partly, 'reviews')
        found = leaf(desk.track(dispatch), ALTERNATIVE)
        assert (found['satisfaction'], 'publications_not_all_read' in found['reasons']) == (None, True)
    assert leaf(desk.track(dispatch), ALTERNATIVE)['satisfaction'] is False
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert (result['state'], leaf(result, ALTERNATIVE)['reasons']) == ('worker_completed', ['previous_assessment_exists'])


def test_the_same_gap_is_told_by_every_answer(room, monkeypatch):
    for _ in range(100):
        room.pull.post('Ordinary.')
    dispatch = room.host.dispatch(1, 'architect')
    room.register(dispatch, 'architectural_review')
    room.pull.report('architectural-review')
    room.host.publish(dispatch, room.pull)
    room.host.finish(dispatch, 'failed')
    failing_after(room, monkeypatch, 'comments')
    assert leaf(room.track(dispatch), 'report_published@0')['reasons'] == ['publications_not_all_read']
    for form in ((), ('--compact',)):
        step, found = room.next(*form), room.context(*form)
        assert step['next'] == 'reconciliation' and 'comments_not_read' in json.dumps(step)
        assert found['now']['next_kind'] == 'unavailable' and ('published_evidence', 'comments_not_read') in gaps(found)


@pytest.mark.parametrize('edited, sha, confirmed', [(False, None, True), (True, None, False), (None, None, False), (False, H2, False)])
@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
def test_a_review_is_confirmed_as_it_was_published(desk, runtime_name, edited, sha, confirmed):
    dispatch = desk.host.dispatch(1, 'reviewer', runtime=runtime_name)
    desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    desk.host.publish(dispatch, desk.pull)
    desk.pull.reviews[-1].update({'includesCreatedEdit': edited}, **({'commit': {'oid': sha}} if sha else {}))
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert (result['state'], result['observation']['objective']['status']) == (PROVEN if confirmed else UNPROVEN)
    link, = (r['link'] for r in evaluation(result)['evidence'].values() if r['kind'] == 'publication')
    assert link['strength'] == ('confirmed' if confirmed else 'associated')
    assert link['receipt']['unedited'] is (None if edited is None else not edited) and link['receipt']['snapshot'] is (sha is None)


def test_a_review_told_in_two_ways_on_a_list_that_goes_on_is_not_confirmed(desk, monkeypatch):
    """Two gaps at once: which text it has, and whether there are others. Once both are read it is proven, and stays so."""
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    original = desk.gh

    def gh(args):
        output = original([a for a in args if a != 'after=again'])
        if args[1:3] != ['api', 'graphql'] or '{reviews(' not in args[-1]:
            return output
        told = json.loads(output)
        page = told['data']['repository']['pullRequest']['reviews']
        if 'after=again' in args:
            page['nodes'][0]['body'] += 'changed'
        else:
            page['pageInfo'] = {'hasNextPage': True, 'endCursor': 'again'}
        return json.dumps(told)
    with monkeypatch.context() as changing:
        changing.setattr(desk, 'gh', gh)
        result = desk.track(dispatch)
        assert (result['state'], result['observation']['delivery']['status']) == ('worker_completed', 'associated')
    assert desk.track(dispatch)['state'] == 'committed'
    losing(desk, monkeypatch, 'reviews')
    assert desk.track(dispatch)['observation']['objective']['status'] == 'proven'


@pytest.mark.parametrize('after, kept', [
    ('', True), (' 2>&1 | tail -5', True), (' 2>&1 | cat', True), (' 2>&1 | tee push.log', True), (' | cat push.log', False), (' 2>&1 | tail -5 push.log', False),
    (' 2>&1 | python3 show.py', False), (' 2>&1 | (cat; cat push.log)', False)])
@pytest.mark.parametrize('answer, state', [
    (f'To {HERE}\n   {H1[:8]}..{H2[:8]}  HEAD -> {BRANCH}', 'committed'), ('Everything up-to-date', 'failed')])
def test_F03_13_what_a_push_told_is_told_by_the_push(desk, after, kept, answer, state):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    if state == 'committed':
        desk.pull.head, desk.commits[:] = H2, [H2]
        desk.pull.report('implementation-report')
        desk.host.publish(dispatch, desk.pull)
    desk.host.say(dispatch, command=f'git push origin HEAD:refs/heads/{BRANCH}{after}', answer=answer)
    desk.host.finish(dispatch, 'succeeded' if state == 'committed' else 'failed')
    result, cut = desk.track(dispatch), 'tail' in after and state == 'failed'  # a cut answer does not say that there was nothing else
    advance = leaf(result, 'head_advanced@0')
    assert (result['state'], advance['satisfaction'], advance['absent']) == (
        (state, state == 'committed', state == 'failed') if kept and not cut else ('worker_completed', None, False))


def test_F03_13_a_branch_made_and_deleted_is_not_denied_by_what_a_file_says(desk):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.host.say(dispatch, command=f'git push origin HEAD:refs/heads/{BRANCH}', answer=f'To {HERE}\n   {H1[:8]}..{H2[:8]}  HEAD -> {BRANCH}')
    desk.host.say(dispatch, command=f'git push origin :refs/heads/{BRANCH} | cat push.log', answer='Everything up-to-date')
    desk.host.finish(dispatch, 'failed')
    result = desk.track(dispatch)
    assert result['state'] == 'worker_completed' and leaf(result, 'head_advanced@0')['absent'] is False


def later_object(desk):
    """Something else with the same beginning, seen only now."""
    other = H2[:8] + 'f' * 32
    desk.commits.insert(0, other)
    desk.dates[other] = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
    return other


def shortly(desk, runtime_name='opencode', *, how='push'):
    """A revision of which git told only the beginning, proven while the worker runs."""
    dispatch = desk.host.dispatch(1, 'developer', runtime=runtime_name)
    desk.register(dispatch)
    desk.pull.head, desk.commits[:] = H2, [H2]
    if how == 'push':
        desk.host.push(dispatch, H2)
    else:
        desk.host.say(dispatch, command='git commit -m change', answer=f'[topic {H2[:8]}] change')
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    assert desk.track(dispatch)['observation']['objective']['status'] == 'proven'
    return dispatch


@pytest.mark.parametrize('how', ['push', 'commit'])
@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
def test_F03_14_a_short_name_proves_while_it_is_of_one_revision(desk, runtime_name, how):
    dispatch = shortly(desk, runtime_name, how=how)
    other = later_object(desk)
    result = desk.track(dispatch)
    found = evaluation(result)
    assert result['observation']['objective']['status'] == 'pending' and leaf(result, 'head_advanced@0')['satisfaction'] is None
    assert result['observation']['delivery']['status'] == 'confirmed'  # the report is still its own
    assert result['observation']['snapshots']['delivered'] is None
    assert sorted(found['evidence'][f'revision:{H2[:8]}']['link']['candidates']) == sorted([H2, other])
    desk.commits.remove(other)  # what was seen once is not forgotten, with the session or without it
    again = desk.track(dispatch)
    sessions, desk.host.sessions = desk.host.sessions, {}
    without = desk.track(dispatch)
    desk.host.sessions = sessions
    assert {r['observation']['objective']['status'] for r in (again, without)} == {'pending'}
    # Its whole name is another witness, which needs no other.
    desk.host.say(dispatch, command=f'git push origin HEAD:refs/heads/{BRANCH}', answer=f'To {HERE}\n   {H1[:8]}..{H2}  HEAD -> {BRANCH}')
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[0] == 'committed'


def test_F03_14_what_was_settled_stays(desk):
    dispatch = shortly(desk)
    desk.host.finish(dispatch)
    before = desk.track(dispatch)
    later_object(desk)
    assert before['state'] == 'committed' and desk.track(dispatch) == before


def test_F03_14_one_recorded_without_the_name_git_gave_it_is_taken_for_short(desk):
    dispatch = shortly(desk)
    journal, row = Journal(desk.path / 'state/journal.db'), raw(desk, dispatch)
    told = json.loads(row['observation'])
    del told['evaluation']['evidence'][f'revision:{H2}']['named']
    with journal.transaction() as db:
        db.execute('UPDATE operations SET observation = ? WHERE operation_id = ?', (json.dumps(told), row['operation_id']))
    later_object(desk)
    assert leaf(desk.track(dispatch), 'head_advanced@0')['satisfaction'] is None


@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
def test_F03_10_a_copy_of_a_report_has_no_receipt_of_its_own(desk, runtime_name):
    """What was proven of the first one stays, with its address, also after a restart without the session."""
    dispatch = desk.host.dispatch(1, 'reviewer', runtime=runtime_name)
    desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    desk.host.publish(dispatch, desk.pull)
    desk.track(dispatch)
    first = desk.pull.reviews.pop()
    desk.pull.post(first['body'], channel='review')
    desk.host.sessions.clear()
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    strong = [r for r in evaluation(result)['evidence'].values() if r['link']['strength'] == 'confirmed']
    assert [(r['url'].rpartition('-')[2], r['commit']) for r in strong] == [(first['id'][4:], H1)]
    assert (leaf(result, 'report_published@0')['applicability'], result['observation']['delivery']['status']) == ('historical', 'consistent')


@pytest.mark.parametrize('channel, code, change, confirmed', [
    ('reviews', 1, 'another_node', True), ('reviews', 0, 'another_node', True), ('comments', 1, 'another_node', True),
    ('reviews', 1, 'nothing', True), ('reviews', 0, 'nothing', True), ('reviews', 1, 'own_node', False), ('reviews', 1, 'not_json', False), ('reviews', 1, 'no_data', False)])
def test_F03_07_what_came_with_an_error_counts_by_itself(desk, monkeypatch, channel, code, change, confirmed):
    role, purpose, kind = ('reviewer', 'technical_review', 'technical-review') if channel == 'reviews' else (
        'architect', 'architectural_review', 'architectural-review')
    dispatch = desk.host.dispatch(1, role)
    desk.register(dispatch, purpose)
    desk.pull.report(kind)
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    original = desk.gh

    def run(args, **_):
        told = json.loads(original(args))
        nodes = told['data']['repository']['pullRequest'][channel]['nodes']
        told['errors'] = [{'message': 'Something went wrong'}]
        if change == 'another_node':
            nodes.append(None)
        elif change == 'own_node':
            nodes[-1] = None
        elif change == 'no_data':
            told['data'] = None
        return subprocess.CompletedProcess(args, code, '<html>' if change == 'not_json' else json.dumps(told), 'gh: Something went wrong')
    with monkeypatch.context() as failing:
        failing.setattr(github.subprocess, 'run', run)
        failing.setattr(desk, 'gh', lambda args: github.GitHub()._run(args) if args[1:3] == ['api', 'graphql'] and f'{{{channel}(' in args[-1]
                        else original(args))
        assert github.GitHub(runner=desk.gh).publications(REPO, PR)['unlisted'][channel] is not None
        result = desk.track(dispatch)
        assert (result['state'] == 'committed') is confirmed
        found = leaf(result, 'report_published@0')
        assert found['absent'] is False and (confirmed or found['reasons'] == ['publications_not_all_read'])
    assert desk.track(dispatch)['state'] == 'committed'


def test_F03_07_other_readings_still_fail_with_the_error(monkeypatch):
    monkeypatch.setattr(github.subprocess, 'run', lambda args, **_: subprocess.CompletedProcess(args, 1, '{"number": 1}', 'HTTP 502'))
    with pytest.raises(GitHubError, match='HTTP 502'):
        github.GitHub().pull_request_state('o/r', 1)


ready = lambda room: {(r['merge_ready'] if 'merge_ready' in r else r['now'].get('merge_ready')) for form in ((), ('--compact',))  # noqa: E731
                      for r in (room.next(*form), room.context(*form))}


@pytest.mark.parametrize('state, dated, is_ready', [
    ('PENDING', False, False), ('COMMENTED', True, True), ('APPROVED', True, True), ('CHANGES_REQUESTED', True, True), ('DISMISSED', True, True),
    (None, True, False), ('SOMETHING_NEW', True, False), ('COMMENTED', False, False)])
def test_F03_08_only_what_was_submitted_concludes(room, state, dated, is_ready):
    """What GitHub calls the review is not the opinion of the report, which says it itself; that it was submitted is."""
    room.pull.report('implementation-report')
    review = room.pull.report('technical-review')
    room.pull.report('architectural-review', [], [considers(review)], channel='review')
    last = room.pull.reviews[-1]
    was = dict(last)
    last.update({'state': state}, **({} if dated else {'submittedAt': None}))
    assert ready(room) == {is_ready} or (not is_ready and True not in ready(room))
    reasons = {g['reason'] for g in room.next()['findings']['gaps']}
    assert reasons == (set() if is_ready or state == 'PENDING' else {'review_submission_unknown'})
    if state == 'PENDING':
        assert room.context()['unclassified']['count'] == 0
    last.update(was)  # the same one, submitted
    assert ready(room) == {True}


@pytest.mark.parametrize('draft', [True, False])
def test_F03_08_a_draft_is_no_earlier_assessment(desk, draft):
    review, fix, keys = corrected(desk, ('RV-01',))
    desk.pull.report('architectural-review', [finding('RV-01')], [considers(review), considers(fix)], channel='review')
    age(desk)
    if draft:
        desk.pull.reviews[-1].update(state='PENDING', submittedAt=None)
    dispatch = reassess(desk, keys.values())
    reviewed(desk, dispatch, findings=('RV-01',), references=[considers(review), considers(fix)])
    assert leaf(desk.track(dispatch), ALTERNATIVE)['satisfaction'] is draft


@pytest.mark.parametrize('commit, reason', [({'oid': H2}, 'review_of_another_commit'), (None, 'review_commit_unknown')])
def test_F03_11_a_review_of_another_commit_settles_nothing_and_hides_nothing(room, commit, reason):
    room.pull.report('implementation-report')
    review = room.pull.report('technical-review', [finding('RV-01')])
    opinion = room.pull.report('architectural-review', [finding('RV-01', 'RESOLVED')], [considers(review)], channel='review')
    assert ready(room) == {True}
    room.pull.reviews[-1]['commit'] = commit
    result = room.next()
    assert (result['next'], result['merge_ready'], [g['reason'] for g in result['findings']['gaps']]) == ('reconciliation', False, [reason])
    assert [i['state'] for i in result['findings']['items']] != ['resolved'] and True not in ready(room)
    assert (result['findings']['conclusions'], result['findings']['merge_recommended']) == ([], None)
    # One that says what it takes into account settles it.
    room.pull.report('architectural-reassessment', [finding('RV-01', 'RESOLVED')], [considers(review), supersedes(opinion)])
    assert ready(room) == {True}


def test_F03_11_a_review_of_another_commit_does_not_resolve_its_own_finding(room):
    room.pull.report('technical-review', [finding('RV-01', 'RESOLVED')])
    assert [i['state'] for i in room.next()['findings']['items']] == ['resolved']
    room.pull.reviews[-1]['commit'] = {'oid': H2}
    assert [i['state'] for i in room.next()['findings']['items']] == ['unknown']


def test_F03_11_the_same_report_in_a_comment_needs_no_commit(room):
    room.pull.report('implementation-report')
    review = room.pull.report('technical-review')
    room.pull.report('architectural-review', [], [considers(review)])
    assert ready(room) == {True}


@pytest.mark.parametrize('order, is_ready', [((0, 1, 2), True), ((0, 2, 1), False), ((1, 0, 2), False), ((0, 0, 2), False), ((0, 1, 1), False)])
def test_F03_12_a_chain_replaces_only_in_the_order_it_was_published(room, order, is_ready):
    """The first assessment blocks, the second one too, and the third one resolves."""
    room.pull.report('implementation-report')
    review = room.pull.report('technical-review', [finding('RV-01')])
    first = room.pull.report('architectural-review', [finding('RV-01')], [considers(review)])
    second = room.pull.report('architectural-reassessment', [finding('RV-01')], [considers(review), supersedes(first)])
    room.pull.report('architectural-reassessment', [finding('RV-01', 'RESOLVED')], [considers(review), supersedes(second)])
    start = datetime.now(timezone.utc).replace(microsecond=0)
    for comment, second_ in zip(room.pull.comments[-3:], order):
        comment['createdAt'] = (start + timedelta(seconds=second_)).isoformat()
    assert (ready(room) == {True}) is is_ready and (is_ready or True not in ready(room))


@pytest.mark.parametrize('apart, is_ready', [(0, True), (-1, False)])
def test_F03_12_the_maintainer_may_say_which_of_one_second_came_last(room, apart, is_ready):
    room.pull.report('implementation-report')
    review = room.pull.report('technical-review', [finding('RV-01')])
    first = room.pull.report('architectural-review', [finding('RV-01')], [considers(review)])
    room.pull.report('architectural-reassessment', [finding('RV-01', 'RESOLVED')], [considers(review), supersedes(first)])
    at = datetime.fromisoformat(room.pull.comments[-2]['createdAt'].replace('Z', '+00:00'))
    room.pull.comments[-1]['createdAt'] = (at + timedelta(seconds=apart)).isoformat()
    assert room.next()['merge_ready'] is False
    before, after = (r['report_id'] for r in room.pull.reports[-2:])
    file = room.path / 'profiles/p.json'
    profile = json.loads(file.read_text())
    profile['config']['report_links'] = {after: {'supersedes': [before]}}
    file.write_text(json.dumps(profile))
    assert room.next()['merge_ready'] is is_ready


def test_F03_15_another_request_for_the_same_dispatch_is_still_refused(desk):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    before = raw(desk, dispatch)
    config = copy.deepcopy(VERSIONED)
    del config['purposes'], config['roles']
    use(desk, config)
    for purpose, target in (('architectural_review', TARGET), ('technical_review', f'{REPO}#{PR + 1}'), ('never_heard_of', TARGET)):
        assert 'already recorded' in desk.register(dispatch, purpose, target=target, code=1)['message']
    other = desk.host.dispatch(2, 'reviewer')
    desk.register(other, 'technical_review', code=1)  # a new one is asked of the profile there is
    assert raw(desk, dispatch) == before and desk.register(dispatch, 'technical_review')['created'] is False


@pytest.mark.parametrize('runtime_name', ['opencode', 'pi'])
@pytest.mark.parametrize('source', ['statusCheckRollup', 'headRefName,commits', 'query='])
def test_F03_16_a_source_that_fails_leaves_what_the_others_show(desk, monkeypatch, runtime_name, source):
    """Nothing is settled without it. Once it answers, and in a new process, everything is."""
    dispatch = desk.host.dispatch(1, 'developer', runtime=runtime_name)
    desk.register(dispatch)
    desk.pull.head, desk.commits[:] = H2, [H2]
    desk.host.push(dispatch, H2)
    desk.pull.report('implementation-report')
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    original = desk.gh

    def gh(args):
        if source in args[-1]:
            raise GitHubError('HTTP 503')
        return original(args)
    with monkeypatch.context() as failing:
        failing.setattr(desk, 'gh', gh)
        for _ in range(2):
            result = desk.track(dispatch)
            assert outcome(result) == ('worker_completed', 'unproven') and 'HTTP 503' in ' '.join(result['observation']['unread'].values())
            assert 'not read' in desk.close(dispatch, code=1)['message']
        assert result['observation']['delivery']['status'] == ('none' if source == 'query=' else 'confirmed')
    assert outcome(desk.track(dispatch)) == ('committed', 'proven')


@pytest.mark.parametrize('source', ['statusCheckRollup', 'query='])
def test_F03_16_what_was_not_found_is_not_denied_while_something_was_not_read(desk, monkeypatch, source):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    desk.host.finish(dispatch)
    original = desk.gh

    def gh(args):
        if source in args[-1]:
            raise GitHubError('HTTP 503')
        return original(args)
    with monkeypatch.context() as failing:
        failing.setattr(desk, 'gh', gh)
        assert outcome(desk.track(dispatch)) == UNPROVEN
    assert outcome(desk.track(dispatch)) == ('worker_completed', 'unmet')


def test_F03_16_without_an_end_nothing_is_taken_for_one(desk, monkeypatch):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)

    def down(args):
        raise GitHubError('HTTP 503')
    monkeypatch.setattr(desk, 'gh', down)
    result = desk.track(dispatch)
    assert (result['state'], result['observation']['worker']['status'], result['observation']['objective']['status']) == ('submitted', 'running', 'pending')


@pytest.mark.parametrize('late', ['unread', 'ambiguous', 'copied'])
def test_F03_16_AR13_a_poorer_reading_that_arrives_late_takes_nothing_from_another_work(desk, monkeypatch, late):
    """Two works of one PR, registered by it and by its issue. While one is judged by less, the other settles."""
    first, second = (desk.host.dispatch(n, 'developer', directory=f'/w/{n}') for n in (1, 2))
    desk.register(first)
    desk.register(second, target=f'{REPO}#{ISSUE}')
    desk.run('operation', 'associate', second, '--profile', 'p', '--pr', str(PR))
    desk.pull.head, desk.commits[:] = H2, [H2]
    desk.host.push(second, H2)
    desk.pull.report('implementation-report')
    desk.host.publish(second, desk.pull)
    for dispatch in (first, second):
        desk.host.finish(dispatch)
    real, gh, nested = Journal.record_observation, desk.gh, []

    def poorer(args):
        if not nested and 'query=' in args[-1]:
            raise GitHubError('HTTP 503')
        return gh(args)

    def slow(self, *args, **more):
        if not nested:
            nested.append(None)
            assert outcome(desk.track(second)) == PROVEN
            nested[0] = raw(desk, second)
            if late == 'ambiguous':
                later_object(desk)
            elif late == 'copied':
                desk.pull.post(desk.pull.comments[-1]['body'])
        return real(self, *args, **more)
    monkeypatch.setattr(Journal, 'record_observation', slow)
    if late == 'unread':
        monkeypatch.setattr(desk, 'gh', poorer)
    assert desk.track(first)['state'] == 'worker_completed'
    for _ in range(2):  # each one is a new process over the same journal
        assert outcome(desk.track(first)) == ('worker_completed', 'unmet') and raw(desk, second) == nested[0]  # it pushed nothing
    assert outcome(desk.track(second)) == PROVEN and raw(desk, second) == nested[0]


def test_F03_16_a_reading_that_failed_does_not_write_over_one_that_did_not(desk, monkeypatch):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    real, gh, settled = Journal.record_observation, desk.gh, []

    def failing(args):
        if not settled:
            raise GitHubError('HTTP 503')
        return gh(args)

    def slow(self, *args, **more):
        if not settled:
            settled.append(None)
            assert outcome(desk.track(dispatch)) == PROVEN
            settled[0] = raw(desk, dispatch)
        return real(self, *args, **more)
    monkeypatch.setattr(desk, 'gh', failing)
    monkeypatch.setattr(Journal, 'record_observation', slow)
    assert outcome(desk.track(dispatch)) == PROVEN and raw(desk, dispatch) == settled[0]


def test_F03_17_only_an_end_that_was_seen_survives_not_knowing(desk):
    dispatch = desk.host.dispatch(1, 'reviewer')
    desk.register(dispatch, 'technical_review')
    desk.host.finish(dispatch, liveness='unverifiable')
    first = desk.track(dispatch)
    assert (first['state'], first['observation']['worker']['status']) == ('submitted', 'unknown')
    desk.host.finish(dispatch)
    desk.track(dispatch)
    desk.host.finish(dispatch, liveness='unverifiable')
    result = desk.track(dispatch)
    assert result['observation']['worker']['status'] == 'ended' and any('cannot verify' in n for n in result['observation']['notes'])
    desk.host.finish(dispatch, liveness='live')  # that it runs is not the same as not knowing
    result = desk.track(dispatch)
    assert result['observation']['worker']['status'] == 'running' and any('was seen to end' in n for n in result['observation']['notes'])
    assert 'not abandoned' in desk.close(dispatch, code=1)['message']


@pytest.mark.parametrize('change', [{'id': chr(0xd800)}, {'version': float('nan')}, {'requires': [1]}])
@pytest.mark.parametrize('tracked', [False, True])
def test_F03_22_a_contract_nobody_can_read_is_told_by_every_command(room, change, tracked):
    dispatch = room.host.dispatch(1, 'architect')
    room.register(dispatch, 'architectural_review')
    if tracked:
        room.pull.report('architectural-review')
        room.host.publish(dispatch, room.pull)
        assert room.track(dispatch)['observation']['objective']['status'] == 'proven'
    row = raw(room, dispatch)
    expectation = json.loads(row['expectation'])
    expectation['contract'].update(change)
    written = json.dumps(expectation)
    with Journal(room.path / 'state/journal.db').transaction() as db:
        db.execute('UPDATE operations SET expectation = ? WHERE operation_id = ?', (written, row['operation_id']))
    room.host.finish(dispatch)
    result = room.track(dispatch)
    assert outcome(result) == ('worker_completed', 'unproven') and evaluation(result)['unsupported'] == 'contract_altered'
    assert ('last' in evaluation(result)) is tracked
    for form in ((), ('--compact',)):
        assert room.next(*form) and room.context(*form)
    json.dumps(room.run('operation', 'show', dispatch), allow_nan=False)
    assert raw(room, dispatch)['expectation'] == written


# --- the rules that judge it ----------------------------------------------------------------------------

def broken(tmp_path, name):
    """The same rules with one that fails: CLIPS stops there, with whatever it had concluded."""
    wrong = tmp_path / f'{name}.clp'
    wrong.write_text('(deftemplate wrong (slot n)) (deffacts it (wrong (n 0))) (defrule wrong (wrong (n ?n)) => (assert (wrong (n (/ 1 ?n)))))')
    return Rules(*getattr(catalogue, name).modules, Module('wrong', 1, wrong))


@pytest.mark.parametrize('stage', ['RULES', 'DOUBTS'])
@pytest.mark.parametrize('ended', ['succeeded', 'failed'])
def test_rules_that_fail_settle_nothing_and_what_was_known_is_kept(desk, tmp_path, monkeypatch, stage, ended):
    desk.pull.report('implementation-report')
    review = desk.pull.report('technical-review', [finding('RV-01')])
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, 'correction', '--finding', desk.next()['findings']['items'][0]['key'])
    desk.deliver(dispatch, H2, 'correction-report', [proposal('RV-01')], [responds_to(review)])
    known = desk.track(dispatch)['observation']['evaluation']
    assert known['satisfaction'] is True
    desk.host.finish(dispatch, ended)
    with monkeypatch.context() as patched:
        patched.setattr(catalogue, stage, broken(tmp_path, stage))
        result = desk.track(dispatch)
        evaluated = result['observation']['evaluation']
        assert (evaluated['unsupported'], evaluated['satisfaction'], evaluated['last']) == ('rules_failed', None, known)
        assert (result['state'], result['observation']['objective']['status']) == ('worker_completed', 'unproven')
        assert desk.next()['next_kind'] == 'reconciliation'
    assert desk.track(dispatch)['observation']['evaluation']['satisfaction'] is True


def test_an_operation_records_the_rules_it_is_judged_by(desk, monkeypatch):
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch)
    desk.deliver(dispatch)
    result = desk.track(dispatch)
    contract = json.loads(raw(desk, dispatch)['expectation'])['contract']
    assert contract['rules'] == {'sawe.contracts': 1, **catalogue.VERSIONS}
    ran = {name for run in result['observation']['evaluation']['derivation']['runs'] for name in run['rules']}
    assert ran == set(contract['rules']) - {'sawe_dev.doubts'}  # there was nothing to doubt of
    monkeypatch.setattr(catalogue, 'VERSIONS', {**catalogue.VERSIONS, 'sawe_dev.effects': 2})
    desk.host.finish(dispatch)
    later = desk.track(dispatch)
    assert later['observation']['evaluation']['unsupported'] == 'rules_not_supported' and later['state'] == 'worker_completed'
    assert later['observation']['evaluation']['last']['satisfaction'] is True


@pytest.mark.parametrize('change, supported', [
    ({}, True), ({'sawe_dev.more': 1}, False), ({'sawe_dev.doubts': None}, False), ({'sawe_dev.reports': None, 'sawe_dev.other': 1}, False)])
def test_a_contract_from_before_the_rules_were_recorded_has_the_first_ones(desk, monkeypatch, change, supported):
    """Those of then, as they are written down: not whatever is installed at version 1."""
    dispatch = desk.host.dispatch(1, 'architect')
    desk.register(dispatch, 'architectural_review')
    old = {k: v for k, v in json.loads(raw(desk, dispatch)['expectation'])['contract'].items() if k != 'rules'}
    old['digest'] = digest(old)
    installed = {k: v for k, v in {**catalogue.VERSIONS, **change}.items() if v}
    assert unsupported(old, catalogue.EFFECTS, installed, catalogue.BASELINE) == (None if supported else 'rules_not_supported')


# --- what is not as asked is not absent (AR-02) ------------------------------------------------------

@pytest.mark.parametrize('case, state', [
    ('another_type', 'worker_completed'), ('another_reference', 'worker_completed'), ('not_delivered', 'worker_completed'),
    ('nobody_known', 'worker_completed'), ('of_another', 'failed'), ('nothing', 'failed'), ('back_to_start', 'worker_completed')])
def test_AR02_a_worker_that_gives_up_has_failed_only_if_it_left_nothing(desk, case, state):
    developer = case in ('not_delivered', 'back_to_start')
    profile = 'developer' if developer else 'architect'
    dispatch = desk.host.dispatch(1, profile)
    desk.register(dispatch, 'implementation' if developer else 'architectural_review')
    if case == 'another_type':
        desk.pull.report('architectural-reassessment', references=[supersedes(('issue_comment', 5))])
    elif case == 'another_reference':
        desk.pull.head = H2
        desk.pull.report('architectural-review')
    elif case == 'not_delivered':
        desk.pull.report('implementation-report', delivery={'state': 'BLOCKED', 'ci': 'PASSED'})
    elif case == 'back_to_start':  # it moved the branch, and then back
        desk.commits.append(H1)
        desk.host.push(dispatch, H1)
    elif case != 'nothing':
        desk.pull.report('architectural-review')
    if case in ('another_type', 'another_reference', 'not_delivered'):
        desk.host.publish(dispatch, desk.pull)
    if case == 'of_another':
        other = desk.host.dispatch(2, 'architect')
        desk.register(other, 'architectural_review')
        desk.host.publish(other, desk.pull)
        desk.track(other)
    desk.host.finish(dispatch, 'failed')
    result = desk.track(dispatch)
    assert result['state'] == state, evaluation(result)['requirements']
    assert status(result)[3] == ('unproven' if case == 'nobody_known' else 'unmet')
    if case == 'back_to_start':
        assert leaf(result, 'head_advanced@0')['reasons'] == ['head_not_advanced']
        assert leaf(result, 'head_advanced@0')['attribution'] == 'confirmed'
    # Only a failure stops holding the work: the rest is for somebody to reconcile.
    impeded = 'operation_outcome_unproven' in desk.next()['impediments']
    assert impeded is (state != 'failed')


# --- findings ------------------------------------------------------------------------------

def test_C12_a_partial_answer_is_not_the_answer_and_an_answer_resolves_nothing(desk):
    desk.pull.report('implementation-report')
    review = desk.pull.report('technical-review', [finding('RV-01'), finding('RV-02')])
    keys = [i['key'] for i in desk.next()['findings']['items']]
    dispatch = desk.host.dispatch(1, 'developer')
    assert 'finding keys' in desk.register(dispatch, 'correction', code=1)['message']
    desk.register(dispatch, 'correction', *(x for k in keys for x in ('--finding', k)))
    desk.deliver(dispatch, H2, 'correction-report', [proposal('RV-01')], [responds_to(review)])
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[2:4] == ('confirmed', 'unmet')
    assert leaf(result, 'report_published@0')['satisfaction'] is True
    assert leaf(result, 'findings_answered@1')['reasons'] == ['findings_not_answered:1_of_2']
    desk.pull.report('correction-report', [proposal('RV-02')], [responds_to(review)])
    result = desk.track(dispatch)  # the rest may be its own, and nothing says so
    assert (dims(result, 'findings_answered@1'), status(result)[3]) == ((True, 'consistent', 'current', None), 'unproven')
    desk.host.publish(dispatch, desk.pull)
    result = desk.track(dispatch)
    assert status(result)[0] == 'committed' and '+' in only(leaf(result, 'findings_answered@1')['evidence'])
    assert all(i['state'] == 'awaiting_reassessment' for i in desk.next()['findings']['items'])


def test_C07_answers_of_two_operations_are_not_added_up(desk):
    desk.pull.report('implementation-report')
    review = desk.pull.report('technical-review', [finding('RV-01'), finding('RV-02')])
    age(desk)
    keys = [i['key'] for i in desk.next()['findings']['items']]
    first, second = (desk.host.dispatch(n, 'developer', directory=f'/w/{n}') for n in (1, 2))
    for dispatch, local in ((first, 'RV-01'), (second, 'RV-02')):
        desk.register(dispatch, 'correction', *(x for k in keys for x in ('--finding', k)))
        desk.pull.report('correction-report', [proposal(local, 'DISPUTED')], [responds_to(review)])
        desk.host.publish(dispatch, desk.pull)
        desk.host.finish(dispatch)
    desk.track(first)
    result = desk.track(second)
    assert status(result)[2:4] == ('confirmed', 'unmet')
    assert [w['satisfaction'] for w in leaf(result, 'findings_answered@1')['witnesses']] == [False, False]


def test_a_whole_answer_needs_no_other(desk):
    desk.pull.report('implementation-report')
    review = desk.pull.report('technical-review', [finding('RV-01'), finding('RV-02')])
    age(desk)
    keys = [i['key'] for i in desk.next()['findings']['items']]
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, 'correction', *(x for k in keys for x in ('--finding', k)))
    for answered in (['RV-01'], ['RV-01', 'RV-02']):
        desk.pull.report('correction-report', [proposal(f, 'DISPUTED') for f in answered], [responds_to(review)])
        desk.host.publish(dispatch, desk.pull)
    assert sorted(w['satisfaction'] for w in leaf(desk.track(dispatch), 'findings_answered@1')['witnesses']) == [False, True]


def test_a_conflict_is_told_even_of_a_proven_objective():
    told = {'contract': 'c@1', 'satisfied_by': ['a@0'], 'impeded_by': [], 'requirements': [], 'evidence': {}}
    proven = {'objective': {'status': 'proven'}}
    assert explained({**proven, 'evaluation': told}) == {}
    assert explained({**proven, 'evaluation': {**told, 'conflicts': ['a@1']}}) == {'conflicts': ['a@1']}


def test_a_correction_that_only_disputes_needs_no_revision(desk):
    desk.pull.report('implementation-report')
    review = desk.pull.report('technical-review', [finding('RV-01')])
    key = only(desk.next()['findings']['items'])['key']
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, 'correction', '--finding', key)
    desk.pull.report('correction-report', [proposal('RV-01', 'DISPUTED')], [responds_to(review)])
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[0] == 'committed'


# --- the two ways to reassess (R19) ------------------------------------------------------------

def test_C10_without_a_previous_assessment_the_initial_review_is_the_assessment(desk):
    review, fix, keys = corrected(desk)
    dispatch = reassess(desk, keys.values())
    reviewed(desk, dispatch, references=[considers(review), considers(fix)])
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[:4] == ('committed', 'ended', 'confirmed', 'proven')
    assert evaluation(result)['satisfied_by'] == [ALTERNATIVE]
    assert leaf(result, LITERAL)['reasons'] == ['another_type:architectural-review']
    assert 'impeded_by' not in json.dumps(desk.next())


@pytest.mark.parametrize('break_it, value, reason', [
    ('previous', False, 'previous_assessment_exists'), ('hidden', None, 'previous_assessment_not_known'),
    ('coverage', False, 'findings_not_assessed:1_of_2'), ('untraced', None, 'findings_not_assessed:1_of_2'),
    ('same_second', None, 'previous_assessment_not_known'), ('considers', False, 'correction_not_considered'),
    ('head', False, 'another_reference:head'), ('base', False, 'another_reference:base'), ('no_findings', None, 'no_findings_asked'),
    ('unresolved', None, 'correction_not_considered'), ('type', False, 'another_type:architectural-review')])
def test_C10_the_alternative_holds_only_with_every_condition(desk, break_it, value, reason):
    if break_it == 'hidden':
        desk.pull.post('<!-- acessilia-agent-report: json\n{broken\n-->\nan older report nobody can read')
        desk.pull.comments[-1]['createdAt'] = '2026-01-01T00:00:00Z'
    review, fix, keys = corrected(desk)
    if break_it == 'previous':
        desk.pull.report('architectural-review', [finding('RV-01'), finding('RV-02')], [considers(review), considers(fix)])
        age(desk)
    if break_it == 'type':  # a contract that only knows the literal type
        operations = copy.deepcopy(VERSIONED)
        operations['purposes']['reassessment']['contract'] = {'id': 'dev.strict', 'version': 1}
        strict = {'role': 'architect', 'requires': {'all_of': catalogue.CONTRACTS['dev.reassessment', 1]['requires']['any_of'][:1]}}
        use(desk, operations)
        monkey = {**catalogue.CONTRACTS, ('dev.strict', 1): strict}
        original, catalogue.CONTRACTS = catalogue.CONTRACTS, monkey
    try:
        dispatch = reassess(desk, () if break_it == 'no_findings' else keys.values())
    finally:
        if break_it == 'type':
            catalogue.CONTRACTS = original
    if break_it == 'same_second':
        desk.pull.report('architectural-review', [finding('RV-01')], [considers(review), considers(fix)])
    references = {'untraced': [considers(review), considers(fix), considers(('issue_comment', 999999))], 'considers': [considers(review)], 'unresolved': [considers(review), considers(('issue_comment', 999999))]}.get(
        break_it, [considers(review), considers(fix)])
    if break_it == 'head':
        desk.pull.head = H3
    reviewed(desk, dispatch, findings=('RV-01',) if break_it in ('coverage', 'untraced') else ('RV-01', 'RV-02'), references=references,
             **({'base': {'ref': 'develop', 'sha': H3}} if break_it == 'base' else {}))
    if break_it == 'same_second':  # GitHub dates both alike
        desk.pull.comments[-2]['createdAt'] = desk.pull.comments[-1]['createdAt']
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    found = leaf(result, LITERAL if break_it == 'type' else ALTERNATIVE)
    assert found['satisfaction'] is value and reason in found['reasons'], found
    assert found['attribution'] == 'confirmed'  # it was published by this operation, and that is not enough
    assert status(result)[0] == 'worker_completed'
    assert status(result)[3] == ('unmet' if value is False and break_it != 'hidden' else 'unproven')


def test_C10_a_reassessment_supersedes_the_previous_one(desk):
    review, fix, keys = corrected(desk)
    old = desk.pull.report('architectural-review', [finding('RV-01'), finding('RV-02')], [considers(review), considers(fix)])
    age(desk)
    for references, expected in (([considers(fix)], 'unmet'), ([supersedes(old), considers(fix)], 'proven')):
        dispatch = reassess(desk, keys.values(), number=len(desk.host.workers) + 1)
        reviewed(desk, dispatch, 'architectural-reassessment', references=references)
        desk.host.finish(dispatch)
        result = desk.track(dispatch)
        assert status(result)[3] == expected, evaluation(result)['requirements'][0]
        if expected == 'unmet':
            assert 'previous_assessment_not_superseded' in leaf(result, LITERAL)['reasons']
            desk.close(dispatch, bound=('pr', PR), target=TARGET)
            age(desk)
        else:
            assert evaluation(result)['satisfied_by'] == [LITERAL]


@pytest.mark.parametrize('case, value', [
    ('earlier', True), ('later', False), ('same_second', None), ('another_role', False), ('another_kind', False),
    ('not_found', None), ('not_validated', None)])
def test_AR03_only_an_assessment_that_was_already_there_can_be_superseded(desk, monkeypatch, case, value):
    review, fix, keys = corrected(desk)
    target = review
    if case == 'another_kind':
        monkeypatch.setitem(ROLES, 'post-merge-verification', 'architect')
        target = desk.pull.report('post-merge-verification')
    elif case == 'not_found':
        target = ('issue_comment', 424242)
    elif case != 'another_role':
        target = desk.pull.report('architectural-review', [finding('RV-01'), finding('RV-02')], [considers(review), considers(fix)],
                                  **({'protocol_version': '9.9'} if case == 'not_validated' else {}))
    age(desk)
    old = desk.pull.comments[-1]
    dispatch = reassess(desk, keys.values())
    reviewed(desk, dispatch, 'architectural-reassessment', references=[supersedes(target), considers(review), considers(fix)])
    if case == 'same_second':
        old['createdAt'] = desk.pull.comments[-1]['createdAt']
    elif case == 'later':
        old['createdAt'] = (datetime.now(timezone.utc) + timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    found = leaf(desk.track(dispatch), LITERAL)
    assert found['satisfaction'] is value, found
    assert found['attribution'] == 'confirmed' and found['reasons'] == ([] if value else ['previous_assessment_not_superseded'])


@pytest.mark.parametrize('case, reason', [
    ('cites_one_not_found', 'previous_assessment_not_known'), ('unlinked_correction', 'correction_not_considered'),
    ('unreadable_correction', 'correction_not_considered'), ('type_nobody_knows', 'previous_assessment_not_known')])
def test_R19_what_could_not_be_traced_is_not_taken_as_missing(desk, monkeypatch, case, reason):
    review, fix, keys = corrected(desk)
    if case == 'unlinked_correction':
        desk.pull.report('correction-report', [proposal('RV-01')], [responds_to(('review', 424242))])
    elif case == 'unreadable_correction':
        desk.pull.report('correction-report', [proposal('RV-01')], [responds_to(review)], protocol_version='9.9')
    elif case == 'type_nobody_knows':
        monkeypatch.setitem(ROLES, 'architecture-review', 'architect')
        desk.pull.report('architecture-review', protocol_version='9.9')
    age(desk)
    dispatch = reassess(desk, keys.values())
    references = [considers(review), considers(fix)]
    last = desk.pull.comments[-1]['id'].split('_')[1]
    reviewed(desk, dispatch, references=[*references, *([supersedes(('issue_comment', 424242))] if case == 'cites_one_not_found' else [])])
    found = leaf(desk.track(dispatch), ALTERNATIVE)
    assert found['satisfaction'] is None and reason in found['reasons'], found
    if case.endswith('correction'):  # the Architect says that it was taken into account
        desk.pull.comments.pop()
        reviewed(desk, dispatch, references=[*references, considers(('issue_comment', int(last)))])
        assert leaf(desk.track(dispatch), ALTERNATIVE)['satisfaction'] is True


def test_R19_a_review_that_supersedes_another_says_that_there_was_one(desk):
    """Even if GitHub dates both alike."""
    review, fix, keys = corrected(desk)
    dispatch = reassess(desk, keys.values())
    old = desk.pull.report('architectural-review', [finding('RV-01'), finding('RV-02')], [considers(review), considers(fix)])
    reviewed(desk, dispatch, references=[considers(review), considers(fix), supersedes(old)])
    desk.pull.comments[-2]['createdAt'] = desk.pull.comments[-1]['createdAt']
    found = leaf(desk.track(dispatch), ALTERNATIVE)
    assert [w['reasons'] for w in found['witnesses'] if w['attribution'] == 'confirmed'] == [['previous_assessment_exists']]


def test_R19_a_previous_assessment_that_could_not_be_validated_may_be_one(desk):
    """The validator stopped after the report of this operation: the comments are read before the reviews."""
    review, fix, keys = corrected(desk)
    desk.pull.report('architectural-review', [finding('RV-01')], [considers(review)], channel='review')
    age(desk)
    dispatch = reassess(desk, keys.values())
    reviewed(desk, dispatch, references=[considers(review), considers(fix)])
    desk.run = unvalidated(desk, only=lambda report: report['role'] == 'architect' and len(report['findings']) == 1)
    found = leaf(desk.track(dispatch), ALTERNATIVE)
    assert found['satisfaction'] is None and found['reasons'] == ['previous_assessment_not_known']


@pytest.mark.parametrize('left', [None, 'null'])
@pytest.mark.parametrize('earlier', [False, True])
def test_R19_that_there_was_none_before_is_known_only_of_what_was_read(desk, monkeypatch, earlier, left):
    """With every list, an earlier opinion refutes it and none proves it; what was proven then stays."""
    review, fix, keys = corrected(desk, ('RV-01',))
    if earlier:
        desk.pull.report('architectural-review', [finding('RV-01')], [considers(review), considers(fix)], channel='review')
        age(desk)
    dispatch = reassess(desk, keys.values())
    reviewed(desk, dispatch, findings=('RV-01',), references=[considers(review), considers(fix)])
    desk.host.finish(dispatch)
    with monkeypatch.context() as partly:
        losing(desk, partly, 'reviews', left=left)
        result = desk.track(dispatch)
        assert (result['state'], result['observation']['delivery']['status']) == ('worker_completed', 'confirmed')
        assert leaf(result, ALTERNATIVE)['satisfaction'] is None and 'publications_not_all_read' in leaf(result, ALTERNATIVE)['reasons']
    whole = desk.track(dispatch)
    assert leaf(whole, ALTERNATIVE)['satisfaction'] is (not earlier)
    losing(desk, monkeypatch, 'reviews', left=left)
    assert leaf(desk.track(dispatch), ALTERNATIVE)['satisfaction'] is (None if earlier else True)


# --- what refutes a premise of something already proven (AR-06) --------------------------------------

@pytest.mark.parametrize("intermediate", [False, True])
def test_prior_discovered(desk, intermediate):
    review, fix, keys = corrected(desk)
    desk.pull.report("architectural-review", [finding("RV-01"), finding("RV-02")],
                     [considers(review), considers(fix)])
    age(desk)
    old = desk.pull.comments.pop()
    dispatch = reassess(desk, keys.values())
    reviewed(desk, dispatch, references=[considers(review), considers(fix)])
    if intermediate:
        assert status(desk.track(dispatch))[3] == "proven"
    desk.pull.comments.insert(-1, old)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0] == "worker_completed"
    assert status(result)[3] == "unmet"


def hidden(desk, publish):
    """``publish`` happened an hour ago, and nobody can see it yet: what to call for it to appear, and its name."""
    publish()
    age(desk)
    old = desk.pull.comments.pop()
    return (lambda: desk.pull.comments.insert(0, old)), old


def named(item):
    return item['url'].rpartition('#')[2]


def proven(desk, hide):
    """An initial assessment proven while ``hide`` was not seen. (dispatch, make it appear, the publication)"""
    review, fix, keys = corrected(desk)
    appear, old = hidden(desk, lambda: hide(review, fix))
    dispatch = reassess(desk, keys.values())
    reviewed(desk, dispatch, references=[considers(review), considers(fix)])
    assert status(desk.track(dispatch))[3] == 'proven'
    return dispatch, appear, old


def previous(desk, **changes):
    return lambda review, fix: desk.pull.report('architectural-review', [finding('RV-01'), finding('RV-02')],
                                                [considers(review), considers(fix)], **changes)


def test_AR06_A1_a_refutation_is_kept_explained_and_final(room):
    """Each command opens the journal again; between them the session and then the refutation itself are lost."""
    desk = room
    dispatch, appear, old = proven(desk, previous(desk))
    shown = leaf(desk.track(dispatch), ALTERNATIVE)['witnesses'][0]
    appear()
    desk.host.sessions.clear()
    first = leaf(desk.track(dispatch), ALTERNATIVE)
    assert (first['satisfaction'], first['applicability'], first['reasons']) == (False, 'current', ['previous_assessment_exists'])
    assert first['against'] == [{'why': 'previous_assessment_exists', 'conclusive': True, 'by': [named(old)]}]
    witness, = first['witnesses']
    assert witness['ref'] == shown['ref'] and witness['proven'] is True and witness['basis'] == shown['basis']
    record = evaluation(desk.track(dispatch))['evidence'][witness['ref']]
    assert record['link']['strength'] == 'confirmed' and record['head'] == H2 and record['published_at']
    # The worker still runs, so nothing is settled; detailed and compact views say why, and who contradicts it.
    result = desk.track(dispatch)
    assert status(result)[3] == 'pending'
    operation, row = raw(desk, dispatch)['operation_id'], raw(desk, dispatch)
    told = {'previous_assessment_exists': [named(old)]}
    assert only(desk.next()['operations'])['impeded_by'][ALTERNATIVE]['against'] == told
    assert desk.next('--compact')['followed'][operation]['impeded_by'][ALTERNATIVE]['against'] == told
    for view in ((), ('--compact',)):
        assert json.dumps(told) in json.dumps(desk.context(*view))
    assert raw(desk, dispatch) == row
    desk.pull.comments.remove(old)  # it is no longer seen, which does not make it never have been
    for _ in range(2):
        assert leaf(desk.track(dispatch), ALTERNATIVE)['against'] == first['against']
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[0::3][:2] == ('worker_completed', 'unmet')


def test_AR06_what_was_refuted_before_it_was_proven_is_not_proven_later_by_seeing_less(desk):
    review, fix, keys = corrected(desk)
    previous(desk)(review, fix)
    age(desk)
    old = desk.pull.comments[-1]
    dispatch = reassess(desk, keys.values())
    reviewed(desk, dispatch, references=[considers(review), considers(fix)])
    assert status(desk.track(dispatch))[3] == 'pending'
    desk.pull.comments.remove(old)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0::3][:2] == ('worker_completed', 'unmet')
    assert 'proven' not in leaf(result, ALTERNATIVE)['witnesses'][0]


@pytest.mark.parametrize('then', ['edit', 'delete', 'unreadable'])
def test_AR06_it_is_refuted_also_when_its_publication_is_no_longer_as_it_was(desk, then):
    dispatch, appear, old = proven(desk, previous(desk))
    if then == 'delete':
        desk.pull.comments.pop()
    else:
        desk.pull.comments[-1]['includesCreatedEdit'] = True
        if then == 'unreadable':
            desk.pull.comments[-1]['body'] = desk.pull.comments[-1]['body'].replace('"1.0"', '"9.9"')
    assert status(desk.track(dispatch))[3] == 'proven'  # A5: that alone takes nothing back
    appear()
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0] == 'worker_completed'
    # What cannot be read may be another assessment of this operation.
    assert status(result)[3] == ('unproven' if then == 'unreadable' else 'unmet')
    assert leaf(result, ALTERNATIVE)['against'][0]['by'] == [named(old)]


@pytest.mark.parametrize('branch', [ALTERNATIVE, LITERAL])
def test_AR06_A2_a_correction_that_was_there_and_was_not_considered(desk, branch):
    review, fix, keys = corrected(desk)
    prior = previous(desk)(review, fix) if branch == LITERAL else None
    appear, old = hidden(desk, lambda: desk.pull.report('correction-report', [proposal('RV-01')], [responds_to(review)]))
    dispatch = reassess(desk, keys.values())
    references = [considers(review), considers(fix), *([supersedes(prior), considers(prior)] if prior else [])]
    reviewed(desk, dispatch, 'architectural-reassessment' if prior else 'architectural-review', references=references)
    assert status(desk.track(dispatch))[3] == 'proven'
    appear()
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0::3][:2] == ('worker_completed', 'unmet')
    assert leaf(result, branch)['against'] == [{'why': 'correction_not_considered', 'conclusive': True, 'by': [named(old)]}]


def test_AR06_A3_a_tie_that_nothing_orders_stays_in_doubt(desk):
    dispatch, appear, old = proven(desk, previous(desk))
    old['createdAt'] = desk.pull.comments[-1]['createdAt']
    appear()
    doubt = [{'why': 'previous_assessment_not_known', 'conclusive': False, 'by': [named(old)]}]
    assert leaf(desk.track(dispatch), ALTERNATIVE)['against'] == doubt
    desk.pull.comments.remove(old)  # not seeing it any more orders nothing
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0::3][:2] == ('worker_completed', 'unproven')
    assert leaf(result, ALTERNATIVE)['satisfaction'] is None and leaf(result, ALTERNATIVE)['against'] == doubt


@pytest.mark.parametrize('repaired, objective', [('technical-review', 'proven'), ('architectural-review', 'unmet')])
def test_AR06_a_doubt_ends_when_what_raised_it_can_be_read(desk, repaired, objective):
    dispatch, appear, old = proven(desk, previous(desk, protocol_version='9.9'))
    appear()
    found = leaf(desk.track(dispatch), ALTERNATIVE)
    assert found['satisfaction'] is None and found['against'][0]['by'] == [named(old)]
    old['body'] = old['body'].replace('"9.9"', '"1.0"')
    if repaired == 'technical-review':
        old['body'] = old['body'].replace('"architect"', '"reviewer"').replace('"architectural-review"', '"technical-review"')
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[3] == objective, evaluation(result)['requirements']
    assert status(result)[0] == ('committed' if objective == 'proven' else 'worker_completed')


def test_AR06_A4_another_branch_proven_by_itself_is_enough(desk):
    review, fix, keys = corrected(desk)
    appear, old = hidden(desk, lambda: previous(desk)(review, fix))
    dispatch = reassess(desk, keys.values())
    references = [considers(review), considers(fix)]
    first = reviewed(desk, dispatch, references=references)
    assert status(desk.track(dispatch))[3] == 'proven'
    appear()
    assert status(desk.track(dispatch))[3] == 'pending'
    first_of_all = ('issue_comment', int(named(old).rpartition('-')[2]))
    age(desk)
    desk.pull.comments[-1]['createdAt'] = (datetime.now(timezone.utc) - timedelta(seconds=2)).strftime('%Y-%m-%dT%H:%M:%SZ')
    reviewed(desk, dispatch, 'architectural-reassessment', references=[
        *references, supersedes(first), considers(first), supersedes(first_of_all), considers(first_of_all)])
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0] == 'committed' and evaluation(result)['satisfied_by'] == [LITERAL]
    assert leaf(result, ALTERNATIVE)['satisfaction'] is False  # and one does not mend the other


@pytest.mark.parametrize('then', ['less', 'less_and_new', 'unvalidated', 'moved', 'edited_correction', 'edited_review', 'later_review'])
def test_AR06_A5_seeing_less_or_something_later_takes_nothing_back(desk, then):
    review, fix, keys = corrected(desk)
    other = desk.pull.report('correction-report', [proposal('RV-09')], [responds_to(review)])
    appear, _ = hidden(desk, lambda: desk.pull.report('technical-review', channel='comment'))
    dispatch = reassess(desk, keys.values())
    reviewed(desk, dispatch, references=[considers(review), considers(fix), considers(other)])
    assert status(desk.track(dispatch))[3] == 'proven'
    if then == 'less':
        desk.pull.reviews.clear()
        del desk.pull.comments[:-1]
        desk.host.sessions.clear()
    elif then == 'less_and_new':  # the new one is about nothing of this
        desk.pull.reviews.clear()
        appear()
    elif then == 'edited_review':
        desk.pull.reviews[0].update(body=desk.pull.reviews[0]['body'].replace('RV-01', 'RV-07'), includesCreatedEdit=True)
    elif then == 'unvalidated':
        desk.run = unvalidated(desk)
    elif then == 'moved':
        desk.pull.head = H3
    elif then == 'edited_correction':  # it was in sight, and said something else
        item = desk.pull.comments[-2]
        item.update(body=item['body'].replace('RV-09', 'RV-01'), includesCreatedEdit=True)
        desk.pull.comments[-1]['includesCreatedEdit'] = True
    else:
        previous(desk)(review, fix)
        desk.pull.comments[-1]['createdAt'] = (datetime.now(timezone.utc) + timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0::3][:2] == ('committed', 'proven'), evaluation(result)['requirements']
    assert 'against' not in leaf(result, ALTERNATIVE)
    if then == 'edited_correction':  # the edited one is another version, and is not linked by what linked the first
        versions = {w['ref']: w['attribution'] for w in leaf(result, ALTERNATIVE)['witnesses']}
        assert sorted(versions.values()) == ['associated', 'confirmed']


@pytest.mark.parametrize('edited', [False, True])
def test_AR06_what_it_cited_and_nobody_found_is_a_doubt_and_not_a_refutation(desk, edited):
    """It said that it considered a publication, which turns out to be a correction of these findings."""
    review, fix, keys = corrected(desk)
    appear, old = hidden(desk, lambda: desk.pull.report('correction-report', [proposal('RV-01')], [responds_to(review)]))
    dispatch = reassess(desk, keys.values())
    cited = considers(('issue_comment', int(named(old).rpartition('-')[2])))
    reviewed(desk, dispatch, references=[considers(review), considers(fix), cited])
    assert status(desk.track(dispatch))[3] == 'proven'
    if edited:
        desk.pull.comments[-1]['includesCreatedEdit'] = True
        desk.pull.comments[-1]['body'] = desk.pull.comments[-1]['body'].replace('Synthetic example', 'Edited example')
    appear()
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[3] == ('unproven' if edited else 'proven'), evaluation(result)['requirements']
    first = next(w for w in leaf(result, ALTERNATIVE)['witnesses'] if w['attribution'] == 'confirmed')
    assert [(a['why'], a['conclusive']) for a in first.get('against', ())] == ([('correction_not_considered', False)] if edited else [])


def test_AR06_an_edit_does_not_say_what_the_first_version_had_considered(desk):
    dispatch, appear, old = proven(desk, lambda review, fix: desk.pull.report(
        'correction-report', [proposal('RV-01')], [responds_to(review)], protocol_version='9.9'))
    item, number = desk.pull.comments[-1], int(named(old).rpartition('-')[2])
    item.update(includesCreatedEdit=True, body=item['body'].replace(
        '"references": [', '"references": [' + json.dumps(considers(('issue_comment', number))) + ', '))
    appear()
    witnesses = {w['attribution']: w for w in leaf(desk.track(dispatch), ALTERNATIVE)['witnesses']}
    assert witnesses['confirmed']['against'] == [{'why': 'correction_not_considered', 'conclusive': False, 'by': [named(old)]}]
    assert witnesses['associated']['realization'] is True and 'against' not in witnesses['associated']


def test_AR06_new_evidence_that_changes_what_a_finding_is_leaves_it_in_doubt(desk):
    """The assessment cites a report nobody found. Once found, it states another RV-01: which one was assessed?"""
    review, fix, keys = corrected(desk)
    appear, old = hidden(desk, lambda: desk.pull.report('technical-review', [finding('RV-01')], channel='comment'))
    dispatch = reassess(desk, keys.values())
    cited = considers(('issue_comment', int(named(old).rpartition('-')[2])))
    reviewed(desk, dispatch, references=[considers(review), considers(fix), cited])
    assert status(desk.track(dispatch))[3] == 'proven'
    appear()
    desk.pull.report('technical-review', channel='comment')  # later, so it changes nothing of what was assessed
    desk.pull.comments[-1]['createdAt'] = (datetime.now(timezone.utc) + timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0::3][:2] == ('worker_completed', 'unproven')
    assert leaf(result, ALTERNATIVE)['against'] == [
        {'why': 'findings_not_assessed:1_of_2', 'conclusive': False, 'by': [named(old)]}]


def test_AR06_the_same_holds_for_what_a_correction_answered(desk):
    review, _, keys = corrected(desk)
    appear, old = hidden(desk, lambda: desk.pull.report('technical-review', [finding('RV-01')], channel='comment'))
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, 'correction', *(x for k in keys.values() for x in ('--finding', k)))
    desk.pull.report('correction-report', [proposal(f, 'DISPUTED') for f in keys], [
        responds_to(review), considers(('issue_comment', int(named(old).rpartition('-')[2])))])
    desk.host.publish(dispatch, desk.pull)
    assert status(desk.track(dispatch))[3] == 'proven'
    appear()
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0::3][:2] == ('worker_completed', 'unproven')
    assert leaf(result, 'findings_answered@1')['against'][0]['by'] == [named(old)]


def test_AR06_A6_a_settled_operation_is_not_judged_again(desk):
    dispatch, appear, _ = proven(desk, previous(desk))
    desk.host.finish(dispatch)
    assert desk.track(dispatch)['state'] == 'committed'
    settled = raw(desk, dispatch)
    appear()
    assert desk.track(dispatch)['state'] == 'committed' and raw(desk, dispatch) == settled


# --- an answer made of more than one publication (AR-08, AR-09) ----------------------------------------

def answering(desk, keys, *findings, references=(), number=1):
    """A correction whose answers come in one publication for each of ``findings``, and their items on GitHub."""
    dispatch = desk.host.dispatch(number, 'developer')
    desk.register(dispatch, 'correction', *(x for k in keys.values() for x in ('--finding', k)))
    return dispatch, [answer(desk, dispatch, f, references) for f in findings]


def answer(desk, dispatch, name, references):
    desk.pull.report('correction-report', [proposal(name, 'DISPUTED')], references)
    desk.host.publish(dispatch, desk.pull)
    return desk.pull.comments[-1]


def joint(result):
    """The records of what was put together, in the evaluation."""
    return [r for r in evaluation(result)['evidence'].values() if r['kind'] == 'publications']


def test_AR08_each_part_keeps_when_it_was_first_seen_and_the_whole_has_no_moment(desk):
    review, _, keys = corrected(desk)
    dispatch, _ = answering(desk, keys, 'RV-01', references=[responds_to(review)])
    first, = evaluation(desk.track(dispatch))['evidence'].values()
    answer(desk, dispatch, 'RV-02', [responds_to(review)])
    whole, = joint(desk.track(dispatch))
    assert 'seen_at' not in whole
    moments = {p['report']: p['seen_at'] for p in whole['of']}
    assert moments.pop(first['report']) == first['seen_at'] and all(m > first['seen_at'] for m in moments.values())
    desk.host.sessions.clear()  # each command opens the journal again
    again = desk.track(dispatch)
    assert joint(again) == [whole]
    assert {r['report']: r['seen_at'] for r in evaluation(again)['evidence'].values() if 'report' in r} == {
        p['report']: p['seen_at'] for p in whole['of']}
    # An edited one is another version, read for the first time.
    desk.pull.comments[-1]['includesCreatedEdit'] = True
    edited = next(p for p in whole['of'] if p['url'] == desk.pull.comments[-1]['url'])
    records = evaluation(desk.track(dispatch))['evidence']
    versions = sorted(r['seen_at'] for r in records.values() if r.get('report') == edited['report'])
    assert len(versions) == 2 and versions[0] == edited['seen_at'] < versions[1]


@pytest.mark.parametrize("intermediate",[False,True])
@pytest.mark.parametrize("discover", [False, True])
def test_split_evidence(desk, intermediate, discover):
    review, _, keys = corrected(desk)
    appear, old = hidden(desk, lambda: desk.pull.report('technical-review', [finding('RV-01')], channel='comment'))
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, 'correction', *(x for k in keys.values() for x in ('--finding', k)))
    for f in keys:
        desk.pull.report('correction-report', [proposal(f, 'DISPUTED')], [
            responds_to(review), considers(('issue_comment', int(named(old).rpartition('-')[2])))])
        desk.host.publish(dispatch, desk.pull)
    if intermediate:
        assert status(desk.track(dispatch))[3] == 'proven'
    if discover:
        appear()
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    expected = ("worker_completed", "unproven") if discover else ("committed", "proven")
    assert (status(result)[0], status(result)[3]) == expected


def split(desk, *findings):
    """Answers in one publication each, proven, that cite a report nobody found. It states another RV-01."""
    review, _, keys = corrected(desk)
    appear, old = hidden(desk, lambda: desk.pull.report('technical-review', [finding('RV-01')], channel='comment'))
    cited = considers(('issue_comment', int(named(old).rpartition('-')[2])))
    dispatch, items = answering(desk, keys, *(findings or ('RV-01', 'RV-02')), references=[responds_to(review), cited])
    assert status(desk.track(dispatch))[3] == 'proven'
    return dispatch, items, appear, old, review, keys


def test_AR09_the_part_and_the_publication_that_contradicts_it_are_told_and_kept(room):
    desk = room
    dispatch, items, appear, old, _, keys = split(desk)
    whole, = joint(desk.track(dispatch))
    appear()
    result = desk.track(dispatch)
    found = leaf(result, 'findings_answered@1')
    part = next(p for p in whole['of'] if p['findings'] == [keys['RV-01']])
    doubt = [{'why': 'findings_not_answered:1_of_2', 'conclusive': False, 'by': [named(old)], 'of': {part['ref']: [keys['RV-01']]}}]
    assert status(result)[3] == 'pending' and found['satisfaction'] is None and found['against'] == doubt
    assert found['evidence'] == ['+'.join(sorted(p['ref'] for p in whole['of']))]
    assert evaluation(result)['evidence'][part['ref']]['doubts'] == {keys['RV-01']: [named(old)]}
    operation, row = raw(desk, dispatch)['operation_id'], raw(desk, dispatch)
    for followed in (only(desk.next()['operations']), desk.next('--compact')['followed'][operation]):
        told = followed['impeded_by']['findings_answered@1']
        assert told['against'] == {'findings_not_answered:1_of_2': [named(old)]}
        assert told['affects'] == {named(items[0]): [keys['RV-01']]}
        assert told['evidence'] == ['+'.join(next(named(i) for i in items if p['report'] in i['body']) for p in whole['of'])]
    for view in ((), ('--compact',)):
        assert json.dumps({named(items[0]): [keys['RV-01']]}) in json.dumps(desk.context(*view))
    assert raw(desk, dispatch) == row
    desk.pull.comments.remove(old)
    desk.host.sessions.clear()
    for _ in range(2):
        assert leaf(desk.track(dispatch), 'findings_answered@1')['against'] == doubt
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[0::3][:2] == ('worker_completed', 'unproven')


@pytest.mark.parametrize('gone', [False, True])
def test_AR09_another_set_with_the_same_part_does_not_leave_the_doubt_behind(desk, gone):
    dispatch, _, appear, old, review, _ = split(desk)
    appear()
    desk.track(dispatch)
    if gone:
        desk.pull.comments.remove(old)
    answer(desk, dispatch, 'RV-02', [responds_to(review)])
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[0::3][:2] == ('worker_completed', 'unproven')


@pytest.mark.parametrize('when', ['before', 'before_and_less', 'after', 'after_and_gone'])
def test_AR09_a_part_that_is_not_needed_does_not_matter(desk, when):
    """Another answer to RV-01, which cites nothing in doubt."""
    dispatch, _, appear, old, review, _ = split(desk)
    if when.startswith('before'):
        answer(desk, dispatch, 'RV-01', [responds_to(review)])
        assert status(desk.track(dispatch))[3] == 'proven'
        if when == 'before_and_less':  # the set that would do by itself cannot be put together any more
            del desk.pull.comments[-2:]
    appear()
    if when.startswith('after'):
        assert status(desk.track(dispatch))[3] == 'pending'
        if when == 'after_and_gone':
            desk.pull.comments.remove(old)
        answer(desk, dispatch, 'RV-01', [responds_to(review)])
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0::3][:2] == ('committed', 'proven'), evaluation(result)['requirements']


@pytest.mark.parametrize('discover', [False, True])
@pytest.mark.parametrize('less', ['session', 'part', 'other_part', 'edited', 'origin', 'validator'])
def test_AR09_seeing_less_takes_nothing_back_and_hides_no_doubt(desk, less, discover):
    dispatch, items, appear, old, _, keys = split(desk)
    if less == 'session':
        desk.host.sessions.clear()
    elif less in ('part', 'other_part'):
        desk.pull.comments.remove(items[less == 'other_part'])
    elif less == 'edited':
        items[0].update(includesCreatedEdit=True, body=items[0]['body'].replace('Synthetic example', 'Edited example'))
    elif less == 'origin':
        desk.pull.reviews.clear()
    else:
        desk.run = unvalidated(desk, only=lambda report: report['role'] == 'developer')
    assert status(desk.track(dispatch))[3] == 'proven'
    if discover:
        appear()
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0::3][:2] == (('worker_completed', 'unproven') if discover else ('committed', 'proven'))
    if discover:
        contrary, = leaf(result, 'findings_answered@1')['against']
        assert contrary['by'] == [named(old)] and list(contrary['of'].values()) == [[keys['RV-01']]]


def test_AR09_something_new_that_is_not_about_it_raises_no_doubt(desk):
    """Earlier, about another RV-01, and cited by nobody; and the origin of the findings is not seen any more."""
    review, _, keys = corrected(desk)
    appear, _ = hidden(desk, lambda: desk.pull.report('technical-review', [finding('RV-01')], channel='comment'))
    dispatch, _ = answering(desk, keys, 'RV-01', 'RV-02', references=[responds_to(review)])
    assert status(desk.track(dispatch))[3] == 'proven'
    appear()
    assert status(desk.track(dispatch))[3] == 'proven'
    desk.pull.reviews.clear()
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[0] == 'committed'


@pytest.mark.parametrize('case, objective', [
    ('later', 'proven'), ('same_finding', 'proven'), ('origin_edited', 'proven'), ('through_another', 'unproven'), ('cycle', 'unproven')])
def test_AR09_only_what_was_there_and_names_another_finding_raises_a_doubt(desk, case, objective):
    review, _, keys = corrected(desk)
    appear, old = hidden(desk, lambda: desk.pull.report('technical-review', [finding('RV-01')], channel='comment'))
    cited = considers(('issue_comment', int(named(old).rpartition('-')[2])))
    if case == 'through_another':  # the answers cite a report, and it is that one that cites what nobody found
        cited = considers(desk.pull.report('technical-review', [], [cited], channel='comment'))
        age(desk)
    references = [responds_to(review), *([] if case == 'origin_edited' else [cited])]
    dispatch, items = answering(desk, keys, 'RV-01', 'RV-02', references=references)
    assert status(desk.track(dispatch))[3] == 'proven'

    def refers(reference):
        old['body'] = old['body'].replace('"references": []', '"references": [' + json.dumps(reference) + ']')
    if case == 'later':
        old['createdAt'] = (datetime.now(timezone.utc) + timedelta(hours=1)).strftime('%Y-%m-%dT%H:%M:%SZ')
    elif case == 'same_finding':  # it speaks of the same RV-01, and the answer cannot be read again
        refers(considers(review))
        desk.pull.comments.remove(items[0])
    elif case == 'origin_edited':
        desk.pull.reviews[0].update(body=desk.pull.reviews[0]['body'].replace('RV-01', 'RV-07'), includesCreatedEdit=True)
    elif case == 'through_another':
        desk.pull.comments.remove(items[0])
    else:  # it was edited to cite an answer that cites it: none of them follows the other any more
        refers(considers(('issue_comment', int(named(items[0]).rpartition('-')[2]))))
    appear()
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[3] == objective, evaluation(result)['requirements']


def test_AR09_a_reassessment_whose_succession_stops_making_sense_is_in_doubt(desk):
    """Asked about no finding in particular, all it has is that it replaces the previous one."""
    review, fix, keys = corrected(desk)
    prior = previous(desk)(review, fix)
    appear, old = hidden(desk, lambda: desk.pull.report('technical-review', [], channel='comment'))
    dispatch = reassess(desk, ())
    mine = reviewed(desk, dispatch, 'architectural-reassessment', references=[
        supersedes(prior), considers(prior), considers(review), considers(fix),
        considers(('issue_comment', int(named(old).rpartition('-')[2])))])
    assert status(desk.track(dispatch))[3] == 'proven'
    old['body'] = old['body'].replace('"references": []', '"references": [' + json.dumps(considers(mine)) + ']')
    appear()
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0::3][:2] == ('worker_completed', 'unproven')
    assert leaf(result, LITERAL)['against'][0]['by'] == [named(old)]


def test_AR06_what_another_report_cites_is_no_excuse_for_this_one(desk):
    """The correction it considered cites something nobody found. That says nothing of what the assessment considered."""
    review, _, keys = corrected(desk)
    fix = desk.pull.report('correction-report', [proposal('RV-01'), proposal('RV-02')], [
        responds_to(review), considers(('issue_comment', 424242))])
    appear, old = hidden(desk, lambda: desk.pull.report('correction-report', [proposal('RV-01')], [responds_to(review)]))
    first = ('issue_comment', next(int(named(c).rpartition('-')[2]) for c in desk.pull.comments if '"correction-report"' in c['body']))
    dispatch = reassess(desk, keys.values())
    reviewed(desk, dispatch, references=[considers(review), considers(first), considers(fix)])
    assert status(desk.track(dispatch))[3] == 'proven'
    desk.pull.comments.pop()
    appear()
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[3] == 'unmet'


def test_AR08_only_the_same_evidence_keeps_its_moment():
    link = {'strength': 'confirmed'}
    old = {'kind': 'publication', 'report': 'a', 'link': link, 'seen_at': 1.0}
    part = {**old, 'ref': 'a#1', 'findings': ['k'], 'basis': ['x']}

    def moment(now, known):
        catalogue.acquired({'a#1': now}, known)
        return now['seen_at']
    assert moment({**old, 'seen_at': 2.0}, {'a#1': {**old, 'doubts': {'k': ['x']}}}) == 1.0
    assert moment({**old, 'seen_at': 2.0}, {'a#1+b#1': {'kind': 'publications', 'of': [part]}}) == 1.0
    assert moment({**old, 'seen_at': 2.0}, {'a#1': {**old, 'link': {'strength': 'consistent'}}}) == 2.0
    assert moment({**old, 'seen_at': 2.0}, {}) == 2.0


def test_AR09_a_doubt_is_not_over_because_what_raised_it_is_in_sight():
    """The publication it is about has to be read again too."""
    other = {'report_id': 'n', 'role': 'reviewer', 'artifacts': [{'url': 'u#issuecomment-9'}]}
    seen = catalogue.Seen(target='t', accepted=[other])
    earlier = {'evidence': {'a#1': {'kind': 'publication', 'report': 'a', 'doubts': {'k': ['issuecomment-9']}}}}
    assert catalogue.doubts({'role': 'developer', 'since': 0, 'findings': ['k']}, seen, earlier) == {'a#1': {'k': ['issuecomment-9']}}


def test_AR09_the_doubt_ends_when_the_publication_says_which_finding_it_is(desk):
    dispatch, _, appear, old, review, _ = split(desk)
    appear()
    assert status(desk.track(dispatch))[3] == 'pending'
    old['body'] = old['body'].replace('"references": []', '"references": [' + json.dumps(considers(review)) + ']')
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[0] == 'committed', evaluation(result)['requirements']
    assert not any('doubts' in r for r in evaluation(result)['evidence'].values())


@pytest.mark.parametrize('spare', [False, True])
@pytest.mark.parametrize('discover', [False, True])
def test_AR09_a_part_claimed_by_another_operation_counts_only_if_it_is_not_needed(desk, spare, discover):
    """Two answers to RV-01 if ``spare``: the other operation claims the second, and the first may come to be in doubt."""
    dispatch, items, appear, _, review, keys = split(desk)
    claimed = answer(desk, dispatch, 'RV-01', [responds_to(review)]) if spare else items[0]
    assert status(desk.track(dispatch))[3] == 'proven'
    other = desk.host.dispatch(2, 'developer', directory='/w/2')
    desk.register(other, 'correction', *(x for k in keys.values() for x in ('--finding', k)))
    last = desk.pull.comments.pop(desk.pull.comments.index(claimed))
    desk.pull.comments.append(last)
    desk.host.publish(other, desk.pull)
    desk.track(other)
    if discover:
        appear()
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[3] == ('proven' if spare and not discover else 'unproven')


@pytest.mark.parametrize('spare', [False, True])
@pytest.mark.parametrize('less', ['nothing', 'session', 'edited', 'deleted'])
def test_AR10_a_contested_part_stays_contested_and_told(desk, less, spare):
    """Another operation has a receipt of the answer to RV-01. With ``spare`` there is another answer to it, only of this one."""
    dispatch, items, _, _, review, keys = split(desk)
    other = desk.host.dispatch(2, 'developer', directory='/w/2')
    desk.register(other, 'correction', *(x for k in keys.values() for x in ('--finding', k)))
    desk.host.say(other, command=f'gh pr comment {PR} --body-file r.md', answer=items[0]['url'])
    desk.track(other)
    assert status(desk.track(dispatch))[3] == 'pending'
    if spare:
        answer(desk, dispatch, 'RV-01', [responds_to(review)])
        assert status(desk.track(dispatch))[3] == 'proven'
    if less == 'edited':
        items[0]['includesCreatedEdit'] = True
    elif less == 'deleted':
        desk.pull.comments.remove(items[0])
    if less != 'nothing':
        desk.host.sessions.clear()
    for _ in range(2):
        result = desk.track(dispatch)
        assert status(result)[3] == ('proven' if spare else 'pending'), evaluation(result)['requirements']
        assert evaluation(result)['conflicts']['findings_answered@1'] == [raw(desk, other)['operation_id']]
    desk.host.finish(dispatch)
    settled = desk.track(dispatch)
    assert status(settled)[0] == ('committed' if spare else 'worker_completed')
    # Both receipts are still in the journal.
    assert all(any(r.get('url') == items[0]['url'] and r['link']['strength'] == 'confirmed' for r in json.loads(
        raw(desk, d)['observation'])['evaluation']['evidence'].values()) for d in (dispatch, other))


@pytest.mark.parametrize('less', ['nothing', 'origin', 'part'])
def test_AR09_what_was_there_and_could_not_be_read_was_not_taken_into_account(desk, less):
    """The report that the answers cite is there from the start, and only later can be read."""
    review, _, keys = corrected(desk)
    desk.pull.report('technical-review', [finding('RV-01')], channel='comment', protocol_version='9.9')
    age(desk)
    old = desk.pull.comments[-1]
    cited = considers(('issue_comment', int(named(old).rpartition('-')[2])))
    dispatch, items = answering(desk, keys, 'RV-01', 'RV-02', references=[responds_to(review), cited])
    assert status(desk.track(dispatch))[3] == 'proven'
    if less == 'origin':
        desk.pull.reviews.clear()
    elif less == 'part':
        desk.pull.comments.remove(items[0])
    old['body'] = old['body'].replace('"9.9"', '"1.0"')
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[0::3][:2] == ('worker_completed', 'unproven')


@pytest.mark.parametrize('less', ['nothing', 'origin', 'itself'])
def test_AR09_one_publication_is_read_again_by_the_same_rule(desk, less):
    review, _, keys = corrected(desk)
    appear, old = hidden(desk, lambda: desk.pull.report('technical-review', [finding('RV-01')], channel='comment'))
    dispatch = desk.host.dispatch(1, 'developer')
    desk.register(dispatch, 'correction', *(x for k in keys.values() for x in ('--finding', k)))
    desk.pull.report('correction-report', [proposal(f, 'DISPUTED') for f in keys], [
        responds_to(review), considers(('issue_comment', int(named(old).rpartition('-')[2])))])
    desk.host.publish(dispatch, desk.pull)
    assert status(desk.track(dispatch))[3] == 'proven'
    if less == 'origin':
        desk.pull.reviews.clear()
    elif less == 'itself':
        desk.pull.comments.pop()
    appear()
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[0::3][:2] == ('worker_completed', 'unproven')


def test_the_meaning_of_version_1_does_not_change():
    """Whoever changes a contract or an effect has to add a version, since operations are bound to this one."""
    from hashlib import sha256
    told = json.dumps([[*map(list, catalogue.CONTRACTS.items())], catalogue.EFFECTS], sort_keys=True)
    assert sha256(told.encode()).hexdigest() == '23a298d19f071f5b7e826e5d90d71f320636f6c314dac5b56e884b4f6015dbfe'


def test_an_assessment_that_leaves_findings_open_is_an_assessment(desk):
    review, fix, keys = corrected(desk)
    dispatch = reassess(desk, keys.values())
    desk.pull.report('architectural-review', [finding('RV-01'), finding('RV-02')], [considers(review), considers(fix)])
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    assert status(desk.track(dispatch))[3] == 'proven'
    assert desk.next()['next'] == 'corrections'  # the work goes by its evidence (R17)


def test_a_review_of_another_role_is_never_the_assessment_of_the_architect(desk):
    review, fix, keys = corrected(desk)
    dispatch = reassess(desk, keys.values())
    desk.pull.report('technical-review', [finding('RV-01', 'RESOLVED'), finding('RV-02', 'RESOLVED')], [supersedes(review), considers(fix)])
    desk.host.publish(dispatch, desk.pull)
    desk.host.finish(dispatch)
    result = desk.track(dispatch)
    assert status(result)[2:4] == ('none', 'unmet')
    assert [leaf(result, name)['reasons'] for name in (LITERAL, ALTERNATIVE)] == [['no_publication_of_this_role']] * 2


# --- states, guards and closing --------------------------------------------------------------------

def test_C15_a_proven_objective_is_not_a_settled_operation(desk):
    for number, profile, live, state in ((1, 'reviewer', True, 'submitted'), (2, 'developer', False, 'worker_completed')):
        dispatch = desk.host.dispatch(number, profile)
        desk.register(dispatch, 'technical_review')
        desk.pull.report('technical-review')
        desk.host.publish(dispatch, desk.pull)
        if not live:
            desk.host.finish(dispatch)
        result = desk.track(dispatch)
        assert (result['state'], status(result)[3]) == (state, 'proven')
    assert result['observation']['compliance']['status'] == 'non_compliant'


def test_C16_giving_up_keeps_the_evaluation_and_is_never_a_success(desk):
    dispatch = desk.host.dispatch(1, 'reviewer', runtime='claude')
    desk.register(dispatch, 'technical_review')
    desk.pull.report('technical-review')
    desk.host.finish(dispatch)
    tracked = desk.track(dispatch)
    desk.run('operation', 'close', dispatch, '--profile', 'p', '--reason', 'x', code=1)  # nobody authorized it
    execution = tracked['expectation']['execution']
    effective = {'agent': 'claude'}
    from sawe.authorization import parameters_digest
    desk.authorize(execution, capabilities=['abandon_operation'], parameters_digest=parameters_digest({
        'repository': REPO, 'issue': ISSUE, 'task_id': execution['task'], 'worktree': f'id:{execution["worktree"]}',
        **effective, 'model': execution['model']['launched']}))
    out = desk.run('--authorization', str(desk.path / 'a.json'), 'operation', 'close', dispatch, '--profile', 'p',
                   '--reason', 'superseded', code=1)
    assert out  # its PR is not bound to that issue: the guard of 0.2 is still there
    desk.authorize(execution, bound=('pr', PR), target=TARGET, capabilities=['abandon_operation'], parameters_digest=parameters_digest({
        'repository': REPO, 'pr': PR, 'task_id': execution['task'], 'worktree': f'id:{execution["worktree"]}',
        **effective, 'model': execution['model']['launched']}))
    closed = desk.run('--authorization', str(desk.path / 'a.json'), 'operation', 'close', dispatch, '--profile', 'p',
                      '--reason', 'superseded')
    assert closed['state'] == 'abandoned' and status(closed)[3] == 'unproven'
    assert closed['expectation'] == tracked['expectation'] and evaluation(closed)['requirements'] == evaluation(tracked)['requirements']
    # Over, it is not judged again, not even when the proof appears.
    desk.host.workers[dispatch]['worker']['startOptions']['launch']['effective']['agent'] = 'opencode'
    frozen = raw(desk, dispatch)
    assert desk.track(dispatch)['state'] == 'abandoned' and raw(desk, dispatch) == frozen
    events = desk.run('operation', 'show', dispatch)['events']
    assert any('superseded' in json.dumps(e) for e in events)


# --- the pilot: its history, and a labelled counterfactual ----------------------------------------------

def pilot(room):
    """The public facts of #1232: no earlier Architect, three findings, one correction, and a review by the Architect."""
    review, fix, keys = corrected(room, ('RV-01', 'RV-02', 'RV-03'))
    dispatch = reassess(room, keys.values(), runtime='claude')
    room.pull.report('architectural-review', [*(finding(f, 'RESOLVED') for f in keys), finding('AR-01', blocking=False)],
                     [considers(review), considers(fix)], channel='review')
    room.host.finish(dispatch)
    return dispatch


def test_C18_the_pilot_under_its_legacy_contract_stays_as_it_was(tmp_path, capsys):
    room = Room(tmp_path, capsys)
    dispatch = pilot(room)
    result = room.track(dispatch)
    assert result['judged_by'] == 'legacy' and 'contract' not in result['expectation'] and 'evaluation' not in result['observation']
    assert status(result)[:4] == ('worker_completed', 'ended', 'none', 'unmet')
    assert result['observation']['objective'] == {
        'status': 'unmet', 'effects': {'report_published': False}, 'missing': ['report_published', 'confirmed_delivery']}
    assert result['observation']['compliance']['status'] == 'unknown'
    journal = Journal(room.path / 'state/journal.db')
    journal.abandon(result['operation_id'], 'closed by the maintainer', authority={'id': 'fixture'})
    before = raw(room, dispatch)
    use(room, VERSIONED)  # the new contracts reach the profile
    assert room.track(dispatch)['state'] == 'abandoned' and raw(room, dispatch) == before
    operation = only(room.context()['operations']['items'])
    assert (operation['recorded_state'], operation['recorded']['objective'], operation['recorded']['compliance']) == (
        'abandoned', 'unmet', 'unknown')
    assert operation['detail']['judged_by'] == 'legacy' and 'impeded_by' not in operation


def test_C18_the_counterfactual_contract_explains_the_pilot_and_proves_nothing(room):
    dispatch = pilot(room)
    result = room.track(dispatch)
    assert status(result)[:4] == ('worker_completed', 'ended', 'consistent', 'unproven')
    assert leaf(result, LITERAL)['satisfaction'] is False
    assert leaf(result, LITERAL)['reasons'] == ['another_type:architectural-review']
    assert dims(result, ALTERNATIVE) == (True, 'consistent', 'current', None)  # only who did it is missing
    assert leaf(result, ALTERNATIVE)['reasons'] == ['attribution_consistent']
    # ``next`` and ``context`` say the same, also compact.
    url = room.pull.reviews[-1]['id'].split('_')[1]
    expected = {'satisfaction': None, 'reasons': ['attribution_consistent'], 'realization': True, 'applicability': 'current',
                'evidence': [f'pullrequestreview-{url}']}
    followed = only(room.next()['operations'])
    assert followed['impeded_by'][ALTERNATIVE] == expected
    assert room.next('--compact')['followed'][followed['operation_id']]['impeded_by'] == followed['impeded_by']
    for options in ((), ('--compact',)):
        found = room.context(*options)
        assert only(found['operations']['items'])['impeded_by'] == followed['impeded_by']
        assert found['now']['next_kind'] != 'action' and found['now']['merge_ready'] is False
    assert ('delivery_attribution', 'runtime_not_supported') in gaps(found)
    assert any(d['decision'] == 'abandon_operation' for d in found['decisions'])


# --- compatibility -------------------------------------------------------------------------------------

def test_C17_legacy_and_versioned_operations_share_a_journal(desk):
    use(desk, OPERATIONS)
    old = desk.host.dispatch(1, 'reviewer')
    desk.register(old, 'technical_review')
    use(desk, VERSIONED)
    new = desk.host.dispatch(2, 'reviewer')
    desk.register(new, 'technical_review')
    assert [desk.run('operation', 'show', d)['judged_by'] for d in (old, new)] == ['legacy', 'dev.technical-review@1']
    desk.pull.report('technical-review')
    desk.host.publish(old, desk.pull)
    for dispatch in (old, new):
        desk.host.finish(dispatch)
    result = desk.track(old)
    assert result['state'] == 'committed' and 'evaluation' not in result['observation']
    assert result['observation']['objective']['effects'] == {'report_published': True}
    # The proof of the old one is evidence about the new one.
    assert leaf(desk.track(new), 'report_published@0')['reasons'] == ['made_by_another_operation']


def test_R26_the_names_an_older_version_knows_are_not_in_a_versioned_expectation(desk):
    """0.3.0 fails on them instead of judging by its own rules; what it reads for ``next`` and ``context`` is there."""
    expected = desk.register(desk.host.dispatch(1, 'developer'))['expectation']
    assert expected['effects'] == [{'id': 'head_advanced@0'}, {'id': 'report_published@1'}] and expected['reports'] == ['implementation-report']
    with pytest.raises(TypeError):  # what 0.3.0 does with them when there is no PR yet, and it stops there
        dict.fromkeys(expected['effects'])


# --- the projections --------------------------------------------------------------------------------------

def test_C20_compact_never_drops_why_an_objective_is_not_proven(room):
    """Above the target size, with many settled findings, the reasons and the references stay."""
    names = [f'RV-{n:02}' for n in range(1, 31)]
    review, fix, keys = corrected(room, names)
    dispatch = reassess(room, keys.values(), runtime='claude')
    room.pull.report('architectural-review', [finding(f, 'RESOLVED') for f in names], [considers(review), considers(fix)],
                     channel='review')
    room.host.finish(dispatch)
    room.track(dispatch)
    found = room.context('--compact')
    assert found['reduced'] and len(json.dumps(found, ensure_ascii=False)) > 5000
    operation = only(found['operations']['items'])
    assert set(operation['impeded_by']) == {LITERAL, ALTERNATIVE} and operation['impeded_by'][ALTERNATIVE]['evidence']
    assert found['gaps'] and 'detail' not in operation


def test_C21_context_reads_a_versioned_operation_without_writing(room):
    pilot(room)
    before = files(room.path)
    room.context(), room.context('--compact')  # the fixture also checks it, and that nothing is asked twice
    assert files(room.path) == before


def test_C25_the_alternative_does_not_loosen_what_holds_a_duplicate(room):
    review, fix, keys = corrected(room)
    reassess(room, keys.values(), runtime='claude')
    result = room.next()
    assert result['next_kind'] == 'waiting' and result['next'] == 'await_operation'
    assert result['engaged'] and not any(t['eligible'] for t in result['transitions'])
